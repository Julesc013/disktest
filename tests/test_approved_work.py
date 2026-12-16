"""T10-59. The reviewed rows must feed every downstream projection."""

import unittest
from unittest.mock import patch

from disktest import execution_flow, plan_model, runtime_errors, surface_session, surface_work
from support.workflow import environment


class ApprovedWorkTests(unittest.TestCase):
    def test_full_surface_traverses_the_ranges_bound_to_the_approved_revision(self):
        device, config, runner, probe, ui = environment("hpe-hdd", surface_minimum="full")
        flow = execution_flow.Execution(device, config, runner, probe, ui)
        with patch.object(surface_session, "surface_work", wraps=surface_work) as traversal:
            outcome = flow.execute()
        self.assertEqual(outcome.disposition, "pass", outcome.failures)
        self.assertEqual(flow.evidence.stage_current_ranges("read", "read"), ((0, 2147484160),))
        traversal.ranges.assert_not_called()
        self.assertEqual(plan_model.approved_procedure(config).surface_checkpoints, ((0, 2147484160),))

        device.size += device.logical
        with self.assertRaises(runtime_errors.AuthorityConflict):
            plan_model.validate_approved_plan(device, config)

    def test_validation_execution_and_reporting_do_not_reselect_operations(self):
        device, config, runner, probe, ui = environment("sata-ssd")
        # Each live gate must still check the newly observed target. Count
        # decisions about the original approval separately from those checks.
        gates = []
        check = plan_model.operation_gate_reasons

        def gate(current, config, key):
            before = calls.call_count
            result = check(current, config, key)
            gates.append(calls.call_count - before)
            return result

        with patch.object(plan_model, "operation_states", wraps=plan_model.operation_states) as calls, \
                patch.object(plan_model, "operation_gate_reasons", gate):
            flow = execution_flow.Execution(device, config, runner, probe, ui)
            out = flow.execute()
        self.assertEqual(out.disposition, "pass")
        self.assertEqual(len(out.operation_states), 14)
        self.assertGreater(sum(gates), 0)
        self.assertEqual(calls.call_count - sum(gates), 0)

    def test_approval_compiles_requirements_once_but_live_validation_rechecks(self):
        for scenario, options in (("sata-ssd", {}), ("sata-hdd", {"full_compare": True}),
                                  ("hpe-hdd", {}), ("emc-520", {})):
            with self.subTest(scenario=scenario):
                device, config, *_ = environment(scenario, **options)
                original = config.approved_plan_digest
                with patch.object(plan_model, "plan_requirements", wraps=plan_model.plan_requirements) as compile:
                    self.assertEqual(plan_model.approve_plan(device, config), original)
                    self.assertEqual(compile.call_count, 1)
                    procedure = plan_model.approved_procedure(config)
                    self.assertEqual(procedure.requirements, plan_model.plan_requirements(device, config))
                    compile.reset_mock()
                    self.assertTrue(plan_model.validate_approved_plan(device, config, steps=procedure.selected()))
                    self.assertEqual(compile.call_count, 1)
                    config.timeout += 1
                    with self.assertRaises(runtime_errors.AuthorityConflict):
                        plan_model.validate_approved_plan(device, config, steps=procedure.selected())
                    self.assertEqual(compile.call_count, 2)

    def test_approval_is_detached_and_commands_remain_bound(self):
        device, config, _, _, _ = environment("sata-hdd")
        rows = plan_model.build_plan(device, config)
        rows[0].handler = "zero"
        with self.assertRaises(runtime_errors.AuthorityConflict):
            plan_model.validate_approved_plan(device, config, steps=rows)
        config.timeout += 1
        with self.assertRaises(runtime_errors.AuthorityConflict):
            plan_model.validate_approved_plan(device, config)


class PendingWorkTests(unittest.TestCase):
    def decide(self, keys, settled=(), proved=(), **state):
        from disktest import models, pending_work
        plan = [models.Step(key, key) for key in keys]
        return pending_work.select(plan, set(settled), set(proved), **state)

    def test_final_and_cleanup_order_uses_settlement(self):
        keys = ["post", "teardown", "front", "filesystem", "remove"]
        self.assertEqual(self.decide(keys).key, "front")
        self.assertEqual(self.decide(keys, ["front"]).key, "filesystem")
        self.assertEqual(self.decide(keys, ["front", "filesystem"]).key, "teardown")
        self.assertEqual(self.decide(keys, observe_only=True).key, "post")

    def test_no_new_work_during_custody_loss_or_unsettled_actor(self):
        self.assertEqual(self.decide(["post"], active=True).action, "settle")
        self.assertEqual(self.decide(["post"], fence="replacement").action, "prohibited")
        self.assertEqual(self.decide(["remove"], observe_only=True).action, "assess")
        self.assertEqual(self.decide(["remove"]).action, "blocked")
        self.assertEqual(self.decide(["post"], ["post"], ["post"], post_current=False).action, "refresh")

    def test_settled_failed_zero_cannot_supply_compare(self):
        from disktest import models, pending_work
        plan = [models.Step("compare", "compare", depends_on=("zero",)), models.Step("post", "post")]
        result = pending_work.select(plan, {"zero"}, set())
        self.assertEqual((result.action, result.reasons), ("blocked", ("zero",)))
        self.assertEqual(pending_work.select(plan, {"zero", "compare"}, set()).key, "post")


class ProcedureSelectionTests(unittest.TestCase):
    """T10-43/59. No fallback loop may ignore a scheduling conflict."""

    def test_premature_assess_or_cycle_cannot_dispatch_even_the_first_handler(self):
        from disktest import pending_work
        for action in ("assess", "conflict", "settle"):
            with self.subTest(action=action):
                run = execution_flow.Execution(*environment("sata-ssd"))
                with patch.object(run, "next_work", return_value=pending_work.Decision(action)), \
                        patch.object(run, "run_operation", wraps=run.run_operation) as dispatch:
                    outcome = run.execute()
                self.assertEqual(dispatch.call_count, 0)
                self.assertTrue(outcome.internal_errors)
                self.assertEqual(outcome.assessment.public_verdict.value, "DISKTEST ERROR")

    def test_each_approved_obligation_has_one_traceable_disposition(self):
        for scenario in ("ata-pending", "medium-error", "identity-change", "write-growing-fault", "sata-hdd"):
            with self.subTest(scenario=scenario):
                run = execution_flow.Execution(*environment(scenario))
                rows = run.execute().stage_results
                self.assertCountEqual([s.key for s in run.plan], [r["key"] for r in rows])
                for row in rows:
                    self.assertIs(row.get("attempted"), row["key"] in run._stage_attempts)
                    if not row["attempted"]:
                        self.assertTrue(row["reason"])
                        self.assertNotIn(row["key"], run.outcome.completed)
                if scenario == "identity-change":
                    self.assertNotIn("post", run._stage_attempts)

    def test_required_conditional_long_cannot_disappear_after_a_settled_read_failure(self):
        run = execution_flow.Execution(*environment("medium-error"))
        outcome = run.execute()
        self.assertEqual(outcome.assessment.public_verdict.value, "FAIL")
        self.assertNotIn("read", outcome.completed)
        self.assertIn("long", run._stage_attempts)
        self.assertIn("post", outcome.completed)
        positions = [s["key"] for s in outcome.stage_results]
        self.assertLess(positions.index("read"), positions.index("long"))
        self.assertLess(positions.index("long"), positions.index("post"))

    def test_long_proof_requires_actual_firmware_and_preserves_disqualification(self):
        run = execution_flow.Execution(*environment("medium-error"))
        outcome = run.execute()
        commands = run.runner.history
        starts = [a for a in commands if a[0] == "smartctl" and "-t" in a and "long" in a]
        self.assertEqual(len(starts), 1)
        self.assertIn("long", outcome.completed)
        self.assertNotIn("read", outcome.completed)
        self.assertTrue(outcome.media_failed)
        self.assertEqual(outcome.assessment.public_verdict.value, "FAIL")
        self.assertTrue(run.evidence.current_post())

    def test_independent_test_cannot_escape_operator_or_custody_fences(self):
        for scenario, options in (("medium-error", {"self_test": "none"}), ("cancel", {}),
                                  ("identity-change", {}), ("write-local-fault", {})):
            with self.subTest(scenario=scenario):
                run = execution_flow.Execution(*environment(scenario, **options))
                run.execute()
                self.assertFalse(any("-t" in a and "long" in a for a in run.runner.history))

    def test_new_growth_before_diagnostic_prevents_start_without_hiding_first_failure(self):
        run = execution_flow.Execution(*environment("medium-error"))
        original = run.check_health_delta

        def changed(health, baseline=None):
            if run.active_step and run.active_step.key == "long":
                health = dict(health, attributes={**health["attributes"], "197": 2})
            return original(health, baseline)

        with patch.object(run, "check_health_delta", changed):
            outcome = run.execute()
        self.assertNotIn("long", outcome.completed)
        self.assertFalse(any("-t" in a and "long" in a for a in run.runner.history))
        self.assertIn("post", outcome.completed)
        self.assertEqual(outcome.assessment.public_verdict.value, "FAIL")
        self.assertTrue(any("197 increased: 0 -> 2" in s for s in outcome.failures))


class InitialMediaRestrictionTests(unittest.TestCase):
    """T10-43. Initial adverse evidence must leave safe diagnostics reachable."""

    def test_unchanged_current_pending_retains_rejection_and_approved_diagnostics(self):
        from disktest import command_contracts
        run = execution_flow.Execution(*environment("ata-pending"))
        outcome = run.execute()
        self.assertEqual(outcome.assessment.public_verdict.value, "FAIL")
        self.assertEqual([row["key"] for row in outcome.stage_results if row["attempted"]],
                         ["baseline", "short", "long", "post"])
        self.assertEqual(set(outcome.completed), {"baseline", "short", "long", "post"})
        self.assertEqual([argv[argv.index("-t") + 1] for argv in run.runner.history
                          if argv[0] == "smartctl" and "-t" in argv], ["short", "long"])
        self.assertFalse(any(command_contracts.command_effect(argv) in ("payload-write", "metadata", "deallocate")
                             for argv in run.runner.history))
        self.assertTrue(run.evidence.current_post())
        self.assertTrue(outcome.media_failed)
        self.assertEqual(outcome.written_bytes, 0)

    def test_explicit_omission_does_not_enable_either_self_test(self):
        run = execution_flow.Execution(*environment("ata-pending", self_test="none"))
        outcome = run.execute()
        self.assertEqual(set(outcome.completed), {"baseline", "post"})
        self.assertEqual(outcome.assessment.public_verdict.value, "FAIL")
        self.assertFalse(any("-t" in argv for argv in run.runner.history))

    def test_new_counter_during_recheck_never_starts_diagnostics(self):
        run = execution_flow.Execution(*environment("ata-pending"))
        original = run.check_health_delta
        observations = []

        def growing(health, baseline=None):
            observations.append(health)
            if len(observations) > 1:
                health = dict(health, attributes={**health["attributes"], "197": 5})
            return original(health, baseline)

        with patch.object(run, "check_health_delta", growing):
            outcome = run.execute()
        self.assertGreaterEqual(len(observations), 2)
        self.assertFalse(any("-t" in argv for argv in run.runner.history))
        self.assertEqual(outcome.assessment.public_verdict.value, "FAIL")
        self.assertEqual(outcome.written_bytes, 0)
        self.assertIn("post", outcome.completed)

    def test_untrusted_mixed_or_malformed_health_never_grants_diagnostic_scope(self):
        from disktest import disk_health
        run = execution_flow.Execution(*environment("ata-pending"))
        baseline = run.baseline
        self.assertTrue(disk_health.isolated_ata_sector_rejection(baseline))
        for changed in ({"passed": False}, {"invalid": ["incomplete"]},
                        {"attribute_details": {}}, {"critical_warning": 1},
                        {"attributes": {**baseline["attributes"], "197": True}},
                        {"attributes": {**baseline["attributes"], "187": 1}},
                        {"attribute_details": {**baseline["attribute_details"],
                                               "197": {"name": "Vendor_pending"}}},
                        {"attribute_details": {**baseline["attribute_details"],
                                               "5": {"name": "Reallocated", "when_failed": "now"}}}):
            with self.subTest(changed=changed):
                self.assertFalse(disk_health.isolated_ata_sector_rejection(dict(baseline, **changed)))

    def test_operator_and_custody_restrictions_survive_confirmed_counter(self):
        for flag in ("path_fault", "stopped_unsafe", "thermal_fault"):
            with self.subTest(flag=flag):
                run = execution_flow.Execution(*environment("ata-pending"))
                setattr(run.outcome, flag, True)
                outcome = run.execute()
                self.assertFalse(any("-t" in argv for argv in run.runner.history))
                self.assertFalse(outcome.mutation_attempted)
