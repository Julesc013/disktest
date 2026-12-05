"""Bounded boundary recovery, approval binding and final-disposition regressions.

All devices are synthetic; the workflow model never opens a storage device.
"""
import argparse
import copy
import dataclasses
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import time
from disktest_core import cli_schema
from disktest_core import command_builders
from disktest_core import engine
from disktest_core import execution_flow
from disktest_core import models
from disktest_core import operation_catalog
from disktest_core import operator_review
from disktest_core import plan_model
from disktest_core import runtime_errors
from disktest_core import settings as settings_module

from test_workflow import disk, execution


class CoolingBoundaryTests(unittest.TestCase):
    def make(self, **settings):
        device = disk(health={"passed": True, "temperature": 60, "attributes": {"5": 0, "197": 0, "198": 0, "199": 0}})
        settings.setdefault("max_temperature", None)  # Explicit opt-in since 0.8.1.
        return execution(device=device, **settings)

    @staticmethod
    def temperature(device, value, **extra):
        changed = copy.deepcopy(device)
        changed.health["temperature"] = value
        changed.health.update(extra)
        return changed

    def test_normal_temperature_does_not_wait_or_issue_an_extra_query(self):
        exe, runner, probe = self.make()
        current = self.temperature(exe.device, 30)
        with mock.patch.object(probe, "revalidate") as revalidate:
            self.assertIs(exe.temperature_ready(current), current)
        revalidate.assert_not_called()
        self.assertFalse(exe.outcome.findings)

    def test_high_temperature_resolves_only_with_margin_and_fresh_health(self):
        exe, runner, probe = self.make()
        borderline = self.temperature(exe.device, 52)
        ready = self.temperature(exe.device, 51)
        snapshots = iter((borderline, ready))
        with mock.patch.object(probe, "revalidate", side_effect=lambda _: probe.capture_device(next(snapshots))) as observe:
            result = exe.temperature_ready(exe.device)
        self.assertIs(result, ready)
        self.assertEqual(observe.call_count, 2)
        self.assertEqual(exe.outcome.findings[0]["state"], "resolved")
        self.assertFalse(exe.outcome.thermal_fault)
        self.assertFalse(exe._cooling)
        self.assertEqual(exe.outcome.peak_temperature, 60)
        self.assertEqual(runner.history, [command_builders.smart_command(exe.device)] * 2)

    def test_recovery_stop_disables_automatic_cooling(self):
        exe, runner, probe = self.make(recovery="stop")
        with self.assertRaises(runtime_errors.CheckError):
            exe.temperature_ready(exe.device)
        self.assertTrue(exe.outcome.thermal_fault)
        self.assertEqual(probe.checks, 0)

    def test_zero_cooling_budget_disables_waiting(self):
        exe, runner, probe = self.make(cooldown_seconds=0)
        with self.assertRaises(runtime_errors.CheckError):
            exe.temperature_ready(exe.device)
        self.assertEqual(probe.checks, 0)

    def test_active_native_worker_cannot_trigger_an_idle_cooling_retry(self):
        exe, runner, probe = self.make()
        runner.active = object()
        with self.assertRaises(runtime_errors.CheckError):
            exe.temperature_ready(exe.device)
        self.assertEqual(probe.checks, 0)

    def test_critical_firmware_flag_cannot_be_cleared_by_an_aggregate_sensor(self):
        exe, runner, probe = self.make()
        current = self.temperature(exe.device, 30, critical_warning=2)
        with self.assertRaises(runtime_errors.ReviewRequired):
            exe.temperature_ready(current)
        self.assertTrue(exe.outcome.thermal_fault)
        self.assertEqual(probe.checks, 0)

    def test_missing_temperature_does_not_start_a_blind_wait(self):
        exe, runner, probe = self.make()
        current = self.temperature(exe.device, None)
        with self.assertRaises(runtime_errors.CheckError):
            exe.temperature_ready(current)
        self.assertEqual(probe.checks, 0)

    def test_loss_of_temperature_during_cooling_retains_unresolved_finding(self):
        exe, runner, probe = self.make()
        with mock.patch.object(probe, "revalidate", return_value=self.temperature(exe.device, None)):
            with self.assertRaises(runtime_errors.ReviewRequired):
                exe.temperature_ready(exe.device)
        self.assertFalse(exe._cooling)
        self.assertEqual(exe.outcome.findings[0]["state"], "investigating")

    def test_identity_change_ends_cooling_without_another_command(self):
        exe, runner, probe = self.make()
        with mock.patch.object(probe, "revalidate", side_effect=runtime_errors.CheckError("Identity changed")):
            with self.assertRaises(runtime_errors.CheckError):
                exe.temperature_ready(exe.device)
        self.assertFalse(exe._cooling)
        self.assertEqual(runner.history, [])

    def test_new_media_failure_is_not_erased_by_falling_temperature(self):
        exe, runner, probe = self.make()
        failed = self.temperature(exe.device, 30)
        failed.health["attributes"]["197"] = 1
        with mock.patch.object(probe, "revalidate", return_value=failed):
            with self.assertRaises(runtime_errors.CheckError):
                exe.temperature_ready(exe.device)
        self.assertTrue(exe.outcome.media_failed)
        self.assertNotEqual(exe.outcome.findings[0]["state"], "resolved")

    def test_cooling_has_a_finite_poll_bound_even_with_a_nonadvancing_fixture_clock(self):
        exe, runner, probe = self.make(cooldown_seconds=2, poll_seconds=0.01)
        with mock.patch.object(time, "monotonic", return_value=100):
            with self.assertRaises(runtime_errors.ReviewRequired):
                exe.temperature_ready(exe.device)
        self.assertEqual(probe.checks, 2)
        self.assertTrue(exe.outcome.thermal_fault)

    def test_wait_budget_is_cumulative_across_stages(self):
        exe, runner, probe = self.make(cooldown_seconds=15)
        clock = [100.0]
        def cooled(_):
            clock[0] += 12
            return probe.capture_device(self.temperature(exe.device, 30))
        with mock.patch.object(time, "monotonic", side_effect=lambda: clock[0]):
            with mock.patch.object(probe, "revalidate", side_effect=cooled):
                exe.temperature_ready(exe.device)
            self.assertEqual(exe._cooldown_used, 12)
            with mock.patch.object(probe, "revalidate", return_value=exe.device):
                with self.assertRaises(runtime_errors.ReviewRequired):
                    exe.temperature_ready(exe.device)
        self.assertFalse(exe._cooling)

    def test_new_lower_reported_trip_tightens_cooling_requirement(self):
        exe, runner, probe = self.make(cooldown_seconds=30)
        middle = self.temperature(exe.device, 45, temperature_trip=46)
        ready = self.temperature(exe.device, 42, temperature_trip=46)
        snapshots = iter((middle, ready))
        with mock.patch.object(probe, "revalidate", side_effect=lambda _: probe.capture_device(next(snapshots))) as revalidate:
            self.assertIs(exe.temperature_ready(exe.device), ready)
        self.assertEqual(revalidate.call_count, 2)

    def test_lower_trip_remains_binding_when_a_later_report_omits_it(self):
        exe, runner, probe = self.make(recovery="stop")
        low = self.temperature(exe.device, 30, temperature_trip=40)
        self.assertIs(exe.temperature_ready(low), low)
        self.assertEqual(exe._temperature_ceiling, 40)
        omitted = self.temperature(exe.device, 45)
        with self.assertRaises(runtime_errors.CheckError):
            exe.temperature_ready(omitted)

    def test_ask_recovery_cannot_read_from_unattended_input(self):
        exe, runner, probe = self.make(recovery="ask")
        runner.interactive = False
        with mock.patch.object(exe.ui, "question") as question:
            with self.assertRaises(runtime_errors.ReviewRequired):
                exe.temperature_ready(exe.device)
        question.assert_not_called()

    def test_hot_live_sensor_prevents_a_cool_smart_reading_from_resuming(self):
        exe, runner, probe = self.make(cooldown_seconds=30)
        exe._live_temperatures = [60]
        with mock.patch.object(probe, "revalidate", return_value=self.temperature(exe.device, 30)):
            with self.assertRaises(runtime_errors.ReviewRequired):
                exe.temperature_ready(exe.device)
        self.assertEqual(probe.checks, 0)  # mock, no native commands
        self.assertTrue(exe.outcome.thermal_fault)
        self.assertEqual(exe.outcome.findings[0]["state"], "investigating")


class CompletionPresentationAndSettingsTests(unittest.TestCase):
    def test_plan_coverage_preserves_exact_non_gib_tail_in_human_display(self):
        exe, runner, probe = execution(profile="hdd")
        operator_review.print_plan(exe.device, exe.config, exe.policy, exe.plan, exe.ui)
        output = " ".join(exe.ui.stream.getvalue().split())
        self.assertIn("Coverage: Full zero write: 64 MiB (67,112,960 bytes)", output)
        self.assertNotIn("Coverage: exactly", output)

    def test_every_registered_operation_has_a_code_owned_executor(self):
        for operation in operation_catalog.OPERATIONS:
            with self.subTest(operation=operation.key):
                self.assertTrue(callable(getattr(execution_flow.Execution, operation.handler, None)))
                self.assertIsInstance(operation.arguments, tuple)

    def test_mutable_step_handler_cannot_select_arbitrary_code(self):
        exe, runner, probe = execution()
        step = models.Step("short", "Fixture", handler="detach")
        with mock.patch.object(exe, "run_selftest") as run_test, mock.patch.object(exe, "detach") as detach:
            exe.run_operation(step)
        run_test.assert_called_once_with("short")
        detach.assert_not_called()

    def test_unknown_operation_cannot_dispatch(self):
        exe, runner, probe = execution()
        with self.assertRaises(runtime_errors.CheckError):
            exe.run_operation(models.Step("__dict__", "Fixture", handler="zero"))
        self.assertEqual(runner.history, [])

    def test_new_timing_options_parse_and_validate(self):
        parser = cli_schema.argument_parser()
        args = parser.parse_args(["--watch-seconds", "5", "--stall-seconds", "90", "--cooldown-seconds", "60"])
        self.assertEqual((args.watch_seconds, args.stall_seconds, args.cooldown_seconds), (5, 90, 60))
        settings_module.validate_config(models.Config(watch_seconds=5, stall_seconds=90, cooldown_seconds=60))

    def test_timing_rejects_booleans_nonfinite_and_invalid_observation_interval(self):
        for name, value in (("watch_seconds", 0), ("watch_seconds", 61), ("watch_seconds", True),
                            ("stall_seconds", -1), ("cooldown_seconds", float("inf")), ("heartbeat", True)):
            with self.subTest(name=name, value=value):
                with self.assertRaises((runtime_errors.CheckError, argparse.ArgumentTypeError)):
                    settings_module.validate_config(dataclasses.replace(models.Config(), **{name: value}))

    def test_timing_changes_invalidate_an_approved_plan(self):
        device = disk()
        for name, value in (("watch_seconds", 30), ("stall_seconds", 90), ("cooldown_seconds", 0)):
            config = models.Config()
            plan_model.approve_plan(device, config)
            setattr(config, name, value)
            with self.subTest(name=name), self.assertRaises(runtime_errors.CheckError):
                plan_model.validate_approved_plan(device, config)

    def test_preferences_allow_timing_without_granting_authority(self):
        values = {"watch_seconds": 10, "stall_seconds": 120, "cooldown_seconds": 0}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "preferences.json"
            path.write_text(json.dumps({"schema_version": 1, "preferences": values}))
            parsed, digest, _ = settings_module.read_preferences_file(str(path))
        self.assertEqual(parsed, values)
        self.assertEqual(len(digest), 64)
        config = models.Config(**parsed)
        self.assertFalse(config.allow_destructive)
        self.assertEqual(config.job_check, "unknown")

    def test_disposition_leads_detail_and_compact_footer_ends_it(self):
        exe, runner, probe = execution()
        exe.outcome.verdict = "HOLD INCOMPLETE"
        exe.outcome.required_missing = ["read"]
        exe.summary()
        output = exe.ui.stream.getvalue()
        result = output.index("\nResult\n")
        detail = output.index("Stage results")
        footer = output.rindex("Result:")
        self.assertLess(result, detail)
        self.assertLess(output.index("Evidence"), footer)
        self.assertIn("Not qualified for release", output[result:detail])
        self.assertIn("Why:", output[result:detail])
        self.assertIn("Next:", output[result:detail])
        self.assertIn("Not qualified for release", output[footer:])
        self.assertIn("Next:", output[footer:])
        self.assertNotIn("Why:", output[footer:])

    def test_recorded_command_time_does_not_sum_argv_history_as_results(self):
        exe, runner, probe = execution()
        runner.history = [["dd", "--version"]]
        runner.command_seconds, runner.paused_seconds = 12.5, 3.0
        exe.outcome.verdict = "HOLD INCOMPLETE"
        exe.summary()
        self.assertEqual(exe.outcome.command_seconds, 12.5)
        self.assertEqual(exe.outcome.paused_seconds, 3)


if __name__ == "__main__":
    unittest.main()
