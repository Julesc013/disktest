"""U04. A productive sibling of a failed extent needs the transfer clock."""
import unittest

from disktest import incidents, models, settings
from support.read_faults import ReadFaultRunner, read_span
from support.workflow import session


class TransferSupervision(unittest.TestCase):
    def dispatches(self, **options):
        observed = []

        class Clocked(ReadFaultRunner):
            def _run(self, argv, timeout=0, **kwargs):
                extent = read_span(argv)
                if extent:
                    observed.append((*extent, timeout))
                return super()._run(argv, timeout=timeout, **kwargs)

        outcome, _, _, engine = session("hpe-hdd", runner_class=Clocked, **options)
        self.assertEqual(outcome.disposition, "pass")
        self.assertTrue(engine.evidence.current_post())
        self.assertGreater(len(observed), 5)
        return observed

    def test_replacement_uses_the_same_size_clock_as_the_initial_transfer(self):
        commands = self.dispatches()
        self.assertTrue(any(n >= 1024**3 for _, n, _ in commands[1:]))
        for offset, length, seconds in commands:
            with self.subTest(offset=offset, length=length):
                self.assertAlmostEqual(seconds, min(604800, 600 + length / 1048576), delta=1)

    def test_explicit_workload_deadline_applies_to_each_recovery_launch(self):
        for timeout in (120, 1200):
            for _, length, actual in self.dispatches(timeout=timeout):
                with self.subTest(timeout=timeout, length=length):
                    self.assertAlmostEqual(actual, timeout, delta=1)

    def test_remaining_selected_time_still_wins_after_queue_and_gate(self):
        for name in ("fault_incident_seconds", "fault_total_seconds"):
            options = models.Config()
            settings.record_origin(options, name, "invocation")
            now = [100.0]
            budget = incidents.Budget(options, clock=lambda: now[0])
            item = budget.incident("epoch", 0, 4096, 8192)
            with budget.investigation(item):
                budget.charge(item)
                now[0] += getattr(options, name) - 3
                self.assertEqual(budget.request(item, 2136), 3)
