"""Actual interactive continuation decisions on synthetic hardware only.

The 0.8.4 coverage is retained with the single-choice 0.8.5 interaction.
"""
import contextlib
import copy
import io
import re
import unittest
from unittest import mock

import subprocess
import sys
from disktest import constants
from disktest import engine
from disktest import execution_flow



class ExceptionUI084Tests(unittest.TestCase):
    def journey(self, scenario, script=(), start="no", extra=(), job="yes"):
        output, prompts, pending, executions = io.StringIO(), [], list(script), []
        execute = execution_flow.execute
        self.approved_configs = []

        def record_execution(device, config, runner, probe, ui=None):
            self.approved_configs.append(copy.deepcopy(config))
            outcome = execute(device, config, runner, probe, ui)
            executions.append((outcome, list(runner.history)))
            return outcome

        def answer(prompt):
            prompts.append(prompt)
            if len(prompts) > 80:
                self.fail("Interactive review stopped making progress: " + repr(prompts))
            if pending and prompt.startswith(pending[0][0]):
                value = pending.pop(0)[1]
                if isinstance(value, BaseException):
                    raise value
                return value
            if prompt.startswith("Quit this run"):
                return "yes"
            if prompt.startswith("Are all these work-order"):
                return job
            if prompt.startswith("Does this model"):
                return "yes"
            if prompt.startswith(("Start this procedure", "Collect these diagnostics", "Continue with these changes")):
                if pending:
                    self.fail("Expected review question was never offered: " + repr(pending[0]))
                return start
            if prompt.startswith("Device"):
                return "1"
            if prompt.startswith(("Brand/OEM", "Next action")):
                return ""
            self.fail("Unexpected actual prompt: " + prompt)

        with contextlib.redirect_stdout(output), mock.patch("builtins.input", side_effect=answer), \
                mock.patch.object(sys.stdin, "isatty", return_value=True), \
                mock.patch.object(subprocess, "Popen", side_effect=AssertionError("No physical command")), \
                mock.patch.object(execution_flow, "execute", side_effect=record_execution):
            code = engine.main(["--simulate", scenario, "--interactive", "--no-log", "--color", "never",
                            "--output", "readable"] + list(extra))
        self.assertEqual(pending, [], "Unvisited review inputs")
        return code, prompts, output.getvalue(), executions

    def assert_read_only_completion(self, code, output, executions):
        self.assertEqual(code, 3, output)
        self.assertEqual(len(executions), 1, output)
        outcome, history = executions[0]
        self.assertEqual(outcome.full_written_bytes, 0)
        self.assertEqual(outcome.written_bytes, 0)
        self.assertGreater(outcome.read_bytes, 0)
        self.assertIn("Full readback: full logical read complete", re.sub(r"\s+", " ", output))
        self.assertTrue(all(not (argv[0] == "parted" or
                                argv[0] == "wipefs" and "--all" in argv or
                                argv[0] == "smartctl" and "-t" in argv or
                                argv[0] == "dd" and "if=/dev/zero" in argv or
                                argv[0] == "blkdiscard") for argv in history), history)
        self.assertEqual(outcome.verdict, "BLOCKED — REQUIRED EVIDENCE OR ACCEPTANCE")

    def test_unaffected_healthy_start_has_no_exception_question(self):
        code, prompts, output, executions = self.journey("sata-hdd")
        self.assertEqual(code, 130, output)
        self.assertFalse(any("Continue with these changes" in prompt for prompt in prompts))
        self.assertIn("chose to quit", output)
        self.assertFalse(executions)

    def test_locked_target_offers_no_override_and_keeps_diagnostics_only(self):
        code, prompts, output, executions = self.journey("sed-locked")
        self.assertEqual(code, 130, output)
        self.assertFalse(any("Continue with these changes" in prompt for prompt in prompts))
        self.assertIn("Diagnostic information only", output)
        self.assertFalse(executions)

    def test_no_or_enter_requires_confirmed_quit_without_a_hidden_limited_run(self):
        for scenario in ("diagnostic-gap", "diagnostic-command-gap"):
            for answer in ("", "no", "n"):
                with self.subTest(scenario=scenario, answer=answer):
                    code, prompts, output, executions = self.journey(scenario, start=answer)
                    self.assertEqual(code, 130, output)
                    self.assertFalse(executions)
                    decision = [p for p in prompts if p.startswith("Continue with these changes")]
                    self.assertEqual(len(decision), 1)
                    self.assertIn("[No]", decision[0])
                    self.assertFalse(any(p.startswith("Start this procedure") for p in prompts))
                    self.assertEqual(sum(p.startswith("Quit this run") for p in prompts), 1)
                    self.assertEqual(self.approved_configs, [])

    def test_repeated_enter_returns_to_scope_without_quitting_or_approving(self):
        script = (("Continue with these changes", ""), ("Quit this run", ""),
                  ("Continue with these changes", ""), ("Quit this run", ""),
                  ("Continue with these changes", "no"), ("Quit this run", "yes"))
        code, prompts, output, executions = self.journey("diagnostic-gap", script)
        self.assertEqual(code, 130, output)
        self.assertFalse(executions)
        self.assertEqual(sum(p.startswith("Continue with these changes") for p in prompts), 3)
        self.assertEqual(sum(p.startswith("Quit this run") for p in prompts), 3)

    def test_ctrl_c_pause_can_return_to_the_same_scope_then_approve_once(self):
        script = (("Continue with these changes", KeyboardInterrupt()),
                  ("Quit this run", ""), ("Continue with these changes", "yes"))
        code, prompts, output, executions = self.journey("diagnostic-gap", script)
        self.assertEqual(code, 3, output)
        self.assertEqual(len(executions), 1)
        self.assertGreater(executions[0][0].full_written_bytes, 0)
        self.assertFalse(any(p.startswith("Start this procedure") for p in prompts))

    def test_one_yes_starts_host_work_without_another_start_or_typed_confirmation(self):
        for scenario in ("diagnostic-gap", "diagnostic-command-gap"):
            with self.subTest(scenario=scenario):
                code, prompts, output, executions = self.journey(scenario, start="y")
                self.assertEqual(code, 3, output)
                self.assertEqual(len(executions), 1, output)
                outcome, history = executions[0]
                self.assertGreater(outcome.full_written_bytes, 0)
                self.assertTrue(any(argv[0] == "parted" for argv in history))
                self.assertFalse(any(argv[0] == "smartctl" and "-t" in argv or argv[0] == "blkdiscard"
                                     for argv in history))
                decisions = [i for i, p in enumerate(prompts) if p.startswith("Continue with these changes")]
                self.assertEqual(len(decisions), 1)
                order = next(i for i, p in enumerate(prompts) if p.startswith("Are all these work-order"))
                self.assertLess(order, decisions[0])
                self.assertFalse(any(p.startswith(("Start this procedure", "Authorize this specific risk",
                    "Target serial", "Authorized job/exception", "Reason for this exception", "Exception number")) for p in prompts))
                self.assertEqual(output.count("Procedure for this drive"), 1)
                self.assertIn("Erases existing partitions and data", output)
                self.assertIn("Missing health evidence still prevents PASS", output)
                expected = ("BLOCKED — REQUIRED EVIDENCE OR ACCEPTANCE" if scenario == "diagnostic-gap"
                            else "DISKTEST ERROR — INCOMPLETE")
                self.assertEqual(outcome.verdict, expected)
                record = self.approved_configs[0].exceptions[0]
                self.assertEqual(record["confirmation_method"], "yes-no")
                self.assertEqual(record["confirmation"], "yes")
                self.assertFalse(record["acceptance_waived"])

    def test_explicit_limited_choice_preserves_safe_read_option(self):
        script = (("Continue with these changes", "limited"),)
        code, prompts, output, executions = self.journey("diagnostic-gap", script, start="yes")
        self.assert_read_only_completion(code, output, executions)
        self.assertFalse(self.approved_configs[0].exceptions)
        self.assertEqual(sum(p.startswith("Continue with these changes") for p in prompts), 1)
        self.assertEqual(sum(p.startswith("Start this procedure") for p in prompts), 1)

    def test_work_order_no_stops_before_scoped_approval(self):
        code, prompts, output, executions = self.journey("diagnostic-command-gap", job="")
        self.assertEqual(code, 2, output)
        self.assertFalse(executions)
        self.assertFalse(any(p.startswith("Continue with these changes") for p in prompts))
        order = next(p for p in prompts if p.startswith("Are all these work-order"))
        self.assertIn("[No]", order)

    def test_help_commands_and_full_plan_do_not_grant_authority(self):
        script = (("Continue with these changes", "?"),
                  ("Continue with these changes", "commands"),
                  ("Continue with these changes", "plan"))
        code, prompts, output, executions = self.journey("diagnostic-gap", script, start="no")
        self.assertEqual(code, 130, output)
        self.assertFalse(executions)
        self.assertIn("Command detail", output)
        self.assertNotIn("Approved plan SHA256", output)

    def test_cancellation_or_eof_during_scoped_decision_runs_nothing(self):
        for answer in (KeyboardInterrupt(), EOFError(), "quit"):
            with self.subTest(answer=type(answer).__name__):
                code, prompts, output, executions = self.journey("diagnostic-gap",
                    (("Continue with these changes", answer),))
                self.assertEqual(code, 130, output)
                self.assertFalse(executions)

    def test_material_settings_change_rebuilds_unapproved_scope(self):
        script = (("Continue with these changes", "settings"),
            ("Option group", "1"), ("Setting", "2"), ("Maximum bytes per verified sample", "512MiB"),
            ("Setting", "0"), ("Option group", "0"))
        code, prompts, output, executions = self.journey("diagnostic-gap", script, start="yes")
        self.assertEqual(code, 3, output)
        self.assertEqual(len(executions), 1)
        self.assertEqual(sum(p.startswith("Continue with these changes") for p in prompts), 2)
        self.assertEqual(self.approved_configs[0].sample_bytes, 512 * constants.MIB)
        self.assertEqual(len(self.approved_configs[0].exceptions), 1)

    def test_step_pauses_need_only_enter_and_do_not_repeat_authorization(self):
        code, prompts, output, executions = self.journey("diagnostic-gap", start="yes", extra=("--step",))
        self.assertEqual(code, 3, output)
        pauses = [p for p in prompts if p.startswith("Next action")]
        self.assertTrue(pauses)
        self.assertTrue(all(p == "Next action [Continue]: " for p in pauses))
        self.assertIn("Continue [Enter] | Back [b] | Quit [q]", output)
        self.assertEqual(sum(p.startswith("Continue with these changes") for p in prompts), 1)
        self.assertGreater(executions[0][0].full_written_bytes, 0)


if __name__ == "__main__":
    unittest.main()
