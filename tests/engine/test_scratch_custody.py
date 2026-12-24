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


class ReservationLifetime(TestCase):
    def test_two_distinct_slots_cannot_both_claim_the_same_identity(self):
        from tempfile import TemporaryDirectory
        from disktest.binding import guard
        from disktest.scratch import Reservation
        from .test_guarded_dispatch import scope
        raw = scope()
        graph = replace(raw.graph, edges=(), blocks=tuple(n for n in raw.graph.blocks if n.physical))
        first = replace(raw, graph=graph, target=replace(raw.target, blocks=128))
        second = replace(first, target=replace(first.target, identity="SATA-B", instance=8),
                         device=(8, 16), handle=object())
        a = Reservation(Block((8, 1), 11, "naa.ABC", False), (34, 95))
        for identity in ("naa.ABC", "NAA.abc", "other"):
            b = Reservation(Block((8, 17), 12, identity, False), (34, 95))
            with self.subTest(identity=identity), TemporaryDirectory() as root:
                with guard(root, lambda: first, reserve=a):
                    if identity == "other":
                        with guard(root, lambda: second, reserve=b) as lease:
                            lease.check(second.target)
                    else:
                        with self.assertRaises(BlockingIOError), guard(root, lambda: second, reserve=b):
                            pass
                with guard(root, lambda: second, reserve=b) as lease:
                    lease.check(second.target)

    def test_original_child_cannot_be_substituted_after_approval(self):
        with ready() as (s, layout, worker, file, changes, live, root):
            claim = s.binding.reserve
            for update in (dict(identity="other"), dict(instance=12), dict(device=(8, 17))):
                other = replace(claim, child=replace(claim.child, **update))
                with self.subTest(update=update), self.assertRaises((PermissionError, AttributeError)):
                    s.binding.reserve = other
            self.assertIs(s.binding.reserve, claim)
            self.assertEqual(changes, [])

    def test_child_identity_and_instance_are_visible_in_the_private_preview(self):
        from hashlib import sha256
        from io import StringIO
        from disktest.report import export_prefix
        from .test_scratch_history import project
        with ready() as (s, layout, worker, file, changes, live, root):
            preview = replay(root, s.journal_witness).history.preview
            claim = preview.scratch
            key = sha256(b"synthetic-part").hexdigest()
            self.assertEqual(getattr(claim, "child_instance", None), 11)
            self.assertEqual(claim.child_digest, key)
            stream = StringIO()
            export_prefix(root, s.journal_witness, stream)
            self.assertIn("8:1  instance 11", stream.getvalue())
            self.assertIn(key, stream.getvalue())
            self.assertNotIn("synthetic-part", stream.getvalue())
            for update in (dict(child_instance=True), dict(child_instance=0), dict(child_digest="other"),
                           dict(child_instance=None), dict(child_digest=None)):
                with self.subTest(update=update), self.assertRaises(ValueError):
                    project((replace(preview, scratch=replace(claim, **update)),))
            earlier = replace(preview, scratch=replace(claim, child_digest=None, child_instance=None))
            self.assertEqual(project((earlier,)).history.preview, earlier)
