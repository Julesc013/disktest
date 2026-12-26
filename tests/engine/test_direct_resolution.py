"""W14-03/04/05 · A04/A11/A14/A16/A20/A28. Delayed parent receipts."""
from dataclasses import replace
import os
from unittest import TestCase
from unittest.mock import patch

from disktest.controls import Effect, EffectReceipt
from disktest.evidence import replay
from disktest.model import Report
from disktest.session import Session
from disktest.simulation.direct_fixture import trial
from .test_closing_inventory import change
from .test_direct_order import prepare, run, step
from .test_parent_process import received
from .test_received_partitions import incoming


def delayed(order, mode):
    # Lose delivery to Session after its own worker has captured success.
    settle, saved = Session.settle, []

    def intercept(session, ticket, report, now):
        if ticket.action.method in ("zero", "pattern") and report.result == "ok":
            assert session.binding.direct_outcome(ticket, report)
            saved.append(EffectReceipt(ticket, report.target, True, Effect.COMPLETE, "delayed-worker"))
            report = Report(report.target, "unknown")
        return settle(session, ticket, report, now)

    with patch.object(Session, "settle", intercept):
        session = run(order, prepare(order, mode))
    receipt, = saved
    return session, receipt


class DirectResolution(TestCase):
    def test_ordinary_settlement_and_review_can_also_outlive_custody(self):
        for point, method, fault in (("settlement", "zero", "child"), ("review", "pattern", "backing"),
                                     ("review", "flush", "mount"), ("review", "zero", "clean")):
            unit = 4096 if method == "pattern" else 512
            with self.subTest(point=point, method=method), incoming(received(unit)) as (order, image, removed):
                ui = prepare(order, "verify" if method == "pattern" else "write")
                s = order.start(ui, ui.preview)
                for _ in range(10):
                    if s.choose(s.clock).method in ("zero", "pattern"):
                        break
                    step(order, s)
                if method == "flush":
                    self.assertEqual(step(order, s), "zero")
                saved, reviews, commit = s.journal.settlement, [], s.journal.review

                def record(row):
                    result = saved(row)
                    if point == "settlement":
                        change(order.owner._sysfs, fault)
                    return result

                def review(row):
                    reviews.append(row.method)
                    result = commit(row)
                    if point == "review" and row.method == method:
                        change(order.owner._sysfs, fault)
                    return result

                with patch.object(s.journal, "settlement", record), patch.object(s.journal, "review", review):
                    self.assertEqual(step(order, s), method)
                state = replay(order.recorder.directory, s.journal_witness)
                self.assertTrue(state.verified)
                self.assertFalse(state.history.unresolved)
                self.assertEqual(state.history.principal_bytes, 128*unit)
                self.assertFalse(removed)
                self.assertIsNone(s.decision().grade)
                if fault == "clean":
                    self.assertTrue(s.approved)
                    self.assertEqual(s.choose(s.clock).method, "flush")
                    self.assertEqual(reviews, [method])
                else:
                    self.assertFalse(s.approved)
                    self.assertTrue(s.lost)
                    self.assertEqual(reviews, (["custody"] if point == "settlement" else [method, "custody"]))
                    self.assertEqual(state.history.review.method, "custody")
                    self.assertEqual(state.history.review.next_action, s.choose(s.clock))
                    for proof in ("written", "persisted"):
                        self.assertEqual(s.surface.coverage.count(proof), 0)

    def test_station_loss_during_the_read_review_withdraws_coverage(self):
        with trial() as (order, image, root, external, *_):
            ui = prepare(order, "read")
            s = order.start(ui, ui.preview)
            self.assertEqual(step(order, s), "baseline")
            review = s.journal.review

            def save(row):
                witness = review(row)
                if row.method == "read":
                    external.live = False
                return witness

            with patch.object(s.journal, "review", save):
                self.assertEqual(step(order, s), "read")
            self.assertTrue(s.lost)
            self.assertEqual(s.surface.coverage.count("read"), 0)
            self.assertEqual(replay(root, s.journal_witness).history.review.method, "custody")

    def test_same_owner_accepts_once_and_still_needs_persistence(self):
        for mode, unit in (("write", 512), ("verify", 4096)):
            with self.subTest(mode=mode), incoming(received(unit)) as (order, image, removed):
                s, receipt = delayed(order, mode)
                witness = s.journal_witness
                self.assertEqual(s.choose(s.clock + 3600).method, "reconcile")
                for other in (replace(receipt, effect=Effect.ABSENT),
                              replace(receipt, effect=Effect.PARTIAL, prefix_end=64)):
                    with self.assertRaises(PermissionError):
                        s.resolve_effect(other)
                self.assertEqual(s.journal_witness, witness)
                with patch.object(os, "pwritev", side_effect=AssertionError("reissued")):
                    self.assertTrue(s.resolve_effect(receipt))
                    saved = s.journal_witness
                    self.assertTrue(s.resolve_effect(receipt))
                    self.assertEqual(s.journal_witness, saved)
                    self.assertEqual(s.surface.coverage.count("written"), 128)
                    self.assertEqual(s.choose(s.clock).method, "flush")
                    self.assertIsNone(s.decision().grade)
                    self.assertFalse(removed)
                    for _ in range(10):
                        if s.choose(s.clock).method == "review":
                            break
                        step(order, s)
                self.assertEqual(s.decision().grade, "PASS")
                self.assertEqual(len(removed), 1)
                self.assertEqual(replay(order.recorder.directory, s.journal_witness).history.principal_bytes,
                                 128 * unit)

    def test_a_change_before_or_during_resolution_cannot_grant_coverage(self):
        for mode, unit in (("write", 512), ("verify", 4096)):
            for point, fault in (("before", "child"), ("resolution", "extent"), ("review", "mount")):
                with self.subTest(mode=mode, point=point), incoming(received(unit)) as (order, image, removed):
                    s, receipt = delayed(order, mode)
                    original = s.journal_witness
                    sync = getattr(s.journal, point if point != "before" else "resolution")

                    def save(row):
                        result = sync(row)
                        if point == "resolution" or row.method == "resolve":
                            change(order.owner._sysfs, fault)
                        return result

                    with patch.object(os, "pwritev", side_effect=AssertionError("reissued")):
                        if point == "before":
                            change(order.owner._sysfs, fault)
                            with self.assertRaises(PermissionError):
                                s.resolve_effect(receipt)
                            self.assertEqual(s.journal_witness, original)
                            self.assertEqual(s.possible, (0, 128))
                        else:
                            with patch.object(s.journal, point, save):
                                self.assertTrue(s.resolve_effect(receipt))
                            self.assertIsNone(s.possible)
                    self.assertFalse(s.approved)
                    self.assertTrue(s.lost)
                    self.assertEqual(s.surface.coverage.count("written"), 0)
                    self.assertFalse(removed)
                    self.assertIsNone(s.decision().grade)
                    state = replay(order.recorder.directory, s.journal_witness)
                    self.assertTrue(state.verified)
                    self.assertEqual(state.history.unresolved, point == "before")
                    self.assertEqual(state.history.principal_bytes, 0 if point == "before" else 128 * unit)
                    if point != "before":
                        self.assertEqual(state.history.review.method, "custody")
