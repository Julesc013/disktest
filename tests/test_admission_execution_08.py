"""Actual workflow regressions with closed synthetic command backends.

No physical target or native disk command is opened. The production planner,
preflight, registry dispatch, gates, coverage and conclusion all execute.
"""
import copy
import io
import json
import os
import unittest
from unittest import mock

import time
from disktest_core import admission
from disktest_core import command_contracts
from disktest_core import execution_flow
from disktest_core import models
from disktest_core import capabilities
from disktest_core import plan_model
from disktest_core import runtime_errors
from disktest_core import simulation
from disktest_core import terminal_ui



def setup(scenario, **settings):
    ui = terminal_ui.UI("never", io.StringIO(), output="normal")
    runner = simulation.SimRunner(scenario, ui)
    probe = simulation.SimProbe(runner, ui)
    device = probe.discover(runner.device.path, verbose=False)
    config = models.Config(simulate=scenario, device=device.path, job_check="yes", audited=True,
                       log_level="none", expect_serial=device.serial, **settings)
    capabilities.snapshot_tool_availability(config, device, runner)
    return device, config, runner, probe, ui


def grant(device, config):
    return admission.grant_exception(device, config, "H-INACTIVE-LAYOUT", "QO-42", "Synthetic owner authorizes obsolete array metadata erasure",
                              confirmed_risk=True, confirmation=device.serial + " QO-42")


class ReadOnlyExecutionTests(unittest.TestCase):
    def test_encrypted_and_inactive_member_reads_complete_without_write_permission(self):
        for scenario in ("encrypted-layout", "inactive-member", "unknown-media"):
            with self.subTest(scenario=scenario):
                device, config, runner, probe, ui = setup(scenario)
                self.assertFalse(config.allow_destructive)
                workflow = execution_flow.Execution(device, config, runner, probe, ui)
                self.assertFalse(any(step.mutation for step in workflow.plan))
                result = workflow.execute()
                self.assertEqual(result.read_bytes, device.size, ui.stream.getvalue())
                self.assertEqual(result.written_bytes, 0)
                self.assertEqual(runner.payload_mutations, 0)
                self.assertTrue(all(command_contracts.command_effect(argv) not in ("metadata", "payload-write", "deallocate", "detach") for argv in runner.history))
                if scenario != "unknown-media":
                    self.assertTrue(result.verdict.startswith("DISKTEST ERROR"))
                    self.assertTrue(result.required_missing)
                else:
                    self.assertTrue(result.verdict.startswith("PASS"), ui.stream.getvalue())

    def test_target_descriptor_open_intent_follows_selected_steps(self):
        for scenario, writable in (("encrypted-layout", False), ("inactive-member", False),
                                   ("unknown-media", False), ("sata-hdd", True)):
            with self.subTest(scenario=scenario):
                device, config, runner, probe, ui = setup(scenario)
                workflow = execution_flow.Execution(device, config, runner, probe, ui)
                with mock.patch.object(workflow, "pin", return_value="/proc/self/fd/999") as pin:
                    workflow.target()
                    pin.assert_called_once_with(device.path, device.major_minor, writable)

    def test_real_write_plan_without_permission_never_executes_mutation(self):
        device, config, runner, probe, ui = setup("sata-hdd")
        result = execution_flow.Execution(device, config, runner, probe, ui).execute()
        self.assertEqual(result.written_bytes, 0)
        self.assertEqual(runner.payload_mutations, 0)
        self.assertFalse(result.verdict.startswith("PASS"))
        self.assertTrue(any("explicit" in text.lower() or "erases" in text.lower() for text in result.failures))

    def test_geometry_contradiction_cannot_reach_surface_reads(self):
        device, config, runner, probe, ui = setup("unknown-media")
        device.block_geometry["size"] += 512
        runner.device.block_geometry = copy.deepcopy(device.block_geometry)
        result = execution_flow.Execution(device, config, runner, probe, ui).execute()
        self.assertEqual(result.read_bytes, 0)
        self.assertEqual(result.written_bytes, 0)
        self.assertFalse(result.verdict.startswith("PASS"))

    def test_unselected_removal_cannot_prevent_independent_read(self):
        for setting in ("prohibited", "disabled"):
            settings = {"remove": "scsi"}
            if setting == "prohibited":
                settings["policy_data"] = {"schema_version": 1, "policy_id": "synthetic", "sources": [], "platforms": [],
                    "rules": [{"id": "no-detach", "match": {}, "effect": {"forbid_remove": True},
                               "reason": "Synthetic no-detach rule", "sources": ["project"]}]}
            else:
                settings["step_overrides"] = {"remove": "off"}
            with self.subTest(setting=setting):
                device, config, runner, probe, ui = setup("unknown-media", **settings)
                workflow = execution_flow.Execution(device, config, runner, probe, ui)
                self.assertNotIn("remove", {step.key for step in workflow.plan})
                result = workflow.execute()
                self.assertEqual(result.read_bytes, device.size, ui.stream.getvalue())
                self.assertEqual(runner.payload_mutations, 0)
                self.assertFalse(result.verdict.startswith("PASS"))
                self.assertIn("remove", result.required_missing)

    def test_selected_unconfirmed_removal_is_still_held(self):
        device, config, runner, probe, ui = setup("unknown-media", remove="scsi", allow_destructive=True)
        workflow = execution_flow.Execution(device, config, runner, probe, ui)
        self.assertIn("remove", {step.key for step in workflow.plan})
        result = workflow.execute()
        self.assertEqual(result.read_bytes, 0)
        self.assertEqual(runner.payload_mutations, 0)
        self.assertFalse(result.verdict.startswith("PASS"))
        self.assertTrue(any("confirmed local SCSI hotplug" in item for item in result.failures))


class ActivatedExceptionExecutionTests(unittest.TestCase):
    def test_approved_step_override_does_not_invalidate_its_own_exception(self):
        device, config, runner, probe, ui = setup("inactive-member", allow_destructive=True,
            step_parameters={"zero": {"timeout": 333.0}})
        with mock.patch.object(time, "time", return_value=1000):
            grant(device, config)
            plan_model.approve_plan(device, config)
            result = execution_flow.Execution(device, config, runner, probe, ui).execute()
        self.assertEqual(result.full_written_bytes, device.size, ui.stream.getvalue())
        self.assertEqual(result.persisted_bytes, device.size)
        self.assertEqual(config._exception_activation, {})

    def test_start_expiry_is_not_mid_operation_expiry_for_long_hdd(self):
        device, config, runner, probe, ui = setup("inactive-member", allow_destructive=True)
        now = [1000.0]
        native_run = runner.run
        def run(argv, **kwargs):
            result = native_run(argv, **kwargs)
            if argv[0] == "dd" and any(part.startswith("of=") and part != "of=/dev/null" for part in argv):
                now[0] += 24 * 3600  # Synthetic elapsed time, not a slept test.
            return result
        runner.run = run
        with mock.patch.object(time, "time", side_effect=lambda: now[0]):
            grant(device, config)
            plan_model.approve_plan(device, config)
            result = execution_flow.Execution(device, config, runner, probe, ui).execute()
        self.assertEqual(result.full_written_bytes, device.size, ui.stream.getvalue())
        self.assertEqual(result.persisted_bytes, device.size)
        self.assertEqual(config._exception_activation, {})
        self.assertGreater(now[0], config.exceptions[0]["expires"])

    def test_expired_waiting_plan_cannot_be_activated_at_start(self):
        device, config, runner, probe, ui = setup("inactive-member", allow_destructive=True)
        with mock.patch.object(time, "time", return_value=1000): grant(device, config)
        with mock.patch.object(time, "time", return_value=1000 + 4 * 3600):
            with self.assertRaises(runtime_errors.CheckError): plan_model.approve_plan(device, config)
        self.assertFalse(config._exception_activation)
        self.assertEqual(runner.payload_mutations, 0)

    def test_active_exception_does_not_survive_process_or_uid_change(self):
        device, config, runner, probe, ui = setup("inactive-member", allow_destructive=True)
        with mock.patch.object(time, "time", return_value=1000):
            grant(device, config); plan_model.approve_plan(device, config)
        finding = admission.exception_candidates(device, config)[0]
        with mock.patch.object(time, "time", return_value=999999):
            self.assertTrue(admission.validate_exception(device, config, finding))
            with mock.patch.object(os, "getpid", return_value=os.getpid() + 1000):
                self.assertFalse(admission.validate_exception(device, config, finding))
            with mock.patch.object(os, "getuid", return_value=os.getuid() + 1000):
                self.assertFalse(admission.validate_exception(device, config, finding))

    def test_active_exception_does_not_survive_plan_or_record_change(self):
        device, config, runner, probe, ui = setup("inactive-member", allow_destructive=True)
        with mock.patch.object(time, "time", return_value=1000):
            grant(device, config); plan_model.approve_plan(device, config)
        finding = admission.exception_candidates(device, config)[0]
        for kind in ("timeout", "step", "record", "approved"):
            changed = copy.deepcopy(config)
            if kind == "timeout": changed.timeout = 9999
            elif kind == "step": changed.step_overrides["long"] = "on"
            elif kind == "record": changed.exceptions[0]["reason"] += " changed"
            else: changed.approved_plan_digest = "changed"
            with self.subTest(kind=kind), mock.patch.object(time, "time", return_value=999999):
                self.assertFalse(admission.validate_exception(device, changed, finding))
                with self.assertRaises(runtime_errors.CheckError): plan_model.validate_approved_plan(device, changed)

    def test_reapproval_does_not_refresh_expired_exception(self):
        device, config, runner, probe, ui = setup("inactive-member", allow_destructive=True)
        with mock.patch.object(time, "time", return_value=1000):
            grant(device, config); plan_model.approve_plan(device, config)
        with mock.patch.object(time, "time", return_value=999999):
            with self.assertRaises(runtime_errors.CheckError): plan_model.approve_plan(device, config)
        self.assertEqual(config._exception_activation, {})

    def test_target_change_never_inherits_active_exception(self):
        device, config, runner, probe, ui = setup("inactive-member", allow_destructive=True)
        with mock.patch.object(time, "time", return_value=1000):
            grant(device, config); plan_model.approve_plan(device, config)
        other = copy.deepcopy(device); other.diskseq += "new"
        finding = admission.exception_candidates(other, config)[0]
        with mock.patch.object(time, "time", return_value=999999):
            self.assertFalse(admission.validate_exception(other, config, finding))
            with self.assertRaises(runtime_errors.CheckError): plan_model.validate_approved_plan(other, config)

    def test_cancelled_or_failed_execution_clears_activation(self):
        device, config, runner, probe, ui = setup("inactive-member", allow_destructive=True)
        with mock.patch.object(time, "time", return_value=1000):
            grant(device, config); plan_model.approve_plan(device, config)
        workflow = execution_flow.Execution(device, config, runner, probe, ui)
        with mock.patch.object(workflow, "preflight", side_effect=runtime_errors.Cancelled("synthetic cancellation")), \
             mock.patch.object(workflow, "investigate"):
            result = workflow.execute()
        self.assertEqual(config._exception_activation, {})
        self.assertFalse(result.verdict.startswith("PASS"))

    def test_required_tools_use_same_waiver_bound_plan(self):
        device, config, runner, probe, ui = setup("inactive-member", allow_destructive=True)
        with mock.patch.object(time, "time", return_value=1000):
            grant(device, config); plan_model.approve_plan(device, config)
            required = plan_model.required_tools(device, config, "hdd")
        self.assertIn("parted", required)
        self.assertIn("dd", required)
        self.assertIn("sg_sync", required)


if __name__ == "__main__": unittest.main()
