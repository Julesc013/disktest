"""Terminal and independent evidence-routing regressions; no storage access."""
import contextlib
import fcntl
import importlib.util
import io
import os
from pathlib import Path
import re
import struct
import sys
import termios
import tty
import unittest
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
    sys.path.insert(0, str(ROOT / "source"))
import shlex
import shutil
import time
from disktest import events
from disktest import runtime_errors
from disktest import terminal_ui
from disktest import text_formatting



class MemoryLog:
    def __init__(self):
        self.rows = []
        self.failed = False
        self.events = events.EventStream(self.accept_event)

    def accept_event(self, event):
        record = event.as_dict()
        if record["kind"] == "message":
            self.write(record["payload"]["text"], record["category"])

    def write(self, text, category="display"):
        self.rows.append((category, text))


class Terminal:
    """A real PTY, with exact byte capture and controllable window dimensions."""
    def __init__(self, columns=80, lines=24, encoding="utf-8"):
        self.master, self.slave = os.openpty()
        tty.setraw(self.slave)
        os.set_blocking(self.master, False)
        self.stream = os.fdopen(os.dup(self.slave), "w", encoding=encoding, buffering=1)
        self.resize(columns, lines)

    def resize(self, columns, lines=24):
        fcntl.ioctl(self.slave, termios.TIOCSWINSZ, struct.pack("HHHH", lines, columns, 0, 0))

    def read(self):
        output = bytearray()
        while True:
            try:
                chunk = os.read(self.master, 65536)
            except BlockingIOError:
                break
            if not chunk:
                break
            output.extend(chunk)
        return output.decode("utf-8", "strict")

    def close(self):
        self.stream.close()
        os.close(self.master)
        os.close(self.slave)


class DisplayEvidenceTests(unittest.TestCase):
    def test_quiet_internal_evidence_reaches_debug_log_without_screen_flood(self):
        screen, log = io.StringIO(), MemoryLog()
        ui = terminal_ui.UI("never", screen, output="normal", log=log)
        with ui.inspection():
            ui.say("$ smartctl --json=o -x /SYNTHETIC")
            ui.log_native('{"serial":"fixture"}\n', machine=True)
            ui.raw('{"serial":"fixture"}\n', log=False)
        self.assertEqual(screen.getvalue(), "")
        self.assertEqual([category for category, _ in log.rows], ["debug", "debug"])
        self.assertIn('"serial":"fixture"', log.rows[-1][1])

    def test_streamed_native_evidence_is_not_logged_twice(self):
        screen, log = io.StringIO(), MemoryLog()
        ui = terminal_ui.UI("never", screen, log=log)
        ui.log_native("Full human SMART result\n")
        ui.raw("Full human SMART result\n", log=False)
        self.assertEqual(screen.getvalue(), "Full human SMART result\n")
        self.assertEqual(log.rows, [("native", "Full human SMART result\n")])

    def test_color_does_not_enter_log_and_native_controls_are_visible(self):
        screen, log = io.StringIO(), MemoryLog()
        ui = terminal_ui.UI("always", screen, log=log)
        ui.section("Final evidence")
        ui.say("Coverage complete", "PASS")
        ui.raw("Model \x1b[2J\r\x00\u202eSN\n")
        self.assertIn("\x1b[1;32m", screen.getvalue())
        evidence = "".join(text for _, text in log.rows)
        self.assertNotIn("\x1b", evidence)
        self.assertNotIn("\r", evidence)
        self.assertIn("\\x1b[2J\\x0d\\x00\\u202eSN", evidence)

    def test_ascii_stream_escapes_unrepresentable_evidence_without_failing(self):
        class ASCIIStream(io.StringIO):
            @property
            def encoding(self):
                return "ascii"
            def write(self, value):
                value.encode("ascii", "strict")
                return super().write(value)
        screen, log = ASCIIStream(), MemoryLog()
        ui = terminal_ui.UI("never", screen, log=log)
        ui.raw("Model Ω —\n")
        ui.say("Conclusion Ω", "PASS")
        self.assertFalse(ui.output_failed)
        self.assertIn("\\u03a9", screen.getvalue())
        self.assertIn("Ω", "".join(text for _, text in log.rows))

    def test_log_failure_latches_and_later_summary_is_best_effort(self):
        class BrokenLog(MemoryLog):
            def write(self, text, category="display"):
                self.failed = True
                raise OSError("synthetic log volume full")
        ui = terminal_ui.UI("never", io.StringIO(), log=BrokenLog())
        fallback = io.StringIO()
        with mock.patch("sys.stderr", fallback):
            with self.assertRaises(runtime_errors.CheckError):
                ui.say("Beginning stage")
            self.assertTrue(ui.audit_failed)
            self.assertFalse(ui.output_failed)
            self.assertTrue(ui.log_failed)
            ui.say("FINAL CONCLUSION — INCOMPLETE", "WARN")
        self.assertIn("AUDIT LOG FAILED", fallback.getvalue())
        self.assertIn("INCOMPLETE", ui.stream.getvalue())

    def test_command_argv_stays_exact_on_narrow_screen_and_in_log(self):
        command = "$ fio --filename=/SYNTHETIC --size=1073741824 --verify=crc32c"
        output, log = io.StringIO(), MemoryLog()
        with mock.patch.object(shutil, "get_terminal_size", return_value=os.terminal_size((40, 24))):
            ui = terminal_ui.UI("never", output, log=log)
            ui.say(command)
        self.assertEqual(len(output.getvalue().splitlines()), 1)
        self.assertEqual(output.getvalue().split("$ ", 1)[1], command[2:] + "\n")
        self.assertEqual(shlex.split(output.getvalue().split("$ ", 1)[1]), shlex.split(command[2:]))
        self.assertEqual(len(log.rows), 1)
        self.assertIn(command + "\n", log.rows[0][1])

    def test_narrow_fields_and_wide_character_prose_keep_all_evidence(self):
        output = io.StringIO()
        value = "Model " + "界" * 25 + " serial=" + "A" * 45
        with mock.patch.object(shutil, "get_terminal_size", return_value=os.terminal_size((40, 24))):
            ui = terminal_ui.UI("never", output)
            ui.field("Identity", value)
            ui.text("1. " + value)
        self.assertEqual(len(output.getvalue().splitlines()), 2)  # canonical logical lines, redirected output
        self.assertEqual(output.getvalue().count("界"), 50)
        self.assertEqual(output.getvalue().count("A"), 90)

    def test_question_is_logged_with_answer_and_unknown_default_stays_unknown(self):
        log = MemoryLog()
        ui = terminal_ui.UI("never", io.StringIO(), log=log)
        with mock.patch("builtins.input", return_value=""):
            result = ui.question("Work-order check", "unsure", ("yes", "no", "unsure"))
        self.assertEqual(result, "unsure")
        self.assertIn("Work-order check [Unsure]: ", log.rows[-1][1])
        self.assertTrue(any("Yes [y] | No [n] | Unsure" in text for _category, text in log.rows))

    def test_short_window_prompt_does_not_overrun_or_turn_help_into_yes(self):
        output, prompts = io.StringIO(), []
        answers = iter(["what does this mean?", "no"])
        def answer(prompt):
            prompts.append(prompt)
            return next(answers)
        with mock.patch.object(shutil, "get_terminal_size", return_value=os.terminal_size((24, 8))), mock.patch("builtins.input", side_effect=answer):
            ui = terminal_ui.UI("never", output)
            result = ui.question("Start the procedure for this identified device", "no", ("yes", "no", "commands", "settings", "back"), help_text="No starts no work.")
        self.assertEqual(result, "no")
        self.assertTrue(all(text_formatting.display_cells(prompt) <= 24 for prompt in prompts))
        self.assertIn("No starts no work.", output.getvalue())


class LiveProgressTests(unittest.TestCase):
    def setUp(self):
        self.terminal = Terminal()
        self.addCleanup(self.terminal.close)
        self.environment = mock.patch.dict(os.environ, {"TERM": "xterm-256color"}, clear=True)
        self.environment.start()
        self.addCleanup(self.environment.stop)

    def test_real_pty_progress_updates_one_row_and_finishes_before_message(self):
        ui = terminal_ui.UI("never", self.terminal.stream)
        for done in (10, 20, 30):
            ui.transfer(done, 100, 2, force=True)
        first = self.terminal.read()
        self.assertEqual(first.count("\r\x1b[K"), 3)
        self.assertEqual(first.count("\n"), 0)  # current row only; short activity commits at its boundary
        ui.say("Stage complete", "PASS")
        ending = self.terminal.read()
        self.assertTrue(ending.startswith("\r\x1b[K"))
        self.assertIn("Stage complete", ending)
        self.assertFalse(ui._progress_active)

    def test_narrow_live_rows_fit_and_resize_recovers_capability(self):
        ui = terminal_ui.UI("never", self.terminal.stream)
        for width in (80, 40, 20, 100):
            self.terminal.resize(width)
            ui.transfer(10 ** 12, 2 * 10 ** 12, 500, force=True)
            rendered = self.terminal.read()
            if width >= 32:
                self.assertTrue(ui.live)
                rows = rendered.split("\r\x1b[K")[1:]
                self.assertTrue(rows)
                self.assertTrue(all(text_formatting.display_cells(row.rstrip("\n")) <= width - 1 for row in rows))
            else:
                self.assertFalse(ui.live)
                self.assertNotIn("\x1b[K", rendered)
                self.assertFalse(ui._progress_active)
        ui.finish_progress()
        self.assertFalse(ui._progress_active)

    def test_dumb_and_unknown_term_do_not_emit_cursor_or_auto_color(self):
        for term in ("dumb", "unknown-terminal", ""):
            with self.subTest(term=term), mock.patch.dict(os.environ, {"TERM": term}, clear=True):
                ui = terminal_ui.UI("auto", self.terminal.stream)
                ui.section("Evidence")
                ui.transfer(1, 2, 1, force=True)
                self.assertFalse(ui.live)
                self.assertFalse(ui.color)
                self.assertNotIn("\x1b", self.terminal.read())

    def test_no_color_keeps_cursor_capability_and_plain_explicitly_disables_it(self):
        with mock.patch.dict(os.environ, {"NO_COLOR": "1"}):
            ui = terminal_ui.UI("auto", self.terminal.stream)
            self.assertFalse(ui.color)
            self.assertTrue(ui.live)
            ui.transfer(1, 2, 1, force=True, final=False)
            self.assertIn("\r\x1b[K", self.terminal.read())
            ui.finish_progress()
            self.terminal.read()
        ui = terminal_ui.UI("never", self.terminal.stream, progress="plain")
        ui.transfer(1, 2, 1, force=True, final=True)
        output = self.terminal.read()
        self.assertFalse(ui.live)
        self.assertNotIn("\x1b", output)

    def test_redirected_output_always_uses_append_only_progress(self):
        screen = io.StringIO()
        ui = terminal_ui.UI("auto", screen, progress="live")
        ui.transfer(1, 2, 1, force=True, final=True)
        self.assertFalse(ui.live)
        self.assertNotIn("\r", screen.getvalue())
        self.assertNotIn("\x1b", screen.getvalue())

    def test_log_sampling_independent_of_live_screen_and_final_counts_preserved(self):
        log = MemoryLog()
        ui = terminal_ui.UI("never", self.terminal.stream, log=log)
        with mock.patch.object(time, "monotonic", return_value=100):
            ui.transfer(100, 1000, 1)
        with mock.patch.object(time, "monotonic", return_value=102):
            ui.transfer(200, 1000, 2)
        with mock.patch.object(time, "monotonic", return_value=103):
            ui.transfer(1000, 1000, 3, final=True)
        output = self.terminal.read()
        self.assertEqual(output.count("\r\x1b[K"), 3)
        progress = [text for category, text in log.rows if category == "progress"]
        self.assertEqual(len(progress), 3)
        self.assertIn("200B/1000B", progress[1])
        self.assertIn("1000B/1000B", progress[-1])
        self.assertNotIn("\x1b", "".join(progress))
        self.assertNotIn("\r", "".join(progress))

    def test_last_progress_checkpoint_precedes_next_stage_message_in_log(self):
        log = MemoryLog()
        ui = terminal_ui.UI("never", self.terminal.stream, log=log)
        with mock.patch.object(time, "monotonic", return_value=100):
            ui.transfer(100, 1000, 1)
        with mock.patch.object(time, "monotonic", return_value=102):
            ui.transfer(200, 1000, 2)
            ui.say("Stage ended", "PASS")
        self.assertIn("200B/1000B", log.rows[-2][1])
        self.assertIn("Stage ended", log.rows[-1][1])

    def test_append_progress_retains_each_state_and_completion(self):
        screen = io.StringIO()
        ui = terminal_ui.UI("never", screen)
        with mock.patch.object(time, "monotonic", return_value=100):
            ui.progress("first")
        with mock.patch.object(time, "monotonic", return_value=101):
            ui.progress("intermediate")
        with mock.patch.object(time, "monotonic", return_value=116):
            ui.progress("checkpoint")
        with mock.patch.object(time, "monotonic", return_value=117):
            ui.progress("finished", final=True)
        self.assertIn("intermediate", screen.getvalue())
        self.assertEqual(len(screen.getvalue().splitlines()), 4)
        self.assertIn("finished", screen.getvalue())

    def test_no_transfer_does_not_force_redraw_on_every_short_probe(self):
        ui = terminal_ui.UI("never", self.terminal.stream)
        with mock.patch.object(time, "monotonic", return_value=100):
            ui.heartbeat("initial wait", transfer_quiet=.1)
        with mock.patch.object(time, "monotonic", return_value=100.2):
            ui.heartbeat("later wait", transfer_quiet=.1)
        output = self.terminal.read()
        self.assertIn("initial wait", output)
        self.assertNotIn("later wait", output)

    def test_observed_count_can_refresh_at_the_runner_heartbeat_interval(self):
        ui = terminal_ui.UI("never", self.terminal.stream)
        with mock.patch.object(time, "monotonic", return_value=100):
            ui.transfer(100, 1000, 1, force=True)
        with mock.patch.object(time, "monotonic", return_value=100.2):
            ui.heartbeat("too soon", transfer_quiet=.3)
        with mock.patch.object(time, "monotonic", return_value=100.5):
            ui.heartbeat("100/1000 B reported; result pending", transfer_quiet=.3)
        output = self.terminal.read()
        self.assertNotIn("too soon", output)
        self.assertIn("100/1000 B reported; result pending", output)

    def test_recent_transfer_observation_suppresses_duplicate_waiting_heartbeat(self):
        ui = terminal_ui.UI("never", self.terminal.stream)
        with mock.patch.object(time, "monotonic", return_value=100):
            ui.transfer(100, 1000, 1, force=True)
        with mock.patch.object(time, "monotonic", return_value=101):
            ui.heartbeat("waiting for native result")
        output = self.terminal.read()
        self.assertNotIn("waiting for native result", output)
        with mock.patch.object(time, "monotonic", return_value=116):
            ui.heartbeat("stop pending", force=True)
        self.assertIn("stop pending", self.terminal.read())

    def test_prompt_commits_live_row_before_collecting_input(self):
        ui = terminal_ui.UI("never", self.terminal.stream)
        ui.progress("half complete", force=True)
        self.terminal.read()
        with mock.patch("builtins.input", return_value="no"):
            self.assertEqual(ui.question("Continue", "no", ("yes", "no")), "no")
        ending = self.terminal.read()
        self.assertTrue(ending.startswith("\r\x1b[K"))
        self.assertIn("half complete", ending)
        self.assertTrue(ending.endswith("Yes [y] | No [n]\n"))
        self.assertFalse(ui._progress_active)

    def test_empty_incremental_decoder_chunk_does_not_close_live_row(self):
        ui = terminal_ui.UI("never", self.terminal.stream)
        ui.progress("half complete", force=True)
        self.terminal.read()
        ui.raw("")
        self.assertEqual(self.terminal.read(), "")
        self.assertTrue(ui._progress_active)

    def test_progress_write_failure_latches(self):
        class BrokenStream(io.StringIO):
            def write(self, text):
                raise BrokenPipeError("terminal closed")
        ui = terminal_ui.UI("never", BrokenStream())
        with mock.patch("sys.stderr", io.StringIO()):
            with self.assertRaises(runtime_errors.CheckError):
                ui.progress("progress")
        self.assertTrue(ui.output_failed)

    def test_unknown_elapsed_never_fabricates_rate_or_eta(self):
        for elapsed in (None, 0, float("nan"), float("inf")):
            with self.subTest(elapsed=elapsed):
                text = text_formatting.compact_transfer(10, 100, elapsed, 100)
                self.assertIn("ETA ?", text)
                self.assertNotIn("ETA ~", text)


if __name__ == "__main__":
    unittest.main()
