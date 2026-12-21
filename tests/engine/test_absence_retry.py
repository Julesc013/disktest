"""A16/A21/A23. An empty submission cannot buy another immediate turn."""
from unittest import TestCase
from .bench import Bench, HDD, Report
from .test_journeys import HDD_START
from disktest.controls import Effect, EffectReceipt


class AbsenceRetry(TestCase):
    def test_proved_absence_never_spins_or_requires_an_extra_pass(self):
        b = Bench()
        b.admit()
        b.expect(HDD_START)
        s = b.session
        for n in range(128):
            a = s.choose(b.now)
            self.assertEqual(a.method, "zero")
            ticket = s.launch(a, HDD, b.now)
            s.settle(ticket, Report(HDD, "unknown"), b.now)
            self.assertEqual(s.choose(b.now + 600).method, "reconcile")
            self.assertFalse(s.resolve_effect(EffectReceipt(ticket, HDD, True, Effect.UNKNOWN, "no proof")))
            self.assertTrue(s.resolve_effect(EffectReceipt(ticket, HDD, True, Effect.ABSENT, "no submit")))
            s.refresh_routes()
            wait = s.choose(b.now)
            self.assertEqual((wait.method, wait.wake), ("wait", b.now + min(60, 2**n)))
            self.assertIsNone(s.decision().grade)
            b.now = wait.wake
        b.expect("zero flush verify post review")
        self.assertEqual(b.spans("zero"), [(0, 32)])
        self.assertFalse(b.spans("read"))
        self.assertEqual(s.decision().grade, "PASS")

    def test_limited_dispatch_defers_the_requested_objective(self):
        b = Bench()
        b.admit()
        b.expect(HDD_START)
        s = b.session
        ticket = s.launch(s.choose(0), HDD, 0, limit=4)
        s.settle(ticket, Report(HDD, "unknown"), 0)
        s.resolve_effect(EffectReceipt(ticket, HDD, True, Effect.ABSENT, "unsubmitted"))
        self.assertEqual(s.choose(0).method, "wait")
        self.assertEqual(s.choose(1).span, (0, 32))
