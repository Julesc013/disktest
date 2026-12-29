"""Test the committed user entry point from an unrelated working directory."""
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase

ROOT = Path(__file__).resolve().parents[2]


class Application(TestCase):
    def launch(self, *args):
        with TemporaryDirectory() as d:
            return subprocess.run([sys.executable, "-IBS", ROOT/"run.py", *args],
                                  cwd=d, capture_output=True, text=True, timeout=30)

    def test_one_application_and_one_version(self):
        result = self.launch("--version")
        self.assertEqual((result.returncode, result.stdout.strip(), result.stderr),
                         (0,"disktest 0.9.0-rc.18",""))
        self.assertFalse((ROOT/"rc14").exists())
        package = ROOT/"source"/"disktest"
        self.assertTrue((package/"session.py").is_file())
        self.assertFalse(any(package.rglob("test_*.py")))
        for former in ("dispatch.py", "execution_flow.py", "decision_record.py", "command_builders.py"):
            self.assertFalse((package/former).exists())

    def test_help_separates_metadata_from_fictional_orders(self):
        result = self.launch("--help")
        self.assertEqual(result.returncode,0)
        for label in ("--inventory", "--scripted", "OFFLINE", "physical", "--workshop"):
            self.assertIn(label, result.stdout)

    def test_actual_program_runs_a_complete_fictional_verify(self):
        result = self.launch("--scripted","verify","--report")
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertIn("Procedure  complete", result.stdout)
        self.assertIn("Result  PASS", result.stdout)
        self.assertIn("post  ok", result.stdout)
        self.assertNotIn("rc.13", result.stdout)

    def test_no_test_path_can_select_real_storage(self):
        for args in (("--device", "forbidden"), ("--inventory","--scripted","write"),
                     ("--inventory", "--report"), ("--execute",)):
            with self.subTest(args=args):
                result = self.launch(*args)
                self.assertNotEqual(result.returncode,0)
                self.assertNotIn("Approved", result.stdout)
