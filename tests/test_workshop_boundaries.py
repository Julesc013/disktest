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

    def test_79_persisted_checkpoints_then_power_timer_or_exclusive_operation(self):
        from disktest import execution_flow
        from support.workflow import environment
        from unittest.mock import patch
        capacity, checkpoint = 8001563222016, 16 * 2**30
        boundary = 79 * checkpoint

        class WorkshopRunner(simulation.SimRunner):
            paused = observed = False

            def __init__(self, *args, **kwargs):
                super().__init__(*args, **kwargs)
                self.device.size = self.device.block_geometry["size"] = capacity
                self.writes = []

            def command_finished(self, result, provenance):
                if self.paused and not self.observed and result.argv[0] == "sg_requests":
                    self.observed = True
                    result.stdout = sense_hex(fixed_sense(*self.sense))
                if result.argv[0] == "dd" and "if=/dev/zero" in result.argv:
                    args = dict(v.split("=", 1) for v in result.argv[1:])
                    self.writes.append((int(args.get("seek", 0)), int(args["count"])))
                return super().command_finished(result, provenance)

        for action, sense, disposition in (("cycle", (2, 4, 9), "stopped-unsafe"),
                                            ("finish", (0, 0x5e, 1), "pass-fast"),
                                            ("cycle", (0, 0x5e, 1), "pass")):
            with self.subTest(action=action, sense=sense), patch("subprocess.Popen", side_effect=AssertionError("native launch")):
                flow = execution_flow.Execution(*environment("sas-hdd", WorkshopRunner, surface_action="write", surface_cycles=2))
                runner, original = flow.runner, flow.gate
                runner.sense = sense
                before = []

                def pause_after_settlement():
                    session = runner.surface_session
                    if session and session.progress.credited == boundary and not runner.paused:
                        runner.paused = True
                        before.append((len(runner.writes), flow.evidence.stage_current_ranges("zero", "persist")))
                        session.request(action)
                    return original()

                flow.gate = pause_after_settlement
                out = flow.execute()
                self.assertEqual(before, [(79, ((0, boundary),))])
                self.assertTrue(runner.observed)
                self.assertFalse(out.internal_errors or out.partial_io_unknown)
                expected = capacity if disposition == "pass" else boundary
                self.assertEqual(runner.writes, [(lo, min(checkpoint, expected - lo))
                                                 for lo in range(0, expected, checkpoint)])
                self.assertEqual(out.disposition, disposition)
                self.assertEqual(out.surface["zero"]["completed"], int(disposition == "pass"))
                self.assertEqual("tail" in out.completed, disposition == "pass-fast")
                if disposition != "stopped-unsafe":
                    self.assertTrue(flow.evidence.current_post())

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
            for stale in ("State: completed", "ETA unknown", "Elapsed: 0.1s",
                          "suspension is unconfirmed", "Native worker: PID 52", "This command finishes",
                          "no native output yet"):
                self.assertNotIn(stale, output)
            self.assertIn("No next command starts", output)
            runner._pause_display("paused", snapshot=dict(snapshot, state="paused", pid=83,
                                                         observed_task_states={"T": 1}))
            live = " ".join(ui.stream.getvalue().split())
            self.assertIn("PID 83", live)
            self.assertIn("T=1", live)
            self.assertNotIn("PID 52", live)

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
