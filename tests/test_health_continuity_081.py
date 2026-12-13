"""Established NVMe health evidence cannot disappear into a clean PASS.

End-to-end tests use the existing in-memory backend; no native storage command
is executed. Missing health fields are an evidence hold, not a media failure.
"""
import copy
import io
import unittest

from disktest_core import disk_health
from disktest_core import execution_flow
from disktest_core import models
from disktest_core import capabilities
from disktest_core import plan_model
from disktest_core import simulation
from disktest_core import terminal_ui



FIELDS = ("critical_warning", "available_spare", "available_spare_threshold")


class HealthFieldContinuityTests(unittest.TestCase):
    @staticmethod
    def healthy():
        return {"passed": True, "critical_warning": 0,
                "available_spare": 100, "available_spare_threshold": 10}

    def test_established_field_loss_is_review_even_when_overall_health_passes(self):
        for key in FIELDS:
            before, after = self.healthy(), self.healthy()
            after.pop(key)
            with self.subTest(key=key):
                failures, warnings = disk_health.compare_health(before, after)
                self.assertFalse(failures)
                self.assertTrue(any("comparable before/after" in line and key in line for line in warnings))

    def test_new_field_without_baseline_remains_uncomparable(self):
        for key in FIELDS:
            before, after = self.healthy(), self.healthy()
            before.pop(key)
            with self.subTest(key=key):
                failures, warnings = disk_health.compare_health(before, after)
                self.assertFalse(failures)
                self.assertTrue(any("comparable before/after" in line and key in line for line in warnings))

    def test_malformed_values_do_not_coerce_into_zero(self):
        for key in FIELDS:
            for value in (None, False, "0", 0.0, -1):
                before, after = self.healthy(), self.healthy()
                after[key] = value
                with self.subTest(key=key, value=value):
                    _failures, warnings = disk_health.compare_health(before, after)
                    self.assertTrue(any("comparable before/after" in line and key in line for line in warnings))

    def test_unreported_both_times_is_not_a_new_missing_field_requirement(self):
        for key in FIELDS:
            before, after = self.healthy(), self.healthy()
            before.pop(key)
            after.pop(key)
            with self.subTest(key=key):
                failures, warnings = disk_health.compare_health(before, after)
                self.assertFalse(failures)
                self.assertFalse(any("comparable before/after" in line and key in line for line in warnings))

    def test_unchanged_known_fields_stay_clean_and_inputs_are_not_mutated(self):
        before, after = self.healthy(), self.healthy()
        snapshots = copy.deepcopy((before, after))
        self.assertEqual(disk_health.compare_health(before, after), ([], []))
        self.assertEqual((before, after), snapshots)


class FinalHealthContinuityTests(unittest.TestCase):
    @staticmethod
    def run_session(missing=()):
        class PartialFinalTelemetry(simulation.SimRunner):
            def telemetry(self, advance=True):
                obj = super().telemetry(advance)
                if self.full_read:
                    for key in missing:
                        obj["nvme_smart_health_information_log"].pop(key, None)
                    # Do not leave a synthetic native alias that pretends to
                    # supply the deliberately missing structured observation.
                    removed_labels = []
                    if "critical_warning" in missing:
                        removed_labels.append("Critical Warning:")
                    if "available_spare" in missing:
                        removed_labels.append("Available Spare:")
                    obj["smartctl"]["output"] = [line for line in obj["smartctl"]["output"]
                                                if not any(line.startswith(label) for label in removed_labels)]
                return obj

        ui = terminal_ui.UI("never", io.StringIO())
        runner = PartialFinalTelemetry("nvme-ssd", ui)
        probe = simulation.SimProbe(runner, ui)
        device = probe.discover(runner.device.path)
        config = models.Config(simulate="nvme-ssd", allow_destructive=True, job_check="yes",
                           audited=True, max_temperature=0)
        capabilities.snapshot_tool_availability(config, device, runner)
        policy = plan_model.derive_policy(device, config)
        plan_model.approve_plan(device, config, policy)
        engine = execution_flow.Execution(device, config, runner, probe, ui)
        return engine.execute(), runner, engine, ui.stream.getvalue()

    def test_complete_workflow_cannot_pass_after_losing_any_established_field(self):
        for key in FIELDS:
            with self.subTest(key=key):
                outcome, runner, engine, output = self.run_session((key,))
                self.assertTrue(runner.full_read, "fault must occur after a real simulated full-range workload")
                self.assertEqual(outcome.read_bytes, engine.device.size)
                self.assertTrue(outcome.verdict.startswith("DISKTEST ERROR"), outcome.verdict + "\n" + output)
                self.assertFalse(outcome.media_failed)
                self.assertTrue(any(key in line and "comparable before/after" in line
                                    for line in outcome.warnings))

    def test_combined_field_loss_does_not_become_zero_or_a_media_failure(self):
        outcome, runner, engine, output = self.run_session(FIELDS)
        self.assertTrue(runner.full_read)
        self.assertTrue(outcome.verdict.startswith("DISKTEST ERROR"), outcome.verdict)
        self.assertFalse(outcome.media_failed)
        for key in FIELDS:
            self.assertTrue(any(key in line and "comparable before/after" in line for line in outcome.warnings))

    def test_control_workflow_with_complete_unchanged_health_still_passes(self):
        outcome, runner, engine, output = self.run_session()
        self.assertTrue(outcome.verdict.startswith("PASS"), output)
        self.assertEqual(outcome.read_bytes, engine.device.size)
        self.assertFalse(outcome.required_missing)


if __name__ == "__main__":
    unittest.main()
