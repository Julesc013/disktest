"""Transient foreground choices. No session, approval or effect authority."""
from contextlib import contextmanager
import os
import select
import signal
import sys
import termios
import tty

from .console import CLEAR, capable, colour, render, terminal_width, wrapped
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
    # Only an actual ESC introduces a control sequence inside a text field.
    # Consent menus still quarantine a paste marker split across prompts.
    orphan = not editing and key == b"["
    if orphan:
        key = b"\x1b["
    if key != b"\x1b" and not orphan:
        return key
    while PASTE.startswith(key) or key == b"\x1bO":
        if key == PASTE:
            end = b""
            captured = bytearray()
            while end != PASTE_END:
                byte = _byte(fd)
                end = (end + byte)[-len(PASTE_END):]
                if editing:
                    captured += byte
            if editing:
                return ("text", bytes(captured[:-len(PASTE_END)]))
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
    return {"smart": "SMART", "QO": "QO", "": "(empty)"}.get(value, value.title())


def _paint(role, text):
    return colour(sys.stdout, role, text)


def _move(index, direction, count):
    return max(0, min(count-1, index+direction))


def _commands(fd, allowed, resized=None, *, draft=False, preview=None, number_keys=False):
    """Read exact commands, disallow mixing typed tokens and navigation."""
    limit = max(map(len, allowed))
    alphabet = set("".join(allowed))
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
        elif (moved and not draft) or isinstance(key, str):
            bad = True
        elif key in (b"\b", b"\x7f"):
            word = word[:-1]
        elif len(word) < limit and key.isascii() and key.decode("ascii").lower() in alphabet:
            word += key.decode("ascii").lower()
            # A bare number can only nominate an inspected row. Keep prefixes,
            # arrow edits, buffered lines and all consent prompts explicit.
            if number_keys and word=="h" and "h" in allowed and not select.select([fd],[],[],0)[0]:
                yield "h"
                return
            if (number_keys and not moved and word.isdecimal() and type(allowed.get(word)) is int
                    and not any(k!=word and k.startswith(word) for k in allowed)
                    and not select.select([fd],[],[],0)[0]):
                yield word
                return
        else:
            bad = True
        if preview and (not moved or draft and key not in ARROWS.values()) and not select.select([fd], [], [], 0)[0]:
            preview("" if bad else word)


def _draw(lines):
    rich = capable(sys.stdout)
    print("\n".join((CLEAR if rich else "") + line for line in lines), end="", flush=True)


def _redraw(previous, lines, width):
    """Update an existing panel from its bottom row without blanking it first."""
    if not previous or not capable(sys.stdout) or len(lines) != len(previous) or width != terminal_width(sys.stdout):
        if previous:
            _clear(len(previous))
        _draw(lines)
        return
    bottom = index = len(lines) - 1
    parts = []
    for row, (before, after) in enumerate(zip(previous, lines)):
        if before == after:
            continue
        if row != index:
            parts.append("\x1b[%d%s" % (abs(row-index), "A" if row < index else "B"))
        parts.extend(("\r", after, "\x1b[K"))
        index = row
    if index < bottom:
        parts.append("\x1b[%dB" % (bottom-index))
    if parts:
        print("".join(parts), end="", flush=True)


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
    previous, columns, shown = [], None, index

    def draw(active):
        nonlocal previous, columns, shown
        width = max(1, (terminal_width(sys.stdout) or 80)-1)
        prefix = field_prefix(label)[:-1] if width >= 47 else " "
        lines = [] if len(prefix) > 1 else [
            _paint("field", part) for part in wrapped(INDENT+label, width, unicode)]
        line = _paint("field", prefix)
        used = len(prefix)
        for n, value in enumerate(choices):
            text = _label(value)
            part = "["+text+"]" if n == active else " "+text+" "
            if used > len(prefix):
                if used+3+len(part) > width:
                    lines.append(line)
                    used = len(prefix)
                    line = " "*used
                else:
                    line += separator
                    used += 3
            line += _paint("strong" if n == active else "choice", part)
            used += len(part)
        lines.append(line)
        # A refused command must visibly restore the safe choice.
        _redraw(previous, lines, None if previous == lines else columns)
        previous, columns, shown = lines, width+1, active

    def typed(word):
        target = choices.index(names.get(word, choices[index]))
        if target != shown and rich:
            draw(target)

    with _input() as (fd, resized):
        draw(index)
        for token in _commands(fd, names, resized, preview=typed):
            if token == "cancel":
                token = default
            if token in ARROWS.values():
                selected = _move(index, 1 if token in ("down", "right") else -1, len(choices))
                if rich and selected != index:
                    index = selected
                    draw(index)
                continue
            value = names.get(token, choices[index] if not token else None)
            if value is None or (stay and value == default):
                index = choices.index(default)
                if value is None or shown != index:
                    draw(index)
                continue
            _clear(len(previous))
            return value
    return default


def _clear(rows):
    if capable(sys.stdout):
        print(CLEAR + ("\x1b[1A"+CLEAR)*(rows-1), end="")
    else:
        print()


def _option(label, value, selected):
    """Keep both ends of a selection outside the label and value columns."""
    name = field_prefix(label)
    role = "strong" if selected else "choice"
    if selected:
        name = name[:-1]+"["
    room = (terminal_width(sys.stdout) or 80)-len(name)-2
    if room < 8:
        yield _paint("field", INDENT+label)
        name = " [" if selected else INDENT
        room = max(1, (terminal_width(sys.stdout) or 80)-4)
    utf = (sys.stdout.encoding or "").lower().replace("-", "") == "utf8"
    pieces = list(wrapped(value, room, utf)) or [""]
    for i, part in enumerate(pieces):
        suffix = "]" if selected and i+1 == len(pieces) else ""
        yield _paint("strong" if selected else "field", name)+_paint(role, part+suffix)
        name = " " * len(name)


def change(rows, current, *, validate=None, defaults=None, edit_text=None, note=None):
    """One draft for a pending order or persistent choices. Only Apply returns edits."""
    draft = dict(current)
    actions = ["apply", "cancel"]
    if defaults is not None:
        actions.insert(0, "reset all")
    slots = [*rows, *((name, name.title(), ()) for name in actions)]
    tokens = set(actions)
    edits = {}
    for key, label, values in rows:
        if values is None:
            tokens.add(label.lower())
            if key == "prefix":
                edits[label.lower()+" empty"] = key, ""
        for value in values or ():
            token = label.lower()+" "+_label(value).lower()
            edits[token] = key, value
            if key == "recording":
                edits["recording "+_label(value).lower()] = key, value
            if value == "":
                edits[label.lower()+" empty"] = key, value
            if key == "long_step":
                edits[str(value)] = key, value
    tokens.update(edits)
    rich = False
    focus, warning = 0, ""

    def delta(changes):
        return {k: v for k, v in changes.items() if current[k] != v}

    def update(key, value):
        nonlocal warning
        try:
            if validate:
                validate(delta(dict(draft, **{key: value})))
            if note and value != draft[key]:
                note("Selected", {key: (draft[key], value)})
            draft[key] = value
        except (OSError, ValueError) as exc:
            warning = str(exc)
            if note:
                note("Refused", {key: (draft[key], value)}, warning)

    def draw(previous=(), width=None):
        nonlocal rich
        lines = []
        for i, (key, label, values) in enumerate(slots):
            if values == ():
                lines.append(INDENT + _paint("strong" if i == focus else "choice",
                                             "["+label+"]" if i == focus else label))
            else:
                value = _label(draft[key]) if values is not None else (
                    "(default)" if draft[key] is None else draft[key] or "(empty)")
                lines.extend(_option(label, value, i == focus))
        if warning:
            lines.extend(render(sys.stdout, warning, "warning", field_prefix("Unavailable")))
        # A scrolled or reflowed panel has no trustworthy cursor origin.
        # Use typed choices and never move up into previous terminal output.
        size = os.get_terminal_size(sys.stdout.fileno())
        columns, height = size.columns or 80, size.lines or 24
        rich = capable(sys.stdout) and columns >= 40 and len(lines) < height
        if not rich:
            labels = []
            for key, label, values in rows:
                value = _label(draft[key]) if values is not None else draft[key] or "(empty)"
                labels.append(label+" "+str(value))
            labels.extend([warning, "Type a setting and value, "+", ".join(x.title() for x in actions)])
            print("\n"+"\n".join(part for label in labels for part in wrapped(label, max(1,columns-1),False)),
                  flush=True)
            return (), None
        if previous and (width != columns or len(previous) >= height):
            print()
            previous = ()
        _redraw(previous, lines, width)
        return lines, columns

    while True:
        with _input() as (fd, resized):
            panel, width = draw()
            for token in _commands(fd, tokens, resized, draft=True):
                key, label, values = slots[focus]
                if not token and rich:
                    token = label.lower() if values is None else key if not values else ""
                if token in ("apply", "cancel"):
                    if panel:
                        _clear(len(panel))
                    if token == "cancel" and note:
                        note("Cancelled", {})
                    return delta(draft) if token == "apply" else {}
                warning = ""
                if token in ("up", "down") and rich:
                    focus = _move(focus, 1 if token == "down" else -1, len(slots))
                elif token in ("left", "right") and rich and values:
                    n = _move(values.index(draft[key]), 1 if token == "right" else -1, len(values))
                    update(key, values[n])
                elif token == "reset all" and defaults is not None:
                    draft.update(defaults)
                elif token in edits:
                    update(*edits[token])
                elif token == "invalid":
                    warning = "Unknown choice. Draft unchanged."
                elif token and token in tokens:
                    focus = next(i for i, row in enumerate(rows) if row[1].lower() == token)
                    key, label, _ = rows[focus]
                    if panel:
                        _clear(len(panel))
                    break
                panel, width = draw(panel, width)
        # Leave cbreak while the normal, white line editor owns path entry.
        try:
            update(key, edit_text(key, label, draft[key]))
        except ValueError as exc:
            warning = str(exc)


def drive_panel(lines, choices, count, *, previous=(), columns=None):
    """Only visible drives have a cursor position. Selection never approves."""
    actions = ["refresh", *(str(i) for i in range(1,count+1)), "exit"]
    index = 1 if count else 0
    with _input() as (fd, resized):
        def draw(word=""):
            nonlocal previous, columns
            size = os.get_terminal_size(sys.stdout.fileno())
            width, height = (size.columns or 80)-1, size.lines or 24
            typed = choices.get(word)
            visible = type(typed) is int and 1 <= typed <= count
            focus = typed if visible else index
            page = lines(focus-1, width, height)
            label = actions[focus].title() if not word or visible else "Type"
            prompt = "  Select drive [%s] > %s" % (label, word)
            page.append(_paint("input", prompt[:max(1,width)]))
            _redraw(previous, page, columns)
            previous, columns = page, size.columns

        draw()
        for key in _commands(fd, choices, resized, draft=True, preview=draw, number_keys=True):
            if key in ARROWS.values():
                index = _move(index, 1 if key in ("right","down") else -1, len(actions))
                draw()
                continue
            if key == "cancel":
                key = "exit"
            # Mark the ready prompt dirty after each completed command.
            previous[-1] = None
            return key or actions[index].lower(), previous, columns
