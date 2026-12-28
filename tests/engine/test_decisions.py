"""A07–A10, A17–A22. Values here are synthetic policy discriminators."""
import json
import unittest
from dataclasses import replace

from .bench import GOOD, HDD, ORDER, RULES, SSD, Bench, Report


def profile(media, **changes):
    rules = json.loads(RULES)
    rules["profiles"][media].update(changes)
    return json.dumps(rules)


class Intake(unittest.TestCase):
    def test_conflicting_or_unsupported_inputs_transfer(self):
        for disk in (replace(HDD, brand="EMC"), replace(HDD, blocks=True),
                     replace(HDD, logical=520), replace(HDD, ordinary=False),
                     replace(HDD, exclusive=False), replace(HDD, supported=False),
                     replace(HDD, identity=""), replace(HDD, pi=4)):
            with self.subTest(target=disk):
                b = Bench(disk)
                b.admit()
                self.assertTrue(b.plan.transfer)
                self.assertEqual(b.calls, [])

    def test_write_permission_cannot_be_inferred(self):
        for target in (HDD, SSD):
            b = Bench(target)
            b.admit(replace(ORDER, allow_writes=False))
            self.assertTrue(b.plan.transfer)
            self.assertFalse(b.calls)

    def test_closed_data_and_exact_scalars(self):
        for policy in ("{", RULES.replace('"schema": 1', '"schema": 1, "schema": 1'),
                       RULES.replace('"schema": 1', '"schema": true'),
                       json.dumps(dict(json.loads(RULES), transfer=["EXAMPLE", " example "])),
                       profile("ssd", life_min=-1), profile("ssd", spare_min=101),
                       profile("ssd", write_limit_blocks=True),
                       profile("hdd", readback=1), profile("hdd", surface="format"),
                       profile("ssd", command="custom"), profile("ssd", surface="zero")):
            with self.subTest(policy=policy), self.assertRaises(ValueError):
                Bench().admit(policy=policy)

    def test_local_aliases_extend_the_hardware_data_without_replacing_it(self):
        from disktest.policy import plan
        extras = json.dumps(dict(json.loads(RULES), transfer=["EXAMPLE"]))
        for label in ("example"," EXAMPLE ","SUN","EMC","3PAR","DACstore"):
            self.assertIn("Array required",plan(replace(HDD, brand=label), ORDER, extras).transfer)
        self.assertFalse(plan(replace(HDD,brand="example"), ORDER, RULES).transfer)

    def test_approval_binds_one_preview(self):
        from disktest.policy import plan
        from disktest.session import Session
        first = plan(HDD, ORDER, RULES)
        revised = plan(HDD, ORDER, profile("hdd", readback=True))
        s = Session(revised)
        self.assertNotEqual(revised.digest, first.digest)
        self.assertEqual(s.choose(0).method, "approve")
        for preview in (first, replace(revised)):
            with self.assertRaises(PermissionError):
                s.approve(preview)
        s.approve(revised)
        with self.assertRaises(PermissionError):
            s.approve(revised)

    def test_no_launch_after_race_or_effect_substitution(self):
        b = Bench()
        b.admit()
        b.expect("baseline")
        s = b.session
        action = s.choose(0)
        for fake in (replace(action, method="discard"), replace(action, span=(0, 32))):
            with self.assertRaises(PermissionError):
                s.launch(fake, HDD, 0)
        with self.assertRaises(PermissionError):
            s.launch(action, replace(HDD, exclusive=False), 0)
        self.assertEqual(s.choose(0).method, "wait")
        self.assertFalse(b.spans("write"))


class Qualification(unittest.TestCase):
    def test_q1_full_readback_when_requested(self):
        b = Bench()
        b.admit(policy=profile("hdd", readback=True))
        b.expect("baseline write flush compare zero flush")
        self.assertIn("readback", b.session.decision().missing)
        b.expect("readback verify post review")
        self.assertEqual(b.spans("readback"), [(0, 32)])
        self.assertEqual(b.session.decision().grade, "PASS")

    def test_q2_growth_at_final_cannot_disappear(self):
        b = Bench()
        b.admit()
        b.inject("post", Report(HDD, "ok", replace(GOOD, media_errors=1)))
        b.expect("baseline write flush compare zero flush verify post wait")
        self.assertIsNone(b.session.decision().grade)
        # A second, lower count establishes a permanent contradiction.
        # A third unchanged post cannot make either reading disappear.
        b.expect("post review")
        self.assertEqual(b.session.attempts["post"],2)
        self.assertIn("counter-regression",b.session.concerns)
        self.assertIn("media-growth", b.session.decision().missing)

    def test_q3_thresholds_and_absent_wear(self):
        for life, spare, grade in ((20, 10, "PASS"), (0, 10, "FAIL"), (20, 9, "FAIL"),
                                   (None, 10, None), (20, None, None)):
            with self.subTest(life=life, spare=spare):
                b = Bench(SSD)
                b.health = replace(GOOD, life_left=life, spare=spare)
                b.admit(replace(ORDER, discard=True))
                b.expect("baseline read write flush compare wear")
                if grade == "PASS":
                    b.expect("discard verify post review")
                else:
                    # A settled policy rejection with fresh post needs no
                    # more identical polls. Missing telemetry still does.
                    b.expect("verify post review" if grade == "FAIL" else "verify post wait")
                    self.assertFalse(b.discarded)
                self.assertEqual(b.session.decision().grade, grade)

    def test_post_from_another_identity_is_never_attributed(self):
        b = Bench()
        b.admit()
        other = replace(HDD, identity="fixture-C")
        b.inject("post", Report(other, "ok", replace(GOOD, media_errors=2)))
        b.expect("baseline write flush compare zero flush verify post wait")
        self.assertIsNone(b.session.decision().grade)
        self.assertEqual(b.session.decision().failures, ())

    def test_no_read_credit_for_missing_write_or_busy_controller(self):
        b = Bench()
        b.admit()
        b.inject("zero", "busy", "busy")
        b.expect("baseline write flush compare zero read wait zero wait")
        self.assertIsNone(b.session.decision().grade)
        self.assertEqual(b.session.gaps(), ((0, 32),))
        b.expect("zero flush verify post review")
        self.assertEqual(b.session.decision().grade, "PASS")

    def test_unmatched_duplicate_and_late_completions(self):
        b = Bench()
        b.admit()
        s = b.session
        ticket = s.launch(s.choose(0), HDD, 0)
        with self.assertRaises(ValueError):
            s.settle(object(), Report(HDD, "ok", GOOD), 0)
        s.settle(ticket, Report(HDD, "ok", GOOD), 1)
        with self.assertRaises(ValueError):
            s.settle(ticket, Report(HDD, "ok", GOOD), 2)
        with self.assertRaises(ValueError):
            s.choose(0)
        self.assertEqual(s.choose(2).method, "write")

    def test_missing_baseline_retries_then_continues(self):
        b = Bench(SSD)
        b.admit()
        b.inject("baseline", Report(SSD, "ok"))
        b.expect("baseline wait baseline read")
        self.assertEqual(b.now, 1)
        self.assertIsNone(b.session.decision().grade)
