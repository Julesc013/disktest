"""Historical coverage is evidence only; no prior authority or credit returns."""
import hashlib
import json
from pathlib import Path

from test_rc10_state import RC10StateTests


class HistoryInspectionTests(RC10StateTests):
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
