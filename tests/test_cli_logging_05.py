"""End-to-end logging choices/lifecycle on synthetic devices and ordinary files."""
import contextlib
import copy
import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from journal_fixtures import events, messages, stream_bytes
from disktest import cli_schema
from disktest import engine
from disktest import execution_flow
from disktest import journal_setup
from disktest import log_backing
from disktest import models
from disktest import operator_review
from disktest import journal as journal_store
from disktest import process_supervision
from disktest import runtime_errors
from disktest import simulation
from disktest import terminal_ui



class LoggingCLITests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)

    def invoke(self, arguments, answer=None):
        output, errors, prompts, runners = io.StringIO(), io.StringIO(), [], []
        actual_runner = simulation.SimRunner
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
            value = answer(prompt) if answer else ""
            return "1" if prompt.startswith("Device") and not value else value
        def destination(level, identity, session_id):
            return str(self.base / ("session-" + session_id + (".jsonl" if level == "debug" else ".log.txt")))
        old = os.getcwd()
        try:
            os.chdir(str(self.base))
            with contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors), \
                    mock.patch("builtins.input", side_effect=question), \
                    mock.patch.object(journal_setup, "default_log_destination", side_effect=destination), \
                    mock.patch.object(simulation, "SimRunner", side_effect=factory):
                code = engine.main(arguments + ["--color", "never"])
        finally:
            os.chdir(old)
        return code, output.getvalue(), errors.getvalue(), prompts, runners

    def private_logs(self):
        return sorted(self.base.glob("session-*.jsonl"))

    def operator_logs(self):
        return sorted((self.base / "operator-logs").glob("*.jsonl"))

    def test_defaults_are_thorough_normal_display_and_optional_operator_log(self):
        parsed = cli_schema.argument_parser().parse_args([])
        self.assertEqual((parsed.self_test, parsed.recovery, parsed.audit_output,
                          parsed.progress, parsed.log_level, parsed.log_path),
                         ("short", "auto", "normal", "auto", "none", None))

    def test_wizard_none_creates_only_private_debug_and_precedes_device_selection(self):
        result = self.invoke(["--simulate", "sata-ssd", "--interactive", "--plan-only"],
                             lambda prompt: "none" if prompt.startswith("Log level") else "")
        code, screen, errors, prompts, runners = result
        self.assertEqual(code, 0, screen + errors)
        self.assertTrue(prompts[0].startswith("Log level [None]"))
        self.assertTrue(prompts[1].startswith("Device"))
        self.assertFalse(any("Log destination" in prompt for prompt in prompts))
        self.assertEqual(list(self.base.iterdir()), self.private_logs())
        self.assertEqual(len(self.private_logs()), 1)
        self.assertFalse(runners[0].payload_mutations)

    def test_no_log_suppresses_only_logging_question(self):
        code, screen, errors, prompts, runners = self.invoke(
            ["--simulate", "sata-ssd", "--interactive", "--plan-only", "--no-log"])
        self.assertEqual(code, 0, screen + errors)
        self.assertTrue(any("Brand/OEM" in prompt for prompt in prompts))
        self.assertFalse(any("log file" in prompt.lower() or "Log destination" in prompt for prompt in prompts))
        self.assertEqual(list(self.base.iterdir()), self.private_logs())
        self.assertEqual(len(self.private_logs()), 1)
        self.assertFalse(any("Work order reference" in prompt for prompt in prompts))

    def test_blocked_discovery_can_save_full_diagnostic_evidence_before_exit(self):
        destination = self.base / "diagnostic.jsonl"
        with mock.patch.object(journal_setup, "target_log_destination", return_value=str(self.base / "default.jsonl")):
            code, screen, errors, prompts, runners = self.invoke(
                ["--simulate", "nvme-permission-denied", "--interactive"],
                lambda prompt: "debug" if prompt.startswith("Log level") else
                str(destination) if prompt.startswith("Log destination") else "")
        self.assertEqual(code, 130, screen + errors)
        self.assertTrue(any(prompt.startswith("Log level [None]") for prompt in prompts))
        self.assertTrue(prompts[-2].startswith("Collect these diagnostics"))
        self.assertTrue(prompts[-1].startswith("Quit this run"))
        files = [destination] if destination.exists() else []
        self.assertEqual(len(files), 1, screen + errors)
        self.assertEqual(len(self.private_logs()), 1)
        self.assertTrue(files[0].name.endswith(".jsonl"))
        evidence = files[0].read_text()
        self.assertIn("Available diagnostics and testing restrictions", evidence)
        self.assertIn("Permission denied", evidence)
        self.assertIn("CANCELLED", evidence)
        self.assertIn("Not started", evidence)
        self.assertIn("you chose to quit", evidence)
        self.assertIn(b'"exit_status": 4', stream_bytes(files[0]))
        self.assertFalse(list(self.base.rglob("*.job.decision.json")))
        self.assertIn("CANCELLED", screen)
        self.assertNotIn("DISKTEST ERROR", evidence + screen + errors)
        self.assertFalse(any(r.payload_mutations for r in runners))

    def test_accepted_information_collection_cannot_qualify_a_drive(self):
        with mock.patch.dict(os.environ, {"XDG_STATE_HOME": str(self.base / "state")}):
            code, screen, errors, prompts, runners = self.invoke(
                ["--simulate", "nvme-permission-denied", "--interactive", "--no-log"],
                lambda prompt: "yes" if prompt.startswith("Collect these diagnostics") else "")
        self.assertTrue(any(p.startswith("Collect these diagnostics") for p in prompts))
        self.assertEqual(code, 4, (screen + errors)[-700:])
        self.assertIn("DIAGNOSTICS COMPLETE", screen)
        self.assertNotIn("DISKTEST ERROR", screen + errors)
        self.assertFalse(any(r.payload_mutations for r in runners))
        self.assertEqual(screen.count("Decision ID:"), 1)
        import json
        receipt, = self.base.rglob("*.job.decision.json")
        result = json.loads(receipt.read_text())["result"]
        self.assertEqual(result["verdict"], "DIAGNOSTICS COMPLETE")
        self.assertEqual(result["exit_code"], 4)

    def test_rc8_back_and_same_drive_keep_order_and_no_orphan_activity(self):
        destination = self.base / "fixture.jsonl"
        starts = []
        orders = []
        def answer(prompt):
            if prompt.startswith("Log level"):
                return "debug"
            if prompt.startswith("Work order reference"):
                orders.append(prompt)
                return "QO123456" if len(orders) == 1 else ""
            if prompt.startswith("Are all these work-order"):
                return "yes"
            if prompt.startswith("Start this procedure"):
                starts.append(prompt)
                return "change" if len(starts) == 1 else "no"
            return ""
        with mock.patch.object(journal_setup, "target_log_destination", return_value=str(destination)), \
                mock.patch.object(journal_setup, "helper_log_destination", return_value=str(self.base / "orphan.jsonl")), \
                mock.patch.object(execution_flow, "execute", side_effect=AssertionError("No approved workload")):
            code, screen, errors, prompts, runners = self.invoke(["--simulate", "sata-ssd", "--interactive"], answer)
        self.assertEqual(code, 130, screen + errors)
        self.assertEqual(len(starts), 2)
        self.assertEqual(len(runners), 1)
        self.assertIn("[QO123456]", orders[-1])
        self.assertEqual(sum(p.startswith("Log destination") for p in prompts), 1)
        self.assertFalse(destination.exists())
        self.assertFalse((self.base / "orphan.jsonl").exists())
        self.assertEqual(len(self.private_logs()), 1)
        self.assertFalse(runners[0].payload_mutations)

    def test_blocked_discovery_no_log_retains_only_private_debug(self):
        code, screen, errors, prompts, runners = self.invoke(
            ["--simulate", "nvme-permission-denied", "--interactive", "--no-log"])
        self.assertEqual(code, 130, screen + errors)
        self.assertTrue(prompts[0].startswith("Device"))
        self.assertTrue(prompts[-2].startswith("Collect these diagnostics"))
        self.assertTrue(prompts[-1].startswith("Quit this run"))
        self.assertFalse(any("Save a log" in prompt or "Log destination" in prompt for prompt in prompts))
        self.assertEqual(list(self.base.iterdir()), self.private_logs())
        self.assertEqual(len(self.private_logs()), 1)
        self.assertFalse(runners[0].payload_mutations)

    def test_wizard_yes_default_name_replays_setup_and_machine_evidence(self):
        def answer(prompt):
            if "Brand/OEM" in prompt:
                return "Dell"
            if prompt.startswith("Log level"):
                return "debug"
            return ""
        code, screen, errors, prompts, runners = self.invoke(
            ["--simulate", "nvme-legacy-dell", "--interactive", "--plan-only"], answer)
        self.assertEqual(code, 0, screen + errors)
        files = self.operator_logs()
        self.assertEqual(len(files), 1)
        expected = files[0]
        evidence = expected.read_text()
        rows = events(expected)
        self.assertIn(b'"nvme_smart_health_information_log":', stream_bytes(expected))
        self.assertNotIn('"nvme_smart_health_information_log":', screen)
        self.assertIn("journal.close", [row["kind"] for row in rows])
        opening = next(i for i, row in enumerate(rows) if row["kind"] == "journal.open" and row["payload"].get("role") == "operator")
        checking = next(i for i, row in enumerate(rows) if "Checking identity" in str(row["payload"]))
        self.assertLess(checking, opening)  # bounded prelude is retained before identity-named open
        self.assertTrue(expected.name.startswith("NO-ORDER_DELL_"))
        self.assertEqual(len(self.private_logs()), 1)
        self.assertIn(runners[0].device.serial, expected.name)
        self.assertIn(expected.name, screen.replace("\n", "").replace("  ", "") + " ".join(prompts))
        self.assertEqual(expected.stat().st_mode & 0o777, 0o600)
        self.assertIn("Log saved and synchronized", errors)
        self.assertNotIn("\x1b", evidence)
        self.assertNotIn("\r", evidence)

    def test_explicit_cli_log_needs_no_input_and_contains_final_evidence(self):
        path = self.base / "selected.log.txt"
        code, screen, errors, prompts, runners = self.invoke(
            ["--simulate", "nvme-ssd", "--job-checked", "--allow-destructive", "--yes", "--log-level", "debug", "--log", str(path)])
        self.assertEqual(code, 0, screen + errors)
        self.assertEqual(prompts, [])
        evidence = path.read_text()
        self.assertIn(b'"jobs":', stream_bytes(path))
        self.assertNotIn('"jobs":', screen)
        self.assertIn("Identity and health", screen)
        self.assertIn("Pre-work health", screen)
        self.assertIn("PASS", screen)
        self.assertIn("SMART overall-health self-assessment", stream_bytes(path).decode(errors="replace"))
        self.assertIn("Finalizing evidence", evidence)
        self.assertNotIn("PASS — Required tests completed", evidence)
        self.assertIn("Required tests completed", screen)
        self.assertIn("journal.close", evidence)
        self.assertTrue(runners[0].full_read)
        self.assertIn("short", screen)

    def test_debug_display_does_not_force_debug_log(self):
        path = self.base / "readable.log.txt"
        code, screen, errors, prompts, runners = self.invoke(
            ["--simulate", "sata-ssd", "--job-checked", "--allow-destructive", "--yes", "--output", "debug",
             "--log", str(path), "--log-level", "concise"])
        self.assertEqual(code, 0, screen + errors)
        evidence = path.read_text()
        self.assertIn(b'"jobs":', stream_bytes(screen))
        self.assertNotIn('"jobs":', evidence)
        self.assertNotIn('"ata_smart_attributes":', evidence)
        self.assertIn("Completed work", evidence)
        self.assertIn("Logical reads:", evidence)
        self.assertNotIn("  $ ", evidence)
        self.assertIn("Finalizing evidence", evidence)
        self.assertNotIn("PASS — Required tests completed", evidence)
        self.assertIn("Required tests completed", screen)

    def test_existing_explicit_file_is_preserved_and_no_workflow_starts(self):
        path = self.base / "keep.log.txt"
        path.write_text("ORIGINAL RECORD\n")
        with mock.patch.object(execution_flow, "execute", side_effect=AssertionError("collision cannot start workload")):
            code, screen, errors, prompts, runners = self.invoke(
                ["--simulate", "sata-ssd", "--yes", "--job-checked", "--allow-destructive", "--log", str(path)])
        self.assertEqual(code, 2, screen + errors)
        self.assertEqual(path.read_text(), "ORIGINAL RECORD\n")
        self.assertEqual(set(self.base.iterdir()), {path, *self.private_logs()})
        self.assertEqual(len(self.private_logs()), 1)
        self.assertFalse(runners[0].payload_mutations)

    def test_automatic_names_preserve_distinct_invocations(self):
        args = ["--simulate", "sata-ssd", "--plan-only", "--log-level", "debug", "--log"]
        code, screen, errors, _, _ = self.invoke(args)
        self.assertEqual(code, 0, screen + errors)
        original, = self.operator_logs()
        contents = original.read_bytes()
        code, screen, errors, _, _ = self.invoke(args)
        self.assertEqual(code, 0, screen + errors)
        self.assertEqual(original.read_bytes(), contents)
        paths = self.operator_logs()
        self.assertEqual(len(paths), 2)
        self.assertEqual(len({events(path)[0]["session"] for path in paths}), 2)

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
        with mock.patch.object(log_backing, "log_directory_guard", side_effect=runtime_errors.CheckError("shares physical backing")):
            code, screen, errors, prompts, runners = self.invoke(
                ["--simulate", "sata-ssd", "--yes", "--job-checked", "--allow-destructive", "--log", str(path)])
        self.assertEqual(code, 2, screen + errors)
        self.assertFalse(path.exists())
        self.assertIn("shares physical backing", " ".join(screen.split()))
        self.assertFalse(runners[0].payload_mutations)

    def test_cancelled_guard_does_not_reprompt_or_start_work(self):
        path = self.base / "cancelled.log.txt"
        actual_open = journal_setup.open_protected_log
        def open_log(log, *args, **kwargs):
            if log.role == "operator":
                raise runtime_errors.Cancelled("synthetic cancellation")
            return actual_open(log, *args, **kwargs)
        with mock.patch.object(journal_setup, "open_protected_log", side_effect=open_log):
            code, screen, errors, prompts, runners = self.invoke(
                ["--simulate", "sata-ssd", "--interactive", "--plan-only", "--log", str(path)])
        self.assertEqual(code, 130, screen + errors)
        self.assertFalse(path.exists())
        self.assertFalse(any("Select the device again or stop" in item for item in prompts))
        self.assertFalse(runners[0].payload_mutations)

    def test_preflight_checkpoint_failure_stops_before_any_mutation(self):
        path = self.base / "checkpoint.log.txt"
        original = journal_store.EvidenceLog.checkpoint
        calls = []
        def checkpoint(log):
            calls.append(True)
            if len(calls) >= 2:
                raise OSError("synthetic fsync failure")
            return original(log)
        with mock.patch.object(journal_store.EvidenceLog, "checkpoint", checkpoint):
            code, screen, errors, prompts, runners = self.invoke(
                ["--simulate", "sata-ssd", "--yes", "--job-checked", "--allow-destructive", "--log", str(path)])
        self.assertEqual(code, 2, screen + errors)
        self.assertFalse(runners[0].payload_mutations)
        self.assertIn("Result: DISKTEST ERROR — Evidence incomplete", errors)
        self.assertNotIn("Log saved and synchronized", screen)

    def test_close_failure_overrides_success_exit_and_saved_claim(self):
        path = self.base / "close.log.txt"
        original = journal_store.EvidenceLog.close
        def close(log):
            original(log)
            raise OSError("synthetic close-time sync failure")
        with mock.patch.object(journal_store.EvidenceLog, "close", close):
            code, screen, errors, prompts, runners = self.invoke(
                ["--simulate", "sata-ssd", "--yes", "--job-checked", "--allow-destructive", "--log", str(path)])
        self.assertEqual(code, 2, screen + errors)
        self.assertTrue(runners[0].full_read)
        self.assertNotIn("Required tests completed", screen)
        self.assertIn("Result: DISKTEST ERROR — Evidence incomplete", errors)
        self.assertIn("Why:", errors)
        self.assertIn("Next:", errors)
        self.assertNotIn("Log saved and synchronized", screen)

    def test_change_drive_records_distinct_epochs_in_one_invocation_journal(self):
        path = self.base / "back.log.txt"
        next_path = self.base / "next.jsonl"
        devices = [simulation.simulated_device("sata-ssd"), simulation.simulated_device("sata-hdd")]
        approvals = []
        selections = []
        guard_calls = self.base / "guard-calls.txt"
        def answer(prompt):
            if prompt.startswith("Device"):
                selections.append(True)
                return "" if len(selections) == 1 else "/dev/sdy"
            if prompt.startswith("Log destination"):
                return str(path if len(selections) <= 1 else next_path)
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
                stream.write((device.media if device else "setup") + "\n")
            return {"fstype": "simulation", "volatile": False}
        selections_to_discover = iter(devices)
        def discover(probe, reference, verbose=True):
            device = copy.deepcopy(next(selections_to_discover))
            probe.runner.set_target_context(device)
            return device
        with mock.patch.object(simulation.SimProbe, "discover", autospec=True, side_effect=discover), \
                mock.patch.object(journal_setup, "target_log_destination", return_value=str(self.base / "default.jsonl")), \
                mock.patch.object(log_backing, "log_directory_guard", side_effect=guard), \
                mock.patch.object(execution_flow, "execute", side_effect=AssertionError("No approved workload here")):
            code, screen, errors, prompts, runners = self.invoke(
                ["--simulate", "sata-ssd", "--interactive", "--log-level", "debug", "--log", str(path)], answer)
        self.assertEqual(code, 130, screen + errors)
        self.assertEqual(len(approvals), 2)
        calls = guard_calls.read_text().splitlines()
        self.assertEqual(calls[0], "setup")
        self.assertLess(calls.index("ssd"), calls.index("hdd"))
        self.assertEqual(sum(prompt.startswith("Device") for prompt in prompts), 2)
        self.assertEqual(len(runners), 2)
        self.assertTrue(all(not runner.payload_mutations for runner in runners))
        self.assertIn("Previous target closed. The next drive has its own log and review.", screen)
        rows = events(path)
        self.assertEqual(sum(r["kind"] == "journal.open" and r["payload"].get("role") == "operator" for r in rows), 1)
        self.assertEqual([r["kind"] for r in rows].count("journal.close"), 1)
        self.assertIn("target.closed", [r["kind"] for r in rows])
        self.assertIn(devices[0].model, messages(path))
        other_files = [file for file in self.base.rglob("*.jsonl") if file not in self.private_logs()]
        self.assertEqual(len(self.private_logs()), 1)
        self.assertIn("target.closed", [r["kind"] for r in events(self.private_logs()[0])])
        self.assertEqual(len(other_files), 1)
        second_path = other_files[0]
        new_rows = events(second_path)
        self.assertEqual(sum(r["kind"] == "journal.open" and r["payload"].get("role") == "operator" for r in new_rows), 1)
        self.assertEqual(new_rows[-1]["kind"], "journal.close")
        self.assertIn(devices[1].model, messages(second_path))
        self.assertNotEqual(next(r["target_epoch"] for r in rows if r["target_epoch"]),
                            next(r["target_epoch"] for r in new_rows if r["target_epoch"]))
        self.assertNotEqual(path, second_path)
        self.assertEqual(second_path.stat().st_mode & 0o777, 0o600)

    def test_output_only_settings_do_not_reset_work_order_or_enable_log(self):
        config = models.Config(job_check="yes", allow_destructive=True)
        log = journal_store.EvidenceLog()
        log.discard()
        ui = terminal_ui.UI("never", io.StringIO(), log=log)
        with mock.patch("builtins.input", side_effect=["3", "1", "verbose", "3", "plain", "0", "0"]):
            operator_review.settings_menu(config, simulation.simulated_device("sata-ssd"), ui)
        self.assertEqual(config.job_check, "yes")
        self.assertTrue(config.allow_destructive)
        self.assertEqual((ui.output, log.level, ui.progress_mode), ("verbose", "debug", "plain"))
        self.assertFalse(log.active)
        self.assertEqual(list(self.base.iterdir()), [])

    def test_conflicting_logging_arguments_are_rejected_before_discovery(self):
        with mock.patch.object(simulation.SimProbe, "discover", side_effect=AssertionError("No discovery")), \
                contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as caught:
                engine.main(["--simulate", "sata-ssd", "--log", "new.txt", "--no-log"])
        self.assertEqual(caught.exception.code, 2)
        self.assertEqual(list(self.base.iterdir()), [])

    def test_final_progress_failure_cannot_skip_log_descriptor_cleanup(self):
        path = self.base / "progress-final.log.txt"
        seen = []
        def execute(argv, ui):
            ui.log.open(str(path), lambda fd, st: True)
            seen.append(ui.log)
            ui.finish_progress = mock.Mock(side_effect=runtime_errors.CheckError("synthetic final rendering failure"))
            return 0
        with mock.patch.object(engine, "_run_main", side_effect=execute), \
                contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
            code = engine._main([])
        self.assertEqual(code, 2)
        self.assertFalse(seen[0].active)
        self.assertTrue(seen[0].closed)
        self.assertIsNone(seen[0].fd)
        self.assertIsNone(seen[0].directory_fd)

    def test_volatile_storage_notice_is_visible_and_in_log(self):
        path = self.base / "volatile.log.txt"
        with mock.patch.object(log_backing, "log_directory_guard", return_value={"fstype": "tmpfs", "volatile": True}):
            code, screen, errors, prompts, runners = self.invoke(
                ["--simulate", "sata-ssd", "--plan-only", "--log", str(path)])
        self.assertEqual(code, 0, screen + errors)
        self.assertIn("volatile memory storage", " ".join(screen.split()))
        self.assertIn("volatile memory storage", path.read_text())


if __name__ == "__main__":
    unittest.main()
