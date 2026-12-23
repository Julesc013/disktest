"""Foreground terminal input and independent, bounded scripted pipe output."""
import os
import select
import stat
import sys
import termios
from time import monotonic

from .console import CLEAR, RESET, capable, colour, render, status_rows, style, terminal_width
from .menu import _input, _key
from .model import ORDER_PREFIX, ORDER_SIZE
from .progress import LABEL_WIDTH, field_prefix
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


def ask(prompt, *, transient=False, hint=""):
    live = transient and not prompt
    label = prompt.strip()
    if hint and hint.isascii() and hint.isprintable() and len(label)+len(hint)+3 <= LABEL_WIDTH:
        label += " ["+hint+"]"
        hint = ""
    if hint:
        say(field("Choices", hint, "choice"))
    if not live and (terminal_width(sys.stdout) is None or not sys.stdin.isatty()):
        return input(field_prefix(label))
    fd = sys.stdin.fileno()
    attributes = termios.tcgetattr(fd)
    if not attributes[3] & termios.ICANON:
        raise PermissionError("guided input requires a line-oriented terminal")
    # Read one canonical line without buffering the next prompt's answer.
    # The foreground signal handler owns interrupts even during prompt setup.
    width = terminal_width(sys.stdout)
    text = field_prefix(label)
    if prompt and len(text)+10 > (width or 80):
        say(label, role="field")
        text = "  "
    if live:
        raw = _live_reply(fd)
        if raw is None:
            return ""
    else:
        ink = style(sys.stdout, "input")
        try:
            print(colour(sys.stdout, "field", text)+ink, end="", flush=True)
            raw = os.read(fd, 4096)
        finally:
            if ink:
                print(RESET, end="", flush=True)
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
    if not status.panel_open:
        # A settled action already left a permanent bar. Details is a
        # review of the result, not another transfer or a new observation.
        output.publish(details)
        return
    output.snapshot(s, now, rows=details)
    if choices:
        say(field("Controls", " | ".join(choices), "choice"))


def ask_order(prefix, *, optional=False):
    """Keep the prefill in the same editable buffer as typed characters."""
    if not sys.stdin.isatty():
        return edit_order(input(field_prefix("Quality Order")), prefix)
    value, cursor = prefix, len(prefix)
    rejected = False
    rich = capable(sys.stdout)
    name = field_prefix("Quality Order")
    size = ORDER_SIZE
    with _input() as (fd, _):
        if (terminal_width(sys.stdout) or 80) <= len(name)+size:
            say("Quality Order", role="field")
            name = ""
        while True:
            room = max(1, (terminal_width(sys.stdout) or 80)-1)
            label = name if len(name)+size <= room else ""
            left = max(0, cursor-room+len(label))
            visible = value[left:left+room-len(label)]
            back = len(visible) - (cursor-left)
            text = colour(sys.stdout, "field", label) + colour(sys.stdout, "input", visible)
            if rich:
                print(CLEAR+text+("\b"*back), end="", flush=True)
            else:
                print("\r"+text.ljust(min(room, len(label)+size))+"\r"+text+"\b"*back,
                      end="", flush=True)
            key = _key(fd, os.read(fd, 1), editing=True)
            if not key or key == b"\x04":
                raise EOFError
            if key in (b"\n", b"\r"):
                try:
                    if rejected:
                        raise ValueError("input refused")
                    reference = "" if optional and value in ("", prefix) else edit_order(value)
                except ValueError:
                    print()
                    say(field("Order format", "Six digits after QO. Ctrl+U clears the field.", "warning"))
                    if rejected:
                        value, cursor, rejected = prefix, len(prefix), False
                    continue
                print()
                return reference
            if isinstance(key, tuple):
                # A complete, single pasted identifier can replace the prefill.
                # Do not accept partial commands or overtype an edited reference.
                try:
                    if value not in ("", prefix):
                        raise ValueError("clear the edited reference before pasting")
                    value = edit_order(key[1].decode("ascii"))
                    cursor = len(value)
                except ValueError:
                    rejected = True
            elif key == "left":
                cursor = max(0, cursor-1)
            elif key == "right":
                cursor = min(len(value), cursor+1)
            elif key in ("home", b"\x01"):
                cursor = 0
            elif key in ("end", b"\x05"):
                cursor = len(value)
            elif key == b"\x15":
                value, cursor, rejected = "", 0, False
            elif key == "delete":
                value = value[:cursor]+value[cursor+1:]
            elif key in (b"\x08", b"\x7f"):
                if cursor:
                    value = value[:cursor-1]+value[cursor:]
                    cursor -= 1
            elif isinstance(key, bytes) and key.isalnum():
                if key.isdigit() and value == "Q" and cursor == 1:
                    value, cursor = ORDER_PREFIX, len(ORDER_PREFIX)
                if key.upper() == b"Q" and value == prefix and cursor == len(value):
                    value, cursor = "", 0
                if len(value) < size:
                    value = value[:cursor]+key.decode("ascii").upper()+value[cursor:]
                    cursor += 1
                else:
                    rejected = True
            else:
                rejected = True
