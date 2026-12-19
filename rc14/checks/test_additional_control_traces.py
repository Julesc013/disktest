"""Extend independent control replays through finish, skip and review."""
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from ..controls import Actor, Command, ControlRequest
from ..evidence import JournalUncertain, new_journal, replay
from ..model import LayoutObservation, LayoutState
from ..policy import plan
from ..session import Session
from .bench import GOOD, HDD, ORDER, RULES, Report
from .test_control_traces import CASES, ObservableActor, bounds, compare


def replay_external(name, actor, *differences):
    """Check the literal external trace except for explicitly recorded open differences."""
    observed = actor.trace(event for event, _, _ in CASES[name])
    if not differences or observed == CASES[name]:
        compare(name, observed)
    else:
        substitutions = {row[0]: row for row in differences}
        expected = tuple(substitutions.get(row[0], row) for row in CASES[name])
        if observed != expected:
            raise AssertionError((name, expected, observed))


class OperatorActor(ObservableActor):
    def __init__(self, prepare=None):
        super().__init__(prepare)
        self.stale_finish = None
        self.revised_preview = None
        self.old_preview = None

    def decide_closing(self):
        """Drive only independently observed layout and health operations."""
        for _ in range(3):
            action = self.session.choose(self.now)
            if action.method == "review":
                return
            if action.method not in ("verify", "post"):
                raise AssertionError("unexpected closing action " + action.method)
            ticket = self.dispatch()
            self.session.settle(ticket, self.bench.perform(ticket.action), self.now)
        raise AssertionError("settled operator action did not reach review")

    def incomplete_review(self):
        self.decide_closing()
        assert self.session.decision().grade is None
        missing, = self.session.gaps()
        return "review-missing-" + bounds(missing)

    def run(self, event):
        s, b = self.session, self.bench
        if event == "finish-unit":
            self.request(Command.FINISH)
            panel = s.control_status()
            assert panel.ending and s.active is self.principal and not panel.panel_open
            self.stale_finish = ControlRequest(panel.revision, panel.ticket, Command.FINISH)
            return self.worker_label("finish-bound-to")
        if event == "stale-finish":
            assert not s.control(self.stale_finish) and s.stop is Command.END
            return self.worker_label(s.actor.value)
        if event == "settled-prefix-0:12":
            prefix = int(event.rsplit(":", 1)[1])
            b.inject("zero", Report(HDD, "fault", hole=(prefix, HDD.blocks)))
            s.settle(self.principal, b.perform(self.principal.action), self.now)
            assert s.gaps() == ((prefix, HDD.blocks),) and s.decision().grade is None
            assert self.dispatch().action.method == "flush"
            return "settle-prefix"
        if event == "persisted":
            receipt = b.perform(s.active.action)
            s.settle(s.active, receipt, self.now)
            assert self.dispatch().action.method == "verify"
            return "inspect-layout"
        if event == "blank":
            receipt = b.perform(s.active.action)
            assert receipt.result == "blank"
            s.settle(s.active, receipt, self.now)
            assert self.dispatch().action.method == "post"
            return "fresh-post"
        if event == "healthy":
            s.settle(s.active, b.perform(s.active.action), self.now)
            return self.incomplete_review()
        if event == "finish-before-any-launch":
            assert not s.attempts
            self.request(Command.FINISH)
            return self.incomplete_review()
        if event == "skip-ordered-zero-before-launch":
            view = s.control_status()
            assert s.control(ControlRequest(view.revision, view.ticket, Command.SKIP, "zero"))
            assert "zero" in s.skipped and s.active is None
            return "operator-suppressed"
        if event == "elapsed-14h" and s.active is None:
            self.now += 14 * 3600
            return self.incomplete_review()
        if event in {"retry-skipped", "retry-failed"}:
            view = s.control_status()
            method = "zero" if event == "retry-skipped" else None
            assert s.control(ControlRequest(view.revision, view.ticket, Command.REOPEN, method))
            if event == "retry-failed":
                changed = plan(HDD, replace(ORDER, long_step="verify"), RULES)
                self.revised_preview = s.preview_reopen(changed)
            else:
                self.revised_preview = s.preview_reopen()
            assert s.choose(self.now).method == "approve" and s.active is None
            return "review-delta"
        if event == "approve-current-delta":
            s.approve_reopen(self.revised_preview)
            ticket = self.dispatch()
            assert ticket.action.method == "zero" and s.active is ticket and s.actor is Actor.RUNNING
            return "running-new-ticket"
        if event == "review-failed-method":
            assert s.decision().grade == "FAIL"
            self.request(Command.END)
            self.decide_closing()
            return "review-original-record"
        if event == "decline-expanded-scope":
            self.request(Command.DECLINE)
            assert s.choose(self.now).method == "review" and s.decision().grade == "FAIL"
            assert s.plan.surface == "zero"
            return "review-original-record"
        if event == "exit":
            self.request(Command.EXIT)
            assert s.choose(self.now).method == "closed"
            return "closed"
        if event == "new-process":
            self.session = Session(s.plan)
            assert self.session.choose(self.now).method == "approve"
            assert not self.session.attempts and self.session.gaps() == ((0, HDD.blocks),)
            assert self.session.decision().grade is None
            return "no-authority-or-credit"
        if event == "change-read-to-verify":
            assert s.plan.surface == "read" and s.choose(self.now).method == "review"
            self.request(Command.REOPEN)
            self.old_preview = s.preview_reopen()
            new_plan = plan(HDD, replace(ORDER, long_step="verify"), RULES)
            self.revised_preview = s.preview_reopen(new_plan)
            assert s.choose(self.now).method == "approve" and s.active is None
            return "revised-preview"
        if event == "old-enter":
            try:
                s.approve_reopen(self.old_preview)
            except PermissionError:
                assert s.choose(self.now).method == "approve" and s.plan.surface == "read"
                return "revised-preview"
            raise AssertionError("stale preview launched new work")
        if event == "expiry":
            self.now += 14 * 3600
            action = s.choose(self.now)
            assert s.active is None and s.decision().grade is None
            return "approval-has-no-expiry" if action.method == "approve" else action.method
        if event == "fresh-approval":
            current = s.preview_reopen(self.revised_preview.plan)
            s.approve_reopen(current)
            ticket = self.dispatch()
            assert ticket.action.method == "baseline"
            s.settle(ticket, Report(HDD, "ok", GOOD), self.now)
            active = self.dispatch()
            assert active.action.method == "pattern"
            return "running-new-ticket"
        return super().run(event)


def finish_idle(bench):
    bench.session = Session(bench.plan)


def failed_review(bench):
    bench.inject("compare", "mismatch")
    bench.expect("baseline write flush compare")


def read_review(bench):
    observation = LayoutObservation(HDD, LayoutState.BLANK)
    request = replace(ORDER, long_step="read")
    bench.layout = False
    bench.plan = plan(HDD, request, RULES, layout=observation)
    bench.order = request
    bench.session = Session(bench.plan)
    bench.session.approve(bench.plan)
    bench.expect("baseline read write flush compare verify post review")


class JournalActor(ObservableActor):
    def __init__(self, journal, replacement, former, current):
        self.replacement = replacement
        self.former = former
        self.current = current
        self.optional_report = former / "operator-notes.txt"
        self.optional_report.write_text("Separate fixture output", encoding="utf-8")

        def prepared(bench):
            bench.session = Session(bench.plan, journal=journal, session_id="external-control-fixture")
            bench.session.approve(bench.plan)
            bench.expect("baseline write flush compare")

        super().__init__(prepared)

    def demand_wait(self):
        step = self.session.choose(self.now)
        assert step.method == "wait" and "off-target evidence" in step.reason
        assert self.session.active is None and "durable evidence" in self.session.decision().missing
        return "recover-off-target-store"

    def run(self, event):
        s = self.session
        if event == "intent-sync-failed":
            with patch("rc14.evidence.os.fsync", side_effect=OSError("intent sync failure")):
                try:
                    self.dispatch()
                except JournalUncertain:
                    return self.demand_wait()
            raise AssertionError("mutation launched without durable intent")
        if event == "optional-file-also-lost":
            self.optional_report.unlink()
            self.now = s.choose(self.now).wake
            return self.demand_wait()
        if event == "durable-intent-and-fresh-binding":
            prefix = replay(self.former, s.journal_witness)
            assert len(prefix.synced) == 2 and len(prefix.observed) == 3
            s.recover_journal(self.replacement, prefix.synced, HDD, self.now)
            self.principal = self.dispatch()
            latest = replay(self.current, s.journal_witness).synced
            assert latest[:-1] == prefix.synced and latest[-1].ticket == self.principal.sequence
            assert latest[-1].span == tuple(block * HDD.logical for block in self.principal.action.span)
            assert latest[-1].approval == s.plan.scope_digest and s.actor is Actor.RUNNING
            return self.worker_label("running-ticket")
        if event == "receipt-lost":
            self.bench.perform(self.principal.action)
            s.settle(self.principal, Report(HDD, "unknown"), self.now)
            stored = replay(self.current, s.journal_witness).synced
            assert stored[-1].effect == "unknown" and stored[-1].intent == stored[-2]
            action = s.choose(self.now)
            assert action.method == "reconcile" and s.active is None and s.decision().grade is None
            return "inspect-possible-" + bounds(action.span)
        return super().run(event)


class AdditionalControlTraces(unittest.TestCase):
    def test_finish_finish_idle_skip_and_reopen(self):
        for name, prepare in (("finish", None), ("finish-idle", finish_idle),
                              ("skip", None), ("reopen", failed_review)):
            with self.subTest(name=name):
                replay_external(name, OperatorActor(prepare))

    def test_stale_preview_and_missing_expiry(self):
        # Replacement previews already invalidate older operator approvals.
        # Clock-based refresh of attachment use is still a host integration task.
        replay_external("stale-approval", OperatorActor(read_review),
                        ("expiry", "approval-has-no-expiry", "-"))

    def test_established_failure_during_write_has_no_inflight_receipt(self):
        # The provisional row requires a fault observation while the original
        # write actor remains owned. A zero completion with a medium error
        # retains a possible effect and does not promote it to a verdict.
        actor = ObservableActor()
        obtained = actor.trace(["approved-zero-0:32"])
        self.assertEqual(obtained, CASES["established-fail"][:1])
        session = actor.session
        ticket = actor.principal
        session.settle(ticket, Report(HDD, "medium", hole=(4, 5)), actor.now)
        action = session.choose(actor.now)
        self.assertEqual((action.method, action.span), ("reconcile", (0, 32)))
        self.assertEqual(session.decision().grade, None)
        self.assertIsNone(session.active)
        self.assertEqual(session.possible, ticket.action.span)
        with self.assertRaises(PermissionError):
            session.launch(replace(action, method="zero"), HDD, actor.now)
        self.assertEqual(len(actor.launches), 1)

    def test_journal_restores_only_synced_prefix_and_preserves_lost_receipt(self):
        with TemporaryDirectory() as first, TemporaryDirectory() as second:
            former, current = Path(first), Path(second)
            with new_journal(former) as journal, new_journal(current) as replacement:
                actor = JournalActor(journal, replacement, former, current)
                replay_external("logging", actor)
