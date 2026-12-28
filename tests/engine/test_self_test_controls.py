"""A13/A22/A24. Opening controls or waiting never ends native activity."""
from dataclasses import replace
import unittest

from .bench import Bench, HDD, ORDER, Report
from disktest.controls import Actor, Command, ControlRequest
from disktest.model import SelfTestOutcome, SelfTestReceipt


class SelfTestControls(unittest.TestCase):
    def test_delayed_persistence_and_explicit_end_are_not_dispatch_opportunities(self):
        for principal in (False, True):
            with self.subTest(principal=principal):
                b = Bench(replace(HDD, extended_self_test_supported=True))
                b.admit(replace(ORDER, extended_self_test=True))
                b.expect("baseline write")
                if principal:
                    b.expect("flush compare zero")
                b.inject("flush", "busy")
                b.expect("flush")
                self.assertNotEqual(b.session.choose(b.now).method, "extended-self-test")
                self.assertTrue(self.control(b.session, Command.END))
                for _ in range(12):
                    method = b.step()
                    self.assertNotEqual(method, "extended-self-test")
                    if method == "review":
                        break
                self.assertEqual(method, "review")
                self.assertIn("extended-self-test", b.session.decision().missing)

    def prepare(self):
        b = Bench(replace(HDD, extended_self_test_supported=True))
        b.admit(replace(ORDER, extended_self_test=True))
        b.expect("baseline write flush compare zero flush")
        s = b.session
        a = s.choose(0)
        self.assertEqual(a.method, "extended-self-test")
        return b, s, s.launch(a, b.target, 0)

    def control(self, s, command):
        status = s.control_status()
        return s.control(ControlRequest(status.revision, status.ticket, command))

    def test_interrupt_and_resume_leave_a_native_activity_running(self):
        _, s, ticket = self.prepare()
        self.assertTrue(self.control(s, Command.INTERRUPT))
        self.assertTrue(s.control_status().panel_open)
        self.assertIs(s.control_status().actor, Actor.RUNNING)
        self.assertFalse(s.observe_paused(ticket, s.control_status().actor_revision))
        self.assertTrue(self.control(s, Command.RESUME))
        self.assertIs(s.active, ticket)
        self.assertIs(s.control_status().actor, Actor.RUNNING)
        self.assertEqual(s.choose(0).method, "settle")

    def test_end_and_finish_wait_for_a_current_quiescent_receipt(self):
        for command, actor in ((Command.END, Actor.DRAINING), (Command.FINISH, Actor.RUNNING)):
            with self.subTest(command=command):
                b, s, ticket = self.prepare()
                self.assertTrue(self.control(s, command))
                since = 63 * 3600
                self.assertIs(s.control_status().actor, actor)
                s.settle(ticket, Report(b.target, "unknown"), since)
                self.assertEqual(s.choose(since).method, "settle")
                self.assertIs(s.active, ticket)
                self.assertIsNone(s.decision().grade)
                self.assertFalse(b.spans("post"))

                s.settle(ticket, Report(b.target, "ok", self_test=SelfTestReceipt(
                    ticket, SelfTestOutcome.UNATTRIBUTED)), since)
                b.now = since
                b.expect("verify post review")
                self.assertIsNone(s.decision().grade)
                self.assertIn("extended-self-test", s.decision().missing)
                self.assertEqual(s.attempts["extended-self-test"], 1)

    def test_completed_firmware_test_has_no_noop_retry_after_closeout(self):
        for command in (Command.END, Command.FINISH, Command.SKIP):
            for outcome in (SelfTestOutcome.PASSED, SelfTestOutcome.MEDIA_FAILURE, SelfTestOutcome.UNATTRIBUTED):
                with self.subTest(command=command, outcome=outcome):
                    bench, session, ticket = self.prepare()
                    self.assertTrue(self.control(session, Command.INTERRUPT))
                    method = ticket.action.method if command is Command.SKIP else None
                    self.assertTrue(session.control(ControlRequest(
                        session.control_revision, ticket.sequence, command, method)))
                    session.settle(ticket, Report(bench.target, "ok", self_test=SelfTestReceipt(ticket, outcome)), 1)
                    bench.now = 1
                    bench.expect("verify post review")
                    if outcome is SelfTestOutcome.UNATTRIBUTED:
                        self.assertIn(ticket.action.method, session.decision().missing)
                        self.assertEqual(session.review_options(), (method,))
                    else:
                        self.assertFalse(session.decision().missing)
                        self.assertEqual(session.review_options(), ())
                    self.assertEqual(session.attempts[ticket.action.method], 1)
