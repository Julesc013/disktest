"""A01/A04/A09/A20/A24/A28. An exported result must name the work it assesses."""
from dataclasses import replace
from io import StringIO
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from .bench import RULES
from .test_file_workloads import exercise, report
from disktest.controls import Command, ControlRequest
from disktest.evidence import JournalUncertain, new_journal, replay
from disktest.operator_io import export_prefix
from disktest.policy import plan


def finish(s, worker):
    for _ in range(40):
        step = s.choose(s.clock)
        if step.method == "review":
            return
        t = s.launch(step, s.plan.target, s.clock)
        s.settle(t, report(s, worker, t), s.clock)
    raise AssertionError("work did not settle")


def revised(s):
    if not s.control(ControlRequest(s.control_revision, None, Command.REOPEN)):
        raise AssertionError("reopen refused")
    return s.preview_reopen(plan(s.plan.target, replace(s.plan.order, long_step="verify"), RULES))


def body(root, witness):
    out = StringIO()
    export_prefix(root, witness, out)
    return out.getvalue()


class RevisedReports(TestCase):
    def test_revised_scope_survives_later_intent_and_steady_review(self):
        with exercise("write") as (s, worker, root, file):
            finish(s, worker)
            before = s.journal_witness
            preview = revised(s)
            s.approve_reopen(preview)
            approved = s.journal_witness
            finish(s, worker)
            self.assertEqual(s.decision().grade, "PASS")
            self.assertNotIn("Long step  verify", body(root, before))
            for witness in (approved, s.journal_witness):
                exported = body(root, witness)
                self.assertLess(exported.index("Long step  write"), exported.index("Approved  revision 2"))
                tail = exported.split("Approved  revision 2", 1)[1]
                self.assertIn("Long step  verify  Principal transfer  9216 bytes", tail)
                self.assertIn("Final content  pattern", tail)
                self.assertIn("Content generation  2", tail)
                self.assertIn("readback", tail)
                self.assertIn(preview.plan.scope_digest, tail)
            self.assertIn("Result  PASS", body(root, s.journal_witness))

    def test_a_failed_revision_is_visible_only_after_exact_prefix_recovery(self):
        with exercise("write") as (s, worker, root, file):
            finish(s, worker)
            preview = revised(s)
            saved = s.journal_witness
            with patch("os.fsync", side_effect=OSError("sync refused")), self.assertRaises(JournalUncertain):
                s.approve_reopen(preview)
            self.assertNotIn("Long step  verify", body(root, saved))
            self.assertEqual(s.choose(0).method, "wait")
            with TemporaryDirectory() as other, new_journal(other) as store:
                s.recover_journal(store, None, s.plan.target, 2, source=root)
                new = body(other, s.journal_witness)
                self.assertIn("Long step  verify", new)
                self.assertEqual(new.count("Approved  revision 2"), 1)
                self.assertIn("Result  No grade", new)
                self.assertEqual(replay(other, s.journal_witness).history.review.decision, s.decision())
                finish(s, worker)
                self.assertEqual(s.decision().grade, "PASS")

    def test_replay_rejects_repeated_or_unbound_revisions(self):
        with exercise("write") as (s, worker, root, file):
            finish(s, worker)
            preview = revised(s)
            previous = replay(root, s.journal_witness).history
            s.approve_reopen(preview)
            current = replay(root, s.journal_witness).history
            row = current.review
            self.assertEqual(previous.accept(row), current)
            for bad in (replace(row, work=None), replace(row, revision=4),
                        replace(row, method="post"), replace(row, work=replace(row.work, generation=True)),
                        replace(row, work=replace(row.work, required=("zero", "zero")))):
                with self.assertRaises(ValueError):
                    previous.accept(bad)
            with self.assertRaises(ValueError):
                current.accept(row)
