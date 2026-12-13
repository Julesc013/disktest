"""The target observation clock must keep the selected cadence across worker changes."""

import unittest
from unittest.mock import patch

from disktest_core import execution_flow
from test_qualification_083 import environment


class TargetClockTests(unittest.TestCase):
    def test_no_double_throttle_at_non_divisors_of_thirty(self):
        for interval in (1, 15, 30, 31, 45, 59, 60):
            with self.subTest(interval=interval):
                flow = execution_flow.Execution(*environment("sata-ssd", watch_seconds=interval))
                runner = flow.runner
                checks = []
                now = [100]
                with patch.object(runner, "simulated", False), \
                        patch.object(flow, "_observe_live_target", side_effect=lambda: checks.append(now[0])), \
                        patch.object(execution_flow.time, "monotonic", side_effect=lambda: now[0]):
                    flow.watch_target(force=True)
                    previous = now[0]
                    for second in range(101, 221):
                        now[0] = second
                        # The child may have just changed. That does not reset
                        # the target's observation clock.
                        if second % 7 == 0:
                            previous = second
                        if runner.target_check_due(second, previous):
                            runner.tick_check()
                            previous = second
                self.assertEqual(checks, list(range(100, 221, interval)))
