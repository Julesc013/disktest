"""One test transcript and separate off-target diagnostics."""
from dataclasses import asdict
import io
import json
import os
from pathlib import Path
import pwd
import sys
import tempfile
import time
import uuid
import unicodedata

from .version import VERSION


TEST_LOG_WIDTH = 80
PAINT_INTERVAL = 0.25
PALETTE = {"columns": "1;34", "title": "1;36", "focus": "1;7", "dim": "2", "action": "36", "ok": "32", "warn": "33", "error": "31"}


def magnitude(count, *, binary=False):
    scale = 1024 if binary else 1000
    units = ("B", "KiB", "MiB", "GiB", "TiB", "PiB", "EiB") if binary else (
        "B", "kB", "MB", "GB", "TB", "PB", "EB")
    for unit in units:
        if count < scale or unit == units[-1]:
            return f"{count:.2f}".rstrip("0").rstrip(".") + " " + unit
        count /= scale


def size(count, *, binary=False):
    return f"{count:,} bytes ({magnitude(count, binary=binary)})"


def cells(text):
    return sum(0 if unicodedata.combining(c) else 2 if unicodedata.east_asian_width(c) in "WF"
               else 1 for c in text)


def wrapped(line, width):
    """Prefer spaces, but never truncate a device identifier or command."""
    if len(line) <= width and line.isascii():
        yield line
        return
    start = column = 0
    last_space = -1
    for pos, char in enumerate(line):
        count = cells(char)
        if column + count > width:
            if last_space > start and last_space >= start + (pos - start) // 3:
                yield line[start:last_space]
                start = last_space + 1
                column = cells(line[start:pos])
            else:
                yield line[start:pos]
                start, column = pos, 0
        if char == " ":
            last_space = pos
        column += count
    yield line[start:]


def visible(value):
    return "".join(ch if ch.isprintable() else f"\\u{ord(ch):04x}"
                   for ch in str(value))


def terminal_style(screen):
    return (screen.isatty() and os.getenv("TERM") != "dumb" and not os.getenv("NO_COLOR"))


def default_dir():
    if os.geteuid() == 0:
        return Path("/var/log/disktest")
    return Path(pwd.getpwuid(os.getuid()).pw_dir) / ".local/state/disktest/logs"


class Output:
    def __init__(self, directory, screen=None, *, defer=False, display_width=None):
        self.screen = screen or sys.stdout
        self.color = terminal_style(self.screen)
        self.width = 0
        if self.screen.isatty():
            try:
                self.width = os.get_terminal_size(self.screen.fileno()).columns
            except (OSError, AttributeError):
                pass
        if display_width:
            self.width = min(display_width, self.width or display_width)
        self.progress_width = min(76, max(1, (self.width or 77) - 1))
        self.session = uuid.uuid4().hex
        self.sequence = self.operation = 0
        self.origin = time.monotonic_ns()
        self.screen_failed = self.export_failed = False
        self.human = None
        self.save_requested = False
        self.early = []
        self.pending = False
        self.last_paint = float('-inf')
        self.last_hint = None
        self.delivery_failed = False
        self.debug_failed = False
        self.directory = Path(directory or default_dir()).resolve()
        self.debug = io.StringIO()
        self.root = None
        self.selected = False
        self.record("started", pid=os.getpid(), schema=2, version=VERSION, origin_ns=self.origin)
        if not defer:
            self.attach(())

    def attach(self, backing_ids):
        """Keep launch evidence in memory until the destination passes the target check."""
        from .model import Unsafe
        ancestor = self.directory
        while not ancestor.exists() and ancestor.parent != ancestor:
            ancestor = ancestor.parent
        dev = ancestor.stat().st_dev
        if (os.major(dev), os.minor(dev)) in backing_ids:
            raise Unsafe("Choose a log directory outside the selected device")
        self.directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.root = Path(tempfile.mkdtemp(dir=self.directory, prefix="session-"))
        early = self.debug.getvalue()
        self.debug = (self.root / "debug.jsonl").open("x", encoding="utf8", buffering=1)
        self.debug.write(early)

    def record(self, kind, **fields):
        if self.debug_failed:
            return
        self.sequence += 1
        now = time.monotonic_ns()
        row = dict(time_ns=time.time_ns(), monotonic_ns=now, elapsed_ns=now-self.origin,
                   session=self.session, seq=self.sequence, operation=self.operation, kind=kind, **fields)
        try:
            self.debug.write(json.dumps(row, default=str) + "\n")
        except OSError as exc:
            self.lose_debug(exc)

    def observed(self, value):
        self.record("health", **asdict(value))

    def lose_debug(self, exc):
        self.debug_failed = self.delivery_failed = True
        self.say(f"Diagnostic storage unavailable. No new test writes. {exc}", "error")

    def require_debug(self):
        if self.debug_failed:
            from .model import Unsafe
            raise Unsafe("Diagnostic record incomplete")

    def _print(self, line, tone="", end="\n"):
        if self.color and tone:
            line = f"\033[{PALETTE[tone]}m{line}\033[0m"
        try:
            print(line, end=end, file=self.screen, flush=True)
        except (OSError, UnicodeError):
            self.screen_failed = self.delivery_failed = True

    def _save(self, line):
        for part in wrapped(line, TEST_LOG_WIDTH):
            self._save_line(part)

    def _save_line(self, line):
        export_failure = None
        if self.early is not None:
            self.early.append(line)
        if self.human:
            try:
                self.human.write(line + "\n")
            except OSError as exc:
                export_failure = exc
        self.record("human", text=line)
        if export_failure and self.human:
            self.export_error(export_failure)

    def export_error(self, exc):
        self.export_failed = self.delivery_failed = True
        if self.human:
            try:
                self.human.close()
            except OSError:
                pass
        self.human = None
        self.say(f"Test log unavailable — {exc}", "error")

    def enable_log(self, enabled):
        if self.early is None:
            return
        lines, self.early = self.early, None
        if enabled:
            try:
                self.human = (self.root / "order.log").open("x", encoding="utf8", buffering=1)
                for line in lines:
                    self.human.write(line + "\n")
            except OSError as exc:
                self.export_error(exc)

    def progress(self, line, total=None):
        if not self.screen.isatty() or self.width < 52:
            return
        now = time.monotonic()
        if now - self.last_paint < PAINT_INTERVAL or self.last_hint == line:
            return
        self.last_paint, self.last_hint = now, line
        width = self.progress_width
        prefix = "Estimate  "
        amount = line.partition(" ")[0]
        if total and total > 1 and amount.isdecimal() and len(amount) <= 24:
            filled = min(12, int(amount) * 12 // total)
            prefix += "[" + "#" * filled + "-" * (12 - filled) + "] "
        self._print("\r" + (prefix + visible(line))[:width].ljust(width), end="")
        self.pending = True

    def say(self, text, tone=""):
        line = visible(text)
        if self.pending:
            self._print("\r" + " " * self.progress_width + "\r", end="")
            self.pending = False
            self.last_hint = None
        for part in wrapped(line, self.width if self.width >= 52 else TEST_LOG_WIDTH):
            self._print(part, tone)
        self._save(line)

    def field(self, label, value, tone=""):
        line = f"  {label:<11}{value}"
        if self.width and cells(visible(line)) > self.width:
            self.say("  " + label, tone)
            self.say("    " + str(value), tone)
        else:
            self.say(line, tone)

    def heading(self, title):
        self.say("")
        self.say(title, "title")

    def ask(self, prompt):
        prompt = visible(prompt)
        self._print(prompt, "action", end="")
        try:
            answer = sys.stdin.readline()
        except (KeyboardInterrupt, OSError) as exc:
            marker = "Interrupted" if isinstance(exc, KeyboardInterrupt) else "Input error"
            self._print(marker)
            self._save(prompt + marker)
            raise
        if not answer:
            self._print("Input closed")
            self._save(prompt + "Input closed")
            raise EOFError
        answer = answer.rstrip("\r\n")
        if not sys.stdin.isatty() or not self.screen.isatty():
            self._print(visible(answer))
        self._save(prompt + visible(answer))
        return answer.strip()

    def close(self, outcome=None):
        if outcome is not None and self.root:
            self.say(f"Session   {self.root}")
            if self.delivery_failed:
                self.say("  Delivery incomplete. Check the available records.", "warn")
        # Cancellation during intake may precede the normal review/commit point.
        if self.save_requested and self.early is not None:
            self.enable_log(True)
        if self.human:
            try:
                self.human.close()
            except OSError as exc:
                self.export_error(exc)
            self.human = None
        if outcome is not None:
            export = "failed" if self.export_failed else "closed" if self.save_requested else "not requested"
            self.record("delivery", human=export, screen_failed=self.screen_failed,
                        another=outcome == "another",
                        intended_exit=None if outcome == "another" else 2 if self.delivery_failed else outcome)
        try:
            self.debug.close()
        except OSError as exc:
            if not self.debug_failed:
                self.lose_debug(exc)
