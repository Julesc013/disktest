"""T10-59. The reviewed rows must feed every downstream projection."""

import unittest
from unittest.mock import patch

from disktest_core import execution_flow, plan_model, runtime_errors
from test_qualification_083 import environment


class ApprovedWorkTests(unittest.TestCase):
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
        from disktest_core import models, pending_work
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
        from disktest_core import models, pending_work
        plan = [models.Step("compare", "compare", depends_on=("zero",)), models.Step("post", "post")]
        result = pending_work.select(plan, {"zero"}, set())
        self.assertEqual((result.action, result.reasons), ("blocked", ("zero",)))
        self.assertEqual(pending_work.select(plan, {"zero", "compare"}, set()).key, "post")
