"""Transactional setting edits and ordinary operator review journeys."""
import copy
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from test_foundation import dc


ROOT = Path(__file__).resolve().parents[1]


class SettingsSchemaTests(unittest.TestCase):
    def test_cli_defaults_and_choices_match_the_typed_schema(self):
        parser = dc.argument_parser()
        defaults = parser.parse_args([])
        actions = {action.dest: action for action in parser._actions}
        self.assertEqual(len(dc.SETTING_SPECS), len(dc.SETTING_BY_NAME))
        for spec in dc.SETTING_SPECS:
            with self.subTest(setting=spec.name):
                self.assertEqual(getattr(defaults, spec.name), getattr(dc.Config(), spec.name))
                self.assertEqual(tuple(actions[spec.name].choices or ()), spec.choices)

    def test_persisted_settings_use_the_same_parsers_without_authority_fields(self):
        values = {"read_depth": 8, "read_engine": "libaio", "watch_seconds": 2,
                  "max_temperature": "off", "retries": 3, "audit_output": "native"}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "preferences.json"
            path.write_text(json.dumps({"schema_version": 1, "preferences": values}))
            parsed, _, _ = dc.read_preferences_file(str(path))
            self.assertEqual(parsed, {name: dc.setting_value(name, value)
                                      for name, value in values.items()})
            for name in ("allow_destructive", "yes", "device", "job_check", "exceptions",
                         "step_overrides", "self_test", "sample_bytes", "discard"):
                path.write_text(json.dumps({"schema_version": 1, "preferences": {name: True}}))
                with self.subTest(forbidden=name), self.assertRaises(dc.CheckError):
                    dc.read_preferences_file(str(path))

    def test_invalid_watch_intervals_are_rejected_by_every_input_surface(self):
        for value in ("0", "61", "nan", "inf", "-1"):
            with self.subTest(value=value), self.assertRaises((dc.CheckError, dc.argparse.ArgumentTypeError)):
                dc.setting_value("watch_seconds", value)
        with mock.patch("sys.stderr", io.StringIO()), self.assertRaises(SystemExit) as caught:
            dc.argument_parser().parse_args(["--watch-seconds", "61"])
        self.assertEqual(caught.exception.code, 2)


class TransactionalEditorTests(unittest.TestCase):
    def menu(self, answers, config=None, scenario="sata-hdd"):
        config = config or dc.Config()
        stream = io.StringIO()
        ui = dc.UI("never", stream)
        with mock.patch("builtins.input", side_effect=answers) as input_call:
            returned = dc.settings_menu(config, dc.simulated_device(scenario), ui)
        return returned, stream.getvalue(), [call.args[0] for call in input_call.call_args_list]

    def test_timing_submenu_returns_without_walking_through_all_fields(self):
        original = dc.Config(job_check="yes", allow_destructive=True,
                             approved_plan_digest="same-approval")
        expected = copy.deepcopy(original)
        config, output, prompts = self.menu(["8", "", ""], original)
        self.assertEqual(config, expected)
        self.assertEqual(len(prompts), 3)
        self.assertIn("Return to settings", output)
        self.assertFalse(any(prompt.startswith("Workload deadline") for prompt in prompts))

    def test_one_timing_edit_invalidates_start_but_preserves_work_order_scope(self):
        config = dc.Config(job_check="yes", allow_destructive=True,
                           approved_plan_digest="old-approval")
        result, output, prompts = self.menu(["8", "5", "61", "2", "0", "0"], config)
        self.assertEqual(result.watch_seconds, 2)
        self.assertEqual(result.job_check, "yes")
        self.assertFalse(result.allow_destructive)
        self.assertEqual(result.approved_plan_digest, "")
        self.assertIn("1 through 60", output)
        self.assertEqual(sum(prompt.startswith("Target observation interval") for prompt in prompts), 2)

    def test_rejected_combination_never_replaces_the_valid_configuration(self):
        config = dc.Config(read_engine="psync", read_depth=1)
        observed = []
        answers = iter(["8", "back"])
        def respond(prompt):
            observed.append((config.read_engine, config.read_depth))
            return next(answers)
        stream = io.StringIO()
        with mock.patch("builtins.input", side_effect=respond):
            changed = dc.edit_setting(config, "read_depth", dc.simulated_device("sata-ssd"),
                                      dc.UI("never", stream))
        self.assertFalse(changed)
        self.assertEqual(observed, [("psync", 1), ("psync", 1)])
        self.assertEqual(config.read_depth, 1)
        self.assertIn("Setting unchanged", stream.getvalue())

    def test_back_at_root_and_submenu_returns_one_level_without_selecting_a_device(self):
        config, output, prompts = self.menu(["8", "back", "back"])
        self.assertEqual(config, dc.Config())
        self.assertEqual(len(prompts), 3)

    def test_back_from_temperature_edit_does_not_ask_cooling_question(self):
        config, _, prompts = self.menu(["10", "back", "0"], dc.Config(max_temperature=60))
        self.assertEqual(config.max_temperature, 60)
        self.assertFalse(any("cooling budget" in prompt.lower() for prompt in prompts))

    def test_step_editor_enter_and_zero_preserve_the_existing_plan(self):
        for answer in ("", "0", "back", "done"):
            with self.subTest(answer=answer):
                config = dc.Config(job_check="yes", allow_destructive=True)
                before = copy.deepcopy(config)
                with mock.patch("builtins.input", return_value=answer):
                    dc.edit_steps(config, dc.simulated_device("sata-hdd"), dc.UI("never", io.StringIO()))
                self.assertEqual(config, before)


class ReviewJourneyTests(unittest.TestCase):
    def journey(self, answers):
        result = subprocess.run([sys.executable, str(ROOT / "disktest.py"),
            "--simulate", "sata-hdd", "--interactive", "--no-log",
            "--output", "readable", "--color", "never"], input="\n".join(answers) + "\n",
            text=True, capture_output=True, timeout=20,
            env=dict(os.environ, COLUMNS="80", LINES="50"))
        self.assertEqual(result.returncode, 130, result.stdout + result.stderr)
        self.assertNotIn("CMD [SYNTHETIC]", result.stdout)
        return result.stdout

    def test_unchanged_settings_do_not_repeat_the_whole_plan_or_order_check(self):
        output = self.journey(["", "", "", "yes", "settings", "0", "no"])
        self.assertEqual(output.count("Procedure for this drive"), 1)
        self.assertEqual(output.count("Are all these work-order checks complete"), 1)
        self.assertIn("Plan unchanged", output)
        self.assertEqual(output.count("Start this procedure [no]"), 2)

    def test_changed_coverage_prints_new_plan_and_requires_new_order_check(self):
        output = self.journey(["", "", "", "yes", "settings", "2", "32MiB", "0", "yes", "no"])
        self.assertEqual(output.count("Procedure for this drive"), 2)
        self.assertEqual(output.count("Are all these work-order checks complete"), 2)

    def test_plan_action_redisplays_without_starting(self):
        output = self.journey(["", "", "", "yes", "plan", "no"])
        self.assertEqual(output.count("Procedure for this drive"), 2)
        self.assertEqual(output.count("Are all these work-order checks complete"), 1)


if __name__ == "__main__":
    unittest.main()
