"""A12, A15, A19 and A21-A23. Virtual schedule, no claim about a Linux host."""
import unittest
from dataclasses import replace

from .bench import Bench, GOOD, HDD, ORDER, SSD, Report


class Progress(unittest.TestCase):
    def test_unavailable_health_page_switches_route_then_passes(self):
        b = Bench(SSD)
        b.admit(replace(ORDER, scratch=True))
        b.inject("health", "unsupported")
        b.expect("baseline label activity health")
        alternate = b.session.choose(b.now)
        self.assertEqual(alternate.route, "alternate")
        b.expect("health read clear write flush compare wear verify post review")
        self.assertEqual(b.session.decision().grade, "PASS")

    def test_no_post_label_route_still_runs_read_and_collects_final_health(self):
        b = Bench(SSD)
        b.admit(replace(ORDER, scratch=True, discard=True))
        b.inject("health", "unsupported", "unsupported")
        b.expect("baseline label activity health health read clear write flush compare wear verify post wait")
        self.assertIn("setup health", b.session.decision().missing)
        self.assertIsNone(b.session.decision().grade)
        self.assertFalse(b.discarded)
        self.assertEqual(b.session.attempts["health"], 2)
        b.session.refresh_routes()
        b.expect("health discard verify post review")
        self.assertEqual(b.session.decision().grade, "PASS")

    def test_valid_adverse_field_survives_unsupported_health_page(self):
        b = Bench(SSD)
        b.admit(replace(ORDER, scratch=True))
        b.inject("health", Report(SSD, "unsupported", replace(GOOD, media_errors=5)))
        b.expect("baseline label activity health health read")
        self.assertIn("media-growth", b.session.decision().missing)

    def test_hdd_failed_comparison_still_gets_whole_zero_and_post(self):
        b = Bench()
        b.admit()
        b.inject("compare", "mismatch")
        b.expect("baseline write flush compare")
        self.assertIsNone(b.session.decision().grade)
        b.expect("zero flush verify post wait")
        self.assertIn("comparison", b.session.decision().missing)
        self.assertIn("functional sample", b.session.decision().missing)
        self.assertEqual(b.spans("zero"), [(0, 32)])

    def test_steady_fault_does_not_repeat_a_write_in_a_tight_loop(self):
        b = Bench()
        b.admit()
        error = Report(HDD, "fault", hole=(0, 32), unsubmitted="prefix-only")
        b.inject("zero", error, error)
        b.expect("baseline write flush compare zero read wait zero wait")
        self.assertIsNone(b.session.decision().grade)
        self.assertEqual(b.now, 3)

    def test_ambiguous_partial_success_never_grants_whole_coverage(self):
        for method, target, prefix in (("zero", HDD, "baseline write flush compare"),
                                       ("read", SSD, "baseline")):
            with self.subTest(method=method):
                b = Bench(target)
                b.admit()
                b.inject(method, Report(target, "ok", hole=(5, 6)))
                b.expect(prefix + " " + method)
                self.assertEqual(b.session.gaps(), ((0, 32),))
                self.assertIsNone(b.session.decision().grade)

    def test_no_spurious_media_failure_from_a_malformed_observation(self):
        b = Bench(SSD)
        b.admit()
        b.inject("baseline", "mismatch")
        b.expect("baseline wait")
        self.assertIsNone(b.session.decision().grade)

    def test_a_binding_with_integer_flags_cannot_equal_an_approved_target(self):
        b = Bench()
        b.admit()
        b.expect("baseline")
        s = b.session
        with self.assertRaises(PermissionError):
            s.launch(s.choose(0), replace(HDD, exclusive=1), 0)
        self.assertFalse(b.spans("write"))


def shift(reverse=False, disturbances=(0, 1, 2, 3), *, width=8):
    """Interleave distinct sessions. A busy worker owns only its original session."""
    jobs = []
    for slot in range(width):
        job = Bench(replace(SSD, identity="virtual-%d" % slot))
        job.admit(replace(ORDER, scratch=slot == 1))
        jobs.append(job)
    held = {}
    order = list(range(width))
    if reverse:
        order.reverse()
    finish = {}
    for now in (0, 50_400):
        for slot, ticket in list(held.items()):
            job = jobs[slot]
            job.session.settle(ticket, job.perform(ticket.action), now)
            del held[slot]
        for _ in range(20):
            for slot in order:
                job = jobs[slot]
                if slot in finish:
                    continue
                job.now = now
                s = job.session
                action = s.choose(now)
                if slot in disturbances and slot == 2:
                    # Observation noise without a target change never wakes a worker.
                    for _ in range(20):
                        if s.choose(now) != action:
                            raise AssertionError("read-only observation changed the queue")
                if slot in held:
                    if action.method != "settle":
                        raise AssertionError("second actor on the delayed drive")
                    continue
                if now == 0 and slot in disturbances:
                    if slot == 3 and action.method == "write":
                        continue  # no intent writer available, no dispatch
                    if (slot, action.method) in ((0, "read"), (1, "activity")):
                        held[slot] = s.launch(action, job.target, now)
                        continue
                if action.method == "review":
                    if s.decision().grade != "PASS":
                        raise AssertionError("unexpected outcome")
                    finish[slot] = now
                else:
                    job.step()
        if now == 0:
            for slot, job in enumerate(jobs):
                if slot in disturbances and slot in (0, 1, 3):
                    if job.session.decision().grade or job.spans("write"):
                        raise AssertionError("grade or mutation while stalled")
                elif slot not in finish:
                    raise AssertionError("unrelated slot %d failed to finish" % slot)
    return finish, [job.calls for job in jobs]


class EightSessions(unittest.TestCase):
    def test_disturbances_separately_and_together_under_both_orders(self):
        reference = shift(disturbances=())[1]
        for held in ((), (0,), (1,), (2,), (3,), (0, 1, 2, 3)):
            for reverse in (False, True):
                with self.subTest(held=held, reverse=reverse):
                    finish, trace = shift(reverse, held)
                    self.assertEqual(finish, {i: 50_400 if i in held and i != 2 else 0
                                              for i in range(8)})
                    self.assertEqual(reference, trace)
