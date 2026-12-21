"""A02–A04/A14–A16/A28. Abrupt exits at each acknowledged guarded transition."""
from dataclasses import replace
import json
import os
from tempfile import TemporaryDirectory
from unittest import TestCase

from . import test_review_history
from .bench import Report
from .test_guarded_dispatch import DISK, scope
from disktest.binding import guard
from disktest.controls import EffectReceipt, Effect
from disktest.evidence import new_journal, PrefixWitness, replay
from disktest.records import Intent, Resolution, Settlement


def stop_at(root, number, pipe):
    live = scope()
    with new_journal(root, limit=4800, segments=16) as store, guard(root, lambda: live) as held:
        append = store._append
        def observe(record, reserve):
            tail = append(record, reserve)
            os.write(pipe, (json.dumps(vars(tail))+"\n").encode("ascii"))
            if tail.sequence == number:
                os._exit(0)
            return tail
        store._append = observe
        b = test_review_history.ReviewHistory().start(store, held)
        s = b.session
        b.expect("baseline write flush compare")
        t = s.launch(s.choose(0), DISK, 0)
        b.inject("zero", Report(DISK, "fault", hole=(7, 32)))
        b.perform(t.action)
        s.settle(t, Report(DISK, "unknown"), 0)
        s.resolve_effect(EffectReceipt(t, DISK, True, Effect.PARTIAL, "prefix", 7))
        b.expect("zero flush verify post review")


class ProcessEvidence(TestCase):
    def check_prefix(self, state, number):
        self.assertTrue(state.verified)
        history = state.history
        self.assertEqual(history.sample_bytes, 0 if number < 4 else 512)
        self.assertEqual(history.principal_bytes, 0 if number < 11 else 3584 if number < 14 else 16384)
        self.assertEqual(history.outstanding, number in (4, 9, 13))
        self.assertEqual(history.unresolved, number == 10)
        expected = {2:"approve", 3:"baseline", 6:"write", 7:"flush", 8:"compare", 12:"resolve",
                    15:"zero", 16:"flush", 17:"verify", 18:"post"}
        self.assertEqual(history.review and history.review.method, expected.get(number))
        self.assertEqual(history.review and history.review.decision.grade, "PASS" if number == 18 else None)
        self.assertFalse(hasattr(history, "approve"))

    def test_each_process_exit_with_and_without_the_last_acknowledgement(self):
        for number in range(1, 19):
            with self.subTest(boundary=number), TemporaryDirectory() as root:
                rd, wr = os.pipe()
                pid = os.fork()
                if not pid:
                    os.close(rd)
                    try:
                        stop_at(root, number, wr)
                    finally:
                        os._exit(1)
                os.close(wr)
                with os.fdopen(rd, "rb") as stream:
                    rows = [PrefixWitness(**json.loads(line)) for line in stream]
                self.assertEqual(os.waitpid(pid, 0)[1], 0)
                self.assertEqual(len(rows), number)
                latest = replay(root, rows[-1], collect=False)
                self.check_prefix(latest, number)
                older = replay(root, rows[-2] if number > 1 else None)
                self.assertEqual(len(older.observed), number)
                self.assertEqual(len(older.synced), number-1)
                if number > 1:
                    self.check_prefix(older, number-1)
                else:
                    self.assertIsNone(older.history)

    def test_resolution_cannot_assert_a_middle_or_nonprincipal_prefix(self):
        for method in ("zero", "pattern", "write", "label"):
            with self.subTest(method=method), TemporaryDirectory() as root, new_journal(root) as journal:
                item = Intent("fixture", "a"*64, "target", 1, 1, method, (0, 2048), logical=512)
                journal.intent(item)
                witness = journal.settlement(Settlement(item, "unknown"))
                prefix = Resolution(item, "partial", (0, 1024), "proof")
                with self.assertRaises(ValueError):
                    journal.resolution(replace(prefix, span=(512, 1024)))
                if method in ("zero", "pattern"):
                    witness = journal.resolution(prefix)
                    self.assertEqual(replay(root, witness).history.principal_bytes, 1024)
                else:
                    with self.assertRaises(ValueError):
                        journal.resolution(prefix)
                    self.assertTrue(replay(root, witness).history.unresolved)
