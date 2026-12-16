"""T13-23: observe the existing dispatcher without delegating to a new one."""
import unittest
from unittest.mock import patch

from disktest.execution_flow import Execution
from support.workflow import environment


# A separate procedural oracle. No use of the production catalogue or selector
# to derive either the expected order or the expected absence of a command.
START = "baseline short prepare front filesystem teardown"
READ = START + " tail read"


class SelectorTrace(unittest.TestCase):
    def test_selection_matches_dispatch_and_settlement_without_extra_work(self):
        cases = (
            ("hpe-hdd", {}, READ + " ~long post !", "pass"),
            ("sata-ssd", {}, READ + " ~long post !", "pass"),
            ("sata-hdd", {}, START + " zero ~tail ~long post !", "pass"),
            # FULL requires readback/coverage before final health; explicit
            # Long is a required operation even after a complete host read.
            ("sata-hdd", {"full_compare": True}, START + " zero compare ~long post !", "pass"),
            ("hpe-hdd", {"surface_minimum": "full"}, READ + " ~long post !", "pass"),
            ("sata-ssd", {"self_test": "both"}, READ + " long post !", "pass"),
            ("sata-ssd", {"preserve_data": True}, "baseline read post !", "blocked-requirements"),
            ("emc-520", {}, "baseline post !", "stop-diagnostics"),
            ("identity-change", {}, "baseline short prepare ^post", "stopped-unsafe"),
            ("medium-error", {}, READ + " long post !", "fail-drive"),
            ("cancel", {}, READ + " @post", "interrupted"),
            ("write-growing-fault", {}, START + " zero @post", "fail-drive"),
        )
        for scenario, options, oracle, disposition in cases:
            with self.subTest(scenario=scenario, **options):
                flow = Execution(*environment(scenario, **options))
                selection, dispatched = [], []
                decide, launch = flow.next_work, flow.run_operation

                def observe(**state):
                    before = list(flow.runner.history)
                    decision = decide(**state)
                    self.assertEqual(flow.runner.history, before,
                                     "Selection must not launch commands")
                    self.assertFalse(flow.unsettled())
                    if decision.action == "assess":
                        token = "!"
                    elif decision.action == "not-needed":
                        token = "~" + decision.key
                    elif decision.action == "prohibited":
                        self.assertTrue(state.get("observe_only"))
                        token = "^" + decision.key
                    else:
                        self.assertEqual(decision.action, "attempt")
                        token = ("@" if state.get("observe_only") else "") + decision.key
                    selection.append(token)
                    return decision

                def dispatch(step):
                    self.assertTrue(selection)
                    self.assertEqual(selection[-1].lstrip("@"), step.key)
                    self.assertNotIn(step.key, dispatched)
                    self.assertNotIn(step.key, flow._stage_terminals)
                    dispatched.append(step.key)
                    return launch(step)

                with patch.object(flow, "next_work", observe), patch.object(flow, "run_operation", dispatch):
                    out = flow.execute()
                self.assertEqual(selection, oracle.split())
                self.assertEqual(dispatched, [t.lstrip("@") for t in oracle.split()
                                              if not t.startswith(("~", "^", "!"))])
                self.assertEqual(out.disposition, disposition)
                self.assertEqual([row["key"] for row in out.stage_results if row["attempted"]], dispatched)
                self.assertCountEqual([row["key"] for row in out.stage_results], [row.key for row in flow.plan])
