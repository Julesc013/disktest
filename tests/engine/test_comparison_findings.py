"""A16–A20/A28. A comparison anomaly needs a causal, scoped disposition."""
from dataclasses import replace
import hashlib
from unittest import TestCase
from unittest.mock import patch

from .test_file_workloads import exercise, report
from disktest.evidence import replay


def digest(data):
    return hashlib.sha256(data).hexdigest()


class ComparisonFindings(TestCase):
    def first(self, s, worker, file, *, host):
        for name in ("baseline", "write", "flush", "compare", "pattern", "flush"):
            action = s.choose(0)
            self.assertEqual(action.method, name)
            t = s.launch(action, s.plan.target, 0)
            s.settle(t, report(s, worker, t), 0)
        clear = file.path.read_bytes()
        corrupt = bytes([clear[0]^1]) + clear[1:]
        t = s.launch(s.choose(0), s.plan.target, 0)
        transfer = worker._transfer
        def first_check(ticket):
            reply = transfer(ticket)
            self.assertIsNotNone(reply.content)
            self.assertEqual(reply.content.actual, digest(clear if host else corrupt))
            self.assertEqual(reply.content.expected, digest(clear))
            if host:
                return replace(reply, result="mismatch", content=replace(reply.content, expected=digest(corrupt)))
            return reply
        with patch.object(file, "read", return_value=clear if host else corrupt), patch.object(
                worker, "_transfer", side_effect=first_check):
            reply = worker.execute(t)
        s.settle(t, reply, 0)
        self.assertIn("comparison", s.decision().missing)
        self.assertIsNone(s.decision().grade)
        return reply, clear, corrupt

    def second(self, s, worker, file, data, **changes):
        t = s.launch(s.choose(60), s.plan.target, 60)
        self.assertEqual(t.action.method, "readback")
        # Inject the independent provider before the owner witnesses the reply.
        fields = dict(reader="independent", verifier="reference", path_checked=True)
        fields.update(changes)
        transfer = worker._transfer
        def second_check(ticket):
            reply = transfer(ticket)
            return replace(reply, content=replace(reply.content, **fields))
        with patch.object(file, "read", return_value=data), patch.object(worker, "_transfer", side_effect=second_check):
            s.settle(t, worker.execute(t), 60)

    def test_producer_and_two_reads_agree_only_the_first_checker_was_wrong(self):
        with exercise("verify") as (s, worker, root, file):
            original, clear, corrupt = self.first(s, worker, file, host=True)
            self.second(s, worker, file, clear)
            self.assertNotIn("comparison", s.decision().missing)
            self.assertIn("comparison", s.resolutions)
            self.assertIn("final health", s.decision().missing)
            for method in ("verify", "post"):
                t = s.launch(s.choose(60), s.plan.target, 60)
                self.assertEqual(t.action.method, method)
                s.settle(t, report(s, worker, t), 60)
            self.assertEqual(s.decision().grade, "PASS")
            history = replay(root, s.journal_witness)
            self.assertEqual(history.history.review.decision, s.decision())
            values = [row.content for row in history.synced if getattr(row, "content", None)]
            self.assertIn(original.content, values)
            self.assertEqual(values[-1].actual, digest(clear))

    def test_target_rejection_requires_independent_path_and_same_wrong_bytes(self):
        for result in ("attributed", "unattributed", "different", "later-clean", "same-reader",
                       "same-checker", "no-control", "malformed"):
            with self.subTest(result=result), exercise("verify") as (s, worker, root, file):
                original, clear, corrupt = self.first(s, worker, file, host=False)
                data = {"later-clean":clear, "different":corrupt[::-1]}.get(result, corrupt)
                fields = dict(target_fault=result != "unattributed")
                if result == "same-reader":
                    fields.update(reader=original.content.reader)
                if result == "same-checker":
                    fields.update(verifier=original.content.verifier)
                if result == "no-control":
                    fields.update(path_checked=False)
                if result == "malformed":
                    fields.update(target_fault=1)
                self.second(s, worker, file, data, **fields)
                self.assertEqual(s.decision().grade, "FAIL" if result == "attributed" else None)
                if result == "attributed":
                    self.assertEqual(s.decision().failures, ("confirmed-content-loss",))
                else:
                    self.assertIn("comparison", s.decision().missing)
                self.assertEqual(replay(root, s.journal_witness).history.review.decision, s.decision())

    def test_correcting_a_checker_without_independent_controls_cannot_clear_it(self):
        with exercise("verify") as (s, worker, root, file):
            original, clear, corrupt = self.first(s, worker, file, host=True)
            self.second(s, worker, file, clear, path_checked=False)
            self.assertIsNone(s.decision().grade)
            self.assertIn("comparison", s.decision().missing)
