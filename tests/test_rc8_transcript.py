"""RC8 semantic human/native projection; no physical drive operations."""
import base64
import io
import json
import re
import tempfile
from pathlib import Path
import unittest
from unittest import mock

from disktest_core import command_contracts, events, journal, terminal_ui, transcript


class NativeProjectionTests(unittest.TestCase):
    def setUp(self):
        self.rows = []
        self.stream = events.EventStream(self.rows.append, session_id='rc8-fixture')

    def execute(self, argv, stdout=b'', stderr=b'', status=0, display=True, announce=True,
                flags=None, capture_limit=transcript.HUMAN_STREAM_LIMIT, chunks=7, purpose='', simulated=True):
        """Publish native-shaped observations; never launch the named command."""
        key = 'fixture-%d' % (self.stream.sequence + 1)
        mode, effect = command_contracts.command_transcript_policy(argv, display, announce)
        self.stream.start_command(key, argv, simulated=simulated, normal_visibility=mode, presentation_purpose=purpose,
              presentation_effect=effect, presentation_capture_limit=capture_limit)
        for name, content in (('stdout', stdout), ('stderr', stderr)):
            for offset in range(0, len(content), chunks):
                self.stream.native_bytes(key, name, content[offset:offset+chunks])
            self.stream.close_stream(key, name, complete=True)
        self.stream.finish_command(key, {'status': status, 'simulated': simulated, 'actor_state': 'terminated',
                                        **(flags or {})})
        return key

    def view(self, level):
        live = ''.join(events.render_event(event, level) for event in self.rows)
        replay = ''.join(events.project_events((event.as_dict() for event in self.rows), level))
        self.assertEqual(live, replay)
        return live

    def test_concise_keeps_process_and_result_not_attempt_echo(self):
        self.stream.emit('stage.start', {'index': 1, 'total': 2, 'title': 'Read surface'})
        self.stream.emit('message', {'text': 'Read 50% complete\n'}, category='progress')
        self.stream.emit('stage.terminal', {'attempted': True, 'status': 'COMPLETE',
                                          'key': 'read', 'title': 'Read surface', 'elapsed': 1.0}, 'debug')
        self.execute(['sg_readcap', '/dev/synthetic'], b'Device size: 4096 bytes\n')
        self.stream.emit('message', {'text': 'Result: verified fixture\n'})
        concise = self.view('concise')
        for value in ('Step 1 of 2 - Read surface', 'Read 50% complete', 'OK  Read surface', 'Result: verified fixture'):
            self.assertIn(value, concise)
        self.assertNotIn('  $ ', concise)
        self.assertIn('  $ sg_readcap', self.view('normal'))
        self.assertIn('Device size: 4096 bytes', self.view('normal'))

    def test_optional_capability_failure_hidden_but_unsafe_and_material_failures_visible(self):
        self.execute(['sg_logs', '--all', '/dev/synthetic'], stderr=b'Unsupported page\n', status=1,
                     flags={'failure_causes': ['capability']})
        self.execute(['wipefs', '--all', '/dev/synthetic'], stderr=b'Could not remove synthetic signature\n', status=1,
                     flags={'failure_causes': ['command'], 'stop_details': {'z_reason': 'example', 'a_observation': 'uncertain'}})
        self.execute(['sg_readcap', '--long', '--readonly', '/dev/synthetic'],
                     stderr=b'Input/output error\n', status=1, flags={'failure_causes': ['path-or-media']})
        normal = self.view('normal')
        self.assertNotIn('sg_logs --all', normal)
        self.assertNotIn('Unsupported page', normal)
        for fragment in ('wipefs --all', 'Changes on-disk metadata', 'Could not remove synthetic signature',
                         'sg_readcap --long', 'Input/output error', 'Exit status: 1'):
            self.assertIn(fragment, normal)
        verbose = self.view('verbose')
        self.assertIn('sg_logs --all', verbose)
        self.assertIn('Unsupported page', verbose)
        self.assertNotRegex(verbose, r'\{"[^"]+"\s*:')
        self.assertNotIn('stop_details', verbose)
        self.assertIn('a observation: uncertain', verbose)

    def test_normal_never_shortens_failed_mutation_that_fits_capture(self):
        rows = ['native failure context %d' % index for index in range(35)]
        self.execute(['wipefs', '--all', '/dev/synthetic'], stderr=('\n'.join(rows)+'\n').encode(), status=2)
        normal = self.view('normal')
        self.assertTrue(all(row in normal for row in rows))
        self.assertNotIn('omitted; see Verbose', normal)

    def test_smart_native_report_and_health_bits_not_host_poll_noise(self):
        obj = {'smartctl': {'output': ['SMART overall-health self-assessment test result: FAILED!',
                                      'Current Temperature: 53 Celsius'],
                            'messages': [{'string': 'A specific native diagnostic'}]},
               'smart_status': {'passed': False}, 'temperature': {'current': 53}}
        output = json.dumps(obj).encode()
        self.execute(['smartctl', '--json=o', '-x', '/dev/synthetic'], output, status=8,
                     display=False, announce=False)
        self.execute(['smartctl', '--json=o', '-x', '/dev/poll'], output, status=0,
                     display=False, announce=False)
        normal = self.view('normal')
        self.assertIn('SMART overall-health self-assessment test result: FAILED!', normal)
        self.assertIn('53 C', normal)
        self.assertIn('Current Temperature: 53 Celsius', self.view('verbose'))
        self.assertIn('A specific native diagnostic', normal)
        self.assertNotIn('/dev/poll', normal)
        self.assertIn('/dev/poll', self.view('verbose'))
        self.assertNotIn('"smart_status"', self.view('verbose'))
        self.assertIn('command.output', self.view('debug'))

    def test_structured_inventory_and_unknown_native_document(self):
        doc = {'blockdevices': [{'name': '/dev/synthA', 'size': 512, 'serial': None, 'children': [
              {'name': '/dev/synthA1', 'size': 128, 'ro': True}]},
              {'name': '/dev/synthB', 'size': 4096, 'ro': False}]}
        self.execute(['lsblk', '--json'], json.dumps(doc).encode(), display=False)
        self.execute(['fixture', '--json'], b'{"truncated":', status=1)
        visible = self.view('verbose')
        self.assertIn('blockdevices 1: name: /dev/synthA; size: 512; serial: not reported', visible)
        self.assertIn('blockdevices 1 / children 1: name: /dev/synthA1; size: 128; ro: yes', visible)
        self.assertIn('blockdevices 2: name: /dev/synthB; size: 4096; ro: no', visible)
        self.assertIn('Structured response is malformed or incomplete', visible)
        self.assertNotIn('{"truncated":', visible)
        self.assertNotIn('blockdevices', self.view('normal'))
        self.assertFalse(self.stream._projection.active)

    def test_native_fio_framed_samples_and_final_exact_job_fields(self):
        argv = [
            'fio', '--name=fixture', '--filename=/dev/synthetic', '--rw=read', '--readonly',
            '--thread=1', '--size=4096', '--output-format=json']
        early = {'jobs': [{'jobname': 'fixture', 'error': 0, 'read': {'io_bytes': 512},
                            'write': {'io_bytes': 0}}]}
        final = {'jobs': [{'jobname': 'fixture', 'error': 0, 'read': {'io_bytes': 4096, 'total_ios': 8},
                            'write': {'io_bytes': 0}}]}
        self.execute(argv, (json.dumps(early)+'\n'+json.dumps(final)+'\n').encode(), chunks=5)
        normal = self.view('normal')
        self.assertIn('4,096 bytes', normal)
        self.assertNotIn('512 bytes', normal)
        self.assertNotIn('status sample', normal)
        verbose = self.view('verbose')
        self.assertIn('fio status sample (not completion)', verbose)
        self.assertIn('512 bytes', verbose)
        self.assertIn('io bytes: 4096', verbose)
        self.assertNotRegex(verbose, r'\{"[^"]+"\s*:')

    def test_dd_completion_native_lines_and_bounded_human_capture(self):
        argv = ['dd', 'if=/dev/synthetic', 'of=/dev/null', 'count=1024', 'iflag=count_bytes', 'status=progress']
        self.execute(argv, stderr=b'512 bytes copied, 0.1 s, 5 kB/s\r1+0 records in\n1+0 records out\n1024 bytes copied, 0.2 s, 5 kB/s\n')
        normal = self.view('normal')
        self.assertIn('1+0 records in', normal)
        self.assertIn('1+0 records out', normal)
        self.assertIn('1024 bytes copied, 0.2 s, 5 kB/s', normal)
        self.assertNotIn('512 bytes copied', normal)
        self.assertIn('512 bytes copied, 0.1 s, 5 kB/s', self.view('verbose'))
        self.execute(['fixture', '--json'], b'{'+b'a'*96+b'last line\n', capture_limit=24)
        self.assertIn('earlier stdout bytes outside the human capture bound', self.view('verbose'))

    def test_chunked_unicode_and_binary_debug_exactness(self):
        body = 'Temperature: 32°C\nNative line two\n'.encode()
        self.execute(['sg_readcap', '/dev/synthetic'], body, chunks=1)
        self.assertIn('Temperature: 32°C', self.view('normal'))
        self.assertEqual(self.view('verbose').count('Native line two'), 1)
        raw = b'line\n\x1b[31m\x00\xff'
        key = self.execute(['fixture'], raw, chunks=2)
        self.assertNotIn('\x1b', self.view('verbose'))
        self.assertIn('Non-text stdout', self.view('verbose'))
        debug = [json.loads(line) for line in self.view('debug').splitlines()]
        reconstructed = b''.join(base64.b64decode(row['payload']['data']) for row in debug
                                if row['command_id'] == key and row['kind'] == 'command.output')
        self.assertEqual(reconstructed, raw)

    def test_nonstarted_mutation_does_not_look_successful(self):
        self.execute(['wipefs', '--all', '/dev/synthetic'], status=125, flags={
              'skipped': True, 'actor_state': 'not-launched', 'stop_kind': 'prelaunch-refusal'})
        normal = self.view('normal')
        self.assertIn('wipefs --all', normal)
        self.assertIn('not launched', normal)
        self.assertIn('prelaunch refusal', normal)
        self.assertNotIn('PASS', normal)

    def test_native_human_capture_failure_cannot_discard_raw_debug_bytes(self):
        mode, effect = command_contracts.command_transcript_policy(['wipefs', '--all', '/dev/synthetic'])
        self.stream.start_command('fixture', ['wipefs', '--all', '/dev/synthetic'],
                                  normal_visibility=mode, presentation_effect=effect)
        with mock.patch.object(self.stream._projection.active['fixture'].capture, 'feed',
                               side_effect=ValueError('display-only failure')):
            self.stream.native_bytes('fixture', 'stderr', b'original bytes')
        self.stream.finish_command('fixture', {'status': 1, 'actor_state': 'terminated'})
        live = self.view('normal')
        self.assertIn('Human native view unavailable', live)
        self.assertIn('Exit status: 1', live)
        raw = next(row.as_dict()['payload'] for row in self.rows if row.as_dict()['kind'] == 'command.output')
        self.assertEqual(base64.b64decode(raw['data']), b'original bytes')
        self.assertTrue(raw['human_capture_failed'])
        self.assertFalse(self.stream._projection.active)

    def test_verbose_live_native_lines_are_not_replayed_again_at_exit(self):
        start = self.stream.start_command('fixture', ['fixture'], simulated=True)
        self.stream.native_bytes('fixture', 'stdout', b'WORKER_READY 123\n')
        row = self.rows[-1]
        self.assertIn('WORKER_READY 123', events.render_event(row, 'verbose'))
        self.assertEqual(events.render_event(row, 'normal'), '')
        self.stream.native_bytes('fixture', 'stdout', b'WORKER_DONE 123\n')
        self.stream.close_stream('fixture', 'stdout')
        self.stream.finish_command('fixture', {'status': 0, 'simulated': True})
        verbose = self.view('verbose')
        for line in ('WORKER_READY 123', 'WORKER_DONE 123'):
            self.assertEqual(verbose.count(line), 1)

    def test_split_json_array_is_not_mistaken_for_live_native_text(self):
        self.execute(['fixture'], b'[   {"first":1}, {"second":2}]\n', chunks=1)
        verbose = self.view('verbose')
        self.assertIn('Record 1: first: 1', verbose)
        self.assertIn('Record 2: second: 2', verbose)
        self.assertNotIn('{"first":', verbose)

    def test_colored_terminal_and_plain_file_share_the_words(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = journal.EvidenceLog(level='normal', isolated=False)
            out = io.StringIO()
            ui = terminal_ui.UI('always', out, output='normal', log=log, progress='plain')
            path = Path(tmp) / 'activity.log'
            log.open(path, lambda fd, info: True)
            ui.event('stage.start', {'index': 1, 'total': 1, 'title': 'Synthetic stage'})
            ui.events.start_command('fixture', ['fixture', 'literal argument'], simulated=True, normal_visibility='live')
            ui.events.native_bytes('fixture', 'stdout', b'one native line\n')
            ui.events.close_stream('fixture', 'stdout')
            ui.events.finish_command('fixture', {'status': 0, 'simulated': True})
            ui.event('stage.terminal', {'attempted': True, 'status': 'COMPLETE', 'key': 'read',
                                      'title': 'Synthetic stage', 'elapsed': 0.1}, 'debug')
            log.close()
            shown = out.getvalue()
            self.assertIn('\x1b[90m  $ ', shown)
            self.assertIn('\x1b[1;36m', shown)
            self.assertIn('\x1b[1;32m', shown)
            self.assertEqual(re.sub(r'\x1b\[[0-9;]*m', '', shown), path.read_text())


if __name__ == '__main__':
    unittest.main()
