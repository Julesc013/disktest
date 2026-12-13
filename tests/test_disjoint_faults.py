"""C06 / U06. Two distinct errors cannot earn or suppress a third interval."""
import unittest
from unittest.mock import patch

from support import read_faults
from support.workflow import session

MIB = 1024 * 1024
FIRST = read_faults.LOCATION
RIGHT = FIRST + 4 * MIB


class IndependentFaults(unittest.TestCase):
    def exercise(self, schedule, *, mixed=False, scenario="hpe-hdd", second_start=0, short=False):
        class TwoErrors(read_faults.ReadFaultRunner):
            hits = 0
            second = False

            def fault_at_location(self):
                if self.second:
                    return True
                self.hits += 1
                return schedule[self.hits-1:self.hits] == "F"

            def _run(self, argv, **kwargs):
                # Only the selected disjoint sibling discovers a new fault.
                extent = read_faults.read_span(argv)
                if extent and extent[0] == second_start and (second_start or extent[1] == FIRST):
                    with patch.object(read_faults, "LOCATION", second_start), patch.object(self, "second", True), \
                            patch.object(self, "mixed", mixed):
                        return super()._run(argv, **kwargs)
                return super()._run(argv, **kwargs)

        TwoErrors.short = short
        with patch("subprocess.Popen", side_effect=AssertionError("Synthetic only")):
            out, runner, _, flow = session(scenario, runner_class=TwoErrors)
        self.assertFalse(out.internal_errors)
        self.assertNotEqual(out.disposition, "pass")
        self.assertIn("read", out.required_missing)
        self.assertIn("post", out.completed)
        self.assertTrue(flow.evidence.current_post())
        self.assertFalse(out.media_failed)
        self.assertFalse(any("if=/dev/zero" in argv for argv in runner.history))
        self.assertIn((0, FIRST), runner.read_attempts)
        return flow

    def test_failed_left_sibling_keeps_separate_unresolved_cause_and_proves_right(self):
        for scenario in ("hpe-hdd", "sata-ssd", "nvme-4kn"):
            for schedule in ("F", "FFF", "FSF"):
                with self.subTest(scenario=scenario, schedule=schedule):
                    flow = self.exercise(schedule, scenario=scenario)
                    self.assertEqual(flow.evidence.stage_current_ranges("read", "read"),
                                     ((RIGHT, flow.device.size),))
                    self.assertEqual(flow.runner.read_attempts.count((0, FIRST)), 1)
                    secondary, = [region for region in flow.fault_budget.regions if region.start == 0]
                    self.assertEqual(secondary.state, "unresolved")
                    self.assertEqual(len(secondary.sources), 1)
                    self.assertEqual(secondary.writes, 0)
                    self.assertFalse(any(region.state == "recovered" for region in flow.fault_budget.regions))

    def test_late_second_fault_preserves_proved_left_bytes_and_unrelated_tail(self):
        for short in (False, True):
            for schedule in ("F", "FFF", "FSF"):
                with self.subTest(short=short, schedule=schedule):
                    flow = self.exercise(schedule, scenario="nvme-4kn", second_start=RIGHT, short=short)
                    self.assertEqual(flow.evidence.stage_current_ranges("read", "read"),
                                     ((0, FIRST), (2147483648, 2147487744)))
                    other, = [region for region in flow.fault_budget.regions if region.start == RIGHT]
                    self.assertEqual((other.end, other.state, other.rounds), (2147483648, "unresolved", 0))

    def test_mixed_path_failure_stops_the_other_transfer(self):
        for schedule in ("F", "FFF", "FSF"):
            with self.subTest(schedule=schedule):
                flow = self.exercise(schedule, mixed=True)
                self.assertFalse(flow.evidence.stage_current_ranges("read", "read"))
                self.assertFalse(any(lo == RIGHT for lo, _ in flow.runner.read_attempts))
