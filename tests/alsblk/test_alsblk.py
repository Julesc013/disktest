#!/usr/bin/env python3
"""Focused synthetic regression tests. No block devices are opened by these tests."""
from __future__ import annotations

import contextlib
import importlib.machinery
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2] / "source/alsblk"
loader = importlib.machinery.SourceFileLoader('alsblk_candidate', str(ROOT / 'alsblk.py'))
spec = importlib.util.spec_from_loader(loader.name, loader)
auto = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = auto
loader.exec_module(auto)

CONFIG = 'NAME 1000 0 0 none left yes\nSIZE 900 0 0 none right no\n'
PAYLOAD = {'blockdevices': [{'name': 'sda', 'size': '1T', 'children': [{'name': 'sda1', 'size': '1T'}]}]}


def result(stdout='', stderr='', status=0):
    return subprocess.CompletedProcess([], status, stdout, stderr)


def column(name, position=0, required=False):
    return auto.Column(name, 100, 0, 0, 'none', 'left', required, position)


class ConfigurationTests(unittest.TestCase):
    def test_embedded_and_sample_match_all_38_fields(self):
        settings, actual = auto.parse_config(auto.DEFAULT_CONFIG_TEXT)
        sample_settings, sample = auto.parse_config((ROOT / 'alsblk.example.conf').read_text())
        self.assertEqual(settings, sample_settings)
        self.assertFalse(settings.escape_format_controls)
        self.assertEqual(actual, sample)
        self.assertEqual(len(actual), 38)
        self.assertEqual([c.field for c in actual[:5]], ['NAME', 'SIZE', 'TYPE', 'PTTYPE', 'FSTYPE'])

    def test_malformed_and_duplicate_rows_fail(self):
        for extra in ['SIZE broken', 'NAME 1 0 0 none left yes', 'X 1 2 1 end left no',
                      'X 1 0 1 chop left no', 'ESCAPE_FORMAT_CONTROLS 2',
                      'ESCAPE_FORMAT_CONTROLS true', 'ESCAPE_FORMAT_CONTROLS']:
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                auto.parse_config(CONFIG + extra)

    def test_name_is_mandatory_and_required(self):
        with self.assertRaises(ValueError):
            auto.parse_config('SIZE 1 0 0 none left no')
        _, cols = auto.parse_config('NAME 1 0 0 none left no')
        self.assertTrue(cols[0].required)

    def test_sudo_disabled_only(self):
        auto.parse_config('SUDO 0\n' + CONFIG)
        with self.assertRaisesRegex(ValueError, 'privilege escalation'):
            auto.parse_config('SUDO 1\n' + CONFIG)

    def test_explicit_missing_and_empty_config_fail(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {}, clear=True):
            with self.assertRaisesRegex(ValueError, 'cannot read configuration'):
                auto.load_config(str(Path(tmp) / 'missing'))
            with patch.dict(os.environ, {'LSBLK_AUTO_CONFIG': ''}), self.assertRaises(ValueError):
                auto.load_config()

    def test_config_precedence_and_xdg(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            xdg = root / 'xdg' / 'lsblk-auto'
            xdg.mkdir(parents=True)
            (xdg / 'lsblk-auto.conf').write_text(CONFIG)
            env = root / 'env.conf'
            env.write_text(CONFIG)
            flag = root / 'flag.conf'
            flag.write_text(CONFIG)
            with patch.dict(os.environ, {'HOME': tmp, 'XDG_CONFIG_HOME': str(root / 'xdg')}, clear=True):
                self.assertEqual(auto.load_config()[2], str(xdg / 'lsblk-auto.conf'))
                with patch.dict(os.environ, {'LSBLK_AUTO_CONFIG': str(env)}):
                    self.assertEqual(auto.load_config()[2], str(env))
                    self.assertEqual(auto.load_config(str(flag))[2], str(flag))
            for invalid in ['', 'relative-path']:
                with patch.dict(os.environ, {'HOME': tmp, 'XDG_CONFIG_HOME': invalid}, clear=True):
                    self.assertEqual(auto.load_config()[2], '<embedded defaults>')


class DataAndRenderingTests(unittest.TestCase):
    def test_schema_accepts_empty_tree_null_optional_old_and_new_scalars(self):
        for obj in [ {'blockdevices': []}, {'blockdevices': [{'name': 'sda', 'model': None, 'ro': False, 'size': 123}]},
                     {'blockdevices': [{'name': 'sda', 'ro': '0', 'size': '123', 'children': None}]} ]:
            self.assertEqual(auto.validate_snapshot(json.dumps(obj)), obj)

    def test_schema_rejects_bad_roots_nodes_children_and_names(self):
        for obj in [None, [], {}, {'blockdevices': {}}, {'blockdevices': [None]},
                    {'blockdevices': [{'name': 'sda', 'children': {}}]},
                    {'blockdevices': [{'name': 'sda', 'children': [7]}]},
                    {'blockdevices': [{'name': None}]},
                    {'blockdevices': [{'name': 'sda', 'model': {'unexpected': 1}}]}]:
            with self.subTest(obj=obj), self.assertRaises(RuntimeError):
                auto.validate_snapshot(json.dumps(obj))

    def test_invalid_json_fails_cleanly(self):
        with self.assertRaisesRegex(RuntimeError, 'invalid JSON'):
            auto.validate_snapshot('{')

    def test_control_bidi_and_separator_escaping(self):
        raw = 'x\x1b\n\r\t\x7f\x85\u061c\u200e\u202e\u2066\u2028\u2029'
        rendered = auto.safe_text(raw)
        self.assertEqual(rendered, r'x\x1b\n\r\t\x7f\x85\u061c\u200e\u202e\u2066\u2028\u2029')
        self.assertEqual(auto.safe_text([None, '/', '/a\nb']), r'/ | /a\nb')

    def test_table_format_control_escaping_is_opt_in(self):
        raw = 'x\x1b\n\r\t\x7f\x85\u061c\u200e\u202e\u2066\u2028\u2029'
        preserved = r'x\x1b\n\r\t\x7f\x85' + '\u061c\u200e\u202e\u2066\u2028\u2029'
        escaped = r'x\x1b\n\r\t\x7f\x85\u061c\u200e\u202e\u2066\u2028\u2029'
        config = CONFIG + 'MODEL 100 0 0 none left no\nMOUNTPOINTS 50 0 0 none left no\n'
        nodes = [{'name': 'sda', 'model': raw, 'mountpoints': [raw, '/b']}]
        for option, expected in [('', preserved), ('ESCAPE_FORMAT_CONTROLS 0\n', preserved),
                                 ('ESCAPE_FORMAT_CONTROLS 1\n', escaped)]:
            with self.subTest(option=option):
                settings, columns = auto.parse_config(config + option)
                rows = auto.flatten_tree(nodes, settings, columns)
                self.assertEqual(rows[0]['MODEL'], expected)
                self.assertEqual(rows[0]['MOUNTPOINTS'], expected + ' | /b')

    def test_old_and_new_boolean_rendering(self):
        for value, expected in [(True, '1'), (False, '0'), ('0', '0'), ('1', '1'), (0, '0'), (1, '1')]:
            self.assertEqual(auto.safe_text(value), expected)

    def test_ascii_fast_paths_preserve_controls_and_unicode_widths(self):
        self.assertEqual(auto.display_width('ASCII 012 /:_-%'), len('ASCII 012 /:_-%'))
        self.assertEqual(auto.display_width('A\x00\x1b\n\tB'), 2)
        self.assertEqual(auto.display_width('A界B'), 4)
        self.assertEqual(auto.display_width('e\u0301'), 1)
        self.assertEqual(auto.printable('ASCII 012 /:_-%'), 'ASCII 012 /:_-%')

    def test_output_encoding_is_per_table_and_changes_between_tables(self):
        class Output:
            reads = 0
            selected = "ascii"

            @property
            def encoding(self):
                self.reads += 1
                return self.selected

        output = Output()
        settings, columns = auto.parse_config(auto.DEFAULT_CONFIG_TEXT)
        devices = [{"name": "界", "type": "disk", "mountpoints": ["/a", "/é"]}] * 8
        with patch.object(sys, "stdout", output):
            ascii_rows = auto.flatten_tree(devices, settings, columns)
            output.selected = "UTF-8"
            unicode_rows = auto.flatten_tree(devices, settings, columns)
        self.assertEqual(ascii_rows[0]["NAME"], r"\u754c")
        self.assertEqual(unicode_rows[0]["NAME"], "界")
        self.assertEqual(unicode_rows[0]["MOUNTPOINTS"], "/a | /é")
        self.assertEqual(output.reads, 2)

    def test_only_flat_native_arrays_are_valid(self):
        for value in (["/a", None, "/b"], [], None, 1, False, "a"):
            obj = {"blockdevices": [{"name": "fake", "fields": value}]}
            self.assertEqual(auto.validate_snapshot(json.dumps(obj)), obj)
        for value in ([{}], {}, [[]], ["ok", ["nested"]]):
            with self.assertRaisesRegex(RuntimeError, "scalar"):
                auto.validate_snapshot(json.dumps({"blockdevices": [{"name": "fake", "fields": value}]}))

    def test_tree_ascii_only_changes_branches(self):
        settings = auto.Settings(tree='ascii')
        nodes = [{'name': '界', 'children': [{'name': 'part'}]}]
        rows = auto.flatten_tree(nodes, settings, [column('NAME', required=True)])
        self.assertEqual([r['NAME'] for r in rows], ['界', '`-part'])

    def test_deep_tree_renderer_is_iterative(self):
        root = {'name': 'n'}
        node = root
        for i in range(1100):
            child = {'name': str(i)}
            node['children'] = [child]
            node = child
        self.assertEqual(len(auto.flatten_tree([root], auto.Settings(), [column('NAME')])), 1101)

    def test_original_renderer_regressions(self):
        with contextlib.redirect_stdout(io.StringIO()):
            __import__('original_renderer_checks').self_test(auto)

    def test_explicit_ascii_encoding_escapes_unencodable_data(self):
        sink = io.TextIOWrapper(io.BytesIO(), encoding='ascii')
        with patch.object(sys, 'stdout', sink):
            rows = auto.flatten_tree([{'name': '界\u202e\u2028\u2029'}], auto.Settings(), [column('NAME')])
        self.assertEqual(rows[0]['NAME'], r'\u754c\u202e\u2028\u2029')

    def test_required_width_overflow_is_reported(self):
        cfg = 'NAME 1000 0 0 none left yes\n'
        settings, cols = auto.parse_config(cfg)
        snapshot = auto.Snapshot({'blockdevices': [{'name': 'unusually-long-name'}]}, cols, [], [['native', '--json']], [])
        stdout, stderr = io.StringIO(), io.StringIO()
        with patch.object(auto, 'load_config', return_value=(settings, cols, 'test')), \
             patch.object(auto, 'resolve_lsblk', return_value='/native'), \
             patch.object(auto, 'read_snapshot', return_value=snapshot), \
             contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            self.assertEqual(auto.main(['--auto', '--width', '5']), 0)
        self.assertIn('output may wrap', stderr.getvalue())
        self.assertIn('unusually-long-name', stdout.getvalue())


class BackendTests(unittest.TestCase):
    def test_one_successful_data_call_with_explicit_device_delimiter(self):
        _, cols = auto.parse_config(CONFIG)
        with patch.object(auto, 'run_native', return_value=result(json.dumps(PAYLOAD))) as run:
            shot = auto.read_snapshot('/native', auto.Settings(), cols, ['/dev/x space'])
        self.assertEqual(run.call_count, 1)
        self.assertEqual(shot.queries[0][-2:], ['--', '/dev/x space'])
        self.assertEqual(shot.capabilities, [])

    def test_optional_column_fallback_reports_both_actual_queries(self):
        _, cols = auto.parse_config(CONFIG + 'UNKNOWN 1 0 0 none left no\n')
        responses = [result(stderr='lsblk: unknown column: UNKNOWN', status=1),
                     result(json.dumps({'lsblk-columns': [{'holder': 'NAME'}, {'holder': 'SIZE'}]})),
                     result(json.dumps(PAYLOAD))]
        with patch.object(auto, 'run_native', side_effect=responses):
            shot = auto.read_snapshot('/native', auto.Settings(), cols, [])
        self.assertEqual(len(shot.queries), 2)
        self.assertEqual(len(shot.capabilities), 1)
        self.assertIn('UNKNOWN', shot.queries[0][-1])
        self.assertNotIn('UNKNOWN', shot.queries[-1][-1])
        out = io.StringIO()
        auto.explain(shot, 'test', shot.columns[:1], [], 4, 1, 3, 4, out)
        self.assertIn('NAME,SIZE,UNKNOWN', out.getvalue())
        self.assertIn('NAME,SIZE', out.getvalue())

    def test_unsupported_required_column_is_not_dropped(self):
        _, cols = auto.parse_config(CONFIG + 'UNKNOWN 1 0 0 none left yes\n')
        responses = [result(stderr='lsblk: unknown column: UNKNOWN', status=1),
                     result(json.dumps({'lsblk-columns': [{'holder': 'NAME'}, {'holder': 'SIZE'}]}))]
        with patch.object(auto, 'run_native', side_effect=responses) as run, \
             self.assertRaisesRegex(RuntimeError, 'required columns: UNKNOWN'):
            auto.read_snapshot('/native', auto.Settings(), cols, [])
        self.assertEqual(run.call_count, 2)

    def test_old_help_fallback(self):
        responses = [result(stderr="/usr/bin/lsblk: unrecognized option '--list-columns'\nTry 'lsblk --help' for more information.", status=1),
                     result('Options:\n ...\n\nAvailable output columns:\n NAME device name\n SIZE device size\n FSUSE% used\n\nFor more details')]
        commands = []
        with patch.object(auto, 'run_native', side_effect=responses):
            self.assertEqual(auto.supported_columns('/native', commands), {'NAME', 'SIZE', 'FSUSE%'})
        self.assertEqual(commands, [['/native', '--list-columns', '--json'], ['/native', '--help']])

    def test_permission_device_and_mixed_failures_never_retry(self):
        _, cols = auto.parse_config(CONFIG)
        for stderr in ['lsblk: /dev/no: not a block device', 'lsblk: permission denied',
                       'lsblk: unknown column: X\nlsblk: permission denied']:
            with self.subTest(stderr=stderr), patch.object(auto, 'run_native', return_value=result(stderr=stderr, status=1)) as run, \
                 self.assertRaises(RuntimeError):
                auto.read_snapshot('/native', auto.Settings(), cols, [])
            self.assertEqual(run.call_count, 1)

    def test_renamed_backend_unknown_column_prefix_and_mixed_error(self):
        self.assertTrue(auto.unsupported_column_error('native-lsblk: unknown column: X', '/opt/native-lsblk'))
        self.assertTrue(auto.unsupported_column_error('lsblk: unknown column: X', '/opt/native-lsblk'))
        self.assertFalse(auto.unsupported_column_error('native-lsblk: unknown column: X\nnative-lsblk: permission denied', '/opt/native-lsblk'))
        _, cols = auto.parse_config(CONFIG + 'UNKNOWN 1 0 0 none left no\n')
        responses = [result(stderr='native-lsblk: unknown column: UNKNOWN', status=1),
                     result(json.dumps({'lsblk-columns': [{'holder': 'NAME'}, {'holder': 'SIZE'}]})),
                     result(json.dumps(PAYLOAD))]
        with patch.object(auto, 'run_native', side_effect=responses):
            shot = auto.read_snapshot('/opt/native-lsblk', auto.Settings(), cols, [])
        self.assertEqual([c.field for c in shot.columns], ['NAME', 'SIZE'])

    def test_live_cache_retains_omission_notice_without_repeating_discovery(self):
        cfg, cols = auto.parse_config(CONFIG + 'EXTRA 1 0 0 none left no\n')
        cache = {}
        responses = [result(stderr="lsblk: unknown column: EXTRA", status=1),
                     result(json.dumps({'lsblk-columns': [{'holder': 'NAME'}, {'holder': 'SIZE'}]})),
                     result(json.dumps(PAYLOAD), stderr="first poll"), result(json.dumps(PAYLOAD))]
        with patch.object(auto, 'run_native', side_effect=responses) as run:
            first = auto.read_snapshot('/native', cfg, cols, [], cache)
            second = auto.read_snapshot('/native', cfg, cols, [], cache)
        self.assertEqual(run.call_count, 4)
        self.assertEqual(second.capabilities, [])
        self.assertEqual(second.warnings, ['unsupported optional columns omitted: EXTRA'])
        self.assertIn('native lsblk: first poll', first.warnings)
        self.assertIs(first.data, second.data)

    def test_bad_fallback_response_does_not_commit_the_live_field_cache(self):
        cfg, cols = auto.parse_config(CONFIG + 'EXTRA 1 0 0 none left no\n')
        responses = [result(stderr="lsblk: unknown column: EXTRA", status=1),
                     result(json.dumps({'lsblk-columns': [{'holder': 'NAME'}, {'holder': 'SIZE'}]})),
                     result("invalid JSON")]
        cache = {}
        with patch.object(auto, 'run_native', side_effect=responses), self.assertRaises(RuntimeError):
            auto.read_snapshot('/native', cfg, cols, [], cache)
        self.assertEqual(cache, {})

    def test_column_help_fallback_never_masks_unrelated_or_mixed_errors(self):
        for detail in ("lsblk: unknown option '--json'",
                       "lsblk: unrecognized option '--list-columns'\nlsblk: permission denied"):
            with self.subTest(detail=detail), patch.object(auto, 'run_native', side_effect=[
                    result(stderr=detail, status=1), result('Available columns:\n NAME disk name\n')]) as run:
                with self.assertRaisesRegex(RuntimeError, 'cannot inspect'):
                    auto.supported_columns('/native', [])
                self.assertEqual(run.call_count, 1)

    def test_malformed_capability_schema_is_not_silently_fallback(self):
        for obj in [None, {}, {'lsblk-columns': [{'holder': 'NAME'}, None]}]:
            with patch.object(auto, 'run_native', return_value=result(json.dumps(obj))) as run, self.assertRaises(RuntimeError):
                auto.supported_columns('/native', [])
            self.assertEqual(run.call_count, 1)

    def test_strict_bad_override_and_self_identity(self):
        with patch.dict(os.environ, {'LSBLK_AUTO_REAL': 'lsblk'}), self.assertRaisesRegex(ValueError, 'absolute'):
            auto.resolve_lsblk()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            own = root / 'wrapper.py'
            own.write_text('#!/usr/bin/env python3\n')
            own.chmod(0o755)
            hardlink = root / 'hardlink'
            symlink = root / 'symlink'
            os.link(own, hardlink)
            symlink.symlink_to(own)
            # ZIP extraction need not preserve executable mode, and the installed
            # source may be read-only or on another filesystem than temporary files.
            with patch.object(auto, '__file__', str(own)):
                for path in [own, hardlink, symlink]:
                    with patch.dict(os.environ, {'LSBLK_AUTO_REAL': str(path)}), self.assertRaisesRegex(ValueError, 'wrapper'):
                        auto.resolve_lsblk()

    def test_nonlinux_backend_is_explicitly_unsupported(self):
        with patch.object(sys, 'platform', 'darwin'), self.assertRaisesRegex(RuntimeError, 'no macOS'):
            auto.resolve_lsblk()

    def test_native_env_only_adds_guard_and_machine_locale(self):
        with patch.dict(os.environ, {'LANG': 'de_DE.UTF-8', 'LC_ALL': 'fr_FR.UTF-8', 'EXAMPLE': 'value'}, clear=True):
            native = auto.native_env(False)
            machine = auto.native_env(True)
        self.assertEqual(native, {'LANG': 'de_DE.UTF-8', 'LC_ALL': 'fr_FR.UTF-8', 'EXAMPLE': 'value', 'LSBLK_AUTO_ACTIVE': auto.GUARD})
        self.assertEqual(machine['LC_ALL'], 'C')

    def test_native_arguments_bypass_config(self):
        class Executed(Exception):
            pass
        for argv in [['--json', '--output', 'NAME,SIZE']]:
            with patch.object(sys.stdout, 'isatty', return_value=False), \
                 patch.object(auto, 'load_config', side_effect=AssertionError('config accessed')), \
                 patch.object(auto, 'resolve_lsblk', return_value='/native'), \
                 patch.object(auto, 'exec_native', side_effect=Executed) as execute, \
                 self.assertRaises(Executed):
                auto.main(argv)
            execute.assert_called_once_with('/native', argv)

    def test_auto_loads_config_once(self):
        settings, cols = auto.parse_config(CONFIG)
        snapshot = auto.Snapshot(PAYLOAD, cols, [], [['/native', '--json']], [])
        with patch.object(auto, 'load_config', return_value=(settings, cols, 'test')) as load, \
             patch.object(auto, 'resolve_lsblk', return_value='/native'), \
             patch.object(auto, 'read_snapshot', return_value=snapshot), \
             contextlib.redirect_stdout(io.StringIO()):
            auto.main(['--auto', '--width', '80'])
        self.assertEqual(load.call_count, 1)

    def test_recursion_marker_fails_before_backend(self):
        with patch.dict(os.environ, {'LSBLK_AUTO_ACTIVE': auto.GUARD}), self.assertRaisesRegex(RuntimeError, 'recursive'):
            auto.main(['--json'])

    def test_argparse_errors_route_to_safe_diagnostic_exception(self):
        with self.assertRaises(auto.UsageError) as caught:
            auto.main(['--auto', '--bad\x1b\u202e'])
        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr):
            auto.err(str(caught.exception))
        self.assertNotIn('\x1b', stderr.getvalue())
        self.assertNotIn('\u202e', stderr.getvalue())
        self.assertIn(r'\x1b', stderr.getvalue())


class VersionTwoTests(unittest.TestCase):
    def test_header_ellipsis_and_mount_separator_are_opt_in(self):
        text = CONFIG + 'HEADER 0\nELLIPSIS "..."\nMOUNT_SEPARATOR " / " # note\n'
        settings, columns = auto.parse_config(text)
        self.assertFalse(settings.header)
        self.assertEqual(settings.ellipsis, '...')
        self.assertEqual(auto.safe_text(['/a', '/b'], settings.mount_separator), '/a / /b')
        self.assertEqual(auto.truncate('abcdefgh', 5, 'middle', settings.ellipsis), 'a...h')
        self.assertEqual(auto.truncate('abcdefgh', 1, 'end', settings.ellipsis), '.')
        snapshot = auto.Snapshot(PAYLOAD, columns, [], [], [])
        rows = auto.prepare_table(snapshot, settings)
        _, _, lines = auto.fit_table(columns, rows, settings, 80)
        self.assertFalse(lines[0].startswith('NAME'))

    def test_text_knobs_reject_terminal_controls_and_bad_quoting(self):
        for row in ['ELLIPSIS "\\u001b"', 'ELLIPSIS "\\u202e"', 'ELLIPSIS "\\u2028"',
                    'MOUNT_SEPARATOR "\\u2029"', 'MOUNT_SEPARATOR unquoted', 'ELLIPSIS "x" junk']:
            with self.subTest(row=row), self.assertRaises(ValueError):
                auto.parse_config(CONFIG + row + '\n')

    def test_live_same_json_reuses_validation_but_still_queries(self):
        settings, columns = auto.parse_config(CONFIG)
        cache = {}
        payload = json.dumps(PAYLOAD)
        with patch.object(auto, 'run_native', return_value=result(payload)) as run, \
             patch.object(auto, 'validate_snapshot', wraps=auto.validate_snapshot) as validate:
            first = auto.read_snapshot('/native', settings, columns, [], cache)
            second = auto.read_snapshot('/native', settings, columns, [], cache)
        self.assertIs(first.data, second.data)
        self.assertEqual(run.call_count, 2)
        self.assertEqual(validate.call_count, 1)
        self.assertNotIn('--tree', first.queries[0])

    def test_historical_and_modern_help_headings(self):
        for heading in ['Available columns:', 'Available columns (for --output):',
                        'Available output columns:']:
            with self.subTest(heading=heading), patch.object(auto, 'run_native', side_effect=[
                result(stderr="lsblk: unrecognized option '--list-columns'", status=1),
                result(heading + '\n       NAME  device name\n       SIZE  size\n')]):
                self.assertEqual(auto.supported_columns('/native', []), {'NAME', 'SIZE'})

    def test_bare_redirect_preserves_original_adaptive_behavior(self):
        settings, cols = auto.parse_config(CONFIG)
        snap = auto.Snapshot(PAYLOAD, cols, [], [], [])
        with patch.object(sys.stdout, 'isatty', return_value=False), \
             patch.object(auto, 'load_config', return_value=(settings, cols, 'test')) as load, \
             patch.object(auto, 'resolve_lsblk', return_value='/native'), \
             patch.object(auto, 'read_snapshot', return_value=snap), \
             patch.object(auto, 'detect_width', return_value=80), \
             patch.object(auto, 'exec_native', side_effect=AssertionError('native delegation')), \
             patch.object(auto, 'parse_options', side_effect=AssertionError('bare option parsing')), \
             contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(auto.main([]), 0)
        self.assertEqual(load.call_count, 1)
        self.assertTrue(output.getvalue().startswith('NAME'))

    def test_cancellation_during_creation_cleans_the_child(self):
        stop = auto.Cancellation()
        class Child:
            pid = 12345
            stdout = stderr = None
            def communicate(self, timeout):
                return '', ''
        def start(*args, **kwargs):
            stop.signum = auto.signal.SIGTERM
            return Child()
        with patch.object(auto.subprocess, 'Popen', side_effect=start), \
             patch.object(auto.os, 'killpg') as kill, self.assertRaises(SystemExit) as error:
            auto.run_native(['/native'], cancellation=stop)
        self.assertEqual(error.exception.code, 143)
        kill.assert_called_once_with(12345, auto.signal.SIGTERM)

    def test_interval_requires_positive_finite_seconds(self):
        for value in ['0', '-1', 'nan', 'inf', 'oops']:
            with self.subTest(value=value), self.assertRaises(auto.UsageError):
                auto.seconds_value(value)
        self.assertEqual(auto.seconds_value('0.1'), 0.1)
        self.assertEqual(auto.seconds_value('10'), 10)


    def test_tiny_width_explanation_uses_the_actual_minimum_budget(self):
        settings, cols = auto.parse_config(CONFIG + 'MARGIN 10\n')
        snapshot = auto.Snapshot(PAYLOAD, cols, [], [], [])
        rows = auto.prepare_table(snapshot, settings)
        _, used, _ = auto.fit_table(cols, rows, settings, 1)
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(io.StringIO()):
            auto.print_snapshot(snapshot, settings, 'test', 1, False, '--plan', auto.Cancellation())
        self.assertIn('Margin/budget  : 10/1', output.getvalue())
        self.assertIn(f'Overflow       : {used - 1}', output.getvalue())

    def test_cancellation_after_formatting_cannot_return_success(self):
        def finish(argv, cancellation):
            cancellation.request(auto.signal.SIGINT, None)
            return 0
        with patch.object(auto, 'adaptive_main', side_effect=finish), \
             self.assertRaises(SystemExit) as error:
            auto.main([])
        self.assertEqual(error.exception.code, 130)

    def test_redirected_diagnostics_flush_before_the_next_poll(self):
        # Non-interactive stderr is block buffered on Python 3.8.
        settings, cols = auto.parse_config(CONFIG)
        shot = auto.Snapshot(PAYLOAD, cols, [], [], [])
        rows = auto.prepare_table(shot, settings)
        chosen, used, _ = auto.select_columns(cols, 79, settings.padding)
        for kind in ('warning', 'explanation'):
            with self.subTest(kind=kind), io.TextIOWrapper(io.BytesIO(), encoding='utf-8') as log:
                with contextlib.redirect_stderr(log):
                    if kind == 'warning':
                        auto.err('missing field')
                        self.assertIn(b'missing field', log.buffer.getvalue())
                    else:
                        auto.explain(shot, 'test', chosen, rows, 80, settings.margin, 79, used, log)
                        self.assertIn(b'Terminal width : 80', log.buffer.getvalue())

    def test_live_warning_recurs_after_clear_without_unbounded_history(self):
        settings, cols = auto.parse_config(CONFIG)
        snapshots = [auto.Snapshot(PAYLOAD, cols, warnings, [], [])
                     for warnings in [['example warning'], ['example warning'], [], ['example warning']]]
        class Finished(Exception):
            pass
        class Stop:
            sleeps = 0
            def check(self):
                pass
            def sleep(self, seconds):
                self.sleeps += 1
                if self.sleeps == 4:
                    raise Finished()
        with patch.object(auto.sys.stderr, 'isatty', return_value=False), \
             patch.object(auto, 'LiveRegion', return_value=unittest.mock.MagicMock(style=auto.Style())), \
             patch.object(auto, 'read_snapshot', side_effect=snapshots), \
             patch.object(auto.os, 'get_terminal_size', return_value=os.terminal_size((80, 24))), \
             patch.object(auto, 'err') as error, self.assertRaises(Finished):
            auto.live_view('/native', settings, cols, [], 'test', .5, 30, None, False, Stop())
        self.assertEqual([c.args[0] for c in error.call_args_list], ['example warning', 'example warning'])


    def test_explicit_wrapper_options_still_validate_values(self):
        args = auto.parse_options('--live', ['--width', '80', '--interval', '0.1', '--', '/dev/example'])
        self.assertEqual((args.width, args.interval, args.timeout, args.devices),
                         (80, 0.1, 30.0, ['/dev/example']))
        for argv in [['--width', '0'], ['--width', 'wide'], ['--timeout', 'nan'],
                     ['--interval', '-1']]:
            with self.subTest(argv=argv), self.assertRaises(auto.UsageError):
                auto.parse_options('--live', argv)


class Version21(unittest.TestCase):
    def test_default_live_poll_interval(self):
        self.assertEqual(auto.parse_options("--live", []).interval, .5)

    def test_cuts_do_not_split_common_display_units(self):
        for value, size, side, expected in [
                ("Abe\u0301xy", 3, "start", "…xy"), ("éxy", 2, "end", "é…"),
                ("🇦🇺xy", 2, "end", "…"),
                ("👩‍🔧xy", 3, "end", "…"), ("👍🏽xy", 3, "end", "…"),
                ("ab❤️xy", 3, "start", "…xy"), ("磁盘装置", 4, "end", "磁…")]:
            self.assertEqual(auto.truncate(value, size, side, "…"), expected)

    def test_arrival_identity_and_lifetime(self):
        a = auto.Arrivals()
        original = ('8:0', '43')
        other = ('8:16', '78')
        a.observe([original, None], 0)
        self.assertFalse(a.active(0, "pulse"))
        a.observe([other, original, None], 1)
        self.assertEqual(a.active(1, "pulse"), {0})
        self.assertFalse(a.active(1.5, "pulse"))
        self.assertEqual(a.active(1.5, "steady"), {0})
        a.observe([original, ('8:32', '78')], 2)
        self.assertEqual(a.active(2, "pulse"), {1})
        self.assertFalse(a.active(4, "steady"))
        a.observe([('8:0', '79'), ('8:32', '78')], 5)
        self.assertEqual(a.active(5, "steady"), {0})
        self.assertIsNone(auto.disk_identity(dict(type="part", name="sda1")))
        self.assertEqual(auto.disk_identity(dict(type="disk", name="sda")), ('sda', ''))

    def test_hidden_observation_fields_are_optional_and_cached(self):
        settings, columns = auto.parse_config(CONFIG)
        cache = {"observe": ("TYPE", "MAJ:MIN", "DISK-SEQ")}
        calls = []
        def run(cmd):
            calls.append(cmd)
            if "--list-columns" in cmd:
                return result(json.dumps({"lsblk-columns": [
                    {"holder": x} for x in ("NAME", "SIZE", "TYPE", "MAJ:MIN")]}))
            if "DISK-SEQ" in cmd[-1]:
                return result("", "lsblk: unknown column: DISK-SEQ", 1)
            return result('{"blockdevices": [{"name": "sda", "type": "disk", "maj:min": "8:0"}]}')
        for _ in range(2):
            snap = auto.read_snapshot("/bin/lsblk", settings, columns, [], cache, run)
            self.assertEqual([c.field for c in snap.columns], ["NAME", "SIZE"])
            self.assertEqual(snap.warnings, [])
        self.assertEqual(len(calls), 4)
        self.assertEqual(calls[2], calls[3])
        self.assertEqual(calls[2][-1], "NAME,SIZE,TYPE,MAJ:MIN")

    def test_styles_are_post_layout_and_reversible(self):
        class Term:
            @staticmethod
            def tigetstr(name):
                return ("<%s>" % name).encode()
            @staticmethod
            def tigetnum(name):
                return 8
            @staticmethod
            def tparm(template, value):
                return ("<%s>" % value).encode()

        settings = auto.Settings(color=True)
        with patch.dict(os.environ, NO_COLOR="1"):
            quiet = auto.terminal_style(settings, Term)
            self.assertFalse(quiet.readonly or quiet.mount)
            self.assertTrue(quiet.bold)
        with patch.dict(os.environ, NO_COLOR=""):
            style = auto.terminal_style(settings, Term)
        columns = [column(name, i) for i, name in enumerate(["NAME", "RO", "MOUNTPOINTS"])]
        row = dict(NAME="sda", RO="1", MOUNTPOINTS="/mnt")
        auto.measure_columns(columns, [row])
        plain = auto.table_line(columns, row, 1)
        normal = auto.table_line(columns, row, 1, style)
        self.assertEqual(normal, "<bold>sda<sgr0>  <3>1<sgr0>  <6>/mnt<sgr0>")
        reverse = auto.table_line(columns, row, 1, style, True)
        self.assertEqual(reverse, "<rev><bold>sda<sgr0><rev>  1  /mnt<sgr0>")
        self.assertEqual(plain, auto.table_line(columns, row, 1, auto.Style()))
        self.assertNotIn("<3>", auto.table_line(columns, dict(row, RO="0"), 1, style))

    def test_layout_grows_now_and_releases_after_second_sample(self):
        class Region:
            style = auto.Style()
            size = None
            def paint(self, lines, size):
                self.size = size

        for mode, expected in (("stable", [4, 10, 10, 4]), ("instant", [4, 10, 4, 4])):
            settings, columns = auto.parse_config(CONFIG)
            settings.layout = mode
            table = auto.LiveTable(Region(), settings, None)
            observed = []
            with patch.object(auto.os, "get_terminal_size", return_value=os.terminal_size((40, 3))):
                with patch.object(auto.sys, "stdout", encoding="utf-8"):
                    for name in ("sda", "0123456789", "sda", "sda"):
                        table.update(auto.Snapshot({"blockdevices": [{"name": name}]}, columns, [], [], []), "")
                        observed.append(table.held[0])
            self.assertEqual(observed, expected)

    def test_all_ascii_controls_remain_escaped(self):
        for n in range(128):
            text = "x" + chr(n) + "y"
            self.assertEqual(auto.safe_text(text) == text, 32 <= n < 127)

    def test_precedence_and_offline_identity(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "alsblk" / "alsblk.conf"
            path.parent.mkdir()
            path.write_text(CONFIG)
            with patch.dict(os.environ, {"XDG_CONFIG_HOME": d}, clear=True):
                self.assertEqual(auto.load_config()[2], str(path))
                os.environ.update(ALSBLK_CONFIG=str(path), LSBLK_AUTO_CONFIG="missing")
                self.assertEqual(auto.load_config()[2], str(path))
                os.environ["ALSBLK_CONFIG"] = ""
                with self.assertRaises(ValueError):
                    auto.load_config()
                with contextlib.redirect_stdout(io.StringIO()) as out:
                    self.assertEqual(auto.main(["--auto-version"]), 0)
                self.assertEqual(out.getvalue().splitlines()[0], "alsblk " + auto.VERSION)


if __name__ == '__main__':
    unittest.main(verbosity=2)
