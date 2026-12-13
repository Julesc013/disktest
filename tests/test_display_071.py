"""0.7.1 semantic emphasis contracts; actual PTY, no storage-device access."""
import errno
import fcntl
import io
import os
from pathlib import Path
import re
import select
import struct
import subprocess
import sys
import termios
import time
import unittest
from unittest import mock

from disktest_core import models
from disktest_core import operator_review
from disktest_core import plan_model
from disktest_core import simulation
from disktest_core import terminal_ui
from disktest_core import text_formatting

from test_display_05 import MemoryLog, Terminal


SGR = re.compile(r'\x1b\[[0-9;]*m')
ROOT = Path(__file__).resolve().parents[1]


class SemanticDisplayTests(unittest.TestCase):
    def ui(self, color='always', **kwargs):
        stream = io.StringIO()
        ui = terminal_ui.UI(color, stream, **kwargs)
        ui._stamp = lambda: '[12:34:56]'
        return ui, stream

    def test_roles_use_palette_colors_without_forcing_terminal_background_or_white(self):
        self.assertEqual(terminal_ui.UI_PALETTE['strong'], '1')
        self.assertEqual(terminal_ui.UI_PALETTE['success'], '1;32')
        self.assertEqual(terminal_ui.UI_PALETTE['danger'], '1;31')
        self.assertEqual(terminal_ui.UI_PALETTE['recovery'], '1;35')
        self.assertTrue(all('38;' not in value and '48;' not in value and '37' not in value
                            for value in terminal_ui.UI_PALETTE.values()))

    def test_warning_and_failure_emphasize_the_actual_message_not_only_prefix(self):
        ui, stream = self.ui()
        ui.say('Required persistence is missing', 'WARN')
        ui.say('Target identity changed', 'FAIL')
        out = stream.getvalue()
        self.assertIn('\x1b[1;33mRequired persistence is missing\x1b[0m', out)
        self.assertIn('\x1b[1;31mTarget identity changed\x1b[0m', out)
        self.assertIn('\x1b[2m[12:34:56] NOTE  \x1b[0m', out)

    def test_selected_operation_never_uses_green_verified_success(self):
        ui, stream = self.ui()
        ui.operation(1, 'ON', 'Whole logical read', required=True)
        selected = stream.getvalue()
        self.assertIn('ON', selected)
        self.assertIn('*', selected)
        self.assertIn('\x1b[1m', selected)
        self.assertNotIn('\x1b[1;32m', selected)
        stream.seek(0); stream.truncate()
        ui.operation(1, 'COMPLETE', 'Whole logical read')
        self.assertIn('\x1b[1;32m', stream.getvalue())

    def test_off_unsupported_and_prohibited_have_textual_states_and_distinct_roles(self):
        ui, stream = self.ui()
        for number, state in enumerate(('OFF', 'UNSUPPORTED', 'PROHIBITED'), 1):
            ui.operation(number, state, 'Test operation', reason='Fixture reason')
        out = stream.getvalue()
        for value in ('OFF', 'UNSUPPORTED', 'PROHIBITED', 'Fixture reason'):
            self.assertIn(value, SGR.sub('', out))
        for code in ('2', '1;33', '1;31'):
            self.assertIn('\x1b[' + code + 'm', out)

    def test_native_text_is_not_recolored_or_interpreted(self):
        ui, stream = self.ui()
        native = 'Model: FAIL-PASS-WARNING\n197 Vendor_Specific 100 100 000 42\n'
        ui.raw(native)
        self.assertEqual(stream.getvalue(), native)

    def test_semantic_styles_never_enter_logs(self):
        log = MemoryLog()
        ui, stream = self.ui(log=log)
        ui.text('ERASES current contents', role='danger')
        ui.field('Serial', 'SN-CHECK-001', role='strong')
        ui.say('Equivalent read-only alternative selected', 'RECOVERY')
        ui.verdict('DISKTEST ERROR — INCOMPLETE', 'warning')
        evidence = ''.join(text for _, text in log.rows)
        self.assertNotIn('\x1b', evidence)
        for expected in ('SN-CHECK-001', 'Equivalent read-only alternative selected', 'FINAL CONCLUSION — DISKTEST ERROR — INCOMPLETE'):
            self.assertIn(expected, evidence)
        self.assertIn('\x1b[1;35m', stream.getvalue())

    def test_colorless_and_color_renderings_have_identical_text(self):
        outputs = []
        with mock.patch.dict(os.environ, {'COLUMNS': '80', 'LINES': '50'}):
            for color in ('always', 'never'):
                ui, stream = self.ui(color)
                ui.section('Test result')
                ui.field('Serial', 'LONG-ID-' * 12, role='strong')
                ui.say('Resolved an optional diagnostic incompatibility', 'RECOVERY')
                ui.operation(5, 'OFF', 'Extended internal self-test')
                ui.verdict('DISKTEST ERROR — INCOMPLETE', 'warning')
                outputs.append(SGR.sub('', stream.getvalue()))
        self.assertEqual(*outputs)

    def test_long_styled_fields_wrap_by_visible_cells_and_preserve_identifier(self):
        value = 'Serial-界-ABCD' * 9
        for width in (20, 40, 80, 120, 160):
            with self.subTest(width=width), mock.patch.dict(os.environ, {'COLUMNS': str(width)}):
                ui, stream = self.ui()
                ui.field('Identity', value, role='strong')
                lines = SGR.sub('', stream.getvalue()).splitlines()
                self.assertEqual(len(lines), 1)  # identifiers stay copyable in the permanent transcript
                joined = ''.join(''.join(lines).split())
                self.assertIn(value, joined)

    def test_explicit_role_does_not_infer_verdict_from_device_strings(self):
        ui, stream = self.ui()
        ui.field('Model', 'FAILED-0-PASS-1', role='strong')
        self.assertNotIn('\x1b[1;31m', stream.getvalue())
        self.assertNotIn('\x1b[1;32m', stream.getvalue())
        ui.verdict('STOPPED UNSAFE', 'danger')
        self.assertIn('\x1b[1;31mFINAL CONCLUSION', stream.getvalue())

    def test_narrow_wrapped_messages_use_space_for_evidence_not_large_indent(self):
        with mock.patch.dict(os.environ, {'COLUMNS': '40'}):
            ui, stream = self.ui()
            stream.isatty = lambda: True  # exercise terminal adaptation, not redirected lines
            ui.field('Evidence', 'Every completed range remains visible and attributed to the selected drive.', role='strong')
            lines = SGR.sub('', stream.getvalue()).splitlines()
            self.assertTrue(all(text_formatting.display_cells(line) <= 40 for line in lines))
            self.assertGreaterEqual(len(lines), 2)
            self.assertTrue(lines[1].startswith('  '))
            self.assertLessEqual(len(lines[1]) - len(lines[1].lstrip()), 12)
            stream.seek(0); stream.truncate()
            ui.say('A required result is missing; the drive remains on hold until the evidence is collected.', 'WARN')
            lines = SGR.sub('', stream.getvalue()).splitlines()
            self.assertTrue(all(text_formatting.display_cells(line) <= 40 for line in lines))
            self.assertTrue(lines[1].startswith('  '))
            self.assertLessEqual(len(lines[1]) - len(lines[1].lstrip()), 12)

    def test_device_control_sequences_cannot_inject_styles(self):
        ui, stream = self.ui()
        ui.field('Model', 'A\x1b[2J\x1b[32mFAKE PASS', role='strong')
        text = stream.getvalue()
        self.assertNotIn('\x1b[2J', text)
        self.assertNotIn('\x1b[32m', text)
        self.assertIn('FAKE PASS', text)

    def test_plan_emphasizes_erasure_and_identity_without_claiming_success(self):
        device = simulation.simulated_device('sata-hdd')
        config = models.Config()
        policy = plan_model.derive_policy(device, config)
        ui, stream = self.ui()
        operator_review.print_plan(device, config, policy, plan_model.build_plan(device, config, policy), ui)
        out = stream.getvalue()
        self.assertIn('\x1b[1;31mErases existing partitions and data', out)
        self.assertIn('\x1b[1m', out)
        self.assertIn('Required evidence; missing required checks prevent PASS.', SGR.sub('', out))
        self.assertNotIn('\x1b[1;32m', out)

    def test_quiet_inspection_records_unstyled_evidence_without_screen_noise(self):
        log = MemoryLog()
        ui, stream = self.ui(log=log)
        with ui.inspection():
            ui.text('Observed geometry', role='strong')
            ui.field('Logical bytes', 8192, role='strong')
            ui.say('Core evidence recovered', 'RECOVERY')
        self.assertEqual(stream.getvalue(), '')
        self.assertTrue(all(category == 'debug' and '\x1b' not in text for category, text in log.rows))


class SemanticPTYTests(unittest.TestCase):
    def test_no_color_and_dumb_preserve_explicit_status_words(self):
        for environment in ({'TERM': 'xterm-256color', 'NO_COLOR': '1'}, {'TERM': 'dumb'}):
            with self.subTest(environment=environment), mock.patch.dict(os.environ, environment, clear=True):
                terminal = Terminal(40, 25)
                try:
                    ui = terminal_ui.UI('auto', terminal.stream)
                    ui.verdict('DISKTEST ERROR — INCOMPLETE', 'warning')
                    out = terminal.read()
                    self.assertNotIn('\x1b', out)
                    self.assertIn('DISKTEST ERROR — INCOMPLETE', ' '.join(out.split()))
                finally:
                    terminal.close()

    def test_resize_recovers_styling_without_clearing_previous_output(self):
        with mock.patch.dict(os.environ, {'TERM': 'xterm-256color'}, clear=True):
            terminal = Terminal(40, 25)
            try:
                ui = terminal_ui.UI('auto', terminal.stream)
                ui.field('Serial', 'AUDITED-IDENTITY', role='strong')
                terminal.resize(120, 50)
                ui.say('Verified range complete', 'PASS')
                out = terminal.read()
                self.assertIn('AUDITED-IDENTITY', out)
                self.assertIn('\x1b[1;32mVerified range complete', out)
                self.assertNotIn('\x1b[2J', out)
                self.assertEqual(ui.width, 120)
            finally:
                terminal.close()

    def test_actual_synthetic_cli_emits_semantic_styling_and_complete_conclusion(self):
        master, slave = os.openpty()
        fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack('HHHH', 50, 80, 0, 0))
        env = dict(os.environ, TERM='xterm-256color', PYTHONIOENCODING='utf-8')
        env.pop('NO_COLOR', None)
        argv = [sys.executable, str(ROOT / 'disktest.py'), '--simulate', 'sata-hdd',
                '--job-checked', '--allow-destructive', '--yes', '--no-log']
        process = subprocess.Popen(argv, stdin=slave, stdout=slave, stderr=slave, env=env, start_new_session=True)
        os.close(slave)
        output = bytearray()
        try:
            deadline = time.monotonic() + 20
            while time.monotonic() < deadline:
                if not select.select([master], [], [], .1)[0]:
                    continue
                try:
                    chunk = os.read(master, 65536)
                except OSError as exc:
                    if exc.errno == errno.EIO:
                        break
                    raise
                if not chunk:
                    break
                output.extend(chunk)
            self.assertEqual(process.wait(timeout=2), 0)
        finally:
            os.close(master)
            if process.poll() is None:
                process.kill(); process.wait(timeout=5)
        text = bytes(output).decode('utf-8')
        self.assertIn('\x1b[1;31mErases existing partitions', text)
        self.assertIn('Required tests completed', text)
        self.assertIn('Why:', text)
        self.assertIn('Next:', text)
        self.assertIn('\x1b[1;32mPASS — Required tests completed', text)
        self.assertIn('Every required check in this procedure completed successfully (clean).', text)
        self.assertIn('Full readback: not selected; a zero write does not prove readback', text)
        self.assertNotIn('Traceback', text)


if __name__ == '__main__':
    unittest.main()
