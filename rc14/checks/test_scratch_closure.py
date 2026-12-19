"""A02/A14/A15/A19. An unavailable layout method does not own other objectives."""
from dataclasses import replace
import unittest

from .bench import Bench, ORDER, SSD


class ScratchClosure(unittest.TestCase):
    def admit(self, *labels):
        b = Bench(SSD)
        b.admit(replace(ORDER, scratch=True, discard=True))
        b.inject("label", *labels)
        return b

    def test_settled_no_effect_on_both_routes_leaves_explicit_scratch_claim_open(self):
        b = self.admit("unavailable-no-effect", "unavailable-no-effect")
        b.expect("baseline label")
        self.assertEqual(b.session.choose(0).route, "alternate")
        b.expect("label read write flush compare wear verify post wait")
        self.assertIn("scratch layout", b.session.decision().missing)
        self.assertIsNone(b.session.decision().grade)
        self.assertFalse(b.spans("clear"))
        self.assertFalse(b.discarded)
        self.assertEqual(len(b.spans("read")), 1)

        b.session.refresh_routes()
        b.expect("label activity health clear discard verify post review")
        self.assertEqual(b.session.decision().grade, "PASS")
        self.assertEqual(len(b.spans("read")), 1)

    def test_alternate_success_retains_layout_and_activity_requirements(self):
        b = self.admit("unavailable-no-effect")
        b.expect("baseline label")
        self.assertEqual(b.session.choose(0).route, "alternate")
        b.expect("label activity health read clear write flush compare wear discard verify post review")
        self.assertEqual(b.session.decision().grade, "PASS")

    def test_unknown_label_effect_and_active_firmware_prevent_data_dispatch(self):
        b = self.admit("unknown")
        b.expect("baseline label")
        self.assertEqual(b.session.choose(50_400).method, "reconcile")
        self.assertFalse(b.spans("read"))
        self.assertFalse(b.spans("discard"))

        b = self.admit()
        b.inject("activity", "active", "active")
        b.expect("baseline label activity wait activity wait")
        self.assertFalse(b.spans("read"))
        self.assertIsNone(b.session.decision().grade)
