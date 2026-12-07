"""Workshop release invariants exercised through the production workflow.

The backend is closed synthetic data. These tests never open a disk, and their
results are software qualification evidence, not physical hardware results.
"""
import copy
import io
import unittest

from disktest_core import command_contracts
from disktest_core import constants
from disktest_core import execution_flow
from disktest_core import models
from disktest_core import operation_catalog
from disktest_core import capabilities
from disktest_core import plan_model
from disktest_core import simulation
from disktest_core import terminal_ui



FAMILIES = ("sata-hdd", "sas-hdd", "sata-ssd", "nvme-ssd", "hpe-hdd", "sas-4kn-pi2")


def environment(scenario, runner_type=simulation.SimRunner, **settings):
    ui = terminal_ui.UI("never", io.StringIO(), output="concise", progress="plain")
    runner = runner_type(scenario, ui)
    probe = simulation.SimProbe(runner, ui)
    device = probe.discover(runner.device.path, verbose=False)
    config = models.Config(simulate=scenario, device=device.path,
                       allow_destructive=True, job_check="yes", audited=True,
                       log_level="none", expect_serial=device.serial, **settings)
    capabilities.snapshot_tool_availability(config, device, runner)
    policy = plan_model.derive_policy(device, config)
    plan_model.approve_plan(device, config, policy)
    return device, config, runner, probe, ui


def complete(scenario, runner_type=simulation.SimRunner, **settings):
    device, config, runner, probe, ui = environment(scenario, runner_type, **settings)
    workflow = execution_flow.Execution(device, config, runner, probe, ui)
    outcome = workflow.execute()
    return outcome, workflow, runner, ui.stream.getvalue()


class WorkshopSafetyMatrix(unittest.TestCase):
    def test_material_setting_changes_reject_approved_work_before_mutation(self):
        changes = {
            "sample_bytes": 2 * constants.MIB, "scratch_bytes": 2 * constants.MIB,
            "self_test": "none", "timeout": 11.0, "selftest_timeout": 600.0,
            "poll_seconds": 5.0, "max_temperature": 55.0, "recovery": "off",
            "retries": 0, "read_engine": "psync", "read_depth": 8,
            "full_read_required": True, "watch_seconds": 5.0,
            "stall_seconds": 60.0, "cooldown_seconds": 120.0,
        }
        for scenario in FAMILIES:
            for name, value in changes.items():
                with self.subTest(scenario=scenario, setting=name):
                    device, config, runner, probe, ui = environment(scenario)
                    workflow = execution_flow.Execution(device, config, runner, probe, ui)
                    setattr(config, name, value)
                    outcome = workflow.execute()
                    self.assertFalse(outcome.verdict.startswith("PASS"), ui.stream.getvalue())
                    self.assertEqual(outcome.written_bytes, 0)
                    self.assertFalse(any(command_contracts.command_effect(argv) in
                                         ("metadata", "payload-write", "deallocate", "detach")
                                         for argv in runner.history))

    def test_each_omitted_required_stage_remains_an_acceptance_gap(self):
        for scenario in FAMILIES:
            device, config, _runner, _probe, _ui = environment(scenario)
            requirements = plan_model.plan_requirements(device, config)
            # Baseline/post and mandatory cleanup cannot be disabled. All other
            # required operations must remain required when the user omits them.
            for key in sorted(requirements - {"baseline", "post", "teardown"}):
                with self.subTest(scenario=scenario, omitted=key):
                    outcome, workflow, _runner, text = complete(
                        scenario, step_overrides={key: "off"})
                    self.assertIn(key, workflow.required_steps)
                    self.assertIn(key, outcome.required_missing, text)
                    self.assertFalse(outcome.verdict.startswith("PASS"), text)
                    self.assertNotIn(key, {row.split(":", 1)[0] for row in outcome.completed})

    def test_single_tool_loss_cannot_erase_original_requirements(self):
        programs = ("parted", "partprobe", "wipefs", "udevadm", "blockdev",
                    "fio", "dd", "mkfs.ext4", "e2fsck", "sg_sync", "nvme")
        for scenario in FAMILIES:
            device, config, _runner, _probe, _ui = environment(scenario)
            required = plan_model.plan_requirements(device, config)
            for program in programs:
                with self.subTest(scenario=scenario, unavailable=program):
                    class MissingProgram(simulation.SimRunner):
                        def available(self, name):
                            return name != program and super().available(name)
                    outcome, workflow, runner, text = complete(scenario, MissingProgram)
                    self.assertEqual(workflow.required_steps, set(required))
                    selected = {row.key for row in workflow.plan}
                    omitted = required - selected
                    self.assertTrue(omitted.issubset(set(outcome.required_missing)), text)
                    if omitted:
                        self.assertFalse(outcome.verdict.startswith("PASS"), text)
                    # Available substitutes may complete a requirement, but the
                    # missing executable itself must never be dispatched.
                    self.assertFalse(any(argv and argv[0] == program for argv in runner.history), text)

    def test_restricted_families_cannot_select_forbidden_effects(self):
        cases = {
            "encrypted-layout": {"metadata", "payload", "deallocate"},
            "inactive-member": {"metadata", "payload", "deallocate"},
            "unknown-media": {"metadata", "payload", "deallocate"},
            "emc-520": {"metadata", "payload", "deallocate", "read", "self-test", "detach"},
            "sun-disk": {"metadata", "payload", "deallocate", "self-test", "detach"},
            "usb-limited": {"metadata", "payload", "deallocate", "read", "self-test", "detach"},
            "sed-locked": {"metadata", "payload", "deallocate", "read", "self-test", "detach"},
        }
        for scenario, forbidden in cases.items():
            for state in ("auto", "on", "off"):
                with self.subTest(scenario=scenario, selection=state):
                    device, config, _runner, _probe, _ui = environment(
                        scenario, discard=True, self_test="both",
                        step_overrides={spec.key: state for spec in operation_catalog.OPERATIONS})
                    self.assertFalse(any(step.effect in forbidden
                                         for step in plan_model.build_plan(device, config)))

    def test_diagnostic_routes_never_dispatch_active_commands(self):
        for scenario in ("emc-520", "usb-limited", "sed-locked",
                         "scsi-8k-native", "nvme-permission-denied"):
            with self.subTest(scenario=scenario):
                outcome, _workflow, runner, text = complete(
                    scenario, discard=True, self_test="both", full_compare=True,
                    step_overrides={spec.key: "on" for spec in operation_catalog.OPERATIONS})
                self.assertFalse(outcome.verdict.startswith("PASS"), text)
                self.assertEqual(outcome.written_bytes, 0)
                self.assertEqual(outcome.read_bytes, 0)
                self.assertTrue(all(command_contracts.command_effect(argv) == "observe" for argv in runner.history), text)

    def test_unreliable_completion_cannot_credit_full_coverage(self):
        faults = ("truncated", "timed_out", "interrupted", "skipped", "nonzero")
        for scenario in ("sata-hdd", "sas-hdd", "sata-ssd", "nvme-ssd", "hpe-hdd"):
            for fault in faults:
                with self.subTest(scenario=scenario, completion=fault):
                    class FaultyCompletion(simulation.SimRunner):
                        injected = 0

                        def run(self, argv, *args, **kwargs):
                            result = super().run(argv, *args, **kwargs)
                            full = argv[0] == "dd" or (argv[0] == "fio" and "--rw=read" in argv)
                            if full and not self.injected:
                                self.injected += 1
                                if fault == "nonzero":
                                    result.returncode = 1
                                else:
                                    setattr(result, fault, True)
                            return result
                    outcome, workflow, runner, text = complete(scenario, FaultyCompletion)
                    self.assertEqual(runner.injected, 1)
                    self.assertFalse(outcome.verdict.startswith("PASS"), text)
                    if scenario in ("sata-hdd", "sas-hdd"):
                        self.assertLess(outcome.full_written_bytes, workflow.device.size)
                        self.assertEqual(sum(argv[0] == "dd" and "if=/dev/zero" in argv
                                             for argv in runner.history), 1,
                                         "An ambiguous write must never be retried automatically")
                    else:
                        self.assertLess(outcome.read_bytes, workflow.device.size)

    def test_policy_and_expectation_changes_invalidate_existing_review(self):
        for scenario in FAMILIES:
            for change in ("geometry", "protection", "policy", "signature", "identity"):
                with self.subTest(scenario=scenario, change=change):
                    device, config, runner, probe, ui = environment(scenario)
                    workflow = execution_flow.Execution(device, config, runner, probe, ui)
                    if change == "geometry":
                        device.block_geometry["size"] += device.logical
                    elif change == "protection":
                        device.protection = {"type": 2, "bytes_per_logical_block": 8,
                                             "kernel": {"read_verify": "1"}}
                    elif change == "policy":
                        config.policy_digest = "changed-after-review"
                    elif change == "signature":
                        device.storage_signatures = [{"type": "crypto_LUKS", "path": device.path,
                                                      "source": "SYNTHETIC late observation"}]
                        runner.device.storage_signatures = copy.deepcopy(device.storage_signatures)
                    else:
                        device.serial = "SYNTHETIC-REPLACEMENT"
                    outcome = workflow.execute()
                    self.assertFalse(outcome.verdict.startswith("PASS"), ui.stream.getvalue())
                    self.assertEqual(outcome.written_bytes, 0)
                    self.assertFalse(any(command_contracts.command_effect(argv) in
                                         ("metadata", "payload-write", "deallocate", "detach")
                                         for argv in runner.history))


if __name__ == "__main__":
    unittest.main()
