"""W14-02 control replays with an independent actor and explicit effect checks."""
from dataclasses import replace
import unittest

from .bench import Bench, HDD, ORDER, RULES, Report
from .test_journeys import HDD_START


class Controls(unittest.TestCase):
    def ready(self):
        b = Bench()
        b.admit()
        b.expect(HDD_START)
        return b

    def principal(self):
        b = self.ready()
        s = b.session
        ticket = s.launch(s.choose(0), b.target, 0)
        self.assertEqual(ticket.action.method, "zero")
        self.assertEqual(ticket.action.span, (0, 32))
        return b, ticket

    def control(self, s, command, method=None):
        from disktest.controls import Command, ControlRequest
        view = s.control_status()
        return s.control(ControlRequest(view.revision, view.ticket, Command(command), method))

    def test_pause_acknowledgement_and_same_ticket_resume(self):
        b, ticket = self.principal()
        s = b.session
        self.control(s, "interrupt")
        self.assertEqual(s.control_status().actor.value, "pause-requested")
        self.assertEqual(s.choose(0).method, "settle")
        self.control(s, "interrupt")
        s.observe_paused(ticket, s.control_status().actor_revision)
        self.assertEqual(s.control_status().actor.value, "paused")
        self.control(s, "resume")
        self.assertEqual(s.control_status().actor.value, "resume-requested")
        self.assertIs(s.active, ticket)
        s.observe_resumed(ticket, s.control_status().actor_revision)
        self.assertEqual(s.control_status().actor.value, "running")
        s.settle(ticket, b.perform(ticket.action), 0)
        b.expect("flush verify post review")

    def test_finish_can_be_shortened_but_a_stale_control_cannot_extend_it(self):
        from disktest.controls import Command, ControlRequest
        b, ticket = self.principal()
        s = b.session
        self.control(s, "interrupt")
        self.control(s, "finish")
        old = s.control_status()
        self.control(s, "end")
        self.assertFalse(s.control(ControlRequest(old.revision, old.ticket, Command.FINISH)))
        self.assertEqual(s.control_status().actor.value, "draining")
        receipt = Report(HDD, "fault", hole=(12, 32), unsubmitted="prefix-only")
        b.inject("zero", receipt)
        s.settle(ticket, b.perform(ticket.action), 0)
        step = s.choose(0)
        self.assertEqual((step.method, step.span), ("flush", (0, 12)))
        b.expect("flush verify post review")
        self.assertEqual(s.gaps(), ((12, 32),))
        self.assertEqual(s.decision().missing, ("surface", "persistence"))
        self.assertIsNone(s.decision().grade)
        self.assertEqual(b.spans("zero"), [(0, 32)])

    def test_finish_while_idle_attempts_safe_final_health(self):
        b = self.ready()
        self.control(b.session, "finish")
        for _ in range(5):
            if b.step() == "review":
                break
        self.assertTrue(b.spans("post"))
        self.assertEqual(b.spans("zero"), [])
        self.assertIsNone(b.session.decision().grade)

    def test_end_does_not_turn_signal_or_elapsed_time_into_settlement(self):
        b, ticket = self.principal()
        s = b.session
        self.control(s, "end")
        self.assertIs(s.active, ticket)
        self.assertEqual(s.choose(50_400).method, "settle")
        with self.assertRaises(PermissionError):
            self.control(s, "exit")
        s.settle(ticket, Report(HDD, "unknown"), 50_400)
        self.assertEqual(s.choose(50_400).method, "reconcile")
        self.assertIsNone(s.decision().grade)
        self.assertEqual(s.possible, (0, 32))

    def test_late_real_completion_still_needs_barrier_and_duplicate_gets_no_credit(self):
        b, ticket = self.principal()
        s = b.session
        self.control(s, "end")
        receipt = b.perform(ticket.action)
        s.settle(ticket, receipt, 0)
        with self.assertRaises(ValueError):
            s.settle(ticket, receipt, 0)
        self.assertIsNone(s.decision().grade)
        b.inject("flush", "unknown")
        b.expect("flush")
        self.assertIsNone(s.decision().grade)
        self.assertIn("persistence", s.decision().missing)

    def test_skip_stays_suppressed_through_morning_and_requires_deliberate_reopen(self):
        b = self.ready()
        s = b.session
        self.control(s, "skip", "zero")
        b.now = 50_400
        for _ in range(5):
            if b.step() == "review":
                break
        self.assertEqual(b.spans("zero"), [])
        self.assertIsNone(s.decision().grade)
        self.control(s, "reopen", "zero")
        self.assertEqual(s.choose(b.now).method, "approve")
        preview = s.preview_reopen()
        with self.assertRaises(PermissionError):
            s.approve(s.plan)
        s.approve_reopen(preview)
        self.assertEqual(s.choose(b.now).method, "zero")

    def test_stale_approval_fails_after_plan_edit_or_new_target(self):
        from disktest.policy import plan
        b = self.ready()
        s = b.session
        self.control(s, "end")
        b.expect("verify post review")
        self.control(s, "reopen")
        preview = s.preview_reopen()
        revised = plan(b.target, replace(ORDER, long_step="verify"), RULES)
        s.preview_reopen(revised)
        with self.assertRaises(PermissionError):
            s.approve_reopen(preview)
        self.assertEqual(s.choose(0).method, "approve")
        self.assertIsNone(s.decision().grade)

    def test_single_timeout_preserves_ticket_and_authority(self):
        b, ticket = self.principal()
        s = b.session
        s.observe_uncertain(ticket)
        self.assertTrue(s.approved)
        self.assertEqual(s.control_status().actor.value, "uncertain")
        self.assertIs(s.active, ticket)
        self.assertEqual(s.choose(0).method, "settle")
        s.observe_resumed(ticket, s.control_status().actor_revision)
        s.settle(ticket, b.perform(ticket.action), 0)
        b.expect("flush verify post review")

    def test_confirmed_failure_survives_end_and_clean_health(self):
        b = Bench()
        b.admit()
        from .test_additional_control_traces import failed_review
        failed_review(b)
        self.assertEqual(b.session.decision().grade, "FAIL")
        self.control(b.session, "end")
        b.expect("verify post review")
        self.assertEqual(b.session.decision().grade, "FAIL")

    def test_decline_reopen_retains_evidence_and_a_new_process_has_no_credit(self):
        from disktest.session import Session
        b, ticket = self.principal()
        s = b.session
        s.settle(ticket, b.perform(ticket.action), 0)
        b.expect("flush verify post review")
        self.control(s, "reopen")
        s.preview_reopen()
        self.control(s, "decline")
        self.assertEqual(s.decision().grade, "PASS")
        self.control(s, "exit")
        self.assertEqual(s.choose(0).method, "closed")
        new = Session(s.plan)
        self.assertEqual(new.choose(0).method, "approve")
        self.assertIsNone(new.decision().grade)

    def test_new_interrupt_before_resume_ack_requests_pause_of_same_ticket(self):
        b, ticket = self.principal()
        s = b.session
        self.control(s, "interrupt")
        s.observe_paused(ticket, s.control_status().actor_revision)
        self.control(s, "resume")
        self.control(s, "interrupt")
        s.observe_resumed(ticket, s.control_status().actor_revision)
        self.assertTrue(s.control_status().panel_open)
        self.assertEqual(s.control_status().actor.value, "pause-requested")
        self.assertIs(s.active, ticket)

    def test_end_or_finish_a_preview_can_close_without_approval(self):
        from disktest.policy import plan
        from disktest.session import Session
        for command in ("end", "finish"):
            with self.subTest(command=command):
                s = Session(plan(HDD, ORDER, RULES))
                self.assertTrue(self.control(s, command))
                self.assertEqual(s.choose(0).method, "review")
                self.control(s, "exit")
                self.assertEqual(s.choose(0).method, "closed")
                self.assertFalse(s.approved)
                self.assertEqual(s.attempts, {})
                self.assertIsNone(s.decision().grade)

    def test_skip_sample_still_runs_the_approved_principal_and_final_health(self):
        b = Bench()
        b.admit()
        b.expect("baseline")
        s = b.session
        self.assertTrue(self.control(s, "skip", "write"))
        b.expect("zero flush verify post review")
        self.assertEqual(b.spans("zero"), [(0, 32)])
        self.assertEqual(b.spans("write"), [])
        self.assertIn("functional sample", s.decision().missing)
        self.assertIsNone(s.decision().grade)

    def test_post_is_independent_of_deferred_comparison_and_layout(self):
        for method, choice, prefix in (
                ("readback", "verify", "baseline write flush compare pattern flush"),
                ("verify", "write", "baseline write flush compare zero flush")):
            with self.subTest(method=method):
                b = Bench()
                b.admit(replace(ORDER, long_step=choice))
                b.expect(prefix)
                error = "mismatch" if method == "readback" else "unknown"
                b.inject(method, *(error for _ in range(20)))
                b.step()
                for _ in range(10):
                    if b.spans("post"):
                        break
                    b.step()
                self.assertTrue(b.spans("post"))
                self.assertNotEqual(b.session.decision().grade, "PASS")

    def test_reenabled_sample_invalidates_only_its_old_zero_proof(self):
        b = Bench()
        b.admit()
        b.expect("baseline")
        s = b.session
        self.control(s, "skip", "write")
        b.expect("zero flush verify post review")
        self.control(s, "reopen", "write")
        s.approve_reopen(s.preview_reopen())
        b.expect("write flush compare")
        self.assertEqual(s.gaps(), ((0, 1),))
        b.expect("zero flush verify post review")
        self.assertEqual(b.spans("zero"), [(0, 32), (0, 1)])
        self.assertEqual(b.stable, bytes(32))

    def test_a_repeat_pause_ack_cannot_claim_the_next_pause_on_the_same_ticket(self):
        b, ticket = self.principal()
        s = b.session
        self.control(s, "interrupt")
        first = s.control_status().actor_revision
        self.assertTrue(s.observe_paused(ticket, first))
        self.control(s, "resume")
        self.assertTrue(s.observe_resumed(ticket, s.control_status().actor_revision))
        self.control(s, "interrupt")
        later = s.control_status().actor_revision
        self.assertNotEqual(first, later)
        self.assertFalse(s.observe_paused(ticket, first))
        self.assertEqual(s.control_status().actor.value, "pause-requested")
        self.assertTrue(s.observe_paused(ticket, later))

    def test_skip_compare_leaves_principal_useful_and_no_stale_sample(self):
        b = Bench()
        b.admit()
        b.expect("baseline write flush")
        s = b.session
        self.assertTrue(self.control(s, "skip", "compare"))
        b.expect("zero flush verify post review")
        self.assertEqual(b.spans("zero"), [(0, 32)])
        self.assertEqual(b.spans("compare"), [])
        self.assertIsNone(s.decision().grade)
        self.assertIn("functional sample", s.decision().missing)
        self.assertEqual(s.surface.samples[(0, 1)], "write")

    def test_manual_end_persists_both_settled_ranges_without_crediting_the_hole(self):
        b = self.ready()
        b.inject("zero", Report(HDD, "fault", hole=(4, 5), unsubmitted="prefix-only"))
        b.expect("zero zero")
        s = b.session
        self.control(s, "end")
        b.expect("flush flush verify post review")
        self.assertEqual(b.spans("flush")[-2:], [(0, 4), (5, 32)])
        self.assertEqual(s.gaps(), ((4, 5),))
        self.assertEqual(s.surface.coverage.gaps("persisted"), ((4, 5),))
        self.assertEqual(b.stable[4], ord("x"))
        self.assertIsNone(s.decision().grade)

    def test_end_during_reopen_declines_the_pending_approval(self):
        b, ticket = self.principal()
        s = b.session
        s.settle(ticket, b.perform(ticket.action), 0)
        b.expect("flush verify post review")
        self.control(s, "reopen")
        preview = s.preview_reopen()
        self.control(s, "end")
        self.assertEqual(s.choose(0).method, "review")
        with self.assertRaises(PermissionError):
            s.approve_reopen(preview)

    def test_expiring_preview_requires_a_fresh_bound_observation(self):
        b, ticket = self.principal()
        s = b.session
        s.settle(ticket, b.perform(ticket.action), 0)
        b.expect("flush verify post review")
        self.control(s, "reopen")
        old = s.preview_reopen(expires_at=30)
        self.assertEqual(s.choose(29).method, "approve")
        self.assertEqual(s.choose(30).method, "refresh-identity-and-use")
        with self.assertRaises(PermissionError):
            s.approve_reopen(old, now=30, live=HDD)
        with self.assertRaises(PermissionError):
            s.preview_reopen(now=30, expires_at=100)
        self.assertIsNone(s.active)
        refreshed = s.refresh_reopen(HDD, 31, expires_at=100)
        with self.assertRaises(PermissionError):
            s.approve_reopen(old, now=31, live=HDD)
        with self.assertRaises(PermissionError):
            s.approve_reopen(refreshed, now=31, live=replace(HDD, exclusive=False))
        self.assertFalse(s.approved)

    def test_fresh_reopen_needs_current_time_and_use_at_approval(self):
        b, ticket = self.principal()
        s = b.session
        s.settle(ticket, b.perform(ticket.action), 0)
        b.expect("flush verify post review")
        self.control(s, "reopen")
        preview = s.preview_reopen(expires_at=60)
        with self.assertRaises(PermissionError):
            s.approve_reopen(preview, live=HDD)
        s.approve_reopen(preview, now=15, live=HDD)
        self.assertEqual(s.choose(15).method, "post")
