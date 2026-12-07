"""Verify retained RC5 control captures without rendering, importing or running them.

The RC5 gallery is required and source-bound for RC5. Later versions may retain
it as historical RC5 evidence; successful archival checks never claim that it
captures the later runtime. Paths and commands in the records are data only.
Frame checks bind semantic witnesses in the viewport and raw prefix; they do
not re-execute the terminal renderer or establish pixel/text equivalence.
"""
import base64
import binascii
import hashlib
import json
import math
from pathlib import Path, PurePosixPath
import re
import stat

from source_metadata import runtime_binding, runtime_binding_from_hashes


VERSION = '0.9.0-rc.5'
DIRECTORY = Path('docs/0.9.0/rc5/control-gallery')
CAPACITY = 8 * 1024 * 1024
MAX_ARTIFACT = 8 * 1024 * 1024
INPUTS = frozenset(('tools/capture_control_rc5.py', 'tests/test_runner_07.py',
    'tests/runtime_fixture.py', 'tests/runner_fixtures.py',
    'tests/generate_previews_07.py', 'tests/generate_previews_06.py',
    'tests/generate_mock_buffers.py', 'tools/source_metadata.py'))
CASES = {name + '-%sx40' % columns: (kind, columns, frames)
         for name, kind, frames in (
             ('native-dd', 'dd_direct', ('running', 'paused')),
             ('native-stalled-dd', 'dd_read_stall', ('stalled', 'paused', 'quit')),
             ('continuing-boundary', 'boundary', ('continuing', 'refreshed')))
         for columns in (80, 100)}
FILE_HASHES = {
    'dd_direct': '2daeb1f36095b44b318410b3f4e8b5d989dcc7bb023d1426c492dab0a3053e74',
    'dd_read_stall': 'e474a45740e5efac02e9f7e0626b3f86111b293f8363e477786dfad64e98df3b',
}


class ControlCaptureError(ValueError):
    pass


def require(value, message):
    if not value:
        raise ControlCaptureError(message)


def integer(value, minimum=0):
    return type(value) is int and value >= minimum


def number(value):
    return type(value) in (int, float) and math.isfinite(value) and value >= 0


def sha256(raw):
    return hashlib.sha256(raw).hexdigest()


def hash_value(value):
    return isinstance(value, str) and re.fullmatch(r'[0-9a-f]{64}', value) is not None


def relative_path(value):
    require(isinstance(value, str) and value and '\\' not in value and
            all(character.isprintable() for character in value), 'Unsafe control capture path')
    path = PurePosixPath(value)
    require(not path.is_absolute() and path.as_posix() == value and
            not {'.', '..'}.intersection(path.parts), 'Unsafe control capture path')
    return path


def ordinary_path(root, name):
    relative = relative_path(name)
    path = root
    for component in relative.parts:
        path = path / component
        require(not path.is_symlink(), 'Linked control capture path: ' + name)
    return path


def read_file(path, limit=MAX_ARTIFACT):
    require(path.is_file() and not path.is_symlink() and stat.S_ISREG(path.stat().st_mode),
            'Missing or nonregular control capture file: ' + str(path))
    require(0 < path.stat().st_size <= limit, 'Control capture file exceeds its bound: ' + str(path))
    with path.open('rb') as stream:
        raw = stream.read(limit + 1)
    require(0 < len(raw) <= limit, 'Control capture file changed beyond its bound: ' + str(path))
    return raw


def parse_json(raw):
    def pairs(items):
        result = {}
        for key, value in items:
            require(key not in result, 'Duplicate control capture JSON key: ' + key)
            result[key] = value
        return result
    def constant(value):
        raise ControlCaptureError('Nonfinite control capture JSON value: ' + value)
    try:
        value = json.loads(raw.decode('utf-8'), object_pairs_hook=pairs, parse_constant=constant)
        pending = [(value, 0)]
        while pending:
            item, depth = pending.pop()
            require(depth <= 64, 'Control capture JSON nesting exceeds its bound')
            if isinstance(item, dict):
                pending.extend((child, depth + 1) for child in item.values())
            elif isinstance(item, list):
                pending.extend((child, depth + 1) for child in item)
            elif type(item) is float:
                require(math.isfinite(item), 'Nonfinite control capture JSON value')
        return value
    except (UnicodeError, ValueError, RecursionError) as error:
        raise ControlCaptureError('Invalid control capture JSON: ' + str(error)) from error


def verify_events(raw, result, case):
    """Bind one observed worker, ordered native bytes and its terminal result."""
    require(raw.endswith(b'\n'), 'Control journal has a partial final event')
    rows = raw.splitlines()
    require(2 <= len(rows) <= 10000, 'Control journal event count exceeds its bound')
    events = [parse_json(line) for line in rows]
    require(all(isinstance(row, dict) and isinstance(row.get('payload'), dict) for row in events),
            'Malformed control journal event')
    session = events[0].get('session')
    require(isinstance(session, str) and re.fullmatch(r'[0-9a-f]{32}', session) is not None,
            'Malformed control journal session')
    previous = 0.0
    for index, row in enumerate(events, 1):
        require(type(row.get('sequence')) is int and row['sequence'] == index and
                type(row.get('schema')) is int and row['schema'] == 1 and
                row.get('session') == session and row.get('event_id') == session + ':' + str(index),
                'Control journal lost, duplicated or mixed events')
        observed = row.get('monotonic_seconds')
        require(number(observed) and observed >= previous, 'Control journal time is invalid or reversed')
        previous = observed
    require(events[0]['kind'] == 'journal.open' and events[-1]['kind'] == 'journal.close' and
            events[0]['payload'].get('level') == events[-1]['payload'].get('level') == 'debug' and
            events[-1]['payload'].get('last_written_sequence') == len(events) - 1,
            'Control journal lacks its complete debug opening/closing records')
    starts = [row for row in events if row.get('kind') == 'command.start']
    ends = [row for row in events if row.get('kind') == 'command.terminal']
    require(len(starts) == len(ends) == 1, 'Control capture must contain one command start and terminal result')
    start, end = starts[0], ends[0]
    command_id = start.get('command_id')
    require(isinstance(command_id, str) and command_id and
            start['payload'].get('argv') == case['command'] == result.get('argv') and
            start['payload'].get('simulated') is False and end.get('command_id') == command_id and
            result.get('provenance', {}).get('command_id') == command_id and
            result['provenance'].get('requested_argv') == case['command'] and
            result['provenance'].get('simulated') is False,
            'Control command provenance differs from its retained result')
    streams = {'stdout': bytearray(), 'stderr': bytearray()}
    closed, statuses, custody = set(), [], None
    for row in events:
        kind, payload = row.get('kind'), row['payload']
        require(isinstance(kind, str), 'Control journal event kind is malformed')
        if kind.startswith('command.'):
            require(row.get('command_id') == command_id and
                    start['sequence'] <= row['sequence'], 'Control journal changed command ownership')
        if kind == 'command.output':
            stream = payload.get('stream')
            require(stream in streams and stream not in closed and row['sequence'] < end['sequence'] and
                    payload.get('encoding') == 'base64' and integer(payload.get('offset')) and
                    payload['offset'] == len(streams[stream]), 'Control native stream offset/order is invalid')
            try:
                data = base64.b64decode(payload['data'], validate=True)
            except (ValueError, TypeError, KeyError, binascii.Error) as error:
                raise ControlCaptureError('Invalid base64 in control native stream') from error
            require(integer(payload.get('bytes')) and payload['bytes'] == len(data),
                    'Control native stream byte count is invalid')
            streams[stream].extend(data)
            require(len(streams[stream]) <= MAX_ARTIFACT, 'Control native stream exceeds its bound')
        elif kind == 'command.stream_close':
            stream = payload.get('stream')
            require(stream in streams and stream not in closed and row['sequence'] < end['sequence'] and
                    payload.get('observed_eof') is True and integer(payload.get('bytes')) and
                    payload['bytes'] == len(streams[stream]) and
                    payload.get('sha256') == sha256(streams[stream]), 'Control native stream lacks verified EOF')
            closed.add(stream)
        elif kind == 'command.status':
            require(row['sequence'] < end['sequence'] and payload.get('command_id') == command_id and
                    payload.get('coverage_validated') is False and
                    payload.get('hardware_quiescence_established') is False,
                    'Provisional control status claimed coverage/quiescence or changed ownership')
            observed = (payload.get('pid'), payload.get('pgid'), payload.get('process_model'))
            require(integer(observed[0], 1) and integer(observed[1], 1) and
                    observed[0] == observed[1] and observed[2] == 'same-session',
                    'Control status has invalid native custody')
            require(custody is None or observed == custody, 'Control status replaced its worker')
            custody = observed
            require(isinstance(payload.get('state'), str) and payload['state'] in
                    ('preparing', 'running', 'pause requested', 'paused', 'waiting', 'completed',
                     'kernel-blocked', 'skip requested', 'cancelling', 'stop pending') and
                    type(payload.get('control_open')) is bool and type(payload.get('stop_pending')) is bool and
                    type(payload.get('output_observed')) is bool and
                    all(number(payload.get(key)) for key in ('wall_seconds', 'active_seconds', 'output_age_seconds')) and
                    payload['active_seconds'] <= payload['wall_seconds'] + .001 and
                    (payload.get('deadline_remaining_seconds') is None or number(payload['deadline_remaining_seconds'])) and
                    (payload.get('no_increase_active_seconds') is None or number(payload['no_increase_active_seconds'])),
                    'Control status has invalid timing or observation flags')
            tasks = payload.get('observed_task_states')
            require(tasks is None or isinstance(tasks, dict) and all(
                isinstance(key, str) and len(key) == 1 and integer(count, 1) for key, count in tasks.items()),
                'Control task census is malformed')
            if payload.get('state') == 'paused':
                require(payload['control_open'] and tasks and set(tasks) <= {'T', 't'},
                        'Paused control status lacks an all-stopped task census')
            done, total = payload.get('reported_bytes'), payload.get('expected_bytes')
            if case['kind'] == 'boundary':
                require(done is None and total is None and payload.get('state') != 'paused',
                        'Continuing boundary capture claimed stopped work or byte coverage')
            else:
                require(type(total) is int and total == CAPACITY and
                        (done is None or integer(done) and done <= CAPACITY), 'Native control progress is malformed')
                if done is not None:
                    reported = {int(value) for value in re.findall(rb'(\d+) bytes\b', streams['stderr'])}
                    require(done in reported, 'Control progress has no preceding native byte report')
            statuses.append(payload)
    require(closed == set(streams), 'Control native streams did not both reach observed EOF')
    for name, data in streams.items():
        require(result.get(name) == bytes(data).decode('utf-8', 'replace'),
                'Retained result differs from native journal bytes: ' + name)
    terminal = end['payload']
    for recorded, field in (('status', 'returncode'), ('capture_truncated', 'truncated'),
                            ('paused_seconds', 'pause_seconds'), ('elapsed_seconds', 'elapsed'),
                            ('interrupted', 'interrupted'), ('timed_out', 'timed_out'),
                            ('skipped', 'skipped'), ('actor_state', 'actor_state'),
                            ('cleanup_causes', 'cleanup_causes'), ('process_model', 'process_model'),
                            ('stop_kind', 'stop_kind')):
        require(recorded in terminal and field in result and terminal[recorded] == result[field],
                'Control terminal event differs from the retained result: ' + field)
    require(terminal.get('simulated') is False and statuses and
            type(case.get('status_observations')) is int and case['status_observations'] == len(statuses),
            'Control capture status count or terminal provenance is invalid')
    if case['kind'] == 'boundary':
        require(any(item.get('control_open') and item.get('state') == 'waiting' for item in statuses),
                'Boundary capture lacks a continuing worker observation')
        require(result['stdout'] == 'WORKER_READY %s\nWORKER_DONE %s\n' % (custody[0], custody[0]),
                'Boundary capture did not finish the same observed worker')
    else:
        require(any(item.get('state') == 'paused' for item in statuses) and
                any(integer(item.get('reported_bytes'), 1) and item['reported_bytes'] < CAPACITY for item in statuses),
                'Native control capture lacks observed suspension and partial native progress')
        if case['kind'] == 'dd_read_stall':
            require(any(integer(item.get('reported_bytes'), 1) and item['reported_bytes'] < CAPACITY and
                        number(item.get('no_increase_active_seconds')) and item['no_increase_active_seconds'] >= 15
                        for item in statuses), 'Stalled control capture lacks the retained no-increase interval')
        else:
            counts = re.findall(rb'(\d+) bytes\b', streams['stderr'])
            require(counts and int(counts[-1]) == CAPACITY, 'Native write lacks its complete final byte report')
    return {'statuses': statuses, 'pid': custody[0], 'pgid': custody[1]}


def frame_witnesses(role, viewport, prefix, kind, observations):
    """Check declared screen semantics, not a replacement terminal emulator."""
    def normalized(raw):
        text = raw.decode('utf-8')
        return ' '.join(re.sub(r'\x1b\[[0-?]*[ -/]*[@-~]', '', text).split())
    visible, preceding = normalized(viewport), normalized(prefix)
    def witnesses(tokens):
        require(all(token in visible and token in preceding for token in tokens),
                'Control frame lacks its declared semantic witnesses: ' + role)
    if role in ('running', 'stalled'):
        witnesses(('Host write' if kind == 'dd_direct' else 'Host read',
                   'reported bytes await command completion', 'coverage/persistence validation.',
                   'B reported;', 'no increase', 'ETA unknown'))
        require(any(phrase in visible and phrase in preceding for phrase in
                    ('waiting for native result', 'result pending')),
                'Control progress does not show native-result settlement pending')
        require(all(token not in visible for token in ('Resume this run', 'Native worker:', 'Quit this run?')),
                'Control progress frame contains a different control decision')
        if role == 'stalled':
            ages = re.findall(r'no increase ([0-9]+\.[0-9]+)s', visible)
            require(any(float(age) >= 15 and 'no increase ' + age + 's' in preceding for age in ages),
                    'Stalled control frame does not show its retained no-increase interval')
    else:
        witnesses(('DISPOSABLE FIXTURE; no disk device',
                   'Native worker: PID %s / group %s; same-session' % (observations['pid'], observations['pgid']),
                   'Freshness: last native output', 'Deadline:', 'active time remaining; confirmed pauses excluded',
                   'Recording: debug; writer PID', 'acknowledged event', 'synchronized event',
                   'Arrows/Tab: focus | Enter: select | Esc: No', 'Yes [y] | > No [n] <',
                   'Resume this run [No]:'))
        if role in ('paused', 'quit'):
            witnesses(('Worker state: paused.', 'Userspace suspended; queued I/O may still complete.',
                       'Suspending userspace does not cancel queued I/O or prove persistence.'))
            censuses = ['Task states: ' + ', '.join('%s=%s' % item for item in
                        sorted(status['observed_task_states'].items()))
                        for status in observations['statuses'] if status.get('state') == 'paused']
            require(any(census in visible and census in preceding for census in censuses),
                    'Paused control frame does not show its observed stopped tasks')
            if role == 'quit':
                witnesses(('No returns to Resume; no work restarts.', 'Quit this run? [No]:'))
            else:
                require('Quit this run?' not in visible, 'Paused control frame shows the wrong decision')
        else:
            witnesses(('State: waiting', 'Boundary-only disposable Python worker',
                       'No completed byte count reported; ETA unknown.',
                       'This command finishes at its safe boundary; no next command starts while this menu is open.'))
            require(all(token not in visible for token in ('Worker state: paused', 'Still paused.', 'Task states: T=', 'Task states: t=')),
                    'Continuing control frame falsely claims stopped tasks')
            refresh = 'Control remains open; refreshing observed status.'
            if role == 'refreshed':
                witnesses((refresh,))
                censuses = ['Task states: ' + ', '.join('%s=%s' % item for item in
                            sorted(status['observed_task_states'].items()))
                            for status in observations['statuses'] if status.get('state') == 'waiting'
                            and status.get('observed_task_states')]
                require(any(census in visible and census in preceding for census in censuses),
                        'Refreshed boundary frame lacks its observed continuing-task census')
            else:
                require(refresh not in visible, 'Initial boundary frame shows the later refresh decision')
    if kind != 'boundary':
        counts = re.findall(r'(\d+)/8388608', visible)
        observed = {status['reported_bytes'] for status in observations['statuses']
                    if integer(status.get('reported_bytes'), 1) and status['reported_bytes'] < CAPACITY}
        require(any(int(count) in observed and count + '/8388608' in preceding for count in counts),
                'Control frame lacks a matching retained partial native count')


def verify_case(case, directory, artifact, dd_path):
    name = case.get('name')
    require(name in CASES, 'Unknown control capture case')
    kind, columns, frames = CASES[name]
    require(case.get('kind') == kind and type(case.get('columns')) is int and case['columns'] == columns and
            type(case.get('rows')) is int and case['rows'] == 40, 'Control capture case dimensions/kind differ')
    files = case.get('files')
    expected_files = {name + suffix for suffix in ('.ansi.txt', '.txt', '.result.json', '.events.jsonl')}
    require(isinstance(files, list) and len(files) == 4 and
            {row.get('file') for row in files if isinstance(row, dict)} == expected_files,
            'Control capture does not retain exactly its transcript, result and journal files')
    retained = {row['file']: artifact(row) for row in files}
    raw = retained[name + '.ansi.txt']
    result = parse_json(retained[name + '.result.json'])
    require(isinstance(result, dict), 'Malformed retained control result')
    records = re.findall(rb'(?:^|\r?\n)FINAL_RESULT (\{[^\r\n]*\})(?=\r?\n|$)', raw)
    require(len(records) == 1 and parse_json(records[0]) == result,
            'Raw PTY final result differs from the retained control result')
    printable = re.findall(rb'(?:^|\r?\n)FINAL_RESULT (\{[^\r\n]*\})(?=\r?\n|$)', retained[name + '.txt'])
    require(len(printable) == 1 and parse_json(printable[0]) == result,
            'Printable transcript final result differs from the retained control result')
    interrupted = kind == 'dd_read_stall'
    require(case.get('interrupted') is interrupted and result.get('interrupted') is interrupted and
            type(result.get('returncode')) is int and type(case.get('returncode')) is int and
            case['returncode'] == result['returncode'] and
            result['returncode'] in ((-2, -15, -9) if interrupted else (0,)) and
            case.get('actor_state') == result.get('actor_state') == 'terminated' and
            all(result.get(field) is False for field in ('timed_out', 'truncated', 'skipped')) and
            result.get('pause_requested') is True and result.get('cleanup_causes') == [] and
            result.get('process_model') == 'same-session' and
            result.get('stop_kind') == ('operator-interruption' if interrupted else '') and
            number(result.get('pause_seconds')) and
            (result['pause_seconds'] > 0 if kind != 'boundary' else result['pause_seconds'] == 0),
            'Control capture final outcome is not the expected settled result')
    command = case.get('command')
    require(isinstance(command, list) and all(isinstance(part, str) and part and
            all(character.isprintable() for character in part) for part in command),
            'Control command is malformed')
    for part in command:
        path_text = part.split('=', 1)[1] if part.startswith(('if=', 'of=')) else part
        if path_text.startswith('/'):
            require('..' not in PurePosixPath(path_text).parts, 'Control command contains a traversing fixture path')
    if kind == 'dd_direct':
        require(len(command) == 8 and command[0] == dd_path and command[1] == 'if=/dev/zero' and
                command[2].startswith('of=/') and PurePosixPath(command[2][3:]).name == 'native.img' and
                not command[2].startswith('of=/dev/') and
                command[3:] == ['bs=1', 'count=8388608', 'iflag=count_bytes', 'conv=fdatasync,nocreat', 'status=progress'],
                'Control write command is not the bounded disposable-file fixture')
    elif kind == 'dd_read_stall':
        require(len(command) == 7 and PurePosixPath(command[0]).is_absolute() and
                PurePosixPath(command[0]).name == 'dd' and
                command[1] == 'if=' + str(PurePosixPath(command[0]).parent / 'slow-input') and
                command[2:] == ['of=/dev/null', 'bs=64K', 'count=8388608', 'iflag=fullblock,count_bytes', 'status=progress'],
                'Control stalled-read command differs from the paced stream fixture')
    else:
        require(len(command) == 2 and all(PurePosixPath(part).is_absolute() for part in command) and
                PurePosixPath(command[1]).name == 'worker.py', 'Control boundary command differs from its fixture')
    evidence = case.get('file_evidence')
    if kind == 'boundary':
        require(evidence is None, 'Boundary capture claims native file qualification')
    else:
        require(isinstance(evidence, dict) and type(evidence.get('bytes')) is int and
                evidence['bytes'] == CAPACITY and evidence.get('sha256') == FILE_HASHES[kind] and
                evidence.get('regular_file') is True and evidence.get('physical_hardware_qualified') is False and
                (kind != 'dd_read_stall' or evidence.get('unchanged_source_for_paced_stream') is True),
                'Control disposable-file outcome differs or claims physical qualification')
    require(type(case.get('producer_delay_seconds')) is int and
            case['producer_delay_seconds'] == (17 if interrupted else 0) and
            case.get('fixture_scope') == 'Actual Runner and journal; no full Execution admission or hardware qualification',
            'Control capture fixture scope is invalid')
    observations = verify_events(retained[name + '.events.jsonl'], result, case)
    images = case.get('images')
    require(isinstance(images, list) and len(images) == len(frames) and
            {row.get('file') for row in images if isinstance(row, dict)} ==
            {name + '-' + frame + '.png' for frame in frames}, 'Control capture frame set is incomplete')
    previous_end = 0
    for frame, expected_frame in zip(images, frames):
        picture = artifact(frame)
        viewport_name = str(PurePosixPath(frame['file']).with_suffix('.viewport.txt'))
        require(frame.get('viewport') == viewport_name, 'Control viewport name differs from its frame')
        viewport = artifact({'file': viewport_name, 'sha256': frame.get('viewport_sha256')}, size_required=False)
        require(frame['file'] == name + '-' + expected_frame + '.png' and
                frame.get('source_sha256') == sha256(raw) and integer(frame.get('source_end_byte'), 1) and
                previous_end < frame['source_end_byte'] <= len(raw) and
                frame.get('columns') == columns and frame.get('rows') == 40,
                'Control viewport is not bound to its exact transcript and dimensions')
        previous_end = frame['source_end_byte']
        require(len(picture) >= 33 and picture[:16] == b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR' and
                integer(frame.get('pixel_width'), 1) and integer(frame.get('pixel_height'), 1) and
                int.from_bytes(picture[16:20], 'big') == frame['pixel_width'] and
                int.from_bytes(picture[20:24], 'big') == frame['pixel_height'],
                'Control PNG header/dimensions differ from its frame')
        try:
            lines = viewport.decode('utf-8').splitlines()
        except UnicodeError as error:
            raise ControlCaptureError('Control viewport is not UTF-8') from error
        require(len(lines) == 40 and all(len(line) <= columns and all(char.isprintable() for char in line)
                                       for line in lines), 'Control viewport exceeds its terminal dimensions')
        frame_witnesses(expected_frame, viewport, raw[:frame['source_end_byte']], kind, observations)


def _verify_control_gallery(root, version):
    """Return a scoped summary; never execute or open paths from command records."""
    root = Path(root).resolve()
    directory = ordinary_path(root, DIRECTORY.as_posix())
    if not directory.exists():
        require(version != VERSION, 'Current RC5 requires its supplemental control gallery')
        return None
    require(directory.is_dir(), 'Control gallery is not an ordinary directory')
    manifest = parse_json(read_file(directory / 'control-manifest.json', 1024 * 1024))
    require(isinstance(manifest, dict) and type(manifest.get('schema_version')) is int and
            manifest['schema_version'] == 1 and manifest.get('program_version') == VERSION and
            manifest.get('complete_declared_cases') is True and manifest.get('hardware_qualified') is False and
            manifest.get('scope') == 'Supplementary native-control gallery; not all registered screens',
            'Control manifest version, scope or completeness is invalid')
    hashes = manifest.get('runtime_source_hashes')
    require(isinstance(hashes, dict) and 1 <= len(hashes) <= 1024 and 'disktest.py' in hashes and
            all(hash_value(value) for value in hashes.values()), 'Control runtime hash catalog is malformed')
    for name in hashes:
        path = relative_path(name)
        require(name == 'disktest.py' or path.parts[0] == 'disktest_core',
                'Control runtime binding includes an unrelated source or capture output')
    expected = runtime_binding_from_hashes(hashes)
    require(type(manifest.get('runtime_source_schema')) is int and
            all(manifest.get(key) == value for key, value in expected.items()),
            'Control runtime binding has an invalid internal digest')
    inputs = manifest.get('generator_inputs')
    require(isinstance(inputs, dict) and set(inputs) == INPUTS and all(hash_value(value) for value in inputs.values()),
            'Control generator input set/hashes are incomplete')
    current = version == VERSION
    if current:
        require(expected == runtime_binding(root), 'Control capture does not bind the complete current runtime')
        for name, expected_hash in inputs.items():
            require(sha256(read_file(ordinary_path(root, name))) == expected_hash,
                    'Control capture generator changed: ' + name)
    dd = manifest.get('gnu_dd')
    require(isinstance(dd, dict) and isinstance(dd.get('path'), str) and
            all(character.isprintable() for character in dd['path']) and
            PurePosixPath(dd['path']).is_absolute() and PurePosixPath(dd['path']).name == 'dd' and
            '..' not in PurePosixPath(dd['path']).parts and
            isinstance(dd.get('version'), str) and re.fullmatch(r'dd \((?:GNU )?coreutils\) [0-9][^\r\n]*', dd['version']) is not None and
            hash_value(dd.get('sha256')) and isinstance(manifest.get('fio'), dict) and manifest['fio'].get('used') is False,
            'Control capture native dependency provenance is invalid')
    names = {'control-manifest.json'}
    def artifact(record, size_required=True):
        require(isinstance(record, dict), 'Malformed control artifact record')
        name = record.get('file')
        relative = relative_path(name)
        require(len(relative.parts) == 1 and name not in names and hash_value(record.get('sha256')),
                'Duplicate, nested or unbound control artifact')
        raw = read_file(ordinary_path(directory, name))
        require(sha256(raw) == record['sha256'] and (not size_required or
                integer(record.get('bytes'), 1) and record['bytes'] == len(raw)),
                'Control artifact hash/size differs: ' + name)
        names.add(name)
        return raw
    cases = manifest.get('cases')
    require(isinstance(cases, list) and len(cases) == len(CASES) and
            {case.get('name') for case in cases if isinstance(case, dict)} == set(CASES),
            'Control manifest does not contain all six unique declared cases')
    for case in cases:
        verify_case(case, directory, artifact, dd['path'])
    require(manifest.get('gallery', {}).get('file') == 'index.html', 'Control gallery index is missing')
    artifact(manifest['gallery'], size_required=False)
    require({path.name for path in directory.iterdir()} == names,
            'Control gallery contains missing or unlisted artifacts')
    require(manifest.get('summary') == {'sessions': 6, 'images': 14}, 'Control gallery summary counts differ')
    return {'captured_version': VERSION, 'current_runtime_bound': current,
            'scope': 'current RC5 control captures' if current else 'historical RC5 control captures; not evidence of the current runtime',
            'sessions': 6, 'images': 14, 'physical_hardware_qualified': False,
            'frame_check': 'raw-prefix and viewport semantic witnesses; renderer/pixels not re-executed'}


def verify_control_gallery(root, version):
    """Reject malformed external data predictably, without executing its paths."""
    try:
        return _verify_control_gallery(root, version)
    except ControlCaptureError:
        raise
    except (OSError, UnicodeError, ValueError, TypeError, KeyError, AttributeError, RuntimeError) as error:
        raise ControlCaptureError('Malformed control gallery data (%s): %s' %
                                  (type(error).__name__, str(error)[:256])) from error
