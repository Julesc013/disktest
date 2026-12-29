"""A04/A09–A11/A13/A16/A21. Admission must lead to an affordable finish."""
from dataclasses import replace
import json
import unittest

from .bench import Bench, HDD, SSD, ORDER, RULES, Report
from .test_decisions import profile
from disktest.model import LayoutObservation, LayoutState, SelfTestReceipt, SelfTestOutcome
from disktest.controls import Command, ControlRequest, Effect, EffectReceipt
from disktest.policy import plan


class Feasibility(unittest.TestCase):
    def test_transfer_floor_is_independent_of_explicit_aliases(self):
        disk = replace(HDD, brand="Dell EMC")
        for extra in ([], ["special"]):
            data = json.dumps(dict(json.loads(RULES), transfer=extra))
            for brand in (" SUN ", "3par", "emc", *extra):
                self.assertTrue(plan(disk, replace(ORDER, brand=brand), data).transfer)
            self.assertIsNone(plan(disk, replace(ORDER, brand="Dell"), data).transfer)

    def test_blank_dependent_order_needs_bound_blank_observation(self):
        for method in ("read", "smart"):
            disk = replace(SSD, extended_self_test_supported=True)
            rules = profile("ssd", allow_firmware_long_step=True)
            order = replace(ORDER, long_step=method)
            for state in LayoutState:
                p = plan(disk, order, rules, layout=LayoutObservation(disk, state))
                self.assertEqual(bool(p.transfer), state is not LayoutState.BLANK)
            self.assertTrue(plan(disk, order, rules).transfer)

    def test_aggregate_obligations_exact_fit_and_one_short(self):
        for n in (3, 4):
            b = Bench(SSD)
            b.admit()
            b.inject("read", *(Report(SSD, "fault", hole=(4+i, 5+i)) for i in range(n)))
            b.expect("baseline " + "read " * (2*n + 1))
            self.assertEqual(b.session.surface.budget_short(), n == 4)
            for _ in range(35):
                if b.step() == "review":
                    break
            if n == 3:
                self.assertEqual(b.session.decision().grade, "PASS")
            else:
                self.assertIsNone(b.session.decision().grade)
                self.assertEqual(b.session.surface.write_budget, 1)
                self.assertIn("budget", b.session.choose(b.now).reason)
                from disktest.console import status_rows
                from disktest.execution import control
                self.assertTrue(control(b.session,Command.INTERRUPT))
                view = "\n".join(status_rows(b.session,b.now))
                self.assertIn("sample write budget short by 1 block",view)
                self.assertIn("End run",view)
                self.assertIn("cannot increase",view)
                self.assertNotIn("automatic",view)
                self.assertIsNone(b.session.decision().grade)
                self.assertTrue(b.spans("post"))

    def test_new_smart_revision_does_not_reuse_a_spent_attempt(self):
        target = replace(SSD, extended_self_test_supported=True)
        order = replace(ORDER, long_step="read", extended_self_test=True)
        b = Bench(target)
        b.admit(order)
        s = b.session
        b.expect("baseline read write flush compare wear")
        for attempt in (1, 2):
            self.assertEqual(s.choose(0).method, "extended-self-test")
            ticket = s.launch(s.choose(0), target, 0)
            self.assertEqual(s.choose(0).method, "settle")
            s.settle(ticket, Report(target, "ok", self_test=SelfTestReceipt(
                ticket, SelfTestOutcome.PASSED)), 0)
            b.expect("verify post review")
            self.assertEqual(s.attempts["extended-self-test"], attempt)
            self.assertEqual(s.decision().grade, "PASS")
            if attempt == 1:
                self.assertTrue(s.control(ControlRequest(s.control_revision, None, Command.REOPEN)))
                revised = plan(target, replace(order, long_step="verify"), RULES)
                s.approve_reopen(s.preview_reopen(revised))
                b.plan = revised  # the independent byte checker also needs the new pattern contract
                b.expect("baseline pattern flush readback wear")
        self.assertEqual(b.spans("write"), [(0, 1)])

    def test_loss_requires_reviewed_funding_and_repeats_only_invalidated_work(self):
        b = Bench()
        b.admit()
        b.expect("baseline write flush compare")
        s = b.session
        t = s.launch(s.choose(0), HDD, 0)
        s.settle(t, Report(None, "lost"), 0)
        live = replace(HDD, instance=2)
        s.settle(s.launch(s.choose(1), live, 1), Report(live, "ok"), 1)
        s.observe_return(live, actor_settled=True)
        s.resolve_effect(EffectReceipt(t, live, True, Effect.ABSENT, "witness"))
        with self.assertRaisesRegex(PermissionError, "budget"):
            s.preview_return(plan(live, ORDER, RULES))
        self.assertFalse(s.approved)
        funded = plan(live, ORDER, profile("hdd", write_limit_blocks=2))
        preview = s.preview_return(funded)
        self.assertEqual(s.surface.write_budget, 0)
        s.approve_return(preview, live)
        self.assertEqual(s.surface.write_budget, 1)
        b.original = b.target = live
        b.now = 1
        b.expect("baseline write flush compare zero flush verify post review")
        self.assertEqual(s.decision().grade, "PASS")
        self.assertEqual(s.surface.write_budget, 0)

    def test_active_reservation_is_not_an_extra_required_sample(self):
        b = Bench()
        b.admit()
        b.expect("baseline")
        s = b.session
        ticket = s.launch(s.choose(0), HDD, 0)
        self.assertEqual(s.surface.write_budget, 0)
        self.assertNotIn("sample write budget", s.decision().missing)
        s.settle(ticket, Report(HDD, "unknown"), 0)
        self.assertNotIn("sample write budget", s.decision().missing)
        self.assertIn("uncertain effect", s.decision().missing)
        s.resolve_effect(EffectReceipt(ticket, HDD, True, Effect.ABSENT, "not-submitted"))
        self.assertEqual(s.surface.write_budget, 1)

    def test_skip_then_restore_requires_enough_retry_allowance(self):
        b = Bench()
        rules = json.loads(RULES)
        rules["retry_write_blocks"] = 0
        b.admit(policy=json.dumps(rules))
        b.expect("baseline")
        s = b.session
        self.assertTrue(s.control(ControlRequest(s.control_revision, None, Command.SKIP, "write")))
        b.expect("zero flush verify post review")
        self.assertTrue(s.control(ControlRequest(s.control_revision, None, Command.REOPEN, "write")))
        with self.assertRaisesRegex(PermissionError, "retry"):
            s.preview_reopen()
        self.assertIsNone(s.reopen_preview)
        self.assertEqual(b.spans("write"), [])

    def test_changing_policy_cannot_forget_an_unfunded_challenge(self):
        b = Bench(SSD)
        b.admit()
        b.inject("read", Report(SSD, "fault", hole=(2, 7)))
        b.expect("baseline read read read")
        s = b.session
        self.assertTrue(s.control(ControlRequest(s.control_revision, None, Command.END)))
        b.expect("verify post review")
        self.assertTrue(s.control(ControlRequest(s.control_revision, None, Command.REOPEN)))
        def revised(funds):
            return plan(SSD, ORDER, profile("ssd", write_limit_blocks=funds),
                        layout=LayoutObservation(SSD, LayoutState.BLANK))
        with self.assertRaisesRegex(PermissionError, "budget"):
            s.preview_reopen(revised(5))
        s.approve_reopen(s.preview_reopen(revised(6)))
        for _ in range(24):
            if b.step() == "review":
                break
        self.assertEqual(b.spans("write"), [(2, 7), (0, 1)])
        self.assertEqual(b.spans("read"), [(0, 32), (7, 32), (2, 7)])
        self.assertEqual(s.surface.write_budget, 0)
        self.assertEqual(s.decision().grade, "PASS")
