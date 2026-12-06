"""Native block counts must agree with bytes before discovery or fresh binding.

LinuxFixture maps every device/sysfs/proc lookup to fabricated data and rejects
unqueued commands. These tests never execute a storage utility or open a device.
"""
import copy
import subprocess
import unittest
from unittest import mock

from disktest_core import disk_health
from disktest_core import models
from disktest_core import plan_model
from disktest_core import runtime_errors

from test_probe import LinuxFixture
from test_recovery_06 import parsed, scsi
from test_smart_recovery_051 import evidence as ata_evidence


INVALID_COUNTS = (None, False, True, 0, -1, "131072", 131072.0, [], {}, 2 ** 64)


class NativeCapacityTests(unittest.TestCase):
    def setUp(self):
        self.no_process = mock.patch.object(subprocess, "Popen", side_effect=AssertionError(
            "Native processes are forbidden in this closed-fake capacity test"))
        self.no_process.start()
        self.addCleanup(self.no_process.stop)

    def assert_discovery_held(self, fixture):
        source = copy.deepcopy(fixture.smart)
        device = fixture.probe.discover("sdz")
        self.assertTrue(any("capacity" in reason.lower() or "block count" in reason.lower()
                            for reason in device.reasons), device.reasons)
        plan = plan_model.build_plan(device, models.Config(platform="generic-linux"))
        self.assertFalse(any(step.mutation or step.effect in ("read", "self-test") for step in plan))
        self.assertEqual(fixture.smart, source)
        return device

    def test_initial_discovery_rejects_present_malformed_block_counts(self):
        for value in INVALID_COUNTS:
            with self.subTest(value=value), LinuxFixture() as fixture:
                fixture.smart["user_capacity"]["blocks"] = value
                self.assert_discovery_held(fixture)

    def test_initial_discovery_rejects_inconsistent_count_without_changing_geometry(self):
        for delta in (-1, 1):
            with self.subTest(delta=delta), LinuxFixture() as fixture:
                fixture.smart["user_capacity"]["blocks"] = fixture.size // 512 + delta
                device = self.assert_discovery_held(fixture)
                self.assertEqual((device.logical, device.size), (512, fixture.size))
                self.assertEqual(device.native_capacity["size"], fixture.size)

    def test_reported_count_requires_its_own_exact_logical_size_and_byte_capacity(self):
        for missing in ("logical_block_size", "bytes"):
            with self.subTest(missing=missing), LinuxFixture() as fixture:
                fixture.smart["user_capacity"]["blocks"] = fixture.size // 512
                if missing == "bytes":
                    del fixture.smart["user_capacity"]["bytes"]
                else:
                    del fixture.smart[missing]
                self.assert_discovery_held(fixture)

    def test_fresh_query_cannot_bypass_malformed_or_inconsistent_count(self):
        with LinuxFixture() as fixture:
            fixture.smart["user_capacity"]["blocks"] = fixture.size // 512
            device = fixture.probe.discover("sdz")
            for value in INVALID_COUNTS + (1, fixture.size // 512 - 1, fixture.size // 512 + 1):
                with self.subTest(value=value):
                    current = copy.deepcopy(fixture.smart)
                    current["user_capacity"]["blocks"] = value
                    original = copy.deepcopy(current)
                    with self.assertRaises(runtime_errors.CheckError):
                        disk_health.validate_smart_binding(device, current)
                    self.assertEqual(current, original)

    def test_fresh_query_count_cannot_borrow_missing_geometry_from_approved_device(self):
        with LinuxFixture() as fixture:
            fixture.smart["user_capacity"]["blocks"] = fixture.size // 512
            device = fixture.probe.discover("sdz")
            for missing in ("logical_block_size", "bytes"):
                with self.subTest(missing=missing):
                    current = copy.deepcopy(fixture.smart)
                    if missing == "bytes":
                        del current["user_capacity"]["bytes"]
                    else:
                        del current[missing]
                    with self.assertRaises(runtime_errors.CheckError):
                        disk_health.validate_smart_binding(device, current)

    def test_missing_optional_count_and_consistent_count_remain_eligible(self):
        for include_count in (False, True):
            with self.subTest(include_count=include_count), LinuxFixture() as fixture:
                if include_count:
                    fixture.smart["user_capacity"]["blocks"] = fixture.size // 512
                original = copy.deepcopy(fixture.smart)
                device = fixture.probe.discover("sdz")
                self.assertEqual(device.reasons, [])
                self.assertIn("zero", {step.key for step in plan_model.build_plan(device, models.Config())})
                disk_health.validate_smart_binding(device, fixture.smart)
                self.assertEqual(fixture.smart, original)

    def test_exact_maximum_aligned_capacity_is_valid_but_next_block_is_not(self):
        for logical in (512, 4096, 8192):
            for exceeds in (False, True):
                with self.subTest(logical=logical, exceeds=exceeds):
                    count = (2 ** 63 - 1) // logical + int(exceeds)
                    size = count * logical
                    device = models.Device("/dev/NOT-OPENED", serial="SYNTHETIC-CAPACITY",
                                           protocol="scsi", logical=logical, size=size)
                    obj = {"device": {"protocol": "SCSI"}, "serial_number": device.serial,
                           "logical_block_size": logical,
                           "user_capacity": {"bytes": size, "blocks": count}}
                    original = copy.deepcopy(obj)
                    if exceeds:
                        with self.assertRaises(runtime_errors.CheckError):
                            disk_health.validate_smart_binding(device, obj)
                    else:
                        disk_health.validate_smart_binding(device, obj)
                    self.assertEqual(obj, original)

    def test_scsi_fallback_does_not_treat_explicit_null_count_as_absent(self):
        original, current = parsed(scsi()), parsed(scsi())
        self.assertEqual(disk_health.scsi_core_evidence_error(original, current), "")
        for index in (0, 1):
            with self.subTest(sample=index):
                samples = [copy.deepcopy(original), copy.deepcopy(current)]
                samples[index]["user_capacity"]["blocks"] = None
                self.assertTrue(disk_health.scsi_core_evidence_error(*samples))

    def test_ata_fallback_cannot_clear_a_count_conflict_in_either_observation(self):
        for index in (0, 1):
            for value in (None, True, 1, 131073):
                with self.subTest(sample=index, value=value):
                    samples = [ata_evidence(), ata_evidence()]
                    samples[index]["user_capacity"]["blocks"] = value
                    self.assertTrue(disk_health.core_smart_evidence_error(*samples))

    def test_fallbacks_allow_absent_optional_count_with_matching_byte_geometry(self):
        for protocol in ("ata", "scsi"):
            for index in (0, 1):
                with self.subTest(protocol=protocol, sample=index):
                    samples = [ata_evidence(), ata_evidence()] if protocol == "ata" else [parsed(scsi()), parsed(scsi())]
                    samples[index]["user_capacity"].pop("blocks", None)
                    check = disk_health.core_smart_evidence_error if protocol == "ata" else disk_health.scsi_core_evidence_error
                    self.assertEqual(check(*samples), "")

    def test_pi_metadata_is_not_added_to_logical_data_capacity(self):
        device = models.Device("/dev/NOT-OPENED", serial="SYNTHETIC-PI-CAPACITY",
                               protocol="scsi", logical=4096, size=4096 * 100)
        obj = {"device": {"protocol": "SCSI"}, "serial_number": device.serial,
               "logical_block_size": 4096, "user_capacity": {"bytes": 409600, "blocks": 100},
               "scsi_protection_type": 2, "scsi_protection_interval_bytes_per_lb": 8}
        device.protection = disk_health.protection_observation(obj)
        disk_health.validate_smart_binding(device, obj)
        original = copy.deepcopy(obj)
        disk_health.reconcile_native_geometry(device, obj)
        self.assertEqual(device.reasons, [])
        self.assertEqual(device.size, 409600)
        self.assertEqual(obj, original)

    def test_zero_host_capacity_stays_diagnostic_with_consistent_native_geometry(self):
        with LinuxFixture() as fixture:
            fixture.nodes[0]["size"] = 0
            fixture.write(fixture.base / "size", "0")
            fixture.smart["logical_block_size"] = 520
            fixture.smart["user_capacity"] = {"bytes": 520 * 1024, "blocks": 1024}
            device = fixture.probe.discover("sdz")
            self.assertEqual(device.block_geometry["size"], 0)
            self.assertEqual(device.native_capacity["size"], 520 * 1024)
            self.assertEqual(device.native_capacity["logical"], 520)
            self.assertTrue(disk_health.block_geometry_reason(device))
            self.assertEqual({step.key for step in plan_model.build_plan(device, models.Config())},
                             {"inventory", "post"})


if __name__ == "__main__":
    unittest.main()
