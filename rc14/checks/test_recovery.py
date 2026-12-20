"""Adverse timing, faulty providers and resource independence."""
import unittest
from dataclasses import replace

from .bench import Bench, GOOD, HDD, SSD, ORDER, Report
from .test_journeys import counter_case, HDD_START, LABEL


class Recovery(unittest.TestCase):
    def test_ambiguous_mutation_is_never_replayed_as_busy(self):
        for method, target, before, order in (
                ("zero", HDD, HDD_START, ORDER),
                ("discard", SSD, "baseline read write flush compare wear", replace(ORDER, discard=True)),
                ("write", HDD, "baseline", ORDER)):
            with self.subTest(method=method):
                b = Bench(target)
                b.inject(method, "unknown")
                b.admit(order)
                b.expect(before + " " + method)
                self.assertEqual(b.session.choose(50_400).method, "reconcile")
                self.assertIsNone(b.session.decision().grade)
                self.assertEqual(len(b.spans(method)), 1)
                self.assertEqual(b.session.possible, b.spans(method)[0])

    def test_no_reissue_when_zero_fault_range_is_invalid(self):
        b = Bench()
        b.admit()
        b.inject("zero", Report(HDD, "fault", hole=(0, 33)))
        b.expect(HDD_START + " zero")
        self.assertEqual(b.session.choose(600).method, "reconcile")
        self.assertEqual(b.session.gaps(), ((0, 32),))

    def test_partial_received_contents_do_not_prove_completion(self):
        b = Bench()
        b.admit()
        b.inject("zero", "unknown")
        b.expect(HDD_START + " zero")
        with self.assertRaises(PermissionError):
            b.session.reconcile(HDD, settled=False, absent=True)
        self.assertIsNone(b.session.decision().grade)
        b.session.reconcile(HDD, settled=True, absent=True)
        b.expect("wait zero flush verify post review")
        self.assertEqual(b.session.decision().grade, "PASS")

    def test_repeat_read_error_gets_a_scoped_write_and_fresh_read(self):
        b = Bench(SSD)
        b.admit()
        error = Report(SSD, "fault", hole=(5, 6))
        b.inject("read", error, "ok", error)
        b.expect("baseline read read read write flush compare")
        self.assertEqual(b.spans("write"), [(5, 6)])
        self.assertEqual(b.session.gaps(), ((5, 6),))
        b.expect("read write flush compare wear wait stability verify post review")
        self.assertEqual(b.spans("read"), [(0, 32), (6, 32), (5, 6), (5, 6)])
        self.assertEqual(b.session.decision().grade, "PASS")

    def test_two_adjacent_read_faults_cannot_hide_each_other(self):
        b = Bench(SSD)
        b.admit()
        b.inject("read", Report(SSD, "fault", hole=(4, 5)), Report(SSD, "fault", hole=(5, 6)))
        b.expect("baseline read read read read read")
        self.assertEqual(b.spans("read")[-2:], [(4, 5), (5, 6)])
        b.expect("write flush compare write flush compare write flush compare wear wait stability stability")
        self.assertEqual(b.spans("stability"), [(4, 5), (5, 6)])
        b.expect("verify post review")
        self.assertEqual(b.session.decision().grade, "PASS")

    def test_missing_field_does_not_mask_confirmed_adverse_field(self):
        b = Bench(SSD)
        b.admit()
        b.inject("wear", Report(SSD, "ok", replace(GOOD, spare=0, life_left=None)))
        b.expect("baseline read write flush compare wear")
        self.assertIn("spare", b.session.decision().failures)

    def test_a_late_path_change_requires_another_post(self):
        b = Bench(SSD)
        b.admit()
        b.expect("baseline read write flush compare wear verify")
        b.health = replace(GOOD, non_medium=12)
        b.expect("post path")
        self.assertIsNone(b.session.decision().grade)
        b.expect("post review")
        self.assertEqual(b.session.decision().grade, "PASS")

    def test_hourly_monitoring_does_not_issue_write_retries(self):
        b = Bench(SSD)
        b.admit()
        b.inject("read", Report(SSD, "fault", hole=(5, 12)))
        b.expect("baseline read read read write flush compare wear")
        self.assertEqual(b.spans("write"), [(0, 1)])
        self.assertIsNone(b.session.decision().grade)
        b.expect("verify post")  # unfunded repair cannot suppress safe closing observations
        self.assertIn("budget", b.session.choose(0).reason)
        self.assertEqual(b.session.choose(0).method, "wait")

    def test_host_outage_does_not_manufacture_fail_or_busy_loop(self):
        b = counter_case()
        b.inject("path", *(["unknown"] * 1000))
        b.expect(LABEL + " read clear write flush compare wear verify post")
        while b.now < 50_400:
            self.assertLess(len(b.calls), 900)
            self.assertIn(b.step(), ("wait", "path"))
        self.assertIsNone(b.session.decision().grade)
        self.assertEqual(b.spans("read"), [(0, 32)])
        self.assertEqual(b.spans("write"), [(0, 1)])
        b.program["path"].clear()
        b.expect("path discard verify post review")
        self.assertEqual(b.session.decision().grade, "PASS")
