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

    def test_pause_is_about_the_surface_not_the_completed_helper(self):
        from disktest import surface_session
        from support.workflow import environment
        from types import SimpleNamespace
        for level in ("concise", "normal", "verbose"):
            device, config, runner, _, ui = environment("sata-hdd")
            ui.output = level
            runner.operation_label = "Full zero write"
            ledger = SimpleNamespace(open_findings=lambda: [], open_notices=lambda: [])
            session = surface_session.SurfaceSession("zero", config, runner, ui, ledger, device, True)
            runner.surface_session = session
            session.position = (7, 9)
            p = session.progress
            p.started, p.planned, p.credited = 1, 8001563222016, 79 * 16 * 2**30
            p.clock = lambda: p.origin + 5910.2
            snapshot = dict(command_id="helper", state="completed", pid=52, pgid=52,
                            active_seconds=.1, wall_seconds=.1, stop_pending=False)
            runner._pause_display("completed", "smartctl -a /dev/sdz", elapsed=.1, snapshot=snapshot)
            output = " ".join(ui.stream.getvalue().split())
            for fact in ("Step 7 of 9", "16.96%", "1h 38m 30s", "1357209665536", "0 completed of 1",
                         "Paused between commands", "FAST possible", "final checks pending", "Finish surface now",
                         "Finish after cycle", "Issues"):
                self.assertIn(fact, output)
            for stale in ("State: completed", "ETA unknown", "Elapsed: 0.1s"):
                self.assertNotIn(stale, output)

    def test_boundary_keeps_only_last_surface_row(self):
        for compact in (False, True):
            projection = transcript.ProgressRetention()
            records = [("progress %d" % n, {"layout": "task_progress", "transfer": {"done": n}}) for n in range(20)]
            for item in records:
                self.assertEqual(projection.observe(item, compact)[0], ())
            self.assertEqual(projection.flush(), (records[-1],))
            self.assertEqual(projection.flush(), ())

    def test_fresh_gate_failure_does_not_dispute_an_earlier_persisted_extent(self):
        from disktest import execution_flow, runtime_errors
        from support.workflow import environment
        flow = execution_flow.Execution(*environment("write-resume", surface_action="write"))
        gate = flow.gate
        def stop_at_next_question():
            session = flow.runner.surface_session
            if session and session.progress.credited and session.next_byte == 16 * 2**30:
                raise runtime_errors.CheckError("New activity evidence unavailable before dispatch")
            return gate()
        flow.gate = stop_at_next_question
        out = flow.execute()
        self.assertEqual(flow.evidence.stage_current_ranges("zero", "persist"), ((0, 16 * 2**30),))
        self.assertEqual(sum("if=/dev/zero" in a for a in flow.runner.history), 1)
        self.assertNotIn(out.disposition, ("pass", "pass-fast"))
        self.assertFalse(out.partial_io_unknown)

    def test_missing_barrier_keeps_only_its_own_effect_uncertain(self):
        class MissingBarrier(simulation.SimRunner):
            def command_finished(self, result, provenance):
                if self.bulk_written and result.argv[0] == "blockdev" and "--flushbufs" in result.argv:
                    result.returncode, result.stderr = 1, "I/O error"
                return super().command_finished(result, provenance)
        out, flow, _, _ = complete("sata-hdd", MissingBarrier, surface_action="write")
        self.assertTrue(out.partial_io_unknown)
        self.assertFalse(flow.evidence.stage_current_ranges("zero", "persist"))
        self.assertNotIn("zero", out.completed)
