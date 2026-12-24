"""A04/A11/A14/A16/A28. Submission and persistence are separate evidence."""
import os
from unittest import TestCase
from unittest.mock import patch

from disktest.controls import Effect, EffectReceipt
from disktest.disposable import SyncedWrite
from disktest.evidence import replay
from disktest.records import Resolution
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

    def test_no_write_invocation_remains_distinct_from_an_unconfirmed_return(self):
        for stage in ("label","clear"):
            with self.subTest(stage=stage),ready() as row:
                s,layout,worker,file,changes,live,root = row
                reach(row,stage)
                with patch("disktest.scratch.matches",return_value=False),patch.object(file,"write") as write:
                    ticket = step(s,layout,worker,stage)
                write.assert_not_called()
                self.assertTrue(s.resolve_effect(EffectReceipt(ticket,s.plan.target,True,Effect.ABSENT,"not-issued")))
                self.assertFalse(replay(root,s.journal_witness).history.unresolved)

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
