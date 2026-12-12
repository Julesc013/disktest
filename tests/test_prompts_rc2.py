"""RC2 prompt presentation and honest no-work summaries; no disk devices."""
import io
import copy
import os
from pathlib import Path
import re
import stat
import tempfile
import unittest
from unittest import mock

import dataclasses
import shutil
import sys
from disktest_core import command_runner
from disktest_core import constants
from disktest_core import execution_flow
from disktest_core import models
from disktest_core import journal as journal_store
from disktest_core import process_supervision
from disktest_core import recovery_control
from disktest_core import runtime_errors
from disktest_core import saved_settings
from disktest_core import settings
from disktest_core import simulation
from disktest_core import terminal_ui
from disktest_core import text_formatting
from disktest_core import version as version_module

from test_ui_09 import QuestionPTY
from test_workflow import execution
from test_recovery_085 import encode_record


class ShortPromptTests(unittest.TestCase):
    def fallback(self, label, default, choices=None, answer="", width=80, color="never", **kwargs):
        stream = io.StringIO()
        stream.isatty = lambda: True
        ui = terminal_ui.UI(color, stream, input_mode="line")
        def entered(prompt):
            stream.write(prompt)
            return answer
        with mock.patch("builtins.input", side_effect=entered), \
                mock.patch.object(sys, "stdin", io.StringIO()), \
                mock.patch.object(shutil, "get_terminal_size", return_value=os.terminal_size((width, 24))):
            result = ui.question(label, default, choices, **kwargs)
        return result, re.sub(r"\x1b\[[0-9;]*m", "", stream.getvalue())

    def test_options_once_before_short_safe_default_for_plain_and_color(self):
        choices = ("yes", "no", "options", "details", "change", "help", "quit")
        for width in (32, 60, 80, 120):
            for color in ("never", "always"):
                with self.subTest(width=width, color=color):
                    result, text = self.fallback("Start this procedure", "no", choices,
                                                 width=width, color=color)
                    self.assertEqual(result, "no")
                    self.assertTrue(text.endswith("Start this procedure [No]: "), text)
                    for option in ("Yes [y]", "No [n]", "Options [o]", "Details [d]", "Help [h]", "Quit [q]"):
                        self.assertEqual(text.count(option), 1, text)
                    self.assertNotIn("(Enter)", text)
                    self.assertNotIn("More:", text)
                    self.assertTrue(all(text_formatting.display_cells(line) <= min(width, 100) for line in text.splitlines()))

    def test_displayed_label_and_shortcut_work_in_line_mode(self):
        for answer in ("c", "Change drive", "change"):
            result, _ = self.fallback("Choose", "no", ("yes", "no", "change"), answer=answer)
            self.assertEqual(result, "change")

    def test_existing_menu_suppresses_duplicate_choice_strip(self):
        actions = (terminal_ui.UIAction("0", "Back", "0"), terminal_ui.UIAction("1", "Test coverage", "1"))
        result, text = self.fallback("Option group", "0", ("0", "1"), actions=actions, show_choices=False)
        self.assertEqual(result, "0")
        self.assertEqual(text, "Option group [Back]: ")

    def test_narrow_text_default_wraps_without_repeating_question_or_losing_identifier(self):
        default = "/dev/disk/by-id/" + "x" * 65
        result, text = self.fallback("Device", default, width=24)
        self.assertEqual(result, default)
        self.assertEqual(text.count("Device"), 1)
        self.assertIn("[" + default + "]:", text.replace("\n", ""))
        self.assertTrue(all(text_formatting.display_cells(line) <= 24 for line in text.splitlines()))

    def test_all_shared_freeform_formats_and_ranges_precede_short_question_once(self):
        labels = {spec.label for spec in settings.SETTING_SPECS if not spec.choices}
        labels.update(value[0] for value in settings.PARAMETERS.values() if not value[2])
        checked = []
        for original in sorted(labels):
            formats = re.fullmatch(r"(.+?)\s+\(([^()]*)\)", original)
            if not formats:
                continue
            label, accepted = formats.groups()
            with self.subTest(label=original):
                result, text = self.fallback(original, "kept")
                self.assertEqual(result, "kept")
                self.assertEqual(text, "Input: " + accepted + "\n" + label + " [kept]: ")
                checked.append(label)
        self.assertIn("Temperature safeguards", checked)
        self.assertIn("Self-test wait limit", checked)
        self.assertIn("Self-test wait", checked)
        self.assertIn("Read queue depth", checked)

    def test_pause_fallback_lists_skip_without_repeating_it_in_question(self):
        stream = io.StringIO()
        runner = object.__new__(command_runner.Runner)
        runner.ui = terminal_ui.UI("never", stream)
        runner._pause_controls()
        text = stream.getvalue()
        self.assertEqual(text.count("Skip step [s]"), 1)
        self.assertIn("Yes [y] | No [n] | Skip step [s]\nResume this run [No]:", text)
        self.assertNotIn("Other action:", text)

    def test_invalid_retry_warns_without_repeating_the_menu_or_hidden_aliases(self):
        stream = io.StringIO()
        ui = terminal_ui.UI("never", stream, input_mode="line")
        answers = iter(("banana", "no"))
        prompts = []
        with mock.patch.object(sys, "stdin", io.StringIO()), \
                mock.patch("builtins.input", side_effect=lambda prompt: prompts.append(prompt) or next(answers)):
            answer = ui.question("Start this procedure", "no", ("yes", "no", "commands", "edit"),
                                 actions=terminal_ui.UI.panel("", ("yes", "no")).actions)
        self.assertEqual(answer, "no")
        self.assertEqual(len(prompts), 2)
        self.assertEqual(stream.getvalue().count("Yes [y] | No [n]"), 2)
        self.assertIn("Choose a displayed option; ? for help.", stream.getvalue())
        self.assertNotIn("commands", stream.getvalue())
        self.assertNotIn("Choose yes", stream.getvalue())


class KeyboardPromptTests(unittest.TestCase):
    def start(self, statements, **kwargs):
        process = QuestionPTY(self, statements, **kwargs)
        self.addCleanup(process.close)
        return process

    def test_actions_precede_prompt_and_typed_choice_stays_on_input_line(self):
        process = self.start('value=ui.question("Start fixture", "no", ("yes","no"))\nprint("COMMITTED",value,flush=True)')
        process.wait("Start fixture [No]: ")
        initial = process.text
        self.assertLess(initial.index("Arrows/Tab"), initial.index("Yes [y]"))
        self.assertLess(initial.index("Yes [y]"), initial.index("Start fixture [No]: "))
        self.assertEqual(initial.count("Yes [y]"), 1)
        process.send("y")
        process.wait("Start fixture [Yes]: y")
        self.assertNotIn("Typed:", process.text)
        self.assertNotIn("COMMITTED", process.text)
        process.send("\r")
        process.wait("COMMITTED yes")
        process.wait("RESTORED True")

    def test_menu_navigation_reports_focused_action_without_duplicate_menu(self):
        process = self.start('ui.menu_item(1,"Test coverage")\nui.menu_item(0,"Back","Enter")\n'
            'value=ui.question("Option group","0",("0","1"),show_choices=False,'
            'actions=(d.UIAction("0","Back","0"),d.UIAction("1","Test coverage","1")))\n'
            'print("COMMITTED",value,flush=True)')
        process.wait("Option group [Back]: ")
        self.assertNotIn("Back [0]", process.text)
        self.assertEqual(process.text.count("Test coverage"), 1)
        process.send("\t")
        process.wait("Option group [Test coverage]: ")
        self.assertNotIn("Test coverage [1]", process.text)
        process.send("\r")
        process.wait("COMMITTED 1")
        process.wait("RESTORED True")

    def test_real_line_terminal_has_the_same_choices_and_safe_default(self):
        process = self.start('value=ui.question("Start fixture","no",("yes","no"))\n'
                             'print("COMMITTED",value,flush=True)', mode="line")
        process.wait("Start fixture [No]: ")
        self.assertIn("Yes [y] | No [n]\r\nStart fixture [No]: ", process.text)
        process.send("\n")
        process.wait("COMMITTED no")
        process.wait("RESTORED True")

    def test_approved_stage_pause_exposes_controls_and_quit_no_returns_before_resume(self):
        for mode, enter in (("auto", "\r"), ("line", "\n")):
            with self.subTest(mode=mode):
                process = self.start('ui.text("Stage complete: baseline")\nui.pause()\n'
                                     'print("RESUMED",flush=True)', mode=mode, width=80)
                process.wait("Next action [Continue]: ")
                initial = process.text
                for option in ("Continue [Enter]", "Back [b]", "Quit [q]"):
                    self.assertEqual(initial.count(option), 1)
                process.send("q" + enter)
                process.wait("Quit this run? [No]: ")
                process.send(enter)
                process.wait("Next action [Continue]: ", count=2)
                self.assertNotIn("RESUMED", process.text)
                process.send(enter)
                process.wait("RESUMED")
                process.wait("RESTORED True")

    def test_freeform_guidance_follows_controls_and_precedes_short_input(self):
        for mode, enter in (("auto", "\r"), ("line", "\n")):
            with self.subTest(mode=mode):
                process = self.start('print("VALUE",ui.question("Temperature safeguards (off, auto, or Celsius)","off"),flush=True)',
                                     mode=mode, width=80)
                process.wait("Temperature safeguards [off]: ")
                initial = process.text
                self.assertEqual(initial.count("Input: off, auto, or Celsius"), 1)
                self.assertLess(initial.index("Input:"), initial.index("Temperature safeguards [off]: "))
                self.assertNotIn("Temperature safeguards (", initial)
                if mode == "auto":
                    self.assertLess(initial.index("Enter: accept"), initial.index("Input:"))
                process.send("auto" + enter)
                process.wait("VALUE auto")
                process.wait("RESTORED True")

    def test_runner_line_controls_accept_displayed_skip_label_and_keep_enter_safe(self):
        for answer, expected in (("Skip step", "skip"), ("", "confirm"), ("banana", "invalid")):
            with self.subTest(answer=answer):
                process = self.start('with ui.control_input("Resume fixture",("yes","no","skip"),default="no",escape="no") as control:\n'
                    ' value=control.read()\nprint("ACTION",d.Runner._pause_choice(value),flush=True)', mode="line")
                process.wait("Resume fixture [No]: ")
                self.assertIn("Skip step [s]", process.text)
                process.send(answer + "\n")
                process.wait("ACTION " + expected)
                process.wait("RESTORED True")


class SummaryPresentationTests(unittest.TestCase):
    def test_no_host_work_does_not_imply_a_zero_write_or_retained_host_coverage(self):
        exe, _, _ = execution(profile="hdd")
        exe.device.diagnostic_gap = True
        for level in ("concise", "normal", "verbose", "debug"):
            with self.subTest(level=level):
                exe.ui.output = level
                exe.ui.stream.seek(0)
                exe.ui.stream.truncate()
                exe.summary()
                rendered = exe.ui.stream.getvalue()
                if level == "debug":
                    from journal_fixtures import events
                    rendered = "".join(row["payload"]["text"] for row in events(rendered)
                                       if row["kind"] == "message" and row["category"] == "display")
                text = " ".join(rendered.split())
                self.assertIn("not established; no host coverage credited", text)
                self.assertIn("No host coverage was credited.", text)
                self.assertNotIn("a zero write", text)
                self.assertNotIn("Completed host coverage remains", text)
                self.assertEqual(text.count("Full readback"), 1)
                self.assertEqual(text.count("Procedure:"), 0)  # no repeated plan heading in the result
        self.assertEqual(exe.outcome.read_bytes, 0)
        self.assertEqual(exe.outcome.written_bytes, 0)

    def test_real_write_caveat_and_partial_change_warning_remain_without_duplication(self):
        exe, _, _ = execution(profile="hdd")
        exe.outcome.mutation_attempted = True
        exe.outcome.partial_io_unknown = True
        exe.outcome.written_bytes = 4096
        exe.outcome.final_state = "incomplete operation: partial changes possible; no rollback"
        exe.ui.output = "normal"
        captured = []
        original = exe.ui.result
        def result(*args, **kwargs):
            captured.extend(kwargs["facts"])
            return original(*args, **kwargs)
        with mock.patch.object(exe.ui, "result", side_effect=result):
            exe.summary()
        changes = dict(captured)["Changes"]
        self.assertEqual(changes.count("partial changes possible"), 1)
        self.assertEqual(changes.count("no rollback"), 1)
        self.assertIn("unconfirmed changes receive no coverage credit", changes)
        self.assertIn("a zero write does not prove readback", dict(captured)["Full readback"])
        self.assertEqual(exe.outcome.written_bytes, 4096)

    def test_concise_summary_does_not_repeat_result_but_expanded_details_end_with_it(self):
        exe, _, _ = execution(profile="hdd")
        exe.ui.output = "concise"
        exe.summary()
        self.assertEqual(exe.ui.stream.getvalue().count("\nResult\n"), 1)
        exe.ui.stream.seek(0)
        exe.ui.stream.truncate()
        exe.summary(details=True)
        self.assertEqual(exe.ui.stream.getvalue().count("\nResult\n"), 1)
        self.assertLess(exe.ui.stream.getvalue().index("Completed work"), exe.ui.stream.getvalue().index("\nResult\n"))


class RC1SettingsMigrationTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="disktest-rc1-migration-")
        self.addCleanup(temporary.cleanup)
        self.log = journal_store.EvidenceLog(isolated=False)
        self.ui = terminal_ui.UI("never", io.StringIO(), log=self.log)
        self.runner = simulation.SimRunner("sata-hdd", self.ui)
        self.probe = simulation.SimProbe(self.runner, self.ui)
        self.device = self.probe.discover(self.runner.device.path, verbose=False)
        self.config = models.Config(simulate="sata-hdd", device=self.device.path, audited=True,
                                job_check="yes", allow_destructive=True, input_mode="line")
        self.log.open(Path(temporary.name) / "evidence.log.txt", lambda fd, info: stat.S_ISDIR(info.st_mode))
        self.addCleanup(self.log.close)
        with mock.patch.object(version_module, "VERSION", "0.9.0-rc.1"):
            journal = saved_settings.RecoveryJournal(self.log, self.runner, self.device, self.config, now=100)
            self.assertTrue(journal.checkpoint(stage="baseline", now=110))
            self.record = saved_settings.parse_recovery_record(Path(journal.path).read_bytes(), self.device, now=110)

    def test_exact_rc1_settings_keep_selection_semantics_but_restore_no_authority(self):
        original = dataclasses.replace(self.config, yes=True, approved_plan_digest="old-approval",
            exceptions=[{"confirmation": "old"}], _exception_activation={"pid": 1},
            command_backends={"old": "route"}, tool_features={"old": True}, tool_snapshot={"old": True},
            hotplug_confirmed=True, slot="old-slot", remove="scsi")
        for retries in (0, 2, 5):
            for recovery in ("auto", "ask", "stop"):
                record = copy.deepcopy(self.record)
                record["settings"]["values"].update(retries=retries, recovery=recovery, sample_bytes=512 * constants.MIB)
                with self.subTest(retries=retries, recovery=recovery), mock.patch.object(version_module, "VERSION", "0.9.0-rc.2"):
                    parsed = saved_settings.parse_recovery_record(encode_record(record), self.device, now=120)
                    restored = saved_settings.restore_recovery_settings(original, self.device, parsed)
                self.assertEqual((restored.retries, restored.recovery, restored.input_mode), (retries, recovery, "line"))
                self.assertEqual(restored.sample_bytes, 512 * constants.MIB)
                self.assertFalse(restored.yes or restored.audited or restored.allow_destructive)
                self.assertEqual(restored.approved_plan_digest, "")
                self.assertEqual(restored.job_check, "unknown")
                self.assertEqual(restored.exceptions, [])
                self.assertEqual(restored._exception_activation, {})
                self.assertEqual(restored.command_backends, {})
                self.assertEqual(restored.tool_features, {})
                self.assertIsNone(restored.tool_snapshot)
                self.assertEqual((restored.remove, restored.hotplug_confirmed, restored.slot), ("none", False, ""))
                fresh = execution_flow.Execution(self.device, restored, self.runner, self.probe, self.ui)
                self.assertEqual(fresh.outcome.completed, [])
                self.assertEqual(fresh.outcome.coverage, {})
                self.assertEqual(fresh.outcome.written_bytes, 0)
                controller = recovery_control.RecoveryController(restored, self.runner)
                self.assertEqual((controller.config.retries, controller.used), (retries, 0))
        self.assertTrue(original.yes and original.allow_destructive)

    def test_rc1_migration_rejects_unknown_candidates_and_changed_settings_shape(self):
        for version in ("0.9.0-rc.0", "0.9.0-rc.1-custom", "0.9.0-rc.3", "0.9.0-rc.999", "0.9.0"):
            record = copy.deepcopy(self.record)
            record["program_version"] = version
            with self.subTest(version=version), mock.patch.object(version_module, "VERSION", "0.9.0-rc.2"), \
                    self.assertRaisesRegex(runtime_errors.CheckError, "not supported"):
                saved_settings.parse_recovery_record(encode_record(record), self.device, now=120)
        for change in (lambda values: values.pop("input_mode"), lambda values: values.update(allow_destructive=True)):
            record = copy.deepcopy(self.record)
            change(record["settings"]["values"])
            with self.subTest(change=change), mock.patch.object(version_module, "VERSION", "0.9.0-rc.2"), \
                    self.assertRaisesRegex(runtime_errors.CheckError, "missing, unknown or authority"):
                saved_settings.parse_recovery_record(encode_record(record), self.device, now=120)
        # RC3 through RC10 have explicit reviewed migration contracts. An unknown next
        # reader still cannot inherit compatibility from its version spelling.
        with mock.patch.object(version_module, "VERSION", "0.9.0-rc.11"), self.assertRaisesRegex(runtime_errors.CheckError, "not supported"):
            saved_settings.parse_recovery_record(encode_record(self.record), self.device, now=120)


if __name__ == "__main__":
    unittest.main()
