"""Read-only operator views. Repaints never enter the evidence stream."""
import os
import textwrap
from time import monotonic
from unicodedata import category, combining, east_asian_width

from .controls import panel_choices
from .progress import duration, progress


def method_name(method):
    """Keep the order named Verify distinct from its end-layout observation."""
    return {"verify":"Check final layout", "extended-self-test":"Extended SMART",
            "short-self-test":"Short SMART"}.get(method, method)


def safe_text(value, unicode=False):
    text = str(value)
    return "".join(c if not category(c).startswith("C") and (unicode or c.isascii()) else
                   (" " if c.isspace() else "?") for c in text)


def cells(char):
    return 0 if combining(char) else 2 if east_asian_width(char) in ("F", "W") else 1


def wrapped(value, width, unicode):
    """Bound each printed line in terminal cells, including wide glyphs."""
    if type(width) is not int or width < 1:
        raise ValueError("positive width required")
    text = safe_text(value, unicode)
    if text.isascii():
        yield from textwrap.wrap(text, width=width, break_on_hyphens=False)
        return
    line, used = [], 0
    for char in text:
        cost = cells(char)
        if cost > width:
            char, cost = "?", 1
        if used + cost > width:
            yield "".join(line)
            line, used = [], 0
        line.append(char)
        used += cost
    if line:
        yield "".join(line)


def terminal_width(stream):
    """Measure each new frame. A pipe or file has no terminal width."""
    try:
        if stream.isatty():
            return os.get_terminal_size(stream.fileno()).columns or 80
    except (AttributeError, ValueError, OSError):
        pass
    return None


def screen_lines(stream, value, *, reserve=0):
    width = terminal_width(stream)
    if width is None:
        yield safe_text(value, True)
        return
    unicode = (getattr(stream, "encoding", "") or "").lower().replace("-", "") == "utf8"
    yield from wrapped(value, max(1, width-reserve), unicode)


# Style is applied only after text sanitisation and layout in visible cells.
PALETTE = {
    "heading": "1;97", "strong": "1;97", "field": "96", "note": "90",
    "input": "97", "choice": "1;95", "success": "1;92", "warning": "1;93",
    "error": "1;91", "step": "92", "progress": "1;96", "value": "0",
}
RESET = "\x1b[0m"
CLEAR = "\r\x1b[2K"


def capable(stream, term=None):
    try:
        return bool(stream and stream.isatty() and
                    (os.environ.get("TERM") if term is None else term) not in ("", None, "dumb", "unknown"))
    except (AttributeError, OSError, ValueError):
        return False


def style(stream, role, *, term=None):
    if role not in PALETTE or not capable(stream, term) or os.environ.get("NO_COLOR"):
        return ""
    return "\x1b[" + PALETTE[role] + "m"


def colour(stream, role, text, *, term=None):
    start = style(stream, role, term=term)
    return start + text + RESET if start and text else text


def render(stream, text, role="value", key=""):
    """Fit a hanging indent when useful. Preserve long values at every width."""
    width = terminal_width(stream)
    if width is None:
        yield safe_text(key+text, True)
        return
    if not key and not text:
        yield ""
        return
    unicode = (getattr(stream, "encoding", "") or "").lower().replace("-", "") == "utf8"
    if key and width < len(key)+24:
        text, key = key.lstrip()+text, ""
    if not key:
        for line in wrapped(text, width, unicode):
            yield colour(stream, role, line)
        return
    main = "field"
    value = None if role == "field" else role
    prefix = colour(stream, main, key)
    for line in wrapped(text, width - len(key), unicode):
        yield prefix + colour(stream, value, line)
        prefix = " " * len(key)


def sample_summary(session):
    """Count approved sample locations with comparison evidence, never budget debits."""
    planned = session.plan.procedure.samples
    verified = session.surface.confirmed_samples.intersection(planned)
    size = sum(hi-lo for lo, hi in verified)*session.plan.target.logical
    return "%d/%d   %d bytes" % (len(verified), len(planned), size)


def status_rows(session, now):
    status, result = session.control_status(), session.decision()
    step, work = session.choose(now), session.surface
    rows = ["Result  " + (result.grade or "No grade"), "Why  " + result.explanation(),
            result.procedure_status(), "Elapsed  " + duration(now),
            "Next  " + method_name(step.method) + "  " + step.reason]
    if session.counter_change is not None:
        rows.append("Non-medium counter  %d to %d" % session.counter_change)
        rows.append("Path evidence  " + ("missing for this change" if session.unresolved_path else "matched"))
    resumed = step
    if status.panel_open:
        resumed = session.on_resume(now)
        # The path investigation is tracked separately from retained concerns.
        issues = len(session.concerns) + int(session.unresolved_path)
        rows.extend(("If ended now  " + (result.grade or "No grade"),
                     "On resume  " + method_name(resumed.method),
                     "Samples verified  " + sample_summary(session),
                     "Errors  %d  Open issues  %d" % (len(result.failures), issues)))
        warnings = []
        latest = session.previous.get("media_errors")
        if latest and latest.advisory == "temperature":
            warnings.append("temperature")
        wear = session.previous.get("wear") or latest
        if wear and session.plan.wear_band(wear) == "warning":
            warnings.append("SSD wear %d%% used" % wear.used_percent())
        rows.append(("Warnings  %d  " % len(warnings) + ", ".join(warnings)).rstrip())
    if resumed.method == "wait":
        if resumed != step:
            rows.append("Wait reason  " + resumed.reason)
        if session.journal_failed:
            rows.append("Private evidence unavailable. No new work can start.")
        elif resumed.needs_input and session.blocked_routes():
            rows.append("After resume  automatic checks of the missing capability" if status.panel_open else
                        "Next  automatic checks of the missing capability")
        elif resumed.needs_input and work.budget_short():
            rows.append("Waiting cannot increase the approved allowance. End run to review incomplete work.")
        elif resumed.wake is not None and not resumed.needs_input:
            rows.append("Next check in  %ds" % max(0, resumed.wake - now))
    elif step.wake is not None:
        rows.append("Wake  %ds from start" % step.wake)
    if session.active:
        active = session.active.action
        rows.append("Worker  #%d %s  %s" % (status.ticket, method_name(active.method), status.actor.value))
        if active.span:
            rows.append("Working  [%d, %d)" % active.span)
        if session.last_progress is not None:
            rows.append("Reported  %s bytes by worker" % session.last_progress)
    if status.draining_ticket:
        rows.append("Draining  #%d" % status.draining_ticket)
    if session.possible or session.effect_conflict:
        rows.append("Uncertain  [%d, %d)" % (session.possible or session.effect_conflict))
    if session.plan.surface:
        gap = work.coverage.first_gap(work.proof)
        if gap:
            rows.append("Missing  [%d, %d)  first open range" % gap)
        if work.needs_comparison:
            remaining = work.coverage.first_gap("compared")
            if remaining:
                rows.append("Missing comparison  [%d, %d)" % remaining)
        if work.proof == "written":
            rows.append("Persisted  %d bytes" % (work.coverage.count("persisted") * session.plan.target.logical))
    if session.skipped:
        rows.append("Skipped  " + ", ".join(sorted(session.skipped)))
    if session.reopening:
        rows.append("Approval required for reviewed changes")
    if session.attempts:
        rows.append("Attempts  " + ", ".join("%s %d" % (method_name(k), n) for k, n in session.attempts.items()))
    if status.panel_open:
        rows.append(panel_choices(session.skippable(), ending=status.ending))
    if step.method == "review":
        available = session.review_options()
        if available == (None,):
            rows.append("Reopen")
        elif available:
            rows.extend("Retry " + name for name in available)
        rows.append("Exit")
    return rows


def panel(session, now, *, width=80, unicode=False):
    lines = [progress(session, now, width, unicode=unicode)]
    for row in status_rows(session, now):
        lines.extend(wrapped(row, width, unicode))
    return "\n".join(lines)


REFRESH_SECONDS = 0.25
# Leave space for the line discipline to echo an interrupt before repaint.
TTY_MARGIN = len("^C") + 1


def progress_row(stream, session, now, *, phase=None, term=None, wait=None):
    """Apply identical indentation, character set and interrupt margin at both sinks."""
    width = max(1, (terminal_width(stream) or 80) - TTY_MARGIN)
    indent = "  " if width >= 40 else ""
    utf = capable(stream, term) and (getattr(stream, "encoding", "") or "").lower().replace("-", "") == "utf8"
    if wait is not None:
        # Keep the control visible even when a narrow terminal clips the reason.
        hint = "Wait  Ctrl+C  " + safe_text(wait.reason)
        return (indent + hint)[:width].rstrip()
    return indent + progress(session, now, width-len(indent), unicode=utf, phase=phase)


class Display:
    """Optional one-line TTY. Caught output loss has no controller side effect."""

    def __init__(self, stream, *, term=None):
        self.stream = stream
        self.painted = False
        self.lost = False
        self.next_refresh = 0
        self.term = term
        self.tty = capable(stream, term)

    def _send(self, text):
        try:
            self.stream.write(text)
            self.stream.flush()
        except (OSError, ValueError):
            self.lost = True

    def pulse(self, session, now):
        if self.tty and not self.lost and monotonic() >= self.next_refresh:
            self.repaint(session, now)

    def repaint(self, session, now):
        if self.tty and not self.lost:
            self.next_refresh = monotonic() + REFRESH_SECONDS
            step = None if session.active else session.choose(now)
            phase = step.method if step else None
            text = progress_row(self.stream, session, now, phase=phase, term=self.term,
                                wait=step if phase == "wait" else None)
            self._send(CLEAR + colour(self.stream, "progress", text, term=self.term))
            self.painted = True

    def finish(self):
        if self.painted and not self.lost:
            self._send(CLEAR)
        self.painted = False
