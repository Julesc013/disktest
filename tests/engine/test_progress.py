"""A03/A16/A21. An independent partial-completion provider and the recording bench."""

from collections import Counter
from itertools import combinations
import unittest

from .bench import Bench, GOOD, HDD, ORDER, RULES, SSD, Report
from disktest.model import LayoutObservation, LayoutState
from disktest.policy import plan
from disktest.session import Session
from disktest.model import Action


def two_gaps(target, left, right, permanent):
    """Observe effects, not internal coverage. A cut-off is an experiment limit."""
    p = plan(target, ORDER, RULES, layout=LayoutObservation(target, LayoutState.BLANK))
    s = Session(p)
    s.approve(p)
    hit, served, repeats = set(), set(), Counter()
    now = 0
    for _ in range(32):
        a = s.choose(now)
        if a.method == "wait":
            if a.wake <= now:
                raise AssertionError("non-advancing wait")
            now = a.wake
            continue
        if a.method == "review":
            break
        ticket = s.launch(a, target, now)
        result = Report(target, "blank" if a.method == "verify" else "ok", GOOD)
        if a.method == p.surface:
            lo, hi = a.span
            for bad in (left, right):
                if lo <= bad < hi and (bad in permanent or bad not in hit):
                    hit.add(bad)
                    result = Report(target, "fault", hole=(bad, bad + 1),
                                    unsubmitted="served-set" if a.method == "zero" else None)
                    hi = bad
                    break
            if served.intersection(range(lo, hi)):
                raise AssertionError("completed prefix replayed")
            served.update(range(lo, hi))
            repeats[now, a.span, result.hole] += 1
        s.settle(ticket, result, now)
    return hit, served, max(repeats.values()), s.decision().grade


class Progress(unittest.TestCase):
    def test_all_interior_pairs_and_controls(self):
        for target in (SSD, HDD):
            for persistent in (False, True):
                complete = spins = false_pass = 0
                for low, high in combinations(range(1, 31), 2):
                    permanent = {low} if persistent else set()
                    hit, served, maximum, grade = two_gaps(target, low, high, permanent)
                    self.assertEqual(hit, {low, high})
                    complete += served == set(range(32)) - permanent
                    spins += maximum >= 10
                    false_pass += persistent and grade == "PASS"
                with self.subTest(target=target.media, persists=persistent):
                    self.assertEqual((complete, spins, false_pass), (435, 0, 0))

    def test_ends_and_reversed_or_dual_persistence(self):
        for target in (SSD, HDD):
            for permanent in (set(), {0}, {31}, {0, 31}):
                with self.subTest(target=target.media, permanent=permanent):
                    hit, served, maximum, grade = two_gaps(target, 0, 31, permanent)
                    self.assertEqual(hit, {0, 31})
                    self.assertEqual(served, set(range(32)) - permanent)
                    self.assertLess(maximum, 10)
                    if permanent:
                        self.assertIsNone(grade)

    def test_adjacent_zero_end_to_end(self):
        b = Bench(HDD)
        b.inject("zero", Report(HDD, "fault", hole=(4, 5), unsubmitted="cut-1"),
                 Report(HDD, "fault", hole=(5, 6), unsubmitted="cut-2"))
        b.admit()
        for _ in range(24):
            if b.step() == "review":
                break
        self.assertEqual(b.stable, bytes(32))
        self.assertEqual(b.session.decision().grade, "PASS")

    def test_empty_prefix_is_no_write_but_out_of_scope_flush_still_fails(self):
        b = Bench(HDD)
        b.admit()
        b.inject("zero", Report(HDD, "fault", hole=(4, 5), unsubmitted="prefix-only"))
        b.perform(Action("zero", "no prefix", (4, 5)))
        self.assertFalse(b.pending)
        b.perform(Action("zero", "real prefix", (4, 5)))
        with self.assertRaises(AssertionError):
            b.perform(Action("flush", "wrong range", (5, 6)))

    def test_narrower_reply_does_not_orphan_the_original_stability_claim(self):
        # One initial three-block fault becomes a precise one-block fault.
        for offset in (4, 5, 6):
            with self.subTest(offset=offset):
                b = Bench(SSD)
                b.inject("read", Report(SSD, "fault", hole=(4, 7)), "ok",
                         Report(SSD, "fault", hole=(offset, offset + 1)))
                b.admit()
                for _ in range(50):
                    if b.step() == "review":
                        break
                self.assertEqual(b.session.decision().grade, "PASS")
                for kind in ("write", "compare", "stability"):
                    challenged = [i for start, end in b.spans(kind) for i in range(start, end) if i]
                    self.assertEqual(sorted(challenged), [4, 5, 6])
                self.assertEqual(b.spans("read").count((0, 32)), 1)

    def test_unfunded_parent_repair_keeps_the_hole_visible(self):
        b = Bench(SSD)
        b.inject("read", Report(SSD, "fault", hole=(4, 10)), "ok",
                 Report(SSD, "fault", hole=(5, 6)))
        b.admit()
        for _ in range(45):
            b.step()
        self.assertIsNone(b.session.decision().grade)
        self.assertLessEqual(sum(end-start for start, end in b.spans("write")), 4)
        self.assertIn("functional sample", b.session.decision().missing)

    def test_more_than_eight_sessions_actually_use_the_same_selector(self):
        for width in (8, 12, 16):
            for reverse in (False, True):
                with self.subTest(width=width, reverse=reverse):
                    from .test_fairness import shift
                    finish, _ = shift(reverse, (0,), width=width)
                    self.assertEqual(finish[0], 50400)
                    self.assertEqual(sum(t == 0 for t in finish.values()), width - 1)

    def test_unrelated_sample_and_wear_during_a_permanent_read_hole(self):
        b = Bench(SSD)
        b.admit()
        trouble = Report(SSD, "fault", hole=(4, 5))
        b.inject("read", trouble, Report(SSD, "fault", hole=(12, 13)), "ok",
                 trouble, "ok", *([trouble] * 100))
        for _ in range(55):
            b.step()
        self.assertEqual(b.session.gaps(), ((4, 5),))
        self.assertEqual(b.spans("write").count((4, 5)), 1)
        self.assertIn((0, 1), b.spans("compare"))
        self.assertIn((12, 13), b.spans("stability"))
        self.assertNotIn((4, 5), b.spans("stability"))
        self.assertTrue(b.spans("wear"))
        self.assertIsNone(b.session.decision().grade)
        self.assertFalse(b.discarded)
        b.program["read"].clear()
        for _ in range(25):
            if b.step() == "review":
                break
        self.assertEqual(b.session.decision().grade, "PASS")
        self.assertEqual(len(b.spans("write")), 3)

    def test_idle_wait_never_spends_a_sample_over_an_unread_front(self):
        b = Bench(SSD)
        b.admit()
        b.inject("read", "busy", "busy", "busy")
        b.expect("baseline read")
        for _ in range(4):
            b.step()
        self.assertFalse(b.spans("write"))
        self.assertIsNone(b.session.decision().grade)
