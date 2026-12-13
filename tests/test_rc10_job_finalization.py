"""A required job close must succeed before optional report delivery."""
import json
import subprocess
import sys
import unittest

import test_rc10_state as fixtures


class JobFinalizationTests(unittest.TestCase):
    setUp = fixtures.RC10StateTests.setUp
    invoke = fixtures.RC10StateTests.invoke

    def test_failed_mandatory_job_close_prevents_pass_report_export(self):
        self.check_close_failure("job")

    def test_failed_debug_close_prevents_pass_report_export(self):
        self.check_close_failure("debug")

    def check_close_failure(self, cut):
        report_path = self.root / "qualification.json"
        script = r"""
import sys
from unittest.mock import patch
sys.path.insert(0, sys.argv[1])
from disktest_core import engine, job_history, journal, runtime_errors
append = job_history.JobHistory._append
close = journal.EvidenceLog._write_close_content
def job(self, kind, payload, **options):
    if sys.argv[2] == "job" and kind == "job.close":
        raise runtime_errors.CheckError("Injected job.close failure")
    return append(self, kind, payload, **options)
def debug(self):
    if sys.argv[2] == "debug" and self.role == "internal-debug":
        raise runtime_errors.CheckError("Injected Debug close failure")
    return close(self)
with patch.object(job_history.JobHistory, "_append", job), patch.object(journal.EvidenceLog, "_write_close_content", debug):
    sys.exit(engine.main(sys.argv[3:]))
"""
        args = ("--simulate", "sata-ssd", "--yes", "--job-checked",
                "--allow-destructive", "--no-log", "--color", "never",
                "--report", str(report_path))
        result = subprocess.run([sys.executable, "-I", "-S", "-B", "-c", script,
                                 str(fixtures.ROOT), cut, *args], cwd=self.root, env=self.env,
                                text=True, capture_output=True, timeout=40)
        self.assertEqual(result.returncode, 2, result.stderr + result.stdout[-2000:])
        self.assertNotRegex(result.stdout + result.stderr, r"(?m)^(?:Result: )?PASS\b")
        self.assertIn("DISKTEST ERROR", result.stderr + result.stdout)
        self.assertIn("Injected ", result.stderr + result.stdout)
        self.assertFalse(report_path.exists(), "A mandatory evidence failure must precede optional report delivery")
        # The same report route must remain useful after a successful close.
        complete = self.invoke(*args)
        self.assertEqual(complete.returncode, 0, complete.stderr + complete.stdout[-1000:])
        self.assertTrue(report_path.is_file())
        histories = list((self.root / "state" / "disktest" / "jobs").glob("*.job.jsonl"))
        self.assertEqual(len(histories), 2)
        complete_history = [rows for path in histories
                            if (rows := path.read_text().splitlines()) and json.loads(rows[-1])["kind"] == "job.close"]
        self.assertEqual(len(complete_history), 1 if cut == "job" else 2)
        self.assertEqual(json.loads(complete_history[0][-1])["payload"]["disposition"], "pass")
        debug = "".join(path.read_text() for path in (self.root / "state" / "disktest" / "logs").glob("*.jsonl"))
        self.assertIn("Report saved", complete.stdout + complete.stderr)
        self.assertTrue(debug, "A private journal is required even with the operator file off")
