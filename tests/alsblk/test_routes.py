"""Only exact, first-position commands belong to alsblk. No real backend."""
import contextlib
import importlib.util
import io
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

SOURCE = Path(__file__).resolve().parents[2] / "source/alsblk/alsblk.py"
spec = importlib.util.spec_from_file_location("route_subject", SOURCE)
app = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = app
spec.loader.exec_module(app)


class Replaced(Exception):
    pass


class Routes(unittest.TestCase):
    def setUp(self):
        self.stack = contextlib.ExitStack()
        self.addCleanup(self.stack.close)
        self.stack.enter_context(patch.dict(os.environ, {"COLUMNS": "100"}, clear=True))
        self.backend = self.stack.enter_context(patch.object(app, "resolve_lsblk", return_value="/stub"))
        self.native = self.stack.enter_context(patch.object(app, "exec_native", side_effect=Replaced))
        self.runner = self.stack.enter_context(patch.object(app, "run_native", return_value=
            subprocess.CompletedProcess([], 0, '{"blockdevices":[{"name":"fake","size":"16G"}]}', "")))
        self.stack.enter_context(patch.object(app, "load_config", side_effect=lambda path:
            (*app.parse_config(app.DEFAULT_CONFIG_TEXT), "defaults")))

    def capture(self, *args):
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            status = app.main(list(args))
        return status, stdout.getvalue(), stderr.getvalue()

    def test_native_survives_including_prefixes_and_operands(self):
        for option in ("--help", "-h", "--version", "-V", "--tree", "--width", "--ascii",
                       "--list", "--json", "--paths", "--set", "--setu", "--chec", "setup",
                       "upgrade", "--", "--other", "--native-longer", "--config-file"):
            with self.subTest(option=option), self.assertRaises(Replaced):
                self.capture(option, "--setup", "install", "two words")
            self.native.assert_called_with("/stub", [option, "--setup", "install", "two words"])

    def test_explicit_native_escape_strips_exactly_one_token(self):
        for args in ([], ["--"], ["--setup", "uninstall", "--apply"], ["--auto"], ["--native", "--live"]):
            with self.assertRaises(Replaced):
                self.capture("--native", *args)
            self.native.assert_called_with("/stub", args)

    def test_offline_help_and_identity(self):
        for new, old in (("--usage", "--auto-help"), ("--about", "--auto-version"),
                         ("--setup", "--auto-setup")):
            with self.subTest(option=new):
                actual = self.capture(new)
                self.assertEqual(actual[0], 0)
                self.assertEqual(actual, self.capture(old))
        with patch.object(app.os, "execv", side_effect=Replaced) as execute:
            for action in ("--self-test", "--auto-test"):
                with self.assertRaises(Replaced):
                    self.capture(action)
            self.assertEqual(execute.call_count, 2)
        self.backend.assert_not_called()
        self.runner.assert_not_called()

    def test_setup_and_guard_precede_config_and_backend(self):
        with patch.object(app, "load_config", side_effect=AssertionError), \
             patch.object(app, "maintenance", return_value=13) as setup:
            for action in ("--setup", "--auto-setup"):
                self.assertEqual(self.capture(action, "upgrade", "--user")[0], 13)
                setup.assert_called_with(["upgrade", "--user"])
            with patch.dict(os.environ, LSBLK_AUTO_ACTIVE=app.GUARD):
                for action in ("--setup", "--auto-setup", "--native", "--check", "--usage"):
                    with self.assertRaisesRegex(RuntimeError, "recursive"):
                        self.capture(action)
            self.assertEqual(setup.call_count, 2)
        self.backend.assert_not_called()

    def test_modes_and_shortcuts_share_queries(self):
        for args in (["--plain"], ["--config", "example"], ["--color=never", "--width", "70"],
                     ["--timeout", "3"], ["--explain", "--tree", "ascii", "--", "--setup"]):
            with self.subTest(args=args):
                expected = self.capture("--auto", *args)
                command = self.runner.call_args
                self.assertEqual(self.capture(*args), expected)
                self.assertEqual(command, self.runner.call_args)
        for action in ("--live", "--auto-live"):
            with patch.object(app, "live_view", return_value=23) as live:
                self.assertEqual(self.capture(action)[0], 23)
                live.assert_called_once()
        with patch.object(app, "supported_columns", return_value={"NAME"}):
            self.runner.return_value.stdout = "lsblk from util-linux fixture"
            self.assertEqual(self.capture("--check"), self.capture("--auto-check"))

    def test_diagnostics_share_selection_without_rendering_discarded_lines(self):
        with patch.object(app, "table_lines", side_effect=AssertionError("discarded table")):
            for short, old in (("--plan", "--auto-plan"), ("--probe", "--auto-probe")):
                self.assertEqual(self.capture(short), self.capture(old))
            self.assertEqual(self.capture("--plan", "61"), self.capture("--auto-plan", "61"))
            self.assertIn(self.capture("--plan", "61")[1], self.capture("--probe", "61")[1])

    def test_bad_adaptive_options_stay_local(self):
        for args in (["--auto-unknown"], ["--auto-setupx"], ["--check", "ignored"],
                     ["--probe", "10001"], ["--plan", "-1"], ["--usage", "setup"],
                     ["--plain", "--setup", "install"], ["--about", "--json"]):
            with self.subTest(args=args), self.assertRaises(app.UsageError):
                self.capture(*args)
        self.native.assert_not_called()
        self.runner.assert_not_called()

    def test_diagnostic_paths_respect_output_encoding(self):
        self.backend.return_value = "/tmp/tést"
        for mode in ("--plan", "--probe", "--check"):
            self.runner.return_value.stdout = ("lsblk from util-linux fixture" if mode == "--check"
                                                else '{"blockdevices":[]}')
            for encoding, expected in (("ascii", r"/tmp/t\xe9st"), ("utf-8", "/tmp/tést")):
                sink = io.TextIOWrapper(io.BytesIO(), encoding=encoding, write_through=True)
                with self.subTest(mode=mode, encoding=encoding), contextlib.redirect_stdout(sink), \
                     patch.object(app, "supported_columns", return_value={"NAME"}):
                    app.main([mode])
                    self.assertIn(expected, sink.buffer.getvalue().decode(encoding))
