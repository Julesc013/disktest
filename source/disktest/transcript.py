"""Human transcript semantics. No observation here grants authority or test credit.

One projection instance consumes the canonical native lifecycle, live or when
replaying Debug records. Active command views are bounded independently of
the execution parser. They are not serialized into the raw evidence stream.
"""
import base64
import hashlib
import json
import math
from dataclasses import dataclass
from itertools import groupby
from pathlib import Path
import re
import shlex
from types import SimpleNamespace

from . import command_output, constants, health_observation, runtime_errors, text_formatting, value_parsing

# Presentation limits, not native capture or workload limits.
HUMAN_STREAM_LIMIT = 16 * constants.MIB
NORMAL_REPORT_LINES = 4
OUTPUT_BLOCK_CHARS = 32 * 1024
HUMAN_LEVELS = ('concise', 'normal', 'verbose')
IMPORTANT_EFFECTS = frozenset(('changes on-disk metadata', 'writes target payload',
                               'deallocates target blocks', 'starts autonomous drive firmware test',
                               'changes device operating state'))


@dataclass(frozen=True)
class Block:
    text: str
    minimum: str = 'concise'
    maximum: str = 'verbose'
    role: str = 'normal'
    layout: str = 'text'
    live_transfer: object = None

    def visible(self, level):
        return level in HUMAN_LEVELS and HUMAN_LEVELS.index(self.minimum) <= HUMAN_LEVELS.index(level) <= HUMAN_LEVELS.index(self.maximum)


class ProgressRetention:
    """One durable-buffer policy for terminal and optional human recording.

    A transient observation is replaceable only in memory/the live row. The
    physical journal always appends and never seeks back to change a line.
    """
    def __init__(self):
        self.pending = None
        self.task = None

    def flush(self, *, surface=True):
        previous, self.pending = self.pending, None
        if surface and self.task is not None:
            # A helper's last heartbeat cannot replace the whole operation.
            previous, self.task = self.task, None
        return (previous,) if previous is not None else ()

    def boundary(self, kind):
        # Discovery publishes temporary contexts while rechecking the very
        # same drive. The operation owns its row across those probes.
        if kind in ("surface.pause", "surface.ended", "stage.start", "stage.terminal", "journal.close"):
            return self.flush()
        if kind == "progress.boundary":
            return self.flush(surface=False)
        return ()

    def observe(self, record, coalesce=False):
        _body, style = record
        layout = style.get('layout')
        if layout == 'task_progress':
            # Only explicit pause and operation boundaries retain this row.
            # Helper output and checkpoint redraws leave it replaceable.
            if style.get("transfer"):
                self.task = record
            return (), record if coalesce else None
        if coalesce and layout == 'native_history':
            return (), None
        if coalesce and layout == 'progress':
            if style.get('progress_milestone') or style.get('progress_final'):
                self.pending = None
                return (record,), None
            self.pending = record
            return (), record
        return self.flush(surface=False) + (record,), None


def label(key):
    return text_formatting.safe_text(str(key).replace('_', ' ').replace('-', ' '))


def scalar(value):
    if value is None:
        return 'not reported'
    if type(value) is bool:
        return 'yes' if value else 'no'
    if isinstance(value, str):
        return text_formatting.safe_text(value) or '(empty)'
    return text_formatting.safe_text(str(value))


def labelled_rows(value, name='', depth=0):
    """Readable rows for structured native reports without JSON syntax.

    Group scalar siblings on a single record row; recursively name collections
    and preserve each element's index. Missing values stay unknown. Data
    identifiers are escaped, not interpreted as formatting or as evidence.
    """
    prefix = name + ': ' if name else ''
    if isinstance(value, dict):
        simple = [(label(k), scalar(v)) for k, v in value.items() if not isinstance(v, (dict, list))]
        if simple:
            row = []
            size = len(prefix)
            for key, rendered_value in simple:
                item = key + ': ' + rendered_value
                if row and size + len(item) + 2 > 180:
                    yield prefix + '; '.join(row)
                    row, size = [], len(prefix)
                row.append(item)
                size += len(item) + 2
            if row:
                yield prefix + '; '.join(row)
        elif not value:
            yield prefix + '(empty record)'
        for key, child in value.items():
            if isinstance(child, (dict, list)):
                where = (name + ' / ' if name else '') + label(key)
                yield from labelled_rows(child, where, depth + 1)
    elif isinstance(value, list):
        if not value:
            yield prefix + '(none reported)'
        elif all(not isinstance(item, (dict, list)) for item in value):
            # Keep long scalar arrays readable and bounded per row.
            for offset in range(0, len(value), 12):
                suffix = ' [%d–%d]' % (offset + 1, min(offset + 12, len(value))) if len(value) > 12 else ''
                yield name + suffix + ': ' + ', '.join(scalar(item) for item in value[offset:offset + 12])
        else:
            for index, child in enumerate(value, 1):
                yield from labelled_rows(child, '%s %d' % (name or 'Record', index), depth + 1)
    else:
        yield prefix + scalar(value)


def command_text(payload):
    argv = payload.get('argv', [])
    # The session/recording boundary declares the simulation scope. Both
    # native and simulated attempts have the same copyable command syntax.
    marker = '$ '
    # Printable exact argv is copyable. Control characters never become
    # executable terminal input; Debug still has the exact argument vector.
    if any(not all(char.isprintable() for char in arg) for arg in argv):
        return '  ' + marker + ' (escaped arguments; exact argv in Debug) ' + ' '.join(repr(arg) for arg in argv) + '\n'
    return '  ' + marker + shlex.join(argv) + '\n'


def native_text(row, simulated=False):
    """Remove only known fixture decorations from the human presentation.

    Literal real native text, qualifiers (e.g. no transfer started), and
    exact Debug bytes are not changed. This is not a parser or a fault gate.
    """
    row = str(row)
    if simulated:
        row = re.sub(r'^\[SYNTHETIC\]\s*', '', row)
        row = re.sub(r'\s*\[SYNTHETIC(?: FIXTURE; NO HARDWARE QUERIED)?\]', '', row)
        row = row.replace('[SYNTHETIC; ', '[').replace(' (synthetic) copied,', ' copied,')
        row = row.replace('completed; no hardware operation was performed.', 'completed.')
        row = row.replace('Synthetic filesystem:', 'Filesystem:').replace(': synthetic signatures erased', ': signatures erased')
    return text_formatting.safe_output(row)


def context_text(body):
    """Human quotations of fixture diagnostics retain the same session scope."""
    if '[SYNTHETIC' not in body and ' (synthetic) copied,' not in body:
        return body
    return '\n'.join(native_text(row, True) for row in body.split('\n'))


def diagnostic_row(row):
    """Visual salience for explicit diagnostics, never a health verdict."""
    return not command_output.diagnostic_context_line(row) and bool(re.search(
        r'(?:\b(?:warning|error|fatal):|\b(?:failed|failure|permission denied|input/output error|I/O error|'
        r'checksum|mismatch|unavailable|malformed|unsupported|uncorrectable|not supported|timed out|not launched)\b)', row, re.I))


def smart_summary(obj, purpose):
    """Purpose-sized observed values, not repeated SMART identity tables.

    Reuse the health decoder and diagnostic extraction, whose outputs remain
    observations; the procedure independently validates identity and health.
    """
    health = health_observation.decode_health(obj)
    state = ('device reports warning/failure' if health.get('passed') is False or health.get('critical_warning', 0)
             else 'device reports passed' if health.get('passed') is True else 'overall health unavailable')
    parts = [state]
    if 'temperature' in health:
        parts.append('%g C' % health['temperature'])
    if health.get('critical_warning'):
        parts.append('critical warning 0x%02x' % health['critical_warning'])
    # Keep nonzero consequential counters and unknown/conflicting telemetry
    # here. Normal's final comparison retains important unchanged values too.
    for line in health_observation.health_lines(health):
        if re.match(r'^(?:Overall health|Temperature|NVMe critical warning|(?:SCSI )?Endurance used|Available spare):', line):
            continue
        if not re.search(r':\s*0\s*$', line):
            parts.append(line)
    threshold, spare = health.get('available_spare_threshold'), health.get('available_spare')
    if type(threshold) is int and type(spare) is int and spare < threshold:
        parts.append('available spare %d%% below reported %d%% threshold' % (spare, threshold))
    # Keep the overall result and measured temperature together, but
    # separate material counters so a long diagnostic does not hide them.
    health_parts = [state]
    if 'temperature' in health:
        health_parts.append('%g C' % health['temperature'])
    rows = [(purpose or 'SMART health') + ': ' + ' · '.join(health_parts)]
    rows.extend(parts[len(health_parts):])
    rows.extend(health.get('invalid', ()))
    if health.get('temperature_note'):
        rows.append(health['temperature_note'])
    # Native failure text and structured messages can contain information
    # absent from the numeric health fields. Retain them without repeating
    # the complete device identity and attribute inventory.
    rows.extend(command_output.smart_diagnostic_lines(obj, SimpleNamespace(stderr='')))
    metadata = obj.get('smartctl', {})
    messages = metadata.get('messages', ()) if isinstance(metadata, dict) else ()
    if isinstance(messages, list):
        rows.extend(m['string'] for m in messages if isinstance(m, dict) and isinstance(m.get('string'), str))
    return list(dict.fromkeys(rows))


def _blocks(text, minimum, maximum, role='normal', layout='raw'):
    """Keep each write within the terminal/writer's bounded-record contract."""
    for offset in range(0, len(text), OUTPUT_BLOCK_CHARS):
        yield Block(text[offset:offset+OUTPUT_BLOCK_CHARS], minimum, maximum, role, layout)


def native_blocks(rows, level):
    """Group adjacent equally styled lines into bounded shared writes."""
    for (role, layout), group in groupby(rows, key=lambda item: item[1:]):
        yield from _blocks(''.join('  ' + row + '\n' for row, _, _ in group), level, level, role, layout)


def _json_report(text, argv, verbose, purpose=''):
    """Return normalized rows for a native document or documented JSON lines.

    The smartctl -o text is the utility's authentic human output. Its machine
    duplicate is not printed a second time. Native numeric fio fields are not
    invented or promoted into the procedure's independent completion verdict.
    """
    name = Path(argv[0]).name if argv else ''
    stripped = text.strip()
    if not stripped:
        return []
    if name == 'journalctl' and '--show-cursor' in argv:
        cursor = command_output.journal_cursor(text)
        if cursor is not None:
            return ['-- cursor: ' + cursor]
    try:
        obj = value_parsing.strict_json_loads(stripped)
    except (ValueError, TypeError, RecursionError):
        if name == 'journalctl':
            rows = []
            try:
                for index, line in enumerate(stripped.splitlines(), 1):
                    record = value_parsing.strict_json_loads(line)
                    if not isinstance(record, dict):
                        raise ValueError('not a journal record')
                    rows.extend(labelled_rows(record, 'Kernel record %d' % index))
                return rows
            except (ValueError, TypeError, RecursionError):
                pass
        # Do not emit a partial JSON document as human data, or imply a
        # parser failure is a successful empty report.
        # A utility may emit a real diagnostic before its JSON document.
        # Preserve that plain prefix without spraying malformed machine records.
        prefix = []
        for line in stripped.splitlines():
            if line.lstrip().startswith(('{', '[')):
                break
            if line.strip() and not line.lstrip().startswith('"'):
                prefix.append(text_formatting.safe_output(line))
        return prefix[:12] + ['Structured response is malformed or incomplete; exact observed bytes in Debug.']
    if isinstance(obj, dict) and name == 'smartctl':
        if not verbose:
            return smart_summary(obj, purpose)
        native = command_output.extract_smart_native(obj)
        if native:
            rows = native.splitlines()
            smart = obj.get('smartctl', {})
            messages = smart.get('messages', []) if isinstance(smart, dict) else []
            if isinstance(messages, list):
                for item in messages:
                    if isinstance(item, dict) and isinstance(item.get('string'), str):
                        diagnostic = text_formatting.safe_text(item['string'])
                        if not any(diagnostic in line for line in rows):
                            rows.append('SMART diagnostic: ' + diagnostic)
            return rows
    if isinstance(obj, dict) and name == 'fio':
        if not verbose:
            rows = command_output.fio_result_lines(obj)
            if len(rows) <= 1:
                return rows
            # Keep the actual job byte counts and error code, not job names,
            # duplicated labels or empty direction sections. Zero written
            # bytes are meaningful evidence for a read-only command.
            error = value_parsing.exact_int(obj['jobs'][0].get('error'))
            return ['; '.join([row.strip() for row in rows[1:-1]] +
                              ['reported error code: %s' % (error if error is not None else 'unavailable')])]
        # The job table includes actual native values and units where supplied
        # by fio. Preserve uncommon fields too, without machine syntax.
        return list(labelled_rows(obj, 'fio'))
    if not verbose and isinstance(obj, dict) and name == 'wipefs':
        signatures = obj.get('signatures')
        if isinstance(signatures, list) and all(isinstance(item, dict) for item in signatures):
            if not signatures:
                return ['No signatures reported.']
            types = [scalar(item['type']) for item in signatures if 'type' in item]
            return ['Signatures reported: %d%s' % (len(signatures), ' — ' + ', '.join(types) if types else '')]
    return list(labelled_rows(obj))


def _json_requested(argv):
    return (any(x == '-j' or x.startswith('--json') or x == '--output-format=json' for x in argv)
            or bool(argv and Path(argv[0]).name == 'journalctl' and any(
                arg == '-o' and index+1 < len(argv) and argv[index+1] == 'json' or
                arg == '--output=json' for index, arg in enumerate(argv))))


def _is_json(argv, text):
    return _json_requested(argv) or text.lstrip().startswith(('{', '['))


def _normal_rows(rows, name):
    """Compact successful native observations, without invented completion.

    This is deliberately a result view, not the first/last 24 lines of every
    report. Unclassified long reports retain explicit diagnostic rows and a
    bounded direct excerpt; Verbose retains the full human response.
    """
    rows = [row.strip() for row in rows if row.strip()]
    if name == 'sg_readcap':
        capacity = [row for row in rows if re.match(r'^(?:Logical block (?:length|size)=|Device size:|Protection:)', row)]
        if capacity:
            return ['; '.join(capacity)] + [r for r in rows if diagnostic_row(r) and r not in capacity]
    if name in ('mkfs.ext4', 'mke2fs', 'e2fsck'):
        # Filesystem tool versions, headings and pass announcements are
        # useful technical context, but the final observed result is the
        # purpose of the stage. Actual adverse lines must survive selection.
        candidates = [row for row in rows if not re.match(r'^(?:mke2fs|mkfs\.ext4|e2fsck)\s+\d|^Pass \d+:', row)]
        if candidates:
            important = [row for row in candidates if diagnostic_row(row) or re.search(
                r'\b(?:discard (?:disabled|failed)|Writing superblocks|filesystem: clean|FILE SYSTEM WAS MODIFIED)\b', row, re.I)]
            return list(dict.fromkeys(important + candidates[-1:]))
    if name == 'dd':
        # Preserve the actual terminal counters in their order without
        # making each native progress refresh a Normal report block.
        result, counters = [], []
        for row in rows:
            if re.search(r'records (?:in|out)$', row):
                counters.append(row)
            else:
                if counters:
                    result.append('; '.join(counters))
                    counters = []
                result.append(row)
        if counters:
            result.append('; '.join(counters))
        return result
    if len(rows) <= NORMAL_REPORT_LINES:
        return rows
    selected = set(index for index, row in enumerate(rows) if diagnostic_row(row))
    selected.add(len(rows) - 1)
    if len(selected) < NORMAL_REPORT_LINES:
        selected.add(0)
    result = [row for index, row in enumerate(rows) if index in selected]
    if len(selected) < len(rows):
        result.append('%d additional native lines in Verbose.' % (len(rows) - len(selected)))
    return result


class _NativeView:
    """One outstanding command's bounded display context and stream assembly."""
    def __init__(self, payload):
        self.start = payload
        self.argv = payload.get('argv', [])
        self.tool = Path(self.argv[0]).name if self.argv else ''
        self.simulated = bool(payload.get('simulated'))
        self.mode = payload.get('normal_visibility', 'hidden')
        self.effect = payload.get('presentation_effect', '')
        self.purpose = payload.get('presentation_purpose', '')
        limit = payload.get('presentation_capture_limit', HUMAN_STREAM_LIMIT)
        self.limit = min(HUMAN_STREAM_LIMIT, max(1, limit)) if type(limit) is int else HUMAN_STREAM_LIMIT
        is_fio = bool(self.argv and Path(self.argv[0]).name == 'fio' and '--output-format=json' in self.argv)
        self.capture = command_output.CommandOutputCapture(self.limit, fio_json=is_fio)
        self.totals = {'stdout': 0, 'stderr': 0}
        self.closed = {}
        self.capture_error = False
        # Native human text streams live in Verbose; structured documents
        # are assembled as complete observations. Native CR refreshes are
        # normalized as append-only line history, not terminal control bytes.
        self.stream_modes = {name: None for name in self.totals}
        self.pending = {name: '' for name in self.totals}
        self.after_cr = {name: False for name in self.totals}
        self.dd_records_seen = set()
        self.escaped_streams = set()
        if _json_requested(self.argv):
            self.stream_modes['stdout'] = 'deferred'
        self.frames = []
        if self.capture.fio:
            self.capture.fio.on_frame = self._fio_frame

    def _fio_frame(self, obj):
        # Each decoded status object is an observation at arrival, including
        # the last (which is not a valid completion until the actor settles).
        # The final report is rendered separately at the terminal event.
        rows = command_output.fio_result_lines(obj)
        self.frames.append('; '.join(row.strip() for row in (rows[:-1] if len(rows) > 1 else rows)))

    def _frame_blocks(self):
        rows, self.frames = self.frames, []
        return [Block('  fio status sample (not completion): ' + row + '\n', 'verbose', role='secondary',
                      layout='native_history') for row in rows]

    def start_blocks(self, command_id):
        minimum = 'normal' if self.mode == 'live' else 'verbose'
        rows = [Block(command_text(self.start), minimum, role='native_command', layout='command')]
        if self.effect in IMPORTANT_EFFECTS:
            rows.append(Block('  ' + self.effect.capitalize() + '.\n', minimum, role='warning'))
        # Resolved executable/identity and version provenance are always in
        # Debug. Don't repeat routine executable-resolution metadata beside
        # every copyable argv. A supplied input is part of the command.
        if self.start.get('input') is not None:
            raw = base64.b64decode(self.start['input'], validate=True)
            rows.extend(_blocks('    Supplied input (%d bytes): %r\n' % (len(raw), raw), 'verbose', 'verbose', 'secondary'))
        return rows

    def _live_text(self, stream, text, final=False):
        """Emit complete native text lines once in Verbose, not raw chunks.

        Retain the display-selected Normal result independently of this
        streaming decision. A leading JSON document is never printed raw.
        """
        mode = self.stream_modes[stream]
        if mode == 'deferred':
            return []
        text, self.after_cr[stream] = command_output.progress_log_chunk(text, self.after_cr[stream])
        self.pending[stream] += text
        if mode is None:
            leading = self.pending[stream].lstrip()
            if not leading and not final and len(self.pending[stream]) <= OUTPUT_BLOCK_CHARS:
                return []
            if stream == 'stdout' and leading.startswith('[') and not leading[1:].strip() and not final:
                return []
            if (stream == 'stdout' and (leading.startswith('{') or
                    re.match(r'^\[\s*(?:\{|\[|"|\d|\]|true\b|false\b|null\b)', leading)) or
                    any(ord(char) < 32 and char not in '\n\r\t' or ord(char) == 127 for char in self.pending[stream][:4096])):
                self.stream_modes[stream] = 'deferred'
                self.pending[stream] = ''
                return []
            self.stream_modes[stream] = 'text'
        value = self.pending[stream]
        end = len(value) if final else value.rfind('\n') + 1
        # Keep an unterminated very long text record bounded. This is human
        # presentation; exact byte and newline framing stays in Debug.
        if not end and len(value) > OUTPUT_BLOCK_CHARS:
            end = OUTPUT_BLOCK_CHARS
        if not end:
            return []
        value, self.pending[stream] = value[:end], value[end:]
        if any(ord(char) < 32 and char not in '\n\r\t' or ord(char) == 127 or not char.isprintable() and char not in '\n\r\t' for char in value):
            self.escaped_streams.add(stream)
        result = []
        for raw in value.split('\n'):
            row = native_text(raw, self.simulated)
            if not row.strip():
                continue
            layout, role = 'raw', 'warning' if diagnostic_row(row) else 'normal'
            if self.tool == 'dd':
                counter = re.search(r'records (in|out)$', row)
                if counter:
                    self.dd_records_seen.add(counter.group(1))
                elif re.match(r'^\s*\d+ bytes.*copied,', row) and self.dd_records_seen != {'in', 'out'}:
                    # Before the terminal counters these are native live
                    # transfer states, not independent completion evidence.
                    # File/plain sinks keep every one. Live TTY uses its own
                    # already-observed compact operator progress row.
                    layout, role = 'native_history', 'secondary'
            result.append((row, role, layout))
        return list(native_blocks(result, 'verbose'))

    def feed(self, payload):
        stream = payload['stream']
        from . import native_data
        raw = native_data.decode(payload)
        self.totals[stream] += len(raw)
        blocks = []
        if not self.capture_error:
            try:
                decoded = self.capture.feed(stream, raw)
                blocks.extend(self._live_text(stream, decoded))
            except Exception:
                # Canonical bytes reach Debug even if the human-only
                # decoder cannot construct a presentation.
                self.capture_error = True
        blocks.extend(self._frame_blocks())
        return blocks

    def close(self, payload):
        stream = payload['stream']
        self.closed[stream] = bool(payload.get('observed_eof'))
        if stream not in self.capture.closed and not self.capture_error:
            try:
                decoded = self.capture.close(stream)
                return self._live_text(stream, decoded, final=True) + self._frame_blocks()
            except Exception:
                self.capture_error = True
        return []

    def _render_stream(self, stream, text, verbose, terminal):
        if not text:
            return []
        argv = self.argv
        name = Path(argv[0]).name if argv else ''
        # Decode only complete command streams, not arbitrary read() chunks.
        # Non-text bytes never silently become native control instructions.
        raw = self.capture.buffers[stream]
        binary = any(byte < 32 and byte not in (9, 10, 13) or byte == 127 for byte in raw[:4096])
        if binary:
            shown = repr(bytes(raw)) if len(raw) <= 128 else repr(bytes(raw[:64])) + ' …'
            return ['Non-text %s (%d observed bytes): %s; exact bytes in Debug.' % (stream, self.totals[stream], shown)]
        # A JSON output flag pertains to stdout, not a plain stderr error.
        # Some native human reports begin with e.g. [SYNTHETIC].
        structured = stream == 'stdout' and (_is_json(argv, text) and
            (not text.lstrip().startswith('[') or bool(re.match(r'^\s*\[\s*(?:\{|\[|"|\d|\]|true\b|false\b|null\b)', text)) or _json_requested(argv)))
        if structured:
            rows = _json_report(text, argv, verbose, self.purpose)
        elif not verbose and stream == 'stdout' and name == 'sg_readcap' and terminal.get('status') == 0:
            # Present the same strict capacity interpretation already used
            # by the procedure, without treating presentation as proof.
            # If the report is not recognized, keep its directly observed
            # fields rather than inventing missing values.
            result = SimpleNamespace(argv=argv, stdout=text, stderr=bytes(self.capture.buffers['stderr']).decode('utf-8', 'backslashreplace'),
                returncode=terminal['status'], timed_out=bool(terminal.get('timed_out')), interrupted=bool(terminal.get('interrupted')),
                truncated=bool(terminal.get('capture_truncated') or self.capture.truncated), skipped=bool(terminal.get('skipped')),
                actor_state=terminal.get('actor_state'), provenance=SimpleNamespace(simulated=self.simulated))
            from . import scsi_capacity
            try:
                capacity = scsi_capacity.parse(result)
            except runtime_errors.CheckError as exc:
                rows = text.splitlines()
                if len(argv) == 4 and set(argv[1:3]) == {'--long', '--readonly'}:
                    # An unrecognized/contradictory capacity response is
                    # important, not a reason to print a plausible compact
                    # capacity from a subset of inconsistent fields.
                    return [native_text(row, self.simulated).strip() for row in rows if row.strip()] + [
                        'Capacity interpretation incomplete: ' + text_formatting.safe_text(exc)]
            else:
                protection = ('protection information off' if not capacity.protection_enabled else
                    'protection information type %s' % (capacity.protection_type if capacity.protection_type is not None else 'unknown'))
                return ['Native capacity: %s bytes; %d-byte logical / %d-byte physical; %s' %
                        (format(capacity.data_bytes, ','), capacity.logical_bytes, capacity.physical_bytes, protection)]
        elif name == 'dd':
            # dd writes CR updates followed by actual final record/byte
            # counters. Keep the original final lines, alongside true errors.
            all_rows = text.replace('\r\n', '\n').replace('\r', '\n').splitlines()
            completion = command_output.dd_completion_text(text).splitlines()
            if completion:
                progress = [line for line in all_rows if re.match(r'^\s*\d+ bytes.*copied,', line)]
                keep = {line: index for index, line in enumerate(all_rows) if line in completion}
                rows = [line for index, line in enumerate(all_rows)
                        if (line not in progress and not re.search(r'records (in|out)$', line)) or keep.get(line) == index]
            else:
                rows = all_rows
        else:
            rows = text.splitlines()
        rows = [native_text(row, self.simulated) for row in rows if row.strip()]
        # A material failed attempt keeps its evidence, including failures
        # from state-changing work. Purpose-specific structured summaries
        # already selected their meaningful fields; don't trim them again.
        if not verbose and terminal.get('status') == 0 and name not in ('smartctl', 'fio'):
            rows = _normal_rows(rows, name)
        return rows

    def _material(self, terminal):
        status = terminal.get('status')
        smart = bool(self.argv and Path(self.argv[0]).name == 'smartctl')
        # smartctl's health/history exit bits are useful observations, not
        # ordinary process failures or an assertion of disk failure here.
        smart_health = smart and type(status) is int and status >= 0 and bool(status & 0xf8)
        return (smart_health or terminal.get('timed_out') or terminal.get('interrupted') or
                terminal.get('capture_truncated') or terminal.get('cleanup_causes') or terminal.get('native_warning_count') or
                terminal.get('actor_state') in ('unobserved', 'unresolved', 'kernel-blocked') and not terminal.get('skipped') or
                bool(set(terminal.get('failure_causes', ())) & {'path-or-media', 'access', 'timeout', 'evidence'}))

    def finish(self, terminal, command_id):
        try:
            stdout, stderr, truncated, omitted_frames = self.capture.materialize() if not self.capture_error else ('', '', True, 0)
        except Exception:
            self.capture_error = True
            stdout, stderr, truncated, omitted_frames = '', '', True, 0
        status = terminal.get('status', 'unknown')
        material = self._material(terminal)
        normal = self.mode == 'live' or material or self.capture_error and self.mode == 'report' or (self.mode == 'report' and status == 0 and not terminal.get('skipped'))
        output = []
        if normal and self.mode != 'live':
            output.append(Block(command_text(self.start), 'normal', 'normal', 'native_command', 'command'))
        for verbose in (False, True):
            if not verbose and not normal:
                continue
            level = 'verbose' if verbose else 'normal'
            observed_body = False
            if self.capture_error:
                output.append(Block('  Human native view unavailable; exact observed bytes in Debug.\n', level, level, 'warning'))
            for stream, text in (('stdout', stdout), ('stderr', stderr)):
                streamed = verbose and self.stream_modes[stream] == 'text'
                rows = [] if streamed else self._render_stream(stream, text, verbose, terminal)
                if not verbose and status == 0 and self.effect in ('persistence barrier', 'refreshes kernel partition state'):
                    # Successful quiet helpers have an explicit compact
                    # result below. Do not repeat a fixture's generic echo.
                    rows = [r for r in rows if r.strip() != self.tool + ' completed.']
                if rows:
                    observed_body = True
                    styled = ((row, 'warning' if diagnostic_row(row) or stream == 'stderr' and status != 0 else 'normal',
                               'raw' if verbose else 'text') for row in rows)
                    output.extend(native_blocks(styled, level))
                lost = self.totals[stream] - len(self.capture.buffers[stream])
                if streamed and stream in self.escaped_streams:
                    output.append(Block('  Non-text %s bytes escaped in the human view; exact bytes in Debug.\n' % stream,
                                        level, level, 'warning'))
                if lost > 0 and not self.capture_error and not streamed and not (stream == 'stdout' and self.capture.fio and omitted_frames and not truncated):
                    output.append(Block('  %s earlier %s bytes outside the human capture bound; exact observed bytes in Debug.\n' %
                                        (format(lost, ','), stream), level, level, 'warning'))
                if self.totals[stream] and not self.closed.get(stream):
                    output.append(Block('  %s stream completion not established.\n' % stream, level, level, 'warning'))
            flags = []
            for key, display in (('interrupted', 'interrupted'), ('timed_out', 'deadline reached'),
                                 ('skipped', 'skipped / not completed'), ('capture_truncated', 'native capture incomplete'),
                                 ('stalled', 'stalled')):
                if terminal.get(key):
                    flags.append(display)
            if terminal.get('stop_kind'):
                flags.append('stop: ' + label(terminal['stop_kind']))
            if terminal.get('actor_state') and terminal.get('actor_state') != 'terminated':
                flags.append('actor: ' + label(terminal['actor_state']))
            if truncated and not terminal.get('capture_truncated'):
                flags.append('human capture incomplete')
            duration = terminal.get('elapsed_seconds')
            if verbose and type(duration) in (float, int):
                flags.append('elapsed %.3fs' % duration)
            if verbose and terminal.get('paused_seconds'):
                flags.append('paused %.3fs' % terminal['paused_seconds'])
            if terminal.get('evidence_finalization_error'):
                flags.append('evidence finalization failed: ' + scalar(terminal['evidence_finalization_error']))
            if status == 0 and not flags and not material and not verbose:
                if not observed_body:
                    outcome = {'persistence barrier': 'Cache-flush command completed',
                               'refreshes kernel partition state': 'Partition refresh completed'}.get(self.effect, 'Command completed')
                    output.append(Block('  ' + outcome + '.\n', level, level))
                # A useful successful result needs no second exit-status
                # card. Stage evidence, not this native echo, proves work.
            else:
                status_line = '  Exit status: %s%s\n' % (scalar(status), ' | ' + '; '.join(flags) if flags else '')
                output.append(Block(status_line, level, level, 'warning' if status != 0 or material else 'secondary'))
            for key in ('stop_details', 'cleanup_causes'):
                if terminal.get(key):
                    for line in labelled_rows(terminal[key], label(key)):
                        output.append(Block('  ' + line + '\n', level, level, 'warning'))
        return output


class SurfaceView:
    """Presentation-only stage state. Coverage comes solely from ledger events."""
    def __init__(self, data):
        payload = data["payload"]
        self.key, self.total, self.logical = payload["key"], payload["surface_total"], payload["surface_logical"]
        self.target = data["target_epoch"]
        self.kind = {"zero": "persist", "read": "read", "compare": "compare"}[self.key]
        self.label = {"zero": "Full write", "read": "Full read", "compare": "Full compare"}[self.key]
        self.ranges = []
        self.shown = set()
        self.traversal = None
        self.cycle_ranges = []
        self.rate_samples = []
        self.last_command = None
        self.peak_done = 0

    @staticmethod
    def union(ranges, start, end):
        output = []
        for lo, hi in sorted([*ranges, (start, end)]):
            if output and lo <= output[-1][1]:
                output[-1] = (output[-1][0], max(hi, output[-1][1]))
            else:
                output.append((lo, hi))
        return output

    @property
    def confirmed(self):
        return sum(end - start for start, end in self.ranges)

    def begin_cycle(self, payload, timestamp):
        self.traversal = dict(payload, start=timestamp, paused=0.0)
        self.cycle_ranges = []
        for span in payload.get("retained", ()):
            if (isinstance(span, (list, tuple)) and len(span) == 2 and
                    all(type(v) is int for v in span) and 0 <= span[0] < span[1] <= self.total):
                self.ranges = self.union(self.ranges, *span)
                self.cycle_ranges = self.union(self.cycle_ranges, *span)
        self.traversal["previous_bytes"] = sum(hi - lo for lo, hi in self.cycle_ranges)
        self.reset_observation()
        self.label = {"zero": "Write", "read": "Read", "compare": "Compare"}[self.key]

    def accept(self, payload):
        if payload.get("step") != self.key or payload.get("kind") != self.kind:
            return
        start, length = payload.get("range_start"), payload.get("range_bytes")
        if type(start) is int and type(length) is int and 0 <= start < start + length <= self.total:
            self.ranges = self.union(self.ranges, start, start + length)
            if self.traversal:
                self.cycle_ranges = self.union(self.cycle_ranges, start, start + length)

    def invalidate(self, payload):
        """Forget only current overlapping proof; history stays in Debug."""
        if payload.get("step") != self.key or payload.get("kind") != self.kind:
            return
        start, length = payload.get("range_start"), payload.get("range_bytes")
        if type(start) is not int or type(length) is not int or not 0 <= start < start + length <= self.total:
            return
        end = start + length
        keep = []
        for lo, hi in self.ranges:
            if hi <= start or lo >= end:
                keep.append((lo, hi))
            else:
                if lo < start:
                    keep.append((lo, start))
                if hi > end:
                    keep.append((end, hi))
        self.ranges = keep
        if self.traversal:
            self.cycle_ranges = [(max(a, lo), min(b, hi)) for a, b in self.cycle_ranges
                                 for lo, hi in keep if max(a, lo) < min(b, hi)]
        self.reset_observation()

    def scope(self, view):
        from . import surface_recovery
        extent = surface_recovery.checked_extent(view.argv, self.logical)
        if extent is not None and extent.mode == self.key and extent.offset + extent.length <= self.total:
            return extent
        return None

    def reset_observation(self, key=None):
        self.last_command = key
        self.peak_done = 0
        self.rate_samples.clear()

    def provisional(self, obs, key, scope, spans, confirmed):
        """Keep a peak only for this worker. Never promote it to accepted intervals."""
        if key != self.last_command:
            self.reset_observation(key)
        done = obs.get("done") if isinstance(obs, dict) else None
        valid = (type(done) is int and type(obs.get("total")) is int
                 and 0 <= done <= scope.length == obs["total"])
        peak = not valid or done < self.peak_done
        if valid:
            self.peak_done = max(self.peak_done, done)
        observed = sum(hi - lo for lo, hi in self.union(spans, scope.offset, scope.offset + self.peak_done))
        if peak:
            self.rate_samples.clear()
            return observed, None, observed > confirmed
        elapsed = obs.get("elapsed")
        speed = None
        if type(elapsed) in (float, int) and math.isfinite(elapsed) and elapsed > 0:
            if self.rate_samples and elapsed < self.rate_samples[-1][1]:
                self.rate_samples.clear()
            self.rate_samples.append((observed, elapsed))
            self.rate_samples = self.rate_samples[-8:]
            first, start = self.rate_samples[0]
            if elapsed > start and observed > first:
                speed = (observed - first) / (elapsed - start)
            elif len(self.rate_samples) == 1 and observed > confirmed:
                speed = (observed - confirmed) / elapsed
        return observed, speed, False

    def progress_block(self, payload, active, timestamp=0):
        obs = payload.get("transfer")
        scopes = [(key, view.surface_scope) for key, view in active.items() if getattr(view, "surface_scope", None)]
        spans = self.cycle_ranges if self.traversal else self.ranges
        confirmed = sum(hi - lo for lo, hi in spans)
        observed, speed, peak = confirmed, None, False
        if len(scopes) == 1:
            key, scope = scopes[0]
            observed, speed, peak = self.provisional(obs, key, scope, spans, confirmed)
        # Unverified native bytes never increase the stage bar. They may
        # be shown separately as reported/in-flight, including while a
        # persistence or comparison obligation is still unproved.
        elapsed = confirmed / speed if speed and confirmed else None
        scope = dict(done=confirmed, total=self.total, reported=observed, peak=peak,
                     elapsed=elapsed, label=self.label, confirmed=True)
        if self.traversal:
            state = self.traversal
            elapsed = max(0.0, timestamp - state["start"] - state["paused"])
            fresh = confirmed - state["previous_bytes"]
            average = fresh / elapsed if fresh > 0 and elapsed > 0 else None
            scope.update(cycle=state["cycle"], cycles=state["cycles"], total=state["planned_bytes"],
                         rate=speed or average, active=state["active_seconds"] + elapsed, limit=state["seconds"])
            row = text_formatting.surface_progress(scope, 100)
        else:
            row = text_formatting.confirmed_transfer(confirmed, self.total, observed, elapsed, 100, self.label)
        return Block(row + "\n", role="activity", layout="task_progress", live_transfer=tuple(scope.items()))

    def terminal_block(self, payload):
        status = payload["status"]
        confirmed = self.confirmed
        percent = 100.0 * confirmed / self.total
        # Completion is the stage owner's fact. A mismatch stays conspicuous.
        total_verified = status == "COMPLETE" and confirmed == self.total
        suffix = " (%.2f%%)" % min(percent, 100.0 if total_verified else 99.99) if confirmed < self.total or total_verified else "; stage incomplete"
        body = "  %s  %s — %s / %s confirmed%s\n" % (
            "OK" if total_verified else
            "Coverage evidence incomplete" if status == "COMPLETE" else status, self.label,
            text_formatting.readable_bytes(confirmed), text_formatting.readable_bytes(self.total), suffix)
        if status != "COMPLETE":
            reason = payload.get("reason")
            if reason:
                body += "  " + text_formatting.safe_output(reason) + "\n"
        return Block(body, role="success" if total_verified or status == "SAMPLED" else "warning")


class NativeProjection:
    """Live/replay projection with bounded fresh-observation summaries."""
    def __init__(self):
        self.active = {}
        self.surface = None
        self.query_results = {}
        self.last_poll = None

    def compact_query(self, view, terminal, key, target):
        """Summarize repeated complete successful structured safety reports.

        This changes only presentation, not command execution, collection,
        supervision, raw evidence or semantic health/permission checks.
        Failures, malformed/partial observations and actual diagnostics retain
        the ordinary complete view. Store hashes, never another raw history.
        """
        poll = view.purpose == "Self-test poll"
        previous_poll = self.last_poll
        if poll:
            # A malformed, failed or interrupted observation also ends the
            # run of equal polls. The first good observation must reappear.
            self.last_poll = None
        if (view.tool not in ("lsblk", "smartctl") or not _json_requested(view.argv)
                or terminal.get("status") != 0 or view._material(terminal) or view.capture_error
                or terminal.get("skipped") or not all(view.closed.values())
                or view.totals["stderr"] or view.stream_modes["stdout"] != "deferred"):
            return None
        stdout, stderr, truncated, _omitted = view.capture.materialize()
        if truncated or stderr:
            return None
        try:
            obj = value_parsing.strict_json_loads(stdout)
        except (ValueError, TypeError, RecursionError):
            return None
        if not isinstance(obj, dict):
            return None
        if view.tool == "lsblk":
            if not isinstance(obj.get("blockdevices"), list) or not obj["blockdevices"]:
                return None
            fields = obj
        else:
            meta = obj.get("smartctl")
            if (not isinstance(meta, dict) or not isinstance(meta.get("output"), list)
                    or any(not isinstance(line, str) for line in meta["output"])
                    or command_output.smart_diagnostic_lines(obj, SimpleNamespace(stderr=""))):
                return None
            health = health_observation.decode_health(obj)
            if health.get("invalid") or health.get("passed") is not True or health.get("critical_warning"):
                return None
            # Preserve all non-volatile decoded fields, including unknown
            # new telemetry. The native body itself is retained in Debug.
            fields = {name: value for name, value in obj.items() if name not in ("smartctl", "local_time")}
            fields["smartctl version"] = {name: meta.get(name) for name in ("version", "svn_revision", "build_info")}
        fingerprint = lambda value: hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")).digest()
        digests = {name: fingerprint(value) for name, value in fields.items()}
        identity = (target, tuple(view.argv))
        previous = self.query_results.get(identity)
        if len(self.query_results) < 128 or identity in self.query_results:
            self.query_results[identity] = (digests, key, hashlib.sha256(stdout.encode("utf-8", "replace")).digest())
        if poll and view.tool == "smartctl":
            # SAS can convey progress only through smartctl's textual output.
            # Ignore the volatile timestamp, never a status or diagnostic.
            native = [line for line in meta["output"] if not line.startswith("Local Time is:")]
            self.last_poll = (identity, fingerprint(fields), fingerprint(native))
            if previous_poll == self.last_poll:
                return []
            # A decoded change (such as temperature) can accompany text-only
            # progress. Render both whenever the native response changes.
            if previous_poll is None or previous_poll[0] != identity or previous_poll[2] != self.last_poll[2]:
                return None
        if previous is None or view.purpose == "Final health read":
            return None
        old, prior, raw_digest = previous
        changes = sorted(name for name in old.keys() | digests.keys() if old.get(name) != digests.get(name))
        if view.tool == "lsblk" and changes:
            return None  # A changed inventory remains visible, not a stale summary.
        if not changes:
            rows = ["Fresh %s observation: %s as %s; exact response in Debug." %
                    ("inventory" if view.tool == "lsblk" else "decoded SMART",
                     "same native response" if raw_digest == hashlib.sha256(stdout.encode("utf-8", "replace")).digest()
                     else "same decoded fields", prior)]
        else:
            rows = smart_summary(obj, view.purpose or "Fresh SMART observation")
            rows.extend("Changed decoded field: " + label(name) for name in changes)
            # Report changed values, not only field names. If an extensive
            # change would no longer be compact, use the normal report.
            for name in changes:
                rows.extend(labelled_rows(fields[name], label(name)) if name in fields else [label(name) + ": no longer reported"])
            if sum(map(len, rows)) > 12000:
                return None
        rows.append("Exit status: 0")
        output = list(native_blocks(((row, 'secondary', 'text') for row in rows), "verbose"))
        if view.mode == "report":
            output.append(Block(command_text(view.start), "normal", "normal", "native_command", "command"))
            summary = smart_summary(obj, view.purpose) if view.tool == "smartctl" else rows[:1]
            output.extend(native_blocks(((row, 'secondary', 'text') for row in summary), "normal"))
        return output

    def feed(self, data, record_failure=False):
        kind = data['kind']
        payload, key = data['payload'], data['command_id']
        if kind in ("stage.start", "stage.terminal"):
            self.last_poll = None
        if kind == "stage.start" and payload.get("surface_total", 0) > 0:
            self.surface = SurfaceView(data)
            return None  # Standard stage heading.
        surface = self.surface if self.surface and self.surface.target == data["target_epoch"] else None
        if surface:
            if kind == "command.terminal" and surface.traversal:
                paused = payload.get("paused_seconds")
                if type(paused) in (float, int) and paused > 0:
                    surface.traversal["paused"] += paused
            if kind == "surface.traversal":
                surface.begin_cycle(payload, data["monotonic_seconds"])
                return (surface.progress_block({}, self.active, data["monotonic_seconds"]),)
            if kind == "surface.resume" and surface.traversal and payload.get("stage") == surface.key:
                return (surface.progress_block({}, self.active, data["monotonic_seconds"]),)
            if kind == "coverage.accepted":
                surface.accept(payload)
                if surface.traversal and payload.get("step") == surface.key and payload.get("kind") == surface.kind:
                    return (surface.progress_block({}, self.active, data["monotonic_seconds"]),)
            elif kind == "coverage.invalidated":
                surface.invalidate(payload)
                if surface.traversal and payload.get("step") == surface.key and payload.get("kind") == surface.kind:
                    return (surface.progress_block({}, self.active, data["monotonic_seconds"]),)
            if kind == "stage.terminal" and payload.get("key") == surface.key:
                self.surface = None
                return (surface.terminal_block(payload),)
            if kind == "message" and payload.get("layout") == "progress":
                return (surface.progress_block(payload, self.active, data["monotonic_seconds"]),)
        if kind not in ('command.start', 'command.output', 'command.stream_close', 'command.terminal'):
            return None
        if kind == 'command.start':
            view = self.active[key] = _NativeView(payload)
            blocks = list(view.start_blocks(key))
            if view.purpose == "Self-test poll":
                view.poll_start = blocks
                blocks = []
            if surface:
                view.surface_scope = surface.scope(view)
                # Only one ordinary principal transfer and one materially new
                # backend per stage. A repeated persistence success is internal
                # evidence; its attempted failure is always displayed.
                signature = (view.tool, view.purpose, view.effect,
                             tuple(a for a in view.argv if a.startswith("--ioengine=")))
                view.surface_repeat = signature in surface.shown
                view.surface_barrier = view.effect == "persistence barrier"
                view.surface_normal_hidden = bool(view.surface_barrier or view.surface_scope and view.surface_repeat)
                if view.surface_scope or view.surface_barrier:
                    surface.shown.add(signature)
                if surface.traversal and view.surface_repeat and (view.surface_scope or view.surface_barrier):
                    view.grouped_transfer = True
                    blocks = []
                if view.surface_normal_hidden:
                    blocks = [Block(b.text, "verbose", b.maximum, b.role, b.layout) if b.minimum == "normal" else b for b in blocks]
            return tuple(blocks)
        view = self.active.get(key)
        if view is None:
            return ()
        if payload.get('human_capture_failed'):
            view.capture_error = True
        prior = view.capture_error
        if kind == 'command.output':
            blocks = view.feed(payload)
        elif kind == 'command.stream_close':
            blocks = view.close(payload)
        else:
            self.active.pop(key)
            try:
                blocks = self.compact_query(view, payload, key, data["target_epoch"])
                if blocks is None:
                    blocks = view.finish(payload, key)
            except (ValueError, TypeError, RecursionError):
                view.capture_error = True
                blocks = view.finish(payload, key)
        if kind == "command.terminal" and blocks and getattr(view, "poll_start", None):
            blocks = list(view.poll_start) + list(blocks)
        if record_failure and view.capture_error and not prior:
            payload['human_capture_failed'] = True
        if surface:
            # Raw transfer refreshes are already captured by the typed task
            # row and complete Debug stream. Always retain diagnostics.
            blocks = [b for b in blocks if b.layout != "native_history" or b.role == "warning"]
            grouped = getattr(view, "grouped_transfer", False)
            if grouped and kind != "command.terminal":
                # Keep diagnostics even before command completion. Counters
                # and successful repeated command chatter belong in Debug.
                blocks = [b for b in blocks if b.role == "warning" or b.layout not in ("native_history", "native_output")]
            if kind == "command.terminal":
                abnormal = (payload.get("status") != 0 or view._material(payload) or view.capture_error or
                            payload.get("skipped") or any(b.role == "warning" for b in blocks))
                if abnormal:
                    # A recovery starts a new sequence. Show its actual
                    # transfer and persistence checks before grouping again.
                    surface.shown.clear()
                if grouped:
                    if not abnormal:
                        return ()
                    blocks.insert(0, Block(command_text(view.start), "verbose", "verbose", "native_command", "command"))
                if not abnormal:
                    if view.surface_scope or view.surface_barrier:
                        blocks = [b for b in blocks if b.minimum != "normal"]
                elif getattr(view, "surface_normal_hidden", False) and view.mode == "live":
                    blocks.insert(0, Block(command_text(view.start), "normal", "normal", "native_command", "command"))
        return tuple(blocks)



INCIDENT_ROLES = {
    "detected": ("Issue", "warning"),
    "diagnosing": ("Checking region", "recovery"),
    "localized": ("Location", "recovery"),
    "rechecking": ("Checking region", "recovery"),
    "remediating": ("Write + verify", "recovery"),
    "correcting": ("Write + verify", "recovery"),
    "verifying": ("Verifying", "activity"),
    "recovered": ("Recovered — continuing", "success"),
    "remediated": ("Remediated — continuing", "success"),
    "unresolved": ("Unresolved range", "warning"),
    "failed": ("Confirmed failure", "danger"),
    "unsafe": ("STOP — unsafe", "danger"),
}


def incident_rows(payload):
    """One heading per observed material transition, no prose deduplication."""
    state = payload.get('state')
    state = state if isinstance(state, str) else ''
    label, role = INCIDENT_ROLES.get(state, ("Incident " + text_formatting.safe_text(state or "updated"), "warning"))
    identifier = payload.get('id', payload.get('incident_id', '?'))
    rows = [(label + ' · ' + text_formatting.safe_text(identifier), role)]
    for key, title in (('reason', 'Reason'), ('confidence', 'Location'), ('evidence', 'Evidence')):
        value = payload.get(key)
        if isinstance(value, str) and value:
            rows.append(('  ' + title + ': ' + text_formatting.safe_text(value), "normal"))
    start, length = payload.get('range_start'), payload.get('range_bytes')
    corrective = state in ('correcting', 'remediating', 'remediated')
    known_range = type(start) is int and type(length) is int and start >= 0 and length > 0
    if known_range:
        title = "Investigation range (not write authority)" if corrective else "Range"
        rows.append(("  %s: %s–%s bytes (length %s)" % (title, start, start + length - 1, length), "normal"))
    if corrective:
        correction_start, correction_bytes = payload.get('correction_start'), payload.get('correction_bytes')
        detail = text_formatting.exact_parent_range(correction_start, correction_bytes)
        if known_range and detail and start <= correction_start < correction_start + correction_bytes <= start + length:
            if state == 'remediated':
                rows.append(("  Verified correction range: " + detail + "; original incident retained", "success"))
            else:
                rows.append(("  Authorized zero-write range: " + detail + "; write not yet verified", "danger"))
        else:
            rows.append(("  Correction range unavailable or inconsistent; inspect retained evidence", "warning"))
    causes = payload.get('causes')
    if isinstance(causes, (list, tuple)) and causes:
        rows.append(("  Causes: " + ", ".join(text_formatting.safe_text(item) for item in causes), "warning"))
    round_number, limit = payload.get('round'), payload.get('round_limit')
    if type(round_number) is int and type(limit) is int:
        budget = "  Recovery: %s/%s rounds" % (round_number, limit)
        remaining = payload.get('remaining_seconds')
        if type(remaining) in (int, float) and remaining >= 0:
            budget += " · %.0fs left" % remaining
        rows.append((budget, "normal"))
    if isinstance(payload.get('next_action'), str) and payload['next_action']:
        rows.append(("  Next: " + text_formatting.safe_text(payload['next_action']), "strong"))
    return rows

# Selected causal facts complement the ordinary procedure messages. Internal
# process, selector, repeated target-context, stream/hash, observation and
# bookkeeping records remain in Debug; their native evidence is above.
VERBOSE_FACTS = {
    'finding.created': ('Finding', ('id', 'category', 'state', 'summary')),
    'finding.transition': ('Finding update', ('finding_id', 'transition')),
    'coverage.accepted': ('Accepted coverage', ('kind', 'step', 'range_start', 'range_bytes', 'predicate')),
    'stage.accepted': ('Accepted stage evidence', ('step', 'predicate', 'limited')),
    'recovery.transition': ('Recovery', ('route', 'state', 'reason', 'status', 'repeat', 'step')),
    'capacity.readcap16': ('Native capacity assessment', ('conflicts', 'notes', 'status')),
    'target.layout_review': ('Observed target layout', ('path', 'usage_state', 'layout', 'planned_mutation')),
    'backend.read_range': ('Read route', ('backend', 'engine', 'offset', 'bytes', 'status')),
    'classification.review': ('Classification review', ('review',)),
    'plan.preservation_selection': ('Preservation selection', ('selected', 'reason')),
    'dialogue.resolved': ('Operator decision', ('canonical', 'disposition', 'reason')),
    'settings.selection': ('Setting selection', ('setting', 'name', 'selected', 'origin')),
    'settings.step_selection': ('Step selection', ('operation', 'selected')),
    'settings.step_parameter': ('Step setting', ('operation', 'parameter', 'selected')),
    'journal.capture_boundary': ('Recording boundary', ('meaning', 'previous_level', 'previous_last_synchronized_sequence')),
    'journal.close': ('Recording', ('status',)),
    'journal.segment_change': ('Recording change', ('old_level', 'new_level', 'meaning')),
    'inventory.terminal': ('Advisory inventory', ('provider', 'status', 'reason')),
}


def semantic_facts(data):
    spec = VERBOSE_FACTS.get(data['kind'])
    if not spec:
        return ''
    title, keys = spec
    facts = {key: data['payload'][key] for key in keys if key in data['payload'] and data['payload'][key] not in ('', None, [], {})}
    if data['kind'] == 'finding.transition' and isinstance(facts.get('transition'), dict):
        # The nested evidence repeats the actual native command and complete
        # internal observation provenance. Explain the transition, not the
        # ledger implementation; Debug retains the exact evidence graph.
        change = facts.pop('transition')
        facts.update({k: change[k] for k in ('state', 'resolution') if k in change})
    if data['kind'] == 'classification.review' and isinstance(facts.get('review'), dict):
        review = facts.pop('review')
        facts.update({k: review[k] for k in ('classification', 'selected', 'decision', 'reason', 'part', 'basis') if k in review})

    if not facts:
        return ''
    return ''.join('  ' + row + '\n' for row in labelled_rows(facts, title))
