"""Real subprocess and regular-file tests. Never opens a disk device.

Run: python3 -m unittest discover -s tests -v
"""
import argparse
import ast
import contextlib
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock
from runner_fixtures import fixture_runner

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
    sys.path.insert(0, str(ROOT / "source"))
from disktest import health_observation
from disktest import command_output
from disktest import disk_health
from disktest import linux_discovery
from disktest import models
from disktest import ownership_locks
from disktest import runtime_errors
from disktest import terminal_ui
from disktest import text_formatting



class ParsingTests(unittest.TestCase):
    def test_integer_sizes_are_exact(self):
        for text, expected in (("1", 1), ("4096B", 4096), ("2 KiB", 2048),
                               ("17MiB", 17 * 2**20), ("3gib", 3 * 2**30),
                               ("9007199254740993", 9007199254740993),
                               (str(2**63 - 1), 2**63 - 1)):
            with self.subTest(text=text):
                self.assertEqual(text_formatting.parse_size(text), expected)

    def test_sizes_fail_closed(self):
        for value in ("", "0", "-1", "+1", "1.5GiB", "1e9", "2GB", "NaN", "inf",
                      "1;touch /tmp/not-executed", "$(whoami)", str(2**63)):
            with self.subTest(value=value):
                with self.assertRaises(argparse.ArgumentTypeError):
                    text_formatting.parse_size(value)

    def test_safe_labels_escape_terminal_controls(self):
        self.assertEqual(text_formatting.safe_text("SN\x1b[31m\n\t\x00"), "SN\\x1b[31m\\x0a\\x09\\x00")
        self.assertEqual(text_formatting.safe_text("Model Ω 4096"), "Model Ω 4096")

    def test_json_rejects_arrays_malformed_and_truncated_evidence(self):
        for output, truncated in (("[]", False), ("{", False), ("{}", True)):
            result = models.CommandResult(["fixture"], 0, stdout=output, truncated=truncated)
            with self.subTest(output=output, truncated=truncated):
                with self.assertRaises(runtime_errors.CheckError):
                    command_output.parse_json(result)
        result = models.CommandResult(["fixture"], 0, stdout='{"bytes":9007199254740993}')
        self.assertEqual(command_output.parse_json(result)["bytes"], 9007199254740993)

    def test_smartctl_bitmask_is_not_boolean_success(self):
        self.assertEqual(disk_health.smart_exit_bits(0), [])
        for bit in range(8):
            with self.subTest(bit=bit):
                self.assertEqual(len(disk_health.smart_exit_bits(1 << bit)), 1)
        self.assertEqual(len(disk_health.smart_exit_bits(255)), 8)
        self.assertEqual(disk_health.smart_exit_bits(-signal.SIGTERM), ["process terminated"])

    def test_killed_smart_query_cannot_supply_healthy_json_evidence(self):
        runner = mock.Mock(spec=["ui", "available", "run", "audit_output"])
        runner.ui = terminal_ui.UI("never", io.StringIO())
        runner.ui.output = "concise"
        runner.available.return_value = True
        runner.run.return_value = models.CommandResult(["smartctl"], -signal.SIGKILL,
                                                   stdout='{"smart_status":{"passed":true}}')
        with self.assertRaises(runtime_errors.Cancelled):
            linux_discovery.Probe(runner).smart(models.Device("/dev/FAKE-DO-NOT-OPEN"))

    def test_health_delta_distinguishes_interface_evidence(self):
        before = {"passed": True, "attributes": {"5": 0, "199": 4}, "media_errors": 0}
        after = {"passed": True, "attributes": {"5": 1, "199": 5}, "media_errors": 2}
        failures, warnings = disk_health.compare_health(before, after)
        self.assertTrue(any("media_errors" in item for item in failures))
        self.assertTrue(any("5 increased" in item for item in failures))
        self.assertTrue(any("199" in item for item in warnings))
        self.assertFalse(any("199" in item for item in failures))

    def test_unknown_overall_health_stays_unknown(self):
        self.assertIsNone(health_observation.decode_health({})["passed"])
        self.assertIs(health_observation.decode_health({"smart_status": {"passed": False}})["passed"], False)

    def test_malformed_health_cannot_be_silently_healthy_or_crash(self):
        malformed = ({"smart_status": None}, {"smart_status": {"passed": "true"}},
                     {"ata_smart_attributes": {"table": None}},
                     {"ata_smart_attributes": {"table": [None]}},
                     {"nvme_smart_health_information_log": []},
                     {"nvme_smart_health_information_log": {"media_errors": 0.5}},
                     {"scsi_error_counter_log": {"read": "invalid"}})
        for data in malformed:
            with self.subTest(data=data):
                decoded = health_observation.decode_health(data)
                self.assertTrue(decoded.get("invalid"), decoded)

    def test_missing_grown_defect_baseline_is_uncertainty_not_a_new_fault(self):
        failures, warnings = disk_health.compare_health({"passed": True}, {"passed": True, "scsi_grown_defect_list": 5})
        self.assertEqual(failures, [])
        self.assertTrue(warnings)

    def test_disappearing_grown_defect_counter_is_not_silent_success(self):
        failures, warnings = disk_health.compare_health({"passed": True, "scsi_grown_defect_list": 5}, {"passed": True})
        self.assertTrue(warnings)

    def test_shared_nvme_namespaces_have_one_lock_scope(self):
        first = models.Device("/dev/nvme0n1", protocol="nvme", serial="SN", model="M", nsid=1)
        second = models.Device("/dev/nvme0n2", protocol="nvme", serial="SN", model="M", nsid=2)
        self.assertEqual(first.lock_key(), second.lock_key())

    def test_python38_syntax(self):
        # Syntax compatibility only; actual runtime in this test environment is separately reported.
        ast.parse((ROOT / "disktest.py").read_text(), feature_version=(3, 8))

    def test_progress_estimate_requires_observations_and_keeps_exact_totals(self):
        self.assertIn("ETA unknown", text_formatting.progress_text(0, 1024))
        partial = text_formatting.progress_text(256, 1024, 8)
        self.assertIn("25.00%", partial)
        self.assertIn("256/1024", partial)
        self.assertIn("00:00:24", partial)
        self.assertIn("100.00%", text_formatting.progress_text(1024, 1024, 32))


class QuestionTests(unittest.TestCase):
    def setUp(self):
        self.buffer = io.StringIO()
        self.ui = terminal_ui.UI("never", self.buffer)

    def test_enter_accepts_observed_default(self):
        with mock.patch("builtins.input", return_value=""):
            self.assertEqual(self.ui.question("Serial", "OBSERVED-123"), "OBSERVED-123")

    def test_invalid_choice_reprompts(self):
        with mock.patch("builtins.input", side_effect=["whatever", "YES"]):
            self.assertEqual(self.ui.question("Continue", "no", choices=("yes", "no")), "yes")

    def test_back_is_control_flow(self):
        with mock.patch("builtins.input", return_value="back"):
            with self.assertRaises(runtime_errors.Back):
                self.ui.question("Profile", "read")

    def test_eof_stops_and_interrupt_requires_explicit_quit(self):
        for answers in ([EOFError()], [KeyboardInterrupt(), "yes"]):
            with self.subTest(answers=answers):
                with mock.patch("builtins.input", side_effect=answers):
                    with self.assertRaises(runtime_errors.Cancelled):
                        self.ui.question("Continue", "no")

    def test_validator_conflict_reprompts(self):
        def observed_only(value):
            if value != "SERIAL":
                raise runtime_errors.CheckError("Physical identity conflict")
            return value
        with mock.patch("builtins.input", side_effect=["OTHER", ""]):
            self.assertEqual(self.ui.question("Serial", "SERIAL", validator=observed_only), "SERIAL")
        self.assertIn("Physical identity conflict", self.buffer.getvalue())


class RunnerTests(unittest.TestCase):
    def setUp(self):
        self.output = io.StringIO()
        self.runner = fixture_runner(terminal_ui.UI("never", self.output, output="verbose"), heartbeat=0.05)
        self.runner.ui.output = "verbose"

    def test_stdout_stderr_and_exact_literal_arguments(self):
        with tempfile.TemporaryDirectory() as directory:
            marker = str(Path(directory) / "must-not-exist")
            arg = "literal ; touch %s $(false) `false`" % marker
            code = "import sys; print(sys.argv[1]); print('error-stream', file=sys.stderr)"
            result = self.runner.run([sys.executable, "-c", code, arg])
            self.assertEqual(result.returncode, 0)
            self.assertIn(arg, result.stdout)
            self.assertIn("error-stream", result.stderr)
            self.assertFalse(Path(marker).exists())
            self.assertIn("$ ", self.output.getvalue())
            self.assertEqual(self.runner.history[-1][-1], arg)

    def test_nonzero_status_is_preserved(self):
        result = self.runner.run([sys.executable, "-c", "raise SystemExit(7)"])
        self.assertEqual(result.returncode, 7)

    def test_display_can_be_suppressed_without_losing_parse_evidence(self):
        self.runner.ui.output = "normal"
        result = self.runner.run([sys.executable, "-c", "print('machine-token-123')"], display=False)
        self.assertIn("machine-token-123", result.stdout)
        # Routine argv and native output belong to Verbose/Debug, not Normal.
        self.assertEqual(self.output.getvalue().count("machine-token-123"), 0)

    def test_output_cap_does_not_drop_terminal_evidence(self):
        self.runner.capture_limit = 128
        result = self.runner.run([sys.executable, "-c", "print('A'*4096)"])
        self.assertTrue(result.truncated)
        self.assertLessEqual(len(result.stdout.encode()), 128)
        self.assertIn("A" * 4096, self.output.getvalue())

    def test_silent_command_gets_heartbeat(self):
        with mock.patch.object(self.runner.ui, "event", wraps=self.runner.ui.event) as observed:
            result = self.runner.run([sys.executable, "-c", "import time; time.sleep(0.35)"])
        self.assertEqual(result.returncode, 0)
        calls = observed.call_args_list
        live = [call.args[1] for call in calls
                if call.args[0] == "command.status" and call.args[1]["state"] == "running"]
        self.assertTrue(live)
        for status in live:
            self.assertGreater(status["wall_seconds"], 0)
            self.assertFalse(status["output_observed"])
            self.assertIsNone(status["reported_bytes"])
            self.assertFalse(status["coverage_validated"])
        output = self.output.getvalue()
        self.assertLess(output.index("waiting for native result"), output.index("Exit status:"))
        self.assertNotIn("command.status", output)

    def test_timeout_stops_actual_child_and_never_looks_successful(self):
        result = self.runner.run([sys.executable, "-c", "import time; time.sleep(30)"], timeout=0.1)
        self.assertTrue(result.timed_out)
        self.assertNotEqual(result.returncode, 0)
        self.assertIsNone(self.runner.active)
        self.assertLess(result.elapsed, 5)

    def test_deadline_remains_incomplete_when_child_later_exits_zero(self):
        code = "import signal,time; signal.signal(signal.SIGINT,signal.SIG_IGN); time.sleep(0.5)"
        result = self.runner.run([sys.executable, "-c", code], timeout=0.15)
        self.assertEqual(result.returncode, 0)
        self.assertTrue(result.timed_out)
        self.assertIsNone(self.runner.active)

    def test_missing_executable_is_explicit(self):
        with self.assertRaises(runtime_errors.CheckError):
            self.runner.run(["disktest-test-no-such-executable-7ac120"])


class OwnershipTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.directory = str(Path(self.temp.name) / "locks")

    def tearDown(self):
        self.temp.cleanup()

    def owner(self, key="physical:WWN-A"):
        return ownership_locks.Ownership(key, self.directory, require_root=False)

    def test_same_physical_device_is_exclusive_and_distinct_devices_parallel(self):
        first, collision, independent = self.owner(), self.owner(), self.owner("physical:WWN-B")
        try:
            first.acquire()
            with self.assertRaises(runtime_errors.CheckError):
                collision.acquire()
            independent.acquire()
        finally:
            first.close()
            collision.close()
            independent.close()
        with self.owner():
            pass

    def test_lock_inode_is_not_unlinked_on_release(self):
        with self.owner():
            paths = list(Path(self.directory).glob("*.lock"))
            self.assertEqual(len(paths), 1)
            inode = paths[0].stat().st_ino
        self.assertEqual(paths[0].stat().st_ino, inode)
        with self.owner():
            self.assertEqual(paths[0].stat().st_ino, inode)

    def test_symlink_lock_is_refused(self):
        Path(self.directory).mkdir(mode=0o700)
        target = Path(self.temp.name) / "target"
        target.write_text("untouched")
        lockname = hashlib.sha256(b"physical:WWN-A").hexdigest() + ".lock"
        (Path(self.directory) / lockname).symlink_to(target)
        with self.assertRaises((runtime_errors.CheckError, OSError)):
            self.owner().acquire()
        self.assertEqual(target.read_text(), "untouched")

    def test_writable_shared_lock_directory_is_refused(self):
        Path(self.directory).mkdir(mode=0o777)
        Path(self.directory).chmod(0o777)
        with self.assertRaises(runtime_errors.CheckError):
            self.owner().acquire()

    def test_child_inherits_ownership_after_parent_closes(self):
        owner = self.owner()
        fd = owner.acquire()
        child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"],
                                 pass_fds=(fd,), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            owner.close()
            with self.assertRaises(runtime_errors.CheckError):
                self.owner().acquire()
        finally:
            child.terminate()
            child.wait(timeout=5)
            owner.close()
        with self.owner():
            pass

    def test_sigkill_of_parent_does_not_release_surviving_child_lock(self):
        code = (
            "import os,signal,subprocess,sys; sys.path.insert(0,sys.argv[1]+'/source'); from disktest import ownership_locks as disktest; "
            "o=disktest.Ownership('physical:WWN-A',sys.argv[2],require_root=False); f=o.acquire(); "
            "p=subprocess.Popen([sys.executable,'-c','import time; time.sleep(30)'],pass_fds=(f,),"
            "stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True); "
            "print(p.pid,flush=True); os.kill(os.getpid(),signal.SIGKILL)"
        )
        parent = subprocess.run([sys.executable, "-c", code, str(ROOT), self.directory],
                                capture_output=True, text=True, timeout=5)
        self.assertEqual(parent.returncode, -signal.SIGKILL, parent.stderr)
        pid = int(parent.stdout.strip())
        try:
            with self.assertRaises(runtime_errors.CheckError):
                self.owner().acquire()
        finally:
            with contextlib.suppress(ProcessLookupError):
                os.kill(pid, signal.SIGTERM)
        deadline = time.monotonic() + 5
        while True:
            try:
                with self.owner():
                    break
            except runtime_errors.CheckError:
                if time.monotonic() >= deadline:
                    self.fail("Ownership was not released after the real worker exited")
                time.sleep(0.02)


class NativeRegularFileTests(unittest.TestCase):
    """Verify GNU dd command syntax on disposable regular files, never block nodes."""
    def test_count_bytes_direct_read_includes_sector_aligned_tail(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "regular-file-only.bin"
            length = 4 * 2**20 + 4096
            target.write_bytes(b"X" * length)
            result = subprocess.run(["/usr/bin/dd", "if=" + str(target), "of=/dev/null", "bs=4M",
                                     "iflag=direct,fullblock,count_bytes", "count=" + str(length), "status=progress"],
                                    capture_output=True, text=True, timeout=10)
            if result.returncode and "Invalid argument" in result.stderr:
                self.skipTest("Scratch filesystem does not support this O_DIRECT operation")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn(str(length) + " bytes", result.stderr)

    def test_exact_bounded_zero_write_with_fdatasync(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "regular-file-only.bin"
            length = 4 * 2**20 + 512
            target.write_bytes(b"X" * length)
            result = subprocess.run(["/usr/bin/dd", "if=/dev/zero", "of=" + str(target), "bs=4M",
                                     "iflag=fullblock,count_bytes", "count=" + str(length),
                                     "conv=fdatasync,nocreat", "status=progress"],
                                    capture_output=True, text=True, timeout=10)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(target.stat().st_size, length)
            self.assertEqual(target.read_bytes(), bytes(length))


if __name__ == "__main__":
    unittest.main()
