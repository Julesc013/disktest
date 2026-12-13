"""A required job close must succeed before optional report delivery."""
import hashlib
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
        for rows in complete_history:
            self.assertEqual(json.loads(rows[-1])["payload"]["disposition"], "prepared")
        decisions = list(self.root.rglob("*.job.decision.json"))
        self.assertEqual(len(decisions), 1)
        decision = json.loads(decisions[0].read_text())
        self.assertEqual(decision["result"]["disposition"], "pass")
        self.assertEqual(json.loads(report_path.read_text())["decision_id"], decision["decision_id"])
        debug = "".join(path.read_text() for path in (self.root / "state" / "disktest" / "logs").glob("*.jsonl"))
        self.assertIn("Report saved", complete.stdout + complete.stderr)
        self.assertTrue(debug, "A private journal is required even with the operator file off")


    def test_only_a_bound_decision_closes_job_and_survives_inspection(self):
        result = self.invoke("--simulate", "sata-ssd", "--yes", "--job-checked",
                             "--allow-destructive", "--no-log", "--color", "never")
        self.assertEqual(result.returncode, 0, result.stderr)
        job, = self.root.rglob("*.job.jsonl")
        file = job.with_suffix(".decision.json")
        self.assertTrue(file.exists())
        self.assertEqual(file.stat().st_mode & 0o777, 0o600)
        raw = file.read_bytes()
        receipt = json.loads(raw)
        self.assertEqual(receipt["job_sha256"], json.loads(job.read_text().splitlines()[-1])["sha256"])
        debug, = (self.root / "state" / "disktest" / "logs").glob("*.jsonl")
        self.assertEqual(receipt["journals"][0]["sha256"], hashlib.sha256(debug.read_bytes()).hexdigest())
        inspect = ("job", "inspect", str(job), "--json", "--no-log")
        report = json.loads(self.invoke(*inspect).stdout)
        self.assertEqual(report["decision"], receipt)
        file.unlink()
        report = json.loads(self.invoke(*inspect).stdout)
        self.assertEqual(report["status"], "incomplete")
        self.assertIsNone(report["decision"])
        file.write_bytes(raw.replace(b'"pass"', b'"fail-drive"'))
        file.chmod(0o600)
        self.assertNotEqual(self.invoke(*inspect).returncode, 0)
