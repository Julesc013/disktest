"""A19/A20/A22/A24. Observe the order of actual work and health acquisition."""
from dataclasses import replace
from itertools import product
import unittest

from .bench import Bench, HDD, GOOD, ORDER, Report
from .test_decisions import profile
from disktest.controls import Command, ControlRequest


def delayed(retries, disk=HDD, mode="verify"):
    b = Bench(disk)
    b.admit(replace(ORDER, long_step=mode), profile("hdd", readback=mode == "write"))
    b.inject("readback", *(["busy"] * retries))
    return b


class Closure(unittest.TestCase):
    def test_direct_and_delayed_comparisons_finish_before_final_health(self):
        for blocks, logical, mode, busy in product((1, 2, 8, 32), (512, 4096),
                                                    ("verify", "write"), (0, 1, 2, 4)):
            with self.subTest(blocks=blocks, logical=logical, mode=mode, busy=busy):
                b = delayed(busy, replace(HDD, blocks=blocks, logical=logical), mode)
                for _ in range(42):
                    if b.step() == "review":
                        break
                self.assertEqual(b.session.decision().grade, "PASS")
                calls = [op for op, _ in b.calls]
                self.assertEqual(calls.count("readback"), busy + 1)
                self.assertEqual(calls[-1], "post")
                self.assertGreater(b.session.proofs["post"], b.session.proofs["readback"])
                self.assertGreater(b.session.proofs["post"], b.session.proofs["verify"])

    def test_new_sensor_after_deferred_work_is_sampled_on_all_exits(self):
        for command in (None, Command.FINISH, Command.END):
            b = delayed(1)
            b.expect("baseline write flush compare pattern flush readback verify post wait readback")
            s = b.session
            if command:
                view = s.control_status()
                self.assertTrue(s.control(ControlRequest(view.revision, view.ticket, command)))
            self.assertIn("final health", s.decision().missing)
            b.health = replace(GOOD, media_errors=1)
            b.expect("post")
            self.assertNotEqual(s.decision().grade, "PASS")
            self.assertEqual(len(b.spans("post")), 2)

    def test_post_bound_to_earlier_ticket_does_not_become_fresh_on_delivery(self):
        b = delayed(1)
        b.expect("baseline write flush compare pattern flush readback verify")
        s = b.session
        old = s.launch(s.choose(0), HDD, 0)
        s.settle(old, Report(HDD, "ok", GOOD), 0)
        b.expect("wait readback")
        fresh = s.launch(s.choose(b.now), HDD, b.now)
        s.settle(fresh, Report(HDD, "ok", GOOD, captured_for=old), b.now)
        self.assertIn("final health", s.decision().missing)
        b.expect("wait post review")
        self.assertEqual(s.decision().grade, "PASS")

    def test_delayed_layout_requires_new_post_at_same_clock(self):
        b = delayed(0)
        b.inject("verify", "busy")
        b.expect("baseline write flush compare pattern flush readback verify post wait verify")
        self.assertNotEqual(b.session.decision().grade, "PASS")
        b.expect("post review")
        self.assertEqual(b.session.decision().grade, "PASS")
