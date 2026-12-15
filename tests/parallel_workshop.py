"""Mixed eight-job workshop replay. No native executables or physical devices.

Share a real queue in a disposable directory. Inject failures at the simulated
command boundary. Inspect the actual launch sequence before checking results.
"""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / p) for p in ("tests", "source", "tools", ".")]
from support.workflow import environment
from support.scsi_sense import fixed_sense, sense_hex
from test_partition_settlement import image
from disktest import execution_flow, gpt, ownership_locks, simulation
from source_metadata import runtime_binding

CAPACITY, CHECKPOINT = 8001563222016, 16 * 2**30
ORDERS = (
    ("sas-hdd", "write", None),
    ("sata-hdd", "read", "e2fsck"),
    ("sata-hdd", "skip", "signatures"),
    ("hpe-hdd", "auto", "mklabel"),
    ("hpe-hdd", "auto", "mklabel"),
    ("hpe-hdd", "auto", "mkpart"),
    ("hpe-ssd", "read", None),
    ("sata-ssd", "skip", "health"),
)


class SharedController:
    def __init__(self, root):
        self.root = root
        self.ready = threading.Barrier(len(ORDERS), timeout=60)
        self.lock = threading.Lock()
        self.active = set()
        self.events = []
        self.started = time.monotonic()

    def queue(self, device, simulated):
        assert simulated
        return ownership_locks.ProbeTurn("shared-layout", directory=self.root, require_root=False)

    def layout(self, lane, command, dispatch):
        with self.lock:
            assert not self.active, ("overlapping layout commands", self.active, lane)
            self.active.add(lane)
            self.events.append([lane, command, round(time.monotonic() - self.started, 4)])
        try:
            time.sleep(.01)  # Expose an overlapping caller if the queue is bypassed.
            return dispatch()
        finally:
            with self.lock:
                self.active.remove(lane)


class BenchFlow(execution_flow.Execution):
    def run_operation(self, step):
        if step.key == "prepare":
            self.runner.bench.ready.wait()
        return super().run_operation(step)

    def observe_gpt(self, expected):
        children = self.runner.device.children
        child = (children[0].start, children[0].size) if children else None
        with image(self.device.size, self.device.logical, child) as table:
            if self.runner.damaged:
                os.pwrite(table.fileno(), b"X", self.device.size - self.device.logical + 56)
            return gpt.inspect(table.fileno(), self.device.size, self.device.logical, expected)

    def gate(self):
        session = self.runner.surface_session
        if (self.runner.lane == 0 and session and not self.runner.waiting
                and session.progress.credited == 79 * CHECKPOINT):
            assert len(self.runner.writes) == 79
            self.runner.waiting = True
            session.request("finish" if self.runner.mode == "finish" else "cycle")
        return super().gate()


class BenchRunner(simulation.SimRunner):
    def __init__(self, bench, lane, mode, *args):
        super().__init__(*args)
        self.bench, self.lane, self.mode = bench, lane, mode
        self.damaged = lane == 4 and mode == "damaged"
        self.waiting = self.hit = False
        self.writes = []
        self.injected_attempts = 0
        if lane == 0:
            self.device.size = self.device.block_geometry["size"] = CAPACITY

    def _run(self, argv, *args, **kwargs):
        if argv[0] in ("dd", "fio"):
            assert not self.pass_fds, "Layout ticket leaked into transfer"
        invoke = super()._run
        if argv[0] == "parted" or argv[:2] == ["wipefs", "--all"]:
            assert self.pass_fds
            return self.bench.layout(self.lane, argv[0], lambda: invoke(argv, *args, **kwargs))
        return invoke(argv, *args, **kwargs)

    def command_finished(self, result, provenance):
        argv = result.argv
        fault = ORDERS[self.lane][2]
        if (fault in ("mklabel", "mkpart", "e2fsck") and fault in argv
                or fault == "signatures" and argv[:2] == ["wipefs", "--json"]
                or fault == "health" and argv[0] == "smartctl" and self.ui.presentation_purpose == "Final health read"):
            self.injected_attempts += 1
            if self.injected_attempts == 1:
                result.timed_out = result.interrupted = True
                result.stdout = result.stderr = ""
                result.returncode, result.stop_kind = -9, "timeout"
        if self.waiting and not self.hit and argv[0] == "sg_requests":
            self.hit = True
            result.stdout = sense_hex(fixed_sense(2, 4, 9) if self.mode == "damaged" else fixed_sense(0, 0x5e, 1))
        if argv[0] == "dd" and "if=/dev/zero" in argv:
            options = dict(part.split("=", 1) for part in argv[1:] if "=" in part)
            self.writes.append((int(options.get("seek", 0)), int(options["count"])))
        return super().command_finished(result, provenance)


def job(bench, mode, lane):
    profile, action, fault = ORDERS[lane]
    factory = lambda *args: BenchRunner(bench, lane, mode, *args)
    flow = BenchFlow(*environment(profile, factory, surface_action=action, surface_cycles=2 if lane == 0 else 1))
    runner = flow.runner
    out = flow.execute()
    assert not runner.pass_fds and not out.internal_errors, (lane, out.internal_errors)
    assert runner.injected_attempts == (2 if fault in ("signatures", "e2fsck", "health") else int(bool(fault)))
    assert sum("mklabel" in argv for argv in runner.history) == 1
    assert sum("mkpart" in argv for argv in runner.history) == int(not runner.damaged)
    assert sum(argv[0] == "mkfs.ext4" for argv in runner.history) == int(not runner.damaged)
    assert sum(argv[:2] == ["wipefs", "--all"] for argv in runner.history) == (0 if runner.damaged else 2)
    if runner.damaged:
        assert out.disposition not in ("pass", "pass-fast") and "post" in out.completed
        assert not any("--rw=write" in a for a in runner.history)
    else:
        expected = "pass-fast" if action == "skip" else "pass"
        if lane == 0:
            expected = {"finish": "pass-fast", "cycle": "pass", "damaged": "stopped-unsafe"}[mode]
            end = CAPACITY if mode == "cycle" else 79 * CHECKPOINT
            assert runner.hit and runner.writes == [(i, min(end-i, CHECKPOINT)) for i in range(0, end, CHECKPOINT)]
        assert out.disposition == expected, (lane, expected, out.disposition, out.failures)
        if expected != "stopped-unsafe":
            assert flow.evidence.current_post()
    assert lane == 0 or not runner.writes
    return dict(lane=lane, profile=profile, action=action, deadline=fault, attempts=runner.injected_attempts,
                outcome=out.disposition, post=out.final_observation.get("state"), zero_writes=len(runner.writes),
                commands=len(runner.history), final_step=out.completed[-1] if out.completed else None)


def trial(mode):
    with tempfile.TemporaryDirectory() as path:
        bench = SharedController(Path(path))
        with patch.object(ownership_locks, "layout_turn", bench.queue), \
                patch.object(subprocess, "Popen", side_effect=AssertionError("Native processes forbidden")), \
                ThreadPoolExecutor(len(ORDERS)) as pool:
            details = list(pool.map(lambda lane: job(bench, mode, lane), range(len(ORDERS))))
        assert not bench.active and {e[0] for e in bench.events} == set(range(len(ORDERS)))
        return dict(mode=mode, seconds=round(time.monotonic()-bench.started, 4), outcomes=details,
                    transitions=bench.events, physical=False, **runtime_binding(ROOT))


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run without -O to enable the acceptance checks")
    for scenario in ("finish", "cycle", "damaged"):
        print(json.dumps(trial(scenario), sort_keys=True), flush=True)
