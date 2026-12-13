"""0.8.1 temperature defaults, settings, presentation and watcher regressions.

CLI runs use the in-memory simulator. Live-watch cases use disposable proc/sys
trees and regular sensor files; no host block device is opened or enumerated.
"""
import argparse
import copy
import io
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

from disktest_core import cli_schema
from disktest_core import command_runner
from disktest_core import disk_health
from disktest_core import engine
from disktest_core import execution_flow
from disktest_core import models
from disktest_core import operator_review
from disktest_core import runtime_errors
from disktest_core import settings as settings_module
from disktest_core import simulation
from disktest_core import storage_state
from disktest_core import terminal_ui
from disktest_core import value_parsing

from test_enterprise_071 import TargetTree
from test_ux_regressions import invoke
from test_workflow import execution


class TemperatureSettingsTests(unittest.TestCase):
    def read_preferences(self, value):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "preferences.json"
            path.write_text(json.dumps({"schema_version": 1,
                "preferences": {"max_temperature": value}}), encoding="utf-8")
            return settings_module.read_preferences_file(str(path))[0]

    def test_config_and_cli_default_to_off(self):
        self.assertEqual(models.Config().max_temperature, 0.0)
        self.assertEqual(cli_schema.argument_parser().parse_args([]).max_temperature, 0.0)
        self.assertEqual(disk_health.temperature_setting(models.Config()), "off")

    def test_cli_settings_use_the_shared_temperature_parser(self):
        for text, expected in (("off", 0.0), ("OFF", 0.0), ("none", 0.0),
                               ("auto", None), ("65", 65.0), ("62.5", 62.5)):
            with self.subTest(text=text):
                value = cli_schema.argument_parser().parse_args(["--max-temperature", text]).max_temperature
                self.assertEqual(value, expected)
                self.assertEqual(value, value_parsing.parse_temperature_limit(text))

    def test_preferences_accept_off_auto_and_celsius(self):
        for value, expected in (("off", 0.0), ("auto", None), (65, 65.0),
                                (62.5, 62.5), ("65", 65.0)):
            with self.subTest(value=value):
                parsed = self.read_preferences(value)
                self.assertEqual(parsed, {"max_temperature": expected})

    def test_invalid_temperature_preferences_are_rejected(self):
        for value in (True, False, None, -1, 0, "nan", "inf", float("nan"),
                      float("inf"), [], {}, 10 ** 400):
            with self.subTest(value=repr(value)):
                with self.assertRaises((runtime_errors.CheckError, argparse.ArgumentTypeError)):
                    self.read_preferences(value)

    def test_invalid_preferences_hold_before_any_discovery(self):
        for value in (True, False, None, "nan", float("inf")):
            with self.subTest(value=repr(value)), tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / "preferences.json"
                path.write_text(json.dumps({"schema_version": 1,
                    "preferences": {"max_temperature": value}}), encoding="utf-8")
                with mock.patch.object(simulation, "SimProbe", side_effect=AssertionError("discovery attempted")):
                    code, output, prompts, runners = invoke(["--simulate", "sata-hdd", "--plan-only",
                        "--no-log", "--color", "never", "--preferences-file", str(path)])
                self.assertEqual(code, 2)
                self.assertIn("saved preferences need attention", output)
                self.assertIn("Why:", output)
                self.assertEqual(runners, [])
                self.assertEqual(prompts, [])

    def test_invalid_typed_config_values_hold_before_discovery(self):
        actual_config = models.Config
        for value in (True, False, "off", "65", -1, float("nan"), float("inf"), 10 ** 400):
            with self.subTest(value=repr(value)):
                def build(**kwargs):
                    kwargs["max_temperature"] = value
                    return actual_config(**kwargs)
                with mock.patch.object(models, "Config", side_effect=build), \
                        mock.patch.object(simulation, "SimProbe", side_effect=AssertionError("discovery attempted")):
                    code, output, prompts, runners = invoke(["--simulate", "sata-hdd", "--plan-only",
                                                           "--no-log", "--color", "never"])
                self.assertEqual(code, 2)
                self.assertIn("configuration needs attention", output)
                self.assertIn("Why:", output)
                self.assertEqual(runners, [])

    def test_none_in_typed_config_is_the_explicit_auto_representation(self):
        # JSON null is invalid user input, while internal None represents the
        # successfully parsed, explicit "auto" selection.
        config = models.Config(max_temperature=None)
        settings_module.validate_config(config)
        self.assertEqual(disk_health.temperature_setting(config), "auto")

    def test_preferences_are_applied_and_cli_takes_precedence_in_main(self):
        cases = (("off", [], "off"), ("auto", [], "55.0 C"), (65, [], "65.0 C"),
                 (65, ["--max-temperature", "off"], "off"),
                 ("off", ["--max-temperature=65"], "65.0 C"),
                 (65, ["--max-temperature", "auto"], "55.0 C"))
        for value, overrides, expected in cases:
            with self.subTest(value=value, overrides=overrides), tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / "preferences.json"
                path.write_text(json.dumps({"schema_version": 1,
                    "preferences": {"max_temperature": value}}), encoding="utf-8")
                with mock.patch.object(execution_flow, "execute", side_effect=AssertionError("plan-only executed workload")):
                    code, output, prompts, runners = invoke(["--simulate", "sata-hdd", "--plan-only",
                        "--no-log", "--color", "never", "--preferences-file", str(path)] + overrides)
                self.assertEqual(code, 0, output)
                lines = output.splitlines()
                line = next(line for line in lines if "Temperature:" in line and ("off;" in line or "stop at" in line))
                self.assertIn(expected, line)
                self.assertFalse(runners[0].payload_mutations)
                self.assertEqual(prompts, [])


class TemperatureEditorTests(unittest.TestCase):
    def edit(self, answers, **settings):
        config = models.Config(**settings)
        stream = io.StringIO()
        ui = terminal_ui.UI("never", stream)
        with mock.patch("builtins.input", side_effect=answers) as question:
            returned = operator_review.settings_menu(config, simulation.simulated_device("sata-hdd"), ui)
        return returned, stream.getvalue(), [call.args[0] for call in question.call_args_list]

    def test_menu_14_turns_off_without_asking_for_a_cooling_budget(self):
        config, output, prompts = self.edit(["2", "4", "off", "0", "0"], max_temperature=65)
        self.assertEqual(config.max_temperature, 0)
        self.assertRegex(output, r"4\s+Temperature safeguards")
        self.assertTrue(any(prompt.startswith("Temperature safeguards") for prompt in prompts))
        self.assertFalse(any("cooling budget" in prompt.lower() for prompt in prompts))
        self.assertFalse(any("Self-test polling" in prompt for prompt in prompts))

    def test_enter_accepts_default_off_without_extra_questions(self):
        config, output, prompts = self.edit(["2", "4", "", "0", "0"])
        self.assertEqual(config.max_temperature, 0)
        temperature = [prompt for prompt in prompts if prompt.startswith("Temperature safeguards")]
        self.assertEqual(len(temperature), 1)
        self.assertIn("[off]", temperature[0])
        self.assertEqual(len(prompts), 5)

    def test_auto_and_celsius_ask_for_a_configurable_cooling_budget(self):
        for text, expected in (("auto", None), ("65", 65.0)):
            with self.subTest(text=text):
                config, output, prompts = self.edit(["2", "4", text, "120", "0", "0"])
                self.assertEqual(config.max_temperature, expected)
                self.assertEqual(config.cooldown_seconds, 120)
                self.assertEqual(sum("cooling budget" in prompt.lower() for prompt in prompts), 1)

    def test_negative_nonfinite_and_invalid_settings_reprompt_locally(self):
        config, output, prompts = self.edit(["2", "4", "-1", "garbage", "nan", "65",
                                             "-1", "nan", "45", "0", "0"])
        self.assertEqual(config.max_temperature, 65)
        self.assertEqual(config.cooldown_seconds, 45)
        self.assertEqual(sum(prompt.startswith("Temperature safeguards") for prompt in prompts), 4)
        self.assertEqual(sum("cooling budget" in prompt.lower() for prompt in prompts), 3)
        self.assertIn("finite", output)


class TemperaturePresentationTests(unittest.TestCase):
    def test_default_plan_states_off_and_observation_only(self):
        code, output, prompts, runners = invoke(["--simulate", "sata-hdd", "--plan-only",
                                                "--no-log", "--color", "never"])
        self.assertEqual(code, 0, output)
        compact = " ".join(output.split())
        self.assertIn("Temperature: off; reported values are still recorded", compact)
        self.assertIn("No temperature-triggered cooling wait or workload stop", compact)
        self.assertNotIn("stop at 55.0", compact)

    def test_summary_reports_off_and_retains_the_observed_peak(self):
        exe, runner, probe = execution()
        exe.outcome.verdict = "DISKTEST ERROR — INCOMPLETE"
        exe.observe_temperatures([47.5])
        exe.summary()
        compact = " ".join(exe.ui.stream.getvalue().split())
        self.assertIn("Temperature guard", compact)
        self.assertIn("off", compact)
        self.assertIn("no thermal pauses/stops", compact)
        self.assertIn("peak observed 47.5C", compact)
        self.assertNotIn("configured safeguards enabled", compact)


class TemperatureWatchSettingsTests(unittest.TestCase):
    def setUp(self):
        self.tree = TargetTree()
        self.addCleanup(self.tree.close)
        self.tree.device.health["temperature"] = 32
        self.sensor = self.tree.put(self.tree.node / "hwmon/hwmon0/temp1_input", "40500")

    def make_execution(self, setting=0):
        ui = terminal_ui.UI("never", io.StringIO())
        runner = command_runner.Runner(ui, heartbeat=0.1)
        config = models.Config(profile="read", job_check="yes", self_test="none", max_temperature=setting)
        return execution_flow.Execution(copy.deepcopy(self.tree.device), config, runner, SimpleNamespace(last_smart={}))

    def observe(self, exe):
        original = storage_state.collect_target_state
        calls = []
        def collect(*args, **kwargs):
            calls.append(dict(kwargs))
            kwargs.update(proc_root=str(self.tree.proc), sys_root=str(self.tree.sys))
            return original(*args, **kwargs)
        with mock.patch.object(storage_state, "collect_target_state", side_effect=collect), \
                mock.patch.object(exe.runner, "local_io", side_effect=lambda label, callback, **kw: callback()):
            exe.watch_target(force=True)
        return calls

    def test_off_passes_no_sensor_paths_but_keeps_the_target_observation(self):
        exe = self.make_execution()
        self.assertEqual(exe._hwmon_paths, [])
        exe._hwmon_paths = [self.sensor]  # Retained mapping must not re-enable it.
        self.sensor.write_text("malformed sensor", encoding="utf-8")
        calls = self.observe(exe)
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0]["sensor_paths"], ())
        self.assertGreater(exe._last_watch, 0)
        self.assertEqual(exe.outcome.temperature_samples, 1)  # Baseline only.
        self.assertEqual(exe.outcome.peak_temperature, 32)

    def test_off_does_not_suppress_identity_failure(self):
        exe = self.make_execution()
        self.tree.put(self.tree.node / "diskseq", "999")
        with self.assertRaisesRegex(runtime_errors.CheckError, "instance changed"):
            self.observe(exe)
        self.assertEqual(exe._last_watch, 0)

    def test_off_does_not_suppress_a_new_target_consumer(self):
        exe = self.make_execution()
        self.tree.process(mounts=self.tree.mount(self.tree.device.major_minor))
        with self.assertRaisesRegex(runtime_errors.CheckError, "mounted|mount"):
            self.observe(exe)
        self.assertEqual(exe._last_watch, 0)

    def test_opt_in_uses_mapped_sensors_and_counts_observed_peak(self):
        exe = self.make_execution(65)
        calls = self.observe(exe)
        self.assertIn(self.sensor, calls[0]["sensor_paths"])
        self.assertEqual(exe.outcome.temperature_samples, 2)
        self.assertEqual(exe.outcome.peak_temperature, 40.5)
        self.sensor.write_text("50000", encoding="utf-8")
        self.observe(exe)
        self.assertEqual(exe.outcome.temperature_samples, 3)
        self.assertEqual(exe.outcome.peak_temperature, 50)

    def test_opt_in_does_not_silently_ignore_a_broken_sensor(self):
        for value in ("malformed", "999999"):
            with self.subTest(value=value):
                exe = self.make_execution(65)
                self.sensor.write_text(value, encoding="utf-8")
                with self.assertRaisesRegex(runtime_errors.CheckError, "sensor"):
                    self.observe(exe)
                self.assertEqual(exe._last_watch, 0)

    def test_opt_in_records_the_peak_when_the_threshold_stops_work(self):
        exe = self.make_execution(65)
        self.sensor.write_text("65000", encoding="utf-8")
        with self.assertRaisesRegex(runtime_errors.CheckError, "temperature.*threshold"):
            self.observe(exe)
        self.assertEqual(exe.outcome.peak_temperature, 65)
        self.assertEqual(exe.outcome.temperature_samples, 2)
        self.assertTrue(exe.outcome.thermal_fault)


if __name__ == "__main__":
    unittest.main()
