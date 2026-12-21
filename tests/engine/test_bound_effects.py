"""A03/A04/A14/A16. A range in an error is not evidence of non-submission."""
from dataclasses import replace
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from .bench import HDD, ORDER, RULES, Report
from .test_journeys import HDD_START
from .test_resolution_history import recorded
from disktest.controls import Command, ControlRequest, Effect, EffectReceipt
from disktest.evidence import new_journal, replay, JournalUncertain
from disktest.policy import plan


class BoundEffects(TestCase):
    def test_identification_never_settles_the_lost_write(self):
        for outcome in (Effect.ABSENT, Effect.COMPLETE):
            with self.subTest(outcome=outcome), TemporaryDirectory() as root, new_journal(root) as store:
                b = recorded(store)
                b.expect("baseline")
                s = b.session
                ticket = s.launch(s.choose(0), HDD, 0)
                s.settle(ticket, Report(None, "lost"), 0)
                unsettled = s.journal_witness
                other = replace(HDD, instance=2, identity="other")
                live = replace(HDD, instance=3)
                for t, candidate in ((1, other), (3, live)):
                    step = s.choose(t)
                    self.assertEqual(step.method, "identify")
                    s.settle(s.launch(step, candidate, t), Report(candidate, "ok"), t)
                    self.assertEqual(s.journal_witness, unsettled)
                    self.assertIs(s.effect_ticket, ticket)
                s.observe_return(live, actor_settled=True)
                receipt = EffectReceipt(ticket, live, True, outcome, "same-actor")
                with TemporaryDirectory() as fresh, new_journal(fresh) as successor:
                    with patch("os.fsync", side_effect=OSError("lost acknowledgement")):
                        with self.assertRaises(JournalUncertain):
                            s.resolve_effect(receipt)
                    self.assertEqual(s.surface.write_budget, 0)
                    old = replay(root, unsettled)
                    self.assertEqual(old.synced[-1].effect, "unknown")
                    with self.assertRaises(PermissionError):
                        s.recover_journal(successor, old.synced, other, 4)
                    s.recover_journal(successor, old.synced, live, 4)
                    self.assertEqual(replay(fresh, s.journal_witness).synced, old.observed)
                    self.assertFalse(s.approved)
                    self.assertIsNone(s.decision().grade)
                    current = plan(live, ORDER, RULES)
                    if outcome is Effect.COMPLETE:
                        with self.assertRaises(PermissionError):
                            s.preview_return(current)
                        continue
                    self.assertEqual(s.surface.write_budget, 1)
                    s.approve_return(s.preview_return(current), live)
                    b.original = b.target = live
                    b.now = 4
                    b.expect("baseline write flush compare zero flush verify post review")
                    self.assertEqual(s.decision().grade, "PASS")
                    self.assertEqual(b.spans("write"), [(0, 1)])

    def test_only_proved_untouched_residue_can_be_reissued(self):
        for stop in (False, True):
            for proof in (None, " ", False, "known-prefix"):
                with self.subTest(stop=stop, proof=proof), TemporaryDirectory() as d, new_journal(d) as journal:
                    b = recorded(journal)
                    b.expect(HDD_START)
                    s = b.session
                    ticket = s.launch(s.choose(0), HDD, 0)
                    if stop:
                        self.assertTrue(s.control(ControlRequest(s.control_revision, ticket.sequence, Command.END)))
                    s.settle(ticket, Report(HDD, "fault", hole=(7, 8), unsubmitted=proof), 0)
                    settlement = replay(d, s.journal_witness).synced[-1]
                    if proof == "known-prefix":
                        self.assertEqual((settlement.effect, settlement.span), ("partial", (0, 3584)))
                        self.assertEqual(s.choose(0).method, "flush" if stop else "zero")
                    else:
                        self.assertEqual((settlement.effect, settlement.span), ("unknown", None))
                        self.assertEqual(s.choose(50000).method, "reconcile")
                        self.assertEqual(s.gaps(), ((0, 32),))
                        self.assertIn("unattributed-write", s.decision().missing)
                        self.assertTrue(s.resolve_effect(EffectReceipt(
                            ticket, HDD, True, Effect.PARTIAL, "verified-prefix", 7)))
                        self.assertEqual(s.choose(0).span, (0, 7) if stop else (7, 32))
                    self.assertIsNone(s.decision().grade)

    def test_non_submission_cannot_be_inferred_from_a_mixed_receipt(self):
        for result in ("busy", "ok", "fault"):
            with self.subTest(result=result), TemporaryDirectory() as d, new_journal(d) as journal:
                b = recorded(journal)
                b.expect(HDD_START)
                s = b.session
                ticket = s.launch(s.choose(0), HDD, 0)
                s.settle(ticket, Report(HDD, result, captured_for=replace(ticket),
                                        hole=(0, 1) if result == "fault" else None,
                                        unsubmitted="different-ticket"), 0)
                self.assertEqual(replay(d, s.journal_witness).synced[-1].effect, "unknown")
                self.assertEqual(s.choose(0).method, "reconcile")
                self.assertEqual(s.gaps(), ((0, 32),))
