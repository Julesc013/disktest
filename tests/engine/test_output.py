"""The plain display and test log must stay interchangeable."""
import io
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from disktest.output import Output
from .bench import Bench


class OperatorOutput(unittest.TestCase):
    def test_screen_and_export_match(self):
        job = Bench().run(["fictional"])
        self.assertEqual(job.logs[0], job.text)
        self.assertNotIn("\x1b", job.logs[0])
        for operation in ("Flush", "dd ", "Assessment", "Order", "PASS"):
            self.assertIn(operation, job.text)
        self.assertIn('"kind": "launch"', job.debug[0])
        self.assertIn('"kind": "return"', job.debug[0])

    def test_escape_and_late_export(self):
        with TemporaryDirectory() as temp, patch.dict(os.environ, {"TERM":"xterm", "NO_COLOR":""}):
            screen = io.StringIO()
            screen.isatty = lambda: True
            log = Output(temp, screen)
            log.heading("Before export")
            log.say("device\x1b[2J")
            log.enable_log(True)
            log.progress("12 / 100")
            log.say("Failed operation", "error")
            log.close()
            raw = (log.root / "order.log").read_text()
            self.assertNotIn("\x1b", raw)
            self.assertNotIn("12 / 100", raw)
            self.assertIn("Before export", raw)
            self.assertIn("Failed operation", raw)
            self.assertNotIn("\x1b[2J", screen.getvalue())
            self.assertIn("\x1b[31m", screen.getvalue())

    def test_diagnostics_full_stops_before_sample_but_reports(self):
        original = Output.heading
        def heading(log, title):
            if title == "Write and compare sample":
                log.debug.close()
                log.debug = open("/dev/full", "w", buffering=1)
            original(log, title)
        with patch.object(Output, "heading", heading):
            job = Bench().run(["fictional"])
        self.assertTrue(job.before == job.after)
        self.assertIn("Diagnostic", job.text)
        self.assertIn("Assessment", job.text)
        self.assertNotIn("PASS", job.text)
        self.assertEqual(job.code, 2)

    def test_debug_failed_on_write_announcement_must_prevent_that_write(self):
        original = Output.say
        def say(log, text, tone=""):
            if text.startswith("  Write 65,536 sample bytes"):
                log.debug.close()
                log.debug = open("/dev/full", "w", buffering=1)
            original(log, text, tone)
        with patch.object(Output, "say", say):
            job = Bench().run(["fictional"])
        self.assertIn("No new test writes", job.text)
        self.assertEqual(job.logs[0], job.text)
        self.assertTrue(job.before == job.after, "Sample written after diagnostic failure")
        self.assertNotIn("PASS", job.text)
        self.assertEqual(job.code, 2)

    def test_multiline_mount_cannot_inject_a_second_prompt(self):
        from disktest.output import visible
        self.assertNotIn("\n", visible("/media/ok\nERASE somebody else?"))

    def test_failure_explanation_survives_the_progress_summary(self):
        from disktest.command import Commands
        import sys
        with TemporaryDirectory() as tmp:
            screen = io.StringIO()
            log = Output(tmp, screen)
            log.enable_log(True)
            script = Path(tmp) / "simulate.py"
            script.write_text("import sys\nprint('dd: error reading: Input/output error\\n1+0 records in"
                              "\\n4096 bytes copied',file=sys.stderr)\nsys.exit(1)\n")
            result = Commands(log).run([sys.executable, "-IB", script], progress=True)
            log.close()
            self.assertEqual(result.code, 1)
            self.assertIn("Input/output error",screen.getvalue())
            self.assertEqual(screen.getvalue(),(log.root/"order.log").read_text())

    def test_eof_keeps_the_unanswered_question_in_the_transcript(self):
        import json
        job = Bench().run(["fictional"], "EXAMPLE\nBrand\ny\n")
        lines = [json.loads(raw) for raw in job.debug[0].splitlines()]
        human = "".join(item["text"]+"\n" for item in lines if item["kind"]=="human")
        self.assertEqual(job.preparations, 0)
        self.assertIn("Start [y/N]", job.text)
        self.assertEqual(human, job.text)

    def test_both_full_sinks_do_not_recurse(self):
        with TemporaryDirectory() as directory:
            screen = io.StringIO()
            log = Output(directory, screen)
            log.enable_log(True)
            for sink in ("human", "debug"):
                getattr(log, sink).close()
                setattr(log, sink, open("/dev/full", "w", buffering=1))
            log.say("Last observation")
            log.close()
            self.assertIn("Diagnostic storage unavailable", screen.getvalue())
            self.assertIn("Test log unavailable", screen.getvalue())
            self.assertTrue(log.delivery_failed)

    def test_export_full_matches_remaining_diagnostic_transcript(self):
        import json
        with TemporaryDirectory() as directory:
            screen = io.StringIO()
            log = Output(directory, screen)
            log.enable_log(True)
            log.human.close()
            log.human = open("/dev/full", "w", buffering=1)
            log.say("Current observation")
            log.close()
            rows = [json.loads(item) for item in (log.root / "debug.jsonl").read_text().splitlines()]
            lines = [item["text"] for item in rows if item["kind"] == "human"]
            self.assertEqual(lines, screen.getvalue().splitlines())
            self.assertEqual(lines[0], "Current observation")
            self.assertTrue(log.delivery_failed)

    def test_interrupted_start_keeps_the_displayed_prompt(self):
        with TemporaryDirectory() as tmp, patch("sys.stdin") as keyboard:
            screen = io.StringIO()
            output = Output(tmp, screen)
            output.enable_log(True)
            keyboard.readline.side_effect = KeyboardInterrupt()
            with self.assertRaises(KeyboardInterrupt):
                output.ask("Start [y/N] > ")
            output.say("Stopped")
            output.close()
            self.assertIn("Start [y/N]", screen.getvalue())
            self.assertEqual(screen.getvalue(), (output.root / "order.log").read_text())

    def test_successful_command_keeps_multiline_stderr(self):
        import sys
        from disktest.command import Commands
        with TemporaryDirectory() as tmp:
            screen = io.StringIO()
            output = Output(tmp, screen)
            result = Commands(output).run((sys.executable, "-IBS", "-c",
                "import sys; print('Warn', file=sys.stderr); print('OK', file=sys.stderr)"))
            output.close()
            self.assertEqual(result.code, 0)
            self.assertIn("    Warn\n    OK\n", screen.getvalue())

    def test_saved_log_survives_approval_eof_or_keyboard_cancel(self):
        from .bench import Bench
        real_ask = Output.ask

        def answer(log, question):
            if "Start [y/N]" in question and outcome == "interrupt":
                with patch("sys.stdin.readline", side_effect=KeyboardInterrupt()):
                    return real_ask(log, question)
            return real_ask(log, question)

        for outcome in ("eof", "interrupt", "decline"):
            for export in ("y", "n"):
                with self.subTest(outcome=outcome, export=export), patch.object(Output, "ask", answer):
                    answers = "Q\nExample\n" + export + "\n" + ("n\n" if outcome == "decline" else "")
                    job = Bench().run(["fictional"], answers)
                    self.assertIn("Start [y/N]", job.text)
                    self.assertEqual(job.code, 2)
                    self.assertEqual(job.preparations, 0)
                    self.assertTrue(job.before == job.after)
                    self.assertEqual(job.logs, [job.text] if export == "y" else [])

    def test_successful_progress_keeps_early_warning_without_copying_all_updates(self):
        from disktest.command import Commands
        import sys
        with TemporaryDirectory() as tmp:
            screen = io.StringIO()
            output = Output(tmp, screen)
            output.enable_log(True)
            script = Path(tmp) / "transfer.py"
            script.write_text("import sys, time\nprint('dd: warning: transfer recovered',file=sys.stderr)\n"
                              "for i in range(4):\n"
                              "    sys.stderr.write(('\\r4096 bytes (4 KB) copied, 1 s' * 250))\n"
                              "    sys.stderr.flush()\n    time.sleep(.03)\n"
                              "print('\\n1+0 records in\\n4096 bytes copied',file=sys.stderr)\n")
            reply = Commands(output).run([sys.executable, "-IBS", script], progress=True)
            output.close()
            self.assertEqual(reply.code, 0)
            self.assertIn("warning: transfer recovered", screen.getvalue())
            self.assertIn("warning: transfer recovered", reply.err)
            self.assertLess(screen.getvalue().count("4096 bytes"), 3)
            self.assertEqual(screen.getvalue(), (output.root / "order.log").read_text())

    def test_declining_missing_health_keeps_the_requested_log_without_start(self):
        from dataclasses import replace
        from .bench import Bench
        for save in ("y", "n"):
            job = Bench()
            observe = job.observe
            job.observe = lambda *args: replace(observe(*args), fields={})
            job.run(["fictional"], "Q\nBrand\n" + save + "\nn\n")
            self.assertEqual(job.code, 2)
            self.assertEqual(job.preparations, 0)
            self.assertIn("Continue without usable health", job.text)
            self.assertNotIn("Start [y/N]", job.text)
            self.assertEqual(job.logs, [job.text] if save == "y" else [])

    def test_narrow_terminal_preserves_full_fields_and_no_colour(self):
        with TemporaryDirectory() as temp, patch.dict(os.environ, {"TERM": "xterm", "NO_COLOR": "1"}):
            screen = io.StringIO()
            screen.isatty = lambda: True
            output = Output(temp, screen)
            output.width = 32
            output.enable_log(True)
            value = "unit-with-a-very-long-identity-Ω" * 2
            output.field("Identity", value)
            output.close()
            self.assertEqual(screen.getvalue(), "  Identity\n    " + value + "\n")
            self.assertEqual(screen.getvalue(), (output.root / "order.log").read_text())

    def test_lost_export_at_close_never_reports_success(self):
        import json
        original = Output.close

        def fail(log, *args):
            if log.human:
                real = log.human.close

                def error():
                    real()
                    raise OSError("simulated close error")

                log.human.close = error
            return original(log, *args)

        with patch.object(Output, "close", fail):
            job = Bench().run(["fictional"])
        self.assertIn("Test log unavailable", job.text)
        self.assertEqual(job.code, 2)
        row = json.loads(job.debug[0].splitlines()[-1])
        self.assertEqual((row["human"], row["intended_exit"]), ("failed", 2))

    def test_estimates_are_complete_throttled_and_never_settled_work(self):
        from disktest.command import transfer_hint
        line = b"\r2097152 bytes (2.1 MB, 2.0 MiB) copied, 1 s, 2.1 MB/s"
        for cut in range(1, len(line)):
            with self.subTest(cut=cut):
                self.assertIsNone(transfer_hint(line[:cut]))
                self.assertEqual(transfer_hint(line[:cut]+line[cut:]), line[1:].decode())
        self.assertIsNone(transfer_hint(b"warning 22 bytes copied\r512 bytes (512 B)"))
        screen = io.StringIO()
        screen.isatty = lambda: True
        log = Output(None, screen, defer=True)
        log.width = 90
        with patch("disktest.output.time.monotonic", side_effect=[1, 1.1, 1.3, 1.6]):
            for hint in ("a", "b", "c", "c"):
                log.progress("unconfirmed " + hint)
        self.assertEqual(screen.getvalue().count("unconfirmed"), 2)
        self.assertNotIn("unconfirmed b", screen.getvalue())
        log.say("Read 128 of 256 bytes")
        self.assertEqual(log.early, ["Read 128 of 256 bytes"])


class TestLogDefaults(unittest.TestCase):
    def test_blank_log_choice_saves_but_blank_start_never_writes(self):
        for answer, save in (("", True), ("yes", True), ("no", False), ("?\n", True)):
            job = Bench().run(["fictional"], "QO1\nBrand\n" + answer + "\n\n")
            self.assertIn("Save test log [Y/n]", job.text)
            self.assertLess(job.text.index("/order.log"), job.text.index("Save test log"))
            self.assertEqual(job.text.count("Save test log"), 1 + ("?" in answer))
            self.assertEqual(bool(job.logs), save)
            self.assertTrue(job.debug)
            self.assertEqual(job.preparations, 0)
            self.assertEqual(job.before, job.after)

    def test_test_log_holds_full_long_fields_and_fits_80_cells(self):
        from disktest.terminal import cells
        with TemporaryDirectory() as tmp:
            screen = io.StringIO()
            out = Output(tmp, screen)
            out.width = 200
            label = "界" * 53 + "tail"
            out.field("Serial", label)
            out.enable_log(True)
            out.say("A" * 209)
            out.close()
            self.assertIn(label, screen.getvalue())
            saved = (out.root / "order.log").read_text()
            self.assertLessEqual(max(map(cells, saved.splitlines())), 80)
            self.assertIn(label, "".join(saved.split()))
            self.assertIn("A" * 209, "".join(saved.split()))

    def test_display_cap_can_be_narrower_than_the_saved_log(self):
        screen = io.StringIO()
        out = Output(None, screen, defer=True, display_width=60)
        out.say("A" * 72)
        self.assertEqual([len(x) for x in screen.getvalue().splitlines()], [60, 12])
        self.assertEqual(out.early, ["A" * 72])
