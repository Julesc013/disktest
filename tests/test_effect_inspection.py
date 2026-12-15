"""A12-14/15. Stop on each side of dispatch, acknowledgement and persistence."""
import json
import unittest
from unittest.mock import patch

from disktest import job_history
from support import state


class EffectInspection(unittest.TestCase):
    setUp = state.StateFixture.setUp
    invoke = state.StateFixture.invoke

    def recording(self):
        actual = self.invoke("--simulate", "sata-hdd", "--yes", "--job-checked",
                             "--allow-destructive", "--no-log", "--color", "never")
        self.assertEqual(actual.returncode, 0, actual.stderr)
        job, = self.root.rglob("*.job.jsonl")
        records = job.read_bytes().splitlines(keepends=True)
        rows = [json.loads(line) for line in records]
        return job, records, rows

    def inspect_prefix(self, lines):
        prefix = self.root / "cut.job.jsonl"
        prefix.write_bytes(b"".join(lines))
        prefix.chmod(0o600)
        with patch("subprocess.Popen", side_effect=AssertionError("History must be offline")):
            report = job_history.inspect_job(prefix, {"uid": prefix.stat().st_uid})
        self.assertEqual(report["status"], "incomplete")
        self.assertFalse(report["operation_authorization"] or report["target_accessed"]
                         or report["accepted_runtime_coverage"])
        return report

    def test_settled_worker_loses_no_possible_write_before_barriers_are_recorded(self):
        _, records, rows = self.recording()
        index = next(i for i, r in enumerate(rows) if r["kind"] == "command.intent"
                     and "if=/dev/zero" in r["payload"]["argv"])
        key = rows[index]["payload"]["command_id"]
        capacity = rows[0]["payload"]["target"]["size"]
        for n, expected in enumerate(("intent", "admitted", "launched", "observed", "settled", "written")):
            with self.subTest(boundary=expected):
                report = self.inspect_prefix(records[:index + n + 1])
                effect, = report["unreconciled_effects"]
                self.assertEqual(effect["command_id"], key)
                self.assertEqual(effect["phase"], expected)
                self.assertEqual(effect["step"], "zero")
                self.assertEqual(effect["potential_range"], [0, capacity])
                self.assertEqual(report["outstanding_commands"], [key] if n < 4 else [])
        persist = next(i for i, r in enumerate(rows) if r["kind"] == "coverage.accepted"
                       and r["payload"]["step"] == "zero" and r["payload"]["kind"] == "persist")
        self.assertEqual(self.inspect_prefix(records[:persist])["unreconciled_effects"][0]["phase"], "written")
        self.assertEqual(self.inspect_prefix(records[:persist + 1])["unreconciled_effects"], [])

    def test_stage_proof_distinguishes_metadata_and_firmware_from_worker_exit(self):
        _, records, rows = self.recording()
        for step in ("short", "prepare", "filesystem", "teardown"):
            with self.subTest(step=step):
                i = next(i for i, r in enumerate(rows) if r["kind"] == "stage.accepted"
                         and r["payload"]["step"] == step)
                before = self.inspect_prefix(records[:i])
                self.assertEqual(before["outstanding_commands"], [])
                pending = before["unreconciled_effects"]
                self.assertTrue(pending)
                self.assertEqual({r["step"] for r in pending}, {step})
                self.assertTrue(all(r["phase"] == "settled" for r in pending))
                self.assertEqual(self.inspect_prefix(records[:i + 1])["unreconciled_effects"], [])

    def test_reopen_committed_decision_without_target_or_second_grade(self):
        job, records, _ = self.recording()
        original = job.with_suffix(".decision.json").read_bytes()
        decision = json.loads(original)
        for _ in range(2):
            report = self.invoke("job", "inspect", str(job), "--no-log", "--color", "never")
            self.assertEqual(report.returncode, 0, report.stderr)
            self.assertIn(decision["decision_id"], report.stdout)
            self.assertIn(decision["card"]["result"], report.stdout)
            self.assertIn("Historical", report.stdout)
        self.assertEqual(job.read_bytes(), b"".join(records))
        self.assertEqual(job.with_suffix(".decision.json").read_bytes(), original)
        self.assertEqual(list(self.root.rglob("*.job.jsonl")), [job])

    def test_rehashed_history_cannot_use_another_barrier_or_ordinary_queries(self):
        import hashlib
        from disktest import runtime_errors
        _, _, rows = self.recording()
        persist = [i for i, row in enumerate(rows) if row["kind"] == "coverage.accepted"
                   and row["payload"]["kind"] == "persist"]
        front, zero = persist
        health = [row["payload"]["command_id"] for row in rows[:zero]
                  if row["kind"] == "observation.terminal" and row["payload"]["argv"][0] == "smartctl"
                  and row["payload"]["status"] == 0]
        actual = rows[zero]["payload"]["source_observation_ids"]
        for wrong in (rows[front]["payload"]["source_observation_ids"], actual[::-1], health[-2:]):
            with self.subTest(source=wrong):
                rows[zero]["payload"]["source_observation_ids"] = wrong
                digest = "0" * 64
                lines = []
                for row in rows[:zero + 1]:
                    content = dict(row, previous_sha256=digest)
                    del content["sha256"]
                    digest = hashlib.sha256(job_history.canonical(content)).hexdigest()
                    lines.append(job_history.canonical(dict(content, sha256=digest)) + b"\n")
                with self.assertRaisesRegex(runtime_errors.CheckError, "barrier|persistence"):
                    self.inspect_prefix(lines)
