"""Explicit quit decisions and live ownership; all targets are synthetic/files."""
import contextlib
import copy
import io
import os
import signal
import time
import unittest
from unittest import mock

import subprocess
import sys
from disktest import command_builders
from disktest import command_runner
from disktest import control_state
from disktest import engine
from disktest import linux_discovery
from disktest import ownership_locks
from disktest import process_supervision
from disktest import runtime_errors
from disktest import simulation
from disktest import terminal_ui

from support.linux_probe import LinuxFixture
from support.worker_pty import PtySession
from support.host_model import disk, execution


class PendingDecisionTests(unittest.TestCase):
    def ask(self, answers, **kwargs):
        output = io.StringIO()
        ui = terminal_ui.UI("never", output)
        with mock.patch("builtins.input", side_effect=answers) as entered:
            value = ui.question("Continue with these changes", "no", ("yes", "no"),
                                quit_on_no=True, **kwargs)
        return value, [call.args[0] for call in entered.call_args_list], output.getvalue()

    def test_repeated_enter_neither_approves_nor_quits(self):
        value, prompts, _ = self.ask(["", "", "", "", "no", "no", "yes"])
        self.assertEqual(value, "yes")
        self.assertEqual(len(prompts), 7)
        self.assertTrue(all(prompts[i].startswith("Continue with these changes") for i in (0, 2, 4, 6)))
        self.assertTrue(all(prompts[i] == "Quit this run? [No]: " for i in (1, 3, 5)))

    def test_no_returns_only_after_explicit_yes_to_quit(self):
        value, prompts, _ = self.ask(["no", "yes"])
        self.assertEqual(value, "no")
        self.assertEqual(len(prompts), 2)
        self.assertTrue(prompts[-1].startswith("Quit this run?"))

    def test_repeated_ctrl_c_keeps_quit_controls_open(self):
        value, prompts, output = self.ask([KeyboardInterrupt(), KeyboardInterrupt(),
                                          KeyboardInterrupt(), "", "yes"])
        self.assertEqual(value, "yes")
        self.assertEqual(len(prompts), 5)
        self.assertEqual(prompts[1:4], ["Quit this run? [No]: "] * 3)
        self.assertIn("Still paused", output)
        self.assertIn("no work starts", output)

    def test_ctrl_c_cannot_accept_a_yes_default_on_return(self):
        ui = terminal_ui.UI("never", io.StringIO())
        with mock.patch("builtins.input", side_effect=[KeyboardInterrupt(), "", "no"]) as entered:
            self.assertEqual(ui.question("Keep this setting", "yes", ("yes", "no")), "no")
        self.assertEqual(entered.call_count, 3)

    def test_quit_aliases_still_require_explicit_yes(self):
        for alias in ("q", "quit", "stop", "exit"):
            with self.subTest(alias=alias):
                ui = terminal_ui.UI("never", io.StringIO())
                with mock.patch("builtins.input", side_effect=[alias, alias, "yes"]) as entered, \
                        self.assertRaisesRegex(runtime_errors.Cancelled, "confirmed quit"):
                    ui.question("Continue", "no", ("yes", "no"))
                self.assertEqual(entered.call_count, 3)

    def test_eof_and_termination_do_not_wait_for_an_unanswerable_confirmation(self):
        for error in (EOFError(), runtime_errors.TerminationRequested("SIGTERM requested an orderly stop", signal.SIGTERM)):
            with self.subTest(error=error):
                ui = terminal_ui.UI("never", io.StringIO())
                with mock.patch("builtins.input", side_effect=error) as entered, self.assertRaises(runtime_errors.SessionStopped):
                    ui.question("Continue", "no", ("yes", "no"), quit_on_no=True)
                self.assertEqual(entered.call_count, 1)

    def test_queued_interrupt_is_consumed_before_the_pending_question(self):
        with mock.patch.object(control_state, "CONTROL_MAILBOX", control_state.ControlMailbox()):
            control_state.CONTROL_MAILBOX.request_pause()
            value, prompts, _ = self.ask(["", "yes"])
            self.assertFalse(control_state.CONTROL_MAILBOX.pause_pending)
        self.assertEqual(value, "yes")
        self.assertTrue(prompts[0].startswith("Quit this run?"))
        self.assertTrue(prompts[1].startswith("Continue with these changes"))

    def test_real_sigint_during_input_uses_controls_and_restores_prior_handler(self):
        previous = signal.signal(signal.SIGINT, signal.SIG_IGN)
        calls = []
        def answer(prompt):
            calls.append(prompt)
            self.assertIs(signal.getsignal(signal.SIGINT), signal.default_int_handler)
            if len(calls) == 1:
                os.kill(os.getpid(), signal.SIGINT)
                self.fail("SIGINT did not interrupt input")
            return "no" if len(calls) == 2 else "yes"
        try:
            ui = terminal_ui.UI("never", io.StringIO())
            with mock.patch("builtins.input", side_effect=answer):
                self.assertEqual(ui.question("Continue", "no", ("yes", "no")), "yes")
            self.assertEqual(signal.getsignal(signal.SIGINT), signal.SIG_IGN)
        finally:
            signal.signal(signal.SIGINT, previous)
        self.assertEqual(len(calls), 3)
        self.assertTrue(calls[1].startswith("Quit this run?"))

    def test_interrupt_during_prompt_recording_does_not_apply_the_answer(self):
        ui = terminal_ui.UI("never", io.StringIO())
        writes = []
        original = ui.event
        def record(kind, payload=None, *args, **kwargs):
            if kind == "message" and payload and "dialogue" in payload:
                writes.append(payload["dialogue"])
                if len(writes) == 1:
                    control_state.CONTROL_MAILBOX.request_pause()
            return original(kind, payload, *args, **kwargs)
        with mock.patch.object(control_state, "CONTROL_MAILBOX", control_state.ControlMailbox()), \
                mock.patch.object(ui, "event", side_effect=record), \
                mock.patch("builtins.input", side_effect=["yes", "no", "yes"]) as entered:
            self.assertEqual(ui.question("Continue", "no", ("yes", "no"), quit_on_no=True), "yes")
        self.assertEqual(entered.call_count, 3)
        self.assertTrue(entered.call_args_list[1].args[0].startswith("Quit this run?"))


class CompletedBoundaryTests(unittest.TestCase):
    def test_quiet_step_shows_the_stage_and_back_preview_then_restores_silence(self):
        ex, runner, _ = execution()
        ex.ui.output = "none"
        ex.ui.silent_control_stream = io.StringIO()
        with mock.patch.object(ex.ui, "pause", side_effect=[runtime_errors.Back(), None]), \
                mock.patch.object(ex, "gate", return_value=ex.device):
            ex.boundary("baseline")
        text = ex.ui.silent_control_stream.getvalue()
        self.assertIn("Stage complete", text)
        self.assertIn("baseline", text)
        self.assertIn("Minimum coverage: FULL", text)
        self.assertFalse(ex.ui.control_required)
        self.assertFalse(runner.history)

    def test_ctrl_c_and_declined_quit_return_to_enter_pause_then_revalidate(self):
        ex, runner, _probe = execution()
        ex.outcome.completed = ["baseline"]
        ex.outcome.read_bytes = 512
        with mock.patch("builtins.input", side_effect=[KeyboardInterrupt(), KeyboardInterrupt(), "", ""]), \
                mock.patch.object(ex, "gate", return_value=ex.device) as gate:
            ex.boundary("baseline")
        gate.assert_called_once_with()
        self.assertEqual(ex.outcome.completed, ["baseline"])
        self.assertEqual(ex.outcome.read_bytes, 512)
        self.assertEqual(runner.history, [])

    def test_confirmed_boundary_quit_does_not_revalidate_or_start_next_work(self):
        ex, runner, _probe = execution()
        ex.outcome.completed = ["baseline"]
        with mock.patch("builtins.input", side_effect=["q", "yes"]), \
                mock.patch.object(ex, "gate") as gate, self.assertRaises(runtime_errors.Cancelled):
            ex.boundary("baseline")
        gate.assert_not_called()
        self.assertEqual(ex.outcome.completed, ["baseline"])
        self.assertEqual(runner.history, [])

    def test_resume_at_completed_boundary_still_rejects_changed_identity(self):
        ex, runner, _probe = execution()
        with mock.patch("builtins.input", side_effect=[KeyboardInterrupt(), "no", ""]), \
                mock.patch.object(ex, "gate", side_effect=runtime_errors.CheckError("Target identity changed")), \
                self.assertRaisesRegex(runtime_errors.CheckError, "identity changed"):
            ex.boundary("baseline")
        self.assertEqual(runner.history, [])


class ConfirmedQuitPropagationTests(unittest.TestCase):
    def test_confirmed_quit_blocks_new_native_and_simulated_commands(self):
        for runner in (command_runner.Runner(terminal_ui.UI("never", io.StringIO())),
                       simulation.SimRunner("sata-hdd", terminal_ui.UI("never", io.StringIO()))):
            with self.subTest(simulated=runner.simulated):
                runner.quit_confirmed = True
                with mock.patch.object(subprocess, "Popen") as launch, \
                        mock.patch.object(runner, "command_started") as started, \
                        self.assertRaises(runtime_errors.OperatorQuit):
                    runner.run(["lsblk", "--help"])
                launch.assert_not_called()
                started.assert_not_called()
                self.assertEqual(runner.history, [])

    def test_confirmed_quit_still_allows_required_local_finalization(self):
        runner = command_runner.Runner(terminal_ui.UI("never", io.StringIO()))
        runner.quit_confirmed = True
        finalize = mock.Mock(return_value="synchronized")
        with mock.patch.object(process_supervision, "supervised_io", side_effect=lambda label, callback, **kwargs: callback()) as supervise:
            self.assertEqual(runner.local_io("Finalize evidence", finalize), "synchronized")
        finalize.assert_called_once_with()
        supervise.assert_called_once()
        self.assertTrue(runner.quit_confirmed)

    def test_terminal_stop_blocks_new_launches_but_preserves_local_finalization(self):
        for runner in (command_runner.Runner(terminal_ui.UI("never", io.StringIO())),
                       simulation.SimRunner("sata-hdd", terminal_ui.UI("never", io.StringIO()))):
            with self.subTest(simulated=runner.simulated):
                runner.stop_reason = "SIGTERM requested an orderly stop"
                with mock.patch.object(subprocess, "Popen") as launch, self.assertRaisesRegex(runtime_errors.SessionStopped, "SIGTERM"):
                    runner.run(["lsblk", "--help"])
                launch.assert_not_called()
                with mock.patch.object(process_supervision, "supervised_io", side_effect=lambda label, callback, **kwargs: callback()):
                    self.assertEqual(runner.local_io("Finalize evidence", lambda: "synchronized"), "synchronized")
                self.assertEqual(runner.history, [])

    def test_local_supervisor_termination_latches_the_stop_after_reaping(self):
        runner = command_runner.Runner(terminal_ui.UI("never", io.StringIO()), heartbeat=0.1)
        parent = os.getpid()
        def terminated_observation():
            os.kill(parent, signal.SIGTERM)
            time.sleep(5)
            return "unconfirmed"
        with self.assertRaisesRegex(runtime_errors.SessionStopped, "SIGTERM"):
            runner.local_io("Disposable observation", terminated_observation)
        self.assertIn("SIGTERM", runner.stop_reason)
        with mock.patch.object(subprocess, "Popen") as launch, self.assertRaises(runtime_errors.SessionStopped):
            runner.run(["lsblk", "--help"])
        launch.assert_not_called()
        self.assertEqual(runner.local_io("Finalize evidence", lambda: "synchronized"), "synchronized")

    def test_termination_skips_optional_investigation_without_changing_ordinary_cancellation(self):
        cases = ((runtime_errors.SessionStopped("Input ended"), "", False),
                 (runtime_errors.TerminationRequested("SIGHUP requested an orderly stop", signal.SIGHUP), "", False),
                 (runtime_errors.Cancelled("Native command interrupted"), "SIGTERM requested an orderly stop", False),
                 (runtime_errors.Cancelled("Self-test deadline reached without proven completion"), "", True))
        for error, stop_reason, investigate_expected in cases:
            with self.subTest(error=error, terminal=stop_reason):
                ex, runner, _probe = execution()
                runner.stop_reason = stop_reason
                with mock.patch.object(ex, "preflight", side_effect=error), \
                        mock.patch.object(ex, "investigate") as investigate:
                    outcome = ex.execute()
                self.assertEqual(investigate.called, investigate_expected)
                self.assertFalse(outcome.verdict.startswith("PASS"))
                self.assertEqual(outcome.completed, [])
                self.assertEqual(runner.history, [])
                self.assertIn(stop_reason or str(error), outcome.failures)

    def test_discovery_does_not_continue_after_confirmed_native_quit(self):
        for interrupted_tool in ("lsblk", "wipefs", "smartctl"):
            with self.subTest(tool=interrupted_tool), LinuxFixture() as fixture:
                original = fixture.runner.run
                fixture.runner.quit_confirmed = False
                commands_after_quit = []
                def stopped(argv, **kwargs):
                    if fixture.runner.quit_confirmed:
                        # Reuse the real entry guard before the fixture backend;
                        # no command may reach the backend after confirmation.
                        return command_runner.Runner.run(fixture.runner, argv, **kwargs)
                    result = original(argv, **kwargs)
                    if argv[0] == interrupted_tool:
                        fixture.runner.quit_confirmed = True
                        result.returncode, result.interrupted = 130, True
                        commands_after_quit.append(len(fixture.runner.history))
                    return result
                fixture.runner.run = stopped
                with self.assertRaises(runtime_errors.OperatorQuit):
                    fixture.probe.discover("sdz", verbose=False)
                self.assertEqual(commands_after_quit, [len(fixture.runner.history)])
                self.assertEqual(fixture.runner.history[-1][0], interrupted_tool)

    def test_discovery_surfaces_quit_even_when_backend_returns_or_relabels_it(self):
        for failure in (None, runtime_errors.CheckError("Inventory incomplete")):
            with self.subTest(failure=failure):
                runner = command_runner.Runner(terminal_ui.UI("never", io.StringIO()))
                probe = linux_discovery.Probe(runner)
                def discover(*args, **kwargs):
                    runner.quit_confirmed = True
                    if failure is not None:
                        raise failure
                    return disk()
                with mock.patch.object(probe, "_discover", side_effect=discover), \
                        self.assertRaises(runtime_errors.OperatorQuit):
                    probe.discover("sdz", verbose=False)

    def test_main_does_not_offer_retry_after_a_swallowed_native_quit(self):
        for failure in (None, runtime_errors.CheckError("Inventory incomplete")):
            with self.subTest(failure=failure):
                output = io.StringIO()
                def discover(probe, *args, **kwargs):
                    probe.runner.quit_confirmed = True
                    if failure is not None:
                        raise failure
                    return probe.runner.device
                with mock.patch.object(simulation.SimProbe, "discover", discover), \
                        mock.patch.object(sys.stdin, "isatty", return_value=True), \
                        mock.patch("builtins.input", side_effect=["1"]) as entered, \
                        contextlib.redirect_stdout(output):
                    code = engine.main(["--simulate", "sata-hdd", "--interactive", "--no-log", "--color", "never"])
                self.assertEqual(code, 130)
                self.assertEqual(entered.call_count, 1)
                self.assertNotIn("Select the device again", output.getvalue())
                self.assertIn("Operator confirmed quit", output.getvalue())
                self.assertIn("No qualification stage started", output.getvalue())


class CoolingAndRetryDecisionTests(unittest.TestCase):
    def hot_execution(self):
        device = disk()
        device.health["temperature"] = 65
        ex, runner, probe = execution(device=device, max_temperature=55, recovery="ask")
        runner.interactive = True
        return ex, runner, probe

    def test_repeated_enter_at_cooling_does_not_quit_or_start_a_poll(self):
        ex, runner, probe = self.hot_execution()
        ready = copy.deepcopy(ex.device)
        ready.health["temperature"] = 40
        with mock.patch.object(probe, "revalidate", side_effect=lambda _: probe.capture_device(ready)) as revalidate:
            answers = iter(["", "", "", "", "yes"])
            def answer(prompt):
                revalidate.assert_not_called()
                return next(answers)
            with mock.patch("builtins.input", side_effect=answer) as entered:
                self.assertIs(ex.temperature_ready(ex.device), ready)
        prompts = [call.args[0] for call in entered.call_args_list]
        self.assertTrue(all(prompts[i] == "Wait for cooling before this step [No]: " for i in (0, 2, 4)))
        self.assertTrue(all(prompts[i].startswith("Quit this run?") for i in (1, 3)))
        revalidate.assert_called_once()
        self.assertEqual(runner.history, [command_builders.smart_command(ex.device)])
        self.assertFalse(ex.outcome.thermal_fault)
        self.assertEqual(ex.outcome.peak_temperature, 65)

    def test_confirmed_cooling_quit_preserves_temperature_fault_without_polling(self):
        for answer in ("no", "q"):
            with self.subTest(answer=answer):
                ex, runner, probe = self.hot_execution()
                with mock.patch("builtins.input", side_effect=[answer, "yes"]), \
                        mock.patch.object(probe, "revalidate") as revalidate, \
                        self.assertRaises(runtime_errors.OperatorQuit):
                    ex.temperature_ready(ex.device)
                revalidate.assert_not_called()
                self.assertTrue(ex.outcome.thermal_fault)
                self.assertTrue(ex._temperature_stopped)
                self.assertEqual(ex.outcome.peak_temperature, 65)
                self.assertEqual(runner.history, [])

    def test_repeated_enter_at_retry_returns_until_quit_is_explicit(self):
        output = io.StringIO()
        with mock.patch.object(simulation.SimProbe, "discover", side_effect=runtime_errors.CheckError("Synthetic discovery fault")) as discover, \
                mock.patch.object(sys.stdin, "isatty", return_value=True), \
                mock.patch("builtins.input", side_effect=["1", "", "", "", "", "no", "yes"]) as entered, \
                contextlib.redirect_stdout(output):
            code = engine.main(["--simulate", "sata-hdd", "--interactive", "--no-log", "--color", "never"])
        prompts = [call.args[0] for call in entered.call_args_list]
        self.assertEqual(code, 130)
        discover.assert_called_once()
        self.assertTrue(all(prompts[i] == "Select the device again [No]: " for i in (1, 3, 5)))
        self.assertTrue(all(prompts[i].startswith("Quit this run?") for i in (2, 4, 6)))
        self.assertIn("Operator confirmed quit", output.getvalue())
        self.assertIn("Synthetic discovery fault", output.getvalue())


class IdleWaitSignalTests(unittest.TestCase):
    def waiting_case(self, kind):
        device = disk(selftest_supported=True)
        device.health["temperature"] = 65 if kind == "cooling" else 30
        ex, runner, probe = execution(device=device, max_temperature=55, poll_seconds=120)
        probe.smart_object["temperature"] = {"current": device.health["temperature"]}
        # All commands still use ModelRunner; only the idle waiting branch is
        # enabled. No native utility, device open or host inventory is possible.
        runner.simulated = False
        runner.pause_point = mock.Mock(side_effect=runtime_errors.OperatorQuit("Confirmed quit while waiting"))
        ex.watch_target = mock.Mock()
        ex.gate = mock.Mock(return_value=device)
        ex.checked_smart = mock.Mock(side_effect=lambda: probe.capture_smart(probe.smart_object)[0])
        if kind == "cooling":
            return ex, runner, lambda: ex.temperature_ready(device), False
        if kind == "existing":
            device.selftest_active = True
            probe.smart_object["ata_smart_data"]["self_test"]["status"]["value"] = 0xF0
            return ex, runner, ex.wait_existing_selftest, True
        return ex, runner, lambda: ex.run_selftest("short"), True

    def test_deferred_sigint_reaches_controls_within_a_quarter_second_wait(self):
        for kind in ("cooling", "existing", "new-selftest"):
            with self.subTest(wait=kind):
                ex, runner, wait, autonomous = self.waiting_case(kind)
                delays = []
                def interrupt(delay):
                    delays.append(delay)
                    os.kill(os.getpid(), signal.SIGINT)
                with mock.patch.object(sys.stdin, "isatty", return_value=True), \
                        mock.patch.object(time, "sleep", side_effect=interrupt), \
                        mock.patch.object(engine, "_main", side_effect=lambda argv: wait()), \
                        contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(engine.main([]), 130)
                self.assertEqual(len(delays), 1)
                self.assertGreater(delays[0], 0)
                self.assertLessEqual(delays[0], 0.25)
                runner.pause_point.assert_called_once()
                self.assertEqual(runner.pause_point.call_args.kwargs, {"autonomous": autonomous})
                self.assertFalse(control_state.CONTROL_MAILBOX.pause_pending)

    def test_termination_in_each_idle_wait_never_opens_resumable_controls(self):
        for kind in ("cooling", "existing", "new-selftest"):
            for stop_signal in (signal.SIGTERM, signal.SIGHUP):
                with self.subTest(wait=kind, signal=signal.Signals(stop_signal).name):
                    ex, runner, wait, _autonomous = self.waiting_case(kind)
                    output = io.StringIO()
                    def terminate(delay):
                        os.kill(os.getpid(), stop_signal)
                    with mock.patch.object(sys.stdin, "isatty", return_value=True), \
                            mock.patch.object(time, "sleep", side_effect=terminate), \
                            mock.patch.object(engine, "_main", side_effect=lambda argv: wait()), \
                            contextlib.redirect_stdout(output):
                        self.assertEqual(engine.main([]), 130)
                    runner.pause_point.assert_not_called()
                    self.assertIn(signal.Signals(stop_signal).name, output.getvalue())
                    self.assertIn("autonomous hardware work may still be active", " ".join(output.getvalue().split()))


class LiveInterruptControlsTests(unittest.TestCase):
    def session(self, **kwargs):
        session = PtySession(self, **kwargs)
        self.addCleanup(session.close)
        return session

    def wait_count(self, session, text, count):
        deadline = time.monotonic() + 5
        other = {'Resume this run': 'Quit this run?', 'Quit this run?': 'Resume this run'}.get(text)
        def ready():
            # Keyboard focus/state redraw may repeat a label within one
            # prompt. A response belongs to the newest semantic context.
            return session.text.count(text) >= count and (other is None or session.text.rfind(text) > session.text.rfind(other))
        while not ready() and time.monotonic() < deadline:
            session.drain(.05)
        self.assertTrue(ready(), session.text)

    def test_repeated_enter_and_ctrl_c_hold_same_worker_and_ownership(self):
        session = self.session(duration=1.3, lock=True)
        pid = session.ready()
        session.interrupt()
        session.wait("Worker state: paused")
        before = session.counter.read_text()
        session.answer("")
        session.wait("Quit this run?")
        session.interrupt()
        session.wait("Quit this run?", after="Still paused.")
        self.wait_count(session, "Quit this run?", 2)
        session.answer("")
        self.wait_count(session, "Resume this run", 2)
        session.answer("")
        self.wait_count(session, "Quit this run?", 3)
        session.answer("no")
        self.wait_count(session, "Resume this run", 3)
        self.assertEqual(session.counter.read_text(), before)
        self.assertNotIn("Cancel requested", session.text)
        self.assertNotIn("Resuming the same worker", session.text)
        with self.assertRaises(runtime_errors.CheckError):
            ownership_locks.Ownership("fixture", str(session.path / "locks"), require_root=False).acquire()
        session.answer("yes")
        result = session.result()
        self.assertEqual(result["returncode"], 0)
        self.assertFalse(result["interrupted"])
        self.assertIn("WORKER_DONE %s" % pid, result["stdout"])
        self.assertIn("RESUME_CHECK_OK", session.text)

    def test_quit_requires_yes_then_reaps_before_returning(self):
        setup = ("finished=r.command_finished\ndef completed(result,provenance):\n"
                 " result=finished(result,provenance)\n"
                 " print('QUIT_CONFIRMED',r.quit_confirmed,flush=True)\n return result\n"
                 "r.command_finished=completed")
        session = self.session(duration=15, lock=True, setup=setup)
        pid = session.ready()
        session.interrupt()
        session.wait("Worker state: paused")
        session.answer("stop")
        session.wait("Quit this run?")
        session.interrupt()
        session.wait("Quit this run?", after="Still paused.")
        self.assertNotIn("Cancel requested", session.text)
        session.answer("yes")
        result = session.result()
        self.assertTrue(result["interrupted"])
        self.assertFalse(result["skipped"])
        self.assertFalse(process_supervision.owned_group_states(pid))
        self.assertNotIn("WORKER_DONE", result["stdout"])
        self.assertIn("QUIT_CONFIRMED True", session.text)
        self.assertTrue(result["provenance"]["finished_utc"])

    def test_native_termination_reaps_preserves_result_and_blocks_later_commands(self):
        setup = ("finished=r.command_finished\ndef completed(result,provenance):\n"
                 " result=finished(result,provenance)\n r.command_finished=finished\n"
                 " print('STOP_REASON',r.stop_reason,flush=True)\n"
                 " try: r.run([sys.executable,'-c',\"print('UNEXPECTED_FOLLOWUP')\"])\n"
                 " except d.SessionStopped as error: print('POST_STOP_BLOCKED',error,flush=True)\n"
                 " return result\nr.command_finished=completed")
        for stop_signal in (signal.SIGTERM, signal.SIGHUP):
            with self.subTest(signal=signal.Signals(stop_signal).name):
                session = self.session(duration=15, lock=True, setup=setup)
                pid = session.ready()
                os.kill(session.pid, stop_signal)
                result = session.result()
                self.assertTrue(result["interrupted"])
                self.assertFalse(result["skipped"])
                self.assertFalse(process_supervision.owned_group_states(pid))
                self.assertTrue(result["provenance"]["finished_utc"])
                self.assertIn("POST_STOP_BLOCKED " + signal.Signals(stop_signal).name, session.text)
                self.assertNotIn("UNEXPECTED_FOLLOWUP", session.text)

    def test_new_interrupt_during_resume_check_keeps_worker_paused(self):
        setup = ("import os,signal\nchecks=[0]\ndef recheck():\n checks[0]+=1\n"
                 " print('RESUME_RECHECK',checks[0],flush=True)\n"
                 " if checks[0]==1: os.kill(os.getpid(),signal.SIGINT)\n"
                 "r.resume_check=recheck")
        session = self.session(duration=1.3, setup=setup)
        session.ready()
        session.interrupt()
        session.wait("Worker state: paused")
        before = session.counter.read_text()
        session.answer("yes")
        session.wait("RESUME_RECHECK 1")
        session.wait("Resume this run", after="Still paused.")
        self.assertNotIn("Resuming the same worker", session.text)
        self.assertEqual(session.counter.read_text(), before)
        session.answer("yes")
        self.assertFalse(session.result()["interrupted"])
        self.assertIn("RESUME_RECHECK 2", session.text)

    def test_boundary_worker_finishes_and_output_drains_during_quit_confirmation(self):
        setup = "import threading\nthreading.Thread(target=lambda: (time.sleep(.2), print('LATE_OUTPUT '+ 'x'*200000,flush=True)),daemon=True).start()"
        session = self.session(mode="boundary", duration=.6, worker_setup=setup)
        session.ready()
        session.interrupt()
        session.wait("Resume this run")
        session.answer("no")
        session.wait("Quit this run?")
        session.wait("Worker state: completed")
        self.assertNotIn("FINAL_RESULT", session.text)
        session.answer("no")
        self.wait_count(session, "Resume this run", 2)
        session.answer("yes")
        result = session.result()
        self.assertEqual(result["returncode"], 0)
        self.assertFalse(result["interrupted"])
        self.assertIn("LATE_OUTPUT " + "x" * 200000, result["stdout"])

    def test_firmware_wait_keeps_no_default_and_does_not_claim_hardware_pause(self):
        session = self.session(point=True)
        session.wait("Firmware activity continues.")
        session.wait("Resume this run")
        session.answer("")
        session.wait("Quit this run?")
        session.interrupt()
        session.wait("Quit this run?", after="Control remains open; refreshing observed status.")
        session.answer("")
        self.wait_count(session, "Resume this run", 2)
        self.assertNotIn("POINT_RESULT", session.text)
        session.answer("yes")
        session.wait("POINT_RESULT")
        self.assertIn("RESUME_CHECK_OK", session.text)
        self.assertNotIn("Worker state: paused", session.text)


if __name__ == "__main__":
    unittest.main()
