"""Format one row of confirmed surface work. A worker report cannot grant credit."""
from dataclasses import dataclass
from typing import Optional

from .controls import Actor


LABEL_WIDTH = 20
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
        aligned = phase.ljust(LABEL_WIDTH)
        eta = eta.ljust(len("ETA "+UNKNOWN))
        rate = rate.rjust(RATE_WIDTH)
        done, total = quantity(self.done), quantity(self.total)
        # Rounded totals may be equal while the last extent is still owed.
        size = (quantity(self.total-self.done)+" left"
                if self.done < self.total and done == total else done+" / "+total).rjust(24)
        left, full, empty, right = ("│", "█", "░", "│") if unicode else ("[", "#", "-", "]")

        # Reserve complete fields, including the interrupt margin supplied by
        # the caller. The two compact forms close the gutter before losing data.
        layouts = ()
        if self.reported is not None:
            activity = "Unconfirmed " + quantity(self.reported).rjust(9)
            layouts = (
                (3*BAR_STEP, "  ", aligned, (elapsed, eta, rate, activity)),
                (2*BAR_STEP, " ", phase, (eta, rate, activity)),
                (BAR_STEP, " ", phase, (eta, activity)),
                (BAR_STEP, " ", phase, (activity,)))
        for minimum, gap, label, fields in layouts + (
                (MAX_BAR, "  ", aligned, ("Elapsed "+elapsed, eta, rate, size)),
                (3*BAR_STEP, "  ", aligned, (elapsed, eta, rate)),
                (2*BAR_STEP, " ", phase, (elapsed, eta, rate)),
                (BAR_STEP, " ", phase, (eta, rate)),
                (BAR_STEP, " ", detail, (eta, rate)),
                (BAR_STEP, " ", percent.rjust(4), (eta,)),
                (BAR_STEP, " ", percent.rjust(4), ())):
            tail = "".join(gap + value for value in fields)
            room = width - len(label + gap + left + right + tail)
            if room >= minimum:
                cells = min(MAX_BAR, room // BAR_STEP * BAR_STEP)
                filled = cells * self.done // self.total
                bar = full*filled + empty*(cells-filled)
                return (label + gap + left + bar + right + tail).rstrip()
        return next((x for x in (percent+" "+eta.rstrip(), percent) if len(x) <= width), "?")


def progress(session, now, width, *, unicode=False, phase=None):
    if type(width) is not int or width < 1:
        raise ValueError("positive width required")
    plan, surface = session.plan, session.surface
    if plan.surface is None:
        return next((x for x in ("SMART  reported progress only", "SMART", "?") if len(x) <= width), "?")
    unit = plan.target.logical
    capacity = plan.target.blocks * unit
    passes = 2 if surface.needs_comparison else 1
    done = surface.coverage.count(surface.proof) * unit
    comparing = surface.needs_comparison and done == capacity and phase != plan.surface
    if surface.needs_comparison:
        done += surface.coverage.count("compared") * unit
    if phase is None and session.active:
        phase = session.active.action.method
    phase = phase or ("readback" if comparing else plan.surface)
    paused = session.panel_open and session.actor in (Actor.PAUSED, Actor.IDLE)
    reported = None
    ticket = session.active
    if ticket and ticket.action.method in (plan.surface,"readback") and ticket.action.span:
        lo, hi = ticket.action.span
        length = (hi-lo)*unit
        count = session.last_progress
        if length > session.request_size(ticket):
            reported = count if type(count) is int and 0 < count <= length else 0
    meter = Meter(done, capacity*passes, int(now), 2 if comparing else 1,
                  passes, PHASES.get(phase, "Work"), paused, reported)
    return meter.row(width, unicode)
