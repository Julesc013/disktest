"""A04/A11/A14. One reserved child for the entire private file order."""
from dataclasses import replace
from unittest import TestCase
from unittest.mock import patch

from disktest.controls import DispatchWithdrawn
from disktest.evidence import replay
from disktest.topology import Block
from .test_scratch_file import ready, step


def attach(live, node):
    graph = live[0].graph
    live[0] = replace(live[0], graph=replace(graph, blocks=graph.blocks+(node,)))


class ReservedChild(TestCase):
    def test_conflict_after_intent_withdraws_before_either_metadata_write(self):
        for stage in ("label", "clear"):
            for conflict in ("number", "identity", "unrelated"):
                if stage=="clear" and conflict=="number":
                    continue  # Duplicate numbers are already rejected by topology.
                with self.subTest(stage=stage,conflict=conflict), ready() as row:
                    s, layout, worker, file, changes, live, root = row
                    step(s,layout,worker,"baseline")
                    if stage=="clear":
                        for method in "label activity health read".split():
                            step(s,layout,worker,method)
                    before = file.read(0,file.capacity)
                    charged = s.journal.history.metadata_bytes
                    ticket = s.launch(s.choose(0),s.plan.target,0)
                    self.assertEqual(ticket.action.method,stage)
                    child = s.binding.reserve.child
                    attach(live,Block(child.device if conflict=="number" else (8,64), 17,
                                      child.identity if conflict=="identity" else "other", True))
                    if conflict=="unrelated":
                        report = layout.execute(ticket)
                        s.settle(ticket,report,0)
                        self.assertIn(stage,s.proofs)
                        continue
                    with self.assertRaises(DispatchWithdrawn):
                        layout.execute(ticket)
                    self.assertTrue(s.lost)
                    self.assertEqual(before,file.read(0,file.capacity))
                    self.assertEqual(changes,[] if stage=="label" else [True])
                    self.assertEqual(replay(root,s.journal_witness).history.metadata_bytes,charged)
                    self.assertIsNone(s.decision().grade)

    def test_claim_cannot_mask_a_new_object_by_replacing_the_observation(self):
        for stage in ("label","clear"):
            for after in (1,2):
                with self.subTest(stage=stage,after=after), ready() as row:
                    s, layout, worker, file, changes, live, root = row
                    step(s,layout,worker,"baseline")
                    if stage=="clear":
                        for method in "label activity health read".split():
                            step(s,layout,worker,method)
                    write, calls = file.write, []
                    before = s.journal.history.metadata_bytes
                    def change(offset,data):
                        result = write(offset,data)
                        calls.append(len(data))
                        if len(calls)==after:
                            attach(live,Block((8,64),17,s.binding.reserve.child.identity,True))
                        return result
                    with patch.object(file,"write",change):
                        step(s,layout,worker,stage)
                    self.assertEqual(len(calls),after)
                    self.assertNotIn(stage,s.proofs)
                    self.assertIsNone(s.decision().grade)
                    self.assertEqual(changes,[] if stage=="label" else [True])
                    history = replay(root,s.journal_witness).history
                    self.assertTrue(history.unresolved)
                    self.assertEqual(history.metadata_bytes,before+sum(calls))

    def test_reserved_identity_cannot_reappear_during_review(self):
        with ready() as (s, layout, worker, file, changes, live, root):
            for method in "baseline label activity health read clear write flush compare wear verify post".split():
                step(s,layout,worker,method)
            self.assertEqual(s.decision().grade,"PASS")
            attach(live,Block((8,64),17,s.binding.reserve.child.identity,True))
            self.assertFalse(s.review_binding(1))
            self.assertTrue(s.lost)
            self.assertIsNone(s.decision().grade)
