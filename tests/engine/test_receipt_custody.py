"""A01/A04/A11/A16/A20/A28. Trust file observations only on their issuing ticket."""
from dataclasses import replace
from unittest import TestCase

from .test_supervision import ready
from .test_file_workloads import exercise, report
from disktest.controls import Effect, EffectReceipt
from disktest.evidence import replay
from disktest.model import Report


class ReceiptCustody(TestCase):
    def test_naming_the_ticket_cannot_create_a_write_or_a_read(self):
        for mode in ("write", "read"):
            with self.subTest(mode=mode), ready(mode) as (s, t, root, worker, file):
                before = file.path.read_bytes()
                witness = s.journal_witness
                with self.assertRaises(PermissionError):
                    s.settle(t, Report(s.plan.target, "ok", captured_for=t), 0)
                self.assertIs(s.active, t)
                self.assertEqual(s.journal_witness, witness)
                self.assertEqual(file.path.read_bytes(), before)
                s.settle(t, worker.execute(t), 0)
                self.assertIsNone(s.active)

    def test_a_witnessed_write_cannot_be_refunded_or_given_a_different_digest(self):
        for response in ("busy", "digest", "reconcile"):
            with self.subTest(response=response), ready("write") as (s, t, root, worker, file):
                actual = worker.execute(t)
                self.assertEqual(file.read(0, 512), b"\xa5"*512)
                if response == "reconcile":
                    s.settle(t, Report(s.plan.target, "unknown"), 0)
                    with self.assertRaises(PermissionError):
                        s.resolve_effect(EffectReceipt(t, s.plan.target, True, Effect.ABSENT, "claim"))
                    self.assertTrue(replay(root, s.journal_witness).history.unresolved)
                    s.resolve_effect(EffectReceipt(t, s.plan.target, True, Effect.COMPLETE, "synced"))
                else:
                    changed = (Report(s.plan.target, "busy") if response == "busy" else
                               replace(actual, content=replace(actual.content, actual="0"*64)))
                    with self.assertRaises(PermissionError):
                        s.settle(t, changed, 0)
                    s.settle(t, actual, 0)
                self.assertEqual(s.surface.write_budget, 0)
                self.assertEqual(replay(root, s.journal_witness).history.sample_bytes, 512)
                self.assertEqual(s.choose(0).method, "flush")

    def test_unissued_effect_cannot_become_complete_by_an_unverified_string(self):
        with ready("write") as (s, t, root, worker, file):
            s.settle(t, Report(s.plan.target, "unknown"), 0)
            with self.assertRaises(PermissionError):
                s.resolve_effect(EffectReceipt(t, s.plan.target, True, Effect.COMPLETE, "unsubstantiated"))
            self.assertTrue(replay(root, s.journal_witness).history.unresolved)
            self.assertIsNone(s.decision().grade)
            s.resolve_effect(EffectReceipt(t, s.plan.target, True, Effect.ABSENT, "not-launched"))
            self.assertEqual(s.surface.write_budget, 1)

    def test_file_harness_cannot_substitute_blank_for_a_still_visible_child(self):
        for child in (False, True):
            with self.subTest(child=child), exercise("write", children=child) as (s, worker, root, file):
                for name in ("baseline", "write", "flush", "compare", "zero", "flush", "verify"):
                    choice = s.choose(0)
                    self.assertEqual(choice.method, name)
                    t = s.launch(choice, s.plan.target, 0)
                    answer = report(s, worker, t)
                    if name == "verify":
                        self.assertEqual(answer.result, "kernel-child" if child else "blank")
                        self.assertIs(answer.captured_for, t)
                    s.settle(t, answer, 0)
                self.assertEqual("end layout" in s.decision().missing, child)

    def test_lost_after_worker_before_settlement_never_reports_success(self):
        for mode in ("write", "read"):
            for lost in (True, False):
                with self.subTest(mode=mode, lost=lost), ready(mode) as (s, t, root, worker, file):
                    receipt = worker.execute(t)
                    self.assertEqual(receipt.result, "ok")
                    if lost:
                        file.path.rename(file.path.with_name("changed"))
                    try:
                        s.settle(t, receipt, 0)
                    finally:
                        if lost:
                            file.path.with_name("changed").rename(file.path)
                    history = replay(root, s.journal_witness).history
                    self.assertEqual(s.lost, lost)
                    self.assertEqual(history.unresolved, lost and mode == "write")
                    if history.unresolved:
                        self.assertIsNone(history.review)
                        self.assertIsNone(s.decision().grade)
                        continue
                    self.assertEqual(history.review.result, "lost" if lost else "ok")
                    self.assertEqual(history.review.content, None if lost else receipt.content)
                    self.assertEqual(s.decision(), history.review.decision)
