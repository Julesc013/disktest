"""R10-26. Cooperative admission on private host files, no devices."""
from contextlib import ExitStack
import os
import select
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from disktest import ownership_locks, runtime_errors
from support.read_faults import ReadFaultRunner
from support.workflow import session


def endpoint(pci, host, name):
    return SimpleNamespace(sys_path="/sys/devices/pci0000:00/0000:00:01.0/" + pci
                           + "/host%d/target%d:0:0/%d:0:0:0/block/" % (host, host, host) + name)


class ControllerPacingTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def turn(self, controller):
        return ownership_locks.ProbeTurn(controller, directory=self.root, require_root=False)

    def test_nearest_pci_endpoint_groups_paths_without_using_drive_labels(self):
        key = ownership_locks.controller_scope
        a = endpoint("0000:03:00.0", 1, "sda")
        b = endpoint("0000:03:00.0", 5, "sdb")
        c = endpoint("0000:04:00.0", 1, "sda")
        self.assertTrue(key(a))
        self.assertEqual(key(a), key(b))
        self.assertNotEqual(key(a), key(c))
        for path in ("", "/sys/devices/virtual/block/dm-0", "/tmp/0000:03:00.0/host1",
                     "/sys/devices/../0000:03:00.0/host1", "/sys/devices/SYNTHETIC/0000:03:00.0/sda"):
            self.assertFalse(key(SimpleNamespace(sys_path=path)))

    def test_eight_jobs_serialize_partition_work_only_on_the_same_controller(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier, Lock
        import time
        from disktest import execution_flow, simulation
        from support.workflow import environment

        ready = Barrier(8, timeout=20)
        simultaneous = Barrier(2, timeout=15)
        guard = Lock()
        started, counts, overlaps, tickets, leaked = set(), [0, 0], [], [], []

        class Trace(simulation.SimRunner):
            def _run(self, argv, *args, **kwargs):
                controller = getattr(self, "controller", None)
                if argv[0] == "parted" or argv[0] == "wipefs" and "--all" in argv:
                    with guard:
                        first = controller not in started
                        started.add(controller)
                        counts[controller] += 1
                        overlaps.append(tuple(counts))
                        tickets.append((self.slot, argv[0], bool(self.pass_fds)))
                    try:
                        if first:
                            simultaneous.wait()
                        time.sleep(.012)
                        return super()._run(argv, *args, **kwargs)
                    finally:
                        with guard:
                            counts[controller] -= 1
                if argv[0] in ("dd", "fio") and self.pass_fds:
                    leaked.append(self.slot)
                return super()._run(argv, *args, **kwargs)

        class Together(execution_flow.Execution):
            def run_operation(self, step):
                if step.key == "prepare":
                    ready.wait()
                return super().run_operation(step)

        controllers = {}
        def execute(slot):
            device, config, runner, probe, ui = environment("hpe-hdd", Trace)
            runner.slot, runner.controller = slot, slot // 4
            controllers[id(device)] = runner.controller
            flow = Together(device, config, runner, probe, ui)
            outcome = flow.execute()
            return outcome.disposition, outcome.required_missing, runner.pass_fds

        def layout_turn(device, simulated):
            self.assertTrue(simulated)
            return self.turn("layout-%d" % controllers[id(device)])

        with patch.object(ownership_locks, "layout_turn", layout_turn, create=True), ThreadPoolExecutor(8) as pool:
            results = list(pool.map(execute, range(8)))
        self.assertEqual(results, [("pass", [], [])] * 8)
        self.assertEqual({slot for slot, command, _ in tickets if command == "parted"}, set(range(8)))
        self.assertEqual({slot for slot, command, _ in tickets if command == "wipefs"}, set(range(8)))
        self.assertLessEqual(max(map(max, overlaps)), 1)
        self.assertIn((1, 1), overlaps)
        self.assertTrue(all(held for _, _, held in tickets))
        self.assertFalse(leaked)

    def test_shared_and_independent_turns_retain_fifo_order_after_cancellation(self):
        for count in (1, 2, 8, 16):
            for groups in sorted({1, 2, count}):
                with self.subTest(count=count, groups=groups), ExitStack() as stack:
                    turns = [stack.enter_context(self.turn("host%d" % (i % groups))) for i in range(count)]
                    for i, turn in enumerate(turns):
                        self.assertEqual(turn.ahead(), i // groups)
                    if count > 2:
                        turns[2].close()
                    remaining = [i for i in range(count) if i != 2 or count <= 2]
                    while remaining:
                        for i in reversed(remaining):
                            ahead = sum(j < i and j % groups == i % groups for j in remaining)
                            self.assertEqual(turns[i].ahead(), ahead)
                        turns[remaining.pop(0)].close()

    def test_inherited_ticket_prevents_barging_and_process_exit_releases_it(self):
        with self.turn("host3") as first, self.turn("host3") as later:
            self.assertEqual(first.ahead(), 0)
            self.assertEqual(later.ahead(), 1)
            with subprocess.Popen([sys.executable, "-I", "-S", "-c", "import sys; sys.stdin.read(1)"],
                                  pass_fds=(first.fd,), stdin=subprocess.PIPE) as proc:
                first.close()
                self.assertEqual(later.ahead(), 1)
                proc.stdin.close()
                self.assertEqual(proc.wait(timeout=10), 0)
            self.assertEqual(later.ahead(), 0)

    def test_missing_own_ticket_and_unsafe_queue_directory_are_never_admission(self):
        with self.turn("host4") as first:
            self.assertEqual(first.ahead(), 0)
            ticket, = [p for p in self.root.rglob("*") if p.is_file()]
            ticket.unlink()
            with self.assertRaises(runtime_errors.CheckError):
                first.ahead()
        self.root.chmod(0o777)
        with self.assertRaises(runtime_errors.CheckError), self.turn("host4") as turn:
            turn.ahead()

    def test_real_recovery_coordinator_waits_before_reserving_each_probe(self):
        waits = []
        entries = []
        class Busy:
            fd = None
            def __init__(self, *args):
                self.polls = 0

            def __enter__(self):
                return self

            def __exit__(self, *args):
                entries.append(self.polls)

            def ahead(self):
                self.polls += 1
                return 1 if self.polls == 1 else 0

        with patch.object(ownership_locks, "probe_turn", Busy), \
                patch("disktest.execution_flow.Execution.idle_wait", side_effect=lambda s, label: waits.append(s)):
            outcome, runner, _, flow = session("hpe-hdd", runner_class=ReadFaultRunner)
        self.assertEqual(outcome.disposition, "pass")
        self.assertEqual(len(entries), len(runner.read_attempts) - 1)
        self.assertEqual(entries, [2] * 6)
        self.assertEqual(len(waits), len(entries))
        self.assertEqual(flow.fault_budget.regions[0].rounds, len(entries))
        self.assertTrue(flow.evidence.current_post())

    def test_front_of_queue_rechecks_promptly_and_stagnant_waiters_back_off(self):
        # Deterministic queue positions, no timing assertions on the host.
        waits = []
        batches = []

        class Queue:
            fd = None

            def __init__(self, *_):
                self.ticket = "%020d" % (len(batches) + 1)
                self.positions = iter([None, 8, 1, 1, 1, 1, 1, 1, 1, 1, 1, 0])

            def __enter__(self):
                return self

            def __exit__(self, *_):
                batches.append(tuple(waits))
                waits.clear()

            def ahead(self):
                return next(self.positions)

        with patch.object(ownership_locks, "probe_turn", Queue), \
                patch("disktest.execution_flow.Execution.idle_wait", side_effect=lambda s, label: waits.append(s)):
            outcome, runner, _, flow = session("hpe-hdd", runner_class=ReadFaultRunner)
        self.assertEqual(outcome.disposition, "pass")
        self.assertTrue(flow.evidence.current_post())
        self.assertEqual(len(batches), len(runner.read_attempts) - 1)
        for delays in batches:
            self.assertEqual(len(delays), 11)
            self.assertTrue(all(0 < seconds <= 0.25 for seconds in delays))
            self.assertLess(delays[2], delays[1])
            self.assertLess(delays[2], 0.05)
            self.assertEqual(sorted(delays[2:]), list(delays[2:]))
            self.assertEqual(delays[-1], 0.25)
        self.assertNotEqual(batches[0][2], batches[1][2])
        self.assertEqual(flow.fault_budget.regions[0].rounds, len(batches))

    def test_busy_mutex_never_refreshes_an_unchanged_position(self):
        backoff = ownership_locks.ProbeBackoff()
        delays = [backoff.next_delay(n, "3") for n in (1, None, 1, None, 1, 1)]
        self.assertEqual(delays, sorted(delays))
        self.assertLess(delays[0], 0.05)
        self.assertEqual(delays[-1], 0.25)
        self.assertGreaterEqual(ownership_locks.ProbeBackoff().next_delay(None, ""), 0.016)

    def test_independent_processes_drain_after_a_waiter_exits_without_cleanup(self):
        script = """
from pathlib import Path
import os, sys, time
sys.path.insert(0, sys.argv[1] + "/source")
from disktest.ownership_locks import ProbeTurn
with ProbeTurn('host2', directory=Path(sys.argv[2]), require_root=False) as t:
    while (ahead := t.ahead()) is None:
        time.sleep(0.003)
    print(ahead, flush=True)
    if sys.stdin.readline().strip() == 'exit':
        os._exit(0)
    end = time.monotonic() + 10
    while t.ahead() != 0:
        assert time.monotonic() < end
        time.sleep(0.005)
    with open(Path(sys.argv[2]) / 'order', 'a') as f:
        f.write(sys.argv[3] + ' ')
"""
        with ExitStack() as stack:
            procs = []
            for i in range(8):
                proc = stack.enter_context(subprocess.Popen(
                    [sys.executable, "-I", "-S", "-B", "-c", script, str(Path(__file__).resolve().parents[1]),
                     str(self.root), str(i)], text=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE))
                procs.append(proc)
                self.assertTrue(select.select([proc.stdout], [], [], 10)[0])
                self.assertEqual(proc.stdout.readline().strip(), str(i))
            for i, proc in reversed(list(enumerate(procs))):
                proc.stdin.write("exit\n" if i == 3 else "go\n")
                proc.stdin.flush()
            self.assertEqual([proc.wait(timeout=15) for proc in procs], [0] * len(procs))
        self.assertEqual((self.root / "order").read_text().split(), list("0124567"))

    def test_a_queue_return_must_not_clear_a_new_actor_or_acquire_effect_authority(self):
        from disktest import execution_flow
        from support.workflow import environment
        flow = execution_flow.Execution(*environment("hpe-hdd", ReadFaultRunner))

        class Lost:
            fd = None
            def __init__(self, *args):
                self.first = True

            def __enter__(self):
                return self

            def __exit__(self, *args):
                pass

            def ahead(self):
                if self.first:
                    self.first = False
                    return 1
                return 0

        def revoke(*args):
            flow.runner.blocked_reason = "a worker remains unaccounted for"

        with patch.object(ownership_locks, "probe_turn", Lost), patch.object(flow, "idle_wait", revoke):
            outcome = flow.execute()
        self.assertNotEqual(outcome.disposition, "pass")
        self.assertEqual(len(flow.runner.read_attempts), 1)
        self.assertEqual(flow.fault_budget.regions[0].rounds, 0)
        self.assertFalse(any("if=/dev/zero" in a for a in flow.runner.history))


class ProcessPressureTests(unittest.TestCase):
    def test_timed_probe_evidence_rejects_missing_overlapping_and_reordered_admissions(self):
        import copy
        import importlib.util
        from support.paths import ROOT
        script = ROOT / "tools" / "verify" / "probe_pressure.py"
        self.assertTrue(script.is_file(), "No repeatable process-pressure witness")
        spec = importlib.util.spec_from_file_location("probe_pressure", script)
        witness = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(witness)
        result = subprocess.run([sys.executable, "-I", "-S", "-B", str(script), "--width", "2", "--groups", "1"],
                                stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=150)
        self.assertEqual(result.returncode, 0, result.stderr[-600:])
        import json
        report = json.loads(result.stdout)
        self.assertFalse(report["physical_qualification"])
        self.assertEqual((report["turns"], report["cleared_groups"]), (12, 1))
        workers = report["workers"]
        self.assertEqual(witness.score(2, 1, workers)["turns"], 12)
        for failure in ("missing", "overlap", "borrowed", "reordered", "gap", "stale"):
            changed = copy.deepcopy(workers)
            rows = sorted([row for worker in changed for row in worker["turns"]], key=lambda row: row["start_ns"])
            if failure == "missing":
                changed[0]["turns"].pop()
            elif failure == "overlap":
                rows[0]["end_ns"] = rows[1]["start_ns"] + 1
            elif failure == "borrowed":
                changed[0]["turns"][1]["worker"] = 1
            elif failure == "reordered":
                rows[1]["ticket"] = rows[0]["ticket"] + 2
            elif failure == "gap":
                changed[0]["confirmed_read"] -= 512
            else:
                changed[0]["current_post"] = False
            with self.subTest(failure=failure), self.assertRaises(ValueError):
                witness.score(2, 1, changed)
