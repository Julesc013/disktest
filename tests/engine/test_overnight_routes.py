"""Time and the providers are the only inputs. No hand-written refresh event."""
from dataclasses import replace
from unittest import TestCase
from unittest.mock import patch

from disktest import execution
from .bench import Bench, ORDER, SSD


class Overnight(TestCase):
    def resume(self, bench, limit, *, fixed=False, observe_until=None):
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
                                  show=None, repaint=None, prompt=None, interactive=False, fixed_input=fixed,
                                  suspend=lambda s: observe_until is not None and now >= observe_until)
        return calls

    def unresolved(self):
        b = Bench(SSD)
        b.admit(replace(ORDER, scratch=True))
        b.inject("health", "unsupported", "unsupported")
        b.expect("baseline label activity health health read clear write flush compare wear verify post")
        return b

    def test_wait_names_missing_health_and_actual_revisit_without_resetting_it(self):
        from io import StringIO
        from disktest.console import Display, status_rows
        from disktest.controls import Command
        b = self.unresolved()
        s, stream = b.session, StringIO()
        screen = Display(stream)
        screen.tty = True
        with patch("disktest.console.terminal_width",return_value=100):
            screen.repaint(s, 13)
        self.assertIn("health", stream.getvalue())
        self.assertIn("Ctrl+C", stream.getvalue())
        self.assertTrue(execution.control(s,Command.INTERRUPT))
        view = "\n".join(status_rows(s,13))
        self.assertIn("await a capability change for health",view)
        self.assertIn("automatic",view)
        self.assertNotIn("73s from start",view)
        self.assertTrue(execution.control(s,Command.RESUME))
        self.assertEqual([(t,m) for t,m,_ in self.resume(b,60)], [(60,"health"),(60,"post")])
        self.assertEqual(s.decision().grade,"PASS")
        self.assertEqual(len(b.spans("read")),1)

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


class LateReadback(TestCase):
    def test_ready_comparison_cannot_starve_layout_and_health(self):
        for gap in (59, 60, 61, 12*3600):
            with self.subTest(gap=gap):
                b = Bench()
                b.admit(replace(ORDER, long_step="verify"))
                b.expect("baseline write flush compare pattern flush")
                b.inject("readback", *(["unknown"]*40))
                seen = []
                for _ in range(40):
                    seen.append(b.step())
                    b.now += gap
                self.assertIn("verify", seen)
                self.assertIn("post", seen)
                self.assertNotIn("review", seen)
                self.assertIsNone(b.session.decision().grade)
                b.program["readback"].clear()
                b.now += 60
                if b.session.choose(b.now).method == "post":
                    b.expect("post")
                b.expect("readback post review")
                self.assertEqual(b.session.decision().grade, "PASS")
                self.assertEqual(len(b.spans("pattern")), 1)


class ClosingRoutes(TestCase):
    """A19–A24. A stop narrows work to closing, not to one route lookup."""
    resume = Overnight.resume

    def stopped(self, command):
        from disktest.controls import Command
        b = Bench()
        b.admit()
        b.expect("baseline write flush compare")
        self.assertTrue(execution.control(b.session, Command(command)))
        b.inject("post", "unsupported", "unsupported")
        return b

    def test_late_closing_route_does_not_restart_principal_work(self):
        for cmd in ("end", "finish"):
            with self.subTest(command=cmd):
                b = self.stopped(cmd)
                calls = self.resume(b, 60)
                self.assertEqual([(t, m) for t, m, _ in calls],
                                 [(0, "verify"), (0, "post"), (0, "post"), (60, "post")])
                self.assertEqual(b.session.choose(60).method, "review")
                self.assertFalse(b.spans("zero"))
                self.assertNotIn("final health", b.session.decision().missing)
                self.assertIsNone(b.session.decision().grade)

    def test_fixed_input_cannot_invent_a_missing_final_route(self):
        b = self.stopped("end")
        self.resume(b, 0, fixed=True)
        self.assertEqual(b.session.choose(0).method, "review")
        self.assertIn("final health", b.session.decision().missing)
        self.assertFalse(b.spans("zero"))
        self.assertIsNone(b.session.decision().grade)

    def test_deferred_wear_does_not_end_an_unrelated_health_retry(self):
        from disktest.controls import Command
        b = Bench(SSD)
        b.admit(replace(ORDER, scratch=True))
        b.inject("health", "unsupported", "unsupported")
        b.expect("baseline label activity health health read clear write flush compare")
        self.assertTrue(execution.control(b.session, Command.SKIP, "wear"))
        b.expect("verify post")
        self.assertEqual(b.session.choose(0).method, "wait")
        calls = self.resume(b, 60)
        self.assertEqual([(t,m) for t,m,_ in calls], [(60, "health"), (60, "post")])
        self.assertEqual(b.session.review_options(), ("wear",))
        self.assertEqual(b.session.decision().missing, ("wear",))
        self.assertFalse(b.spans("wear"))
        self.assertEqual(len(b.spans("read")), 1)

    def test_deferred_read_with_delayed_sensor_does_not_hold_scratch_or_closeout(self):
        from .test_condition import skip
        for scratch, sensor in ((True, "health"), (True, "wear"), (False, "wear")):
            with self.subTest(scratch=scratch, sensor=sensor):
                b = Bench(SSD)
                b.admit(replace(ORDER, scratch=scratch))
                b.inject(sensor, *(["unknown"]*1000))
                b.expect("baseline label activity health" if scratch else "baseline")
                skip(b.session, "read")
                while b.now < 12*3600:
                    action = b.step()
                    self.assertNotEqual(action, "review")
                    self.assertLess(len(b.events), 2000)
                for method in ("write", "compare", "verify", "post"):
                    self.assertTrue(b.spans(method), method)
                self.assertEqual(len(b.spans("clear")), int(scratch))
                self.assertFalse(b.spans("read"))
                self.assertIsNone(b.session.decision().grade)
                b.program[sensor].clear()
                for _ in range(6):
                    if b.step() == "review":
                        break
                self.assertEqual(b.session.review_options(), ("read",))
                self.assertEqual(b.session.decision().missing, ("surface",))

    def test_deferred_sample_cannot_skip_a_scheduled_health_observation(self):
        from .test_condition import skip
        for deferred, before in (("write", ""), ("compare", "write flush"), ("wear", "write flush compare")):
            with self.subTest(deferred=deferred):
                b = Bench(SSD)
                b.admit(replace(ORDER, scratch=True))
                b.inject("health", "unknown")
                b.expect("baseline label activity health read clear")
                if before:
                    b.expect(before)
                skip(b.session, deferred)
                calls = self.resume(b, 60)
                self.assertIn((1, "health", "primary"), calls)
                self.assertNotIn("setup health", b.session.decision().missing)
                self.assertEqual(b.session.review_options(), (deferred,))
                self.assertEqual(len(b.spans("read")), 1)

    def test_busy_adverse_health_does_not_reset_a_different_route_deadline(self):
        b = Bench(SSD)
        b.admit(replace(ORDER, scratch=True))
        b.inject("health", "unsupported", "unsupported")
        b.expect("baseline label activity health health read clear write flush compare")
        b.health = replace(b.health, spare=0)
        b.expect("wear verify post")
        self.assertEqual(b.session.decision().grade, "FAIL")
        calls = self.resume(b, 125, observe_until=125)
        self.assertIn((60, "health", "primary"), calls)
        self.assertEqual(len(b.spans("health")), 3)
        self.assertNotIn("setup health", b.session.decision().missing)
        self.assertEqual(b.session.decision().grade, "FAIL")
        self.assertEqual(len(b.spans("read")), 1)


class SkippedFailure(TestCase):
    def test_final_rejection_after_a_skip_does_not_require_end(self):
        from .bench import GOOD
        from disktest.controls import Command
        for skip in ("wear","label","health"):
            for life,spare in ((0,93),(90,2),(90,93)):
                with self.subTest(skip=skip, life=life, spare=spare):
                    b = Bench(SSD)
                    b.health = replace(GOOD,life_left=life,spare=spare)
                    b.admit(replace(ORDER,scratch=skip!="wear",discard=True))
                    s = b.session
                    for _ in range(24):
                        if s.skippable()==skip:
                            self.assertTrue(execution.control(s,Command.INTERRUPT))
                            self.assertTrue(execution.control(s,Command.SKIP,skip))
                        if b.step()=="review":
                            break
                    self.assertEqual(s.skipped,{skip})
                    self.assertEqual(s.choose(b.now).method,"review")
                    self.assertEqual(len(b.spans("post")),1)
                    self.assertTrue(s._current_post())
                    self.assertTrue(b.spans("verify"))
                    self.assertFalse(b.spans("discard"))
                    self.assertEqual(s.decision().grade, "FAIL" if life==0 or spare==2 else None)
                    self.assertFalse(s.decision().complete)

    def test_skipped_firmware_is_still_missing_when_health_rejects_the_drive(self):
        from .bench import GOOD
        from disktest.controls import Command
        target = replace(SSD,short_self_test_supported=True,extended_self_test_supported=True)
        for phase in ("short","extended"):
            for life,spare in ((0,93),(90,2),(90,93)):
                with self.subTest(phase=phase,life=life,spare=spare):
                    b = Bench(target)
                    b.health = replace(GOOD,life_left=life,spare=spare)
                    b.admit(replace(ORDER,long_step="read",short_self_test=phase=="short",
                                    extended_self_test=phase=="extended"))
                    s = b.session
                    skip = phase+"-self-test"
                    for _ in range(24):
                        if s.skippable()==skip:
                            self.assertTrue(execution.control(s,Command.INTERRUPT))
                            self.assertTrue(execution.control(s,Command.SKIP,skip))
                        if b.step()=="review":
                            break
                    self.assertEqual(s.skipped,{skip})
                    self.assertIn(skip,s.decision().missing)
                    self.assertEqual(s.choose(b.now).method,"review")
                    self.assertFalse(b.spans(skip))
                    self.assertTrue(b.spans("compare"))
                    self.assertTrue(b.spans("verify"))
                    self.assertEqual(len(b.spans("post")),1)
                    self.assertEqual(s.decision().grade,"FAIL" if life==0 or spare==2 else None)
