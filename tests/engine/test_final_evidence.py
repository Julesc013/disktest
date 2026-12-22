"""A19/A24/A28. Lose an early segment with a healthy, writable tail."""
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from .test_file_workloads import exercise, report
from disktest import evidence
from disktest.operator_io import Output


class FinalEvidence(TestCase):
    def test_complete_history_before_display_recover_without_rewriting(self):
        for fault in ("clean", "missing", "corrupt", "after-sync"):
            with self.subTest(fault=fault), exercise("write") as (s, worker, root, file):
                out = StringIO()
                s.output = Output("normal", out, "none", None)
                for _ in range(20):
                    action = s.choose(0)
                    if action.method == "post":
                        break
                    t = s.launch(action, s.plan.target, 0)
                    s.settle(t, report(s, worker, t), 0)
                self.assertEqual(action.method, "post")
                self.assertGreater(s.journal._index, 0)
                previous = s.journal_witness
                saved = evidence.replay(root, previous).synced
                first = Path(root, evidence.EVIDENCE_NAME)
                def corrupt():
                    raw = first.read_bytes()
                    first.write_bytes(bytes([raw[0]^1])+raw[1:])
                if fault == "missing":
                    first.unlink()
                elif fault == "corrupt":
                    corrupt()
                original = s.journal.review
                def append(row):
                    witness = original(row)
                    if fault == "after-sync":
                        corrupt()
                    return witness
                t = s.launch(action, s.plan.target, 0)
                answer = report(s, worker, t)
                if fault == "clean":
                    s.settle(t, answer, 0)
                else:
                    with patch.object(s.journal, "review", append), self.assertRaises(evidence.JournalUncertain):
                        s.settle(t, answer, 0)
                    self.assertEqual(s.journal_witness, previous)
                    self.assertNotIn("Result                PASS", out.getvalue())
                    self.assertIsNone(s.decision().grade)
                    self.assertEqual(s.choose(1).method, "wait")
                    with TemporaryDirectory() as directory, evidence.new_journal(directory) as replacement:
                        s.recover_journal(replacement, saved, s.plan.target, 1)
                        self.assertTrue(evidence.replay(directory, s.journal_witness).verified)
                s.output.finish()
                self.assertEqual(out.getvalue().count("Result                PASS"), 1)
                self.assertEqual(s.attempts["zero"], 1)
                self.assertEqual(s.attempts["write"], 1)
                self.assertEqual(s.decision().grade, "PASS")

    def test_unwritable_custody_loss_never_publishes_the_provisional_pass(self):
        from disktest.operator_io import export_prefix
        for failure in ("write", "fsync"):
            with self.subTest(failure=failure), exercise("write") as (s, worker, root, file):
                for _ in range(20):
                    action = s.choose(0)
                    if action.method == "post":
                        break
                    t = s.launch(action, s.plan.target, 0)
                    s.settle(t, report(s, worker, t), 0)
                previous = s.journal_witness
                verify, append = s.journal.verify_final, s.journal.review
                saved = evidence.replay(root, previous).synced
                old = file.path.with_name("original")
                def swap(witness):
                    verify(witness)
                    file.path.rename(old)
                    file.path.write_bytes(b"q"*file.capacity)
                    file.path.chmod(0o600)
                def lose_store(row):
                    if row.method == "custody":
                        with patch("os."+failure, side_effect=OSError("unavailable")):
                            return append(row)
                    return append(row)
                try:
                    t = s.launch(action, s.plan.target, 0)
                    with patch.object(s.journal, "verify_final", swap), patch.object(s.journal, "review", lose_store):
                        with self.assertRaises(evidence.JournalUncertain):
                            s.settle(t, report(s, worker, t), 0)
                    self.assertTrue(s.lost and s.journal_failed)
                    self.assertIsNone(s.decision().grade)
                    self.assertEqual(previous, s.journal_witness)
                    out = StringIO()
                    export_prefix(root, s.journal_witness, out)
                    self.assertNotIn("Result  PASS", out.getvalue())
                    with TemporaryDirectory() as directory, evidence.new_journal(directory) as replacement:
                        s.recover_journal(replacement, saved, s.plan.target, 1)
                        record = evidence.replay(directory, s.journal_witness)
                        self.assertTrue(record.verified)
                        self.assertIsNone(record.history.review.decision.grade)
                finally:
                    if old.exists():
                        file.path.unlink()
                        old.rename(file.path)
