"""Captured observations retain time, target and identity without native replay."""
import dataclasses
import io
import copy
import unittest
from unittest import mock

from disktest_core import models
from disktest_core import runtime_errors
from disktest_core import simulation
from disktest_core import terminal_ui



class ObservationTests(unittest.TestCase):
    def runner(self):
        stream = io.StringIO()
        return simulation.SimRunner("nvme-ssd", terminal_ui.UI("never", stream, output="verbose")), stream

    def captured(self, runner, text="unknown option -H", status=1):
        argv = ["nvme", "id-ctrl", runner.device.controller, "-H"]
        provenance = runner.command_started(argv)
        provenance = dataclasses.replace(provenance, started_utc="2026-01-02T03:04:05+00:00")
        result = models.CommandResult(argv, status, stderr=text)
        runner.command_finished(result, provenance)
        result.provenance = dataclasses.replace(result.provenance, finished_utc="2026-01-02T03:04:06+00:00")
        runner.annotate_observation(result)
        return result

    def test_delayed_blocked_replay_preserves_capture_and_launches_nothing(self):
        runner, stream = self.runner()
        runner.set_target_context(runner.device)
        result = self.captured(runner)
        runner.remember_diagnostic(result, "original compatibility observation")
        runner.blocked_reason = "consumer conflict"
        before = list(runner.history)
        stream.seek(0); stream.truncate(0)  # inspect the replay, not preceding actual commands
        with mock.patch.object(runner, "run", side_effect=AssertionError("Replay must not query a device")):
            self.assertTrue(runner.show_diagnostics())
            self.assertFalse(runner.show_diagnostics())
        text = " ".join(stream.getvalue().split())
        self.assertIn("2026-01-02T03:04:06+00:00", text)
        self.assertIn("Captured source:", text)
        self.assertIn("Captured target:", text)
        self.assertNotIn("$ nvme", text)
        self.assertNotIn("  $ ", text)
        self.assertEqual(runner.history, before)
        self.assertTrue(runner.ui.log is None or not runner.ui.log.active)
        self.assertEqual(runner.observations[0]["command_id"], result.provenance.command_id)

    def test_equal_text_is_distinct_across_target_epoch_and_command(self):
        runner, stream = self.runner()
        first_context = runner.set_target_context(runner.device)
        first = self.captured(runner)
        runner.remember_diagnostic(first)
        runner.remember_diagnostic(first)
        changed = dataclasses.replace(runner.device, diskseq="999", serial="SYNTHETIC-REPLACEMENT")
        second_context = runner.set_target_context(changed)
        second = self.captured(runner)
        runner.remember_diagnostic(second)
        self.assertEqual(len(runner.pending_diagnostics), 2)
        self.assertNotEqual(first.provenance.command_id, second.provenance.command_id)
        self.assertNotEqual(first_context.epoch, second_context.epoch)
        self.assertEqual(first.provenance.target_context.identity, first_context.identity)
        runner.show_diagnostics()
        text = stream.getvalue()
        self.assertIn(first.provenance.command_id, text)
        self.assertIn(second.provenance.command_id, text)
        runner.remember_diagnostic(first)
        self.assertFalse(runner.show_diagnostics())

    def test_missing_capture_time_and_target_are_not_invented(self):
        runner, stream = self.runner()
        runner.set_target_context(runner.device)
        result = models.CommandResult(["fixture-only"], 1, stderr="original diagnostic")
        runner.remember_diagnostic(result)
        runner.show_diagnostics()
        text = " ".join(stream.getvalue().split())
        self.assertIn("capture time not recorded", text)
        self.assertNotIn("Captured target:", text)

    def test_observation_views_are_detached_on_demand_and_annotations_remain_canonical(self):
        runner, stream = self.runner()
        runner.set_target_context(runner.device)
        first = self.captured(runner, text="first", status=0)
        second = self.captured(runner, text="second", status=1)
        self.assertEqual(len(runner.observations), 2)
        self.assertEqual([row["command_id"] for row in runner.observations[:]],
                         [first.provenance.command_id, second.provenance.command_id])
        saved_view = runner.observations[0]
        saved_view["raw_reference"]["sha256"] = "forged"
        saved_view["provenance"]["requested_argv"] = ["forged"]
        owned = runner.terminal_observation(first)
        self.assertNotEqual(owned["raw_reference"]["sha256"], "forged")
        rendered = copy.deepcopy(runner.observations)
        self.assertIsInstance(rendered, list)
        self.assertEqual(rendered, list(runner.observations))
        first.interrupted = True
        first.stop_kind = "supervisor-error"
        runner.annotate_observation(first)
        self.assertEqual(len(runner.observations), 2)
        self.assertEqual(runner.observations[0]["stop_kind"], "supervisor-error")
        self.assertNotEqual(saved_view["stop_kind"], "supervisor-error")
        self.assertEqual(runner.observation_events[-1]["state"], "terminal-annotation")
        with self.assertRaises(runtime_errors.CheckError):
            runner.terminal_observation(first, successful=True)

    def test_synthetic_early_cache_gets_its_actual_terminal_provenance(self):
        runner, stream = self.runner()
        runner.set_target_context(runner.device)
        argv = ["nvme", "id-ctrl", runner.device.controller, "-H"]
        provenance = runner.command_started(argv)
        result = models.CommandResult(argv, 1, stderr="unknown option -H")
        runner.remember_diagnostic(result)
        self.assertFalse(runner.pending_diagnostics[0]["observation"]["captured_end_utc"])
        runner.command_finished(result, provenance)
        cached = runner.pending_diagnostics[0]["observation"]
        self.assertEqual(cached["id"], provenance.command_id)
        self.assertTrue(cached["captured_end_utc"])
        self.assertEqual(cached["target_context"]["epoch"], provenance.target_context.epoch)
        with self.assertRaises(runtime_errors.CheckError):
            runner.command_finished(result, provenance)
        self.assertEqual(len(runner.observations), 1)

    def test_recovered_optional_observation_keeps_original_and_compact_resolution(self):
        runner, stream = self.runner()
        runner.set_target_context(runner.device)
        original = self.captured(runner)
        runner.remember_diagnostic(original)
        alternative = self.captured(runner, text="Equivalent report", status=0)
        runner.mark_diagnostic_recovered(original, alternative, "unsupported display flag")
        stream.seek(0); stream.truncate(0)
        runner.show_diagnostics()
        text = " ".join(stream.getvalue().split())
        self.assertIn("Recovered optional query:", text)
        self.assertIn(alternative.provenance.command_id, text)
        self.assertNotIn("unknown option -H", text)
        self.assertEqual(runner.observations[0]["status"], 1)
        self.assertEqual(runner.observation_events[-1]["state"], "recovered-optional")
        self.assertEqual(runner.observation_events[-1]["observation_id"], original.provenance.command_id)


if __name__ == "__main__":
    unittest.main()
