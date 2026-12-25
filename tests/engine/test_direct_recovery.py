"""W14-03/05 · A04/A11/A16/A20/A28. Recovery of a separate evidence copy."""
import os
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from disktest import direct_io
from disktest.evidence import EVIDENCE_NAME, JournalUncertain, new_journal, replay
from .test_direct_order import prepare, run
from .test_received_partitions import incoming, mbr


def invalidate(directory):
    path = directory/EVIDENCE_NAME
    info = path.stat()
    os.utime(path, ns=(info.st_atime_ns, info.st_mtime_ns-10**9))


class DirectRecovery(TestCase):
    def test_an_unbound_journal_cannot_inherit_the_pending_pass(self):
        for unit, reserved in ((512, False), (4096, True)):
            for fail in (False, True):
                with self.subTest(unit=unit, fail=fail), incoming(mbr(unit)) as (order, image, removals):
                    ui = prepare(order)
                    root = order.recorder.directory
                    commit = order.owner.journal.review
                    seen = []
                    def review(row):
                        if row.decision.grade == "PASS" and not seen:
                            seen.append(row.method)
                            if fail:
                                invalidate(root)
                        return commit(row)
                    with patch.object(order.owner.journal, "review", review):
                        if fail:
                            with self.assertRaises(JournalUncertain):
                                run(order, ui)
                        else:
                            self.assertEqual(run(order, ui).decision().grade, "PASS")
                    self.assertEqual(seen, ["post"])
                    self.assertEqual(len(removals), 1)
                    self.assertEqual(image.read_bytes(), bytes(128*unit))
                    if fail:
                        self.assertEqual(ui.session.pending_review.decision.grade, "PASS")
                        self.restore(order, ui.session, root, reserved, unit, 128*unit, delay=60 if reserved else 0)

    def test_settle_only_the_live_receipt_on_a_private_copy(self):
        for returned, delay in ((False, 0), (True, 0), (True, 60)):
            with self.subTest(returned=returned, delay=delay), incoming(mbr(512)) as (order, image, removals):
                ui = prepare(order)
                root = order.recorder.directory
                call = direct_io.call
                writes = []
                def intercept(fn, *args, **kwargs):
                    if fn is not os.pwritev:
                        return call(fn, *args, **kwargs)
                    def issue(*values):
                        count = fn(*values)
                        writes.append(count)
                        invalidate(root)
                        return count
                    if not returned:
                        invalidate(root)
                    return call(issue, *args, **kwargs)
                with patch.object(direct_io, "call", intercept), self.assertRaises(JournalUncertain):
                    run(order, ui)
                s = ui.session
                self.assertEqual(writes, [512] if returned else [])
                self.assertFalse(removals)
                self.assertTrue(replay(root, s.journal_witness).history.outstanding)
                self.restore(order, s, root, True, 512 if returned else 0, 0, delay=delay)

    def restore(self, order, session, root, reserved, sample, principal, *, delay):
        original = session.journal_witness
        previous = replay(root, original)
        self.assertTrue(previous.verified)
        self.assertTrue(session.journal_failed)
        self.assertIsNone(session.decision().grade)
        with TemporaryDirectory() as directory, new_journal(directory, reserve=reserved) as copy, \
                patch.object(os, "pwritev", side_effect=AssertionError("repeated sample")), \
                patch.object(direct_io, "_remove_child", side_effect=AssertionError("repeated removal")):
            now = session.clock + delay
            session.recover_journal(copy, None, session.plan.target, now, source=root)
            current = replay(directory, session.journal_witness)
            self.assertTrue(current.verified)
            self.assertEqual(current.synced[:len(previous.synced)], previous.synced)
            self.assertEqual(replay(root, original).synced, previous.synced)
            self.assertEqual(current.history.sample_bytes, sample)
            self.assertEqual(current.history.principal_bytes, principal)
            self.assertFalse(current.history.outstanding)
            self.assertFalse(current.history.unresolved)
            self.assertIsNot(copy, order.owner.journal)
            self.assertFalse(session.journal_failed)
            self.assertFalse(session.approved)
            self.assertTrue(session.lost)
            self.assertIsNone(session.decision().grade)
            self.assertEqual(current.history.review.method, "custody")
            self.assertEqual(current.history.review.decision, session.decision())
            self.assertEqual(current.history.review.clock, now)
            self.assertEqual(current.history.review.next_action, session.choose(now))
            if delay:
                self.assertEqual(session.choose(now).method, "identify")
            for row in current.synced[len(previous.synced):]:
                if hasattr(row, "decision"):
                    self.assertIsNone(row.decision.grade)
