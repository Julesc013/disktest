"""Observe effect authorization and credit across three actual journal boundaries."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from ..evidence import JournalUncertain, new_journal, replay
from ..model import Report
from ..policy import plan
from ..session import Session
from .bench import Bench, HDD, ORDER, RULES


class RecordedDispatch(unittest.TestCase):
    def fixture(self, journal):
        b = Bench(HDD)
        b.admit()
        b.session = Session(b.plan, journal=journal, session_id="disposable-run")
        b.session.approve(b.plan)
        b.expect("baseline")
        return b

    def test_intent_failure_prevents_the_actor_and_creates_no_credit(self):
        with TemporaryDirectory() as folder, new_journal(Path(folder)) as journal:
            b = self.fixture(journal)
            s = b.session
            step = s.choose(0)
            with patch("rc14.evidence.os.fsync", side_effect=OSError("injected intent sync error")):
                with self.assertRaises(JournalUncertain):
                    s.launch(step, b.target, 0)
            self.assertIsNone(s.active)
            self.assertFalse(b.spans("write"))
            self.assertIsNone(s.decision().grade)
            self.assertIn("durable evidence", s.decision().missing)
            self.assertNotEqual(s.choose(0), step)
            self.assertFalse(replay(Path(folder)).synced)

    def test_settlement_failure_preserves_actor_and_possible_scope_without_credit(self):
        with TemporaryDirectory() as folder, new_journal(Path(folder)) as journal:
            b = self.fixture(journal)
            s = b.session
            ticket = s.launch(s.choose(0), b.target, 0)
            scope = ticket.action.span
            witness = s.journal_witness
            receipt = b.perform(ticket.action)
            with patch("rc14.evidence.os.fsync", side_effect=OSError("injected settlement sync error")):
                with self.assertRaises(JournalUncertain):
                    s.settle(ticket, receipt, 0)
            self.assertIs(s.active, ticket)
            self.assertEqual(s.surface.samples[scope], "write")
            self.assertEqual(s.choose(0).method, "settle")
            self.assertIn("durable evidence", s.decision().missing)
            result = replay(Path(folder), witness)
            self.assertEqual(len(result.synced), 1)
            self.assertEqual(len(result.observed), 2)

    def test_two_mutations_record_intent_and_settlement_before_review(self):
        with TemporaryDirectory() as folder, new_journal(Path(folder)) as journal:
            b = self.fixture(journal)
            b.expect("write flush compare zero flush verify post review")
            s = b.session
            self.assertEqual(s.decision().grade, "PASS")
            records = replay(Path(folder), s.journal_witness).synced
            self.assertEqual(len(records), 4)
            for index, extent in enumerate(((0, 512), (0, 16_384))):
                intent, settled = records[2*index:2*index+2]
                self.assertEqual(settled.intent, intent)
                self.assertEqual(intent.span, extent)
                self.assertEqual(settled.span, extent)
                self.assertEqual(intent.approval, s.plan.scope_digest)
