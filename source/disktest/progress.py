"""Format one row of confirmed surface work. A worker report cannot grant credit."""
from dataclasses import dataclass
from typing import Optional

from .controls import Actor


INDENT = "  "
GUTTER = "  "
LABEL_WIDTH = 20
VALUE_OFFSET = LABEL_WIDTH + len(GUTTER)


def field_prefix(name):
    return INDENT + name.ljust(LABEL_WIDTH) + GUTTER



BAR_STEP = 10
MAX_BAR = 60
RATE_WIDTH = 11
UNKNOWN = "--:--:--"
PHASES = {
    "baseline": "Start", "short-self-test": "Short", "extended-self-test": "SMART",
    "read": "Read", "zero": "Write", "pattern": "Write", "readback": "Compare",
    "write": "Sample", "compare": "Sample", "flush": "Flush", "label": "Label",
    "clear": "Clear", "activity": "Check", "verify": "Layout", "post": "Health",
    "monitor": "Health", "health": "Health", "review": "Review", "wait": "Wait",
}


def duration(seconds):
    if seconds is None:
        return UNKNOWN
    hours, rest = divmod(int(seconds), 3600)
    minutes, seconds = divmod(rest, 60)
    if hours >= 100:
        days, hour = divmod(hours, 24)
        return ("%dd %02dh" % (days, hour)).rjust(8)
    return "%02d:%02d:%02d" % (hours, minutes, seconds)


def amount(n, unit="bytes"):
    """Match marketed drive units and keep the exact integer beside them."""
    raw = "%s %s" % ("?" if n is None else n,unit)
    if type(n) is not int or n < 10**6:
        return raw
    scale = 10**6
    for label in ("MB","GB","TB","PB","EB"):
        hundredths = (n*100+scale//2)//scale
        if hundredths < 1000*100 or label=="EB":
            whole,part = divmod(hundredths,100)
            value = ("%d.%02d" % (whole,part)).rstrip("0").rstrip(".")
            prefix = "" if n*100==hundredths*scale else "~"
            return "%s%s %s (%s)" % (prefix,value,label,raw)
        scale *= 1000


def quantity(n):
    unit = "B"
    for higher in ("KiB", "MiB", "GiB", "TiB", "PiB", "EiB"):
        if n < 1024:
            break
        n /= 1024
        unit = higher
    value = ("%g" % round(n, 1)) if n < 1000 else str(round(n))
    if 0 < n < 0.1:
        value = "<0.1"
    return value + " " + unit


@dataclass(frozen=True)
class Meter:
    done: int
    total: int
    elapsed: int
    number: int
    passes: int
    phase: str
    paused: bool = False
    reported: Optional[int] = None

    def row(self, width, unicode):
        percent = "%d%%" % (self.done * 100 // self.total)
        pass_number = "%d/%d" % (self.number, self.passes)
        elapsed = duration(self.elapsed)
        rate = "--"
        remaining = None
        if self.elapsed and self.done:
            rate = quantity(self.done / self.elapsed) + "/s"
            remaining = ((self.total - self.done)*self.elapsed + self.done-1)//self.done
        if self.done == self.total:
            remaining = 0
        eta = "ETA " + ("paused" if self.paused and remaining != 0 else duration(remaining))
        detail = pass_number + " " + percent.rjust(4)
        phase = self.phase.ljust(7) + " " + detail
        aligned = phase.ljust(VALUE_OFFSET)
        eta = eta.ljust(len("ETA "+UNKNOWN))
        rate = rate.rjust(RATE_WIDTH)
        done, total = quantity(self.done), quantity(self.total)
        # Rounded totals may be equal while the last extent is still owed.
        size = (quantity(self.total-self.done)+" left"
                if self.done < self.total and done == total else done+" / "+total).rjust(24)
        left, full, empty, right = ("│", "█", "░", "│") if unicode else ("[", "#", "-", "]")

        # The left edge is identical to every other value. Below the
        # workshop widths, drop optional fields before shortening the label.
        layouts = []
        # Never trade the current action's rate, ETA or bar width for a
        # partial worker count. The control panel retains exact reported bytes.
        if self.reported is not None:
            amount_pending = quantity(self.reported).rjust(8)
            size = ("Unconfirmed " + amount_pending).rjust(24)
            if not self.done:
                pending = "Pending " + amount_pending
                layouts.extend((
                    (MAX_BAR, "  ", aligned, ("Elapsed "+elapsed, eta, rate, size)),
                    (30, " ", aligned, (elapsed, eta, pending)),
                    (20, " ", aligned, (eta, pending)),
                    (10, " ", aligned, (pending,))))
            else:
                aligned = (phase + "  I/O").ljust(VALUE_OFFSET)
        short = rate.strip()
        if len(short) > 7:
            short = short.replace(" ", "").replace("iB/", "/")
        compact = short
        if len(compact) > 7 and "." in compact:
            number, unit = rate.strip().split()
            compact = "%.0f%s" % (float(number), unit.replace("iB/", "/"))
        layouts.extend((
            (MAX_BAR, "  ", aligned, ("Elapsed "+elapsed, eta, rate, size)),
            (30, "  ", aligned, (elapsed, eta, rate)),
            (20, " ", aligned, (elapsed, eta, short.rjust(8))),
            (10, " ", aligned, (eta, compact.rjust(7))),
            (10, " ", aligned, (eta,)),
            (10, " ", detail + " ", (eta,)),
            (10, " ", percent.rjust(4) + " ", (eta,)),
            (10, " ", percent.rjust(4) + " ", ())))
        for minimum, gap, label, fields in layouts:
            tail = "".join(gap + value for value in fields)
            room = width - len(label + left + right + tail)
            if room >= minimum:
                cells = min(MAX_BAR, room // BAR_STEP * BAR_STEP)
                filled = cells * self.done // self.total
                bar = full*filled + empty*(cells-filled)
                return (label + left + bar + right + tail).rstrip()
        return next((x for x in (percent+" "+eta.rstrip(), percent) if len(x) <= width), "?")


def progress(session, now, width, *, unicode=False, phase=None):
    """Rate and ETA belong to one action. The assessment owns completion."""
    if type(width) is not int or width < 1:
        raise ValueError("positive width required")
    plan, surface, ticket = session.plan, session.surface, session.active
    paused = session.panel_open and session.actor in (Actor.PAUSED, Actor.IDLE)
    if phase is None and ticket:
        phase = ticket.action.method
    if phase is None:
        phase = ("readback" if surface.needs_comparison and
                 surface.coverage.covers(surface.proof, *surface.whole) else plan.surface)
    if plan.surface is None or phase not in (plan.surface, "readback"):
        name = PHASES.get(phase, "SMART" if plan.surface is None else "Work")
        status = "Paused" if paused else "Waiting" if phase == "wait" else "In progress"
        if not ticket and phase is None:
            status = "Reported progress only"
        return next((item for item in (name.ljust(VALUE_OFFSET)+status, name, "?")
                     if len(item) <= width), "?")
    unit = plan.target.logical
    comparing = phase == "readback"
    done = surface.coverage.count("compared" if comparing else surface.proof) * unit
    reported = None
    if ticket and ticket.action.method == phase and ticket.action.span:
        lo, hi = ticket.action.span
        length = (hi-lo)*unit
        count = session.last_progress
        if length > session.request_size(ticket):
            reported = count if type(count) is int and 0 < count <= length else 0
    elapsed = max(0, int(now) - surface.started.get(phase, int(now)))
    meter = Meter(done, plan.target.blocks * unit, elapsed, 2 if comparing else 1,
                  2 if surface.needs_comparison else 1, PHASES[phase], paused, reported)
    return meter.row(width, unicode)
