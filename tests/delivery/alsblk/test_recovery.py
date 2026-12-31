"""Stop disposable setup processes after each durable step. No real device or elevation."""
import contextlib
import fcntl
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import signal
import sys
import tempfile
import unittest
from unittest.mock import patch

SOURCE = Path(__file__).resolve().parents[3] / "source/alsblk/alsblk.py"
spec = importlib.util.spec_from_file_location("setup_subject", SOURCE)
app = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = app
spec.loader.exec_module(app)


class Recovery(unittest.TestCase):
    def setUp(self):
        self.assertNotEqual(os.geteuid(), 0)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)
        self.env = patch.dict(os.environ, HOME=folder.name)
        self.env.start()
        self.addCleanup(self.env.stop)
        self.user = app.setup_stores()["user"]
        self.cmd = self.user.command
        self.raw = SOURCE.read_bytes()

    def call(self, *args, code=0):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            status = app.maintenance([*args, "--user", "--apply", "--json"])
        self.assertEqual(status, code, output.getvalue())
        return json.loads(output.getvalue())

    def test_identity_refuses_a_link_swapped_after_python_loaded_the_script(self):
        self.call("install")
        with patch.object(app, "__file__", str(self.cmd)):
            normal = io.StringIO()
            with contextlib.redirect_stdout(normal):
                self.assertEqual(app.main(["--auto-version"]), 0)
            self.assertEqual(normal.getvalue().splitlines(), ["alsblk " + app.VERSION, str(self.cmd.resolve())])
            # The loaded code stays at A while the command now resolves to B.
            newer = self.raw.replace(b'VERSION = "2.2.0"', b'VERSION = "2.3.0"')
            target = self.user.versions / hashlib.sha256(newer).hexdigest() / "alsblk.py"
            target.parent.mkdir()
            target.write_bytes(newer)
            self.cmd.unlink()
            self.cmd.symlink_to(target)
            output = io.StringIO()
            with self.assertRaisesRegex(RuntimeError, "changed during startup"), contextlib.redirect_stdout(output):
                app.main(["--auto-version"])
            self.assertEqual(output.getvalue(), "")
            self.call("install", code=3)

    def test_integrity_repairs_and_locked_writer(self):
        self.call("install", "--sha256", "0" * 64, code=3)
        self.assertFalse(self.cmd.exists())
        self.call("install", "--sha256", hashlib.sha256(self.raw).hexdigest())
        path = self.cmd.resolve()
        self.cmd.unlink()
        fd = os.open(self.user.root, os.O_DIRECTORY)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            self.call("install", code=4)
            self.assertFalse(self.cmd.is_symlink())
        finally:
            os.close(fd)
        self.call("install")
        path.chmod(0o644)
        self.call("verify", code=3)
        self.call("install")
        self.assertEqual(path.stat().st_mode & 0o777, 0o755)
        path.unlink()
        self.call("install")
        self.assertEqual(self.cmd.read_bytes(), self.raw)
        self.call("verify")
        os.link(path, self.home / "second")
        self.call("uninstall", code=3)
        self.assertEqual(self.cmd.read_bytes(), self.raw)

    def test_refuse_unsafe_paths_and_insufficient_space(self):
        destination = self.home / "elsewhere"
        destination.mkdir()
        self.user.prefix.symlink_to(destination)
        self.call("install", code=3)
        self.assertFalse(list(destination.iterdir()))
        self.user.prefix.unlink()
        with patch("shutil.disk_usage") as usage:
            usage.return_value.free = 0
            self.call("install", code=1)
        self.assertFalse(self.cmd.exists())
        self.call("install")
        for data in ("{}", '{"schema": 9}', "null", "bad", '{"product": "other"}'):
            self.user.receipt.write_text(data)
            self.call("uninstall", code=3)
            self.assertEqual(self.cmd.read_bytes(), self.raw)

    def test_stale_confirmation_and_malicious_replacement(self):
        with contextlib.redirect_stdout(io.StringIO()), patch.object(sys.stdin, "isatty", return_value=True), \
             patch.object(sys.stdout, "isatty", return_value=True), \
             contextlib.redirect_stderr(io.StringIO()), patch.object(sys.stdin, "readline") as answer:
            for cancel in ("", "\n", "no\n"):
                answer.return_value = cancel
                self.assertEqual(app.maintenance(["install", "--user"]), 0)
                self.assertFalse(self.cmd.exists())

            def replace():
                self.cmd.parent.mkdir(parents=True)
                self.cmd.write_text("manual")
                return "y\n"

            answer.side_effect = replace
            self.assertNotEqual(app.maintenance(["install", "--user"]), 0)
            self.assertEqual(self.cmd.read_text(), "manual")

    def test_damaged_receipt_never_retired_and_exit_reflects_recovery(self):
        self.call("install")
        before = self.user.receipt.read_bytes()
        state = json.loads(before)
        state["schema"] = True
        self.user.receipt.write_text(json.dumps(state))
        self.call("uninstall", code=3)
        self.assertTrue(self.cmd.exists())
        self.user.receipt.write_bytes(before)
        with patch.object(app.InstallStore, "settle", side_effect=OSError("simulated write failure")):
            self.call("uninstall", code=5)
        self.assertTrue(self.user.journal.exists())
        self.call("recover")
        self.assertFalse(self.cmd.is_symlink())

    def test_termination_at_sync_boundaries(self):
        # Replace only smoke execution in this fault-injection matrix. Black-box cases
        # separately run the staged and installed programs, including a failed check.
        with patch.object(app, "smoke_test"):
            self.call("install")
            original = self.cmd.resolve()
            for removal in (False, True):
                for cut in range(1, 18):
                    if not self.cmd.exists():
                        self.call("install")
                    previous = self.cmd.read_bytes()
                    sync = app.sync_directory
                    calls = []

                    def interrupt(path):
                        sync(path)
                        calls.append(path)
                        if len(calls) == cut:
                            os.kill(os.getpid(), signal.SIGKILL)

                    child = os.fork()
                    if child == 0:
                        sys.stdout = io.StringIO()
                        app.sync_directory = interrupt
                        try:
                            if removal:
                                self.call("uninstall")
                            else:
                                app.VERSION = "2.3.0"
                                os._exit(app.maintenance(["install", "--user", "--apply", "--json"],
                                                         self.raw.replace(b'VERSION = "2.2.0"', b'VERSION = "2.3.0"'), SOURCE))
                        except BaseException:
                            os._exit(90)
                        os._exit(0)
                    _, status = os.waitpid(child, 0)
                    if status == 0:
                        break
                    self.assertTrue(os.WIFSIGNALED(status) and os.WTERMSIG(status) == signal.SIGKILL)
                    if self.user.journal.exists():
                        job = json.loads(self.user.journal.read_text())
                        committed = job["phase"] == "committed"
                        self.call("uninstall", code=5)
                    else:
                        committed = True
                    self.call("recover")
                    self.assertEqual(self.call("recover")["outcome"], "unchanged")
                    self.assertFalse(self.user.journal.exists())
                    if removal and committed:
                        self.assertFalse(self.cmd.is_symlink())
                    else:
                        self.call("verify")
                        if not committed:
                            self.assertEqual(self.cmd.read_bytes(), previous)
                        if self.cmd.resolve() != original:
                            self.call("uninstall")
                            self.call("install")
                else:
                    self.fail("No completed transaction within the fault injection bound")
                self.assertGreaterEqual(cut, 5)
                if self.cmd.is_symlink():
                    self.call("uninstall")

    def test_paired_failure_restores_before_and_pending_requires_reconciliation(self):
        item = dict(version=app.VERSION, size=len(self.raw), sha256=app.fingerprint(self.raw),
                    mode=0o755, origin="file")
        desired = app.selection(item)

        def fail():
            raise app.SetupError("system declined", 1)

        def interrupt():
            raise KeyboardInterrupt

        for callback, error in ((fail, app.SetupError), (interrupt, KeyboardInterrupt)):
            with self.assertRaises(error):
                self.user.apply("install", item, self.raw, self.user.inspect(), desired, (callback, desired))
            if callback is interrupt:
                self.assertTrue(self.user.journal.exists())
                self.call("uninstall", code=5)
                # A simulated system scope reports that no change was applied.
                inspect = app.InstallStore.inspect
                def answer(store):
                    return (None, None, []) if store.scope == "system" else inspect(store)
                with patch.object(app.InstallStore, "inspect", answer):
                    self.call("recover")
            self.assertFalse(self.user.journal.exists())
            self.assertFalse(self.cmd.is_symlink())
