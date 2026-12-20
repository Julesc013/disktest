"""Optional operator text sinks. Private evidence is owned by the session."""
from contextlib import contextmanager
from hashlib import sha256
import os
from pathlib import Path
import re

from .console import safe_text
from .evidence import _open_directory
from .records import Intent, Preview, Review

LEVELS = ("none", "concise", "normal", "verbose", "debug")


def edit_order(keys, prefix="QO"):
    if type(keys) is not str or type(prefix) is not str or not keys or len(keys) > 64:
        raise ValueError("enter a Quality Order")
    value = prefix
    if keys[:2].upper() == "QO":
        value = ""
    for char in keys:
        if char in ("\b", "\x7f"):
            value = value[:-1]
        elif char.isascii() and char.isalnum():
            value += char.upper()
        else:
            raise ValueError("unexpected character in Quality Order")
    if not re.fullmatch("QO[0-9]{6}", value):
        raise ValueError("expected QO and six digits")
    return value


def _component(value):
    if type(value) is not str or not value:
        raise ValueError("missing filename field")
    safe = re.sub("[^A-Za-z0-9_-]+", "-", value).strip("-_") or "unknown"
    if len(safe) > 48 or safe != value:
        safe = safe[:36] + "-" + sha256(value.encode()).hexdigest()[:10]
    return safe


@contextmanager
def activity_file(directory, order, brand, model, serial, session):
    """Exclusive output beneath a private caller-approved off-target folder."""
    stem = "_".join((edit_order(order), _component(brand), _component(model), _component(serial)))
    suffix = "-" + _component(session)[:12]
    root = Path(directory).absolute()
    folder = _open_directory(root)
    try:
        index = 0
        while True:
            extra = "" if not index else suffix + ("-%d" % index if index > 1 else "")
            name = stem + extra + ".log.txt"
            try:
                fd = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                             0o600, dir_fd=folder)
                break
            except FileExistsError:
                index += 1
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
            yield root / name, stream
    finally:
        os.close(folder)


def lines(row, level, sequence, *, header=True):
    """Render the same typed event for screen, file and private export."""
    detail = LEVELS.index(level)
    if not detail:
        return
    if type(row) is Preview:
        if header:
            yield "Quality Order  %s  %s" % (row.order, row.brand)
            yield "Drive  %s  %s  %s" % (row.identity, row.maker, row.media)
            yield "Session  %s  %s" % (row.session, row.build)
            yield "Initial layout  %s  Health  %s" % (row.layout, row.health)
        yield "Long step  %s  Principal transfer  %d bytes" % (row.long_step, row.principal_bytes)
        yield "Required  " + ", ".join(row.required)
        yield "Sample limit  %d bytes  Retry limit  %d bytes" % (row.sample_limit, row.retry_limit)
        yield "Final content  %s  Layout  blank" % row.end_content
        yield "Policy  %s  Approval required" % row.policy
    elif type(row) is Review:
        if row.method in ("approve", "reapprove", "approve-return"):
            yield "Approved  revision %d" % row.revision
        elif detail >= 2 or row.method not in ("monitor", "path"):
            extent = " [%d, %d)" % row.span if row.span else ""
            yield "%s%s  %s" % (row.method, extent, row.result)
        if row.method != "exit" and (row.next_action.method == "review" or row.decision.grade):
            yield "Result  " + (row.decision.grade or "No grade")
            yield "Why  " + ", ".join(row.decision.failures or row.decision.missing or ("all required claims confirmed",))
        if detail >= 2 or row.decision.grade or row.next_action.method == "wait":
            yield "Next  %s  %s" % (row.next_action.method, row.next_action.reason)
        if detail >= 3:
            yield "Ticket  %d  Elapsed  %ds  Route  %s" % (row.ticket, row.clock, row.next_action.route)
            if row.health is not None:
                yield "Health  %s" % row.health
    elif type(row) is Intent:
        yield "Intent  #%d %s  bytes [%d, %d)  %s" % (row.ticket, row.method, *row.span, row.route)
    else:
        yield "Effect  #%d %s  %s" % (row.intent.ticket, row.effect, row.span)
    if detail >= 4:
        yield "Evidence frame %d  %s" % (sequence, type(row).__name__)


class Output:
    def __init__(self, display, screen, level, recording):
        if display not in LEVELS or level not in LEVELS:
            raise ValueError("unknown view level")
        self.level = level
        self.sinks = (("screen", display, screen), ("recording", level, recording))
        self.lost = set()
        self.header = True

    def emit(self, row, sequence):
        for name, level, stream in self.sinks:
            if level == "none" or name in self.lost:
                continue
            try:
                if stream is None:
                    raise ValueError("unavailable output")
                for line in lines(row, level, sequence, header=self.header):
                    stream.write(safe_text(line, True) + "\n")
                stream.flush()
            except (OSError, ValueError, UnicodeError):
                self.lost.add(name)
        if type(row) is Preview:
            self.header = False


def export(snapshot, stream):
    """Export only a bounded, verified capture. Never include the unconfirmed suffix."""
    if not snapshot.verified or not snapshot.synced or type(snapshot.synced[0]) is not Preview:
        raise ValueError("need a witnessed transcript with its initial preview")
    for seq, row in enumerate(snapshot.synced, 1):
        for line in lines(row, "debug", seq, header=seq == 1):
            stream.write(safe_text(line, True) + "\n")
    if snapshot.history.outstanding or snapshot.history.unresolved:
        stream.write("Outstanding effect requires reconciliation\n")
    stream.flush()
