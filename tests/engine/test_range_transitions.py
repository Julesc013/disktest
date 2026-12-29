"""A03/A12–A23. Check every transition against tiny independent block sets."""
from random import Random
from unittest import TestCase

from disktest.coverage import Coverage
from .bench import Bench, HDD, SSD


class RangeTransitions(TestCase):
    def test_uncertain_storage_never_inherits_persistence_or_comparison(self):
        operations = ("read", "write", "barrier", "match", "mismatch", "discard",
                      "unknown", "reset", "uncertain-write", "reported")
        random = Random(1809)
        for size in (1, 2, 7, 31):
            subject = Coverage(size)
            read, written, stable, compared = set(), set(), set(), set()
            for i in range(1024):
                first = random.randrange(size)
                stop = random.randint(first+1, size)
                op = random.choice(operations)
                area = set(range(first, stop))
                if op == "read":
                    read |= area
                if op == "reset":
                    read -= area
                if op in ("reset", "write", "discard", "uncertain-write"):
                    written -= area
                    stable -= area
                    compared -= area
                if op == "write":
                    written |= area
                if op == "barrier":
                    stable |= written & area
                if op == "match":
                    compared |= stable & area
                if op == "mismatch":
                    compared -= area
                subject.record(op, first, stop)
                for key, expected in (("read", read), ("written", written),
                                      ("persisted", stable), ("compared", compared)):
                    witness = size, i, op, first, stop, key
                    self.assertEqual(subject.count(key), len(expected), witness)
                    self.assertEqual(subject.covers(key, first, stop), area <= expected, witness)
                    self.assertEqual({b for a, z in subject.gaps(key) for b in range(a, z)},
                                     set(range(size))-expected, witness)
                self.assertEqual({b for a, z in subject.pending_persistence() for b in range(a, z)},
                                 written-stable)

    def test_fresh_final_observation_and_lost_target(self):
        for target in (HDD, SSD):
            for event in ("lost", "unknown", "ok"):
                bench = Bench(target)
                bench.admit(transfer_blocks=7)
                bench.inject("post", event)
                for _ in range(100):
                    if bench.step() == "review":
                        break
                self.assertTrue(bench.spans("post"))
                if event == "lost":
                    self.assertIsNone(bench.session.decision().grade)
                    later = bench.events[bench.events.index("post")+1:]
                    self.assertFalse(set(later)-{"wait", "identify", "review"})
                else:
                    self.assertEqual(bench.session.decision().grade, "PASS")
                    self.assertEqual(len(bench.spans("post")), 2 if event == "unknown" else 1)
