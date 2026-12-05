"""RC3 correctness regressions; synthetic records and disposable files only."""
import argparse
import dataclasses
import unittest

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


if __name__ == "__main__":
    unittest.main()
