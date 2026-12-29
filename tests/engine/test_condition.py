"""W14 A08/A13/A20. A condition assessment never edits the work list."""
import json
from io import BytesIO, StringIO
from unittest import TestCase

from .bench import Bench, RULES
from disktest.simulation.direct_fixture import trial
from .test_direct_order import prepare, step
from disktest.console import panel
from disktest.controls import Command
from disktest.execution import control
from disktest.evidence import replay
from disktest.operator_io import export_prefix, verify_saved_report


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

    def test_skipping_read_retains_other_obligations_without_grade_equivalence(self):
        from .bench import SSD
        b = Bench(SSD)
        b.admit()
        b.expect("baseline")
        skip(b.session, "read")
        b.expect("write flush compare wear verify post review")
        self.assertFalse(b.spans("read"))
        self.assertIsNone(b.session.decision().grade)
        self.assertEqual(b.session.decision().missing, ("surface",))
        self.assertEqual(b.session.review_options(), ("read",))

    def test_skipped_read_keeps_both_samples_and_ssd_health(self):
        from dataclasses import replace
        from .bench import ORDER, SSD
        data = json.loads(alternate())
        data["profiles"]["ssd"]["allow_sample_pass"] = True
        b = Bench(SSD)
        b.admit(order=replace(ORDER, long_step="read", tail_sample=True), policy=json.dumps(data))
        b.expect("baseline")
        s = b.session
        skip(s, "read")
        b.expect("write flush compare write flush compare wear verify post review")
        self.assertEqual(b.spans("read"), [])
        self.assertEqual(b.spans("compare"), [(0, 1), (31, 32)])
        self.assertEqual(s.decision().sample_for, "read")
        from disktest.echo import _summary
        fields = {line.key.strip(): line.text for line in _summary(s, None)}
        logical = s.plan.target.logical
        self.assertEqual(fields["Samples verified"], "2/2   %d bytes" % (2*logical))
        self.assertEqual(fields["Long pass left"], "read %d bytes" % (32*logical))
        self.assertIn("Long pass only   read 0", fields["Confirmed bytes"])
        self.assertEqual(s.review_options(), ("read",))

    def test_no_equivalence_for_pattern_and_required_readback(self):
        from dataclasses import replace
        from .bench import ORDER
        for selected in ("verify", "write"):
            data = json.loads(alternate())
            data["profiles"]["hdd"]["readback"] = selected == "write"
            b = Bench()
            b.layout = False
            b.admit(order=replace(ORDER, long_step=selected), policy=json.dumps(data))
            s = b.session
            b.expect("baseline write flush compare")
            skip(s, s.plan.surface)
            b.expect("verify post review")
            self.assertIsNone(s.decision().grade)

    def test_pause_summarises_settled_progress_and_the_actual_next_job(self):
        b = Bench()
        b.admit()
        b.expect("baseline write flush compare")
        s = b.session
        self.assertTrue(control(s, Command.INTERRUPT))
        before = s.control_revision, len(b.calls), s.sequence, s.decision()
        for _ in range(2):
            text = panel(s, 0)
            self.assertIn("If ended now  No grade", text)
            self.assertIn("Samples verified  1/1", text)
            self.assertIn("On resume  zero", text)
            self.assertIn("Errors  0", text)
            self.assertIn("Warnings  0", text)
            self.assertIn("final health", text)
        self.assertEqual(before, (s.control_revision, len(b.calls), s.sequence, s.decision()))

    def test_wear_warning_does_not_hide_progress(self):
        from dataclasses import replace
        from .bench import GOOD, SSD
        b = Bench(SSD)
        b.health = replace(GOOD, life_left=19)
        b.admit()
        b.expect("baseline read write flush compare wear")
        self.assertTrue(control(b.session, Command.INTERRUPT))
        self.assertIn("81% used", panel(b.session, 0))
