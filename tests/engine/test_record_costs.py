"""A03/A04/A16/A28. Compare every independently witnessed effect transition."""
from dataclasses import replace
from tempfile import TemporaryDirectory
from unittest import TestCase

from .bench import HDD, Report
from .test_resolution_history import recorded
from disktest.controls import Command, ControlRequest, Effect, EffectReceipt
from disktest.evidence import new_journal, replay


class RecordedCosts(TestCase):
    def check(self, path, session, samples, retries, principal, active=False, uncertain=False):
        result = replay(path, session.journal_witness, collect=False)
        self.assertTrue(result.verified)
        state = result.history
        self.assertEqual((state.outstanding, state.unresolved), (active, uncertain))
        self.assertEqual((state.sample_bytes, state.retry_bytes, state.principal_bytes),
                         (samples * 512, retries * 512, principal * 512))
        self.assertEqual(state.sample_bytes, 512*(session.plan.write_limit_blocks - session.surface.write_budget))
        self.assertEqual(state.retry_bytes, 512*(session.plan.retry_write_blocks - session.surface.retry_budget))
        self.assertEqual(state, session.journal.history)
        return state.last

    def test_charges_through_unknown_absence_partial_and_duplicate(self):
        with TemporaryDirectory() as d, new_journal(d) as journal:
            b = recorded(journal)
            s = b.session
            b.expect("baseline")
            t = s.launch(s.choose(0), HDD, 0)
            original = self.check(d, s, 1, 0, 0, active=True)
            self.assertEqual((original.logical, original.revision, original.route), (512, 1, "primary"))
            s.settle(t, Report(HDD, "unknown"), 0)
            self.check(d, s, 1, 0, 0, uncertain=True)
            absent = EffectReceipt(t, HDD, True, Effect.ABSENT, "observed")
            for _ in range(2):
                s.resolve_effect(absent)
                self.check(d, s, 0, 0, 0)
            b.expect("wait write flush compare")
            b.inject("zero", Report(HDD, "fault", hole=(3, 5), unsubmitted="cut"))
            b.expect("zero")
            self.check(d, s, 1, 0, 3)
            b.expect("zero")
            self.check(d, s, 1, 0, 30)
            for reply, balance in (("busy", 0), ("unknown", 2)):
                t = s.launch(s.choose(b.now), HDD, b.now)
                item = self.check(d, s, 1, 2, 30, active=True)
                self.assertTrue(item.retry)
                s.settle(t, Report(HDD, reply), b.now)
                self.check(d, s, 1, balance, 30, uncertain=reply == "unknown")
                if reply == "busy":
                    b.expect("read wait")
            b.inject("zero", Report(HDD, "fault", hole=(4, 5)))
            b.perform(t.action)
            s.resolve_effect(EffectReceipt(t, HDD, True, Effect.PARTIAL, "suffix-untouched", 4))
            self.check(d, s, 1, 2, 31)
            b.expect("zero flush verify post review")
            self.check(d, s, 1, 3, 32)
            self.assertEqual(s.decision().grade, "PASS")

    def test_reapproval_is_identifiable_even_with_unchanged_plan(self):
        with TemporaryDirectory() as d, new_journal(d) as journal:
            b = recorded(journal)
            s = b.session
            b.expect("baseline write flush compare")
            self.assertTrue(s.control(ControlRequest(s.control_revision, None, Command.END)))
            b.expect("verify post review")
            self.assertTrue(s.control(ControlRequest(s.control_revision, None, Command.REOPEN)))
            s.approve_reopen(s.preview_reopen())
            b.expect("zero flush verify post review")
            first, _, second, _ = replay(d, s.journal_witness).synced
            self.assertEqual(first.approval, second.approval)
            self.assertEqual((first.revision, second.revision), (1, 2))
            self.check(d, s, 1, 0, 32)

    def test_byte_units_and_revision_cannot_regress(self):
        with TemporaryDirectory() as d, new_journal(d) as journal:
            b = recorded(journal)
            b.expect("baseline write")
            first = journal.history.last
            for changes in (dict(logical=True), dict(logical=4096), dict(span=(1, 513)),
                            dict(revision=0), dict(retry=True), dict(route="stale")):
                with self.subTest(changes=changes), self.assertRaises(ValueError):
                    journal.intent(replace(first, ticket=10, **changes))
