"""Exercise the real discovery parser against a fabricated Linux device tree.

All /dev stat calls and /sys-/proc-paths used here are mapped explicitly to
fixtures. No device is opened and no host inventory command is run.
"""
import contextlib
import copy
import errno
import io
import json
import os
from pathlib import Path
import stat
import tempfile
import types
import unittest
from unittest import mock

from disktest_core import command_runner
from disktest_core import linux_discovery
from disktest_core import value_parsing
from disktest_core import storage_state
from disktest_core import models
from disktest_core import plan_model
from disktest_core import runtime_errors
from disktest_core import terminal_ui



class FixtureRunner(command_runner.Runner):
    def __init__(self, fixture):
        super().__init__(terminal_ui.UI("never", io.StringIO()))
        self.fixture = fixture
        self.simulated = True

    def available(self, command):
        return True

    def run(self, argv, **kwargs):
        self.history.append(list(argv))
        return self.capture_fixture(self.reply(argv))

    def capture_fixture(self, result):
        return self.command_finished(result, self.command_started(result.argv))

    def reply(self, argv):
        if argv[0] == "blockdev" and argv[1:4] == ["--getss", "--getpbsz", "--getsize64"]:
            # Independent kernel-ioctl observation, distinct from lsblk/SMART.
            values = getattr(self.fixture, "ioctl_geometry", None)
            if values is None:
                def kernel_value(relative):
                    path = self.fixture.base / relative
                    return path.read_text().strip() if path.exists() else "unavailable"
                sectors = kernel_value("size")
                values = [kernel_value("queue/logical_block_size"),
                          kernel_value("queue/physical_block_size"),
                          str(int(sectors) * 512) if sectors.isdecimal() else sectors]
            return models.CommandResult(argv, getattr(self.fixture, "ioctl_status", 0), "\n".join(map(str, values)) + "\n",
                                    truncated=getattr(self.fixture, "ioctl_truncated", False))
        if argv[0] == "lsblk":
            return models.CommandResult(argv, 0, json.dumps({"blockdevices": self.fixture.nodes}))
        if argv[0] == "wipefs":
            return models.CommandResult(argv, self.fixture.signature_status,
                                    json.dumps({"signatures": self.fixture.signatures.get(argv[-1], [])}))
        if argv[0] == "fuser":
            return models.CommandResult(argv, 0 if self.fixture.users else 1, self.fixture.users)
        if argv[0] == "smartctl":
            return models.CommandResult(argv, self.fixture.smart_status, json.dumps(self.fixture.smart))
        raise AssertionError("Unexpected command in discovery fixture: %r" % argv)


class LinuxFixture:
    def __init__(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="disktest-probe-")
        self.root = Path(self.temporary.name)
        self.base = self.root / "sys/devices/pci0000:00/0000:00:01.0/host0/target0:0:0/0:0:0:0/block/sdz"
        self.base.mkdir(parents=True)
        self.mapping = {"/sys/dev/block/240:0": str(self.base)}
        self.node_numbers = {"/dev/sdz": (240, 0)}
        self.regular_numbers = {}
        self.size = 64 * 2**20
        self.nodes = [{"name": "/dev/sdz", "kname": "/dev/sdz", "maj:min": "240:0", "type": "disk",
                       "size": self.size, "model": "Model A", "serial": "SNA", "vendor": "TEST", "rev": "1",
                       "tran": "sata", "rota": True, "ro": False, "log-sec": 512, "phy-sec": 4096,
                       "mountpoints": [None], "wwn": "0x5000000000000001", "pkname": None, "fstype": None}]
        self.signatures = {}
        self.signature_status = 0
        self.users = ""
        self.smart_status = 0
        self.smart = {"device": {"protocol": "ATA", "type": "ata"}, "model_name": "Model A",
                      "serial_number": "SNA", "vendor": "TEST", "rotation_rate": 7200,
                      "logical_block_size": 512, "physical_block_size": 4096,
                      "user_capacity": {"bytes": self.size}, "smart_status": {"passed": True},
                      "ata_smart_attributes": {"table": [{"id": 199, "raw": {"value": 0}}]},
                      "ata_smart_data": {"capabilities": {"self_tests_supported": True},
                                         "self_test": {"status": {"value": 0}}}}
        for name, value in (("dev", "240:0"), ("diskseq", "7"), ("size", str(self.size // 512)),
                            ("queue/zoned", "none"), ("queue/logical_block_size", "512"),
                            ("queue/physical_block_size", "4096"), ("device/type", "0")):
            self.write(self.base / name, value)
        (self.base / "holders").mkdir()
        self.write(self.root / "proc/swaps", "Filename Type Size Used Priority\n")
        self.write(self.root / "proc/7/ns/mnt", "fixture-namespace")
        self.write(self.root / "proc/7/mountinfo", "1 0 8:1 / / rw - ext4 /dev/host rw\n")
        self.runner = FixtureRunner(self)
        self.probe = linux_discovery.Probe(self.runner)
        self.original_realpath = os.path.realpath
        self.original_stat = os.stat
        self.stack = contextlib.ExitStack()

    @staticmethod
    def write(path, contents):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(contents)

    def path(self, *parts):
        candidate = Path(*parts)
        text = str(candidate)
        if text == "/sys" or text.startswith("/sys/") or text == "/proc" or text.startswith("/proc/"):
            return self.root / text.lstrip("/")
        return candidate

    def realpath(self, path, *args, **kwargs):
        text = str(path)
        if text in self.mapping:
            return self.mapping[text]
        if text in self.node_numbers:
            return text
        return self.original_realpath(path, *args, **kwargs)

    def stat(self, path, *args, **kwargs):
        text = str(path)
        if text in self.node_numbers:
            major, minor = self.node_numbers[text]
            return types.SimpleNamespace(st_mode=stat.S_IFBLK | 0o660, st_rdev=os.makedev(major, minor))
        if text in self.regular_numbers:
            major, minor = self.regular_numbers[text]
            return types.SimpleNamespace(st_mode=stat.S_IFREG | 0o600, st_dev=os.makedev(major, minor), st_rdev=0)
        if text.startswith("/dev/"):
            raise AssertionError("Fixture refused an unmapped device stat: " + text)
        return self.original_stat(path, *args, **kwargs)

    def add_partition(self, mounted=False, signature=None):
        child = copy.deepcopy(self.nodes[0])
        child.update(name="/dev/sdz1", kname="/dev/sdz1", **{"maj:min": "240:1", "type": "part",
                     "size": 32 * 2**20, "mountpoints": ["/mnt"] if mounted else [None], "pkname": "/dev/sdz"})
        self.nodes[0]["children"] = [child]
        childbase = self.base / "sdz1"
        (childbase / "holders").mkdir(parents=True)
        self.write(childbase / "start", "2048")
        self.write(childbase / "dev", "240:1")
        self.write(childbase / "partition", "1")
        self.mapping["/sys/dev/block/240:1"] = str(childbase)
        self.node_numbers["/dev/sdz1"] = (240, 1)
        if signature:
            self.signatures["/dev/sdz1"] = [{"type": signature}]

    def __enter__(self):
        for owner in (linux_discovery, value_parsing, storage_state):
            self.stack.enter_context(mock.patch.object(owner, "Path", side_effect=self.path))
        self.stack.enter_context(mock.patch.object(os.path, "realpath", side_effect=self.realpath))
        self.stack.enter_context(mock.patch.object(os, "stat", side_effect=self.stat))
        return self

    def __exit__(self, *args):
        self.stack.close()
        self.temporary.cleanup()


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
