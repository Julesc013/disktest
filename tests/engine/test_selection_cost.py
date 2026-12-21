"""A03/A16/A21/A23/A29. Count visits, including keyed lookups, without timing."""
from dataclasses import replace
from unittest import TestCase
from unittest.mock import patch

from .bench import Bench, SSD, HDD
from disktest.model import Action


class Count(dict):
    visits = 0

    def items(self):
        for entry in super().items():
            self.visits += 1
            yield entry

    def values(self):
        for value in super().values():
            self.visits += 1
            yield value

    def get(self, key, default=None):
        self.visits += 1
        return super().get(key, default)

    def __contains__(self, key):
        self.visits += 1
        return super().__contains__(key)

    def __getitem__(self, key):
        self.visits += 1
        return super().__getitem__(key)


def fragmented(n, width, funds, late=False):
    b = Bench(replace(SSD, blocks=n * width + 2))
    b.admit()
    b.expect("baseline")
    media = b.session.surface
    media.frontier = b.target.blocks
    media.write_budget = funds
    media.samples = Count()
    for index in range(n):
        lo = 1 + width * index
        span = lo, lo + (1 if late and index == n-1 else width)
        media.incidents[span] = 2
        media.deferred[lo] = span[1]
        media.samples[span] = "write"
    return b.session


class SelectionCost(TestCase):
    def test_blocked_and_affordable_last_challenge(self):
        for n in (1, 8, 16, 32, 64, 128, 256):
            for width, funds, late in ((2, 0, False), (2, 2, False), (3, 2, True)):
                with self.subTest(n=n, width=width, funds=funds):
                    s = fragmented(n, width, funds, late)
                    media = s.surface
                    before = tuple(media.deferred.items())
                    action = s.choose(0)
                    if late or (n == 1 and funds == width):
                        last = before[-1]
                        self.assertEqual(action, Action("write", "local challenge", last))
                    else:
                        self.assertEqual(action.method, "wear")
                    self.assertLessEqual(media.samples.visits, 12 * n + 8)
                    self.assertEqual((media.write_budget, tuple(media.deferred.items())), (funds, before))
                    self.assertIn("stability", s.decision().missing)

    def test_delayed_last_item_keeps_the_nearest_wake(self):
        s = fragmented(64, 3, 2, late=True)
        chosen = s.choose(0)
        s._defer(chosen, 0)
        self.assertEqual(s.choose(0).method, "wear")
        s.proofs["wear"] = 1
        self.assertEqual(s.choose(0).wake, 1)
        self.assertEqual(s.choose(1), chosen)

    def test_boolean_queries_do_not_materialise_all_gaps(self):
        for disk in (SSD, HDD):
            b = Bench(disk)
            b.admit()
            m = b.session.surface
            for i in range(1, disk.blocks, 2):
                m.coverage.record("write" if disk == HDD else "read", i, i+1)
            expected = tuple((i, i+1) for i in range(0, disk.blocks, 2))
            with patch.object(m.coverage, "gaps", side_effect=AssertionError("materialised")):
                self.assertIn("surface", b.session.decision().missing)
                if disk == HDD:
                    self.assertEqual(m.finish_sweep().method, "flush")
            self.assertEqual(m.gaps(), expected)
