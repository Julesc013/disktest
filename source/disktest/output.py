"""One human transcript and separate off-target diagnostics."""
import io
import json
import os
from pathlib import Path
import pwd
import sys
import tempfile
import time


PALETTE = {"title": "1", "action": "36", "ok": "32", "warn": "33", "error": "31"}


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
    def __init__(self, directory, screen=None, *, defer=False):
        self.screen = screen or sys.stdout
        self.color = terminal_style(self.screen)
        self.human = None
        self.save_requested = False
        self.early = []
        self.pending = False
        self.delivery_failed = False
        self.debug_failed = False
        self.directory = Path(directory or default_dir()).resolve()
        self.debug = io.StringIO()
        self.root = None
        self.selected = False
        self.record("started", pid=os.getpid())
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
        row = dict(time_ns=time.time_ns(), monotonic_ns=time.monotonic_ns(), kind=kind, **fields)
        if self.debug_failed:
            return
        try:
            self.debug.write(json.dumps(row, default=str) + "\n")
        except OSError as exc:
            self.lose_debug(exc)

    def lose_debug(self, exc):
        self.debug_failed = self.delivery_failed = True
        self.say(f"Diagnostic storage unavailable — {exc}. No new test writes.", "error")

    def require_debug(self):
        if self.debug_failed:
            from .model import Unsafe
            raise Unsafe("Diagnostic record incomplete")

    def _print(self, line, tone="", end="\n"):
        if self.color and tone:
            line = f"\033[{PALETTE[tone]}m{line}\033[0m"
        try:
            print(line, end=end, file=self.screen, flush=True)
        except OSError:
            self.delivery_failed = True

    def _save(self, line):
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
        self.delivery_failed = True
        if self.human:
            try:
                self.human.close()
            except OSError:
                pass
        self.human = None
        self.say(f"Human log unavailable — {exc}", "error")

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

    def progress(self, line):
        if self.screen.isatty():
            self._print("\r" + visible(line)[:76].ljust(76), end="")
            self.pending = True

    def say(self, text, tone=""):
        line = visible(text)
        if self.pending:
            self._print("\r" + " " * 76 + "\r", end="")
            self.pending = False
        self._print(line, tone)
        self._save(line)

    def heading(self, title):
        self.say("")
        self.say(title, "title")

    def ask(self, prompt):
        prompt = visible(prompt)
        self._print(prompt, end="")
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
        if not sys.stdin.isatty():
            self._print(visible(answer))
        self._save(prompt + visible(answer))
        return answer.strip()

    def close(self):
        # Cancellation during intake may precede the normal review/commit point.
        if self.save_requested and self.early is not None:
            self.enable_log(True)
        if self.human:
            try:
                self.human.close()
            except OSError as exc:
                self.export_error(exc)
            self.human = None
        try:
            self.debug.close()
        except OSError as exc:
            if not self.debug_failed:
                self.lose_debug(exc)
