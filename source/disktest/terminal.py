"""Foreground terminal input and independent, bounded scripted pipe output."""
import os
import select
import stat
import sys
import termios
from time import monotonic
import tty

from .console import CLEAR, capable, colour, render, status_rows, screen_lines, terminal_width
from .controls import Actor
from .echo import Line, field, heading
from .operator_io import Output, edit_order


class ScriptedOutput:
    """No buffered bytes left for interpreter shutdown after a pipe closes."""
    def __init__(self, stream):
        self.encoding = getattr(stream, "encoding", None) or "utf-8"
        self.lost = self.stalled = self.owned = False
        # Python uses None for a descriptor closed before startup. Never
        # guess its number, which may now belong to an evidence file.
        try:
            self.fd = stream.fileno()
            original = os.fstat(self.fd)
        except (AttributeError, OSError, ValueError):
            self.fd = None
            self.lost = True
            return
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
        if self.fd is None:
            raise OSError("no output descriptor")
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
        item = row if isinstance(row, Line) else Line(role, row)
        for line in render(stream, item.text, item.role, item.key):
            print(line, file=stream)


def _live_reply(fd):
    # A second interrupt can flush the canonical reply after poll. Dup would
    # share O_NONBLOCK with the original shell, so open an independent handle.
    reader = os.open("/proc/self/fd/%d" % fd, os.O_RDONLY | os.O_NOCTTY | os.O_NONBLOCK | os.O_CLOEXEC)
    try:
        if not os.path.samestat(os.fstat(fd),os.fstat(reader)) or not os.isatty(reader):
            raise OSError("terminal changed during live input")
        try:
            return os.read(reader,4096)
        except BlockingIOError:
            return None
    finally:
        os.close(reader)


def ask(prompt, *, transient=False):
    live = transient and not prompt
    if not live and (terminal_width(sys.stdout) is None or not sys.stdin.isatty()):
        return input(prompt)
    fd = sys.stdin.fileno()
    attributes = termios.tcgetattr(fd)
    if not attributes[3] & termios.ICANON:
        raise PermissionError("guided input requires a line-oriented terminal")
    # Read one canonical line without buffering the next prompt's answer.
    # The foreground signal handler owns interrupts even during prompt setup.
    width = terminal_width(sys.stdout)
    text = "\n".join(screen_lines(sys.stdout, prompt.rstrip(), reserve=2))+"  "
    if prompt and len(text.rsplit("\n", 1)[-1])+10 > (terminal_width(sys.stdout) or 80):
        text = text.rstrip()+"\n> "
    if live:
        raw = _live_reply(fd)
        if raw is None:
            return ""
    else:
        print(colour(sys.stdout, "choice", text), end="", flush=True)
        raw = os.read(fd, 4096)
    if not raw:
        raise EOFError
    if not raw.endswith(b"\n"):
        raise EOFError("incomplete terminal line")
    answer = raw[:-1].decode(sys.stdin.encoding or "utf-8", "strict")
    # Only erase our own single echoed navigation line. Never erase consent,
    # scroll back into a report, or move up after a resize or wrapped input.
    if (transient and prompt and capable(sys.stdout) and width and width == terminal_width(sys.stdout)
            and "\n" not in text and answer.isascii() and answer.isprintable()
            and len(text)+len(answer) < width and attributes[3] & termios.ECHO
            and attributes[1] & termios.OPOST and attributes[1] & termios.ONLCR):
        print("\x1b[1A"+CLEAR, end="", flush=True)
    return answer


def show_panel(s, now):
    status = s.control_status()
    state = "Review"
    if status.panel_open:
        state = {Actor.PAUSED: "Worker paused", Actor.PAUSE_REQUESTED: "Pause requested",
                 Actor.DRAINING: "Worker draining", Actor.RUNNING: "Worker active",
                 Actor.RESUME_REQUESTED: "Resume requested", Actor.UNCERTAIN: "Worker unconfirmed",
                 Actor.IDLE: "Paused between steps"}[status.actor]
    output = getattr(s, "output", None) or Output("normal", sys.stdout, "none", None)
    details, choices = [], []
    for line in status_rows(s, now):
        if line.startswith(("Resume", "Details [d]", "Skip ", "Retry ", "Reopen", "Exit")):
            choices.append(line)
            continue
        name, _, value = line.partition("  ")
        if name == "Result" and status.panel_open:
            continue
        role = "field"
        if name in ("Result", "If ended now"):
            role = {"PASS":"success", "FAIL":"error"}.get(value, "warning")
        elif name in ("Skipped", "Missing", "Missing comparison", "Draining"):
            role = "warning"
        elif name == "Uncertain":
            role = "error"
        elif name in ("Warnings", "Errors") and value.split()[0] != "0":
            role = "warning"
        details.append(field(name, value, role) if value else Line(role, "  "+line))
    output.publish(tuple(heading(state)))
    output.snapshot(s, now, rows=details)
    if choices:
        say("  " + "   ".join(choices), role="choice")


def ask_order(prefix, *, optional=False):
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
                if optional and value in ("", prefix):
                    print()
                    return ""
                try:
                    reference = edit_order(value)
                except ValueError:
                    print("\a", end="", flush=True)
                    continue
                print()
                return reference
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
