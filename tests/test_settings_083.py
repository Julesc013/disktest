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

    def test_effective_step_read_combination_is_validated_without_changing_base(self):
        for depth in (0, 1, 8):
            with self.subTest(depth=depth):
                config = dc.Config(read_engine="libaio", read_depth=8,
                    step_parameters={"read": {"read_engine": "psync", "read_depth": depth}})
                before = copy.deepcopy(config)
                if depth == 8:
                    with self.assertRaisesRegex(dc.CheckError, "Step read: psync"):
                        dc.validate_config(config)
                else:
                    dc.validate_config(config)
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
        config, output, prompts = self.menu(["2", "2", "", "0", "0"], original)
        self.assertEqual(config, expected)
        self.assertEqual(len(prompts), 5)
        self.assertIn("Back to Options", output)
        self.assertFalse(any(prompt.startswith("Workload deadline") for prompt in prompts))

    def test_ssd_performance_opens_directly_without_toggling_required_read_coverage(self):
        original = dc.Config(job_check="yes")
        result, output, prompts = self.menu(
            ["1", "4", "1", "libaio", "2", "8", "0", "0", "0"], original, "sata-ssd")
        self.assertEqual(prompts[2], "Advanced setting [0]: ")
        self.assertFalse(any("Require a full logical read" in prompt for prompt in prompts))
        self.assertNotIn("HDD defaults", output)
        self.assertEqual((result.read_engine, result.read_depth), ("libaio", 8))
        self.assertFalse(result.full_read_required)
        self.assertEqual(result.job_check, "unknown")
        read = next(row for row in dc.operation_states(dc.simulated_device("sata-ssd"), result)
                    if row.key == "read")
        self.assertEqual(read.state, "ON")
        self.assertTrue(read.required)

    def test_one_timing_edit_invalidates_start_but_preserves_work_order_scope(self):
        config = dc.Config(job_check="yes", allow_destructive=True,
                           approved_plan_digest="old-approval")
        result, output, prompts = self.menu(["2", "2", "5", "61", "2", "0", "0", "0"], config)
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
        config, output, prompts = self.menu(["2", "2", "back", "back", "back"])
        self.assertEqual(config, dc.Config())
        self.assertEqual(len(prompts), 5)

    def test_back_from_temperature_edit_does_not_ask_cooling_question(self):
        config, _, prompts = self.menu(["2", "4", "back", "0", "0"], dc.Config(max_temperature=60))
        self.assertEqual(config.max_temperature, 60)
        self.assertFalse(any("cooling budget" in prompt.lower() for prompt in prompts))

    def test_interactive_choices_accept_case_without_weakening_cli_choices(self):
        config, _, _ = self.menu(["3", "1", "NATIVE", "0", "0"])
        self.assertEqual(config.audit_output, "native")
        with self.assertRaises(dc.CheckError):
            dc.setting_value("audit_output", "NATIVE")

    def test_back_from_binary_settings_cancels_only_the_current_field(self):
        for key, scenario, config in (("5", "sata-ssd", dc.Config(discard=True)),
                ("1", "sata-hdd", dc.Config(step=True)),
                ("4", "sata-hdd", dc.Config(full_read_required=True))):
            with self.subTest(key=key):
                original = copy.deepcopy(config)
                actual, _, prompts = self.menu(["2" if key == "1" else "1", key, "back", "0", "0"], config, scenario)
                self.assertEqual(actual, original)
                self.assertEqual(len(prompts), 5)

    def test_invalid_step_engine_depth_pair_is_reprompted_without_mutation(self):
        config = dc.Config(read_engine="psync", read_depth=1)
        device = dc.simulated_device("sata-ssd")
        rows = dc.operation_states(device, config)
        read_index = str(next(i for i, row in enumerate(rows, 1) if row.key == "read"))
        stream = io.StringIO()
        with mock.patch("builtins.input", side_effect=[read_index, "auto", "read_depth", "8", "back", "0"]):
            dc.edit_steps(config, device, dc.UI("never", stream))
        self.assertEqual(config.step_parameters, {})
        self.assertIn("psync is synchronous", stream.getvalue())
        self.assertIn("Step parameter unchanged", stream.getvalue())

    def test_global_change_cannot_conflict_with_a_retained_step_parameter(self):
        config = dc.Config(read_engine="libaio", step_parameters={"read": {"read_depth": 8}})
        stream = io.StringIO()
        with mock.patch("builtins.input", side_effect=["psync", "back"]):
            self.assertFalse(dc.edit_setting(config, "read_engine", dc.simulated_device("sata-ssd"), dc.UI("never", stream)))
        self.assertEqual(config.read_engine, "libaio")
        self.assertEqual(config.step_parameters, {"read": {"read_depth": 8}})

    def test_step_editor_enter_and_zero_preserve_the_existing_plan(self):
        for answer in ("", "0", "back", "done"):
            with self.subTest(answer=answer):
                config = dc.Config(job_check="yes", allow_destructive=True)
                before = copy.deepcopy(config)
                with mock.patch("builtins.input", return_value=answer):
                    dc.edit_steps(config, dc.simulated_device("sata-hdd"), dc.UI("never", io.StringIO()))
                self.assertEqual(config, before)


class ReviewJourneyTests(unittest.TestCase):
    def test_required_plan_markers_do_not_wrap_onto_an_empty_line(self):
        for scenario in ("sata-hdd", "sata-ssd"):
            for width in (40, 80):
                for color in ("always", "never"):
                    with self.subTest(scenario=scenario, width=width, color=color):
                        device, config = dc.simulated_device(scenario), dc.Config()
                        policy = dc.derive_policy(device, config)
                        steps = dc.build_plan(device, config, policy)
                        stream = io.StringIO()
                        with mock.patch.dict(os.environ, {"COLUMNS": str(width), "LINES": "50"}):
                            dc.print_plan(device, config, policy, steps, dc.UI(color, stream))
                        output = re.sub(r"\x1b\[[0-9;]*m", "", stream.getvalue())
                        self.assertNotIn("*", [line.strip() for line in output.splitlines()])
                        self.assertTrue(all(dc.display_cells(line) <= width for line in output.splitlines()))
                        if width == 40:
                            marked = re.findall(r"(?m)^\s*\d+\. \* ", output)
                            self.assertEqual(len(marked), sum(step.required for step in steps))
                        else:
                            for i, step in enumerate(steps, 1):
                                if step.required:
                                    self.assertIn("%d. %s *" % (i, step.title), output)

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
        output = self.journey(["", "yes", "", "yes", "settings", "0", "no"])
        self.assertEqual(output.count("Procedure for this drive"), 1)
        self.assertEqual(output.count("Are all these work-order checks complete"), 1)
        self.assertIn("Plan unchanged", output)
        self.assertEqual(output.count("Start this procedure [Yes / No (Enter)]"), 2)

    def test_changed_coverage_prints_new_plan_and_requires_new_order_check(self):
        output = self.journey(["", "yes", "", "yes", "settings", "1", "2", "32MiB", "0", "0", "yes", "no"])
        self.assertEqual(output.count("Procedure for this drive"), 2)
        self.assertEqual(output.count("Are all these work-order checks complete"), 2)

    def test_plan_action_redisplays_without_starting(self):
        output = self.journey(["", "yes", "", "yes", "plan", "no"])
        self.assertEqual(output.count("Procedure for this drive"), 2)
        self.assertEqual(output.count("Are all these work-order checks complete"), 1)

    def test_simulation_distinguishes_8k_physical_from_8k_logical_geometry(self):
        device = dc.simulated_device("sata-8k-physical")
        self.assertEqual((device.logical, device.physical), (512, 8192))
        self.assertEqual(device.block_geometry["physical"], 8192)
        self.assertEqual(dc.block_geometry_reason(device), "")
        config = dc.Config()
        plan = dc.build_plan(device, config)
        self.assertIn("zero", {step.key for step in plan})
        self.assertIn("filesystem", {step.key for step in plan})
        logical = dc.simulated_device("nvme-8k")
        self.assertEqual((logical.logical, logical.physical), (8192, 8192))
        # On the ordinary 4KiB-page host the ext4 requirement remains missing;
        # the fixture does not infer support from a different sector field.
        if os.sysconf("SC_PAGE_SIZE") < 8192:
            row = next(row for row in dc.operation_states(logical, config) if row.key == "filesystem")
            self.assertEqual(row.state, "UNSUPPORTED")


if __name__ == "__main__":
    unittest.main()
