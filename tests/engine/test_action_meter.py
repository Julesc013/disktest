"""W14-06 · A24–A27. Match permanent rows, pending reports and the independent leg."""
from unittest import TestCase

from disktest.echo import field
from disktest.progress import progress
from .test_streaming import checkpoint_work, report


class ActionMeter(TestCase):
    def test_checkpoint_and_action_have_different_denominators(self):
        column = field("Order", "value").plain().index("value") - 2
        with checkpoint_work("verify", blocks=32, window=8) as (s, worker, _):
            now = 90
            while s.choose(now).method != "readback":
                action = s.choose(now)
                t = s.launch(action, s.plan.target, now)
                now += 2
                s.settle(t, report(s, worker, t), now)
                if action.method == "pattern" and t.action.span[1] == 32:
                    end = progress(s, now, 95, phase="pattern")
                    self.assertIn("100%", end)
                    self.assertIn("00:00:08", end)
                    self.assertFalse(s.decision().complete)
            before = progress(s, now, 95)
            self.assertIn("Compare", before)
            self.assertIn("  0%", before)
            self.assertIn("ETA --:--:--", before)
            t = s.launch(s.choose(now), s.plan.target, now)
            s.progress(t, 8 * s.plan.target.logical)
            self.assertNotIn("#", progress(s, now+1, 95))
            s.settle(t, report(s, worker, t), now+2)
            for width in (55, 75, 95, 115, 155):
                for utf in (True, False):
                    view = progress(s, now+2, width, unicode=utf)
                    self.assertIn("25%", view)
                    self.assertIn("ETA 00:00:06", view)
                    self.assertEqual(view.index("│" if utf else "["), column)
                    self.assertLessEqual(len(view), width)
            self.assertNotIn("%", progress(s, now+2, 95, phase="post"))

    def test_phase_change_never_turns_a_partial_write_into_a_full_comparison(self):
        with checkpoint_work("verify", blocks=32, window=8) as (s, worker, _):
            while s.choose(0).method != "pattern":
                t = s.launch(s.choose(0), s.plan.target, 0)
                s.settle(t, report(s, worker, t), 0)
            t = s.launch(s.choose(0), s.plan.target, 0)
            s.settle(t, report(s, worker, t), 3)
            self.assertIn("25%", progress(s, 3, 95))
            self.assertIn("  0%", progress(s, 3, 95, phase="readback"))
            self.assertNotIn("100%", progress(s, 3, 95))

    def test_worker_reports_keep_the_action_bar_and_measured_rate_in_place(self):
        from disktest.progress import Meter
        for cols in (60,80,100,120,160):
            keys = set()
            for count in (None, 0, 27_000_000, 1 << 30):
                line = Meter(10**13,2*10**13,50000,2,2,"Compare",reported=count).row(cols-5,False)
                self.assertIn("ETA 13:53:20",line)
                self.assertIn("/s",line)
                self.assertIn("50%",line)
                self.assertLessEqual(len(line),cols-5)
                keys.add((line.index("["),line.index("]"),line.index("ETA"),line.index("/s")))
            self.assertEqual(len(keys),1,keys)
