"""Fresh source-process witness for optional owner imports and retained evidence.

All drive operations below use built-in synthetic backends, never host devices.
"""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
# Observe actual imports after the unchanged launcher and common bootstrap have
# completed, without replacing any application function or accepting a target.
IMPORT_WITNESS = """
import json, runpy, sys
sys.argv = sys.argv[1:]
try:
    runpy.run_path(sys.argv[0], run_name="__main__")
except SystemExit as exc:
    print("IMPORT-WITNESS:" + json.dumps(sorted(sys.modules)), file=sys.stderr)
    raise
"""


class DeferredRouteTests(unittest.TestCase):
    def run_route(self, arguments, cwd):
        env = dict(os.environ, TERM="dumb", NO_COLOR="1", COLUMNS="80",
                   LINES="50", LC_ALL="C", TZ="UTC")
        result = subprocess.run([sys.executable, "-I", "-S", "-B", "-c",
                                 IMPORT_WITNESS, str(ROOT / "disktest.py")] + list(arguments),
                                cwd=str(cwd), env=env, text=True, capture_output=True,
                                timeout=60)
        diagnostic = [line for line in result.stderr.splitlines()
                      if line.startswith("IMPORT-WITNESS:")]
        self.assertEqual(len(diagnostic), 1, result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        return result, set(json.loads(diagnostic[0].split(":", 1)[1]))

    def synthetic(self, scenario, extra):
        return ["--simulate", scenario, "--yes", "--job-checked",
                "--allow-destructive", "--accept-optional-smart-gap", "--output",
                "debug", "--color", "never", "--progress", "plain"] + list(extra)

    def test_config_and_plan_do_not_load_unused_execution_owners(self):
        with tempfile.TemporaryDirectory() as cwd:
            result, imports = self.run_route(["config", "show", "--json", "--no-log"], cwd)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout)["target_accessed"], False)
            for name in ("host", "saved_settings", "scsi_capacity", "execution_flow", "startup_inventory"):
                self.assertNotIn("disktest_core." + name, imports)
            result, imports = self.run_route(self.synthetic("sata-hdd",
                ["--no-log", "--plan-only"]), cwd)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("PLAN ONLY: no test", result.stdout)
            for name in ("host", "saved_settings", "scsi_capacity", "execution_flow", "startup_inventory"):
                self.assertNotIn("disktest_core." + name, imports)

    def test_synthetic_required_capacity_evidence_without_recovery_owner(self):
        with tempfile.TemporaryDirectory() as cwd:
            result, imports = self.run_route(self.synthetic("emc-520", ["--no-log"]), cwd)
            self.assertEqual(result.returncode, 4, result.stderr)
            self.assertIn("disktest_core.scsi_capacity", imports)
            self.assertNotIn("disktest_core.saved_settings", imports)
            self.assertNotIn("disktest_core.host", imports)
            self.assertNotIn("disktest_core.startup_inventory", imports)
            events = [json.loads(line) for line in result.stdout.splitlines()]
            self.assertEqual([e["sequence"] for e in events],
                             list(range(1, len(events) + 1)))
            requested = [e["payload"] for e in events if e["kind"] == "inventory.request"]
            self.assertEqual(len(requested), 1)
            self.assertEqual(requested[0]["effective"], "none")
            self.assertFalse(requested[0]["authorization"])
            capacity = [e for e in events if e["kind"] == "capacity.readcap16"]
            self.assertTrue(capacity, "SCSI capacity observations must not be skipped")
            self.assertIn("Off; no saved recovery", result.stdout)

    def test_explicit_advisory_route_keeps_independent_provider_owner(self):
        with tempfile.TemporaryDirectory() as cwd:
            result, imports = self.run_route(self.synthetic("sata-hdd",
                ["--no-log", "--plan-only", "--inventory", "stock"]), cwd)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("disktest_core.startup_inventory", imports)
            events = [json.loads(line) for line in result.stdout.splitlines()]
            requests = [e["payload"] for e in events if e["kind"] == "inventory.request"]
            terminals = [e["payload"] for e in events if e["kind"] == "inventory.terminal"]
            self.assertEqual(len(requests), 1)
            self.assertEqual(requests[0]["effective"], "stock")
            self.assertFalse(requests[0]["authorization"])
            self.assertEqual(len(terminals), 1)
            self.assertEqual(terminals[0]["provider"], "synthetic")
            self.assertFalse(terminals[0]["authorization"])
            self.assertFalse(terminals[0]["actual_native_commands"])

    def test_active_log_still_creates_and_synchronizes_recovery_sidecar(self):
        with tempfile.TemporaryDirectory() as cwd:
            path = Path(cwd) / "activity.log.txt"
            result, imports = self.run_route(self.synthetic("sata-hdd",
                ["--log-level", "debug", "--log", str(path)]), cwd)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("disktest_core.saved_settings", imports)
            sidecars = list(Path(cwd).glob("*.recovery.json"))
            self.assertEqual(len(sidecars), 1, result.stdout[-2000:])
            record = json.loads(sidecars[0].read_text(encoding="utf-8"))["record"]
            self.assertEqual(record["status"], "finished")
            self.assertGreater(record["log"]["bytes_synced"], 0)
            self.assertTrue(path.stat().st_size > 0)
            self.assertIn("settings only; fresh procedure approval required", result.stdout)
            events = [json.loads(line) for line in result.stdout.splitlines()]
            self.assertEqual([e["sequence"] for e in events],
                             list(range(1, len(events) + 1)))


if __name__ == "__main__":
    unittest.main()
