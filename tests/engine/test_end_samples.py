"""A03/A11/A16/A20. Optional opposite-end challenge within one reviewed allowance."""
from dataclasses import replace
from io import StringIO
from unittest import TestCase

from .bench import Bench, HDD, SSD, ORDER, Report
from .test_continuity import finish, revise
from .test_decisions import profile
from .test_file_workloads import exercise, report
from disktest.evidence import replay
from disktest.operator_io import export_prefix


class EndSamples(TestCase):
    def test_tail_needs_its_own_block_and_funding_with_no_extra_default_write(self):
        wanted = replace(ORDER, tail_sample=True)
        self.assertTrue(revise(HDD, wanted).transfer)
        self.assertTrue(revise(replace(SSD, blocks=1), wanted).transfer)
        self.assertTrue(revise(SSD, replace(wanted, allow_writes=False)).transfer)
        with self.assertRaises(ValueError):
            revise(SSD, replace(wanted, tail_sample=1))
        for enabled in (True, False):
            for disk in (HDD, SSD):
                with self.subTest(enabled=enabled, media=disk.media):
                    b = Bench(disk)
                    b.admit(replace(ORDER, tail_sample=enabled), profile("hdd", write_limit_blocks=2))
                    self.assertEqual(finish(b), "PASS")
                    spans = [(0, 1), (31, 32)] if enabled else [(0, 1)]
                    self.assertEqual(b.spans("write"), spans)
                    self.assertEqual(b.spans("compare"), spans)
                    self.assertEqual(b.spans(b.plan.surface), [(0, 32)])
                    if disk is HDD:
                        self.assertEqual(b.stable, bytes(32))

    def test_a_tail_fault_shares_the_exact_challenge_but_still_requires_stability(self):
        b = Bench(SSD)
        b.admit(replace(ORDER, tail_sample=True), profile("ssd", write_limit_blocks=2))
        b.inject("read", Report(SSD, "fault", hole=(31, 32)))
        self.assertEqual(finish(b), "PASS")
        self.assertCountEqual(b.spans("write"), [(0, 1), (31, 32)])
        self.assertEqual(b.spans("stability"), [(31, 32)])
        self.assertEqual(b.now, 2)
        self.assertEqual(b.session.surface.write_budget, 0)

    def test_real_file_ends_are_distinct_and_each_comparison_is_required(self):
        for unit in (512, 4096):
            for fault in (False, True):
                with self.subTest(unit=unit, fault=fault), exercise("read", unit, tail=True) as (s, worker, root, file):
                    disk = s.plan.target
                    for _ in range(18):
                        action = s.choose(0)
                        if action.method in ("wait", "review"):
                            break
                        t = s.launch(action, disk, 0)
                        if fault and action.method == "compare" and action.span == (8, 9):
                            file.write(8*unit, file.read(0, unit))
                        s.settle(t, report(s, worker, t), 0)
                    self.assertEqual(s.decision().grade, None if fault else "PASS")
                    self.assertEqual(file.read(0, unit), bytes([0xa5])*unit)
                    self.assertEqual(file.read(unit, 7*unit), bytes(7*unit))
                    self.assertEqual(file.read(8*unit, unit), bytes([0xa5 if fault else 0x5a])*unit)
                    state = replay(root, s.journal_witness)
                    self.assertTrue(state.verified and state.history.preview.tail_sample)
                    self.assertEqual(state.history.sample_bytes, 2*unit)
                    self.assertEqual(state.history.review.decision, s.decision())
                    out = StringIO()
                    export_prefix(root, s.journal_witness, out)
                    self.assertIn("Samples  first and last logical blocks", out.getvalue())

    def test_tail_amendment_neither_erases_a_known_effect_nor_repeats_the_surface(self):
        from .test_continuity import request
        from disktest.controls import Command
        for initial in (True, False):
            with self.subTest(tail=initial), exercise("read", tail=initial) as (s, worker, root, file):
                def complete():
                    for _ in range(20):
                        a = s.choose(0)
                        if a.method == "review":
                            return s.decision().grade
                        t = s.launch(a, s.plan.target, 0)
                        s.settle(t, report(s, worker, t), 0)
                    self.fail("no review")
                self.assertEqual(complete(), "PASS")
                self.assertTrue(request(s, Command.REOPEN))
                amended = revise(s.plan.target, replace(s.plan.order, tail_sample=not initial))
                if initial:
                    with self.assertRaises(PermissionError):
                        s.preview_reopen(amended)
                    self.assertTrue(request(s, Command.DECLINE))
                else:
                    s.approve_reopen(s.preview_reopen(amended))
                self.assertEqual(complete(), "PASS")
                self.assertEqual(s.attempts["read"], 1)
                self.assertEqual(s.attempts["write"], 2)
                self.assertEqual(replay(root, s.journal_witness).history.sample_bytes, 1024)
