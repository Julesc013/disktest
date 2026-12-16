"""RC10 T10-34/35/42 operator controls; synthetic-only PTY and events."""
import fcntl
import io
import json
import pathlib
import struct
import tempfile
import termios
import re
import unittest
from unittest import mock

from disktest import events, journal, terminal_ui, text_formatting, transcript
from runner_fixtures import fixture_runner
from support.question_pty import QuestionPTY
from support.worker_pty import PtySession
from generate_previews_06 import replay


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
            'round': 2, 'round_limit': 10, 'remaining_seconds': 450,
            'correction_start': 4096, 'correction_bytes': 4096}
        runner._pause_display('kernel-blocked', elapsed=5.0, controls=False)
        output = out.getvalue()
        for fact in ('Synthetic test disk', 'Full read', 'kernel-blocked',
                     'Investigating a reported medium error', '4 KiB', '8 KiB',
                     'I-example', '2/10', 'Check suspect window'):
            self.assertIn(fact, output)
        self.assertIn('Recorded correction scope: parent bytes 4096 through 8191 inclusive', ' '.join(output.split()))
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

    def test_exact_correction_scope_is_not_the_investigation_window_in_any_human_projection(self):
        payload = {'id': 'I-one', 'state': 'correcting', 'reason': 'Exact verified nomination',
                   'range_start': 0, 'range_bytes': 16384, 'correction_start': 4096, 'correction_bytes': 4096}
        stream = events.EventStream(session_id='rc10-corrective-range')
        event = stream.emit('incident.transition', payload)
        for level in ('concise', 'normal', 'verbose'):
            with self.subTest(level=level):
                rendered = events.render_event(event, level)
                self.assertIn('Investigation range (not write authority): 0', rendered)
                self.assertIn('Authorized zero-write range: parent bytes 4096 through 8191 inclusive (4096 bytes)', rendered)
                self.assertIn('write not yet verified', rendered)
                self.assertNotIn('\x1b', rendered)
        malformed = stream.emit('incident.transition', dict(payload, correction_start=16384))
        self.assertNotIn('Authorized zero-write range', events.render_event(malformed, 'normal'))
        self.assertIn('Correction range unavailable or inconsistent', events.render_event(malformed, 'normal'))

    def test_range_invalidation_removes_current_progress_credit(self):
        stream = events.EventStream(session_id='rc10-progress')
        stream.bind_target('synthetic-target')
        stream.emit('stage.start', {'key': 'read', 'index': 1, 'total': 1,
            'title': 'Full read', 'surface_total': 8192, 'surface_logical': 512})
        stream.emit('coverage.accepted', {'step': 'read', 'kind': 'read',
            'range_start': 0, 'range_bytes': 8192})
        stream.emit('coverage.invalidated', {'step': 'read', 'kind': 'read',
            'range_start': 4096, 'range_bytes': 4096})
        terminal = stream.emit('stage.terminal', {'key': 'read', 'status': 'DISKTEST ERROR',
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



    def test_focus_sgr_visible_cells_follow_resize_and_keep_wide_combining_label(self):
        script = ('ui.color_mode="always"\n'
                  'from disktest.terminal_ui import UIAction\n'
                  'actions=(UIAction("yes","Confirm 界e\\u0301", "y"),UIAction("no","Keep checking", "n"))\n'
                  'print("CHOSEN",ui.question("Review","no",("yes","no"),actions=actions),flush=True)')
        for width in (40, 60, 80, 100, 120, 160, 200):
            with self.subTest(width=width):
                child = self.session(script, width=width)
                child.wait('> Keep checking [n] <')
                screen = replay(child.buffer, width, 24)
                row = next(row for row in screen.lines if "> Keep checking [n] <" in "".join(c[0] for c in row))
                text = "".join(c[0] for c in row)
                # Independent cell oracle: focus text must be bold; adjacent
                # unselected label and separator must remain ordinary.
                first = text.index('> Keep checking')
                last = first + len('> Keep checking [n] <')
                # A wide glyph has an empty filler cell and combining
                # characters share their base cell. Count textual offsets
                # independently before checking cell style.
                offset = 0
                for cell in row:
                    if not cell[0]:
                        continue
                    if first <= offset < last:
                        self.assertTrue(cell[3], cell)
                    elif offset < first:
                        self.assertFalse(cell[3], cell)
                    offset += len(cell[0])
                # On resize history can remain, but the new focus strip must
                # be re-rendered before Enter commits the decision.
                updated = 60 if width != 60 else 100
                fcntl.ioctl(child.fd, termios.TIOCSWINSZ, struct.pack('HHHH', 24, updated, 0, 0))
                child.send('\t')
                child.wait('> Confirm')
                self.assertNotIn('CHOSEN', child.text)
                child.send('\r')
                child.wait('CHOSEN yes')

    def test_real_autonomous_pause_details_preserve_default_and_custody(self):
        child = PtySession(self, point=True, color='never', columns=100, rows=40,
            setup=("r.ui.output='normal'\n"
                   "r.status_context=lambda: dict(reason='Checking firmware activity',"
                   "incident_id='I-synthetic',round=2,round_limit=10,"
                   "next_action='Review fresh activity at current boundary',"
                   "confirmed_bytes=4096,total_bytes=8192,holes_bytes=4096)"))
        self.addCleanup(child.close)
        child.wait("Resume this run [Yes]:")
        self.assertIn('╭', child.text)
        self.assertIn('Checking firmware activity', child.text)
        self.assertIn('Firmware activity continues.', child.text)
        self.assertNotIn('Attempt: none', child.text)
        child.answer('details')
        child.wait('Resume this run [Yes]:', after='Control details')
        self.assertIn('Attempt: none at this control boundary', child.text)
        self.assertNotIn('POINT_RESULT', child.text)
        child.interrupt()
        child.wait('Resume this run [Yes]:', after='Control remains open; refreshing observed status.')
        self.assertNotIn('POINT_RESULT', child.text)
        child.answer('yes')
        child.wait('POINT_RESULT')

    def test_control_panel_ascii_and_narrow_viewport_fallback_keep_facts(self):
        for term, encoding, width, framed in (
                ('xterm-256color', 'utf-8', 100, True),
                ('xterm-256color', 'ascii', 100, False),
                ('xterm-256color', 'utf-8', 40, False),
                ('dumb', 'utf-8', 100, False)):
            with self.subTest(term=term, encoding=encoding, width=width):
                child = self.session(
                    'sys.stdout.reconfigure(encoding=%r)\n'
                    'from disktest.command_runner import Runner\n'
                    'r=Runner(ui);r.status_context=lambda: dict(reason="Investigating a synthetic region fault",next_action="Review pending evidence",confirmed_bytes=4096,total_bytes=8192,holes_bytes=4096)\n'
                    'r._pause_display("kernel-blocked",controls=False)' % encoding, term=term, width=width)
                child.wait('RESTORED True')
                self.assertEqual('╭' in child.text, framed)
                self.assertIn('kernel-blocked', child.text)
                self.assertIn('synthetic region fault', ' '.join(child.text.split()))
                self.assertIn('4 KiB / 8 KiB confirmed', ' '.join(child.text.split()))
                self.assertNotIn('Procedure paused', child.text)

    def test_all_twenty_five_sink_pairs_both_histories_with_incident_and_raw_debug(self):
        for history in events.LOG_HISTORY_MODES:
            for display in events.DISPLAY_LEVELS:
                for file_level in events.LOG_LEVELS:
                    with self.subTest(history=history, display=display, file_level=file_level), tempfile.TemporaryDirectory() as tmp:
                        log = journal.EvidenceLog(level=file_level, isolated=False, history=history)
                        path = pathlib.Path(tmp) / 'operator.log'
                        ui = terminal_ui.UI('never', io.StringIO(), output=display, log=log, progress='plain')
                        captured = []
                        ui.events.add_sink(captured.append)
                        if file_level != 'none':
                            log.open(path, lambda _fd, _info: True)
                        ui.event('incident.transition', {'id':'I-one','state':'diagnosing','reason':'Read failed',
                            'range_start':0,'range_bytes':4096,'causes':['medium error', 'path unknown']})
                        ui.event('incident.transition', {'id':'I-two','state':'diagnosing','reason':'Read failed',
                            'range_start':4096,'range_bytes':4096})
                        runner = fixture_runner(ui)
                        runner.status_context = lambda: dict(reason='Checking incident', next_action='Resume only under same authority',
                            confirmed_bytes=4096, total_bytes=8192, holes_bytes=4096)
                        runner._pause_display('kernel-blocked', controls=False)
                        ui.events.start_command('fixture', ['probe','synthetic'], simulated=True, normal_visibility='report')
                        ui.events.native_bytes('fixture', 'stderr', b'Escaped native \x1b[31m\n')
                        ui.events.finish_command('fixture', {'status':1,'actor_state':'terminated','simulated':True})
                        ui.result('DISKTEST ERROR - incomplete coverage','Unresolved range','Review evidence',verdict='DISKTEST ERROR')
                        log.close()
                        records = [e.as_dict() for e in captured]
                        self.assertEqual(ui.stream.getvalue(), ''.join(events.project_events(records, display)))
                        if file_level == 'none':
                            self.assertFalse(path.exists())
                        else:
                            contents = path.read_text()
                            self.assertEqual(contents, ''.join(events.project_events(records, file_level, history)))
                            self.assertNotIn('\x1b', contents)
                            if file_level == 'debug':
                                import base64
                                native = [json.loads(row)['payload'] for row in contents.splitlines()
                                        if json.loads(row)['kind'] == 'command.output']
                                self.assertEqual(b''.join(base64.b64decode(row['data']) for row in native), b'Escaped native \x1b[31m\n')
                            else:
                                for fact in ('I-one','I-two','DISKTEST ERROR - incomplete coverage','4 KiB / 8 KiB confirmed'):
                                    self.assertIn(fact, contents)
                                self.assertEqual(contents.count('Result\n'), 1)
