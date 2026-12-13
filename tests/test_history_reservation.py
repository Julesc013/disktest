"""T10-56. Real allocation on a private temporary filesystem, no device access."""
from contextlib import ExitStack
import errno
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from disktest import history_segments, job_history, runtime_errors
from support.workflow import environment


class HistoryReservationTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.parent = os.open(folder.name, os.O_DIRECTORY | os.O_RDONLY)
        self.addCleanup(os.close, self.parent)

    def test_each_job_holds_distinct_allocated_blocks_and_no_directory_entry(self):
        with ExitStack() as resources:
            inodes = set()
            for _ in range(8):
                fd = history_segments.reserve_space(self.parent, 65536)
                resources.callback(os.close, fd)
                info = os.fstat(fd)
                self.assertEqual(info.st_dev, os.fstat(self.parent).st_dev)
                self.assertNotIn(info.st_ino, inodes)
                inodes.add(info.st_ino)
                self.assertEqual(info.st_nlink, 0)
                self.assertGreaterEqual(info.st_blocks * 512, 65536)
                self.assertEqual(info.st_size, 65536)
                self.assertFalse(os.get_inheritable(fd))
            self.assertEqual(list(self.root.iterdir()), [])

    def test_a_competing_allocation_cannot_borrow_the_first_or_leave_a_name(self):
        first = history_segments.reserve_space(self.parent, 8192)
        try:
            with patch.object(os, "posix_fallocate", side_effect=OSError(errno.ENOSPC, "competing writer")), \
                    self.assertRaises(runtime_errors.CheckError):
                history_segments.reserve_space(self.parent, 8192)
            self.assertEqual(os.fstat(first).st_size, 8192)
            self.assertEqual(list(self.root.iterdir()), [])
        finally:
            os.close(first)

    def test_apparent_length_without_blocks_is_not_a_reservation(self):
        def sparse(fd, start, length):
            os.ftruncate(fd, length)
        with patch.object(os, "posix_fallocate", sparse), self.assertRaises(runtime_errors.CheckError):
            history_segments.reserve_space(self.parent, 65536)

    def test_held_reservation_survives_rollover_and_releases_before_close(self):
        device, config, runner, probe, ui = environment("hpe-hdd")
        config.recovery_state_dir = str(self.root)
        from disktest import execution_flow
        flow = execution_flow.Execution(device, config, runner, probe, ui)
        history = job_history.JobHistory(device, config, flow.policy, flow.plan, runner)
        try:
            history.reserve_closure()
            first = history.reservation
            self.assertGreaterEqual(os.fstat(first).st_size, 8 * job_history.RECORD_LIMIT)
            history._handover()
            self.assertEqual(history.reservation, first)
            history.reserve_closure()
            self.assertEqual(history.reservation, first)
            self.assertFalse(os.get_inheritable(first))
        finally:
            history.close()
        self.assertIsNone(history.reservation)
        with self.assertRaises(OSError):
            os.fstat(first)

    def test_refusal_is_before_the_first_intent_and_closes_no_unrelated_fd(self):
        device, config, runner, probe, ui = environment("sata-ssd")
        config.recovery_state_dir = str(self.root)
        from disktest import execution_flow
        flow = execution_flow.Execution(device, config, runner, probe, ui)
        with patch.object(history_segments, "reserve_space", side_effect=runtime_errors.CheckError("allocation lost")), \
                patch.object(job_history.JobHistory, "needs_reservation", return_value=True), \
                self.assertRaisesRegex(runtime_errors.CheckError, "allocation lost"):
            job_history.JobHistory(device, config, flow.policy, flow.plan, runner)
        self.assertTrue(ui.log_failed)
        self.assertTrue(runner.blocked_reason)
        self.assertFalse(list(self.root.glob("*.decision.json")))
        self.assertTrue(all(b"command.intent" not in path.read_bytes() for path in self.root.glob("*.jsonl")))
        self.assertTrue(os.fstat(self.parent).st_ino)
