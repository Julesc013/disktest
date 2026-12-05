"""RC3 correctness regressions; synthetic records and disposable files only."""
import argparse
import dataclasses
import io
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from test_foundation import dc
from test_plan_07 import fixture


class CanonicalSettingsRC3Tests(unittest.TestCase):
    def test_each_registered_choice_rejects_invalid_canonical_value(self):
        for spec in dc.SETTING_SPECS:
            if spec.choices:
                with self.subTest(setting=spec.name), self.assertRaises(dc.CheckError):
                    dc.validate_config(dataclasses.replace(dc.Config(), **{spec.name: "INVALID"}))

    def test_scalar_inputs_and_canonical_values_have_distinct_types(self):
        for name, text in (("timeout", "1"), ("heartbeat", "15"),
                           ("read_depth", "1"), ("sample_bytes", "512")):
            with self.subTest(name=name):
                parsed = dc.setting_value(name, text)
                dc.validate_config(dataclasses.replace(dc.Config(), **{name: parsed}))
                with self.assertRaises(dc.CheckError):
                    dc.validate_config(dataclasses.replace(dc.Config(), **{name: text}))

    def test_numeric_boolean_nan_infinity_and_exact_integer_boundaries(self):
        names = ("sample_bytes", "scratch_bytes", "read_depth", "retries", "timeout",
                 "selftest_timeout", "poll_seconds", "heartbeat", "watch_seconds",
                 "stall_seconds", "cooldown_seconds", "max_temperature")
        for name in names:
            for invalid in (True, False, float("inf"), float("nan")):
                with self.subTest(name=name, invalid=invalid), self.assertRaises(dc.CheckError):
                    dc.validate_config(dataclasses.replace(dc.Config(), **{name: invalid}))
        for value in (1, 2 ** 53 + 1, 2 ** 63 - 1):
            config = dataclasses.replace(dc.Config(), sample_bytes=value)
            dc.validate_config(config)
            self.assertEqual(config.sample_bytes, value)
        for invalid in (0, -1, 2 ** 63, 512.0):
            with self.subTest(invalid=invalid), self.assertRaises(dc.CheckError):
                dc.validate_config(dataclasses.replace(dc.Config(), sample_bytes=invalid))

    def test_automatic_off_and_valid_limits_remain_distinct(self):
        for value in (None, 0, 0.0, 42.5):
            dc.validate_config(dataclasses.replace(dc.Config(), max_temperature=value))
        dc.validate_config(dc.Config(watch_seconds=1, retries=0, read_engine="psync", read_depth=1,
                                     scratch_bytes=32 * dc.MIB, selftest_timeout=0))
        dc.validate_config(dc.Config(watch_seconds=60, retries=5, read_depth=64))
        with self.assertRaises(dc.CheckError):
            dc.validate_config(dc.Config(read_engine="psync", read_depth=2))

    def test_step_parameters_use_same_canonical_boundary(self):
        for operation, name, value in (("read", "timeout", "1"), ("read", "read_depth", 1.0),
                                        ("front", "sample_bytes", 512.0), ("short", "poll_seconds", True)):
            with self.subTest(operation=operation, name=name), self.assertRaises(dc.CheckError):
                dc.validate_config(dc.Config(step_parameters={operation: {name: value}}))
        dc.validate_config(dc.Config(step_parameters={"read": {"timeout": 0.5, "read_depth": 1},
                                                      "front": {"sample_bytes": 512}}))

    def test_hpe_route_advice_matches_existing_permitted_procedure(self):
        text = " ".join(dc.PLATFORMS["hp-proliant"]["requirements"])
        self.assertNotIn("no-payload-write", text)
        self.assertIn("full logical read by default", text)
        self.assertIn("fresh effect approval", text)
        device = fixture()
        device.vendor = "HPE"
        selected = {step.key for step in dc.build_plan(device, dc.Config(brand="HPE"))}
        self.assertIn("read", selected)
        self.assertNotIn("zero", selected)


class SettingsOwnershipRC3Tests(unittest.TestCase):
    def make_config(self, overrides=False):
        return dc.Config(tool_snapshot={"fio": True}, command_backends={"read": "fio"},
            tool_features={"fio": {"engines": ["psync", "libaio"]}},
            policy_data={"rules": [{"effect": "restrict"}]},
            exceptions=[{"code": "fixture", "evidence": ["original"]}],
            _exception_activation={"binding": {"state": "original"}},
            step_parameters={"prepare": {"scratch_bytes": 64 * dc.MIB},
                             "read": {"timeout": 12}} if overrides else {})

    def test_no_override_and_override_views_are_detached_and_immutable(self):
        for overrides in (False, True):
            config = self.make_config(overrides)
            view = dc.step_config(config, "read")
            with self.subTest(overrides=overrides):
                self.assertIsNot(config, view)
                with self.assertRaises(dataclasses.FrozenInstanceError):
                    view.allow_destructive = True
                for mutation in (lambda: view.command_backends.update(read="dd"),
                                 lambda: view.tool_features["fio"].update(engines=[]),
                                 lambda: view._exception_activation["binding"].update(state="changed"),
                                 lambda: view.policy_data["rules"][0].update(effect="allow")):
                    with self.assertRaises(TypeError):
                        mutation()
                with self.assertRaises(AttributeError):
                    view.exceptions.append({"code": "forged"})
                config.tool_features["fio"]["engines"].append("NEW")
                config._exception_activation["binding"]["state"] = "new-parent-state"
                self.assertEqual(view.tool_features["fio"]["engines"], ("psync", "libaio"))
                self.assertEqual(view._exception_activation["binding"]["state"], "original")
                self.assertEqual(view.timeout, 12 if overrides else 0)

    def test_effective_scratch_inheritance_and_nested_replacement_are_valid(self):
        config = self.make_config(True)
        for key in ("prepare", "front", "filesystem", "teardown"):
            view = dc.step_config(config, key)
            self.assertEqual(view.scratch_bytes, 64 * dc.MIB)
            dc.validate_config(view)
            replaced = dataclasses.replace(view, profile="inventory")
            self.assertEqual(replaced.profile, "inventory")
            with self.assertRaises(TypeError):
                replaced.step_parameters["prepare"].clear()
        self.assertEqual(config.scratch_bytes, dc.GIB)

    def test_declared_recovery_versions_preserve_values_without_granting_authority(self):
        record = dc.recovery_settings(dc.Config(retries=0, recovery="stop"))
        for source in ("0.9.0-rc.1", "0.9.0-rc.2", "0.9.0-rc.3"):
            with self.subTest(source=source), mock.patch.object(dc, "VERSION", "0.9.0-rc.3"):
                values, overrides, parameters = dc._validated_recovery_settings(record, source)
                self.assertEqual((values["retries"], values["recovery"]), (0, "stop"))
                self.assertNotIn("allow_destructive", values)
                self.assertNotIn("approved_plan_digest", values)
                self.assertEqual(overrides, {})
                self.assertEqual(parameters, {})
        for source in ("0.9.0-rc.0", "0.9.0-rc.4", "0.9.0", "0.9.0-rc.2-custom"):
            with self.subTest(source=source), mock.patch.object(dc, "VERSION", "0.9.0-rc.3"), self.assertRaises(dc.CheckError):
                dc._validated_recovery_settings(record, source)
        with mock.patch.object(dc, "VERSION", "0.9.0-rc.2"), self.assertRaises(dc.CheckError):
            dc._validated_recovery_settings(record, "0.9.0-rc.3")


class FailureFinalizationRC3Tests(unittest.TestCase):
    def execution(self):
        ui = dc.UI("never", io.StringIO())
        runner = dc.SimRunner("sata-hdd", ui)
        probe = dc.SimProbe(runner, ui)
        execution = dc.Execution(runner.device, dc.Config(simulate="sata-hdd"), runner, probe, ui)
        return execution, runner, probe

    def test_unexpected_defect_keeps_type_and_cause_without_optional_queries(self):
        execution, runner, _ = self.execution()
        execution.plan = [dc.Step("baseline", "Synthetic baseline", handler="baseline_evidence")]
        def fail(step):
            try:
                raise KeyError("original synthetic cause")
            except KeyError as cause:
                raise ValueError("synthetic internal defect") from cause
        with mock.patch.object(execution, "preflight"), mock.patch.object(execution, "run_operation", side_effect=fail), \
                mock.patch.object(execution, "investigate") as investigate:
            outcome = execution.execute()
        investigate.assert_not_called()
        self.assertEqual(runner.history, [])
        self.assertNotEqual(dc.outcome_exit(outcome), 0)
        self.assertFalse(outcome.media_failed)
        self.assertEqual([item["type"] for item in outcome.internal_errors[0]["chain"]], ["ValueError", "KeyError"])
        self.assertIn("original synthetic cause", outcome.internal_errors[0]["chain"][1]["message"])
        self.assertTrue(outcome.internal_errors[0]["chain"][0]["frames"])

    def test_close_failure_attempts_other_finalizers_without_numeric_fd_retry(self):
        execution, runner, probe = self.execution()
        execution.plan = []
        real_close = os.close
        with tempfile.TemporaryDirectory() as temporary:
            first = os.open(str(Path(temporary) / "first"), os.O_CREAT | os.O_RDWR, 0o600)
            second = os.open(str(Path(temporary) / "second"), os.O_CREAT | os.O_RDWR, 0o600)
            execution.fds, runner.pass_fds = [first, second], [first, second]
            replacement = []
            attempted = []
            def close(fd):
                attempted.append(fd)
                real_close(fd)
                if fd == first:
                    replacement.append(os.open(str(Path(temporary) / "reused"), os.O_CREAT | os.O_RDWR, 0o600))
                    raise OSError("ambiguous synthetic close failure")
            probe.ownership = mock.Mock()
            try:
                with mock.patch.object(execution, "preflight"), mock.patch.object(execution, "summary") as summary, \
                        mock.patch.object(execution, "checkpoint_session") as checkpoint, \
                        mock.patch.object(dc.os, "close", side_effect=close), mock.patch.object(probe, "release") as release:
                    outcome = execution.execute()
                self.assertEqual(attempted, [first, second])
                self.assertEqual(replacement, [first])
                os.fstat(replacement[0])  # Still owned; no stale numeric retry.
                with self.assertRaises(OSError):
                    os.fstat(second)
                self.assertEqual(execution.fds, [])
                self.assertEqual(runner.pass_fds, [])
                release.assert_called_once_with()
                summary.assert_called_once_with()
                self.assertTrue(any(call.kwargs.get("status") for call in checkpoint.call_args_list))
                self.assertEqual(dc.outcome_exit(outcome), 2)
                self.assertIn("ambiguous synthetic close failure", " ".join(outcome.session_failures))
            finally:
                for fd in replacement:
                    real_close(fd)

    def test_late_checkpoint_and_summary_failures_preserve_completed_assessment(self):
        execution, _, _ = self.execution()
        execution.plan = []
        passed = dc.OutcomeAssessment("PASS — PROCEDURE COMPLETED", (), (), (), "pass", 0)
        def checkpoint(*args, **kwargs):
            if kwargs.get("status"):
                raise OSError("synthetic synchronization failure")
        with mock.patch.object(execution, "preflight"), mock.patch.object(execution, "checkpoint_session", side_effect=checkpoint), \
                mock.patch.object(execution.evidence, "assess", return_value=passed), \
                mock.patch.object(execution, "summary", side_effect=ValueError("synthetic render failure")) as summary:
            outcome = execution.execute()
        summary.assert_called_once_with()
        self.assertIs(outcome.assessment, passed)
        self.assertEqual(outcome.disposition, "pass")
        self.assertEqual(dc.outcome_exit(outcome), 2)
        self.assertEqual(len(outcome.session_failures), 2)
        self.assertEqual([row["status"] for row in outcome.finalization_report], ["failed", "failed"])

    def test_assessment_defect_does_not_skip_cleanup_or_manufacture_pass(self):
        execution, _, _ = self.execution()
        execution.plan = []
        with mock.patch.object(execution, "preflight"), mock.patch.object(execution, "checkpoint_session") as checkpoint, \
                mock.patch.object(execution.evidence, "assess", side_effect=ValueError("synthetic assessment fault")), \
                mock.patch.object(execution, "summary") as summary:
            outcome = execution.execute()
        self.assertEqual(outcome.disposition, "hold-incomplete")
        self.assertEqual(outcome.internal_errors[0]["phase"], "assessment")
        summary.assert_called_once_with()
        self.assertTrue(any(call.kwargs.get("status") for call in checkpoint.call_args_list))

    def test_unresolved_custody_holds_resources_and_observer_ports(self):
        execution, runner, probe = self.execution()
        execution.plan = []
        runner.active = object()
        execution.fds = [12345]
        probe.ownership = mock.Mock()
        with mock.patch.object(execution, "preflight"), mock.patch.object(execution, "checkpoint_session"), \
                mock.patch.object(execution, "summary"), mock.patch.object(dc.os, "close") as close, \
                mock.patch.object(probe, "release") as release:
            outcome = execution.execute()
        close.assert_not_called()
        release.assert_not_called()
        self.assertEqual(execution.fds, [12345])
        self.assertEqual(outcome.finalization_report[0]["status"], "held")
        self.assertEqual(dc.outcome_exit(outcome), 2)
        self.assertEqual(runner.resume_check, execution.resume_guard)
        self.assertEqual(runner.tick_check, execution.watch_target)

    def test_typed_stop_is_independent_of_user_facing_wording(self):
        for message in ("Changed circumstances", "Please review", "No detail"):
            execution, _, _ = self.execution()
            execution.plan = []
            with self.subTest(message=message), \
                    mock.patch.object(execution, "preflight", side_effect=dc.IdentityConflict(message)):
                outcome = execution.execute()
                self.assertTrue(outcome.stopped_unsafe)
                self.assertEqual(outcome.disposition, "stopped-unsafe")


if __name__ == "__main__":
    unittest.main()
