"""Bounded incident accounting. No target authority is created here."""
from dataclasses import dataclass, field
import contextlib
import time
from typing import List

from . import runtime_errors

LIMITS = {"fault_rounds": 10, "fault_write_rounds": 10, "fault_incident_seconds": 1800,
          "fault_regions": 64, "fault_total_seconds": 14400}
STABILITY = 3
MAX_SUBREQUESTS = 64


@dataclass
class Incident:
    identifier: str
    epoch: str
    start: int
    end: int
    deadline: float
    rounds: int = 0
    writes: int = 0
    subrequests: int = 0
    state: str = "detected"
    reason: str = ""
    sources: List[str] = field(default_factory=list)
    # Cached presentation fact after recorded precise intent; never dispatch authority.
    correction_range: tuple = ()


class Budget:
    """One overlapping-region/run-wide budget, including elapsed guard time."""
    def __init__(self, config, clock=time.monotonic):
        self.limits = {k: getattr(config, k) for k in LIMITS}
        if any(type(v) is not int or not 0 <= v <= LIMITS[k] for k,v in self.limits.items()):
            raise runtime_errors.CheckError("Fault-recovery limits exceed their bounded contract")
        self.limits["fault_write_rounds"] = min(self.limits["fault_write_rounds"], self.limits["fault_rounds"])
        self.clock, self.regions, self.total, self.entered, self.opened = clock, [], 0.0, None, 0

    def incident(self, epoch, start, length, capacity):
        if (not epoch or type(start) is not int or type(length) is not int
                or start < 0 or length <= 0 or start + length > capacity):
            raise runtime_errors.CheckError("Invalid fault incident range")
        end = start + length
        overlaps = [r for r in self.regions if r.epoch == epoch and r.start < end and start < r.end]
        if overlaps:
            item = overlaps[0]
            item.start = min([start] + [r.start for r in overlaps])
            item.end = max([end] + [r.end for r in overlaps])
            item.deadline = min(r.deadline for r in overlaps)
            for other in overlaps[1:]:
                item.rounds += other.rounds
                item.writes += other.writes
                item.subrequests += other.subrequests
                item.sources.extend(other.sources)
                self.regions.remove(other)
            return item
        self.opened += 1
        item = Incident("I%03d" % self.opened, epoch, start, end,
                        self.clock() + self.limits["fault_incident_seconds"])
        self.regions.append(item)
        return item

    @contextlib.contextmanager
    def investigation(self, item):
        if self.entered is not None:
            raise runtime_errors.CheckError("Fault investigation may not recursively dispatch")
        self.entered = self.clock()
        try:
            yield
        finally:
            self.total += max(0.0, self.clock() - self.entered)
            self.entered = None

    def remaining(self, item):
        now = self.clock()
        elapsed = max(0.0, now - self.entered) if self.entered is not None else 0.0
        return max(0.0, min(item.deadline - now,
                            self.limits["fault_total_seconds"] - self.total - elapsed))

    def available(self, item, write=False):
        return (self.opened <= self.limits["fault_regions"] and self.remaining(item) > 0
                and item.rounds < self.limits["fault_rounds"]
                and (not write or item.writes < self.limits["fault_write_rounds"])
                and item.subrequests < MAX_SUBREQUESTS)

    def charge(self, item, write=False):
        if not self.available(item, write=write):
            raise runtime_errors.CheckError("Fault-recovery allowance exhausted")
        item.rounds += 1
        item.writes += int(write)

    def request(self, item, max_seconds):
        remaining = self.remaining(item)
        if remaining <= 0 or item.subrequests >= MAX_SUBREQUESTS:
            raise runtime_errors.CheckError("Fault-recovery request or elapsed allowance exhausted")
        item.subrequests += 1
        return min(float(max_seconds), remaining)
