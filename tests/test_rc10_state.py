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

    def test_unidentified_inventory_has_a_decision_without_recovery_identity(self):
        from disktest_core import job_history, runtime_errors
        result = self.invoke("--simulate", "usb-limited", "--yes", "--job-checked",
                             "--allow-destructive", "--no-log", "--color", "never")
        self.assertEqual(result.returncode, 3, result.stderr)
        path, = self.root.rglob("*.job.jsonl")
        report = json.loads(self.invoke("job", "inspect", str(path), "--json", "--no-log").stdout)
        self.assertEqual(report["status"], "closed")
        self.assertTrue(report["header"]["identity"]["diagnostic_only"])
        self.assertIsNone(report["header"]["settings"])
        self.assertFalse(report["accepted_runtime_coverage"])
        self.assertFalse(report["operation_authorization"])
        self.assertEqual(report["decision"]["result"]["verdict"], "DISKTEST ERROR")
        with self.assertRaisesRegex(runtime_errors.CheckError, "no recoverable settings"):
            job_history.settings_record(report)

    def test_concurrent_same_order_and_serial_never_cross_links_or_replaces_evidence(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier

        cases = [("read-resume", 0, "pass", "PASS")] * 3 + [
            ("crc-error", 3, "error-connection", "DISKTEST ERROR — CONNECTION"),
            ("write-growing-fault", 2, "fail-drive", "FAIL DRIVE"),
            ("emc-520", 4, "stop-diagnostics", "STOP"),
            ("identity-change", 2, "stopped-unsafe", "STOPPED UNSAFE"),
            ("cancel", 130, "interrupted", "DISKTEST ERROR — INCOMPLETE")]
        activity, debug, jobs = (self.root / name for name in ("orders", "debug", "jobs"))
        activity.mkdir(mode=0o700)
        prior = activity / "QA0001_SIMVENDOR_SIMULATED_WORKSHOP_SSD_SIM-READ-RESUME.log.txt"
        prior.write_bytes(b"other operator's earlier run\n")
        start = Barrier(len(cases))

        def execute(case):
            start.wait(timeout=10)
            return self.invoke("--simulate", case[0], "--yes", "--job-checked",
                "--allow-destructive", "--no-preferences", "--inventory", "none",
                "--color", "never", "--progress", "plain", "--output", "normal",
                "--operator-log-dir", str(activity), "--internal-debug-dir", str(debug),
                "--recovery-state-dir", str(jobs), "--log-level", "concise", "--work-order", "QA0001")

        with ThreadPoolExecutor(max_workers=len(cases)) as pool:
            results = list(pool.map(execute, cases))
        for case, result in zip(cases, results):
            self.assertEqual(result.returncode, case[1], result.stderr + result.stdout[-1500:])
        self.assertEqual(prior.read_bytes(), b"other operator's earlier run\n")
        logs = set(activity.glob("*.log.txt")) - {prior}
        self.assertEqual(len(logs), len(cases))
        runs, serials = set(), []
        for path in activity.glob("*.recovery.json"):
            record = json.loads(path.read_text())["record"]
            serial = record["identity"]["serial"]
            log = activity / record["log"]["name"]
            self.assertIn(log, logs)
            logs.remove(log)
            self.assertGreater(record["log"]["bytes_synced"], 0)
            self.assertLessEqual(record["log"]["bytes_synced"], log.stat().st_size)
            self.assertIn(serial, log.read_text())
            self.assertEqual(record["summary"]["verdict"], "PENDING DECISION")
            runs.add(record["run_id"])
            serials.append(serial)
        self.assertFalse(logs)
        self.assertEqual(len(runs), len(cases))
        self.assertCountEqual(serials, ["SIM-" + name.upper() for name, *_ in cases])
        dispositions, ids, epochs = [], set(), set()
        for path in jobs.glob("*.job.jsonl"):
            rows = path.read_text().splitlines()
            first, last = json.loads(rows[0]), json.loads(rows[-1])
            self.assertEqual((first["kind"], last["kind"]), ("job.open", "job.close"))
            opened, closed = first["payload"], last["payload"]
            self.assertEqual(opened["job_id"], closed["job_id"])
            ids.add(opened["job_id"])
            epochs.add(opened["target"]["epoch"])
            decision = json.loads(path.with_suffix(".decision.json").read_text())
            self.assertEqual(decision["job_id"], opened["job_id"])
            self.assertEqual(decision["job_sha256"], last["sha256"])
            self.assertEqual(closed["disposition"], "prepared")
            dispositions.append((opened["identity"]["serial"], decision["result"]["disposition"]))
            for key in ("outstanding_commands", "outstanding_local_io", "authority_reusable", "coverage_reusable"):
                self.assertFalse(closed[key])
        expected = [("SIM-" + name.upper(), d) for name, _, d, _ in cases if d]
        self.assertCountEqual(dispositions, expected)
        self.assertEqual((len(ids), len(epochs)), (len(expected), len(expected)))
        journals = list(debug.glob("session-*.jsonl"))
        self.assertEqual(len(journals), len(cases))
        for path in journals:
            rows = path.read_text().splitlines()
            first, last = json.loads(rows[0]), json.loads(rows[-1])
            self.assertEqual((first["kind"], last["kind"]), ("invocation.request", "journal.close"))
            self.assertEqual(first["session"], last["session"])
            self.assertEqual(path.name, "session-" + first["session"] + ".jsonl")

    def test_eight_concurrent_jobs_keep_all_explicit_evidence_roles_and_dispositions_independent(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier
        choices = {"sata-hdd": (0, "pass"), "sata-ssd": (0, "pass"),
                   "hpe-hdd": (0, "pass"), "hpe-ssd": (0, "pass"),
                   "nvme-4kn": (0, "pass"), "read-resume": (0, "pass"),
                   "cancel": (130, "interrupted"), "medium-error": (2, "fail-drive")}
        jobs, debug = self.root / "custom-jobs", self.root / "custom-private"
        activity, reports = self.root / "custom-activity", self.root / "custom-reports"
        start = Barrier(len(choices))
        def execute(scenario):
            start.wait(timeout=10)
            result = self.invoke("--simulate", scenario, "--yes", "--job-checked",
                "--allow-destructive", "--no-preferences", "--no-log", "--inventory", "none",
                "--color", "never", "--progress", "plain", "--output", "normal",
                "--operator-log-dir", str(activity), "--internal-debug-dir", str(debug),
                "--recovery-state-dir", str(jobs), "--qualification-report-dir", str(reports))
            return scenario, result
        with ThreadPoolExecutor(max_workers=len(choices)) as pool:
            results = list(pool.map(execute, choices))
        for scenario, result in results:
            self.assertEqual(result.returncode, choices[scenario][0], result.stderr + result.stdout[-1500:])
        self.assertFalse(activity.exists() or reports.exists(), "Directory configuration must not enable optional output")
        job_paths = list(jobs.glob("*.job.jsonl"))
        debug_paths = list(debug.glob("session-*.jsonl"))
        self.assertEqual(len(job_paths), len(choices))
        self.assertEqual(len(debug_paths), len(choices))
        observed = {}
        job_ids, epochs, times = set(), set(), []
        for path in job_paths:
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            rows = [json.loads(line) for line in path.read_text().splitlines()]
            self.assertEqual([row["sequence"] for row in rows], list(range(1, len(rows)+1)))
            previous = "0" * 64
            for row in rows:
                self.assertEqual(row["previous_sha256"], previous)
                body = {key: value for key, value in row.items() if key != "sha256"}
                previous = hashlib.sha256(json.dumps(body, sort_keys=True, ensure_ascii=True,
                    separators=(",", ":"), allow_nan=False).encode("ascii")).hexdigest()
                self.assertEqual(row["sha256"], previous)
            self.assertEqual(rows[0]["kind"], "job.open")
            self.assertEqual(rows[-1]["kind"], "job.close")
            header, close = rows[0]["payload"], rows[-1]["payload"]
            self.assertTrue(header["simulated"])
            serial = header["identity"]["serial"]
            self.assertNotIn(serial, observed)
            self.assertNotIn(header["job_id"], job_ids)
            self.assertNotIn(header["target"]["epoch"], epochs)
            job_ids.add(header["job_id"]); epochs.add(header["target"]["epoch"])
            times.append((header["created_unix"], close["closed_unix"]))
            decision = json.loads(path.with_suffix(".decision.json").read_text())
            self.assertEqual(decision["job_id"], header["job_id"])
            self.assertEqual(decision["job_sha256"], previous)
            self.assertEqual(close["disposition"], "prepared")
            observed[serial] = (decision["result"]["disposition"], path)
            self.assertFalse(close["outstanding_commands"] or close["outstanding_local_io"])
            self.assertFalse(close["authority_reusable"] or close["coverage_reusable"])
        self.assertEqual({serial: row[0] for serial, row in observed.items()},
                         {"SIM-" + case.upper(): result[1] for case, result in choices.items()})
        self.assertTrue(any(a < d and c < b for i, (a,b) in enumerate(times) for c,d in times[i+1:]),
                        "The externally launched job intervals never overlapped")
        for path in debug_paths:
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            rows = [json.loads(line) for line in path.read_text().splitlines()]
            self.assertEqual(rows[-1]["kind"], "journal.close")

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
