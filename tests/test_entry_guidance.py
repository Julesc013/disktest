"""Source and installer help should be useful before requesting a target."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]


class EntryGuidance(unittest.TestCase):
    def help_text(self, entry, width=80):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            env = dict(os.environ, COLUMNS=str(width), HOME=temporary, XDG_STATE_HOME=str(root/"state"),
                       XDG_CONFIG_HOME=str(root/"config"), NO_COLOR="1")
            result = subprocess.run([sys.executable, "-I", "-S", "-B", str(ROOT/entry), "--help"],
                                    cwd=root, env=env, text=True, capture_output=True, timeout=20)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(list(root.iterdir()), [])
            return result.stdout

    def test_safe_trial_and_write_warning_precede_options(self):
        for width in (60, 80, 132):
            with self.subTest(width=width):
                lines = self.help_text("run.py", width).splitlines()
                first = " ".join(" ".join(lines[:16]).split())
                self.assertIn("--simulate sata-hdd --interactive --no-log", first)
                self.assertIn("erase data", first)
                self.assertIn("--plan-only", first)
                self.assertIn("--doctor", first)
                self.assertNotIn("--allow-destructive", first)

    def test_groups_keep_reference_and_retire_old_result_language(self):
        help_text = self.help_text("run.py")
        for section in ("Drive and work order", "Required identity", "Approval and review",
                        "Procedure and coverage", "Recovery and supervision", "Output and evidence"):
            self.assertIn(section, help_text)
        self.assertIn("--simulate SCENARIO", help_text)
        self.assertIn("--list-scenarios", help_text)
        self.assertIn("--expect-serial", help_text)
        self.assertNotIn("mismatch holds", help_text)
        self.assertIn("Private Debug remains on", " ".join(help_text.split()))

    def test_installer_leads_with_preview_and_has_no_implicit_consent(self):
        lines = self.help_text("install.py").splitlines()
        first = " ".join(" ".join(lines[:12]).split())
        self.assertIn("setup --scope user", first)
        self.assertIn("preview", first)
        self.assertIn("APPLY", first)
        self.assertIn("status", first)
        self.assertNotIn("--apply", first)
