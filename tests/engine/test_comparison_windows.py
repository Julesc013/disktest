"""A03/A16/A19/A20/A24. A comparison claims only its settled generation and window."""
from dataclasses import replace
from unittest import TestCase

from .bench import Bench, HDD, ORDER, Report
from .test_decisions import profile
from disktest.controls import Command, ControlRequest


class ComparisonWindows(TestCase):
    def start(self, mode):
        b = Bench()
        b.admit(replace(ORDER, long_step=mode), profile("hdd", readback=mode == "write"))
        b.expect("baseline write flush compare " + ("pattern" if mode == "verify" else "zero") + " flush")
        return b

    def test_partial_windows_both_mandatory_comparisons_and_delayed_ack(self):
        for mode in ("verify", "write"):
            with self.subTest(mode=mode):
                b = self.start(mode)
                s = b.session
                first = s.launch(s.choose(0), HDD, 0, limit=7)
                s.progress(first, 32*512)
                self.assertEqual(s.surface.coverage.count("compared"), 0)
                s.settle(first, b.perform(first.action), 0)
                self.assertEqual(s.surface.coverage.gaps("compared"), ((7, 32),))
                self.assertNotIn("readback", s.proofs)
                self.assertIn("readback", s.decision().missing)
                self.assertEqual(s.choose(0).span, (7, 32))
                second = s.launch(s.choose(0), HDD, 0, limit=2)
                s.settle(second, Report(HDD, "busy"), 0)
                b.expect("verify post wait")
                self.assertIsNone(s.decision().grade)
                self.assertEqual(s.choose(b.now).span, (7, 32))
                b.expect("readback post review")
                self.assertEqual(b.spans("readback"), [(0, 7), (7, 32)])
                self.assertEqual(s.surface.coverage.count("compared"), 32)
                self.assertGreater(s.proofs["post"], s.proofs["readback"])
                self.assertEqual(s.decision().grade, "PASS")

    def test_late_reply_from_another_ticket_is_never_a_whole_match(self):
        b = self.start("verify")
        s = b.session
        t = s.launch(s.choose(0), HDD, 0)
        s.settle(t, Report(HDD, "ok", captured_for=replace(t)), 0)
        self.assertIn("readback", s.decision().missing)
        self.assertEqual(s.surface.coverage.count("compared"), 0)
        b.expect("verify post wait readback post review")
        self.assertEqual(s.decision().grade, "PASS")

    def test_reinstated_sample_only_invalidates_its_own_compared_block(self):
        b = Bench()
        b.admit(replace(ORDER, long_step="verify"))
        b.expect("baseline")
        s = b.session
        self.assertTrue(s.control(ControlRequest(s.control_revision, None, Command.SKIP, "write")))
        b.expect("pattern flush readback verify post review")
        self.assertEqual(s.surface.coverage.count("compared"), 32)
        self.assertTrue(s.control(ControlRequest(s.control_revision, None, Command.REOPEN, "write")))
        s.approve_reopen(s.preview_reopen())
        b.expect("write flush compare")
        self.assertEqual(s.surface.coverage.gaps("compared"), ((0, 1),))
        self.assertNotIn("readback", s.proofs)
        b.expect("pattern flush readback verify post review")
        self.assertEqual(b.spans("pattern"), [(0, 32), (0, 1)])
        self.assertEqual(b.spans("readback"), [(0, 32), (0, 1)])
        self.assertEqual(s.decision().grade, "PASS")

    def test_malformed_limit_or_equivalent_boolean_lba_cannot_issue_an_effect(self):
        b = Bench()
        b.admit()
        b.expect("baseline")
        s = b.session
        for span in ((False, True), (0.0, 1), (0, 1.0)):
            with self.subTest(span=span), self.assertRaises(PermissionError):
                s.launch(replace(s.choose(0), span=span), HDD, 0)
        self.assertIsNone(s.active)
        self.assertEqual(s.surface.write_budget, 1)
