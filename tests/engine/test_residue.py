"""A16/A17/A19/A28. A success label cannot complete a withheld request."""
from dataclasses import replace
from tempfile import TemporaryDirectory
from unittest import TestCase

from .bench import GOOD, ORDER, RULES
from .test_guarded_dispatch import scope
from .test_decisions import profile
from disktest.binding import guard
from disktest.evidence import new_journal, replay
from disktest.intake import Intake
from disktest.model import LayoutObservation, LayoutState, Report, SelfTestOutcome, SelfTestReceipt


class Residue(TestCase):
    def exercise(self, method, residue=None, *, hole=None, adverse=False):
        live = scope()
        graph = replace(live.graph, edges=(), blocks=tuple(b for b in live.graph.blocks if b.physical))
        live = replace(live, graph=graph)
        target = live.target
        mode = ("read" if method == "read" else "smart" if method == "extended-self-test" else "verify")
        rules = profile("hdd", allow_firmware_long_step=True) if mode == "smart" else RULES
        with TemporaryDirectory() as root, new_journal(root) as journal, guard(root, lambda: live) as lease:
            ui = Intake(rules, allow_writes=True, long_step=mode, binding=lease,
                        journal=journal, session_id="residue", transfer_blocks=4)
            ui.answer(target)
            ui.answer(GOOD, layout=LayoutObservation(target, LayoutState.BLANK))
            for reply in (ORDER.number, ORDER.brand, "none", "approve"):
                ui.answer(reply)
            s = ui.session
            hit = False
            for _ in range(80):
                a = s.choose(0)
                if a.method in ("review", "wait", "reconcile"):
                    break
                t = s.launch(a, target, 0)
                health = GOOD if a.method in ("baseline", "post") else None
                receipt = SelfTestReceipt(t, SelfTestOutcome.PASSED) if a.method == "extended-self-test" else None
                out = Report(target, "blank" if a.method == "verify" else "ok", health, self_test=receipt,
                             captured_for=t)
                last = a.method not in ("read", "readback") or t.action.span[1] == target.blocks
                if a.method == method and last:
                    hit = True
                    if adverse:
                        out = replace(out, health=replace(GOOD, media_errors=9))
                    out = replace(out, unsubmitted=residue, hole=hole)
                s.settle(t, out, 0)
                if hit and (residue is not None or hole):
                    if receipt:
                        self.assertIs(s.active, t)
                        self.assertNotIn(method, s.diagnostics)
                        self.assertTrue(s.journal.history.outstanding)
                    else:
                        self.assertEqual(s.journal.history.review.result, "unknown")
                        if adverse:
                            self.assertTrue(s.concerns)
                    break
            self.assertTrue(hit)
            grade = None if residue is not None or hole else "PASS"
            self.assertEqual(s.decision().grade, grade)
            copy = replay(root, s.journal_witness, collect=False)
            self.assertTrue(copy.verified)
            if s.active:
                self.assertTrue(copy.history.outstanding)
                self.assertIsNone(copy.history.review)
            else:
                self.assertEqual(copy.history.review.decision.grade, grade)
            if method in ("read", "readback"):
                self.assertEqual(s.surface.coverage.count("read" if method == "read" else "compared"),
                                 32 if grade else 28)

    def test_omitted_suffix_cannot_complete_a_read_comparison_or_final_observation(self):
        for method in ("read", "readback", "compare", "verify", "baseline", "post", "flush"):
            for residue in (None, "unsubmitted", "", False):
                with self.subTest(method=method, residue=residue):
                    self.exercise(method, residue)

    def test_hole_cannot_be_shown_as_complete_and_adverse_fields_survive(self):
        self.exercise("read", hole=(31,32))
        self.exercise("post", "not-complete", adverse=True)

    def test_diagnostic_with_a_residue_does_not_confirm_quiescence(self):
        self.exercise("extended-self-test")
        self.exercise("extended-self-test", "not-fully-issued")
