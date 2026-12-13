"""Exercise the real discovery parser against a fabricated Linux device tree.

All /dev stat calls and /sys-/proc-paths used here are mapped explicitly to
fixtures. No device is opened and no host inventory command is run.
"""
import copy
import errno
import os
import unittest
from unittest import mock

from disktest import models
from disktest import plan_model
from disktest import runtime_errors
from support.linux_probe import LinuxFixture


class ProbeTests(unittest.TestCase):
    def test_complete_direct_disk_fixture_is_eligible(self):
        with LinuxFixture() as fixture:
            device = fixture.probe.discover("sdz")
            self.assertEqual(device.reasons, [])
            self.assertEqual(device.size, fixture.size)
            self.assertEqual(device.protocol, "ata")
            self.assertEqual(plan_model.derive_policy(device, models.Config(platform="generic-linux")).profile, "hdd")
            fixture.probe.revalidate(device)

    def test_independent_ioctl_geometry_rejects_disagreement_and_partial_output(self):
        variants = ([4096, 4096, 64 * 2 ** 20], [512, 8192, 64 * 2 ** 20],
                    [512, 4096, 64 * 2 ** 20 + 512], [512, 4096], [512, 4096, 64 * 2 ** 20, 0],
                    ['512.0', 4096, 64 * 2 ** 20], ['unknown', 4096, 64 * 2 ** 20])
        for values in variants:
            with self.subTest(values=values), LinuxFixture() as fixture:
                fixture.ioctl_geometry = values
                dev = fixture.probe.discover('sdz')
                self.assertFalse(dev.block_geometry['ioctl_verified'])
                self.assertTrue(any('ioctl' in reason for reason in dev.reasons))
                self.assertFalse(any(step.mutation for step in plan_model.build_plan(dev, models.Config())))
        for status, truncated in ((1, False), (0, True)):
            with self.subTest(status=status, truncated=truncated), LinuxFixture() as fixture:
                fixture.ioctl_status = status
                fixture.ioctl_truncated = truncated
                dev = fixture.probe.discover('sdz')
                self.assertFalse(dev.block_geometry['ioctl_verified'])
                self.assertTrue(dev.reasons)

    def test_synthetic_kernel_exposure_supports_1k_2k_and_8k_without_format_conversion(self):
        # This is a fabricated kernel capability, not a claim about this host's
        # SCSI driver or actual 8K logical disks.
        for sector in (1024, 2048, 8192):
            with self.subTest(sector=sector), LinuxFixture() as fixture:
                fixture.nodes[0]['log-sec'] = fixture.nodes[0]['phy-sec'] = sector
                fixture.smart['logical_block_size'] = fixture.smart['physical_block_size'] = sector
                fixture.write(fixture.base / 'queue/logical_block_size', str(sector))
                fixture.write(fixture.base / 'queue/physical_block_size', str(sector))
                dev = fixture.probe.discover('sdz')
                self.assertEqual(dev.reasons, [])
                self.assertTrue(dev.block_geometry['ioctl_verified'])
                self.assertEqual(dev.logical, sector)
                self.assertEqual(dev.native_capacity['logical'], sector)
                self.assertEqual(plan_model.derive_policy(dev, models.Config()).profile, 'hdd')

    def test_inactive_pool_member_signatures_block_mutations_and_retain_reads(self):
        for kind in ("LVM2_member", "linux_raid_member", "zfs_member", "btrfs", "crypto_LUKS"):
            for on_child in (False, True):
                with self.subTest(kind=kind, on_child=on_child), LinuxFixture() as fixture:
                    if on_child:
                        fixture.add_partition(signature=kind)
                    else:
                        fixture.signatures["/dev/sdz"] = [{"type": kind}]
                    device = fixture.probe.discover("sdz")
                    config = models.Config(platform="generic-linux", profile="hdd")
                    plan = plan_model.build_plan(device, config)
                    self.assertIn("read", {step.key for step in plan})
                    self.assertFalse(any(step.mutation for step in plan))
                    self.assertIn("zero", plan_model.plan_requirements(device, config))
                    self.assertTrue(device.storage_signatures)

    def test_mount_in_other_visible_namespace_is_a_hold(self):
        with LinuxFixture() as fixture:
            fixture.write(fixture.root / "proc/8/ns/mnt", "other-namespace")
            fixture.write(fixture.root / "proc/8/mountinfo", "42 1 240:0 / /mnt rw - ext4 /dev/sdz rw\n")
            device = fixture.probe.discover("sdz")
            self.assertTrue(any("process namespace 8" in item for item in device.reasons))

    def test_btrfs_secondary_member_is_found_even_when_lsblk_mountpoints_empty(self):
        with LinuxFixture() as fixture:
            fixture.write(fixture.root / "sys/fs/btrfs/UUID/devices/sdz/dev", "240:0")
            device = fixture.probe.discover("sdz")
            self.assertTrue(any("mounted Btrfs" in item for item in device.reasons))

    def test_missing_or_conflicting_geometry_is_a_hold(self):
        for change in ("missing-diskseq", "wrong-capacity", "float-capacity", "missing-mounts", "wrong-rotation"):
            with self.subTest(change=change), LinuxFixture() as fixture:
                if change == "missing-diskseq":
                    (fixture.base / "diskseq").unlink()
                elif change == "wrong-capacity":
                    fixture.smart["user_capacity"]["bytes"] += 512
                elif change == "float-capacity":
                    fixture.nodes[0]["size"] += 0.5
                elif change == "missing-mounts":
                    fixture.nodes[0].pop("mountpoints")
                elif change == "wrong-rotation":
                    fixture.smart["rotation_rate"] = 0
                device = fixture.probe.discover("sdz")
                self.assertTrue(device.reasons)
                self.assertEqual(plan_model.derive_policy(device, models.Config(platform="generic-linux")).profile, "inventory")

    def test_serial_mismatch_is_not_accepted_as_user_override(self):
        with LinuxFixture() as fixture:
            fixture.smart["serial_number"] = "REPLACEMENT"
            device = fixture.probe.discover("sdz")
            self.assertTrue(any("serial disagree" in item for item in device.reasons))
            self.assertEqual(plan_model.derive_policy(device, models.Config(platform="generic-linux", expect_serial="REPLACEMENT")).profile, "inventory")

    def test_live_identity_or_instance_change_invalidates_binding(self):
        for change in ("serial", "diskseq"):
            with self.subTest(change=change), LinuxFixture() as fixture:
                first = fixture.probe.discover("sdz")
                if change == "serial":
                    fixture.smart["serial_number"] = "REPLACEMENT"
                    fixture.nodes[0]["serial"] = "REPLACEMENT"
                else:
                    fixture.write(fixture.base / "diskseq", "8")
                with self.assertRaises(runtime_errors.CheckError):
                    fixture.probe.revalidate(first)

    def test_other_process_user_blocks_gate(self):
        with LinuxFixture() as fixture:
            device = fixture.probe.discover("sdz")
            fixture.users = "99999999"
            with self.assertRaises(runtime_errors.CheckError):
                fixture.probe.revalidate(device)

    def test_signature_command_failure_does_not_mean_blank_disk(self):
        with LinuxFixture() as fixture:
            fixture.signature_status = 1
            device = fixture.probe.discover("sdz")
            self.assertTrue(any("signature probe failed" in item.message for item in device.admission_findings))
            self.assertIn("read", {step.key for step in plan_model.build_plan(device, models.Config())})
            self.assertFalse(any(step.mutation for step in plan_model.build_plan(device, models.Config())))

    def test_active_swapfile_backing_partition_blocks_use_even_without_mountpoint(self):
        with LinuxFixture() as fixture:
            fixture.add_partition()
            fixture.regular_numbers["/fixture-swapfile"] = (240, 1)
            fixture.write(fixture.root / "proc/swaps", "Filename Type Size Used Priority\n/fixture-swapfile file 1024 0 -2\n")
            device = fixture.probe.discover("sdz")
            self.assertTrue(any("swap" in item.lower() for item in device.reasons), device.reasons)
            self.assertEqual(plan_model.derive_policy(device, models.Config(platform="generic-linux", profile="hdd")).profile, "inventory")

    def test_kernel_exclusive_claim_busy_blocks_workload(self):
        with LinuxFixture() as fixture:
            device = fixture.probe.discover("sdz")
            fixture.runner.simulated = False  # Still uses FixtureRunner.run; no native commands execute.
            # Keep this legacy EBUSY fixture synchronous and completely modeled;
            # real helper boundaries are exercised in test_enterprise_071.
            with mock.patch.object(fixture.runner, "local_io", create=True,
                                   side_effect=lambda label, callback, **kwargs: callback()), \
                    mock.patch.object(os, "open", side_effect=OSError(errno.EBUSY, "Fixture kernel claim")):
                with self.assertRaises(runtime_errors.CheckError):
                    fixture.probe.revalidate(device)

    def test_sysfs_partition_missing_from_lsblk_is_not_a_free_whole_disk(self):
        with LinuxFixture() as fixture:
            fixture.add_partition()
            fixture.nodes[0].pop("children")
            device = fixture.probe.discover("sdz")
            self.assertEqual(plan_model.derive_policy(device, models.Config(platform="generic-linux", profile="hdd")).profile, "inventory", device)

    def test_partition_node_wrong_parent_is_rejected(self):
        with LinuxFixture() as fixture:
            fixture.add_partition()
            fixture.mapping["/sys/dev/block/240:1"] = str(fixture.base.parent / "otherdisk/sdz1")
            device = fixture.probe.discover("sdz")
            self.assertTrue(any("does not belong" in item for item in device.reasons))

    def test_fabric_transport_requires_external_ownership(self):
        with LinuxFixture() as fixture:
            fixture.nodes[0]["tran"] = "fc"
            device = fixture.probe.discover("sdz")
            self.assertTrue(any("fabric topology" in item for item in device.reasons))

    def test_alias_path_cannot_create_independent_physical_job(self):
        with LinuxFixture() as fixture:
            alternate = copy.deepcopy(fixture.nodes[0])
            alternate.update(name="/dev/sdy", kname="/dev/sdy", **{"maj:min": "240:16"})
            fixture.nodes.append(alternate)
            device = fixture.probe.discover("sdz")
            self.assertEqual(device.aliases, ["/dev/sdy"])
            self.assertEqual(plan_model.derive_policy(device, models.Config(platform="generic-linux")).profile, "inventory")


if __name__ == "__main__":
    unittest.main()
