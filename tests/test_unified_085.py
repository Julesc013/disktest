"""Unified workshop selection and reviewed firmware fallback; synthetic only.

These cases exercise the ordinary planner, approval binding and executor. They
never open a physical block device and make no hardware qualification claim.
"""
import copy
import dataclasses
import unittest

from disktest import command_contracts
from disktest import admission
from disktest import disk_health
from disktest import execution_flow
from disktest import models
from disktest import operation_catalog
from disktest import plan_model
from disktest import policy_rules
from disktest import evidence_ledger
from disktest import result_model
from disktest import simulation

from support.workflow import complete, environment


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

    def test_hpe_selected_or_required_full_zero_uses_ordinary_coverage(self):
        for changes, compared in (({"step_overrides": {"zero": "on"}}, False),
                                  ({"full_write_required": "yes"}, True),
                                  ({"full_compare": True}, True),
                                  ({"policy_data": {"rules": [{"id": "full", "match": {},
                                      "effect": {"require_full_write": True},
                                      "reason": "Synthetic customer order", "sources": ["project"]}]}}, True)):
            with self.subTest(changes=changes):
                outcome, workflow, runner, text = complete("hpe-hdd", **changes)
                self.assertTrue(outcome.verdict.startswith("PASS"), text)
                self.assertIn("zero", workflow.required_steps)
                self.assertIn("zero", outcome.completed)
                self.assertEqual(outcome.full_written_bytes, workflow.device.size)
                if compared:
                    self.assertIn("compare", outcome.completed)
                    self.assertEqual(outcome.full_compared_bytes, workflow.device.size)
                    self.assertTrue(any(argv[0] == "fio" and "--readonly" in argv
                                        and "--verify_pattern=0x00" in argv and "--rw=read" in argv
                                        for argv in runner.history), text)
                else:
                    self.assertEqual(outcome.full_compared_bytes, 0)
                keys = {step.key for step in workflow.plan}
                self.assertIn("zero", keys)
                self.assertNotIn("read", keys)
                self.assertTrue(any("if=/dev/zero" in argv for argv in runner.history))
                self.assertFalse(outcome.required_missing, text)

    def test_explicit_full_read_remains_alongside_required_hpe_zero_and_comparison(self):
        outcome, workflow, runner, text = complete("hpe-hdd", full_write_required="yes",
                                                  step_overrides={"read": "on"})
        self.assertTrue(outcome.verdict.startswith("PASS"), text)
        self.assertEqual(outcome.read_bytes, workflow.device.size)
        self.assertEqual(outcome.full_written_bytes, workflow.device.size)
        self.assertEqual(outcome.full_compared_bytes, workflow.device.size)
        self.assertTrue({"read", "zero", "compare"} <= set(outcome.completed))
        self.assertTrue(any("if=/dev/zero" in argv for argv in runner.history))

    def test_hpe_disabled_required_zero_keeps_read_and_missing_write_evidence(self):
        outcome, workflow, runner, text = complete("hpe-hdd", full_write_required="yes",
                                                  step_overrides={"zero": "off"})
        self.assertFalse(outcome.verdict.startswith("PASS"), text)
        self.assertEqual(outcome.read_bytes, workflow.device.size)
        self.assertTrue({"zero", "compare"} <= set(outcome.required_missing))
        self.assertEqual(outcome.full_written_bytes, 0)
        self.assertFalse(any("if=/dev/zero" in argv for argv in runner.history))

    def test_ordinary_oem_labels_do_not_impose_a_payload_write_veto(self):
        original = simulation.simulated_device("sata-hdd")
        for vendor in ("HP", "hpe", "Hewlett Packard", "Dell", "Seagate"):
            with self.subTest(vendor=vendor):
                device = dataclasses.replace(original, vendor=vendor)
                config = models.Config(full_write_required="yes")
                self.assertTrue({"zero", "compare"} <= set(selected(device, config)))

    def test_3par_evidence_cannot_be_overridden_by_an_ordinary_hp_label(self):
        original = simulation.simulated_device("hpe-hdd")
        cases = (({"vendor": "3PARdata"}, "HPE"),
                 ({"model": "hPe 3pAr fixture"}, "HP"),
                 ({"kernel_identity": {"vendor": "3PARdata"}}, "generic"),
                 ({}, "HPE 3PAR"))
        for changes, brand in cases:
            with self.subTest(changes=changes, brand=brand):
                device = dataclasses.replace(original, **changes)
                config = models.Config(brand=brand, allow_destructive=True,
                    full_write_required="yes", discard=True,
                    step_overrides={key: "on" for key in operation_catalog.ACTIVE_OPERATIONS})
                self.assertIn("3par", disk_health.brand_flags(device, brand))
                policy = plan_model.derive_policy(device, config)
                self.assertEqual(policy.profile, "read")
                self.assertTrue(policy.transfer_required)
                self.assertEqual(set(selected(device, config)), {"baseline", "read", "post"})
                self.assertIn("hp-3par", policy_rules.routing_decision(device, config)["routes"])
                self.assertEqual(admission.exception_candidates(device, config), [])

    def test_3par_classification_uses_known_tokens_not_incidental_substrings(self):
        original = simulation.simulated_device("sata-hdd")
        for model in ("SIM-13PARTS", "SIM-3PARENT", "SIM-3PARALLEL"):
            with self.subTest(model=model):
                device = dataclasses.replace(original, model=model)
                self.assertNotIn("3par", disk_health.brand_flags(device))
                self.assertIn("zero", selected(device, models.Config()))

    def test_3par_does_not_offer_the_ordinary_inactive_layout_exception(self):
        device = simulation.simulated_device("hpe-hdd")
        device.storage_signatures = [{"type": "LVM2_member", "path": device.path,
                                      "source": "synthetic fixture"}]
        self.assertTrue(admission.exception_candidates(device, models.Config()))
        self.assertEqual(admission.exception_candidates(device, models.Config(brand="HPE 3PAR")), [])

    def test_3par_execution_reads_but_keeps_forbidden_requested_work_missing(self):
        outcome, workflow, runner, text = complete("hpe-hdd", brand="HPE 3PAR",
            full_write_required="yes",
            step_overrides={key: "on" for key in operation_catalog.ACTIVE_OPERATIONS})
        self.assertEqual(outcome.verdict, "BLOCKED — REQUIRED EVIDENCE OR ACCEPTANCE", text)
        self.assertTrue({"zero", "compare"} <= set(outcome.required_missing))
        self.assertEqual(outcome.read_bytes, workflow.device.size)
        self.assertEqual([step.key for step in workflow.plan], ["baseline", "read", "post"])
        self.assertFalse(any(command_contracts.command_effect(argv) in
                             ("metadata", "payload-write", "deallocate", "detach")
                             for argv in runner.history), text)
        self.assertTrue(any(argv[0] == "dd" and "of=/dev/null" in argv for argv in runner.history), text)

    def test_recorded_3par_system_requires_its_specialist_route(self):
        original = simulation.simulated_device("hpe-hdd")
        for target in ("HP 3PAR", "HPE 3PAR", "3PAR", "hp-3par"):
            with self.subTest(target=target):
                config = models.Config(target_system=target, full_write_required="yes")
                policy = plan_model.derive_policy(original, config)
                self.assertEqual(policy.profile, "read")
                self.assertTrue(policy.transfer_required)
                self.assertFalse(any(step.mutation for step in selected(original, config).values()))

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
        self.assertFalse(workflow.evidence.completed_host_pass())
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

    def test_confirmed_initial_media_rejection_retains_independent_firmware_scope(self):
        outcome, workflow, runner, text = complete("ata-pending")
        self.assertEqual(outcome.disposition, "fail-drive", text)
        self.assertIn("long", outcome.completed, text)
        self.assertEqual(len(long_commands(runner)), 1)
        self.assertTrue(workflow.evidence.current_post())
        self.assertFalse(outcome.mutation_attempted)
        outcome, _workflow, runner, text = complete("ata-pending", step_overrides={"long": "off"})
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
        for scenario in ("sata-hdd", "sata-ssd"):
            outcome, workflow, runner, text = complete(scenario)
            with self.subTest(scenario=scenario):
                self.assertTrue(workflow.evidence.completed_host_pass(), text)
                # The public mutable projection is not execution authority.
                outcome.completed.clear()
                outcome.read_bytes = 0
                outcome.full_written_bytes = 0
                self.assertTrue(workflow.evidence.completed_host_pass())
        for capacity in (4096, 0, -1, True, float(4096)):
            forged = result_model.Outcome(completed=["read"], read_bytes=4096)
            self.assertFalse(evidence_ledger.EvidenceLedger(forged, capacity).completed_host_pass())


if __name__ == "__main__":
    unittest.main()
