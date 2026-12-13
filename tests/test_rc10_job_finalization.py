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
sys.path.insert(0, sys.argv[1] + "/source")
from disktest import engine, job_history, journal, runtime_errors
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

    def test_post_close_result_is_replayable_from_the_same_decision(self):
        from capture_transcripts_rc7 import validate_case
        activity = self.root / "operator.log"
        result = self.invoke("--simulate", "ata-pending", "--yes", "--job-checked",
                             "--allow-destructive", "--color", "never", "--progress", "plain",
                             "--output", "debug", "--log-level", "normal", "--log", str(activity))
        self.assertEqual(result.returncode, 2, result.stderr)
        journal, = (self.root / "state" / "disktest" / "logs").glob("*.jsonl")
        decision, = self.root.rglob("*.job.decision.json")
        prefix = journal.read_text()
        self.assertTrue(result.stdout.startswith(prefix))
        self.assertNotIn("result_guidance", prefix)
        self.assertNotIn("\nResult\n", activity.read_text())
        saved = json.loads(decision.read_text())
        tail = [json.loads(line) for line in result.stdout[len(prefix):].splitlines()]
        self.assertEqual(len(tail), 1)
        self.assertEqual(tail[0]["payload"]["decision_id"], saved["decision_id"])
        self.assertEqual(tail[0]["payload"]["result_guidance"]["verdict"], "FAIL")
        def replay(console=result.stdout, operator=activity.read_text(), record=decision.read_text()):
            return validate_case("ata-pending", "debug", "normal", 2, console, operator, result.stderr,
                                 prefix, decision=record, version="0.9.0-rc.10")
        self.assertEqual(replay()["status"], "passed")
        for changes in ({"console": prefix}, {"operator": activity.read_text() + "PASS"},
                        {"record": None}, {"record": decision.read_text().replace('"FAIL"', '"PASS"')},
                        {"console": result.stdout.replace(saved["decision_id"], "0" * 64)}):
            with self.subTest(changes=tuple(changes)), self.assertRaises(ValueError):
                replay(**changes)

    def test_rehashed_decision_cannot_disagree_with_the_prepared_evidence(self):
        import copy
        import os
        from disktest import job_history, runtime_errors

        result = self.invoke("--simulate", "sata-ssd", "--yes", "--job-checked",
                             "--allow-destructive", "--no-log", "--color", "never")
        self.assertEqual(result.returncode, 0, result.stderr)
        job, = self.root.rglob("*.job.jsonl")
        path = job.with_suffix(".decision.json")
        original = json.loads(path.read_text())
        account = dict(uid=os.getuid(), gid=os.getgid(), home=str(self.root))
        inspect = lambda: job_history.inspect_job(job, account)
        self.assertEqual(inspect()["decision"], original)
        alterations = {
            "no receipt": lambda row: row.update(journals=[]),
            "operator only": lambda row: row["journals"][0].update(role="operator"),
            "duplicate role": lambda row: row["journals"].append(dict(row["journals"][0])),
            "false length": lambda row: row["journals"][0].update(bytes=False),
            "malformed digest": lambda row: row["journals"][0].update(sha256="bad"),
            "wrong verdict": lambda row: row["card"].update(verdict="FAIL"),
            "wrong exit": lambda row: row["result"].update(exit_code=2),
            "false exit": lambda row: row["result"].update(exit_code=False),
            "relabelled proof": lambda row: row["result"].update(category="recovered"),
            "invented advice": lambda row: row["card"].update(next_action="Unrelated instruction"),
            "altered facts": lambda row: row.update(facts_sha256="f" * 64),
            "old source": lambda row: row["post"].update(source_sequence=row["post"]["last_material_sequence"]),
            "unrelated source": lambda row: row["post"].update(health_source_id="C404"),
            "other epoch": lambda row: row["post"].update(target_epoch="previous"),
            "missing post": lambda row: row.update(post={}),
        }
        for label, alter in alterations.items():
            with self.subTest(label=label):
                row = copy.deepcopy(original)
                row.pop("decision_id")
                alter(row)
                canonical = lambda obj: json.dumps(obj, sort_keys=True, ensure_ascii=True,
                                                   separators=(",", ":")).encode("ascii")
                row["decision_id"] = hashlib.sha256(canonical(row)).hexdigest()
                path.write_bytes(canonical(row) + b"\n")
                with self.assertRaises(runtime_errors.CheckError):
                    inspect()

    def test_replacement_retains_both_epochs_and_never_claims_post_on_the_new_drive(self):
        result = self.invoke("--simulate", "identity-change", "--yes", "--job-checked",
                             "--allow-destructive", "--no-log", "--color", "never")
        self.assertEqual(result.returncode, 2, result.stderr)
        job, = self.root.rglob("*.job.jsonl")
        records = [json.loads(line) for line in job.read_text().splitlines()]
        original = records[0]["payload"]["target"]["epoch"]
        final, = [row["payload"] for row in records if row["kind"] == "health.final"]
        self.assertEqual(final["state"], "prohibited")
        self.assertEqual(final["target_epoch"], original)
        self.assertNotEqual(final["observed_epoch"], original)
        self.assertNotIn("health_source_id", final)
        inspected = self.invoke("job", "inspect", str(job), "--json", "--no-log")
        self.assertEqual(inspected.returncode, 0, inspected.stderr)
        report = json.loads(inspected.stdout)
        self.assertEqual(report["status"], "closed")
        self.assertEqual(report["decision"]["result"]["verdict"], "STOP")
        self.assertEqual(report["decision"]["post"]["target_epoch"], original)

    def test_replacement_cannot_lend_a_health_source_even_to_a_refusal(self):
        from disktest import decision_record, runtime_errors
        refusal = {"target_epoch": "original", "state": "prohibited"}
        decision_record.check_target(refusal, "original", "replacement")
        for changed in ({"state": "current"}, {"health_source_id": "copied"},
                        {"target_epoch": "replacement"}, {"state": "attempted-unavailable"}):
            with self.subTest(changed=changed), self.assertRaises(runtime_errors.CheckError):
                decision_record.check_target(dict(refusal, **changed), "original", "replacement")

    def test_disputed_delivery_reuses_only_a_verified_existing_decision(self):
        # Discard the actual publisher response after its process settled.
        # The replacement check cannot invoke the operation or publisher twice.
        script = r"""
import os, pathlib, sys
from unittest.mock import patch
sys.path.insert(0, sys.argv[1] + "/source")
from disktest import engine, process_supervision, runtime_errors
original = process_supervision.supervised_io
calls = []
def supervise(name, callback, *args, **kwargs):
    if name != "Commit qualification decision":
        return original(name, callback, *args, **kwargs)
    calls.append(name)
    if len(calls) != 1:
        raise AssertionError("Decision publisher replayed")
    if sys.argv[2] == "before":
        raise runtime_errors.CheckError("Unavailable before publishing")
    receipt = original(name, callback, *args, **kwargs)
    if sys.argv[2] == "damaged":
        path, = pathlib.Path(os.environ["XDG_STATE_HOME"]).rglob("*.job.decision.json")
        path.chmod(0o640)
    raise runtime_errors.CheckError("No publisher acknowledgement")
with patch.object(process_supervision, "supervised_io", supervise):
    status = engine.main(sys.argv[3:])
assert len(calls) == 1
sys.exit(status)
"""
        for cut in ("lost", "before", "damaged"):
            with self.subTest(cut=cut):
                directory = self.root / cut
                directory.mkdir(mode=0o700)
                env = dict(self.env, XDG_STATE_HOME=str(directory / "state"))
                result = subprocess.run([sys.executable, "-I", "-S", "-B", "-c", script,
                    str(fixtures.ROOT), cut, "--simulate", "sata-ssd", "--yes", "--job-checked",
                    "--allow-destructive", "--no-log", "--color", "never", "--no-preferences"],
                    cwd=directory, env=env, text=True, capture_output=True, timeout=90)
                self.assertEqual(len(list(directory.rglob("*.job.jsonl"))), 1)
                records = list(directory.rglob("*.job.decision.json"))
                self.assertEqual(len(records), int(cut != "before"))
                if cut == "lost":
                    self.assertEqual(result.returncode, 0, result.stderr + result.stdout[-1000:])
                    self.assertIn(json.loads(records[0].read_text())["decision_id"], result.stdout)
                    self.assertIn("acknowledgement recovered", result.stdout + result.stderr)
                    self.assertNotIn("DISKTEST ERROR", result.stdout + result.stderr)
                else:
                    self.assertEqual(result.returncode, 2, result.stderr + result.stdout[-1000:])
                    self.assertIn("DISKTEST ERROR", result.stdout + result.stderr)
                    self.assertNotRegex(result.stdout + result.stderr, r"(?m)^(?:Result: )?PASS\b")
