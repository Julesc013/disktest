"""Shared recovery policy, reservations and actual synthetic fallback branches."""
import io
import unittest
from unittest import mock

from test_foundation import dc
from test_qualification_083 import environment
import test_remedies_09 as remedies


class FixtureRunner:
    def __init__(self, interactive=False):
        self.ui = dc.UI("never", io.StringIO())
        self.interactive = interactive
        self.history = []
        self.active = None

    def run(self, argv):
        self.history.append(list(argv))
        return dc.CommandResult(list(argv), 0)


class RecoveryPolicyTests(unittest.TestCase):
    def test_auto_ask_stop_and_zero_reach_the_actual_async_branch(self):
        cases = (("auto", 2, False, None, True), ("ask", 2, True, "yes", True),
                 ("ask", 2, True, "no", False), ("ask", 2, False, None, False),
                 ("stop", 2, False, None, False), ("auto", 0, False, None, False))
        for mode, retries, interactive, answer, expected in cases:
            with self.subTest(mode=mode, retries=retries, interactive=interactive, answer=answer):
                with mock.patch.object(dc.subprocess, "Popen", side_effect=AssertionError("No native I/O")), \
                        mock.patch.object(dc.sys.stdin, "isatty", return_value=interactive):
                    device, config, runner, probe, ui = environment("async-fallback", recovery=mode, retries=retries)
                    workflow = dc.Execution(device, config, runner, probe, ui)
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

    def test_optional_syntax_obeys_the_same_modes_and_allowance(self):
        cases = (("auto", 2, False, None, True), ("ask", 2, True, "yes", True),
                 ("ask", 2, True, "no", False), ("ask", 2, False, None, False),
                 ("stop", 2, False, None, False), ("auto", 0, False, None, False))
        for mode, retries, interactive, answer, expected in cases:
            with self.subTest(mode=mode, retries=retries, interactive=interactive, answer=answer):
                with mock.patch.object(dc.subprocess, "Popen", side_effect=AssertionError("No native I/O")):
                    device, config, runner, probe, ui = environment("nvme-ssd", remedies.RemedyRegressionTests.optional_runner(""),
                                                                   recovery=mode, retries=retries)
                    workflow = dc.Execution(device, config, runner, probe, ui)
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
        controller = dc.RecoveryController(dc.Config(retries=1), runner)
        route = controller.route("readiness", target_epoch="synthetic-epoch", reason="fixture")
        def refused():
            raise dc.CheckError("identity changed before native dispatch")
        with self.assertRaises(dc.CheckError):
            controller.dispatch(route, ["fixture"], refused)
        self.assertEqual((controller.used, route.attempts), (0, 0))
        self.assertEqual(controller.events[-1]["state"], "reservation-released")
        def launch_failed():
            runner.history.append(["fixture"])
            raise dc.CheckError("spawn attempt failed")
        with self.assertRaises(dc.CheckError):
            controller.dispatch(route, ["fixture"], launch_failed)
        self.assertEqual((controller.used, route.attempts), (1, 1))
        self.assertEqual(controller.events[-1]["state"], "attempted")
        with self.assertRaises(dc.RecoveryDenied):
            controller.run(route, ["fixture"])
        self.assertEqual(len(runner.history), 1)

    def test_adapter_changes_do_not_reset_route_or_shared_allowance(self):
        runner = FixtureRunner(interactive=True)
        controller = dc.RecoveryController(dc.Config(retries=2, recovery="ask"), runner)
        original = dc.CommandResult(["original"], 1, stderr="unknown option")
        route = controller.route("optional-syntax", original, "target-1", "compatible read")
        with mock.patch.object(runner.ui, "question", return_value="yes") as question:
            controller.run(route, ["adapter-a"])
            alternate = controller.route("another-adapter", original, "target-1", "same failure")
            self.assertIs(route, alternate)
            controller.run(alternate, ["adapter-b"])
            with self.assertRaises(dc.RecoveryDenied):
                controller.run(alternate, ["adapter-c"])
        self.assertEqual(question.call_count, 1)
        self.assertEqual(controller.used, 2)
        self.assertEqual(controller.remaining, 14)
        later = controller.route("other-failure", dc.CommandResult(["new"], 1), "target-1")
        controller.remaining = 0
        with self.assertRaises(dc.RecoveryDenied):
            controller.run(later, ["not-launched"])
        self.assertEqual(len(runner.history), 2)


if __name__ == "__main__":
    unittest.main()
