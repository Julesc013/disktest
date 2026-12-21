"""A03/A04/A09/A16/A24. An SSD write allowance survives a revised order."""
from dataclasses import replace
from tempfile import TemporaryDirectory
from unittest import TestCase

from .bench import Bench, SSD, ORDER, RULES, Report
from .test_decisions import profile
from disktest.controls import Command, ControlRequest, Effect, EffectReceipt
from disktest.evidence import new_journal, replay
from disktest.policy import plan
from disktest.session import Session


class PrincipalExposure(TestCase):
    def start(self, store=None):
        b = Bench(SSD)
        b.admit(replace(ORDER, long_step="write"))
        if store is not None:
            b.session = Session(b.plan, journal=store, session_id="budget")
            b.session.approve(b.plan)
        b.expect("baseline write flush compare")
        return b, b.session

    def test_completed_zero_followed_by_verify_needs_two_principal_passes(self):
        with TemporaryDirectory() as root, new_journal(root) as store:
            b, s = self.start(store)
            b.expect("zero flush wear verify post review")
            self.assertEqual(s.decision().grade, "PASS")
            self.assertTrue(s.control(ControlRequest(s.control_revision, None, Command.REOPEN)))
            verify = replace(ORDER, long_step="verify")
            for limit in (32, 63):
                with self.assertRaisesRegex(PermissionError, "principal"):
                    s.preview_reopen(plan(SSD, verify, profile("ssd", full_write_blocks=limit)))
                self.assertIsNone(s.reopen_preview)
            revised = plan(SSD, verify, profile("ssd", full_write_blocks=64))
            s.approve_reopen(s.preview_reopen(revised))
            b.plan = revised
            b.expect("baseline write flush compare pattern flush readback wear verify post review")
            self.assertEqual(s.decision().grade, "PASS")
            self.assertEqual(b.spans("pattern"), [(0, 32)])
            self.assertEqual(s.principal_blocks, 64)
            self.assertEqual(replay(root, s.journal_witness).history.principal_bytes, 64 * 512)

    def test_uncertainty_and_return_only_refund_proved_unsubmitted_bytes(self):
        for outcome, spent in ((Effect.ABSENT, 0), (Effect.COMPLETE, 32), (Effect.PARTIAL, 7)):
            with self.subTest(outcome=outcome):
                b, s = self.start()
                t = s.launch(s.choose(0), SSD, 0)
                s.settle(t, Report(None, "lost"), 0)
                live = replace(SSD, instance=2)
                s.settle(s.launch(s.choose(1), live, 1), Report(live, "ok"), 1)
                s.observe_return(live, actor_settled=True)
                with self.assertRaises(PermissionError):
                    s.preview_return(plan(live, b.order, RULES))
                s.resolve_effect(EffectReceipt(t, live, True, outcome, "native", 7 if spent == 7 else None))
                if spent:
                    with self.assertRaisesRegex(PermissionError, "principal"):
                        s.preview_return(plan(live, b.order, profile("ssd", full_write_blocks=31+spent)))
                p = plan(live, b.order, profile("ssd", full_write_blocks=32+spent))
                s.approve_return(s.preview_return(p), live)
                b.target = b.original = live
                b.now = 1
                b.expect("baseline write flush compare zero flush wear verify post review")
                self.assertEqual(s.principal_blocks, 32+spent)
                self.assertEqual(s.decision().grade, "PASS")

    def test_resuming_the_same_sweep_charges_only_its_unissued_suffix(self):
        b, s = self.start()
        t = s.launch(s.choose(0), SSD, 0, limit=7)
        s.settle(t, b.perform(t.action), 0)
        self.assertTrue(s.control(ControlRequest(s.control_revision, None, Command.END)))
        b.expect("flush verify post review")
        self.assertTrue(s.control(ControlRequest(s.control_revision, None, Command.REOPEN)))
        s.approve_reopen(s.preview_reopen())
        b.expect("zero flush wear verify post review")
        self.assertEqual(b.spans("zero"), [(0, 7), (7, 32)])
        self.assertEqual(s.decision().grade, "PASS")
        self.assertEqual(s.principal_blocks, 32)
