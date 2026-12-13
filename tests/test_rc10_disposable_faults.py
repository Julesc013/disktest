"""Real supervised workers on unnamed ordinary files. Device behavior stays simulated."""
import errno
import os
import stat
import tempfile
import unittest

from disktest_core import process_supervision, runtime_errors
from support.workflow import session
from test_rc10_recovery import ReadFaultRunner


BLOCK = 4096
OFFSET = 2 * BLOCK
ORIGINAL = b"".join(bytes([i]) * BLOCK for i in range(1, 6))


class DisposableFaultTests(unittest.TestCase):
    def setUp(self):
        fixture = tempfile.TemporaryFile()
        self.addCleanup(fixture.close)
        self.fd = fixture.fileno()
        self.assertTrue(stat.S_ISREG(os.fstat(self.fd).st_mode))
        self.assertEqual(os.pwrite(self.fd, ORIGINAL, 0), len(ORIGINAL))
        os.fsync(self.fd)

    def invoke(self, callback, **kwargs):
        return process_supervision.supervised_io("Temporary file fault", callback,
            pass_fds=(self.fd,), **kwargs)

    def assert_contents(self, replacement):
        expected = ORIGINAL[:OFFSET] + replacement + ORIGINAL[OFFSET + len(replacement):]
        self.assertEqual(os.fstat(self.fd).st_size, len(expected))
        self.assertEqual(os.pread(self.fd, len(expected), 0), expected)

    def test_supervised_real_read_and_injected_eio_feed_the_recovery_decision(self):
        # A single backing block represents the suspect location. All surrounding
        # commands, SMART records and logical capacity are synthetic.
        fd, invoke = self.fd, self.invoke
        for repeated in (False, True):
            with self.subTest(repeated=repeated):
                recovered = []

                class Probe(ReadFaultRunner):
                    def fault_at_location(self):
                        inject = not self.failures or repeated

                        def read():
                            block = os.pread(fd, BLOCK, OFFSET)
                            if block != ORIGINAL[OFFSET:OFFSET + BLOCK]:
                                raise ValueError("unexpected backing block")
                            if inject:
                                raise OSError(errno.EIO, "injected after pread")
                            return len(block)

                        try:
                            recovered.append(invoke(read))
                        except OSError as exc:
                            if exc.errno != errno.EIO:
                                raise
                            return True
                        return False

                out, runner, _, workflow = session("hpe-hdd", runner_class=Probe)
                self.assertFalse(out.media_failed)
                if repeated:
                    self.assertGreater(runner.failures, 1)
                    self.assertFalse(recovered)
                    self.assertIn("read", out.required_missing)
                    self.assertNotEqual(out.disposition, "pass")
                else:
                    self.assertEqual(runner.failures, 1)
                    self.assertGreaterEqual(len(recovered), 3)
                    self.assertEqual(set(recovered), {BLOCK})
                    self.assertEqual(out.disposition, "pass")
                    self.assertEqual(out.coverage["read"], [(0, workflow.device.size)])
                self.assert_contents(b"")

    def test_real_short_eof_count_is_preserved_across_worker_channel(self):
        count = self.invoke(lambda: len(os.pread(self.fd, BLOCK, len(ORIGINAL) - 512)))
        self.assertEqual(count, 512)
        self.assert_contents(b"")

    def test_lost_worker_receipt_does_not_hide_a_partial_write(self):
        parent = os.getpid()
        events = []

        def lost():
            if os.getpid() == parent:
                raise AssertionError("must run in an isolated worker")
            os.pwrite(self.fd, b"x" * 512, OFFSET)
            os._exit(23)

        with self.assertRaisesRegex(runtime_errors.CheckError, "worker did not exit successfully"):
            self.invoke(lost, observation=events.append)
        pid = events[-1]["pid"]
        self.assertNotEqual(pid, parent)
        with self.assertRaises(ChildProcessError):
            os.waitpid(pid, os.WNOHANG)
        self.assert_contents(b"x" * 512)

    def test_failed_persistence_acknowledgement_preserves_error_and_neighbours(self):
        def fault():
            os.pwrite(self.fd, b"z" * BLOCK, OFFSET)
            raise OSError(errno.EIO, "injected before fsync")

        with self.assertRaises(OSError) as failure:
            self.invoke(fault)
        self.assertEqual(failure.exception.errno, errno.EIO)
        self.assert_contents(b"z" * BLOCK)
        # Settle only the barrier. Replaying a write is a different operation.
        self.invoke(lambda: os.fsync(self.fd))
        self.assert_contents(b"z" * BLOCK)
