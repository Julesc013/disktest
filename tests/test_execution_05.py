"""Real ordinary subprocess/PTY/log integration; no disk I/O.

The dd/nvme-named fixtures below are tiny scripts in private temporary folders.
They print synthetic evidence and never open a device or execute a storage tool.
"""
import contextlib
import errno
import io
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import unittest
from runner_fixtures import fixture_runner
from unittest import mock
from journal_fixtures import events, messages, stream_bytes
import shutil
from disktest_core import command_builders
from disktest_core import command_contracts
from disktest_core import command_output
from disktest_core import constants
from disktest_core import execution_flow
from disktest_core import models
from disktest_core import journal as journal_store
from disktest_core import process_supervision
from disktest_core import runtime_errors
from disktest_core import simulation
from disktest_core import terminal_ui

from test_display_05 import Terminal
from test_workflow import ModelRunner


class RunnerEvidencePipelineTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(prefix="disktest-output-fixture-")
        self.root = Path(self.directory.name)
        self.logs = []
        self.counter = 0
        self.addCleanup(self.directory.cleanup)
        self.addCleanup(self.close_logs)

    def close_logs(self):
        for log in self.logs:
            with contextlib.suppress(runtime_errors.CheckError, OSError):
                log.close()

    def script(self, body, name="fixture.py"):
        self.counter += 1
        parent = self.root / ("script-%s" % self.counter)
        parent.mkdir()
        path = parent / name
        path.write_text("#!" + sys.executable + "\n" + body, encoding="utf-8")
        path.chmod(0o700)
        return str(path)

    def pipeline(self, display="normal", log_level="debug", stream=None, heartbeat=0, log_class=None):
        path = self.root / ("evidence-%s.log.txt" % len(self.logs))
        log = (log_class or journal_store.EvidenceLog)(level=log_level)
        # This guard authorizes only the ordinary disposable fixture directory.
        log.open(path, lambda fd, st: st.st_dev == self.root.stat().st_dev)
        self.logs.append(log)
        screen = stream if stream is not None else io.StringIO()
        ui = terminal_ui.UI("never", screen, output=display, log=log)
        runner = fixture_runner(ui, heartbeat=heartbeat)
        runner.ui.output = display
        return runner, screen, log, path

    def test_normal_display_hides_json_but_default_debug_log_has_exact_body(self):
        body = json.dumps({"fixture": "JSON-EVIDENCE-UNIQUE", "large_integer": 9007199254740993}) + "\n"
        script = self.script("import sys\nsys.stdout.write(%r)\n" % body)
        runner, screen, log, path = self.pipeline()
        result = runner.run([script, "--output-format=json"])
        log.close()
        self.assertEqual(log.level, "debug")
        self.assertEqual(result.stdout, body)
        self.assertEqual(command_output.parse_json(result)["large_integer"], 9007199254740993)
        self.assertNotIn("JSON-EVIDENCE-UNIQUE", screen.getvalue())
        self.assertNotIn("--output-format=json", screen.getvalue())
        evidence = path.read_text()
        self.assertEqual(stream_bytes(path), body.encode())
        self.assertEqual(stream_bytes(path).count(b"JSON-EVIDENCE-UNIQUE"), 1)
        self.assertEqual([row["payload"]["status"] for row in events(path)
                          if row["kind"] == "command.terminal"], [0])
        self.assertNotIn("\x1b", evidence)

    def test_readable_screen_and_normal_log_keep_independent_human_detail(self):
        script = self.script("print('NATIVE-DETAIL-ONLY-IN-LOG')\n")
        runner, screen, log, path = self.pipeline(display="concise", log_level="normal")
        runner.run([script])
        log.close()
        self.assertNotIn("NATIVE-DETAIL-ONLY-IN-LOG", screen.getvalue())
        self.assertNotIn("NATIVE-DETAIL-ONLY-IN-LOG", path.read_text())
        self.assertNotIn("status=0", screen.getvalue())

    def test_native_screen_does_not_force_native_detail_into_readable_log(self):
        script = self.script("print('NATIVE-DETAIL-ONLY-ON-SCREEN')\n")
        runner, screen, log, path = self.pipeline(display="verbose", log_level="concise")
        runner.run([script])
        log.close()
        self.assertIn("NATIVE-DETAIL-ONLY-ON-SCREEN", screen.getvalue())
        self.assertNotIn("NATIVE-DETAIL-ONLY-ON-SCREEN", path.read_text())
        self.assertNotIn("status=0", path.read_text())

    def test_stream_boundaries_and_split_utf8_preserve_every_raw_byte(self):
        script = self.script("import os,time\nos.write(1,b'OUT-\\xce')\ntime.sleep(.04)\n"
                             "os.write(1,b'\\xa9-END\\n')\ntime.sleep(.04)\n"
                             "os.write(2,b'STDERR-EVIDENCE\\x1b[2J\\rEND\\n')\n")
        runner, screen, log, path = self.pipeline()
        result = runner.run([script])
        log.close()
        self.assertEqual(result.stdout, "OUT-Ω-END\n")
        self.assertEqual(result.stderr, "STDERR-EVIDENCE\x1b[2J\rEND\n")
        evidence = path.read_text()
        self.assertEqual(stream_bytes(path), result.stdout.encode())
        self.assertEqual(stream_bytes(path, "stderr"), result.stderr.encode())
        self.assertNotIn("\x1b", evidence)
        self.assertNotIn("\r", evidence)

    def test_quiet_inspection_still_logs_command_status_and_json(self):
        script = self.script("print('{\"inspection\":\"QUIET-COMPLETE-EVIDENCE\"}')\n")
        runner, screen, log, path = self.pipeline()
        with runner.ui.inspection():
            result = runner.run([script, "--json=o"], display=False, announce=False)
        log.close()
        self.assertEqual(screen.getvalue(), "")
        evidence = path.read_text()
        self.assertIn(script, evidence)
        self.assertIn(b"QUIET-COMPLETE-EVIDENCE", stream_bytes(path))
        self.assertEqual([row["payload"]["status"] for row in events(path)
                          if row["kind"] == "command.terminal"], [0])
        self.assertEqual(result.returncode, 0)

    def test_full_log_does_not_hide_in_memory_capture_truncation(self):
        body = "BEGIN-RAW-OUTPUT-" + "x" * 500 + "-END-RAW-OUTPUT\n"
        script = self.script("import sys\nsys.stdout.write(%r)\n" % body)
        runner, _, log, path = self.pipeline(display="concise")
        runner.capture_limit = 32
        result = runner.run([script])
        log.close()
        self.assertTrue(result.truncated)
        self.assertEqual(result.stdout, body[-32:])
        self.assertEqual(stream_bytes(path), body.encode())
        with self.assertRaises(runtime_errors.CheckError):
            command_output.parse_json(result)

    def test_real_pty_dd_shaped_progress_updates_in_place_and_keeps_native_footer(self):
        # Emits read-like progress only; no files/devices are opened by the child.
        body = """import os,time
for i in range(1,8):
    time.sleep(.22)
    os.write(2, ('\\r%d bytes (fixture) copied, %.2f s, 1 MB/s' % (i*512,i*.22)).encode())
os.write(2,b'\\n7+0 records in\\n7+0 records out\\n3584 bytes (fixture) copied, 1.54 s, 1 MB/s\\n')
"""
        script = self.script(body, "dd")
        terminal = Terminal(columns=80)
        self.addCleanup(terminal.close)
        with mock.patch.dict(os.environ, {"TERM": "xterm-256color"}):
            runner, _, log, path = self.pipeline(stream=terminal.stream, heartbeat=.25)
            result = runner.run([script, "if=/SYNTHETIC-ONLY", "of=/dev/null", "iflag=direct,fullblock,count_bytes", "count=3584", "status=progress"])
            visible = terminal.read()
        log.close()
        self.assertEqual(result.returncode, 0)
        self.assertGreaterEqual(visible.count("\r\x1b[K"), 2)
        self.assertIn("Host read", visible)
        self.assertNotIn("still active", visible[visible.index("\r\x1b[KHost read"):])
        self.assertEqual(visible.count("7+0 records in"), 1)
        self.assertEqual(visible.count("7+0 records out"), 1)
        self.assertIn("3584 bytes (fixture) copied, 1.54 s, 1 MB/s", visible)
        self.assertNotIn("\\x0d", visible)
        self.assertNotIn("Exit status: 0", visible)
        self.assertIn("Host read", visible)
        evidence = path.read_text()
        self.assertNotIn("\x1b", evidence)
        self.assertIn(b"512 bytes", stream_bytes(path, "stderr"))
        self.assertIn(b"7+0 records in\n7+0 records out", stream_bytes(path, "stderr"))
        self.assertEqual(stream_bytes(path, "stderr").count(b"\r512 bytes"), 1)
        self.assertIn("reported=3584 bytes; total=3584 bytes", evidence)
        self.assertEqual([row["payload"]["status"] for row in events(path)
                          if row["kind"] == "command.terminal"], [0])

    def test_real_optional_query_retry_keeps_both_commands_statuses_and_bodies(self):
        script = self.script("""import sys
if '-H' in sys.argv:
    print('id-ctrl: unknown option -H',file=sys.stderr)
    raise SystemExit(2)
print('IDENTIFY-FIXTURE-COMPLETE')
""", "nvme")
        runner, screen, log, path = self.pipeline()
        dev = models.Device("/dev/nvme999n1", serial="FIXTURE-ONLY", model="OPTIONAL FIXTURE",
                        protocol="nvme", media="ssd", logical=512, physical=512,
                        size=4*constants.GIB, controller="/dev/nvme999", nsid=1,
                        selftest_supported=False)
        ex = execution_flow.Execution(dev, models.Config(job_check="yes"), runner, mock.Mock(), runner.ui)
        real_which = shutil.which
        def fixture_which(name, **kwargs):
            return script if name == "nvme" else real_which(name, **kwargs)
        with mock.patch.object(shutil, "which", side_effect=fixture_which):
            result = ex.optional(["nvme", "id-ctrl", "/dev/nvme999", "-H"])
        log.close()
        self.assertEqual(result.returncode, 0)
        self.assertEqual(len(runner.history), 2)
        self.assertEqual(runner.history[0], ["nvme", "id-ctrl", "/dev/nvme999", "-H"])
        self.assertEqual(runner.history[1], ["nvme", "id-ctrl", "/dev/nvme999"])
        evidence = path.read_text()
        self.assertIn("unknown option -H", evidence)
        self.assertIn("IDENTIFY-FIXTURE-COMPLETE", evidence)
        rows = events(path)
        terminals = [row for row in rows if row["kind"] == "command.terminal"]
        starts = [row for row in rows if row["kind"] == "command.start"]
        self.assertEqual([row["payload"]["status"] for row in terminals], [2, 0])
        self.assertLess(terminals[0]["sequence"], starts[1]["sequence"])
        self.assertIn("compatibility", screen.getvalue())
        self.assertNotIn("IDENTIFY-FIXTURE-COMPLETE", screen.getvalue())
        self.assertEqual(stream_bytes(path, "stdout"), b"IDENTIFY-FIXTURE-COMPLETE\n")
        self.assertNotIn("$ nvme id-ctrl /dev/nvme999 -H", screen.getvalue())
        self.assertTrue(ex.outcome.diagnostic_notes)

    def test_log_failure_during_native_chunk_reaps_child_and_blocks_next_launch(self):
        script = self.script("import os,time\nos.write(1,b'FAIL-NATIVE-LOG-WRITE\\n')\ntime.sleep(30)\n")
        # Inject the fault before the audit worker is forked. Patching an
        # unrelated parent-process os.write after fork cannot affect its child.
        class NativeFailureLog(journal_store.EvidenceLog):
            def _write_bytes_direct(self, data):
                if b'"kind":"command.output"' in bytes(data):
                    raise OSError(errno.ENOSPC, "synthetic evidence volume full")
                return super()._write_bytes_direct(data)
        runner, _, log, _ = self.pipeline(log_class=NativeFailureLog)
        original_popen = subprocess.Popen
        children = []

        def record_child(*args, **kwargs):
            child = original_popen(*args, **kwargs)
            children.append(child)
            return child

        old_int, old_term = signal.getsignal(signal.SIGINT), signal.getsignal(signal.SIGTERM)
        try:
            with mock.patch.object(subprocess, "Popen", side_effect=record_child), \
                    mock.patch("sys.stderr", io.StringIO()) as fallback:
                with self.assertRaisesRegex(runtime_errors.CheckError, "log failed"):
                    runner.run([script])
                self.assertTrue(log.failed)
                self.assertTrue(runner.ui.log_failed)
                self.assertTrue(runner.ui.audit_failed)
                self.assertFalse(runner.ui.output_failed)
                self.assertEqual(len(children), 1)
                self.assertIsNotNone(children[0].poll())
                self.assertIsNone(runner.active)
                self.assertIn("Evidence log failed", fallback.getvalue())
                with self.assertRaisesRegex(runtime_errors.CheckError, "disabled"):
                    runner.run([sys.executable, "-c", "pass"])
                self.assertEqual(len(children), 1)
            self.assertIs(signal.getsignal(signal.SIGINT), old_int)
            self.assertIs(signal.getsignal(signal.SIGTERM), old_term)
        finally:
            for child in children:
                if child.poll() is None:
                    with contextlib.suppress(ProcessLookupError):
                        os.killpg(child.pid, signal.SIGTERM)
                child.wait(timeout=5)
                for pipe in (child.stdout, child.stderr):
                    if pipe and not pipe.closed:
                        pipe.close()


class OptionalDiagnosticExecutionTests(unittest.TestCase):
    def execution(self, responses):
        ui = terminal_ui.UI("never", io.StringIO())
        dev = models.Device("/dev/nvme999n1", model="OPTIONAL FIXTURE", serial="FIXTURE-ONLY-999",
                        protocol="nvme", media="ssd", logical=512, physical=512, size=4*constants.GIB,
                        controller="/dev/nvme999", nsid=1, selftest_supported=False)
        cfg = models.Config(job_check="yes", allow_destructive=True, recovery="auto")
        runner = ModelRunner(dev)
        runner.ui = ui
        pending = iter(responses)
        def run(argv, **kwargs):
            result = next(pending)
            result.argv = list(argv)
            runner.history.append(list(argv))
            # Queue only invented output, but retain it at the same immutable
            # command boundary used by the real runner before interpreting it.
            return runner.command_finished(result, runner.command_started(argv))
        runner.run = mock.Mock(side_effect=run)
        return execution_flow.Execution(dev, cfg, runner, mock.Mock(), ui), runner, ui

    def result(self, code=0, text="", **flags):
        return models.CommandResult(["fixture-only"], code, stderr=text, **flags)

    def test_known_formatting_fallback_retains_branch_and_final_result(self):
        ex, runner, ui = self.execution([self.result(1, "id-ctrl: unknown option -H"), self.result(0, "IDENTIFY-OK")])
        argv = ["nvme", "id-ctrl", "/dev/nvme999", "-H"]
        result = ex.optional(argv)
        self.assertEqual(result.returncode, 0)
        self.assertEqual([call.args[0] for call in runner.run.call_args_list], [argv, argv[:-1]])
        self.assertTrue(ex.outcome.diagnostic_notes)
        self.assertIn("compatibility", ui.stream.getvalue())
        self.assertFalse(ex.outcome.failures)

    def test_at_most_two_alternatives_even_if_every_response_requests_more(self):
        ex, runner, _ = self.execution([self.result(1, "unknown option -H"),
                                        self.result(1, "unknown command 'id-ctrl'"),
                                        self.result(1, "unknown command 'id ctrl'")])
        result = ex.optional(["nvme", "id-ctrl", "/dev/nvme999", "-H"])
        self.assertEqual(result.returncode, 1)
        self.assertEqual(runner.run.call_count, 3)
        self.assertTrue(ex.outcome.warnings)
        self.assertTrue(any(item["state"] == "unresolved" for item in ex.outcome.findings))
        self.assertEqual(ex.conclude(), "DISKTEST ERROR — INCOMPLETE")

    def test_warning_in_successful_alternative_still_holds_progression(self):
        ex, runner, _ = self.execution([self.result(1, "unknown option -H"), self.result(0, "WARNING: unexplained controller response")])
        with self.assertRaises(runtime_errors.ReviewRequired):
            ex.optional(["nvme", "id-ctrl", "/dev/nvme999", "-H"])
        self.assertEqual(runner.run.call_count, 2)

    def test_failed_alternative_records_limitation_without_looping(self):
        ex, runner, _ = self.execution([self.result(1, "unknown option -H"), self.result(5, "Input/output error")])
        with self.assertRaises(runtime_errors.ReviewRequired):
            ex.optional(["nvme", "id-ctrl", "/dev/nvme999", "-H"])
        self.assertEqual(runner.run.call_count, 2)
        self.assertTrue(ex.outcome.warnings)
        self.assertTrue(ex.outcome.path_fault)
        self.assertTrue(any(item["state"] == "unresolved" for item in ex.outcome.findings))
        self.assertEqual(ex.conclude(), "DISKTEST ERROR — CONNECTION")

    def test_later_access_error_cannot_erase_an_observed_path_fault(self):
        ex, runner, _ = self.execution([self.result(1, "Permission denied")])
        ex.outcome.path_fault = True
        with self.assertRaises(runtime_errors.ReviewRequired):
            ex.optional(["nvme", "id-ctrl", "/dev/nvme999", "-H"])
        self.assertEqual(runner.run.call_count, 1)
        self.assertTrue(ex.outcome.path_fault)
        self.assertEqual(ex.conclude(), "DISKTEST ERROR — CONNECTION")

    def test_signal_timeout_and_truncation_never_trigger_retry(self):
        for flags in ({"interrupted": True}, {"timed_out": True}):
            with self.subTest(flags=flags):
                ex, runner, _ = self.execution([self.result(0, "unknown option -H", **flags)])
                with self.assertRaises(runtime_errors.Cancelled):
                    ex.optional(["nvme", "id-ctrl", "/dev/nvme999", "-H"])
                self.assertEqual(runner.run.call_count, 1)
        ex, runner, _ = self.execution([self.result(0, "partial output", truncated=True)])
        ex.optional(["nvme", "id-ctrl", "/dev/nvme999", "-H"])
        self.assertEqual(runner.run.call_count, 1)
        self.assertTrue(any("truncat" in note.lower() for note in ex.outcome.limitations))

    def test_required_writes_never_enter_optional_compatibility_retry(self):
        # Commands are owned by a synthetic-only ModelRunner, but their
        # endpoint and geometry must match this invocation's bound target.
        fixture, _, _ = self.execution([])
        device, endpoint = fixture.device, fixture.target()
        commands = [command_builders.zero_command(endpoint, device.size, device),
                    command_builders.fio_commands(device, endpoint, 0, constants.MIB, "sample")[0][0],
                    ["parted", "--script", endpoint, "mklabel", "gpt"]]
        for argv in commands:
            with self.subTest(argv=argv):
                ex, runner, _ = self.execution([self.result(1, "unknown option -H")])
                with mock.patch.object(command_contracts, "readonly_diagnostic_fallback", side_effect=AssertionError("Required command entered fallback")):
                    with self.assertRaises(runtime_errors.CheckError):
                        ex.required(argv)
                self.assertEqual(runner.run.call_count, 1)
                self.assertTrue(ex.outcome.mutation_attempted)


    def test_foreign_payload_target_refused_before_dispatch_or_optional_fallback(self):
        ex, runner, _ = self.execution([])
        argv = command_builders.zero_command("/SYNTHETIC-OTHER", ex.device.size, ex.device)
        with mock.patch.object(command_contracts, "readonly_diagnostic_fallback",
                               side_effect=AssertionError("Required write entered fallback")):
            with self.assertRaises(runtime_errors.CheckError):
                ex.required(argv)
        runner.run.assert_not_called()
        self.assertFalse(ex.outcome.mutation_attempted)


if __name__ == "__main__":
    unittest.main()
