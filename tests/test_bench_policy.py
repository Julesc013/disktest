"""T10-51 to T10-53. Current guards, evidence and saved settings."""

import subprocess
import unittest
from unittest.mock import patch

import test_rc10_restore_limits as fixture
from disktest_core import saved_settings
from test_evidence_07 import session


class BenchTests(unittest.TestCase):
    def job(self, name, guard):
        with patch.object(subprocess, "Popen", side_effect=AssertionError("Simulation only")):
            out, sim, _, flow = session(name, max_temperature=guard, cooldown_seconds=0)
        self.assertFalse(out.internal_errors)
        self.assertTrue(sim.simulated)
        return out, flow

    def test_high_bench_reading_warns_without_restricting_work(self):
        for name, peak in (("hot-hdd", 65), ("hot-ssd", 85), ("nvme-temperature", 88)):
            with self.subTest(name=name):
                out, flow = self.job(name, 0)
                self.assertEqual(out.peak_temperature, peak)
                self.assertEqual(out.disposition, "pass")
                self.assertFalse(out.thermal_fault)
                self.assertTrue(any("temperature" in w.lower() for w in out.warnings))
                self.assertIn("post", flow.evidence._stages)
                self.assertTrue(flow.evidence._stages["post"]["details"]["health_source_id"])

    def test_ordinary_reading_is_quiet(self):
        out, _ = self.job("sata-hdd", 0)
        self.assertEqual(out.disposition, "pass")
        self.assertFalse(any("temperature" in w.lower() for w in out.warnings))

    def test_selected_guard_still_blocks_hot_work_and_preserves_post(self):
        for name in ("hot-hdd", "hot-ssd", "nvme-temperature"):
            with self.subTest(name=name):
                out, flow = self.job(name, None)
                self.assertFalse(out.disposition.startswith(("pass", "fail")))
                self.assertEqual(out.persisted_bytes, 0)
                self.assertIn("post", flow.evidence._stages)
                self.assertTrue(flow.evidence._stages["post"]["details"]["health_source_id"])


class CurrentSettingsTests(unittest.TestCase):
    setUp = fixture.RestoreLimitTests.setUp
    record = fixture.RestoreLimitTests.record
    cli = fixture.RestoreLimitTests.cli

    def test_restore_cannot_override_current_guard_or_supervision(self):
        for guard, prior in (("off", 61), ("auto", 0), ("60", 0)):
            with self.subTest(guard=guard):
                current = self.cli(max_temperature=guard, cooldown_seconds=0, retries=0,
                                   stall_seconds=120, watch_seconds=5, timeout=1200,
                                   selftest_timeout=900, poll_seconds=28, fault_regions=0, recovery="ask")
                old = self.record(max_temperature=prior)
                restored = saved_settings.restore_recovery_settings(current, self.device, old)
                self.assertFalse(restored.approved_plan_digest or restored.allow_destructive)
                for name, origin in current._selection_origins.items():
                    with self.subTest(field=name):
                        self.assertEqual(getattr(restored, name), getattr(current, name))
                        self.assertEqual(restored._selection_origins[name], origin)
