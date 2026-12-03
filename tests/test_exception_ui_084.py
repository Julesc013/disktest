"""Actual interactive continuation decisions on synthetic hardware only."""
import contextlib
import io
import re
import unittest
from unittest import mock

from test_foundation import dc


class ExceptionUI084Tests(unittest.TestCase):
    def journey(self, scenario, script=(), start="no", extra=()):
        output, prompts, pending, executions = io.StringIO(), [], list(script), []
        execute = dc.execute

        def record_execution(device, config, runner, probe, ui=None):
            outcome = execute(device, config, runner, probe, ui)
            executions.append((outcome, list(runner.history)))
            return outcome

        def answer(prompt):
            prompts.append(prompt)
            if len(prompts) > 40:
                self.fail("Interactive review stopped making progress: " + repr(prompts))
            if pending and prompt.startswith(pending[0][0]):
                return pending.pop(0)[1]
            if prompt.startswith("Are all these work-order"):
                return "yes"
            if prompt.startswith("Review a scoped exception"):
                return ""
            if prompt.startswith(("Start this procedure", "Collect the diagnostic")):
                if pending:
                    self.fail("Expected review question was never offered: " + repr(pending[0]))
                return start
            if prompt.startswith(("Device (", "Does this model", "Brand/OEM")):
                return ""
            self.fail("Unexpected actual prompt: " + prompt)

        with contextlib.redirect_stdout(output), mock.patch("builtins.input", side_effect=answer), \
                mock.patch.object(dc.subprocess, "Popen", side_effect=AssertionError("No physical command")), \
                mock.patch.object(dc, "execute", side_effect=record_execution):
            code = dc.main(["--simulate", scenario, "--interactive", "--no-log", "--color", "never",
                            "--output", "readable"] + list(extra))
        self.assertEqual(pending, [], "Unvisited review inputs")
        return code, prompts, output.getvalue(), executions

    def authorization(self, confirmation=None, scenario="diagnostic-gap"):
        if confirmation is None:
            confirmation = "SIM-" + scenario.upper() + " QO-SYNTHETIC-084"
        return (("Review a scoped exception", "1"), ("Exception number", "1"),
                ("Authorize this specific risk and scope", "yes"),
                ("Authorized job/exception reference", "QO-SYNTHETIC-084"),
                ("Reason for this exception", "Owner requests the permitted host tests despite missing health evidence"),
                ("Target serial and reference", confirmation))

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
        self.assertIn("HOLD INCOMPLETE", output)

    def test_unaffected_healthy_start_has_no_exception_question(self):
        code, prompts, output, executions = self.journey("sata-hdd")
        self.assertEqual(code, 130, output)
        self.assertFalse(any("exception" in prompt.lower() for prompt in prompts), prompts)
        self.assertIn("operator declined", output)
        self.assertNotIn("CMD [SYNTHETIC] parted", output)
        self.assertFalse(executions)

    def test_locked_target_offers_no_override_and_keeps_diagnostics_only(self):
        code, prompts, output, executions = self.journey("sed-locked")
        self.assertEqual(code, 130, output)
        self.assertFalse(any("exception" in prompt.lower() for prompt in prompts), prompts)
        self.assertIn("Diagnostic information only", output)
        self.assertNotIn("CMD [SYNTHETIC] parted", output)
        self.assertNotIn("CMD [SYNTHETIC] dd", output)
        self.assertFalse(executions)

    def test_default_keeps_safe_read_plan_and_offers_exception_only_once(self):
        code, prompts, output, executions = self.journey("diagnostic-gap", start="yes")
        self.assert_read_only_completion(code, output, executions)
        compact = re.sub(r"\s+", " ", output)
        self.assertGreaterEqual(compact.count("Procedure: HDD procedure - limited coverage"), 2,
                                "Both the offered plan and the conclusion must describe the selected coverage")
        self.assertNotIn("Procedure: HDD procedure - one full zero write", compact)
        offers = [prompt for prompt in prompts if prompt.startswith("Review a scoped exception")]
        self.assertEqual(len(offers), 1, prompts)
        self.assertIn("[0]", offers[0])
        self.assertLess(prompts.index(offers[0]), next(i for i, prompt in enumerate(prompts)
                        if prompt.startswith("Are all these work-order")))
        self.assertFalse(any(prompt.startswith("Authorize this specific risk") for prompt in prompts))

    def test_unclassified_command_failure_requires_permission_before_host_reads(self):
        code, prompts, output, executions = self.journey("diagnostic-command-gap", start="yes")
        self.assertEqual(code, 3, output)
        self.assertEqual(len(executions), 1, output)
        outcome, history = executions[0]
        self.assertEqual(outcome.read_bytes, 0)
        self.assertEqual(outcome.written_bytes, 0)
        self.assertEqual(outcome.full_written_bytes, 0)
        self.assertFalse(outcome.mutation_attempted)
        self.assertIn("HOLD INCOMPLETE", output)
        compact = re.sub(r"\s+", " ", output)
        self.assertIn("Procedure: Diagnostic information only", compact)
        self.assertNotIn("Procedure: HDD procedure - one full zero write", compact)
        self.assertEqual(sum(prompt.startswith("Review a scoped exception") for prompt in prompts), 1)

    def test_exact_double_confirmation_allows_host_tests_but_cannot_earn_pass(self):
        for scenario in ("diagnostic-gap", "diagnostic-command-gap"):
            with self.subTest(scenario=scenario):
                code, prompts, output, executions = self.journey(scenario, self.authorization(scenario=scenario), start="yes")
                self.assertEqual(code, 3, output)
                self.assertEqual(len(executions), 1, output)
                outcome, history = executions[0]
                self.assertGreater(outcome.full_written_bytes, 0)
                self.assertGreater(outcome.written_bytes, 0)
                self.assertTrue(any(argv[0] == "parted" for argv in history), history)
                self.assertTrue(any(argv[0] == "dd" and "if=/dev/zero" in argv for argv in history), history)
                self.assertFalse(any(argv[0] == "smartctl" and "-t" in argv or argv[0] == "blkdiscard"
                                     for argv in history), history)
                confirmation = next(i for i, prompt in enumerate(prompts) if prompt.startswith("Target serial and reference"))
                order = next(i for i, prompt in enumerate(prompts) if prompt.startswith("Are all these work-order"))
                start = next(i for i, prompt in enumerate(prompts) if prompt.startswith("Start this procedure"))
                self.assertLess(confirmation, order)
                self.assertLess(order, start)
                self.assertIn("H-DIAGNOSTIC-EVIDENCE", output)
                self.assertIn("HOLD INCOMPLETE", output)
                self.assertNotIn("FINAL CONCLUSION — PASS", output)

    def test_declining_specific_risk_keeps_safe_read_plan(self):
        script = (("Review a scoped exception", "1"), ("Exception number", "1"),
                  ("Authorize this specific risk and scope", ""))
        code, prompts, output, executions = self.journey("diagnostic-gap", script, start="yes")
        self.assert_read_only_completion(code, output, executions)
        risk = next(prompt for prompt in prompts if prompt.startswith("Authorize this specific risk"))
        self.assertIn("[no]", risk)
        self.assertFalse(any(prompt.startswith("Target serial and reference") for prompt in prompts))
        self.assertEqual(sum(prompt.startswith("Review a scoped exception") for prompt in prompts), 1)

    def test_return_from_exception_menu_defaults_to_zero(self):
        for answer in ("", "0", "done", "back"):
            with self.subTest(answer=answer):
                script = (("Review a scoped exception", "1"), ("Exception number", answer))
                code, prompts, output, executions = self.journey("diagnostic-gap", script, start="yes")
                self.assert_read_only_completion(code, output, executions)
                choice = next(prompt for prompt in prompts if prompt.startswith("Exception number"))
                self.assertIn("[0]", choice)
                self.assertFalse(any(prompt.startswith("Authorize this specific risk") for prompt in prompts))

    def test_empty_second_confirmation_cancels_without_mutation(self):
        code, prompts, output, executions = self.journey("diagnostic-gap", self.authorization(""), start="yes")
        self.assert_read_only_completion(code, output, executions)
        self.assertIn("No exception recorded", output)

    def test_wrong_target_confirmation_is_rejected_without_mutation(self):
        code, prompts, output, executions = self.journey("diagnostic-gap",
            self.authorization("ANOTHER-DISK QO-SYNTHETIC-084"), start="yes")
        self.assert_read_only_completion(code, output, executions)
        self.assertIn("Exception not granted", output)

    def test_grant_alone_never_starts_the_approved_host_work(self):
        code, prompts, output, executions = self.journey("diagnostic-gap", self.authorization(), start="no")
        self.assertEqual(code, 130, output)
        self.assertFalse(executions)
        self.assertIn("operator declined", output)

    def test_material_settings_change_requires_new_exception_review(self):
        script = self.authorization() + (("Start this procedure", "settings"),
            ("Setting", "2"), ("Maximum bytes per verified sample", "512MiB"),
            ("Setting", "0")) + self.authorization()
        code, prompts, output, executions = self.journey("diagnostic-gap", script, start="no")
        self.assertEqual(code, 130, output)
        self.assertFalse(executions)
        self.assertEqual(sum(prompt.startswith("Review a scoped exception") for prompt in prompts), 2, prompts)
        self.assertEqual(sum(prompt.startswith("Target serial and reference") for prompt in prompts), 2, prompts)


if __name__ == "__main__":
    unittest.main()
