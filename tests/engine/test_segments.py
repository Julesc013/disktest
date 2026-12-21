"""R2/R7. No target allocation. Scope, prefix and storage cut points are independent."""
from dataclasses import replace
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from disktest.evidence import EVIDENCE_NAME, JournalFull, JournalUncertain, new_journal, replay
from disktest.records import Resolution, Settlement
from .test_evidence import INTENT


def dispatch(store, ticket, span=(0, 512)):
    item = replace(INTENT, ticket=ticket, span=span)
    store.intent(item)
    return store.settlement(Settlement(item, "complete", span))


class Segments(TestCase):
    def test_rollover_reserves_resolution_and_conflict_before_effect(self):
        with TemporaryDirectory() as d, new_journal(d, limit=3650, segments=3) as store:
            for n in range(1, 4):
                item = replace(INTENT, ticket=n)
                store.intent(item)
                store.settlement(Settlement(item, "unknown"))
                tail = store.resolution(Resolution(item, "complete", item.span, "checked"))
            self.assertEqual(len(list(Path(d).glob(EVIDENCE_NAME+"*"))), 3)
            with self.assertRaises(JournalFull):
                dispatch(store, 4)
            self.assertEqual(len(replay(d, tail).synced), 9)
            tail = store.resolution(Resolution(item, "conflict", None, "opposite"))
            self.assertTrue(replay(d, tail, collect=False).history.conflict)
            self.assertLessEqual(max(p.stat().st_size for p in Path(d).iterdir()), 4096)

    def test_witness_spans_segments_but_cannot_certify_a_hole_or_unsynced_tail(self):
        with TemporaryDirectory() as d, new_journal(d, limit=3650, segments=5) as store:
            first = dispatch(store, 1)
            current = dispatch(store, 2)
            last = dispatch(store, 3)
            before = replay(d, first)
            self.assertEqual((len(before.synced), len(before.observed)), (2, 6))
            with TemporaryDirectory() as copy, new_journal(copy, limit=8192, segments=2) as fresh:
                self.assertEqual(fresh.restore_from(d, current), current)
                self.assertEqual(replay(copy, current).synced, before.observed[:4])
            middle = sorted(Path(d).glob(EVIDENCE_NAME+"*"))[1]
            middle.unlink()
            self.assertFalse(replay(d, last).verified)
            self.assertIsNone(replay(d, last, collect=False).history)
            self.assertTrue(replay(d, first).verified)
            with TemporaryDirectory() as copy, new_journal(copy, limit=8192, segments=2) as fresh:
                with self.assertRaises(ValueError):
                    fresh.restore_from(d, last)
                self.assertEqual(replay(copy).observed, ())

    def test_rotation_sync_loss_preserves_last_witness(self):
        with TemporaryDirectory() as d, new_journal(d, limit=3650, segments=2) as store:
            previous = dispatch(store, 1)
            with patch("os.fsync", side_effect=OSError("directory sync lost")):
                with self.assertRaises(JournalUncertain):
                    dispatch(store, 2)
            self.assertEqual(replay(d, previous).synced[-1].effect, "complete")
            with self.assertRaises(JournalUncertain):
                dispatch(store, 2)

    def test_process_exit_after_sync_precedes_any_live_credit(self):
        with TemporaryDirectory() as d:
            read_end, write_end = os.pipe()
            pid = os.fork()
            if not pid:
                os.close(read_end)
                try:
                    with new_journal(d, limit=3650, segments=3) as store:
                        dispatch(store, 1)
                        tail = store.intent(replace(INTENT, ticket=2))
                        os.write(write_end, ("%d %d %s" % (tail.sequence, tail.end, tail.digest)).encode())
                        os._exit(0)
                finally:
                    os._exit(1)
            os.close(write_end)
            try:
                payload = os.read(read_end, 256)
            finally:
                os.close(read_end)
            self.assertEqual(os.waitpid(pid, 0)[1], 0)
            from disktest.evidence import PrefixWitness
            sequence, end, digest = payload.decode().split()
            snapshot = replay(d, PrefixWitness(int(sequence), int(end), digest), collect=False)
            self.assertEqual(snapshot.history.last.ticket, 2)
            self.assertTrue(snapshot.history.outstanding)
            self.assertFalse(snapshot.synced)

    def test_fourteen_tb_has_one_contiguous_logical_prefix(self):
        capacity = 14_000_000_000_000
        step = 1 << 30
        count = (capacity + step - 1) // step
        self.assertEqual(count, 13039)
        with TemporaryDirectory() as d, new_journal(d, segments=16) as store:
            for index, start in enumerate(range(0, capacity, step), 1):
                tail = dispatch(store, index, (start, min(capacity, start + step)))
            result = replay(d, tail, collect=False)
            self.assertTrue(result.verified)
            self.assertIsNone(result.problem)
            self.assertEqual(result.observed, ())
            self.assertEqual(result.history.last.span, (step*(count-1), capacity))
            self.assertEqual(result.history.principal_bytes, capacity)
            self.assertFalse(result.history.outstanding)
            sizes = [p.stat().st_size for p in Path(d).glob(EVIDENCE_NAME+"*")]
            self.assertGreater(len(sizes), 1)
            self.assertLessEqual(max(sizes), 1 << 20)
            self.assertEqual(sum(sizes), tail.end)
            self.assertEqual(tail.sequence, 2*count)
