"""T10-45. Synthetic windows have no release or effect authority."""
from dataclasses import replace
import unittest

from disktest_core import incidents


class ComparableWindowTests(unittest.TestCase):
    def window(self, number, failures, size=8, **options):
        recipe = incidents.Exposure("epoch", "path", 3, "read", "direct", "steady", 512,
            tuple((512 * i, 512) for i in range(size)))
        samples = tuple(incidents.Sample(i, 0, "%d:%d" % (number, i),
                        "error" if i < failures else "exact") for i in range(size))
        return incidents.Window(recipe, number, samples, **options)

    def test_fixed_exposures_cover_all_specified_trends(self):
        for counts, expected in (((4, 1, 0, 0), "stable-candidate"), ((4, 2, 1), "improving"),
                                 ((1, 1, 1), "persistent"), ((1, 2, 4), "deteriorating"),
                                 ((3, 0, 1), "relapse"), ((3, 0, 1, 0, 0), "relapse")):
            windows = [self.window(i, n, separation="control-%d" % i) for i, n in enumerate(counts)]
            with self.subTest(counts=counts):
                self.assertEqual(incidents.trend(windows), expected)
                self.assertEqual(incidents.trend(windows, disqualified=True), "adverse")
        self.assertEqual(incidents.trend([self.window(0, 4), self.window(1, 4, 64)]), "incomparable")

    def test_retry_does_not_dilute_the_first_rate_and_events_can_arrive_out_of_order(self):
        w = self.window(0, 4)
        retries = tuple(incidents.Sample(0, i, "retry-%d" % i, "exact") for i in range(1, 12))
        changed = replace(w, samples=retries + tuple(reversed(w.samples)) + (w.samples[0],))
        audit = incidents.exposure_counts(changed)
        self.assertEqual((audit["failed"], audit["observed"], audit["planned"]), (4, 8, 8))
        self.assertEqual((audit["affected_bytes"], audit["planned_bytes"]), (2048, 4096))
        self.assertEqual(audit["retries"], 11)
        self.assertEqual(incidents.trend([w, self.window(1, 0), self.window(2, 0)]), "unseparated")

    def test_counter_reset_censoring_or_reuse_never_support_recovery(self):
        a, b, c = self.window(0, 2), self.window(1, 0), self.window(2, 0, separation="new-control")
        self.assertEqual(incidents.trend([c, a, b]), "stable-candidate")
        for field, value in (("generation", 4), ("path", "other"), ("load", "saturated"),
                             ("epoch", "other"), ("method", "cached"), ("mode", "compare")):
            other = replace(c, recipe=replace(c.recipe, **{field: value}))
            self.assertEqual(incidents.trend([a, b, other]), "incomparable")
        for bad in (replace(c, samples=c.samples[:-1]), replace(c, samples=b.samples),
                    replace(c, reset=True), replace(c, samples=(replace(c.samples[0], status="timeout"),)
                    + c.samples[1:]), replace(c, samples=(replace(c.samples[0], status="path"),)
                    + c.samples[1:]), replace(c, samples=c.samples + (replace(c.samples[0], status="error"),))):
            self.assertEqual(incidents.trend([a, b, bad]), "incomplete")

    def test_total_rate_cannot_hide_a_new_failing_range(self):
        a, b = self.window(0, 4), self.window(1, 1)
        swapped = replace(b, samples=tuple(replace(s, status="error" if s.slot == 6 else "exact")
                                          for s in b.samples))
        self.assertEqual(incidents.trend([a, swapped]), "new-region")
