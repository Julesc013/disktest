"""Immutable application events and explicit projections, without execution authority.

Events are observations, never approvals or completed coverage. The sequencer
retains no history. Required sinks consume bounded records synchronously; the
existing supervised writer owns file delivery and its deadline/custody contract.
"""
import base64
import datetime
import hashlib
import json
import os
import re
import time
from dataclasses import dataclass, field

from . import text_formatting
from . import status_board
from . import transcript, native_data

SCHEMA_REVISION = 1
DISPLAY_LEVELS = LOG_LEVELS = ('none', 'concise', 'normal', 'verbose', 'debug')
LOG_HISTORY_MODES = ('append', 'display')
MAX_CHUNK_BYTES = native_data.MAX_CHUNK_BYTES
EVENT_CATEGORIES = ('display', 'native', 'debug', 'progress')


@dataclass(frozen=True)
class Event:
    """An immutable serialized record; decoded views cannot mutate its payload."""
    encoded: str
    # Derived presentation is not part of the immutable Debug envelope.
    # The same projection reconstructs it when replaying recorded events.
    blocks: object = field(default=None, compare=False, repr=False)
    # Only the code-owned sequencer/replay builder supplies this immutable
    # header from the same canonical record. This is not an alternate
    # payload or execution authority; direct Event construction still
    # derives metadata from the encoded bytes.
    _header: object = field(default=None, init=False, compare=False, repr=False)

    @classmethod
    def _from_record(cls, encoded, blocks, record):
        event = cls(encoded, blocks)
        object.__setattr__(event, "_header", (record["kind"], record["sequence"],
                                              bool(record.get("terminal_coalescing", False))))
        return event

    @property
    def kind(self):
        return self._header[0] if self._header is not None else self.as_dict()["kind"]

    @property
    def sequence(self):
        return self._header[1] if self._header is not None else self.as_dict()["sequence"]

    @property
    def terminal_coalescing(self):
        return self._header[2] if self._header is not None else bool(self.as_dict().get("terminal_coalescing", False))

    def as_dict(self):
        return json.loads(self.encoded)

    @property
    def json_line(self):
        return self.encoded + '\n'


class EventStream:
    def __init__(self, sink=None, session_id=None):
        self.session_id = session_id or os.urandom(16).hex()
        self.sequence = 0
        self.started_monotonic = time.monotonic()
        self.target_epoch = ''
        self.simulated_context = False
        self.terminal_coalescing = None
        self._sinks = [] if sink is None else [sink]
        self._streams = {}
        # Outstanding command lifecycles are distinct from output streams.
        # The application runner owns monotonic IDs; retain only one watermark
        # per actual runner rather than keeping every retired command record.
        self._commands = set()
        self._command_watermarks = {}
        self._projection = transcript.NativeProjection()

    def add_sink(self, sink):
        if sink not in self._sinks:
            self._sinks.append(sink)

    def remove_sink(self, sink):
        if sink in self._sinks:
            self._sinks.remove(sink)

    def emit(self, kind, payload=None, category='display', command_id=''):
        if not isinstance(kind, str) or not kind or category not in EVENT_CATEGORIES or (
                payload is not None and not isinstance(payload, dict)):
            raise ValueError('Event kind, category and payload must follow the application envelope')
        sequence = self.sequence + 1
        data = {'schema': SCHEMA_REVISION, 'session': self.session_id,
                'sequence': sequence, 'event_id': '%s:%d' % (self.session_id, sequence),
                'target_epoch': self.target_epoch,
                'time_utc': datetime.datetime.now(datetime.timezone.utc).isoformat(),
                'monotonic_seconds': time.monotonic() - self.started_monotonic,
                'kind': str(kind), 'category': str(category),
                'command_id': str(command_id), 'payload': payload or {}}
        if self.simulated_context:
            # The whole invocation/segment is labelled as simulated. Keep
            # that context on the canonical event for independent replay of
            # higher-level findings that quote native fixture diagnostics.
            data['simulated_context'] = True
        encoded = json.dumps(data, ensure_ascii=True, sort_keys=True, separators=(',', ':'), allow_nan=False)
        # Terminal details contain nested maps: project the canonical key
        # ordering so raw Debug replay cannot rearrange human rows.
        projected = json.loads(encoded) if kind == 'command.terminal' else {**data, 'payload': dict(data['payload'])}
        blocks = self._projection.feed(projected, record_failure=True)
        layout = data['payload'].get('layout')
        if layout in ('progress', 'task_progress') or blocks and any(block.layout in ('native_history', 'task_progress') for block in blocks):
            # Freeze the actual display's logical retention decision on the
            # event, before either journal or terminal sees it. Independent
            # Debug replay can then reconstruct the same durable buffer.
            projected['terminal_coalescing'] = bool(self.terminal_coalescing(layout or 'native_history')) if callable(self.terminal_coalescing) else False
        if 'terminal_coalescing' in projected or projected['payload'].get('human_capture_failed') and not data['payload'].get('human_capture_failed'):
            encoded = json.dumps(projected, ensure_ascii=True, sort_keys=True, separators=(',', ':'), allow_nan=False)
        event = Event._from_record(encoded, blocks, projected)
        # A rejected serialization is not a published event. Surviving sinks
        # still receive a contiguous sequence when another sink fails.
        self.sequence = sequence
        failure = None
        for sink in tuple(self._sinks):
            try:
                sink(event)
            except Exception as exc:
                if failure is None:
                    failure = exc
        if failure is not None:
            raise failure
        return event

    def bind_target(self, epoch, facts=None):
        self.target_epoch = str(epoch)
        return self.emit('target.context', facts or {})

    def start_command(self, command_id, argv, executable='', supplied_input=None, simulated=False,
                      executable_identity=(), reported_version='', version_state='not-observed',
                      normal_visibility='hidden', presentation_effect='', presentation_capture_limit=transcript.HUMAN_STREAM_LIMIT,
                      presentation_purpose=''):
        if not isinstance(command_id, str) or not command_id or command_id in self._commands:
            raise ValueError('Command event identity must be new and nonempty')
        arguments = list(argv)
        payload = {'argv': arguments, 'executable': str(executable), 'simulated': bool(simulated),
                   'executable_identity': list(executable_identity), 'reported_version': str(reported_version),
                   'version_state': str(version_state), 'phase': 'attempt',
                   'normal_visibility': str(normal_visibility), 'presentation_effect': str(presentation_effect),
                   'presentation_purpose': str(presentation_purpose),
                   'presentation_capture_limit': int(presentation_capture_limit),
                   'input_encoding': 'base64', 'input': None if supplied_input is None else
                   base64.b64encode(supplied_input).decode('ascii')}
        owned = re.fullmatch(r'C([0-9a-f]{16})-([0-9]+)', command_id)
        if owned:
            prefix, number = owned.group(1), int(owned.group(2))
            if number <= self._command_watermarks.get(prefix, 0):
                raise ValueError('Command identity has already been issued by this runner')
            self._command_watermarks[prefix] = number
        self._commands.add(command_id)
        for name in ('stdout', 'stderr'):
            self._streams[(command_id, name)] = [0, hashlib.sha256()]
        previous = self.sequence
        try:
            return self.emit('command.start', payload, 'display', command_id)
        except BaseException:
            if self.sequence != previous:
                # Dispatch has not occurred. Even if one sink refused the
                # attempt, explicitly close it for the surviving destinations.
                try:
                    self.finish_command(command_id, {'status': 125, 'skipped': True,
                        'actor_state': 'not-launched', 'stop_kind': 'start-evidence-failure',
                        'elapsed_seconds': 0.0, 'capture_truncated': True, 'simulated': bool(simulated)})
                except BaseException:
                    pass  # Preserve the original start delivery failure.
            else:
                self._commands.discard(command_id)
                for name in ('stdout', 'stderr'):
                    self._streams.pop((command_id, name), None)
            raise

    def has_open_command(self, command_id):
        return command_id in self._commands

    def native_bytes(self, command_id, stream, data):
        if not isinstance(data, bytes):
            raise TypeError('Native output events require bytes before decoding')
        key = (command_id, stream)
        if key not in self._streams:
            raise ValueError('Native output has no open command stream')
        state = self._streams[key]
        view = self._projection.active.get(command_id)
        structured = (stream == "stdout" and getattr(view, "tool", "") in ("smartctl", "fio", "lsblk"))
        for at in range(0, len(data), MAX_CHUNK_BYTES):
            chunk = data[at:at + MAX_CHUNK_BYTES]
            offset = state[0]
            state[0] += len(chunk)
            state[1].update(chunk)
            encoding, body = native_data.encode(chunk, structured)
            self.emit('command.output', {'stream': stream, 'offset': offset,
                       'bytes': len(chunk), 'encoding': encoding, 'data': body}, 'native', command_id)

    def has_open_stream(self, command_id, stream):
        return (command_id, stream) in self._streams

    def close_stream(self, command_id, stream, complete=True):
        key = (command_id, stream)
        state = self._streams.pop(key, None)
        if state is None:
            return None
        return self.emit('command.stream_close', {'stream': stream, 'bytes': state[0],
                         'sha256': state[1].hexdigest(), 'observed_eof': bool(complete)},
                         'debug', command_id)

    def finish_command(self, command_id, result):
        if command_id not in self._commands:
            raise ValueError('Command terminal has no outstanding start')
        self._commands.remove(command_id)
        failure = None
        for stream in ('stdout', 'stderr'):
            try:
                self.close_stream(command_id, stream, complete=False)
            except BaseException as exc:
                if failure is None:
                    failure = exc
        try:
            event = self.emit('command.terminal', result, 'display', command_id)
        except BaseException as exc:
            if failure is None:
                failure = exc
        if failure is not None:
            raise failure
        return event


def result_message(result, why, next_action, verdict='', role='warning', target='', next_command=None, facts=(), decision_id=""):
    """One decision card and one structured record, not two renderers."""
    guidance = {'result': str(result), 'why': str(why), 'next': str(next_action),
                'target': str(target), 'verdict': str(verdict), 'facts': list(facts)}
    if next_command:
        guidance['next_argv'] = list(next_command)
    rows = ['', 'Result', '------------', str(result)]
    if target:
        rows.append('  Target: ' + str(target))
    rows.append('  Why: ' + str(why))
    rows.extend('  %s: %s' % (label, value) for label, value in facts)
    if decision_id:
        rows.append("  Decision ID: " + decision_id)
    rows.append('  Next: ' + str(next_action))
    payload = {"layout": "result", "minimum": "concise", "role": role,
               "text": text_formatting.safe_output("\n".join(rows) + "\n"),
               "control_required": True, "result_guidance": guidance}
    if decision_id:
        payload["decision_id"] = decision_id
    return payload


def render_records(event, level):
    """Select one canonical sequence of styled logical records for both sinks.

    The terminal applies the styles; files contain the same permanent words.
    Debug is the exact envelope, never a formatted or filtered approximation.
    """
    if level not in LOG_LEVELS:
        raise ValueError('Unknown transcript level: ' + str(level))
    if level == 'none':
        return ()
    if level == 'debug':
        return ((event.json_line, {'layout': 'raw'}),)
    if event.blocks is not None:
        return tuple((block.text, {'role': block.role, 'layout': block.layout,
                                  **({'transfer': dict(block.live_transfer)} if block.live_transfer is not None else {})})
                     for block in event.blocks if block.visible(level))
    data = event.as_dict()
    category, kind, payload = data['category'], data['kind'], data['payload']
    if kind in ('journal.open', 'journal.close') and payload.get('role') == 'internal-debug':
        return ()  # Internal delivery details stay in the exact Debug record.
    def human(body, style):
        if data.get('simulated_context'):
            body = transcript.context_text(body)
            if style.get('progress_row'):
                style = {**style, 'progress_row': transcript.context_text(style['progress_row'])}
        return ((body, style),) if body else ()
    if kind == 'message':
        minimum = payload.get('minimum', {'debug': 'debug', 'native': 'verbose',
                                          'progress': 'concise'}.get(category, 'concise'))
        maximum = payload.get('maximum')
        if level in ('concise', 'normal') and payload.get('normal_text') is not None:
            return human(payload['normal_text'], payload)
        if minimum not in LOG_LEVELS or LOG_LEVELS.index(level) < LOG_LEVELS.index(minimum):
            return ()
        if maximum in LOG_LEVELS and LOG_LEVELS.index(level) > LOG_LEVELS.index(maximum):
            return ()
        body = payload.get('text', '')
        if level == 'verbose' and payload.get('progress_detail') and payload['progress_detail'] not in body:
            body += '  ' + str(payload['progress_detail']) + '\n'
        return human(body, payload)
    if kind == 'stage.start':
        return human('\nStep %s of %s - %s\n' % (payload.get('index', '?'), payload.get('total', '?'), payload['title']), {'role': 'section'})
    if kind == 'stage.terminal' and payload.get('attempted'):
        if payload['status'] == 'COMPLETE' and payload['key'] in ('short', 'long'):
            body = '  OK  %s self-test passed\n' % payload['key'].capitalize()
        else:
            body = '  %s  %s%s\n' % ('OK' if payload['status'] == 'COMPLETE' else payload['status'],
                payload['title'], ' (%.1fs)' % payload['elapsed'] if level == 'verbose' else '')
        return human(body, {'role': 'success' if payload['status'] == 'COMPLETE' else 'warning'})
    if kind == 'stage.terminal':
        return ()
    if kind == 'incident.transition':
        return tuple((body + '\n', {'role': role, 'layout': 'text'})
                     for body, role in transcript.incident_rows(payload))
    if kind == 'activity.snapshot' and payload.get('pause_control'):
        detailed = level == 'verbose' or payload.get('show_details')
        rows = list(status_board.pause_lines(payload, detailed))
        records = tuple(('  %s: %s\n' % (label, text_formatting.safe_text(value)),
                         {'role': role, 'layout': 'field', 'label': label + ':'})
                        for label, value, role in rows)
        # Only the compact control region may gain a terminal-only frame.
        # Human files and replay keep the identical logical rows and words.
        if records and not detailed:
            return ((''.join(body for body, _style in records),
                     {'layout': 'control-panel', 'rows': records}),)
        return records
    if kind == 'activity.snapshot':
        lines = ''.join('  %s: %s\n' % (label, text_formatting.safe_output(value))
                        for label, value in status_board.additional_lines(payload))
        if lines and level == 'verbose':
            lines += '  Observed actor status only; no coverage or hardware quiescence established.\n'
        return human(lines, {'layout': 'text'})
    if level == 'verbose':
        body = transcript.semantic_facts(data)
        return human(body, {'role': 'secondary'})
    return ()


def render_event(event, level):
    """Plain form of the exact same permanent records used on-screen."""
    return ''.join(body for body, _style in render_records(event, level))


def retained_records(event, level, retention, history='append'):
    """Select durable file records; Debug records are never coalesced."""
    records = tuple((body, style) for body, style in render_records(event, level)
                    if style.get('layout') != 'task_progress')
    if level == 'debug' or history == 'append' or level == 'none':
        return records
    if history != 'display':
        raise ValueError('Unknown activity history mode')
    output = list(retention.flush()) if event.kind in ('progress.boundary', 'journal.close') else []
    for record in records:
        durable, _transient = retention.observe(record, event.terminal_coalescing)
        output.extend(durable)
    return tuple(output)


def project_events(rows, level, history='append'):
    """Replay ordered canonical Debug rows through the live projector."""
    projector = transcript.NativeProjection()
    retention = transcript.ProgressRetention()
    for row in rows:
        encoded = json.dumps(row, ensure_ascii=True, sort_keys=True, separators=(',', ':'), allow_nan=False)
        event = Event._from_record(encoded, projector.feed(row), row)
        yield from (body for body, _style in retained_records(event, level, retention, history))


def default_log_level(version):
    """Only the unset optional operator-file choice changes across releases."""
    core, _, suffix = version.partition('-')
    major_minor = tuple(int(part) for part in core.split('.')[:2])
    rc = int(suffix[3:]) if core == '0.9.0' and suffix.startswith('rc.') and suffix[3:].isdigit() else None
    if major_minor < (0, 9) or rc is not None and rc < 7:
        return 'debug'
    if rc in (7, 8):
        return 'verbose'
    return 'none'


def resolve_log_level(version, command='wizard', explicit_level=None, explicit_path=None,
                      saved_level=None, no_log=False):
    if no_log and explicit_level is not None and explicit_level != 'none':
        raise ValueError('--no-log conflicts with an explicit non-none log level')
    choice = 'none' if no_log else explicit_level
    if choice is not None and choice not in LOG_LEVELS:
        raise ValueError('Unknown explicit log level')
    if saved_level is not None and saved_level not in LOG_LEVELS:
        raise ValueError('Unknown saved log level')
    if choice == 'none' and explicit_path is not None:
        raise ValueError('An explicit log path conflicts with log level none')
    if choice is not None:
        return choice, 'explicit invocation'
    if explicit_path is not None:
        default = default_log_level(version)
        return saved_level if saved_level not in (None, 'none') else ('verbose' if default == 'none' else default), 'explicit destination'
    if command in ('help', 'version'):
        return 'none', 'pure helper default'
    if saved_level is not None:
        return saved_level, 'saved preference'
    if command in ('doctor', 'catalog', 'config', 'validate'):
        return 'none', 'target-free helper; internal Debug only'
    return default_log_level(version), 'release default'
