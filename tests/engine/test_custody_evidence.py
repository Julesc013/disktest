"""A04/A14/A15/A28. Separate refusal to start from loss after submission."""
from contextlib import contextmanager
from dataclasses import replace
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from . import test_review_history
from .bench import GOOD, Report
from .test_guarded_dispatch import DISK, scope
from disktest.binding import guard
from disktest.evidence import JournalUncertain, new_journal, replay


@contextmanager
def session():
    live = [scope()]
    def change():
        live[0] = replace(live[0], handle=object())
    with TemporaryDirectory() as root, new_journal(root) as store, guard(root, lambda: live[0]) as held:
        b = test_review_history.ReviewHistory().start(store, held)
        b.expect("baseline")
        yield root, b, b.session, change


class CustodyEvidence(TestCase):
    def check_lost(self, root, s):
        history = replay(root, s.journal_witness, collect=False).history
        self.assertEqual(history, s.journal.history)
        self.assertFalse(s.approved)
        self.assertTrue(s.lost)
        self.assertIsNone(s.active)
        self.assertIsNone(s.decision().grade)
        self.assertIn("custody", s.decision().missing)
        self.assertEqual(history.sample_bytes, (1 - s.surface.write_budget) * 512)
        return history

    def test_dispatched_but_never_claimed_is_absent_and_can_never_be_claimed_later(self):
        with session() as (root, b, s, change):
            t = s.launch(s.choose(0), DISK, 0)
            change()
            with self.assertRaises(PermissionError):
                s.claim_worker(t)
            history = self.check_lost(root, s)
            self.assertEqual(history.sample_bytes, 0)
            self.assertIsNone(s.possible)
            self.assertFalse(history.unresolved)
            with self.assertRaises((ValueError, PermissionError)):
                s.claim_worker(t)

    def test_lost_post_records_custody_without_the_rejected_health(self):
        with session() as (root, b, s, change):
            b.expect("write flush compare zero flush verify")
            t = s.launch(s.choose(0), DISK, 0)
            change()
            s.settle(t, Report(DISK, "ok", GOOD), 1)
            row = self.check_lost(root, s).review
            self.assertEqual((row.method, row.ticket, row.clock), ("custody", t.sequence, 1))
            self.assertIsNone(row.health)
            self.assertEqual(row.decision, s.decision())
            self.assertEqual(row.next_action, s.choose(1))

    def test_store_loss_at_a_claimed_effect_keeps_the_charge_even_after_recovery(self):
        for earlier in (True, False):
            with self.subTest(earlier=earlier), session() as (root, b, s, change):
                t = s.launch(s.choose(0), DISK, 0)
                s.claim_worker(t)
                if earlier:
                    change()
                with patch("os.fsync", side_effect=OSError("fault")), self.assertRaises(JournalUncertain):
                    s.settle(t, Report(DISK, "ok"), 0)
                if not earlier:
                    change()
                with TemporaryDirectory() as fresh, new_journal(fresh) as new:
                    s.recover_journal(new, None, DISK, 3, source=root)
                    history = self.check_lost(fresh, s)
                    self.assertTrue(history.unresolved)
                    self.assertIsNone(history.review)
                    self.assertEqual(history.sample_bytes, 512)
                    self.assertIs(s.effect_ticket, t)
                    self.assertEqual(s.choose(3).method, "identify")
                    self.assertNotIn("write", s.proofs)

    def test_lost_final_ack_and_changed_scope_cannot_reinstall_the_pending_pass(self):
        for when in ("before", "after"):
            with self.subTest(when=when), session() as (root, b, s, change):
                b.expect("write flush compare zero flush verify")
                t = s.launch(s.choose(0), DISK, 0)
                if when == "before":
                    change()
                with patch("os.fsync", side_effect=OSError("fault")), self.assertRaises(JournalUncertain):
                    s.settle(t, Report(DISK, "ok", GOOD), 0)
                if when == "after":
                    change()
                with TemporaryDirectory() as fresh, new_journal(fresh) as new:
                    s.recover_journal(new, None, DISK, 3, source=root)
                    history = self.check_lost(fresh, s)
                    self.assertEqual(history.review.decision, s.decision())
                    self.assertEqual(history.review.next_action, s.choose(3))
                    self.assertEqual(history.review.method, "custody")
                    self.assertIsNone(history.review.health)
                    self.assertIsNone(s.pending_review)
