"""Optional operator text sinks. Private evidence is owned by the session."""
from contextlib import contextmanager
from hashlib import sha256
import os
from pathlib import Path
import re

from .console import TTY_MARGIN, progress, render, safe_text, terminal_width
from .echo import Echo, LEVELS, Line
from .evidence import _open_directory
from .report import export, export_prefix, verify_saved_report


def edit_order(keys, prefix="QO"):
    if type(keys) is not str or type(prefix) is not str or not keys or len(keys) > 64:
        raise ValueError("enter a Quality Order")
    value = prefix
    if keys[:2].upper() == "QO":
        value = ""
    for char in keys:
        if char in ("\b", "\x7f"):
            value = value[:-1]
        elif char.isascii() and char.isalnum():
            value += char.upper()
        else:
            raise ValueError("unexpected character in Quality Order")
    if not re.fullmatch("QO[0-9]{6}", value):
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
    """Exclusive output beneath a private caller-approved off-target folder."""
    stem = "_".join((edit_order(order), _component(brand), _component(model), _component(serial)))
    suffix = "-" + _component(session)[:12]
    root = Path(directory).absolute()
    folder = _open_directory(root) if directory_fd is None else os.dup(directory_fd)
    try:
        if directory_fd is not None and not os.path.samestat(root.lstat(), os.fstat(folder)):
            raise PermissionError("output path changed since selection")
        index = 0
        while True:
            extra = "" if not index else suffix + ("-%d" % index if index > 1 else "")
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

    def emit(self, row, sequence):
        commands = self.trace.commands if self.trace is not None else None
        self.publish(tuple(self.view.rows(row, commands)), sequence)

    def finish(self):
        self.publish(tuple(self.view.finish()))

    def snapshot(self, session, now, *, phase=None, rows=()):
        """Freeze confirmed coverage only on a control boundary or a settled phase."""
        screen = self.sinks[0][2]
        width = max(1, (terminal_width(screen) or 80) - TTY_MARGIN)
        utf = (getattr(screen, "encoding", "") or "").lower().replace("-", "") == "utf8"
        indent = "  " if width >= 40 else ""
        bar = indent + progress(session, now, width-len(indent), unicode=utf, phase=phase)
        frozen = Line("progress", bar)
        self.publish((*self.view.flush(), frozen, *rows))
        if self.trace is not None:
            self.trace.event("snapshot", phase=phase, seconds=now, actor=session.actor.value,
                             reported=session.last_progress, coverage=session.surface.coverage.count(
                                 session.surface.proof), compared=session.surface.coverage.count("compared"))

    def publish(self, rows, sequence=None):
        if not rows:
            return
        for name, level, stream in self.sinks:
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
