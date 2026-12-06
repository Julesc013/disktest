"""Startup and selector contracts: synthetic rows and disposable regular files."""
import argparse
import contextlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from disktest_core import command_runner, engine, models, operator_review, runtime_errors
from disktest_core import settings, simulation, startup_inventory as inventory, terminal_ui


class InventoryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.screen = io.StringIO()
        self.ui = terminal_ui.UI("never", self.screen)
        self.runner = command_runner.Runner(self.ui)
        self.config = models.Config(interactive=True, log_level="none")
        self.events = []
        self.ui.events.add_sink(lambda event: self.events.append(event.as_dict()))

    def fixture_node(self, name, *, devtype="disk", number="240:1", size="8", sequence="17", raw=None):
        node = self.root / name
        node.mkdir()
        major, minor = number.split(":")
        (node / "uevent").write_text(raw if raw is not None else
            "MAJOR=%s\nMINOR=%s\nDEVNAME=%s\nDEVTYPE=%s\n" % (major, minor, name, devtype))
        (node / "size").write_text(size)
        (node / "diskseq").write_text(sequence)
        return node

    def stock_fixture(self, content):
        path = self.root / "lsblk"
        path.write_text("#!/bin/sh\n" + content)
        path.chmod(0o700)
        return str(path)

    def test_unknown_and_nonfinite_deadlines_and_modes_are_rejected(self):
        self.assertEqual(self.config.inventory_timeout, 5.0)
        for value in ("nan", "inf", 0, .01, 31, -1, True):
            with self.subTest(value=value), self.assertRaises((runtime_errors.CheckError, argparse.ArgumentTypeError)):
                settings.setting_value("inventory_timeout", value)
        for value in (.1, 5, 30):
            self.assertEqual(settings.setting_value("inventory_timeout", value), value)
        with self.assertRaises(runtime_errors.CheckError):
            settings.setting_value("inventory_mode", "arbitrary-executable")

    def test_none_auto_redirected_and_exact_noninteractive_auto_never_launch(self):
        for mode, terminal, device, interactive in (("none", True, "", True),
                ("auto", False, "", True), ("auto", True, "/dev/synthetic", False)):
            with self.subTest(mode=mode, terminal=terminal), \
                    mock.patch.object(self.runner, "run") as native, mock.patch.object(self.runner, "local_io") as local:
                self.config.inventory_mode, self.config.device, self.config.interactive = mode, device, interactive
                inventory.show_advisory(self.config, self.runner, self.ui, human_terminal=terminal)
                native.assert_not_called()
                local.assert_not_called()
                self.assertEqual(self.events[-1]["payload"]["effective"], "none")

    def test_actual_supervised_stock_output_is_rendered_once_without_opening_a_device(self):
        executable = self.stock_fixture("printf 'NAME SIZE TYPE\\nfixture 4K disk\\n'\n")
        self.config.inventory_mode = "stock"
        with mock.patch.object(inventory, "stock_executable", return_value=executable), \
                mock.patch.object(inventory, "kernel_snapshot", side_effect=AssertionError("successful stock must not fallback")):
            inventory.show_advisory(self.config, self.runner, self.ui, human_terminal=True)
        self.assertEqual(self.screen.getvalue().count("fixture 4K disk"), 1)
        terminal = next(row for row in self.events if row["kind"] == "inventory.terminal")
        self.assertEqual(terminal["payload"]["status"], "completed")
        self.assertEqual(terminal["payload"]["actor_state"], "terminated")
        self.assertFalse(terminal["payload"]["authorization"])
        self.assertTrue(terminal["payload"]["command_id"])
        self.assertIsNone(self.runner.active)

    def test_settled_stock_deadline_falls_back_to_supervised_kernel_fixture(self):
        executable = self.stock_fixture("sleep 30\n")
        self.fixture_node("fake-disk")
        expected = inventory.kernel_snapshot(self.root)
        self.config.inventory_mode, self.config.inventory_timeout = "stock", .1
        with mock.patch.object(inventory, "stock_executable", return_value=executable), \
                mock.patch.object(inventory, "kernel_snapshot", return_value=expected):
            inventory.show_advisory(self.config, self.runner, self.ui, human_terminal=True)
        events = [row for row in self.events if row["kind"] in ("inventory.terminal", "inventory.kernel")]
        self.assertEqual([row["kind"] for row in events], ["inventory.terminal", "inventory.kernel"])
        self.assertTrue(events[0]["payload"]["timed_out"])
        self.assertEqual(events[0]["payload"]["actor_state"], "terminated")
        self.assertEqual(events[1]["payload"]["rows"], expected["rows"])
        self.assertIsNone(self.runner.active)
        self.assertEqual((self.runner.cancel_grace, self.runner.kill_grace), (10.0, 30.0))

    def test_unsettled_or_cancelled_inventory_never_falls_back(self):
        self.config.inventory_mode = "stock"
        cases = [(models.CommandResult(["lsblk"], 1, actor_state="unobserved"), runtime_errors.SupervisionError),
                 (models.CommandResult(["lsblk"], 130, actor_state="terminated", interrupted=True,
                                       stop_kind="operator-interruption"), runtime_errors.SessionStopped),
                 (models.CommandResult(["lsblk"], 1, actor_state="terminated",
                                       cleanup_causes=[{"kind": "unknown"}]), runtime_errors.SupervisionError)]
        for result, error in cases:
            with self.subTest(error=error.__name__), \
                    mock.patch.object(inventory, "stock_executable", return_value="/fixture/lsblk"), \
                    mock.patch.object(self.runner, "available", return_value=True), \
                    mock.patch.object(self.runner, "run", return_value=result), \
                    mock.patch.object(self.runner, "local_io") as local, self.assertRaises(error):
                inventory.show_advisory(self.config, self.runner, self.ui, human_terminal=True)
            local.assert_not_called()

    def test_kernel_nodes_are_bounded_separate_observations_not_proven_physical_targets(self):
        self.fixture_node("fake-disk")
        self.fixture_node("partition", devtype="partition", number="240:2")
        self.fixture_node("malformed", raw="MAJOR=240\nMINOR=3\nDEVNAME=../outside\nDEVTYPE=disk\n")
        self.fixture_node("unknown-size", number="240:4", size="NaN", sequence="broken")
        snapshot = inventory.kernel_snapshot(self.root)
        self.assertFalse(snapshot["complete"])
        rows = snapshot["rows"]
        self.assertEqual([row["path"] for row in rows], ["/dev/fake-disk", "/dev/unknown-size"])
        self.assertEqual(rows[0]["size"], 4096)
        self.assertEqual(rows[0]["diskseq"], "17")
        self.assertEqual(rows[0]["model"], "")
        self.assertIn("current use unknown", rows[0]["use"])
        self.assertEqual(rows[1]["size"], 0)
        self.assertEqual(rows[1]["diskseq"], "")
        with mock.patch.object(inventory, "MAX_NODES", 1):
            self.assertFalse(inventory.kernel_snapshot(self.root)["complete"])

    def test_native_selector_mount_state_and_structure_never_invent_empty_usage(self):
        row = {"name": "/dev/fake", "maj:min": "240:1", "type": "disk", "size": 4096}
        self.assertIn("unknown", inventory.selector_rows({"blockdevices": [row]})[0]["use"])
        row["mountpoint"] = None
        self.assertIn("no mounts reported", inventory.selector_rows({"blockdevices": [row]})[0]["use"])
        row["children"] = [{"type": "part", "mountpoint": "/workshop/fixture"}]
        self.assertIn("mounts reported", inventory.selector_rows({"blockdevices": [row]})[0]["use"])
        row["children"] = {}
        with self.assertRaises(runtime_errors.CheckError):
            inventory.selector_rows({"blockdevices": [row]})

    def test_legacy_columns_follow_only_a_settled_compatible_rejection(self):
        row = {"name": "/dev/fake", "maj:min": "240:1", "type": "disk", "size": 4096, "mountpoint": None}
        rejected = models.CommandResult(["lsblk"], 1, stderr="lsblk: unknown column: MOUNTPOINTS",
                                        actor_state="terminated")
        completed = models.CommandResult(["lsblk"], 0, stdout=json.dumps({"blockdevices": [row]}),
                                         actor_state="terminated")
        with mock.patch.object(inventory, "stock_executable", return_value="/fixture/lsblk"), \
                mock.patch.object(self.runner, "available", return_value=True), \
                mock.patch.object(self.runner, "run", side_effect=[rejected, completed]) as native, \
                mock.patch.object(self.runner, "local_io", return_value={"240:1": "7"}):
            rows = inventory.selector_inventory(self.runner, self.ui)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["diskseq"], "7")
        self.assertEqual(native.call_count, 2)
        self.assertIn("MOUNTPOINTS", native.call_args_list[0].args[0][-1])
        self.assertIn("MOUNTPOINT", native.call_args_list[1].args[0][-1])
        self.assertNotIn("MOUNTPOINTS", native.call_args_list[1].args[0][-1])

    def test_kernel_advisory_simulation_and_blank_device_never_read_host(self):
        runner = simulation.SimRunner("sata-ssd", self.ui)
        self.config.simulate, self.config.inventory_mode = "sata-ssd", "kernel"
        with mock.patch.object(runner, "run") as native, mock.patch.object(runner, "local_io") as local:
            inventory.show_advisory(self.config, runner, self.ui, human_terminal=True)
            native.assert_not_called()
            local.assert_not_called()
        self.assertIn("SYNTHETIC only", self.screen.getvalue())
        with contextlib.redirect_stdout(self.screen), \
                mock.patch("builtins.input", side_effect=["", EOFError()]) as entered, \
                mock.patch.object(simulation.SimProbe, "discover") as discover:
            status = engine.main(["--simulate", "sata-ssd", "--interactive", "--no-log", "--color", "never"])
        self.assertEqual(status, 130)
        self.assertEqual([call.args[0] for call in entered.call_args_list], ["Device: ", "Device: "])
        self.assertIn("no drive is guessed", self.screen.getvalue())
        discover.assert_not_called()

    def test_refresh_unsettled_actor_is_not_converted_to_manual_selection(self):
        runner = simulation.SimRunner("sata-ssd", self.ui)
        rows = operator_review.target_inventory(runner, self.ui)
        with mock.patch.object(operator_review, "target_inventory", side_effect=[rows, runtime_errors.SupervisionError("unknown actor")]), \
                mock.patch("builtins.input", side_effect=["refresh", "1"]) as entered, \
                self.assertRaises(runtime_errors.SupervisionError):
            operator_review.select_target(models.Config(), runner, self.ui)
        self.assertEqual(entered.call_count, 1)


if __name__ == "__main__":
    unittest.main()
