"""Sanitized overnight-worker regressions. No physical endpoint is opened."""
import contextlib
import io
import os
import signal
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from disktest import (command_builders, command_runner, constants, models,
                           process_supervision, runtime_errors, storage_state, terminal_ui)
from support.target_tree import TargetTree, block_record, synthetic_path_stats


def opener(tree, pid=41001, flags="02104000"):
    process = tree.process(pid)
    descriptor = process / "fd" / "15"
    descriptor.symlink_to("/dev/SYNTHETIC")
    (process / "exe").symlink_to("/usr/bin/synthetic-observer")
    tree.put(process / "stat", ("%s (synthetic) S 1 %s %s " % (pid, pid, pid)) + "0 " * 15 + "1188 0 0\n")
    if flags is not None:
        tree.put(process / "fdinfo/15", "flags:\t" + flags + "\n")
    return descriptor


class ReaderClassification(unittest.TestCase):
    def setUp(self):
        self.tree = TargetTree()
        self.addCleanup(self.tree.close)

    def test_access_modes_and_unknown_only_verified_readers_wait(self):
        for flags in ("02104000", "02104001", "02104002", "010000000", None, "xyz"):
            with self.subTest(flags=flags):
                tree = TargetTree()
                try:
                    desc = opener(tree, flags=flags)
                    with synthetic_path_stats({str(desc): block_record()}):
                        with self.assertRaises(runtime_errors.TargetStateStop) as caught:
                            tree.observe()
                    self.assertEqual(isinstance(caught.exception, runtime_errors.ReaderContention), flags == "02104000")
                finally:
                    tree.close()

    def test_second_writer_and_child_and_mount_have_priority(self):
        first = opener(self.tree)
        second = opener(self.tree, 41002, "02104002")
        with synthetic_path_stats({str(first): block_record(), str(second): block_record()}):
            with self.assertRaises(runtime_errors.TargetStateStop) as caught:
                self.tree.observe()
        self.assertNotIsInstance(caught.exception, runtime_errors.ReaderContention)
        self.assertEqual(len(caught.exception.stop_details["consumers"]), 2)
        second.unlink()
        self.tree.child()
        with synthetic_path_stats({str(first): block_record("240:1")}):
            with self.assertRaises(runtime_errors.TargetStateStop) as caught:
                self.tree.observe()
        self.assertNotIsInstance(caught.exception, runtime_errors.ReaderContention)
        self.tree.put(self.tree.proc / "41001/mountinfo", self.tree.mount("240:0"))
        with synthetic_path_stats({str(first): block_record()}):
            with self.assertRaisesRegex(runtime_errors.TargetStateStop, "mounted"):
                self.tree.observe()

    def test_reader_classification_crosses_real_local_observer_boundary(self):
        desc = opener(self.tree)
        runner = command_runner.Runner(terminal_ui.UI("never", io.StringIO()))
        def observe():
            with synthetic_path_stats({str(desc): block_record()}):
                return self.tree.observe()
        with self.assertRaises(runtime_errors.ReaderContention) as caught:
            runner.local_io("Synthetic consumer inventory", observe, timeout=3)
        self.assertEqual(caught.exception.stop_details["fd_flags_octal"], "02104000")
        self.assertTrue(caught.exception.stop_details["descriptor_stable"])
        self.assertIsNone(runner.internal_actor)


class ReaderBudget(unittest.TestCase):
    def test_clear_requires_two_consecutive_snapshots_and_does_not_retry_mutation(self):
        conflict = runtime_errors.ReaderContention("synthetic reader", {"pid": 41001})
        states = iter(({}, conflict, {}, {}))
        calls = []
        def observe():
            item = next(states)
            calls.append(item)
            if isinstance(item, Exception):
                raise item
            return item
        budget = storage_state.ReaderWaitBudget(per_event=1.0, total=1.0, interval=0.001)
        notices = []
        budget.resolve(conflict, observe, lambda *args: notices.append(args[0]), lambda: None)
        self.assertEqual(len(calls), 4)
        self.assertEqual(notices, ["waiting", "cleared"])
        self.assertGreater(budget.used, 0)

    def test_persistent_or_new_unsafe_state_cannot_clear(self):
        conflict = runtime_errors.ReaderContention("synthetic reader", {})
        for problem in (conflict, runtime_errors.TargetStateStop("identity-changed", "new target")):
            with self.subTest(problem=problem):
                budget = storage_state.ReaderWaitBudget(per_event=.01, total=.01, interval=.002)
                # A busy host can sleep past the 10 ms budget without
                # observing the changed identity. Exercise both causes exactly.
                elapsed = [0.0]
                def advance(seconds):
                    elapsed[0] += seconds
                observe = mock.Mock(side_effect=problem)
                with mock.patch.object(storage_state, "time") as clock:
                    clock.monotonic.side_effect = lambda: elapsed[0]
                    clock.sleep.side_effect = advance
                    with self.assertRaises(runtime_errors.TargetStateStop) as caught:
                        budget.resolve(conflict, observe, lambda *args: None, lambda: None)
                self.assertEqual(caught.exception.stop_kind, problem.stop_kind)
                self.assertEqual(observe.call_count, 4 if problem is conflict else 1)
                self.assertAlmostEqual(budget.used, .01 if problem is conflict else .002)
        with self.assertRaises(runtime_errors.ReaderContention):
            storage_state.ReaderWaitBudget().resolve(runtime_errors.ReaderContention("gone", {"settled_boundary_only": True}),
                lambda: self.fail("must not resume live unknown"), lambda *args: None, lambda: None, settled=False)


class NativeSettlement(unittest.TestCase):
    def trial(self, late=True, hard=False):
        # Actual GNU dd against a disposable REGULAR FILE, with an exact 4 MiB
        # range and a nonzero guard prefix. The target observer is synthetic.
        tree = TargetTree()
        self.addCleanup(tree.close)
        path = tree.root / "disposable.bin"
        length = 4 * constants.MIB
        path.write_bytes(b"X" * (2 * length))
        desc = opener(tree, flags="02104002" if hard else "02104000")
        runner = command_runner.Runner(terminal_ui.UI("never", io.StringIO()))
        runner.pause_mode = "worker"
        runner.tick_interval = 0.0
        waits, calls = [], []
        def observe():
            records = {str(desc): block_record()} if desc.exists() or desc.is_symlink() else {}
            with synthetic_path_stats(records):
                return runner.local_io("Synthetic target observation", tree.observe, timeout=3, allow_active=True)
        def tick():
            calls.append(1)
            if len(calls) != 1:
                return
            if late:
                exit = os.waitid(os.P_PID, runner.active_pid, os.WEXITED | os.WNOWAIT)
                self.assertEqual(exit.si_status, 0)
                self.assertEqual(exit.si_code, os.CLD_EXITED)
            observe()
        def clear(cause):
            waits.append(runner.state)
            if not late:
                states = process_supervision.owned_group_states(runner.active_pid)
                self.assertTrue(states and all(state in ("T", "t") for state in states), states)
            desc.unlink()
            storage_state.ReaderWaitBudget(per_event=5, total=5, interval=.001).resolve(
                cause, observe, lambda *args: None, lambda: None, settled=late)
        runner.tick_check, runner.reader_clear_check = tick, clear
        # Stop before exec so the scheduler cannot let the tiny write exit
        # before we observe suspension. Exec retains the PID, group and file
        # descriptor while launching the exact real dd after the supervisor resumes it.
        real_popen = subprocess.Popen
        def spawn(native_argv, **kwargs):
            stop_before_exec = "import os, signal, sys; os.kill(os.getpid(), signal.SIGSTOP); os.execv(sys.argv[1], sys.argv[1:])"
            proc = real_popen([sys.executable, "-I", "-S", "-B", "-c", stop_before_exec, *native_argv], **kwargs)
            try:
                # Python 3.8 lacks os.CLD_STOPPED. Consuming a stop event
                # leaves the actual child and its later exit with Popen.
                pid, status = os.waitpid(proc.pid, os.WUNTRACED)
                self.assertEqual(pid, proc.pid)
                self.assertTrue(os.WIFSTOPPED(status), "Fixture worker did not stop before exec")
                self.assertEqual(os.WSTOPSIG(status), signal.SIGSTOP)
            except BaseException:
                proc.kill()
                proc.communicate(timeout=3)
                raise
            return proc
        with path.open("r+b") as descriptor:
            self.assertTrue(stat.S_ISREG(os.fstat(descriptor.fileno()).st_mode))
            runner.pass_fds.append(descriptor.fileno())
            argv = command_builders.zero_range_command(tree.device, "/proc/self/fd/%d" % descriptor.fileno(), length, length)
            with contextlib.redirect_stderr(io.StringIO()):
                with (contextlib.nullcontext() if late else mock.patch.object(subprocess, "Popen", side_effect=spawn)):
                    if hard:
                        with self.assertRaises(runtime_errors.TargetStateStop) as caught:
                            runner.run(argv, timeout=10)
                        result = caught.exception.command_result
                    else:
                        result = runner.run(argv, timeout=10)
        self.assertIsNone(runner.active)
        self.assertEqual(sum(a == argv for a in runner.history), 1)
        self.assertEqual(len(runner._terminal_observations), 1)
        if hard:
            self.assertTrue(result.interrupted)
            self.assertTrue(runner.blocked_reason)
            self.assertFalse(waits)
        else:
            self.assertEqual(result.returncode, 0)
            self.assertFalse(result.interrupted)
            self.assertFalse(runner.blocked_reason)
            self.assertTrue(runner.observation_record(result)["complete"])
            self.assertEqual(waits, ["completed" if late else "paused"])
            self.assertEqual(path.read_bytes(), b"X" * length + b"\0" * length)

    def test_successful_last_write_is_never_interrupted_by_cleared_reader(self):
        self.trial()

    def test_confirmed_suspended_data_worker_resumes_without_relaunch(self):
        self.trial(late=False)

    def test_successful_native_exit_cannot_override_a_foreign_writer(self):
        self.trial(hard=True)


class ExtentCompletion(unittest.TestCase):
    def test_pure_temporary_host_barrier_repeat_never_repeat_payload(self):
        from disktest import simulation, surface_recovery
        from support.workflow import session
        class BusyBarrier(simulation.SimRunner):
            failed = False
            def _run(inner, argv, **kwargs):
                if inner.bulk_written and not inner.failed and argv[:2] == ["blockdev", "--flushbufs"]:
                    inner.failed = True
                    inner.history.append(list(argv))
                    provenance = inner.command_started(argv)
                    inner.dispatch_entered(argv, provenance.command_id)
                    result = models.CommandResult(argv, 1, stderr="blockdev: ioctl error on BLKFLSBUF: Device or resource busy\n", actor_state="terminated")
                    return inner.command_finished(result, provenance)
                return super()._run(argv, **kwargs)
        out, runner, output, exe = session("sas-hdd", runner_class=BusyBarrier)
        self.assertTrue(runner.failed, output)
        self.assertEqual(out.disposition, "pass", output[-5000:])
        ranges = [scope for argv in runner.history for scope in [surface_recovery.checked_extent(argv, exe.device.logical)]
                  if scope is not None and scope.mode == "zero"]
        self.assertEqual(len(ranges), 1)
        self.assertEqual(out.persisted_bytes, exe.device.size)
        self.assertTrue(any(row["route"] == "persistence-repeat" and row["state"] == "attempted" for row in out.recovery_events))

    def test_full_workshop_extent_shapes_and_remainder(self):
        from disktest import simulation, surface_recovery
        from support.workflow import session
        # Invented capacities with the exact field extent counts, no order IDs
        # or original serials. Every native command is synthetic.
        for extent_count in (466, 233, 18, 105, 56):
            with self.subTest(extents=extent_count):
                class Large(simulation.SimRunner):
                    def __init__(inner, scenario, ui):
                        super().__init__(scenario, ui)
                        inner.device.size = (extent_count - 1) * 16 * constants.GIB + 512
                        inner.device.block_geometry["size"] = inner.device.size
                scenario = "hpe-ssd" if extent_count == 56 else "sas-hdd"
                out, runner, output, exe = session(scenario, runner_class=Large)
                self.assertEqual(out.disposition, "pass", output[-4000:])
                mode = "read" if scenario == "hpe-ssd" else "zero"
                scopes = [scope for argv in runner.history for scope in [surface_recovery.checked_extent(argv, exe.device.logical)]
                          if scope is not None and scope.mode == mode]
                self.assertEqual(len(scopes), extent_count)
                self.assertEqual(sum(s.length for s in scopes), exe.device.size)
                self.assertEqual(scopes[-1].length, 512)
                self.assertEqual(out.read_bytes if mode == "read" else out.persisted_bytes, exe.device.size)
