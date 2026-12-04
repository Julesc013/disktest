"""End-to-end logging choices/lifecycle on synthetic devices and ordinary files."""
import contextlib
import copy
import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from test_foundation import dc


class LoggingCLITests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)

    def invoke(self, arguments, answer=None):
        output, errors, prompts, runners = io.StringIO(), io.StringIO(), [], []
        actual_runner = dc.SimRunner
        def factory(*args, **kwargs):
            runner = actual_runner(*args, **kwargs)
            runners.append(runner)
            return runner
        def question(prompt):
            prompts.append(prompt)
            if len(prompts) > 30:
                raise AssertionError("unbounded setup questions")
            if prompt.startswith(("Does this model", "Quit this run")):
                return "yes"
            return answer(prompt) if answer else ""
        old = os.getcwd()
        try:
            os.chdir(str(self.base))
            with contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors), \
                    mock.patch("builtins.input", side_effect=question), \
                    mock.patch.object(dc, "SimRunner", side_effect=factory):
                code = dc.main(arguments + ["--color", "never"])
        finally:
            os.chdir(old)
        return code, output.getvalue(), errors.getvalue(), prompts, runners

    def test_defaults_are_thorough_normal_display_and_independent_debug_log(self):
        parsed = dc.argument_parser().parse_args([])
        self.assertEqual((parsed.self_test, parsed.recovery, parsed.audit_output,
                          parsed.progress, parsed.log_level, parsed.log_path),
                         ("short", "auto", "normal", "auto", "debug", None))

    def test_wizard_decline_creates_no_file_and_device_is_first_question(self):
        result = self.invoke(["--simulate", "sata-ssd", "--interactive", "--plan-only"])
        code, screen, errors, prompts, runners = result
        self.assertEqual(code, 0, screen + errors)
        self.assertTrue(prompts[0].startswith("Device"))
        self.assertEqual(sum("Save a log file" in prompt for prompt in prompts), 1)
        self.assertFalse(any("Log destination" in prompt for prompt in prompts))
        self.assertEqual(list(self.base.iterdir()), [])
        self.assertFalse(runners[0].payload_mutations)

    def test_no_log_suppresses_only_logging_question(self):
        code, screen, errors, prompts, runners = self.invoke(
            ["--simulate", "sata-ssd", "--interactive", "--plan-only", "--no-log"])
        self.assertEqual(code, 0, screen + errors)
        self.assertTrue(any("Brand/OEM" in prompt for prompt in prompts))
        self.assertFalse(any("log file" in prompt.lower() or "Log destination" in prompt for prompt in prompts))
        self.assertEqual(list(self.base.iterdir()), [])

    def test_blocked_discovery_can_save_full_diagnostic_evidence_before_exit(self):
        code, screen, errors, prompts, runners = self.invoke(
            ["--simulate", "nvme-permission-denied", "--interactive"],
            lambda prompt: "yes" if prompt.startswith("Save a log file") else "")
        self.assertEqual(code, 130, screen + errors)
        self.assertTrue(any(prompt.startswith("Save a log file [Yes / No (Enter)]") for prompt in prompts))
        self.assertTrue(prompts[-2].startswith("Collect the diagnostic information"))
        self.assertTrue(prompts[-1].startswith("Quit this run"))
        files = list(self.base.iterdir())
        self.assertEqual(len(files), 1)
        self.assertTrue(files[0].name.endswith(".log.txt"))
        evidence = files[0].read_text()
        self.assertIn("Available diagnostics and testing restrictions", evidence)
        self.assertIn("Permission denied", evidence)
        self.assertIn("NOT STARTED", evidence)
        self.assertIn("\"exit_status\": 4", evidence)
        self.assertFalse(runners[0].payload_mutations)

    def test_blocked_discovery_no_log_does_not_ask_or_write(self):
        code, screen, errors, prompts, runners = self.invoke(
            ["--simulate", "nvme-permission-denied", "--interactive", "--no-log"])
        self.assertEqual(code, 130, screen + errors)
        self.assertTrue(prompts[0].startswith("Device"))
        self.assertTrue(prompts[-2].startswith("Collect the diagnostic information"))
        self.assertTrue(prompts[-1].startswith("Quit this run"))
        self.assertFalse(any("Save a log" in prompt or "Log destination" in prompt for prompt in prompts))
        self.assertFalse(list(self.base.iterdir()))
        self.assertFalse(runners[0].payload_mutations)

    def test_wizard_yes_default_name_replays_setup_and_machine_evidence(self):
        def answer(prompt):
            if "Brand/OEM" in prompt:
                return "Dell"
            if "Save a log file" in prompt:
                return "yes"
            return ""
        code, screen, errors, prompts, runners = self.invoke(
            ["--simulate", "nvme-legacy-dell", "--interactive", "--plan-only"], answer)
        self.assertEqual(code, 0, screen + errors)
        expected = self.base / dc.suggested_log_name("Dell", runners[0].device.model, runners[0].device.serial)
        self.assertEqual(list(self.base.iterdir()), [expected])
        evidence = expected.read_text()
        self.assertIn("Detail: debug", evidence)
        self.assertIn('"nvme_smart_health_information_log":', evidence)
        self.assertNotIn('"nvme_smart_health_information_log":', screen)
        self.assertIn("Save a log file [Yes / No (Enter)]: yes", evidence)
        self.assertIn("LOG CLOSED", evidence)
        self.assertLess(evidence.index("Checking identity"), evidence.index("Save a log file"))
        self.assertIn(expected.name, " ".join(prompts))
        self.assertEqual(expected.stat().st_mode & 0o777, 0o600)
        self.assertIn("Log saved and synchronized", screen)
        self.assertNotIn("\x1b", evidence)
        self.assertNotIn("\r", evidence)

    def test_explicit_cli_log_needs_no_input_and_contains_final_evidence(self):
        path = self.base / "selected.log.txt"
        code, screen, errors, prompts, runners = self.invoke(
            ["--simulate", "nvme-ssd", "--job-checked", "--allow-destructive", "--yes", "--log", str(path)])
        self.assertEqual(code, 0, screen + errors)
        self.assertEqual(prompts, [])
        evidence = path.read_text()
        self.assertIn('"jobs":', evidence)
        self.assertNotIn('"jobs":', screen)
        self.assertIn("Initial SMART / health evidence", screen)
        self.assertIn("Final SMART / health evidence", screen)
        self.assertIn("SMART overall-health self-assessment", screen)
        self.assertIn("FINAL CONCLUSION", evidence)
        self.assertIn("LOG CLOSED", evidence)
        self.assertTrue(runners[0].full_read)
        self.assertIn("short", screen)

    def test_debug_display_does_not_force_debug_log(self):
        path = self.base / "readable.log.txt"
        code, screen, errors, prompts, runners = self.invoke(
            ["--simulate", "sata-ssd", "--job-checked", "--allow-destructive", "--yes", "--output", "debug",
             "--log", str(path), "--log-level", "readable"])
        self.assertEqual(code, 0, screen + errors)
        evidence = path.read_text()
        self.assertIn('"jobs":', screen)
        self.assertNotIn('"jobs":', evidence)
        self.assertNotIn('"ata_smart_attributes":', evidence)
        self.assertIn("Exact verification complete", evidence)
        self.assertIn("FINAL CONCLUSION", evidence)

    def test_existing_explicit_file_is_preserved_and_no_workflow_starts(self):
        path = self.base / "keep.log.txt"
        path.write_text("ORIGINAL RECORD\n")
        with mock.patch.object(dc, "execute", side_effect=AssertionError("collision cannot start workload")):
            code, screen, errors, prompts, runners = self.invoke(
                ["--simulate", "sata-ssd", "--yes", "--job-checked", "--allow-destructive", "--log", str(path)])
        self.assertEqual(code, 2, screen + errors)
        self.assertEqual(path.read_text(), "ORIGINAL RECORD\n")
        self.assertEqual(list(self.base.iterdir()), [path])
        self.assertFalse(runners[0].payload_mutations)

    def test_automatic_name_collision_uses_new_numbered_file(self):
        device = dc.simulated_device("sata-ssd")
        name = dc.suggested_log_name(dc.suggested_brand(device), device.model, device.serial)
        first = self.base / name
        first.write_text("existing record")
        code, screen, errors, prompts, runners = self.invoke(["--simulate", "sata-ssd", "--plan-only", "--log"])
        self.assertEqual(code, 0, screen + errors)
        self.assertEqual(first.read_text(), "existing record")
        names = sorted(p.name for p in self.base.iterdir())
        self.assertEqual(len(names), 2)
        self.assertIn(name[:-8] + "_2.log.txt", names)

    def test_symlink_destination_is_refused_without_overwriting_target(self):
        original = self.base / "original.txt"
        original.write_text("keep")
        alias = self.base / "alias.log.txt"
        alias.symlink_to(original)
        code, screen, errors, prompts, runners = self.invoke(
            ["--simulate", "sata-ssd", "--plan-only", "--log", str(alias)])
        self.assertEqual(code, 2, screen + errors)
        self.assertEqual(original.read_text(), "keep")
        self.assertTrue(alias.is_symlink())

    def test_filesystem_guard_holds_before_creating_log_or_running_work(self):
        path = self.base / "unsafe.log.txt"
        with mock.patch.object(dc, "log_directory_guard", side_effect=dc.CheckError("shares physical backing")):
            code, screen, errors, prompts, runners = self.invoke(
                ["--simulate", "sata-ssd", "--yes", "--job-checked", "--allow-destructive", "--log", str(path)])
        self.assertEqual(code, 2, screen + errors)
        self.assertFalse(path.exists())
        self.assertIn("shares physical backing", " ".join(screen.split()))
        self.assertFalse(runners[0].payload_mutations)

    def test_cancelled_guard_does_not_reprompt_or_start_work(self):
        path = self.base / "cancelled.log.txt"
        with mock.patch.object(dc, "log_directory_guard", side_effect=dc.Cancelled("synthetic cancellation")):
            code, screen, errors, prompts, runners = self.invoke(
                ["--simulate", "sata-ssd", "--interactive", "--plan-only", "--log", str(path)])
        self.assertEqual(code, 130, screen + errors)
        self.assertFalse(path.exists())
        self.assertFalse(any("Select the device again or stop" in item for item in prompts))
        self.assertFalse(runners[0].payload_mutations)

    def test_preflight_checkpoint_failure_stops_before_any_mutation(self):
        path = self.base / "checkpoint.log.txt"
        original = dc.EvidenceLog.checkpoint
        calls = []
        def checkpoint(log):
            calls.append(True)
            if len(calls) >= 2:
                raise OSError("synthetic fsync failure")
            return original(log)
        with mock.patch.object(dc.EvidenceLog, "checkpoint", checkpoint):
            code, screen, errors, prompts, runners = self.invoke(
                ["--simulate", "sata-ssd", "--yes", "--job-checked", "--allow-destructive", "--log", str(path)])
        self.assertEqual(code, 2, screen + errors)
        self.assertFalse(runners[0].payload_mutations)
        self.assertIn("Result: Evidence incomplete", errors)
        self.assertNotIn("Log saved and synchronized", screen)

    def test_close_failure_overrides_success_exit_and_saved_claim(self):
        path = self.base / "close.log.txt"
        original = dc.EvidenceLog.close
        def close(log):
            original(log)
            raise OSError("synthetic close-time sync failure")
        with mock.patch.object(dc.EvidenceLog, "close", close):
            code, screen, errors, prompts, runners = self.invoke(
                ["--simulate", "sata-ssd", "--yes", "--job-checked", "--allow-destructive", "--log", str(path)])
        self.assertEqual(code, 2, screen + errors)
        self.assertTrue(runners[0].full_read)
        self.assertIn("Required tests completed", screen)
        self.assertIn("Result: Evidence incomplete", errors)
        self.assertIn("Why:", errors)
        self.assertIn("Next:", errors)
        self.assertNotIn("Log saved and synchronized", screen)

    def test_change_drive_finalizes_old_log_and_opens_distinct_reviewed_target_session(self):
        path = self.base / "back.log.txt"
        next_path = self.base / "next.log.txt"
        devices = [dc.simulated_device("sata-ssd"), dc.simulated_device("sata-hdd")]
        approvals = []
        selections = []
        guard_calls = self.base / "guard-calls.txt"
        def answer(prompt):
            if prompt.startswith("Device"):
                selections.append(True)
                return "" if len(selections) == 1 else "/dev/sdy"
            if prompt.startswith("Log destination"):
                return str(path if len(selections) == 1 else next_path)
            if prompt.startswith("Are all these work-order"):
                return "yes"
            if "Start this procedure" in prompt:
                approvals.append(True)
                return "change" if len(approvals) == 1 else "no"
            return ""
        def guard(fd, st, device, **kwargs):
            # Secure directory checks now execute in an isolated process;
            # persist this fixture observation instead of mutating parent memory.
            with guard_calls.open("a") as stream:
                stream.write(device.media + "\n")
            return {"fstype": "simulation", "volatile": False}
        with mock.patch.object(dc.SimProbe, "discover", side_effect=[copy.deepcopy(d) for d in devices]), \
                mock.patch.object(dc, "log_directory_guard", side_effect=guard), \
                mock.patch.object(dc, "execute", side_effect=AssertionError("No approved workload here")):
            code, screen, errors, prompts, runners = self.invoke(
                ["--simulate", "sata-ssd", "--interactive", "--log", str(path)], answer)
        self.assertEqual(code, 130, screen + errors)
        self.assertEqual(len(approvals), 2)
        self.assertEqual(guard_calls.read_text().splitlines(), ["ssd", "ssd", "hdd", "hdd"])
        self.assertEqual(sum(prompt.startswith("Device") for prompt in prompts), 2)
        self.assertEqual(len(runners), 2)
        self.assertTrue(all(not runner.payload_mutations for runner in runners))
        self.assertIn("Closing the reviewed target session", screen)
        self.assertIn("TARGET SESSION CLOSED BEFORE EXECUTION", path.read_text())
        self.assertNotIn(devices[1].model, path.read_text())
        self.assertIn("LOG CLOSED", path.read_text())
        new_logs = [item for item in self.base.glob("*.log.txt") if item != path]
        self.assertEqual(len(new_logs), 1)
        self.assertIn(devices[1].model, new_logs[0].read_text())
        self.assertIn("LOG CLOSED", new_logs[0].read_text())

    def test_output_only_settings_do_not_reset_work_order_or_enable_log(self):
        config = dc.Config(job_check="yes", allow_destructive=True)
        log = dc.EvidenceLog()
        log.discard()
        ui = dc.UI("never", io.StringIO(), log=log)
        with mock.patch("builtins.input", side_effect=["3", "1", "native", "3", "4", "plain", "0", "0"]):
            dc.settings_menu(config, dc.simulated_device("sata-ssd"), ui)
        self.assertEqual(config.job_check, "yes")
        self.assertTrue(config.allow_destructive)
        self.assertEqual((ui.output, log.level, ui.progress_mode), ("native", "debug", "plain"))
        self.assertFalse(log.active)
        self.assertEqual(list(self.base.iterdir()), [])

    def test_conflicting_logging_arguments_are_rejected_before_discovery(self):
        with mock.patch.object(dc.SimProbe, "discover", side_effect=AssertionError("No discovery")), \
                contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as caught:
                dc.main(["--simulate", "sata-ssd", "--log", "new.txt", "--no-log"])
        self.assertEqual(caught.exception.code, 2)
        self.assertEqual(list(self.base.iterdir()), [])

    def test_final_progress_failure_cannot_skip_log_descriptor_cleanup(self):
        path = self.base / "progress-final.log.txt"
        seen = []
        def execute(argv, ui):
            ui.log.open(str(path), lambda fd, st: True)
            seen.append(ui.log)
            ui.finish_progress = mock.Mock(side_effect=dc.CheckError("synthetic final rendering failure"))
            return 0
        with mock.patch.object(dc, "_run_main", side_effect=execute), \
                contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
            code = dc._main([])
        self.assertEqual(code, 2)
        self.assertFalse(seen[0].active)
        self.assertTrue(seen[0].closed)
        self.assertIsNone(seen[0].fd)
        self.assertIsNone(seen[0].directory_fd)

    def test_volatile_storage_notice_is_visible_and_in_log(self):
        path = self.base / "volatile.log.txt"
        with mock.patch.object(dc, "log_directory_guard", return_value={"fstype": "tmpfs", "volatile": True}):
            code, screen, errors, prompts, runners = self.invoke(
                ["--simulate", "sata-ssd", "--plan-only", "--log", str(path)])
        self.assertEqual(code, 0, screen + errors)
        self.assertIn("not durable across reboot", " ".join(screen.split()))
        self.assertIn("not durable across reboot", path.read_text())


if __name__ == "__main__":
    unittest.main()
