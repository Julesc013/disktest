"""Transient foreground choices. No session, approval or effect authority."""
from contextlib import contextmanager
import os
import select
import signal
import sys
import termios
import tty

from .console import CLEAR, capable, colour, terminal_width
from .progress import INDENT, field_prefix

START = ("yes", "no", "change", "exit")
ARROWS = {b"A": "up", b"B": "down", b"C": "right", b"D": "left"}
PASTE = b"\x1b[200~"
PASTE_END = b"\x1b[201~"


def _byte(fd):
    key = os.read(fd, 1)
    if not key or key == b"\x04":
        raise EOFError
    return key


def _key(fd, key, *, editing=False):
    orphan = key == b"["
    if orphan:
        key = b"\x1b["
    if key != b"\x1b" and not orphan:
        return key
    while PASTE.startswith(key) or key == b"\x1bO":
        if key == PASTE:
            end = b""
            while end != PASTE_END:
                end = (end + _byte(fd))[-len(PASTE_END):]
            return "paste"
        # Once a control sequence has started, never time it out into
        # ordinary input. Only a lone Escape can cancel a draft.
        if len(key) == 1 and not select.select([fd], [], [], .1)[0]:
            return "escape"
        key += _byte(fd)
        if key[-1:] in (b"\n", b"\r"):
            return "paste"
    if editing and not orphan:
        if key in (b"\x1b[H", b"\x1bOH"):
            return "home"
        if key in (b"\x1b[F", b"\x1bOF"):
            return "end"
        if key == b"\x1b[3":
            return "delete" if _byte(fd) == b"~" else "invalid"
    if not orphan and len(key) == 3 and key[1] in b"[O":
        return ARROWS.get(key[-1:], "invalid")
    return "invalid"


@contextmanager
def _input():
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        raise PermissionError("a visible foreground terminal is required")
    fd = sys.stdin.fileno()
    old = termios.tcgetattr(fd)
    if not old[3] & termios.ICANON or os.tcgetpgrp(fd) != os.getpgrp():
        raise PermissionError("the terminal must belong to this foreground job")
    sys.stdout.flush()
    resized = False

    def resize(*_):
        nonlocal resized
        resized = True

    def changed():
        nonlocal resized
        value, resized = resized, False
        return value

    handler = signal.signal(signal.SIGWINCH, resize)
    try:
        tty.setcbreak(fd, termios.TCSAFLUSH)
        if capable(sys.stdout):
            print("\x1b[?2004h", end="")
        yield fd, changed
    finally:
        signal.signal(signal.SIGWINCH, handler)
        termios.tcsetattr(fd, termios.TCSAFLUSH, old)
        if capable(sys.stdout):
            print("\x1b[?2004l", end="", flush=True)


def _label(value):
    if type(value) is bool:
        return "On" if value else "Off"
    return "SMART" if value == "smart" else value.title()


def _paint(role, text):
    return colour(sys.stdout, role, text)


def _move(index, direction, count):
    return max(0, min(count-1, index+direction))


def _commands(fd, allowed, resized=None):
    """Read exact commands, disallow mixing typed tokens and navigation."""
    limit = max(map(len, allowed))
    word = ""
    moved = bad = False
    while True:
        first = _byte(fd)
        if resized and resized():
            bad = bad or moved or bool(word)
            if not bad:
                yield "invalid"
        key = _key(fd, first)
        if resized and resized():
            bad = True
        # Invalidation consumes through the delimiter. Otherwise an arbitrary
        # suffix of a rejected word could itself be a valid command.
        if bad and key not in ("paste", b"\r", b"\n"):
            continue
        if key == "escape":
            yield "cancel"
            return
        if key == "paste" or key in (b"\n", b"\r"):
            command = "invalid" if bad or key == "paste" or (word and word not in allowed) else word
            word = ""
            moved = bad = False
            yield command
        elif key in ARROWS.values() and not word and not bad:
            moved = True
            yield key
        elif moved or isinstance(key, str):
            bad = True
        elif key in (b"\b", b"\x7f"):
            word = word[:-1]
        elif len(word) < limit and (key.isalnum() or key == b" "):
            word += key.decode("ascii").lower()
        else:
            bad = True


def _draw(lines, previous=0):
    rich = capable(sys.stdout)
    if rich and previous:
        print("\r\x1b[%dA" % (previous-1) if previous > 1 else "", end="")
    print("\n".join((CLEAR if rich else "") + line for line in lines), end="", flush=True)


def choose(label, choices=START, default="no", *, stay=True, aliases=None):
    """Consent starts neutral. A redraw can change focus, never commit it."""
    index = choices.index(default)
    rich = capable(sys.stdout)
    unicode = (sys.stdout.encoding or "").lower().replace("-", "") == "utf8"
    separator = _paint("note", " │ " if unicode and rich else " | ")
    names = {value: value for value in choices}
    for value in choices:
        if sum(item.startswith(value[0]) for item in choices) == 1:
            names[value[0]] = value
    names.update(aliases or {})
    prefix = field_prefix(label)
    required = len(prefix) + sum(len(_label(v)) for v in choices) + 3*(len(choices)-1) + 2
    def compact():
        return (terminal_width(sys.stdout) or 80) <= required
    def draw():
        parts = [_paint("strong", "["+_label(v)+"]") if n == index else _paint("choice", _label(v))
                 for n, v in enumerate(choices)]
        _draw([(INDENT if compact() else _paint("field", prefix)) + separator.join(parts)])
    with _input() as (fd, resized):
        if compact():
            print(_paint("field", "  "+label))
        draw()
        for token in _commands(fd, names, resized):
            if token == "cancel":
                token = default
            if token in ARROWS.values():
                selected = _move(index, 1 if token in ("down", "right") else -1, len(choices))
                if rich and selected != index:
                    index = selected
                    draw()
                continue
            value = names.get(token, choices[index] if not token else None)
            if value is None or (stay and value == default):
                changed = index != choices.index(default)
                index = choices.index(default)
                if value is None or changed:
                    if not rich:
                        print()
                    draw()
                continue
            if rich:
                print(CLEAR, end="", flush=True)
            else:
                print()
            return value
    return default


def change(rows, current):
    """One draft. Each row is (key, label, eligible values)."""
    draft = dict(current)
    slots = (*rows, ("apply", "Apply", ()), ("cancel", "Cancel", ()))
    tokens = {"apply", "cancel"}
    edits = {}
    for key, label, values in rows:
        for value in values:
            token = label.lower()+" "+_label(value).lower()
            edits[token] = key, value
            if key == "long_step":
                edits[str(value)] = key, value
    focus = 0
    rich = capable(sys.stdout)
    def draw(previous=0):
        lines = []
        for i, (key, label, values) in enumerate(slots):
            if not values:
                lines.append(INDENT + _paint("strong" if i == focus else "choice",
                                             "["+label+"]" if i == focus else label))
                continue
            # Selection markers replace gutter spaces. Neither column moves.
            name = field_prefix(label)
            value = _label(draft[key])
            if i == focus:
                lines.append(_paint("strong", name[:-1]+"["+value+"]"))
            else:
                lines.append(_paint("field", name)+_paint("choice", value))
        if not rich:
            lines.append("  Type a setting and value, Apply or Cancel")
        _draw(lines, previous)
    with _input() as (fd, _):
        draw()
        for token in _commands(fd, tokens | set(edits)):
            key, _, values = slots[focus]
            if not token:
                token = key if not values else ""
            if token in tokens:
                if rich:
                    print(CLEAR + ("\x1b[1A"+CLEAR)*(len(slots)-1), end="", flush=True)
                else:
                    print()
                return {k: v for k, v in draft.items() if current[k] != v} if token == "apply" else {}
            if token in ("up", "down") and rich:
                focus = _move(focus, 1 if token == "down" else -1, len(slots))
            elif token in ("left", "right") and rich and values:
                draft[key] = values[_move(values.index(draft[key]), 1 if token == "right" else -1, len(values))]
            elif token in edits:
                key, draft_value = edits[token]
                draft[key] = draft_value
            elif token == "invalid":
                draft = dict(current)
                focus = 0
            if not rich:
                print()
            draw(len(slots))
