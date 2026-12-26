"""W14-03/04/05 · A04/A11/A14/A16/A20/A28. Late conflicting parent receipts."""
from dataclasses import replace
import os
from unittest import TestCase
from unittest.mock import patch

from disktest import direct_io
from disktest.controls import Command, Effect
from disktest.evidence import replay
from disktest.execution import control
from .test_direct_order import step
from .test_direct_resolution import delayed
from .test_parent_process import received
from .test_received_partitions import incoming


class DirectConflict(TestCase):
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
                    from .test_closing_inventory import change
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
