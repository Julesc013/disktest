"""Hand-authored action traces. No reference to implementation internals."""
import unittest
from dataclasses import replace

from .bench import BAD, COUNTER, GOOD, HDD, LARGE, ORDER, SSD, TOTAL, Bench, Report

SCRATCH = replace(ORDER, scratch=True, discard=True)
LABEL = "baseline label activity health path"
SSD_IO = "read clear write flush compare wear"
HDD_START = "baseline write flush compare"
HDD_IO = HDD_START + " zero flush"


def counter_case():
    b = Bench(SSD)
    b.inject("baseline", Report(SSD, "ok", GOOD))
    b.health = COUNTER
    b.admit(SCRATCH)
    return b


class FourJourneys(unittest.TestCase):
    def test_A01_ordinary_hpe_hdd(self):
        b = Bench()
        b.admit()
        self.assertEqual(b.events, ["inspect", "QO000007", "HPE", "log", "preview", "approve"])
        b.expect(HDD_IO + " verify post review")
        self.assertEqual(b.spans("zero"), [(0, 32)])
        self.assertEqual(b.spans("compare"), [(0, 1)])
        self.assertEqual(b.stable, bytes(32))
        self.assertEqual(b.session.decision().grade, "PASS")
        self.assertFalse(b.session.decision().missing)

    def test_A01_order_overrides_generic_inquiry(self):
        for brand in ("3par", " SUN ", "Emc"):
            b = Bench()
            b.admit(replace(ORDER, brand=brand))
            self.assertEqual(b.events[-1], "STOP")
            self.assertIn(brand.strip().upper(), b.plan.transfer)
            self.assertEqual(b.calls, [])

    def test_A01_no_persistence_no_pass_or_whole_rewrite(self):
        b = Bench()
        b.inject("flush", "ok", "busy", "busy")
        b.admit()
        b.expect(HDD_START + " zero flush wait flush wait")
        self.assertIsNone(b.session.decision().grade)
        self.assertIn("persistence", b.session.decision().missing)
        self.assertEqual(b.now, 3)
        b.expect("flush verify post review")
        self.assertEqual(b.spans("zero"), [(0, 32)])
        self.assertEqual(b.session.decision().grade, "PASS")

    def test_A02_post_label_change_does_not_cancel_read(self):
        b = counter_case()
        b.expect(LABEL + " " + SSD_IO + " discard verify post review")
        self.assertEqual(b.spans("read"), [(0, 32)])
        self.assertEqual(b.spans("write"), [(0, 1)])
        self.assertEqual(b.session.decision().grade, "PASS")
        self.assertIn("path-confirmed", b.session.resolutions)
        self.assertEqual(b.session.counter_change, (10, 11))

    def test_A02_evidence_persists_despite_clean_post(self):
        b = counter_case()
        b.inject("health", Report(SSD, "ok", replace(COUNTER, media_errors=1)))
        b.expect(LABEL)
        self.assertIsNone(b.session.decision().grade)
        # The old schedule waited indefinitely after the confirmed drop.
        b.expect(SSD_IO + " verify post review")
        self.assertEqual(b.session.attempts["post"],1)
        self.assertIn("counter-regression",b.session.concerns)
        self.assertIsNone(b.session.decision().grade)
        self.assertIn("media-growth", b.session.decision().missing)
        self.assertFalse(b.discarded)

    def test_A02_path_uncertain_does_other_work_without_discard(self):
        b = counter_case()
        b.inject("path", "unknown", "unknown")
        b.expect(LABEL + " " + SSD_IO + " verify post wait path wait")
        self.assertIsNone(b.session.decision().grade)
        self.assertIn("path", b.session.decision().missing)
        self.assertFalse(b.discarded)
        b.expect("path discard verify post review")
        self.assertEqual(b.session.decision().grade, "PASS")

    def test_A02_foreign_actor_excludes_io(self):
        b = counter_case()
        b.inject("activity", "active", "active")
        b.expect("baseline label activity wait activity wait")
        self.assertFalse(b.spans("read"))
        b.expect("activity health path read")

    def test_A03_14TB_finish_tail_before_repair(self):
        b = Bench(LARGE)
        hole = (BAD, BAD + 1)
        b.inject("read", Report(LARGE, "fault", hole=hole))
        b.admit()
        b.expect("baseline read read")
        self.assertEqual(b.session.gaps(), (hole,))
        self.assertIsNone(b.session.decision().grade)
        b.expect("read write flush compare write flush compare wear wait stability verify post review")
        self.assertEqual(b.spans("read"), [(0, TOTAL), (BAD+1, TOTAL), hole])
        self.assertEqual(b.spans("write"), [hole, (0, 1)])
        self.assertEqual(b.spans("stability"), [hole])
        self.assertEqual(b.now, 2)
        self.assertFalse(b.session.gaps())
        self.assertEqual(b.session.decision().grade, "PASS")

    def test_A03_persist_zero_after_exact_4096_byte_gap(self):
        disk = replace(HDD, blocks=TOTAL)
        b = Bench(disk)
        hole = (1_000_000, 1_000_008)
        b.inject("zero", Report(disk, "fault", hole=hole, unsubmitted="simulated-cut"))
        b.inject("flush", "ok", "busy")
        b.admit()
        b.expect(HDD_START + " zero zero zero flush wait")
        self.assertEqual(b.spans("zero"), [(0, TOTAL), (hole[1], TOTAL), hole])
        self.assertIn("persistence", b.session.decision().missing)
        self.assertIsNone(b.session.decision().grade)
        b.expect("flush verify post review")
        self.assertEqual(b.session.decision().grade, "PASS")

    def test_A03_worker_progress_is_not_coverage(self):
        b = Bench(LARGE)
        b.admit()
        b.expect("baseline")
        action = b.session.choose(0)
        ticket = b.session.launch(action, LARGE, 0)
        b.session.progress(ticket, 14_000_000_000_000)
        self.assertEqual(b.session.gaps(), ((0, TOTAL),))
        self.assertIsNone(b.session.decision().grade)
        self.assertEqual(b.session.choose(0).method, "settle")

    def test_A04_unplug_during_zero_same_node_new_wwn(self):
        b = Bench()
        b.inject("zero", "lost")
        b.admit()
        b.expect(HDD_START + " zero wait")
        b.target = replace(HDD, identity="fixture-B", instance=2)
        b.expect("identify wait identify wait")
        self.assertEqual(b.calls[5:], [("identify", None)] * 2)
        self.assertEqual(b.session.possible, (0, 32))
        self.assertIsNone(b.session.decision().grade)
        self.assertEqual(b.session.gaps(), ((0, 32),))
        b.target = replace(HDD, instance=3)
        b.expect("identify")
        self.assertEqual(b.session.choose(b.now).method, "reconcile")
        self.assertIsNone(b.session.decision().grade)
        self.assertEqual(b.spans("zero"), [(0, 32)])
