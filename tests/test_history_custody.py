"""T10-47. Damage independently copied synthetic history at actor boundaries."""
import copy
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from disktest import job_history, journal_setup, runtime_errors


ROOT = Path(__file__).resolve().parents[1]


class HistoryCustodyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if os.geteuid() == 0:
            raise unittest.SkipTest("Ordinary-account state required")
        state = tempfile.TemporaryDirectory()
        cls.addClassCleanup(state.cleanup)
        cls.root = Path(state.name)
        cls.identity = journal_setup.log_operator_identity()
        subprocess.run([sys.executable, "-I", "-S", "-B", str(ROOT / "run.py"), "--simulate", "sata-ssd",
                        "--yes", "--job-checked", "--allow-destructive", "--no-log", "--no-preferences"],
                       cwd=state.name, env=dict(os.environ, XDG_STATE_HOME=state.name,
                                               XDG_CONFIG_HOME=state.name), capture_output=True,
                       check=True, timeout=120)
        job, = (cls.root / "disktest" / "jobs").glob("*.job.jsonl")
        cls.records = [json.loads(line) for line in job.read_bytes().splitlines()]
        proof = next(row for row in cls.records if row["kind"] == "coverage.accepted"
                     and row["payload"]["kind"] == "write")
        cls.key = proof["payload"]["source_observation_ids"][0]
        cls.index = {row["kind"]: i for i, row in enumerate(cls.records)
                     if row["payload"].get("command_id") == cls.key}
        cls.stop = cls.records.index(proof) + 1

    def inspect(self, rows):
        path = self.root / "copy.job.jsonl"
        digest = "0" * 64
        with path.open("wb") as out:
            for n, row in enumerate(rows, 1):
                body = dict(schema=1, sequence=n, kind=row["kind"], previous_sha256=digest, payload=row["payload"])
                raw = json.dumps(body, allow_nan=False, sort_keys=True, separators=(",", ":")).encode("ascii")
                digest = hashlib.sha256(raw).hexdigest()
                out.write(json.dumps(dict(body, sha256=digest)).encode("ascii") + b"\n")
        path.chmod(0o600)
        return job_history.inspect_job(path, self.identity, include_sample=False)

    def test_every_prefix_retains_custody_until_settlement_and_never_resumes(self):
        cuts = ["command.intent", "command.admitted", "command.launch", "observation.terminal", "command.settled"]
        for kind in cuts + ["proof", "close"]:
            end = self.stop if kind == "proof" else len(self.records) if kind == "close" else self.index[kind] + 1
            with self.subTest(kind=kind):
                report = self.inspect(self.records[:end])
                self.assertEqual(report["status"], "incomplete")
                self.assertIsNone(report["decision"])
                self.assertEqual(self.key in report["outstanding_commands"], kind in cuts[:-1])
                self.assertFalse(report["accepted_runtime_coverage"] or report["operation_authorization"])
                self.assertFalse(report["target_accessed"])
                self.assertTrue(report["mutation_may_have_been_attempted"])

    def test_coverage_needs_an_ordered_matching_admission_launch_and_observation(self):
        for cause in ("command.admitted", "command.launch", "reordered", "argv", "epoch", "second admission",
                      "settled elsewhere", "terminal contradicts launch"):
            rows = copy.deepcopy(self.records[:self.stop])
            admitted, launch = self.index["command.admitted"], self.index["command.launch"]
            if cause in self.index:
                rows.pop(self.index[cause])
            elif cause == "reordered":
                rows[admitted], rows[launch] = rows[launch], rows[admitted]
            elif cause == "argv":
                rows[self.index["observation.terminal"]]["payload"]["argv"] = ["different"]
            elif cause == "epoch":
                rows[launch]["payload"]["target_epoch"] = "different"
            elif cause == "second admission":
                rows.insert(admitted, rows[admitted])
            elif cause == "settled elsewhere":
                rows[self.index["command.settled"]]["payload"]["target_epoch"] = "different"
            else:
                rows[self.index["command.settled"]]["payload"]["actor_state"] = "not-launched"
            with self.subTest(cause=cause), self.assertRaises(runtime_errors.CheckError):
                self.inspect(rows)

    def test_unknown_local_worker_state_cannot_be_read_as_quiescent(self):
        rows = self.records[:1] + [{"kind": "local.intent", "payload": {"activity_id": "pending"}}]
        self.assertEqual(self.inspect(rows)["outstanding_local_io"], ["pending"])
        for status in ("reaping", "", None):
            with self.subTest(status=status), self.assertRaises(runtime_errors.CheckError):
                self.inspect(rows + [{"kind": "local.settled", "payload": {"activity_id": "pending", "status": status}}])

    def test_prelaunch_refusal_and_uncertain_spawn_have_different_custody(self):
        for actor in ("not-launched", "unobserved"):
            rows = self.records[:self.index["command.intent"] + 1]
            if actor == "unobserved":
                rows.append(self.records[self.index["command.admitted"]])
            for kind in ("observation.terminal", "command.settled"):
                terminal = copy.deepcopy(self.records[self.index[kind]])
                terminal["payload"].update(status=125, actor_state=actor, complete=False)
                rows.append(terminal)
            with self.subTest(actor=actor):
                report = self.inspect(rows)
                self.assertEqual(self.key in report["outstanding_commands"], actor == "unobserved")
                self.assertFalse(report["accepted_runtime_coverage"] or report["operation_authorization"])
                self.assertIsNone(report["decision"])
