"""RC10 T10-34/35/42 operator controls; synthetic-only PTY and events."""
import io
import re
import unittest
from unittest import mock

from disktest_core import events, terminal_ui, text_formatting, transcript
from runner_fixtures import fixture_runner
from test_ui_09 import QuestionPTY


class RC10TerminalTests(unittest.TestCase):
    def session(self, script, **kwargs):
        child = QuestionPTY(self, script, **kwargs)
        self.addCleanup(child.close)
        return child

    def test_keyboard_focus_has_individual_sgr_span_and_deliberate_enter(self):
        child = self.session(
            'ui.color_mode="always"\n'
            'print("CHOSEN",ui.question("Pick fixture","no",("yes","no")),flush=True)')
        child.wait('> No [n] <')
        self.assertIn('\x1b[1m> No [n] <\x1b[0m', child.text)
        self.assertNotIn('\x1b[1mYes [y]\x1b[0m', child.text)
        child.send('\t')
        child.wait('> Yes [y] <')
        self.assertIn('\x1b[1m> Yes [y] <\x1b[0m', child.text)
        self.assertNotIn('CHOSEN', child.text)
        child.send('\r')
        child.wait('CHOSEN yes')
        child.wait('RESTORED True')

    def test_live_progress_uses_cells_only_when_terminal_supports_them(self):
        for term, encoding, expected in (
                ('xterm-256color', 'utf-8', True), ('xterm-256color', 'ascii', False),
                ('dumb', 'utf-8', False)):
            with self.subTest(term=term, encoding=encoding):
                child = self.session(
                    'sys.stdout.reconfigure(encoding=%r)\n'
                    'ui.transfer(2048,4096,1.0,force=True)\n'
                    'ui.finish_progress()' % encoding, term=term, width=80)
                child.wait('RESTORED True')
                self.assertEqual(bool(re.search('[█░]', child.text)), expected, child.text)
                self.assertIn('50.0%', child.text)
                self.assertNotIn('PASS', child.text)
                if term == 'dumb':
                    self.assertNotIn('\x1b[', child.text)

    def test_pause_normal_contains_compact_coverage_and_reason_from_cached_state(self):
        out = io.StringIO()
        runner = fixture_runner(terminal_ui.UI('never', out, output='normal'))
        runner.target_label = 'Synthetic test disk'
        runner.operation_label = 'Full read'
        runner.status_context = lambda: {
            'stage': 'Full read', 'reason': 'Investigating a reported medium error',
            'next_action': 'Check suspect window', 'confirmed_bytes': 4096,
            'total_bytes': 8192, 'holes_bytes': 4096, 'incident_id': 'I-example',
            'round': 2, 'round_limit': 10, 'remaining_seconds': 450}
        runner._pause_display('kernel-blocked', elapsed=5.0, controls=False)
        output = out.getvalue()
        for fact in ('Synthetic test disk', 'Full read', 'kernel-blocked',
                     'Investigating a reported medium error', '4 KiB', '8 KiB',
                     'I-example', '2/10', 'Check suspect window'):
            self.assertIn(fact, output)
        self.assertNotIn('Native worker: none', output)
        self.assertIn('ownership retained', output)
        self.assertNotIn('Procedure paused', output)

    def test_canonical_projection_keeps_every_incident_transition_and_no_ansi(self):
        out = io.StringIO()
        ui = terminal_ui.UI('always', out, output='normal', progress='plain')
        rows = []
        ui.events.add_sink(rows.append)
        ui.event('incident.transition', {'id': 'I-one', 'state': 'diagnosing',
            'reason': 'Read failed', 'range_start': 0, 'range_bytes': 4096})
        ui.event('incident.transition', {'id': 'I-two', 'state': 'diagnosing',
            'reason': 'Read failed', 'range_start': 4096, 'range_bytes': 4096})
        ui.event('incident.transition', {'id': 'I-one', 'state': 'recovered',
            'reason': 'Stable verification; continue'})
        live = re.sub(r'\x1b\[[\d;]*m', '', out.getvalue())
        replay = ''.join(events.project_events((event.as_dict() for event in rows), 'normal'))
        self.assertEqual(live, replay)
        self.assertIn('I-one', live)
        self.assertIn('I-two', live)
        self.assertIn('Stable verification; continue', live)
        self.assertNotIn('\x1b', replay)
        debug = ''.join(events.render_event(event, 'debug') for event in rows)
        self.assertEqual(debug.count('incident.transition'), 3)

    def test_range_invalidation_removes_current_progress_credit(self):
        stream = events.EventStream(session_id='rc10-progress')
        stream.bind_target('synthetic-target')
        stream.emit('stage.start', {'key': 'read', 'index': 1, 'total': 1,
            'title': 'Full read', 'surface_total': 8192, 'surface_logical': 512})
        stream.emit('coverage.accepted', {'step': 'read', 'kind': 'read',
            'range_start': 0, 'range_bytes': 8192})
        stream.emit('coverage.invalidated', {'step': 'read', 'kind': 'read',
            'range_start': 4096, 'range_bytes': 4096})
        terminal = stream.emit('stage.terminal', {'key': 'read', 'status': 'HOLD',
            'title': 'Full read', 'attempted': True, 'elapsed': 1.0})
        body = events.render_event(terminal, 'normal')
        self.assertIn('4 KiB / 8 KiB confirmed (50.00%)', body)
        self.assertNotIn('100.00%', body)

    def test_plain_keyboard_focus_remains_visible(self):
        child = self.session(
            'print("CHOSEN",ui.question("Pick fixture","no",("yes","no")),flush=True)')
        child.wait('> No [n] <')
        child.send('\t')
        child.wait('> Yes [y] <')
        self.assertNotIn('CHOSEN', child.text)
        self.assertNotRegex(child.text, r'\x1b\[[\d;]*m')
        child.send('\r')
        child.wait('CHOSEN yes')
        child.wait('RESTORED True')

    def test_wide_combining_cell_count_controls(self):
        self.assertEqual(text_formatting.display_cells('A界e\u0301'), 4)
        self.assertEqual(text_formatting.clip_cells('A界e\u0301', 4), 'A界e\u0301')
        self.assertEqual(text_formatting.clip_cells('A界e\u0301', 2), 'A')
