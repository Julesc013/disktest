"""Startup and selector contracts: synthetic rows and disposable regular files."""
import argparse
import base64
import contextlib
import io
import json
import os
import sys
import time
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

    def external_account(self):
        """Actual disposable providers; on a root test guest drop to nobody."""
        if os.geteuid() != 0:
            return contextlib.nullcontext()
        import pwd
        account = pwd.getpwnam("nobody")
        self.root.chmod(0o777)
        return mock.patch.object(inventory, "ordinary_provider_context", return_value=(
            (account.pw_uid, account.pw_gid),
            {"HOME": str(self.root), "PATH": "/usr/bin:/bin", "LC_ALL": "C", "TERM": "dumb"}))

    def test_literal_custom_provider_closed_stdin_exact_streams_and_single_projection(self):
        argument = 'literal $(not-executed) "quoted"'
        payload = ("import os,sys,json; print(json.dumps([sys.argv[1:], "
                   "sys.stdin.read(),os.geteuid()])); sys.stderr.buffer.write(b'fixture-error\\xff\\n')")
        self.config.inventory_mode = "custom"
        self.config.inventory_argv = (sys.executable, "-c", payload, argument, "")
        with self.external_account(), mock.patch.object(inventory, "stock_executable",
                side_effect=AssertionError("successful provider must not fallback")):
            inventory.show_advisory(self.config, self.runner, self.ui, human_terminal=True)
        terminals = [row for row in self.events if row["kind"] == "inventory.terminal"]
        self.assertEqual(len(terminals), 1)
        receipt = terminals[0]["payload"]
        self.assertEqual(receipt["status"], "completed")
        self.assertEqual(receipt["actor_state"], "terminated")
        self.assertFalse(receipt["authorization"])
        streams = {name: b"" for name in ("stdout", "stderr")}
        for row in self.events:
            if row["kind"] == "command.output":
                data = row["payload"]
                streams[data["stream"]] += base64.b64decode(data["data"])
        arguments, stdin, uid = json.loads(streams["stdout"])
        self.assertEqual(arguments, [argument, ""])
        self.assertEqual(stdin, "")
        self.assertGreater(uid, 0)
        self.assertEqual(streams["stderr"], b"fixture-error\xff\n")
        self.assertEqual(self.screen.getvalue().count("fixture-error"), 1)
        self.assertEqual(self.runner.history[-1], list(self.config.inventory_argv))

    def test_custom_timeout_reaps_detached_descendants_before_stock(self):
        marker = self.root / "child-pid"
        payload = ("import subprocess,sys,time; child=subprocess.Popen([sys.executable,'-c',"
                   "'import time; time.sleep(30)'],start_new_session=True); "
                   "open(sys.argv[1],'w').write(str(child.pid)); time.sleep(30)")
        self.config.inventory_mode, self.config.inventory_timeout = "custom", .6
        self.config.inventory_argv = (sys.executable, "-c", payload, str(marker))
        snapshot = {"rows": [], "complete": True, "observed_nodes": 0}
        def check_after():
            self.assertTrue(marker.is_file())
            self.assertFalse(Path("/proc").joinpath(marker.read_text()).exists())
            return None
        with self.external_account(), mock.patch.object(inventory, "stock_executable", side_effect=check_after), \
                mock.patch.object(inventory, "kernel_snapshot", return_value=snapshot):
            started = time.monotonic()
            inventory.show_advisory(self.config, self.runner, self.ui, human_terminal=True)
        self.assertLess(time.monotonic() - started, 8)
        terminals = [r["payload"] for r in self.events if r["kind"] == "inventory.terminal"]
        self.assertEqual([(r["provider"], r["status"]) for r in terminals],
                         [("custom", "timeout"), ("stock", "not-launched")])
        self.assertEqual(terminals[0]["actor_state"], "terminated")

    def test_external_output_limit_is_bounded_and_reported(self):
        self.config.inventory_mode = "custom"
        self.config.inventory_argv = (sys.executable, "-c", "import sys; sys.stdout.write('x'*400000)")
        with self.external_account(), mock.patch.object(inventory, "stock_executable", return_value=None), \
                mock.patch.object(inventory, "kernel_snapshot", return_value={"rows": [], "complete": True, "observed_nodes": 0}):
            inventory.show_advisory(self.config, self.runner, self.ui, human_terminal=True)
        terminal = next(r["payload"] for r in self.events if r["kind"] == "inventory.terminal")
        self.assertEqual(terminal["status"], "output-limit")
        self.assertTrue(terminal["capture_truncated"])
        closes = [r["payload"] for r in self.events if r["kind"] == "command.stream_close"]
        self.assertEqual(sum(r["bytes"] for r in closes), 256 * 1024)
        self.assertFalse(any(r["observed_eof"] for r in closes))

    def test_external_unknown_custody_prevents_replacement_and_target_work(self):
        self.config.inventory_mode = "custom"
        self.config.inventory_argv = ("fixture-provider",)
        with mock.patch.object(self.runner, "local_io", side_effect=runtime_errors.SupervisionError("unknown worker")), \
                mock.patch.object(inventory, "stock_executable") as stock, self.assertRaises(runtime_errors.SupervisionError):
            inventory.show_advisory(self.config, self.runner, self.ui, human_terminal=True)
        stock.assert_not_called()
        self.assertIn("unresolved", self.runner.blocked_reason)
        terminal = next(r["payload"] for r in self.events if r["kind"] == "inventory.terminal")
        self.assertEqual(terminal["status"], "unresolved")
        with self.assertRaises(runtime_errors.SupervisionError):
            inventory.check_session(self.runner, self.ui)

    def test_elevated_provider_requires_ordinary_account_and_no_fallback_on_unknown(self):
        with mock.patch.object(os, "geteuid", return_value=0), mock.patch.dict(os.environ, {}, clear=True):
            receipt = inventory.external_receipt(("fixture-provider",), .1)
        self.assertEqual(receipt["status"], "not-launched")
        self.assertFalse(receipt["launched"])
        self.assertTrue(receipt["settled"])
        self.assertIn("ordinary account", receipt["reason"])

    def test_custom_argv_parsing_origin_and_auto_routing(self):
        for wrong in ("not JSON", '"command"', '{"command":[]}', ["", "arg"], ["x", "\0"],
                      ["x", "a\n"], ["x"] * 33):
            with self.subTest(wrong=wrong), self.assertRaises(runtime_errors.CheckError):
                settings.setting_value("inventory_argv", wrong)
        self.assertEqual(settings.setting_value("inventory_argv", '["fixture","one two",""]'),
                         ("fixture", "one two", ""))
        config = models.Config()
        provider = json.dumps({"argv": ["/fixture/lsblk-auto"], "ownership": "managed"})
        settings.resolve_inventory_preference(config, set(), {}, {"DISKTEST_ADVISORY_PROVIDER": provider})
        self.assertEqual(config.inventory_argv, ("/fixture/lsblk-auto",))
        self.assertEqual(config.inventory_mode, "auto")
        self.assertEqual(config.inventory_origin, "launcher managed Adaptive")
        with mock.patch.object(inventory, "show_external", return_value=True) as external:
            config.interactive = True
            inventory.show_advisory(config, self.runner, self.ui, human_terminal=True)
            self.assertEqual(external.call_args.args[-1], "adaptive")
            self.assertEqual(inventory.external_command(config, "adaptive"), ("/fixture/lsblk-auto",))
        config.inventory_mode = "none"
        settings.resolve_inventory_preference(config, {"--inventory"}, {}, {"DISKTEST_ADVISORY_PROVIDER": provider})
        self.assertEqual(config.inventory_mode, "none")
        self.assertEqual(config.inventory_origin, "explicit invocation")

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
