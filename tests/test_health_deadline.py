"""A stopped health reader is not an operator request or a self-test command."""
import json
import unittest

from disktest import simulation
from support.workflow import complete


class HealthDeadline(unittest.TestCase):
    def run_case(self, mode="once", **options):
        class LateQuery(simulation.SimRunner):
            def __init__(self, *args):
                super().__init__(*args)
                self.samples = []

            def command_finished(self, result, provenance):
                if self.ui.presentation_purpose == "Final health read" and result.argv[0] == "smartctl":
                    self.samples.append(result)
                    if len(self.samples) == 1 or mode == "persistent":
                        result.returncode = -15
                        result.interrupted = True
                        result.timed_out = mode != "operator"
                        result.stop_kind = "operator-interruption" if mode == "operator" else "timeout"
                        result.stdout = "partial" if mode == "partial" else ""
                        result.stderr = "Input/output error" if mode == "mixed" else ""
                        if mode == "unsettled":
                            result.cleanup_causes = [{"reason": "worker lost"}]
                    elif mode == "replacement":
                        obj = json.loads(result.stdout)
                        obj["serial_number"] = "DIFFERENT"
                        result.stdout = json.dumps(obj)
                return super().command_finished(result, provenance)
        return complete("sata-hdd", LateQuery, **options)

    def test_primary_timeout_requires_new_bound_health_without_repeating_firmware_or_host_work(self):
        out, flow, runner, _ = self.run_case()
        self.assertEqual(len(runner.samples), 2)
        first, fresh = runner.samples
        self.assertEqual(first.argv, fresh.argv)
        self.assertTrue(first.timed_out)
        self.assertNotIn("-t", first.argv)
        self.assertEqual(sum(a[0] == "smartctl" and "-t" in a for a in runner.history), 1)
        self.assertEqual(sum(a[0] == "mkfs.ext4" for a in runner.history), 1)
        self.assertEqual(out.disposition, "pass", (out.failures, out.internal_errors))
        self.assertEqual(out.assessment.pass_category, "recovered")
        self.assertTrue(flow.evidence.current_post())
        self.assertEqual(out.final_observation["health_source_id"], fresh.provenance.command_id)
        self.assertTrue(any(r["state"] == "attempted" and r["original_command"] == first.provenance.command_id
                            for r in out.recovery_events))

    def test_restriction_or_nonempty_timeout_cannot_become_an_operator_exit_or_observation(self):
        for mode, settings, expected in (("once", {"recovery": "stop"}, 1), ("once", {"retries": 0}, 1),
                ("unsettled", {}, 1), ("mixed", {}, 1), ("partial", {}, 1), ("persistent", {"retries": 1}, 2),
                ("replacement", {}, 2), ("operator", {}, 1)):
            with self.subTest(mode=mode, settings=settings):
                out, _, runner, _ = self.run_case(mode, **settings)
                self.assertEqual(len(runner.samples), expected)
                self.assertFalse(out.internal_errors)
                self.assertEqual(out.disposition == "interrupted", mode == "operator")
                self.assertEqual(out.path_fault, mode == "mixed")
                if mode == "mixed":
                    self.assertEqual(out.disposition, "error-connection")
                    self.assertFalse(out.media_failed)
                    self.assertIn("I/O", " ".join(out.failures))
                self.assertFalse(out.disposition.startswith("pass"))
                self.assertFalse(out.final_health)
                self.assertNotEqual(out.final_observation["state"], "current")
