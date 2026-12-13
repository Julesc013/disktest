"""Bounded presentation with complete evidence; all targets are synthetic."""
import contextlib
import copy
import io
import os
import shlex
import unittest
from unittest import mock

from journal_fixtures import events, messages, stream_bytes
import sys
from disktest_core import engine
from disktest_core import execution_flow
from disktest_core import models
from disktest_core import plan_model
from disktest_core import reporting
from disktest_core import result_model
from disktest_core import runtime_errors
from disktest_core import simulation
from disktest_core import terminal_ui
from disktest_core import text_formatting

from test_display_05 import MemoryLog, Terminal
import test_execution_05 as pipeline_fixture
from test_workflow import execution


class ReadableWidthTests(unittest.TestCase):
    def test_physical_widths_cap_formatted_text_and_keep_exact_command_in_log(self):
        command = "$ fio --filename=/SYNTHETIC-ONLY --size=1073741824 --verify=crc32c --verify_fatal=1 --exitall_on_error=1"
        identity = "SYNTHETIC-IDENTITY-" + "Z" * 110
        for physical in (32, 60, 80, 100, 160):
            for mode in ("normal", "verbose", "debug"):
                with self.subTest(physical=physical, mode=mode):
                    terminal, log = Terminal(physical, 50), MemoryLog()
                    try:
                        ui = terminal_ui.UI("never", terminal.stream, output=mode, progress="plain", log=log)
                        ui.section("A reviewed result for the selected drive")
                        ui.field("Identity", identity)
                        ui.say(command)
                        ui.result("Not qualified for release", "A required final health report is missing.",
                                  "Check smartctl access on this bench, then repeat discovery.")
                        output = terminal.read()
                    finally:
                        terminal.close()
                    self.assertEqual(ui.width, physical)
                    if mode == "debug":
                        output = messages(output)
                    command_rows = [row for row in output.splitlines() if "$ " in row]
                    self.assertEqual(len(command_rows), 1)
                    self.assertEqual(shlex.split(command_rows[0].split("$ ", 1)[1]),
                                     shlex.split(command[2:]))
                    if mode != "debug":
                        self.assertTrue(all(text_formatting.display_cells(row) <= physical
                                            for row in output.splitlines() if row not in command_rows and identity not in row))
                    self.assertIn(identity, "".join("".join(output.splitlines()).split()))
                    records = [text for _, text in log.rows if command in text]
                    self.assertEqual(len(records), 1)
                    self.assertEqual(records[0].count("\n"), 1)

    def test_resize_uses_available_space_without_widening_past_100(self):
        terminal = Terminal(160, 50)
        try:
            ui = terminal_ui.UI("never", terminal.stream, progress="plain")
            for physical in (160, 60, 80, 100, 32):
                terminal.resize(physical, 50)
                ui.field("Reason", "A captured result must remain readable when the terminal is resized. " * 3)
                output = terminal.read()
                self.assertEqual(ui.width, physical)
                self.assertTrue(all(text_formatting.display_cells(row) <= physical
                                    for row in output.splitlines()))
        finally:
            terminal.close()


class BoundedNativeTests(unittest.TestCase):
    def setUp(self):
        self.fixture = pipeline_fixture.RunnerEvidencePipelineTests(methodName="runTest")
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)

    def test_large_native_response_is_bounded_but_retains_late_fault_and_complete_log(self):
        body = "".join("Routine native row %s\n" % n for n in range(2000))
        body += "fatal: target cache synchronization failed with Input/output error\n"
        body += "".join("Additional native row %s\n" % n for n in range(2000))
        script = self.fixture.script("import sys\nsys.stdout.write(%r)\n" % body)
        runner, screen, log, path = self.fixture.pipeline()
        with mock.patch.dict(os.environ, {"COLUMNS": "80"}):
            result = runner.run([script])
        log.close()
        text = screen.getvalue()
        self.assertEqual(result.stdout, body)
        self.assertEqual(stream_bytes(path), body.encode())
        self.assertEqual(stream_bytes(path).count(b"fatal: target cache"), 1)
        self.assertIn("target cache synchronization failed", text)
        self.assertIn("Input/output error", text)
        self.assertIn("target cache synchronization failed", text)
        self.assertIn(b"fatal: target cache", stream_bytes(path))
        self.assertLessEqual(len(text.splitlines()), 34)  # 24 native rows plus explicit omissions/command/status
        self.assertTrue(all(text_formatting.display_cells(row) <= 240 for row in text.splitlines()))  # bounded logical lines; TTY wraps

    def test_absent_log_is_disclosed_without_hiding_critical_context(self):
        screen = io.StringIO()
        ui = terminal_ui.UI("never", screen)
        body = "\n".join(["error: ordinary failure %s" % n for n in range(30)] +
                         ["fatal: final target identity mismatch"])
        ui.native_report(body)
        text = " ".join(screen.getvalue().split())
        self.assertIn("fatal: final target identity mismatch", text)
        self.assertIn("Summary only", text)
        self.assertIn("Verbose", text)
        self.assertIn("Debug", text)
        self.assertLess(len(screen.getvalue().splitlines()), 20)

    def test_long_line_keeps_diagnostic_context_and_original_log(self):
        screen, log = io.StringIO(), MemoryLog()
        ui = terminal_ui.UI("never", screen, log=log)
        body = "x" * 5000 + " fatal: device identity mismatch " + "y" * 5000 + "\n"
        ui.native_report(body)
        self.assertIn("fatal: device identity mismatch", screen.getvalue())
        self.assertIn("line shortened", screen.getvalue())
        self.assertIn(body, "".join(text for _, text in log.rows))
        self.assertLess(len(screen.getvalue().splitlines()), 10)

    def test_full_native_mode_still_displays_complete_response(self):
        screen = io.StringIO()
        ui = terminal_ui.UI("never", screen, output="verbose")
        body = "".join("Native detail %s\n" % n for n in range(100))
        ui.native_report(body)
        self.assertEqual(screen.getvalue(), body)


class ActionableResultTests(unittest.TestCase):
    def guidance(self, scenario, disposition, reason, missing=()):
        runner = simulation.SimRunner(scenario, terminal_ui.UI("never", io.StringIO()))
        device = simulation.SimProbe(runner).discover(runner.device.path)
        config = models.Config()
        policy = plan_model.derive_policy(device, config)
        outcome = result_model.Outcome(disposition=disposition, limitations=[reason], required_missing=list(missing))
        original = copy.deepcopy(outcome)
        result = reporting.result_guidance(device, config, policy, outcome)
        self.assertEqual(outcome, original)
        return result

    def test_missing_health_names_the_problem_and_local_access_checks(self):
        title, why, action = self.guidance("diagnostic-gap", "error-incomplete",
                                          "Current overall health is unavailable", ("short",))
        self.assertEqual(title, "DISKTEST ERROR — Not qualified for release")
        self.assertIn("overall health is unavailable", why)
        self.assertIn("smartctl access", action)
        self.assertIn("controller passthrough", action)

    def test_native_format_handoff_names_sector_size_and_preserves_format(self):
        title, why, action = self.guidance("scsi-8k-native", "stop-diagnostics",
                                          "Native capacity has no ordinary Linux block route")
        self.assertEqual(title, "STOP — Testing needs a compatible system")
        self.assertTrue(why)
        self.assertIn("8192-byte", action)
        self.assertIn("preserve the current sector format", action)

    def test_locked_drive_names_the_owning_system_instead_of_generic_handoff(self):
        title, why, action = self.guidance("sed-locked", "stop-diagnostics",
                                          "ATA security is enabled and locked")
        self.assertEqual(title, "STOP — Testing needs a compatible system")
        self.assertIn("locked", why)
        self.assertIn("owning system's approved unlock process", action)
        self.assertIn("DiskTest does not unlock", action)

    def test_path_fault_retains_error_and_is_not_claimed_as_failed_media(self):
        title, why, action = self.guidance("sata-hdd", "error-connection",
                                          "Device cache synchronization failed: Input/output error")
        self.assertIn("connection needs attention", title)
        self.assertIn("Input/output error", why)
        self.assertIn("cable, power and controller", action)
        self.assertIn("does not identify failed media", action)

    def test_summary_uses_plain_final_card_and_logs_canonical_verdict(self):
        exe, _, _ = execution()
        log = MemoryLog()
        log.active = False
        exe.ui.log = log
        exe.outcome.verdict = "DISKTEST ERROR — INCOMPLETE"
        exe.outcome.disposition = "error-incomplete"
        exe.outcome.required_missing = ["read"]
        exe.outcome.failures = ["Final read stopped at the recorded target offset"]
        exe.summary()
        output = " ".join(exe.ui.stream.getvalue().split())
        self.assertIn("Not qualified for release", output)
        self.assertIn("Why: Final read stopped at the recorded target offset", output)
        self.assertIn("Next:", output)
        self.assertNotIn("FINAL CONCLUSION", output)
        self.assertNotIn("DISKTEST ERROR — INCOMPLETE", output)
        self.assertIn("Not qualified for release", "".join(text for _, text in log.rows))

    def test_complete_actionable_result_is_recorded_before_terminal_failure(self):
        class BrokenTerminal(io.StringIO):
            def write(self, value):
                raise OSError("synthetic hangup")
        log = MemoryLog()
        captured = []
        log.events.add_sink(captured.append)
        ui = terminal_ui.UI("never", BrokenTerminal(), log=log)
        with mock.patch.object(sys, "stderr", io.StringIO()), self.assertRaises(runtime_errors.CheckError):
            ui.result("Testing incomplete", "The target connection disappeared.",
                      "Check the target's cable and power before selecting it again.",
                      verdict="DISKTEST ERROR — CONNECTION", target="/dev/SYNTHETIC")
        first = log.rows[0][1]
        self.assertIn("Result", first)
        for value in ("Testing incomplete", "target connection disappeared", "cable and power"):
            self.assertIn(value, first)
        self.assertEqual(captured[0].as_dict()["payload"]["result_guidance"]["verdict"], "DISKTEST ERROR — CONNECTION")

    def test_failed_command_uses_observed_error_instead_of_long_argv(self):
        device = simulation.simulated_device("sata-hdd")
        config = models.Config()
        policy = plan_model.derive_policy(device, config)
        outcome = result_model.Outcome(verdict="DISKTEST ERROR — CONNECTION", disposition="error-connection", path_fault=True,
                             failures=["Command failed with status 1: sg_sync /dev/SYNTHETIC"])
        command = models.CommandResult(["sg_sync", "/dev/SYNTHETIC"], 1,
                                    stderr="Device cache synchronization failed: Input/output error\n")
        _, reason, _ = reporting.result_guidance(device, config, policy, outcome, command)
        self.assertEqual(reason, "Device cache synchronization failed: Input/output error")

    def test_actual_flush_failure_keeps_primary_cause_after_investigation(self):
        output, outcomes = io.StringIO(), []
        execute = execution_flow.execute
        def capture(*args, **kwargs):
            outcome = execute(*args, **kwargs)
            outcomes.append(outcome)
            return outcome
        with contextlib.redirect_stdout(output), \
                mock.patch.object(sys.stdin, "isatty", return_value=False), \
                mock.patch.object(execution_flow, "execute", side_effect=capture):
            code = engine.main(["--simulate", "flush-error", "--yes", "--job-checked",
                            "--allow-destructive", "--no-log", "--color", "never"])
        self.assertEqual(code, 3)
        self.assertEqual(len(outcomes), 1)
        outcome = outcomes[0]
        self.assertEqual(outcome.verdict, "DISKTEST ERROR — CONNECTION")
        self.assertIn("zero", outcome.required_missing)
        self.assertEqual(outcome.full_written_bytes, 0)
        self.assertGreater(outcome.written_bytes, outcome.persisted_bytes)
        self.assertTrue(any("sg_sync /dev/sg77" in item for item in outcome.failures))
        self.assertTrue(any("Additional report failed" in item["summary"] for item in outcome.findings))
        why = " ".join(output.getvalue().rsplit("Why:", 1)[1].split("Next:", 1)[0].split())
        self.assertIn("cache synchronization failed", why)
        self.assertIn("Input/output error", why)
        self.assertNotIn("Additional report", why)

    def test_recovery_summary_discloses_failure_before_a_path_was_created(self):
        exe, _, _ = execution()
        exe.recovery_journal = mock.Mock(enabled=False, path="",
            failure_reason="Recovery unavailable: synthetic identity could not be bound")
        exe.summary()
        text = " ".join(exe.ui.stream.getvalue().split())
        self.assertIn("Recovery: Recovery unavailable: synthetic identity could not be bound", text)
        self.assertNotIn("Recovery: Off", text)
        exe.ui.stream.seek(0)
        exe.ui.stream.truncate()
        exe.recovery_journal = mock.Mock(enabled=True, path="/OFF-TARGET/session.recovery.json", failure_reason="")
        exe.summary()
        text = " ".join(exe.ui.stream.getvalue().split())
        self.assertIn("/OFF-TARGET/session.recovery.json", text)
        self.assertIn("settings only; fresh procedure approval required", text)


if __name__ == "__main__":
    unittest.main()
