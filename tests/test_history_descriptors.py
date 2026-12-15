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
    if sys.argv[2] in ('retries', 'ata-flags'):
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
        if sys.argv[2] == 'ata-flags' and result.argv[:3] == ['smartctl', '-t', 'short']:
            result.returncode = 64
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

    def test_wrong_major_stale_epoch_and_descriptor_reuse_need_new_measurement(self):
        from disktest import history_effects, runtime_errors
        target = dict(path="/dev/example", major_minor="8:0", epoch="same", size=4096, logical=512)
        review = history_effects.EffectReview(target, "pinned-v1")
        parent = dict(path=target["path"], major_minor="8:0", target_epoch="same",
                      endpoint="/proc/self/fd/10", role="parent")
        for bad in (dict(major_minor="8:1"), dict(target_epoch="older"), dict(role="scratch"),
                    dict(path="/dev/elsewhere"), dict(endpoint="/proc/self/fd/10/../11")):
            with self.assertRaises(runtime_errors.CheckError):
                review.binding("target.pin", dict(parent, **bad), "preflight")
        review.binding("target.pin", parent, "preflight")
        with self.assertRaises(runtime_errors.CheckError):
            review.binding("target.pin", parent, "preflight")
        review.binding("target.unpin", dict(parent, binding_epoch="same"), "teardown")
        with self.assertRaises(runtime_errors.CheckError):
            review.intent("unknown", "zero", ["blockdev", "--flushbufs", parent["endpoint"]], "same")

    def test_ata_start_status_with_only_upper_bits_still_requires_fresh_completion(self):
        rows = self.run_case("ata-flags")
        self.assertTrue(any(r["kind"] == "observation.terminal" and r["payload"]["status"] == 64
                            for r in rows))
        self.assertTrue(any(r["kind"] == "stage.accepted" and r["payload"]["step"] == "short"
                            and r["payload"]["details"]["freshness"] for r in rows))

    def test_changed_command_with_same_event_id_does_not_acknowledge_the_intent(self):
        from unittest.mock import Mock, patch
        from disktest import events, runtime_errors
        recorder = job_history.JobHistory.__new__(job_history.JobHistory)
        recorder.enabled = True
        recorder.ui = Mock()
        recorder.runner = Mock()
        recorder.ui.events = events.EventStream()
        recorder.ui.events.add_sink(recorder._record_event)
        recorder.sequence, recorder.digest = 0, job_history.INITIAL_HASH
        recorder._pending = bytearray()
        recorder.file = Mock(active=True, bytes_written=0)
        recorder.commands = set()
        append = recorder._append

        def changed(kind, payload, **options):
            append(kind, dict(payload, argv=["wipefs", "--all", "/proc/self/fd/929"]), **options)

        with patch.object(recorder, "_check_location"), patch.object(recorder, "_append", changed):
            with self.assertRaises(runtime_errors.CheckError):
                recorder.ui.events.emit("command.start", {"argv": ["wipefs", "--all", "/proc/self/fd/10"]},
                                        "debug", "synthetic-bound")
        self.assertFalse(recorder.enabled)
        self.assertTrue(recorder.runner.blocked_reason)

    def test_metadata_must_distinguish_old_partitions_parent_and_scratch(self):
        from disktest import history_effects, runtime_errors
        target = dict(path="/dev/example", major_minor="8:0", epoch="same", size=4096, logical=512)
        for command, step in ((["wipefs", "--all"], "prepare"), (["mkfs.ext4", "-F"], "filesystem")):
            for fd in (10, 99):
                review = history_effects.EffectReview(target, "pinned-v1")
                review.binding("target.pin", dict(target, target_epoch="same", role="parent",
                               endpoint="/proc/self/fd/10"), "preflight")
                with self.subTest(command=command, fd=fd), self.assertRaises(runtime_errors.CheckError):
                    review.intent("invalid", step, command + ["/proc/self/fd/%d" % fd], "same")

    def test_prior_descriptor_scopes_are_historical_and_cannot_change_geometry(self):
        from disktest import history_effects, runtime_errors
        target = dict(path="/dev/example", major_minor="8:0", epoch="original", size=8192, logical=512)
        scope = dict(endpoint="/proc/self/fd/10", parent_endpoint="/proc/self/fd/7", extent=4096, base_offset=512)
        child = dict(path="/dev/example1", major_minor="8:1", start=512, size=4096)
        reader = history_effects.EffectReview(target, "legacy")
        reader.child = child
        reader._scope(scope)
        self.assertFalse(reader.pins)
        for change in (dict(endpoint="/proc/self/fd/15"), dict(parent_endpoint="/proc/self/fd/15"),
                       dict(extent=2048), dict(base_offset=1024)):
            with self.assertRaises(runtime_errors.CheckError):
                reader._scope(dict(scope, **change))
        for binding in ("pinned-v1", "named", None):
            current = history_effects.EffectReview(target, binding)
            current.child = child
            with self.assertRaises(runtime_errors.CheckError):
                current._scope(scope)
