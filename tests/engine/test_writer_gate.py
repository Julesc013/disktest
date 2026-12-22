"""A04/A13/A22/A23/A28. The last non-submission boundary of the file trial."""
from contextlib import redirect_stdout, redirect_stderr
from io import StringIO
import fcntl
import os
import subprocess
from unittest import TestCase
from unittest.mock import patch

from .test_supervision import ready
from disktest.controls import Command, ControlRequest
from disktest.disposable import BindingChanged
from disktest.evidence import replay
from disktest.supervision import supervised_write


class WriterGate(TestCase):
    def check_absent(self, s, root):
        self.assertIsNone(s.active)
        self.assertIsNone(s.possible)
        self.assertEqual(s.surface.write_budget, 1)
        state = replay(root, s.journal_witness)
        self.assertTrue(state.verified)
        self.assertFalse(state.history.unresolved or state.history.outstanding)
        self.assertEqual(state.history.sample_bytes, 0)
        self.assertIsNone(s.decision().grade)

    def test_staging_or_stream_failure_reaps_the_unstarted_helper_and_refunds(self):
        spawn = subprocess.Popen
        for point in ("disktest.supervision.TemporaryFile", "os.set_blocking"):
            with self.subTest(point=point), ready("write") as (s, t, root, worker, file):
                children = []
                def record(*args, **kwargs):
                    children.append(spawn(*args, **kwargs))
                    return children[-1]
                try:
                    with patch(point, side_effect=OSError("synthetic setup error")), patch("subprocess.Popen", record):
                        with self.assertRaises(OSError), supervised_write(s, t, file):
                            self.fail("unavailable helper permitted a write")
                    self.check_absent(s, root)
                    self.assertFalse(s.lost)
                    self.assertTrue(all(p.returncode is not None for p in children))
                    self.assertEqual(file.read(0, file.capacity), b"z"*file.capacity)
                finally:
                    for p in children:
                        if p.poll() is None:
                            p.communicate(timeout=5)

    def test_lost_disposable_before_spawn_is_a_custody_loss_with_no_byte_effect(self):
        with ready("write") as (s, t, root, worker, file):
            os.chmod(file.path, 0o640)
            with self.assertRaises((BindingChanged, PermissionError)), supervised_write(s, t, file):
                self.fail("lost target admitted")
            self.check_absent(s, root)
            self.assertTrue(s.lost)
            self.assertEqual(file.path.read_bytes(), b"z"*file.capacity)

    def test_end_observed_between_claim_and_gate_prevents_the_first_byte(self):
        spawn = subprocess.Popen
        with ready("write") as (s, t, root, worker, file):
            def end(*args, **kwargs):
                p = spawn(*args, **kwargs)
                self.assertTrue(s.control(ControlRequest(s.control_revision, t.sequence, Command.END)))
                return p
            with patch("subprocess.Popen", end):
                with self.assertRaises(PermissionError), supervised_write(s, t, file):
                    self.fail("cancelled worker started")
            self.check_absent(s, root)
            self.assertFalse(s.lost)
            self.assertEqual(file.read(0, file.capacity), b"z"*file.capacity)

    def test_terminal_uses_a_fixed_helper_for_every_data_write_and_principal_read(self):
        from disktest.simulation.rehearse import exercise
        spawn = subprocess.Popen
        for fixture, mode, writes, reads in (("hdd", "write", 2, 0), ("hdd", "verify", 2, 1),
                                            ("hdd-segmented", "write", 9, 0),
                                            ("hdd-segmented", "verify", 9, 8),
                                            ("hpe-ssd", "read", 1, 1)):
            seen = []
            def record(command, **options):
                from disktest.supervision import _HELPER
                helper = options["pass_fds"][-1]
                self.assertEqual(command[4],"/proc/self/fd/%d" % helper)
                self.assertEqual(os.pread(helper,len(_HELPER)+1,0),_HELPER)
                self.assertEqual(fcntl.fcntl(helper,fcntl.F_GETFL) & os.O_ACCMODE,os.O_RDONLY)
                self.assertTrue(options["start_new_session"])
                self.assertTrue(options["close_fds"])
                seen.append((fcntl.fcntl(options["pass_fds"][0], fcntl.F_GETFL) & os.O_ACCMODE) == os.O_RDWR)
                return spawn(command, **options)
            out = StringIO()
            with self.subTest(fixture=fixture, mode=mode), patch("subprocess.Popen", record), redirect_stdout(out), redirect_stderr(out):
                self.assertEqual(exercise(mode, fixture=fixture), 0)
                self.assertIn("Result                PASS", out.getvalue())
                self.assertEqual((seen.count(True), seen.count(False)), (writes, reads))
