"""Offline descriptor custody, released children and repeated interruptions."""
import json
import subprocess
import sys
import unittest
from disktest import job_history
from support import state

DRIVER = """
import os, sys, subprocess
from unittest.mock import patch
sys.path.insert(0, sys.argv[1] + '/source')
from disktest import engine, simulation, execution_flow
real_pin = execution_flow.Execution.pin
def pin(flow, path, major, write=False):
    if sys.argv[2] == 'retries':
        return path
    def receive(*args, **kwargs):
        # A read-only pipe FD represents an already verified descriptor.
        r, w = os.pipe()
        os.close(w)
        return {'major_minor': major}, (r,)
    with patch.object(flow.runner, 'simulated', False), patch.object(flow.runner, 'local_io', receive):
        return real_pin(flow, path, major, write)
class Probe(simulation.SimRunner):
    attempts = 0
    def command_finished(self, result, provenance, *args, **kwargs):
        if result.argv[:2] == ['wipefs','--all'] and result.argv[-1] == self.main:
            self.device.children, self.signatures = [], False
        if sys.argv[2] == 'retries' and self.attempts < 2 and 'if=/dev/zero' in result.argv:
            self.attempts += 1
            result.stdout = result.stderr = ''
            result.returncode, result.stop_kind = -9, 'timeout'
            result.timed_out = result.interrupted = True
        return super().command_finished(result, provenance, *args, **kwargs)
    main = None
    def _simulate_result(self, argv, provenance):
        if argv[0] == 'parted':
            self.main = argv[2]
        return super()._simulate_result(argv, provenance)
with patch.object(simulation, 'SimRunner', Probe), patch.object(execution_flow.Execution, 'pin', pin), \\
        patch.object(subprocess,'Popen',side_effect=AssertionError('No native tools')):
    sys.exit(engine.main(['--simulate','sata-hdd','--no-preferences','--yes','--job-checked','--allow-destructive','--no-log']))
"""


class DescriptorHistory(unittest.TestCase):
    setUp = state.StateFixture.setUp

    def run_case(self, mode):
        result = subprocess.run([sys.executable, "-I", "-S", "-B", "-c", DRIVER, str(state.ROOT), mode],
                                cwd=self.root, env=self.env, timeout=90, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr or result.stdout[-800:])
        job, = self.root.rglob("*.job.jsonl")
        review = job_history.inspect_job(job, {"uid": job.stat().st_uid})
        self.assertFalse(review["unreconciled_effects"])
        self.assertEqual(review["decision"]["result"]["verdict"], "PASS")
        return [json.loads(line) for line in job.read_bytes().splitlines()]

    def test_native_shaped_parent_and_child_reopen_without_using_descriptors(self):
        rows = self.run_case("descriptors")
        pinned = [row["payload"] for row in rows if row["kind"] == "target.pin"]
        self.assertEqual([p["role"] for p in pinned], ["parent", "scratch"])
        closed = [row["payload"]["endpoint"] for row in rows if row["kind"] == "target.unpin"]
        self.assertEqual(closed, [p["endpoint"] for p in reversed(pinned)])

    def test_two_failed_attempts_share_only_the_exact_persisted_replacement(self):
        rows = self.run_case("retries")
        settled = [row["payload"]["transition"] for row in rows if row["kind"] == "finding.transition"]
        self.assertEqual([s["evidence"]["remedy"] for s in settled], ["settled-surface-resume"] * 2)
