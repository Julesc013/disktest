"""A04/A11/A14/A16/A28. Submission and persistence are separate evidence."""
import os
from unittest import TestCase
from unittest.mock import patch

from disktest.controls import Effect, EffectReceipt
from disktest.disposable import SyncedWrite
from disktest.evidence import replay
from disktest.records import Resolution
from disktest.model import Report
from .test_scratch_file import ready, step


def reach(row, stage):
    s,layout,worker = row[:3]
    step(s,layout,worker,"baseline")
    if stage=="clear":
        for method in "label activity health read".split():
            step(s,layout,worker,method)


class ScratchReceipts(TestCase):
    def test_lost_write_receipt_does_not_prove_absence_or_allow_resubmission(self):
        for stage in ("label","clear"):
            for index in (0,1):
                for fault in ("sync","return","span","missing","type"):
                    with self.subTest(stage=stage,index=index,fault=fault), ready() as row:
                        s,layout,worker,file,changes,live,root = row
                        reach(row,stage)
                        before = s.journal.history.metadata_bytes
                        sync,write = os.fsync,file.write
                        calls = []
                        def fail(fd):
                            if fd==file._file_fd:
                                raise OSError("sync failed on private image")
                            return sync(fd)
                        def attempt(off,data):
                            calls.append((off,off+len(data)))
                            if len(calls)!=index+1:
                                return write(off,data)
                            if fault=="sync":
                                with patch.object(os,"fsync",fail):
                                    return write(off,data)
                            observed = write(off,data)
                            if fault=="return":
                                raise OSError("return lost")
                            if fault=="missing":
                                return None
                            return SyncedWrite((off,off+1 if fault=="span" else float(observed.span[1])))
                        with patch.object(file,"write",attempt):
                            ticket = step(s,layout,worker,stage)
                        self.assertIs(s.effect_ticket,ticket)
                        self.assertEqual(len(calls),index+1)
                        self.assertEqual(changes,[] if stage=="label" else [True])
                        for effect in (Effect.ABSENT,Effect.COMPLETE):
                            with self.assertRaises(PermissionError):
                                s.resolve_effect(EffectReceipt(ticket,s.plan.target,True,effect,"contradiction"))
                        history = replay(root,s.journal_witness).history
                        self.assertTrue(history.unresolved)
                        self.assertEqual(history.metadata_bytes,before+index*16896)
                        self.assertEqual(history.pending_metadata,calls[-1])
                        for effect in ("absent","complete"):
                            span = history.last.span if effect=="complete" else None
                            with self.assertRaises(ValueError):
                                s.journal.resolution(Resolution(history.last,effect,span,"contradiction"))
                        self.assertEqual(s.choose(100).method,"reconcile")
                        self.assertIsNone(s.decision().grade)

    def test_only_an_exact_synced_receipt_can_credit_the_independent_sample(self):
        from types import SimpleNamespace
        for unit in (512, 4096):
            for kind in ("exact", "absent", "short", "float", "boolean", "shape"):
                with self.subTest(unit=unit, kind=kind), ready(unit) as row:
                    s, layout, worker, image, changes, live, root = row
                    reach(row, "clear")
                    step(s, layout, worker, "clear")
                    write = image.write
                    def submitted(offset, data):
                        receipt = write(offset, data)
                        self.assertEqual(receipt.span, (0, unit))
                        return {"exact": receipt, "absent": None, "short": SyncedWrite((0, unit-1)),
                                "float": SyncedWrite((0, float(unit))), "boolean": SyncedWrite((False, unit)),
                                "shape": SimpleNamespace(span=receipt.span)}[kind]
                    with patch.object(image, "write", side_effect=submitted) as issued:
                        ticket = step(s, layout, worker, "write")
                    issued.assert_called_once()
                    self.assertEqual(image.read(0, unit), bytes([0xA5])*unit)
                    state = replay(root, s.journal_witness)
                    self.assertTrue(state.verified)
                    self.assertEqual(state.history.unresolved, kind != "exact")
                    if kind == "exact":
                        self.assertEqual(s.choose(0).method, "flush")
                        self.assertIsNone(s.effect_ticket)
                    else:
                        self.assertIs(s.effect_ticket, ticket)
                        for effect in (Effect.ABSENT, Effect.COMPLETE):
                            with self.assertRaises(PermissionError):
                                s.resolve_effect(EffectReceipt(ticket, s.plan.target, True, effect, "unwitnessed"))
                        self.assertEqual(s.choose(100).method, "reconcile")
                        self.assertIsNone(s.decision().grade)

    def test_no_write_invocation_remains_distinct_from_an_unconfirmed_return(self):
        for stage in ("label","clear"):
            with self.subTest(stage=stage),ready() as row:
                s,layout,worker,file,changes,live,root = row
                reach(row,stage)
                with patch.object(file, "write") as write:
                    ticket = s.launch(s.choose(0), s.plan.target, 0)
                    s.settle(ticket, Report(s.plan.target, "unknown"), 0)
                write.assert_not_called()
                self.assertTrue(s.resolve_effect(EffectReceipt(ticket,s.plan.target,True,Effect.ABSENT,"not-issued")))
                self.assertFalse(replay(root,s.journal_witness).history.unresolved)

    def test_negative_layout_observation_with_no_local_write_still_conflicts(self):
        for stage in ("label", "clear"):
            with self.subTest(stage=stage), ready() as row:
                s, layout, worker, file, changes, live, root = row
                reach(row, stage)
                with patch("disktest.scratch.matches", return_value=False), patch.object(file, "write") as write:
                    ticket = step(s, layout, worker, stage)
                write.assert_not_called()
                with self.assertRaises(PermissionError):
                    s.resolve_effect(EffectReceipt(ticket, s.plan.target, True, Effect.ABSENT, "not-issued"))
                self.assertTrue(replay(root, s.journal_witness).history.conflict)

    def test_partial_or_unwitnessed_backup_never_unlocks_the_primary(self):
        for stage in ("label","clear"):
            for fake in ("no-write","prefix"):
                with self.subTest(stage=stage,fake=fake),ready() as row:
                    s,layout,worker,file,changes,live,root = row
                    reach(row,stage)
                    calls, write = [], file.write
                    def omit(off,data):
                        calls.append(off)
                        if fake=="prefix":
                            write(off,data[:512])
                        return SyncedWrite((off,off+len(data)))
                    with patch.object(file,"write",omit):
                        ticket = step(s,layout,worker,stage)
                    self.assertEqual(calls,[layout.windows[0][0]])
                    self.assertIs(s.effect_ticket,ticket)
                    self.assertEqual(changes,[] if stage=="label" else [True])
                    self.assertIsNone(s.decision().grade)

    def test_stale_partition_cannot_be_hidden_during_or_after_reconciliation(self):
        for point in ("intact","before","adopt","confirm","after","issued"):
            with self.subTest(point=point),ready(fault="late-removal") as row:
                s,layout,worker,file,changes,live,root = row
                blank = live[0]
                reach(row,"clear")
                ticket = step(s,layout,worker,"clear")
                live[0] = blank
                old = layout.windows[1][1][:512]
                original = s.binding.observe
                calls = []
                def observe():
                    calls.append(1)
                    if len(calls)=={"adopt":1,"confirm":2}.get(point):
                        file.write(0,old)
                    return original()
                if point=="before":
                    file.write(0,old)
                resolution = EffectReceipt(ticket,s.plan.target,True,Effect.COMPLETE,"current-pair")
                with patch.object(s.binding,"observe",observe):
                    if point in ("before","adopt","confirm"):
                        with self.assertRaises(PermissionError):
                            s.resolve_effect(resolution)
                        self.assertIs(s.effect_ticket,ticket)
                        self.assertTrue(replay(root,s.journal_witness).history.unresolved)
                        self.assertEqual(file.read(0,512),old)
                        continue
                    self.assertTrue(s.resolve_effect(resolution))
                if point=="intact":
                    for op in "write flush compare wear verify post".split():
                        step(s,layout,worker,op)
                    self.assertEqual(s.decision().grade,"PASS")
                    continue
                if point=="after":
                    file.write(0,old)
                request = s.launch(s.choose(0),s.plan.target,0)
                if point=="issued":
                    file.write(0,old)
                with patch.object(file,"write",side_effect=AssertionError("stale partition overwritten")):
                    s.settle(request,worker.execute(request),0)
                self.assertTrue(s.lost)
                self.assertEqual(file.read(0,512),old)
                self.assertIsNone(s.decision().grade)

    def test_a_conflicting_observation_cannot_be_forgotten_on_the_next_resolution(self):
        from dataclasses import replace
        from disktest.topology import Block, Edge, Use
        for stage in ("label", "clear"):
            for problem in ("lag", "alias", "handle", "mapping", "use", "namespace", "front", "tail"):
                fault = "missing" if stage == "label" else "late-removal"
                with self.subTest(stage=stage, problem=problem), ready(fault=fault) as row:
                    s, layout, worker, file, changes, live, root = row
                    blank = live[0]
                    reach(row, stage)
                    ticket = step(s, layout, worker, stage)
                    claim = s.binding.reserve
                    graph = replace(blank.graph, blocks=blank.graph.blocks+(claim.child,),
                                    edges=(Edge(claim.child.device, blank.device, "partition"),))
                    mapped = replace(blank, mapping=claim, graph=graph)
                    desired = mapped if stage == "label" else blank
                    if problem != "lag":
                        live[0] = desired
                    if problem == "alias":
                        duplicate = Block((8, 64), 17, claim.child.identity, True)
                        live[0] = replace(desired, graph=replace(desired.graph,
                                                               blocks=desired.graph.blocks+(duplicate,)))
                    elif problem == "handle":
                        live[0] = replace(desired, handle=object())
                    elif problem == "mapping":
                        live[0] = replace(desired, mapping=replace(claim, span=(35, 96)))
                    elif problem == "use":
                        live[0] = replace(desired, graph=replace(desired.graph, uses=(Use(blank.device,"mount"),)))
                    elif problem == "namespace":
                        live[0] = replace(desired, namespace="other")
                    elif problem in ("front", "tail"):
                        at = 0 if problem == "front" else file.capacity-1
                        original = file.read(at, 1)
                        file.write(at, bytes([original[0]^255]))
                    receipt = EffectReceipt(ticket, s.plan.target, True, Effect.COMPLETE, "both")
                    with self.assertRaises((PermissionError, ValueError)):
                        s.resolve_effect(receipt)
                    live[0] = desired
                    if problem in ("front", "tail"):
                        file.write(at, original)
                    if problem == "lag":
                        self.assertTrue(s.resolve_effect(receipt))
                        self.assertIn(stage, s.proofs)
                        continue
                    with self.assertRaises(PermissionError):
                        s.resolve_effect(receipt)
                    history = replay(root, s.journal_witness).history
                    self.assertTrue(history.unresolved and history.conflict)
                    self.assertIsNotNone(s.effect_conflict)
                    self.assertNotIn(stage, s.proofs)
                    self.assertIsNone(s.decision().grade)

    def test_final_parent_disagreement_survives_restored_bytes_and_late_mapping(self):
        from dataclasses import replace
        for unit in (512, 4096):
            for stage in ("label", "clear"):
                for fault in ("none", "front", "backup", "namespace", "unreadable"):
                    with self.subTest(unit=unit, stage=stage, fault=fault), ready(unit) as row:
                        s, layout, worker, file, changes, live, root = row
                        reach(row, stage)
                        before = s.journal.history.metadata_bytes
                        pair = sum(len(data) for _, data in layout.windows)
                        sync, read, observe = file.barrier, file.read, s.binding.observe
                        restored = []
                        synced = []
                        def barrier():
                            sync()
                            synced.append(1)
                            if fault in ("front", "backup"):
                                offset = 0 if fault == "front" else file.capacity-1
                                saved = read(offset, 1)
                                restored.append((offset, saved))
                                file.write(offset, bytes([saved[0]^1]))
                        def inspect(offset, length):
                            if synced and fault == "unreadable":
                                raise OSError("cannot observe synced windows")
                            return read(offset, length)
                        def current():
                            if synced and fault == "namespace":
                                return replace(observe(), namespace="other")
                            return observe()
                        ticket = s.launch(s.choose(0), s.plan.target, 0)
                        with patch.object(file, "barrier", barrier), patch.object(file, "read", inspect), \
                                patch.object(s.binding, "observe", current):
                            reply = layout.execute(ticket)
                        self.assertEqual(synced, [1])
                        for offset, saved in restored:
                            file.write(offset, saved)
                        s.settle(ticket, reply, 0)
                        state = replay(root, s.journal_witness)
                        self.assertTrue(state.verified)
                        self.assertEqual(state.history.metadata_bytes, before+pair)
                        if fault == "none":
                            self.assertFalse(state.history.conflict or state.history.unresolved)
                            self.assertIn(stage, s.proofs)
                            continue
                        self.assertEqual(changes, [] if stage == "label" else [True])
                        layout.notify(stage == "label")  # Simulate the later expected child transition.
                        with patch.object(file, "write", side_effect=AssertionError("unexpected write")):
                            for effect in (Effect.ABSENT, Effect.COMPLETE):
                                with self.assertRaises(PermissionError):
                                    s.resolve_effect(EffectReceipt(ticket, s.plan.target, True, effect, "later-view"))
                        self.assertTrue(state.history.conflict and state.history.unresolved)
                        self.assertNotIn(stage, s.proofs)
                        self.assertIsNone(s.decision().grade)

    def test_late_mapping_can_confirm_notification_loss_but_not_a_failed_final_sync(self):
        from disktest import ext4
        from .test_ext4_order import SIZE, tool, trial
        for unit in (512, 4096):
            for stage in ("label", "clear"):
                for filesystem in (False, True):
                    for fault in ("notify", "sync", "lost-return"):
                        with self.subTest(unit=unit, stage=stage, filesystem=filesystem, fault=fault), \
                                (trial(unit) if filesystem else ready(unit)) as row, patch.object(ext4, "_invoke", tool):
                            self.exercise_last_sync(row, stage, filesystem, fault, SIZE)

    def exercise_last_sync(self, row, stage, filesystem, fault, size):
        s, layout, worker, file, changes, live, root = row
        reach(row, stage)
        before = s.journal.history.metadata_bytes
        pair = sum(len(data) for _, data in layout.windows)
        sync, notify = file.barrier, layout.notify
        calls = []
        def barrier():
            calls.append(1)
            if len(calls) == 1 and filesystem and stage == "clear":
                return sync()  # Separate completed child cleanup.
            if fault != "sync":
                sync()
            if fault != "notify":
                raise OSError("no final persistence acknowledgement")
        with patch.object(file, "barrier", barrier), \
                patch.object(layout, "notify", side_effect=OSError("notification lost")) as posted:
            ticket = step(s, layout, worker, stage)
        self.assertEqual(len(calls), 1+int(filesystem and stage == "clear"))
        self.assertEqual(posted.call_count, int(fault == "notify"))
        self.assertEqual(changes, [] if stage == "label" else [True])
        pending = replay(root, s.journal_witness)
        self.assertTrue(pending.verified and pending.history.unresolved)
        notify(stage == "label")
        receipt = EffectReceipt(ticket, s.plan.target, True, Effect.COMPLETE, "present")
        # A layout alone cannot prove an unsubmitted filesystem creation.
        recoverable = fault == "notify" and not (filesystem and stage == "label")
        with patch.object(file, "write", side_effect=AssertionError("duplicate parent write")), \
                patch.object(layout, "notify", side_effect=AssertionError("duplicate notification")):
            if recoverable:
                self.assertTrue(s.resolve_effect(receipt))
            else:
                with self.assertRaises((PermissionError, ValueError)):
                    s.resolve_effect(receipt)
        state = replay(root, s.journal_witness)
        self.assertTrue(state.verified)
        self.assertEqual(state.history.metadata_bytes, before+pair)
        self.assertEqual(state.history.child_bytes, 2*size if filesystem and stage == "clear" else 0)
        self.assertEqual(state.history.unresolved, not recoverable)
        self.assertEqual(stage in s.proofs, recoverable)
        if fault != "notify":
            self.assertTrue(pending.history.conflict and state.history.conflict)
            self.assertIsNone(s.decision().grade)
