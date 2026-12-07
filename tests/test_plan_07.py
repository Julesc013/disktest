"""0.7 operation registry, geometry, editor contracts and approval binding.

All devices here are synthetic records. No test opens a block device.
"""
import argparse
import copy
import dataclasses
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from disktest_core import cli_schema
from disktest_core import command_builders
from disktest_core import constants
from disktest_core import disk_health
from disktest_core import engine
from disktest_core import execution_flow
from disktest_core import models
from disktest_core import operation_catalog
from disktest_core import operator_review
from disktest_core import capabilities
from disktest_core import plan_model
from disktest_core import runtime_errors
from disktest_core import settings
from disktest_core import terminal_ui



def fixture(media="hdd", logical=512):
    return models.Device("/dev/FIXTURE", model="SYNTHETIC", serial="ONLY-TEST",
        wwn="synthetic-identity", major_minor="8:240", diskseq="42",
        protocol="ata", transport="sata", media=media, rpm=7200 if media == "hdd" else 0,
        logical=logical, physical=max(4096, logical), size=4 * constants.GIB + logical,
        selftest_supported=True, health={"passed": True, "temperature": 30})


def keys(device, config):
    return {row.key for row in plan_model.build_plan(device, config)}


class RegistryPlanTests(unittest.TestCase):
    def test_gnu_dd_current_and_legacy_brand_forms_not_other_programs(self):
        for banner, accepted in (("dd (GNU coreutils) 9.1\n", True),
                                 ("dd (coreutils) 9.7\n", True),
                                 ("BusyBox v1.36.1\n", False),
                                 ("dd (coreutils) unknown\n", False)):
            with self.subTest(banner=banner):
                runner = mock.MagicMock()
                runner.simulated = False
                runner.available.side_effect = lambda name: name == "dd"
                runner.run.return_value = models.CommandResult(["dd", "--version"], 0, banner)
                config = models.Config()
                capabilities.snapshot_tool_availability(config, fixture(), runner)
                self.assertIs(config.tool_snapshot["dd"], accepted)
                runner.run.assert_called_once_with(["dd", "--version"], timeout=15, display=False)

    def test_hdd_one_full_pass_and_short_default(self):
        chosen = keys(fixture(), models.Config())
        self.assertIn("zero", chosen)
        self.assertIn("short", chosen)
        self.assertTrue({"read", "compare"}.isdisjoint(chosen))
        fallback = next(row for row in plan_model.build_plan(fixture(), models.Config()) if row.key == "long")
        self.assertEqual(fallback.condition, "host-coverage-incomplete")

    def test_existing_selftest_is_a_wait_obligation_not_permission_to_overlap(self):
        device = fixture()
        device.selftest_active = True
        policy = plan_model.derive_policy(device, models.Config())
        self.assertEqual(policy.profile, "hdd")
        self.assertTrue(any("no abort or overlap" in note for note in policy.notes))
        self.assertIn("short", plan_model.plan_requirements(device, models.Config(), policy))

    def test_ssd_one_full_read_and_bounded_samples(self):
        chosen = keys(fixture("ssd"), models.Config())
        self.assertTrue({"front", "tail", "read"} <= chosen)
        self.assertTrue({"zero", "compare", "discard"}.isdisjoint(chosen))
        fallback = next(row for row in plan_model.build_plan(fixture("ssd"), models.Config()) if row.key == "long")
        self.assertEqual(fallback.condition, "host-coverage-incomplete")

    def test_unsupported_internal_test_has_no_fake_required_evidence(self):
        device = fixture()
        device.selftest_supported = False
        self.assertNotIn("short", plan_model.plan_requirements(device, models.Config()))
        self.assertNotIn("short", keys(device, models.Config()))

    def test_disabling_selftests_does_not_relax_supported_short_requirement(self):
        device, config = fixture(), models.Config(self_test="none")
        self.assertNotIn("short", keys(device, config))
        self.assertIn("short", plan_model.plan_requirements(device, config))

    def test_compare_is_available_and_explicit(self):
        device = fixture()
        self.assertIn("compare", keys(device, models.Config(full_compare=True)))
        self.assertNotIn("read", keys(device, models.Config(full_compare=True, full_read_required=True)))
        self.assertIn("read", keys(device, models.Config(full_read_required=True)))

    def test_order_write_requirement_keeps_comparison(self):
        self.assertIn("compare", keys(fixture(), models.Config(full_write_required="yes")))

    def test_skipping_write_does_not_erase_required_write(self):
        device, config = fixture(), models.Config(step_overrides={"zero": "off"})
        self.assertNotIn("zero", keys(device, config))
        self.assertIn("read", keys(device, config))
        self.assertIn("zero", plan_model.plan_requirements(device, config))

    def test_disabling_metadata_removes_dependents_and_retains_full_write(self):
        device, config = fixture(), models.Config(step_overrides={"prepare": "off"})
        chosen = keys(device, config)
        self.assertTrue({"prepare", "front", "filesystem", "teardown"}.isdisjoint(chosen))
        self.assertIn("zero", chosen)
        self.assertIn("prepare", plan_model.plan_requirements(device, config))

    def test_missing_fio_does_not_throw_away_hdd_write(self):
        device = fixture()
        config = models.Config(tool_snapshot={name: True for name in
            ("smartctl", "blockdev", "fuser", "lsblk", "wipefs", "parted", "partprobe",
             "udevadm", "mkfs.ext4", "e2fsck", "dd", "hdparm")})
        chosen = keys(device, config)
        self.assertIn("zero", chosen)
        self.assertNotIn("front", chosen)
        self.assertIn("front", plan_model.plan_requirements(device, config))

    def test_cannot_prepare_without_cleanup(self):
        device, config = fixture(), models.Config()
        tools = plan_model.required_tools(device, config, "hdd")
        config.tool_snapshot = {name: name != "partprobe" for name in tools}
        chosen = keys(device, config)
        self.assertNotIn("prepare", chosen)
        self.assertNotIn("front", chosen)
        self.assertIn("zero", chosen)

    def test_cleanup_cannot_be_disabled_independently(self):
        for step in ("baseline", "post", "teardown"):
            with self.subTest(step=step), self.assertRaises(argparse.ArgumentTypeError):
                settings.parse_step_selection(step + "=off")

    def test_hpe_ssd_samples_and_discard_use_ordinary_media_scope(self):
        device = fixture("ssd")
        config = models.Config(brand="HP", discard=True, step_overrides={"front": "on", "zero": "on", "tail": "on"})
        chosen = keys(device, config)
        self.assertTrue({"front", "tail", "read", "discard"} <= chosen)
        self.assertTrue({"zero", "compare"}.isdisjoint(chosen))

    def test_sun_emc_preservation_cap_survives_overrides(self):
        for brand in ("Sun", "EMC"):
            config = models.Config(brand=brand, step_overrides={"zero": "on", "short": "on"})
            device = fixture()
            policy = plan_model.derive_policy(device, config)
            self.assertEqual(keys(device, config), {"baseline", "read", "post"})
            self.assertTrue({"zero", "short"} <= plan_model.plan_requirements(device, config, policy))
            self.assertEqual(set(policy.allowed_operations), {"baseline", "read", "post"})

    def test_readonly_and_unknown_media_do_useful_read_work(self):
        for device in (dataclasses.replace(fixture(), readonly=True), fixture("unknown")):
            chosen = keys(device, models.Config())
            self.assertIn("read", chosen)
            self.assertTrue({"zero", "prepare", "front", "tail"}.isdisjoint(chosen))

    def test_registry_ids_unique_and_dependencies_exist(self):
        self.assertEqual(len(operation_catalog.OPERATIONS), len(operation_catalog.OPERATION_BY_KEY))
        for spec in operation_catalog.OPERATIONS:
            self.assertTrue(set(spec.dependencies) <= set(operation_catalog.OPERATION_BY_KEY))
            self.assertTrue(set(spec.parameters) <= set(settings.PARAMETERS))

    def test_site_read_and_selftest_obligations_survive_omission_and_unsupported(self):
        device = fixture()
        device.selftest_supported = False
        config = models.Config(step_overrides={"read": "off"}, policy_data={"rules": [{
            "id": "acceptance", "match": {}, "effect": {"require_full_read": True, "require_self_tests": ["long"]},
            "reason": "Synthetic required evidence", "sources": ["project"]}]})
        required = plan_model.plan_requirements(device, config)
        self.assertTrue({"read", "long"} <= required)
        selected = keys(device, config)
        self.assertTrue({"read", "long"}.isdisjoint(selected))


class GeometryContractTests(unittest.TestCase):
    def test_power_of_two_formats_use_exact_union(self):
        for logical in (512, 1024, 2048, 4096, 8192, 65536):
            for blocks in (1, 3, 8192, 8193, 2 ** 30 + 1):
                size = logical * blocks
                ranges = command_builders.aligned_ranges(size, 4 * constants.MIB, logical)
                cursor = 0
                for start, length, transfer in ranges:
                    self.assertEqual(start, cursor)
                    self.assertEqual(length % logical, 0)
                    self.assertEqual(transfer % logical, 0)
                    cursor += length
                self.assertEqual(cursor, size)

    def test_malformed_and_protection_byte_sizes_rejected(self):
        for logical in (True, 0, -512, 496, 520, 528, 4104, 4112, 4116, 4160, "512", 512.0):
            with self.subTest(logical=logical), self.assertRaises(runtime_errors.CheckError):
                command_builders.aligned_ranges(4096, 4096, logical)

    def test_large_logical_requires_kernel_geometry_observation(self):
        device = fixture(logical=8192)
        with mock.patch.object(os, "sysconf", return_value=4096):
            self.assertTrue(disk_health.block_geometry_reason(device))
            device.block_geometry = {"logical": device.logical, "size": device.size, "ioctl_verified": True}
            self.assertEqual(disk_health.block_geometry_reason(device), "")
            self.assertIn("zero", keys(device, models.Config()))
            self.assertNotIn("prepare", keys(device, models.Config()))

    def test_physical_8192_does_not_change_logical_permission(self):
        device = dataclasses.replace(fixture(), physical=8192)
        self.assertIn("zero", keys(device, models.Config()))

    def test_smart_native_size_cannot_replace_zero_kernel_capacity(self):
        device = fixture()
        device.block_geometry = {"logical": device.logical, "size": 0}
        self.assertEqual(keys(device, models.Config()), {"inventory", "post"})

    def test_discard_exact_bytes_no_force_or_zeroout(self):
        device = fixture("ssd", 2048)
        command = command_builders.discard_command("/BOUND", device)
        self.assertEqual(command, ["blkdiscard", "--verbose", "--offset", "0", "--length", str(device.size), "/BOUND"])
        for value in ("--force", "--zeroout", "--secure"):
            self.assertNotIn(value, command)
        with self.assertRaises(runtime_errors.CheckError):
            command_builders.discard_command("/BOUND")

    def test_known_unsupported_discard_is_omitted_without_media_failure(self):
        device = fixture("ssd")
        device.block_geometry = {"logical": device.logical, "size": device.size, "discard_max_bytes": 0}
        config = models.Config(discard=True)
        rows = {row.key: row for row in plan_model.operation_states(device, config)}
        self.assertEqual(rows["discard"].state, "UNSUPPORTED")
        self.assertIn("read", keys(device, config))

    def test_zero_direct_exact_size_and_required_persistence(self):
        device = fixture()
        command = command_builders.zero_command("/BOUND", device.size, device)
        self.assertIn("oflag=direct", command)
        self.assertIn("conv=fdatasync,nocreat", command)
        self.assertIn("count=" + str(device.size), command)
        with self.assertRaises(runtime_errors.CheckError):
            command_builders.zero_command("/BOUND", device.size + 512, device)

    def test_async_read_is_readonly_bounded_and_one_job(self):
        device = fixture("ssd")
        config = models.Config(tool_features={"fio_engines": ["psync", "libaio"]})
        jobs = command_builders.fio_commands(device, "/BOUND", 0, device.size, "read", config)
        self.assertEqual(sum(length for command, length in jobs), device.size)
        for command, length in jobs:
            for value in ("--ioengine=libaio", "--iodepth=8", "--numjobs=1", "--readonly", "--verify=0", "--allow_file_create=0"):
                self.assertIn(value, command)

    def test_fio_rejects_malformed_ranges_without_arithmetic_exceptions(self):
        for logical, offset, size in ((0, 0, 4096), (512, True, 4096), (512, 0, "4096"),
                                      (512, 0, True), (512, -1, 4096), (512, 0, -1)):
            device = fixture(logical=512)
            device.logical = logical
            with self.subTest(logical=logical, offset=offset, size=size), self.assertRaises(runtime_errors.CheckError):
                command_builders.fio_commands(device, "/BOUND", offset, size, "read")

    def test_unavailable_engine_does_not_silently_change_requested_setting(self):
        config = models.Config(read_engine="io_uring", tool_features={"fio_engines": ["psync"]})
        device = fixture("ssd")
        with self.assertRaises(runtime_errors.CheckError):
            command_builders.fio_commands(device, "/BOUND", 0, device.size, "read", config)


class ApprovalAndEditorTests(unittest.TestCase):
    def test_display_change_does_not_invalidate_plan(self):
        device, config = fixture(), models.Config()
        plan_model.approve_plan(device, config)
        config.color, config.audit_output = "never", "debug"
        self.assertTrue(plan_model.validate_approved_plan(device, config))

    def test_material_changes_invalidate_plan(self):
        for field, value in (("sample_bytes", 32 * constants.MIB), ("full_compare", True),
                             ("retries", 1), ("brand", "HP"), ("read_depth", 16)):
            with self.subTest(field=field):
                device, config = fixture(), models.Config()
                plan_model.approve_plan(device, config)
                setattr(config, field, value)
                with self.assertRaises(runtime_errors.CheckError):
                    plan_model.validate_approved_plan(device, config)

    def test_identity_change_invalidate_plan(self):
        device, config = fixture(), models.Config()
        plan_model.approve_plan(device, config)
        device.diskseq = "43"
        with self.assertRaises(runtime_errors.CheckError):
            plan_model.validate_approved_plan(device, config)

    def test_step_parameters_are_typed_and_local(self):
        key, name, value = settings.parse_step_parameter("front.sample_bytes=32MiB")
        config = models.Config(step_parameters={key: {name: value}})
        settings.validate_config(config, fixture())
        self.assertEqual(settings.step_config(config, "front").sample_bytes, 32 * constants.MIB)
        self.assertEqual(settings.step_config(config, "tail").sample_bytes, constants.GIB)

    def test_scratch_geometry_propagates_to_dependent_preview(self):
        for requested in (32 * constants.MIB, 256 * constants.MIB, 2 * constants.GIB):
            with self.subTest(requested=requested):
                device = fixture()
                config = models.Config(step_parameters={"prepare": {"scratch_bytes": requested}})
                for key in ("prepare", "front", "filesystem", "teardown"):
                    self.assertEqual(settings.step_config(config, key).scratch_bytes, requested)
                rows = plan_model.step_command_rows(device, config, "front")
                commands = [row.argv for row in rows if row.argv and row.argv[0] == "fio"]
                preview_bytes = sum(int(next(a.split("=", 1)[1] for a in command if a.startswith("--size="))) for command in commands)
                self.assertEqual(preview_bytes, min(config.sample_bytes, requested))
                start, actual_size = command_builders.scratch_layout(device, settings.step_config(config, "prepare").scratch_bytes)
                runner = mock.Mock(simulated=True, ui=terminal_ui.UI("never", io.StringIO()))
                execution = execution_flow.Execution(device, config, runner, mock.Mock(last_smart={}))
                execution.partition = models.Child("/dev/FIXTURE1", "8:241", start, actual_size)
                execution.config = settings.step_config(config, "front")
                with mock.patch.object(execution, "fio") as worker:
                    execution.run_operation(next(step for step in execution.plan if step.key == "front"))
                worker.assert_called_once_with("/dev/FIXTURE1", 0, preview_bytes, "sample")

    def test_step_parameters_cannot_inject_commands_or_permissions(self):
        for bad in ("zero.allow_destructive=true", "read.read_engine=system", "read.timeout=nan", "front.sample_bytes=-1", "front.sample_bytes=$(id)", "post.timeout=5"):
            with self.subTest(bad=bad), self.assertRaises(argparse.ArgumentTypeError):
                settings.parse_step_parameter(bad)

    def test_parser_and_config_defaults_match(self):
        args, config = cli_schema.argument_parser().parse_args([]), models.Config()
        for name in ("self_test", "read_engine", "read_depth", "retries", "full_compare", "full_read_required"):
            self.assertEqual(getattr(args, name), getattr(config, name))

    def test_plan_prints_omitted_required_test_and_hdd_limit(self):
        device, config = fixture(), models.Config(step_overrides={"zero": "off"})
        stream = io.StringIO()
        ui = terminal_ui.UI("never", stream)
        policy = plan_model.derive_policy(device, config)
        operator_review.print_plan(device, config, policy, plan_model.build_plan(device, config, policy), ui)
        self.assertIn("Required zero: OFF", stream.getvalue())
        self.assertIn("cannot PASS", stream.getvalue())


class PreferencesTests(unittest.TestCase):
    def read_document(self, document):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "preferences.json"
            path.write_text(json.dumps(document))
            return settings.read_preferences_file(str(path))

    def test_valid_preferences_only_change_typed_non_authority_values(self):
        values, digest, filename = self.read_document({"schema_version": 1, "preferences": {
            "audit_output": "native", "read_depth": 8, "retries": 2, "progress": "plain"}})
        self.assertEqual(values["read_depth"], 8)
        self.assertEqual(len(digest), 64)

    def test_authority_identity_and_per_drive_overrides_rejected(self):
        for name in ("device", "allow_destructive", "yes", "job_check", "brand", "step_overrides", "policy_file"):
            with self.subTest(name=name), self.assertRaises(runtime_errors.CheckError):
                self.read_document({"schema_version": 1, "preferences": {name: "unsafe"}})

    def test_invalid_schema_values_and_bounds_rejected(self):
        for document in ({"schema_version": True, "preferences": {}}, {"schema_version": 3, "preferences": {}},
                         {"schema_version": 1, "preferences": {"retries": 6}},
                         {"schema_version": 1, "preferences": {"heartbeat": True}},
                         {"schema_version": 1, "preferences": {"read_depth": 65}},
                         {"schema_version": 1, "preferences": {"audit_output": "magic"}}):
            with self.subTest(document=document), self.assertRaises((runtime_errors.CheckError, argparse.ArgumentTypeError)):
                self.read_document(document)

    def test_symlink_and_oversized_preferences_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "prefs.json"
            path.write_text('{"schema_version": 1, "preferences": {}}')
            link = Path(directory) / "link.json"
            link.symlink_to(path)
            with self.assertRaises(OSError):
                settings.read_preferences_file(str(link))
            path.write_text(" " * 65537)
            with self.assertRaises(runtime_errors.CheckError):
                settings.read_preferences_file(str(path))


if __name__ == "__main__":
    unittest.main()
