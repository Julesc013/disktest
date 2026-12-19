"""One offline decision owner. No Linux, UI, settings, clock or worker imports."""
from collections import Counter
from dataclasses import dataclass, replace
from typing import Optional

from .model import Action, Decision, Health
from .surface import Surface

MUTATIONS = frozenset(("write", "zero", "pattern", "discard", "label", "clear"))
CONTROLS = frozenset(("approve", "wait", "review", "settle", "reconcile"))
HEALTH = frozenset(("baseline", "health", "wear", "post", "monitor"))


@dataclass(frozen=True)
class Ticket:
    sequence: int
    action: Action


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
    def __init__(self, plan, *, inspection=None):
        if plan.transfer:
            raise ValueError(plan.transfer)
        self.plan = plan
        self.surface = Surface(plan)
        self.approved = False
        self.lost = False
        self.returned = None
        self.actor_settled = False
        self.probe = None
        self.possible = None
        self.active = None
        self.clock = 0
        self.sequence = 0
        self.attempts = Counter()
        self.backoff = {}
        self.unavailable = set()
        self.proofs = {}
        self.failures = {}
        self.resolutions = {}
        self.baseline = None
        self.wear_level = "unknown"
        self.inspection = inspection
        self.previous = {}
        self.concerns = {}
        if inspection is not None:
            self._observe_counters(inspection)
            self._early_wear(inspection)
        self.counter_change = None
        self.unresolved_path = False
        self.last_progress = None

    def approve(self, preview):
        if preview is not self.plan or self.approved or self.lost:
            raise PermissionError("need the current, unused preview")
        self.approved = True

    def gaps(self):
        return self.surface.gaps()

    def _missing(self):
        yield from self.concerns
        if not self.approved:
            yield "approval"
        if self.active:
            yield "worker"
        if self.lost:
            yield "custody"
        if self.possible:
            yield "uncertain effect"
        if not self.baseline:
            yield "baseline"
        if self.unresolved_path:
            yield "path"
        if self.plan.order.scratch and "health" not in self.proofs:
            yield "setup health"
        if "comparison" in self.failures:
            yield "functional sample"
        yield from self.surface.missing()
        if self.plan.target.media == "ssd" and "wear" not in self.proofs:
            yield "wear"
        if self.plan.order.discard and "discard" not in self.proofs:
            yield "discard"
        if "verify" not in self.proofs:
            yield "end layout"
        if "post" not in self.proofs:
            yield "final health"

    def decision(self):
        missing = tuple(self._missing())
        grade = "FAIL" if self.failures else None if missing else "PASS"
        return Decision(grade, missing, tuple(self.failures))

    def _work(self):
        done, media = self.proofs, self.surface
        if self.lost and self.actor_settled:
            yield Action("approve", "new binding needs a fresh preview and approval")
            return
        if self.lost:
            yield (Action("reconcile", "return observed, renew custody and approval")
                   if self.returned else Action("identify", "look for original binding"))
            return
        if self.possible:
            yield Action("reconcile", "prove the worker settled and inspect possible changes",
                         self.possible)
            return
        if not self.approved:
            yield Action("approve", "review current plan")
            return
        if self.baseline is None:
            yield Action("baseline", "health before any change")
            return
        if self.probe:
            yield self.probe
            return
        if self.plan.order.scratch:
            for method, reason in (("label", "approved scratch exercise"),
                                   ("activity", "exclude conflicting actor")):
                if method not in done:
                    yield Action(method, reason)
                    return
            if "health" not in done:
                # A missing page has no bearing on an already proved idle binding.
                yield Action("health", "check after label")
        if self.unresolved_path:
            yield Action("path", "correlate non-medium change")
        if media.proof == "written" and media.samples:
            yield from media.sample_work()
            return
        if media.unsettled():
            # A pending sample must settle before another local mutation.
            if any(stage != "write" for stage in media.samples.values()):
                yield from media.sample_work()
                return
            diagnose = monitoring = False
            for span in media.spans():
                if media.incidents.get(span, 0) > 1 and span in media.samples:
                    yield from media.sample_work(only=span)
                    continue
                if (media.proof == "written" and span[0] in media.deferred
                        and span[1] - span[0] > media.retry_budget):
                    monitoring = True
                    continue
                action = Action(self.plan.surface, "missing surface coverage", span)
                yield action
                if action.method == "zero" and self._key(action) in self.backoff:
                    diagnose = True
            if diagnose and "read" not in done:
                yield Action("read", "diagnose unavailable zero", media.whole)
            if monitoring:
                yield Action("monitor", "recheck health while retry write scope is exhausted")
            if self.plan.surface == "read" and media.frontier == media.whole[1]:
                # The forward sweep has reached the end, with at least one
                # outstanding gap. Only independent, already-read extents qualify.
                yield from self._follow_up(pending=True)
            return
        closing = media.finish_sweep()
        if closing:
            yield closing
            return
        if self.plan.order.scratch and "clear" not in done:
            yield Action("clear", "reconcile temporary label")
            return
        yield from self._follow_up(pending=False)
        if tuple(media.missing()):
            return
        if (self.plan.order.discard and "discard" not in done and "wear" in done
                and not self.failures and not self.concerns and not self.unresolved_path
                and (not self.plan.order.scratch or "health" in done)):
            yield Action("discard", "approved final discard", media.whole)
            return
        if "verify" not in done:
            yield Action("verify", "verify blank layout and geometry")
        elif "post" not in done or self.failures or self.concerns:
            yield Action("post", "fresh final health")
        elif self.decision().grade == "PASS":
            yield Action("review", "all obligations proved")

    def _follow_up(self, *, pending):
        media = self.surface
        if not self.plan.order.scratch or "clear" in self.proofs:
            for action in media.sample_work():
                if not pending or media.coverage.covers("read", *action.span):
                    yield action
        if self.plan.target.media == "ssd" and "wear" not in self.proofs:
            yield Action("wear", "check endurance and reliability")
        for span, due in media.stability.items():
            if not pending or media.coverage.covers("read", *span):
                yield Action("stability", "later read of repaired range", span, due)

    @staticmethod
    def _key(action):
        return action.method, action.span

    def _check_time(self, now):
        if type(now) is not int or now < self.clock:
            raise ValueError("need monotonic integer seconds")

    def refresh_routes(self):
        """A scoped capability-change notification, never a retry counter."""
        self.unavailable.clear()

    def choose(self, now):
        self._check_time(now)
        if self.active:
            return Action("settle", "await owned worker")
        wait = None
        for candidate in self._work():
            if (candidate.method, candidate.route) in self.unavailable:
                candidate = replace(candidate, route="alternate")
                if (candidate.method, candidate.route) in self.unavailable:
                    continue
            _, retry_at = self.backoff.get(self._key(candidate), (0, 0))
            due = max(retry_at, candidate.wake or 0)
            if now >= due:
                return candidate
            if wait is None or due < wait.wake:
                wait = Action("wait", candidate.reason, wake=due)
        if wait:
            return wait
        if self.unavailable:
            return Action("wait", "await a health capability change", wake=now + 60)
        reason = ("sample exceeds remaining write budget" if self.surface.budget_short()
                  else "no authorised effect, await control or new evidence")
        return Action("wait", reason, wake=now + 60)

    def _defer(self, action, now):
        key = self._key(action)
        prior, _ = self.backoff.get(key, (0, 0))
        delay = min(60, max(1, 2 * prior))
        self.backoff[key] = delay, now + delay

    def _lose(self, now, action=None):
        self.approved = False
        self.lost = True
        self.proofs.clear()
        self.surface = Surface(self.plan)
        if action and action.method in MUTATIONS:
            self.possible = action.span or self.surface.whole
        self._defer(Action("identify", "binding lost"), now)

    def observe_return(self, live, *, actor_settled):
        if not self.returned or not self.returned.matches(live) or actor_settled is not True:
            raise PermissionError("return requires the observed binding and a settled actor")
        self.actor_settled = True

    def reconcile(self, live, *, settled, absent):
        """Only positively disproved effects can be tried again on this binding."""
        if (self.lost or not self.possible or not self.plan.target.matches(live)
                or settled is not True or absent is not True):
            raise PermissionError("effect, worker or binding remains uncertain")
        self.possible = None

    def launch(self, action, live, now, *, limit=None):
        if action.method in CONTROLS or action != self.choose(now):
            raise PermissionError("outside current dispatch")
        if action.method != "identify" and not self.plan.target.matches(live):
            self._lose(now)
            raise PermissionError("target changed")
        if limit is not None:
            if (action.method != self.plan.surface or type(limit) is not int
                    or not 0 < limit <= action.span[1] - action.span[0]):
                raise ValueError("invalid surface checkpoint")
            start = action.span[0]
            action = replace(action, span=(start, start + limit))
        if action.method in ("zero", "pattern") and action.span[0] in self.surface.deferred:
            # Reserve at dispatch. An uncertain completion cannot refund a write.
            self.surface.retry_budget -= action.span[1] - action.span[0]
        self.clock = now
        self.sequence += 1
        self.attempts[action.method] += 1
        self.active = Ticket(self.sequence, action)
        self.last_progress = None
        if action.method in MUTATIONS:
            self.proofs.pop("verify", None)
            self.proofs.pop("post", None)
            if action.method == "write":
                self.proofs.pop("wear", None)
        return self.active

    def _check_ticket(self, ticket):
        if not self.active or self.active is not ticket:
            raise ValueError("stale or unrelated completion")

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

    def _observe_counters(self, reading):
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
        for name in ("media_errors", "non_medium"):
            value = getattr(reading, name)
            prior = self.previous.get(name)
            if _counter(value) and value != getattr(prior, name, 0):
                self._retain("uncertain-health", reading, prior)
                return
        self._early_wear(reading, "uncertain-health")

    def _early_wear(self, reading, reason="early-wear"):
        if self.plan.target.media != "ssd":
            return
        level = self.plan.wear_band(reading)
        if (level in ("reject", "exhausted") or
                (_counter(reading.spare) and reading.spare < self.plan.spare_min) or
                (level == "unknown" and (reading.life_left is not None or reading.life_used is not None))):
            self._retain(reason, reading)

    def _health(self, method, reading):
        if not isinstance(reading, Health):
            return False
        self._observe_counters(reading)
        if method not in ("wear", "post"):
            self._early_wear(reading)
        valid_medium = _counter(reading.media_errors)
        valid_other = _counter(reading.non_medium)
        complete = valid_medium and valid_other
        if self.baseline is None:
            if not complete:
                return False
            self.baseline = reading
        if valid_medium and reading.media_errors > self.baseline.media_errors:
            self.failures.setdefault("media-growth", self.sequence)
        before = self.counter_change[1] if self.counter_change else self.baseline.non_medium
        if valid_other and reading.non_medium != before:
            self.counter_change = before, reading.non_medium
            self.unresolved_path = True
        if method in ("wear", "post") and self.plan.target.media == "ssd":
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
        self._check_time(now)
        self._check_ticket(ticket)
        action = ticket.action
        method = action.method
        self.clock = now
        self.active = None
        if method == "identify":
            candidate = report.target
            if report.result == "ok" and self.plan.target.matches(candidate, returning=True):
                self.returned = candidate
            else:
                self._defer(action, now)
            return
        if not self.plan.target.matches(report.target) or report.result == "lost":
            self._lose(now, action)
            return
        if method in HEALTH and report.result == "unsupported":
            if self.baseline:
                self._health(method, report.health)
            else:
                self._uncertain(report.health)
            self.unavailable.add((method, action.route))
            return
        if report.hole is not None and report.result not in ("fault", "medium"):
            report = replace(report, result="unknown")
        if method in HEALTH and report.result != "ok":
            self._uncertain(report.health)
        if method == "flush" and report.result == "unknown":
            self.probe = Action("probe", "investigate missing barrier receipt", action.span)
            self._defer(action, now)
            return
        if method == "read" and report.result == "medium" and self._valid_hole(action, report.hole):
            # This is an attributed, repeated medium failure, not a host EIO.
            self.failures.setdefault("confirmed-medium", self.sequence)
            self.probe = Action("localise", "verify the reported fault extent", report.hole)
            report = replace(report, result="fault")
        if report.result == "mismatch" and method in ("compare", "readback", "stability"):
            self.failures.setdefault("comparison", self.sequence)
            if method == "compare" and self.plan.surface == "zero":
                # The settled failed sample remains adverse. Allow the approved
                # whole zero to run instead of re-reading the same bytes forever.
                del self.surface.samples[action.span]
                return
        fault = (report.result == "fault" and method == self.plan.surface
                 and self._valid_hole(action, report.hole))
        if not fault and report.result != ("blank" if method == "verify" else "ok"):
            # "busy" certifies no effect. Other unsuccessful mutations may
            # have changed the entire intended region, even on an invalid reply.
            if method in MUTATIONS and report.result != "busy":
                self.possible = action.span or self.surface.whole
            else:
                self._defer(action, now)
            return
        if method in HEALTH:
            if not self._health(method, report.health):
                self._defer(action, now)
                return
            if method in ("health", "wear"):
                self.proofs.pop("post", None)
        if method in ("probe", "localise"):
            self.probe = None
        if method == "path":
            self.unresolved_path = False
            self.proofs.pop("post", None)
            self.resolutions["path-confirmed"] = self.sequence
        if (method == "monitor" or (method == "post" and (self.failures or self.concerns))
                or (fault and action.span == report.hole)):
            self._defer(action, now)
        else:
            self.backoff.pop(self._key(action), None)
        if method in (self.plan.surface, "write", "compare", "flush", "stability", "readback"):
            self.surface.accept(action, report, now)
            if method == "compare" and action.span in self.surface.stability:
                self.backoff.pop(("read", action.span), None)
        self.proofs[method] = self.sequence

    @staticmethod
    def _valid_hole(action, hole):
        return (type(hole) is tuple and len(hole) == 2 and all(type(x) is int for x in hole)
                and action.span[0] <= hole[0] < hole[1] <= action.span[1])
