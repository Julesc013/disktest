"""Q3/A17–18. Synthetic decision boundaries. Inputs already have known units."""
import unittest
from dataclasses import replace

from .bench import Bench, GOOD, ORDER, RULES, SSD
from disktest.model import LayoutObservation, LayoutState
from disktest.policy import plan
from disktest.session import Session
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
        for used, level in ((0, "normal"), (29, "normal"), (30, "normal"), (49, "normal"),
                            (50, "warning"), (51, "warning"), (79, "warning"), (80, "warning"),
                            (81, "warning"), (90, "warning"), (99, "warning"), (100, "exhausted"),
                            (101, "exhausted"), (255, "exhausted")):
            tests = [(used, None)]
            if used <= 100:
                tests.extend([(None, 100-used), (used, 100-used)])
            for values in tests:
                with self.subTest(values=values):
                    b = observe(*values)
                    self.assertEqual(b.session.wear_level, level)
                    self.assertEqual(b.session.decision().grade, "PASS" if used < 100 else "FAIL")
                    self.assertEqual(b.discarded, used < 100)

    def test_boundary_alternative_changes_only_the_approved_comparison(self):
        for used, grade, level in ((60, "PASS", "normal"), (80, "PASS", "warning"),
                                   (89, "PASS", "warning"), (90, "FAIL", "reject"),
                                   (100, "FAIL", "exhausted")):
            with self.subTest(used=used):
                b = observe(used, used_warn_at=80, used_fail_at=90)
                self.assertEqual(b.session.wear_level, level)
                self.assertEqual(b.session.decision().grade, grade)
                self.assertEqual(b.discarded, grade == "PASS")

    def test_threshold_edit_requires_approval_of_new_plan(self):
        blank = LayoutObservation(SSD, LayoutState.BLANK)
        default = plan(SSD, ORDER, RULES, layout=blank)
        revised = plan(SSD, ORDER, profile("ssd", used_fail_at=90), layout=blank)
        self.assertNotEqual(default.scope_digest, revised.scope_digest)
        session = Session(revised)
        with self.assertRaises(PermissionError):
            session.approve(default)
        session.approve(revised)

    def test_no_guess_on_missing_malformed_or_conflicting_metrics(self):
        for values in ((None, None), (70, 90), (95, 95), (True, None), (256, None),
                       (-1, None), (0.9, None), (None, 101), (None, False)):
            with self.subTest(values=values):
                b = observe(*values)
                self.assertIsNone(b.session.decision().grade)
                self.assertFalse(b.discarded)

    def test_invalid_thresholds_are_not_approved(self):
        for opts in (dict(used_fail_at=-1), dict(used_fail_at=49), dict(used_fail_at=50),
                     dict(used_warn_at=101), dict(used_warn_at=True), dict(used_fail_at=101),
                     dict(used_fail_at=90.0), dict(used_max=80)):
            with self.assertRaises(ValueError):
                observe(12, **opts)
