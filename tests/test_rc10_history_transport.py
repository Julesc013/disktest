"""Durable state transport: actual isolated regular-file writer, no target."""
import errno
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from disktest_core import job_history, journal, runtime_errors


class DurableTransportTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="disktest-durable-transport-")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.log = job_history.HistoryFile()
        self.addCleanup(self.log.close)
        self.path = self.root / "job.jsonl"

    def open(self):
        self.log.open(self.path, lambda fd, status: True)
        self.assertIsNotNone(self.log._worker_pid)

    def test_durable_append_has_one_acknowledged_write_and_sync(self):
        self.open()
        payload = b'{"intent":"bounded synthetic command"}\n'
        worker_pid = self.log._worker_pid
        with mock.patch.object(self.log, '_worker_request', wraps=self.log._worker_request) as rpc:
            self.log.append(payload, synchronize=True)
        self.assertEqual([call.args[0] for call in rpc.call_args_list], ['write-sync'])
        self.assertEqual(self.log.bytes_written, len(payload))
        self.assertEqual(self.path.read_bytes(), payload)
        self.assertTrue(self.log.close())
        self.assertIsNone(self.log._worker_pid)
        with self.assertRaises(ChildProcessError):
            os.waitpid(worker_pid, os.WNOHANG)  # actual child already reaped

    def test_sync_failure_after_append_never_acknowledges_durability(self):
        trigger = self.root / 'fail-sync'
        actual_sync = os.fsync
        def controlled_sync(fd):
            if trigger.exists():
                raise OSError(errno.EIO, 'synthetic durable append sync failure')
            return actual_sync(fd)
        # Patch before fork: actual isolated worker observes a real sync fault.
        with mock.patch.object(os, 'fsync', side_effect=controlled_sync):
            self.open()
        trigger.touch()
        payload = b'{"intent":"unconfirmed"}\n'
        with self.assertRaisesRegex(runtime_errors.CheckError, 'synthetic durable append sync failure'):
            self.log.append(payload, synchronize=True)
        self.assertTrue(self.log.failed)
        self.assertEqual(self.path.read_bytes(), payload)  # attempted write, not durable acknowledgment
        self.assertEqual(self.log.bytes_written, len(payload))
        self.assertFalse(self.log.close())
        self.assertIsNone(self.log._worker_pid)

    def test_plain_append_does_not_claim_synchronized_completion(self):
        self.open()
        with mock.patch.object(self.log, '_worker_request', wraps=self.log._worker_request) as rpc:
            self.log.append(b'auxiliary\n', synchronize=False)
        self.assertEqual([call.args[0] for call in rpc.call_args_list], ['write'])
        self.assertEqual(self.path.read_bytes(), b'auxiliary\n')
        self.log.checkpoint()

    def test_prompt_reaping_has_short_initial_poll_and_still_waits_for_exit(self):
        # Controlled waitpid observations, no unrelated process is signaled.
        log = journal.EvidenceLog()
        log._worker_pid = 14325
        replies = [False, False, True]
        with mock.patch.object(log, '_worker_exited', side_effect=replies) as exited, \
                mock.patch.object(os, 'kill') as kill, \
                mock.patch.object(journal.time, 'sleep') as sleep:
            log._stop_worker()
        kill.assert_called_once()
        self.assertEqual(exited.call_count, len(replies))
        waits = [item.args[0] for item in sleep.call_args_list]
        self.assertEqual(len(waits), len(replies)-1)
        self.assertLessEqual(waits[0], .005)
        self.assertTrue(all(0 < delay <= .05 for delay in waits))


if __name__ == '__main__':
    unittest.main()
