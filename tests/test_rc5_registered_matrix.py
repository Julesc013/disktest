"""Exhaustive declared choice/parameter boundaries, no native target work."""
import argparse
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from disktest import cli_schema, models, operation_catalog
from disktest import runtime_errors, settings, text_formatting

ROOT = Path(__file__).resolve().parents[1]

# Every non-choice family has positive boundary representatives. Every
# enumerated choice is derived from the actual registry, never a second list.
BOUNDARIES = {
    "surface_cycles": ("0", "1", "1000000"), "surface_seconds": ("0", "1", "31536000"),
    "sample_bytes": ("1", "512", "4KiB", "8MiB", str(2**63 - 1)),
    "scratch_bytes": ("32MiB", "1GiB", str(2**63 - 1)),
    "read_depth": ("0", "1", "64"),
    "timeout": ("0", "0.1", "3600"),
    "selftest_timeout": ("auto", "0.1", "604800"),
    "poll_seconds": ("0.1", "1", "60"),
    "heartbeat": ("0.1", "1", "60"),
    "watch_seconds": ("1", "60"),
    "stall_seconds": ("0", "1", "300"),
    "cooldown_seconds": ("0", "0.1", "300"),
    "max_temperature": ("off", "auto", "42.5"),
    "retries": tuple(str(n) for n in range(6)),
    "fault_rounds": ("0", "10"), "fault_write_rounds": ("0", "10"),
    "fault_incident_seconds": ("0", "1800"), "fault_regions": ("0", "64"),
    "fault_total_seconds": ("0", "14400"),
    "inventory_argv": ('[]', '["fixture", "with spaces", "", "日本語"]'),
    "inventory_timeout": ("0.1", "5", "30"),
    "operator_log_dir": ("", "~/Private folder", "/var/lib/disktest/private"),
    "internal_debug_dir": ("", "~/Private folder", "/var/lib/disktest/private"),
    "recovery_state_dir": ("", "~/Private folder", "/var/lib/disktest/private"),
    "qualification_report_dir": ("", "~/Private folder", "/var/lib/disktest/private"),
}
INVALID = {
    "surface_cycles": ("-1", "1.5", "1000001"), "surface_seconds": ("-1", "inf", "31536001"),
    "sample_bytes": ("0", "1.5MiB", str(2**63)),
    "scratch_bytes": ("0", "31MiB", "1.5GiB"),
    "read_depth": ("-1", "65", "1.0"),
    "timeout": ("-1", "nan", "inf"),
    "selftest_timeout": ("0", "-1", "nan"),
    "poll_seconds": ("0", "-1", "inf"),
    "heartbeat": ("0", "nan"),
    "watch_seconds": ("0.99", "60.01", "nan"),
    "stall_seconds": ("-1", "inf"),
    "cooldown_seconds": ("-1", "nan"),
    "max_temperature": ("0", "-1", "inf"),
    "retries": ("-1", "6", "1.0"),
    "fault_rounds": ("-1", "11", "1.0"), "fault_write_rounds": ("-1", "11", "1.0"),
    "fault_incident_seconds": ("-1", "1801", "1.0"), "fault_regions": ("-1", "65", "1.0"),
    "fault_total_seconds": ("-1", "14401", "1.0"),
    "inventory_argv": ('{}', '[""]', '["fixture", 1]', '["fixture", "\\ud800"]'),
    "inventory_timeout": ("0.099", "30.01", "nan"),
    "operator_log_dir": ("relative", "~other", "/path/../outside", "~/bad*", "/"),
    "internal_debug_dir": ("relative", "~other", "/path/../outside", "~/bad*", "/"),
    "recovery_state_dir": ("relative", "~other", "/path/../outside", "~/bad*", "/"),
    "qualification_report_dir": ("relative", "~other", "/path/../outside", "~/bad*", "/"),
}


def accepted(spec):
    return spec.choices or BOUNDARIES[spec.name]


def rejected(spec):
    return ("not-a-declared-choice", "") if spec.choices else INVALID[spec.name]


class RegisteredMatrix(unittest.TestCase):
    def test_all_declared_choice_and_numeric_boundaries_share_cli_and_canonical_parser(self):
        nonchoice = {spec.name for spec in settings.SETTING_SPECS if not spec.choices}
        self.assertEqual(nonchoice, set(BOUNDARIES))
        self.assertEqual(nonchoice, set(INVALID))
        parser = cli_schema.argument_parser()
        actions = {a.dest: a for a in parser._actions}
        for spec in settings.SETTING_SPECS:
            flag = actions[spec.name].option_strings[0]
            for text in accepted(spec):
                with self.subTest(setting=spec.name, text=text):
                    value = settings.setting_value(spec.name, text)
                    self.assertEqual(getattr(parser.parse_args([flag + '=' + text]), spec.name), value)
                    settings.validate_setting_canonical(spec.name, value)
            for text in rejected(spec):
                with self.subTest(setting=spec.name, text=text):
                    with self.assertRaises((runtime_errors.CheckError, argparse.ArgumentTypeError)):
                        settings.setting_value(spec.name, text)
                    with mock.patch('sys.stderr', io.StringIO()), self.assertRaises(SystemExit) as caught:
                        parser.parse_args([flag + '=' + text])
                    self.assertEqual(caught.exception.code, 2)

    def test_every_persistent_choice_roundtrips_data_and_retains_explicit_precedence(self):
        parser = cli_schema.argument_parser()
        actions = {a.dest: a for a in parser._actions}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'preferences.json'
            for spec in settings.SETTING_SPECS:
                if not spec.persistent:
                    continue
                flag = actions[spec.name].option_strings[0]
                for text in accepted(spec):
                    value = settings.setting_value(spec.name, text)
                    document = value
                    if spec.name == 'max_temperature':
                        document = text
                    elif spec.kind == 'argv':
                        document = list(value)
                    path.write_text(json.dumps({'schema_version': 4 if spec.kind == 'directory' else 2, 'preferences': {spec.name: document}}))
                    with self.subTest(setting=spec.name, text=text):
                        restored, _, _ = settings.read_preferences_file(str(path))
                        self.assertEqual(restored[spec.name], value)
                        config = models.Config(preferences_file=str(path))
                        settings.apply_preferences(config, parser, set())
                        self.assertEqual(getattr(config, spec.name), value)
                        template = settings.preference_template(config, restored, set())
                        path.write_text(json.dumps(template))
                        roundtripped, _, _ = settings.read_preferences_file(str(path))
                        self.assertEqual(roundtripped[spec.name], value)
                        path.write_text(json.dumps({'schema_version': 4 if spec.kind == 'directory' else 2, 'preferences': {spec.name: document}}))
                        config = models.Config(preferences_file=str(path))
                        settings.apply_preferences(config, parser, {flag})
                        self.assertEqual(getattr(config, spec.name), getattr(models.Config(), spec.name))

    def test_all_operations_validate_scoped_parameters_and_locked_choices(self):
        catalog = operation_catalog.OPERATIONS
        self.assertEqual(len(catalog), len(operation_catalog.OPERATION_BY_KEY))
        for op in catalog:
            for state in ('auto', 'on', 'off'):
                forbidden = op.key in ('baseline', 'post', 'teardown') and state == 'off' or op.key == 'remove' and state == 'on'
                with self.subTest(operation=op.key, state=state):
                    if forbidden:
                        with self.assertRaises(argparse.ArgumentTypeError):
                            settings.parse_step_selection(op.key + '=' + state)
                    else:
                        self.assertEqual(settings.parse_step_selection(op.key + '=' + state), [op.key, state])
            for name in settings.PARAMETERS:
                spec = settings.SETTING_BY_NAME[name]
                for text in accepted(spec):
                    value = settings.parameter_value(name, text)
                    with self.subTest(operation=op.key, name=name, text=text):
                        assignment = '%s.%s=%s' % (op.key, name, text)
                        if name not in op.parameters:
                            with self.assertRaises(argparse.ArgumentTypeError):
                                settings.parse_step_parameter(assignment)
                        else:
                            self.assertEqual(settings.parse_step_parameter(assignment), (op.key, name, value))
                            before = models.Config(step_parameters={op.key: {name: value}})
                            resolved = settings.step_config(before, op.key)
                            self.assertEqual(getattr(resolved, name), value)
                            self.assertEqual(getattr(before, name), getattr(models.Config(), name))
                            settings.validate_config(before)
                if name in op.parameters:
                    for text in rejected(spec):
                        with self.subTest(operation=op.key, name=name, text=text), self.assertRaises(argparse.ArgumentTypeError):
                            settings.parse_step_parameter('%s.%s=%s' % (op.key, name, text))

    def test_quantity_and_integer_edges_do_not_depend_on_python_decimal_limit(self):
        for field, legal in (('read_depth', 64), ('retries', 5)):
            with self.subTest(field=field):
                self.assertEqual(settings.setting_value(field, '0'*5000 + str(legal)), legal)
                with self.assertRaises(runtime_errors.CheckError):
                    settings.setting_value(field, '9'*5000)
                with self.assertRaises(runtime_errors.CheckError):
                    settings.setting_value(field, 10**5000)
        self.assertEqual(text_formatting.parse_size('0'*5000 + '1KiB'), 1024)
        self.assertEqual(text_formatting.parse_size('٠'*5000 + '١KiB'), 1024)
        for value in ('9'*5000, 10**5000, '9223372036854775808', '8388608TiB'):
            with self.assertRaises(argparse.ArgumentTypeError):
                text_formatting.parse_size(value)

    def test_legacy_malformed_display_preferences_have_clean_target_free_refusal(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'preferences.json'
            for schema in (1, 2):
                for field in ('log_level', 'audit_output'):
                    for value in ([], {}, None, True):
                        path.write_text(json.dumps({'schema_version': schema, 'preferences': {field: value}}))
                        with self.subTest(schema=schema, field=field, value=value), self.assertRaises(runtime_errors.CheckError):
                            settings.read_preferences_file(str(path))
            for schema in (1, 2):
                path.write_text(json.dumps({'schema_version': schema, 'preferences': {'log_level': []}}))
                run = subprocess.run([sys.executable, '-I', '-S', '-B', str(ROOT/'run.py'),
                    'config', 'validate', '--json', '--no-log', '--preferences-file', str(path)],
                    capture_output=True, text=True, timeout=20,
                    env=dict(os.environ, XDG_STATE_HOME=str(Path(directory)/'state')))
                self.assertEqual(run.returncode, 2, run.stderr)
                self.assertEqual(run.stdout, '')
                self.assertNotIn('Traceback', run.stderr)
                state = Path(directory)/'state'/'disktest'
                self.assertEqual(len(list((state/'logs').glob('session-*.jsonl'))), schema)
                self.assertEqual(list((state/'operator-logs').glob('*')), [])


if __name__ == '__main__':
    unittest.main()
