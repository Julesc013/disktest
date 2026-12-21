"""Foreground terminal input and independent, bounded scripted pipe output."""
import os
import select
import stat
import sys
import termios
from time import monotonic
import tty

from .console import CLEAR, capable, colour, panel, render, screen_lines, terminal_width
from .operator_io import edit_order


class ScriptedOutput:
    """No buffered bytes left for interpreter shutdown after a pipe closes."""
    def __init__(self, stream):
        self.fd = stream.fileno()
        self.encoding = stream.encoding or "utf-8"
        self.lost = self.stalled = self.owned = False
        original = os.fstat(self.fd)
        if stat.S_ISFIFO(original.st_mode):
            # dup shares O_NONBLOCK with the calling shell. Use a separate
            # open description for precisely this pipe and verify its identity.
            try:
                fd = os.open("/proc/self/fd/%d" % self.fd, os.O_WRONLY | os.O_NONBLOCK | os.O_CLOEXEC)
            except OSError as error:
                import errno
                self.lost = True
                self.stalled = error.errno != errno.ENXIO
                return
            current = os.fstat(fd)
            if not stat.S_ISFIFO(current.st_mode) or not os.path.samestat(original, current):
                os.close(fd)
                self.stalled = self.lost = True
                return
            self.owned = True
            self.fd = fd

    def close(self):
        if self.owned:
            self.owned = False
            os.close(self.fd)

    def fileno(self):
        return self.fd

    def isatty(self):
        return not self.lost and os.isatty(self.fd)

    def write(self, text):
        if self.lost:
            return len(text)
        remaining = memoryview(text.encode(self.encoding, "replace"))
        until = monotonic()+0.1
        while remaining:
            try:
                sent = os.write(self.fd, remaining)
            except BlockingIOError:
                left = until - monotonic()
                waiter = select.poll()
                waiter.register(self.fd, select.POLLOUT)
                if left > 0 and waiter.poll(max(1, int(1000*left))):
                    continue
                self.stalled = self.lost = True
                break
            except BrokenPipeError:
                self.lost = True
                break
            except OSError:
                self.stalled = self.lost = True
                break
            if sent <= 0:
                self.stalled = self.lost = True
                break
            remaining = remaining[sent:]
        return len(text)

    def flush(self):
        pass


def say(*rows, file=None, role="value"):
    stream = sys.stdout if file is None else file
    for row in rows:
        for line in render(stream, row, role):
            print(line, file=stream)


def ask(prompt):
    if terminal_width(sys.stdout) is None or not sys.stdin.isatty():
        return input(prompt)
    fd = sys.stdin.fileno()
    if not termios.tcgetattr(fd)[3] & termios.ICANON:
        raise PermissionError("guided input requires a line-oriented terminal")
    # Read one canonical line without buffering the next prompt's answer.
    # The foreground signal handler owns interrupts even during prompt setup.
    text = "\n".join(screen_lines(sys.stdout, prompt.rstrip(), reserve=2))+"  "
    if prompt and len(text.rsplit("\n", 1)[-1])+10 > (terminal_width(sys.stdout) or 80):
        text = text.rstrip()+"\n> "
    print(colour(sys.stdout, "choice", text), end="", flush=True)
    raw = os.read(fd, 4096)
    if not raw:
        raise EOFError
    if len(raw) > 512 or not raw.endswith(b"\n"):
        return ""
    return raw[:-1].decode(sys.stdin.encoding or "utf-8", "strict")


def show_panel(s, now):
    active = s.active
    state = ("Worker active" if active else "Paused") if s.control_status().panel_open else "Review"
    say("", "  "+state+"   /   Status if ended now", role="heading")
    utf = (getattr(sys.stdout, "encoding", "") or "").lower().replace("-", "") == "utf8"
    rows = panel(s, now, width=terminal_width(sys.stdout) or 80, unicode=utf)
    for i, line in enumerate(rows.splitlines()):
        if not i:
            role = "progress"
        elif line.startswith(("Resume", "Skip ", "Retry ", "Reopen", "Exit")):
            role = "choice"
        elif line.startswith(("Result  FAIL", "If ended now  FAIL", "Uncertain")):
            role = "error"
        elif line.startswith(("Result  PASS", "If ended now  PASS")):
            role = "success"
        elif line.startswith(("Skipped ", "Missing ", "Draining ", "Result  No grade", "If ended now  No grade")):
            role = "warning"
        elif line.startswith(("Warnings  ", "Errors  ")) and line.split()[1] != "0":
            role = "warning"
        else:
            role = "field"
        print(colour(sys.stdout, role, line))


def ask_order(prefix):
    if not sys.stdin.isatty():
        return edit_order(input("Quality Order  "), prefix)
    fd = sys.stdin.fileno()
    old = termios.tcgetattr(fd)
    try:
        tty.setcbreak(fd)
        value = prefix
        if (terminal_width(sys.stdout) or 80) < 25:
            say("Quality Order")
        while True:
            available = max(1, (terminal_width(sys.stdout) or 80)-1)
            label = "Quality Order  " if available >= 24 else ""
            text = (label+value)[-available:]
            if capable(sys.stdout):
                print(CLEAR + colour(sys.stdout, "choice", text), end="", flush=True)
            else:
                print("\r"+text.ljust(min(available, len(label)+9))+"\r"+text, end="", flush=True)
            data = os.read(fd, 1)
            if not data or data == b"\x04":
                raise EOFError
            if data in (b"\n", b"\r"):
                print()
                return edit_order(value, "")
            if data in (b"\x08", b"\x7f"):
                value = value[:-1]
            elif data.isalnum():
                if data.upper() == b"Q" and value == prefix:
                    value = ""
                value += data.decode("ascii").upper()
                if len(value) > 8:
                    raise ValueError("too many order characters")
            else:
                raise ValueError("unsupported order input")
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old)
