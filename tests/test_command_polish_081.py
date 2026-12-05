"""0.8.1 command/config regression cases; no physical or block-device access."""
import argparse
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

import subprocess
from disktest_core import command_builders
from disktest_core import command_contracts
from disktest_core import command_runner
from disktest_core import constants
from disktest_core import engine
from disktest_core import linux_discovery
from disktest_core import runtime_errors
from disktest_core import simulation
from disktest_core import terminal_ui
from disktest_core import value_parsing



class NumericPreferenceRegressionTests(unittest.TestCase):
    def test_oversized_integer_is_a_validation_error_not_an_overflow(self):
        for value in (10 ** 400, -(10 ** 400)):
            with self.subTest(value_sign=value > 0):
                with self.assertRaises(argparse.ArgumentTypeError):
                    value_parsing.finite_number(value)

    def test_oversized_numeric_preferences_stop_before_discovery(self):
        for name in ("heartbeat", "watch_seconds", "stall_seconds", "cooldown_seconds"):
            with self.subTest(name=name), tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / "preferences.json"
                path.write_text(json.dumps({"schema_version": 1,
                    "preferences": {name: 10 ** 400}}), encoding="utf-8")
                stream = io.StringIO()
                with mock.patch.object(linux_discovery, "Probe", side_effect=AssertionError("device discovery attempted")):
                    code = engine._run_main(["--preferences-file", str(path), "--plan-only", "/dev/SYNTHETIC-ONLY"],
                                        terminal_ui.UI("never", stream))
                self.assertEqual(code, 2)
                self.assertIn("saved preferences need attention", stream.getvalue())
                self.assertIn("finite number", stream.getvalue())
                self.assertNotIn("Traceback", stream.getvalue())


class FioGuardRegressionTests(unittest.TestCase):
    @staticmethod
    def job(mode="read"):
        return command_builders.fio_commands(simulation.simulated_device("sata-ssd"), "/SYNTHETIC-ONLY",
                               0, constants.MIB, mode)[0][0]

    @staticmethod
    def replace(argv, key, value):
        option = "--" + key
        return [item for item in argv if item.split("=", 1)[0] != option] + [option + "=" + value]

    def test_readonly_flag_cannot_be_replaced_with_a_value(self):
        for mode in ("read", "compare"):
            for value in ("0", "1", "false", "true"):
                with self.subTest(mode=mode, value=value), self.assertRaises(runtime_errors.CheckError):
                    command_contracts.validate_command_contract(self.replace(self.job(mode), "readonly", value))

    def test_auxiliary_file_and_fail_fast_guards_cannot_be_disabled(self):
        for mode in ("read", "compare", "sample"):
            for key, wrong in (("allow_file_create", "1"), ("verify_state_save", "1"),
                               ("verify_dump", "1"), ("verify_fatal", "0"),
                               ("exitall_on_error", "0")):
                for value in (wrong, "", "yes", "false"):
                    with self.subTest(mode=mode, key=key, value=value), self.assertRaises(runtime_errors.CheckError):
                        command_contracts.validate_command_contract(self.replace(self.job(mode), key, value))

    def test_modified_guard_never_reaches_native_spawn(self):
        runner = command_runner.Runner(terminal_ui.UI("never", io.StringIO()))
        for key, value in (("readonly", "0"), ("verify_dump", "1"), ("verify_state_save", "1")):
            with self.subTest(key=key), mock.patch.object(subprocess, "Popen") as spawn:
                with self.assertRaises(runtime_errors.CheckError):
                    runner.run(self.replace(self.job(), key, value))
                spawn.assert_not_called()

    def test_all_builtin_fio_modes_retain_canonical_guards(self):
        for mode in ("read", "compare", "sample"):
            argv = self.job(mode)
            command_contracts.validate_command_contract(argv)
            self.assertIn("--allow_file_create=0", argv)
            self.assertIn("--verify_state_save=0", argv)
            self.assertIn("--verify_dump=0", argv)
            self.assertIn("--verify_fatal=1", argv)
            self.assertIn("--exitall_on_error=1", argv)


if __name__ == "__main__":
    unittest.main()
