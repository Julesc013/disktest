"""Target selection and existing layout disclosure on synthetic records only."""
import copy
import io
import json
import unittest
from unittest import mock

from disktest_core import execution_flow, models, operator_review, plan_model
from disktest_core import runtime_errors, simulation, terminal_ui, usage
from test_qualification_083 import environment


class SelectionRC5Tests(unittest.TestCase):
    def test_filter_refresh_and_direct_reference_remain_unapproved(self):
        ui = terminal_ui.UI("never", io.StringIO())
        events = []
        ui.events.add_sink(lambda event: events.append(event.as_dict()))
        runner = simulation.SimRunner("sata-ssd", ui)
        rows = [{"path": "/dev/synthetic-%02d" % n, "serial": "SIM-%02d" % n,
                 "model": "SYNTHETIC", "wwn": "", "size": 4096, "transport": "unknown",
                 "use": "unverified advisory only", "major_minor": "240:%d" % n, "diskseq": str(n)}
                for n in range(1, 15)]
        with mock.patch.object(operator_review, "target_inventory", side_effect=[rows, []]), \
                mock.patch("builtins.input", side_effect=["filter SIM-14", "2", "1" * 5000,
                    "refresh", "1", "/dev/disk/by-id/synthetic-reference"]):
            path, snapshot = operator_review.select_target(models.Config(), runner, ui)
        self.assertEqual(path, "/dev/disk/by-id/synthetic-reference")
        self.assertIsNone(snapshot)
        self.assertEqual(runner.history, [])
        observations = [event["payload"] for event in events if event["kind"] == "selector.snapshot"]
        self.assertEqual([(row["generation"], row["rows"]) for row in observations], [(1, 14), (2, 0)])
        selection = next(event["payload"] for event in events if event["kind"] == "selector.choice")
        self.assertEqual((selection["generation"], selection["source"]), (2, "direct-reference"))
        self.assertTrue(selection["requires_fresh_discovery"])
        self.assertFalse(selection["authorization"])
        text = ui.stream.getvalue()
        self.assertIn("No matching list entries", text)
        self.assertEqual(text.count("Choose a row number actually shown"), 3)

    def test_refreshed_row_is_bound_to_its_new_observed_identity(self):
        ui = terminal_ui.UI("never", io.StringIO())
        runner = simulation.SimRunner("sata-ssd", ui)
        device = runner.device
        original = {"path": device.path, "serial": "OLD-FIXTURE-ID", "model": device.model,
                    "wwn": device.wwn, "size": device.size, "transport": device.transport,
                    "use": "unknown", "major_minor": device.major_minor, "diskseq": device.diskseq}
        changed = dict(original, serial=device.serial)
        with mock.patch.object(operator_review, "target_inventory", side_effect=[[original], [changed]]), \
                mock.patch("builtins.input", side_effect=["refresh", "1"]):
            path, snapshot = operator_review.select_target(models.Config(), runner, ui)
        self.assertEqual(path, device.path)
        self.assertEqual(snapshot["serial"], device.serial)
        operator_review.check_target_selection(device, snapshot)
        with self.assertRaises(runtime_errors.IdentityConflict):
            operator_review.check_target_selection(device, original)

    def test_paged_selector_never_accepts_hidden_number(self):
        ui = terminal_ui.UI("never", io.StringIO())
        runner = simulation.SimRunner("sata-ssd", ui)
        rows = [{"path": "/dev/synthetic-%02d" % n, "serial": "SIM-%02d" % n,
                 "model": "SYNTHETIC", "wwn": "", "size": 4096, "transport": "unknown",
                 "use": "unverified advisory only", "major_minor": "240:%d" % n, "diskseq": str(n)}
                for n in range(1, 28)]
        with mock.patch.object(operator_review, "target_inventory", return_value=rows), \
                mock.patch("builtins.input", side_effect=["13", "next", "1", "next", "27"]):
            path, snapshot = operator_review.select_target(models.Config(), runner, ui)
        self.assertEqual((path, snapshot["serial"]), (rows[-1]["path"], rows[-1]["serial"]))
        text = ui.stream.getvalue()
        self.assertIn("1/3", text)
        self.assertIn("2/3", text)
        self.assertIn("3/3", text)
        self.assertEqual(text.count("Choose a row number actually shown"), 2)
        self.assertEqual(runner.history, [])

    def test_partition_only_layout_warns_target_specific_and_binds_approval(self):
        device, config, runner, probe, ui = environment("sata-hdd")
        device.children.append(models.Child("/dev/synthetic-partition", "240:1", 4096, 8192))
        changed = copy.deepcopy(device)
        changed.children[0].size += 4096
        self.assertNotEqual(usage.layout_binding(device), usage.layout_binding(changed))
        self.assertNotEqual(plan_model.plan_fingerprint(device, config),
                            plan_model.plan_fingerprint(changed, config))
        policy = plan_model.derive_policy(device, config)
        plan = plan_model.build_plan(device, config, policy)
        operator_review.print_plan(device, config, policy, plan, ui)
        text = " ".join(ui.stream.getvalue().split())
        self.assertIn("Detected partitions: 1", text)
        self.assertIn("/dev/synthetic-partition", text)
        self.assertIn("including unmounted partitions", text)
        self.assertIn("Erases existing partitions and data", text)

    def test_changed_layout_before_first_mutation_forces_new_review(self):
        device, config, runner, probe, ui = environment("sata-hdd")
        workflow = execution_flow.Execution(device, config, runner, probe, ui)
        current = copy.deepcopy(device)
        current.children.append(models.Child("/dev/synthetic-new-partition", "240:1", 4096, 8192))
        with mock.patch.object(workflow, "revalidate", return_value=current):
            with self.assertRaisesRegex(runtime_errors.ReviewRequired, "layout changed since review"):
                workflow.gate()
        self.assertFalse(workflow.outcome.mutation_attempted)
        self.assertEqual(runner.payload_mutations, 0)

    def test_hpe_read_operation_cannot_gain_a_payload_write_at_execution_boundary(self):
        from disktest_core import command_builders
        device, config, runner, probe, ui = environment("hpe-hdd")
        workflow = execution_flow.Execution(device, config, runner, probe, ui)
        workflow.active_step = next(step for step in workflow.plan if step.key == "read")
        argv = command_builders.zero_command("/SYNTHETIC-ONLY", device.size, device, config)
        with self.assertRaisesRegex(runtime_errors.AuthorityConflict, "Backend effects exceed the approved operation: read"):
            workflow.required(argv)
        self.assertFalse(workflow.outcome.mutation_attempted)
        self.assertFalse(any("if=/dev/zero" in row for row in runner.history))

    def test_no_signature_never_establishes_empty_disk(self):
        ui = terminal_ui.UI("never", io.StringIO())
        device = simulation.simulated_device("sata-ssd")
        operator_review.print_layout_warning(device, ui, True)
        self.assertIn("not proof that the drive is empty", " ".join(ui.stream.getvalue().split()))
        device.signature_probe_complete = False
        operator_review.print_layout_warning(device, ui, True)
        self.assertIn("Incomplete signature evidence is not an empty disk", " ".join(ui.stream.getvalue().split()))


if __name__ == "__main__":
    unittest.main()
