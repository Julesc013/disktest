"""RC3 correctness regressions; synthetic records and disposable files only."""
import argparse
import dataclasses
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


if __name__ == "__main__":
    unittest.main()
