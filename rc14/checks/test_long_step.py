"""A01/A07/A09/A16/A19–21. Long step is independent of firmware diagnostics."""
import json
import unittest
from dataclasses import replace

from .bench import Bench, HDD, ORDER, RULES, SSD, Report
from ..policy import plan


class LongStep(unittest.TestCase):
    def test_four_choices_and_whole_pattern_comparison(self):
        for disk in (HDD, SSD):
            for choice, method in (("auto", "zero" if disk == HDD else "read"),
                                   ("read", "read"), ("write", "zero"), ("verify", "pattern")):
                with self.subTest(medium=disk.media, choice=choice):
                    b = Bench(disk)
                    if choice == "read":
                        b.layout = False  # even the HDD is initially blank in this control
                    b.admit(replace(ORDER, long_step=choice))
                    for _ in range(20):
                        if b.step() == "review":
                            break
                    self.assertEqual(b.spans(method), [(0, 32)])
                    self.assertEqual(b.spans("readback"), [(0, 32)] if choice == "verify" else [])
                    if choice == "verify":
                        self.assertNotEqual(b.stable[2], b.stable[3])
                        self.assertLess(b.events.index("pattern"), b.events.index("readback"))
                    if method == "zero":
                        self.assertEqual(b.stable, bytes(32))
                    self.assertEqual(b.session.decision().grade, "PASS")
                    self.assertEqual(bool(b.spans("wear")), disk == SSD)

    def test_hdd_read_does_not_invent_blank_layout_after_sample(self):
        b = Bench()
        b.admit(replace(ORDER, long_step="read"))
        b.expect("baseline read write flush compare verify post wait")
        self.assertIn("end layout", b.session.decision().missing)
        self.assertIsNone(b.session.decision().grade)
        self.assertFalse(b.spans("clear"))

    def test_verify_swapped_blocks_prevent_pass(self):
        b = Bench()
        b.admit(replace(ORDER, long_step="verify"))
        b.expect("baseline write flush compare pattern flush")
        self.assertIn("readback", b.session.decision().missing)
        b.stable[2], b.stable[3] = b.stable[3], b.stable[2]
        b.expect("readback")
        self.assertIn("comparison", b.session.decision().failures)
        self.assertEqual(b.spans("pattern"), [(0, 32)])

    def test_override_cannot_erase_required_readback_or_exceed_limits(self):
        rules = json.loads(RULES)
        rules["profiles"]["hdd"]["readback"] = True
        self.assertTrue(plan(HDD, replace(ORDER, long_step="read"), json.dumps(rules)).transfer)
        self.assertTrue(plan(replace(SSD, blocks=10**8), replace(ORDER, long_step="verify"), RULES).transfer)
        self.assertTrue(plan(SSD, replace(ORDER, long_step="write", allow_writes=False), RULES).transfer)
        with self.assertRaises(ValueError):
            plan(HDD, replace(ORDER, long_step="unrecognised"), RULES)

    def test_order_brand_wins_over_corporate_string_but_not_ownership(self):
        disk = replace(HDD, brand="Dell EMC")
        self.assertIsNone(plan(disk, replace(ORDER, brand="Dell"), RULES).transfer)
        for brand in ("3par", " Emc ", "Sun"):
            self.assertTrue(plan(disk, replace(ORDER, brand=brand), RULES).transfer)
        self.assertTrue(plan(replace(disk, ordinary=False), replace(ORDER, brand="Dell"), RULES).transfer)

    def test_scope_digest_is_distinct_from_policy_digest(self):
        p = plan(SSD, ORDER, RULES)
        for other in (plan(SSD, replace(ORDER, discard=True), RULES),
                      plan(replace(SSD, instance=2), ORDER, RULES),
                      plan(SSD, replace(ORDER, long_step="read"), RULES)):
            self.assertEqual(p.digest, other.digest)
            self.assertNotEqual(p.scope_digest, other.scope_digest)
        self.assertEqual(p.scope_digest, plan(SSD, ORDER, RULES).scope_digest)

    def test_persistent_zero_shifts_to_observation_without_time_granting_more_writes(self):
        b = Bench()
        hole = (4, 5)
        b.inject("zero", Report(HDD, "fault", hole=hole), "ok",
                 *([Report(HDD, "fault", hole=hole)] * 1000))
        b.admit()
        for _ in range(2400):
            if b.now >= 50400:
                break
            b.step()
        self.assertGreaterEqual(b.now, 50400)
        self.assertLessEqual(len(b.spans("zero")), 2 + json.loads(RULES)["retry_write_blocks"])
        self.assertTrue(b.spans("monitor"))
        self.assertEqual(b.session.gaps(), (hole,))
        self.assertIsNone(b.session.decision().grade)

    def test_no_credit_for_nonsettled_pattern(self):
        b = Bench()
        b.admit(replace(ORDER, long_step="verify"))
        b.inject("pattern", "unknown")
        b.expect("baseline write flush compare pattern")
        self.assertEqual(b.session.choose(50400).method, "reconcile")
        self.assertFalse(b.spans("readback"))
        self.assertIsNone(b.session.decision().grade)
