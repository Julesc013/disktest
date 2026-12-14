"""RC5 UI and real disposable-file recording/report boundary regressions."""
import contextlib
import errno
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from disktest import (engine, journal, journal_setup, log_backing, models,
                           reporting, runtime_errors, simulation, terminal_ui)

ROOT = Path(__file__).resolve().parents[1]


class JournalBoundaryRC5(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="disktest-journal-boundary-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.log = journal.EvidenceLog()
        self.addCleanup(self.log.close)
        self.ui = terminal_ui.UI("never", io.StringIO(), log=self.log)
        self.runner = simulation.SimRunner("sata-ssd", self.ui)
        self.config = models.Config(simulate="sata-ssd", interactive=True, log_level="debug")
        default = mock.patch.object(journal_setup, "default_log_destination",
                                    return_value=str(self.root / "suggested.jsonl"))
        default.start()
        self.addCleanup(default.stop)

    def configure(self, *answers):
        with mock.patch("builtins.input", side_effect=answers):
            journal_setup.configure_logging(self.config, self.runner.device, self.ui, self.runner)

    def select(self, *answers):
        with mock.patch("builtins.input", side_effect=answers):
            journal_setup.enable_recording(self.config, self.runner.device, self.ui, self.runner)

    def output(self):
        return " ".join(self.ui.stream.getvalue().split())

    def test_directory_only_name_cannot_be_normalized_into_new_file(self):
        path = self.root / "absent-directory"
        self.configure("debug", str(path) + "/", "none")
        self.assertFalse(path.exists())
        self.assertEqual(list(self.root.iterdir()), [])
        self.assertIn("trailing separator names a directory", self.output())
        self.assertIn("Activity logging: none; no automatic recovery companion", self.output())
        self.assertTrue(self.log.discarded)
        self.assertFalse(self.log.failed)

    def test_noninteractive_directory_only_explicit_path_holds_before_selection(self):
        path = self.root / "absent-directory"
        command = [sys.executable, "-I", "-S", "-B", str(ROOT / "run.py"),
                   "inspect", "--simulate", "sata-ssd", "--log", str(path) + "/"]
        result = subprocess.run(command, capture_output=True, text=True, timeout=30, cwd=self.root)
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertFalse(path.exists())
        self.assertIn("trailing separator names a directory", " ".join(result.stdout.split()))
        self.assertNotIn("  $ ", result.stdout)

    def test_existing_directory_fifo_and_symlink_hold_before_new_file(self):
        original = self.root / "existing"
        original.write_bytes(b"KEEP")
        directory = self.root / "directory"
        directory.mkdir()
        fifo = self.root / "fifo"
        os.mkfifo(str(fifo))
        alias = self.root / "alias"
        alias.symlink_to(original)
        good = self.root / "allowed.jsonl"
        self.configure("debug", str(directory), "change", str(fifo), "change", str(alias),
                       "change", str(good))
        self.assertEqual(original.read_bytes(), b"KEEP")
        self.assertTrue(alias.is_symlink() and fifo.exists() and directory.is_dir())
        self.assertEqual(self.output().count("No log file was created"), 3)
        self.assertIn("Log:", self.output())
        self.assertIn("private regular file (0600)", self.output())
        self.assertIn("Log level:", self.output())
        self.assertTrue(self.log.close())
        self.assertEqual(good.stat().st_mode & 0o777, 0o600)

    def test_cancellation_after_collision_retains_existing_inode_and_no_work(self):
        occupied = self.root / "occupied"
        occupied.write_bytes(b"KEEP")
        inode = occupied.stat().st_ino
        with self.assertRaises(runtime_errors.OperatorQuit):
            self.configure("debug", str(occupied), "cancel")
        self.assertEqual((occupied.stat().st_ino, occupied.read_bytes()), (inode, b"KEEP"))
        self.assertEqual(list(self.root.iterdir()), [occupied])
        self.assertFalse(self.log.active)
        self.assertFalse(self.runner.payload_mutations)

    def test_actual_parent_identity_swap_rejected_before_creating_in_either_parent(self):
        parent, moved = self.root / "parent", self.root / "old-parent"
        parent.mkdir()
        path = parent / "never"
        local_io = self.runner.local_io
        def race(label, callback, *args, **kwargs):
            result = local_io(label, callback, *args, **kwargs)
            if label == "Checking the selected log directory":
                parent.rename(moved)
                parent.mkdir()
            return result
        with mock.patch.object(self.runner, "local_io", side_effect=race):
            self.configure("debug", str(path), "none")
        self.assertFalse(path.exists())
        self.assertFalse((moved / path.name).exists())
        self.assertIn("Log parent directory changed during selection", self.output())
        self.assertTrue(self.log.discarded)

    def test_target_backing_denial_remains_actionable_and_never_creates_a_file(self):
        unsafe = self.root / "target-backed"
        # Synthetic guard input only: the production guard's topology comparison
        # is independently exercised in test_log_guard_05 against fake proc/sys.
        with mock.patch.object(log_backing, "log_directory_guard",
                 side_effect=runtime_errors.CheckError("Log destination shares physical backing with the selected test disk; choose another disk")):
            self.configure("debug", str(unsafe), "none")
        self.assertFalse(unsafe.exists())
        self.assertIn("shares physical backing", self.output())
        self.assertIn("Change destination", self.output())
        self.assertTrue(self.log.discarded)

    def test_failed_close_of_actual_isolated_segment_blocks_next_segment(self):
        destination, replacement, trigger = (
            self.root / name for name in ("prior.jsonl", "next.log.txt", "fail-sync"))
        actual_sync = os.fsync
        def controlled_sync(fd):
            if trigger.exists():
                raise OSError(errno.EIO, "injected closing checkpoint failure")
            return actual_sync(fd)
        with mock.patch.object(os, "fsync", controlled_sync):
            self.configure("debug", str(destination))
        old = self.ui.log
        synced_before = old.last_synchronized_sequence
        self.select("debug")  # Same choice preserves the writer.
        self.select("verbose", "back")  # Back at destination preserves writer.
        self.assertIs(self.ui.log, old)
        self.assertTrue(old.active)
        trigger.touch()
        with self.assertRaisesRegex(runtime_errors.CheckError, "injected closing checkpoint failure"):
            self.select("verbose", str(replacement))
        self.assertIs(self.ui.log, old)
        self.assertEqual(old.last_synchronized_sequence, synced_before)
        self.assertLess(old.last_synchronized_sequence, old.last_written_sequence)
        self.assertFalse(old.closed_cleanly)
        self.assertTrue(old.failed)
        self.assertIsNone(old._worker_pid)
        self.assertFalse(replacement.exists())
        self.assertIn("no later work or segment is permitted", self.runner.blocked_reason)
        self.assertIn("Log choice unchanged", self.output())

    def test_post_close_machine_receipt_is_outside_the_retained_file(self):
        path = self.root / "closed.jsonl"
        command = [sys.executable, "-I", "-S", "-B", str(ROOT / "run.py"), "inspect",
                   "--simulate", "sata-ssd", "--log", str(path), "--log-level", "debug", "--output", "debug"]
        process = subprocess.run(command, capture_output=True, text=True, timeout=30, cwd=self.root)
        self.assertEqual(process.returncode, 0, process.stderr)
        retained = [json.loads(line) for line in path.read_text().splitlines()]
        stdout = [json.loads(line) for line in process.stdout.splitlines()]
        self.assertEqual(retained[-1]["kind"], "journal.close")
        self.assertFalse(any(row["kind"] == "journal.delivery" for row in retained))
        self.assertEqual(stdout[:len(retained)], retained)
        self.assertTrue(process.stdout.encode().startswith(path.read_bytes()))
        internal = Path(next(line.split(": ", 1)[1] for line in process.stderr.splitlines()
                             if line.startswith("Internal Debug saved and synchronized: ")))
        self.assertEqual(internal.read_bytes(), process.stdout.encode())
        self.assertIn("Log saved and synchronized", process.stderr)
        self.assertIn("Final synchronized sequence: " + str(retained[-1]["sequence"]), process.stderr)
        self.assertIn("not written to the closed journal", process.stderr)


    def test_actual_isolated_final_sync_failure_is_not_a_saved_receipt(self):
        path, trigger = self.root / "failed.jsonl", self.root / "fail-sync"
        actual_sync, actual_close_content = os.fsync, journal.EvidenceLog._write_close_content
        def controlled_sync(fd):
            if trigger.exists():
                raise OSError(errno.EIO, "injected final synchronization failure")
            return actual_sync(fd)
        def close_content(log):
            actual_close_content(log)
            if log.path == str(path):
                trigger.touch()
        stdout, stderr = io.StringIO(), io.StringIO()
        with mock.patch.object(os, "fsync", controlled_sync), \
                mock.patch.object(journal.EvidenceLog, "_write_close_content", close_content), \
                contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = engine.main(["inspect", "--simulate", "sata-ssd", "--log", str(path), "--log-level", "debug", "--color", "never"])
        self.assertEqual(code, 2, stdout.getvalue() + stderr.getvalue())
        failures = [line for line in stderr.getvalue().splitlines() if line.startswith("LOG FINALIZATION FAILED")]
        self.assertEqual(len(failures), 2)
        self.assertIn("operator log", failures[0])
        self.assertIn("private Debug journal", failures[1])
        self.assertTrue(all("injected final synchronization failure" in line for line in failures))
        self.assertNotIn(str(path), "".join(failures))
        self.assertIn("Result: DISKTEST ERROR — Evidence incomplete", stderr.getvalue())
        self.assertNotIn("Log saved and synchronized", stdout.getvalue())
        rows = [json.loads(line) for line in path.read_text().splitlines()]
        self.assertEqual(rows[-1]["kind"], "journal.close")
        self.assertIn("synchronization follows", rows[-1]["payload"]["status"])
        self.assertFalse(any(row["kind"] == "journal.delivery" for row in rows))

    def test_target_free_scope_records_actual_mount_and_owner(self):
        path = self.root / "doctor.jsonl"
        process = subprocess.run([sys.executable, "-I", "-S", "-B", str(ROOT / "run.py"),
                   "doctor", "--json", "--log", str(path), "--log-level", "debug"], capture_output=True, text=True,
                   timeout=30, cwd=self.root)
        self.assertEqual(process.returncode, 0, process.stderr)
        self.assertFalse(json.loads(process.stdout)["target_accessed"])
        rows = [json.loads(line) for line in path.read_text().splitlines()]
        selection, = [row["payload"] for row in rows if row["kind"] == "logging.selection" and row["payload"].get("role") == "operator"]
        self.assertTrue(selection["backing"]["target_free"])
        self.assertIsNone(selection["backing"]["backing"])
        self.assertEqual(selection["owner_uid"], os.geteuid())
        self.assertTrue(selection["operator_access_verified"])
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        if selection["backing"]["volatile"]:
            self.assertIn("volatile memory storage", path.read_text())

    def test_report_editor_backing_failure_then_replacement_and_back(self):
        unsafe, good = self.root / "unsafe.json", self.root / "good.json"
        self.config.log_level = "none"
        ordinary = log_backing.log_directory_guard
        def guard(fd, parent, device, simulated=False):
            # Check target-backed denial without opening a physical disk.
            if not marker.exists():
                marker.touch()
                raise runtime_errors.CheckError("shares physical backing")
            return ordinary(fd, parent, device, simulated=simulated)
        marker = self.root / "guard-seen"
        with mock.patch.object(log_backing, "log_directory_guard", guard), \
                mock.patch("builtins.input", side_effect=["yes", str(unsafe), str(good)]):
            reporting.choose_report_destination(self.config, self.runner.device, self.ui, self.runner)
        self.assertIn("Report destination not accepted: shares physical backing", self.output())
        self.assertIn("Read-only destination check", self.output())
        self.assertIn("Synthetic target only; no physical backing comparison", self.output())
        previous = self.config._report_preflight
        with mock.patch("builtins.input", side_effect=["yes", "back"]):
            reporting.choose_report_destination(self.config, self.runner.device, self.ui, self.runner)
        self.assertEqual(self.config._report_preflight, previous)
        self.assertEqual(self.config.report_path, str(good))
        self.assertFalse(unsafe.exists() or good.exists())


if __name__ == "__main__":
    unittest.main()
