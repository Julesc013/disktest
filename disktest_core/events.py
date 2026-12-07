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
import shlex
import time
from dataclasses import dataclass

from . import text_formatting
from . import status_board

SCHEMA_REVISION = 1
DISPLAY_LEVELS = ('concise', 'normal', 'verbose', 'debug')
LOG_LEVELS = ('none',) + DISPLAY_LEVELS
MAX_CHUNK_BYTES = 64 * 1024
EVENT_CATEGORIES = ('display', 'native', 'debug', 'progress')


@dataclass(frozen=True)
class Event:
    """An immutable serialized record; decoded views cannot mutate its payload."""
    encoded: str
    summary_text: str = ""  # Derived excerpt used only by a summary projection.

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
        self._sinks = [] if sink is None else [sink]
        self._streams = {}
        # Outstanding command lifecycles are distinct from output streams.
        # The application runner owns monotonic IDs; retain only one watermark
        # per actual runner rather than keeping every retired command record.
        self._commands = set()
        self._command_watermarks = {}

    def add_sink(self, sink):
        if sink not in self._sinks:
            self._sinks.append(sink)

    def remove_sink(self, sink):
        if sink in self._sinks:
            self._sinks.remove(sink)

    def emit(self, kind, payload=None, category='display', command_id='', summary_text=''):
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
        event = Event(json.dumps(data, ensure_ascii=True, sort_keys=True,
                                 separators=(',', ':'), allow_nan=False), str(summary_text))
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
                      executable_identity=(), reported_version='', version_state='not-observed'):
        if not isinstance(command_id, str) or not command_id or command_id in self._commands:
            raise ValueError('Command event identity must be new and nonempty')
        arguments = list(argv)
        payload = {'argv': arguments, 'executable': str(executable), 'simulated': bool(simulated),
                   'executable_identity': list(executable_identity), 'reported_version': str(reported_version),
                   'version_state': str(version_state), 'phase': 'attempt',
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
        for at in range(0, len(data), MAX_CHUNK_BYTES):
            chunk = data[at:at + MAX_CHUNK_BYTES]
            offset = state[0]
            state[0] += len(chunk)
            state[1].update(chunk)
            self.emit('command.output', {'stream': stream, 'offset': offset,
                       'bytes': len(chunk), 'encoding': 'base64',
                       'data': base64.b64encode(chunk).decode('ascii')}, 'native', command_id)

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


def verbose_context(data):
    """Exact event identity/time and causal context, with no duplicate body."""
    return "[%s #%s %s] %s" % (data['session'], data['sequence'], data['time_utc'], data['kind']) + \
        " category=%s target=%s command=%s monotonic_seconds=%r" % (
            data['category'], json.dumps(data['target_epoch'], ensure_ascii=True),
            json.dumps(data['command_id'], ensure_ascii=True), data.get('monotonic_seconds', 0.0))


def verbose_message_context(event):
    data = event.as_dict()
    fields = {key: value for key, value in data['payload'].items() if key != 'text'}
    return verbose_context(data) + ('; ' + json.dumps(fields, ensure_ascii=True, sort_keys=True) if fields else '') + "\n"


def render_event(event, level):
    """Project one event. Summary selection cannot manufacture full coverage."""
    if level == 'none':
        return ''
    if level == 'debug':
        return event.json_line
    data = event.as_dict()
    category, kind, payload = data['category'], data['kind'], data['payload']
    try:
        timestamp = datetime.datetime.fromisoformat(data['time_utc']).astimezone().strftime(
            '%Y-%m-%d %H:%M:%S %Z')
    except (KeyError, TypeError, ValueError, OverflowError):
        timestamp = str(data.get('time_utc', 'time unavailable'))
    if kind == 'activity.snapshot':
        lines = "".join("  %s: %s\n" % (label, text_formatting.safe_output(value))
                        for label, value in status_board.additional_lines(payload))
        # The native worker and recording view have their own existing
        # projections. Do not duplicate their content in this human view.
        if level == "verbose":
            return (verbose_context(data) + " (observed status only; no coverage or hardware quiescence) " +
                    json.dumps(payload, ensure_ascii=True, sort_keys=True) + "\n" + lines)
        return lines
    if kind == 'command.start':
        if level == 'concise':
            return ''
        prefix = '[%s #%s %s]' % (data['session'][:8], data['sequence'], timestamp)
        marker = 'CMD [SYNTHETIC] ' if payload.get('simulated') else '$ '
        display = marker + shlex.join(payload.get('argv', ()))
        display = text_formatting.safe_output(display)
        if level == 'verbose':
            details = {key: value for key, value in payload.items() if key != 'argv'}
            # Printable argument vectors are losslessly represented by the
            # shell-quoted display. Retain exact JSON for unusual control bytes.
            if any(any(not char.isprintable() for char in arg) for arg in payload.get('argv', ())):
                details['exact_argv'] = payload['argv']
            return verbose_context(data) + " " + display + "\n  " + json.dumps(
                details, ensure_ascii=True, sort_keys=True) + "\n"
        return prefix + ' ' + display + '\n'
    if kind == 'command.terminal':
        prefix = '[%s #%s %s]' % (data['session'][:8], data['sequence'], timestamp)
        status = payload.get('status', 'unknown')
        label = 'EXIT [SYNTHETIC]' if payload.get('simulated') else 'Command ended'
        suffix = ', skipped' if payload.get('skipped') else ', cancelled/deadline' if (
            payload.get('interrupted') or payload.get('timed_out')) else ''
        if payload.get('paused_seconds'):
            suffix += ', paused=%.2fs' % payload['paused_seconds']
        line = '%s: status=%s' % (label, status)
        if level != 'concise':
            line += ', elapsed=%.2fs' % float(payload.get('elapsed_seconds', 0.0))
            line += suffix
        if level == 'verbose':
            return verbose_context(data) + ' ' + label + ': status=' + str(status) + '; ' + json.dumps(
                payload, ensure_ascii=True, sort_keys=True) + '\n'
        return prefix + ' ' + text_formatting.safe_output(line) + '\n'
    if level in ('concise', 'normal') and (category == 'debug' or kind == 'command.output'):
        return ''
    if level == 'concise' and category == 'native':
        return ''
    if kind == 'message':
        text = payload.get('text', '')
        return verbose_message_context(event) + text if level == 'verbose' else text
    prefix = (verbose_context(data) if level == 'verbose' else
              '[%s #%s] %s' % (data['session'][:8], data['sequence'], kind))
    if kind == 'command.excerpt' and level == 'normal':
        return prefix + ' ' + event.summary_text + '\n'
    if kind == 'command.output':
        raw = base64.b64decode(payload['data'].encode('ascii'), validate=True)
        header = '%s %s offset=%s bytes=%s' % (
            prefix, payload['stream'], payload['offset'], payload['bytes'])
        try:
            content = raw.decode('utf-8')
        except UnicodeDecodeError:
            content = None
        if content is not None and all(char.isprintable() or char in "\n\t" for char in content):
            # Prefix every line and record the final newline explicitly. A
            # reader can reconstruct the exact UTF-8 bytes without a second body.
            newline = content.endswith("\n")
            lines = content.split("\n")
            if newline:
                lines.pop()
            return header + " utf8-lines final-newline=%s\n" % ("yes" if newline else "no") + "".join(
                "  | " + line + "\n" for line in lines)
        # The byte literal is reversible and exposes all control/invalid bytes.
        return header + " bytes-literal %r\n" % raw
    return prefix + ' ' + json.dumps(payload, ensure_ascii=True, sort_keys=True) + '\n'


def default_log_level(version):
    """Release policy changes only an unset choice, never explicit preferences."""
    major_minor = tuple(int(part) for part in version.split('-', 1)[0].split('.')[:2])
    return 'debug' if major_minor < (1, 0) else 'verbose'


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
        return saved_level if saved_level not in (None, 'none') else default_log_level(version), 'explicit destination'
    if command in ('help', 'version'):
        return 'none', 'pure helper default'
    if saved_level is not None:
        return saved_level, 'saved preference'
    return default_log_level(version), 'release default'
