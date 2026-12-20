"""A19/A24/A28. Lose an early segment with a healthy, writable tail."""
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from .test_file_workloads import exercise, report
from .. import evidence
from ..operator_io import Output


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
                    self.assertNotIn("Result  PASS", out.getvalue())
                    self.assertIsNone(s.decision().grade)
                    self.assertEqual(s.choose(1).method, "wait")
                    with TemporaryDirectory() as directory, evidence.new_journal(directory) as replacement:
                        s.recover_journal(replacement, saved, s.plan.target, 1)
                        self.assertTrue(evidence.replay(directory, s.journal_witness).verified)
                self.assertEqual(out.getvalue().count("Result  PASS"), 1)
                self.assertEqual(s.attempts["zero"], 1)
                self.assertEqual(s.attempts["write"], 1)
                self.assertEqual(s.decision().grade, "PASS")
