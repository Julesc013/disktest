"""RC5 continuation, independent selection and truthful fixture review controls."""
import contextlib
import io
import unittest
from unittest import mock

from disktest_core import inventory_entry
from disktest_core import admission, command_runner, engine, models, operator_review
from disktest_core import runtime_errors, simulation, startup_inventory, terminal_ui
from test_probe import LinuxFixture


class SelectorBoundaries(unittest.TestCase):
    def setUp(self):
        self.stream = io.StringIO()
        self.ui = terminal_ui.UI("never", self.stream)
        self.runner = command_runner.Runner(self.ui)
        self.config = models.Config(interactive=True, inventory_mode="custom")
        self.events = []
        self.ui.events.add_sink(lambda event: self.events.append(event.as_dict()))

    def test_deferred_interrupt_requires_fresh_yes_after_settlement(self):
        for choice in ("", "no", "yes"):
            with self.subTest(choice=choice):
                self.runner.control.request_pause()
                with mock.patch.object(startup_inventory, "show_external", return_value=False), \
                        mock.patch.object(startup_inventory, "stock_executable") as stock, \
                        mock.patch("builtins.input", return_value=choice) as answer:
                    if choice == "yes":
                        inventory_entry.show_advisory(self.config, self.runner, self.ui, human_terminal=True)
                    else:
                        with self.assertRaises(runtime_errors.SessionStopped):
                            inventory_entry.show_advisory(self.config, self.runner, self.ui, human_terminal=True)
                    stock.assert_not_called()
                self.assertEqual(answer.call_args.args[0], "Continue to independent target selection [No]: ")
                receipt = [e["payload"] for e in self.events if e["kind"] == "inventory.continuation"][-1]
                self.assertEqual(receipt["next"], "independent-selection" if choice == "yes" else "stop")
                self.assertFalse(receipt["authorization"])
                self.assertEqual(receipt["actor_state"], "terminated")

    def test_no_continuation_with_unsettled_actor_or_termination_or_eof(self):
        for attribute, value in (("advisory_actor", {"state": "unresolved"}),
                                 ("internal_actor", {"state": "receipt pending"}),
                                 ("blocked_reason", "unknown custody"),
                                 ("stop_reason", "SIGTERM requested an orderly stop")):
            with self.subTest(attribute=attribute), mock.patch.object(self.runner, attribute, value), \
                    mock.patch("builtins.input") as answer, self.assertRaises(runtime_errors.CheckError):
                self.runner.control.request_pause()
                startup_inventory.continue_after_settled_pause(self.config, self.runner, self.ui, True)
                answer.assert_not_called()
        with mock.patch("builtins.input", side_effect=EOFError), self.assertRaises(runtime_errors.SessionStopped):
            startup_inventory.continue_after_settled_pause(self.config, self.runner, self.ui, True)
        with mock.patch("builtins.input") as answer:
            self.runner.control.request_pause()
            with self.assertRaises(runtime_errors.SessionStopped):
                startup_inventory.continue_after_settled_pause(self.config, self.runner, self.ui, False)
            answer.assert_not_called()
        self.assertFalse(any(e["kind"] == "inventory.continuation" for e in self.events))

    def test_stock_continuation_requires_correlated_receipt_and_pending_signal(self):
        result = models.CommandResult(["lsblk", "--output", "NAME,SIZE,TYPE"], 130,
            actor_state="terminated", interrupted=True, stop_kind="operator-interruption",
            stop_details={"stock_advisory_continuation_signal": "SIGINT"})
        # A receipt on its own cannot create the pending control decision.
        with self.assertRaises(runtime_errors.SessionStopped):
            startup_inventory.settled_result(result, self.runner, self.ui, stock_continuation=True)
        self.runner.control.request_pause()
        with self.assertRaises(runtime_errors.SessionStopped):
            startup_inventory.settled_result(result, self.runner, self.ui)
        self.assertFalse(startup_inventory.settled_result(result, self.runner, self.ui, stock_continuation=True))
        for attr, value in (("actor_state", "unobserved"), ("cleanup_causes", [{"kind": "unresolved"}]),
                            ("truncated", True), ("stop_details", {}), ("timed_out", True)):
            with self.subTest(attr=attr), mock.patch.object(result, attr, value), \
                    self.assertRaises(runtime_errors.CheckError):
                startup_inventory.settled_result(result, self.runner, self.ui, stock_continuation=True)
        self.runner.stop_reason = "SIGTERM requested an orderly stop"
        with self.assertRaises(runtime_errors.SessionStopped):
            startup_inventory.settled_result(result, self.runner, self.ui, stock_continuation=True)
        self.assertEqual(self.runner.stop_reason, "SIGTERM requested an orderly stop")

    def test_duplicate_path_with_distinct_numbers_is_malformed(self):
        row = {"name": "/dev/fixture", "type": "disk", "maj:min": "240:1", "size": 4096}
        with self.assertRaisesRegex(runtime_errors.CheckError, "repeats"):
            startup_inventory.selector_rows({"blockdevices": [row, dict(row, **{"maj:min": "240:2"})]})

    def test_invalid_direct_reference_retry_never_prefills_that_reference(self):
        target = simulation.simulated_device("sata-hdd")
        answers = ["/dev/invalid-fixture", "yes", "", target.path, "no", "q", "yes"]
        with mock.patch("builtins.input", side_effect=answers) as entered, contextlib.redirect_stdout(self.stream):
            status = engine.main(["--interactive", "--simulate", "sata-hdd", "--no-log", "--color", "never"])
        self.assertEqual(status, 130)
        prompts = [call.args[0] for call in entered.call_args_list]
        self.assertEqual(prompts[:4], ["Device: ", "Select the device again [No]: ", "Device: ", "Device: "])
        self.assertIn("no drive is guessed", self.stream.getvalue())

    def test_direct_stable_fixture_reference_is_independently_discovered(self):
        with LinuxFixture() as fixture:
            alias = "/dev/disk/by-id/FIXTURE-SNA"
            fixture.mapping[alias] = "/dev/sdz"
            with mock.patch.object(operator_review, "target_inventory", side_effect=runtime_errors.CheckError("Internal list unavailable")), \
                    mock.patch("builtins.input", return_value=alias):
                path, row = operator_review.select_target(models.Config(), fixture.runner, self.ui)
            result = fixture.probe.discover(path, verbose=False)
            self.assertEqual((path, row), (alias, None))
            self.assertEqual((result.path, result.serial), ("/dev/sdz", "SNA"))
            self.assertTrue(result.usage_checked)
        choice = next(e["payload"] for e in self.events if e["kind"] == "selector.choice")
        self.assertTrue(choice["requires_fresh_discovery"])
        self.assertFalse(choice["authorization"])

    def test_synthetic_review_never_claims_unobserved_inactivity(self):
        self.ui.output = "verbose"
        for state in ("active", "unknown"):
            with self.subTest(state=state):
                runner = simulation.SimRunner("sata-hdd", self.ui)
                admission.record_usage_evidence(runner.device, "fixture", state, "Recorded fixture usage")
                observed = simulation.SimProbe(runner, self.ui).discover(runner.device.path)
                self.assertEqual(admission.target_facts(observed)[0].state, state)
        text = " ".join(self.stream.getvalue().split())
        self.assertIn("Active use observed; dependent tests are held", text)
        self.assertIn("Current use not fully established", text)
        self.assertNotIn("no mounts/holders/process users", text)


if __name__ == "__main__":
    unittest.main()
