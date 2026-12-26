"""A12/A13/A24/A28. An actual foreground issuer dies during an extended diagnostic."""
from io import StringIO
import os
from pathlib import Path
import signal
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from .test_retained_report import CLI


# Keep the reaper isolated from other tests. Only the synthetic transport
# chooses the instant of loss. No checkpoint, witness or hash is exported.
INTERRUPT = r"""
import ctypes, os, runpy, signal, sys
from pathlib import Path
if ctypes.CDLL(None).prctl(36, 1, 0, 0, 0) != 0:
    raise AssertionError("require a private orphan reaper")
pid = os.fork()
if not pid:
    sys.argv = sys.argv[1:]
    sys.path.insert(0, str(Path(sys.argv[0]).parent/"source"))
    from disktest.simulation.direct_fixture import Station
    submit = Station.submit
    def stop(self, raw, header):
        value = submit(self, raw, header)
        if raw[:1] == b"\x1d":
            assert self.running == 2 and len(self.commands) == 1
            os.kill(os.getpid(), signal.SIGKILL)
        return value
    Station.submit = stop
    runpy.run_path(sys.argv[0], run_name="__main__")
    raise AssertionError("missed extended test")
assert os.waitpid(pid, 0) == (pid, signal.SIGKILL)
assert os.waitpid(-1, 0)[1] == 0, "the observer did not survive"
"""


class CheckpointCommand(TestCase):
    def test_real_loss_then_fresh_offline_projection_and_separate_verification(self):
        with TemporaryDirectory() as tmp:
            base = Path(tmp)
            env = dict(os.environ, HOME=tmp, TMPDIR=tmp, LC_ALL="C")
            def invoke(args, code=0, text=b""):
                result = subprocess.run(args, cwd=base, input=text, capture_output=True, timeout=45, env=env)
                self.assertEqual(result.returncode, code, result.stderr[-700:])
                self.assertNotIn(b"Traceback", result.stderr)
                return result.stdout
            trial = CLI+["--fixture", "sas-direct", "--scripted", "smart", "--report",
                         "--keep-native", "--keep-evidence"]
            invoke([sys.executable,"-IBS","-c",INTERRUPT,*trial[2:],"store"])
            store = base/"store"
            initial = {p.name:p.read_bytes() for p in store.iterdir()}
            self.assertEqual(set(initial), {"rc14-evidence.dtf", "sas.jsonl", "diagnostic.checkpoint"})
            recover = CLI+["--recover-diagnostic", "store"]
            verify = CLI+["--verify-diagnostic", "store"]
            text = invoke(recover)
            self.assertIn(b"Submission unknown. Settlement unconfirmed.", text)
            self.assertIn(b"extended-self-test", text)
            self.assertIn(b"Result  No grade", text)
            self.assertIn(b"No authority to resume", text)
            invoke(verify, text=text)
            for bad in (text[:-1], text+b"more", text.replace(b"unknown", b"settled")):
                self.assertFalse(invoke(verify, 3, bad))
            for mode in ("--verify-report", "--verify-incomplete"):
                self.assertFalse(invoke(CLI+[mode, "store"], 3, text))
            for extra in (["--scripted","read"], ["--verify-diagnostic","store"],
                          ["--keep-evidence","foreign"], ["--short-test"], ["--display","none"]):
                invoke(recover+extra, 2)
            self.assertFalse((base/"foreign").exists())
            self.assertEqual(initial, {p.name:p.read_bytes() for p in store.iterdir()})
            complete = invoke(trial+["closed"])
            invoke(CLI+["--verify-report", "closed"], text=complete)
            self.assertFalse((base/"closed"/"diagnostic.checkpoint").exists())
            self.assertFalse(invoke(CLI+["--recover-diagnostic", "closed"], 3))

    def test_an_interrupted_second_copy_and_a_concurrent_reader(self):
        from disktest.diagnostic_checkpoint import recover
        from .test_checkpoint_observer import lose, _workspace
        with _workspace(512) as base:
            store = lose(base)
            snapshot = {p.name:p.read_bytes() for p in store.iterdir()}
            first = StringIO()
            recover(store, first)
            second = StringIO()
            def blocked(block):
                with self.assertRaises(PermissionError):
                    recover(store, StringIO())
                if second.tell():
                    raise OSError("destination full")
                return StringIO.write(second, block[:31])
            with patch.object(second,"write",blocked), self.assertRaises(OSError):
                recover(store, second)
            self.assertEqual(second.getvalue(), first.getvalue()[:31])
            third = StringIO()
            recover(store, third)
            self.assertEqual(first.getvalue(), third.getvalue())
            self.assertEqual(snapshot, {p.name:p.read_bytes() for p in store.iterdir()})

    def test_a_stopped_observer_cannot_hang_the_foreground_order(self):
        from disktest import diagnostic_checkpoint as dc
        from .test_checkpoint_observer import _workspace
        with _workspace(512) as base, patch.object(dc,"TIMEOUT",0.25):
            with dc.observe(base) as watch:
                os.kill(watch.pid, signal.SIGSTOP)
                os.waitpid(watch.pid, os.WUNTRACED)
            with self.assertRaises(ChildProcessError):
                os.waitpid(watch.pid, os.WNOHANG)
