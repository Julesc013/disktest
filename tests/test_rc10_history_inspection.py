"""Historical coverage is evidence only; no prior authority or credit returns."""
import hashlib
import json
import unittest

import test_rc10_state as fixtures


class HistoryInspectionTests(unittest.TestCase):
    setUp = fixtures.RC10StateTests.setUp
    invoke = fixtures.RC10StateTests.invoke
    def test_exact_historical_intervals_and_invalidations(self):
        result = self.invoke("--simulate", "hpe-ssd", "--yes", "--job-checked",
                             "--allow-destructive", "--no-log", "--color", "never")
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout[-1000:])
        job, = (self.root / "state" / "disktest" / "jobs").glob("*.job.jsonl")
        rows = [json.loads(line) for line in job.read_text().splitlines()]
        header = rows[0]["payload"]
        capacity = header["target"]["size"]
        self.assertTrue(any(row["kind"] == "coverage.invalidated" and
                            row["payload"]["step"] == "front" for row in rows))
        report = self.invoke("job", "inspect", str(job), "--json", "--no-log")
        self.assertEqual(report.returncode, 0, report.stderr)
        data = json.loads(report.stdout)
        self.assertFalse(data["operation_authorization"] or data["accepted_runtime_coverage"])
        spans = {(r["step"], r["kind"]): r for r in data["historical_coverage"]}
        self.assertEqual(spans["read", "read"]["historical_intervals"], [[0, capacity]])
        self.assertEqual(spans["read", "read"]["unverified_historical_intervals"], [])
        self.assertEqual(spans["front", "read"]["historical_intervals"], [[1048576, 1074790400]])
        self.assertEqual(spans["front", "read"]["last_recorded_current_intervals"], [])
        self.assertEqual(spans["read", "read"]["target_epoch"], header["target"]["epoch"])
        # Cut the actual record before its last 512-byte read credit. A
        # hash-valid prefix cannot silently credit the missing final extent.
        lines = job.read_bytes().splitlines(keepends=True)
        last_read = max(index for index, row in enumerate(rows) if row["kind"] == "coverage.accepted"
                        and row["payload"]["step"] == "read")
        prefix = self.root / "interrupted.job.jsonl"
        prefix.write_bytes(b"".join(lines[:last_read]))
        prefix.chmod(0o600)
        inspected = self.invoke("job", "inspect", str(prefix), "--json", "--no-log")
        self.assertEqual(inspected.returncode, 0, inspected.stderr)
        truncated = json.loads(inspected.stdout)
        self.assertEqual(truncated["status"], "incomplete")
        read = next(r for r in truncated["historical_coverage"] if r["step"] == r["kind"] == "read")
        self.assertEqual(read["historical_intervals"], [[0, capacity - 512]])
        self.assertEqual(read["unverified_historical_intervals"], [[capacity - 512, capacity]])
        self.assertFalse(truncated["operation_authorization"] or truncated["accepted_runtime_coverage"])
        # Corrupt references in an otherwise self-consistent chain are not
        # corroborated settled observations. The hash alone isn't a proof.
        for row in rows:
            if row["kind"] == "coverage.accepted":
                row["payload"]["source_observation_ids"] = ["C-nonexistent"]
                break
        digest = "0" * 64
        altered = self.root / "invalid-reference.job.jsonl"
        with altered.open("wb") as stream:
            for row in rows:
                row["previous_sha256"] = digest
                body = {k: v for k, v in row.items() if k != "sha256"}
                raw = json.dumps(body, sort_keys=True, ensure_ascii=True, separators=(",", ":"), allow_nan=False).encode("ascii")
                digest = hashlib.sha256(raw).hexdigest()
                row["sha256"] = digest
                stream.write(json.dumps(row, sort_keys=True, ensure_ascii=True, separators=(",", ":"), allow_nan=False).encode("ascii") + b"\n")
        altered.chmod(0o600)
        report = self.invoke("job", "inspect", str(altered), "--json", "--no-log")
        self.assertEqual(report.returncode, 2, report.stdout)
        self.assertIn("observation", report.stderr.lower())

    def test_detail_budget_retains_exact_counts_without_claiming_missing_ranges_are_empty(self):
        from disktest_core import job_history
        coverage = job_history.HistoricalCoverage({
            "target": {"size": 512 * 6000, "logical": 512, "epoch": "synthetic-epoch"},
            "plan": [{"key": "read"}],
        })
        group = ("read", "read", "synthetic-epoch")
        # Purposefully fragmented but bounded, using valid half-open ranges.
        coverage.proofs = {str(i): (group, i * 1024, i * 1024 + 512, []) for i in range(3000)}
        row, = coverage.summarize()
        self.assertFalse(row["complete_interval_detail"])
        self.assertIsNone(row["historical_intervals"])
        self.assertEqual(row["historical_intervals_count"], 3000)
        self.assertEqual(row["historical_accepted_bytes"], 3000 * 512)
        self.assertEqual(row["last_recorded_current_bytes"], 3000 * 512)
        self.assertEqual(row["unverified_historical_bytes"], 3000 * 512)
