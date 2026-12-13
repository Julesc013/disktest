"""R10-23 and R10-39. Derive required order independently of scheduler code."""
import itertools
import unittest
from unittest.mock import patch

from disktest import execution_flow, pending_work, plan_model, runtime_errors
from support.workflow import environment


class ProcedureOrderTests(unittest.TestCase):
    def test_receipt_order_cannot_select_an_early_observation_or_effect(self):
        for profile, options in (("sata-ssd", {}), ("sata-hdd", {"full_compare": True}),
                                 ("sata-ssd", {"discard": True}), ("hpe-hdd", {"preserve_data": True})):
            with self.subTest(profile=profile, options=options):
                _, config, *_ = environment(profile, **options)
                reviewed = plan_model.approved_procedure(config).selected()
                keys = [s.key for s in reviewed]
                for n in range(len(keys)):
                    settled = set(keys[:n])
                    for variant in (reviewed[::-1], reviewed[n+1:] + reviewed[:n+1]):
                        choice = pending_work.select(variant, settled, settled)
                        self.assertEqual((choice.action, choice.key), ("attempt", keys[n]))
                self.assertEqual(pending_work.select(reviewed, set(keys), set(keys)).action, "assess")

    def test_small_read_procedure_has_only_one_order_under_every_permutation(self):
        _, config, *_ = environment("hpe-hdd", preserve_data=True, self_test="none")
        rows = plan_model.approved_procedure(config).selected()
        selected = [row for row in rows if row.key in ("baseline", "read", "post")]
        self.assertEqual(len(selected), 3)
        for order in itertools.permutations(selected):
            done = set()
            for key in ("baseline", "read", "post"):
                decision = pending_work.select(order, done, done)
                self.assertEqual((decision.key, decision.action), (key, "attempt"))
                done.add(key)

    def test_cleanup_waits_for_both_scratch_users_but_only_requires_preparation_proof(self):
        _, config, *_ = environment("sata-ssd")
        rows = plan_model.approved_procedure(config).selected()
        cleanup = next(r for r in rows if r.key == "teardown")
        self.assertEqual(cleanup.depends_on, ("prepare",))
        self.assertTrue({"front", "filesystem"} <= set(cleanup.after))
        visited = {"baseline", "short", "prepare", "front", "filesystem"}
        decision = pending_work.select(rows, visited, visited - {"filesystem"})
        self.assertEqual((decision.action, decision.key), ("attempt", "teardown"))

    def test_settlement_contract_is_part_of_the_approved_digest(self):
        device, config, *_ = environment("sata-ssd")
        rows = plan_model.approved_procedure(config).selected()
        next(row for row in rows if row.key == "read").after = ()
        with self.assertRaises(runtime_errors.AuthorityConflict):
            plan_model.validate_approved_plan(device, config, steps=rows)

    def test_injected_omission_or_out_of_order_handler_fails_before_dispatch(self):
        for decision in (pending_work.Decision("attempt", "post"),
                         pending_work.Decision("attempt", "prepare"),
                         pending_work.Decision("blocked", "baseline", ("invented",))):
            with self.subTest(decision=decision):
                flow = execution_flow.Execution(*environment("sata-ssd"))
                select = flow.next_work
                def corrupt(**state):
                    return decision if not flow._stage_terminals else select(**state)
                with patch.object(flow, "next_work", corrupt), patch.object(flow, "run_operation", wraps=flow.run_operation) as run:
                    outcome = flow.execute()
                self.assertEqual(run.call_count, 0)
                self.assertTrue(outcome.internal_errors)
                self.assertFalse(outcome.mutation_attempted)
