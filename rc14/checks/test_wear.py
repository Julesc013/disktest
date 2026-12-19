"""Q3/A17–18. Synthetic decision boundaries. Inputs already have known units."""
import unittest
from dataclasses import replace

from .bench import Bench, GOOD, SSD, ORDER
from .test_decisions import profile


def observe(used, left=None, **settings):
    b = Bench(SSD)
    b.health = replace(GOOD, life_used=used, life_left=left)
    b.admit(replace(ORDER, discard=True), profile("ssd", **settings))
    b.expect("baseline read write flush compare wear")
    for _ in range(6):
        if b.step() == "review":
            break
    return b


class Wear(unittest.TestCase):
    def test_percentage_used_and_remaining_directions(self):
        for used, level in ((0, "normal"), (29, "normal"), (30, "notice"), (31, "notice"),
                            (49, "notice"), (50, "notice"), (51, "warning"), (79, "warning"),
                            (80, "warning"), (81, "reject"), (99, "reject"), (100, "exhausted"),
                            (101, "exhausted"), (255, "exhausted")):
            tests = [(used, None)]
            if used <= 100:
                tests.extend([(None, 100-used), (used, 100-used)])
            for values in tests:
                with self.subTest(values=values):
                    b = observe(*values)
                    self.assertEqual(b.session.wear_level, level)
                    self.assertEqual(b.session.decision().grade, "PASS" if used <= 80 else "FAIL")
                    self.assertEqual(b.discarded, used <= 80)

    def test_boundary_alternative_changes_only_the_approved_comparison(self):
        self.assertEqual(observe(80, used_max=79).session.decision().grade, "FAIL")
        self.assertEqual(observe(79, used_max=79).session.decision().grade, "PASS")

    def test_no_guess_on_missing_malformed_or_conflicting_metrics(self):
        for values in ((None, None), (70, 90), (95, 95), (True, None), (256, None),
                       (-1, None), (0.9, None), (None, 101), (None, False)):
            with self.subTest(values=values):
                b = observe(*values)
                self.assertIsNone(b.session.decision().grade)
                self.assertFalse(b.discarded)

    def test_invalid_thresholds_are_not_approved(self):
        for opts in (dict(used_max=-1), dict(used_max=48), dict(used_notice=70),
                     dict(used_warn_above=True), dict(used_max=100)):
            with self.assertRaises(ValueError):
                observe(12, **opts)
