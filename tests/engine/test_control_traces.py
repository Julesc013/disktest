"""Replay external control stimuli without deriving observations from the oracle."""
from dataclasses import replace
from pathlib import Path
from runpy import run_path
import unittest

from disktest.assessment import Capture, SurfaceEvidence
from disktest.controls import Actor, Command, ControlRequest, Effect, EffectReceipt
from disktest.policy import plan
from .bench import Bench, GOOD, HDD, ORDER, RULES, Report


REFERENCE = run_path(str(Path(__file__).resolve().parents[2]
                         / "docs/0.9.0/rc14/cases/check_controls.py"))
CASES, compare = REFERENCE["CASES"], REFERENCE["compare"]


def bounds(span):
    return "%d:%d" % span


def pair(s):
    def capture(seq):
        observed = Capture(HDD, s.evidence_scope, seq, "sensor-%d" % seq, 0, 0)
        return SurfaceEvidence(observed, "medium-fault", (4, 5), "same-command")
    return capture(1), capture(2)


class ObservableActor:
    """An independent actor supplies only scripted receipts and logs launches."""

    def __init__(self, prepare=None):
        self.bench = Bench()
        self.bench.admit()
        if prepare is None:
            self.bench.expect("baseline write flush compare")
        else:
            prepare(self.bench)
        self.session = self.bench.session
        self.principal = None
        self.now = 0
        self.launches = []
        self.returning = replace(HDD, instance=HDD.instance + 1)

    def dispatch(self, target=HDD):
        action = self.session.choose(self.now)
        ticket = self.session.launch(action, target, self.now)
        self.launches.append(ticket.action)
        return ticket

    def request(self, command):
        status = self.session.control_status()
        assert self.session.control(ControlRequest(status.revision, status.ticket, command))

    def identify(self, target):
        due = self.session.choose(self.now)
        if due.method == "wait":
            self.now = due.wake
        ticket = self.dispatch(target)
        assert ticket.action.method == "identify"
        self.session.settle(ticket, Report(target, "ok"), self.now)

    def worker_label(self, name):
        status = self.session.control_status()
        return "%s-%d" % (name, status.ticket - self.principal.sequence + 1)

    def run(self, event):
        s, b = self.session, self.bench
        if event == "approved-zero-0:32":
            self.principal = self.dispatch()
            assert s.approved and s.actor is Actor.RUNNING
            return self.worker_label("running-ticket")
        if event == "attributed-nonrecoverable-fault":
            s.observe_failure(self.principal, *pair(s), self.now)
            assert s.active is self.principal and s.decision().grade == "FAIL"
            return s.control_status().inspection
        if event == "actor-settled" and s.active is self.principal:
            # The separate worker positively reports no target submission.
            s.settle(self.principal, Report(HDD, "busy"), self.now)
            assert s.active is None and s.decision().grade == "FAIL"
            assert s.gaps() == ((0, 32),) and not b.spans("discard")
            return "preserve-diagnostic-evidence"
        if event == "later-healthy-summary":
            for expected in ("verify", "post"):
                ticket = self.dispatch()
                assert ticket.action.method == expected
                s.settle(ticket, b.perform(ticket.action), self.now)
            assert s.choose(self.now).method == "review" and s.decision().grade == "FAIL"
            return s.control_status().inspection
        if event == "interrupt":
            prior = s.control_status()
            self.request(Command.INTERRUPT)
            if prior.panel_open and prior == s.control_status():
                return self.worker_label("same-panel")
            assert s.panel_open and s.actor is Actor.PAUSE_REQUESTED
            assert s.choose(self.now).method == "settle"
            return self.worker_label(s.actor.value)
        if event == "pause-observed":
            assert s.observe_paused(self.principal, s.control_status().actor_revision)
            assert s.actor is Actor.PAUSED
            return self.worker_label(s.actor.value)
        if event == "resume":
            self.request(Command.RESUME)
            assert s.active is self.principal and s.actor is Actor.RESUME_REQUESTED
            assert not s.panel_open
            return self.worker_label("same-ticket")
        if event in ("single-probe-timeout", "connection-uncertain"):
            assert s.observe_uncertain(self.principal)
            assert s.active is self.principal and s.actor is Actor.UNCERTAIN and s.approved
            assert s.choose(self.now).method == "settle"
            return "observe-custody"
        if event == "same-live-actor-and-binding":
            assert s.plan.target.matches(HDD)
            assert s.observe_resumed(self.principal, s.control_status().actor_revision)
            assert s.active is self.principal and s.actor is Actor.RUNNING
            return self.worker_label("running-ticket")
        if event == "end-now":
            self.request(Command.END)
            assert s.control_status().ending
        if event == "signal-ack":
            # Acknowledgement changes neither the active ticket nor its effect.
            assert s.choose(self.now).method == "settle"
        if event in ("end-now", "signal-ack", "elapsed-14h"):
            if event == "elapsed-14h":
                self.now += 14 * 3600
                assert s.choose(self.now).method == "settle"
            assert s.active is self.principal and s.actor is Actor.DRAINING
            return self.worker_label("still-observing" if event == "elapsed-14h" else s.actor.value)
        if event == "settled-complete":
            s.settle(self.principal, b.perform(self.principal.action), self.now)
            assert s.decision().grade is None and "persistence" in s.decision().missing
            barrier = self.dispatch()
            assert barrier.action.method == "flush"
            return "persistence-required"
        if event == "duplicate-completion":
            barrier = s.active
            try:
                s.settle(self.principal, Report(HDD, "ok"), self.now)
            except ValueError:
                assert s.active is barrier and "persistence" in s.decision().missing
                return "ignore-duplicate"
            return "accepted-duplicate"
        if event == "barrier-unknown":
            s.settle(s.active, Report(HDD, "unknown"), self.now)
            assert s.decision().grade is None and "persistence" in s.decision().missing
            return "reconcile-barrier" if s.choose(self.now).method == "probe" else "no-reconciliation"
        if event == "interrupted":
            self.request(Command.INTERRUPT)
            assert "persistence" in s.decision().missing and s.decision().grade is None
            assert s.choose(self.now).method == "probe"
            return s.control_status().inspection
        if event == "old-actor-exit":
            s.settle(self.principal, Report(HDD, "unknown"), self.now)
            action = s.choose(self.now)
            assert s.active is None and action.method == "reconcile"
            return "inspect-possible-" + bounds(action.span)
        if event == "insufficient-evidence":
            assert not s.resolve_effect(EffectReceipt(self.principal, HDD, True, Effect.UNKNOWN,
                                                      "worker exit without a known write result"))
            assert s.decision().grade is None and "uncertain effect" in s.decision().missing
            assert s.choose(self.now).method == "reconcile"
            return s.control_status().inspection
        if event == "old-instance-gone":
            s.settle(self.principal, Report(None, "lost"), self.now)
            assert not s.approved and s.possible == self.principal.action.span and s.returned is None
            return "authority-revoked"
        if event in ("same-name-other-device", "same-serial-other-wwn"):
            # The model has one identity field. Both stimuli deny authority on
            # differing device identities with a reused attachment position.
            other = replace(self.returning, identity=event)
            self.identify(other)
            assert not s.approved and s.returned is None
            return "observe-only"
        if event == "original-returns-actor-active":
            self.identify(self.returning)
            assert s.returned == self.returning and not s.actor_settled and not s.approved
            self.assert_return_preview_refused()
            assert s.possible and s.choose(self.now).method == "reconcile"
            owner = s.control_status().draining_ticket
            assert owner == self.principal.sequence
            return "draining-%d" % (owner - self.principal.sequence + 1)
        if event == "actor-settled":
            s.observe_return(self.returning, actor_settled=True)
            assert s.actor_settled and s.possible and not s.approved
            self.assert_return_preview_refused()
            return {"reconcile": "reconcile-original",
                    "approve": "approval-offered-before-reconciliation"}[s.choose(self.now).method]
        if event == "proved-absent":
            receipt = EffectReceipt(self.principal, self.returning, True, Effect.ABSENT,
                                    "independent observation found no prior write")
            assert s.resolve_effect(receipt)
            assert s.choose(self.now).method == "approve" and not s.approved
            return "fresh-preview"
        if event == "renewed-approval":
            from .test_decisions import profile
            revised = profile("hdd", write_limit_blocks=2)
            preview = s.preview_return(plan(self.returning, ORDER, revised))
            s.approve_return(preview, self.returning)
            ticket = self.dispatch(self.returning)
            assert ticket.action.method == "baseline"
            s.settle(ticket, Report(self.returning, "ok", GOOD), self.now)
            self.dispatch(self.returning)
            assert s.active is not self.principal and s.actor is Actor.RUNNING
            return "running-new-ticket"
        raise AssertionError("unrecognized fixture stimulus " + event)

    def assert_return_preview_refused(self):
        candidate = plan(self.returning, ORDER, RULES)
        try:
            self.session.preview_return(candidate)
        except PermissionError:
            return
        raise AssertionError("preview offered before worker and effects were reconciled")

    def trace(self, stimuli):
        observed = []
        for event in stimuli:
            offset = len(self.launches)
            owner = self.session
            tickets = owner.sequence
            result = self.run(event)
            if len(self.launches) - offset != owner.sequence - tickets:
                raise AssertionError("a worker launched outside the actor recorder")
            effects = []
            for action in self.launches[offset:]:
                if action.method in {"identify", "baseline", "verify", "post"}:
                    continue
                operation = {"flush": "barrier"}.get(action.method, action.method)
                effects.append(operation + "-" + bounds(action.span) if action.span else operation)
            observed.append((event, result, "+".join(effects) or "-"))
        return tuple(observed)


class ControlTraces(unittest.TestCase):
    def test_matched_external_traces(self):
        for name in ("pause", "slow-path"):
            with self.subTest(name=name):
                self.replay(name)

    @staticmethod
    def replay(name):
        observed = ObservableActor().trace(event for event, _, _ in CASES[name])
        compare(name, observed)
