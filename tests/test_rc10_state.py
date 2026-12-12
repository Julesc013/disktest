"""Independent CLI witnesses for RC10 evidence paths and durable job history.

All work is simulated or performed on regular temporary files. The assertions
describe the public contract independently of the runtime's implementation.
"""
import hashlib
import json
import os
import io
from unittest import mock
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
        self.env = dict(os.environ, XDG_STATE_HOME=str(self.root / "state"),
                        XDG_CONFIG_HOME=str(self.root / "configuration"))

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

    def test_target_free_job_inspection_and_corrupt_or_torn_records(self):
        result = self.run_simulation()
        self.assertEqual(result.returncode, 0, result.stderr)
        job, = (self.root / "state" / "disktest" / "jobs").glob("*.job.jsonl")
        records = job.read_bytes().splitlines(keepends=True)
        inspected = self.invoke("job", "inspect", str(job), "--json", "--no-log")
        self.assertEqual(inspected.returncode, 0, inspected.stderr + inspected.stdout)
        data = json.loads(inspected.stdout)
        self.assertEqual(data["status"], "closed")
        self.assertEqual(data["records_verified"], len(records))
        self.assertFalse(data["target_accessed"] or data["operation_authorization"] or data["accepted_runtime_coverage"])
        self.assertEqual(data["outstanding_commands"], [])
        # Distinguish a valid durable prefix interrupted during expansion
        # from corruption of a complete record.
        torn = self.root / "torn.job.jsonl"
        torn.write_bytes(b"".join(records[:-1]) + records[-1][:31])
        torn.chmod(0o600)
        inspected = self.invoke("job", "inspect", str(torn), "--json", "--no-log")
        self.assertEqual(inspected.returncode, 0, inspected.stderr)
        prefix = json.loads(inspected.stdout)
        self.assertTrue(prefix["torn_tail"])
        self.assertEqual(prefix["status"], "incomplete")
        self.assertFalse(prefix["operation_authorization"])
        altered = self.root / "altered.job.jsonl"
        row = json.loads(records[0])
        row["payload"]["coverage_reusable"] = True
        altered.write_bytes((json.dumps(row) + "\n").encode() + b"".join(records[1:]))
        altered.chmod(0o600)
        rejected = self.invoke("job", "inspect", str(altered), "--json", "--no-log")
        self.assertEqual(rejected.returncode, 2, rejected.stderr)
        self.assertIn("hash", rejected.stderr.lower())

    def test_deliberate_profile_adoption_and_reset(self):
        active = self.root / "configuration" / "disktest" / "preferences.json"
        selected = self.root / "my-activity"
        preview = self.invoke("config", "save", "--json", "--operator-log-dir", str(selected), "--no-log")
        self.assertEqual(preview.returncode, 0, preview.stderr + preview.stdout)
        self.assertFalse(active.exists())
        save = self.invoke("config", "save", "--json", "--operator-log-dir", str(selected), "--apply", "--no-log")
        self.assertEqual(save.returncode, 0, save.stderr + save.stdout)
        self.assertEqual(active.stat().st_mode & 0o777, 0o600)
        self.assertFalse(selected.exists())
        loaded = self.invoke("config", "show", "--json", "--no-log")
        self.assertEqual(loaded.returncode, 0, loaded.stderr)
        rows = {row["name"]: row for row in json.loads(loaded.stdout)["settings"]}
        self.assertEqual(rows["operator_log_dir"]["value"], str(selected))
        builtin = self.invoke("config", "show", "--json", "--no-log", "--no-preferences")
        self.assertEqual(builtin.returncode, 0, builtin.stderr)
        rows = {row["name"]: row for row in json.loads(builtin.stdout)["settings"]}
        self.assertEqual(rows["operator_log_dir"]["value"], "")
        reset_preview = self.invoke("config", "reset", "--json", "--no-log")
        self.assertEqual(reset_preview.returncode, 0, reset_preview.stderr)
        self.assertEqual(json.loads(active.read_text())["preferences"]["operator_log_dir"], str(selected))
        reset = self.invoke("config", "reset", "--json", "--no-log", "--apply")
        self.assertEqual(reset.returncode, 0, reset.stderr)
        self.assertEqual(json.loads(active.read_text())["preferences"], {})
        self.assertFalse(selected.exists())

    def test_history_can_only_restore_fresh_settings_after_exact_identity_and_policy(self):
        from disktest_core import job_history, journal_setup, models, saved_settings, simulation
        result = self.run_simulation("--retries", "3")
        self.assertEqual(result.returncode, 0, result.stderr)
        job, = (self.root / "state" / "disktest" / "jobs").glob("*.job.jsonl")
        device = simulation.simulated_device("sata-ssd")
        report = job_history.inspect_job(job, journal_setup.log_operator_identity())
        selection = job_history.settings_record(report, now=None)
        current = models.Config(allow_destructive=True, job_check="yes", approved_plan_digest="old",
                                yes=True, audited=True, full_read_required=True, preserve_data=True)
        recovered = saved_settings.restore_recovery_settings(current, device, selection)
        self.assertEqual(recovered.retries, 3)
        self.assertFalse(recovered.allow_destructive or recovered.yes or recovered.approved_plan_digest)
        self.assertEqual(recovered.job_check, "unknown")
        self.assertTrue(recovered.full_read_required and recovered.preserve_data)
        wrong = simulation.simulated_device("sata-ssd")
        wrong.serial = "DIFFERENT-SYNTHETIC"
        from disktest_core import runtime_errors
        with self.assertRaises(runtime_errors.IdentityConflict):
            saved_settings.restore_recovery_settings(current, wrong, selection)

        # Exercise the real suggestion and explicit ID routes through the
        # engine, with a deliberately torn final record and no activity file.
        from disktest_core import engine, terminal_ui
        original = job.read_bytes().splitlines(keepends=True)
        job.write_bytes(b"".join(original[:-1]) + original[-1][:14])
        stream = io.StringIO()
        ui = terminal_ui.UI("never", stream)
        runner = simulation.SimRunner("sata-ssd", ui)
        current.recovery_state_dir = str(job.parent)
        current.interactive, current.yes, current.log_level = True, False, "none"
        with mock.patch.object(ui, "question", return_value="yes"):
            found = engine.offer_session_recovery(current, device, runner, ui)
        self.assertEqual(found.retries, 3)
        self.assertFalse(found.approved_plan_digest or found.allow_destructive)
        self.assertEqual(found.job_check, "unknown")
        with mock.patch.object(ui, "question", return_value="yes"):
            by_id = engine.offer_session_recovery(current, device, runner, ui, explicit_path=report["job_id"])
        self.assertEqual(by_id.retries, 3)
        self.assertFalse(by_id.approved_plan_digest or by_id.allow_destructive)
        self.assertIn("Earlier changes may be partial", stream.getvalue())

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
