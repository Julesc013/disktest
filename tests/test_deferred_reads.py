"""C01, C04, C16 and C17. A deferred read still owes independent proof."""
import unittest
from unittest.mock import patch

from support.read_faults import LOCATION, ReadFaultRunner
from support.workflow import session

MIB = 1024 * 1024


class DeferredReadTests(unittest.TestCase):
    def run_trace(self, scenario, signal, schedule, **options):
        class Trace(ReadFaultRunner):
            short = signal == "short"
            hits = 0

            def fault_at_location(self):
                self.hits += 1
                return schedule == "*" or schedule[self.hits-1:self.hits] == "F"

        with patch("subprocess.Popen", side_effect=AssertionError("No native command")):
            outcome, runner, _, engine = session(scenario, runner_class=Trace, **options)
        self.assertFalse(outcome.internal_errors)
        self.assertIn("post", outcome.completed)
        self.assertTrue(engine.evidence.current_post())
        self.assertFalse(outcome.media_failed)
        self.assertFalse(any("if=/dev/zero" in argv for argv in runner.history))
        self.assertTrue(all(item.writes == 0 for item in engine.fault_budget.regions))
        return outcome, runner, engine

    def test_three_failures_defer_then_prove_every_byte_and_challenge(self):
        for scenario in ("hpe-hdd", "sata-ssd", "nvme-ssd"):
            for signal in ("EIO", "short"):
                with self.subTest(scenario=scenario, signal=signal):
                    outcome, runner, engine = self.run_trace(scenario, signal, "FFF")
                    self.assertEqual(outcome.disposition, "pass")
                    self.assertEqual(runner.failures, 3)
                    self.assertEqual(engine.evidence.stage_current_ranges("read", "read"),
                                     ((0, engine.device.size),))
                    attempts = runner.read_attempts
                    exact = (LOCATION, 4 * MIB)
                    self.assertEqual(attempts[1:3], [exact, exact])
                    self.assertEqual(attempts[3], (0, LOCATION))
                    self.assertEqual(attempts[4:6], [(LOCATION, 2 * MIB), (LOCATION + 2 * MIB, 2 * MIB)])
                    self.assertEqual(attempts[6:9], [exact] * 3)
                    self.assertGreaterEqual(attempts[9][0], LOCATION + 4 * MIB)
                    self.assertEqual(attempts[10], exact)
                    proof, = [e["evidence"] for finding in outcome.findings for e in finding["events"]
                              if e.get("evidence", {}).get("remedy") == "incident-read-recovery"]
                    self.assertEqual(len(set(proof["subdivision_ids"])), 2)
                    self.assertFalse(set(proof["subdivision_ids"]).intersection(
                        proof["stable_ids"] + proof["accepted_ids"]))
                    self.assertEqual(len(proof["prior_failure_ids"]), 2)
                    self.assertIn("read", outcome.completed)

    def test_persistent_and_late_faults_leave_hole_and_independent_siblings(self):
        for schedule in ("*", "FFFSF", "FFFSSSSF"):
            with self.subTest(schedule=schedule):
                out, runner, engine = self.run_trace("hpe-hdd", "EIO", schedule)
                self.assertNotEqual(out.disposition, "pass")
                self.assertGreater(runner.failures, 3)
                self.assertIn("read", out.required_missing)
                self.assertEqual(engine.evidence.stage_current_ranges("read", "read"),
                                 ((0, LOCATION), (LOCATION + 4 * MIB, engine.device.size)))
                self.assertLessEqual(len(runner.read_attempts), 65)

    def test_explicit_limits_and_preservation_cannot_be_lost_on_return(self):
        for options in (dict(recovery="stop"), dict(recovery="ask"), dict(fault_rounds=4),
                        dict(fault_rounds=9), dict(fault_total_seconds=0), dict(preserve_data=True)):
            with self.subTest(options=options):
                out, runner, engine = self.run_trace("hpe-hdd", "EIO", "FFF", **options)
                self.assertNotEqual(out.disposition, "pass")
                if "preserve_data" in options:
                    self.assertFalse(out.mutation_attempted)
                else:
                    self.assertIn("read", out.required_missing)
                    self.assertLessEqual(len(runner.read_attempts), 1 + options.get("fault_rounds", 0))
