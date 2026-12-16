"""T13-10: a deliberate Skip is neither Finish nor Quit."""
import unittest

from disktest import command_builders, execution_flow, simulation
from support.workflow import environment
from support.worker_pty import PtySession


SURFACE = """
from types import SimpleNamespace
from disktest.surface_session import SurfaceSession
config = SimpleNamespace(sample_bytes=512, surface_area="full", surface_cycles=1, surface_seconds=0)
ledger = SimpleNamespace(open_findings=lambda: [], open_notices=lambda: [])
r.surface_session = SurfaceSession("read", config, r, r.ui, ledger, None, True)
p = r.surface_session.progress
p.started, p.planned = 1, 4096
# Use a disposable worker for the supervisor path. The exact principal-command
# eligibility predicate is tested separately against reviewed command templates.
r._surface_skip_eligible = lambda argv: True
"""


class SurfaceSkipTests(unittest.TestCase):
    def test_active_worker_skip_requires_affirmation_and_settlement(self):
        worker = PtySession(self, duration=20, setup=SURFACE, lock=True, timeout=25)
        self.addCleanup(worker.close)
        worker.ready()
        worker.interrupt()
        worker.wait("Worker state: paused")
        worker.wait("Skip step")
        worker.answer("skip")
        worker.wait("Skip this step?")
        worker.answer("")
        worker.wait("Resume this run [Yes]", after="Skip this step?")
        self.assertNotIn("Skip requested", worker.text)
        worker.answer("skip")
        worker.wait("Skip this step?", after="Resume this run [Yes]")
        worker.answer("yes")
        result = worker.result()
        self.assertTrue(result["skipped"])
        self.assertTrue(result["interrupted"])
        self.assertEqual(result["actor_state"], "terminated")
        self.assertNotIn("WORKER_DONE", result["stdout"])

    def test_prelaunch_skip_has_no_worker_or_effect(self):
        worker = PtySession(self, duration=20, setup=SURFACE + "\nfrom disktest.control_state import CONTROL_MAILBOX\nCONTROL_MAILBOX.request_pause()\n", lock=True)
        self.addCleanup(worker.close)
        worker.wait("Before command launch")
        worker.wait("Resume this run [Yes]")
        worker.answer("skip")
        worker.wait("Skip this step?")
        worker.answer("yes")
        result = worker.result()
        self.assertTrue(result["skipped"])
        self.assertEqual(result["actor_state"], "not-launched")
        self.assertFalse(worker.counter.exists())
        self.assertNotIn("WORKER_READY", worker.text)

    def test_principal_skip_does_not_apply_to_barrier_or_other_effect(self):
        from disktest.surface_session import SurfaceSession
        flow = execution_flow.Execution(*environment("hpe-hdd"))
        runner = flow.runner
        runner.pause_mode = "worker"
        runner.surface_session = SurfaceSession("read", flow.config, runner, flow.ui, flow.evidence, flow.device, True)
        runner.surface_session.interval = (0, flow.device.size)
        read = command_builders.read_range_command(flow.device, flow.device.path, 0, 4096)
        zero = command_builders.zero_range_command(flow.device, flow.device.path, 0, 4096)
        self.assertTrue(runner._surface_skip_eligible(read))
        self.assertFalse(runner._surface_skip_eligible(zero))
        self.assertFalse(runner._surface_skip_eligible(["blockdev", "--flushbufs", flow.device.path]))
        runner.pause_mode = "boundary"
        self.assertFalse(runner._surface_skip_eligible(read))

    def test_skip_preserves_missing_host_proof_and_independent_post(self):
        from disktest import surface_recovery
        for scenario, kind, options in (("hpe-hdd", "read", {}),
                                        ("sata-hdd", "zero", {}),
                                        ("sata-hdd", "compare", {"surface_action": "write-compare"}),
                                        ("hpe-hdd", "read", {"self_test": "both"})):
            with self.subTest(scenario=scenario, kind=kind, options=options):
                class Skipped(simulation.SimRunner):
                    skipped_once = False

                    def command_finished(self, result, provenance):
                        scope = surface_recovery.checked_extent(result.argv, self.device.logical)
                        if not self.skipped_once and scope and scope.mode == kind:
                            self.skipped_once = True
                            result.returncode, result.interrupted, result.skipped = -2, True, True
                            result.stop_kind, result.stdout, result.stderr = "operator-skip", "", ""
                        return super().command_finished(result, provenance)

                flow = execution_flow.Execution(*environment(scenario, Skipped, **options))
                events = []
                flow.ui.events.add_sink(lambda e: events.append(e.as_dict()))
                out = flow.execute()
                self.assertTrue(flow.runner.skipped_once)
                self.assertIn(kind, out.skipped)
                self.assertNotIn(kind, out.completed)
                self.assertIn("post", out.completed)
                self.assertFalse(out.internal_errors or out.disposition.startswith("pass"), out.internal_errors)
                self.assertEqual(out.disposition, "blocked-requirements", (out.verdict, out.required_missing, out.findings))
                self.assertEqual("long" in out.completed, options.get("self_test") == "both")
                self.assertTrue(flow.evidence.current_post())
                if kind == "zero":
                    self.assertFalse(flow.evidence.stage_current_ranges("zero", "persist"))
                    self.assertNotIn("tail", out.completed)
                    pos = next(i for i, argv in enumerate(flow.runner.history) if argv[0] == "dd" and "if=/dev/zero" in argv)
                    self.assertTrue(any(argv[:2] == ["blockdev", "--flushbufs"] for argv in flow.runner.history[pos + 1:]))
                    skip = next(e for e in events if e["kind"] == "command.terminal" and e["payload"].get("skipped"))
                    stage = next(e for e in events if e["kind"] == "stage.terminal" and e["payload"].get("key") == "zero")
                    barriers = [e for e in events if e["kind"] == "command.start" and
                                skip["sequence"] < e["sequence"] < stage["sequence"] and
                                e["payload"]["argv"][:2] in (["blockdev", "--flushbufs"], ["hdparm", "-F"], ["sg_sync", "/dev/sg77"])]
                    self.assertEqual(len(barriers), 2)
                    for barrier in barriers:
                        self.assertTrue(any(e["kind"] == "command.terminal" and e["command_id"] == barrier["command_id"]
                                            and e["payload"]["status"] == 0 and e["sequence"] < stage["sequence"] for e in events))

    def test_simultaneous_path_fault_is_not_a_clean_skip(self):
        from disktest import surface_recovery

        class Mixed(simulation.SimRunner):
            def command_finished(self, result, provenance):
                scope = surface_recovery.checked_extent(result.argv, self.device.logical)
                if scope and scope.mode == "read":
                    result.returncode, result.interrupted, result.skipped = -2, True, True
                    result.stop_kind, result.stdout, result.stderr = "operator-skip", "", "Input/output error"
                return super().command_finished(result, provenance)

        flow = execution_flow.Execution(*environment("hpe-hdd", Mixed))
        out = flow.execute()
        self.assertTrue(out.path_fault)
        self.assertFalse(out.disposition.startswith("pass"))
        self.assertNotIn("read", out.completed)
        self.assertNotIn("long", out.completed)
        self.assertTrue(any("path-or-media" in f.get("evidence", {}).get("causes", []) for f in out.findings))
