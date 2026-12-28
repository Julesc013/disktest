"""A13/A19. A firmware receipt contributes only the diagnostic it proves."""
from dataclasses import replace
import unittest

from .bench import Bench, HDD, ORDER, RULES, SSD
from disktest.intake import Intake
from disktest.model import Report
from disktest.policy import plan

METHOD = "extended-self-test"


class ExtendedSelfTest(unittest.TestCase):
    def admit(self, choice="write", target=HDD, *, discard=False, end=""):
        disk = replace(target, extended_self_test_supported=True)
        b = Bench(disk)
        b.admit(replace(ORDER, long_step=choice, extended_self_test=True, discard=discard))
        b.expect("baseline " + (end or "write flush compare zero flush"))
        return b

    def start(self, bench):
        s = bench.session
        a = s.choose(bench.now)
        self.assertEqual(a.method, METHOD)
        self.assertIsNone(a.span)
        return s.launch(a, bench.target, bench.now)

    def witness(self, b, ticket, outcome):
        from disktest.model import SelfTestOutcome, SelfTestReceipt
        return Report(b.target, "ok", self_test=SelfTestReceipt(ticket, SelfTestOutcome[outcome]))

    def test_confirmed_capability_binds_the_approved_choice(self):
        required = replace(ORDER, extended_self_test=True)
        self.assertIsNotNone(plan(HDD, required, RULES).transfer)
        disk = replace(HDD, extended_self_test_supported=True)
        self.assertIsNone(plan(disk, required, RULES).transfer)
        self.assertNotEqual(plan(disk, ORDER, RULES).scope_digest, plan(disk, required, RULES).scope_digest)
        with self.assertRaises(ValueError):
            plan(disk, replace(required, extended_self_test=1), RULES)
        self.assertIsNotNone(plan(replace(disk, extended_self_test_supported=1), required, RULES).transfer)
        self.assertIsNotNone(plan(disk, replace(required, brand="Sun"), RULES).transfer)

    def test_intake_exposes_the_requested_diagnostic(self):
        b = Bench(replace(HDD, extended_self_test_supported=True))
        i = Intake(RULES, simulation=True, allow_writes=True, long_step="verify", extended_self_test=True)
        for answer in (b.target, b.health, ORDER.number, ORDER.brand, "none", "approve"):
            self.assertTrue(i.prompt)
            i.answer(answer)
        self.assertTrue(i.preview.order.extended_self_test)
        self.assertEqual(i.preview.surface, "pattern")
        self.assertIsNotNone(i.session)

    def test_start_is_no_credit_and_long_running_actor_excludes_other_dispatches(self):
        b = self.admit()
        s = b.session
        covered_before = s.gaps()
        ticket = self.start(b)
        s.settle(ticket, Report(b.target, "ok"), 10)
        self.assertEqual(s.choose(63 * 3600).method, "settle")
        self.assertIn(METHOD, s.decision().missing)
        self.assertIsNone(s.decision().grade)
        s.settle(ticket, self.witness(b, ticket, "PASSED"), 63 * 3600)
        b.now = 63 * 3600
        b.expect("verify post review")
        self.assertEqual(s.gaps(), covered_before)
        self.assertEqual(s.decision().grade, "PASS")
        self.assertEqual(s.attempts[METHOD], 1)

    def test_stale_receipt_keeps_the_ownership_and_obligation_open(self):
        b = self.admit()
        s = b.session
        ticket = self.start(b)
        for prior in (replace(ticket, sequence=ticket.sequence - 1), replace(ticket)):
            # Separate sessions can allocate the same sequence for the same action.
            s.settle(ticket, self.witness(b, prior, "PASSED"), 10)
            self.assertEqual(s.choose(10).method, "settle")
            self.assertNotIn(METHOD, s.proofs)
            self.assertIsNone(s.decision().grade)
        s.settle(ticket, self.witness(b, ticket, "PASSED"), 11)
        b.now = 11
        b.expect("verify post review")

    def test_quiescent_unattributed_or_aborted_cannot_trigger_discard_or_retry(self):
        for result in ("UNATTRIBUTED", "ABORTED", "UNSUPPORTED"):
            with self.subTest(result=result):
                b = self.admit("read", SSD, discard=True, end="read write flush compare wear")
                s = b.session
                ticket = self.start(b)
                s.settle(ticket, self.witness(b, ticket, result), 0)
                # The previous wait/wait/wait witness left a settled command
                # with no automatic route to new evidence. Let an operator
                # review it, retaining the no-retry and no-discard contract.
                b.expect("verify post review")
                self.assertIn(METHOD, s.decision().missing)
                self.assertIsNone(s.decision().grade)
                self.assertEqual(s.attempts[METHOD], 1)
                self.assertFalse(b.discarded)

    def test_renewed_approval_retries_only_inconclusive_idle_diagnostics(self):
        from disktest.controls import Command
        from disktest.execution import control
        for outcome in ("UNATTRIBUTED", "ABORTED", "UNSUPPORTED", "MEDIA_FAILURE"):
            with self.subTest(outcome=outcome):
                b = self.admit()
                s = b.session
                first = self.start(b)
                s.settle(first, self.witness(b, first, outcome), 0)
                b.expect("verify post")
                self.assertTrue(control(s, Command.END))
                self.assertTrue(control(s, Command.REOPEN))
                preview = s.preview_reopen()
                self.assertIs(s.diagnostics[METHOD].ticket, first)
                s.approve_reopen(preview)
                if outcome == "MEDIA_FAILURE":
                    self.assertEqual(s.decision().grade, "FAIL")
                    self.assertEqual(s.choose(60).method, "post")
                    continue
                retry = self.start(b)
                self.assertNotEqual(first.sequence, retry.sequence)
                s.settle(retry, self.witness(b, retry, "PASSED"), 0)
                b.expect("post review")
                self.assertEqual(s.decision().grade, "PASS")
                self.assertEqual(len(b.spans("zero")), 1)

    def test_attributed_failure_survives_healthy_final_observation(self):
        b = self.admit("read", SSD, discard=True, end="read write flush compare wear")
        s = b.session
        ticket = self.start(b)
        s.settle(ticket, self.witness(b, ticket, "MEDIA_FAILURE"), 0)
        b.expect("verify post")
        self.assertIn(METHOD, s.decision().failures)
        self.assertNotIn(METHOD, s.decision().missing)
        self.assertEqual(s.decision().grade, "FAIL")
        self.assertFalse(b.discarded)
        self.assertIn("discard", s.decision().missing)
        b.expect("review")

    def test_established_failure_cannot_hide_an_unresolved_final_observation(self):
        b = self.admit()
        s = b.session
        ticket = self.start(b)
        s.settle(ticket, self.witness(b, ticket, "MEDIA_FAILURE"), 0)
        b.inject("post", "unknown")
        b.expect("verify post wait")
        self.assertIn("final health",s.decision().missing)
        self.assertEqual(s.decision().grade,"FAIL")
        b.expect("post review")
        self.assertEqual(s.attempts["post"],2)
        self.assertEqual(s.attempts[METHOD],1)
        self.assertFalse(s.decision().missing)

    def test_verify_leaves_the_compared_pattern_and_still_checks_layout(self):
        from .bench import pattern
        b = self.admit("verify", end="write flush compare pattern flush readback")
        ticket = self.start(b)
        b.session.settle(ticket, self.witness(b, ticket, "PASSED"), 0)
        b.expect("verify post review")
        self.assertEqual(b.stable, bytes(pattern(i) for i in range(32)))
        self.assertFalse(b.spans("zero"))
        self.assertFalse(b.spans("discard"))

    def test_firmware_can_be_the_explicit_principal_when_policy_allows(self):
        from disktest.model import LayoutObservation, LayoutState
        from disktest.session import Session
        from .test_decisions import profile

        disk = replace(HDD, extended_self_test_supported=True)
        order = replace(ORDER, long_step="smart")
        blank = LayoutObservation(disk, LayoutState.BLANK)
        self.assertIsNotNone(plan(disk, order, RULES, layout=blank).transfer)
        rules = profile("hdd", allow_firmware_long_step=True)
        self.assertIsNotNone(plan(HDD, order, rules).transfer)
        labelled = LayoutObservation(disk, LayoutState.LABELLED)
        self.assertIsNotNone(plan(disk, order, rules, layout=labelled).transfer)

        b = Bench(disk)
        b.plan = plan(disk, order, rules, layout=blank)
        b.session = Session(b.plan)
        b.session.approve(b.plan)
        b.layout = False
        b.order, b.allow = order, True
        b.expect("baseline write flush compare")
        ticket = self.start(b)
        b.session.settle(ticket, self.witness(b, ticket, "PASSED"), 0)
        b.expect("verify post review")
        self.assertEqual(b.session.decision().grade, "PASS")
        self.assertFalse(any(b.spans(m) for m in ("read", "zero", "pattern", "readback")))
        self.assertNotIn("read", b.session.proofs)
        self.assertNotIn("zero", b.session.proofs)

    def test_option_cannot_replace_separately_required_full_readback(self):
        from .test_decisions import profile
        disk = replace(HDD, extended_self_test_supported=True)
        order = replace(ORDER, long_step="smart")
        rules = profile("hdd", readback=True, allow_firmware_long_step=True)
        self.assertIn("compared zero", plan(disk, order, rules).transfer)
