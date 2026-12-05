"""Synthetic evidence fixtures: no physical device, SimRunner or native utility.

Native shapes are based on documented command outputs.  Names, models and serial
numbers below are invented.  These fixtures do not claim hardware validation.
"""
import unittest
from disktest_core import command_contracts
from disktest_core import command_output
from disktest_core import models






class SmartNativeEvidenceTests(unittest.TestCase):
    def test_native_body_reused_exactly_including_blank_lines(self):
        lines = ["smartctl 7.4", "", "Model Number: WORKSHOP NVME FIXTURE", "Serial Number: EXAMPLE-ONLY-001", "Temperature: 35 Celsius"]
        obj = {"smartctl": {"output": lines}, "smart_status": {"passed": True}}
        self.assertEqual(command_output.extract_smart_native(obj), "\n".join(lines) + "\n")
        self.assertEqual(obj["smartctl"]["output"], lines)

    def test_missing_native_body_does_not_invent_health_or_empty_success(self):
        for obj in (None, [], {}, {"smartctl": None}, {"smartctl": []},
                    {"smartctl": {}}, {"smartctl": {"output": None}},
                    {"smartctl": {"output": "SMART PASSED"}},
                    {"smartctl": {"output": []}}, {"smartctl": {"output": [""]}},
                    {"smartctl": {"output": [" ", "\t"]}},
                    {"smartctl": {"output": ["OK", 1]}},
                    {"smartctl": {"output": ["OK", None]}},
                    {"smartctl": {"output": ["OK", False]}},
                    {"smartctl": {"output": ["OK", {}]}}):
            with self.subTest(obj=obj):
                self.assertIsNone(command_output.extract_smart_native(obj))

    def test_native_body_never_controls_terminal_or_hides_failed_fields(self):
        body = command_output.extract_smart_native({"smartctl": {"output": [
            "Model: \x1b[2J\rHIDDEN\x00\u202e", "SMART overall-health self-assessment test result: FAILED!"]}})
        self.assertNotIn("\x1b", body)
        self.assertNotIn("\r", body)
        self.assertNotIn("\u202e", body)
        self.assertIn("\\x1b[2J\\x0dHIDDEN\\x00\\u202e", body)
        self.assertIn("FAILED!", body)


class FioEvidenceDisplayTests(unittest.TestCase):
    def fixture(self):
        return {"fio version": "fio-3.39", "jobs": [{
            "jobname": "fixture-verification", "error": 0,
            "read": {"io_bytes": 1073741824, "bw_bytes": 1073741824, "runtime": 1000,
                     "total_ios": 1024, "short_ios": 0, "drop_ios": 0},
            "write": {"io_bytes": 1073741824, "bw_bytes": 536870912, "runtime": 2000,
                      "total_ios": 1024, "short_ios": 0, "drop_ios": 0}}]}

    def test_units_and_exact_counts_not_rounded_into_pass(self):
        lines = "\n".join(command_output.fio_result_lines(self.fixture()))
        for expected in ("reported error code: 0", "1,073,741,824 bytes", "536,870,912 bytes/s",
                         "runtime 2,000 ms", "1,024 completed I/Os", "exact planned read/write byte counts"):
            self.assertIn(expected, lines)
        self.assertNotIn("PASS", lines)

    def test_error_and_short_io_remain_visible(self):
        obj = self.fixture()
        obj["jobs"][0]["error"] = 84
        obj["jobs"][0]["read"].update(io_bytes=1073741312, short_ios=1, drop_ios=2)
        lines = "\n".join(command_output.fio_result_lines(obj))
        self.assertIn("reported error code: 84", lines)
        self.assertIn("1,073,741,312 bytes", lines)
        self.assertIn("1 short I/Os REPORTED", lines)
        self.assertIn("2 dropped I/Os REPORTED", lines)
        self.assertNotIn("PASS", lines)

    def test_invalid_optional_fields_are_not_coerced_to_zero(self):
        for value in (None, False, -1, "1024", 1.5, float("nan"), float("inf"), {}):
            with self.subTest(value=value):
                obj = self.fixture()
                obj["jobs"][0]["error"] = value
                obj["jobs"][0]["read"] = {"io_bytes": value, "bw_bytes": value, "runtime": value}
                lines = "\n".join(command_output.fio_result_lines(obj))
                self.assertIn("reported error code: unavailable", lines)
                self.assertIn("read: byte count unavailable", lines)
                self.assertNotIn("read: 0 bytes", lines)

    def test_unrecognized_jobs_explicitly_unavailable(self):
        for obj in (None, [], {}, {"jobs": None}, {"jobs": []}, {"jobs": [None]},
                    {"jobs": [{}, {}]}):
            with self.subTest(obj=obj):
                lines = "\n".join(command_output.fio_result_lines(obj))
                self.assertIn("unavailable", lines)
                self.assertIn("no verification conclusion", lines)

    def test_job_name_is_terminal_safe(self):
        obj = self.fixture()
        obj["jobs"][0]["jobname"] = "test\x1b[2J\r\nFAKE PASS"
        lines = command_output.fio_result_lines(obj)
        self.assertNotIn("\x1b", lines[0])
        self.assertNotIn("\r", lines[0])
        self.assertNotIn("\n", lines[0])


class ReadonlyDiagnosticFallbackTests(unittest.TestCase):
    def result(self, argv, message, code=1, **kwargs):
        return models.CommandResult(argv, code, stderr=message, **kwargs)

    def fallback(self, argv, message, code=1, **kwargs):
        return command_contracts.readonly_diagnostic_fallback(argv, self.result(argv, message, code, **kwargs))

    def test_specific_rejected_display_flag_only_is_removed(self):
        argv = ["nvme", "id-ctrl", "/dev/nvme999", "-H"]
        for message in ("id-ctrl: unrecognized option '-H'", "nvme: invalid option -- 'H'",
                        "id-ctrl: unknown option -H"):
            with self.subTest(message=message):
                replacement, reason = self.fallback(argv, message)
                self.assertEqual(replacement, argv[:-1])
                self.assertIn("read-only", reason)
                self.assertEqual(argv[-1], "-H")
        plain = argv[:-1]
        self.assertIsNone(self.fallback(plain, "nvme: invalid option -- 'H'"))

    def test_known_deprecated_display_flag_also_has_bounded_alternative(self):
        argv = ["nvme", "id", "ctrl", "/dev/nvme999", "--human-readable"]
        result = self.fallback(argv, "WARNING: --human-readable is deprecated; use --verbose", code=0)
        self.assertEqual(result[0], argv[:-1])

    def test_documented_read_only_command_mappings(self):
        mappings = {"id-ctrl": ["id", "ctrl"], "id-ns": ["id", "ns"],
                    "smart-log": ["log", "smart"], "error-log": ["log", "error"],
                    "fw-log": ["log", "fw"], "self-test-log": ["log", "self-test"]}
        for old, new in mappings.items():
            argv = ["nvme", old, "/dev/nvme999"]
            with self.subTest(old=old):
                replacement, _ = self.fallback(argv, "nvme: unknown command '%s'" % old)
                self.assertEqual(replacement, ["nvme"] + new + argv[2:])
                note = "WARNING: %s is deprecated; use '%s' instead" % (old, " ".join(new))
                self.assertEqual(self.fallback(argv, note, code=0)[0], replacement)
                self.assertIsNone(self.fallback(replacement, "nvme: unknown command '%s'" % new[0]))

    def test_namespace_and_log_count_preserved(self):
        for argv in (["nvme", "smart-log", "/dev/nvme999", "-n", "7"],
                     ["nvme", "error-log", "/dev/nvme999", "-e", "16"]):
            with self.subTest(argv=argv):
                replacement, _ = self.fallback(argv, "unknown command '%s'" % argv[1])
                self.assertEqual(replacement[-2:], argv[-2:])
                self.assertEqual(replacement[3], argv[2])

    def test_real_device_errors_never_trigger_compatibility_retry(self):
        argv = ["nvme", "id-ctrl", "/dev/nvme999", "-H"]
        errors = ["Permission denied", "Operation not permitted", "Input/output error", "I/O error",
                  "NVMe status: INVALID_FIELD", "INVALID_OPCODE", "ioctl failed", "critical warning",
                  "media error", "Device or resource busy", "No such device", "timed out", "timeout",
                  "not a block device", "WARNING: abnormal controller response",
                  "ERROR: abnormal controller response", "FATAL: unclassified controller fault"]
        for error in errors:
            with self.subTest(error=error):
                self.assertIsNone(self.fallback(argv, "unknown option -H\n" + error))

    def test_signals_timeouts_truncation_and_negative_status_never_retry(self):
        argv = ["nvme", "id-ctrl", "/dev/nvme999", "-H"]
        for flags in ({"interrupted": True}, {"timed_out": True}, {"truncated": True}):
            with self.subTest(flags=flags):
                self.assertIsNone(self.fallback(argv, "unknown option -H", **flags))
        self.assertIsNone(self.fallback(argv, "unknown option -H", code=-2))

    def test_no_guess_from_generic_failure_or_help_or_success(self):
        argv = ["nvme", "id-ctrl", "/dev/nvme999", "-H"]
        for message in ("", "Usage: nvme id-ctrl DEVICE [-H]", "command failed", "unsupported",
                        "unknown option --output-format", "unknown command 'different-command'"):
            with self.subTest(message=message):
                self.assertIsNone(self.fallback(argv, message))
        self.assertIsNone(self.fallback(argv, "unknown option -H", code=0))

    def test_mandatory_machine_query_and_all_mutations_excluded(self):
        commands = [["nvme", "id-ctrl", "/dev/nvme999", "--output-format=json"],
                    ["smartctl", "--json=o", "-x", "/dev/nvme999n1"],
                    ["nvme", "format", "/dev/nvme999"], ["nvme", "sanitize", "/dev/nvme999"],
                    ["nvme", "reset", "/dev/nvme999"], ["nvme", "flush", "/dev/nvme999"],
                    ["nvme", "device-self-test", "/dev/nvme999", "-s", "1"],
                    ["sg_readcap", "--readonly", "/dev/sg999"],
                    ["nvme", "id-ctrl", "/dev/nvme999", "-H", "--force"],
                    ["nvme", "smart-log", "/dev/nvme999", "-n", "4294967296"],
                    ["nvme", "error-log", "/dev/nvme999", "-e", "999999"],
                    ["nvme", "id-ctrl", "/dev/nvme999;touch /tmp/wrong", "-H"]]
        for argv in commands:
            with self.subTest(argv=argv):
                message = "unknown option -H\nunknown command '%s'" % argv[1]
                self.assertIsNone(self.fallback(argv, message))


if __name__ == "__main__":
    unittest.main()
