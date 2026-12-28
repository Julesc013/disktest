"""A14/A20/A24/A26/A28. Inspect the trusted review without inheriting approval."""
from dataclasses import replace
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from .bench import Bench, GOOD, Report
from .test_guarded_dispatch import DISK, intake, scope
from disktest.binding import guard
from disktest.controls import Command, ControlRequest
from disktest.evidence import JournalUncertain, new_journal, replay


class ReviewHistory(TestCase):
    def start(self, store, held):
        ui = intake(journal=store, session_id="private", binding=held)
        ui.answer("approve")
        b = Bench(DISK)
        b.session, b.plan, b.order, b.allow = ui.session, ui.preview, ui.preview.order, True
        return b

    def check(self, directory, s):
        current = replay(directory, s.journal_witness, collect=False).history
        self.assertEqual(current, s.journal.history)
        row = current.review
        self.assertEqual(row.decision, s.decision())
        self.assertEqual(row.next_action, s.choose(s.clock))
        self.assertEqual(row.ticket, s.sequence)
        self.assertEqual(row.revision, s.approval_revision)
        self.assertFalse(hasattr(current, "launch"))
        return row

    def test_every_settled_turn_reconstructs_the_decision_and_next_action(self):
        for outcome in ("clean", "growth", "stop"):
            live = scope()
            with self.subTest(outcome=outcome), TemporaryDirectory() as d, new_journal(d) as store:
                with guard(d, lambda: live) as held:
                    b = self.start(store, held)
                    s = b.session
                    self.assertEqual(self.check(d, s).method, "approve")
                    for method in ("baseline", "write", "flush", "compare"):
                        b.expect(method)
                        self.assertEqual(self.check(d, s).method, method)
                    if outcome == "stop":
                        s.control(ControlRequest(s.control_revision, None, Command.END))
                        self.assertEqual(self.check(d, s).method, "end")
                    else:
                        b.expect("zero flush")
                    b.expect("verify")
                    self.check(d, s)
                    if outcome == "growth":
                        b.health = replace(GOOD, media_errors=2)
                    b.expect("post")
                    final = self.check(d, s)
                    self.assertEqual(final.decision.grade, "PASS" if outcome == "clean" else None)
                    self.assertEqual(final.health, b.health)
                    self.assertEqual(final.method, "post")

    def test_invalid_closeout_metadata_cannot_change_a_review(self):
        live = scope()
        with TemporaryDirectory() as directory, new_journal(directory) as store:
            with guard(directory, lambda: live) as held:
                bench = self.start(store, held)
                bench.expect("baseline write flush compare zero flush verify post")
                session = bench.session
                row = self.check(directory, session)
                self.assertEqual(row.next_action.method, "review")
                for invalid in (dict(skipped=("read", "read")), dict(skipped=("flush",)),
                                dict(skipped=("unknown",)), dict(stop="resume")):
                    with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                        session.journal.history.accept(replace(row, **invalid))
                self.assertEqual(self.check(directory, session), row)

    def test_post_sync_loss_cannot_display_pass_or_repeat_effects(self):
        live = scope()
        with TemporaryDirectory() as d, new_journal(d) as store, guard(d, lambda: live) as held:
            b = self.start(store, held)
            b.expect("baseline write flush compare zero flush verify")
            s = b.session
            before = s.journal_witness
            ticket = s.launch(s.choose(0), DISK, 0)
            with patch("os.fsync", side_effect=OSError("response lost")):
                with self.assertRaises(JournalUncertain):
                    s.settle(ticket, Report(DISK, "ok", GOOD), 0)
            self.assertIsNone(s.decision().grade)
            self.assertIn("durable evidence", s.decision().missing)
            self.assertEqual(s.choose(0).method, "wait")
            snapshot = replay(d, before)
            self.assertIsNone(snapshot.history.review.decision.grade)
            self.assertEqual(snapshot.observed[-1].decision.grade, "PASS")
            with TemporaryDirectory() as fresh, new_journal(fresh) as successor:
                s.recover_journal(successor, snapshot.synced, DISK, 5)
                self.assertEqual(self.check(fresh, s).decision.grade, "PASS")
                self.assertEqual(b.spans("zero"), [(0, 32)])
                self.assertEqual(b.spans("write"), [(0, 1)])

    def test_new_effect_invalidates_previous_review_even_if_only_intent_survives(self):
        live = scope()
        with TemporaryDirectory() as d, new_journal(d) as store, guard(d, lambda: live) as held:
            b = self.start(store, held)
            b.expect("baseline")
            s = b.session
            self.check(d, s)
            s.launch(s.choose(0), DISK, 0)
            state = replay(d, s.journal_witness).history
            self.assertTrue(state.outstanding)
            self.assertIsNone(state.review)
