"""Transactional setting edits and ordinary operator review journeys."""
import copy
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

import argparse
from disktest_core import cli_schema
from disktest_core import disk_health
from disktest_core import engine
from disktest_core import models
from disktest_core import operator_review
from disktest_core import plan_model
from disktest_core import runtime_errors
from disktest_core import settings
from disktest_core import simulation
from disktest_core import terminal_ui
from disktest_core import text_formatting



ROOT = Path(__file__).resolve().parents[1]


class SettingsSchemaTests(unittest.TestCase):
    def test_cli_defaults_and_choices_match_the_typed_schema(self):
        parser = cli_schema.argument_parser()
        defaults = parser.parse_args([])
        actions = {action.dest: action for action in parser._actions}
        self.assertEqual(len(settings.SETTING_SPECS), len(settings.SETTING_BY_NAME))
        for spec in settings.SETTING_SPECS:
            with self.subTest(setting=spec.name):
                self.assertEqual(getattr(defaults, spec.name), getattr(models.Config(), spec.name))
                self.assertEqual(tuple(actions[spec.name].choices or ()), spec.choices)

    def test_persisted_settings_use_the_same_parsers_without_authority_fields(self):
        values = {"read_depth": 8, "read_engine": "libaio", "watch_seconds": 2,
                  "max_temperature": "off", "retries": 3, "audit_output": "native"}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "preferences.json"
            path.write_text(json.dumps({"schema_version": 1, "preferences": values}))
            parsed, _, _ = settings.read_preferences_file(str(path))
            self.assertEqual(parsed, {name: settings.setting_value(name, "verbose" if name == "audit_output" else value)
                                      for name, value in values.items()})
            for name in ("allow_destructive", "yes", "device", "job_check", "exceptions",
                         "step_overrides", "self_test", "sample_bytes", "discard"):
                path.write_text(json.dumps({"schema_version": 1, "preferences": {name: True}}))
                with self.subTest(forbidden=name), self.assertRaises(runtime_errors.CheckError):
                    settings.read_preferences_file(str(path))

    def test_invalid_watch_intervals_are_rejected_by_every_input_surface(self):
        for value in ("0", "61", "nan", "inf", "-1"):
            with self.subTest(value=value), self.assertRaises((runtime_errors.CheckError, argparse.ArgumentTypeError)):
                settings.setting_value("watch_seconds", value)
        with mock.patch("sys.stderr", io.StringIO()), self.assertRaises(SystemExit) as caught:
            cli_schema.argument_parser().parse_args(["--watch-seconds", "61"])
        self.assertEqual(caught.exception.code, 2)

    def test_effective_step_read_combination_is_validated_without_changing_base(self):
        for depth in (0, 1, 8):
            with self.subTest(depth=depth):
                config = models.Config(read_engine="libaio", read_depth=8,
                    step_parameters={"read": {"read_engine": "psync", "read_depth": depth}})
                before = copy.deepcopy(config)
                if depth == 8:
                    with self.assertRaisesRegex(runtime_errors.CheckError, "Step read: psync"):
                        settings.validate_config(config)
                else:
                    settings.validate_config(config)
                self.assertEqual(config, before)

    def test_invalid_effective_cli_or_preference_combo_stops_before_discovery(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "preferences.json"
            path.write_text(json.dumps({"schema_version": 1, "preferences": {"read_depth": 8}}))
            for options in (["--read-depth", "8"], ["--preferences-file", str(path)]):
                result = subprocess.run([sys.executable, str(ROOT / "disktest.py"),
                    "--simulate", "sata-ssd", "--plan-only", "--no-log", "--color", "never",
                    "--step-param", "read.read_engine=psync"] + options,
                    text=True, capture_output=True, timeout=20)
                self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
                self.assertIn("Step read: psync", " ".join(result.stdout.split()))
                self.assertNotIn("Checking identity", result.stdout)
                self.assertNotIn("CMD [SYNTHETIC]", result.stdout)


class TransactionalEditorTests(unittest.TestCase):
    def menu(self, answers, config=None, scenario="sata-hdd"):
        config = config or models.Config()
        stream = io.StringIO()
        ui = terminal_ui.UI("never", stream)
        with mock.patch("builtins.input", side_effect=answers) as input_call:
            returned = operator_review.settings_menu(config, simulation.simulated_device(scenario), ui)
        return returned, stream.getvalue(), [call.args[0] for call in input_call.call_args_list]

    def test_timing_submenu_returns_without_walking_through_all_fields(self):
        original = models.Config(job_check="yes", allow_destructive=True,
                             approved_plan_digest="same-approval")
        expected = copy.deepcopy(original)
        config, output, prompts = self.menu(["2", "2", "", "0", "0"], original)
        self.assertEqual(config, expected)
        self.assertEqual(len(prompts), 5)
        self.assertIn("Back to Options", output)
        self.assertFalse(any(prompt.startswith("Workload deadline") for prompt in prompts))

    def test_ssd_performance_opens_directly_without_toggling_required_read_coverage(self):
        original = models.Config(job_check="yes")
        result, output, prompts = self.menu(
            ["1", "4", "1", "libaio", "2", "8", "0", "0", "0"], original, "sata-ssd")
        self.assertEqual(prompts[2], "Advanced setting [Back]: ")
        self.assertFalse(any("Require a full logical read" in prompt for prompt in prompts))
        self.assertNotIn("HDD defaults", output)
        self.assertEqual((result.read_engine, result.read_depth), ("libaio", 8))
        self.assertFalse(result.full_read_required)
        self.assertEqual(result.job_check, "unknown")
        read = next(row for row in plan_model.operation_states(simulation.simulated_device("sata-ssd"), result)
                    if row.key == "read")
        self.assertEqual(read.state, "ON")
        self.assertTrue(read.required)

    def test_one_timing_edit_invalidates_start_but_preserves_work_order_scope(self):
        config = models.Config(job_check="yes", allow_destructive=True,
                           approved_plan_digest="old-approval")
        result, output, prompts = self.menu(["2", "2", "5", "61", "2", "0", "0", "0"], config)
        self.assertEqual(result.watch_seconds, 2)
        self.assertEqual(result.job_check, "yes")
        self.assertFalse(result.allow_destructive)
        self.assertEqual(result.approved_plan_digest, "")
        self.assertIn("1 through 60", output)
        self.assertEqual(sum(prompt.startswith("Target observation interval") for prompt in prompts), 2)

    def test_rejected_combination_never_replaces_the_valid_configuration(self):
        config = models.Config(read_engine="psync", read_depth=1)
        observed = []
        answers = iter(["8", "back"])
        def respond(prompt):
            observed.append((config.read_engine, config.read_depth))
            return next(answers)
        stream = io.StringIO()
        with mock.patch("builtins.input", side_effect=respond):
            changed = operator_review.edit_setting(config, "read_depth", simulation.simulated_device("sata-ssd"),
                                      terminal_ui.UI("never", stream))
        self.assertFalse(changed)
        self.assertEqual(observed, [("psync", 1), ("psync", 1)])
        self.assertEqual(config.read_depth, 1)
        self.assertIn("Setting unchanged", stream.getvalue())

    def test_back_at_root_and_submenu_returns_one_level_without_selecting_a_device(self):
        config, output, prompts = self.menu(["2", "2", "back", "back", "back"])
        self.assertEqual(config, models.Config())
        self.assertEqual(len(prompts), 5)

    def test_back_from_temperature_edit_does_not_ask_cooling_question(self):
        config, _, prompts = self.menu(["2", "4", "back", "0", "0"], models.Config(max_temperature=60))
        self.assertEqual(config.max_temperature, 60)
        self.assertFalse(any("cooling budget" in prompt.lower() for prompt in prompts))

    def test_interactive_choices_accept_case_without_weakening_cli_choices(self):
        config, _, _ = self.menu(["3", "1", "VERBOSE", "0", "0"])
        self.assertEqual(config.audit_output, "verbose")
        with self.assertRaises(runtime_errors.CheckError):
            settings.setting_value("audit_output", "VERBOSE")

    def test_back_from_binary_settings_cancels_only_the_current_field(self):
        for key, scenario, config in (("5", "sata-ssd", models.Config(discard=True)),
                ("1", "sata-hdd", models.Config(step=True)),
                ("4", "sata-hdd", models.Config(full_read_required=True))):
            with self.subTest(key=key):
                original = copy.deepcopy(config)
                actual, _, prompts = self.menu(["2" if key == "1" else "1", key, "back", "0", "0"], config, scenario)
                self.assertEqual(actual, original)
                self.assertEqual(len(prompts), 5)

    def test_invalid_step_engine_depth_pair_is_reprompted_without_mutation(self):
        config = models.Config(read_engine="psync", read_depth=1)
        device = simulation.simulated_device("sata-ssd")
        rows = plan_model.operation_states(device, config)
        read_index = str(next(i for i, row in enumerate(rows, 1) if row.key == "read"))
        stream = io.StringIO()
        with mock.patch("builtins.input", side_effect=[read_index, "auto", "read_depth", "8", "back", "0"]):
            operator_review.edit_steps(config, device, terminal_ui.UI("never", stream))
        self.assertEqual(config.step_parameters, {})
        self.assertIn("psync is synchronous", stream.getvalue())
        self.assertIn("Step parameter unchanged", stream.getvalue())

    def test_global_change_cannot_conflict_with_a_retained_step_parameter(self):
        config = models.Config(read_engine="libaio", step_parameters={"read": {"read_depth": 8}})
        stream = io.StringIO()
        with mock.patch("builtins.input", side_effect=["psync", "back"]):
            self.assertFalse(operator_review.edit_setting(config, "read_engine", simulation.simulated_device("sata-ssd"), terminal_ui.UI("never", stream)))
        self.assertEqual(config.read_engine, "libaio")
        self.assertEqual(config.step_parameters, {"read": {"read_depth": 8}})

    def test_step_editor_enter_and_zero_preserve_the_existing_plan(self):
        for answer in ("", "0", "back", "done"):
            with self.subTest(answer=answer):
                config = models.Config(job_check="yes", allow_destructive=True)
                before = copy.deepcopy(config)
                with mock.patch("builtins.input", return_value=answer):
                    operator_review.edit_steps(config, simulation.simulated_device("sata-hdd"), terminal_ui.UI("never", io.StringIO()))
                self.assertEqual(config, before)


class ReviewJourneyTests(unittest.TestCase):
    def test_required_plan_markers_do_not_wrap_onto_an_empty_line(self):
        for scenario in ("sata-hdd", "sata-ssd"):
            for width in (40, 80):
                for color in ("always", "never"):
                    with self.subTest(scenario=scenario, width=width, color=color):
                        device, config = simulation.simulated_device(scenario), models.Config()
                        policy = plan_model.derive_policy(device, config)
                        steps = plan_model.build_plan(device, config, policy)
                        stream = io.StringIO()
                        with mock.patch.dict(os.environ, {"COLUMNS": str(width), "LINES": "50"}):
                            operator_review.print_plan(device, config, policy, steps, terminal_ui.UI(color, stream))
                        output = re.sub(r"\x1b\[[0-9;]*m", "", stream.getvalue())
                        self.assertNotIn("*", [line.strip() for line in output.splitlines()])
                        self.assertTrue(all(text_formatting.display_cells(line) <= width for line in output.splitlines()))
                        marked = re.findall(r"(?m)^\s*\d+\. \* Required: ", output)
                        self.assertEqual(len(marked), sum(step.required for step in steps))
                        for i, step in enumerate(steps, 1):
                            if step.required:
                                self.assertIn("%d. * Required:" % i, output)
                                self.assertIn(step.title, " ".join(output.split()))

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
        output = self.journey(["1", "yes", "", "yes", "settings", "0", "no"])
        self.assertEqual(output.count("Procedure for this drive"), 1)
        self.assertEqual(output.count("Are all these work-order checks complete"), 1)
        self.assertIn("Plan unchanged", output)
        self.assertEqual(output.count("Start this procedure [No]"), 2)

    def test_changed_coverage_prints_new_plan_and_requires_new_order_check(self):
        output = self.journey(["1", "yes", "", "yes", "settings", "1", "2", "32MiB", "0", "0", "yes", "no"])
        self.assertEqual(output.count("Procedure for this drive"), 2)
        self.assertEqual(output.count("Are all these work-order checks complete"), 2)

    def test_plan_action_redisplays_without_starting(self):
        output = self.journey(["1", "yes", "", "yes", "plan", "no"])
        self.assertEqual(output.count("Procedure for this drive"), 2)
        self.assertEqual(output.count("Are all these work-order checks complete"), 1)

    def test_simulation_distinguishes_8k_physical_from_8k_logical_geometry(self):
        device = simulation.simulated_device("sata-8k-physical")
        self.assertEqual((device.logical, device.physical), (512, 8192))
        self.assertEqual(device.block_geometry["physical"], 8192)
        self.assertEqual(disk_health.block_geometry_reason(device), "")
        config = models.Config()
        plan = plan_model.build_plan(device, config)
        self.assertIn("zero", {step.key for step in plan})
        self.assertIn("filesystem", {step.key for step in plan})
        logical = simulation.simulated_device("nvme-8k")
        self.assertEqual((logical.logical, logical.physical), (8192, 8192))
        # On the ordinary 4KiB-page host the ext4 requirement remains missing;
        # the fixture does not infer support from a different sector field.
        if os.sysconf("SC_PAGE_SIZE") < 8192:
            row = next(row for row in plan_model.operation_states(logical, config) if row.key == "filesystem")
            self.assertEqual(row.state, "UNSUPPORTED")


if __name__ == "__main__":
    unittest.main()
