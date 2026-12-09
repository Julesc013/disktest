"""Actual CLI defaults, target-free preference discovery and safe journal routing."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class ConfigRecordingRC5(unittest.TestCase):
    def setUp(self):
        if os.geteuid() == 0:
            self.skipTest("Default user-state receipt must run as an ordinary account")
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.base = Path(self.temporary.name)
        self.env = dict(os.environ, XDG_STATE_HOME=str(self.base / "isolated-state"))

    def run_cli(self, argv, expected=0):
        got = subprocess.run([sys.executable, "-I", "-S", "-B", str(ROOT / "disktest.py")] + argv,
                             cwd=str(self.base), env=self.env, text=True, capture_output=True, timeout=30)
        self.assertEqual(got.returncode, expected, got.stderr + got.stdout[-2000:])
        return got

    def logs(self):
        return sorted(Path(self.env["XDG_STATE_HOME"]).glob("disktest/logs/*.jsonl"))

    def operator_files(self):
        return list(Path(self.env["XDG_STATE_HOME"]).glob("disktest/operator-logs/*"))

    def test_meaningful_defaults_log_but_pure_helpers_do_not(self):
        self.run_cli(["--version"])
        self.run_cli(["--help"])
        self.assertEqual(self.logs(), [])
        for argv, kind in ((["doctor", "--json"], "doctor.report"),
                           (["catalog", "steps"], "invocation.finish"),
                           (["inspect", "--simulate", "sata-ssd", "--yes"], "target.context")):
            with self.subTest(args=argv):
                before = set(self.logs())
                result = self.run_cli(argv)
                new = list(set(self.logs()) - before)
                self.assertEqual(len(new), 1)
                lines = [json.loads(line) for line in new[0].read_text().splitlines()]
                self.assertEqual(lines[-1]["kind"], "journal.close")
                self.assertTrue(any(row["kind"] == kind for row in lines))
                self.assertEqual(new[0].stat().st_mode & 0o777, 0o600)
                if argv[0] == "doctor":
                    self.assertFalse(json.loads(result.stdout)["target_accessed"])
                    opening = next(row for row in lines if row["kind"] == "logging.selection")
                    self.assertTrue(opening["payload"]["backing"]["target_free"])
        previous = self.logs()
        self.run_cli(["config", "show", "--json", "--no-log"])
        self.assertEqual(len(self.logs()), len(previous) + 1)
        self.assertTrue(set(previous) <= set(self.logs()))

    def test_config_show_validate_origins_and_explicit_override(self):
        path = self.base / "prefs.json"
        path.write_text(json.dumps({"schema_version": 2, "preferences":
            {"audit_output": "concise", "log_level": "none", "read_depth": 8}}))
        result = self.run_cli(["config", "validate", "--json", "--preferences-file", str(path),
                               "--output", "normal"])
        doc = json.loads(result.stdout)
        self.assertEqual(doc["action"], "validate")
        self.assertFalse(doc["target_accessed"])
        self.assertFalse(doc["operation_authorization"])
        values = {row["name"]: row for row in doc["settings"]}
        self.assertEqual((values["audit_output"]["value"], values["audit_output"]["origin"]),
                         ("normal", "explicit invocation"))
        self.assertEqual((values["read_depth"]["value"], values["read_depth"]["origin"]),
                         (8, "preference file"))
        self.assertEqual(values["log_level"]["value"], "none")
        self.assertTrue(self.logs())
        self.assertEqual(self.operator_files(), [])
        invalid = self.run_cli(["config", "validate", "--json", "--no-log"], expected=2)
        self.assertEqual(invalid.stdout, "")
        rejected = self.run_cli(["config", "show", "--json", "--output", "debug"], expected=2)
        self.assertEqual(rejected.stdout, "")

    def test_saved_helper_none_is_not_overridden_by_release_default(self):
        path = self.base / "preferences.json"
        path.write_text(json.dumps({"schema_version": 2, "preferences": {"log_level": "none"}}))
        result = self.run_cli(["doctor", "--json", "--preferences-file", str(path)])
        self.assertFalse(json.loads(result.stdout)["target_accessed"])
        self.assertTrue(self.logs())
        self.assertEqual(self.operator_files(), [])

    def test_template_is_valid_data_only_and_does_not_pin_unset_logging_or_launcher_hint(self):
        self.env["DISKTEST_ADVISORY_PROVIDER"] = json.dumps({
            "argv": ["/unexecuted/provider"], "ownership": "external"})
        output = self.run_cli(["config", "template", "--no-log"]).stdout
        template = json.loads(output)
        self.assertEqual(set(template), {"schema_version", "preferences"})
        self.assertEqual(template["schema_version"], 3)
        values = template["preferences"]
        self.assertNotIn("log_level", values)
        self.assertNotIn("device", values)
        self.assertNotIn("allow_destructive", values)
        self.assertNotIn("approved_plan_digest", values)
        self.assertEqual(values["inventory_argv"], [])
        self.assertEqual(values["inventory_mode"], "auto")
        path = self.base / "template.json"
        path.write_text(output)
        doc = json.loads(self.run_cli(["config", "validate", "--json", "--no-log",
                                      "--preferences-file", str(path)]).stdout)
        self.assertFalse(doc["target_accessed"] or doc["operation_authorization"])
        rows = {row["name"]: row for row in doc["settings"]}
        self.assertEqual(rows["inventory_timeout"]["unit"], "seconds")
        self.assertEqual(rows["inventory_argv"]["scope"], "advisory")
        self.assertFalse(rows["log_level"]["material_plan_parameter"])
        self.assertEqual(rows["log_level"]["default_strategy"], "release version")
        self.assertTrue(rows["read_engine_policy"]["material_plan_parameter"])
        self.assertTrue(self.logs())
        self.assertEqual(self.operator_files(), [])

    def test_template_keeps_explicit_saved_choices_and_literal_custom_argv(self):
        path = self.base / "choices.json"
        path.write_text(json.dumps({"schema_version": 2, "preferences": {
            "log_level": "verbose", "max_temperature": "auto"}}))
        result = self.run_cli(["config", "template", "--json", "--no-log",
                              "--preferences-file", str(path),
                              "--inventory-command", '["/unexecuted/provider","an argument",""]'])
        values = json.loads(result.stdout)["preferences"]
        self.assertEqual(values["log_level"], "verbose")
        self.assertEqual(values["max_temperature"], "auto")
        self.assertEqual(values["inventory_argv"], ["/unexecuted/provider", "an argument", ""])
        self.assertEqual(values["inventory_mode"], "custom")
        self.assertTrue(self.logs())
        self.assertEqual(self.operator_files(), [])

    def test_launcher_advisory_preference_precedence_is_target_free(self):
        marker = "DISKTEST_ADVISORY_DEFAULT"
        path = self.base / "inventory.json"
        path.write_text(json.dumps({"schema_version": 2, "preferences": {"inventory_mode": "stock"}}))
        for supplied, args, value, origin in (
                ("not-trusted", [], "auto", "release default"),
                ("none:configured", [], "none", "launcher configured default"),
                ("none:legacy-listing", [], "none", "legacy launcher advisory attempted"),
                ("none:configured", ["--preferences-file", str(path)], "stock", "preference file"),
                ("none:configured", ["--preferences-file", str(path), "--inventory=kernel"], "kernel", "explicit invocation")):
            with self.subTest(supplied=supplied, args=args):
                self.env[marker] = supplied
                got = json.loads(self.run_cli(["config", "show", "--json", "--no-log"] + args).stdout)
                row = next(row for row in got["settings"] if row["name"] == "inventory_mode")
                self.assertEqual((row["value"], row["origin"]), (value, origin))
                self.assertFalse(got["target_accessed"] or got["operation_authorization"])
        self.assertTrue(self.logs())
        self.assertEqual(self.operator_files(), [])


if __name__ == "__main__":
    unittest.main()
