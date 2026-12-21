"""Time and the providers are the only inputs. No hand-written refresh event."""
from dataclasses import replace
from unittest import TestCase
from unittest.mock import patch

from disktest import execution
from .bench import Bench, ORDER, SSD


class Overnight(TestCase):
    def resume(self, bench, limit, *, fixed=False):
        now = 0
        calls = []
        def sleep(seconds):
            nonlocal now
            self.assertGreater(seconds, 0)
            now += seconds
            self.assertLessEqual(now, limit, "unattended job still waiting")
        def submit(ticket, at):
            calls.append((at, ticket.action.method, ticket.action.route))
            self.assertLess(len(calls), 30, "busy loop")
            bench.session.settle(ticket, bench.perform(ticket.action), at)
        with patch.object(execution, "monotonic", side_effect=lambda: now), \
                patch.object(execution, "sleep", side_effect=sleep):
            execution.run_session(lambda: bench.session, submit=submit, transfer=None,
                                  show=None, repaint=None, prompt=None, interactive=False, fixed_input=fixed)
        return calls

    def unresolved(self):
        b = Bench(SSD)
        b.admit(replace(ORDER, scratch=True))
        b.inject("health", "unsupported", "unsupported")
        b.expect("baseline label activity health health read clear write flush compare wear verify post")
        return b

    def test_late_telemetry_resumes_without_repeating_settled_work(self):
        b = self.unresolved()
        b.inject("health", "unsupported", "unsupported")
        calls = self.resume(b, 120)
        self.assertEqual([(t,m) for t,m,_ in calls],
                         [(60, "health"), (60, "health"), (120, "health"), (120, "post")])
        self.assertNotEqual(calls[0][2], calls[1][2])
        self.assertEqual(b.session.decision().grade, "PASS")
        self.assertEqual(len(b.spans("read")), 1)

    def test_exhausted_fixture_is_finite_and_never_fabricates_setup_health(self):
        b = self.unresolved()
        self.assertFalse(self.resume(b, 0, fixed=True))
        self.assertIn("setup health", b.session.decision().missing)
        self.assertIsNone(b.session.decision().grade)

    def test_uncertain_label_never_expires_by_clock(self):
        b = Bench(SSD)
        b.admit(replace(ORDER, scratch=True))
        b.inject("label", "unknown")
        b.expect("baseline label")
        with self.assertRaises(RuntimeError):
            self.resume(b, 0)
        self.assertEqual(b.session.choose(64*3600).method, "reconcile")
        self.assertFalse(b.spans("read"))
