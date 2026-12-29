"""Optional operator text sinks. Private evidence is owned by the session."""
from contextlib import contextmanager
from copy import deepcopy
from collections import deque
from time import monotonic
from hashlib import sha256
import os
from pathlib import Path
import re

from .console import capable, progress_row, render, safe_text
from .echo import Echo, LEVELS, Line, field, heading, NORMAL, VERBOSE
from .locations import open_output
from .evidence import _check_file
from .records import Preview
from .report import export, export_prefix, verify_saved_report


def _component(value):
    if type(value) is not str or not value:
        raise ValueError("missing filename field")
    safe = re.sub("[^A-Za-z0-9_-]+", "-", value).strip("-_") or "unknown"
    if len(safe) > 48 or safe != value:
        safe = safe[:36] + "-" + sha256(value.encode()).hexdigest()[:10]
    return safe


class _Text:
    """Check the selected name on writes and read back the exact bytes once."""
    def __init__(self, root, folder, name, stream):
        self.root,self.folder,self.name,self.stream = root,folder,name,stream
        self.size,self.digest = 0,sha256()
        self._check()

    def _check(self):
        info = os.fstat(self.stream.fileno())
        _check_file(info)
        if (info.st_size != self.size or not os.path.samestat(self.root.lstat(),os.fstat(self.folder))
                or not os.path.samestat(info,os.stat(self.name,dir_fd=self.folder,follow_symlinks=False))):
            raise OSError("operator output replaced or truncated")
        return info.st_mtime_ns,info.st_ctime_ns

    def write(self, text):
        self._check()
        block = text.encode("utf-8")
        if self.stream.write(block) != len(block):
            raise OSError("short operator file write")
        self.size += len(block)
        self.digest.update(block)
        return len(text)

    def flush(self):
        self.stream.flush()
        self._check()

    def confirm(self):
        self.flush()
        before = self._check()
        actual = sha256()
        self.stream.seek(0)
        left = self.size
        while left:
            block = self.stream.read(min(left,64*1024))
            if not block:
                raise OSError("short operator file read")
            left -= len(block)
            actual.update(block)
        if self._check() != before or actual.digest() != self.digest.digest():
            raise OSError("operator output content changed")


@contextmanager
def activity_file(directory, order, brand, model, serial, session, *, report=False, directory_fd=None):
    """Exclusive output beneath a caller-approved off-target folder."""
    reference = "ORDER" if order is None else _component(order)
    stem = "_".join((reference, _component("BRAND" if brand == "" else brand), _component(model), _component(serial)))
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
                fd = os.open(name, os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                             0o600, dir_fd=folder)
                break
            except FileExistsError:
                index += 1
        with os.fdopen(fd, "r+b", buffering=0) as stream:
            sink = _Text(root,folder,name,stream)
            yield root / name, sink
            sink.confirm()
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
        self.inspection = self.draft = None
        self._choices = deque(maxlen=64)
        self._omitted = 0
        self._opened = monotonic()

    def choice(self, status, changes, reason=""):
        """Keep order choices only until the elected log opens. Never store keystrokes."""
        elapsed = int((monotonic()-self._opened)*1000)
        details = ", ".join("%s %s -> %s" % (name, old, new)
                            for name, (old, new) in changes.items())
        text = "%d ms   %s %s" % (elapsed, status, details)
        if reason:
            text += "   "+reason
        line = field("Settings", safe_text(text, True)[:512], "choice",
                     NORMAL if status == "Applied" else VERBOSE)
        if self.trace is not None:
            self.trace.event("order-choice", status=status, changes=changes, reason=reason)
        if len(self._choices) == self._choices.maxlen:
            self._omitted += 1
        self._choices.append(line)
        # Editing owns the screen until Apply or Cancel. Its own selection
        # and validation messages are already visible inside the menu.
        if status in ("Applied", "Cancelled"):
            self.publish((line,))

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
        rows = list(Echo().rows(header, self.inspection))
        if self._omitted:
            rows.append(field("Settings", "%d earlier choice events omitted" % self._omitted,
                              "warning", NORMAL))
        rows.extend(self._choices)
        self._choices.clear()
        self.publish(rows, recording_only=True)

    def emit(self, row, sequence):
        commands = self.trace.commands if self.trace is not None else None
        if isinstance(row, Preview) and self.view.initial:
            self.inspection = deepcopy(commands)
        self.publish(tuple(self.view.rows(row, commands, draft=self.draft)), sequence)

    def review(self, details, choose, *, title="Test plan"):
        """Present the latest journal plan again after every settings round trip."""
        if not self.draft:
            raise PermissionError("no current preview to approve")
        _, display, screen = self.sinks[0]
        live = display != "verbose" and capable(screen)
        size = os.get_terminal_size(screen.fileno()) if live else None
        rows = self.publish((*heading(title), *self.draft, *details))
        if "screen" in self.lost:
            raise PermissionError("cannot approve an incomplete or hidden preview")
        answer = choose("Start or change")
        if answer == "change" and live and size.columns >= 60 and rows+2 < size.lines:
            # The choice menu has already restored the cursor. Never move it
            # back through a reflowed panel or into earlier terminal history.
            if size == os.get_terminal_size(screen.fileno()):
                screen.write("\r\x1b[%dA\x1b[J" % rows)
                screen.flush()
        return answer

    def finish(self, session=None):
        self.publish(tuple(self.view.finish(session=session)))

    def incomplete(self, session, reason, pending):
        from .echo import field
        from .procedure import FIRMWARE
        rows = list(self.view.finish(session.decision(), session.clock, session=session))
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
            return 0
        screen_rows = 0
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
                        if name == "screen":
                            screen_rows += 1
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
        return screen_rows
