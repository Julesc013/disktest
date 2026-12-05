"""RC3 journal admission, preference migration and process-level capture controls."""
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from test_foundation import dc
from disktest_core.events import resolve_log_level


class JournalPolicyTests(unittest.TestCase):
    def test_level_precedence_survives_release_default_change(self):
        for version, default in (("0.9.0-rc.3", "debug"), ("1.0.0", "verbose")):
            for saved in (None, "none", "normal", "debug"):
                with self.subTest(version=version, saved=saved):
                    self.assertEqual(resolve_log_level(version, "run", saved_level=saved)[0], saved or default)
                    self.assertEqual(resolve_log_level(version, "plan", "concise", saved_level=saved)[0], "concise")
                    self.assertEqual(resolve_log_level(version, "inspect", explicit_path="/log",
                                     saved_level=saved)[0], saved if saved not in (None, "none") else default)
                    self.assertEqual(resolve_log_level(version, "doctor", saved_level=saved)[0], "none")
        with self.assertRaises(ValueError):
            resolve_log_level("0.9.0", explicit_path="/private/log", no_log=True)

    def test_real_run_produces_ordered_journal_and_no_record_on_none(self):
        entry = Path(__file__).resolve().parents[1] / "disktest.py"
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            log = root / "chosen.jsonl"
            args = [sys.executable, "-I", "-S", "-B", str(entry), "inspect", "--simulate", "sata-ssd"]
            recorded = subprocess.run(args + ["--log", str(log), "--output", "concise"], cwd=root,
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

    def test_selected_backing_failure_withholds_admission_and_preserves_writer(self):
        ui = dc.UI(stream=io.StringIO())
        log = mock.Mock(active=True, failed=False)
        ui._log = log
        log.validate_location.side_effect = dc.CheckError("same storage")
        with self.assertRaisesRegex(dc.CheckError, "same storage"):
            dc.verify_selected_log_backing(ui, mock.Mock())
        self.assertFalse(ui.output_failed)
        log.close.assert_not_called()
        log.validate_location.assert_called_once()

    def test_sudo_default_uses_verified_account_and_ignores_inherited_xdg(self):
        account = mock.Mock(pw_uid=1234, pw_gid=2345, pw_name="fixture", pw_dir="/home/fixture")
        env = {"SUDO_UID": "1234", "SUDO_GID": "2345", "SUDO_USER": "fixture", "XDG_STATE_HOME": "/wrong"}
        identity = dc.log_operator_identity(env, 0, lambda uid: account)
        path = dc.default_log_destination("debug", identity, "sample", env)
        self.assertEqual(path, "/home/fixture/.local/state/disktest/logs/session-sample.jsonl")
        with self.assertRaises(dc.CheckError):
            dc.log_operator_identity(dict(env, SUDO_USER="wrong"), 0, lambda uid: account)
