"""Optional operator text sinks. Private evidence is owned by the session."""
from contextlib import contextmanager
from copy import deepcopy
from hashlib import sha256
import os
from pathlib import Path
import re

from .console import progress_row, render, safe_text
from .echo import Echo, LEVELS, Line
from .model import ORDER_DIGITS, ORDER_PATTERN, ORDER_PREFIX
from .locations import open_output
from .records import Preview
from .report import export, export_prefix, verify_saved_report


def edit_order(keys, prefix=ORDER_PREFIX):
    if type(keys) is not str or type(prefix) is not str or not keys or len(keys) > 64:
        raise ValueError("enter a Quality Order")
    value = prefix
    if len(keys) == ORDER_DIGITS and keys.isascii() and keys.isdigit():
        value = ORDER_PREFIX
    if keys[:len(ORDER_PREFIX)].upper() == ORDER_PREFIX:
        value = ""
    for char in keys:
        if char in ("\b", "\x7f"):
            value = value[:-1]
        elif char.isascii() and char.isalnum():
            value += char.upper()
        else:
            raise ValueError("unexpected character in Quality Order")
    if not ORDER_PATTERN.fullmatch(value):
        raise ValueError("expected QO and six digits")
    return value


def _component(value):
    if type(value) is not str or not value:
        raise ValueError("missing filename field")
    safe = re.sub("[^A-Za-z0-9_-]+", "-", value).strip("-_") or "unknown"
    if len(safe) > 48 or safe != value:
        safe = safe[:36] + "-" + sha256(value.encode()).hexdigest()[:10]
    return safe


@contextmanager
def activity_file(directory, order, brand, model, serial, session, *, report=False, directory_fd=None):
    """Exclusive output beneath a caller-approved off-target folder."""
    reference = "ORDER" if order is None else edit_order(order)
    stem = "_".join((reference, _component(brand), _component(model), _component(serial)))
    stem += "-" + _component(session)
    root = Path(directory).absolute()
    folder = open_output(root) if directory_fd is None else os.dup(directory_fd)
    try:
        if directory_fd is not None and not os.path.samestat(root.lstat(), os.fstat(folder)):
            raise PermissionError("output path changed since selection")
        index = 0
        while True:
            extra = "-%d" % index if index else ""
            name = stem + extra + (".report.txt" if report else ".log.txt")
            try:
                fd = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                             0o600, dir_fd=folder)
                break
            except FileExistsError:
                index += 1
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
            yield root / name, stream
    finally:
        os.close(folder)


class Output:
    def __init__(self, display, screen, level, recording, *, trace=None):
        self.trace = trace
        if display not in LEVELS or level not in LEVELS:
            raise ValueError("unknown view level")
        self.level = level
        self.sinks = (("screen", display, screen), ("recording", level, recording))
        self.lost = set()
        self.view = Echo()
        self.before_screen = None
        self.inspection = None

    def set_display(self, level):
        if level not in LEVELS[1:]:
            raise ValueError("guided approval needs a visible display")
        self.sinks = (("screen", level, self.sinks[0][2]), self.sinks[1])

    def attach_recording(self, level, stream, header):
        """Open an elected human log on the final reviewed snapshot, once."""
        if self.level != "none" or level not in LEVELS[1:] or stream is None:
            raise ValueError("need a new operator recording")
        self.level = level
        self.sinks = (self.sinks[0], ("recording", level, stream))
        self.publish(tuple(Echo().rows(header, self.inspection)), recording_only=True)

    def emit(self, row, sequence):
        commands = self.trace.commands if self.trace is not None else None
        if isinstance(row, Preview) and self.view.initial:
            self.inspection = deepcopy(commands)
        self.publish(tuple(self.view.rows(row, commands)), sequence)

    def finish(self):
        self.publish(tuple(self.view.finish()))

    def incomplete(self, session, reason, pending):
        from .echo import field
        from .procedure import FIRMWARE
        rows = list(self.view.finish(session.decision(), session.clock))
        rows.append(field("Reason", reason, "warning"))
        if pending is not None:
            if pending.method in FIRMWARE:
                rows.append(field("Firmware activity", "Unresolved   No further operations authorised", "warning"))
            else:
                rows.append(field("Outstanding effect", "#%d  %s  bytes [%d, %d)" % (
                    pending.ticket, pending.method, *pending.span), "warning"))
                rows.append(field("Next", "Inspect possible changes before further operations", "warning"))
        self.publish(rows)

    def snapshot(self, session, now, *, phase=None, rows=()):
        """Freeze confirmed coverage only on a control boundary or a settled phase."""
        screen = self.sinks[0][2]
        frozen = Line("progress", progress_row(screen, session, now, phase=phase))
        self.publish((*self.view.flush(), frozen, *rows))
        if self.trace is not None:
            self.trace.event("snapshot", phase=phase, seconds=now, actor=session.actor.value,
                             reported=session.last_progress, coverage=session.surface.coverage.count(
                                 session.surface.proof), compared=session.surface.coverage.count("compared"))

    def publish(self, rows, sequence=None, *, recording_only=False):
        if not rows:
            return
        for name, level, stream in self.sinks:
            if recording_only and name == "screen":
                continue
            if name in self.lost or not any(line.detail <= LEVELS.index(level) for line in rows):
                continue
            try:
                if stream is None:
                    raise ValueError("unavailable output")
                if name == "screen" and self.before_screen:
                    self.before_screen()
                for line in rows:
                    if line.detail > LEVELS.index(level):
                        continue
                    parts = (render(stream, line.text, line.role, line.key) if name == "screen"
                             else (safe_text(line.plain(), True),))
                    for part in parts:
                        if stream.write(part + "\n") != len(part)+1:
                            raise OSError("incomplete operator output")
                stream.flush()
            except (OSError, ValueError, UnicodeError):
                self.lost.add(name)
                if self.trace is not None:
                    self.trace.event("output-lost", sink=name, frame=sequence)
                if name == "recording" and "screen" not in self.lost:
                    screen = self.sinks[0][2]
                    if screen is not None and self.sinks[0][1] != "none":
                        try:
                            for line in render(screen, "Recording incomplete. Check the private evidence.", "warning"):
                                if screen.write(line+"\n") != len(line)+1:
                                    raise OSError("short warning")
                            screen.flush()
                        except (OSError, ValueError, UnicodeError):
                            self.lost.add("screen")
