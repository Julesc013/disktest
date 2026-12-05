"""Actual shared prompt output, defaults and Enter-only approved-work pauses."""
import io
import os
import re
import unittest
from unittest import mock

import shutil
from disktest_core import events
from disktest_core import runtime_errors
from disktest_core import terminal_ui
from disktest_core import text_formatting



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


class ConsistentPromptTests(unittest.TestCase):
    def question(self, answers, default="no", choices=("yes", "no"), width=80,
                 color="never", label="Continue", show_choices=True):
        output, prompts, log = io.StringIO(), [], MemoryLog()
        pending = iter(answers)

        def answer(prompt):
            prompts.append(prompt)
            return next(pending)

        with mock.patch.object(shutil, "get_terminal_size", return_value=os.terminal_size((width, 24))), \
                mock.patch("builtins.input", side_effect=answer):
            ui = terminal_ui.UI(color, output, log=log)
            value = ui.question(label, default, choices, show_choices=show_choices)
        return value, output.getvalue(), prompts, log.rows

    def test_binary_defaults_and_short_answers_have_one_explicit_choice_line(self):
        for default in ("yes", "no"):
            for answer, expected in (("", default), ("y", "yes"), ("Y", "yes"),
                                     ("yes", "yes"), ("n", "no"), ("N", "no"), ("No", "no")):
                with self.subTest(default=default, answer=answer):
                    value, output, prompts, _ = self.question([answer], default=default)
                    self.assertEqual(value, expected)
                    self.assertEqual(output, "Yes [y] | No [n]\n")
                    self.assertEqual(prompts, ["Continue [" + default.title() + "]: "])
                    self.assertEqual(output.count("Yes [y]"), 1)
                    self.assertEqual(output.count("No [n]"), 1)
                    self.assertNotIn(" / ", prompts[0])

    def test_navigation_does_not_change_the_primary_binary_decision(self):
        choices = ("yes", "no", "commands", "settings", "back")
        for shown in (True, False):
            with self.subTest(show_choices=shown):
                value, output, prompts, _ = self.question(["commands"], choices=choices, show_choices=shown)
                self.assertEqual(value, "commands")
                self.assertEqual(prompts, ["Continue [No]: "])
                self.assertEqual(output, "Yes [y] | No [n] | Commands | Settings | Back [b]\n" if shown else "")

    def test_interrupt_starts_status_on_a_new_line_at_primary_and_quit_prompts(self):
        output = io.StringIO()
        ui = terminal_ui.UI("never", output)
        calls = []
        def answer(prompt):
            calls.append(prompt)
            output.write(prompt)
            if len(calls) <= 2:
                output.write("^C")
                raise KeyboardInterrupt()
            output.write("yes\n")
            return "yes"
        with mock.patch("builtins.input", side_effect=answer), self.assertRaises(runtime_errors.OperatorQuit):
            ui.question("Start this procedure", "no", ("yes", "no"))
        visible = output.getvalue()
        self.assertIn("[No]: ^C\nPaused at this question.", visible)
        self.assertIn("[No]: ^C\nStill paused.", visible)
        self.assertEqual(len(calls), 3)

    def test_narrow_questions_keep_default_and_all_label_words_without_overrun(self):
        label = "Continue with the approved changes for this target"
        for width in (8, 16, 24, 40, 80):
            with self.subTest(width=width):
                value, output, prompts, _ = self.question([""], width=width, label=label)
                self.assertEqual(value, "no")
                self.assertTrue(all(text_formatting.display_cells(line) <= width
                                    for line in output.splitlines() + prompts), (width, output, prompts))
                visible = output + "\n".join(prompts)
                compact = "".join(visible.split())
                self.assertIn("".join(label.split()), compact)
                self.assertIn("Yes[y]|No[n]", compact)
                self.assertIn("[No]:", compact)

    def test_prompt_emphasis_never_changes_words_or_plain_evidence(self):
        plain = self.question(["y"], color="never")
        colored = self.question(["y"], color="always")
        self.assertEqual(plain[0], colored[0])
        self.assertNotIn("\x1b", plain[2][0])
        self.assertIn("\x1b[1mYes [y] | No [n]\x1b[0m", colored[1])
        self.assertIn("\x1b[1;36mContinue [No]: ", colored[2][0])
        self.assertEqual(re.sub(r"\x1b\[[0-9;]*m", "", colored[2][0]), plain[2][0])
        self.assertEqual(plain[3], colored[3])
        self.assertEqual(colored[3][-1], ("display", "Continue [No]: y\n"))

    def test_help_and_invalid_answers_never_accept_a_binary_decision(self):
        value, output, prompts, rows = self.question(["?", "yesterday", ""])
        self.assertEqual(value, "no")
        self.assertEqual(len(prompts), 3)
        self.assertIn("Enter selects the bracketed choice. Back returns; q asks to quit.", output)
        self.assertIn("Choose a displayed option; ? for help.", output)
        self.assertTrue(any("yesterday" in row for _, row in rows))

    def test_nonbinary_settings_and_free_text_keep_their_meaning(self):
        value, output, prompts, _ = self.question([""], default="normal", choices=("compact", "normal", "debug"))
        self.assertEqual(value, "normal")
        self.assertEqual(output, "Compact | Normal | Debug\n")
        self.assertEqual(prompts, ["Continue [Normal]: "])
        for value in ("y", "n"):
            ui = terminal_ui.UI("never", io.StringIO())
            with mock.patch("builtins.input", return_value=value):
                self.assertEqual(ui.question("Identifier"), value)


class ApprovedStepPauseTests(unittest.TestCase):
    def test_enter_alone_resumes_without_an_authorization_question(self):
        ui = terminal_ui.UI("never", io.StringIO())
        with mock.patch("builtins.input", return_value="") as question:
            self.assertIsNone(ui.pause())
        question.assert_called_once_with("Next action [Continue]: ")

    def test_pause_does_not_treat_yes_or_no_as_a_new_authorization(self):
        output = io.StringIO()
        ui = terminal_ui.UI("never", output)
        with mock.patch("builtins.input", side_effect=["yes", "no", ""]) as question:
            self.assertIsNone(ui.pause())
        self.assertEqual(question.call_count, 3)
        self.assertEqual(output.getvalue().count("Press Enter to continue; q or Ctrl+C opens quit controls."), 2)

    def test_pause_stop_and_input_loss_do_not_resume(self):
        for answer in ("q", "quit", "stop", "exit", KeyboardInterrupt(), EOFError()):
            with self.subTest(answer=answer):
                log = MemoryLog()
                ui = terminal_ui.UI("never", io.StringIO(), log=log)
                answers = [answer] if isinstance(answer, EOFError) else [answer, "yes"]
                with mock.patch("builtins.input", side_effect=answers) as question, self.assertRaises(runtime_errors.Cancelled):
                    ui.pause()
                self.assertEqual(question.call_count, len(answers))
                self.assertTrue(any("Quit this run?" in prompt.args[0] for prompt in question.call_args_list)
                                or isinstance(answer, EOFError))

    def test_pause_back_returns_to_review_without_resuming(self):
        ui = terminal_ui.UI("never", io.StringIO())
        with mock.patch("builtins.input", return_value="back"), self.assertRaises(runtime_errors.Back):
            ui.pause()

    def test_pause_help_still_requires_enter(self):
        output = io.StringIO()
        ui = terminal_ui.UI("never", output)
        with mock.patch("builtins.input", side_effect=["?", ""]) as question:
            ui.pause(help_text="Completed work stays recorded; Enter resumes after fresh checks.")
        self.assertEqual(question.call_count, 2)
        self.assertIn("Completed work stays recorded", output.getvalue())


if __name__ == "__main__":
    unittest.main()
