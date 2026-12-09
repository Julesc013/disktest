"""0.6 native evidence framing and compact terminal regression tests.

Actual child processes emit fixture text only. No command opens a block device.
"""
import io
import json
import os
import shlex
import unittest
from unittest import mock

from journal_fixtures import events, messages, stream_bytes
import shutil
from disktest_core import command_builders
from disktest_core import command_output
from disktest_core import command_runner
from disktest_core import constants
from disktest_core import models
from disktest_core import operator_review
from disktest_core import simulation
from disktest_core import terminal_ui
from disktest_core import text_formatting

from test_display_05 import Terminal
import test_execution_05 as pipeline_fixture


class ProgressFramingTests(unittest.TestCase):
    def test_crlf_split_at_every_possible_boundary_keeps_each_progress_record(self):
        original = "\r512 bytes\r\n1024 bytes\r1536 bytes\n2+1 records in\n"
        expected = "\n512 bytes\n1024 bytes\n1536 bytes\n2+1 records in\n"
        for split in range(len(original) + 1):
            with self.subTest(split=split):
                first, cr = command_output.progress_log_chunk(original[:split])
                empty, cr = command_output.progress_log_chunk("", cr)
                second, cr = command_output.progress_log_chunk(original[split:], cr)
                self.assertEqual(first + empty + second, expected)
        output, cr = [], False
        for char in original:
            chunk, cr = command_output.progress_log_chunk(char, cr)
            output.append(chunk)
        self.assertEqual("".join(output), expected)

    def test_footer_retains_last_native_records_even_with_extra_transfer_messages(self):
        source = ("\r512 bytes copied, 1 s, 512 B/s\n"
                  "1+1 records in\n1+0 records out\n"
                  "1024 bytes copied, 2 s, 512 B/s\n"
                  "dd: failure while closing output\n"
                  "1024 bytes copied, 3 s, 341 B/s\n")
        self.assertEqual(command_output.dd_completion_text(source),
                         "1+1 records in\n1+0 records out\n1024 bytes copied, 3 s, 341 B/s\n")
        self.assertEqual(command_output.dd_completion_text("dd: device vanished\n"), "")


class NativePipelineTests(unittest.TestCase):
    def setUp(self):
        self.fixture = pipeline_fixture.RunnerEvidencePipelineTests(methodName="runTest")
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)

    def test_actual_native_partial_line_cannot_join_command_status(self):
        script = self.fixture.script("import os\nos.write(1,b'NO-FINAL-NEWLINE')\n")
        runner, screen, log, path = self.fixture.pipeline(display="verbose")
        result = runner.run([script])
        log.close()
        self.assertEqual(result.stdout, "NO-FINAL-NEWLINE")
        self.assertEqual(stream_bytes(path), b"NO-FINAL-NEWLINE")
        self.assertEqual([r["payload"]["status"] for r in events(path) if r["kind"] == "command.terminal"], [0])
        self.assertIn("NO-FINAL-NEWLINE\n", screen.getvalue())

    def test_partial_json_keeps_exact_capture_and_ends_before_audit_record(self):
        original = '{"reported_bytes":9007199254740993}'
        script = self.fixture.script("import os\nos.write(1,%r)\n" % original.encode())
        runner, screen, log, path = self.fixture.pipeline()
        with runner.ui.inspection():
            result = runner.run([script, "--json=o"], display=False, announce=False)
        log.close()
        self.assertEqual(result.stdout, original)
        self.assertEqual(command_output.parse_json(result)["reported_bytes"], 9007199254740993)
        self.assertEqual(screen.getvalue(), "")
        self.assertEqual(stream_bytes(path), original.encode())

    def test_cr_progress_is_printable_and_capture_and_final_evidence_are_unchanged(self):
        pieces = [b"\r512 bytes copied, 1 s, 512 B/s\r",
                  b"\n1024 bytes copied, 2 s, 512 B/s\r",
                  b"1536 bytes copied, 3 s, 512 B/s\n",
                  b"3+0 records in\n3+0 records out\n1536 bytes copied, 3 s, 512 B/s\n"]
        script = self.fixture.script("import os,time\nfor part in %r:\n    os.write(2,part)\n    time.sleep(.03)\n" % pieces, "dd")
        runner, screen, log, path = self.fixture.pipeline(display="verbose")
        result = runner.run([script] + command_builders.read_command("/SYNTHETIC-ONLY", 1536)[1:])
        log.close()
        self.assertEqual(result.stderr, b"".join(pieces).decode())
        self.assertEqual(stream_bytes(path, "stderr"), b"".join(pieces))
        self.assertNotIn("\r", path.read_text())
        self.assertEqual(screen.getvalue().count("3+0 records in"), 1)
        self.assertEqual(screen.getvalue().count("3+0 records out"), 1)
        self.assertIn("Command ended: status=0", screen.getvalue())

    def test_progress_event_cannot_join_a_native_fragment_in_log(self):
        runner, _, log, path = self.fixture.pipeline()
        runner.ui.log_native("partial native response", machine=True)
        runner.ui.transfer(512, 1024, 1, force=True)
        runner.ui.log_native("remaining native response\n", machine=True)
        log.close()
        evidence = messages(path)
        self.assertIn("partial native response", evidence)
        self.assertLess(evidence.index("partial native response"), evidence.index("Transfer"))
        self.assertIn("remaining native response\n", evidence)

    def test_failed_machine_command_is_announced_once_with_its_real_error(self):
        script = self.fixture.script("import sys\nprint('fatal: fixture device I/O error',file=sys.stderr)\nsys.exit(4)\n")
        runner, screen, log, _ = self.fixture.pipeline(display="verbose")
        argv = [script, "--json=o"]
        result = runner.run(argv)
        log.close()
        self.assertEqual(result.returncode, 4)
        self.assertEqual(screen.getvalue().count("$ " + shlex.join(argv)), 1)
        self.assertIn("fixture device I/O error", screen.getvalue())
        self.assertIn("status=4", screen.getvalue())

    def test_normal_workload_tools_stream_their_native_output(self):
        # Complete production argument shapes; each named executable is still a
        # disposable Python emitter and never opens the synthetic target.
        commands = {
            "parted": command_builders.partition_commands("/SYNTHETIC-ONLY", constants.MIB, 32 * constants.MIB)[0],
            "wipefs": command_builders.wipe_command("/SYNTHETIC-ONLY"),
            "mkfs.ext4": command_builders.mkfs_command("/SYNTHETIC-ONLY"),
            "mke2fs": command_builders.mkfs_command("/SYNTHETIC-ONLY", models.Config(command_backends={"mkfs": "mke2fs"})),
            "e2fsck": command_builders.fsck_command("/SYNTHETIC-ONLY"),
        }
        for command in ("parted", "wipefs", "mkfs.ext4", "mke2fs", "e2fsck"):
            with self.subTest(command=command):
                script = self.fixture.script("print('NATIVE-COMPLETION-%s')\n" % command, command)
                runner, screen, log, _ = self.fixture.pipeline(display="verbose")
                runner.run([script] + commands[command][1:])
                log.close()
                self.assertEqual(screen.getvalue().count("NATIVE-COMPLETION-" + command), 1)


class DiagnosticContextTests(unittest.TestCase):
    def test_early_smart_failure_survives_large_unrelated_phy_tail(self):
        native = ["smartctl fixture", "Identity verified", "Read background scan results log failed",
                  "SMART Health Status: OK"] + ["SAS port %d: no attached device" % i for i in range(80)]
        data = {"smartctl": {"output": native, "exit_status": 4}}
        output = io.StringIO()
        runner = command_runner.Runner(terminal_ui.UI("never", output))
        runner.remember_diagnostic(models.CommandResult(["smartctl", "--json=o", "-x", "/SYNTHETIC"], 4,
                                                    json.dumps(data)))
        runner.show_diagnostics()
        text = " ".join(output.getvalue().split())
        self.assertIn("Read background scan results log failed", text)
        self.assertNotIn("SAS port 79", text)
        self.assertNotIn("last 12", text)
        self.assertIn("Further diagnostic context", text)
        self.assertLess(len(output.getvalue().splitlines()), 25)

    def test_many_errors_remain_bounded_and_line_shortening_is_disclosed(self):
        lines = ["error: " + str(i) + " x" * 600 for i in range(100)]
        selected, shortened = command_output.diagnostic_excerpt(lines)
        self.assertTrue(shortened)
        self.assertLessEqual(len(selected), 16)
        self.assertTrue(all(line.endswith("[line shortened]") for line in selected))

    def test_unknown_failure_does_not_show_only_the_phy_tail(self):
        lines = ["Identity", "Mandatory report"] + ["unknown native line %s" % n for n in range(50)]
        selected, shortened = command_output.diagnostic_excerpt(lines)
        self.assertTrue(shortened)
        self.assertEqual(selected[0], "Identity")
        self.assertEqual(selected[-1], "unknown native line 49")
        self.assertIn("... middle of response omitted ...", selected)


class CompactCardTests(unittest.TestCase):
    def test_all_card_evidence_survives_real_terminal_widths(self):
        device = simulation.simulated_device("sata-hdd")
        device.rpm = 7200
        device.health = {"passed": True, "temperature": 29,
                         "attributes": {"5": 0, "197": 0, "198": 0, "199": 0}}
        expected = [device.path, device.model, device.serial, "7200 rpm", "29 C",
                    "Reallocated sectors: 0", "Pending sectors: 0", "Offline uncorrectable: 0",
                    "Interface CRC errors: 0"]
        with mock.patch.dict(os.environ, {"TERM": "xterm-256color"}):
            for width in (40, 80, 120, 160):
                with self.subTest(width=width):
                    terminal = Terminal(columns=width)
                    try:
                        ui = terminal_ui.UI("never", terminal.stream)
                        operator_review.print_device_card(device, ui)
                        output = terminal.read()
                    finally:
                        terminal.close()
                    self.assertTrue(all(text_formatting.display_cells(line) <= width for line in output.splitlines()))
                    normalized = " ".join(output.split())
                    for text in expected:
                        self.assertIn(text, normalized)
                    if width >= 80:
                        self.assertLessEqual(len(output.splitlines()), 20)

    def test_short_fields_use_one_line_in_a_40_column_terminal(self):
        output = io.StringIO()
        with mock.patch.object(shutil, "get_terminal_size", return_value=os.terminal_size((40, 24))):
            terminal_ui.UI("never", output).field("Device", "/dev/sde")
        self.assertEqual(len(output.getvalue().splitlines()), 1)
        self.assertIn("Device:", output.getvalue())
        self.assertIn("/dev/sde", output.getvalue())


if __name__ == "__main__":
    unittest.main()
