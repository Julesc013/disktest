"""W14 A08/A13/A20. A condition assessment never edits the work list."""
import json
from io import BytesIO, StringIO
from unittest import TestCase

from .bench import Bench, RULES
from .direct_fixture import trial
from .test_direct_order import prepare, step
from ..console import panel
from ..controls import Command
from ..execution import control
from ..evidence import replay
from ..operator_io import export_prefix, verify_saved_report


def alternate():
    data = json.loads(RULES)
    data["profiles"]["hdd"]["allow_sample_pass"] = True
    return json.dumps(data)


def skip(s, name):
    assert control(s, Command.INTERRUPT)
    assert control(s, Command.SKIP, name)


class Condition(TestCase):
    def test_grade_uses_approved_alternative_and_keeps_skipped_work_open(self):
        for allowed in (False, True):
            with self.subTest(allowed=allowed):
                b = Bench()
                b.layout = False
                b.admit(policy=alternate() if allowed else RULES)
                s = b.session
                b.expect("baseline write flush compare")
                skip(s, "zero")
                b.expect("verify")
                self.assertIsNone(s.decision().grade)
                b.expect("post review")
                self.assertEqual(s.decision().grade, "PASS" if allowed else None)
                self.assertFalse(s.decision().complete)
                self.assertEqual(s.decision().missing, ("surface", "persistence"))
                self.assertEqual(s.review_options(), ("zero",))
                self.assertIn("Procedure  incomplete", panel(s, 0))
                self.assertEqual(s.gaps(), ((0, b.target.blocks),))
                self.assertTrue(control(s, Command.REOPEN, "zero"))
                s.approve_reopen(s.preview_reopen())
                b.expect("zero flush verify post review")
                self.assertTrue(s.decision().complete)
                self.assertEqual(s.decision().grade, "PASS")

    def test_policy_does_not_skip_attempts_or_erase_failure(self):
        b = Bench()
        b.layout = False
        b.admit(policy=alternate())
        s = b.session
        b.expect("baseline write flush compare")
        self.assertEqual(s.choose(0).method, "zero")
        skip(s, "zero")
        b.expect("verify post")
        s.failures["confirmed-media"] = 3
        decision = s.decision()
        self.assertEqual(decision.grade, "FAIL")
        self.assertFalse(decision.complete)
        text = panel(s, 0)
        self.assertIn("confirmed-media", text)
        self.assertIn("persistence", text)

    def test_alternative_needs_a_settled_comparison(self):
        b = Bench()
        b.layout = False
        b.admit(policy=alternate())
        b.expect("baseline")
        skip(b.session, "write")
        skip(b.session, "zero")
        b.expect("verify post review")
        self.assertIsNone(b.session.decision().grade)

    def test_direct_order_reports_and_replays_a_sample_only_result(self):
        with trial(allow_sample_pass=True) as (order, image, root, *_):
            ui = prepare(order)
            s = order.start(ui, ui.preview)
            for name in ("baseline","write","flush","compare"):
                self.assertEqual(step(order, s), name)
            skip(s, "zero")
            for name in ("verify", "post"):
                self.assertEqual(step(order, s), name)
            self.assertEqual(s.decision().grade, "PASS")
            self.assertFalse(s.decision().complete)
            self.assertTrue(control(s, Command.EXIT))
            result = replay(root, s.journal_witness)
            self.assertEqual(result.history.review.decision, s.decision())
            self.assertEqual(result.history.principal_bytes, 0)
            stream = StringIO()
            export_prefix(root, s.journal_witness, stream, native=order.recorder)
            text = stream.getvalue()
            self.assertIn("Procedure  incomplete", text)
            self.assertIn("Verified sample", text)
            self.assertIn("zero incomplete", text)
            self.assertNotIn("Final content  zero", text)
            verify_saved_report(root, BytesIO(text.encode()))
