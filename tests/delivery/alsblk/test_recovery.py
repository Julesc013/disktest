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
from fixture_release import synthetic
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
            newer = synthetic(self.raw)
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
             contextlib.redirect_stderr(io.StringIO()), patch.object(sys.stderr, "isatty", return_value=True), \
             patch.object(sys.stdin, "readline") as answer:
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

    def interrupted(self, cut, operation):
        child = os.fork()
        if child == 0:
            sys.stdout = io.StringIO()
            sync = app.sync_directory
            calls = []

            def interrupt(path):
                sync(path)
                calls.append(path)
                if cut is not None and len(calls) == cut:
                    os.kill(os.getpid(), signal.SIGKILL)

            app.sync_directory = interrupt
            try:
                operation()
            except BaseException:
                os._exit(90)
            os._exit(0)
        _, status = os.waitpid(child, 0)
        if status == 0:
            return False
        self.assertTrue(os.WIFSIGNALED(status) and os.WTERMSIG(status) == signal.SIGKILL)
        return True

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
                    def operation():
                        if removal:
                            self.call("uninstall")
                        else:
                            app.VERSION = "9.0.0"
                            self.assertEqual(app.maintenance(["install", "--user", "--apply", "--json"],
                                                             synthetic(self.raw), SOURCE), 0)

                    if not self.interrupted(cut, operation):
                        break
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

    def test_verify_reads_each_selected_payload_once(self):
        self.call("install")
        original = app.InstallStore.read
        paths = []

        def observe(store, path, *args, **kwargs):
            paths.append(path)
            return original(store, path, *args, **kwargs)

        with patch.object(app.InstallStore, "read", observe):
            self.call("verify")
        self.assertEqual(paths.count(self.cmd.resolve()), 1)

    def test_legacy_interruption_at_each_directory_sync(self):
        old = synthetic(self.raw, "2.1.0")
        with patch.dict(app.V21, sha256=app.fingerprint(old), size=len(old)), patch.object(app, "smoke_test"):
            store = app.setup_stores()["user"]
            for path in store.directories:
                app.create_directory(path)
            for cut in range(1, 20):
                if not self.cmd.is_symlink():
                    store.legacy.write_bytes(old)
                    store.legacy.chmod(0o755)
                    self.cmd.symlink_to(store.legacy_link)
                self.assertEqual(self.cmd.read_bytes(), old)
                if self.interrupted(cut, lambda: self.call("upgrade")):
                    pending = store.metadata(store.journal)
                    committed = not pending or pending["phase"] == "committed"
                    result = self.call("recover")
                    if not committed:
                        self.assertEqual(result["active"]["version"], "2.1.0")
                        self.assertEqual(result["integrity"], "legacy")
                    self.assertEqual(self.call("recover")["outcome"], "unchanged")
                    self.assertEqual(self.cmd.read_bytes(), self.raw if committed else old)
                    self.assertEqual(store.legacy.exists(), not committed)
                    self.assertEqual(len(list(store.versions.glob("*/alsblk.py"))), 2 if committed else 0)
                    if committed:
                        self.call("verify")
                        self.call("uninstall")
                else:
                    self.assertGreaterEqual(cut, 8)
                    self.call("verify")
                    return
            self.fail("Incomplete migration interruption matrix")

    def test_paired_legacy_recovery_remembers_decision_across_another_interruption(self):
        old = synthetic(self.raw, "2.1.0")
        item, data = app.read_media(SOURCE, None, None)
        peer = app.selection(item)

        def interrupt():
            raise KeyboardInterrupt

        with patch.dict(app.V21, sha256=app.fingerprint(old), size=len(old)), patch.object(app, "smoke_test"):
            store = app.setup_stores()["user"]
            for path in store.directories:
                app.create_directory(path)
            inspect = app.InstallStore.inspect

            def answer(subject):
                return (system, None, []) if subject.scope == "system" else inspect(subject)

            for success in (False, True):
                for cut in range(1, 16):
                    with self.subTest(success=success, cut=cut):
                        if not store.legacy.exists():
                            store.legacy.write_bytes(old)
                            store.legacy.chmod(0o755)
                            self.cmd.symlink_to(store.legacy_link)
                        observed = store.inspect()
                        after = store.plan("upgrade", item, observed)
                        with self.assertRaises(KeyboardInterrupt):
                            store.apply("upgrade", item, data, observed, after, (interrupt, peer))
                        self.assertEqual(store.metadata(store.journal)["phase"], "waiting")
                        with patch.object(app.InstallStore, "inspect", answer):
                            system = peer if success else None
                            stopped = self.interrupted(cut, lambda: self.call("recover"))
                            if stopped:
                                # A subsequent system change must not reverse a durable decision.
                                system = None if success else peer
                                self.call("recover")
                            self.assertEqual(self.call("recover")["outcome"], "unchanged")
                        self.assertEqual(self.cmd.read_bytes(), data if success else old)
                        self.assertEqual(store.legacy.exists(), not success)
                        if success:
                            self.call("verify")
                            self.assertEqual(store.payload(app.V21).read_bytes(), old)
                            self.call("uninstall")
                        self.assertFalse(list(store.versions.glob("*/alsblk.py")))
                    if not stopped:
                        break
                else:
                    self.fail("Paired recovery failed to complete")

    def test_interrupted_payload_rename_does_not_block_a_retry(self):
        old = synthetic(self.raw, "2.1.0")
        real_replace = os.replace
        item, _ = app.read_media(SOURCE, None, None)
        with patch.dict(app.V21, sha256=app.fingerprint(old), size=len(old)), patch.object(app, "smoke_test"):
            store = app.setup_stores()["user"]
            for path in store.directories:
                app.create_directory(path)
            unrelated = store.versions / ".alsblk-unrelated"
            unrelated.write_bytes(b"keep")
            for destination in (store.payload(app.V21), store.payload(item)):
                store.legacy.write_bytes(old)
                store.legacy.chmod(0o755)
                self.cmd.symlink_to(store.legacy_link)

                def stop_before_rename(src, dest):
                    if dest == destination:
                        os.kill(os.getpid(), signal.SIGKILL)
                    real_replace(src, dest)

                with patch.object(os, "replace", stop_before_rename):
                    self.assertTrue(self.interrupted(None, lambda: self.call("upgrade")))
                self.call("recover")
                self.assertEqual(self.cmd.read_bytes(), old)
                self.assertEqual(self.call("recover")["outcome"], "unchanged")
                self.call("upgrade")
                self.assertEqual(self.cmd.read_bytes(), self.raw)
                self.call("verify")
                self.call("uninstall")
                self.assertEqual(unrelated.read_bytes(), b"keep")

    def test_repair_is_repeatable_at_each_write_without_reselecting_versions(self):
        self.call("install")
        command, payload, receipt = self.cmd, self.cmd.resolve(), self.user.receipt.read_bytes()
        for cut in range(1, 12):
            command.unlink()
            payload.unlink()
            stopped = self.interrupted(cut, lambda: self.call("repair"))
            self.call("repair")
            self.assertEqual(self.call("repair")["outcome"], "unchanged")
            self.assertEqual(command.read_bytes(), self.raw)
            self.assertEqual(self.user.receipt.read_bytes(), receipt)
            self.assertFalse(self.user.journal.exists())
            if not stopped:
                self.assertGreaterEqual(cut, 3)
                return
        self.fail("Incomplete repair interruption matrix")

    def test_single_system_copy_requires_deliberate_scope_from_loose_file(self):
        other = app.InstallStore("system", self.home / "other")
        other.command.parent.mkdir(parents=True)
        other.command.write_text("other")
        stores = {"system": other, "user": self.user}
        with self.assertRaises(app.SetupError) as caught:
            app.select_scope("install", "", stores, SOURCE)
        self.assertEqual(caught.exception.code, 4)
        self.assertEqual(app.select_scope("install", "user", stores, SOURCE), "user")

    def test_scoped_repair_does_not_accept_changed_input_or_pending_work(self):
        self.call("install")
        payload = self.cmd.resolve()
        payload.unlink()
        with patch.object(app, "confirmed") as answer:
            def change(*args):
                payload.write_bytes(b"manual")
                return True
            answer.side_effect = change
            self.call("repair", code=3)
            self.assertEqual(payload.read_bytes(), b"manual")
        payload.write_bytes(self.raw)
        payload.chmod(0o755)
        with patch.object(app.InstallStore, "settle", side_effect=OSError("interruption")):
            self.call("uninstall", code=5)
        self.call("repair", code=5)
        self.assertTrue(self.user.journal.exists())
        self.call("recover")
        self.assertFalse(self.cmd.is_symlink())

    def test_invisible_prompt_cannot_consume_consent(self):
        with contextlib.redirect_stdout(io.StringIO()) as output, contextlib.redirect_stderr(io.StringIO()), \
             patch.object(sys.stdin, "isatty", return_value=True), patch.object(sys.stdout, "isatty", return_value=True), \
             patch.object(sys.stdin, "readline", return_value="y\n") as answer:
            self.assertEqual(app.maintenance(["install", "--user"]), 0)
            answer.assert_not_called()
            self.assertIn("preview", output.getvalue())
            self.assertFalse(self.cmd.is_symlink())

    def test_repeat_repair_with_both_sources_after_each_interruption(self):
        self.call("install")
        old = self.cmd.resolve()
        newer = self.home / "next.py"
        newer.write_bytes(synthetic(self.raw))
        with patch.object(app, "VERSION", "9.0.0"), patch.object(app, "__file__", str(newer)):
            self.call("upgrade")
        new = self.cmd.resolve()
        def repair():
            return self.call("repair", "--source", str(SOURCE), "--source", str(newer))
        for cut in range(1, 10):
            old.unlink()
            new.unlink()
            stopped = self.interrupted(cut, repair)
            repair()
            self.assertEqual(repair()["outcome"], "unchanged")
            self.assertEqual(old.read_bytes(), self.raw)
            self.assertEqual(new.read_bytes(), newer.read_bytes())
            if not stopped:
                return
        self.fail("No completed two-source repair")
