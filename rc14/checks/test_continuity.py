"""Custody, costs and media history across an interruption or amendment."""
from dataclasses import replace
from unittest import TestCase

from .bench import Bench, GOOD, HDD, ORDER, RULES, SSD, Report
from .test_counter_links import bind, counts, report
from .test_scratch_file import ready, step
from ..controls import Command, ControlRequest
from ..model import LayoutObservation, LayoutState
from ..policy import plan


def request(session, command, method=None):
    return session.control(ControlRequest(session.control_revision, None, command, method))


def revise(target, order=ORDER, rules=RULES):
    return plan(target, order, rules, layout=LayoutObservation(target, LayoutState.BLANK))


def finish(bench):
    for _ in range(30):
        if bench.step() == "review":
            return bench.session.decision().grade
    raise AssertionError(bench.calls)


def reconnect(fault, rules=RULES):
    b = Bench(SSD)
    b.admit(policy=rules)
    s = b.session
    b.expect("baseline")
    if fault:
        b.inject("read", Report(SSD, "fault", hole=(4, 5)))
        b.expect("read")
    s.settle(s.launch(s.choose(0), SSD, 0), Report(None, "lost"), 0)
    back = replace(SSD, instance=2)
    s.settle(s.launch(s.choose(1), back, 1), Report(back, "ok"), 1)
    s.observe_return(back, actor_settled=True)
    b = Bench(back)
    b.session, b.order, b.allow, b.plan, b.now = s, ORDER, True, revise(back, rules=rules), 1
    return b


class Continuity(TestCase):
    def test_return_requires_a_new_challenge_and_delay_for_each_original_fault(self):
        for fault in (False, True):
            with self.subTest(fault=fault):
                b = reconnect(fault)
                s = b.session
                s.approve_return(s.preview_return(b.plan), b.target)
                self.assertEqual(finish(b), "PASS")
                self.assertEqual(b.spans("read"), [(0, 32)])
                self.assertEqual(b.spans("stability"), [(4, 5)] if fault else [])
                self.assertCountEqual(b.spans("write"), [(0, 1), (4, 5)] if fault else [(0, 1)])
                self.assertEqual(b.now, 3 if fault else 1)

    def test_return_cannot_approve_an_underfunded_combined_challenge(self):
        b = reconnect(True, RULES.replace('"write_limit_blocks": 4', '"write_limit_blocks": 1'))
        with self.assertRaises(PermissionError):
            b.session.preview_return(b.plan)
        self.assertFalse(b.session.approved)
        self.assertEqual(b.calls, [])

    def test_equivalent_read_plan_never_issues_discard_twice(self):
        for prior in (False, True):
            with self.subTest(prior=prior):
                b = Bench(SSD)
                b.admit(replace(ORDER, discard=prior))
                self.assertEqual(finish(b), "PASS")
                s = b.session
                self.assertTrue(request(s, Command.REOPEN))
                b.order = replace(ORDER, long_step="read", discard=True)
                b.plan = revise(SSD, b.order)
                s.approve_reopen(s.preview_reopen(b.plan))
                self.assertEqual(finish(b), "PASS")
                self.assertEqual(len(b.spans("discard")), 1)
                if prior:
                    self.assertEqual(len(b.spans("read")), 1)

    def test_rebaseline_cannot_normalise_newly_remapped_blocks(self):
        b = Bench()
        b.layout = False
        b.admit()
        s = b.session

        def sample(i, method, n):
            b.now = i
            b.inject(method, report(s, bind(s, counts(i, i, remapped=n, uncorrected=0))))
            b.expect(method)

        sample(1, "baseline", 5)
        b.expect("write flush compare zero flush verify")
        sample(2, "post", 5)
        b.expect("review")
        self.assertEqual(s.decision().grade, "PASS")
        self.assertTrue(request(s, Command.REOPEN))
        s.approve_reopen(s.preview_reopen(revise(HDD, rules=RULES.replace("64", "65"))))
        sample(3, "baseline", 6)
        b.expect("verify")
        sample(4, "post", 6)
        self.assertIn("media-growth", s.decision().missing)
        self.assertIsNone(s.decision().grade)

    def test_skipping_cannot_disable_the_only_safe_scratch_cleanup(self):
        with ready() as (s, scratch, worker, file, changes, live, root):
            step(s, scratch, worker, "baseline")
            step(s, scratch, worker, "label")
            self.assertTrue(request(s, Command.INTERRUPT))
            self.assertFalse(request(s, Command.SKIP, "activity"))
            self.assertTrue(request(s, Command.RESUME))
            step(s, scratch, worker, "activity")
            self.assertTrue(request(s, Command.INTERRUPT))
            self.assertTrue(request(s, Command.SKIP, "health"))
            self.assertTrue(request(s, Command.END))
            for method in ("clear", "verify", "post"):
                step(s, scratch, worker, method)
            self.assertEqual(changes, [True, False])
            self.assertEqual(s.choose(0).method, "review")
            self.assertIsNone(s.decision().grade)

    def test_unsupported_page_can_raise_doubt_but_cannot_certify_exhaustion(self):
        b = Bench(SSD)
        b.admit()
        b.inject("wear", Report(SSD, "unsupported", replace(GOOD, life_left=0)))
        b.expect("baseline read write flush compare wear")
        self.assertIsNone(b.session.decision().grade)
        self.assertIn("uncertain-health", b.session.decision().missing)
        self.assertEqual(b.session.choose(0).route, "alternate")
