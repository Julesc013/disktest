"""Capability degradation must only narrow an unapproved plan.

All device identifiers are invented.  These tests use pure plans and explicit
mock runners/probes, not SimRunner, native utilities or physical block devices.
"""
import dataclasses
import io
import unittest
from unittest import mock
from disktest_core import command_runner
from disktest_core import constants
from disktest_core import disk_health
from disktest_core import execution_flow
from disktest_core import models
from disktest_core import operation_catalog
from disktest_core import capabilities
from disktest_core import plan_model
from disktest_core import runtime_errors
from disktest_core import terminal_ui



CORE_READ = {"dd", "smartctl", "lsblk"}
TOOLS = CORE_READ | {"blockdev", "fuser", "wipefs", "parted", "partprobe", "udevadm", "mkfs.ext4", "e2fsck", "fio",
                     "nvme", "sg_sync", "sg_start", "hdparm", "blkdiscard", "journalctl",
                     "sg_inq", "sg_readcap", "sg_logs", "sg_requests", "lspci"}


def device(protocol="ata", media="hdd", **changes):
    values = dict(path="/dev/nvme999n1" if protocol == "nvme" else "/dev/sdz",
                  kname="nvme999n1" if protocol == "nvme" else "sdz",
                  major_minor="259:999" if protocol == "nvme" else "8:240",
                  serial="FIXTURE-ONLY-0001", model="CAPABILITY TEST FIXTURE",
                  wwn="fixture-only-identity", protocol=protocol,
                  transport="pcie" if protocol == "nvme" else "sas" if protocol == "scsi" else "sata",
                  media=media, rpm=7200 if media == "hdd" else 0,
                  logical=512, physical=4096, size=4 * constants.GIB,
                  controller="/dev/nvme999" if protocol == "nvme" else "",
                  nsid=1 if protocol == "nvme" else 0,
                  sg="/dev/sg999" if protocol == "scsi" else "",
                  diskseq="999999", selftest_supported=True,
                  health={"passed": True, "temperature": 30})
    values.update(changes)
    return models.Device(**values)


def config(missing=(), **changes):
    values = dict(job_check="yes", allow_destructive=True, audited=True,
                  tool_snapshot={name: name not in missing for name in TOOLS},
                  self_test="both", recovery="auto")
    values.update(changes)
    return models.Config(**values)


class CapturedCommandMock(mock.Mock):
    """A synthetic adapter whose queued results enter the real capture boundary."""
    def __call__(self, *args, **kwargs):
        provenance = self._runner.command_started(args[0])
        result = super().__call__(*args, **kwargs)
        if isinstance(result, models.CommandResult):
            return self._runner.command_finished(result, provenance)
        return result


def execution(dev, cfg, missing=()):
    ui = terminal_ui.UI("never", io.StringIO())
    runner = command_runner.Runner(ui)
    runner.simulated = True
    runner.available = mock.Mock(side_effect=lambda name: name not in missing)
    runner.run = CapturedCommandMock()
    runner.run._runner = runner
    runner.run.side_effect = AssertionError("This test must not execute a native command")
    probe = mock.Mock()
    probe.discover.return_value = dev
    probe.last_smart_limitations = []
    probe.last_smart_recovered = []
    probe.last_smart_query = {}
    probe.last_smart_result = None
    probe.last_sense_result = None
    ex = execution_flow.Execution(dev, cfg, runner, probe, ui)
    ex.gate = mock.Mock(return_value=dev)
    ex.target = mock.Mock(return_value="/SYNTHETIC-PINNED-TARGET")
    return ex, runner, probe


class RequiredToolBoundaryTests(unittest.TestCase):
    def test_read_without_internal_test_does_not_require_mutation_tools(self):
        for protocol in ("ata", "scsi", "nvme"):
            with self.subTest(protocol=protocol):
                self.assertEqual(plan_model.required_tools(device(protocol), config(self_test="none"), "read"),
                                 CORE_READ)

    def test_each_mutating_protocol_requires_its_actual_flush_utility(self):
        for protocol, barrier in (("ata", "hdparm"), ("scsi", "sg_sync"), ("nvme", "nvme")):
            with self.subTest(protocol=protocol):
                required = plan_model.required_tools(device(protocol), config(), "metadata")
                self.assertIn(barrier, required)
                self.assertNotIn("fio", required)
                self.assertTrue({"parted", "partprobe", "udevadm", "mkfs.ext4", "e2fsck"} <= required)

    def test_inventory_never_requires_workload_programs(self):
        self.assertEqual(plan_model.required_tools(device(), config(discard=True, remove="scsi"), "inventory"), set())

    def test_absent_nvme_only_skips_internal_test_when_a_snapshot_exists(self):
        dev = device("nvme", "ssd")
        cfg = config(missing={"nvme"})
        self.assertNotIn("nvme", plan_model.required_tools(dev, cfg, "read"))
        self.assertIn("unavailable", disk_health.selftest_skip_reason(dev, cfg))
        self.assertNotIn("unsupported", disk_health.selftest_skip_reason(dev, cfg))
        self.assertIn("nvme", plan_model.required_tools(dev, dataclasses.replace(cfg, tool_snapshot=None), "read"))
        self.assertEqual(disk_health.selftest_skip_reason(dev, dataclasses.replace(cfg, tool_snapshot=None)), "")

    def test_explicit_hardware_unsupported_remains_distinct_from_tool_absence(self):
        dev = device("nvme", "ssd", selftest_supported=False)
        self.assertIn("explicitly", disk_health.selftest_skip_reason(dev, config(missing={"nvme"})))
        self.assertIn("unsupported", disk_health.selftest_skip_reason(dev, config()))
        self.assertNotIn("nvme", plan_model.required_tools(dev, config(), "read"))
        self.assertIn("nvme", plan_model.required_tools(dev, config(), "ssd"))

    def test_snapshot_is_observation_only_and_covers_optional_diagnostics(self):
        cfg = config(tool_snapshot=None)
        cfg.tool_features = {"dd_version": "dd (GNU coreutils) 9.7"}
        runner = mock.Mock()
        runner.available.side_effect = lambda name: name != "fio"
        capabilities.snapshot_tool_availability(cfg, device("scsi"), runner)
        self.assertIs(cfg.tool_snapshot["fio"], False)
        self.assertTrue(CORE_READ <= set(cfg.tool_snapshot))
        self.assertTrue({"sg_logs", "sg_inq", "journalctl"} <= set(cfg.tool_snapshot))
        runner.run.assert_not_called()
        self.assertEqual(cfg.profile, "auto")
        self.assertEqual(cfg.self_test, "both")


class NarrowedPlanTests(unittest.TestCase):
    def assert_read_plan(self, dev, cfg):
        policy = plan_model.derive_policy(dev, cfg)
        plan = plan_model.build_plan(dev, cfg, policy)
        # 0.7 disables individual unsupported operations, retaining independent
        # permitted tests. Required evidence is not removed by degradation.
        selected = {step.key for step in plan}
        self.assertTrue(plan_model.plan_requirements(dev, cfg, policy) - selected)
        for step in plan:
            self.assertTrue(all(cfg.tool_snapshot.get(name) for name in plan_model.operation_tools(dev, cfg, step.key)))
        return policy

    def test_each_missing_mutation_program_preserves_only_safe_read_plan(self):
        for tool in ("fio", "parted", "partprobe", "udevadm", "mkfs.ext4", "e2fsck", "hdparm"):
            with self.subTest(tool=tool):
                dev, cfg = device(), config(missing={tool})
                policy = self.assert_read_plan(dev, cfg)
                states = plan_model.operation_states(dev, cfg, policy)
                self.assertTrue(any(tool in step.reason for step in states))
                self.assertIn("zero" if tool != "hdparm" else "read", {step.key for step in plan_model.build_plan(dev, cfg, policy)})

    def test_missing_tools_hold_only_operations_without_equivalent_evidence(self):
        for tool in ("smartctl", "lsblk", "wipefs", "blockdev", "fuser"):
            with self.subTest(tool=tool):
                dev, cfg = device(), config(missing={tool, "fio"})
                policy = plan_model.derive_policy(dev, cfg)
                plan = plan_model.build_plan(dev, cfg, policy)
                selected = {step.key for step in plan}
                self.assertIn("zero", plan_model.plan_requirements(dev, cfg, policy))
                if tool in ("smartctl", "lsblk"):
                    self.assertFalse(set(operation_catalog.ACTIVE_OPERATIONS) & selected)
                elif tool in ("wipefs", "blockdev"):
                    self.assertIn("read", selected)
                    self.assertFalse(any(step.mutation for step in plan))
                else:
                    # fuser has a supervised /proc ownership equivalent; its
                    # absence is not permission to omit the ownership gate.
                    self.assertIn("zero", selected)
                    self.assertNotIn("fuser", plan_model.required_tools(dev, cfg, policy.profile))

    def test_missing_nvme_keeps_host_read_but_both_internal_tests_explicitly_skipped(self):
        dev, cfg = device("nvme", "ssd"), config(missing={"nvme"})
        policy = self.assert_read_plan(dev, cfg)
        plan = plan_model.build_plan(dev, cfg, policy)
        self.assertIn("read", {step.key for step in plan})
        self.assertFalse(any(step.mutation for step in plan))
        for kind in ("short", "long"):
            step = next(step for step in plan_model.operation_states(dev, cfg, policy) if step.key == kind)
            self.assertEqual(step.state, "UNSUPPORTED")
            self.assertIn(kind, plan_model.plan_requirements(dev, cfg, policy))
            rows = plan_model.step_command_rows(dev, cfg, kind, policy)
            self.assertFalse(any(row.argv and "device-self-test" in row.argv for row in rows))

    def test_no_snapshot_never_silently_changes_procedure(self):
        self.assertEqual(plan_model.derive_policy(device(), config(tool_snapshot=None)).profile, "hdd")

    def test_full_write_requirement_cannot_be_downgraded_to_read(self):
        for source in ("argument", "site-rule"):
            with self.subTest(source=source):
                cfg = config(missing={"fio"})
                if source == "argument":
                    cfg.full_write_required = "yes"
                else:
                    cfg.policy_data = {"rules": [{"id": "full-write", "match": {"model": ["CAPABILITY TEST FIXTURE"]},
                        "effect": {"require_full_write": True}, "reason": "Fixture order needs complete write comparison"}]}
                policy = plan_model.derive_policy(device(), cfg)
                self.assertEqual(policy.profile, "hdd")
                self.assertTrue({"zero", "compare"} <= plan_model.plan_requirements(device(), cfg, policy))
                self.assertNotIn("compare", {step.key for step in plan_model.build_plan(device(), cfg, policy)})

    def test_requested_discard_is_not_silently_dropped_when_tools_are_missing(self):
        for missing in ({"fio"}, {"blkdiscard"}):
            with self.subTest(missing=missing):
                dev, cfg = device(media="ssd"), config(missing=missing, discard=True)
                policy = plan_model.derive_policy(dev, cfg)
                self.assertEqual(policy.profile, "ssd")
                self.assertTrue(cfg.discard)
                self.assertIn("discard", plan_model.plan_requirements(dev, cfg, policy))
                self.assertNotIn("discard", {step.key for step in plan_model.build_plan(dev, cfg, policy)})
                self.assertIn("read", {step.key for step in plan_model.build_plan(dev, cfg, policy)})

    def test_hpe_tools_narrow_only_dependent_tests_and_keep_explicit_write_requirement(self):
        dev = device(vendor="HPE")
        cfg = config(missing={"fio"})
        self.assertEqual(plan_model.derive_policy(dev, cfg).profile, "hdd")
        keys = {step.key for step in plan_model.build_plan(dev, cfg)}
        self.assertIn("read", keys)
        self.assertFalse({"front", "tail", "zero"} & keys)
        cfg = config(missing={"mkfs.ext4"}, full_write_required="yes")
        policy = plan_model.derive_policy(dev, cfg)
        self.assertEqual(policy.profile, "hdd")
        self.assertTrue({"zero", "compare"} <= plan_model.plan_requirements(dev, cfg, policy))
        keys = {step.key for step in plan_model.build_plan(dev, cfg, policy)}
        self.assertTrue({"zero", "compare", "front"} <= keys)
        self.assertNotIn("filesystem", keys)

    def test_oem_sector_identity_and_manual_route_restrictions_cannot_be_promoted(self):
        cases = [(device(vendor="EMC"), config(), "read"), (device(vendor="SUN"), config(), "read"),
                 (device(logical=520, physical=520), config(), "inventory"),
                 (device(serial="", wwn=""), config(), "inventory"),
                 (device(mounts=["/SYNTHETIC-MOUNT"]), config(), "inventory"),
                 (device(), config(platform="dell-equallogic"), "inventory"),
                 (device(), config(part_match="no"), "inventory")]
        for dev, cfg, expected in cases:
            with self.subTest(device=dev, platform=cfg.platform):
                policy = plan_model.derive_policy(dev, cfg)
                self.assertEqual(policy.profile, expected)
                self.assertFalse(any(step.mutation for step in plan_model.build_plan(dev, cfg, policy)))

    def test_tool_recovery_does_not_expand_frozen_approved_snapshot(self):
        dev, cfg = device(), config(missing={"fio"})
        policy = self.assert_read_plan(dev, cfg)
        runner = mock.Mock()
        runner.available.return_value = True
        ex = execution_flow.Execution(dev, cfg, runner, mock.Mock(), terminal_ui.UI("never", io.StringIO()))
        self.assertEqual(ex.policy.profile, policy.profile)
        self.assertNotIn("front", {step.key for step in ex.plan})
        self.assertIn("front", plan_model.plan_requirements(dev, cfg, policy))
        runner.available.assert_not_called()


class StartAndRuntimeBoundaryTests(unittest.TestCase):
    def test_job_confirmation_still_required_for_tool_degraded_read_plan(self):
        ex, runner, _ = execution(device(), config(missing={"fio"}, job_check="unknown"))
        self.assertEqual(ex.policy.profile, "hdd")
        with self.assertRaises(runtime_errors.JobNotReady):
            ex.preflight()
        runner.run.assert_not_called()
        ex.gate.assert_not_called()

    def test_disappeared_program_after_approved_snapshot_fails_preflight(self):
        for tool in ("fio", "parted", "smartctl", "hdparm"):
            with self.subTest(tool=tool):
                ex, runner, _ = execution(device(), config(), missing={tool})
                self.assertEqual(ex.policy.profile, "hdd")
                with self.assertRaisesRegex(runtime_errors.CheckError, "Required programs missing"):
                    ex.preflight()
                self.assertEqual(ex.policy.profile, "hdd")
                self.assertTrue(ex.config.tool_snapshot[tool])
                runner.run.assert_not_called()
                ex.gate.assert_not_called()

    def test_missing_requested_removal_tool_cannot_start_a_reduced_workload(self):
        dev = device("scsi")
        cfg = config(missing={"sg_start"}, remove="scsi", hotplug_confirmed=True, slot="FIXTURE-SLOT")
        ex, runner, _ = execution(dev, cfg, missing={"sg_start"})
        # 0.7 makes unavailability visible before approval and retains the
        # required operation; it can run independent tests but cannot PASS it.
        self.assertEqual(cfg.remove, "scsi")
        self.assertNotIn("remove", {step.key for step in ex.plan})
        self.assertIn("remove", plan_model.plan_requirements(dev, cfg, ex.policy))
        row = next(step for step in plan_model.operation_states(dev, cfg, ex.policy) if step.key == "remove")
        self.assertEqual(row.state, "UNSUPPORTED")
        runner.run.assert_not_called()

    def test_unknown_autonomous_test_state_blocks_host_read_even_if_cli_missing(self):
        dev, cfg = device("nvme", "ssd"), config(missing={"nvme"})
        ex, runner, probe = execution(dev, cfg, missing={"nvme"})
        self.assertEqual(ex.policy.profile, "ssd")
        probe.smart.return_value = ({}, ["unavailable"])
        with self.assertRaisesRegex(runtime_errors.CheckError, "Fresh SMART safety query failed|Cannot prove autonomous self-test idle"):
            ex.preflight()
        ex.target.assert_not_called()
        runner.run.assert_not_called()

    def test_missing_nvme_cli_records_limitations_and_never_starts_internal_test(self):
        dev, cfg = device("nvme", "ssd"), config(missing={"nvme"})
        ex, runner, probe = execution(dev, cfg, missing={"nvme"})
        probe.smart.return_value = ({"device": {"protocol": "NVMe"}, "serial_number": dev.serial,
                                    "model_name": dev.model, "smart_status": {"passed": True},
                                    "nvme_self_test_log": {"current_self_test_operation": {"value": 0}}}, [])
        ex.run_selftest("short")
        ex.run_selftest("long")
        self.assertTrue(any("short self-test" in note and "unavailable" in note for note in ex.outcome.limitations))
        self.assertTrue(any("long self-test" in note and "unavailable" in note for note in ex.outcome.limitations))
        runner.run.assert_not_called()

    def test_active_internal_test_is_not_dismissed_because_cli_is_missing(self):
        dev, cfg = device("nvme", "ssd"), config(missing={"nvme"})
        ex, runner, probe = execution(dev, cfg, missing={"nvme"})
        probe.smart.return_value = ({"device": {"protocol": "NVMe"}, "serial_number": dev.serial,
                                    "model_name": dev.model, "smart_status": {"passed": True},
                                    "nvme_self_test_log": {"current_self_test_operation": {"value": 1}}}, [])
        with self.assertRaisesRegex(runtime_errors.CheckError, "already active"):
            ex.run_selftest("short")
        runner.run.assert_not_called()

    def test_runtime_program_loss_cannot_retry_write_or_switch_to_read(self):
        ex, runner, _ = execution(device(), config())
        ex.preflight = mock.Mock()
        ex.investigate = mock.Mock()
        ex.summary = mock.Mock()
        ex.plan = [models.Step("zero", "Synthetic already-approved write stage", True)]
        runner.run.side_effect = runtime_errors.CheckError("Required executable disappeared after preflight")
        outcome = ex.execute()
        self.assertEqual(outcome.verdict, "DISKTEST ERROR — INCOMPLETE")
        self.assertEqual(ex.policy.profile, "hdd")
        self.assertEqual(runner.run.call_count, 1)
        argv = runner.run.call_args[0][0]
        self.assertEqual(argv[0], "dd")
        self.assertIn("of=/SYNTHETIC-PINNED-TARGET", argv)
        self.assertEqual(outcome.written_bytes, 0)
        self.assertFalse(outcome.completed)
        ex.investigate.assert_called_once()


if __name__ == "__main__":
    unittest.main()
