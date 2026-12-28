"""A09/A17/A18/A20. Never silently discard an adverse or contradictory reading."""
import unittest
from dataclasses import replace

from .bench import Bench, HDD, SSD, GOOD, ORDER, RULES, Report
from disktest.intake import Intake


class Uncertainty(unittest.TestCase):
    def test_counter_reset_between_inspection_and_baseline(self):
        for inspected in (GOOD, replace(GOOD, media_errors=1)):
            ui = Intake(RULES, simulation=True, allow_writes=True)
            for response in (HDD, inspected, ORDER.number, ORDER.brand, "none", "approve"):
                ui.answer(response)
            b = Bench()
            b.session, b.order, b.allow = ui.session, ORDER, True
            b.expect("baseline write flush compare zero flush verify post")
            if inspected == GOOD:
                self.assertEqual(b.session.decision().grade, "PASS")
            else:
                self.assertIsNone(b.session.decision().grade)
                self.assertIn("counter-regression", b.session.decision().missing)
                self.assertEqual(b.session.inspection, inspected)

    def test_uncertain_counter_survives_later_clean_status_without_a_false_fail(self):
        for reply in (GOOD, replace(GOOD, media_errors=1)):
            b = Bench()
            b.admit()
            b.inject("post", Report(HDD, "unknown", reply))
            b.expect("baseline write flush compare zero flush verify post wait post")
            if reply == GOOD:
                self.assertEqual(b.session.decision().grade, "PASS")
            else:
                self.assertIsNone(b.session.decision().grade)
                self.assertIn("uncertain-health", b.session.decision().missing)
                self.assertEqual(b.session.concerns["uncertain-health"].first, reply)
                # The clean second reading cannot reverse the uncertain
                # increase. More idle post requests cannot adjudicate it.
                b.expect("review")
                self.assertEqual(b.session.attempts["post"],2)
                self.assertIsNone(b.session.decision().grade)

    def test_ambiguous_wear_prevents_optional_discard(self):
        b = Bench(SSD)
        b.admit(replace(ORDER, discard=True))
        b.inject("wear", Report(SSD, "unknown", replace(GOOD, life_left=0)))
        b.expect("baseline read write flush compare wear")
        for _ in range(18):
            b.step()
        self.assertFalse(b.discarded)
        self.assertIsNone(b.session.decision().grade)
        self.assertIn("uncertain-health", b.session.decision().missing)

    def test_non_attributable_reading_never_creates_a_target_finding(self):
        b = Bench()
        b.admit()
        other = replace(HDD, identity="unrelated")
        b.inject("post", Report(other, "unknown", replace(GOOD, media_errors=17)))
        b.expect("baseline write flush compare zero flush verify post")
        self.assertIn("custody", b.session.decision().missing)
        self.assertNotIn("uncertain-health", b.session.decision().missing)
        self.assertIsNone(b.session.decision().grade)

    def test_baseline_wear_cannot_disappear_before_a_better_reading(self):
        b = Bench(SSD)
        b.admit(replace(ORDER, discard=True))
        b.inject("baseline", Report(SSD, "ok", replace(GOOD, life_left=0)))
        for _ in range(16):
            b.step()
        self.assertFalse(b.discarded)
        self.assertIn("early-wear", b.session.decision().missing)
        self.assertIsNone(b.session.decision().grade)

    def test_partial_first_baseline_cannot_hide_an_adverse_counter(self):
        b = Bench()
        b.admit()
        b.inject("baseline", Report(HDD, "ok", replace(GOOD, non_medium=None, media_errors=1)))
        b.expect("baseline wait baseline write flush compare zero flush verify post")
        self.assertIsNone(b.session.decision().grade)
        self.assertIn("counter-regression", b.session.decision().missing)
        self.assertEqual(b.session.concerns["counter-regression"].prior.media_errors, 1)
