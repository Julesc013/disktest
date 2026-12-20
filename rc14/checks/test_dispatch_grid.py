"""A04/A09/A14/A17/A21. Every position on hand-specified clean methods."""
from dataclasses import replace
from itertools import product
import unittest

from .bench import Bench, GOOD, HDD, SSD, ORDER, Report

# Ordered expectations are independent of the planner. "verify" checks layout.
SAMPLE = "write flush compare"
PRINCIPAL = {"read": "read " + SAMPLE, "write": SAMPLE + " zero flush",
             "verify": SAMPLE + " pattern flush readback"}
MUTATE = ("write", "zero", "pattern", "discard", "label", "clear")


def journeys():
    for target, choice in product((HDD, SSD), ("auto", "read", "write", "verify")):
        default = "write" if target == HDD else "read"
        selected = default if choice == "auto" else choice
        wear = " wear" if target == SSD else ""
        yield target, replace(ORDER, long_step=choice), (
            "baseline " + PRINCIPAL[selected] + wear + " verify post").split()
    yield SSD, replace(ORDER, scratch=True, discard=True), (
        "baseline label activity health read clear " + SAMPLE + " wear discard verify post").split()


def prefix(target, order, methods):
    b = Bench(target)
    b.layout = False
    b.admit(order)
    b.expect(" ".join(methods))
    return b


class DispatchGrid(unittest.TestCase):
    def test_every_clean_oracle_finishes(self):
        for target, order, flow in journeys():
            with self.subTest(medium=target.media, order=order):
                b = prefix(target, order, flow)
                b.expect("review")
                self.assertEqual(b.session.decision().grade, "PASS")

    def test_changed_binding_before_and_during_every_dispatch(self):
        for target, order, flow in journeys():
            for pos, timing, change in product(range(len(flow)), ("before", "during"),
                                                ("identity", "instance", "exclusive", "blocks")):
                with self.subTest(medium=target.media, order=order, pos=pos, change=change, when=timing):
                    new = replace(target, **{change: {"identity": "other", "instance": 3,
                                                       "exclusive": False, "blocks": 31}[change]})
                    b = prefix(target, order, flow[:pos])
                    s = b.session
                    a = s.choose(0)
                    self.assertEqual(a.method, flow[pos])
                    if timing == "before":
                        with self.assertRaises(PermissionError):
                            s.launch(a, new, 0)
                    else:
                        ticket = s.launch(a, target, 0)
                        s.progress(ticket, target.blocks * target.logical)
                        self.assertIsNone(s.decision().grade)
                        self.assertEqual(s.choose(0).method, "settle")
                        s.settle(ticket, Report(new, "ok", replace(GOOD, media_errors=1)), 1)
                        if a.method in MUTATE:
                            self.assertEqual(s.possible, a.span or (0, 32))
                    self.assertIsNone(s.decision().grade)
                    self.assertIn("custody", s.decision().missing)
                    self.assertEqual(s.choose(50400).method, "identify")
                    self.assertEqual(len(b.calls), pos)

    def test_busy_then_recover_and_contradict_at_final(self):
        for target, order, flow in journeys():
            for pos, method in enumerate(flow):
                with self.subTest(medium=target.media, order=order, pos=pos):
                    b = prefix(target, order, flow[:pos])
                    b.inject(method, "busy")
                    b.step()
                    self.assertIsNone(b.session.decision().grade)
                    b.inject("post", Report(target, "ok", replace(GOOD, media_errors=1)))
                    for _ in range(48):
                        if "media-growth" in b.session.decision().missing:
                            break
                        self.assertIsNone(b.session.decision().grade)
                        b.step()
                    self.assertIn("media-growth", b.session.decision().missing)
                    for op in MUTATE:
                        # During setup-health or wear backoff an independent
                        # adverse post can pre-empt the elective discard.
                        suppressed = op == "discard" and method in ("health", "wear")
                        expected = (0 if suppressed else flow.count(op)) + int(op == method)
                        self.assertEqual(len(b.spans(op)), expected, op)

    def test_unknown_mutation_never_replays_by_timeout(self):
        for target, order, flow in journeys():
            for pos, method in enumerate(flow):
                if method not in MUTATE:
                    continue
                with self.subTest(medium=target.media, order=order, pos=pos):
                    b = prefix(target, order, flow[:pos])
                    b.inject(method, "unknown")
                    b.step()
                    for time in (0, 1, 3600, 50400, 226800):
                        self.assertEqual(b.session.choose(time).method, "reconcile")
                        self.assertIsNone(b.session.decision().grade)
                    self.assertEqual(len(b.calls), pos + 1)
