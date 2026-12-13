"""PI is reported separately from Linux logical geometry and test coverage."""
import copy
import unittest

from disktest import disk_health

from support.field_capture import capture


class ProtectionObservationTests(unittest.TestCase):
    def test_captured_type2_4kn_has_eight_separate_metadata_bytes(self):
        obj = capture("scsi_hdd_pi")
        info = disk_health.protection_observation(obj)
        self.assertEqual(info["type"], 2)
        self.assertEqual(info["bytes_per_logical_block"], 8)
        self.assertEqual(obj["logical_block_size"], 4096)
        self.assertEqual(info["issues"], [])
        text = "\n".join(disk_health.protection_lines(info))
        self.assertIn("separate from logical", text)
        self.assertIn("verification is not established", text)
        self.assertNotIn("4104", text)

    def test_missing_pi_is_unreported_not_disabled_or_passed(self):
        info = disk_health.protection_observation({})
        self.assertIsNone(info["type"])
        self.assertIsNone(info["bytes_per_logical_block"])
        self.assertEqual(info["kernel"], {})
        self.assertEqual(info["issues"], [])
        self.assertEqual(disk_health.protection_lines(info), [])

    def test_all_supported_pi_types_and_reported_disabled_state(self):
        for kind in range(4):
            with self.subTest(kind=kind):
                info = disk_health.protection_observation({"scsi_protection_type": kind,
                                                  "scsi_protection_interval_bytes_per_lb": 8 if kind else 0})
                self.assertEqual(info["type"], kind)
                self.assertEqual(info["issues"], [])

    def test_malformed_smart_type_and_length_never_coerce_to_valid_values(self):
        for value in (True, False, "2", 2.0, None, -1, 4, [], {}):
            with self.subTest(value=value):
                info = disk_health.protection_observation({"scsi_protection_type": value})
                self.assertIsNone(info["type"])
                self.assertTrue(info["issues"])
        for value in (True, "8", 8.0, None, -1, 2 ** 32, [], {}):
            with self.subTest(length=value):
                info = disk_health.protection_observation({"scsi_protection_interval_bytes_per_lb": value})
                self.assertIsNone(info["bytes_per_logical_block"])
                self.assertTrue(info["issues"])

    def test_contradictory_type_and_length_remain_visible(self):
        for kind, length in ((0, 8), (1, 0), (2, 0), (3, 0)):
            info = disk_health.protection_observation({"scsi_protection_type": kind,
                                              "scsi_protection_interval_bytes_per_lb": length})
            self.assertTrue(any("disagree" in issue for issue in info["issues"]))

    def test_kernel_integrity_controls_and_units_remain_separate(self):
        kernel = {"format": "T10-DIF-TYPE2-CRC\n", "device_is_integrity_capable": "1\n",
                  "protection_interval_bytes": "4096\n", "tag_size": "2\n",
                  "read_verify": "1\n", "write_generate": "0\n"}
        original = copy.deepcopy(kernel)
        info = disk_health.protection_observation(capture("scsi_hdd_pi"), kernel)
        self.assertEqual(info["kernel"], {"format": "T10-DIF-TYPE2-CRC", "device_is_integrity_capable": 1,
                                          "protection_interval_bytes": 4096, "tag_size": 2,
                                          "read_verify": 1, "write_generate": 0})
        self.assertEqual(info["bytes_per_logical_block"], 8)
        self.assertEqual(info["issues"], [])
        self.assertEqual(kernel, original)

    def test_kernel_format_does_not_invent_missing_device_pi_type(self):
        info = disk_health.protection_observation({}, {"format": "T10-DIF-TYPE1-CRC"})
        self.assertIsNone(info["type"])
        self.assertIsNone(info["bytes_per_logical_block"])
        self.assertIn("verification is not established", "\n".join(disk_health.protection_lines(info)))

    def test_kernel_unknown_missing_none_and_nop_are_distinct(self):
        self.assertEqual(disk_health.protection_observation({}, None)["kernel"], {})
        for profile in ("none", "nop"):
            info = disk_health.protection_observation({}, {"format": profile})
            self.assertEqual(info["kernel"]["format"], profile)
            self.assertEqual(info["issues"], [])
            self.assertIsNone(info["type"])

    def test_invalid_kernel_fields_are_reported_without_control_injection(self):
        cases = [("format", "\x1b[31mT10-DIF"), ("format", "x" * 129),
                 ("format", ""), ("format", 1), ("read_verify", "2"),
                 ("write_generate", "true"), ("tag_size", "-1"),
                 ("protection_interval_bytes", "4096 4096"),
                 ("device_is_integrity_capable", "１"), ("tag_size", "9" * 128)]
        for name, value in cases:
            with self.subTest(name=name, value=value):
                info = disk_health.protection_observation({}, {name: value})
                self.assertNotIn(name, info["kernel"])
                self.assertTrue(info["issues"])
                self.assertNotIn("\x1b", "\n".join(disk_health.protection_lines(info)))

    def test_nonobject_sources_are_reported_without_exception(self):
        for source in (None, [], "text", 1):
            self.assertTrue(disk_health.protection_observation(source)["issues"])
        for source in ([], "text", 1):
            self.assertTrue(disk_health.protection_observation({}, source)["issues"])


if __name__ == "__main__":
    unittest.main()
