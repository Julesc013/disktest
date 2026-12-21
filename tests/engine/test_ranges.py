"""Check the replacement against a tiny exhaustive model, never against itself."""
import json
import random
import runpy
import unittest
from pathlib import Path

CASES = Path(__file__).resolve().parents[2] / "docs/0.9.0/rc14/cases"
reference = runpy.run_path(str(CASES / "check_ranges.py"))


def actual(case):
    from disktest.coverage import Coverage
    facts = Coverage(case["blocks"])
    for event in case["events"]:
        facts.record(*event)
    return [list(span) for span in facts.gaps(case["proof"])]


class CoverageAccounting(unittest.TestCase):
    def test_published_examples(self):
        for case in json.loads((CASES / "ranges.json").read_text(encoding="utf-8")):
            with self.subTest(case=case["id"]):
                if "reject" in case:
                    with self.assertRaisesRegex(ValueError, case["reject"]):
                        actual(case)
                else:
                    self.assertEqual(actual(case), case["gaps"])

    def test_seeded_overlaps_and_invalidations(self):
        from disktest.coverage import Coverage
        rng = random.Random(1401)
        for size in (1, 2, 17, 63):
            facts = Coverage(size)
            events = []
            for index in range(180):
                lo, hi = sorted(rng.sample(range(size + 1), 2))
                kind = rng.choice(("read", "write", "barrier", "match", "mismatch",
                                   "uncertain-write", "reported", "discard", "unknown", "reset"))
                events.append((kind, lo, hi))
                facts.record(kind, lo, hi)
                for proof in ("read", "persisted", "compared"):
                    case = dict(blocks=size, proof=proof, events=events)
                    missing = reference["missing"](case)
                    self.assertEqual([list(x) for x in facts.gaps(proof)],
                                     missing, (size, index, proof))
                    self.assertEqual(facts.count(proof), size - sum(right-left for left, right in missing))
                    self.assertEqual(facts.first_gap(proof), tuple(missing[0]) if missing else None)
                    covered = all(left >= hi or right <= lo for left, right in missing)
                    self.assertEqual(facts.covers(proof, lo, hi), covered, (size, index, proof))

    def test_one_sparse_hole_in_fourteen_terabytes(self):
        from disktest.coverage import Coverage
        end = 14_000_000_000_000 // 512
        bad = 11_000_000_000_000 // 512
        facts = Coverage(end)
        facts.record("read", 0, bad)
        facts.record("read", bad + 1, end)
        facts.record("read", bad + 1, end)
        self.assertEqual(facts.gaps("read"), ((bad, bad + 1),))
        facts.record("read", bad, bad + 1)
        self.assertFalse(facts.gaps("read"))
