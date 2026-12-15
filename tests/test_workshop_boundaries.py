"""Operator and command boundaries from RC11. No devices or workshop records."""
import unittest

from disktest import disk_health, models, simulation, transcript
from support.scsi_sense import fixed_sense, sense_hex
from support.workflow import complete


class BoundaryCases(unittest.TestCase):
    def test_power_timer_is_not_a_self_test_or_result(self):
        def classify(data):
            cmd = models.CommandResult(["sg_requests", "--hex"], 0, stdout=sense_hex(data))
            return disk_health.scsi_activity_observation(cmd)
        for data in (fixed_sense(0, 0x5e, 1), bytes.fromhex("72 00 5e 01 00 00 00 00")):
            observed = classify(data)
            self.assertIs(observed.running, False)
            self.assertIsNone(observed.ready)
            self.assertIn("timer", observed.summary)
        self.assertIs(classify(fixed_sense(2, 4, 9)).running, True)
        progress = fixed_sense(0, 0x5e, 1)
        progress[15] = 0x80
        for data in (progress, fixed_sense(2, 0x5e, 1), fixed_sense(0, 0x5e, 2), progress[:-2]):
            self.assertIsNone(classify(data).running)

    def test_timeout_is_not_an_operator_action(self):
        class Delayed(simulation.SimRunner):
            def command_finished(self, result, provenance):
                argv = result.argv
                if "mklabel" in argv:
                    result.interrupted = result.timed_out = True
                    result.returncode = -9
                return super().command_finished(result, provenance)
        out, _, runner, _ = complete("hpe-hdd", Delayed)
        self.assertEqual(sum("mklabel" in a for a in runner.history), 1)
        self.assertFalse(any("mkpart" in a for a in runner.history))
        self.assertIn("post", out.completed)
        self.assertNotIn("prepare", out.completed)
        kinds = {item["category"] for item in out.findings}
        self.assertNotIn("operator", kinds)
        self.assertIn("timeout", kinds)
        self.assertNotEqual(out.disposition, "interrupted")

    def test_boundary_keeps_only_last_surface_row(self):
        for compact in (False, True):
            projection = transcript.ProgressRetention()
            records = [("progress %d" % n, {"layout": "task_progress", "transfer": {"done": n}}) for n in range(20)]
            for item in records:
                self.assertEqual(projection.observe(item, compact)[0], ())
            self.assertEqual(projection.flush(), (records[-1],))
            self.assertEqual(projection.flush(), ())
