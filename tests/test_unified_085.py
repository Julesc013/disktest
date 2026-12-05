"""Unified workshop selection and reviewed firmware fallback; synthetic only.

These cases exercise the ordinary planner, approval binding and executor. They
never open a physical block device and make no hardware qualification claim.
"""
import copy
import dataclasses
import unittest

from disktest_core import command_contracts
from disktest_core import execution_flow
from disktest_core import models
from disktest_core import operation_catalog
from disktest_core import plan_model
from disktest_core import reporting
from disktest_core import result_model
from disktest_core import simulation

from test_qualification_083 import complete, environment


def selected(device, config):
    return {step.key: step for step in plan_model.build_plan(device, config)}


def long_commands(runner):
    return [argv for argv in runner.history
            if argv[0] == "smartctl" and "-t" in argv and "long" in argv
            or argv[:2] == ["nvme", "device-self-test"] and "2" in argv]


class UnifiedWorkshop085(unittest.TestCase):
    def test_hpe_hdd_default_completes_samples_metadata_and_full_read(self):
        outcome, workflow, runner, text = complete("hpe-hdd")
        self.assertEqual(workflow.policy.profile, "hdd")
        self.assertTrue({"prepare", "front", "filesystem", "teardown", "tail", "read"}
                        <= set(outcome.completed), text)
        self.assertEqual(outcome.full_written_bytes, 0)
        self.assertEqual(outcome.read_bytes, workflow.device.size)
        self.assertGreater(outcome.written_bytes, 0)
        self.assertGreater(outcome.compared_bytes, 0)
        self.assertTrue(outcome.verdict.startswith("PASS"), text)
        self.assertNotIn("zero", workflow.required_steps)
        self.assertFalse(any("if=/dev/zero" in argv for argv in runner.history))

    def test_hpe_full_zero_selection_is_optional_and_has_ordinary_comparison_rules(self):
        for changes, compared in (({"step_overrides": {"zero": "on"}}, False),
                                  ({"full_write_required": "yes"}, True),
                                  ({"full_compare": True}, True),
                                  ({"policy_data": {"rules": [{"id": "full", "match": {},
                                      "effect": {"require_full_write": True},
                                      "reason": "Synthetic customer order", "sources": ["project"]}]}}, True)):
            with self.subTest(changes=changes):
                outcome, workflow, runner, text = complete("hpe-hdd", **changes)
                self.assertTrue(outcome.verdict.startswith("PASS"), text)
                self.assertEqual(outcome.full_written_bytes, workflow.device.size)
                self.assertEqual(outcome.persisted_bytes, workflow.device.size)
                self.assertEqual(outcome.full_compared_bytes, workflow.device.size if compared else 0)
                self.assertNotIn("read", {step.key for step in workflow.plan})
                self.assertNotIn("tail", {step.key for step in workflow.plan})
                self.assertTrue(any("if=/dev/zero" in argv for argv in runner.history))

    def test_explicit_full_read_remains_alongside_hpe_full_write(self):
        outcome, workflow, _runner, text = complete("hpe-hdd", full_write_required="yes",
                                                  full_read_required=True)
        self.assertTrue(outcome.verdict.startswith("PASS"), text)
        self.assertEqual(outcome.full_compared_bytes, workflow.device.size)
        # A complete comparison satisfies the requested full read without a
        # redundant second read stage.
        self.assertTrue("read" in outcome.completed or "compare" in outcome.completed)

    def test_hpe_ssd_has_common_samples_read_and_explicit_discard(self):
        for discard in (False, True):
            with self.subTest(discard=discard):
                outcome, workflow, runner, text = complete("hpe-ssd", discard=discard)
                self.assertEqual(workflow.policy.profile, "ssd")
                self.assertTrue(outcome.verdict.startswith("PASS"), text)
                self.assertTrue({"front", "tail", "read"} <= set(outcome.completed))
                self.assertEqual(outcome.full_written_bytes, 0)
                self.assertEqual(any(argv[0] == "blkdiscard" for argv in runner.history), discard)

    def test_hpe_sample_and_full_write_require_ordinary_destructive_authority(self):
        for full in (False, True):
            with self.subTest(full=full):
                device, config, runner, probe, ui = environment("hpe-hdd", full_write_required="yes" if full else "unknown")
                config.allow_destructive = False
                plan_model.approve_plan(device, config)
                outcome = execution_flow.Execution(device, config, runner, probe, ui).execute()
                self.assertFalse(outcome.verdict.startswith("PASS"))
                self.assertEqual(outcome.written_bytes, 0)
                self.assertFalse(any(command_contracts.command_effect(argv) in ("metadata", "payload-write", "deallocate")
                                     for argv in runner.history))

    def test_real_restrictions_still_win_over_hpe_brand_and_all_step_overrides(self):
        for scenario in ("sed-locked", "encrypted-layout", "emc-520", "sun-disk", "unknown-media"):
            with self.subTest(scenario=scenario):
                device, config, _runner, _probe, _ui = environment(scenario, brand="HPE",
                    full_write_required="yes", discard=True,
                    step_overrides={key: "on" for key in operation_catalog.ACTIVE_OPERATIONS})
                self.assertFalse(any(step.effect in ("metadata", "payload", "deallocate")
                                     for step in plan_model.build_plan(device, config)))
        original = simulation.simulated_device("hpe-hdd")
        for changes in ({"mounts": ["/SYNTHETIC-MOUNT"]}, {"holders": ["dm-SYNTHETIC"]},
                        {"logical": 520}, {"serial": "", "wwn": ""}, {"readonly": True}):
            with self.subTest(changes=changes):
                device = dataclasses.replace(original, **changes)
                config = models.Config(full_write_required="yes", allow_destructive=True,
                    step_overrides={key: "on" for key in operation_catalog.ACTIVE_OPERATIONS})
                self.assertFalse(any(step.effect in ("metadata", "payload", "deallocate")
                                     for step in plan_model.build_plan(device, config)))

    def test_hpe_explicit_site_read_cap_preserves_missing_full_write_requirement(self):
        device = simulation.simulated_device("hpe-hdd")
        config = models.Config(full_write_required="yes", policy_data={"rules": [{
            "id": "read-only", "match": {}, "effect": {"max_profile": "read"},
            "reason": "Synthetic site restriction", "sources": ["project"]}]})
        policy = plan_model.derive_policy(device, config)
        self.assertEqual(policy.profile, "read")
        self.assertFalse(any(step.mutation for step in plan_model.build_plan(device, config, policy)))
        self.assertTrue({"zero", "compare"} <= plan_model.plan_requirements(device, config, policy))


class ConditionalFirmware085(unittest.TestCase):
    def test_default_long_is_reviewed_conditional_and_never_fabricated_completion(self):
        for scenario in ("sata-hdd", "sata-ssd", "nvme-ssd", "hpe-hdd", "hpe-ssd"):
            with self.subTest(scenario=scenario):
                outcome, workflow, runner, text = complete(scenario)
                fallback = next(step for step in workflow.plan if step.key == "long")
                self.assertEqual(fallback.condition, "host-coverage-incomplete")
                self.assertNotIn("long", workflow.required_steps)
                self.assertNotIn("long", outcome.completed)
                self.assertEqual(next(row["status"] for row in outcome.stage_results if row["key"] == "long"), "NOT NEEDED")
                self.assertFalse(long_commands(runner), text)
                self.assertTrue(outcome.verdict.startswith("PASS"), text)

    def test_missing_host_tools_still_runs_reviewed_long_without_host_credit(self):
        outcome, workflow, runner, text = complete("missing-host-tools")
        self.assertIn("long", outcome.completed, text)
        self.assertTrue(long_commands(runner))
        self.assertTrue({"zero", "front"} <= set(outcome.required_missing))
        self.assertEqual(outcome.full_written_bytes, 0)
        self.assertEqual(outcome.read_bytes, 0)
        self.assertFalse(outcome.verdict.startswith("PASS"), text)

    def test_late_read_capability_rejection_uses_existing_approved_long_scope(self):
        device, config, runner, probe, ui = environment("read-backend-unavailable")
        before = config.approved_plan_digest
        planned = selected(device, config)
        self.assertEqual(planned["long"].condition, "host-coverage-incomplete")
        workflow = execution_flow.Execution(device, config, runner, probe, ui)
        outcome = workflow.execute()
        self.assertEqual(config.approved_plan_digest, before)
        self.assertIn("long", outcome.completed, ui.stream.getvalue())
        self.assertTrue(long_commands(runner))
        self.assertNotIn("read", outcome.completed)
        self.assertIn("read", outcome.required_missing)
        self.assertLess(outcome.read_bytes, device.size)
        self.assertFalse(reporting.completed_host_coverage(outcome, device.size))
        self.assertFalse(outcome.verdict.startswith("PASS"))

    def test_material_condition_change_invalidates_start_approval(self):
        device, config, runner, probe, ui = environment("sata-hdd")
        workflow = execution_flow.Execution(device, config, runner, probe, ui)
        next(step for step in workflow.plan if step.key == "long").condition = ""
        outcome = workflow.execute()
        self.assertFalse(outcome.verdict.startswith("PASS"))
        self.assertEqual(outcome.written_bytes, 0)
        self.assertFalse(long_commands(runner))

    def test_explicit_none_or_long_off_does_not_add_firmware_work(self):
        for changes in ({"self_test": "none"}, {"step_overrides": {"long": "off"}}):
            with self.subTest(changes=changes):
                outcome, workflow, runner, _text = complete("missing-host-tools", **changes)
                self.assertNotIn("long", {step.key for step in workflow.plan})
                self.assertFalse(long_commands(runner))
                self.assertNotIn("long", outcome.completed)

    def test_explicit_or_site_required_long_runs_after_completed_host_coverage(self):
        for changes in ({"self_test": "long"}, {"self_test": "both"},
                        {"step_overrides": {"long": "on"}},
                        {"policy_data": {"rules": [{"id": "long-required", "match": {},
                         "effect": {"require_self_tests": ["long"]},
                         "reason": "Synthetic order", "sources": ["project"]}]}}):
            with self.subTest(changes=changes):
                outcome, workflow, runner, text = complete("sata-hdd", **changes)
                self.assertEqual(next(step for step in workflow.plan if step.key == "long").condition, "")
                self.assertIn("long", outcome.completed, text)
                self.assertTrue(long_commands(runner))
                self.assertEqual(outcome.full_written_bytes, workflow.device.size)

    def test_unknown_unsupported_or_unsafe_firmware_never_becomes_a_fallback(self):
        for supported in (False, None):
            device = dataclasses.replace(simulation.simulated_device("sata-hdd"), selftest_supported=supported)
            config = models.Config(step_overrides={"zero": "off", "read": "off"})
            self.assertNotIn("long", selected(device, config))
        for scenario in ("diagnostic-gap", "sed-locked", "emc-520"):
            with self.subTest(scenario=scenario):
                device, config, _runner, _probe, _ui = environment(scenario)
                self.assertNotIn("long", selected(device, config))
        outcome, _workflow, runner, text = complete("ata-pending")
        self.assertNotIn("long", outcome.completed, text)
        self.assertFalse(long_commands(runner))

    def test_real_fault_or_ambiguous_read_failure_never_launches_fallback(self):
        cases = (("Input/output error", {}), ("Unclassified command error", {}),
                 ("Command deadline reached", {"timed_out": True}),
                 ("Incomplete native output", {"truncated": True}))
        for message, flags in cases:
            with self.subTest(message=message):
                class RejectedRead(simulation.SimRunner):
                    rejected_reads = 0

                    def run(self, argv, **kwargs):
                        result = super().run(argv, **kwargs)
                        if (argv[0] == "fio" and "--rw=read" in argv
                                or argv[0] == "dd" and "of=/dev/null" in argv):
                            self.rejected_reads += 1
                            result.returncode, result.stdout, result.stderr = 1, "", message
                            for name, value in flags.items():
                                setattr(result, name, value)
                        return result
                outcome, _workflow, runner, text = complete("sata-ssd", RejectedRead)
                self.assertGreater(runner.rejected_reads, 0, "The intended read fault must actually be injected: " + text)
                self.assertNotIn("long", outcome.completed, text)
                self.assertFalse(long_commands(runner), text)
                self.assertFalse(outcome.verdict.startswith("PASS"))

    def test_only_complete_exact_host_stage_can_suppress_fallback(self):
        capacity = 4096
        for key, fields in (("zero", {"full_written_bytes": capacity, "persisted_bytes": capacity}),
                            ("read", {"read_bytes": capacity}),
                            ("compare", {"full_compared_bytes": capacity})):
            with self.subTest(key=key):
                outcome = result_model.Outcome(completed=[key], **fields)
                self.assertTrue(reporting.completed_host_coverage(outcome, capacity))
                for completed in ([], [key + ":limited"], ["front", "tail"]):
                    altered = dataclasses.replace(outcome, completed=completed)
                    self.assertFalse(reporting.completed_host_coverage(altered, capacity))
                for field in fields:
                    for value in (capacity - 1, capacity + 1, float(capacity), True):
                        altered = copy.deepcopy(outcome)
                        setattr(altered, field, value)
                        self.assertFalse(reporting.completed_host_coverage(altered, capacity))
                for invalid_capacity in (0, -1, True, float(capacity)):
                    self.assertFalse(reporting.completed_host_coverage(outcome, invalid_capacity))


if __name__ == "__main__":
    unittest.main()
