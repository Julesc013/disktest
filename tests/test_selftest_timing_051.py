"""Reported-duration planning; pure fixtures, no physical device access."""
import io
import unittest

from disktest_core import cli_schema
from disktest_core import disk_health
from disktest_core import engine
from disktest_core import models
from disktest_core import operator_review
from disktest_core import plan_model
from disktest_core import runtime_errors
from disktest_core import terminal_ui
from disktest_core import value_parsing

from test_probe import LinuxFixture


class SelftestTimingTests(unittest.TestCase):
    def test_ata_minutes_and_scsi_seconds_are_not_confused(self):
        obj = {"ata_smart_data": {"self_test": {"polling_minutes": {"short": 2, "extended": 1400}}}}
        self.assertEqual(disk_health.reported_selftest_seconds(obj), {"short": 120, "long": 84000})
        self.assertEqual(disk_health.reported_selftest_seconds({"scsi_extended_self_test_seconds": 72000}), {"long": 72000})

    def test_invalid_native_estimates_never_create_an_unbounded_wait(self):
        for value in (None, True, False, 0, -1, 1.5, "120", float("nan"), float("inf"), 2 ** 100):
            with self.subTest(value=value):
                obj = {"ata_smart_data": {"self_test": {"polling_minutes": {"short": value, "extended": value}}},
                       "scsi_extended_self_test_seconds": value}
                self.assertEqual(disk_health.reported_selftest_seconds(obj), {})

    def test_absent_or_malformed_estimates_do_not_crash_discovery(self):
        for obj in ({}, None, [], {"ata_smart_data": None},
                    {"ata_smart_data": {"self_test": {"polling_minutes": "invalid"}}}):
            with self.subTest(obj=obj):
                self.assertEqual(disk_health.reported_selftest_seconds(obj), {})

    def test_default_auto_has_four_hour_floor_and_seven_day_cap(self):
        dev, config = models.Device("/dev/SYNTHETIC"), models.Config()
        self.assertEqual(config.selftest_timeout, 0)
        self.assertEqual(disk_health.selftest_wait_seconds(dev, config, "long"), 14400)
        dev.selftest_estimates = {"short": 120, "long": 84000}
        self.assertEqual(disk_health.selftest_wait_seconds(dev, config, "short"), 14400)
        self.assertEqual(disk_health.selftest_wait_seconds(dev, config, "long"), 127800)
        dev.selftest_estimates["long"] = 600000
        self.assertEqual(disk_health.selftest_wait_seconds(dev, config, "long"), 604800)

    def test_native_estimate_above_auto_cap_requires_explicit_choice(self):
        dev = models.Device("/dev/SYNTHETIC", selftest_estimates={"long": 604801})
        with self.assertRaisesRegex(runtime_errors.CheckError, "7-day"):
            disk_health.selftest_wait_seconds(dev, models.Config(), "long")
        self.assertEqual(disk_health.selftest_wait_seconds(dev, models.Config(selftest_timeout=900000), "long"), 900000)

    def test_explicit_limit_is_preserved_and_shortfall_is_visible(self):
        dev = models.Device("/dev/SYNTHETIC", selftest_estimates={"long": 84000})
        config = models.Config(selftest_timeout=14400)
        self.assertEqual(disk_health.selftest_wait_seconds(dev, config, "long"), 14400)
        text = disk_health.selftest_wait_description(dev, config, "long")
        self.assertIn("operator-selected", text)
        self.assertIn("shorter than the device estimate", text)
        self.assertIn("incomplete", text)

    def test_cli_default_auto_and_explicit_seconds_are_distinct(self):
        parser = cli_schema.argument_parser()
        self.assertEqual(parser.parse_args([]).selftest_timeout, 0)
        self.assertEqual(parser.parse_args(["--selftest-timeout", "auto"]).selftest_timeout, 0)
        self.assertEqual(parser.parse_args(["--selftest-timeout", "14400"]).selftest_timeout, 14400)

    def test_timeout_text_validation_rejects_nonpositive_or_nonfinite_values(self):
        import argparse
        for value in ("0", "-1", "NaN", "inf", "", "four hours"):
            with self.subTest(value=value), self.assertRaises(argparse.ArgumentTypeError):
                value_parsing.parse_selftest_timeout(value)

    def test_real_discovery_retains_reported_estimates_for_plan(self):
        with LinuxFixture() as fixture:
            fixture.smart["ata_smart_data"]["self_test"]["polling_minutes"] = {"short": 2, "extended": 1400}
            device = fixture.probe.discover("sdz")
            self.assertFalse(device.reasons)
            self.assertEqual(device.selftest_estimates, {"short": 120, "long": 84000})
            buffer = io.StringIO()
            config = models.Config(self_test="both")
            policy = plan_model.derive_policy(device, config)
            operator_review.print_plan(device, config, policy, plan_model.build_plan(device, config, policy), terminal_ui.UI("never", buffer), commands=True)
            text = " ".join(buffer.getvalue().split())
            self.assertIn("127800 seconds (35.5 hours)", text)
            self.assertIn("84000 seconds (23.3 hours)", text)


if __name__ == "__main__":
    unittest.main()
