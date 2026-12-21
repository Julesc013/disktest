"""A03/A04/A13/A16/A20/A24. Faults between file windows and reapprovals."""
from dataclasses import replace
from unittest import TestCase
from unittest.mock import patch

from .bench import RULES
from .test_file_workloads import exercise, report
from disktest.controls import Command, ControlRequest
from disktest.evidence import replay
from disktest.file_provider import FileWorker
from disktest.policy import plan


class FileBoundaries(TestCase):
    def run_to(self, s, worker, method):
        for _ in range(20):
            action = s.choose(s.clock)
            if action.method == method:
                return action
            t = s.launch(action, s.plan.target, s.clock)
            s.settle(t, report(s, worker, t), s.clock)
        self.fail("did not reach " + method)

    def test_a_whole_block_short_is_still_short_for_read_and_pattern_compare(self):
        for mode, op in (("read", "read"), ("verify", "readback")):
            with self.subTest(mode=mode), exercise(mode) as (s, worker, root, file):
                action = self.run_to(s, worker, op)
                t = s.launch(action, s.plan.target, 0)
                actual = file.read
                with patch.object(file, "read", side_effect=lambda off, size: actual(off, size-512)):
                    receipt = worker.execute(t)
                self.assertEqual(receipt.result, "unknown")
                s.settle(t, receipt, 0)
                self.assertIsNone(s.decision().grade)
                self.assertNotIn(op, s.proofs)
                self.assertIn("readback" if mode == "verify" else "surface", s.decision().missing)
                s.clock = 60
                self.run_to(s, worker, "review")
                self.assertEqual(s.decision().grade, "PASS")

    def test_new_sweep_does_not_reuse_a_previously_valid_generation(self):
        with exercise("verify") as (s, worker, root, file):
            self.run_to(s, worker, "review")
            original = file.path.read_bytes()
            for step in ("write", "verify"):
                self.assertTrue(s.control(ControlRequest(s.control_revision, None, Command.REOPEN)))
                p = plan(s.plan.target, replace(s.plan.order, long_step=step), RULES)
                s.approve_reopen(s.preview_reopen(p))
                if step == "write":
                    self.run_to(s, worker, "review")
            self.run_to(s, worker, "readback")
            regenerated = file.path.read_bytes()
            self.assertNotEqual(original, regenerated)
            self.assertTrue(FileWorker(s, file).pattern.matches(0, regenerated))
            t = s.launch(s.choose(0), s.plan.target, 0)
            with patch.object(file, "read", return_value=original):
                s.settle(t, worker.execute(t), 0)
            self.assertIn("comparison", s.decision().missing)
            self.assertIsNone(replay(root, s.journal_witness).history.review.decision.grade)

    def test_changed_lease_between_reopen_preview_and_approval_revokes_scope(self):
        with exercise("verify") as (s, worker, root, file):
            self.run_to(s, worker, "review")
            self.assertTrue(s.control(ControlRequest(s.control_revision, None, Command.REOPEN)))
            preview = s.preview_reopen()
            with patch.object(s.binding, "observe", return_value=replace(s.binding.opened, handle=object())):
                with self.assertRaises(PermissionError):
                    s.approve_reopen(preview)
            self.assertTrue(s.lost)
            self.assertFalse(s.approved)
            self.assertEqual(replay(root, s.journal_witness).history.review.decision, s.decision())

    def test_scope_change_after_the_first_window_blocks_the_second_submission(self):
        with exercise("write") as (s, worker, root, file):
            action = self.run_to(s, worker, "zero")
            t = s.launch(action, s.plan.target, 0)
            submitted = []
            write = file.write
            def first(offset, data):
                submitted.append(offset)
                result = write(offset, data)
                s.binding.observe = lambda: replace(s.binding.opened, handle=object())
                return result
            with patch("disktest.file_provider._MAX_CHUNK", 1024), patch.object(file, "write", side_effect=first):
                receipt = worker.execute(t)
            self.assertEqual(submitted, [0])
            s.settle(t, receipt, 0)
            self.assertTrue(s.lost)
            self.assertIs(s.effect_ticket, t)
            self.assertTrue(replay(root, s.journal_witness).history.unresolved)
