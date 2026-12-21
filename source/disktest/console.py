"""Read-only operator views. Repaints never enter the evidence stream."""
import os
import textwrap
from time import monotonic
from unicodedata import category, combining, east_asian_width


def method_name(method):
    """Keep the order named Verify distinct from its end-layout observation."""
    return {"verify":"Check final layout", "extended-self-test":"Extended SMART",
            "short-self-test":"Short SMART"}.get(method, method)


def safe_text(value, unicode=False):
    text = str(value)
    return "".join(c if not category(c).startswith("C") and (unicode or c.isascii()) else
                   (" " if c.isspace() else "?") for c in text)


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
        cost = 0 if combining(char) else 2 if east_asian_width(char) in ("F", "W") else 1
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
    "choice": "1;95", "success": "1;92", "warning": "1;93",
    "error": "1;91", "step": "92", "progress": "1;96", "value": "0",
}
RESET = "\x1b[0m"
CLEAR = "\r\x1b[2K"


def capable(stream, term=None):
    try:
        return bool(stream and stream.isatty() and
                    (term or os.environ.get("TERM")) not in ("", None, "dumb"))
    except (AttributeError, OSError, ValueError):
        return False


def colour(stream, role, text, *, term=None):
    if not text or role not in PALETTE or not capable(stream, term) or os.environ.get("NO_COLOR"):
        return text
    return "\x1b[" + PALETTE[role] + "m" + text + RESET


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


def _rate(n):
    unit = "B"
    for next_unit in ("KiB", "MiB", "GiB", "TiB", "PiB"):
        if n < 1024:
            break
        n /= 1024
        unit = next_unit
    return ("%g" % round(n, 1)) + " " + unit + "/s"


MIN_FILL_CELLS = 6
MAX_FILL_CELLS = 48
BAR_DECORATION = len(" []")
SURFACE_RESERVE = 40


def progress(session, now, width, *, unicode=False, phase=None):
    if type(width) is not int or width < 1:
        raise ValueError("positive width required")
    surface, plan = session.surface, session.plan
    if plan.surface is None:
        return next((value for value in ("SMART  reported progress only", "SMART", "?")
                     if len(value) <= width), "?")
    unit = plan.target.logical
    passes = 2 if plan.readback else 1
    total = plan.target.blocks * unit * passes
    done = surface.coverage.count(surface.proof) * unit
    comparing = plan.readback and done == total//2 and phase != plan.surface
    if plan.readback:
        done += surface.coverage.count("compared") * unit
    percent = done * 100 // total
    rate, eta = "rate ?", "ETA ?"
    if now > 0 and done:
        rate = _rate(done / now)
        seconds = ((total - done) * now + done - 1) // done
        eta = "ETA " + ("%ds" % seconds if seconds < 3600 else "%gh" % round(seconds / 3600, 1))
    if done == total:
        eta = "ETA 0s"
    label = "%d%%" % percent
    values = "%d/%d %s  %s  %s" % (2 if comparing else 1, passes, label, rate, eta)
    if len(values) > width:
        return next((text for text in (label+" "+eta, label) if len(text) <= width), "?")
    prefix = "compared " if comparing else surface.proof + " "
    # The active method is already visible. Spend scarce room on confirmed
    # coverage before repeating the phase, even when rate or ETA gains a digit.
    if len(prefix) + len(values) + BAR_DECORATION + MIN_FILL_CELLS <= width:
        values = prefix + values
    space = min(MAX_FILL_CELLS, width - len(values) - BAR_DECORATION)
    if space >= 3:
        filled = space * done // total
        bar = ("█" if unicode else "#") * filled + ("░" if unicode else "-") * (space-filled)
        values += " [" + bar + "]"
    return values


def status_rows(session, now):
    status, result = session.control_status(), session.decision()
    step, work = session.choose(now), session.surface
    rows = ["Result  " + (result.grade or "No grade"), "Why  " + result.explanation(),
            result.procedure_status(),
            "Next  " + method_name(step.method) + "  " + step.reason]
    if status.panel_open:
        resumed = session.on_resume(now)
        rows.extend(("If ended now  " + (result.grade or "No grade"),
                     "On resume  " + method_name(resumed.method),
                     "Samples verified  %d/%d" % (len(work.confirmed_samples.intersection(
                         session.plan.procedure.samples)), len(session.plan.procedure.samples)),
                     "Errors  %d  Open issues  %d" % (len(result.failures), len(session.concerns))))
        warnings = []
        latest = session.previous.get("media_errors")
        if latest and latest.advisory == "temperature":
            warnings.append("temperature")
        wear = session.previous.get("wear") or latest
        if wear and session.plan.wear_band(wear) == "warning":
            warnings.append("SSD wear %d%% used" % wear.used_percent())
        rows.append(("Warnings  %d  " % len(warnings) + ", ".join(warnings)).rstrip())
    if step.wake is not None:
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
        if session.plan.readback:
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
        available = session.skippable()
        if available:
            rows.append("Skip " + available)
        rows.append("Resume   Details   Finish unit   End run")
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


class Display:
    """Optional one-line TTY. Caught output loss has no controller side effect."""

    def __init__(self, stream, *, term=None):
        self.stream = stream
        self.painted = False
        self.lost = False
        self.next_refresh = 0
        self.term = term
        self.tty = capable(stream, term)
        self.unicode = getattr(stream, "encoding", "").lower().replace("-", "") == "utf8" if self.tty else False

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
            try:
                width = max(1, (os.get_terminal_size(self.stream.fileno()).columns or 80) - TTY_MARGIN)
            except (ValueError, OSError):
                self.lost = True
                return
            self.next_refresh = monotonic() + REFRESH_SECONDS
            label = ""
            if width >= 55:
                if session.active:
                    label = method_name(session.active.action.method)
                    if session.last_progress is not None:
                        label += " %d B reported" % session.last_progress
                else:
                    label = method_name(session.choose(now).method)
                suffix = "  |  Surface  " if session.plan.surface else "  |  "
                label = safe_text(label, self.unicode)+suffix
                if len(label) > width - SURFACE_RESERVE:
                    label = "Surface  " if session.plan.surface else ""
            text = label + progress(session, now, width-len(label), unicode=self.unicode)
            self._send(CLEAR + colour(self.stream, "progress", text, term=self.term))
            self.painted = True

    def finish(self):
        if self.painted and not self.lost:
            self._send(CLEAR)
        self.painted = False
