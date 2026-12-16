"""T13-10: a deliberate Skip is neither Finish nor Quit."""
import unittest
from unittest.mock import patch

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
