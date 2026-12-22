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
        item = row if isinstance(row, Line) else Line(role, row)
        for line in render(stream, item.text, item.role, item.key):
            print(line, file=stream)


def choice_name(value):
    return "SMART" if value == "smart" else value.title()


def choices_line(items):
    return "   ".join("%d %s" % (n, choice_name(item)) for n, item in enumerate(items, 1))


def _menu(fd, attributes, text, choices, default):
    """Arrow focus is a named choice only. Approval stays a separate typed word."""
    index = choices.index(default)
    focused = invalid = False
    value = ""
    try:
        tty.setcbreak(fd, termios.TCSANOW)
        print(colour(sys.stdout, "choice", text), end="", flush=True)
        while True:
            key = os.read(fd, 1)
            if not key or key == b"\x04":
                raise EOFError
            if key in (b"\r", b"\n"):
                print(flush=True)
                if invalid:
                    return "?"
                return choices[index] if focused else value
            if key == b"\x1b":
                # Never block waiting for a terminal sequence after a lone Esc.
                seq = key
                while len(seq) < 3 and select.select([fd], [], [], 0.1)[0]:
                    part = os.read(fd, 1)
                    if not part:
                        raise EOFError
                    if part in (b"\r", b"\n"):
                        print()
                        return "?"
                    seq += part
                if (len(seq) != 3 or seq[1] not in b"[O" or seq[2] not in b"ABCD"
                        or value or invalid):
                    invalid = True
                    continue
                index = (index + (1 if seq[2] in b"BC" else -1)) % len(choices)
                focused = True
                name = choice_name(choices[index])
                label = "  > %s   [Enter]" % name
                if len(label) >= (terminal_width(sys.stdout) or 80):
                    label = name
                print(CLEAR + colour(sys.stdout, "choice", label), end="", flush=True)
            elif focused or invalid:
                invalid = True
            elif key in (b"\x08", b"\x7f"):
                if value:
                    value = value[:-1]
                    print("\b \b", end="", flush=True)
            elif key.isalnum() or key in (b"-", b" "):
                # Stop retaining invalid input. It must never turn into consent.
                if len(value) >= max(map(len, choices + ("start", "exit"))):
                    invalid = True
                    continue
                value += key.decode("ascii")
                print(colour(sys.stdout, "choice", value[-1]), end="", flush=True)
            else:
                invalid = True
    finally:
        termios.tcsetattr(fd, termios.TCSANOW, attributes)


def ask(prompt, *, transient=False, choices=(), default=None):
    if terminal_width(sys.stdout) is None or not sys.stdin.isatty():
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
    if choices and default in choices and capable(sys.stdout):
        return _menu(fd, attributes, text, tuple(choices), default)
    print(colour(sys.stdout, "choice", text), end="", flush=True)
    raw = os.read(fd, 4096)
    if not raw:
        raise EOFError
    if len(raw) > 512 or not raw.endswith(b"\n"):
        return ""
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
        if line.startswith(("Resume", "Skip ", "Retry ", "Reopen", "Exit")):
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
