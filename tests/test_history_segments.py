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

    def run_with_limits(self, records, size, *, cut=""):
        script = """
import pathlib, sys
sys.path.insert(0, sys.argv[1])
from disktest import engine, job_history
job_history.RECORD_COUNT_LIMIT = int(sys.argv[2])
job_history.FILE_LIMIT = int(sys.argv[3])
if sys.argv[4] == "collision":
    handover = job_history.JobHistory._handover
    def preexisting(history):
        path = pathlib.Path(history.path).with_suffix(".part-00000001.jsonl")
        with path.open("xb") as stream:
            stream.write(b"prior independent bytes")
        return handover(history)
    job_history.JobHistory._handover = preexisting
if sys.argv[4] == "lost-after-prefix":
    # The predecessor exists at initial replay. Emulate loss during the
    # independently supervised verification of the final segment.
    verify = job_history._verify_closed_input
    def late_loss(item, identity):
        result = verify(item, identity)
        path = pathlib.Path(item.path)
        if ".job.part-" in path.name:
            earlier, = path.parent.glob("*.job.part-00000001.jsonl")
            earlier.rename(earlier.with_suffix(".moved"))
        return result
    job_history._verify_closed_input = late_loss
if sys.argv[4] == "changed-boot":
    commit = job_history.commit_decision
    def changed_boot(history, execution, journals):
        job_history._boot_id = lambda simulated: "other-boot"
        return commit(history, execution, journals)
    job_history.commit_decision = changed_boot
if sys.argv[4] == "space-at-close":
    import errno
    append = job_history.JobHistory._append
    def full(history, kind, payload, **kwargs):
        if kind == "job.close":
            raise OSError(errno.ENOSPC, "simulated competing allocation during close")
        return append(history, kind, payload, **kwargs)
    job_history.JobHistory._append = full
if sys.argv[4] == "lost-before-publication":
    commit = job_history.commit_decision
    def missing(history, execution, journals):
        path = pathlib.Path(history.path).with_suffix(".part-00000001.jsonl")
        path.rename(path.with_suffix(".moved"))
        return commit(history, execution, journals)
    job_history.commit_decision = missing
sys.exit(engine.main(["--simulate", "sata-ssd", "--yes", "--job-checked", "--allow-destructive",
                      "--no-log", "--no-preferences", "--inventory", "none", "--color", "never"]))
"""
        result = subprocess.run([sys.executable, "-I", "-S", "-B", "-c", script,
                                 str(ROOT / "source"), str(records), str(size), cut], cwd=self.root,
                                env=dict(os.environ, XDG_STATE_HOME=str(self.root / "state"),
                                         XDG_CONFIG_HOME=str(self.root / "config")),
                                capture_output=True, text=True, timeout=120)
        job, = self.root.rglob("*.job.jsonl")
        if cut:
            self.assertEqual(result.returncode, 2, result.stderr + result.stdout[-800:])
            self.assertIn("DISKTEST ERROR", result.stderr + result.stdout)
            self.assertNotRegex(result.stdout + result.stderr, r"(?m)^(?:Result: )?PASS\b")
            self.assertFalse(list(self.root.rglob("*.job.decision.json")))
            return job
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout[-800:])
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

    def test_a_preexisting_next_part_is_never_appended_or_replaced(self):
        job = self.run_with_limits(37, 128 * 1024 * 1024, cut="collision")
        part = job.with_suffix(".part-00000001.jsonl")
        self.assertEqual(part.read_bytes(), b"prior independent bytes")
        self.assertEqual(json.loads(job.read_bytes().splitlines()[-1])["kind"], "job.segment")
        with self.assertRaises(runtime_errors.CheckError):
            job_history.inspect_job(job, self.identity)

    def test_loss_of_a_predecessor_while_checking_other_inputs_withholds_the_decision(self):
        job = self.run_with_limits(37, 128 * 1024 * 1024, cut="lost-after-prefix")
        self.assertTrue(job.with_suffix(".part-00000001.moved").exists())
        with self.assertRaises(runtime_errors.CheckError):
            job_history.inspect_job(job, self.identity)

    def test_a_changed_boot_does_not_inherit_the_authority_to_publish(self):
        job = self.run_with_limits(37, 128 * 1024 * 1024, cut="changed-boot")
        report = job_history.inspect_job(job, self.identity)
        self.assertEqual(report["status"], "incomplete")
        self.assertFalse(report["operation_authorization"] or report["accepted_runtime_coverage"])

    def test_space_exhaustion_at_close_preserves_the_non_authorizing_prefix(self):
        job = self.run_with_limits(37, 128 * 1024 * 1024, cut="space-at-close")
        report = job_history.inspect_job(job, self.identity)
        self.assertEqual(report["status"], "incomplete")
        self.assertFalse(report["operation_authorization"] or report["accepted_runtime_coverage"])
        self.assertGreater(report["records_verified"], 37)

    def test_loss_of_a_predecessor_after_close_prevents_publication(self):
        job = self.run_with_limits(100000, 96 * 1024, cut="lost-before-publication")
        self.assertTrue(job.with_suffix(".part-00000001.moved").exists())
        last = sorted(job.parent.glob("*.job.part-*.jsonl"))[-1]
        self.assertEqual(json.loads(last.read_bytes().splitlines()[-1])["kind"], "job.close")
        with self.assertRaises(runtime_errors.CheckError):
            job_history.inspect_job(job, self.identity)
