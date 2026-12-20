"""A21/A23. A synchronized outage across twelve independent model sessions."""
from collections import Counter
from unittest import TestCase

from .bench import COUNTER, GOOD, ORDER, RULES, SSD, Bench, Report
from ..policy import plan
from ..session import Session


class ObservationScheduling(TestCase):
    def test_real_selector_spreads_recurring_checks_without_longer_intervals(self):
        horizon = 14 * 3600
        for stagger in (False, True):
            arrivals = Counter()
            lags = []
            for i in range(12):
                b = Bench(SSD)
                b.admit()
                b.session = Session(b.plan, observation_slot=5*i if stagger else None)
                b.session.approve(b.plan)
                b.inject("baseline", Report(SSD, "ok", GOOD))
                b.health = COUNTER
                times = []
                for _ in range(3500):
                    action = b.session.choose(b.now)
                    if action.method == "path" and b.now < horizon:
                        b.inject("path", "unknown")
                        times.append(b.now)
                    if b.step() == "review":
                        break
                self.assertEqual(b.session.decision().grade, "PASS")
                self.assertEqual(b.spans("read"), [(0, 32)])
                self.assertEqual(b.spans("write"), [(0, 1)])
                self.assertTrue(times)
                self.assertLessEqual(max(right-left for left, right in zip(times, times[1:])), 60)
                arrivals.update(times)
                lags.append(b.now-horizon)
            self.assertEqual(sum(arrivals.values()), 10140)
            self.assertEqual(max(arrivals.values()), 12)
            self.assertEqual(max(count for when, count in arrivals.items() if when >= 180),
                             1 if stagger else 12)
            self.assertLessEqual(max(lags), 60)

    def test_invalid_slots_do_not_select_any_dispatch(self):
        preview = plan(SSD, ORDER, RULES)
        for invalid in (True, -1, 60, 1.5, "0"):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                Session(preview, observation_slot=invalid)
