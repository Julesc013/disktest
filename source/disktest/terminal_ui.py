"""Semantic terminal actions, input and event presentation."""
import argparse
import contextlib
import copy
import dataclasses
import datetime
import errno
import fcntl
import io
import json
import math
import os
import re
import selectors
import shlex
import shutil
import signal
import sys
import termios
import threading
import time
from dataclasses import dataclass
from typing import Tuple

from . import command_output
from . import control_state
from . import events as events_module
from . import recording
from . import runtime_errors
from . import text_formatting
from . import transcript


# ANSI SGR roles are presentation only. Keep default foreground for important
# values so the user's light/dark terminal palette remains authoritative.
# Reference: https://invisible-island.net/xterm/ctlseqs/ctlseqs.html (SGR).
UI_PALETTE = {
    "normal": "", "strong": "1", "section": "1;36", "command": "90", "native_command": "90",
    "success": "1;32", "warning": "1;33", "danger": "1;31",
    "recovery": "1;35", "activity": "1;36", "secondary": "2",
}


UI_LEVEL_ROLES = {"PASS": "success", "WARN": "warning", "FAIL": "danger",
                  "STEP": "strong", "RECOVERY": "recovery", "WAIT": "activity"}


UI_STATE_ROLES = {"ON": "strong", "AUTO": "strong", "REQUIRED": "strong",
                  "OFF": "secondary", "UNSUPPORTED": "warning", "PROHIBITED": "danger",
                  "BLOCKED": "warning", "AVAILABLE": "strong", "RESOLVED": "success",
                  "COMPLETE": "success", "PASS": "success", "FAILED": "danger",
                  "SKIPPED": "warning", "INCOMPLETE": "warning", "RUNNING": "activity"}


DISPLAY_MAX_COLUMNS = 100  # Historical compatibility constant; current terminal width is uncapped.


NORMAL_NATIVE_LINES = 8


@dataclass(frozen=True)
class UIAction:
    """A displayed action identifier, never an execution capability."""
    key: str
    label: str
    mnemonic: str = ""
    aliases: Tuple[str, ...] = ()


@dataclass(frozen=True)
class UIPanel:
    """One question projected into either keyboard or line interaction."""
    label: str
    actions: Tuple[UIAction, ...] = ()
    default: str = ""
    escape: str = "back"
    show_choices: bool = True
    input_hint: str = ""


@dataclass(frozen=True)
class InputEvent:
    kind: str
    text: str = ""


class TerminalInputDecoder:
    """Bounded byte decoder; partial escape/UTF-8 bytes never become Yes.

    This distinguishes advertised bracketed paste. Unbracketed paste cannot
    universally be distinguished from typing, so fresh input generations and
    protected defaults remain necessary independent boundaries.
    """
    ESCAPE_WAIT = 0.20
    UTF8_WAIT = 0.50
    PASTE_WAIT = 3.0
    LIMIT = 8192
    KEYS = {
        b'\x1b[A': 'previous', b'\x1b[B': 'next', b'\x1b[C': 'next', b'\x1b[D': 'previous',
        b'\x1bOA': 'previous', b'\x1bOB': 'next', b'\x1bOC': 'next', b'\x1bOD': 'previous',
        b'\x1b[Z': 'previous', b'\x1b[H': 'home', b'\x1b[F': 'end',
        b'\x1bOH': 'home', b'\x1bOF': 'end', b'\x1b[1~': 'home', b'\x1b[4~': 'end',
        b'\x1b[3~': 'delete',
    }

    def __init__(self):
        self.clear()

    def clear(self):
        self.pending = b''
        self.since = None
        self.pasting = False
        self.paste_rejected = False
        self.last_cr = False

    def feed(self, data=b'', now=None):
        now = time.monotonic() if now is None else now
        if data and not self.pending:
            self.since = now
        self.pending += data
        events = []
        while self.pending or self.pasting:
            age = now - (self.since if self.since is not None else now)
            if self.pasting:
                end = self.pending.find(b'\x1b[201~')
                if end >= 0:
                    if not self.paste_rejected:
                        events.append(InputEvent('paste', self.pending[:end].decode('utf-8', 'replace')))
                    self.pending = self.pending[end + 6:]
                    self.pasting = self.paste_rejected = False
                    self.since = now
                    continue
                if len(self.pending) > self.LIMIT:
                    self.pending = self.pending[-5:]
                    self.paste_rejected = True
                    events.append(InputEvent('discard', 'Paste exceeds the input limit'))
                if age >= self.PASTE_WAIT:
                    self.clear()
                    events.append(InputEvent('discard', 'Incomplete paste discarded'))
                break
            if self.pending.startswith(b'\x1b[200~'):
                self.pending = self.pending[6:]
                self.pasting = True
                self.since = now
                continue
            if len(self.pending) > self.LIMIT:
                self.clear()
                events.append(InputEvent('discard', 'Queued input exceeds the input limit'))
                break
            if self.pending.startswith(b'\x1b'):
                matched = next((key for key in self.KEYS if self.pending.startswith(key)), None)
                if matched:
                    events.append(InputEvent(self.KEYS[matched]))
                    self.pending = self.pending[len(matched):]
                    self.since = now
                    continue
                prefixes = tuple(self.KEYS) + (b'\x1b[200~', b'\x1b[201~')
                if any(key.startswith(self.pending) for key in prefixes) and age < self.ESCAPE_WAIT:
                    break
                if self.pending == b'\x1b':
                    events.append(InputEvent('escape'))
                    self.pending = b''
                elif self.pending.startswith(b'\x1b['):
                    final = next((index for index in range(2, len(self.pending))
                                  if 0x40 <= self.pending[index] <= 0x7e), None)
                    if final is None and age < self.ESCAPE_WAIT and len(self.pending) < 64:
                        break
                    self.pending = self.pending[final + 1:] if final is not None else b''
                    events.append(InputEvent('discard', 'Unsupported or incomplete key sequence'))
                else:
                    count = 3 if self.pending.startswith(b'\x1bO') else 2
                    if len(self.pending) < count and age < self.ESCAPE_WAIT:
                        break
                    self.pending = self.pending[count:]
                    events.append(InputEvent('discard', 'Unsupported key sequence'))
                self.since = now
                continue
            byte = self.pending[0]
            if byte < 128:
                self.pending = self.pending[1:]
                if byte == 10 and self.last_cr:
                    self.last_cr = False
                    continue
                self.last_cr = byte == 13
                if byte in (10, 13):
                    events.append(InputEvent('enter'))
                elif byte == 9:
                    events.append(InputEvent('next'))
                elif byte in (8, 127):
                    events.append(InputEvent('backspace'))
                elif byte == 21:
                    events.append(InputEvent('clear'))
                elif byte == 3:
                    events.append(InputEvent('interrupt'))
                elif byte == 4:
                    events.append(InputEvent('eof'))
                elif byte >= 32:
                    events.append(InputEvent('text', chr(byte)))
                self.since = now
                continue
            length = 2 if 0xc2 <= byte <= 0xdf else 3 if 0xe0 <= byte <= 0xef else 4 if 0xf0 <= byte <= 0xf4 else 1
            if len(self.pending) < length and age < self.UTF8_WAIT:
                break
            try:
                text = self.pending[:length].decode('utf-8', 'strict')
                if len(self.pending) < length:
                    raise UnicodeError('Incomplete UTF-8')
            except UnicodeError:
                events.append(InputEvent('discard', 'Invalid or incomplete UTF-8 input'))
                self.pending = self.pending[length:]
            else:
                events.append(InputEvent('text', text))
                self.pending = self.pending[length:]
            self.since = now
        if not self.pending and not self.pasting:
            self.since = None
        return events


class ControlInput:
    """Own a prompt's terminal mode and translate bytes into semantic choices.

    Runner may feed bytes from its own selector; this class never owns a
    process, grants authority, or blocks in feed/poll. Each reset starts a new
    input generation with a safe default and discards old queued responses.
    """
    def __init__(self, ui, panel, fd, keyboard, trace_owner=""):
        self.ui, self.fd, self.keyboard = ui, fd, keyboard
        self.trace_owner = trace_owner
        self.show_navigation = bool(trace_owner or not getattr(ui, "_keyboard_help_shown", False))
        if keyboard:
            ui._keyboard_help_shown = True
        self.decision_id = ui._new_dialogue_id() if trace_owner else ""
        self.decision_attempt = 0
        self.decision_open = False
        self.control_schema = 1
        self.saved_termios = None
        self.closed = False
        self.rows = 0
        self.size = None
        self.decoder = TerminalInputDecoder()
        self.line_buffer = b''
        try:
            if keyboard:
                self.saved_termios = termios.tcgetattr(fd)
                mode = copy.deepcopy(self.saved_termios)
                mode[0] &= ~(termios.ICRNL | termios.INLCR | termios.IGNCR | termios.IXON)
                mode[3] &= ~(termios.ICANON | termios.ECHO)
                mode[6][termios.VMIN], mode[6][termios.VTIME] = 1, 0
                # Ctrl+C remains a signal. Suspend is not an untracked escape
                # from the terminal restoration/worker-custody boundary.
                mode[6][termios.VSUSP] = b'\x00'
                termios.tcsetattr(fd, termios.TCSANOW, mode)
                ui._emit('\x1b[?2004h')
            ui._control = self
            self.reset(panel.label, panel.actions, panel.default, panel.escape, panel.show_choices, panel.input_hint)
        except BaseException:
            try:
                self.close()
            except BaseException as cleanup:
                self.ui._fallback('Terminal cleanup also failed after the original input error: ' +
                                  text_formatting.safe_text(str(cleanup)) + '\n')
            raise

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        self.close()

    def reset(self, label, choices, default='no', escape='back', show_choices=True, input_hint='', *, keep_focus=False):
        focused = default
        if keep_focus and self.panel.label == label and self.panel.actions:
            focused = self.panel.actions[self.navigation_focus].key
        self.resolve_decision(None, None, 'refreshed')
        self.end_region()
        self.panel = self.ui.panel(label, choices, default, escape, show_choices, input_hint)
        self.decoder.clear()
        self.line_buffer = b''
        self.text, self.cursor = '', 0
        keys = [action.key for action in self.panel.actions]
        if self.trace_owner == 'runner-control' and 'details' in keys:
            # Preserve the older recorded generations when verifying old
            # captures; the revised initial Resume and Escape contract has
            # its own schema, including the subsequent Quit confirmation.
            self.control_schema = ((6 if "skip" in keys and "finish" in keys else 5 if "finish" in keys
                                    else 4 if "skip" in keys else 7)
                                   if default == "yes" else (3 if "finish" in keys else 2))
        if focused not in keys:
            focused = default
        self.focus = keys.index(focused) if focused in keys else 0
        self.navigation_focus = self.focus
        self.notice = ''
        self.ui._input_generation += 1
        self.generation = self.ui._input_generation
        try:
            termios.tcflush(self.fd, termios.TCIFLUSH)
        except (OSError, termios.error):
            pass
        if self.trace_owner:
            self.decision_attempt += 1
            self.decision_open = True
            self.ui.event('dialogue.presented', {'decision_id': self.decision_id, 'attempt': self.decision_attempt,
                'input_generation': self.generation, 'owner': self.trace_owner, 'label': str(label),
                'default': str(default), 'escape': self.panel.escape,
                'actions': [dataclasses.asdict(action) for action in self.panel.actions],
                'hint': '', 'help': '', 'requires_quit_confirmation': label == 'Resume this run',
                'quit_confirmation': label == 'Quit this run?',
                'scope': 'Control of already owned or approved work; no new approval or coverage',
                **({'control_schema': self.control_schema} if self.control_schema >= 2 else {})}, 'debug')
        self.render()

    def resolve_decision(self, submitted, canonical, disposition='accepted', reason=''):
        """Identify direct supervisor control decisions without approving effects."""
        if not self.decision_open:
            return
        self.decision_open = False
        self.ui.event('dialogue.resolved', {'decision_id': self.decision_id, 'attempt': self.decision_attempt,
            'input_generation': self.generation, 'owner': self.trace_owner, 'disposition': disposition,
            'submitted': None if submitted is None else text_formatting.safe_text(str(submitted)),
            'canonical': canonical, 'reason': text_formatting.safe_text(str(reason)),
            **({'control_schema': self.control_schema} if self.control_schema >= 2 else {})}, 'debug')

    def end_region(self):
        if self.rows:
            self.ui._emit('\n')
        self.rows = 0

    def render(self):
        if self.closed:
            return
        if self.ui._progress_active:
            self.ui.finish_progress()
        self.ui._refresh_terminal()
        if not self.keyboard:
            if not self.rows:
                if self.panel.input_hint:
                    self.ui.text(self.panel.input_hint, role='secondary', minimum='concise', control=True)
                if self.panel.show_choices and self.panel.actions:
                    self.ui.text(self.ui.choice_text(self.panel), role='strong', minimum='concise', control=True)
                prompt = self.ui.prompt_text(self.panel)
                rows = text_formatting.wrap_cells(text_formatting.safe_text(prompt), self.ui.width)
                if text_formatting.display_cells(rows[-1]) < self.ui.width:
                    rows[-1] += ' '
                self.ui._emit(self.ui._role('\n'.join(rows), 'section'))
                self.rows = 1
            return
        width = self.ui.width
        rows = []
        styled_rows = {}
        escape = ('stay here' if self.panel.escape == 'stay' else
                  'No' if self.panel.escape == 'no' else 'Back')
        if self.notice:
            rows.extend(text_formatting.wrap_cells(self.notice, width))
        if self.panel.actions:
            help_line = 'Arrows/Tab: focus | Enter: select | Esc: ' + escape
            if self.show_navigation:
                rows.extend(text_formatting.wrap_cells(help_line, width))
            if self.panel.show_choices:
                wrapped = text_formatting.wrap_role_spans(self.ui.choice_spans(self.panel, self.focus), width)
                for runs in wrapped:
                    styled_rows[len(rows)] = "".join(self.ui._role(text, role) for text, role in runs)
                    rows.append("".join(text for text, _role in runs))
            selected = self.panel.actions[self.focus].key
        else:
            if self.show_navigation:
                rows.extend(text_formatting.wrap_cells('Enter: accept | Esc: ' + escape, width))
            selected = self.panel.default
        if self.panel.input_hint:
            rows.extend(text_formatting.wrap_cells(text_formatting.safe_text(self.panel.input_hint), width))
        prompt_start = len(rows)
        rows.extend(text_formatting.wrap_cells(text_formatting.safe_text(self.ui.prompt_text(self.panel, selected) + self.text), width))
        if not self.text and text_formatting.display_cells(rows[-1]) < width:
            rows[-1] += ' '
        size = (width, self.ui.height)
        if self.rows and self.size != size:
            # Reflow makes old cursor coordinates unreliable. Retain history
            # and begin a new owned region, never clear the terminal screen.
            self.end_region()
        old_rows = self.rows
        if old_rows:
            self.ui._emit('\r' + '\x1b[1A' * (old_rows - 1))
        total = max(old_rows, len(rows))
        for index in range(total):
            row = rows[index] if index < len(rows) else ''
            self.ui._emit('\r\x1b[2K' + (self.ui._role(row, 'section') if index >= prompt_start else styled_rows.get(index, row)) + ('\n' if index + 1 < total else ''))
        if total > len(rows):
            self.ui._emit('\x1b[1A' * (total - len(rows)))
        self.rows, self.size = len(rows), size

    def _lookup(self, value):
        value = value.lower()
        return next((action.key for action in self.panel.actions
                     if value in (action.key.lower(), action.label.lower(), action.mnemonic.lower()) + action.aliases and value), None)

    def _discard(self, message):
        self.text, self.cursor = '', 0
        keys = [action.key for action in self.panel.actions]
        self.focus = keys.index(self.panel.default) if self.panel.default in keys else 0
        self.navigation_focus = self.focus
        self.notice = message + '; choose again.'
        self.render()

    def feed(self, data, now=None):
        if self.closed or self.generation != self.ui._input_generation:
            return None
        if not self.keyboard:
            self.line_buffer = (self.line_buffer + data)[-TerminalInputDecoder.LIMIT:]
            if b'\n' not in self.line_buffer:
                return None
            answer, tail = self.line_buffer.split(b'\n', 1)
            self.line_buffer = b''
            if b'\n' in tail or b'\x1b[200~' in answer:
                self.end_region()
                self.ui.text('Queued or pasted choices discarded; enter one fresh response.', role='warning')
                self.render()
                return None
            self.end_region()
            value = answer.decode('utf-8', 'replace').strip()
            matched = self._lookup(value)
            return matched if matched is not None else value
        events = self.decoder.feed(data, now)
        if sum(event.kind == 'enter' for event in events) > 1:
            self.decoder.clear()
            self._discard('Multiple queued submissions discarded')
            return None
        pasted = any(event.kind == 'paste' for event in events)
        for event in events:
            kind = event.kind
            if kind == 'interrupt':
                raise KeyboardInterrupt()
            if kind == 'eof':
                raise EOFError()
            if kind == 'escape':
                self.end_region()
                return '\x1b'
            if kind == 'enter':
                if pasted:
                    continue
                value = (self._lookup(self.text) or self.text) if self.text else (self.panel.actions[self.focus].key if self.panel.actions else self.panel.default)
                self.decoder.clear()
                self.end_region()
                return value
            if kind == 'paste':
                if self.panel.actions:
                    self._discard('Pasted text cannot select an action')
                else:
                    clean = ''.join(char for char in event.text if char.isprintable())
                    self.text = (self.text[:self.cursor] + clean + self.text[self.cursor:])[:TerminalInputDecoder.LIMIT]
                    self.cursor = min(len(self.text), self.cursor + len(clean))
                continue
            if kind == 'discard':
                self._discard(event.text)
                self.decoder.clear()
                return None
            if kind in ('next', 'previous') and self.panel.actions:
                self.focus = (self.focus + (1 if kind == 'next' else -1)) % len(self.panel.actions)
                self.navigation_focus = self.focus
                self.text, self.cursor = '', 0
                self.notice = ''
            elif kind == 'text':
                self.text = (self.text[:self.cursor] + event.text + self.text[self.cursor:])[:TerminalInputDecoder.LIMIT]
                self.cursor = min(len(self.text), self.cursor + len(event.text))
                match = self._lookup(self.text)
                if match:
                    self.focus = next(index for index, action in enumerate(self.panel.actions) if action.key == match)
                self.notice = ''
            elif kind == 'backspace' and self.cursor:
                self.text = self.text[:self.cursor - 1] + self.text[self.cursor:]
                self.cursor -= 1
            elif kind == 'clear':
                self.text, self.cursor = '', 0
            elif kind == 'home':
                self.cursor = 0
            elif kind == 'end':
                self.cursor = len(self.text)
            elif kind == 'delete':
                self.text = self.text[:self.cursor] + self.text[self.cursor + 1:]
        if events or not self.rows or self.size != (self.ui.width, self.ui.height):
            self.render()
        return None

    def poll(self, now=None):
        self.ui._refresh_terminal()
        if not self.rows:
            self.render()
        return self.feed(b'', now)

    def read(self):
        with selectors.DefaultSelector() as selector:
            selector.register(self.fd, selectors.EVENT_READ)
            while True:
                for _key, _mask in selector.select(0.05):
                    try:
                        data = os.read(self.fd, 4096)
                    except OSError as exc:
                        if exc.errno == errno.EIO:
                            raise EOFError() from exc
                        raise
                    if not data:
                        raise EOFError()
                    value = self.feed(data)
                    if value is not None:
                        return value
                value = self.poll()
                if value is not None:
                    return value

    def close(self):
        if self.closed:
            return
        self.closed = True
        first = None
        try:
            self.end_region()
        except BaseException as exc:
            first = exc
        try:
            if self.saved_termios is not None:
                try:
                    termios.tcsetattr(self.fd, termios.TCSANOW, self.saved_termios)
                except (OSError, termios.error):
                    self.ui._fallback('Terminal input ended; saved terminal mode could not be restored.\n')
                self.ui._emit('\x1b[?2004l')
        except BaseException as exc:
            if first is None:
                first = exc
        finally:
            if getattr(self.ui, '_control', None) is self:
                self.ui._control = None
        try:
            self.resolve_decision(None, None, 'control-closed')
        except BaseException as exc:
            if first is None:
                first = exc
        if first is not None:
            raise first


class UI:
    """Shared permanent transcript plus terminal-only input, style and live redraw."""
    def __init__(self, color="auto", stream=None, output="normal", progress="auto", log=None, input_mode="auto", internal_log=None):
        self.stream = stream if stream is not None else sys.stdout
        self.output_failed = False
        self.log_failed = False
        self._log = log
        self.events = log.events if log is not None else events_module.EventStream()
        self.internal_log = internal_log
        if internal_log is not None:
            internal_log.events = self.events
            self.events.add_sink(internal_log.accept_event)
        self.events.add_sink(self._display_event)
        self.machine_stream = self.stream
        self.control_stream = None
        self.silent_control_stream = None
        self._output_frozen = False
        self.completed_execution = None
        self.report_delivery = None
        self.target_session_id = ""
        self.sink_timeout = 2.0
        self.output = output
        self.quiet_depth = 0
        self.minimum = "concise"
        self.presentation_purpose = ''
        self.control_required = False
        self.color_mode = color
        self.progress_mode = progress
        self.input_mode = input_mode
        self._control = None
        self._input_generation = 0
        self._decision_sequence = 0
        self.width = 80
        self.height = 24
        self.color = False
        self.live = False
        self._line_open = False
        self._progress_active = False
        self._progress_width = None
        self._progress_observation = None
        self._progress_checkpoint_at = None
        self._progress_retention = transcript.ProgressRetention()
        self._progress_last_record = None
        self._progress_last_shown = None
        self._progress_showed_count = False
        self._last_transfer_at = None
        self._refresh_terminal()
        self.events.terminal_coalescing = self._terminal_coalescing

    def _terminal_coalescing(self, layout):
        self._refresh_terminal()
        human_screen = self.output in ('concise', 'normal', 'verbose') or self.output == 'debug' and self.control_stream is not None
        return self.live and human_screen and (layout != 'progress' or not self.quiet_depth)

    @property
    def log(self):
        return self._log

    @log.setter
    def log(self, value):
        previous = getattr(self, '_log', None)
        if hasattr(self, 'events'):
            if previous is not None:
                self.events.remove_sink(previous.accept_event)
            if value is not None:
                value.events = self.events
                self.events.add_sink(value.accept_event)
        self._log = value

    def event(self, kind, payload=None, category='display', command_id=''):
        try:
            return self.events.emit(kind, payload, category, command_id)
        except (runtime_errors.CheckError, OSError, ValueError) as exc:
            self.log_failed = self.log_failed or recording.failed(self)
            if not self.log_failed:
                self.output_failed = True
            self._fallback(('AUDIT LOG FAILED' if self.log_failed else 'AUDIT OUTPUT FAILED') + ': no new work is permitted; settle current custody.\n')
            raise runtime_errors.CheckError('Application event delivery failed: ' + str(exc)) from exc

    @property
    def audit_failed(self):
        return self.output_failed or self.log_failed or recording.failed(self)

    def _display_event(self, event):
        """Deliver the same permanent projection as EvidenceLog, once."""
        if self.output_failed:
            return
        try:
            if self.output == 'debug':
                self._write_stream(self.machine_stream, event.json_line)
                if self.control_stream is None:
                    return
                # Interactive controls belong to the terminal, not JSONL.
                level = 'normal'
            elif self.output == 'none':
                if self.control_stream is None and self.silent_control_stream is None:
                    return
                payload = event.as_dict()['payload']
                if not (payload.get('control_required') or payload.get('result_guidance')):
                    return
                level = 'concise'
            else:
                level = self.output
            for pending in self._progress_retention.boundary(event.kind):
                self._render_human(*pending)
            for body, style in events_module.render_records(event, level):
                if not body:
                    continue
                if style.get('layout') in ('progress', 'task_progress'):
                    self._progress_last_record = body, style
                durable, transient = self._progress_retention.observe((body, style), event.terminal_coalescing)
                for row, metadata in durable:
                    self._render_human(row, metadata)
                if transient is not None:
                    row, metadata = transient
                    if metadata.get('layout') != 'task_progress' or self._control is None:
                        if event.kind == 'coverage.invalidated':
                            metadata = dict(metadata, progress_force=True)
                        self._draw_progress(row, metadata)
            if event.kind != 'progress.boundary':
                self._restore_surface_row()
        except (OSError, ValueError) as exc:
            self.output_failed = True
            self._fallback("AUDIT OUTPUT FAILED: no new work is permitted; settle current custody.\n")
            raise runtime_errors.CheckError("Terminal event delivery failed: " + str(exc)) from exc

    def _render_human(self, body, metadata):
        """Terminal adaptation only; never selects different words or facts."""
        self._refresh_terminal()
        if self._control is not None:
            self._control.end_region()
        self._clear_progress_row()
        role = metadata.get('role') or 'normal'
        layout = metadata.get('layout', 'text')
        if layout == 'control-panel':
            rows = metadata.get('rows', ())
            # Fit complete rows before framing. A long identifier, narrow
            # terminal/viewport or unavailable glyph set gets the ordinary
            # cell-aware text rows; no token is clipped to make a box fit.
            logical = [(self._terminal_text(row.rstrip('\n')), style) for row, style in rows]
            inner = max((text_formatting.display_cells(row) for row, _style in logical), default=0)
            if (logical and self.unicode_cells and inner + 4 <= self.width
                    and len(logical) + 2 < self.height):
                top = '╭' + '─' * (inner + 2) + '╮\n'
                bottom = '╰' + '─' * (inner + 2) + '╯\n'
                self._emit(top)
                for line, row_style in logical:
                    label = '  ' + row_style.get('label', '') + ' '
                    painted = (self._role(label, 'section') +
                               self._role(line[len(label):], row_style['role'])) if line.startswith(label) else line
                    padding = ' ' * (inner - text_formatting.display_cells(line))
                    self._emit('│ ' + painted + padding + ' │\n')
                self._emit(bottom)
            else:
                for row, style in rows:
                    self._render_human(row, style)
            return
        def style(text):
            if layout == 'field' and metadata.get('label'):
                prefix = '  ' + metadata['label'] + ' '
                if text.startswith(prefix):
                    return self._role(prefix, 'section') + self._role(text[len(prefix):], role)
            if layout == 'status' and metadata.get('prefix') and text.startswith(metadata['prefix']):
                return self._role(metadata['prefix'], 'secondary') + self._role(text[len(metadata['prefix']):], role)
            if layout == 'result':
                return ''.join(self._role(line, role if index == 3 else 'section' if index == 1 else 'normal')
                               for index, line in enumerate(text.splitlines(keepends=True)))
            return self._role(text, role)
        if not self._is_tty or layout in ('raw', 'command'):
            self._emit(style(body))
            return
        # Multiline logical records (e.g. a result card) use a hanging indent.
        # Preserve exact identifiers/commands, allowing hardware soft wrap
        # rather than splitting an unbreakable copyable token.
        rendered = []
        for line in body.splitlines(keepends=True):
            ending = '\n' if line.endswith('\n') else ''
            logical = line[:-1] if ending else line
            if not logical or text_formatting.display_cells(logical) <= self.width:
                rendered.append(logical + ending)
                continue
            if set(logical) == {'-'}:
                rendered.append('-' * self.width + ending)
                continue
            indent = len(logical) - len(logical.lstrip(' '))
            match = re.match(r'^(\s*[^:]{1,30}:\s+)', logical) if logical.startswith('  ') else None
            hanging = len(match.group(1)) if match else min(indent + 2, 6)
            if hanging > self.width // 2:
                hanging = min(4, self.width // 4)
            initial = ' ' * min(indent, self.width // 4)
            subsequent = ' ' * hanging
            rendered.append('\n'.join(text_formatting.wrap_cells(
                logical.lstrip(), self.width, initial, subsequent, preserve_tokens=True)) + ending)
        self._emit(style(''.join(rendered)))

    def _write_stream(self, stream, text):
        """Bound pipe/terminal backpressure without a writer thread or spool."""
        try:
            fd = stream.fileno()
        except (AttributeError, OSError, ValueError, io.UnsupportedOperation):
            stream.write(text)
            stream.flush()
            return
        encoding = getattr(stream, 'encoding', None) or 'utf-8'
        data = text.encode(encoding, 'backslashreplace')
        previous = fcntl.fcntl(fd, fcntl.F_GETFL)
        selector = selectors.SelectSelector()
        deadline = time.monotonic() + self.sink_timeout
        try:
            fcntl.fcntl(fd, fcntl.F_SETFL, previous | os.O_NONBLOCK)
            selector.register(fd, selectors.EVENT_WRITE)
            offset = 0
            while offset < len(data):
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise OSError(errno.ETIMEDOUT, 'terminal/pipe sink did not accept its bounded record')
                try:
                    count = os.write(fd, data[offset:])
                    if count <= 0:
                        raise OSError(errno.EIO, 'terminal/pipe sink made no progress')
                    offset += count
                except (BlockingIOError, InterruptedError):
                    selector.select(min(0.05, remaining))
        finally:
            selector.close()
            fcntl.fcntl(fd, fcntl.F_SETFL, previous)

    @property
    def output(self):
        return self._output

    @output.setter
    def output(self, value):
        if value not in events_module.DISPLAY_LEVELS:
            raise runtime_errors.CheckError("Unknown display level: " + str(value))
        if self._output_frozen and not self.output_change_allowed(value):
            raise runtime_errors.CheckError("Machine and human output cannot replace one another during an invocation; choose --output at startup")
        self._output = value

    def output_change_allowed(self, value):
        """Human detail can change; the invocation's stream representation cannot."""
        return value in events_module.DISPLAY_LEVELS and (value == 'debug') == self.debug

    def freeze_output(self):
        self._output_frozen = True

    def use_document_stdout(self):
        """Route a single machine document to stdout, all presentation to stderr."""
        if self.debug:
            raise runtime_errors.CheckError("A machine document and a debug JSONL stream are mutually exclusive")
        self.stream = sys.stderr
        self.freeze_output()

    def write_document(self, data):
        try:
            self._write_stream(self.machine_stream, json.dumps(data, indent=2, sort_keys=True,
                               ensure_ascii=True, allow_nan=False) + "\n")
        except (OSError, ValueError) as exc:
            self.output_failed = True
            self._fallback("Machine document delivery failed; the output may be incomplete.\n")
            raise runtime_errors.CheckError("Machine document delivery failed: " + str(exc)) from exc

    @property
    def debug(self):
        return self.output == "debug"

    @property
    def show_native(self):
        return self.output in ("verbose", "debug")

    @property
    def detailed(self):
        return self.output in ("verbose", "debug")

    def _refresh_terminal(self):
        stream = (self.control_stream if self.output == 'debug' and self.control_stream is not None else
                  self.silent_control_stream if self.output == 'none' and self.silent_control_stream is not None else self.stream)
        try:
            tty = bool(stream.isatty())
        except (AttributeError, OSError, ValueError):
            tty = False
        try:
            size = os.get_terminal_size(stream.fileno()) if tty else shutil.get_terminal_size((80, 24))
        except (AttributeError, OSError, ValueError):
            size = shutil.get_terminal_size((80, 24))
        self._is_tty = tty
        self.width = max(1, size.columns if size.columns > 0 else 80)
        self.height = max(1, size.lines if size.lines > 0 else 24)
        term = os.environ.get("TERM", "").lower()
        known_ansi = term.startswith(("xterm", "screen", "tmux", "rxvt", "linux", "ansi", "vt100", "vt102", "vt220", "cygwin", "foot", "alacritty", "wezterm", "kitty", "st-"))
        self.keyboard_available = tty and known_ansi and self.input_mode != 'line' and self.width >= 32 and self.height >= 4
        auto_color = tty and known_ansi and not term.startswith(("vt100", "vt102", "vt220")) and "NO_COLOR" not in os.environ
        self.color = self.color_mode == "always" or (self.color_mode == "auto" and auto_color)
        self.live = tty and known_ansi and self.progress_mode != "plain" and self.width >= 32 and self.height >= 3
        self.unicode_cells = False
        if tty and known_ansi and not term.startswith(("vt100", "vt102", "vt220")):
            try:
                "█░─│╭╮╰╯".encode(getattr(stream, 'encoding', None) or 'ascii')
            except (UnicodeError, LookupError):
                pass
            else:
                self.unicode_cells = True

    def _terminal_text(self, text):
        stream = (self.control_stream if self.output == 'debug' and self.control_stream is not None else
                  self.silent_control_stream if self.output == 'none' and self.silent_control_stream is not None else self.stream)
        encoding = getattr(stream, "encoding", None) or "utf-8"
        try:
            return str(text).encode(encoding, "backslashreplace").decode(encoding)
        except LookupError:
            return str(text).encode("ascii", "backslashreplace").decode("ascii")

    def _style(self, value, code):
        if not self.color or not code:
            return value
        content = value.rstrip('\n')
        return "\033[" + code + "m" + content + "\033[0m" + value[len(content):]

    def _role(self, value, role=None):
        """Apply an explicit semantic role after measurement; never classify data."""
        return self._style(value, UI_PALETTE[role or "normal"])

    @contextlib.contextmanager
    def inspection(self):
        self.quiet_depth += 1
        try:
            yield
        finally:
            self.quiet_depth -= 1

    def _fallback(self, text):
        try:
            stream = sys.stderr
            encoding = getattr(stream, "encoding", None) or "utf-8"
            clean = text_formatting.safe_output(text).encode(encoding, "backslashreplace").decode(encoding)
            stream.write(clean)
            stream.flush()
        except (AttributeError, OSError, ValueError, LookupError):
            pass

    def _emit(self, text):
        control = self.control_stream if self.output == 'debug' else self.silent_control_stream if self.output == 'none' else self.stream
        if control is None:
            return
        if self.output_failed:
            self._fallback(text)
            return
        try:
            text = self._terminal_text(text)
            self._write_stream(control, text)
            if text:
                self._line_open = not text.endswith("\n")
        except (OSError, ValueError) as exc:
            self.output_failed = True
            self._progress_active = False
            self._fallback("AUDIT OUTPUT FAILED: stopping the active command; no later command is permitted.\n")
            raise runtime_errors.CheckError("Terminal audit output failed: " + str(exc)) from exc

    @contextlib.contextmanager
    def control_output(self):
        """Expose a complete interactive choice, even on a quiet terminal."""
        previous, self.control_required = self.control_required, True
        try:
            yield
        finally:
            self.control_required = previous

    @contextlib.contextmanager
    def detail_level(self, minimum):
        previous, self.minimum = self.minimum, minimum
        try:
            yield
        finally:
            self.minimum = previous

    @contextlib.contextmanager
    def native_purpose(self, purpose):
        """Name the actual observation's purpose; never modify its authority."""
        previous, self.presentation_purpose = self.presentation_purpose, purpose
        try:
            yield
        finally:
            self.presentation_purpose = previous

    def record(self, text, category="display", event_fields=None,
               minimum=None, role=None, layout='text'):
        """Publish a logical message once. Never assemble sink-specific copy."""
        if self.log_failed or self.output_failed:
            return None
        minimum = minimum or ({'native': 'verbose', 'debug': 'debug',
                                'progress': 'concise'}.get(category, self.minimum))
        if self.quiet_depth:
            category = 'debug'
            minimum = 'debug' if minimum == 'debug' else 'verbose'
        clean = text_formatting.safe_output(text)
        result = None
        for offset in range(0, len(clean), 65536):
            payload = {'text': clean[offset:offset + 65536], 'minimum': minimum,
                       'role': role or 'normal', 'layout': layout}
            if (self.control_required or role in ('warning', 'danger')) and minimum not in ('verbose', 'debug'):
                payload['control_required'] = True
            if offset == 0 and event_fields:
                payload.update(event_fields)
            result = self.event('message', payload, category)
        return result

    def log_native(self, text, machine=False, stream="stdout"):
        self.record(text, 'debug' if machine else 'native', layout='raw')

    def _clear_progress_row(self):
        if self._progress_active:
            # Resizing or loss of cursor capability makes old row coordinates
            # unreliable. End the region instead of erasing unrelated text.
            self._emit('\r\033[K' if self.live and self._progress_width == self.width else '\n')
            self._line_open = False
        self._progress_active = False
        self._progress_width = None

    def _commit_progress(self):
        """Freeze the last projected live observation on the terminal only.

        The canonical observation has already been appended to the journal;
        committing a cursor row must not generate a second event or file row.
        """
        for pending in self._progress_retention.flush(surface=False):
            self._render_human(*pending)

    def _draw_progress(self, body, metadata):
        self._refresh_terminal()
        if not self.live:
            # Capability changed after the event-time decision. Do not issue
            # unsafe cursor controls; the shared boundary still commits it.
            return
        now = time.monotonic()
        # A waiting heartbeat can win the first redraw just before the
        # first native count. Show that transition once, then pace updates.
        transfer = metadata.get('transfer')
        first_count = (not self._progress_showed_count and isinstance(transfer, dict)
                       and type(transfer.get('done')) is int and transfer['done'] > 0)
        if (metadata.get('progress_force') or self._progress_last_shown is None or first_count or
                now - self._progress_last_shown >= 1 or self._progress_width != self.width):
            if self._control is not None:
                self._control.end_region()
            if self._progress_active and self._progress_width != self.width:
                self._clear_progress_row()
            if isinstance(transfer, dict):
                label = text_formatting.safe_text(transfer.get('label', 'Transfer'))
                if 'cycle' in transfer:
                    row = text_formatting.surface_progress(transfer, self.width - 1, self.unicode_cells)
                elif transfer.get('confirmed') is True:
                    row = text_formatting.confirmed_transfer(
                        transfer['done'], transfer['total'], transfer['reported'], transfer.get('elapsed'),
                        self.width - 1, label, self.unicode_cells)
                else:
                    row = text_formatting.compact_transfer(transfer['done'], transfer['total'],
                        transfer.get('elapsed'), self.width - 1, label, self.unicode_cells)
            else:
                row = metadata.get('progress_row', body.splitlines()[0])
            row = text_formatting.clip_cells(self._terminal_text(row), self.width - 1)
            self._emit('\r\033[K' + self._role(row, 'activity'))
            self._progress_active, self._progress_width = True, self.width
            self._progress_last_shown = now
            self._progress_showed_count |= first_count

    def _restore_surface_row(self):
        """Repaint accepted stage progress after intervening durable output.

        The shared retention buffer owns the logical stage row; a repaint
        neither publishes an observation nor repeats native progress credit.
        Omit provisional rate/count on restoration: the worker may now be
        settled or a different helper may own the command slot.
        """
        if (self._progress_active or self._control is not None or self.audit_failed
                or not self._terminal_coalescing('task_progress')):
            return
        task = self._progress_retention.task
        if task is not None:
            body, metadata = task
            scope = metadata.get('transfer')
            if isinstance(scope, dict) and scope.get('confirmed') is True:
                scope = dict(scope, reported=scope['done'], peak=False, elapsed=None, rate=None)
                self._draw_progress(body, dict(metadata, transfer=scope, progress_force=True))

    def finish_progress(self, *, retain_stage=False):
        self._refresh_terminal()
        if self._progress_observation is not None and not self.audit_failed:
            self.event('progress.boundary', {'meaning': 'commit current logical display row'}, 'progress')
        self._commit_progress()
        self._clear_progress_row()
        self._progress_observation = None
        self._progress_checkpoint_at = None
        self._progress_last_record = None
        self._progress_last_shown = None
        self._progress_showed_count = False
        self._last_transfer_at = None
        if retain_stage:
            self._restore_surface_row()

    def _begin_output(self):
        if self._control is not None:
            self._control.end_region()
        self.finish_progress()
        self._refresh_terminal()
        if self._line_open:
            self._emit('\n')

    def _stamp(self):
        return '[' + datetime.datetime.now().astimezone().strftime('%H:%M:%S') + ']'

    def _message(self, text, role=None, log=True, minimum=None, layout='text', fields=None):
        self._begin_output()
        if log:
            if self.audit_failed:
                # A failed sink must stop new work, not prevent the operator
                # from seeing the retained disposition or safety warning.
                if role in ('danger', 'warning') or fields and 'result_guidance' in fields:
                    if self.output_failed or self.output in ('debug', 'none'):
                        self._fallback(text)
                    else:
                        self._render_human(text, {'role': role, 'layout': layout})
                return None
            return self.record(text, event_fields=fields, minimum=minimum, role=role, layout=layout)
        # Only interactive control and emergency output use this channel.
        # Routine/native presentation is emitted as a canonical event instead.
        if not self.quiet_depth:
            self._render_human(text, {'role': role, 'layout': layout})
        return None

    def text(self, text="", indent="", role=None, log=True, minimum=None, control=False):
        lines = [text_formatting.safe_text(line) for line in str(text).splitlines()] or ['']
        return self._message('\n'.join(indent + line for line in lines) + '\n', role, log, minimum,
                             fields={'control_required': True} if control else None)

    def section(self, title, role='section', log=True, minimum=None):
        clean = text_formatting.safe_text(title)
        return self._message('\n' + clean + '\n' + '-' * max(12, text_formatting.display_cells(clean)) + '\n', role, log, minimum)

    def subheading(self, title):
        self.text(title, role='section')

    def menu_item(self, key, label, value='', role='strong'):
        key, label, value = (text_formatting.safe_text(str(part)) for part in (key, label, value))
        self._message('  %2s  %s%s\n' % (key, label, ': ' + value if value else ''), role)

    def field(self, name, value, role=None, log=True, minimum=None):
        label, value = text_formatting.safe_text(name) + ':', text_formatting.safe_text(value)
        self._message('  ' + label + ' ' + value + '\n', role, log, minimum, 'field', {'label': label})

    def command(self, argv, label='', log=True, minimum=None):
        if not isinstance(argv, (list, tuple)) or not argv or not all(isinstance(arg, str) for arg in argv):
            raise runtime_errors.CheckError('Command display requires a nonempty argument vector')
        command = shlex.join(argv)
        if any(ord(char) < 32 or ord(char) == 127 for char in command):
            self.field(label or 'Command', 'Contains control characters; see the escaped argument list below.', role='warning', minimum=minimum)
            self.text(json.dumps(list(argv), ensure_ascii=True), role='command', log=log, minimum=minimum)
            return
        if label:
            self.text(label + ':', role='strong', log=log, minimum=minimum)
        self._message('$ ' + command + '\n', 'command', log, minimum, 'command')

    def operation(self, number, state, title, required=False, reason=''):
        state = text_formatting.safe_text(state).upper()
        self.text('%2d. %-11s %s%s' % (number, state, title, ' *' if required else ''), role=UI_STATE_ROLES.get(state, 'normal'))
        if reason:
            self.text(reason, '    ', role='warning' if state in ('UNSUPPORTED', 'PROHIBITED', 'BLOCKED') else 'secondary')

    def verdict(self, text, role):
        self.say('FINAL CONCLUSION — ' + str(text), role=role, minimum='concise')

    def result(self, result, why, next_action, verdict='', role='warning', target='', next_command=None, facts=(),
               decision_id=''):
        payload = events_module.result_message(result, why, next_action, verdict, role, target,
                                               next_command, facts, decision_id)
        self._message(payload["text"], role, minimum="concise", layout="result", fields=payload)
        if next_command:
            self.command(next_command)

    def say(self, text, level='INFO', role=None, log=True, minimum=None):
        clean = text_formatting.safe_text(text)
        label = {'INFO': '', 'PASS': 'OK', 'WARN': 'NOTE', 'FAIL': 'ERROR', 'STEP': 'STEP'}.get(level, level)
        prefix = self._stamp() + ' ' + (label + '  ' if label else '')
        minimum = minimum or ('concise' if level in ('WARN', 'FAIL') else self.minimum)
        self._message(prefix + clean + '\n', role or ('command' if clean.startswith(('$ ', 'CMD ')) else UI_LEVEL_ROLES.get(level, 'normal')), log, minimum,
                      'command' if clean.startswith(('$ ', 'CMD ')) else 'status', {'prefix': prefix})

    def raw(self, text, log=True, category='display'):
        clean = text_formatting.safe_output(text)
        if not clean:
            return
        self._begin_output()
        if log:
            self.record(clean, category, layout='raw')
        elif not self.quiet_depth:
            self._render_human(clean, {'layout': 'raw'})

    def native_report(self, text, log=True):
        """Project a standalone native message; command bodies use command events."""
        if log:
            clean = text_formatting.safe_output(text)
            selected, shortened = command_output.presentation_diagnostics(clean.splitlines())
            excerpt = '\n'.join(selected) + '\n' if selected else ''
            if selected and (shortened or len(selected) < len(clean.splitlines())):
                complete_log = recording.debug_log(self) is not None or any(log.level == 'verbose' for log in recording.active(self))
                excerpt += ('Full native details retained in the activity file.\n' if complete_log else
                            'Summary only; select Verbose for the human native trace or Debug for exact bytes.\n')
            self._begin_output()
            self.record(clean, 'native', layout='raw', event_fields={'normal_text': excerpt})

    def progress(self, value, force=False, final=False, category='progress', log_text=None, transfer=None, transient=False):
        now = time.monotonic()
        clean = text_formatting.safe_text(value)
        detail = text_formatting.safe_text(log_text if log_text is not None else value)
        observation = (clean, detail)
        if self._progress_observation != observation:
            checkpoint = self._progress_checkpoint_at is not None and now - self._progress_checkpoint_at >= 15
            if checkpoint or self._progress_checkpoint_at is None:
                self._progress_checkpoint_at = now
            self._progress_observation = observation
            self.record(self._stamp() + ' ' + clean + '\n', 'progress', role='activity', layout='task_progress' if transient else 'progress',
                        event_fields={'progress_detail': detail, 'progress_row': clean, 'progress_final': final,
                                      'progress_force': force, 'progress_milestone': checkpoint, 'transfer': transfer})
        elif force and not final and self._progress_last_record is not None:
            # Redraw an unchanged value if requested (e.g. after resize), but
            # do not manufacture another identical journal observation.
            self._refresh_terminal()
            if self.live:
                body, metadata = self._progress_last_record
                self._draw_progress(body, {**metadata, 'progress_force': True})
            else:
                self._commit_progress()
        if final:
            self.finish_progress()

    def firmware_timer(self, kind, percent, elapsed, until_poll, estimate=None):
        """Redraw a clock without creating synthetic poll or journal events."""
        if not self.live or self._control is not None or self.quiet_depth:
            return
        self._refresh_terminal()
        if not self.live:
            return
        label = "SMART " + kind.title()
        if type(percent) is int and 0 <= percent <= 100:
            cells = 12
            n = min(cells, int(percent * cells / 100))
            bar = ("█" if self.unicode_cells else "#") * n + ("░" if self.unicode_cells else "-") * (cells - n)
            label += " [%s] %d%%" % (bar, percent)
        else:
            label += " • progress unknown"
        eta = ("~%dm" % max(1, int((estimate - elapsed + 59) / 60))
               if type(estimate) is int and estimate > elapsed else "?")
        row = "%s  %dm elapsed  ETA %s  next poll %ds" % (label, elapsed // 60, eta, max(0, until_poll))
        self._draw_progress(row, {"progress_row": row})

    def transfer(self, done, total, elapsed=None, label='Transfer', force=False, final=False):
        if type(done) is not int or type(total) is not int or done < 0 or total <= 0:
            self.progress(label + ': transfer progress unavailable', force=force, final=final)
            return
        row = text_formatting.compact_transfer(done, total, elapsed, 76, text_formatting.safe_text(label))
        valid_time = isinstance(elapsed, (int, float)) and math.isfinite(elapsed) and elapsed >= 0
        record = '%s: reported=%s bytes; total=%s bytes; elapsed=%s seconds; provisional until coverage/persistence validation' % (
            label, done, total, '%.3f' % elapsed if valid_time else 'unknown')
        self.progress(row, force=force, final=final, log_text=record,
                      transfer={'done': done, 'total': total, 'elapsed': elapsed if valid_time else None, 'label': label})
        if not final:
            self._last_transfer_at = time.monotonic()

    def heartbeat(self, value, force=False, display_text=None, *, transfer_quiet=15.0):
        if not force and self._last_transfer_at is not None and time.monotonic() - self._last_transfer_at < transfer_quiet:
            return
        # A runner requesting sub-second status has already paced each
        # observation. A second one-second throttle could hide every update
        # between two genuine native counts.
        self.progress(value if display_text is None else display_text,
                      force=force or (self._last_transfer_at is not None and transfer_quiet < 1),
                      log_text=value)

    @staticmethod
    def panel(label, choices=(), default="", escape="back", show_choices=True, input_hint=""):
        labels = {"yes": "Yes", "no": "No", "options": "Options", "details": "Details",
                  "change": "Change drive", "help": "Help", "quit": "Quit", "back": "Back",
                  "finish": "Finish surface now", "cycle": "Finish after cycle",
                  "skip": "Skip step", "limited": "Keep original scope", "preserve": "Preserve data", "classify": "Review classification", "0": "Back"}
        mnemonics = {"yes": "y", "no": "n", "options": "o", "details": "d", "change": "c",
                     "finish": "f", "cycle": "e", "help": "h", "quit": "q", "back": "b", "skip": "s", "preserve": "p", "classify": "k", "0": "0"}
        actions = tuple(choice if isinstance(choice, UIAction) else UIAction(
            str(choice), labels.get(str(choice), str(choice).replace('_', ' ').capitalize()),
            mnemonics.get(str(choice), str(choice) if str(choice).isdigit() else "")) for choice in (choices or ()))
        return UIPanel(str(label), actions, str(default), str(escape), show_choices, str(input_hint))

    @staticmethod
    def prompt_text(panel, selected=None):
        """Only the question and the action/value Enter will currently accept."""
        selected = panel.default if selected is None else selected
        label = next((action.label for action in panel.actions if action.key == selected), selected)
        return panel.label + (" [" + str(label) + "]" if label != "" else "") + ": "

    @staticmethod
    def choice_spans(panel, focus=None):
        """Code-owned focus role spans; original labels and keys are unchanged."""
        spans = []
        for index, action in enumerate(panel.actions):
            shortcut = action.mnemonic or (action.key if action.key.lower() != action.label.lower() else "")
            label = text_formatting.safe_text(action.label + (" [" + shortcut + "]" if shortcut else ""))
            if index:
                spans.append((" | ", "normal"))
            spans.append(("> " + label + " <", "strong") if index == focus else (label, "normal"))
        return spans

    @staticmethod
    def choice_text(panel, focus=None):
        """One complete visible action strip, separate from the input line."""
        return "".join(text for text, _role in UI.choice_spans(panel, focus))

    def _new_dialogue_id(self):
        self._decision_sequence += 1
        return "%s:D%06d" % (self.events.session_id, self._decision_sequence)

    def interactive_control_available(self):
        """Only the validated explicit control stream can prompt in JSONL mode."""
        return bool(sys.stdin.isatty() and (not self.debug or self.control_stream is not None))

    def _require_control_channel(self):
        if self.debug and self.control_stream is None:
            raise runtime_errors.CheckError("Machine-only debug JSONL cannot prompt; use --control-terminal with redirected stdout and foreground terminal stdin")

    def control_input(self, label, choices=(), default="no", escape="back", fd=None, show_choices=True, input_hint="", trace_owner=""):
        """A nonblocking semantic adapter shared by questions and Runner."""
        self._require_control_channel()
        try:
            if fd is None:
                fd = sys.stdin.fileno()
                if not sys.stdin.isatty() or not os.isatty(fd):
                    return None
        except (AttributeError, OSError, ValueError):
            return None
        self._refresh_terminal()
        return ControlInput(self, self.panel(label, choices, default, escape, show_choices, input_hint), fd, self.keyboard_available and os.isatty(fd), trace_owner=trace_owner)

    def question(self, label, default="", choices=None, hint="", validator=None, help_text="", show_choices=True, back_value=None,
                 quit_on_no=False, _quit_confirmation=False, escape_value=None, aliases=None, actions=None, focus=None):
        self._require_control_channel()
        self._begin_output()
        if hint:
            self.text(hint, minimum='concise', control=True)
        # Freeform metadata keeps accepted formats and ranges, but the input
        # line needs only its short label and default. Render the guidance
        # beside every fresh decision, after keyboard help and any warning.
        input_hint = ""
        formats = re.fullmatch(r"(.+?)\s+\(([^()]*)\)", str(label)) if not choices else None
        if formats:
            label, accepted = formats.groups()
            input_hint = "Input: " + accepted
        def confirm_quit():
            return self.question("Quit this run?", "no", ("yes", "no"),
                hint="No returns to the pending decision; no work starts.",
                help_text="Yes ends this run safely. No returns to the pending decision without approving it.",
                _quit_confirmation=True) == "yes"
        binary = bool(choices and default in ("yes", "no") and "yes" in choices and "no" in choices)
        panel = self.panel(label, actions if actions is not None else choices, default,
                           "no" if _quit_confirmation else escape_value or "back", show_choices, input_hint)
        decision_id = self._new_dialogue_id()
        attempt = 0
        def resolved(value, disposition="accepted"):
            safe_value = value if isinstance(value, (str, int, float, bool)) or value is None else text_formatting.safe_text(str(value))
            self.event("dialogue.resolved", {"decision_id": decision_id, "attempt": attempt,
                "disposition": disposition, "canonical": safe_value}, "debug")
            return value
        while True:
            if control_state.CONTROL_MAILBOX.consume_pause():
                self.text("Paused at this question. No new work has been approved.", role="warning")
                if not _quit_confirmation and confirm_quit():
                    raise runtime_errors.OperatorQuit("Operator confirmed quit")
                continue
            self._refresh_terminal()
            plain_prompt = text_formatting.safe_text(self.prompt_text(panel))
            attempt += 1
            self.event("dialogue.presented", {"decision_id": decision_id, "attempt": attempt,
                "label": str(label), "default": str(default), "escape": panel.escape,
                "actions": [dataclasses.asdict(action) for action in panel.actions],
                "hint": str(hint), "help": str(help_text), "requires_quit_confirmation": bool(quit_on_no),
                "quit_confirmation": bool(_quit_confirmation)}, "debug")
            try:
                previous_interrupt = None
                if threading.current_thread() is threading.main_thread():
                    previous_interrupt = signal.signal(signal.SIGINT, signal.default_int_handler)
                try:
                    # A pause queued during rendering must not be lost when
                    # input temporarily takes ownership of interactive Ctrl+C.
                    if control_state.CONTROL_MAILBOX.consume_pause():
                        raise KeyboardInterrupt()
                    control = self.control_input(label, panel.actions, default, panel.escape,
                                                 show_choices=show_choices, input_hint=panel.input_hint)
                    if control is None:
                        if panel.input_hint:
                            self.text(panel.input_hint, role="secondary", minimum='concise', control=True)
                        if panel.show_choices and panel.actions:
                            self.text(self.choice_text(panel), role="strong", minimum='concise', control=True)
                        rows = text_formatting.wrap_cells(self._terminal_text(plain_prompt), self.width)
                        if len(rows) > 1:
                            self._emit(self._role("\n".join(rows[:-1]) + "\n", "section"))
                        if text_formatting.display_cells(rows[-1]) < self.width:
                            rows[-1] += " "
                        rendered_prompt = self._role(rows[-1], "section")
                        if self.control_stream is not None or self.output == 'none' and self.silent_control_stream is not None:
                            self._emit(rendered_prompt)
                            answer = input().strip()
                        else:
                            answer = input(rendered_prompt).strip()
                    else:
                        with control:
                            keys = [item.key for item in control.panel.actions]
                            if focus in keys and control.keyboard and not binary:
                                control.focus = keys.index(focus)
                                control.render()
                            answer = control.read().strip()
                finally:
                    if previous_interrupt is not None:
                        signal.signal(signal.SIGINT, previous_interrupt)
            except EOFError:
                self.record(plain_prompt + "<end of input>\n", minimum='verbose')
                resolved(None, "end-of-input")
                raise runtime_errors.SessionStopped("Input ended; no further work was approved")
            except KeyboardInterrupt as exc:
                # input() owns this terminal line; its interrupted prompt and
                # echoed ^C are not tracked by ordinary UI output bookkeeping.
                self._emit("\n")
                self.record(plain_prompt + "<interrupted>\n", minimum='verbose')
                resolved(None, "interrupted")
                # SIGTERM's orderly-stop handler supplies a reason. A normal
                # Ctrl+C has none and opens controls without losing this input.
                if isinstance(exc, runtime_errors.TerminationRequested):
                    raise runtime_errors.SessionStopped(str(exc))
                self.text("Still paused. No returns to the pending decision." if _quit_confirmation
                          else "Paused at this question. No new work has been approved.", role="warning")
                if not _quit_confirmation and confirm_quit():
                    raise runtime_errors.OperatorQuit("Operator confirmed quit")
                continue
            self.event('message', {'text': plain_prompt + text_formatting.safe_text(answer) + "\n",
                'minimum': 'debug' if answer == '\x1b' else 'verbose', 'role': 'secondary', 'layout': 'text',
                'dialogue': {'decision_id': decision_id, 'attempt': attempt,
                             'label': str(label), 'default': str(default),
                             'choices': [item.key for item in panel.actions],
                             'submitted': text_formatting.safe_text(answer),
                             'entered_default': not bool(answer)}})
            if control_state.CONTROL_MAILBOX.pause_pending:
                # A pause during durable prompt recording must be reviewed
                # before the entered answer can approve or end this run.
                resolved(None, "pause-before-acceptance")
                continue
            lowered = answer.lower()
            if lowered == '\x1b':
                if _quit_confirmation:
                    return resolved("no")
                if escape_value == "stay":
                    resolved(None, "navigation-stay")
                    self.text("Review remains open. Choose an action; nothing was approved.")
                    continue
                if escape_value is not None:
                    return resolved(escape_value, "escape")
                if back_value is not None:
                    return resolved(back_value, "back")
                resolved(None, "back")
                raise runtime_errors.Back()
            if aliases and lowered in aliases:
                answer = lowered = aliases[lowered]
            # Displayed labels and shortcuts have identical meanings in line
            # and keyboard modes. Merely rendering an action grants no authority.
            matched = next((item.key for item in panel.actions if lowered and lowered in
                            (item.key.lower(), item.label.lower(), item.mnemonic.lower()) + item.aliases), None)
            if matched is not None:
                answer = lowered = matched
            if lowered in ("back", "b"):
                if _quit_confirmation:
                    return resolved("no")
                if escape_value == "stay":
                    resolved(None, "navigation-stay")
                    self.text("This view has no parent. Choose an action; nothing was approved.")
                    continue
                if back_value is not None:
                    return resolved(back_value, "back")
                resolved(None, "back")
                raise runtime_errors.Back()
            if lowered in ("quit", "q", "exit", "stop") and (not choices or lowered not in choices):
                if _quit_confirmation:
                    resolved(answer, "invalid-choice")
                    self.text("Choose Yes to quit. No returns to the pending decision.")
                else:
                    resolved("quit-confirmation", "navigation")
                    if confirm_quit():
                        raise runtime_errors.OperatorQuit("Operator confirmed quit")
                continue
            if choices and "commands" in choices and lowered not in choices and any(word in lowered for word in ("command", "what steps", "show the plan")):
                return resolved("commands", "navigation")
            if lowered in ("help", "?") and choices and "help" in choices:
                return resolved("help", "navigation")
            if lowered in ("help", "?") or (choices and lowered not in choices and answer and ("?" in answer or any(word in lowered for word in ("what ", "don't know", "dont know", "no idea", "do not know", "understand", "meaning")))):
                if choices and "commands" in choices and "command" in lowered:
                    return resolved("commands", "navigation")
                fallback = ("Enter selects the bracketed choice. Back returns; q asks to quit."
                            if binary else "Enter accepts the value in brackets; back returns, q asks to quit.")
                resolved("help", "navigation")
                self.text(help_text or hint or fallback)
                continue
            answer = answer or str(default)
            if choices:
                alias = {"y": "yes", "n": "no"}.get(answer.lower())
                if alias in choices:
                    answer = alias
            if choices and answer.lower() not in choices:
                resolved(answer, "invalid-choice")
                self.text("Choose a displayed option; ? for help.", role="warning")
                continue
            if choices:
                answer = answer.lower()
            if quit_on_no and answer == "no":
                try:
                    confirmed = confirm_quit()
                except BaseException:
                    try:
                        resolved(None, "nested-control-stopped")
                    except Exception:
                        pass  # Preserve the original stop/failed input.
                    raise
                if not confirmed:
                    resolved(None, "quit-declined")
                    continue
            if validator:
                try:
                    validated = validator(answer)
                except runtime_errors.Cancelled:
                    resolved(None, "validation-cancelled")
                    raise
                except (ValueError, runtime_errors.CheckError, argparse.ArgumentTypeError) as exc:
                    resolved(answer, "invalid-value")
                    self.text(str(exc))
                    continue
                return resolved(validated)
            return resolved(answer.lower() if choices else answer)

    def pause(self, label="Next action", help_text=""):
        """Resume an already approved procedure; this never grants new authority."""
        def entered(value):
            if value:
                raise runtime_errors.CheckError("Press Enter to continue; q or Ctrl+C opens quit controls.")
            return None
        return self.question(label, validator=entered,
                             actions=(UIAction("", "Continue", "Enter"), UIAction("back", "Back", "b"),
                                      UIAction("quit", "Quit", "q")),
                             help_text=help_text or "Enter resumes the approved procedure; back reviews it, q or Ctrl+C opens quit controls.")
