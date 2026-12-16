"""Workload targets and active-time accounting, independent of worker custody.

A completed cycle is a receipt for one traversal. It never supersedes the
ledger's current observations or decides order acceptance.
"""
from dataclasses import dataclass
import time

from . import command_builders, runtime_errors


FIELDS = ("surface_action", "surface_area", "surface_cycles", "surface_seconds", "surface_minimum")
NO_HOST = ("skip", "smart-long")
STAGES = frozenset(("read", "zero", "compare"))


def check(config):
    if not config.surface_cycles and not config.surface_seconds:
        raise runtime_errors.CheckError("Select a cycle count or a positive active time limit")
    if config.surface_action in NO_HOST and (config.surface_area != "full" or
            config.surface_cycles != 1 or config.surface_seconds):
        raise runtime_errors.CheckError("Skip and SMART Long have no host area or repeat budget. Reset those controls first.")
    if config.surface_action == "smart-long" and config.step_overrides.get("long") == "off":
        raise runtime_errors.CheckError("SMART Long conflicts with the disabled extended self-test step")
    if config.surface_action != "auto" and any(config.step_overrides.get(k, "auto") != "auto" for k in STAGES):
        raise runtime_errors.CheckError("Use either the surface action or individual read/write step overrides")


def describe(config, keys):
    if config.surface_action == "smart-long":
        return ("SMART Long • internal firmware test • no host traversal" if "long" in keys else
                "SMART Long unavailable • no host traversal")
    if config.surface_action == "skip":
        return "Skip extended surface work. Other checks remain required."
    action = " then ".join(label for key, label in (("zero", "zero write"), ("compare", "compare zero"),
                            ("read", "read")) if key in keys) or "no permitted host traversal"
    if "compare" in keys:
        action = "one zero write then verify"
    return "%s • %s • %s" % (action, config.surface_area, budget(config))


def budget(config):
    parts = []
    if config.surface_cycles:
        parts.append("%d cycle%s" % (config.surface_cycles, "" if config.surface_cycles == 1 else "s"))
    if config.surface_seconds:
        parts.append("%d s active" % config.surface_seconds)
    return " or ".join(parts)


def observed_read_rate(data, expected):
    """Use a verified fio sample's read time for planning, never for credit."""
    jobs = data.get("jobs", ()) if isinstance(data, dict) else ()
    if not isinstance(jobs, list) or len(jobs) != 1 or not isinstance(jobs[0], dict):
        return 0
    read = jobs[0].get("read")
    if not isinstance(read, dict) or read.get("io_bytes") != expected or expected < 16 * 1024 ** 2:
        return 0
    ms = read.get("runtime")
    return expected * 1000 // ms if type(ms) is int and ms >= 100 else 0


def distributed_window(size, logical, rate, fallback):
    """Target 45 minutes of reads, capped at 1/4 capacity and 16 GiB per band."""
    if type(rate) is not int or rate <= 0:
        return fallback
    limit = min(size // 256, 16 * 1024 ** 3)
    target = min(limit, rate * 2700 // 64)
    quantum = max(logical, 4 * 1024 ** 2)
    return max(logical, target // quantum * quantum)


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
    last_detail: float = 0.0
    detailed: int = 0
    milestone: int = 0

    def __post_init__(self):
        self.origin = self.clock()

    def elapsed(self):
        return max(0.0, self.clock() - self.origin)

    def request(self, choice):
        if choice not in ("finish", "cycle"):
            raise ValueError("Unknown surface finish request")
        if self.stopped():
            return False
        if choice == "finish":
            self.reason = "operator finish at checkpoint"
            self.stop_at = 0
        else:
            boundary = self.completed + 1
            if self.stop_at and self.stop_at <= boundary:
                return False
            self.stop_at = boundary
        return True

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

    def summary_level(self, final=False):
        """Cadence controls output only. It can never change a traversal.

        Normal crosses a tenth of the active limit, at most once per half
        hour, or reports the final remainder. A Verbose checkpoint also
        covers shorter groups of cycles. Debug retains every exact receipt.
        """
        elapsed = self.elapsed()
        unit = max(10 * self.completed // self.cycles if self.cycles else 0,
                   int(10 * elapsed / self.seconds) if self.seconds else 0)
        if self.completed > self.announced and (final or
                (elapsed - self.last_summary >= 1800 and self.milestone < unit < 10)):
            self.last_summary, self.announced, self.milestone = elapsed, self.completed, unit
            self.last_detail, self.detailed = elapsed, self.completed
            return "normal"
        if not final and self.completed > self.detailed and elapsed - self.last_detail >= 600:
            self.last_detail, self.detailed = elapsed, self.completed
            return "verbose"
        return None

    def snapshot(self):
        return {"stage": self.stage, "area": self.area, "cycle": self.started, "completed": self.completed,
                "cycles": self.cycles, "active_seconds": round(self.elapsed(), 3), "seconds": self.seconds,
                "cycle_bytes": self.credited, "planned_bytes": self.planned, "finish_after": self.stop_at,
                "reason": self.reason}
