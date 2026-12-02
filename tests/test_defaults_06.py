"""Automatic defaults and evidence presentation; pure fixtures, no storage access."""
import argparse
import unittest
from test_foundation import dc


class TemperatureDefaults(unittest.TestCase):
    def device(self, media="hdd", **health):
        return dc.Device("/dev/FAKE", media=media, health=dict(temperature=30, **health))

    def test_auto_limits_are_explicit_workshop_policy(self):
        for media, expected in (("hdd", 55), ("ssd", 70)):
            limit, reason = dc.temperature_limit(self.device(media), dc.Config(max_temperature=None))
            self.assertEqual(limit, expected)
            self.assertIn("workshop policy", reason)

    def test_lower_reported_trip_tightens_auto(self):
        self.assertEqual(dc.temperature_limit(self.device(temperature_trip=45), dc.Config(max_temperature=None))[0], 45)
        self.assertEqual(dc.temperature_limit(self.device(temperature_trip=65), dc.Config(max_temperature=None))[0], 55)

    def test_manual_limit_and_explicit_off(self):
        self.assertEqual(dc.temperature_limit(self.device(temperature_trip=45), dc.Config(max_temperature=42))[0], 42)
        self.assertIsNone(dc.temperature_limit(self.device(), dc.Config(max_temperature=0))[0])

    def test_absent_initial_sensor_is_unknown_not_zero(self):
        device = dc.Device("/dev/FAKE", media="hdd", health={"passed": True})
        limit, reason = dc.temperature_limit(device, dc.Config(max_temperature=None))
        self.assertIsNone(limit)
        self.assertIn("unavailable", reason)

    def test_active_guard_stops_at_limit_and_on_lost_or_invalid_reading(self):
        for health in ({"temperature": 55}, {}, {"temperature": float("nan")}, {"temperature": True}):
            with self.subTest(health=health), self.assertRaises(dc.CheckError):
                dc.temperature_guard(self.device(), dc.Config(max_temperature=None), health)

    def test_automatic_guard_never_relaxes_with_new_higher_trip(self):
        with self.assertRaises(dc.CheckError):
            dc.temperature_guard(self.device(temperature_trip=40), dc.Config(max_temperature=None), {"temperature": 41, "temperature_trip": 70})
        with self.assertRaises(dc.CheckError):
            dc.temperature_guard(self.device(), dc.Config(max_temperature=None), {"temperature": 41, "temperature_trip": 40})

    def test_optional_trip_sentinels_do_not_become_temperature_limits(self):
        for trip in (0, -1, 255, 999, True, "40", float("nan")):
            with self.subTest(trip=trip):
                self.assertEqual(dc.temperature_limit(self.device(temperature_trip=trip), dc.Config(max_temperature=None))[0], 55)

    def test_cli_and_settings_use_one_parser(self):
        parser = dc.argument_parser()
        self.assertIsNone(parser.parse_args(["--max-temperature", "auto"]).max_temperature)
        self.assertEqual(parser.parse_args(["--max-temperature", "off"]).max_temperature, 0)
        self.assertEqual(dc.parse_temperature_limit("none"), 0)
        self.assertEqual(dc.parse_temperature_limit("42.5"), 42.5)
        for bad in ("0", "-1", "inf", "nan", "unknown"):
            with self.subTest(bad=bad), self.assertRaises(argparse.ArgumentTypeError):
                dc.parse_temperature_limit(bad)


class ResultPresentation(unittest.TestCase):
    def test_native_selftest_table_selected_without_query_or_invented_row(self):
        lines = ["SMART report", "SMART Extended Self-test Log Version: 1", "Num Test_Description Status",
                 "# 1 Extended offline Completed without error", "", "SCT Temperature History Version: 2"]
        actual = dc.native_selftest_result({"smartctl": {"output": lines}})
        self.assertIn(lines[3], actual)
        self.assertNotIn(lines[-1], actual)
        self.assertEqual(dc.native_selftest_result({}), "")

    def test_compact_health_comparison_retains_changed_and_safety_fields(self):
        before = {"passed": True, "attributes": {"1": 7, "5": 0, "9": 100, "188": 8590065666}, "scsi_uncorrected_read": 0}
        after = {"passed": True, "attributes": {"1": 7, "5": 0, "9": 101, "188": 8590065666}, "scsi_uncorrected_read": 1}
        rows = {name: (a, b) for name, a, b in dc.health_comparison_rows(before, after)}
        self.assertEqual(rows["Overall health"], ("PASS", "PASS"))
        for value, expected in ((True, "PASS"), (False, "FAIL"), (None, "unavailable"),
                                (0, "unavailable"), (1, "unavailable"), ("true", "unavailable")):
            with self.subTest(health=value):
                comparison = dict((name, (a, b)) for name, a, b in
                                  dc.health_comparison_rows({"passed": value}, {"passed": False}))
                self.assertEqual(comparison["Overall health"], (expected, "FAIL"))
        absent = dict((name, (a, b)) for name, a, b in dc.health_comparison_rows({}, {"passed": True}))
        self.assertEqual(absent["Overall health"], ("unavailable", "PASS"))
        self.assertNotIn("ATA 1 raw", rows)
        self.assertEqual(rows["ATA 9 raw"], (100, 101))
        self.assertEqual(rows["ATA 188 raw"], (8590065666, 8590065666))
        self.assertEqual(rows["Uncorrected read"], (0, 1))
        self.assertIn("ATA 1 raw", dict((name, (a, b)) for name, a, b in dc.health_comparison_rows(before, after, True)))

    def test_mixed_optional_diagnostic_faults_cannot_be_hidden(self):
        for tail in ("Sense key: Aborted Command", "Error: malformed response", "WARNING: unknown controller state", "Input/output error", "Unit Attention", "short transfer"):
            result = dc.CommandResult(["sg_logs", "--all", "/dev/FAKE"], 2,
                                      stdout="Log page not supported\n" + tail + "\n")
            with self.subTest(tail=tail):
                self.assertFalse(dc.optional_diagnostic_unsupported(result))
        self.assertTrue(dc.optional_diagnostic_unsupported(dc.CommandResult(["sg_logs", "--all", "/dev/FAKE"], 2,
                        stderr="Log page not supported\n")))
        self.assertFalse(dc.optional_diagnostic_unsupported(dc.CommandResult(["dd"], 2, stderr="unknown option\n")))


if __name__ == "__main__":
    unittest.main()
