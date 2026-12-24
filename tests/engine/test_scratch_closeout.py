"""A04/A11/A14/A16/A24/A28. Verify the held scratch image through the closing decision."""
from io import BytesIO, StringIO
from unittest import TestCase
from unittest.mock import patch

from disktest import ext4
from disktest.controls import Command, ControlRequest
from disktest.evidence import replay
from disktest.report import export_prefix, verify_saved_report
from .test_ext4_order import ORDER, tool, trial
from .test_scratch_file import ready, step


def change(which, unit, layout, image):
    if which == "first":
        image.write(0, layout.windows[-1][1][:unit])
    if which == "last":
        image.write(image.capacity-unit, layout.windows[0][1][-unit:])
    if which == "lost-sample":
        image.write(0, bytes(unit))
    if which == "array":
        image.write(2*unit+7, b"!")


class ScratchCloseout(TestCase):
    def test_the_close_decision_rechecks_both_windows_and_the_exact_endpoint_sample(self):
        for unit in (512, 4096):
            for filesystem in (False, True):
                for which in ("intact", "first", "last", "array", "lost-sample"):
                    for moment in ("review", "exit"):
                        with self.subTest(unit=unit, filesystem=filesystem, which=which, moment=moment), \
                                (trial(unit) if filesystem else ready(unit)) as row, patch.object(ext4, "_invoke", tool):
                            s, layout, worker, image, changes, live, root = row
                            for name in ORDER:
                                step(s, layout, worker, name)
                            self.assertTrue(s.decision().complete)
                            change(which, unit, layout, image)
                            with patch.object(image, "write", side_effect=AssertionError("unapproved repair")):
                                if moment == "review":
                                    self.assertEqual(s.review_binding(0), which == "intact")
                                if not s.lost:
                                    ok = s.control(ControlRequest(s.control_revision, None, Command.EXIT))
                                    self.assertEqual(ok, which == "intact")
                            self.assertEqual(s.closed, which == "intact")
                            self.assertEqual(s.lost, which != "intact")
                            state = replay(root, s.journal_witness)
                            self.assertTrue(state.verified)
                            self.assertEqual(state.history.review.method, "exit" if s.closed else "custody")
                            self.assertEqual(state.history.review.decision.grade, "PASS" if s.closed else None)
                            text = StringIO()
                            export_prefix(root, s.journal_witness, text)
                            self.assertEqual(verify_saved_report(root, BytesIO(text.getvalue().encode()),
                                                                 incomplete=s.lost), "offline")
                            if s.lost:
                                self.assertNotIn("Result  PASS", text.getvalue())

    def test_a_stale_verify_reply_or_late_change_cannot_reach_the_post_review(self):
        for moment in ("verify", "post"):
            for which in ("intact", "first", "last", "lost-sample"):
                with self.subTest(moment=moment, which=which), ready() as row:
                    s, layout, worker, image, changes, live, root = row
                    for name in ORDER[:ORDER.index(moment)]:
                        step(s, layout, worker, name)
                    if moment == "verify":
                        t = s.launch(s.choose(0), s.plan.target, 0)
                        report = worker.execute(t)
                        self.assertEqual(report.result, "blank")
                        change(which, 512, layout, image)
                        s.settle(t, report, 0)
                    else:
                        change(which, 512, layout, image)
                        step(s, layout, worker, "post")
                    self.assertEqual(s.lost, which != "intact")
                    if s.lost:
                        self.assertNotIn(moment, s.proofs)
                        self.assertIsNone(replay(root, s.journal_witness).history.review.decision.grade)
