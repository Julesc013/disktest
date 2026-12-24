"""A04/A11/A14/A16/A28. Replacing a failed journal cannot restore lost custody."""
from dataclasses import replace
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from disktest.controls import Effect, EffectReceipt
from disktest.evidence import JournalUncertain, new_journal, replay
from .test_scratch_file import ready, step
from .test_scratch_receipts import reach


class ReplacementCustody(TestCase):
    def test_lost_resolution_must_not_outlive_the_original_owner(self):
        for unit in (512, 4096):
            for change in ("none", "namespace", "handle", "observer"):
                for position in (1, 2):
                    with self.subTest(unit=unit, change=change, position=position), \
                            ready(unit, fault="late-removal") as row:
                        self.exercise(row, "resolution", change, position)

    def test_storage_failure_after_the_first_adverse_check_cannot_erase_it(self):
        for record in ("intent", "settlement", "review", "resolution"):
            for change in ("none", "namespace"):
                fault = "late-removal" if record == "resolution" else ""
                with self.subTest(record=record, change=change), ready(fault=fault) as row:
                    self.exercise(row, record, change, 1, first_copy_fails=True)

    def exercise(self, row, record, change, position, first_copy_fails=False):
        s, layout, worker, image, transitions, live, root = row
        blank = live[0]
        reach(row, "clear")
        def finish():
            for name in "write flush compare wear verify post".split():
                step(s, layout, worker, name)

        if record == "resolution":
            ticket = step(s, layout, worker, "clear")
            live[0] = blank
            receipt = EffectReceipt(ticket, s.plan.target, True, Effect.COMPLETE, "late mapping")
        append = getattr(s.journal, record)
        def limited(item):
            with patch("os.fsync", side_effect=OSError("record acknowledgement lost")):
                return append(item)
        with patch.object(s.journal, record, limited), self.assertRaises(JournalUncertain):
            if record == "resolution":
                s.resolve_effect(receipt)
            else:
                step(s, layout, worker, "clear")
        self.assertTrue(s.journal_failed)
        witness = s.journal_witness
        prior = replay(root, witness)
        self.assertTrue(prior.verified)
        calls = []
        original = s.binding.observe
        def observe():
            view = original()
            calls.append(1)
            if len(calls) == position:
                if change == "namespace":
                    return replace(view, namespace="other")
                if change == "handle":
                    return replace(view, handle=object())
                if change == "observer":
                    raise OSError("lost evidence backing observation")
            return view
        with TemporaryDirectory() as fresh, new_journal(fresh) as successor:
            with patch.object(s.binding, "observe", observe), \
                    patch.object(image, "write", side_effect=AssertionError("duplicate write during recovery")):
                if first_copy_fails:
                    with TemporaryDirectory() as bad, new_journal(bad) as rejected:
                        with self.assertRaises((ValueError, OSError)):
                            s.recover_journal(rejected, prior.synced[:-1], s.plan.target, 0)
                    self.assertTrue(s.journal_failed)
                    self.assertEqual(s.journal_witness, witness)
                s.recover_journal(successor, None, s.plan.target, 0, source=root)
            self.assertGreaterEqual(len(calls), position)
            self.assertFalse(s.journal_failed)
            history = replay(fresh, s.journal_witness)
            self.assertTrue(history.verified)
            self.assertEqual(history.synced[:len(prior.synced)], prior.synced)
            if change == "none":
                if record == "intent":
                    # Only an unissued clear is still eligible.
                    step(s, layout, worker, "clear")
                finish()
                self.assertEqual(s.decision().grade, "PASS")
                self.assertEqual(transitions, [True, False])
                return
            self.assertTrue(s.lost)
            self.assertFalse(s.approved)
            self.assertIsNone(s.decision().grade)
            self.assertNotIn("clear", s.proofs)
            self.assertNotEqual(s.choose(0).method, "write")
            if record == "resolution":
                self.assertTrue(history.history.unresolved and history.history.conflict)
                self.assertEqual(history.history.metadata_bytes, prior.history.metadata_bytes)
                with self.assertRaises(PermissionError):
                    s.resolve_effect(receipt)
