"""Independent cut points for a receipt that could describe a real effect."""
from dataclasses import replace
import unittest

from .bench import Bench, HDD, ORDER, RULES, Report
from .test_journeys import HDD_START


class EffectResolution(unittest.TestCase):
    def interrupted(self, lost=False):
        b = Bench()
        b.admit()
        b.expect(HDD_START)
        s = b.session
        ticket = s.launch(s.choose(0), b.target, 0)
        s.settle(ticket, Report(None if lost else b.target, "lost" if lost else "unknown"), 0)
        return b, ticket

    def test_partial_effect_credits_only_the_confirmed_prefix(self):
        from disktest.controls import Effect, EffectReceipt
        b, ticket = self.interrupted()
        s = b.session
        # Independent observer establishes the settled prefix. Its bytes
        # are deliberately still unflushed at the time the parent learns it.
        b.inject("zero", Report(HDD, "fault", hole=(12, 32)))
        b.perform(ticket.action)
        self.assertTrue(s.resolve_effect(EffectReceipt(ticket, b.target, True, Effect.PARTIAL,
                                                       "observer-prefix", 12)))
        self.assertEqual(s.gaps(), ((12, 32),))
        self.assertIn("persistence", s.decision().missing)
        b.expect("zero flush verify post review")
        self.assertEqual(b.spans("zero"), [(0, 32), (12, 32)])

    def test_ambiguous_worker_never_earns_absence_from_a_stale_receipt(self):
        from disktest.controls import Effect, EffectReceipt
        b, ticket = self.interrupted()
        s = b.session
        for receipt in (EffectReceipt(replace(ticket), HDD, True, Effect.ABSENT, "stale"),
                        EffectReceipt(ticket, HDD, False, Effect.ABSENT, "worker-still-running"),
                        EffectReceipt(ticket, replace(HDD, identity="other"), True, Effect.ABSENT, "alias"),
                        EffectReceipt(ticket, HDD, True, Effect.PARTIAL, "invalid", 33)):
            with self.assertRaises(PermissionError):
                s.resolve_effect(receipt)
        self.assertFalse(s.resolve_effect(EffectReceipt(ticket, HDD, True, Effect.UNKNOWN, "unknown")))
        self.assertEqual(s.gaps(), ((0, 32),))
        self.assertEqual(s.possible, (0, 32))
        self.assertEqual(s.choose(50_400).method, "reconcile")
        self.assertIsNone(s.decision().grade)

    def test_return_after_lost_custody_requires_receipt_and_a_fresh_preview(self):
        from disktest.controls import Effect, EffectReceipt
        from disktest.policy import plan
        b, ticket = self.interrupted(lost=True)
        s = b.session
        original = s.plan
        replacement = replace(HDD, identity="replacement", instance=2)
        returned = replace(HDD, instance=3)
        action = s.choose(1)
        s.settle(s.launch(action, replacement, 1), Report(replacement, "ok"), 1)
        self.assertIsNone(s.returned)
        next_observation = s.choose(2).wake
        self.assertEqual(next_observation, 3)
        action = s.choose(next_observation)
        s.settle(s.launch(action, returned, next_observation), Report(returned, "ok"), next_observation)
        s.observe_return(returned, actor_settled=True)
        self.assertEqual(s.choose(next_observation).method, "reconcile")
        with self.assertRaises(PermissionError):
            s.preview_return(plan(returned, ORDER, RULES))
        s.resolve_effect(EffectReceipt(ticket, returned, True, Effect.ABSENT, "verified-absent"))
        from .test_decisions import profile
        with self.assertRaises(PermissionError):
            s.preview_return(plan(returned, ORDER, RULES))
        new_plan = plan(returned, ORDER, profile("hdd", write_limit_blocks=2))
        with self.assertRaises(PermissionError):
            s.preview_return(replace(new_plan, surface="pattern"))
        stale = s.preview_return(new_plan)
        current = s.preview_return(new_plan)
        with self.assertRaises(PermissionError):
            s.approve_return(stale, returned)
        with self.assertRaises(PermissionError):
            s.approve_return(current, replacement)
        s.approve_return(current, returned)
        self.assertEqual(s.plan.target, returned)
        self.assertFalse(s.plan.target.matches(original.target))
        self.assertTrue(s.approved)
        self.assertEqual(s.choose(next_observation).method, "baseline")
        self.assertIsNone(s.decision().grade)
        ticket2 = s.launch(s.choose(next_observation), returned, next_observation)
        self.assertNotEqual(ticket.sequence, ticket2.sequence)

        s.settle(ticket2, Report(returned, "ok", b.health), next_observation)
        self.assertEqual(s.surface.write_budget, 1)
        self.assertEqual(s.choose(next_observation).method, "write")
