"""0.8 scoped admission and explicit layout exceptions; every target is synthetic.

No native disk is opened. Probe cases use the existing closed LinuxFixture;
ioctl cases replace every OS descriptor/IO primitive before calling the helper.
"""
import copy
import dataclasses
import io
import json
import math
import os
from pathlib import Path
import stat
import struct
import tempfile
import types
import unittest
from unittest import mock

import fcntl
import time
from disktest_core import admission
from disktest_core import admission_codes
from disktest_core import constants
from disktest_core import disk_health
from disktest_core import models
from disktest_core import plan_model
from disktest_core import runtime_errors
from disktest_core import settings as settings_module

from test_probe import LinuxFixture
from test_plan_07 import fixture


def chosen(device, config=None):
    return {step.key for step in plan_model.build_plan(device, config or models.Config())}


def inactive_device(kind="lvm2_member"):
    device = fixture()
    device.storage_signatures = [{"type": kind, "path": device.path, "source": "synthetic fixture"}]
    return device


class ScopedAdmissionTests(unittest.TestCase):
    def test_old_lsblk_mountpoint_json_falls_back_once_without_losing_fabric_scope(self):
        for transport in ("sata", "fc"):
            with self.subTest(transport=transport), LinuxFixture() as fx:
                original = fx.runner.run
                calls = []
                def response(argv, **kwargs):
                    if argv[0] != "lsblk": return original(argv, **kwargs)
                    calls.append(argv)
                    if len(calls) == 1:
                        return models.CommandResult(argv, 1, stderr="lsblk: unknown column: MOUNTPOINTS\n")
                    node = dict(fx.nodes[0])
                    node.pop("mountpoints")
                    node.update(mountpoint=None, tran=transport)
                    for key in ("wwn", "vendor", "rev", "rota", "fstype", "pkname"): node.pop(key, None)
                    return models.CommandResult(argv, 0, json.dumps({"blockdevices": [node]}))
                fx.runner.run = response
                device = fx.probe.discover("sdz")
                self.assertEqual(len(calls), 2)
                self.assertEqual(device.transport, transport)
                if transport == "fc": self.assertEqual(chosen(device), {"inventory", "post"})
                else: self.assertIn("zero", chosen(device))

    def test_old_lsblk_missing_mountpoint_value_is_not_assumed_unmounted(self):
        with LinuxFixture() as fx:
            original = fx.runner.run
            calls = []
            def response(argv, **kwargs):
                if argv[0] != "lsblk": return original(argv, **kwargs)
                calls.append(argv)
                if len(calls) == 1: return models.CommandResult(argv, 1, stderr="unknown column: MOUNTPOINTS")
                node = dict(fx.nodes[0]); node.pop("mountpoints")
                return models.CommandResult(argv, 0, json.dumps({"blockdevices": [node]}))
            fx.runner.run = response
            device = fx.probe.discover("sdz")
            self.assertEqual(chosen(device), {"inventory", "post"})

    def test_lsblk_generic_failure_never_triggers_option_guessing(self):
        with LinuxFixture() as fx:
            original = fx.runner.run
            calls = []
            def response(argv, **kwargs):
                if argv[0] == "lsblk":
                    calls.append(argv)
                    return models.CommandResult(argv, 1, stderr="Input/output error")
                return original(argv, **kwargs)
            fx.runner.run = response
            with self.assertRaises(runtime_errors.CheckError): fx.probe.discover("sdz")
            self.assertEqual(len(calls), 1)

    def test_unknown_rotation_reaches_read_fallback_after_real_discovery(self):
        with LinuxFixture() as fx:
            fx.nodes[0]["rota"] = None
            fx.smart.pop("rotation_rate")
            device = fx.probe.discover("sdz")
            self.assertEqual(device.media, "unknown")
            self.assertFalse(device.reasons)
            self.assertIn("read", chosen(device))
            self.assertFalse(any(s.mutation for s in plan_model.build_plan(device, models.Config())))

    def test_native_rotation_recovers_missing_kernel_classification(self):
        with LinuxFixture() as fx:
            fx.nodes[0]["rota"] = None
            device = fx.probe.discover("sdz")
            self.assertEqual(device.media, "hdd")
            self.assertIn("zero", chosen(device))
            self.assertFalse(device.reasons)

    def test_unrelated_loaded_zfs_module_is_not_target_membership(self):
        with LinuxFixture() as fx:
            (fx.root / "sys/module/zfs").mkdir(parents=True)
            device = fx.probe.discover("sdz")
            self.assertIn("zero", chosen(device))
            self.assertFalse(device.reasons)
            self.assertFalse(any(argv[0] == "zpool" for argv in fx.runner.history))

    def test_inactive_members_on_disk_and_child_retain_safe_read(self):
        for kind in ("LVM2_member", "linux_raid_member", "zfs_member", "btrfs", "crypto_LUKS", "BitLocker"):
            for child in (False, True):
                with self.subTest(kind=kind, child=child), LinuxFixture() as fx:
                    if child:
                        fx.add_partition(signature=kind)
                    else:
                        fx.signatures["/dev/sdz"] = [{"type": kind}]
                    device = fx.probe.discover("sdz")
                    plan = plan_model.build_plan(device, models.Config())
                    self.assertIn("read", {step.key for step in plan})
                    self.assertFalse(any(step.mutation for step in plan))
                    self.assertIn("zero", plan_model.plan_requirements(device, models.Config()))

    def test_encrypted_layout_is_never_a_generic_waiver(self):
        for kind in ("crypto_luks", "bitlocker", "bitlocker_volume"):
            device = inactive_device(kind)
            config = models.Config(yes=True, allow_destructive=True)
            self.assertEqual(admission.exception_candidates(device, config), [])
            self.assertFalse(any(step.mutation for step in plan_model.build_plan(device, config)))
            with self.assertRaises(runtime_errors.CheckError):
                admission.grant_exception(device, config, "H-INACTIVE-LAYOUT", "QO-1", "erase",
                                   True, device.serial + " QO-1")

    def test_missing_signature_program_scopes_to_mutations(self):
        with LinuxFixture() as fx:
            fx.runner.available = lambda name: name != "wipefs"
            device = fx.probe.discover("sdz")
            self.assertIn("read", chosen(device))
            self.assertFalse(any(step.mutation for step in plan_model.build_plan(device, models.Config())))
            self.assertTrue(any(f.code == "H-SIGNATURE-PROBE" for f in device.admission_findings))

    def test_signature_failure_and_malformed_signature_do_not_mean_blank(self):
        with LinuxFixture() as fx:
            fx.signature_status = 1
            device = fx.probe.discover("sdz")
            self.assertIn("read", chosen(device))
            self.assertFalse(any(step.mutation for step in plan_model.build_plan(device, models.Config())))
            self.assertEqual(admission.exception_candidates(device, models.Config()), [])

    def test_target_zfs_member_requires_actual_membership_proof(self):
        with LinuxFixture() as fx:
            (fx.root / "sys/module/zfs").mkdir(parents=True)
            fx.signatures["/dev/sdz"] = [{"type": "zfs_member"}]
            fx.runner.available = lambda name: name != "zpool"
            device = fx.probe.discover("sdz")
            self.assertEqual(chosen(device), {"inventory", "post"})
            self.assertEqual(admission.exception_candidates(device, models.Config()), [])

    def test_current_zfs_target_is_held_but_other_pool_is_not(self):
        for number in ((240, 0), (240, 16)):
            with self.subTest(number=number), LinuxFixture() as fx:
                (fx.root / "sys/module/zfs").mkdir(parents=True)
                fx.signatures["/dev/sdz"] = [{"type": "zfs_member"}]
                fx.node_numbers["/dev/zfs-path"] = number
                original = fx.runner.run
                fx.runner.run = lambda argv, **kw: models.CommandResult(argv, 0, "  pool: test\n    /dev/zfs-path ONLINE 0 0 0\n") if argv[0] == "zpool" else original(argv, **kw)
                device = fx.probe.discover("sdz")
                if number == (240, 0):
                    self.assertEqual(chosen(device), {"inventory", "post"})
                else:
                    self.assertIn("read", chosen(device))
                    self.assertEqual(len(admission.exception_candidates(device, models.Config())), 1)

    def test_no_pools_statement_is_auditable_but_empty_output_is_not(self):
        for output, error, permitted in (("", "no pools available\n", True), ("", "", False)):
            with self.subTest(permitted=permitted), LinuxFixture() as fx:
                (fx.root / "sys/module/zfs").mkdir(parents=True)
                fx.signatures["/dev/sdz"] = [{"type": "zfs_member"}]
                original = fx.runner.run
                fx.runner.run = lambda argv, **kw: models.CommandResult(argv, 0, output, error) if argv[0] == "zpool" else original(argv, **kw)
                device = fx.probe.discover("sdz")
                self.assertEqual("read" in chosen(device), permitted)

    def test_missing_health_keeps_read_and_original_requirements_open(self):
        with LinuxFixture() as fx:
            fx.smart.pop("smart_status")
            device = fx.probe.discover("sdz")
            policy = plan_model.derive_policy(device, models.Config())
            self.assertIn("read", chosen(device))
            self.assertFalse(any(step.mutation for step in plan_model.build_plan(device, models.Config())))
            self.assertTrue(policy.acceptance_gaps)
            self.assertIn("zero", policy.required_keys)
            fx.probe.revalidate(device)

    def test_unknown_unclassified_reason_remains_a_hard_hold(self):
        device = fixture()
        device.reasons = ["An unfamiliar ownership inconsistency"]
        self.assertEqual(chosen(device), {"inventory", "post"})
        self.assertTrue(plan_model.operation_gate_reasons(device, models.Config(), "read"))

    def test_mount_swap_alias_and_fabric_are_not_soft_policy(self):
        devices = [dataclasses.replace(fixture(), mounts=["/mnt"]),
                   dataclasses.replace(fixture(), holders=["dm-0"]),
                   dataclasses.replace(fixture(), aliases=["/dev/alternate"]),
                   dataclasses.replace(fixture(), reasons=["Target or child is active swap"]),
                   dataclasses.replace(fixture(), reasons=["Shared/virtual/fabric topology requires a dedicated external ownership procedure"])]
        for device in devices:
            device.storage_signatures = inactive_device().storage_signatures
            self.assertEqual(chosen(device), {"inventory", "post"})
            self.assertEqual(admission.exception_candidates(device, models.Config()), [])

    def test_bad_geometry_is_not_overrideable(self):
        for changes in ({"size": 0}, {"logical": 520}, {"logical": 4116}, {"serial": "", "wwn": ""}):
            device = dataclasses.replace(inactive_device(), **changes)
            self.assertEqual(chosen(device), {"inventory", "post"})
            self.assertEqual(admission.exception_candidates(device, models.Config()), [])

    def test_tool_limitations_do_not_delete_requirements(self):
        device, config = fixture(), models.Config()
        tools = plan_model.required_tools(device, config, "hdd")
        config.tool_snapshot = {name: name not in ("blockdev", "wipefs", "fio") for name in tools}
        plan = plan_model.build_plan(device, config)
        self.assertIn("read", {s.key for s in plan})
        self.assertFalse(any(s.mutation for s in plan))
        self.assertTrue({"front", "prepare", "zero"} <= plan_model.plan_requirements(device, config))
        self.assertFalse({"blockdev", "wipefs", "fio", "fuser"} & plan_model.required_tools(device, config, "hdd"))

    def test_unsupported_selftest_does_not_erase_explicit_site_requirement(self):
        device = dataclasses.replace(fixture(), selftest_supported=False)
        config = models.Config(policy_data={"rules": [{"id": "long", "match": {},
            "effect": {"require_self_tests": ["long"]}, "reason": "synthetic", "sources": ["project"]}]})
        self.assertIn("long", plan_model.plan_requirements(device, config))
        self.assertNotIn("long", chosen(device, config))

    def test_security_locked_and_unresolved_are_different_scopes(self):
        device = fixture()
        device.admission_findings = [admission_codes.finding("H-SECURITY-EVIDENCE", "Unresolved observed security state")]
        self.assertIn("read", chosen(device))
        self.assertFalse(any(step.mutation for step in plan_model.build_plan(device, models.Config())))
        device.admission_findings = [admission_codes.finding("H-SECURITY-LOCKED", "Locked observed ATA security")]
        self.assertEqual(chosen(device), {"inventory", "post"})

    def test_unclassified_prose_cannot_relax_an_admission_hold(self):
        device = fixture()
        device.reasons = ["Security configuration unresolved: contradictory enabled state"]
        self.assertEqual(chosen(device), {"inventory", "post"})
        self.assertTrue(all(f.hard for f in admission.admission_findings(device)))
        device.reasons = []
        device.admission_findings = [admission_codes.finding("H-SECURITY-EVIDENCE", "A separately typed fact")]
        self.assertIn("read", chosen(device))

    def test_pi_integrity_settings_bind_identity(self):
        device = fixture(logical=4096)
        device.protection = {"type": 2, "bytes_per_logical_block": 8,
                             "kernel": {"format": "T10-DIF-TYPE2-IP", "write_generate": 1}}
        original = device.identity()
        device.protection["kernel"]["write_generate"] = 0
        self.assertNotEqual(original, device.identity())

    def test_server_destination_records_acceptance_without_disabling_local_work(self):
        config = models.Config(platform="dell-poweredge", job_check="yes")
        policy = plan_model.derive_policy(fixture(), config)
        self.assertIn("zero", chosen(fixture(), config))
        self.assertTrue(policy.acceptance_gaps)

    def test_array_and_explicit_site_routes_remain_restricted(self):
        for platform in ("emc-vnx2", "sun-solaris", "dell-equallogic", "ibm-san-v", "netapp"):
            expected = {"baseline", "read", "post"} if platform in ("emc-vnx2", "sun-solaris") else {"inventory", "post"}
            self.assertEqual(chosen(fixture(), models.Config(platform=platform, job_check="yes")), expected)
        config = models.Config(policy_data={"rules": [{"id": "special", "match": {},
            "effect": {"route_to": "dell-poweredge"}, "reason": "controlled station only", "sources": ["project"]}]})
        self.assertEqual(chosen(fixture(), config), {"inventory", "post"})

    def test_current_operation_boundary_obeys_scoped_block(self):
        device = inactive_device("crypto_luks")
        self.assertEqual(plan_model.operation_gate_reasons(device, models.Config(), "read"), [])
        self.assertTrue(plan_model.operation_gate_reasons(device, models.Config(), "zero"))
        self.assertEqual(plan_model.operation_gate_reasons(device, models.Config(), "baseline"), [])

    def test_transient_opener_rechecks_but_persistent_opener_is_held(self):
        for transient in (True, False):
            with self.subTest(transient=transient), LinuxFixture() as fx:
                device = fx.probe.discover("sdz")
                original = fx.runner.run
                seen = []
                def response(argv, **kwargs):
                    if argv[0] == "fuser":
                        seen.append(1)
                        busy = not transient or len(seen) == 1
                        return models.CommandResult(argv, 0 if busy else 1, "99999999" if busy else "")
                    return original(argv, **kwargs)
                fx.runner.run = response
                if transient:
                    fx.probe.revalidate(device)
                    self.assertEqual(len(seen), 2)
                else:
                    with self.assertRaises(runtime_errors.CheckError):
                        fx.probe.revalidate(device)
                    self.assertEqual(len(seen), 3)


class BoundedExceptionTests(unittest.TestCase):
    def grant(self, device, config, now=1000):
        return admission.grant_exception(device, config, "H-INACTIVE-LAYOUT", "QO-42", "Owner authorized erasure of obsolete member metadata",
                                  confirmed_risk=True, confirmation=device.serial + " QO-42", now=now)

    def test_two_confirmations_are_required_and_default_no_is_safe(self):
        device, config = inactive_device(), models.Config()
        for acknowledged, confirmation in ((False, device.serial + " QO-42"), (True, ""),
                                           (True, "WRONG QO-42"), (True, device.serial), (1, device.serial + " QO-42")):
            with self.subTest(ack=acknowledged, confirm=confirmation), self.assertRaises(runtime_errors.CheckError):
                admission.grant_exception(device, config, "H-INACTIVE-LAYOUT", "QO-42", "approved",
                                   acknowledged, confirmation, now=1000)
        self.assertEqual(config.exceptions, [])

    def test_valid_waiver_allows_only_original_effects_and_is_auditable(self):
        device, config = inactive_device(), models.Config()
        record = self.grant(device, config)
        finding = admission.exception_candidates(device, config)[0]
        self.assertTrue(admission.validate_exception(device, config, finding, now=1000))
        self.assertIs(record["acceptance_waived"], False)
        self.assertIn("operator-attested", record["authority"])
        self.assertTrue(record["actor"])
        with mock.patch.object(time, "time", return_value=1000):
            self.assertIn("zero", chosen(device, config))
            self.assertNotIn("discard", chosen(device, config))

    def test_exception_expires_and_rejects_clock_before_creation(self):
        device, config = inactive_device(), models.Config()
        record = self.grant(device, config)
        finding = admission.exception_candidates(device, config)[0]
        for now in (999, record["expires"], record["expires"] + 1, float("nan"), float("inf"), True):
            self.assertFalse(admission.validate_exception(device, config, finding, now))
        self.assertTrue(admission.validate_exception(device, config, finding, record["expires"] - 0.1))

    def test_target_plan_policy_and_parameter_changes_invalidate(self):
        device, config = inactive_device(), models.Config()
        self.grant(device, config)
        finding = admission.exception_candidates(device, config)[0]
        for change in ("serial", "diskseq", "size", "sample_bytes", "policy", "backend", "step"):
            altered, settings = copy.deepcopy(device), copy.deepcopy(config)
            if change in ("serial", "diskseq"):
                setattr(altered, change, getattr(altered, change) + "changed")
            elif change == "size": altered.size += 512
            elif change == "sample_bytes": settings.sample_bytes += 512
            elif change == "policy": settings.policy_digest = "changed"
            elif change == "backend": settings.command_backends["read"] = "fio"
            elif change == "step": settings.step_overrides["long"] = "on"
            self.assertFalse(admission.validate_exception(altered, settings, finding, now=1001), change)

    def test_exception_cannot_bypass_current_active_use_or_identity_conflict(self):
        device, config = inactive_device(), models.Config()
        self.grant(device, config)
        for change in ("mounts", "reasons"):
            altered = copy.deepcopy(device)
            setattr(altered, change, ["/mnt"] if change == "mounts" else ["Kernel and device serial disagree"])
            with mock.patch.object(time, "time", return_value=1001):
                self.assertEqual(chosen(altered, config), {"inventory", "post"})

    def test_hpe_layout_exception_permits_samples_without_requiring_full_zero(self):
        device, config = inactive_device(), models.Config(brand="HPE")
        self.grant(device, config)
        with mock.patch.object(time, "time", return_value=1001):
            self.assertTrue({"prepare", "front", "tail", "read"} <= chosen(device, config))
            self.assertTrue({"zero", "discard"}.isdisjoint(chosen(device, config)))

    def test_no_sun_or_emc_exception_and_no_unsafe_geometry_exception(self):
        for config in (models.Config(brand="Sun"), models.Config(brand="EMC")):
            with self.assertRaises(runtime_errors.CheckError): self.grant(inactive_device(), config)
        with self.assertRaises(runtime_errors.CheckError): self.grant(dataclasses.replace(inactive_device(), logical=520), models.Config())

    def test_exception_record_is_part_of_plan_hash(self):
        device, config = inactive_device(), models.Config()
        before = plan_model.plan_fingerprint(device, config)
        self.grant(device, config)
        with mock.patch.object(time, "time", return_value=1001):
            after = plan_model.plan_fingerprint(device, config)
            self.assertNotEqual(before, after)
            plan_model.approve_plan(device, config)
            config.exceptions[0]["reason"] += " changed"
            with self.assertRaises(runtime_errors.CheckError): plan_model.validate_approved_plan(device, config)

    def test_preferences_cannot_persist_approval_or_exceptions(self):
        for key in ("exceptions", "allow_destructive", "approved_plan_digest"):
            with tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / "preferences.json"
                path.write_text(json.dumps({"schema_version": 1, "preferences": {key: []}}))
                with self.assertRaises(runtime_errors.CheckError): settings_module.read_preferences_file(str(path))

    def test_exception_text_and_deadline_validation(self):
        device, config = inactive_device(), models.Config()
        for value in ("", " ", "QO\n42", "x" * 241, None):
            with self.assertRaises(runtime_errors.CheckError):
                admission.grant_exception(device, config, "H-INACTIVE-LAYOUT", value, "approved", True, device.serial + " QO", 1000)
        for now in (float("nan"), float("inf"), -1, True):
            with self.assertRaises(runtime_errors.CheckError): self.grant(device, config, now)


class InternalFallbackTests(unittest.TestCase):
    def test_geometry_ioctl_reads_only_bound_descriptor_and_exact_units(self):
        fake = types.SimpleNamespace(st_mode=stat.S_IFBLK, st_rdev=os.makedev(240, 0))
        answers = [struct.pack("=I", 4096), struct.pack("=I", 4096), struct.pack("=Q", 5 * constants.GIB)]
        with mock.patch.object(os, "uname", return_value=types.SimpleNamespace(machine="x86_64")), \
             mock.patch.object(os, "open", return_value=99) as opened, \
             mock.patch.object(os, "fstat", return_value=fake), \
             mock.patch.object(os, "close") as closed, \
             mock.patch.object(fcntl, "ioctl", side_effect=answers) as ioctl:
            result = disk_health.independent_block_geometry("/dev/FIXTURE", "240:0")
            self.assertEqual(result, {"logical": 4096, "physical": 4096, "size": 5 * constants.GIB})
            self.assertEqual(opened.call_args[0][1] & os.O_ACCMODE, os.O_RDONLY)
            self.assertEqual(ioctl.call_args_list[0][0][1], 0x1268)
            self.assertEqual(ioctl.call_args_list[1][0][1], 0x127b)
            closed.assert_called_once_with(99)

    def test_geometry_ioctl_replacement_and_malformed_capacity_are_rejected(self):
        for rdev, size in ((os.makedev(240, 1), 4096), (os.makedev(240, 0), 4100)):
            fake = types.SimpleNamespace(st_mode=stat.S_IFBLK, st_rdev=rdev)
            with mock.patch.object(os, "uname", return_value=types.SimpleNamespace(machine="x86_64")), \
                 mock.patch.object(os, "open", return_value=99), \
                 mock.patch.object(os, "fstat", return_value=fake), \
                 mock.patch.object(os, "close") as closed, \
                 mock.patch.object(fcntl, "ioctl", side_effect=[struct.pack("=I", 512), struct.pack("=I", 4096), struct.pack("=Q", size)]):
                with self.assertRaises(runtime_errors.CheckError): disk_health.independent_block_geometry("/dev/FIXTURE", "240:0")
                closed.assert_called_once_with(99)

    def test_geometry_fallback_does_not_guess_architecture(self):
        with mock.patch.object(os, "uname", return_value=types.SimpleNamespace(machine="unvalidated-cpu")), \
             mock.patch.object(os, "open") as opened:
            with self.assertRaises(runtime_errors.CheckError): disk_health.independent_block_geometry("/dev/FIXTURE", "240:0")
            opened.assert_not_called()

    def test_missing_blockdev_uses_supervised_equivalent_geometry(self):
        with LinuxFixture() as fx:
            fx.runner.available = lambda name: name != "blockdev"
            fx.runner.local_io = mock.Mock(return_value={"logical": 512, "physical": 4096, "size": fx.size})
            device = fx.probe.discover("sdz")
            self.assertTrue(device.block_geometry["ioctl_verified"])
            fx.runner.local_io.assert_called_once()
            self.assertFalse(device.reasons)

    def test_missing_fuser_uses_supervised_proc_consumer_check(self):
        with LinuxFixture() as fx:
            device = fx.probe.discover("sdz")
            fx.runner.available = lambda name: name != "fuser"
            fx.runner.local_io = mock.Mock(return_value={"device_numbers": ["240:0"], "processes_observed": 1})
            fx.probe.revalidate(device)
            fx.runner.local_io.assert_called_once()
            self.assertIn("/proc", fx.runner.local_io.call_args[0][0])


if __name__ == "__main__":
    unittest.main()
