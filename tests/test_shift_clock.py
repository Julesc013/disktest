"""U02/U03/U12. Exercise the coordinator across virtual clock jumps only."""
import time
import unittest
from unittest.mock import patch

from disktest import execution_flow, incidents, ownership_locks, plan_model, settings
from support.read_faults import ReadFaultRunner
from support.workflow import environment


class ShiftClock(unittest.TestCase):
    def delayed(self, seconds, *, wall_jump=0, selected=None, regions=64, failures=3):
        elapsed = [0]
        polls = []
        waits = []
        monotonic, civil = time.monotonic, time.time

        class Returning(ReadFaultRunner):
            def fault_at_location(self):
                return self.failures < failures

        class Queue:
            fd = None

            def __init__(self, *_):
                pass

            def __enter__(self):
                return self

            def __exit__(self, *_):
                pass

            def ahead(self):
                polls.append(elapsed[0])
                return int(len(polls) == 1)

        def suspend(duration, message):
            self.assertIn("controller", message)
            self.assertTrue(0 < duration <= 0.25)
            self.assertFalse(waits, "Repeated wait without an outstanding queue entry")
            waits.append(duration)
            elapsed[0] += seconds

        def now():
            return monotonic() + elapsed[0]

        device, config, runner, probe, ui = environment("hpe-hdd", Returning)
        if selected is not None:
            config.fault_incident_seconds = selected
            settings.record_origin(config, "fault_incident_seconds", "invocation")
            plan_model.approve_plan(device, config)
        flow = execution_flow.Execution(device, config, runner, probe, ui)
        # Keep exact allowance endpoints independent of host scheduling.
        flow.fault_budget = incidents.Budget(config, clock=lambda: elapsed[0])
        for index in range(regions):
            flow.fault_budget.incident(flow.evidence.target.epoch, index * 8192, 4096, device.size)
        with patch.object(ownership_locks, "probe_turn", Queue), patch.object(flow, "idle_wait", suspend), \
                patch.object(time, "monotonic", now), patch.object(time, "time",
                    lambda: civil() + (wall_jump if elapsed[0] else 0)), \
                patch("subprocess.Popen", side_effect=AssertionError("No native worker")):
            outcome = flow.execute()
        self.assertFalse(outcome.internal_errors)
        self.assertEqual(len(flow.fault_budget.regions), regions + 1)
        self.assertIn("post", outcome.completed)
        self.assertTrue(flow.evidence.current_post())
        self.assertTrue(waits)
        self.assertEqual(polls[:2], [0, seconds])
        self.assertFalse(any(i.writes for i in flow.fault_budget.regions))
        self.assertFalse(any("if=/dev/zero" in argv for argv in runner.history))
        self.assertTrue(all(not i.rounds for i in flow.fault_budget.regions[:-1]))
        self.assertEqual(flow.fault_budget.regions[-1].rounds, len(runner.read_attempts) - 1)
        return outcome, flow

    def test_late_admission_across_shifts_keeps_the_original_obligations(self):
        reference = None
        for delay in (899, 900, 901, 1799, 1800, 1801, 1860, 10800, 43200, 226800):
            with self.subTest(delay=delay):
                out, flow = self.delayed(delay, wall_jump=(-86400 if delay % 2 else 86400))
                self.assertEqual(out.disposition, "pass")
                self.assertEqual(flow.evidence.stage_current_ranges("read", "read"), ((0, flow.device.size),))
                signature = (out.completed, flow.runner.read_attempts, flow.runner.failures)
                if reference is None:
                    reference = signature
                self.assertEqual(signature, reference)

    def test_explicit_ceiling_survives_queue_handover_and_wall_clock_reversal(self):
        for limit in (900, 1800):
            with self.subTest(limit=limit, delay=limit - 1):
                out, flow = self.delayed(limit - 1, wall_jump=604800, selected=limit)
                self.assertEqual(out.disposition, "pass")
                self.assertEqual(flow.runner.failures, 3)
            for delay in (limit, limit + 1, 226800):
                with self.subTest(limit=limit, delay=delay):
                    out, flow = self.delayed(delay, wall_jump=-604800, selected=limit)
                    self.assertNotEqual(out.disposition, "pass")
                    self.assertEqual(len(flow.runner.read_attempts), 1)
                    self.assertIn("read", out.required_missing)

    def test_weekend_cannot_cure_a_permanent_fault_or_suppress_an_unrelated_region(self):
        for regions in (31, 32, 63, 64):
            with self.subTest(regions=regions):
                out, flow = self.delayed(226800, wall_jump=604800, regions=regions, failures=100000)
                self.assertNotEqual(out.disposition, "pass")
                self.assertIn("read", out.required_missing)
                self.assertFalse(out.media_failed)
                self.assertEqual(len(flow.evidence.stage_current_ranges("read", "read")), 2)
