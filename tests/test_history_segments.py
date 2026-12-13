"""T10-56. Force real journal handovers with small per-file limits only."""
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


class HistorySegmentTests(unittest.TestCase):
    def setUp(self):
        if os.geteuid() == 0:
            self.skipTest("Ordinary-account temporary state fixture")
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.identity = journal_setup.log_operator_identity()

    def run_with_limits(self, records, size):
        script = """
import sys
sys.path.insert(0, sys.argv[1])
from disktest import engine, job_history
job_history.RECORD_COUNT_LIMIT = int(sys.argv[2])
job_history.FILE_LIMIT = int(sys.argv[3])
sys.exit(engine.main(["--simulate", "sata-ssd", "--yes", "--job-checked", "--allow-destructive",
                      "--no-log", "--no-preferences", "--inventory", "none", "--color", "never"]))
"""
        result = subprocess.run([sys.executable, "-I", "-S", "-B", "-c", script,
                                 str(ROOT / "source"), str(records), str(size)], cwd=self.root,
                                env=dict(os.environ, XDG_STATE_HOME=str(self.root / "state"),
                                         XDG_CONFIG_HOME=str(self.root / "config")),
                                capture_output=True, text=True, timeout=120)
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout[-800:])
        job, = self.root.rglob("*.job.jsonl")
        parts = [job] + sorted(job.parent.glob("*.job.part-*.jsonl"))
        self.assertGreater(len(parts), 2)
        previous, count, outstanding = "0" * 64, 0, set()
        crossed = False
        for index, path in enumerate(parts):
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            lines = path.read_bytes().splitlines()
            self.assertLessEqual(len(lines), records)
            self.assertLessEqual(path.stat().st_size, size)
            for raw in lines:
                row = json.loads(raw)
                count += 1
                self.assertEqual(row["sequence"], count)
                self.assertEqual(row["previous_sha256"], previous)
                previous = row.pop("sha256")
                body = json.dumps(row, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode("ascii")
                self.assertEqual(previous, hashlib.sha256(body).hexdigest())
                if row["kind"] == "command.intent":
                    outstanding.add(row["payload"]["command_id"])
                elif row["kind"] == "command.settled":
                    outstanding.remove(row["payload"]["command_id"])
            if index < len(parts) - 1:
                self.assertEqual(row["kind"], "job.segment")
                self.assertEqual(row["payload"]["next_segment"], index + 1)
                crossed |= bool(outstanding)
        self.assertFalse(outstanding)
        inspected = job_history.inspect_job(job, self.identity)
        self.assertEqual(inspected["status"], "closed")
        self.assertEqual(inspected["records_verified"], count)
        self.assertEqual(inspected["segments_verified"], len(parts))
        self.assertEqual(inspected["decision"]["job_sha256"], previous)
        self.assertEqual(inspected["decision"]["result"]["verdict"], "PASS")
        self.assertFalse(inspected["accepted_runtime_coverage"])
        self.assertTrue(inspected["historical_coverage_records"])
        return job, parts, crossed

    def test_record_handover_retains_actor_and_rejects_missing_or_replaced_part(self):
        job, parts, crossed = self.run_with_limits(37, 128 * 1024 * 1024)
        self.assertTrue(crossed)
        second = parts[1]
        saved = second.with_suffix(".kept")
        second.rename(saved)
        with self.assertRaises(runtime_errors.CheckError):
            job_history.inspect_job(job, self.identity)
        second.symlink_to(saved)
        with self.assertRaises(runtime_errors.CheckError):
            job_history.inspect_job(job, self.identity)
        second.unlink()
        saved.rename(second)
        second.write_bytes(second.read_bytes().replace(b'"sequence":38', b'"sequence":39', 1))
        with self.assertRaises(runtime_errors.CheckError):
            job_history.inspect_job(job, self.identity)

    def test_byte_handover_and_torn_tail_do_not_invent_coverage_or_another_result(self):
        job, parts, _ = self.run_with_limits(100000, 96 * 1024)
        tail = parts[-1]
        with tail.open("r+b") as stream:
            stream.truncate(tail.stat().st_size - 7)
        report = job_history.inspect_job(job, self.identity)
        self.assertTrue(report["torn_tail"])
        self.assertEqual(report["status"], "incomplete")
        self.assertIsNone(report["decision"])
        self.assertFalse(report["operation_authorization"] or report["accepted_runtime_coverage"])
