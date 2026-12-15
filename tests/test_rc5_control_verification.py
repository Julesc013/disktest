"""Mutation checks for the capture verifier, using explicitly synthetic records.

These temporary protocol fixtures are not executed captures or qualification
receipts. They let each cross-file consistency rule fail independently without
requiring Pillow, a renderer, native tools, Git, or any storage device.
"""
import base64
import copy
import hashlib
import json
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import textwrap
import unittest
from unittest import mock
import zlib


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import source_metadata
import verify_control_rc5 as verifier
import verify_release08


def encoded(value):
    return (json.dumps(value, sort_keys=True) + '\n').encode('utf-8')


from support.frames import fixture_png


def fixture_frame(role, kind, pid, columns):
    """Synthetic protocol text for verifier tests, never a captured UI artifact."""
    if role in ('running', 'stalled'):
        content = [
            ('Host write' if kind == 'dd_direct' else 'Host read') +
                '; reported bytes await command completion and coverage/persistence validation.',
            '4096/8388608 B reported; result pending; no increase 16.0s; ETA unknown']
    else:
        content = ['DISPOSABLE FIXTURE; no disk device',
            'Native worker: PID %s / group %s; same-session' % (pid, pid),
            'Freshness: last native output 16.0s ago; no byte increase for 16.0s active time',
            'Deadline: 13.0s active time remaining; confirmed pauses excluded',
            'Recording: debug; writer PID 777; acknowledged event 3, synchronized event 1',
            'Arrows/Tab: focus | Enter: select | Esc: No',
            'Yes [y] | > No [n] <', 'Resume this run [No]:']
        if role in ('paused', 'quit'):
            content.extend(['Worker state: paused. Userspace suspended; queued I/O may still complete.',
                'Suspending userspace does not cancel queued I/O or prove persistence.',
                'Task states: T=1',
                '4096/8388608 B reported; paused; ownership retained; no increase 16.0s'])
            if role == 'quit':
                content.extend(['No returns to Resume; no work restarts.', 'Quit this run? [No]:'])
        else:
            content.extend(['State: waiting', 'Boundary-only disposable Python worker',
                'No completed byte count reported; ETA unknown.',
                'This command finishes at its safe boundary; no next command starts while this menu is open.',
                'Task states: S=1'])
            if role == 'refreshed':
                content.append('Control remains open; refreshing observed status.')
    lines = [line for text in content for line in textwrap.wrap(text, columns)]
    return ('\n'.join(lines) + '\n').encode('utf-8')


class ControlGalleryVerificationTests(unittest.TestCase):
    def setUp(self):
        # These legacy fixtures mutate the six original actual native-control
        # protocol cases. The added CLI/modelled actor cases have their own
        # independent protocol tests; production verification requires both.
        extra = mock.patch.object(verifier, 'EXTRA_CASES', {})
        extra.start()
        self.addCleanup(extra.stop)
        plain = mock.patch.object(verifier, 'PLAIN_CASES', {})
        plain.start()
        self.addCleanup(plain.stop)
        self.temporary = tempfile.TemporaryDirectory(prefix='disktest-control-verifier-unit-')
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name) / 'source'
        self.reset_fixture()

    def reset_fixture(self, version=verifier.VERSION):
        if self.root.exists():
            shutil.rmtree(self.root)
        self.root.mkdir()
        files = {'run.py': '# synthetic launcher; never execute\n',
                 'source/disktest/__init__.py': '',
                 'source/disktest/version.py': 'VERSION = ' + repr(version) + '\n',
                 'source/disktest/engine.py': 'raise RuntimeError("fixture must not execute")\n'}
        files.update({name: 'raise RuntimeError("generator fixture must not execute")\n'
                      for name in verifier.INPUTS})
        for name, content in files.items():
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding='utf-8')
        self.gallery = self.root / verifier.DIRECTORY
        self.gallery.mkdir(parents=True)
        cases = [self.make_case(name, spec, index + 1)
                 for index, (name, spec) in enumerate(verifier.CASES.items())]
        index = b'<!doctype html><title>Verifier unit fixture, not an actual capture</title>\n'
        (self.gallery / 'index.html').write_bytes(index)
        self.manifest = {'schema_version': 1, **source_metadata.runtime_binding(self.root),
            'program_version': version, 'complete_declared_cases': True,
            'hardware_qualified': False,
            'scope': 'Supplementary native-control gallery; not all registered screens',
            'generator_inputs': {name: verifier.sha256((self.root / name).read_bytes()) for name in verifier.INPUTS},
            'gnu_dd': {'path': '/usr/bin/dd', 'version': 'dd (coreutils) 9.7', 'sha256': '1' * 64},
            'fio': {'used': False}, 'cases': cases, 'summary': {'sessions': 6, 'images': 14},
            'gallery': {'file': 'index.html', 'sha256': verifier.sha256(index)}}
        self.save()

    def make_case(self, name, spec, identity):
        kind, columns, frames = spec
        pid, command_id, session = identity + 100, 'C-unit-%s' % identity, '%032x' % identity
        prefix = '/tmp/disktest-unit-%s' % identity
        command = (['/usr/bin/dd', 'if=/dev/zero', 'of=' + prefix + '/native.img', 'bs=1',
                    'count=8388608', 'iflag=count_bytes', 'conv=fdatasync,nocreat', 'status=progress']
                   if kind == 'dd_direct' else [prefix + '/dd', 'if=' + prefix + '/slow-input', 'of=/dev/null',
                    'bs=64K', 'count=8388608', 'iflag=fullblock,count_bytes', 'status=progress']
                   if kind == 'dd_read_stall' else ['/usr/bin/python3', prefix + '/worker.py'])
        interrupted = kind == 'dd_read_stall'
        result = {'argv': command, 'returncode': -2 if interrupted else 0,
                  'stdout': 'WORKER_READY %s\nWORKER_DONE %s\n' % (pid, pid) if kind == 'boundary' else '',
                  'stderr': '' if kind == 'boundary' else '\r4096 bytes copied\n' +
                      ('8388608 bytes copied\n' if kind == 'dd_direct' else ''),
                  'elapsed': 20.0, 'interrupted': interrupted, 'timed_out': False, 'truncated': False,
                  'pause_seconds': 0.0 if kind == 'boundary' else .2, 'skipped': False,
                  'pause_requested': True, 'process_model': 'same-session', 'actor_state': 'terminated',
                  'cleanup_causes': [], 'stop_kind': 'operator-interruption' if interrupted else '',
                  'provenance': {'command_id': command_id, 'requested_argv': command, 'simulated': False}}
        events = []
        def event(kind, payload):
            sequence = len(events) + 1
            events.append({'kind': kind, 'payload': payload, 'schema': 1, 'session': session,
                'sequence': sequence, 'event_id': session + ':' + str(sequence),
                'monotonic_seconds': sequence * .1,
                'command_id': command_id if kind.startswith('command.') else ''})
        event('journal.open', {'level': 'debug'})
        event('command.start', {'argv': command, 'simulated': False})
        for stream in ('stdout', 'stderr'):
            raw = result[stream].encode('utf-8')
            if raw:
                event('command.output', {'stream': stream, 'encoding': 'base64', 'offset': 0,
                                        'bytes': len(raw), 'data': base64.b64encode(raw).decode('ascii')})
        status = {'command_id': command_id, 'pid': pid, 'pgid': pid, 'process_model': 'same-session',
                  'state': 'waiting' if kind == 'boundary' else 'running',
                  'control_open': kind == 'boundary', 'stop_pending': False, 'output_observed': True,
                  'wall_seconds': 17.0, 'active_seconds': 17.0, 'output_age_seconds': 16.0,
                  'no_increase_active_seconds': None if kind == 'boundary' else 16.0,
                  'deadline_remaining_seconds': 13.0, 'coverage_validated': False,
                  'hardware_quiescence_established': False, 'observed_task_states': {'S': 1},
                  'reported_bytes': None if kind == 'boundary' else 4096,
                  'expected_bytes': None if kind == 'boundary' else verifier.CAPACITY}
        event('command.status', copy.deepcopy(status))
        status.update(control_open=True, state='waiting' if kind == 'boundary' else 'paused',
                      observed_task_states={'S' if kind == 'boundary' else 'T': 1})
        event('command.status', copy.deepcopy(status))
        for stream in ('stdout', 'stderr'):
            raw = result[stream].encode('utf-8')
            event('command.stream_close', {'stream': stream, 'bytes': len(raw),
                                          'sha256': verifier.sha256(raw), 'observed_eof': True})
        terminal = {'status': result['returncode'], 'capture_truncated': result['truncated'],
                    'paused_seconds': result['pause_seconds'], 'elapsed_seconds': result['elapsed'],
                    'simulated': False}
        terminal.update({key: result[key] for key in ('interrupted', 'timed_out', 'skipped',
                        'actor_state', 'cleanup_causes', 'process_model', 'stop_kind')})
        event('command.terminal', terminal)
        event('journal.close', {'level': 'debug', 'last_written_sequence': len(events)})
        raw = b'UNIT VERIFICATION FIXTURE; NOT AN EXECUTED CAPTURE\r\n'
        offsets = []
        for frame in frames:
            raw += fixture_frame(frame, kind, pid, columns).replace(b'\n', b'\r\n')
            offsets.append(len(raw))
        raw += b'FINAL_RESULT ' + encoded(result).replace(b'\n', b'\r\n')
        files = []
        for suffix, data in (('.ansi.txt', raw), ('.txt', b'Unit fixture transcript\nFINAL_RESULT ' + encoded(result)),
                             ('.result.json', encoded(result)),
                             ('.events.jsonl', b''.join(encoded(event) for event in events))):
            path = self.gallery / (name + suffix)
            path.write_bytes(data)
            files.append({'file': path.name, 'bytes': len(data), 'sha256': verifier.sha256(data)})
        images = []
        for frame, offset in zip(frames, offsets):
            filename = name + '-' + frame + '.png'
            viewport = name + '-' + frame + '.viewport.txt'
            png = fixture_png(columns)
            text = fixture_frame(frame, kind, pid, columns)
            text += b'\n' * (40 - len(text.splitlines()))
            (self.gallery / filename).write_bytes(png)
            (self.gallery / viewport).write_bytes(text)
            images.append({'file': filename, 'bytes': len(png), 'sha256': verifier.sha256(png),
                'viewport': viewport, 'viewport_sha256': verifier.sha256(text), 'columns': columns,
                'rows': 40, 'source_end_byte': offset, 'source_sha256': verifier.sha256(raw),
                'pixel_width': columns, 'pixel_height': 40})
        evidence = None if kind == 'boundary' else {'bytes': verifier.CAPACITY,
            'sha256': verifier.FILE_HASHES[kind], 'regular_file': True, 'physical_hardware_qualified': False}
        if interrupted:
            evidence['unchanged_source_for_paced_stream'] = True
        return {'name': name, 'kind': kind, 'columns': columns, 'rows': 40, 'command': command,
                'files': files, 'images': images, 'status_observations': 2, 'file_evidence': evidence,
                'returncode': result['returncode'], 'interrupted': interrupted, 'actor_state': 'terminated',
                'producer_delay_seconds': 17 if interrupted else 0,
                'fixture_scope': 'Actual Runner and journal; no full Execution admission or hardware qualification'}

    def save(self):
        (self.gallery / 'control-manifest.json').write_bytes(encoded(self.manifest))

    def verify(self, version=verifier.VERSION):
        self.save()
        return verifier.verify_control_gallery(self.root, version)

    def case(self, kind='dd_direct'):
        return next(case for case in self.manifest['cases'] if case['kind'] == kind)

    def rewrite(self, name, raw):
        (self.gallery / name).write_bytes(raw)
        for case in self.manifest['cases']:
            for row in case['files'] + case['images']:
                if row['file'] == name:
                    row.update(bytes=len(raw), sha256=verifier.sha256(raw))
                if row.get('viewport') == name:
                    row['viewport_sha256'] = verifier.sha256(raw)
            if name == case['name'] + '.ansi.txt':
                for row in case['images']:
                    row['source_sha256'] = verifier.sha256(raw)

    def events(self, case):
        return [json.loads(line) for line in (self.gallery / (case['name'] + '.events.jsonl')).read_text().splitlines()]

    def rewrite_events(self, case, events):
        self.rewrite(case['name'] + '.events.jsonl', b''.join(encoded(event) for event in events))

    def test_complete_controlled_fixture_and_historical_scope(self):
        result = self.verify()
        self.assertTrue(result['current_runtime_bound'])
        self.assertEqual((result['sessions'], result['images']), (6, 14))
        self.assertFalse(result['physical_hardware_qualified'])
        (self.root / 'source/disktest/version.py').write_text('VERSION = "0.8.5"\n')
        (self.root / 'tests/test_runner_07.py').write_text('different future generator\n')
        with mock.patch.object(verifier, 'runtime_binding', side_effect=AssertionError('Historical source must not be rebound')):
            result = self.verify('0.8.5')
        self.assertFalse(result['current_runtime_bound'])
        self.assertIn('historical RC5', result['scope'])
        self.assertIn('not evidence of the current runtime', result['scope'])
        (self.gallery / self.case()['files'][0]['file']).write_bytes(b'corrupted historical capture')
        with self.assertRaisesRegex(verifier.ControlCaptureError, 'hash/size'):
            self.verify('0.8.5')

    def test_expanded_releases_require_gallery_but_earlier_versions_do_not_invent_one(self):
        for version in (verifier.VERSION, '0.9.0-rc.6', '0.9.0', '1.0.0'):
            with self.subTest(version=version):
                self.reset_fixture(version)
                shutil.rmtree(self.gallery)
                with self.assertRaisesRegex(verifier.ControlCaptureError, 'requires'):
                    verifier.verify_control_gallery(self.root, version)
        (self.root / 'source/disktest/version.py').write_text('VERSION = "0.9.0-rc.4"\n')
        self.assertIsNone(verifier.verify_control_gallery(self.root, '0.9.0-rc.4'))

    def test_rc6_and_successors_require_matching_version_runtime_and_generator(self):
        for version in ('0.9.0-rc.6', '0.9.0', '1.0.0'):
            with self.subTest(version=version):
                self.reset_fixture(version)
                result = self.verify(version)
                self.assertTrue(result['current_runtime_bound'])
                self.assertEqual(result['captured_version'], version)
                self.manifest['program_version'] = verifier.VERSION
                with self.assertRaisesRegex(verifier.ControlCaptureError, 'version'):
                    self.verify(version)
                self.manifest['program_version'] = version
                (self.root / 'source/disktest/engine.py').write_text('raise RuntimeError("changed fixture")\n')
                with self.assertRaisesRegex(verifier.ControlCaptureError, 'runtime'):
                    self.verify(version)
                self.reset_fixture(version)
                (self.root / 'tools/capture_control_rc5.py').write_text('changed generator\n')
                with self.assertRaisesRegex(verifier.ControlCaptureError, 'generator'):
                    self.verify(version)

    def test_requested_older_version_cannot_skip_current_source_gate(self):
        self.reset_fixture('0.9.0-rc.6')
        shutil.rmtree(self.gallery)
        with self.assertRaisesRegex(verifier.ControlCaptureError, 'authored runtime'):
            verifier.verify_control_gallery(self.root, '0.9.0-rc.4')

    def test_current_runtime_change_addition_and_incomplete_generator_binding_reject(self):
        for change in ('runtime-change', 'runtime-addition', 'generator-change', 'generator-omission', 'generator-output-cycle'):
            with self.subTest(change=change):
                self.reset_fixture()
                if change == 'runtime-change':
                    (self.root / 'source/disktest/engine.py').write_text('changed\n')
                elif change == 'runtime-addition':
                    (self.root / 'source/disktest/extra.py').write_text('extra\n')
                elif change == 'generator-change':
                    (self.root / 'tools/capture_control_rc5.py').write_text('changed\n')
                elif change == 'generator-omission':
                    self.manifest['generator_inputs'].pop('tests/test_runner_07.py')
                else:
                    self.manifest['generator_inputs'][str(verifier.DIRECTORY / 'control-manifest.json')] = '0' * 64
                with self.assertRaisesRegex(verifier.ControlCaptureError, 'runtime|generator'):
                    self.verify()

    def test_manifest_scope_version_case_completeness_and_internal_digest_reject(self):
        for change in (lambda m: m.update(program_version='1.0.0'),
                       lambda m: m.update(hardware_qualified=True),
                       lambda m: m.update(complete_declared_cases=False),
                       lambda m: m.update(runtime_tree_sha256='0' * 64),
                       lambda m: m['cases'].pop(),
                       lambda m: m['cases'].__setitem__(1, copy.deepcopy(m['cases'][0])),
                       lambda m: m['summary'].update(images=13)):
            self.reset_fixture()
            change(self.manifest)
            with self.assertRaises(verifier.ControlCaptureError):
                self.verify()

    def test_unlisted_corrupt_linked_and_traversing_artifacts_reject(self):
        for change in ('extra', 'corrupt', 'link', 'escape'):
            with self.subTest(change=change):
                self.reset_fixture()
                row = self.case()['files'][0]
                path = self.gallery / row['file']
                if change == 'extra':
                    (self.gallery / 'unlisted.txt').write_text('extra')
                elif change == 'corrupt':
                    path.write_text('changed')
                elif change == 'link':
                    outside = self.root / 'outside.txt'
                    outside.write_bytes(path.read_bytes())
                    path.unlink()
                    path.symlink_to(outside)
                else:
                    self.manifest['gallery']['file'] = '../outside.txt'
                with self.assertRaises(verifier.ControlCaptureError):
                    self.verify()

    def test_rehashed_raw_result_cannot_disagree_with_retained_json(self):
        case = self.case()
        name = case['name'] + '.ansi.txt'
        raw = (self.gallery / name).read_bytes().replace(b'"returncode": 0', b'"returncode": 1')
        self.rewrite(name, raw)
        with self.assertRaisesRegex(verifier.ControlCaptureError, 'Raw PTY final result'):
            self.verify()

    def test_rehashed_printable_transcript_cannot_drop_or_change_final_result(self):
        case = self.case()
        name = case['name'] + '.txt'
        raw = (self.gallery / name).read_bytes().replace(b'"returncode": 0', b'"returncode": 1')
        self.rewrite(name, raw)
        with self.assertRaisesRegex(verifier.ControlCaptureError, 'Printable transcript final result'):
            self.verify()

    def test_rehashed_partial_duplicate_or_reordered_journal_rejects(self):
        for change in ('partial', 'duplicate-json', 'missing-event', 'mixed-session'):
            with self.subTest(change=change):
                self.reset_fixture()
                case = self.case()
                rows = self.events(case)
                raw = b''.join(encoded(row) for row in rows)
                if change == 'partial':
                    raw = raw[:-1]
                elif change == 'duplicate-json':
                    raw = raw.replace(b'"schema": 1', b'"schema": 1, "schema": 1', 1)
                elif change == 'missing-event':
                    raw = b''.join(encoded(row) for row in rows[:3] + rows[4:])
                else:
                    rows[3]['session'] = 'f' * 32
                    raw = b''.join(encoded(row) for row in rows)
                self.rewrite(case['name'] + '.events.jsonl', raw)
                with self.assertRaises(verifier.ControlCaptureError):
                    self.verify()

    def test_false_pause_census_and_worker_replacement_reject_after_rehash(self):
        for change in ({'observed_task_states': None}, {'observed_task_states': {}},
                       {'observed_task_states': {'D': 1}}, {'observed_task_states': {'T': True}},
                       {'pid': 999, 'pgid': 999}, {'pgid': True}):
            with self.subTest(change=change):
                self.reset_fixture()
                case = self.case()
                rows = self.events(case)
                next(row['payload'] for row in rows if row['kind'] == 'command.status' and
                     row['payload']['state'] == 'paused').update(change)
                self.rewrite_events(case, rows)
                with self.assertRaisesRegex(verifier.ControlCaptureError, 'census|custody|worker'):
                    self.verify()

    def test_native_stream_base64_offsets_eof_and_terminal_agreement_reject(self):
        for change in ('base64', 'offset', 'eof', 'terminal'):
            with self.subTest(change=change):
                self.reset_fixture()
                case = self.case()
                rows = self.events(case)
                if change in ('base64', 'offset'):
                    payload = next(row['payload'] for row in rows if row['kind'] == 'command.output')
                    payload.update({'data': 'not-base64!'} if change == 'base64' else {'offset': 1})
                elif change == 'eof':
                    next(row['payload'] for row in rows if row['kind'] == 'command.stream_close')['observed_eof'] = False
                else:
                    next(row['payload'] for row in rows if row['kind'] == 'command.terminal')['status'] = 1
                self.rewrite_events(case, rows)
                with self.assertRaisesRegex(verifier.ControlCaptureError, 'base64|offset|EOF|terminal'):
                    self.verify()

    def test_progress_needs_native_counts_and_stall_age_and_never_claims_coverage(self):
        for change in ('invented-count', 'short-gap', 'coverage', 'quiescence'):
            with self.subTest(change=change):
                self.reset_fixture()
                case = self.case('dd_read_stall')
                rows = self.events(case)
                for row in rows:
                    if row['kind'] == 'command.status':
                        payload = row['payload']
                        if change == 'invented-count':
                            payload['reported_bytes'] = 2048
                        elif change == 'short-gap':
                            payload['no_increase_active_seconds'] = 1.0
                        else:
                            payload['coverage_validated' if change == 'coverage' else 'hardware_quiescence_established'] = True
                self.rewrite_events(case, rows)
                with self.assertRaisesRegex(verifier.ControlCaptureError, 'byte report|no-increase|coverage/quiescence'):
                    self.verify()

    def test_boundary_cannot_be_relabeled_paused_or_claim_native_file_work(self):
        case = self.case('boundary')
        rows = self.events(case)
        next(row['payload'] for row in rows if row['kind'] == 'command.status').update(
            state='paused', observed_task_states={'T': 1})
        self.rewrite_events(case, rows)
        with self.assertRaisesRegex(verifier.ControlCaptureError, 'Continuing boundary'):
            self.verify()
        self.reset_fixture()
        self.case('boundary')['file_evidence'] = {'bytes': 4096}
        with self.assertRaisesRegex(verifier.ControlCaptureError, 'Boundary capture claims'):
            self.verify()

    def test_file_digest_regular_file_and_no_hardware_claim_are_required(self):
        for change in ({'sha256': '0' * 64}, {'regular_file': False},
                       {'physical_hardware_qualified': True}, {'unchanged_source_for_paced_stream': False}):
            with self.subTest(change=change):
                self.reset_fixture()
                self.case('dd_read_stall')['file_evidence'].update(change)
                with self.assertRaisesRegex(verifier.ControlCaptureError, 'disposable-file outcome'):
                    self.verify()

    def test_frame_offsets_png_dimensions_and_viewport_bounds_are_independent(self):
        for change in ('offset', 'order', 'png', 'viewport'):
            with self.subTest(change=change):
                self.reset_fixture()
                case = self.case()
                frame = case['images'][0]
                if change == 'offset':
                    frame['source_end_byte'] = 1000000
                elif change == 'order':
                    case['images'][1]['source_end_byte'] = frame['source_end_byte']
                elif change == 'png':
                    raw = bytearray((self.gallery / frame['file']).read_bytes())
                    raw[16:20] = struct.pack('!I', 1)
                    self.rewrite(frame['file'], bytes(raw))
                else:
                    self.rewrite(frame['viewport'], b'x' * 81 + b'\n' * 40)
                with self.assertRaisesRegex(verifier.ControlCaptureError, 'viewport|PNG'):
                    self.verify()

    def test_rehashed_blank_wrong_frame_or_wrong_worker_viewports_reject(self):
        for change in ('blank', 'wrong-frame', 'wrong-worker', 'wrong-refresh'):
            with self.subTest(change=change):
                self.reset_fixture()
                case = self.case('boundary' if change == 'wrong-refresh' else 'dd_direct')
                frame = case['images'][1 if change == 'wrong-refresh' else 0]
                if change == 'blank':
                    text = b'\n' * 40
                elif change == 'wrong-frame':
                    text = (self.gallery / case['images'][1]['viewport']).read_bytes()
                elif change == 'wrong-refresh':
                    text = (self.gallery / case['images'][0]['viewport']).read_bytes()
                else:
                    frame = case['images'][1]
                    text = (self.gallery / frame['viewport']).read_bytes().replace(b'PID 101 / group 101', b'PID 999 / group 999')
                self.rewrite(frame['viewport'], text)
                with self.assertRaisesRegex(verifier.ControlCaptureError, 'semantic witnesses|different control decision'):
                    self.verify()

    def test_initial_continuing_frame_requires_the_observed_task_count(self):
        case = self.case('boundary')
        frame = case['images'][0]
        view = (self.gallery / frame['viewport']).read_bytes()
        self.assertIn(b'Task states: S=1', view)
        self.rewrite(frame['viewport'], view.replace(b'Task states: S=1', b'Task states: S=2'))
        with self.assertRaisesRegex(verifier.ControlCaptureError, 'continuing-task census'):
            self.verify()

    def test_plausible_viewport_requires_its_witness_in_the_exact_raw_prefix(self):
        case = self.case()
        case['images'][1]['source_end_byte'] = case['images'][0]['source_end_byte'] + 1
        with self.assertRaisesRegex(verifier.ControlCaptureError, 'semantic witnesses'):
            self.verify()

    def test_unexpected_nested_containers_have_controlled_rejection(self):
        for change in (lambda m: m.update(cases={}),
                       lambda m: m.update(gallery=None),
                       lambda m: m.update(gnu_dd=[]),
                       lambda m: m.update(generator_inputs=[]),
                       lambda m: m['cases'][0].update(name={}),
                       lambda m: m['cases'][0].update(files=[]),
                       lambda m: m['cases'][0]['images'][0].update(file=[])):
            self.reset_fixture()
            change(self.manifest)
            with self.assertRaises(verifier.ControlCaptureError):
                self.verify()

    def test_json_and_file_reads_are_bounded_and_nonfinite_values_reject(self):
        for raw in (b'{"value":NaN}', b'{"value":1e999}', b'[' * 66 + b'0' + b']' * 66):
            with self.subTest(raw=raw[:30]), self.assertRaises(verifier.ControlCaptureError):
                verifier.parse_json(raw)
        path = self.gallery / 'index.html'
        with path.open('wb') as stream:
            stream.truncate(verifier.MAX_ARTIFACT + 1)
        with self.assertRaisesRegex(verifier.ControlCaptureError, 'bound'):
            self.verify()

    def test_release_verifier_calls_the_separate_control_gate(self):
        for name in ('README.md', 'examples/disktest/policy.example.json', 'examples/disktest/preferences.example.json',
                     'docs/ARCHITECTURE.md', 'docs/WORKSHOP_PROCEDURE.md', 'docs/SETTINGS_AND_POLICY.md',
                     'docs/DIAGNOSTICS_AND_LIMITS.md', 'docs/RECOVERY.md',
                     'docs/RELEASE_' + verifier.VERSION + '.md', 'tests/run_suite_08.py'):
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text('Unit verification fixture\n')
        with mock.patch.object(verify_release08, 'runtime_metadata', return_value=(verifier.VERSION, [])), \
                mock.patch.object(verify_release08, 'verify_startup_captures'), \
                mock.patch.object(verify_release08, 'verify_control_gallery', side_effect=verifier.ControlCaptureError('sentinel gate')) as gate:
            with self.assertRaisesRegex(verifier.ControlCaptureError, 'sentinel gate'):
                verify_release08.verify(self.root)
        gate.assert_called_once_with(self.root, verifier.VERSION)

    def test_verifier_import_needs_no_site_packages_runtime_or_capture_code(self):
        code = ('import sys;sys.path.insert(0,%r);import verify_control_rc5;'
                'assert not any(name.startswith(("PIL","disktest.","capture_control_rc5","test_runner")) '
                'for name in sys.modules)' % str(ROOT / 'tools'))
        result = subprocess.run([sys.executable, '-I', '-S', '-B', '-c', code],
                                capture_output=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == '__main__':
    unittest.main()
