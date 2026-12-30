"""B12. A private operator can locate the first stop without exporting the record."""
import json
from pathlib import Path
import subprocess
import sys
import unittest

from .bench import Bench, LENGTH

INDEX = Path(__file__).resolve().parents[2] / "tools/order_index.py"


def index(stream):
    return subprocess.run([sys.executable, "-IBS", INDEX], input=stream,
                          text=True, capture_output=True, timeout=10)


class OrderIndex(unittest.TestCase):
    def test_real_receipt_and_decline_with_identifiers_excluded(self):
        for answer in ("y", "n"):
            job = Bench().run(["fictional"], f"PRIVATEQA\nPRIVATEBRAND\ny\n{answer}\n")
            result = index(job.debug[0])
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("inspection", result.stdout)
            self.assertNotIn("PRIVATE", result.stdout)
            self.assertNotIn("fictional", result.stdout)
            if answer == "y":
                self.assertIn("approved", result.stdout)
                self.assertIn("dd exit 0", result.stdout)
                self.assertIn(f"confirmed [0, {LENGTH})", result.stdout)
                self.assertIn("recorded PASS, complete yes", result.stdout)
            else:
                self.assertIn("No approval recorded", result.stdout)
                self.assertIn("No assessment recorded", result.stdout)
                self.assertNotIn("PASS", result.stdout)

    def test_partial_helper_and_private_diagnostics(self):
        rows = [{"kind": "started"}, {"kind": "approved"},
                {"kind": "health", "phase": "initial", "fields": {"PRIVATE": 0}, "gaps": []},
                {"kind": "launch", "argv": ["smartctl", "/dev/PRIVATE"]},
                {"kind": "return", "argv": ["smartctl", "/dev/PRIVATE"],
                 "status": 4, "stderr": "PRIVATE", "timed_out": True},
                {"kind": "launch", "argv": ["dd", "PRIVATE"]},
                {"kind": "stopped", "error": "PRIVATE"}]
        data = "".join(json.dumps(dict(row, monotonic_ns=n * 1000000000)) + "\n"
                       for n, row in enumerate(rows))
        result = index(data)
        self.assertIn("smartctl exit 4 timeout", result.stdout)
        self.assertIn("line 6", result.stdout)
        self.assertIn("No return recorded", result.stdout)
        self.assertIn("No assessment recorded", result.stdout)
        self.assertNotIn("PRIVATE", result.stdout + result.stderr)
        self.assertIn("stopped", result.stdout)

    def test_incomplete_or_joined_stream(self):
        start = '{"kind":"started","monotonic_ns":123}\n'
        for data in ("", start * 2, start + '{"PRIVATE":', start + '[]\n'):
            with self.subTest(data=data):
                result = index(data)
                self.assertEqual(result.returncode, 2)
                self.assertIn("Cannot index", result.stderr)
                self.assertNotIn("PRIVATE", result.stdout + result.stderr)
                self.assertNotIn("Traceback", result.stderr)

    def test_only_the_matching_helper_can_supply_a_return(self):
        rows = [{"kind": "started"},
                {"kind": "launch", "argv": ["PRIVATE", "SECRET"]},
                {"kind": "return", "argv": ["dd", "SECRET"], "status": 0}]
        for matching in (False, True):
            if matching:
                rows[-1]["argv"] = rows[1]["argv"]
            result = index("".join(json.dumps(dict(row, monotonic_ns=i)) + "\n"
                                   for i, row in enumerate(rows)))
            self.assertEqual(result.returncode, 0 if matching else 2)
            self.assertNotIn("PRIVATE", result.stdout + result.stderr)
            self.assertNotIn("SECRET", result.stdout + result.stderr)
            if matching:
                self.assertIn("other helper exit 0", result.stdout)
            else:
                self.assertIn("line 3", result.stderr)
