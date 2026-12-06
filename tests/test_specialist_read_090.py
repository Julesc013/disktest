"""Specialist preservation retains useful reads without granting acceptance.

All targets and command results are closed synthetic fixtures. No device node
or native storage utility is accessed by these tests.
"""
import dataclasses
import unittest
from unittest import mock

from disktest_core import command_builders, command_contracts, disk_health
from disktest_core import evidence_ledger, execution_flow, models, operation_catalog
from disktest_core import plan_model, policy_rules, result_model, runtime_errors, simulation
from test_qualification_083 import complete, environment


def branded_runner(brand, base=simulation.SimRunner):
    class BrandedRunner(base):
        def __init__(self, scenario, ui=None, heartbeat=15):
            super().__init__(scenario, ui, heartbeat)
            self.device.vendor = brand
    return BrandedRunner


def assert_preserved(test, runner, outcome):
    test.assertEqual(outcome.written_bytes, 0)
    test.assertEqual(outcome.persisted_bytes, 0)
    test.assertFalse(outcome.mutation_attempted)
    for argv in runner.history:
        test.assertEqual(command_contracts.command_effect(argv), "observe", argv)
        test.assertNotIn(argv[0], ("parted", "mkfs.ext4", "mke2fs", "blkdiscard", "sg_start", "sg_sync"), argv)
        test.assertFalse(argv[0] == "smartctl" and ("-t" in argv or "--test" in argv), argv)
        test.assertFalse(argv[:2] == ["nvme", "device-self-test"], argv)


class SpecialistReadTests(unittest.TestCase):
    def test_each_observed_specialist_completes_exact_read_without_qualification(self):
        for brand in ("EMC", "DGC", "SUN", "3PARdata", "HPE 3PAR"):
            with self.subTest(brand=brand):
                out, work, runner, text = complete("sas-hdd", branded_runner(brand))
                self.assertEqual([step.key for step in work.plan], ["baseline", "read", "post"])
                self.assertEqual(work.required_steps, {"baseline", "read", "post"})
                self.assertEqual(out.read_bytes, work.device.size)
                self.assertEqual(out.required_missing, [])
                self.assertEqual(out.disposition, "transfer-local")
                self.assertEqual(result_model.outcome_exit(out), 4)
                self.assertIn("specialist acceptance remains", " ".join(text.split()))
                self.assertTrue(out.assessment.open_notices)
                assert_preserved(self, runner, out)

    def test_read_needs_no_destructive_consent_and_uses_readonly_target_pin(self):
        dev, config, runner, probe, ui = environment("sas-hdd", branded_runner("EMC"))
        config.allow_destructive = False
        plan_model.approve_plan(dev, config)
        work = execution_flow.Execution(dev, config, runner, probe, ui)
        with mock.patch.object(work, "pin", wraps=work.pin) as pin:
            out = work.execute()
        self.assertEqual(out.disposition, "transfer-local")
        self.assertTrue(pin.called)
        self.assertTrue(all(call.args[2] is False for call in pin.call_args_list))
        assert_preserved(self, runner, out)

    def test_builtin_specialist_destinations_only_allow_preservation_operations(self):
        dev = simulation.simulated_device("sata-hdd")
        for platform in policy_rules.PLATFORMS:
            if not policy_rules.preservation_platform(platform):
                continue
            with self.subTest(platform=platform):
                config = models.Config(platform=platform)
                policy = plan_model.derive_policy(dev, config)
                self.assertEqual(policy.profile, "read")
                self.assertEqual(policy.allowed_operations, ("baseline", "read", "post"))
                self.assertTrue(policy.transfer_required)
                self.assertEqual([step.key for step in plan_model.build_plan(dev, config)], ["baseline", "read", "post"])

    def test_site_hard_route_or_inventory_cap_still_prevents_local_reads(self):
        for effect in ({"route_to": "emc-vnx2"}, {"route_to": "sun-fc"},
                       {"max_profile": "inventory"}):
            with self.subTest(effect=effect):
                data = {"rules": [{"id": "site", "match": {}, "effect": effect,
                                  "reason": "Synthetic mandatory site route", "sources": ["project"]}]}
                out, work, runner, _text = complete("sun-disk", policy_data=data)
                self.assertEqual(work.policy.profile, "inventory")
                self.assertEqual(out.read_bytes, 0)
                self.assertFalse(any(argv[0] in ("dd", "fio") and "--version" not in argv for argv in runner.history))
                assert_preserved(self, runner, out)

    def test_requested_forbidden_effects_remain_missing_requirements(self):
        cases = (({"full_write_required": "yes"}, {"zero", "compare"}),
                 ({"full_compare": True}, {"zero", "compare"}),
                 ({"self_test": "both"}, {"short", "long"}),
                 ({"self_test": "long"}, {"long"}),
                 ({"discard": True}, {"discard"}),
                 ({"remove": "scsi"}, {"remove"}),
                 ({"step_overrides": {"short": "on", "prepare": "on"}}, {"short", "prepare"}))
        for changes, required in cases:
            with self.subTest(changes=changes):
                out, work, runner, _text = complete("sun-disk", **changes)
                self.assertEqual(out.read_bytes, work.device.size)
                self.assertTrue(required <= set(out.required_missing))
                self.assertEqual(out.disposition, "hold-incomplete")
                assert_preserved(self, runner, out)

    def test_site_firmware_and_write_obligations_survive_read_cap(self):
        data = {"rules": [{"id": "required", "match": {},
                          "effect": {"require_full_write": True, "require_self_tests": ["short", "long"]},
                          "reason": "Synthetic required checks", "sources": ["project"]}]}
        out, work, runner, _text = complete("sun-disk", policy_data=data)
        self.assertEqual(out.read_bytes, work.device.size)
        self.assertTrue({"zero", "compare", "short", "long"} <= set(out.required_missing))
        assert_preserved(self, runner, out)

    def test_cap_cannot_be_reenabled_by_every_step_or_effect_selection(self):
        out, work, runner, _text = complete("sun-disk", discard=True, remove="scsi", self_test="both",
            step_overrides={spec.key: "on" for spec in operation_catalog.OPERATIONS})
        self.assertEqual([step.key for step in work.plan], ["baseline", "read", "post"])
        self.assertEqual(out.read_bytes, work.device.size)
        self.assertFalse(out.verdict.startswith("PASS"))
        assert_preserved(self, runner, out)

    def test_missing_short_or_zero_capacity_never_becomes_full_read(self):
        dev = simulation.simulated_device("sun-disk")
        for changes in ({"size": 0}, {"size": dev.size - 1}, {"logical": 520},
                        {"block_geometry": {"logical": 512, "size": dev.size + 512}},
                        {"serial": "", "wwn": ""}, {"mounts": ["/synthetic-in-use"]},
                        {"holders": ["dm-synthetic"]}, {"aliases": ["/dev/other-synthetic"]}):
            with self.subTest(changes=changes):
                altered = dataclasses.replace(dev, **changes)
                policy = plan_model.derive_policy(altered, models.Config())
                self.assertEqual(policy.profile, "inventory")
                self.assertNotIn("read", {step.key for step in plan_model.build_plan(altered, models.Config())})

    def test_incomplete_successful_native_read_does_not_credit_full_coverage(self):
        class ShortRead(simulation.SimRunner):
            def run(self, argv, *args, **kwargs):
                result = super().run(argv, *args, **kwargs)
                if argv[0] == "dd" and "of=/dev/null" in argv:
                    result.stdout, result.stderr = "", "512 bytes copied\n"
                return result
        out, _work, runner, _text = complete("sun-disk", ShortRead)
        self.assertEqual(out.read_bytes, 0)
        self.assertIn("read", out.required_missing)
        self.assertNotIn(out.disposition, ("pass", "transfer-local"))
        assert_preserved(self, runner, out)

    def test_no_read_tool_retains_missing_read_and_does_not_start_firmware_fallback(self):
        class NoReader(simulation.SimRunner):
            def available(self, name):
                return name not in ("dd", "fio") and super().available(name)
        out, work, runner, _text = complete("sun-disk", NoReader)
        self.assertEqual(out.read_bytes, 0)
        self.assertIn("read", out.required_missing)
        self.assertNotIn("long", {step.key for step in work.plan})
        self.assertEqual(out.disposition, "hold-incomplete")
        assert_preserved(self, runner, out)

    def test_direct_operation_and_payload_boundaries_reject_forbidden_work(self):
        dev, config, runner, probe, ui = environment("sun-disk")
        work = execution_flow.Execution(dev, config, runner, probe, ui)
        count = len(runner.history)
        for spec in operation_catalog.OPERATIONS:
            if spec.key in operation_catalog.PRESERVATION_OPERATIONS:
                continue
            with self.subTest(operation=spec.key), self.assertRaises(runtime_errors.AuthorityConflict):
                work.run_operation(models.Step(spec.key, spec.title))
        with self.assertRaises(runtime_errors.AuthorityConflict):
            work.required(command_builders.zero_command(dev.path, dev.size, dev, config))
        with self.assertRaises(runtime_errors.AuthorityConflict):
            work.run_selftest("short")
        with self.assertRaises(runtime_errors.AuthorityConflict):
            work.detach()
        self.assertEqual(len(runner.history), count)
        self.assertFalse(work.outcome.mutation_attempted)

    def test_material_cap_or_transfer_change_invalidates_approval(self):
        dev, config, _runner, _probe, _ui = environment("sun-disk")
        policy = plan_model.derive_policy(dev, config)
        for changed in (dataclasses.replace(policy, allowed_operations=()),
                        dataclasses.replace(policy, transfer_required=False),
                        dataclasses.replace(policy, intended_system_gaps=())):
            with self.subTest(changed=changed), self.assertRaises(runtime_errors.CheckError):
                plan_model.validate_approved_plan(dev, config, changed)

    def test_brand_annotation_cannot_erase_observed_specialist_evidence(self):
        dev = simulation.simulated_device("sun-disk")
        for brand in ("generic", "HP", "Dell", ""):
            with self.subTest(brand=brand):
                policy = plan_model.derive_policy(dev, models.Config(brand=brand))
                self.assertIn("sun", disk_health.brand_flags(dev, brand))
                self.assertEqual(policy.allowed_operations, operation_catalog.PRESERVATION_OPERATIONS)

    def test_only_sourced_intended_system_obligations_can_remain_deferred(self):
        for settings in ({}, {"platform": "emc-vnx2"}, {"target_system": "Sun Solaris"},
                         {"target_system": "Unclassified synthetic workshop label"}):
            with self.subTest(settings=settings):
                out, work, _runner, _text = complete("sun-disk", **settings)
                self.assertEqual(out.disposition, "transfer-local")
                self.assertTrue(work.policy.intended_system_gaps)
                self.assertTrue(set(work.policy.intended_system_gaps) <= set(work.policy.acceptance_gaps))
                self.assertFalse(work.evidence.open_findings())
                # A late evidence limitation need not have a separate finding
                # record. Adding it to the general gap list must not make it
                # deferrable as an intended-system obligation.
                gap = "Synthetic missing native health evidence"
                work.policy.acceptance_gaps.append(gap)
                out.limitations.append(gap)
                self.assertNotIn(gap, work.policy.intended_system_gaps)
                self.assertEqual(work.conclude(), "HOLD INCOMPLETE")
                self.assertEqual(out.disposition, "hold-incomplete")
                self.assertIn(gap, out.assessment.open_notices)
                self.assertEqual(out.required_missing, [])

    def test_transfer_requirement_independently_prevents_false_pass(self):
        out = result_model.Outcome(completed=["baseline", "read", "post"], read_bytes=4096)
        ledger = evidence_ledger.EvidenceLedger(out, 4096)
        result = ledger.assess({"baseline", "read", "post"}, "read", transfer_required=True)
        self.assertEqual(result.disposition, "transfer-local")
        self.assertEqual(result.exit_code, 4)
        out.limitations.append("A separate unresolved native warning")
        self.assertEqual(ledger.assess({"baseline", "read", "post"}, "read", True).disposition, "hold-incomplete")
        out.limitations.clear()
        out.read_bytes = 0
        self.assertEqual(ledger.assess({"baseline", "read", "post"}, "read", True).disposition, "hold-incomplete")


if __name__ == "__main__":
    unittest.main()
