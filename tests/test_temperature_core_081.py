"""Optional temperature controls and exact firmware evidence; no device access.

The thermal runner fabricates SMART responses and every native command. Actual
discovery tests use the closed LinuxFixture, which maps all /dev/sys/proc reads.
"""
import copy
import io
import json
import unittest
from unittest import mock

from disktest_core import health_observation
from disktest_core import constants
from disktest_core import disk_health
from disktest_core import execution_flow
from disktest_core import linux_discovery
from disktest_core import models
from disktest_core import plan_model
from disktest_core import runtime_errors
from disktest_core import simulation
from disktest_core import terminal_ui

from test_probe import LinuxFixture
from test_workflow import disk, execution


class ThermalRunner(simulation.SimRunner):
    def __init__(self, warning=2, clear_after_read=False, missing_final=False):
        self.warning = warning
        self.clear_after_read = clear_after_read
        self.missing_final = missing_final
        super().__init__("nvme-ssd", terminal_ui.UI("never", io.StringIO()))

    def telemetry(self, advance=True):
        obj = super().telemetry(advance)
        warning = 0 if self.clear_after_read and self.full_read else self.warning
        obj["temperature"]["current"] = 95 if warning else 35
        obj["nvme_smart_health_information_log"]["critical_warning"] = warning
        obj["smart_status"]["passed"] = warning == 0
        if self.missing_final and self.full_read:
            obj["nvme_smart_health_information_log"].pop("critical_warning")
            obj["smart_status"]["passed"] = True
        return obj

    def command_finished(self, result, provenance):
        argv = result.argv
        if argv[0] == "smartctl" and "--json=o" in argv:
            obj = json.loads(result.stdout)
            result.returncode = 0 if obj.get("smart_status", {}).get("passed") is True else 8
            obj["smartctl"]["exit_status"] = result.returncode
            result.stdout = json.dumps(obj)
        return super().command_finished(result, provenance)


def thermal_session(warning=2, clear=False, missing_final=False, guard=0, tests="both"):
    runner = ThermalRunner(warning, clear, missing_final)
    probe = simulation.SimProbe(runner)
    device = probe.discover(runner.device.path, verbose=False)
    config = models.Config(simulate="nvme-ssd", profile="read", self_test=tests,
                       max_temperature=guard, job_check="yes", yes=True,
                       scratch_bytes=32 * constants.MIB, sample_bytes=constants.MIB)
    ex = execution_flow.Execution(device, config, runner, probe)
    return ex, runner, probe


class OptionalSensorEvidenceTests(unittest.TestCase):
    def test_bad_optional_sensor_is_reported_without_poisoning_health(self):
        for value in (None, "35", True, {}, [], {"current": None},
                      {"current": "35"}, {"current": True}, {"current": float("nan")},
                      {"current": 999}, {"current": -100}):
            with self.subTest(value=value):
                health = health_observation.decode_health({"smart_status": {"passed": True}, "temperature": value})
                self.assertEqual(health["invalid"], [])
                self.assertNotIn("temperature", health)
                self.assertTrue(health["temperature_note"])

    def test_optional_sensor_does_not_hide_a_malformed_media_counter(self):
        obj = {"smart_status": {"passed": True}, "temperature": {"current": "bad"},
               "nvme_smart_health_information_log": {"media_errors": "bad"}}
        self.assertTrue(health_observation.decode_health(obj)["invalid"])

    def test_discovery_does_not_reject_otherwise_usable_disk_for_optional_sensor(self):
        with LinuxFixture() as fixture:
            fixture.smart["temperature"] = {"current": "bad"}
            device = fixture.probe.discover("sdz")
            self.assertEqual(device.health["invalid"], [])
            self.assertIn("zero", {step.key for step in plan_model.build_plan(device, models.Config(max_temperature=0))})

    def test_explicit_guard_still_rejects_unusable_sensor(self):
        device = disk(health={"passed": True, "temperature": 30})
        health = health_observation.decode_health({"smart_status": {"passed": True}, "temperature": {"current": "bad"}})
        with self.assertRaises(runtime_errors.CheckError):
            disk_health.temperature_guard(device, models.Config(max_temperature=60), health)
        disk_health.temperature_guard(device, models.Config(max_temperature=0), health)

    def test_default_style_off_does_not_wait_at_hot_boundary(self):
        ex, runner, probe = execution(device=disk(health={"passed": True, "temperature": 95}), max_temperature=0)
        with mock.patch.object(probe, "revalidate") as revalidate:
            self.assertIs(ex.temperature_ready(ex.device), ex.device)
        revalidate.assert_not_called()
        self.assertEqual(ex._cooldown_used, 0)
        self.assertEqual(ex.outcome.peak_temperature, 95)
        self.assertFalse(ex.outcome.thermal_fault)


class FirmwareThermalEvidenceTests(unittest.TestCase):
    def test_only_exact_integer_temperature_bit_qualifies(self):
        for value in (True, False, None, 2.0, "2", -2, 0, 1, 3, 6, 10, 18, 34):
            self.assertFalse(disk_health.thermal_only_health({"critical_warning": value}))
        self.assertTrue(disk_health.thermal_only_health({"critical_warning": 2}))

    def test_off_does_not_stop_new_or_existing_thermal_only_flag(self):
        for baseline_flag in (0, 2):
            ex, _, _ = thermal_session(warning=baseline_flag)
            health = copy.deepcopy(ex.baseline)
            health.update(critical_warning=2, passed=False, temperature=95)
            ex.check_health_delta(health)
            self.assertFalse(ex.outcome.thermal_fault)
            self.assertFalse(ex.outcome.media_failed)
            self.assertFalse(ex.open_findings())
            self.assertTrue(ex.outcome.temperature_events[-1]["active"])
            self.assertIn(disk_health.THERMAL_WARNING_NOTICE, ex.outcome.warnings)

    def test_explicit_guard_stops_temperature_flag_even_when_sensor_is_cool(self):
        ex, _, _ = thermal_session(guard=70)
        health = copy.deepcopy(ex.baseline)
        health["temperature"] = 30
        with self.assertRaises(runtime_errors.ReviewRequired):
            ex.check_health_delta(health)
        self.assertTrue(ex._temperature_stopped)
        self.assertFalse(ex.outcome.media_failed)

    def test_independent_nvme_failures_still_stop_when_guard_is_off(self):
        for flag in (1, 3, 4, 6, 10, 18, 34):
            ex, _, _ = thermal_session(warning=0)
            health = copy.deepcopy(ex.baseline)
            health.update(critical_warning=flag, passed=False)
            with self.assertRaises(runtime_errors.CheckError):
                ex.check_health_delta(health)
            self.assertTrue(ex.outcome.media_failed)

    def test_temperature_bit_does_not_mask_new_media_errors(self):
        ex, _, _ = thermal_session()
        health = copy.deepcopy(ex.baseline)
        health["media_errors"] += 1
        with self.assertRaises(runtime_errors.CheckError):
            ex.check_health_delta(health)
        self.assertTrue(ex.outcome.media_failed)

    def test_checked_smart_accepts_only_temperature_explained_health_bit_when_off(self):
        ex, runner, probe = thermal_session()
        obj = ex.checked_smart()
        self.assertEqual(obj["smartctl"]["exit_status"], 8)
        self.assertFalse(ex.outcome.media_failed)
        for issue in ("current attribute threshold failure", "device open/identity failed", "a command failed"):
            with mock.patch.object(probe, "smart", return_value=(obj, ["current health failure", issue])):
                with self.assertRaises(runtime_errors.CheckError):
                    ex.checked_smart()

    def test_optional_temperature_observation_cannot_clear_other_reviews(self):
        ex, _, _ = thermal_session(warning=0)
        health = copy.deepcopy(ex.baseline)
        health.update(critical_warning=2, passed=False, num_err_log_entries=1)
        with self.assertRaises(runtime_errors.ReviewRequired):
            ex.check_health_delta(health)
        self.assertTrue(any("error-log" in notice for notice in ex.outcome.warnings))

    def test_only_fresh_explicit_final_clear_status_closes_thermal_finding(self):
        ex, runner, probe = thermal_session(guard=70)
        good = copy.deepcopy(ex.baseline)
        good.update(critical_warning=0, passed=True, temperature=35)
        ex.record_thermal_health(good)
        self.assertTrue(ex.open_findings(), "Intermediate readings must not replace final evidence")
        runner.warning = 0
        good = health_observation.decode_health(probe.smart(ex.device)[0])
        ex.record_thermal_health(good, final=True)
        self.assertFalse(ex.open_findings())
        self.assertFalse(ex.outcome.thermal_fault)
        self.assertIn(disk_health.THERMAL_WARNING_NOTICE, ex.outcome.warnings)
        self.assertNotIn(disk_health.THERMAL_WARNING_NOTICE, ex.open_notices())

    def test_missing_malformed_failed_or_incomplete_final_status_cannot_clear(self):
        for change in ({"critical_warning": None}, {"critical_warning": False}, {"critical_warning": "0"},
                       {"passed": False}, {"passed": None}, {"invalid": ["Media counter unavailable"]}):
            ex, _, _ = thermal_session(guard=70)
            final = copy.deepcopy(ex.baseline)
            final.update(critical_warning=0, passed=True, temperature=35)
            final.update(change)
            ex.record_thermal_health(final, final=True)
            self.assertTrue(ex.outcome.thermal_fault)
            self.assertTrue(ex.open_findings())
        ex, _, _ = thermal_session(guard=70)
        ex.record_thermal_health({"critical_warning": 0, "passed": True}, final=True, complete=False)
        self.assertTrue(ex.open_findings())

    def test_fresh_status_does_not_clear_actual_guard_interruption(self):
        ex, runner, probe = thermal_session(guard=70)
        with self.assertRaises(runtime_errors.ReviewRequired):
            ex.check_health_delta(ex.baseline)
        runner.warning = 0
        ex.record_thermal_health(health_observation.decode_health(probe.smart(ex.device)[0]), final=True)
        self.assertTrue(ex.outcome.thermal_fault)
        self.assertEqual(ex.conclude(), "DISKTEST ERROR — THERMAL")

    def test_thermal_resolution_closes_only_its_exact_notice(self):
        ex, runner, probe = thermal_session()
        ex.outcome.warnings.append("Independent interface evidence needs review")
        runner.warning = 0
        ex.record_thermal_health(health_observation.decode_health(probe.smart(ex.device)[0]), final=True)
        self.assertIn("Independent interface evidence needs review", ex.open_notices())


class ThermalProcedureTests(unittest.TestCase):
    def test_thermal_only_flag_does_not_stop_full_read_or_selftests_when_off(self):
        ex, runner, _ = thermal_session()
        out = ex.execute()
        self.assertEqual(out.read_bytes, ex.device.size)
        self.assertIn("short", out.completed)
        self.assertIn("long", out.completed)
        self.assertIn("post", out.completed)
        self.assertFalse(out.media_failed)
        self.assertEqual(out.verdict, "PASS — PROCEDURE COMPLETED")
        self.assertTrue(out.temperature_events[-1]["active"])

    def test_completed_procedure_can_pass_after_explicit_final_thermal_clearance(self):
        ex, runner, _ = thermal_session(clear=True)
        out = ex.execute()
        self.assertEqual(out.read_bytes, ex.device.size)
        self.assertFalse(out.media_failed)
        self.assertEqual(out.verdict, "PASS — PROCEDURE COMPLETED")
        self.assertFalse(out.temperature_events[-1]["active"])
        self.assertEqual(out.assessment.pass_category, "clean")

    def test_missing_final_temperature_status_never_invents_clearance(self):
        ex, runner, _ = thermal_session(missing_final=True)
        out = ex.execute()
        self.assertEqual(out.read_bytes, ex.device.size)
        self.assertFalse(out.verdict.startswith("PASS"))
        self.assertFalse(out.thermal_fault)
        self.assertTrue(out.temperature_events[-1]["active"])

    def test_final_temperature_status_is_not_misclassified_as_media_failure(self):
        ex, runner, probe = thermal_session()
        ex.post()
        self.assertFalse(ex.outcome.media_failed)
        self.assertFalse(any("current failure" in note for note in ex.outcome.failures))
        self.assertTrue(ex.conclude().startswith("DISKTEST ERROR"))

    def test_existing_firmware_test_wait_accepts_exact_thermal_only_status_off(self):
        ex, runner, probe = thermal_session()
        runner.selftest_active = True
        ex.device.selftest_active = True
        ex.wait_existing_selftest()
        self.assertFalse(ex.device.selftest_active)
        self.assertFalse(runner.selftest_active)
        self.assertFalse(ex.outcome.thermal_fault)
        self.assertTrue(ex.outcome.temperature_events[-1]["active"])

    def test_real_enrichment_scopes_thermal_admission_by_setting(self):
        runner = ThermalRunner()
        device = copy.deepcopy(runner.device)
        probe = linux_discovery.Probe(runner)
        obj = runner.telemetry(False)
        with mock.patch.object(probe, "smart", return_value=(obj, ["current health failure"])):
            probe._enrich(device, False)
        self.assertTrue(any(item.code == "H-TEMPERATURE-CRITICAL" for item in device.admission_findings))
        off = models.Config(max_temperature=0)
        self.assertIn("read", {step.key for step in plan_model.build_plan(device, off)})
        self.assertFalse(plan_model.operation_gate_reasons(device, off, "read"))
        self.assertTrue(plan_model.operation_gate_reasons(device, models.Config(max_temperature=70), "read"))


if __name__ == "__main__":
    unittest.main()
