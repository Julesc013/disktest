"""Inline panels on a foreground terminal. Never own the screen or scrollback."""
import os
import select
import sys
import termios
import tty

from .output import PALETTE, cells, visible


def available(log, columns=52, lines=8):
    if not sys.stdin.isatty() or not log.screen.isatty() or os.getenv("TERM") in ("dumb", "unknown"):
        return False
    try:
        size = os.get_terminal_size(log.screen.fileno())
        return size.columns >= columns and size.lines >= lines
    except (OSError, AttributeError, ValueError):
        return False


def fresh_answer(log, prompt):
    """Keep scripted lines intact. A terminal must supply a new line after the plan."""
    if not sys.stdin.isatty():
        return log.ask(prompt)
    fd = sys.stdin.fileno()
    if not termios.tcgetattr(fd)[3] & termios.ICANON:
        raise ValueError("Restore normal terminal input before confirming an order")
    bracketed = available(log, 1, 1)
    try:
        if bracketed:
            log._print("\033[?2004h", end="")
        termios.tcflush(fd, termios.TCIFLUSH)
        answer = log.ask(prompt)
        # The terminal wraps a paste in ESC [ 200 ~ ... ESC [ 201 ~.
        # Never treat one of its lines as an answer or carry it into another prompt.
        if "\x1b" in answer:
            return ""
        return answer
    finally:
        if bracketed:
            log._print("\033[?2004l", end="")
        termios.tcflush(fd, termios.TCIFLUSH)


def fit(text, width):
    """Limit untrusted data by terminal columns and keep a visible truncation mark."""
    value = visible(text)
    if cells(value) <= width:
        return value
    used = 0
    for end, char in enumerate(value):
        used += cells(char)
        if used >= width:
            return value[:end] + "~"


def patch(old, new, prompt_width, allocated=0):
    """Move relative to the prompt. New rows are the only source of line feeds."""
    if old == new:
        return ""
    pos = max(0, len(old) - 1)
    out = ["\r"]

    def move(index):
        nonlocal pos
        if pos != index:
            out.append(f"\033[{abs(index-pos)}" + ("A" if pos > index else "B"))
            pos = index

    for index in range(max(len(old), len(new))):
        if index < min(len(old), len(new)) and old[index] == new[index]:
            continue
        if index >= max(allocated, len(old)) and index:
            move(index-1)
            out.append("\r\n")
            pos = index
        else:
            move(index)
        out.append((new[index] if index < len(new) else "") + "\033[K\r")
    move(len(new)-1)
    if prompt_width:
        out.append(f"\033[{prompt_width}C")
    return "".join(out)


class Resize(Exception):
    """Stop relative motion if the terminal may have reflowed earlier lines."""


class Panel:
    def __init__(self, log):
        self.log = log
        self.fd = sys.stdin.fileno()
        self.screen = log.screen
        self.size = os.get_terminal_size(self.screen.fileno())
        self.width, self.height = min(log.width or self.size.columns, self.size.columns) - 1, self.size.lines
        self.allocated = 0
        self.previous = []
        self.plain = []
        self.transcript = None

    def __enter__(self):
        self.saved = termios.tcgetattr(self.fd)
        try:
            tty.setcbreak(self.fd)
            self.screen.write("\033[?2004h")
            self.screen.flush()
        except BaseException:
            termios.tcsetattr(self.fd, termios.TCSAFLUSH, self.saved)
            raise
        return self

    def __exit__(self, *error):
        try:
            termios.tcsetattr(self.fd, termios.TCSAFLUSH, self.saved)
        finally:
            self.log._print("\033[?2004l", end="\n")
            if self.transcript:
                self.plain = [visible(line) for line, _ in self.transcript()]
            for line in self.plain:
                self.log._save(line)

    def check_size(self):
        if os.get_terminal_size(self.screen.fileno()) != self.size:
            raise Resize

    def paint(self, lines, *, transcript=None):
        self.check_size()
        if len(lines) > self.height:
            raise Resize
        plain = [fit(text, self.width) for text, _ in lines]
        styled = [f"\033[{PALETTE[tone]}m{line}\033[0m" if tone and self.log.color else line
                  for line, (_, tone) in zip(plain, lines)]
        delta = patch(self.previous, styled, cells(plain[-1]), self.allocated)
        if delta:
            self.screen.write(delta)
            self.screen.flush()
            self.previous, self.plain = styled, plain
            self.allocated = max(self.allocated, len(styled))
        self.transcript = transcript

    def discard(self):
        termios.tcflush(self.fd, termios.TCIFLUSH)

    def key(self):
        while not select.select([self.fd], [], [], 0.25)[0]:
            self.check_size()
        self.check_size()
        raw = os.read(self.fd, 1)
        if not raw or raw == b"\x04":
            raise EOFError
        if raw == b"\x1b":
            seq = b""
            while len(seq) < 16 and select.select([self.fd], [], [], 0.12)[0]:
                part = os.read(self.fd, 1)
                if not part:
                    raise EOFError
                seq += part
                if len(seq) > 1 and 64 <= part[0] <= 126:
                    break
            if seq == b"[200~":
                # Bracketed paste is a single ignored operation, even across reads.
                tail = b""
                while not tail.endswith(b"\x1b[201~"):
                    if not select.select([self.fd], [], [], 1)[0]:
                        raise EOFError("Incomplete paste")
                    part = os.read(self.fd, 1)
                    if not part:
                        raise EOFError
                    tail = tail[-5:] + part
                return "paste"
            if len(seq) == 2 and seq[:1] in (b"[", b"O"):
                return {65:"up", 66:"down", 67:"right", 68:"left"}.get(seq[1], "unknown")
            return "unknown" if seq else "escape"
        if raw in (b"\r", b"\n"):
            return "enter"
        if raw in (b"\x08", b"\x7f"):
            return "backspace"
        while len(raw) < 4:
            try:
                char = raw.decode(sys.stdin.encoding or "utf-8")
                return char if char.isprintable() else "unknown"
            except UnicodeDecodeError:
                if not select.select([self.fd], [], [], 0.12)[0]:
                    break
                raw += os.read(self.fd, 1)
        return "unknown"
