"""Concrete optional-evidence approval and ordinary-display regressions.

All setup uses synthetic devices. Workload execution is replaced by an observer;
the separate telemetry tests establish when a limitation may be offered at all.
No disk command, real device or evidence file is opened by these tests.
"""
import contextlib
import copy
import io
import json
import os
import shlex
import unittest
from unittest import mock

import shutil
from disktest_core import command_builders
from disktest_core import command_runner
from disktest_core import engine
from disktest_core import execution_flow
from disktest_core import models
from disktest_core import result_model
from disktest_core import simulation
from disktest_core import terminal_ui



GAP = ("SYNTHETIC OPTIONAL GAP: SCT temperature history is unavailable. "
       "Independent required core identity, health and self-test evidence passed.")


class OptionalEvidenceApprovalTests(unittest.TestCase):
    def invoke(self, start_answers, limited=True, hard_reason="", extra=()):
        output, errors, prompts, executions, runners = io.StringIO(), io.StringIO(), [], [], []
        answer_iter = iter(start_answers)
        actual_runner, actual_discover = simulation.SimRunner, simulation.SimProbe.discover
        starts, devices = [], []

        def runner_factory(*args, **kwargs):
            runner = actual_runner(*args, **kwargs)
            runners.append(runner)
            return runner

        def discover(probe, reference, verbose=True):
            device = actual_discover(probe, reference, verbose=verbose)
            device.telemetry_limitations = [GAP] if limited else []
            if hard_reason:
                device.reasons.append(hard_reason)
            return device

        def answer(prompt):
            prompts.append(prompt)
            if len(prompts) > 30:
                raise AssertionError("Unexpected unbounded setup loop")
            if prompt.startswith("Device"):
                devices.append(prompt)
                return "quit" if len(devices) > 1 else "1"
            if prompt.startswith("Does this model"):
                return "yes"
            if prompt.startswith("Quit this run"):
                return "yes"  # Explicit end after the tested decline/navigation.
            if "work-order checks complete" in prompt:
                return "yes"
            if prompt.startswith(("Start this procedure", "Start with this SMART limitation")):
                starts.append((prompt, output.getvalue()))
                return next(answer_iter)
            return ""

        def execute(device, config, runner, probe, ui):
            executions.append((copy.deepcopy(device), copy.deepcopy(config)))
            if limited:
                return result_model.Outcome(verdict="DISKTEST ERROR — INCOMPLETE", disposition="limited")
            ui.completed_execution = execution_flow.Execution(device, config, runner, probe, ui)
            return ui.completed_execution.execute()

        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors), \
                mock.patch("builtins.input", side_effect=answer), \
                mock.patch.object(simulation, "SimRunner", side_effect=runner_factory), \
                mock.patch.object(simulation.SimProbe, "discover", discover), \
                mock.patch.object(shutil, "get_terminal_size", return_value=os.terminal_size((120, 24))), \
                mock.patch.object(execution_flow, "execute", side_effect=execute):
            code = engine.main(["--simulate", "sata-ssd", "--interactive", "--no-log", "--color", "never"] + list(extra))
        return code, output.getvalue() + errors.getvalue(), prompts, starts, executions, runners

    def test_yes_approves_only_after_concrete_gap_and_limited_conclusion_are_displayed(self):
        code, output, prompts, starts, executions, runners = self.invoke(["y"])
        self.assertEqual(code, 3, output)
        self.assertEqual(len(executions), 1)
        device, config = executions[0]
        self.assertEqual(device.telemetry_limitations, [GAP])
        self.assertTrue(config.accept_optional_smart_gap)
        self.assertTrue(config.allow_destructive)
        self.assertEqual(config.job_check, "yes")
        self.assertEqual(len(starts), 1)
        prompt, preceding = starts[0]
        self.assertEqual(prompt, "Start with this SMART limitation [No]: ")
        self.assertIn("SYNTHETIC OPTIONAL GAP", preceding)
        self.assertIn("Required telemetry gaps prevent PASS", preceding)
        self.assertIn("Erases existing partitions", preceding)
        self.assertFalse(runners[0].payload_mutations)

    def test_ordinary_yes_does_not_create_a_blanket_optional_gap_approval(self):
        code, output, prompts, starts, executions, runners = self.invoke(["yes"], limited=False)
        self.assertEqual(code, 0, output)
        self.assertEqual(len(executions), 1)
        self.assertFalse(executions[0][1].accept_optional_smart_gap)
        self.assertNotIn("SMART limitation", starts[0][0])

    def test_no_back_and_settings_never_start_a_procedure(self):
        for answers in (["n"], ["back", "no"], ["settings", "no"]):
            with self.subTest(answers=answers):
                code, output, prompts, starts, executions, runners = self.invoke(answers)
                self.assertEqual(code, 130, output)
                self.assertEqual(executions, [])
                self.assertFalse(runners[0].payload_mutations)
                if answers[0] == "settings":
                    self.assertEqual(len(starts), 2)
                    self.assertIn("Options", output)
                elif answers[0] == "back":
                    self.assertEqual(sum(prompt.startswith("Device") for prompt in prompts), 1)
                    self.assertEqual(sum(prompt.startswith("Are all these work-order") for prompt in prompts), 2)

    def test_command_review_still_requires_the_final_yes(self):
        code, output, prompts, starts, executions, runners = self.invoke(["commands", "no"])
        self.assertEqual(code, 130, output)
        self.assertEqual(executions, [])
        self.assertEqual(len(starts), 2)
        self.assertIn("Command detail - review before starting", output)
        self.assertFalse(runners[0].payload_mutations)

    def test_existing_identity_hold_cannot_be_approved_as_a_telemetry_gap(self):
        code, output, prompts, starts, executions, runners = self.invoke(
            [], hard_reason="Kernel and device serial disagree: ORIGINAL / REPLACEMENT",
            extra=["--accept-optional-smart-gap"])
        # 0.8 shows a diagnostic-only plan instead of exiting before review.
        # Default no still performs nothing; no identity exception is granted.
        self.assertEqual(code, 130, output)
        self.assertEqual(executions, [])
        self.assertEqual(starts, [])
        self.assertIn("Available diagnostics and testing restrictions", output)
        self.assertIn("Information collection only", output)
        self.assertNotIn("Erases existing partitions", output)
        self.assertIn("serial disagree", output)
        self.assertFalse(runners[0].payload_mutations)

    def test_plan_only_displays_limitation_without_granting_or_executing_it(self):
        code, output, prompts, starts, executions, runners = self.invoke([], extra=["--plan-only"])
        self.assertEqual(code, 0, output)
        self.assertEqual(starts, [])
        self.assertEqual(executions, [])
        self.assertIn("SYNTHETIC OPTIONAL GAP", output)
        self.assertIn("Required telemetry gaps prevent PASS", output)
        self.assertFalse(runners[0].payload_mutations)


class OrdinaryDiagnosticEvidenceTests(unittest.TestCase):
    def response(self, stderr=""):
        argv = ["smartctl", "--json=o", "-x", "-d", "sat", "/dev/SYNTHETIC-ONLY"]
        obj = {"smartctl": {"exit_status": 4, "messages": [], "output": [
            "smartctl synthetic fixture", "Model: SYNTHETIC", "",
            "Read SCT Status failed: scsi error unsupported scsi opcode",
            "Read SCT Temperature History failed", "", "Native report ends here"]}}
        return models.CommandResult(argv, 4, json.dumps(obj), stderr)

    def test_json_embedded_native_error_and_bitmask_are_visible_without_debug(self):
        output = io.StringIO()
        runner = command_runner.Runner(terminal_ui.UI("never", output, output="normal"))
        result = self.response()
        runner.remember_diagnostic(result)
        self.assertTrue(runner.show_diagnostics())
        text = " ".join(output.getvalue().split())
        self.assertNotIn(shlex.join(result.argv), text)
        self.assertIn("smartctl returned 4", text)
        self.assertIn("smartctl returned 4", text)
        self.assertIn("Read SCT Status failed: scsi error unsupported scsi opcode", text)
        self.assertIn("Read SCT Temperature History failed", text)
        self.assertNotIn("Machine response did not establish", text)
        self.assertFalse(runner.show_diagnostics())

    def test_stderr_does_not_hide_separate_embedded_native_error(self):
        output = io.StringIO()
        runner = command_runner.Runner(terminal_ui.UI("never", output, output="normal"))
        runner.remember_diagnostic(self.response("A separate stderr diagnostic\n"))
        runner.show_diagnostics()
        text = " ".join(output.getvalue().split())
        self.assertIn("A separate stderr diagnostic", text)
        self.assertIn("Read SCT Status failed: scsi error unsupported scsi opcode", text)

    def test_core_report_prints_its_actual_source_argv_without_requery(self):
        output = io.StringIO()
        ui = terminal_ui.UI("never", output, output="verbose")
        runner = simulation.SimRunner("sata-ssd", ui)
        probe = simulation.SimProbe(runner, ui)
        execution = execution_flow.Execution(runner.device, models.Config(), runner, probe, ui)
        source = command_builders.smart_command(runner.device, core=True)
        obj = {"_disktest_smart_argv": source,
               "smartctl": {"output": ["SYNTHETIC CORE REPORT", "SMART overall-health: PASSED"]},
               "smart_status": {"passed": True}}
        with mock.patch.object(runner, "run", side_effect=AssertionError("Presentation must reuse captured evidence")):
            execution.present_smart(obj, "Required core SMART evidence")
        text = " ".join(output.getvalue().split())
        self.assertIn("Source: captured response from this earlier query", text)
        self.assertIn("earlier query — " + shlex.join(source), text)
        self.assertIn("SYNTHETIC CORE REPORT", obj["smartctl"]["output"])
        self.assertNotIn("SYNTHETIC CORE REPORT", text)  # do not dump the same native response twice
        self.assertNotIn(" -x ", text)


if __name__ == "__main__":
    unittest.main()
