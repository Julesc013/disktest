"""Shared recovery policy, reservations and actual synthetic fallback branches."""
import io
import dataclasses
import json
import unittest
from unittest import mock

import subprocess
import sys
import time
from disktest import command_builders
from disktest import command_contracts
from disktest import command_runner
from disktest import disk_health
from disktest import dispatch
from disktest import execution_flow
from disktest import linux_discovery
from disktest import models
from disktest import operator_review
from disktest import recovery_control
from disktest import runtime_errors
from disktest import simulation
from disktest import terminal_ui

from support.workflow import environment
import test_remedies_09 as remedies
import test_smart_recovery_051 as smart
from support.linux_probe import LinuxFixture


class FixtureRunner(command_runner.Runner):
    simulated = True
    def __init__(self, interactive=False):
        super().__init__(terminal_ui.UI("never", io.StringIO()))
        self.interactive = interactive
        self.history = []
        self.active = None

    def run(self, argv, **kwargs):
        self.history.append(list(argv))
        return self.capture_fixture(models.CommandResult(list(argv), 0))

    def capture_fixture(self, result):
        # Journal fixture below enters the live-only decision branch, while
        # its explicitly synthetic terminal provenance performs no native I/O.
        previous, self.simulated = self.simulated, True
        try:
            return self.command_finished(result, self.command_started(result.argv))
        finally:
            self.simulated = previous


class RecoveryPolicyTests(unittest.TestCase):
    @staticmethod
    def modes():
        return (("auto", 2, False, None, False, True), ("ask", 2, True, "yes", False, True),
                ("ask", 2, True, "no", False, False), ("ask", 2, False, None, False, False),
                ("stop", 2, False, None, False, False), ("auto", 0, False, None, False, True))

    @staticmethod
    def policy(runner, mode, retries, interactive, exhausted):
        controller = recovery_control.recovery_controller(runner, models.Config(recovery=mode, retries=retries))
        runner.interactive = interactive
        return controller

    def test_auto_ask_stop_and_zero_reach_the_actual_async_branch(self):
        cases = (("auto", 2, False, None, True), ("ask", 2, True, "yes", True),
                 ("ask", 2, True, "no", False), ("ask", 2, False, None, False),
                 ("stop", 2, False, None, False), ("auto", 0, False, None, True))
        for mode, retries, interactive, answer, expected in cases:
            with self.subTest(mode=mode, retries=retries, interactive=interactive, answer=answer):
                with mock.patch.object(subprocess, "Popen", side_effect=AssertionError("No native I/O")), \
                        mock.patch.object(sys.stdin, "isatty", return_value=interactive):
                    device, config, runner, probe, ui = environment("async-fallback", recovery=mode, retries=retries)
                    workflow = execution_flow.Execution(device, config, runner, probe, ui)
                    with mock.patch.object(ui, "question", return_value=answer) as question:
                        outcome = workflow.execute()
                self.assertTrue(runner.async_failed)
                self.assertEqual(workflow.read_backend_fallback, expected)
                original = next(argv for argv in runner.history if argv[0] == "fio" and "--rw=read" in argv
                                and "--ioengine=libaio" in argv)
                alternative = ["--ioengine=psync" if arg.startswith("--ioengine=") else
                               "--iodepth=1" if arg.startswith("--iodepth=") else arg for arg in original]
                self.assertEqual(runner.history.count(alternative), int(expected))
                attempts = [event for event in outcome.recovery_events if event["route"] == "read-engine" and event["state"] == "attempted"]
                self.assertEqual(len(attempts), int(expected))
                if mode != "ask" or not interactive:
                    question.assert_not_called()

    def test_optional_syntax_obeys_recovery_modes(self):
        cases = (("auto", 2, False, None, True), ("ask", 2, True, "yes", True),
                 ("ask", 2, True, "no", False), ("ask", 2, False, None, False),
                 ("stop", 2, False, None, False), ("auto", 0, False, None, True))
        for mode, retries, interactive, answer, expected in cases:
            with self.subTest(mode=mode, retries=retries, interactive=interactive, answer=answer):
                with mock.patch.object(subprocess, "Popen", side_effect=AssertionError("No native I/O")):
                    device, config, runner, probe, ui = environment("nvme-ssd", remedies.RemedyRegressionTests.optional_runner(""),
                                                                   recovery=mode, retries=retries)
                    workflow = execution_flow.Execution(device, config, runner, probe, ui)
                    runner.interactive = interactive
                    with mock.patch.object(ui, "question", return_value=answer) as question:
                        workflow.optional(["nvme", "id-ctrl", device.controller, "-H"])
                self.assertEqual(len(runner.injected), 1)
                actual = [argv for argv in runner.history if argv[:2] == ["nvme", "id-ctrl"] and "-H" not in argv]
                self.assertEqual(len(actual), int(expected))
                self.assertEqual(workflow.recovery.used, int(expected))
                self.assertEqual(question.call_count, int(mode == "ask" and interactive))

    def test_reservation_release_and_attempted_launch_are_distinct(self):
        runner = FixtureRunner()
        controller = recovery_control.RecoveryController(models.Config(retries=1), runner)
        route = controller.route("existing-firmware-wait", target_epoch="synthetic-epoch", reason="fixture")
        def refused():
            raise runtime_errors.CheckError("identity changed before native dispatch")
        with self.assertRaises(runtime_errors.CheckError):
            controller.dispatch(route, ["nvme", "id-ctrl", "/dev/nvme999"], refused)
        self.assertEqual((controller.used, route.attempts), (0, 0))
        self.assertEqual(controller.events[-1]["state"], "reservation-released")
        def launch_failed():
            runner.dispatch_entered(["nvme", "id-ctrl", "/dev/nvme999"], "synthetic-spawn-attempt")
            runner.history.append(["nvme", "id-ctrl", "/dev/nvme999"])
            raise runtime_errors.CheckError("spawn attempt failed")
        with self.assertRaises(runtime_errors.CheckError):
            controller.dispatch(route, ["nvme", "id-ctrl", "/dev/nvme999"], launch_failed)
        self.assertEqual((controller.used, route.attempts), (1, 1))
        self.assertEqual(controller.events[-1]["state"], "attempted")
        with self.assertRaises(dispatch.RecoveryDenied):
            controller.run(route, ["nvme", "id-ctrl", "/dev/nvme999"])
        self.assertEqual(len(runner.history), 1)

    def test_distinct_adapters_share_original_question_and_decline_cycles(self):
        runner = FixtureRunner(interactive=True)
        controller = recovery_control.RecoveryController(models.Config(retries=2, recovery="ask"), runner)
        original = models.CommandResult(["original"], 1, stderr="unknown option")
        route = controller.route("optional-syntax", original, "target-1", "compatible read")
        with mock.patch.object(runner.ui, "question", return_value="yes") as question:
            controller.run(route, ["nvme", "id-ctrl", "/dev/nvme999", "-H"])
            alternate = controller.route("another-adapter", original, "target-1", "same failure")
            self.assertIs(route, alternate)
            controller.run(alternate, ["nvme", "id-ctrl", "/dev/nvme999"])
            controller.run(alternate, ["nvme", "id", "ctrl", "/dev/nvme999"])
            with self.assertRaises(dispatch.RecoveryDenied):
                controller.run(alternate, ["nvme", "id-ctrl", "/dev/nvme999"])
        self.assertEqual(question.call_count, 1)
        self.assertEqual(controller.used, 3)
        self.assertEqual(len(runner.history), 3)

    def test_smart_core_query_uses_policy_before_discovery_or_execution(self):
        for mode, retries, interactive, answer, exhausted, expected in self.modes():
            with self.subTest(mode=mode, retries=retries, answer=answer, exhausted=exhausted):
                runner = smart.QueueRunner([smart.result(smart.evidence(4, [smart.CAUSE])), smart.result()])
                probe = linux_discovery.Probe(runner)
                controller = self.policy(runner, mode, retries, interactive, exhausted)
                with mock.patch.object(runner.ui, "question", return_value=answer):
                    obj, issues = probe.smart(smart.synthetic_device())
                self.assertEqual(len(runner.history), 2 if expected else 1)
                self.assertEqual(bool(probe.last_smart_recovered), expected)
                self.assertEqual(len([event for event in controller.events if event["state"] == "attempted"]), int(expected))
                if not expected:
                    self.assertTrue(issues)

    def test_inventory_column_fallback_uses_the_same_recovery_modes(self):
        for mode, retries, interactive, answer, exhausted, expected in self.modes():
            with self.subTest(mode=mode, retries=retries, answer=answer, exhausted=exhausted), LinuxFixture() as fixture:
                original, calls = fixture.runner.run, []
                def response(argv, **kwargs):
                    if argv[0] != "lsblk":
                        return original(argv, **kwargs)
                    calls.append(list(argv))
                    fixture.runner.history.append(list(argv))
                    if len(calls) == 1:
                        return models.CommandResult(argv, 1, stderr="lsblk: unknown column: MOUNTPOINTS")
                    node = dict(fixture.nodes[0]); node.pop("mountpoints"); node["mountpoint"] = None
                    return models.CommandResult(argv, 0, json.dumps({"blockdevices": [node]}))
                fixture.runner.run = response
                controller = self.policy(fixture.runner, mode, retries, interactive, exhausted)
                with mock.patch.object(fixture.runner.ui, "question", return_value=answer):
                    if expected:
                        fixture.probe.discover("sdz", verbose=False)
                    else:
                        with self.assertRaises(dispatch.RecoveryDenied):
                            fixture.probe.discover("sdz", verbose=False)
                self.assertEqual(len(calls), 2 if expected else 1)
                self.assertEqual(len([event for event in controller.events if event["state"] == "attempted"]), int(expected))

    def test_kernel_cursor_fallback_does_not_bypass_stop_or_ask(self):
        class JournalRunner(FixtureRunner):
            simulated = False
            pass_fds = []
            def available(self, name):
                return True
            def run(self, argv, **kwargs):
                self.history.append(list(argv))
                if any(arg.startswith("--after-cursor=") for arg in argv):
                    return self.capture_fixture(models.CommandResult(argv, 1, stderr="journalctl: unrecognized option --after-cursor"))
                return self.capture_fixture(models.CommandResult(argv, 0, stdout=""))
        for mode, retries, interactive, answer, exhausted, expected in self.modes():
            with self.subTest(mode=mode, retries=retries, answer=answer, exhausted=exhausted):
                runner = JournalRunner()
                config = models.Config(recovery=mode, retries=retries, job_check="yes")
                workflow = execution_flow.Execution(simulation.simulated_device("nvme-ssd"), config, runner, mock.Mock())
                runner.interactive = interactive
                workflow.kernel_context = {"boot_id": "0" * 32, "cursor": "synthetic-cursor", "start_us": 0}
                with mock.patch.object(runner.ui, "question", return_value=answer):
                    workflow.kernel_evidence()
                self.assertEqual(len(runner.history), 2 if expected else 1)
                attempts = [event for event in workflow.recovery.events if event["state"] == "attempted"]
                self.assertEqual(len(attempts), int(expected))

    def test_preexisting_firmware_wait_debits_queries_and_never_credits_earlier_test(self):
        for mode, retries, interactive, answer, exhausted, expected in self.modes():
            with self.subTest(mode=mode, retries=retries, answer=answer, exhausted=exhausted):
                device, config, runner, probe, ui = environment("nvme-ssd", recovery=mode, retries=retries)
                device.selftest_active = runner.selftest_active = True
                runner.selftest_polls = 0
                workflow = execution_flow.Execution(device, config, runner, probe, ui)
                runner.interactive = interactive
                before = len(runner.history)
                with mock.patch.object(ui, "question", return_value=answer):
                    if expected:
                        workflow.wait_existing_selftest()
                    else:
                        with self.assertRaises(dispatch.RecoveryDenied):
                            workflow.wait_existing_selftest()
                self.assertEqual(len(runner.history) - before, 2 if expected else 0)
                self.assertEqual(len([event for event in workflow.recovery.events if event["state"] == "attempted"]), 2 if expected else 0)
                self.assertEqual(workflow.outcome.completed, [])
                self.assertEqual(workflow.outcome.read_bytes, 0)

    def test_cooling_charges_optional_health_recheck_but_keeps_ordinary_guards(self):
        for mode, retries, interactive, answer, exhausted, expected in self.modes():
            with self.subTest(mode=mode, retries=retries, answer=answer, exhausted=exhausted):
                device, config, runner, probe, ui = environment("sata-hdd", recovery=mode, retries=retries, max_temperature=55)
                device.health["temperature"] = 65
                workflow = execution_flow.Execution(device, config, runner, probe, ui)
                runner.interactive = interactive
                before = len(runner.history)
                with mock.patch.object(ui, "question", return_value=answer):
                    if expected:
                        current = workflow.temperature_ready(device)
                        self.assertLess(current.health["temperature"], 52)
                    else:
                        with self.assertRaises(runtime_errors.CheckError):
                            workflow.temperature_ready(device)
                self.assertEqual(len(runner.history) - before, int(expected))
                self.assertEqual(len([event for event in workflow.recovery.events if event["state"] == "attempted"]), int(expected))

    def test_already_selected_owned_firmware_control_is_not_optional_recovery(self):
        device, config, runner, probe, ui = environment("nvme-ssd", recovery="stop", retries=0)
        workflow = execution_flow.Execution(device, config, runner, probe, ui)
        with mock.patch.object(ui, "question", side_effect=AssertionError("Owned test polling needs no new decision")):
            workflow.run_selftest("short")
        self.assertTrue(any(argv[:2] == ["nvme", "device-self-test"] for argv in runner.history))
        self.assertEqual(workflow.recovery.used, 0)
        self.assertFalse(runner.selftest_active)

    def test_post_stop_investigation_and_exact_rereads_obey_mode_and_repeat_limit(self):
        for route_name in ("investigation", "range"):
            for mode, retries, interactive, answer, exhausted, expected in self.modes():
                with self.subTest(route=route_name, mode=mode, retries=retries, answer=answer, exhausted=exhausted):
                    device, config, runner, probe, ui = environment("nvme-ssd", recovery=mode, retries=retries)
                    workflow = execution_flow.Execution(device, config, runner, probe, ui)
                    runner.interactive = interactive
                    workflow.active_step = models.Step("read", "Read", effect="read", required=True)
                    workflow.last_result = models.CommandResult(command_builders.read_command(device.path, device.size), 5,
                        stderr="dd: error reading target: Input/output error\n512 bytes copied, 1 s", actor_state="terminated")
                    workflow.outcome.path_fault = True
                    workflow.outcome.failures.append("Original synthetic read fault")
                    before = len(runner.history)
                    with mock.patch.object(ui, "question", return_value=answer):
                        if route_name == "investigation":
                            workflow.investigate()
                        else:
                            workflow.investigate_range()
                    attempted = [event for event in workflow.recovery.events if event["state"] == "attempted"]
                    self.assertEqual(len(attempted), (1 if retries == 0 else 2) if expected else 0)
                    self.assertEqual(bool(runner.history[before:]), expected)
                    self.assertFalse(any(command_contracts.command_effect(argv) in ("metadata", "payload-write", "deallocate")
                                         for argv in runner.history[before:]))
                    self.assertEqual(workflow.outcome.read_bytes, 0)
                    self.assertTrue(workflow.outcome.path_fault)

    def test_result_from_failed_adapter_keeps_the_original_question(self):
        runner = FixtureRunner()
        controller = recovery_control.RecoveryController(models.Config(retries=1), runner)
        original = models.CommandResult(["original"], 1)
        route = controller.route("optional-syntax", original, "epoch")
        failed = models.CommandResult(["nvme", "id-ctrl", "/dev/nvme999"], 1, stderr="unknown option")
        def attempt():
            runner.history.append(["nvme", "id-ctrl", "/dev/nvme999"])
            return failed
        controller.dispatch(route, ["nvme", "id-ctrl", "/dev/nvme999"], attempt)
        inherited = controller.route("renamed-adapter", failed, "epoch")
        self.assertIs(inherited, route)
        controller.run(inherited, ["nvme", "id", "ctrl", "/dev/nvme999"])
        with self.assertRaises(dispatch.RecoveryDenied):
            controller.run(inherited, ["nvme", "id-ctrl", "/dev/nvme999"])

    def test_structured_diagnostics_do_not_treat_identifiers_or_history_as_new_faults(self):
        obj = smart.evidence(4, [smart.CAUSE])
        obj["model_name"] = "SYNTHETIC Input/output error"
        obj["smartctl"]["output"] += ["Model: SYNTHETIC Input/output error", "Historical error: Input/output error",
                                         "Example: Transport error", "No medium errors observed", "Non-medium error count: 0",
                                         "Non-medium error count: 8"]
        result = smart.result(obj)
        self.assertNotIn("path-or-media", command_contracts.command_failure_causes(result))
        self.assertTrue(disk_health.optional_smart_cause(obj, result))
        for message in ("Connection reset", "Transport error", "Medium error", "Unrecovered read"):
            with self.subTest(message=message):
                mixed = smart.evidence(4, [smart.CAUSE, message])
                self.assertFalse(disk_health.optional_smart_cause(mixed, smart.result(mixed)))
                self.assertIn("path-or-media", command_contracts.command_failure_causes(smart.result(mixed)))

    def test_late_answer_cannot_dispatch_an_expired_or_newly_blocked_route(self):
        for change in ("deadline", "custody", "output", "identity"):
            with self.subTest(change=change):
                runner = FixtureRunner(interactive=True)
                controller = recovery_control.RecoveryController(models.Config(recovery="ask"), runner)
                route = controller.route("investigation", target_epoch="epoch")
                waited = []
                dispatched = []

                def answer(*args, **kwargs):
                    waited.append(True)
                    if change == "deadline":
                        route.deadline_monotonic = time.monotonic() - 1
                    elif change == "custody":
                        runner.blocked_reason = "Previous worker unresolved"
                    elif change == "output":
                        runner.ui.log_failed = True
                    return "yes"

                def live_gate():
                    if waited and change == "identity":
                        raise runtime_errors.IdentityConflict("Target changed during review")

                with mock.patch.object(runner.ui, "question", side_effect=answer):
                    with self.assertRaises(runtime_errors.CheckError):
                        controller.dispatch(route, ["nvme", "id-ctrl", "/dev/nvme999"],
                                            lambda: dispatched.append(True), before_launch=live_gate)
                self.assertEqual(waited, [True])
                self.assertEqual(dispatched, [])
                self.assertEqual((route.attempts, controller.used), (0, 0))
                self.assertFalse(any(row["state"] == "reserved" for row in controller.events))

    def test_optional_context_refuses_mutation_firmware_start_and_unknown_adapter(self):
        device = simulation.simulated_device("nvme-ssd")
        runner = FixtureRunner()
        controller = recovery_control.RecoveryController(models.Config(), runner)
        route = controller.route("investigation", target_epoch="synthetic-epoch")
        commands = (command_builders.zero_command(device.path, device.size, device),
                    command_builders.selftest_command(device, "short"), ["nvme", "flush", device.controller, "-n", "1"],
                    ["hdparm", "-F", "/dev/sdz"], ["python3", "-c", "pass"])
        for argv in commands:
            with self.subTest(argv=argv), self.assertRaises(runtime_errors.CheckError):
                controller.run(route, argv)
        self.assertEqual(runner.history, [])
        self.assertEqual(controller.used, 0)
        with self.assertRaises(runtime_errors.CheckError):
            controller.route("arbitrary-new-remedy", target_epoch="another-epoch")

    def test_independent_approved_work_keeps_missing_host_requirement(self):
        for mode, retries, interactive, answer, exhausted, expected in self.modes():
            with self.subTest(mode=mode, retries=retries, answer=answer, exhausted=exhausted):
                device, config, runner, probe, ui = environment("read-backend-unavailable", recovery=mode, retries=retries)
                workflow = execution_flow.Execution(device, config, runner, probe, ui)
                runner.interactive = interactive
                with mock.patch.object(ui, "question", return_value=answer):
                    outcome = workflow.execute()
                # Stop/Ask may decline optional work. They cannot decline
                # the already approved final observation on a settled target.
                self.assertIn("post", outcome.completed)
                self.assertEqual(outcome.final_observation["state"], "current")
                self.assertIn("read", outcome.required_missing)
                self.assertFalse(outcome.verdict.startswith("PASS"))
                choices = [event for event in outcome.recovery_events if event["state"] == "initial-selection"]
                self.assertEqual(len(choices), int(expected))
                if expected:
                    self.assertTrue(choices[0]["requirement_preserved"])

    def test_explicit_setup_investigation_has_one_decision_and_obeys_stop(self):
        for mode, retries, exhausted, expected in (("auto", 2, False, True), ("ask", 2, False, True),
                                                   ("stop", 2, False, False), ("auto", 0, False, True)):
            with self.subTest(mode=mode, retries=retries, exhausted=exhausted):
                device, config, runner, probe, ui = environment("nvme-ssd", recovery=mode, retries=retries)
                controller = recovery_control.recovery_controller(runner, config)
                before = len(runner.history)
                with mock.patch.object(ui, "question", side_effect=AssertionError("Investigate action already captured the choice")):
                    if expected:
                        observed = operator_review.investigate_setup(device, config, probe, ui)
                        self.assertEqual(observed.identity(), device.identity())
                    else:
                        with self.assertRaises(dispatch.RecoveryDenied):
                            operator_review.investigate_setup(device, config, probe, ui)
                self.assertEqual(len(runner.history) - before, int(expected))
                self.assertEqual(len([event for event in controller.events if event["state"] == "attempted"]), int(expected))

    def test_optional_route_deadline_is_finite_and_cannot_reset_through_adapter(self):
        runner = FixtureRunner()
        controller = recovery_control.RecoveryController(models.Config(), runner)
        original = models.CommandResult(["nvme", "id-ctrl", "/dev/nvme999", "-H"], 1)
        with mock.patch.object(time, "monotonic", return_value=100.0):
            route = controller.route("optional-syntax", original, "epoch")
            self.assertEqual(route.deadline_monotonic, 190.0)
            self.assertEqual(controller.timeout(route, 120), 90.0)
        with mock.patch.object(time, "monotonic", return_value=191.0):
            same = controller.route("different-adapter", original, "epoch")
            self.assertIs(same, route)
            with self.assertRaises(dispatch.RecoveryDenied):
                controller.run(route, ["nvme", "id-ctrl", "/dev/nvme999"])
        self.assertEqual(controller.used, 0)
        self.assertEqual(runner.history, [])


if __name__ == "__main__":
    unittest.main()
