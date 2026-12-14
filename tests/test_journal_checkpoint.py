"""T10-46/49/56. Every checkpoint still checks its own held destination."""
import os
from pathlib import Path
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from disktest import journal, log_backing, process_supervision, runtime_errors


class CheckpointTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.log = journal.EvidenceLog("debug", role="internal-debug")
        self.addCleanup(self.log.close)
        self.ui = SimpleNamespace(internal_log=self.log, log=None, _fallback=lambda message: None,
                                  log_failed=False, output_failed=False)
        self.path = self.root / "private.jsonl"
        self.stamps = self.root / "observations"
        self.reject = self.root / "reject"
        self.stall = self.root / "stall"
        self.device = object()
        original = log_backing.log_directory_guard

        def guard(fd, info, device, simulated=False):
            with self.stamps.open("a") as stream:
                stream.write("%d %s %d\n" % (os.getpid(), simulated, info.st_ino))
            if self.stall.exists():
                time.sleep(10)
            if self.reject.exists():
                raise runtime_errors.CheckError("Synthetic location lost")
            if not simulated:
                # A live-style dispatch must carry the actual selected target.
                if device is not self.device:
                    raise AssertionError("Wrong target")
                return True
            return original(fd, info, device, simulated=True)
        guard_patch = patch.object(log_backing, "log_directory_guard", guard)
        guard_patch.start()
        self.addCleanup(guard_patch.stop)
        self.log.open(self.path, lambda fd, info: True)
        self.runner = SimpleNamespace(simulated=True)

    def test_each_synthetic_check_uses_the_owned_supervised_writer_and_syncs(self):
        before = self.log._worker_pid
        self.assertGreater(before, 0)
        with patch.object(self.log, "_worker_request", wraps=self.log._worker_request) as calls:
            for _ in range(3):
                log_backing.checkpoint_log(self.ui, self.device, self.runner)
        stamps = self.stamps.read_text().splitlines()
        self.assertEqual(stamps, ["%d True %d" % (before, self.root.stat().st_ino)] * 3)
        self.assertEqual([c.args[0] for c in calls.call_args_list].count("sync"), 3)
        self.assertEqual(self.log._worker_pid, before)
        self.assertFalse(self.ui.log_failed)

    def test_physical_style_guard_still_runs_with_current_target_outside_the_writer(self):
        self.runner.simulated = False
        with patch.object(process_supervision, "supervised_io", wraps=process_supervision.supervised_io) as run:
            log_backing.checkpoint_log(self.ui, self.device, self.runner)
        self.assertEqual(run.call_count, 1)
        pid, simulated, inode = self.stamps.read_text().split()
        self.assertNotIn(int(pid), (os.getpid(), self.log._worker_pid))
        self.assertEqual((simulated, int(inode)), ("False", self.root.stat().st_ino))

    def test_rejection_after_a_clean_check_stops_and_blocks_further_work(self):
        log_backing.checkpoint_log(self.ui, self.device, self.runner)
        self.reject.touch()
        with self.assertRaisesRegex(runtime_errors.CheckError, "Synthetic location lost"):
            log_backing.checkpoint_log(self.ui, self.device, self.runner)
        self.assertTrue(self.ui.log_failed and self.ui.output_failed and self.log.failed)
        self.assertEqual(len(self.stamps.read_text().splitlines()), 2)

    def test_stalled_directory_check_blocks_sync_and_settles_the_writer(self):
        self.stall.touch()
        self.log.io_timeout = 0.35
        pid = self.log._worker_pid
        with patch.object(self.log, "_worker_request", wraps=self.log._worker_request) as calls:
            with self.assertRaises(runtime_errors.CheckError):
                log_backing.checkpoint_log(self.ui, self.device, self.runner)
        self.assertEqual([call.args[0] for call in calls.call_args_list], ["verify-simulated"])
        self.assertTrue(self.log.failed and self.ui.log_failed)
        self.assertIsNone(self.log._worker_pid)
        with self.assertRaises(ChildProcessError):
            os.waitpid(pid, os.WNOHANG)

    def test_replaced_file_never_reaches_sync(self):
        self.path.rename(self.root / "old")
        self.path.touch(mode=0o600)
        with patch.object(self.log, "_worker_request", wraps=self.log._worker_request) as calls:
            with self.assertRaises(runtime_errors.CheckError):
                log_backing.checkpoint_log(self.ui, self.device, self.runner)
        self.assertNotIn("sync", [c.args[0] for c in calls.call_args_list])
        self.assertTrue(self.ui.log_failed and self.ui.output_failed)
        self.assertEqual(self.path.read_bytes(), b"")
