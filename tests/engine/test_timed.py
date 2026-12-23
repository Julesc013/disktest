"""Drive the independently authored A01-A04 scripts using inputs alone."""
import runpy
import unittest
from dataclasses import replace

from .bench import Bench, GOOD, COUNTER, HDD, SSD, RULES, Report
from .test_ranges import CASES

PAPER = runpy.run_path(str(CASES / "check_journeys.py"))
BLOCKS, LEFT, RIGHT = (PAPER[name] for name in ("BLOCKS", "LEFT", "RIGHT"))
REPLACEMENT = replace(HDD, instance=2, identity="fixture-B")
RETURN = replace(HDD, instance=3)


class Replay:
    """Keep stimuli, actual launches and expected outcomes in separate places."""

    def __init__(self, family):
        from disktest.intake import Intake
        scratch = family == "A02"
        target = SSD if scratch else replace(HDD, blocks=BLOCKS) if family == "A03" else HDD
        self.b = Bench(target)
        self.intake = Intake(RULES, simulation=True, session_id="timed", allow_writes=True,
                             scratch=scratch, discard=scratch)
        self.s = None
        self.ticket = None

    def complete(self, reply=None):
        b, ticket = self.b, self.ticket
        if reply is not None:
            b.inject(ticket.action.method, reply)
        result = b.perform(ticket.action)
        self.s.settle(ticket, result, b.now)
        self.ticket = None

    def send(self, tick, stimulus):
        b = self.b
        b.now = tick
        if stimulus == "launch":
            return self.intake.prompt
        if self.s is None:
            value = {"select-original": b.target, "healthy": GOOD}.get(stimulus, stimulus)
            self.intake.answer(value)
            self.s = self.intake.session
            if self.s is None:
                return self.intake.prompt
            b.session = self.s
            b.order = self.s.plan.order
            b.allow = b.order.allow_writes
            b.expect("baseline")
        elif stimulus == "sample-compared":
            self.complete()
            b.expect("flush compare")
        elif stimulus == "settled-nonmedium-plus-one":
            b.health = COUNTER
            self.complete()
        elif stimulus == "idle-bound-safe":
            self.complete()
            b.expect("health path")
        elif stimulus == "firmware-active":
            self.complete("active")
        elif stimulus == "cause-unresolved":
            self.complete(Report(SSD, "ok", replace(COUNTER, non_medium=12)))
        elif stimulus == "confirmed-repeated-medium":
            from .test_native_attribution import fault
            self.s.observe_failure(self.ticket, fault(self.s, 1, 31), fault(self.s, 2, 31), tick)
            self.complete(Report(SSD, "medium", hole=(31, 32)))
        elif stimulus == "approved-local-window":
            self.complete()
        elif stimulus == "settled-prefix":
            self.complete(Report(b.target, "fault", hole=(LEFT, RIGHT), unsubmitted="prefix-only"))
        elif stimulus == "flush-unknown":
            self.complete("unknown")
        elif stimulus == "progress-only":
            self.s.progress(self.ticket, BLOCKS * 512)
            if self.s.gaps() != ((0, BLOCKS),):
                raise AssertionError("unsettled progress credited")
        elif stimulus == "lost-mid-write":
            self.complete("lost")
        elif stimulus in ("replacement-at-node", "original-returned", "resume-monitoring"):
            b.target = RETURN if stimulus == "original-returned" else REPLACEMENT
            b.expect("identify")
        elif stimulus == "interrupt":
            if self.s.possible == (0, 32) and self.s.decision().grade is None:
                return "show-uncertain-range"
            raise AssertionError("lost effect history or unexpected verdict")
        elif stimulus == "prior-actor-settled":
            self.s.observe_return(b.target, actor_settled=True)
        elif stimulus in ("write-complete", "durable", "blank", "clean", "read-complete",
                          "layout-settled", "synthetic-path-cleared-wear-ok", "discard-settled",
                          "suffix-settled", "gap-settled"):
            self.complete()
        else:
            raise ValueError("unknown test stimulus " + stimulus)
        return self.next_dispatch()

    def next_dispatch(self):
        s, b = self.s, self.b
        action = s.choose(b.now)
        method = action.method
        if method == "review":
            return s.decision().grade.lower()
        if method in ("wait", "settle"):
            return "wait"
        if method == "reconcile":
            return "observe-only"
        if method == "approve":
            return "request-new-approval"
        # This fake worker has a small first checkpoint on the 14 TB case.
        limit = RIGHT if action.span == (0, BLOCKS) and method == "zero" else None
        self.ticket = s.launch(action, b.target, b.now, limit=limit)
        actual = self.ticket.action
        if method == "zero":
            return {(0, 32): "zero", (0, RIGHT): "zero", (RIGHT, BLOCKS): "suffix",
                    (LEFT, RIGHT): "gap-only"}[actual.span]
        if method == "read":
            return {(0, 32): "read-all", (31, 32): "retry-read"}[actual.span]
        if method == "localise" and s.decision().grade == "FAIL":
            return "fail-and-localise"
        return {"write": "sample", "verify": "inspect-layout", "post": "final-health",
                "activity": "investigate", "path": "investigate", "probe": "investigate",
                "label": "temporary-label", "clear": "reconcile-label",
                "wear": "review-wear-and-path"}.get(method, method)


class TimedJourneys(unittest.TestCase):
    def test_independent_examples(self):
        for example in PAPER["CASES"]:
            with self.subTest(case=example.name):
                replay = Replay(example.name.split("/")[0])
                observed = []
                for tick, stimulus, _ in example.rows:
                    response = replay.send(tick, stimulus)
                    observed.append((tick, stimulus, response))
                    # Localise the first disagreement even if the next stimulus
                    # would otherwise reach a different actor.
                    prefix = replace(example, rows=example.rows[:len(observed)])
                    PAPER["compare"](prefix, observed)
                PAPER["compare"](example, observed)
                if example.name == "A03":
                    self.assertEqual(replay.b.spans("zero"),
                                     [(0, RIGHT), (RIGHT, BLOCKS), (LEFT, RIGHT)])
                if example.name.startswith("A04"):
                    self.assertEqual(replay.b.spans("zero"), [(0, 32)])
                    self.assertFalse(replay.b.discarded)

    def test_untrusted_order_cannot_approve_a_preview(self):
        from disktest.intake import Intake
        from disktest.model import reference
        for text in ("QO001", "QO1234567", "QO１２３４５６", "approve", "QO000001"):
            with self.subTest(reference=text):
                if text != "QO000001":
                    with self.assertRaises(ValueError):
                        reference(text, "qo")
                intake = Intake(RULES, simulation=True, allow_writes=True)
                for item in (HDD, GOOD):
                    intake.answer(item)
                for invalid in ("\x1b[2J", "case\napprove", "  "):
                    with self.assertRaises(ValueError):
                        intake.answer(invalid)
                intake.answer(text)
                intake.answer("HPE")
                self.assertEqual(intake.preview.order.number, text)
                self.assertIsNone(intake.session)
                intake.answer("normal")
                self.assertIsNone(intake.session)
                with self.assertRaises(ValueError):
                    intake.answer("QO000001")
                self.assertIsNone(intake.session)
