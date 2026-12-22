"""R2. Compare observed effects with the independently synced prefix."""
from dataclasses import replace
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from .bench import Bench, ORDER, HDD, SSD, Report
from .test_journeys import HDD_START
from disktest.controls import Effect, EffectReceipt
from disktest.evidence import new_journal, replay, JournalUncertain
from disktest.session import Session


def recorded(journal, disk=HDD):
    b = Bench(disk)
    b.admit(replace(ORDER, scratch=True) if disk == SSD else ORDER)
    b.session = Session(b.plan, journal=journal, session_id="history")
    b.session.approve(b.plan)
    return b


def unknown(b, effect):
    b.expect(HDD_START)
    s = b.session
    ticket = s.launch(s.choose(0), HDD, 0)
    if effect is Effect.PARTIAL:
        b.inject("zero", Report(HDD, "fault", hole=(7, 32)))
    if effect in (Effect.COMPLETE, Effect.PARTIAL):
        b.perform(ticket.action)
    s.settle(ticket, Report(HDD, "unknown"), 0)
    return EffectReceipt(ticket, HDD, True, effect, "independent", 7 if effect is Effect.PARTIAL else None)


class History(TestCase):
    def test_complete_absent_partial_and_unknown_share_one_history(self):
        for effect in Effect:
            with self.subTest(effect=effect), TemporaryDirectory() as d, new_journal(d) as journal:
                b = recorded(journal)
                s = b.session
                receipt = unknown(b, effect)
                old = s.journal_witness
                if effect is Effect.INTERRUPTED:
                    # Only a bound provider with the actual failed range and
                    # a successful fence can establish this at submission.
                    with self.assertRaises(PermissionError):
                        s.resolve_effect(receipt)
                    self.assertTrue(replay(d, old).history.unresolved)
                    self.assertIs(s.effect_ticket, receipt.ticket)
                else:
                    self.assertEqual(s.resolve_effect(receipt), effect is not Effect.UNKNOWN)
                past = replay(d, old).synced
                self.assertEqual(past[-1].effect, "unknown")
                if effect in (Effect.UNKNOWN, Effect.INTERRUPTED):
                    self.assertEqual(s.choose(50000).method, "reconcile")
                    self.assertEqual(old, s.journal_witness)
                    continue
                current = replay(d, s.journal_witness).synced
                self.assertEqual(current[:-1], past)
                self.assertEqual(current[-1].intent, past[-1].intent)
                self.assertEqual(current[-1].effect, effect.value)
                self.assertEqual(current[-1].span, {Effect.PARTIAL: (0, 3584),
                                                   Effect.COMPLETE: (0, 16384), Effect.ABSENT: None}[effect])
                self.assertTrue(current[-1].witness)
                self.assertTrue(s.resolve_effect(receipt))
                self.assertEqual(len(replay(d).observed), len(current))
                for _ in range(16):
                    if b.step() == "review":
                        break
                self.assertEqual(s.decision().grade, "PASS")
                self.assertEqual(b.spans("zero"), [(0, 32)] + ([(7, 32)] if effect is Effect.PARTIAL else []))

    def test_resolution_sync_failure_keeps_the_observation_and_original_charge(self):
        for effect in (Effect.COMPLETE, Effect.PARTIAL, Effect.ABSENT):
            with self.subTest(effect=effect), TemporaryDirectory() as d, TemporaryDirectory() as fresh:
                with new_journal(d) as journal, new_journal(fresh) as replacement:
                    b = recorded(journal)
                    s = b.session
                    receipt = unknown(b, effect)
                    with patch("os.fsync", side_effect=OSError("lost ack")):
                        with self.assertRaises(JournalUncertain):
                            s.resolve_effect(receipt)
                    state = replay(d, s.journal_witness)
                    self.assertEqual(state.synced[-1].effect, "unknown")
                    self.assertEqual(len(state.observed), len(state.synced)+1)
                    self.assertEqual(s.possible, (0, 32))
                    self.assertEqual(s.choose(10).method, "wait")
                    self.assertIsNone(s.decision().grade)
                    s.recover_journal(replacement, state.synced, HDD, 10)
                    self.assertIsNone(s.possible)
                    self.assertEqual(replay(fresh, s.journal_witness).synced, state.observed)
                    b.now = 10
                    for _ in range(16):
                        if b.step() == "review":
                            break
                    self.assertEqual(s.decision().grade, "PASS")
                    self.assertEqual(b.spans("zero").count((0, 32)), 1)

    def test_alternate_label_requires_positive_absence(self):
        for reply in ("unavailable-no-effect", "unknown"):
            with self.subTest(reply=reply), TemporaryDirectory() as d, new_journal(d) as journal:
                b = recorded(journal, SSD)
                s = b.session
                b.inject("label", reply)
                b.expect("baseline label")
                last = replay(d, s.journal_witness).synced[-1]
                if reply == "unknown":
                    self.assertEqual(last.effect, "unknown")
                    self.assertEqual(s.choose(0).method, "reconcile")
                else:
                    self.assertEqual(last.effect, "absent")
                    self.assertEqual(s.choose(0).route, "alternate")
                    b.expect("label activity health read clear write flush compare wear verify post review")
                    self.assertEqual(s.decision().grade, "PASS")

    def test_contradictory_witness_blocks_credit(self):
        with TemporaryDirectory() as d, new_journal(d) as journal:
            b = recorded(journal)
            s = b.session
            receipt = unknown(b, Effect.COMPLETE)
            self.assertTrue(s.resolve_effect(receipt))
            with self.assertRaises(PermissionError):
                s.resolve_effect(replace(receipt, effect=Effect.ABSENT, witness="different"))
            self.assertIn("contradictory effect", s.decision().missing)
            self.assertEqual(s.choose(0).method, "reconcile")
            self.assertEqual(replay(d, s.journal_witness).synced[-1].effect, "conflict")
