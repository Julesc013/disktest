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
        report_path = self.root / "qualification.json"
        script = r"""
import sys
from unittest.mock import patch
sys.path.insert(0, sys.argv[1])
from disktest_core import engine, job_history, runtime_errors
original = job_history.JobHistory._append
def inject(self, kind, payload, **kwargs):
    if kind == 'job.close':
        raise runtime_errors.CheckError('Synthetic mandatory job close sync failure')
    return original(self, kind, payload, **kwargs)
with patch.object(job_history.JobHistory, '_append', inject):
    sys.exit(engine.main(sys.argv[2:]))
"""
        args = ("--simulate", "sata-ssd", "--yes", "--job-checked",
                "--allow-destructive", "--no-log", "--color", "never",
                "--report", str(report_path))
        result = subprocess.run([sys.executable, "-I", "-S", "-B", "-c", script,
                                 str(fixtures.ROOT), *args], cwd=self.root, env=self.env,
                                text=True, capture_output=True, timeout=40)
        self.assertEqual(result.returncode, 2, result.stderr + result.stdout[-2000:])
        self.assertIn("HOLD", result.stderr + result.stdout)
        self.assertIn("Synthetic mandatory job close sync failure", result.stderr + result.stdout)
        self.assertFalse(report_path.exists(), "A mandatory evidence failure must precede optional report delivery")
        # The same report route must remain useful after a successful close.
        complete = self.invoke(*args)
        self.assertEqual(complete.returncode, 0, complete.stderr + complete.stdout[-1000:])
        self.assertTrue(report_path.is_file())
        histories = list((self.root / "state" / "disktest" / "jobs").glob("*.job.jsonl"))
        self.assertEqual(len(histories), 2)
        complete_history = [rows for path in histories
                            if (rows := path.read_text().splitlines()) and json.loads(rows[-1])["kind"] == "job.close"]
        self.assertEqual(len(complete_history), 1)
        self.assertEqual(json.loads(complete_history[0][-1])["payload"]["disposition"], "pass")
        debug = "".join(path.read_text() for path in (self.root / "state" / "disktest" / "logs").glob("*.jsonl"))
        self.assertIn("Report saved", debug, "Later invocation Debug must still retain report delivery")
