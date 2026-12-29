"""One offline decision owner. No Linux, UI, settings, clock or worker imports."""
from collections import Counter
from copy import copy
from dataclasses import dataclass, replace
import hashlib
from typing import Optional

from . import agenda as schedule
from .assessment import ComparisonTrial, CounterTrend, assess_remap, condition, repeated_failure, RemapIncident
from .controls import (Actor, Command, ControlRequest, ControlStatus, DispatchWithdrawn,
                       Effect, EffectReceipt, ReopenPreview)
from .model import Action, Content, Health, LayoutState, Report, SelfTestOutcome, SelfTestReceipt
from .procedure import DATA_WRITES, FIRMWARE, HEALTH, METHODS, MUTATIONS, SKIPPABLE
from .surface import Surface
from .geometry import IO_BUFFER_BYTES
from .records import (CounterLink, Intent, Resolution, Review, RevisedWork, Settlement, charge,
                      identity_digest, partial_prefix, principal_change)
from .scheduling import deferred, OBSERVATION_PERIOD

CONTROLS = frozenset(("approve", "wait", "review", "settle", "reconcile", "paused", "closed", "refresh-identity-and-use"))


@dataclass(frozen=True)
class Ticket:
    sequence: int
    action: Action
    retry: bool = False


@dataclass
class Concern:
    first: Health
    first_ticket: int
    latest: Health
    latest_ticket: int
    prior: Optional[Health] = None
    count: int = 1


def _counter(n):
    return type(n) is int and n >= 0


class Session:
    def __init__(self, plan, *, inspection=None, journal=None, session_id=None, observation_slot=None,
                 binding=None, output=None, transfer_blocks=None):
        if transfer_blocks is not None and (type(transfer_blocks) is not int or transfer_blocks <= 0):
            raise ValueError("expected a positive number of blocks per transfer")
        self._transfer_blocks = transfer_blocks
        self.output = output
        if binding is not None and journal is None:
            raise PermissionError("guarded sessions require private evidence")
        self.binding = binding
        self.denied = None
        self.pending_review = None
        if observation_slot is not None and (type(observation_slot) is not int
                                             or not 0 <= observation_slot < OBSERVATION_PERIOD):
            raise ValueError("observation phase must be an integer second of the minute")
        self.observation_slot = observation_slot
        if plan.transfer:
            raise ValueError(plan.transfer)
        if journal is not None and (type(session_id) is not str or not session_id.strip()):
            raise ValueError("recorded dispatch needs a session ID")
        plan.validate()
        self.plan = plan
        self.journal = journal
        self.session_id = session_id
        self.journal_intent = None
        self.journal_witness = None
        self.checkpoint_handoff = None
        self.journal_failed = False
        self._recovery_changed = False
        self._journal_restored_at = 0
        self.unsynced_receipt = None
        self.surface = Surface(plan)
        self.principal_blocks = 0
        self.content_generation = 1
        self.comparison = ComparisonTrial()
        self.approval_revision = 0
        self.approved = False
        self.lost = False
        self.returned = None
        self.return_binding = None
        self.actor_settled = False
        self.probe = None
        self.possible = None
        self.effect_ticket = None
        self.diagnostics = {}
        self.last_resolution = None
        self.unsynced_resolution = None
        self._unsynced_conflict = False
        self.effect_conflict = None
        self.return_preview = None
        self.active = None
        self.attribution = {}
        self.confirmed_fault = None
        self.incidents = {}
        self.clock = 0
        self.sequence = 0
        self.worker_sequence = 0
        self._receiver = None
        self.attempts = Counter()
        self.backoff = {}
        self.unavailable = set()
        self.proofs = {}
        self.final_after = 0
        self.failures = {}
        self.resolutions = {}
        self.baseline = None
        self.wear_level = "unknown"
        self.inspection = inspection
        self.previous = {}
        self.last_observation = None
        self.native_samples = set()
        self._native_scope = None
        self._acquisition = None
        self.scsi_counters = None
        self._native_receipt = None
        self._diagnostic = None
        self._diagnostic_result = None
        self.trend = CounterTrend()
        self.discard_completed = False
        self.review_only = False
        self.counter_link = None
        self.launched = None
        self.concerns = {}
        if inspection is not None:
            self._observe_counters(inspection)
            self._early_wear(inspection)
        self.counter_change = None
        self.unresolved_path = False
        self.path_exhausted = False
        self.last_progress = None
        self.control_revision = 0
        self.actor = Actor.IDLE
        self.actor_revision = 0
        self.panel_open = False
        self.stop = None
        self.end_without_post = False
        self.last_attempt = set()
        self.ended_gaps = set()
        self.closed = False
        self.skipped = set()
        self.reopening = False
        self.reopen_method = None
        self.reopen_preview = None

    @property
    def transfer_blocks(self):
        return self._transfer_blocks

    def approve(self, preview):
        if preview is not self.plan or self.approved or self.lost:
            raise PermissionError("need the current, unused preview")
        if self.binding is not None:
            self.binding.check(preview.target)
            expected = self.binding.preview(self.session_id, preview, self.inspection)
            self.journal.check_preview(expected)
            self.journal.check_capacity(preview.procedure.evidence_records(
                preview.target.blocks, preview.surface, self.transfer_blocks))
            self.binding.bind(self)
        self.approved = True
        self.approval_revision += 1
        self.comparison = ComparisonTrial()
        self.control_revision += 1

        try:
            self._review("approve", health=self.inspection)
        except (OSError, ValueError, TypeError):
            # No operation can inherit an unconfirmed first approval.
            self.approved = False
            self.pending_review = None
            raise

    def _review(self, method, result="ok", *, span=None, health=None, counter=None, content=None, read_hole=None):
        # Only the guarded path promises a settled decision transcript. The
        # in-memory examples and effect-store cut point tests stay independent.
        if (self.binding is None or self.active or self.possible or self.journal_failed
                or self.effect_conflict):
            return
        if self.lost:
            read_hole = None
            method, result, span, health, counter, content = "custody", "lost", None, None, None, None
        work = (RevisedWork.from_plan(self.plan, self.content_generation)
                if method in ("reapprove", "approve-return") else None)
        warning = None
        if (method in ("wear", "post") and result == "ok" and type(health) is Health
                and self.plan.wear_band(health) == "warning"):
            warning = self.plan.used_warn_at, self.plan.used_fail_at
        row = Review(self.session_id, self.plan.scope_digest, self.approval_revision,
                     self.sequence, self.clock, method, result, span,
                     health if type(health) is Health else None,
                     self.decision(), self.choose(self.clock), counter, content, work, read_hole, warning)
        # An active transfer cannot publish a review. Capture the effective
        # choices at settled review, including those made while it drained.
        if row.next_action.method in ("review", "closed") and (self.skipped or self.stop):
            row = replace(row, skipped=tuple(sorted(self.skipped)), stop=self.stop.value if self.stop else None)
        if method in HEALTH or method in FIRMWARE or method in ("activity","path","custody","exit"):
            row = replace(row, native_digest=self.binding.native_digest())
        self._commit_review(row)

    def _withdraw_detached_journal(self, now):
        # A copy can settle a retained receipt. The direct owner's evidence
        # location and space reservation do not follow the copied prefix.
        if self.lost or self.binding is None or self.binding.owns_journal(self):
            return False
        self.pending_review = None
        self._lose(now)
        return True

    def _commit_review(self, row):
        # Withdraw before an old verdict can reach the copy or an observer.
        # The resulting custody row is still available on the new store.
        if self._withdraw_detached_journal(self.clock):
            return
        previous = self.journal_witness
        try:
            witness = self.journal.review(row)
            if row.decision.grade == "PASS":
                self.journal.verify_final(witness)
        except (OSError, TypeError, ValueError):
            self.journal_failed = True
            self.pending_review = row
            raise
        self.pending_review = None
        method = self.last_resolution[0].ticket.action.method if row.method == "resolve" else row.method
        if not self._check_data_scope(method):
            return
        # Full replay can take time. Supersede the provisional row before
        # exposing a verdict for a different object.
        if row.decision.grade == "PASS" and not self.review_binding(self.clock):
            return
        # Foreground delivery remains live while final confirmation waits.
        # A newer receipt owns its own witness. A failed sync must recover
        # from the prefix before the provisional verdict.
        if (self.journal_witness != previous or self.journal_failed or self.effect_conflict
                or (row.decision.grade == "PASS" and row.decision != self.decision())):
            return
        # Keep the prior prefix authoritative until custody also passes.
        # If the superseding loss row fails, recovery starts before PASS.
        self.journal_witness = witness
        if (self.checkpoint_handoff is not None and (
                row.method in DATA_WRITES or row.method in FIRMWARE or row.method in ("flush","exit")
                or (row.method == "baseline" and row.next_action.method in FIRMWARE))):
            self.checkpoint_handoff(row.method)
        if self.output is not None:
            self.output.emit(row, self.journal_witness.sequence)

    @property
    def evidence_scope(self):
        if not self.session_id:
            raise PermissionError("attributed evidence needs a session identity")
        return "%s:%d:%s" % (self.session_id, self.approval_revision, self.plan.scope_digest)

    def observe_failure(self, ticket, before, after, now):
        self._check_ticket(ticket)
        self._check_time(now)
        if not repeated_failure(before, after, self.plan.target, self.evidence_scope, now):
            raise ValueError("need independent current same-scope medium failures")
        self.clock = now
        self.confirmed_fault = ticket.sequence, before.span
        self.attribution.setdefault("recurrent-medium-fault", (before, after))
        self.failures.setdefault("recurrent-medium-fault", ticket.sequence)
        self._invalidate_post()
        self.control_revision += 1

    def observe_remap(self, incident, observations, now):
        self._check_time(now)
        if (type(incident) is not RemapIncident or not self.approved or self.lost
                or not self.plan.target.matches(incident.before.capture.target)
                or incident.before.capture.session != self.evidence_scope):
            raise ValueError("unbound remap evidence")
        series = tuple(observations)
        key = incident.initial.capture.raw_id
        old = self.incidents.get(key)
        if old and (old[0] != incident or series[:len(old[1])] != old[1]):
            raise ValueError("earlier incident observations cannot be replaced")
        if any(item.capture.ended > now for item in (incident.initial,) + series):
            raise ValueError("future observation")
        result = assess_remap(incident, series)
        self.incidents[key] = incident, series, result
        self.clock = now
        self._invalidate_post()
        growth = self.concerns.get("media-growth")
        if (result.disposition == "recovered" and growth and growth.count == 1
                and self.trend.discharge(incident, series)):
            self.resolutions["media-growth"] = growth, key, result.evidence
            del self.concerns["media-growth"]
        if result.disposition == "rejected":
            self.failures.setdefault(result.reason, self.sequence)
        self.control_revision += 1
        self._review("remap", result.disposition)
        return result

    def control_status(self):
        inspection = draining = None
        if self.lost and self.returned and not self.actor_settled and self.effect_ticket:
            draining = self.effect_ticket.sequence
        if self.stop and self.possible and not self.active:
            inspection = "review-no-grade" if not self.failures else "review-fail"
        elif self.panel_open and self.probe and "persistence" in self.decision().missing:
            inspection = "review-uncertain-persistence"
        elif self.failures:
            inspection = "show-fail" if self.active else "review-fail"
        return ControlStatus(self.control_revision, self.active.sequence if self.active else None,
                             self.actor, self.actor_revision, self.panel_open, self.stop is not None,
                             inspection, draining)

    def skippable(self):
        if self.stop is not None or self.closed or self.lost or self.journal_failed:
            return None
        current = self.active.action if self.active else self._select(self.clock, include_panel=False)
        if current.method not in SKIPPABLE or (self.probe and current.method == self.probe.method):
            return None
        if current.method == "activity" and "label" in self.proofs and "clear" not in self.proofs:
            return None
        return current.method

    def control(self, request):
        view = self.control_status()
        if (type(request) is not ControlRequest or type(request.revision) is not int
                or request.revision != view.revision or type(request.ticket) is not type(view.ticket)
                or request.ticket != view.ticket or self.closed):
            return False
        command = request.command
        if command is Command.INTERRUPT:
            if self.panel_open:
                return True
            self.panel_open = True
            if (self.actor is Actor.RUNNING and self.stop is None
                    and self.active.action.method not in FIRMWARE):
                self.actor = Actor.PAUSE_REQUESTED
        elif command is Command.END:
            # A second explicit End while idle acknowledges the *current*
            # outage. Still offer one last scheduled try. Never suppress a
            # new obligation, an in-flight worker or a scratch dependency.
            if self.stop and not self.active and not self.possible:
                if "post" in self.blocked_routes():
                    self.end_without_post = True
                if "label" not in self.proofs or "clear" in self.proofs:
                    self.last_attempt.update(key for key in self.backoff if key[0] in ("flush","post"))
            self.reopening = False
            self.reopen_preview = None
            self.stop = command
            self.panel_open = False
            if self.active:
                self.actor = Actor.DRAINING
        elif command in (Command.FINISH, Command.RESUME):
            if self.stop is not None or (command is Command.RESUME and not self.panel_open):
                return False
            self.panel_open = False
            if command is Command.FINISH:
                self.stop = command
            if self.actor in (Actor.PAUSED, Actor.PAUSE_REQUESTED):
                self.actor = Actor.RESUME_REQUESTED
        elif command is Command.SKIP:
            if type(request.method) is not str or request.method != self.skippable():
                return False
            self.skipped.add(request.method)
            self.panel_open = False
            if self.active:
                self.actor = Actor.DRAINING
        elif command is Command.REOPEN:
            if self.review_only or self.choose(self.clock).method != "review" or self.reopening:
                return False
            if request.method is not None and (type(request.method) is not str
                                               or request.method not in self.skipped):
                return False
            self.reopening = True
            self.reopen_method = request.method
            self.reopen_preview = None
        elif command is Command.DECLINE:
            if not self.reopening:
                return False
            self.reopening = False
            self.reopen_preview = None
        elif command is Command.EXIT:
            if self.active or self.possible or self.lost or self.effect_conflict:
                raise PermissionError("owned work or possible effects remain unsettled")
            if not self.reopening and self.choose(self.clock).method != "review":
                return False
            if self.plan.order.scratch and not self.review_binding(self.clock):
                return False
            self.reopening = False
            self.closed = True
        else:
            return False
        self.control_revision += 1
        if self.actor != view.actor:
            self.actor_revision = self.control_revision
        self._review(command.value)
        return command is not Command.EXIT or not self.lost

    def _observe_actor(self, ticket, state, permitted):
        self._check_ticket(ticket)
        if self.actor not in permitted:
            return False
        self.actor = state
        self.control_revision += 1
        self.actor_revision = self.control_revision
        return True

    def observe_paused(self, ticket, revision):
        if type(revision) is not int or revision != self.actor_revision:
            return False
        return self._observe_actor(ticket, Actor.PAUSED, (Actor.PAUSE_REQUESTED,))

    def observe_resumed(self, ticket, revision):
        if type(revision) is not int or revision != self.actor_revision:
            return False
        eligible = (Actor.RESUME_REQUESTED, Actor.UNCERTAIN)
        if (self.panel_open and self.stop is None and ticket.action.method not in FIRMWARE
                and self.actor in eligible):
            return self._observe_actor(ticket, Actor.PAUSE_REQUESTED, eligible)
        return self._observe_actor(ticket, Actor.RUNNING, eligible)

    def observe_uncertain(self, ticket):
        return self._observe_actor(ticket, Actor.UNCERTAIN,
                                   (Actor.RUNNING, Actor.RESUME_REQUESTED, Actor.PAUSE_REQUESTED))

    def _preview_expired(self, now):
        preview = self.reopen_preview
        return preview is not None and preview.expires_at is not None and now >= preview.expires_at

    def review_options(self):
        """Offer only currently feasible continuations of this order.

        A materially different plan still needs its own fresh preview.
        """
        if (self.review_only or self.reopening or self.closed or self.lost or self.journal_failed
                or self.active or self.possible or self.choose(self.clock).method != "review"
                or not self.decision().missing):
            return ()
        try:
            self._revised_work(self.plan)
        except (OSError, ValueError):
            return ()
        # A test can finish while a Skip request drains. Its conclusive
        # receipt survives a same-scope approval, so it cannot be retried.
        available = tuple(sorted(name for name in self.skipped
                                 if name not in self.diagnostics or not self.diagnostics[name].conclusive))
        return available or (None,)

    def review_binding(self, now):
        """Recheck settled custody after a wait. Never reacquire or approve."""
        if self.lost:
            return False
        if self.binding is not None:
            try:
                self.binding.check_review(self)
            except (OSError, ValueError):
                self._lose(now)
                return False
        return True

    def _guard_reopen(self, now):
        if self.binding is not None:
            if not self.review_binding(now):
                raise PermissionError("opened scope changed during review")
            try:
                self.binding.observe_reopen(self)
            except (OSError, ValueError) as exc:
                # A busy observer can recover without discarding the order.
                # Loss of the underlying binding still revokes permission.
                if not self.review_binding(now):
                    raise PermissionError("opened scope changed during review") from exc
                raise PermissionError("fresh activity required before continuing") from exc

    def preview_reopen(self, plan=None, *, now=None, expires_at=None):
        now = self.clock if now is None else now
        self._check_time(now)
        if expires_at is not None and (type(expires_at) is not int or expires_at <= now):
            raise ValueError("approval expiry must follow the observation")
        if (not self.reopening or self.lost or self.active or self.possible
                or self._preview_expired(now)):
            raise PermissionError("need a settled review")
        plan = self.plan if plan is None else plan
        if (type(plan) is not type(self.plan) or plan.transfer
                or not self.plan.target.matches(plan.target)
                or plan.order.number != self.plan.order.number or plan.order.brand != self.plan.order.brand
                or plan.order.observed_brand != self.plan.order.observed_brand):
            raise PermissionError("reopening must keep the same eligible target and order")
        self._guard_reopen(now)
        self._revised_work(plan)
        self.control_revision += 1
        self.clock = now
        self.reopen_preview = ReopenPreview(plan, self.control_revision, self.reopen_method, expires_at)
        return self.reopen_preview

    def refresh_reopen(self, live, now, *, expires_at=None):
        self._check_time(now)
        if not self.reopening or not self._preview_expired(now):
            raise PermissionError("need an expired preview for renewal")
        if not self.plan.target.matches(live):
            self._lose(now)
            raise PermissionError("target or use changed before renewal")
        plan = self.reopen_preview.plan
        self.reopen_preview = None
        return self.preview_reopen(plan, now=now, expires_at=expires_at)

    def _revised_work(self, plan, *, returning=False):
        plan.validate()
        if self.binding is not None:
            self.binding.validate_revision(plan)
        blocked = plan.procedure.blocked(self.unavailable)
        if blocked and not returning:
            raise PermissionError("missing required provider for " + ", ".join(blocked))
        current = self.plan
        if returning and self.discard_completed:
            # A historical deallocation cannot be replayed or credited to
            # the replacement binding. Permit observation and exit only.
            if self.binding is not None:
                self.journal.check_capacity(4)  # approval, layout, health and exit
            return self.surface.restart(plan)
        if self.discard_completed and (not plan.order.discard or "discard" not in self.proofs):
            raise PermissionError("a completed discard cannot be removed or repeated")
        same_layout = (plan.received_layout == current.received_layout and
                       plan.received_fingerprint == current.received_fingerprint) or (
            current.received_layout is LayoutState.LABELLED and current.surface == "zero"
            and plan.received_layout is LayoutState.BLANK and "verify" in self.proofs
            and self.surface.coverage.covers("persisted", *self.surface.whole))
        expected = current.procedure.required
        if plan.order.discard and not current.order.discard:
            expected += ("discard",)
        tail = (plan.target.blocks - 1, plan.target.blocks)
        if (current.order.tail_sample and not plan.order.tail_sample
                and self.surface.samples.get(tail) != "write"):
            raise PermissionError("a submitted tail marker cannot be removed from the order")
        add_tail = plan.order.tail_sample and not current.order.tail_sample and plan.surface in ("read", None)
        if add_tail and self.discard_completed:
            raise PermissionError("no new write after final discard")
        equivalent = replace(plan.order, long_step=current.order.long_step, discard=current.order.discard,
                             tail_sample=False if add_tail else plan.order.tail_sample)
        same_work = not returning and same_layout and (
            equivalent == current.order
            and plan.surface == current.surface and plan.procedure.required == expected
            and plan.readback == current.readback and plan.stability_seconds == current.stability_seconds)
        if (self.binding is not None and plan.order.scratch and
                (not same_work or plan.order != current.order or "label" not in self.proofs)):
            lease = self.return_binding if returning else self.binding
            revised = lease.prepare_layout(plan)
            header = self.journal.history.preview
            if not header or header.scratch != revised or self.journal.history.metadata_bytes:
                raise PermissionError("a new scratch exercise needs a new witnessed allowance")
        if same_work:
            # Project the two new limits without mutating live coverage,
            # dropping disputed ranges or charging for an equivalent pass.
            fresh = copy(self.surface)
            fresh.plan = plan
            if add_tail:
                fresh.samples = dict(fresh.samples)
                fresh.samples[tail] = "write"
                fresh.confirmed_samples = fresh.confirmed_samples - {tail}
            fresh.write_budget += plan.write_limit_blocks - current.write_limit_blocks
            fresh.retry_budget += plan.retry_write_blocks - current.retry_write_blocks
        else:
            if not returning and self.surface.incidents:
                raise PermissionError("resolve outstanding stability incidents before changing workload")
            if plan.order.discard and self.discard_completed:
                raise PermissionError("discard already completed for this order")
            fresh = self.surface.restart(plan)
            if not returning and current.digest == plan.digest:
                for span in plan.procedure.samples:
                    if span in self.surface.confirmed_samples:
                        fresh.confirmed_samples.add(span)
                        fresh.samples.pop(span)
        fresh.require_funding()
        if fresh.proof == "written" and plan.full_write_blocks is not None:
            needed = self.principal_blocks + plan.target.blocks - fresh.frontier
            if needed > plan.full_write_blocks:
                raise PermissionError("principal write budget short by %d blocks" % (needed - plan.full_write_blocks))
        if self.binding is not None:
            retained = set(self.proofs) if same_work else set()
            retained.difference_update(("post", "baseline", "wear", "verify"))
            self.journal.check_capacity(plan.procedure.evidence_records(
                plan.target.blocks, plan.surface, self.transfer_blocks, remaining=fresh, retained=retained))
        return fresh

    def approve_reopen(self, preview, *, now=None, live=None):
        if (preview is None or preview is not self.reopen_preview or not self.reopening
                or preview.revision != self.control_revision or self.lost or self.active or self.possible):
            raise PermissionError("need the current reviewed change")
        if preview.expires_at is not None and (now is None or live is None):
            raise PermissionError("dated approval needs a current binding and observation time")
        now = self.clock if now is None else now
        self._check_time(now)
        if live is not None and not preview.plan.target.matches(live):
            self._lose(now)
            raise PermissionError("target or use changed before approval")
        if self._preview_expired(now):
            raise PermissionError("refresh expired approval before issuing effects")
        self._guard_reopen(now)
        revised = self._revised_work(preview.plan)
        self.clock = now
        if preview.plan.scope_digest != self.plan.scope_digest:
            same_work = revised.coverage is self.surface.coverage
            self.surface = revised
            if not same_work:
                self.content_generation += 1
                self.diagnostics = {}
                self.proofs.clear()
            else:
                self.proofs.pop("wear", None)
                self.proofs.pop("verify", None)
            self.baseline = None
            # The approved work changed. The native counter stream did not.
            if not same_work:
                self.backoff.clear()
        # Receipt means quiescent. Only an explicit new approval can
        # request a new run after an inconclusive firmware completion.
        self.diagnostics = {
            method: receipt for method, receipt in self.diagnostics.items()
            if receipt.conclusive
        }
        # Same-scope End and Reopen retain the submitted challenge digest.
        # Loss or a changed approval can never carry a correction across.
        if preview.plan.scope_digest != self.plan.scope_digest:
            self.comparison = ComparisonTrial()
        self.plan = preview.plan
        self.approval_revision += 1
        self.surface.plan = preview.plan
        self._invalidate_post()
        self.skipped.discard(preview.method)
        self.reopening = False
        self.reopen_preview = None
        self.stop = None
        self.end_without_post = False
        self.last_attempt = set()
        self.ended_gaps = set()
        self.control_revision += 1
        self._review("reapprove")

    def gaps(self):
        return self.surface.gaps()

    def _invalidate_post(self):
        # Tickets strictly increase even when the clock has not advanced.
        # Preserve interim samples in the observation history, never as proof.
        self.final_after = self.sequence
        self.proofs.pop("post", None)

    def _current_post(self):
        return self.proofs.get("post", 0) > self.final_after

    def decision(self):
        return condition(self)

    def on_resume(self, now):
        """Inspect the scheduler without closing the operator panel."""
        return self._select(now, include_panel=False)

    @staticmethod
    def _key(action):
        # A worker may shorten the end of a request. It is still the same
        # missing prefix until there is actual progress.
        if action.method in ("zero", "pattern", "read", "readback") and action.span:
            return action.method, action.span[0]
        return action.method, action.span

    def _check_time(self, now):
        if type(now) is not int or now < self.clock:
            raise ValueError("need monotonic integer seconds")

    def refresh_routes(self):
        """A scoped capability-change notification, never a retry counter."""
        self.unavailable.clear()

    def blocked_routes(self):
        """Only obligations still eligible to be revisited in this revision."""
        if not self.unavailable:
            return set()
        blocked = set(self.plan.procedure.blocked(self.unavailable)) - self.skipped
        if self.stop is not None:
            blocked.intersection_update(("flush", "clear", "activity", "verify", "post"))
        return blocked

    def retry_routes(self, due):
        """Revisit exhausted approved methods only at a settled idle boundary."""
        if (not self.approved or self.active or self.lost or self.possible
                or self.journal_failed or self.panel_open or self.effect_conflict):
            return
        blocked = self.blocked_routes().intersection(due)
        self.unavailable = {key for key in self.unavailable if key[0] not in blocked}

    def choose(self, now):
        return self._select(now, include_panel=True)

    def _select(self, now, *, include_panel):
        self._check_time(now)
        if self.closed:
            return Action("closed", "operator exited review")
        if self.active:
            return Action("settle", "await owned worker")
        if self.reopening:
            if self._preview_expired(now):
                return Action("refresh-identity-and-use", "renew the expired approval")
            return Action("approve", "review the changed scope")
        if include_panel and self.panel_open and self.stop is None:
            return Action("paused", "await operator control")
        if self.journal_failed:
            return Action("wait", "recover the off-target evidence store", wake=now + OBSERVATION_PERIOD)
        # Fallback review is eligible only when the normal agenda has
        # neither a launch nor a scheduled wake. Both use one selector.
        agendas = [schedule.work(self)]
        if (self.skipped and self.approved and not self.lost
                and not self.possible and self.stop is None):
            agendas.append(schedule.closing(self, manual=True))
        wait = None
        for agenda in agendas:
            for candidate in agenda:
                method = candidate.method
                if method in self.skipped:
                    continue
                if method == "review" and wait is not None and self.stop is None:
                    # A deferred sample may add a manual review to the
                    # same agenda as a retry of an independent observation.
                    continue
                if method not in CONTROLS:
                    route = self.plan.procedure.route(method, self.unavailable)
                    if route is None:
                        continue
                    if candidate.route != route:
                        candidate = replace(candidate, route=route)
                retry = self.backoff.get(self._key(candidate))
                due = max(retry.due if retry else 0, candidate.wake or 0)
                # Allow a different range to prove useful immediately. Once
                # consecutive reads made no progress the whole path shares
                # the clock, even as the failed interval is subdivided.
                stall = self.surface.read_stall
                if method in ("read", "readback") and stall and stall.delay > 1:
                    due = max(due, stall.due)
                if now >= due:
                    return candidate
                if wait is None or due < wait.wake:
                    wait = Action("wait", candidate.reason, wake=due)
        if wait:
            return wait
        missing = self.plan.procedure.blocked(self.unavailable)
        if missing:
            reason = "await a capability change for " + ", ".join(missing)
        elif self.surface.budget_short():
            reason = "sample write budget short by %d blocks" % self.surface.sample_deficit()
        else:
            reason = "no authorised effect, await control or new evidence"
        # A fixed transcript cannot supply a new capability. Live owners
        # retain this absolute deadline across short UI sleeps.
        return Action("wait", reason, wake=now + OBSERVATION_PERIOD, needs_input=True)

    def _defer(self, action, now, *, absent=False, split_read=False):
        key = self._key(action)
        if self.stop is Command.END and key in self.last_attempt:
            self.ended_gaps.add(key)
            self.last_attempt.remove(key)
        quiet = action.method in ("path", "monitor", "identify")
        retry = deferred(self.backoff.get(key), now,
                         self.observation_slot if quiet else None, absent=absent)
        if split_read:
            # A transport failure supplies no media attribution. Narrow only
            # the missing prefix. The healthy frontier keeps its normal size.
            lo, hi = action.span
            retry = replace(retry, read_blocks=max(1, (hi-lo)//2))
        self.backoff[key] = retry

    def request_size(self, ticket):
        """Adjust only the kernel call. Keep the approved ticket unchanged."""
        action = ticket.action
        size = self.plan.request_for(action.method, retry=ticket.retry)
        retry = self.backoff.get(self._key(action))
        if retry and retry.read_blocks:
            size = min(size, retry.read_blocks*self.plan.target.logical)
        if (action.method == "readback" and "comparison" in self.concerns
                and action.span[0] == self.surface.compare_cursor):
            # A mismatch can leave a large fetched suffix unexamined.
            # Probe one comparison batch before growing calls again.
            size = min(size, IO_BUFFER_BYTES)
        return size

    def _account(self, ticket, *, refund=False):
        if self.journal is not None:
            history = self.journal.history
            unit = self.plan.target.logical
            self.surface.write_budget = self.plan.write_limit_blocks - history.sample_bytes // unit
            self.surface.retry_budget = self.plan.retry_write_blocks - history.retry_bytes // unit
        else:
            sample, retry = charge(ticket.action.method, ticket.action.span, ticket.retry)
            self.surface.write_budget += sample if refund else -sample
            self.surface.retry_budget += retry if refund else -retry

    def _account_principal(self, ticket, effect, end=None):
        # An unknown result prevents all replanning until resolved. Only a
        # witnessed exact prefix releases the unsubmitted part for another use.
        if effect is Effect.UNKNOWN and self.journal is not None:
            if self.journal.history.write_progress is None:
                return
        elif effect not in (Effect.COMPLETE, Effect.PARTIAL, Effect.INTERRUPTED):
            return
        if ticket.action.method == "discard" and effect is Effect.COMPLETE:
            self.discard_completed = True
        if self.journal is not None:
            history = self.journal.history
            self.principal_blocks = (history.initial_write_bytes + history.interrupted_bytes) // self.plan.target.logical
        else:
            span = ticket.action.span
            if effect is Effect.PARTIAL:
                span = span[0], end
            self.principal_blocks += principal_change(ticket.action.method, span, ticket.retry)

    def _mark_possible(self, ticket):
        self.effect_ticket = ticket
        self.possible = ticket.action.span or self.surface.whole

    def _lose(self, now, ticket=None):
        # Exit is provisional until its final review retains custody.
        self.closed = False
        # A retained receipt belongs to the original observation. Keep
        # that time for the retry below, but never backdate a new custody
        # review to a point before its replacement journal was restored.
        self.clock = max(now, self._journal_restored_at)
        self.reopening = False
        self.reopen_preview = None
        self.approved = False
        self.lost = True
        self.returned = None
        self.return_binding = None
        self.actor_settled = False
        self.return_preview = None
        self.proofs.clear()
        self.diagnostics = {}
        self.surface = self.surface.restart(self.plan)
        if ticket and (ticket.action.method in MUTATIONS or ticket.action.method in FIRMWARE):
            self._mark_possible(ticket)
        self.control_revision += 1
        self._defer(Action("identify", "binding lost"), now)
        if ticket is None and self.journal_intent is None:
            self._review("custody")

    def observe_return(self, live, *, actor_settled, binding=None):
        if not self.returned or not self.returned.matches(live) or actor_settled is not True:
            raise PermissionError("return requires the observed binding and a settled actor")
        if self.binding is not None:
            self.binding.check_return(binding, live)
            binding.bind(self)
            self.return_binding = binding
        self.actor_settled = True
        self.control_revision += 1

    def _check_return(self, live):
        if self.binding is not None:
            self.binding.check_return(self.return_binding, live)

    def preview_return(self, plan):
        if (not self.lost or not self.actor_settled or self.active or self.possible
                or type(plan) is not type(self.plan) or plan.transfer or not self.returned.matches(plan.target)
                or plan.order != self.plan.order):
            raise PermissionError("return requires proven identity, reconciled effects and a current plan")
        self._check_return(plan.target)
        self.control_revision += 1
        self._revised_work(plan, returning=True)
        self.return_preview = ReopenPreview(plan, self.control_revision, None)
        return self.return_preview

    def approve_return(self, preview, live):
        if (preview is None or preview is not self.return_preview or preview.revision != self.control_revision
                or not self.lost or self.active or self.possible or not self.returned.matches(live)):
            raise PermissionError("return requires the latest preview and observed binding")
        self.return_preview = None
        self._check_return(live)
        self.surface = self._revised_work(preview.plan, returning=True)
        if self.discard_completed:
            self.review_only = True
            self.stop = Command.END
        self.content_generation += 1
        if self.binding is not None:
            self.binding = self.return_binding
        self.plan = preview.plan
        self.baseline = None
        self.unavailable.clear()
        self.backoff.clear()
        self.probe = None
        self.lost = False
        self.returned = None
        self.return_binding = None
        self.actor_settled = False
        self.return_preview = None
        self.approved = True
        self.approval_revision += 1
        self.comparison = ComparisonTrial()
        self.control_revision += 1
        self._review("approve-return")

    def _resolve_record(self, receipt, intent, *, conflict=False):
        if self.journal is None:
            return
        span = None
        claim = receipt.effect.value if conflict and METHODS[intent.method].effect == "write" else None
        if not conflict or claim:
            if receipt.effect is Effect.COMPLETE:
                span = intent.span
            elif receipt.effect is Effect.PARTIAL:
                span = intent.span[0], receipt.prefix_end * self.plan.target.logical
        checked = False
        if not conflict and intent.method == "label" and receipt.effect is Effect.COMPLETE and self.binding:
            child = self.journal.history.last_child
            if child and child.deferred:
                if self.binding.child_receipt(receipt.ticket) != replace(child, checked=True, deferred=False):
                    raise PermissionError("missing independent filesystem check")
                checked = True
        resolution = Resolution(intent, "conflict" if conflict else receipt.effect.value, span,
                                hashlib.sha256(receipt.witness.encode("utf-8", "surrogatepass")).hexdigest(),
                                checked_child=checked, claim=claim)
        try:
            self.journal_witness = self.journal.resolution(resolution)
        except (ValueError, OSError):
            self.journal_failed = True
            self.unsynced_resolution = receipt
            self._unsynced_conflict = conflict
            raise
        self.unsynced_resolution = None
        self._unsynced_conflict = False

    def _check_data_scope(self, method):
        # A synced record describes the original attachment. Its credit
        # and next action require custody through the end of the wait.
        spec = METHODS.get(method)
        if (self.binding is not None and not self.lost and spec is not None
                and (spec.unit == "blocks" or method == "verify")):
            try:
                self.binding.check(self.plan.target)
            except (OSError, ValueError):
                self._lose(self.clock)
                return False
        return True

    @staticmethod
    def _check_receipt_shape(receipt, ticket):
        if (receipt.worker_settled is not True or type(receipt.effect) is not Effect
                or receipt.effect is Effect.INTERRUPTED
                or type(receipt.witness) is not str or not receipt.witness.strip()):
            raise PermissionError("invalid effect receipt")
        if receipt.effect is Effect.PARTIAL:
            action = ticket.action
            if not action.span or not partial_prefix(action.method, action.span, receipt.prefix_end):
                raise PermissionError("partial receipt requires an exact principal write prefix")
        elif receipt.prefix_end is not None:
            raise PermissionError("unexpected partial range")

    def _dispute_resolution(self, ticket):
        self._mark_possible(ticket)
        self.effect_conflict = self.possible
        method = ticket.action.method
        if METHODS[method].effect == "write":
            # A late contradiction cannot erase a charge or leave the
            # disputed bytes eligible for kernel partition removal.
            self.surface.coverage.record("uncertain-write", *self.possible)
            if method == "write":
                self.surface.confirmed_samples.discard(self.possible)
                self.surface.samples[self.possible] = "write"
            for proof in (method, "flush", "readback", "verify"):
                self.proofs.pop(proof, None)
        self._invalidate_post()

    def resolve_effect(self, receipt):
        if self.closed or self.journal_failed or self.effect_conflict or type(receipt) is not EffectReceipt:
            raise PermissionError("cannot resolve an effect in this state")
        if self.last_resolution:
            prior, intent = self.last_resolution
            if receipt.ticket is prior.ticket and prior.target.matches(receipt.target):
                self._check_receipt_shape(receipt, prior.ticket)
                if receipt == prior:
                    if self.lost or not self._check_data_scope(prior.ticket.action.method):
                        raise PermissionError("original attachment no longer held")
                    return True
                if receipt.effect is not Effect.UNKNOWN and (
                        receipt.effect, receipt.prefix_end) != (prior.effect, prior.prefix_end):
                    self._resolve_record(receipt, intent, conflict=True)
                    self._dispute_resolution(prior.ticket)
                raise PermissionError("receipt differs from the settled witness")
        bound = self.returned if self.lost and self.actor_settled else self.plan.target
        if (self.active or not self.possible
                or (self.lost and not self.actor_settled)
                or not bound or not bound.matches(receipt.target)
                or receipt.ticket is not self.effect_ticket):
            raise PermissionError("effect receipt does not match the unresolved operation")
        ticket = self.effect_ticket
        self._check_receipt_shape(receipt, ticket)
        if receipt.effect is Effect.PARTIAL:
            lo = self.possible[0]
            if ticket.action.method != self.plan.surface or self.surface.proof != "written":
                raise PermissionError("partial receipt requires an exact principal write prefix")
        if receipt.effect is Effect.UNKNOWN:
            return False
        if self.lost:
            self._check_return(receipt.target)
        if self.binding is not None:
            self.binding.check_effect(ticket, receipt.effect.value)
        if not self._check_data_scope(ticket.action.method):
            raise PermissionError("opened scope changed before write resolution")
        if self.binding is not None and ticket.action.method in ("label", "clear"):
            if receipt.effect is Effect.ABSENT and self.binding.metadata_bytes(ticket):
                raise PermissionError("confirmed metadata contradicts absence")
            if receipt.effect is Effect.COMPLETE:
                try:
                    self.binding.check_layout(receipt.target, ticket, reconcile=True)
                except PermissionError:
                    if self.binding.layout_conflict(ticket):
                        self._resolve_record(receipt, self.journal_intent, conflict=True)
                        self.effect_conflict = self.possible
                        self._invalidate_post()
                    raise
        self._resolve_record(receipt, self.journal_intent)
        self._account_principal(ticket, receipt.effect, receipt.prefix_end)
        # Resolution is durable. A change during sync preserves the charge
        # but converts the following review to custody loss.
        self._check_data_scope(ticket.action.method)
        self.last_resolution = receipt, self.journal_intent
        self.journal_intent = None
        if receipt.effect is Effect.ABSENT:
            self._account(ticket, refund=True)
            disputed = self.concerns.get("unattributed-write")
            if disputed and disputed.first_ticket == disputed.latest_ticket == ticket.sequence:
                self.resolutions["unattributed-write"] = disputed, receipt
                del self.concerns["unattributed-write"]
        if not self.lost:
            if receipt.effect is Effect.ABSENT:
                self._defer(ticket.action, self.clock, absent=True)
            else:
                self.backoff.pop(self._key(ticket.action), None)
            if receipt.effect is Effect.COMPLETE:
                if ticket.action.method == "write":
                    self.surface.invalidate_sample(ticket.action.span)
                    if not self.surface.readback:
                        self.proofs.pop("readback", None)
                if ticket.action.method in (self.plan.surface, "write"):
                    self.surface.accept(ticket.action, Report(receipt.target, "ok"), self.clock)
                self.proofs[ticket.action.method] = ticket.sequence
            elif receipt.effect is Effect.PARTIAL:
                # The witness establishes that everything after this prefix
                # was untouched, so that suffix can become eligible again.
                confirmed = replace(ticket.action, span=(lo, receipt.prefix_end))
                self.surface.accept(confirmed, Report(receipt.target, "ok"), self.clock)
        elif receipt.effect is not Effect.ABSENT:
            # Lost custody requires a new continuous observation. Keep
            # witnessed effects as history, without carrying forward credit.
            self.proofs.clear()
        self.effect_ticket = None
        self.possible = None
        self.control_revision += 1
        self._review("resolve", receipt.effect.value)
        return True

    def reconcile(self, live, *, settled, absent):
        """The earlier offline adapter can certify absence only."""
        if self.lost or absent is not True or not self.effect_ticket:
            raise PermissionError("effect, worker or binding remains uncertain")
        self.resolve_effect(EffectReceipt(self.effect_ticket, live, settled, Effect.ABSENT,
                                          "offline absence observation"))

    def recover_journal(self, replacement, records, live, now, *, source=None):
        """Continue an existing approval after reproducing its synced history."""
        self._check_time(now)
        # A returned attachment can finish recording its witnessed outcome.
        # It never acquires the former approval by replacing storage.
        custody_only = self.lost and self.pending_review is not None and self.pending_review.method == "custody"
        if self.denied is not None or custody_only:
            # Recording a refusal or loss of custody grants no authority.
            bound = self.plan.target
        elif self.lost:
            bound = self.returned if self.actor_settled and self.unsynced_resolution else None
        else:
            bound = self.plan.target if self.approved else None
        if (self.journal is None or replacement is self.journal or not self.journal_failed
                or self.closed or bound is None or not bound.matches(live)
                or (self.active is not None and self.unsynced_receipt is None)):
            raise PermissionError("journal recovery requires the original live session and target")

        def check_binding():
            if (self._recovery_changed or self.binding is None or custody_only
                    or (self.denied is not None and self.lost)):
                return
            try:
                if self.lost:
                    self._check_return(live)
                else:
                    self.binding.check(live)
            except (OSError, ValueError):
                # The replacement itself may fail. No later attempt can
                # restore the continuity that was just lost.
                self._recovery_changed = True

        check_binding()
        if source is not None:
            if records is not None:
                raise ValueError("choose one source for the acknowledged prefix")
            witness = replacement.restore_from(source, self.journal_witness)
        else:
            witness = replacement.restore_prefix(records, self.journal_witness)
        check_binding()
        self.journal = replacement
        self.journal_witness = witness
        self._journal_restored_at = now
        self.journal_failed = False
        self.control_revision += 1
        if self._unsynced_conflict:
            # The receipt was already adjudicated. Replaying it as a new
            # claim would reject it again before custody recovery finishes.
            receipt = self.unsynced_resolution
            self._resolve_record(receipt, replacement.history.last, conflict=True)
            self._dispute_resolution(receipt.ticket)
        if self._recovery_changed:
            receipt = self.unsynced_resolution
            if receipt is not None:
                # A pending layout decision can no longer confirm either
                # absence or completion. Retain its charges and the dispute.
                history = replacement.history
                if history.permits_conflict():
                    self._resolve_record(receipt, history.last, conflict=True)
                    self._dispute_resolution(receipt.ticket)
                self.unsynced_resolution = None
            self.pending_review = None
            self._recovery_changed = False
            if self.unsynced_receipt is None:
                self._lose(now)
            else:
                ticket, _, observed_at = self.unsynced_receipt
                self.unsynced_receipt = ticket, Report(None, "lost"), observed_at
        elif self.pending_review is not None:
            if custody_only:
                self.clock = now
                self._review("custody")
            else:
                self._commit_review(self.pending_review)
        if self.denied is not None:
            self._record_denial()
        if self.unsynced_receipt is not None:
            self.settle(*self.unsynced_receipt)
        if self.unsynced_resolution is not None:
            self.resolve_effect(self.unsynced_resolution)
        self.clock = now
        # A failed intent or an unresolved outcome can have no review row.
        self._withdraw_detached_journal(now)

    def _record_intent(self, ticket):
        if self.journal is None or (ticket.action.method not in MUTATIONS
                                    and ticket.action.method not in FIRMWARE):
            return
        target = self.plan.target
        lo, hi = ticket.action.span or self.surface.whole
        identity = identity_digest(target.identity)
        intent = Intent(self.session_id, self.plan.scope_digest, identity, target.instance,
                        ticket.sequence, ticket.action.method, (lo * target.logical, hi * target.logical),
                        target.logical, self.approval_revision, ticket.action.route, ticket.retry)
        try:
            self.journal_witness = self.journal.intent(intent)
        except (OSError, ValueError):
            self.journal_failed = True
            raise
        self.journal_intent = intent
        self.last_resolution = None
        if intent.method in FIRMWARE and self.checkpoint_handoff is not None:
            self.checkpoint_handoff(intent.method)

    def _classify(self, ticket, report):
        """One interpretation for recording, reconciliation and live credit."""
        action = ticket.action
        if action.method in FIRMWARE:
            # settle() permits only a bound quiescent receipt or loss here.
            if report.result == "ok" and self.plan.target.matches(report.target):
                return Effect.COMPLETE
            return Effect.UNKNOWN
        if action.method not in MUTATIONS:
            return None
        if (type(report) is not Report or not self.plan.target.matches(report.target)
                or type(report.result) is not str or report.self_test is not None
                or (report.captured_for is not None and report.captured_for is not ticket)):
            return Effect.UNKNOWN
        if (report.result == "interrupted-write" and report.captured_for is ticket
                and action.method == self.plan.surface and action.method in ("zero", "pattern")
                and self._valid_hole(action, report.hole)
                and (not ticket.retry or report.hole == action.span)
                and report.unsubmitted is None and report.health is None and report.counters is None
                and self.binding is not None and self.binding.direct_outcome(ticket, report)):
            if ticket.retry and action.span == self.surface.challenge:
                # The device may have changed. Keep the debit and uncertainty,
                # never feed a spent local challenge back to principal recovery.
                return Effect.UNKNOWN
            return Effect.INTERRUPTED
        if report.hole is None and report.unsubmitted is None:
            if report.result == "ok":
                return Effect.COMPLETE
            if report.result == "busy" or (
                    action.method == "label" and report.result == "unavailable-no-effect"):
                return Effect.ABSENT
        if (report.result == "fault" and action.method in ("zero", "pattern")
                and type(report.unsubmitted) is str and report.unsubmitted.strip()
                and self._valid_hole(action, report.hole)):
            return Effect.PARTIAL if report.hole[0] > action.span[0] else Effect.ABSENT
        return Effect.UNKNOWN

    def _record_settlement(self, ticket, report, effect):
        if self.journal is None or effect is None:
            return
        intent = self.journal_intent
        if intent is None or intent.ticket != ticket.sequence or intent.method != ticket.action.method:
            raise ValueError("outcome must belong to the dispatched intent")
        span = failed_from = None
        if effect is Effect.INTERRUPTED:
            failed_from, end = (block*self.plan.target.logical for block in report.hole)
            span = intent.span[0], end
        elif effect is Effect.COMPLETE:
            span = intent.span
        elif effect is Effect.PARTIAL:
            span = intent.span[0], report.hole[0] * self.plan.target.logical
        try:
            cut = effect is Effect.ABSENT and report.result == "fault"
            metadata = self.binding.metadata_bytes(ticket) if self.binding is not None else 0
            native = None
            if self.binding and intent.method in FIRMWARE and effect is Effect.UNKNOWN:
                native = self.binding.native_digest()
            pending = child = front_prefix = progress = None
            if self.binding is not None and effect is Effect.UNKNOWN and intent.method in ("zero", "pattern"):
                progress = self.binding.write_progress(ticket, lost=report.result == "lost")
            conflict = False
            if self.binding is not None and intent.method in ("label", "clear"):
                conflict = self.binding.layout_conflict(ticket)
                child = self.binding.child_receipt(ticket)
                front_prefix = self.binding.front_read_prefix(ticket)
                pending = self.binding.pending_metadata(ticket)
            self.journal_witness = self.journal.settlement(
                Settlement(intent, effect.value, span, cut, metadata, failed_from, native,
                           pending_metadata=pending, child=child, layout_conflict=conflict,
                           front_read_prefix=front_prefix, write_progress=progress))
            if conflict:
                self.effect_conflict = ticket.action.span or self.surface.whole
        except (OSError, ValueError):
            self.journal_failed = True
            raise
        if effect is not Effect.UNKNOWN:
            self.journal_intent = None
        if self.checkpoint_handoff is not None and (intent.method in FIRMWARE or intent.method in DATA_WRITES):
            self.checkpoint_handoff(intent.method)

    def _record_denial(self):
        try:
            self.journal_witness = self.journal.settlement(Settlement(self.denied, "absent"))
        except (OSError, ValueError):
            self.journal_failed = True
            raise
        self._account(None, refund=True)
        self.journal_intent = self.denied = None
        if self.lost:
            # The intent blocked the original loss review. Record it once
            # the absence is durable, including after journal recovery.
            self._review("custody")

    def _retire_unissued(self, ticket):
        self._check_ticket(ticket)
        owner = self._diagnostic
        if (self._diagnostic_result is not None
                or (owner and (owner.ticket is not ticket or owner.submitted))):
            raise PermissionError("cannot withdraw a submitted or stale diagnostic")
        self._diagnostic = None
        self.active = None
        self.actor = Actor.IDLE

    def _cancel_unissued(self, ticket, now, *, observed=False):
        """A cancelled intent has no effect. Never retract a submitted command."""
        self._check_ticket(ticket)
        self._check_time(now)
        owner = self._diagnostic
        if (self._receiver is not None or (self.worker_sequence >= ticket.sequence and not owner)
                or (owner and not observed) or (observed and ticket.action.method not in FIRMWARE)):
            raise PermissionError("cannot cancel a claimed or submitted effect")
        self._retire_unissued(ticket)
        self.control_revision += 1
        self.actor_revision = self.control_revision
        if self.journal_intent is not None:
            self.denied = self.journal_intent
            self._record_denial()
        else:
            self._account(ticket, refund=True)
        action = ticket.action
        self._defer(action, now, absent=True)
        self._review(action.method, "cancelled" if observed else "busy", span=action.span)

    def _deny_dispatch(self, ticket, now):
        self._retire_unissued(ticket)
        self._lose_before_issue(now)

    def _lose_before_issue(self, now):
        # Either the launch gate failed before there was a ticket to issue,
        # or the exact active ticket was retired without submission. Only
        # the durable intent supplies the number for an absence record.
        if self.active is not None or self.effect_ticket is not None:
            raise PermissionError("cannot deny an outstanding operation")
        self._lose(now)
        if self.journal_intent is not None:
            self.sequence = self.journal_intent.ticket
            self.denied = self.journal_intent
            self._record_denial()

    def check_pending_intent(self, ticket):
        """Recheck after submission too, without inferring no effect."""
        if self.binding is not None and (ticket.action.method in MUTATIONS
                                         or ticket.action.method in FIRMWARE):
            self.journal.check_intent(self.journal_intent, self.journal_witness)

    def confirm_checkpoint(self, ticket):
        """Recheck the retained receipt before a new effect, never while draining one."""
        self._check_ticket(ticket)
        if self.checkpoint_handoff is not None and not self.checkpoint_handoff("confirm"):
            raise PermissionError("the independent checkpoint changed before submission")

    def _before_submission(self, ticket):
        try:
            self.check_pending_intent(ticket)
        except (ValueError, OSError):
            # The gate is still closed. Freeze the charge until exact-prefix
            # recovery can append an absence. The drive has not disappeared.
            self.denied = self.journal_intent
            self.journal_failed = True
            self.sequence = ticket.sequence
            self._receiver = self.active = None
            self.actor = Actor.IDLE
            self.control_revision += 1
            self.actor_revision = self.control_revision
            raise

    def _check_dispatch(self, ticket, now):
        if self.binding is None or ticket.action.method == "identify":
            return
        if (ticket.action.method in DATA_WRITES and self.checkpoint_handoff is not None
                and not self.checkpoint_handoff(ticket.action.method)):
            self._lose_before_issue(now)
            raise DispatchWithdrawn("write intent could not be retained independently")
        self._before_submission(ticket)
        # Called after any intent sync and reservation, before handing out
        # a worker ticket. Even a failed second check consumes its number.
        try:
            self.binding.check(self.plan.target)
        except (OSError, ValueError) as exc:
            self._lose_before_issue(now)
            raise DispatchWithdrawn("dispatch binding is no longer valid") from exc

    def submission_cancelled(self, ticket):
        self._check_ticket(ticket)
        return (ticket.action.method != "clear" and self._cancelled is not None
                and self._cancelled())

    def file_submission_ready(self, ticket):
        """Called by the claimed file worker just before its first write."""
        if self.submission_cancelled(ticket) or self.worker_sequence != ticket.sequence:
            return False
        if self.actor is Actor.RESUME_REQUESTED:
            self.observe_resumed(ticket, self.actor_revision)
        return self.actor is Actor.RUNNING and self.approved and not self.lost and not self.journal_failed

    def launch(self, action, live, now, *, limit=None, cancelled=None):
        if (type(action) is not Action or type(action.method) is not str or type(action.route) is not str
                or type(action.reason) is not str or (action.wake is not None and type(action.wake) is not int)
                or (action.span is not None and (type(action.span) is not tuple or len(action.span) != 2
                    or any(type(x) is not int for x in action.span)))
                or action.method in CONTROLS or action != self.choose(now)):
            raise PermissionError("outside current dispatch")
        if action.method != "identify" and not self.plan.target.matches(live):
            self._lose(now)
            raise PermissionError("target changed")
        if action.method in (self.plan.surface, "readback") and self.transfer_blocks is not None:
            normal = min(self.transfer_blocks, action.span[1]-action.span[0])
            if limit is not None and (type(limit) is not int or limit != normal):
                raise PermissionError("transfer window differs from the admitted record budget")
            limit = normal
        if limit is not None:
            if (action.method not in (self.plan.surface, "readback") or type(limit) is not int
                    or not 0 < limit <= action.span[1] - action.span[0]):
                raise ValueError("invalid surface checkpoint")
            start = action.span[0]
            remaining = action.span[1] - start
            if self.binding is not None and limit < remaining and self.transfer_blocks is None:
                # A caller may subdivide a nominally whole request. Recheck
                # the resulting number of reviews before granting this slice.
                # Readback has no effect intent or subsequent barrier.
                windows = (remaining + limit - 1)//limit
                records = windows*(3 if action.method in MUTATIONS else 1)
                self.journal.check_capacity(records + 4)
            action = replace(action, span=(start, start + limit))
        retry = action.method in ("zero", "pattern") and action.span[0] in self.surface.deferred
        if retry and self.transfer_blocks is not None:
            # Fence and read back each correction independently. A subsequent
            # EIO can never swallow an earlier, already verified prefix.
            blocks = self.plan.request_for(action.method, retry=True) // self.plan.target.logical
            lo, hi = action.span
            action = replace(action, span=(lo, min(hi, lo+blocks)))
        ticket = Ticket(self.sequence + 1, action, retry)
        if action.method == "discard" and self.discard_completed:
            raise PermissionError("discard has already completed")
        self._record_intent(ticket)
        self._account(ticket)
        self._check_dispatch(ticket, now)
        self.clock = now
        self.sequence += 1
        self.attempts[action.method] += 1
        self.active = ticket
        self.launched = now
        if action.method in (self.plan.surface, "readback"):
            self.surface.started.setdefault(action.method, now)
        self.actor = Actor.RUNNING
        self.control_revision += 1
        self.actor_revision = self.control_revision
        self.last_progress = None
        self._cancelled = cancelled
        if (action.method in MUTATIONS | FIRMWARE and self.submission_cancelled(ticket)):
            # The intent may have reached disk. Nothing has been handed to
            # the provider. Preserve cleanup, but withhold other new effects.
            self._cancel_unissued(ticket, now)
            return None
        if action.method in MUTATIONS or action.method in ("readback", "compare", "flush",
                                                           "stability") or action.method in FIRMWARE:
            self._invalidate_post()
        if action.method in MUTATIONS:
            self.comparison = ComparisonTrial()
            self.proofs.pop("verify", None)
            if action.method == "write":
                self.proofs.pop("wear", None)
        return self.active

    def _check_ticket(self, ticket):
        if not self.active or self.active is not ticket:
            raise ValueError("stale or unrelated completion")

    def observe_worker_time(self, ticket, now):
        """A waiting turn advances time even when it produces no receipt."""
        self._check_ticket(ticket)
        self._check_time(now)
        self.clock = now

    def claim_worker(self, ticket):
        """Consume one actual execution right, even across worker replacement."""
        self._check_ticket(ticket)
        if (self.binding is None or self.journal_failed or self.actor is not Actor.RUNNING
                or self.worker_sequence >= ticket.sequence or not self.approved or self.lost):
            raise PermissionError("no unclaimed running ticket")
        self.worker_sequence = ticket.sequence
        self._before_submission(ticket)
        try:
            self.binding.check(self.plan.target)
        except (ValueError, OSError) as exc:
            self._deny_dispatch(ticket, self.clock)
            raise DispatchWithdrawn("scope changed before worker dispatch") from exc
        self.binding.claim(ticket)

    def claim_supervised_io(self, ticket):
        self._check_ticket(ticket)
        if (ticket.action.method not in ("read", "readback", "write", "zero", "pattern")
                or (ticket.action.method not in ("read", "readback") and (self.journal_intent is None
                    or self.journal_intent.ticket != ticket.sequence
                    or self.journal_intent.method != ticket.action.method))):
            raise PermissionError("expected a read or a witnessed byte mutation")
        self.claim_worker(ticket)
        self._receiver = object()
        return self._receiver

    def check_supervised_gate(self, receiver, ticket):
        """A ticket can be cancelled during helper setup, before any submission."""
        self._check_ticket(ticket)
        if (self._receiver is None or receiver is not self._receiver
                or self.worker_sequence != ticket.sequence or self.actor is not Actor.RUNNING
                or not self.approved or self.lost or self.journal_failed):
            raise PermissionError("this worker no longer has permission to start")
        self._before_submission(ticket)

    def complete_supervised_io(self, receiver, ticket, result, now, *, content=None, discrepancy=None):
        self._check_ticket(ticket)
        self._check_time(now)
        method = ticket.action.method
        if (self._receiver is None or receiver is not self._receiver or type(result) is not str
                or result not in ("unknown", "ok", "lost", "not-started", "gate-lost")
                or (method != "read" and result == "ok" and
                    (type(content) is not Content or not content.valid(method == "readback")))
                or ((method == "read" or result != "ok") and content is not None)
                or (discrepancy is not None and (method != "readback" or result != "ok"
                    or not self._valid_hole(ticket.action, discrepancy) or content.actual == content.expected))):
            raise PermissionError("need the original owner and a settled observation")
        self._receiver = None
        if result == "gate-lost":
            self._deny_dispatch(ticket, now)
            return
        # The supervisor never received a launch gate. This is the only
        # submission failure that can refund the reserved span here.
        if result == "not-started":
            result = "busy"
        report = Report(self.plan.target, "mismatch" if discrepancy else result, captured_for=ticket,
                        content=content, hole=discrepancy)
        self.settle(ticket, self.binding.witnessed(ticket, report), now)

    def progress(self, ticket, byte_count):
        self._check_ticket(ticket)
        self.last_progress = byte_count

    def _retain(self, reason, reading, prior=None):
        witness = self.concerns.get(reason)
        if witness is None:
            self.concerns[reason] = Concern(reading, self.sequence, reading, self.sequence, prior)
        else:
            witness.latest = reading
            witness.latest_ticket = self.sequence
            witness.count += 1

    def _bind_observations(self, scope, domain, unit, protocol):
        # Rebuilding a decoder cannot silently replace a route mid-approval.
        if self._native_scope is None or self._native_scope[0] != scope:
            self._native_scope = scope, domain, unit, protocol

    def _scsi_scope(self, lun):
        if self._native_scope is None:
            return True
        scope, _, unit, protocol = self._native_scope
        return (scope == self.evidence_scope and unit == lun
                and protocol in ("sas", "scsi", "fc"))

    def _accept_capture(self, point):
        """Capture identity survives a channel restart or policy amendment."""
        prior = self.last_observation
        if (point.raw_id in self.native_samples or
                (prior and (point.sequence <= prior.sequence or point.started < prior.ended))):
            return False
        self.last_observation = point
        self.native_samples.add(point.raw_id)
        return True

    def refuse_diagnostic_start(self, ticket, now):
        """Revoke an unclaimed firmware dispatch when prior activity is unresolved."""
        self._check_ticket(ticket)
        self._check_time(now)
        if (ticket.action.method not in FIRMWARE or self.binding is None
                or self._diagnostic is not None or self.worker_sequence >= ticket.sequence
                or self.journal_failed or self.journal_intent is None):
            raise PermissionError("only an unclaimed firmware start can be refused")
        self._deny_dispatch(ticket, now)

    def _register_diagnostic(self, ticket, owner):
        self._check_ticket(ticket)
        if ticket.action.method not in FIRMWARE or self._diagnostic is not None:
            raise PermissionError("diagnostic already owned or not ordered")
        if self.binding is not None:
            self.claim_worker(ticket)
        self._diagnostic = owner

    def _diagnostic_reply(self, owner, response, now):
        if owner is not self._diagnostic or self._diagnostic_result is not None:
            raise PermissionError("different or completed diagnostic")
        self._diagnostic_result = response, now
        return response

    def _observe_wear(self, reading):
        if reading.source is not None and reading.used_percent() is not None:
            prior = self.previous.get("wear")
            if prior and prior.source != reading.source:
                self._retain("wear-source-changed", reading, prior)
            if prior and reading.used_percent() < prior.used_percent():
                self._retain("wear-regression", reading, prior)
            self.previous["wear"] = reading

    def _observe_counters(self, reading):
        self._observe_wear(reading)
        # Inspection belongs to ticket zero. Retain usable fields even if the
        # other counter is missing. No assumption about resets or wraparound.
        for name in ("media_errors", "non_medium"):
            value = getattr(reading, name)
            if not _counter(value):
                continue
            if name in self.previous:
                prior = self.previous[name]
                last = getattr(prior, name)
                if value < last:
                    self._retain("counter-regression", reading, prior)
                elif value > last and self.baseline is None:
                    self._retain("pre-baseline-change", reading, prior)
            self.previous[name] = reading

    def _uncertain(self, reading):
        """An ambiguous reply cannot certify growth or clear a contradiction."""
        if not isinstance(reading, Health):
            return
        if reading.advisory not in (None, "temperature"):
            self._retain("native-warning", reading)
        self._observe_wear(reading)
        self._early_wear(reading, "uncertain-health")
        for name in ("media_errors", "non_medium"):
            value = getattr(reading, name)
            prior = self.previous.get(name)
            if _counter(value) and value != getattr(prior, name, 0):
                self._retain("uncertain-health", reading, prior)
                return

    def _early_wear(self, reading, reason="early-wear"):
        if self.plan.target.media != "ssd":
            return
        level = self.plan.wear_band(reading)
        if (level in ("reject", "exhausted") or
                (_counter(reading.spare) and reading.spare < self.plan.spare_min) or
                (level == "unknown" and (reading.life_left is not None or reading.life_used is not None))):
            self._retain(reason, reading)

    def _health(self, method, reading, counters=None):
        if not isinstance(reading, Health):
            return False
        if self.baseline is not None and self.baseline.source != reading.source:
            self._uncertain(reading)
            return False
        self._observe_counters(reading)
        if method not in ("wear", "post"):
            self._early_wear(reading)
        valid_medium = _counter(reading.media_errors)
        valid_other = _counter(reading.non_medium)
        complete = valid_medium and valid_other
        tracked = self.trend.original is not None
        if counters is not None:
            if (not self.session_id or (self.baseline and not tracked)
                    or not self.trend.accepts(counters, reading.media_errors, self.plan.target,
                                              self.evidence_scope, self.launched, self.clock)):
                self._retain("unmatched-counter", reading)
                return False
            self.counter_link = CounterLink.from_sample(counters)
            for concern in self.trend.observe(counters):
                self._retain(concern, reading, self.baseline)
        elif tracked:
            # Insist on the same native stream for a closing claim. A scalar
            # from a fallback cannot silently change counter domains.
            self._uncertain(reading)
            return False
        if self.baseline is None:
            if not complete:
                return False
            self.baseline = reading
        if counters is None and valid_medium and reading.media_errors > self.baseline.media_errors:
            self._retain("media-growth", reading, self.baseline)
        before = self.counter_change[1] if self.counter_change else self.baseline.non_medium
        if valid_other and reading.non_medium != before:
            # Backoff can allow another health observation before a path
            # investigation succeeds. Never discard the unexplained prefix.
            start = self.counter_change[0] if self.unresolved_path else before
            self.counter_change = start, reading.non_medium
            self.unresolved_path = True
        if method in ("wear", "post") and "wear" in self.plan.procedure.required:
            self.wear_level = self.plan.wear_band(reading)
            if self.wear_level == "unknown":
                complete = False
                if reading.life_used is not None or reading.life_left is not None:
                    self._retain("uncertain-health", reading)
            elif self.wear_level in ("reject", "exhausted"):
                self.failures.setdefault("life", self.sequence)
            if not _counter(reading.spare) or reading.spare > 100:
                complete = False
            elif reading.spare < self.plan.spare_min:
                self.failures.setdefault("spare", self.sequence)
        return complete

    def settle(self, ticket, report, now):
        self._check_ticket(ticket)
        if self._receiver is not None:
            raise PermissionError("wait for complete worker custody evidence")
        if type(report) is not Report:
            raise ValueError("expected a typed worker receipt")
        self._check_time(now)
        if self.binding is not None:
            self.binding.check_report(ticket, report)
            if report.result == "busy" and self.binding.refused_before_loss(ticket, report):
                self._deny_dispatch(ticket, now)
                return
        if report.result != "lost":
            if (report.self_test is not None and
                    (self._diagnostic is not None or self._native_scope is not None)):
                if (self._diagnostic_result is None or self._diagnostic_result[0] is not report
                        or now < self._diagnostic_result[1]):
                    raise PermissionError("need the owning diagnostic's current quiescence receipt")
            native = self._native_receipt
            if self._native_scope and ticket.action.method in HEALTH | {"activity"} and native is None:
                report = Report(self.plan.target, "stale", captured_for=ticket)
            if native is not None and native[0] is ticket and (native[1] is not report or now < native[2]):
                raise PermissionError("changed or premature native health receipt")
        if (report.captured_for is not None and report.captured_for is not ticket
                and ticket.action.method not in MUTATIONS and ticket.action.method not in HEALTH
                and self.plan.target.matches(report.target) and report.result != "lost"):
            report = Report(report.target, "stale")
        if (ticket.action.method in HEALTH and type(report.health) is Health
                and report.result != "lost" and self.plan.target.matches(report.target)):
            sample = report.health
            if sample.source is not None or sample.observation is not None:
                if (self._native_receipt is None or self._native_receipt[0] is not ticket
                        or self._native_receipt[1] is not report or report.captured_for is not ticket
                        or type(sample.source) is not str or not sample.source
                        or type(sample.observation) is not str or len(sample.observation) != 64
                        or any(c not in "0123456789abcdef" for c in sample.observation)):
                    report = Report(report.target, "stale")
                else:
                    if sample.advisory not in (None, "temperature"):
                        report = replace(report, result="unknown")
        # Only an explicitly proved partial write can carry an unsubmitted
        # residue. Do this before both live settlement and the recorded review.
        # A contradictory firmware receipt cannot prove quiescence.
        method = ticket.action.method
        bounded_read = (report.captured_for is ticket
                        and (method == self.plan.surface == "read" or method == "readback")
                        and self._valid_hole(ticket.action, report.hole)
                        and report.health is None and report.counters is None)
        scoped_mismatch = (bounded_read and self.binding is not None
                           and method == "readback" and report.result == "mismatch"
                           and type(report.content) is Content and report.content.actual != report.content.expected)
        if report.result in ("interrupted-read", "cancelled-read") and not (
                bounded_read and self.transfer_blocks is not None and report.content is None
                and (report.result != "cancelled-read" or (
                    self.actor is Actor.DRAINING and report.hole[1] == ticket.action.span[1]
                    and self.binding is not None and self.binding.direct_outcome(ticket, report)))):
            report = Report(report.target, "unknown")
        if method not in MUTATIONS and report.result != "lost" and (
                report.unsubmitted is not None
                or (report.self_test is not None and method not in FIRMWARE)
                or (report.hole is not None and not (
                    scoped_mismatch or report.result in ("interrupted-read", "cancelled-read")
                    or (method == "read" and report.result in ("fault", "medium")
                        and self._valid_hole(ticket.action, report.hole))))):
            report = Report(report.target, "unknown", report.health, captured_for=report.captured_for,
                            counters=report.counters)
        if report.content is not None:
            checking = ticket.action.method in ("compare", "readback", "stability")
            data = report.content
            if (type(data) is not Content or report.captured_for is not ticket
                    or not data.valid(checking) or (report.hole is not None and not scoped_mismatch)
                    or report.health is not None or report.counters is not None
                    or (not checking and ticket.action.method not in ("write", "pattern", "zero"))
                    or report.result not in ("ok", "mismatch")
                    or (not checking and report.result != "ok")):
                report = Report(report.target, "lost" if report.result == "lost" else "unknown")
            elif checking and data.actual != data.expected:
                report = replace(report, result="mismatch")
        # Preserve the original settlement. Only an acknowledged drain
        # with a witnessed, never submitted suffix is a clean cancellation.
        cancelled_write = (method in ("zero", "pattern") and report.result == "fault"
                           and self.actor is Actor.DRAINING and report.captured_for is ticket
                           and report.unsubmitted == "cancelled-before-next-request"
                           and self._classify(ticket, report) is Effect.PARTIAL
                           and report.hole[1] == ticket.action.span[1]
                           and self.binding is not None and self.binding.direct_outcome(ticket, report))
        self.counter_link = None
        self._settle(ticket, report, now)
        if self.active is None:
            self._native_receipt = None
            self._diagnostic = self._diagnostic_result = None
            # The settlement write may itself have outlived the binding.
            # Publish only the loss review in that case.
            if METHODS[method].effect == "write" and not self._check_data_scope(method):
                return
            result = report.result
            if type(result) is not str or len(result) > 64 or not result.isascii() or not result.replace("-", "").isalnum():
                result = "unrecognised"
            settled = self.diagnostics.get(ticket.action.method)
            if settled is not None and settled.ticket is ticket:
                result = settled.outcome.value
            if cancelled_write and not self.possible and not self.lost:
                result = "cancelled-write"
            extent = report.hole if result in ("interrupted-write","cancelled-write") and not self.possible else ticket.action.span
            self._review(ticket.action.method, result, span=extent, health=report.health,
                         counter=self.counter_link, content=report.content,
                         read_hole=report.hole if (method == "read" and result in ("fault", "medium")
                             or result in ("interrupted-read", "cancelled-read") or scoped_mismatch and result == "mismatch") else None)

    def _can_recheck(self, span, data):
        return (span[1] == span[0]+1 and not data.target_fault
                and not self.failures and not self.unresolved_path
                and self.concerns["comparison"].count == 1 and len(self.concerns) == 1
                and "comparison" not in self.resolutions)

    def _settle(self, ticket, report, now):
        self._check_time(now)
        self._check_ticket(ticket)
        if self.unsynced_receipt is not None:
            retained, original, observed_at = self.unsynced_receipt
            if self.journal_failed or ticket is not retained or report is not original or now != observed_at:
                raise PermissionError("recover the store before settling the retained receipt")
        action = ticket.action
        method = action.method
        self.clock = now
        # A matching provider label is insufficient if the opened scope
        # changed while the request was outstanding.
        if self.binding is not None and method != "identify":
            try:
                self.binding.check(self.plan.target)
                if method in ("label", "clear") and report.result == "ok":
                    self.binding.check_layout(self.plan.target, ticket)
                elif self.plan.order.scratch and ((method == "verify" and report.result == "blank")
                        or (method == "post" and "verify" in self.proofs)):
                    self.binding.check_scratch_end(self)
            except (OSError, ValueError):
                report = Report(None, "lost")
        receipt = None
        if (method in FIRMWARE and self.plan.target.matches(report.target)
                and report.result != "lost"):
            receipt = report.self_test
            if (report.result != "ok" or report.hole is not None
                    or type(receipt) is not SelfTestReceipt or receipt.ticket is not ticket
                    or type(receipt.outcome) is not SelfTestOutcome):
                # No native completion or other evidence of firmware quiescence.
                return
        effect = self._classify(ticket, report)
        try:
            self._record_settlement(ticket, report, effect)
        except (OSError, ValueError):
            self.unsynced_receipt = (ticket, report, now)
            raise
        self.unsynced_receipt = None
        self._account_principal(ticket, effect, report.hole[0] if effect is Effect.PARTIAL else None)
        self.active = None
        self.actor = Actor.IDLE
        self.control_revision += 1
        self.actor_revision = self.control_revision
        if method == "identify":
            candidate = report.target
            if report.result == "ok" and self.plan.target.matches(candidate, returning=True):
                self.returned = candidate
            else:
                self._defer(action, now)
            return
        if not self.plan.target.matches(report.target) or report.result == "lost":
            self._lose(now, ticket)
            return
        if receipt is not None:
            self.diagnostics[method] = receipt
            self._invalidate_post()
            if receipt.outcome is SelfTestOutcome.PASSED:
                self.proofs[method] = ticket.sequence
            elif receipt.outcome is SelfTestOutcome.MEDIA_FAILURE:
                self.failures.setdefault(method, ticket.sequence)
            return
        if method in HEALTH and ((report.captured_for is not None and report.captured_for is not ticket)
                                 or (method == "post" and ticket.sequence <= self.final_after)):
            self._invalidate_post()
            self._defer(action, now)
            return
        if effect is Effect.UNKNOWN:
            if report.result == "fault" and method in ("zero", "pattern"):
                self._retain("unattributed-write", report)
            self._mark_possible(ticket)
            return
        if report.result == "unavailable-no-effect" and effect is Effect.ABSENT:
            # Retire only a settled route with positive evidence of no effect.
            self.unavailable.add((method, action.route))
            return
        if method in HEALTH and report.result == "unsupported":
            # Unsupported pages may report adverse fields, but cannot
            # certify a wear threshold, advance the baseline or close work.
            reading = report.health
            self._uncertain(reading)
            if (self.baseline and isinstance(reading, Health)
                    and reading.source == self.baseline.source and _counter(reading.media_errors)
                    and reading.media_errors > self.baseline.media_errors):
                self._retain("media-growth", reading, self.baseline)
            self.unavailable.add((method, action.route))
            return
        if method in HEALTH and report.result != "ok":
            self._uncertain(report.health)
        if method == "path" and report.result == "unattributed" and report.captured_for is ticket:
            # A new observation cannot reconstruct a missing earlier endpoint.
            # Keep the original concern. Finish other work and recheck health.
            self.path_exhausted = True
            self._invalidate_post()
            return
        if report.result == "cancelled-read":
            # The owner stopped *before* dispatch. A real access failure on
            # this or a previous ticket must still block sample substitution.
            lo, end = action.span[0], report.hole[0]
            if lo < end:
                self.surface.accept(replace(action, span=(lo, end)), Report(report.target, "ok"), now)
                self.surface.read_stall = None
                self._invalidate_post()
                self.backoff.pop(self._key(action), None)
            return
        if ((method == "read" == self.plan.surface and report.result in ("unknown", "interrupted-read")
             or method == "readback" and report.hole is not None
             and report.result in ("mismatch", "interrupted-read"))
                and report.captured_for is ticket and (self.transfer_blocks is not None or method == "readback")):
            # Host failures confer no authority to issue a repair write.
            gap = report.hole or action.span
            if method == "readback":
                # These digests cover the disputed request only. Never
                # compare them with the producer digest of a whole ticket.
                self.surface.defer_comparison(action.span, gap)
                if report.result == "mismatch":
                    self._retain("comparison", report)
                    if self.plan.retry_verify_mismatch and self.surface.disputed_readback is None:
                        self.surface.disputed_readback = gap
                    if (self.plan.retry_verify_mismatch and self.surface.retry_budget > 0
                            and not self.skipped and self.stop is None
                            and self._can_recheck(gap, report.content)
                            and self.surface.coverage.covers("persisted", *gap)):
                        # Reuse the exact funded corrective-write path. Its normal
                        # barrier and another comparison still have to settle.
                        self.surface.invalidate_sample(gap)
                        self.surface.challenge = gap
                        self.surface.compare_cursor = gap[0]
                        self.proofs.pop("readback", None)
                        self._invalidate_post()
                        return
                elif (self.plan.retry_verify_mismatch and "comparison" in self.concerns
                      and ("readback", gap[0]) not in self.backoff):
                    # A failed request can touch a disputed block's boundary.
                    # Try the smaller read on its own deadline before wrapping
                    # back to that dispute. A repeat still rotates away.
                    self.surface.compare_cursor = gap[0]
            else:
                self.surface.defer_read(action.span, gap)
            if action.span[0] < gap[0]:
                self.surface.read_stall = None
                self._invalidate_post()
                self.backoff.pop(self._key(action), None)
            elif report.result in ("unknown", "interrupted-read") and self.stop is None:
                # A whole-ticket timeout has no trustworthy subrange. Pace
                # the path without manufacturing a partial-read receipt.
                self.surface.read_stall = deferred(self.surface.read_stall, now)
            self._defer(replace(action, span=gap), now,
                        split_read=report.result == "interrupted-read" and self.stop is None)
            return
        if method == "probe" and report.captured_for is ticket and report.result in ("unknown","mismatch"):
            # This is a diagnostic after an unconfirmed barrier. No probe
            # can establish persistence or substitute for a formal compare.
            # A failed probe cannot stop End or monopolise the next flush.
            if self.surface.coverage.covers("written", *action.span):
                self.surface.dispute_writes()
                self.proofs.pop("readback",None)
            self.probe = None
            self._invalidate_post()
            return
        if method == "flush" and report.result == "unknown":
            # Never turn a missing barrier into an uninterruptible whole
            # disk probe. This one logical block earns no comparison credit.
            # The formal readback is checkpointed and needs a real barrier.
            lo,hi = action.span
            if self.surface.coverage.covers("written",lo,hi):
                self.surface.dispute_writes()
                self.proofs.pop("readback",None)
            self.probe = Action("probe", "investigate missing barrier receipt", (lo,lo+1))
            self._defer(action, now)
            return
        if method == "read" and report.result == "medium" and self._valid_hole(action, report.hole):
            # A reported LBA can guide localisation. Only the separately
            # attributed pair on this ticket can support a rejection.
            if self.confirmed_fault != (ticket.sequence, report.hole):
                self._retain("unconfirmed-medium", report)
            self.probe = Action("localise", "verify the reported fault extent", report.hole)
            report = replace(report, result="fault")
        if report.content is not None and method in ("compare", "readback", "stability"):
            disputed = self.concerns.get("comparison")
            cause = self.comparison.compare(ticket, report.content, disputed)
            if method == "compare" and action.span == self.surface.sample_challenge and report.result == "ok":
                if not self.comparison.rechecked(ticket, report.content, disputed):
                    self.surface.disputed_sample(action.span, False)
                    return
                self.surface.sample_challenge = None
                cause = "rechecked"
            if method == "readback" and action.span == self.surface.challenge and report.result == "ok":
                if (not self.comparison.rechecked(ticket, report.content, disputed)
                        or not self.surface.coverage.covers("persisted", *action.span)):
                    self._retain("comparison", report)
                    self.surface.defer_comparison(action.span, action.span)
                    self._defer(action, now)
                    return
                self.surface.challenge = None
                self.surface.disputed_readback = None
                cause = "rechecked"
            if cause in ("checker-disproved","rechecked") and report.result == "ok":
                self.resolutions["comparison"] = disputed, self.comparison, ticket, report
                del self.concerns["comparison"]
            elif cause == "confirmed-content-loss":
                self.attribution.setdefault(cause, (disputed, self.comparison, ticket, report))
                self.failures.setdefault(cause, ticket.sequence)
        if report.result == "mismatch" and method in ("compare", "readback", "stability"):
            self._retain("comparison", report)
            if method == "readback":
                # A full-ticket discrepancy still needs the independent
                # adjudication above. It does not own the next turn.
                self.surface.defer_comparison(action.span, action.span)
            if (method == "compare" and report.content is not None
                    and self.plan.retry_sample_mismatch and action.span in self.plan.procedure.samples
                    and action.span not in self.surface.incidents):
                self.surface.disputed_sample(action.span,
                    self._can_recheck(action.span, report.content)
                    and report.content.actual != report.content.expected
                    and self.comparison.sampled(ticket, report.content))
                return
            if method == "compare" and self.plan.surface == "zero" and report.content is None:
                # The settled failed sample remains adverse. Allow the approved
                # whole zero to run instead of re-reading the same bytes forever.
                del self.surface.samples[action.span]
                return
        # Neither counter can locate writes inside an ambiguous completion.
        # Recheck prior output, including the prefix settling with this ticket.
        if effect is Effect.INTERRUPTED and (
                action.span[0] < report.hole[0] or self.surface.coverage.count("written")):
            self.surface.dispute_writes()
            self.proofs.pop("readback", None)
        fault = effect is Effect.INTERRUPTED or (report.result == "fault" and method == self.plan.surface
                 and self._valid_hole(action, report.hole))
        if method == "write" and effect is Effect.COMPLETE:
            self.surface.invalidate_sample(action.span)
        if effect is Effect.ABSENT and not fault:
            # No submission. A proved cut is still a charged retry attempt.
            self._account(ticket, refund=True)
        if not fault and report.result != ("blank" if method == "verify" else "ok"):
            # An explicitly skipped, unissued write needs no diagnostic read.
            self._defer(action, now, absent=effect is Effect.ABSENT and method in self.skipped)
            return
        if method in HEALTH:
            if not self._health(method, report.health, report.counters):
                self._defer(action, now)
                return
        if method in MUTATIONS and effect in (Effect.COMPLETE, Effect.PARTIAL, Effect.INTERRUPTED):
            # A previously observed label may now be gone. Non-submissions
            # and capability-only changes still retain their quiet periods.
            self.backoff.pop(("verify", None), None)
        if method != "post":
            self._invalidate_post()
        if method in ("probe", "localise"):
            self.probe = None
        if method == "path":
            self.unresolved_path = False
            self.resolutions["path-confirmed"] = self.sequence
        if (method == "monitor" or (method == "post" and (self.failures or self.concerns))
                or (fault and action.span == report.hole)):
            self._defer(action, now)
        else:
            self.backoff.pop(self._key(action), None)
        if method == "flush":
            self.comparison.persisted(ticket)
        elif method in ("write", "pattern", "zero") and report.content is not None:
            self.comparison.written(ticket, report.content)
        if method in (self.plan.surface, "write", "compare", "flush", "stability", "readback"):
            self.surface.accept(action, report, now)
            if method in ("read", "readback") and report.result == "ok":
                self.surface.read_stall = None
                # A successful comparison can cross several old gap starts.
                if method == "readback" and self.surface.readback:
                    for key in tuple(self.backoff):
                        if key[0] == method:
                            del self.backoff[key]
            if self.surface.needs_comparison and not self.surface.readback:
                self.proofs.pop("readback", None)
                if method == "readback":
                    return
            if method == "compare" and action.span in self.surface.stability:
                self.backoff.pop(("read", action.span[0]), None)
        self.proofs[method] = self.sequence

    @staticmethod
    def _valid_hole(action, hole):
        return (type(hole) is tuple and len(hole) == 2 and all(type(x) is int for x in hole)
                and action.span[0] <= hole[0] < hole[1] <= action.span[1])
