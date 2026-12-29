"""Foreground terminal input and independent, bounded scripted pipe output."""
import codecs
from contextlib import ExitStack, contextmanager, redirect_stdout, redirect_stderr
from io import UnsupportedOperation
import os
import select
import signal
import stat
import sys
import termios
from time import monotonic

from .console import CLEAR, RESET, capable, cells, colour, render, status_rows, style, terminal_width
from .menu import _input, _key
from .model import ORDER_PREFIX, reference, valid_text
from .progress import LABEL_WIDTH, field_prefix
from .controls import Actor
from .echo import Line, field, heading
from .operator_io import Output


@contextmanager
def terminal_output():
    """Expose a failed terminal write now, never at interpreter shutdown."""
    with ExitStack() as stack:
        for stream,redirect in ((sys.stdout,redirect_stdout),(sys.stderr,redirect_stderr)):
            if stream is None or not stream.isatty():
                continue
            wrapper = ScriptedOutput(stream, required=True)
            stack.callback(wrapper.close)
            if wrapper.lost:
                raise OSError("terminal unavailable")
            stack.enter_context(redirect(wrapper))
        yield


class ReviewInput:
    """Signals may break a blocking console read, never an evidence operation."""
    ended = waiting = False

    def stop(self, *_):
        self.ended = True
        if self.waiting:
            self.waiting = False
            raise EOFError

    def read(self, prompt, *args, **kwargs):
        try:
            self.waiting = True
            if not self.ended:
                answer = prompt(*args,**kwargs)
                if not self.ended:
                    return answer
        except (EOFError, OSError, termios.error):
            self.ended = True
        finally:
            self.waiting = False
        return None


@contextmanager
def review_input():
    # Active execution installs its own worker-aware handlers. Its caller
    # keeps these in force for review, Exit and checked export.
    channel = ReviewInput()
    with ExitStack() as stack:
        for sig in (signal.SIGHUP,signal.SIGTERM):
            previous = signal.signal(sig,channel.stop)
            stack.callback(signal.signal,sig,previous)
        yield channel


def _inherited_write(fd, remaining):
    """Send a bounded part to a pipe without changing its shared file flags."""
    # Only the returned count advances the caller's buffer. Discarding the
    # private pipe on a short transfer or EAGAIN leaves the rest pending.
    reader, writer = os.pipe2(os.O_CLOEXEC | os.O_NONBLOCK)
    try:
        size = os.write(writer, remaining[:select.PIPE_BUF])
        if hasattr(os, "splice"):
            return os.splice(reader, fd, size, flags=os.SPLICE_F_NONBLOCK)
        # Python 3.8 and 3.9 lack os.splice. Linux <fcntl.h> declares both
        # offsets NULL for pipes, size_t count and SPLICE_F_NONBLOCK = 2.
        import ctypes
        call = ctypes.CDLL(None, use_errno=True).splice
        call.restype = ctypes.c_ssize_t
        moved = call(reader, None, fd, None, ctypes.c_size_t(size), 2)
        if moved < 0:
            error = ctypes.get_errno()
            raise OSError(error, os.strerror(error))
        return moved
    finally:
        os.close(reader)
        os.close(writer)


class ScriptedOutput:
    """Unbuffered pipe and terminal writes. Raise immediately on loss of a required destination."""
    def __init__(self, stream, *, required=False):
        self.required = required
        self.encoding = getattr(stream, "encoding", None) or "utf-8"
        self.lost = self.stalled = self.owned = self.inherited = False
        # Python uses None for a descriptor closed before startup. Never
        # guess its number, which may now belong to an evidence file.
        try:
            self.fd = stream.fileno()
            original = os.fstat(self.fd)
        except (AttributeError, OSError, ValueError):
            self.fd = None
            self.lost = True
            return
        tty = stat.S_ISCHR(original.st_mode) and os.isatty(self.fd)
        if tty or stat.S_ISFIFO(original.st_mode):
            # dup shares O_NONBLOCK with the caller. A stopped TTY can block
            # just like a full pipe, including when reporting another error.
            try:
                try:
                    fd = os.open("/proc/self/fd/%d" % self.fd,
                                 os.O_WRONLY | os.O_NOCTTY | os.O_NONBLOCK | os.O_CLOEXEC)
                except PermissionError:
                    if tty:
                        raise
                    # A launcher can supply a writable pipe owned by another
                    # account. Pin just the inherited writer and leave its
                    # blocking mode alone, even during a stalled delivery.
                    fd = os.dup(self.fd)
                    self.inherited = True
            except OSError as error:
                import errno
                self.lost = True
                self.stalled = error.errno != errno.ENXIO
                return
            current = os.fstat(fd)
            if (not os.path.samestat(original,current)
                    or not (os.isatty(fd) if tty else stat.S_ISFIFO(current.st_mode))):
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

    def write(self, text, *, errors="replace"):
        if self.lost:
            if self.required:
                raise OSError("terminal unavailable")
            return len(text)
        remaining = memoryview(text.encode(self.encoding, errors))
        until = monotonic()+0.1
        while remaining:
            try:
                sent = (_inherited_write(self.fd, remaining) if self.inherited
                        else os.write(self.fd, remaining))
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
        if self.lost and self.required:
            raise OSError("terminal stalled or disconnected")
        return len(text)

    def flush(self):
        pass


def write_message(stream, text):
    """Deliver a complete CLI response now, including to a bounded pipe."""
    if stream is None:
        return False
    try:
        try:
            stream.fileno()
        except UnsupportedOperation:
            # In-memory text destinations have no OS pipe or shutdown buffer.
            return stream.write(text) == len(text)
        output = ScriptedOutput(stream)
        try:
            output.write(text, errors="backslashreplace")
            return not output.lost
        finally:
            output.close()
    except (OSError, ValueError, AttributeError):
        return False


def warn(text, *, role="warning"):
    """Warnings never borrow stdout. Bound delivery even before an order starts."""
    if sys.stderr is not None:
        body = "".join(line + "\n" for line in render(sys.stderr, text, role))
        write_message(sys.stderr, body)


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


def _command_reply(fd):
    # SIGINT can reach a helper thread while Python runs its handlers on
    # the main thread. Wake that thread even with no canonical line ready.
    # A concurrent interrupt can also flush a line after poll returned.
    reader = select.poll()
    reader.register(fd, select.POLLIN)
    while True:
        if reader.poll(100):
            data = _live_reply(fd)
            if data is not None:
                return data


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
            raw = _command_reply(fd) if transient else os.read(fd, 4096)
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


def _viewport(value, cursor, room):
    """Keep the insertion point visible without shortening the stored text."""
    left = right = cursor
    while left > 0 and cells(value[left-1]) <= room:
        left -= 1
        room -= cells(value[left])
    back = 0
    while right < len(value) and cells(value[right]) <= room:
        back += cells(value[right])
        room -= cells(value[right])
        right += 1
    return value[left:right], back


def edit_text(label, initial="", *, suggest=False, accept=None, replace_on=None):
    """Edit literal text only. A field decides how to interpret Enter."""
    def commit(value, edited):
        return accept(value, edited) if accept else value

    if not valid_text(initial, empty=True):
        raise ValueError("Expected printable text")
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        value = input(field_prefix(label))
        if not valid_text(value, empty=True):
            raise ValueError("Expected printable text")
        return commit(value or initial, bool(value))
    name = field_prefix(label)
    value, cursor = initial, len(initial)
    first_key = True
    entered = rejected = False
    rich = capable(sys.stdout)
    encoding = sys.stdin.encoding or "utf-8"
    decoder = codecs.getincrementaldecoder(encoding)()
    previous = None
    with _input() as (fd, resized):
        while True:
            room = max(1, (terminal_width(sys.stdout) or 80)-1)
            title = name if len(name)+1 < room else ""
            visible, back = _viewport(value, cursor, room-len(title))
            text = colour(sys.stdout, "input", visible)
            frame = (room, title, visible, back)
            if resized():
                previous = None
            if not title and (previous is None or previous[0] != room):
                # Keep the label on its own lines while editing the final row.
                print(CLEAR if rich else "", end="")
                print(*render(sys.stdout, label, "field"), sep="\n")
            if rich and frame == previous:
                pass
            elif rich and previous and previous[:2] == frame[:2]:
                start = "\r" + ("\x1b[%dC" % len(title) if title else "")
                print(start+text+"\x1b[K"+"\b"*back, end="", flush=True)
            else:
                start = CLEAR if rich else "\r"+" "*room+"\r"
                print(start+colour(sys.stdout, "field", title)+text+"\b"*back, end="", flush=True)
            previous = frame
            key = _key(fd, os.read(fd, 1), editing=True)
            if not key or key == b"\x04":
                raise EOFError
            if key in (b"\n", b"\r"):
                print()
                try:
                    if rejected or decoder.getstate()[0]:
                        raise ValueError("Use one line of printable text")
                    return commit(value, entered or value != initial)
                except ValueError as exc:
                    say(field("Input", str(exc), "warning"))
                    previous = None
                    rejected = False
                    decoder.reset()
                    continue
            if key == b"\x15":
                value, cursor, rejected = "", 0, False
                decoder.reset()
            elif key == "left":
                cursor = max(0, cursor-1)
            elif key == "right":
                cursor = min(len(value), cursor+1)
            elif key in ("home", b"\x01"):
                cursor = 0
            elif key in ("end", b"\x05"):
                cursor = len(value)
            elif key == "delete":
                value = value[:cursor]+value[cursor+1:]
            elif key in (b"\x08", b"\x7f"):
                if cursor:
                    value = value[:cursor-1]+value[cursor:]
                    cursor -= 1
            else:
                try:
                    if isinstance(key, tuple):
                        typed = key[1].decode(encoding)
                    elif isinstance(key, bytes):
                        typed = decoder.decode(key)
                        if not typed:
                            continue
                    else:
                        raise ValueError("unknown key")
                    if not valid_text(typed, empty=True):
                        raise ValueError("nonprinting key")
                except ValueError:
                    rejected = True
                    decoder.reset()
                    continue
                if first_key and (suggest or (replace_on and typed.upper().startswith(replace_on))):
                    value, cursor = "", 0
                value = value[:cursor]+typed+value[cursor:]
                cursor += len(typed)
                entered |= bool(typed)
            first_key = False


def ask_order(prefix, *, empty="required", mode="text"):
    def accept(value, touched):
        if not value.strip() or value == prefix:
            if empty == "blank":
                return ""
            if empty != "prefill":
                raise ValueError("Reference required")
            value = prefix
        return reference(value, mode)
    return edit_text("Quality Order", prefix, accept=accept,
                     replace_on=ORDER_PREFIX[0] if mode == "qo" and prefix == ORDER_PREFIX else None)


def brand_response(value, touched, suggested, empty):
    if value.strip():
        if not touched and value == suggested:
            return ""
        return value.strip()
    if empty == "blank":
        return None
    if empty == "inventory" and suggested:
        return ""
    raise ValueError("Brand required")
