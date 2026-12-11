"""RC3 journal admission, preference migration and process-level capture controls."""
import io
import json
import os
import pty
import select
import time
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from disktest_core import journal_setup
from disktest_core import log_backing
from disktest_core import runtime_errors
from disktest_core import terminal_ui

from disktest_core.events import resolve_log_level


class JournalPolicyTests(unittest.TestCase):
    def test_level_precedence_survives_release_default_change(self):
        for version, default in (("0.9.0-rc.3", "debug"), ("0.9.0-rc.7", "verbose"), ("0.9.0-rc.8", "verbose"), ("0.9.0-rc.9", "none"), ("1.0.0", "none")):
            for saved in (None, "none", "normal", "debug"):
                with self.subTest(version=version, saved=saved):
                    self.assertEqual(resolve_log_level(version, "run", saved_level=saved)[0], saved or default)
                    self.assertEqual(resolve_log_level(version, "plan", "concise", saved_level=saved)[0], "concise")
                    self.assertEqual(resolve_log_level(version, "inspect", explicit_path="/log",
                                     saved_level=saved)[0], saved if saved not in (None, "none") else ("verbose" if default == "none" else default))
                    for scope in ("doctor", "catalog", "validate", "config", "simulation"):
                        self.assertEqual(resolve_log_level(version, scope, saved_level=saved)[0], saved or (default if scope == "simulation" else "none"))
                    self.assertEqual(resolve_log_level(version, "help", saved_level=saved)[0], "none")
        with self.assertRaises(ValueError):
            resolve_log_level("0.9.0", explicit_path="/private/log", no_log=True)

    def test_real_run_produces_ordered_journal_and_only_private_debug_on_none(self):
        entry = Path(__file__).resolve().parents[1] / "disktest.py"
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            log = root / "chosen.jsonl"
            args = [sys.executable, "-I", "-S", "-B", str(entry), "inspect", "--simulate", "sata-ssd"]
            recorded = subprocess.run(args + ["--log", str(log), "--log-level", "debug", "--output", "concise"], cwd=root,
                                      capture_output=True, text=True, timeout=20)
            self.assertEqual(recorded.returncode, 0, recorded.stdout + recorded.stderr)
            events = [json.loads(line) for line in log.read_text().splitlines()]
            self.assertEqual([row["sequence"] for row in events], list(range(1, len(events) + 1)))
            kinds = [row["kind"] for row in events]
            self.assertLess(kinds.index("journal.open"), kinds.index("logging.selection"))
            self.assertIn("journal.close", kinds)
            self.assertTrue(any(row["target_epoch"] for row in events))
            self.assertEqual(log.stat().st_mode & 0o777, 0o600)
            previous = set(root.iterdir())
            silent = subprocess.run(args + ["--no-log"], cwd=root, capture_output=True, timeout=20)
            self.assertEqual(silent.returncode, 0, silent.stderr)
            self.assertEqual(set(root.iterdir()), previous)

    def test_line_prompt_stays_on_control_tty_and_redirected_debug_is_strict_jsonl(self):
        entry = Path(__file__).resolve().parents[1] / "disktest.py"
        with tempfile.TemporaryDirectory() as directory:
            machine = Path(directory) / "stdout.jsonl"
            with machine.open("wb") as output:
                pid, master = pty.fork()
                if pid == 0:
                    os.dup2(output.fileno(), 1)
                    os.execv(sys.executable, [sys.executable, "-I", "-S", "-B", str(entry),
                             "--simulate", "sata-ssd", "--interactive", "--plan-only", "--no-log",
                             "--output", "debug", "--control-terminal", "--input-mode", "line", "--color", "never"])
            seen, answered, status = b"", False, None
            try:
                deadline = time.monotonic() + 12
                while time.monotonic() < deadline:
                    if select.select([master], [], [], .1)[0]:
                        try:
                            seen += os.read(master, 65536)
                        except OSError:
                            break
                    if not answered and b"Device:" in seen:
                        os.write(master, b"\x04")
                        answered = True
                    child, result = os.waitpid(pid, os.WNOHANG)
                    if child:
                        status = result
                        break
            finally:
                os.close(master)
                if status is None:
                    for _ in range(20):
                        child, result = os.waitpid(pid, os.WNOHANG)
                        if child:
                            status = result
                            break
                        time.sleep(.02)
                    if status is None:
                        os.kill(pid, 9)
                        _, status = os.waitpid(pid, 0)
            self.assertTrue(answered, seen[-1500:])
            self.assertTrue(os.WIFEXITED(status))
            self.assertEqual(os.WEXITSTATUS(status), 130, seen[-1500:])
            rows = [json.loads(line) for line in machine.read_text().splitlines()]
            self.assertGreater(len(rows), 1)
            self.assertEqual([row["sequence"] for row in rows], list(range(1, len(rows) + 1)))
            self.assertIn("<end of input>", str(rows))

    def test_selected_backing_failure_withholds_admission_and_preserves_writer(self):
        ui = terminal_ui.UI(stream=io.StringIO())
        log = mock.Mock(active=True, failed=False)
        ui._log = log
        log.validate_location.side_effect = runtime_errors.CheckError("same storage")
        with self.assertRaisesRegex(runtime_errors.CheckError, "same storage"):
            log_backing.verify_selected_log_backing(ui, mock.Mock())
        self.assertFalse(ui.output_failed)
        log.close.assert_not_called()
        log.validate_location.assert_called_once()

    def test_sudo_default_uses_verified_account_and_ignores_inherited_xdg(self):
        account = mock.Mock(pw_uid=1234, pw_gid=2345, pw_name="fixture", pw_dir="/home/fixture")
        env = {"SUDO_UID": "1234", "SUDO_GID": "2345", "SUDO_USER": "fixture", "XDG_STATE_HOME": "/wrong"}
        identity = journal_setup.log_operator_identity(env, 0, lambda uid: account)
        path = journal_setup.default_log_destination("debug", identity, "sample", env)
        self.assertEqual(path, "/home/fixture/.local/state/disktest/logs/session-sample.jsonl")
        with self.assertRaises(runtime_errors.CheckError):
            journal_setup.log_operator_identity(dict(env, SUDO_USER="wrong"), 0, lambda uid: account)
