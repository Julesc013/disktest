"""T10-59. The reviewed rows must feed every downstream projection."""

import unittest
from unittest.mock import patch

from disktest_core import execution_flow, plan_model, runtime_errors
from test_qualification_083 import environment


class ApprovedWorkTests(unittest.TestCase):
    def test_validation_execution_and_reporting_do_not_reselect_operations(self):
        device, config, runner, probe, ui = environment("sata-ssd")
        with patch.object(plan_model, "operation_states", wraps=plan_model.operation_states) as calls:
            flow = execution_flow.Execution(device, config, runner, probe, ui)
            out = flow.execute()
        self.assertEqual(out.disposition, "pass")
        self.assertEqual(len(out.operation_states), 14)
        self.assertEqual(calls.call_count, 0)

    def test_approval_is_detached_and_commands_remain_bound(self):
        device, config, _, _, _ = environment("sata-hdd")
        rows = plan_model.build_plan(device, config)
        rows[0].handler = "zero"
        with self.assertRaises(runtime_errors.AuthorityConflict):
            plan_model.validate_approved_plan(device, config, steps=rows)
        config.timeout += 1
        with self.assertRaises(runtime_errors.AuthorityConflict):
            plan_model.validate_approved_plan(device, config)
