"""Format one row of confirmed surface work. A worker report cannot grant credit."""
from dataclasses import dataclass

from .controls import Actor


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
    reported: int = 0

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
        stats = self._columns(width, percent, pass_number, elapsed, eta, rate)
        if not stats:
            return next((x for x in (percent+" "+eta, percent) if len(x) <= width), "?")
        gap, values = stats
        room = width - len(values) - len(gap) - len("[]")
        cells = min(MAX_BAR, room // BAR_STEP * BAR_STEP)
        filled = cells * self.done // self.total
        full, empty = ("█", "░") if unicode else ("#", "-")
        bar = full*filled + empty*(cells-filled)
        if self.reported and filled < cells:
            # A hollow marker is an observation only. Never add reported
            # bytes to the solid fill, percentage, rate or completion ETA.
            cursor = min(cells-1, (self.done+self.reported) * cells // self.total)
            bar = bar[:cursor] + ("›" if unicode else ">") + bar[cursor+1:]
        return "[" + bar + "]" + gap + values

    def _columns(self, width, percent, number, elapsed, eta, rate):
        # Budget a complete field before fitting the bar. Changes in values
        # never move the right edge of the rate or the start of the ETA.
        detail = number + " " + percent.rjust(4)
        eta = eta.ljust(len("ETA "+UNKNOWN))
        rate = rate.rjust(RATE_WIDTH)
        short = {"Compare":"Check", "Sample":"Probe", "Health":"Check",
                 "Review":"Final", "Layout":"Check"}.get(self.phase, self.phase)
        wide = (self.phase.ljust(7)+" "+detail, "Elapsed "+elapsed, eta, rate)
        compact = (short.ljust(5)+" "+detail, elapsed, eta, rate)
        common = (detail, elapsed, eta, rate)
        size = quantity(self.done)+" / "+quantity(self.total)
        for minimum, gap, fields in (
                (MAX_BAR, "  ", (*wide, size.rjust(24))),
                (3*BAR_STEP, "  ", wide),
                (2*BAR_STEP, "  ", compact),
                (BAR_STEP, " ", common),
                (BAR_STEP, " ", (detail, eta, rate)),
                (BAR_STEP, " ", (percent.rjust(4), eta)),
                (BAR_STEP, " ", (percent.rjust(4),))):
            text = gap.join(fields)
            if minimum + len("[]") + len(gap) + len(text) <= width:
                return gap, text.rstrip()
        return None


def progress(session, now, width, *, unicode=False, phase=None):
    if type(width) is not int or width < 1:
        raise ValueError("positive width required")
    plan, surface = session.plan, session.surface
    if plan.surface is None:
        return next((x for x in ("SMART  reported progress only", "SMART", "?") if len(x) <= width), "?")
    unit = plan.target.logical
    capacity = plan.target.blocks * unit
    passes = 2 if plan.readback else 1
    done = surface.coverage.count(surface.proof) * unit
    comparing = plan.readback and done == capacity and phase != plan.surface
    if plan.readback:
        done += surface.coverage.count("compared") * unit
    reported = 0
    if phase is None and session.active:
        action = session.active.action
        phase = action.method
        if phase == ("readback" if comparing else plan.surface) and action.span:
            first, end = action.span
            offset = capacity if comparing else 0
            value = session.last_progress
            if (type(value) is int and 0 < value <= (end-first)*unit and first*unit+offset == done):
                reported = value
    phase = phase or ("readback" if comparing else plan.surface)
    paused = session.panel_open and session.actor in (Actor.PAUSED, Actor.IDLE)
    meter = Meter(done, capacity*passes, int(now), 2 if comparing else 1,
                  passes, PHASES.get(phase, "Work"), paused, reported)
    return meter.row(width, unicode)
