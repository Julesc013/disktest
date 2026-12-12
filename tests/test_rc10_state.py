"""Independent CLI witnesses for RC10 evidence paths and durable job history.

All work is simulated or performed on regular temporary files. The assertions
describe the public contract independently of the runtime's implementation.
"""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]


class RC10StateTests(unittest.TestCase):
    def setUp(self):
        if os.geteuid() == 0:
            self.skipTest("Ordinary-account temporary state fixture")
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.env = dict(os.environ, XDG_STATE_HOME=str(self.root / "state"))

    def invoke(self, *args):
        return subprocess.run([sys.executable, "-I", "-S", "-B", str(ROOT / "disktest.py"), *args],
                              cwd=self.root, env=self.env, text=True,
                              capture_output=True, timeout=40)

    def preferences(self, version, values):
        path = self.root / "profile.json"
        path.write_text(json.dumps({"schema_version": version, "preferences": values}))
        return str(path)

    def run_simulation(self, *args):
        return self.invoke("--simulate", "sata-ssd", "--yes", "--job-checked",
                           "--allow-destructive", "--no-log", "--color", "never", *args)

    def test_rc10_schema4_and_cli_path_precedence(self):
        config = self.preferences(4, {"operator_log_dir": str(self.root / "activity"),
                                      "internal_debug_dir": str(self.root / "private"),
                                      "recovery_state_dir": str(self.root / "jobs"),
                                      "qualification_report_dir": str(self.root / "reports")})
        override = str(self.root / "alternate")
        result = self.invoke("config", "show", "--json", "--no-log", "--preferences-file", config,
                             "--operator-log-dir", override)
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        settings = {row["name"]: row for row in json.loads(result.stdout)["settings"]}
        expected = {"operator_log_dir": override, "internal_debug_dir": str(self.root / "private"),
                    "recovery_state_dir": str(self.root / "jobs"),
                    "qualification_report_dir": str(self.root / "reports")}
        for name, value in expected.items():
            self.assertEqual(settings[name]["value"], value)
        self.assertFalse(Path(override).exists(), "Specifying an activity path must not enable optional logs")
        self.assertEqual(len(list((self.root / "private").glob("*.jsonl"))), 1)

    def test_rc10_optional_activity_off_still_records_a_qualification_job(self):
        result = self.run_simulation("--output", "debug")
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        jobs = list((self.root / "state" / "disktest" / "jobs").glob("*.job.jsonl"))
        self.assertEqual(len(jobs), 1, "An executed synthetic qualification needs independent job history")
        self.assertFalse(list((self.root / "state" / "disktest" / "operator-logs").glob("*")))
        records = [json.loads(line) for line in jobs[0].read_text().splitlines()]
        self.assertEqual([r["sequence"] for r in records], list(range(1, len(records) + 1)))
        self.assertEqual(records[0]["kind"], "job.open")
        self.assertEqual(records[-1]["kind"], "job.close")
        for previous, current in zip(records, records[1:]):
            self.assertEqual(current["previous_sha256"], previous["sha256"])
        intents = {r["payload"]["command_id"]: r["sequence"] for r in records if r["kind"] == "command.intent"}
        settled = {r["payload"]["command_id"]: r["sequence"] for r in records if r["kind"] == "command.settled"}
        self.assertTrue(intents)
        self.assertEqual(set(intents), set(settled))
        self.assertTrue(all(intents[key] < settled[key] for key in intents))
        self.assertTrue(any(r["kind"] == "coverage.accepted" for r in records))
        self.assertEqual(jobs[0].stat().st_mode & 0o777, 0o600)

    def test_invalid_required_job_destination_stops_before_qualification(self):
        path = self.root / "not-directory"
        path.write_text("keep")
        result = self.run_simulation("--recovery-state-dir", str(path))
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertEqual(path.read_text(), "keep")
        self.assertIn("job", (result.stdout + result.stderr).lower())
        self.assertFalse(list((self.root / "state" / "disktest" / "jobs").glob("*.job.jsonl")))

    def test_rc9_preference_and_pure_help_controls(self):
        result = self.invoke("--help")
        self.assertEqual(result.returncode, 0)
        self.assertFalse((self.root / "state").exists())
        result = self.invoke("config", "show", "--json", "--no-log", "--preferences-file",
                             self.preferences(3, {"retries": 3, "log_level": "none"}))
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        data = json.loads(result.stdout)
        self.assertFalse(data["operation_authorization"])
        self.assertFalse(data["target_accessed"])
        self.assertFalse(list((self.root / "state" / "disktest" / "jobs").glob("*.job.jsonl")))
