"""End-to-end round trips through the ordinary protected history reader."""
import json
import unittest
from disktest import models, runtime_errors, saved_settings
from support.state import StateFixture


class SurfaceHistory(unittest.TestCase):
    setUp = StateFixture.setUp
    invoke = StateFixture.invoke

    def record(self, *options, code):
        result = self.invoke("--simulate", "hpe-hdd", "--yes", "--job-checked", "--allow-destructive",
                             "--no-log", "--color", "never", *options)
        self.assertEqual(result.returncode, code, result.stderr + result.stdout[-1000:])
        job, = (self.root / "state" / "disktest" / "jobs").glob("*.job.jsonl")
        inspected = self.invoke("job", "inspect", str(job), "--json", "--no-log")
        self.assertEqual(inspected.returncode, 0, inspected.stderr)
        report = json.loads(inspected.stdout)
        self.assertFalse(report["operation_authorization"] or report["accepted_runtime_coverage"])
        self.assertEqual(report["decision"]["result"]["exit_code"], code)
        return report, result.stdout

    def test_shortening_is_not_a_missing_proof_warning(self):
        record, output = self.record("--surface-action", "skip", code=5)
        self.assertNotIn("Completion cannot PASS without it", output)
        self.assertIn("PASS · FAST", output)
        self.assertEqual(record["historical_surface"]["read"]["reason"], "operator skip")
        self.assertEqual(record["decision"]["result"]["disposition"], "pass-fast")

    def test_two_cycle_totals_preserved_in_closed_job(self):
        record, output = self.record("--surface-cycles", "2", code=0)
        self.assertEqual(record["historical_surface"]["read"]["completed"], 2)
        self.assertEqual(record["historical_surface"]["read"]["event"], "surface.ended")
        self.assertIn("2 of 2 cycles", output)
        self.assertEqual(record["decision"]["result"]["disposition"], "pass")

    def test_recovery_keeps_typed_workload_separate_from_authority(self):
        config = models.Config(surface_action="read", surface_area="distributed", surface_cycles=3,
                               surface_seconds=3600, surface_minimum="full", allow_destructive=True)
        row = saved_settings.recovery_settings(config)
        read = saved_settings._validated_recovery_settings
        self.assertNotIn("allow_destructive", row["surface"])
        self.assertEqual(read(row)[0]["surface_seconds"], 3600)
        with self.assertRaises(runtime_errors.CheckError):
            read(row, "0.9.0-rc.10")
        row["surface"]["surface_seconds"] = True
        with self.assertRaises(runtime_errors.CheckError):
            read(row)
