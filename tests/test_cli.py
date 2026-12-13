"""CLI, actual shell launch, wizard and parallel synthetic-run tests."""
import concurrent.futures
import contextlib
import io
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from disktest_core import engine
from disktest_core import execution_flow
from test_foundation import ROOT

sys.path.insert(0, str(ROOT / "tools"))


def cli(*args, input_text=None, cwd=None, supervised=False):
    arguments = list(args)
    if not any(arg.split("=", 1)[0] in ("--log", "--log-level", "--no-log", "--help", "--version") for arg in arguments):
        arguments.append("--no-log")
    if supervised:
        from validate_cli08 import supervise_case
        result, evidence = supervise_case([sys.executable, str(ROOT / "disktest.py")] + arguments)
        if evidence["timed_out"]:
            raise AssertionError("Simulation exceeded the independent hard deadline: " + str(evidence))
        return result
    return subprocess.run([sys.executable, str(ROOT / "disktest.py")] + arguments,
                          input=input_text, text=True, capture_output=True, cwd=cwd or str(ROOT), timeout=15)


class CLITests(unittest.TestCase):
    def test_help_and_scenario_inventory_need_no_privileges_or_devices(self):
        for args in (("--help",), ("--version",), ("--list-scenarios",)):
            with self.subTest(args=args):
                result = cli(*args)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertTrue(result.stdout)

    def test_all_synthetic_fixtures_have_expected_dispositions_in_parallel(self):
        labels = {"PASS": "Required tests completed", "STOP": "Testing needs a compatible system",
                  "DISKTEST ERROR — DIAGNOSTICS ONLY": "Diagnostics collected; testing is still required",
                  "FAIL DRIVE": "Drive failed required checks",
                  "DISKTEST ERROR — CONNECTION": "Testing incomplete: connection needs attention",
                  "STOPPED UNSAFE": "Testing stopped: target safety needs attention",
                  "DISKTEST ERROR — INCOMPLETE": "Not qualified for release",
                  "DISKTEST ERROR — INTERRUPTED": "Testing interrupted; coverage is incomplete"}
        cases = (("sata-hdd", 0, "PASS"), ("sas-hdd", 0, "PASS"), ("sata-ssd", 0, "PASS"),
                 ("nvme-ssd", 0, "PASS"), ("nvme-4kn", 0, "PASS"), ("hpe-hdd", 0, "PASS"),
                 ("emc-520", 4, "STOP"), ("sun-disk", 3, "DISKTEST ERROR — INCOMPLETE"), ("usb-limited", 3, "DISKTEST ERROR — DIAGNOSTICS ONLY"),
                 ("medium-error", 2, "FAIL DRIVE"), ("crc-error", 3, "DISKTEST ERROR — CONNECTION"),
                 ("unsupported-selftest", 3, "DISKTEST ERROR — INCOMPLETE"), ("identity-change", 2, "STOPPED UNSAFE"),
                 ("discard-error", 3, "DISKTEST ERROR — INCOMPLETE"), ("cancel", 130, "DISKTEST ERROR — INTERRUPTED"))
        def run_case(case):
            name, expected, disposition = case
            args = ["--simulate", name, "--job-checked", "--allow-destructive", "--yes",
                    "--self-test", "both", "--color", "never", "--recovery", "auto"]
            if name == "discard-error":
                args.append("--discard")
            return case, cli(*args, supervised=True)
        with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
            for case, result in pool.map(run_case, cases):
                with self.subTest(scenario=case[0]):
                    self.assertEqual(result.returncode, case[1], result.stdout[-6000:] + result.stderr)
                    self.assertIn(labels[case[2]], " ".join(result.stdout.split()))
                    self.assertIn("Why:", result.stdout)
                    self.assertIn("Next:", result.stdout)
                    self.assertIn("SYNTHETIC", result.stdout)
                    self.assertNotIn("Traceback", result.stdout + result.stderr)
                    if case[0] == "crc-error":
                        self.assertIn("connection needs attention", result.stdout)
                        self.assertIn("ATA attribute 199 increased", result.stdout)

    def test_bash_zsh_and_sh_launch_the_same_single_file(self):
        for shell in ("bash", "zsh", "sh"):
            with self.subTest(shell=shell):
                executable = shutil.which(shell)
                if not executable:
                    self.skipTest(shell + " not installed")
                command = 'exec "$1" "$2" --simulate sata-hdd --job-checked --allow-destructive --self-test short --yes --color never --no-log'
                result = subprocess.run([executable, "-c", command, "disktest-shell-test", sys.executable,
                                         str(ROOT / "disktest.py")], capture_output=True, text=True, timeout=15)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertIn("Required tests completed", result.stdout)

    def test_simulation_creates_no_log_or_checkpoint_files(self):
        with tempfile.TemporaryDirectory() as directory:
            result = cli("--simulate", "nvme-4kn", "--job-checked", "--allow-destructive", "--yes",
                         "--color", "never", cwd=directory)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(list(Path(directory).iterdir()), [])

    def test_plan_only_does_not_start_the_workflow(self):
        result = cli("--simulate", "sata-hdd", "--plan-only", "--color", "never")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("PLAN ONLY", result.stdout)
        self.assertNotIn("  $ parted", result.stdout)
        self.assertNotIn("  $ smartctl -t", result.stdout)

    def test_yes_never_bypasses_mutation_authorization(self):
        result = cli("--simulate", "sata-hdd", "--job-checked", "--yes", "--color", "never")
        self.assertEqual(result.returncode, 3)
        self.assertIn("Not qualified for release", result.stdout)
        self.assertNotIn("  $ parted", result.stdout)
        self.assertIn("allow-destructive", result.stdout)

    def test_expected_serial_mismatch_stops_before_workload(self):
        result = cli("--simulate", "sata-hdd", "--expect-serial", "WRONG", "--yes", "--color", "never")
        self.assertEqual(result.returncode, 2)
        self.assertNotIn("  $ dd", result.stdout)
        self.assertIn("contradicts observed", result.stdout)

    def test_invalid_finite_parameters_are_rejected(self):
        for option, value in (("--timeout", "nan"), ("--timeout", "inf"), ("--timeout", "-1"),
                              ("--heartbeat", "0"), ("--selftest-timeout", "0"),
                              ("--max-temperature", "nan"), ("--sample-bytes", "0")):
            with self.subTest(option=option, value=value):
                result = cli("--simulate", "sata-hdd", option, value, "--yes")
                self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
                self.assertNotIn("  $ dd", result.stdout)

    def test_unknown_arguments_cannot_be_passed_through_to_native_tools(self):
        result = cli("--simulate", "sata-hdd", "--native-argument=--sanitize", "--yes")
        self.assertEqual(result.returncode, 2)
        self.assertIn("unrecognized arguments", result.stderr)

    def test_no_tty_without_yes_never_executes_a_plan(self):
        result = cli("--simulate", "sata-hdd", "--job-checked", "--color", "never", input_text="yes\n")
        self.assertEqual(result.returncode, 2)
        self.assertIn("No interactive terminal", result.stdout)
        self.assertNotIn("  $ dd", result.stdout)

    def test_color_control_does_not_change_conclusion(self):
        plain = cli("--simulate", "sata-hdd", "--job-checked", "--allow-destructive", "--yes", "--color", "never")
        colored = cli("--simulate", "sata-hdd", "--job-checked", "--allow-destructive", "--yes", "--color", "always")
        self.assertEqual(plain.returncode, colored.returncode)
        self.assertNotIn("\x1b[", plain.stdout)
        self.assertIn("\x1b[", colored.stdout)


class WizardTests(unittest.TestCase):
    def run_wizard(self, response, *, choose_log=True):
        output = io.StringIO()
        prompts = []
        def read(prompt):
            prompts.append(prompt)
            if len(prompts) > 30:
                self.fail("Wizard made no progress within 30 input questions: " + repr(prompts))
            if choose_log and prompt.startswith("Log level"):
                return "none"
            value = response(prompt, prompts)
            # Existing journeys explicitly choose the synthetic row instead
            # of the removed implicit default.
            return "1" if prompt.startswith("Device") and value == "" else value
        with contextlib.redirect_stdout(output), mock.patch("builtins.input", side_effect=read):
            code = engine.main(["--simulate", "sata-hdd", "--interactive", "--self-test", "short", "--color", "never"])
        return code, prompts, output.getvalue()

    @staticmethod
    def approve(prompt, seen):
        return "yes" if prompt.startswith(("Does this model", "Start this procedure", "Are all these work-order")) else ""

    def test_device_then_one_identity_review_then_consequential_choices(self):
        code, prompts, output = self.run_wizard(self.approve)
        self.assertEqual(code, 0, output)
        expected = ("Log level", "Device", "Does this model and serial match your drive", "Brand/OEM on the physical label")
        self.assertLessEqual(len(prompts), 6, prompts)
        for prompt, prefix in zip(prompts[:4], expected):
            self.assertTrue(prompt.startswith(prefix), (prefix, prompts))
            if prefix == "Device":
                self.assertEqual(prompt, "Device: ")
            else:
                self.assertIn("[", prompt)
        self.assertEqual(sum(prompt.startswith("Are all these work-order") for prompt in prompts), 1, prompts)
        self.assertTrue(prompts[-1].startswith("Start this procedure"), prompts)
        self.assertFalse(any("workshop/read/info" in prompt or "technical/company" in prompt for prompt in prompts))
        self.assertIn("SIM-SATA-HDD", output)
        self.assertIn("SIMULATED WORKSHOP HDD", output)
        self.assertFalse(any(prompt.startswith(("Serial number", "Model [", "Vendor [", "Firmware [",
                         "Command protocol", "Logical sector", "Rotation RPM")) for prompt in prompts))
        self.assertIn("\nResult\n", output)

    def test_serial_or_model_no_returns_to_selection_before_any_workload(self):
        checkpoints = []
        def response(prompt, seen):
            if prompt.startswith("Does this model and serial match your drive") and sum(
                    p.startswith("Does this model and serial match your drive") for p in seen) == 1:
                checkpoints.append("rejected")
                return "no"
            if prompt.startswith("Device") and checkpoints:
                return "1"  # Fresh selection; a rejected target is not an Enter default.
            return self.approve(prompt, seen)
        original_execute = execution_flow.execute
        executions = []
        def checked_execute(device, config, runner, probe, ui=None):
            executions.append((config.audited, config.expect_serial, device.serial))
            self.assertEqual(checkpoints, ["rejected"])
            return original_execute(device, config, runner, probe, ui)
        with mock.patch.object(execution_flow, "execute", side_effect=checked_execute):
            code, prompts, output = self.run_wizard(response)
        self.assertEqual(code, 0, output)
        self.assertEqual(sum(p.startswith("Device") for p in prompts), 2)
        self.assertEqual(sum(p.startswith("Does this model and serial match your drive") for p in prompts), 2)
        self.assertEqual(executions, [(True, "SIM-SATA-HDD", "SIM-SATA-HDD")])
        self.assertNotIn("Previous target closed", output)
        self.assertTrue(any(p.startswith("Device [/dev/sdz]") for p in prompts))

    def test_back_at_root_review_stays_before_one_execution(self):
        def response(prompt, seen):
            if prompt.startswith("Start this procedure") and sum(p.startswith("Start this procedure") for p in seen) == 1:
                return "back"
            return self.approve(prompt, seen)
        original_execute = execution_flow.execute
        with mock.patch.object(execution_flow, "execute", wraps=original_execute) as execute:
            code, prompts, output = self.run_wizard(response)
        self.assertEqual(code, 0, output)
        self.assertEqual(sum(p.startswith("Device") for p in prompts), 1)
        self.assertEqual(sum(p.startswith("Does this model and serial match your drive") for p in prompts), 1)
        self.assertEqual(sum(p.startswith("Start this procedure") for p in prompts), 2)
        self.assertEqual(execute.call_count, 1)

    def test_declined_default_confirmation_does_not_execute(self):
        with mock.patch.object(execution_flow, "execute", side_effect=AssertionError("Decline executed a workflow")):
            code, prompts, output = self.run_wizard(lambda prompt, seen: "yes" if prompt.startswith(("Does this model", "Are all these work-order", "Quit this run")) else "")
        self.assertEqual(code, 130)
        self.assertTrue(prompts[-2].startswith("Start this procedure [No]"), prompts)
        self.assertTrue(prompts[-1].startswith("Quit this run? [No]"), prompts)
        self.assertNotIn("  $ dd", output)
        self.assertIn("Not started — you chose to quit", output)

    def test_rejected_identity_then_eof_never_executes(self):
        def response(prompt, seen):
            if prompt.startswith("Does this model and serial match your drive"):
                return "no"
            if prompt.startswith("Device") and sum(p.startswith("Device") for p in seen) > 1:
                raise EOFError()
            return ""
        with mock.patch.object(execution_flow, "execute", side_effect=AssertionError("Rejected target executed")):
            code, prompts, output = self.run_wizard(response)
        self.assertEqual(code, 130)
        self.assertEqual(sum(p.startswith("Device") for p in prompts), 2)
        self.assertNotIn("  $ dd", output)
        self.assertIn("\nResult\n", output)

    def test_eof_at_first_question_gives_incomplete_conclusion(self):
        def response(prompt, seen):
            raise EOFError()
        code, prompts, output = self.run_wizard(response, choose_log=False)
        self.assertEqual(code, 130)
        self.assertEqual(len(prompts), 1)
        self.assertTrue(prompts[0].startswith("Log level"))
        self.assertIn("\nResult\n", output)


if __name__ == "__main__":
    unittest.main()
