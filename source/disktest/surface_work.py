"""Workload targets and active-time accounting, independent of worker custody.

A completed cycle is a receipt for one traversal. It never supersedes the
ledger's current observations or decides order acceptance.
"""
from dataclasses import dataclass
import time

from . import command_builders, runtime_errors


FIELDS = ("surface_action", "surface_area", "surface_cycles", "surface_seconds", "surface_minimum")
STAGES = frozenset(("read", "zero", "compare"))


def check(config):
    if not config.surface_cycles and not config.surface_seconds:
        raise runtime_errors.CheckError("Select a cycle count or a positive active time limit")
    if config.surface_action == "skip" and (config.surface_area != "full" or
            config.surface_cycles != 1 or config.surface_seconds):
        raise runtime_errors.CheckError("Skip has no area or budget. Reset those controls first.")
    if config.surface_action != "auto" and any(config.step_overrides.get(k, "auto") != "auto" for k in STAGES):
        raise runtime_errors.CheckError("Use either the surface action or individual read/write step overrides")


def describe(config, keys):
    if config.surface_action == "skip":
        return "Skip extended surface work. Other checks remain required."
    action = " then ".join(label for key, label in (("zero", "zero write"), ("compare", "compare zero"),
                            ("read", "read")) if key in keys) or "no permitted host traversal"
    return "%s • %s • %s • minimum %s where permitted" % (
        action, config.surface_area, budget(config), config.surface_minimum.upper())


def budget(config):
    parts = []
    if config.surface_cycles:
        parts.append("%d cycle%s" % (config.surface_cycles, "" if config.surface_cycles == 1 else "s"))
    if config.surface_seconds:
        parts.append("%d s active" % config.surface_seconds)
    return " or ".join(parts)


def ranges(size, logical, area, cycle, sample):
    """Yield aligned (start, length) pairs without overlap or tail rounding.

    Keep both exposed endpoints. Each distributed cycle rotates the inner
    windows within disjoint bands. No physical geometry is inferred from LBA.
    """
    full = command_builders.checkpoint_ranges(size, logical)
    if area == "full":
        return full
    if area not in ("key", "distributed") or type(cycle) is not int or cycle < 1 or type(sample) is not int or sample < logical:
        raise runtime_errors.CheckError("Invalid sparse surface selection")
    blocks = size // logical
    # Do not accidentally turn a sparse request on a small target into
    # repeated whole-device writes. A one-sector target is indivisible.
    width = min(sample // logical, max(1, blocks // (20 if area == "key" else 256)))
    if area == "key":
        # First and last include both partition-table regions. Include the
        # logical quarters independently of any legacy cylinder geometry.
        starts = [(blocks - width) * n // 4 for n in range(5)]
    else:
        count = min(64, max(1, blocks // width))
        if count < 3:
            starts = [0, (blocks - width) // 2, blocks - width]
        else:
            starts = [0, blocks - width]
            for n in range(1, count - 1):
                lo, hi = n * blocks // count, (n + 1) * blocks // count
                slots = max(1, (hi - lo) // width)
                starts.append(lo + ((cycle - 1 + n) % slots) * width)
    spans = []
    for pos in sorted(starts):
        start, end = logical * pos, logical * (pos + width)
        if spans and start <= spans[-1][1]:
            spans[-1] = (spans[-1][0], max(end, spans[-1][1]))
        else:
            spans.append((start, end))
    return [(start + delta, length) for start, end in spans
            for delta, length in command_builders.checkpoint_ranges(end - start, logical)]


@dataclass
class Progress:
    """Mutable only on the owning scheduler thread. Signals never edit it."""
    stage: str
    cycles: int
    seconds: int
    area: str
    clock: object = time.monotonic
    completed: int = 0
    started: int = 0
    stop_at: int = 0
    reason: str = ""
    credited: int = 0
    planned: int = 0
    last_summary: float = 0.0
    announced: int = 0

    def __post_init__(self):
        self.origin = self.clock()

    def elapsed(self):
        return max(0.0, self.clock() - self.origin)

    def request(self, choice):
        if choice == "finish":
            self.reason = "operator finish at checkpoint"
        elif choice == "cycle":
            self.stop_at = self.completed + 1
        else:
            raise ValueError("Unknown surface finish request")

    def stopped(self):
        if not self.reason:
            if self.stop_at and self.completed >= self.stop_at:
                self.reason = "operator finish after cycle"
            elif self.cycles and self.completed >= self.cycles:
                self.reason = "cycle goal"
            elif self.seconds and self.elapsed() >= self.seconds:
                self.reason = "active time limit"
        return bool(self.reason)

    def begin(self, intervals):
        if self.stopped():
            return False
        self.started += 1
        self.credited = 0
        self.planned = sum(length for _, length in intervals)
        return True

    def complete(self):
        if self.started != self.completed + 1 or not self.planned or self.credited != self.planned:
            return False
        self.completed += 1
        return True

    def summary_due(self, final=False):
        elapsed = self.elapsed()
        if self.completed <= self.announced or not final and elapsed - self.last_summary < 3600:
            return False
        self.last_summary, self.announced = elapsed, self.completed
        return True

    def snapshot(self):
        return {"stage": self.stage, "area": self.area, "cycle": self.started, "completed": self.completed,
                "cycles": self.cycles, "active_seconds": round(self.elapsed(), 3), "seconds": self.seconds,
                "cycle_bytes": self.credited, "planned_bytes": self.planned, "finish_after": self.stop_at,
                "reason": self.reason}
