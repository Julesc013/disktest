"""W14-03/04/05 · A04/A11/A14/A16/A20/A28. Late conflicting parent receipts."""
from dataclasses import replace
from io import BytesIO, StringIO
import os
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from disktest import direct_io
from disktest.controls import Command, Effect
from disktest.evidence import JournalUncertain, new_journal, replay
from disktest.execution import control
from disktest.report import export_prefix, verified_review, verify_saved_report
from .test_closing_inventory import change
from .test_direct_order import step
from .test_direct_resolution import delayed
from .test_parent_process import received
from .test_received_partitions import incoming


class DirectConflict(TestCase):
    def test_final_confirmation_cannot_publish_over_a_newer_receipt(self):
        for event in ("same", "opposite", "failed-sync"):
            with self.subTest(event=event), incoming(received(512)) as (order, image, removed):
                s, receipt = delayed(order, "write")
                self.assertTrue(s.resolve_effect(receipt))
                for _ in range(10):
                    if s.choose(s.clock).method == "post":
                        break
                    step(order, s)
                before, issued, delivered = s.journal_witness, [], []
                check = order.owner.check_review

                def confirm():
                    check()
                    other = replace(receipt, effect=Effect.ABSENT, witness="during-review")
                    if event == "same":
                        self.assertTrue(s.resolve_effect(receipt))
                    elif event == "opposite":
                        with self.assertRaises(PermissionError):
                            s.resolve_effect(other)
                    else:
                        with patch.object(os, "fsync", side_effect=OSError("no acknowledgement")), \
                                self.assertRaises(JournalUncertain):
                            s.resolve_effect(other)
                    delivered.append(s.journal_witness)

                def emit(row, sequence):
                    issued.append((row.method, row.decision.grade, sequence))

                with patch.object(order.owner, "check_review", confirm), \
                        patch.object(s, "output", SimpleNamespace(emit=emit)):
                    self.assertEqual(step(order, s), "post")
                self.assertEqual(len(delivered), 1)
                if event == "same":
                    self.assertEqual(issued, [("post", "PASS", before.sequence + 1)])
                    self.assertEqual(s.decision().grade, "PASS")
                    continue
                self.assertEqual(issued, [])
                self.assertEqual(s.journal_witness, delivered[0])
                self.assertIsNone(s.decision().grade)
                if event == "failed-sync":
                    self.assertTrue(s.journal_failed)
                    self.assertEqual(s.journal_witness, before)
                    self.assertEqual(s.choose(s.clock).method, "wait")
                else:
                    self.assertEqual(s.journal_witness.sequence, before.sequence + 2)
                    self.assertEqual(verified_review(order.recorder.directory, s)[0], "Conflicting write receipts")
                    self.assertEqual(s.choose(s.clock).method, "reconcile")

    def test_recovering_a_disputed_receipt_finishes_withdrawing_the_old_approval(self):
        for replaced in (False, True):
            with self.subTest(replaced=replaced), incoming(received(512)) as (order, image, removed):
                s, receipt = delayed(order, "write")
                self.assertTrue(s.resolve_effect(receipt))
                root, save = order.recorder.directory, s.journal.resolution
                claim = replace(receipt, effect=Effect.PARTIAL, prefix_end=32, witness="opposite")

                def fail(row):
                    with patch.object(os, "fsync", side_effect=OSError("lost acknowledgement")):
                        return save(row)

                with patch.object(s.journal, "resolution", fail), self.assertRaises(JournalUncertain):
                    s.resolve_effect(claim)
                old = replay(root, s.journal_witness)
                self.assertTrue(old.verified)
                self.assertEqual(len(old.observed), len(old.synced) + 1)
                self.assertIs(s.unsynced_resolution, claim)
                if replaced:
                    change(order.owner._sysfs, "child")
                with TemporaryDirectory() as copy, new_journal(copy) as journal, \
                        patch.object(os, "pwritev", side_effect=AssertionError("reissued")):
                    s.recover_journal(journal, None, s.plan.target, 120, source=root)
                    state = replay(copy, s.journal_witness)
                    self.assertTrue(state.verified)
                    self.assertEqual(state.synced, old.observed)
                    self.assertEqual(state.history.principal_bytes, 65536)
                    self.assertEqual(state.history.write_conflict.span, (0, 16384))
                    self.assertEqual(s.clock, 120)
                    self.assertIsNone(s.unsynced_resolution)
                    self.assertFalse(s.approved or s.journal_failed)
                    self.assertTrue(s.lost)
                    self.assertFalse(removed)
                    self.assertEqual(s.choose(120).method, "reconcile")
                    self.assertIsNone(s.decision().grade)

    def test_only_an_exact_dispute_can_be_verified_as_incomplete(self):
        for effect in (Effect.ABSENT, Effect.PARTIAL):
            with self.subTest(effect=effect), incoming(received(512)) as (order, image, removed):
                s, receipt = delayed(order, "write")
                self.assertTrue(s.resolve_effect(receipt))
                root = order.recorder.directory
                matched = replay(root, s.journal_witness).history
                end = 31 if effect is Effect.PARTIAL else None
                with self.assertRaises(PermissionError):
                    s.resolve_effect(replace(receipt, effect=effect, prefix_end=end, witness="inconsistent"))
                state = replay(root, s.journal_witness)
                self.assertTrue(state.verified and state.history.conflict and state.history.unresolved)
                dispute = state.synced[-1]
                self.assertEqual(dispute.effect, "conflict")
                self.assertEqual(dispute.span, (0, 31*512) if end else None)
                reason, pending = verified_review(root, s)
                self.assertEqual((reason, pending), ("Conflicting write receipts", matched.last))
                self.assertEqual(dispute.claim, effect.value)
                self.assertEqual(state.history.principal_bytes, 65536)
                out = StringIO()
                export_prefix(root, s.journal_witness, out, native=order.recorder)
                body = out.getvalue().encode()
                self.assertIn(b"Conflicting write claim  " + effect.value.encode(), body)
                self.assertIn(b"Result  No grade", body)
                verify_saved_report(root, BytesIO(body), incomplete=True)
                with self.assertRaises(ValueError):
                    verify_saved_report(root, BytesIO(body))
                with self.assertRaises(ValueError):
                    verify_saved_report(root, BytesIO(body.replace(b"Conflicting", b"Uncontested")), incomplete=True)
                for claim, span in (("complete", (0, 65536)), ("partial", (0, 65536)), ("partial", (0, 513)),
                                    ("partial", (512, 1024)), ("absent", (0, 512)), ("unknown", None)):
                    with self.assertRaises(ValueError):
                        matched.accept(replace(dispute, claim=claim, span=span))
                with patch.object(s, "effect_conflict", (1, 128)), self.assertRaises(RuntimeError):
                    verified_review(root, s)
                self.assertFalse(removed)

    def test_repeat_cannot_revive_a_lost_review_or_change_a_closed_one(self):
        for closed in (False, True):
            with self.subTest(closed=closed), incoming(received(512)) as (order, image, removed):
                s, receipt = delayed(order, "write")
                self.assertTrue(s.resolve_effect(receipt))
                for _ in range(10):
                    if s.choose(s.clock).method == "review":
                        break
                    step(order, s)
                self.assertEqual(s.decision().grade, "PASS")
                self.assertTrue(s.resolve_effect(receipt))
                if closed:
                    self.assertTrue(control(s, Command.EXIT))
                    saved = s.journal_witness
                    with self.assertRaises(PermissionError):
                        s.resolve_effect(replace(receipt, effect=Effect.ABSENT))
                    self.assertEqual(s.journal_witness, saved)
                    self.assertEqual(s.decision().grade, "PASS")
                    self.assertEqual(replay(order.recorder.directory, saved).history.review.method, "exit")
                else:
                    change(order.owner._sysfs, "parent")
                    with self.assertRaises(PermissionError):
                        s.resolve_effect(receipt)
                    self.assertFalse(s.approved)
                    self.assertTrue(s.lost)
                    self.assertIsNone(s.decision().grade)
                    self.assertEqual(replay(order.recorder.directory, s.journal_witness).history.review.method,
                                     "custody")

    def test_invalid_receipts_cannot_dispute_the_same_valid_return_later(self):
        with incoming(received(512)) as (order, image, removed):
            s, receipt = delayed(order, "write")
            for resolved in (False, True):
                if resolved:
                    self.assertTrue(s.resolve_effect(receipt))
                witness = s.journal_witness
                for effect, end in ((Effect.INTERRUPTED, None), (Effect.COMPLETE, 4),
                                    (Effect.PARTIAL, -1), (Effect.PARTIAL, None), (Effect.PARTIAL, True),
                                    (Effect.PARTIAL, 128), (Effect.ABSENT, 8), (Effect.UNKNOWN, 1)):
                    with self.subTest(resolved=resolved, effect=effect, end=end):
                        with self.assertRaises(PermissionError):
                            s.resolve_effect(replace(receipt, effect=effect, prefix_end=end))
                        self.assertEqual(s.journal_witness, witness)
                        self.assertFalse(s.effect_conflict)
                self.assertEqual(s.choose(s.clock).method, "flush" if resolved else "reconcile")
            self.assertFalse(removed)
            self.assertTrue(s.resolve_effect(receipt))

    def test_contradiction_while_removal_is_waiting_denies_that_same_call(self):
        for effect, unit in ((Effect.ABSENT, 512), (Effect.PARTIAL, 4096), (Effect.COMPLETE, 512)):
            with self.subTest(effect=effect), incoming(received(unit)) as (order, image, removed):
                s, receipt = delayed(order, "verify" if unit == 4096 else "write")
                self.assertTrue(s.resolve_effect(receipt))
                for _ in range(6):
                    if s.choose(s.clock).method == "verify":
                        break
                    step(order, s)
                self.assertEqual(s.surface.coverage.count("persisted"), 128)
                send, seen = direct_io.call, []

                def intercept(function, *args, **kwargs):
                    if function is direct_io._remove_child:
                        self.assertTrue(os.path.samestat(os.fstat(args[0]), image.stat()))
                        seen.append(args[1])
                        if effect is Effect.COMPLETE:
                            self.assertTrue(s.resolve_effect(receipt))
                        else:
                            end = 64 if effect is Effect.PARTIAL else None
                            with self.assertRaises(PermissionError):
                                s.resolve_effect(replace(receipt, effect=effect, prefix_end=end, witness="late"))
                    return send(function, *args, **kwargs)

                with patch.object(direct_io, "call", intercept), \
                        patch.object(os, "pwritev", side_effect=AssertionError("repeat")):
                    self.assertEqual(step(order, s), "verify")
                self.assertEqual(seen, [1])
                state = replay(order.recorder.directory, s.journal_witness)
                self.assertTrue(state.verified)
                self.assertEqual(state.history.principal_bytes, 128*unit)
                if effect is Effect.COMPLETE:
                    self.assertEqual(len(removed), 1)
                    self.assertFalse(state.history.conflict)
                    self.assertEqual(s.choose(s.clock).method, "post")
                    continue
                self.assertTrue(state.history.conflict)
                self.assertFalse(removed)
                self.assertEqual(s.choose(s.clock).method, "reconcile")
                self.assertIsNone(s.decision().grade)
                self.assertEqual(s.effect_conflict, (0, 128))
                for proof in ("written", "persisted", "compared"):
                    self.assertEqual(s.surface.coverage.count(proof), 0)
