"""Bounded incident accounting. No target authority is created here."""
from dataclasses import dataclass, field, fields
import contextlib
import math
import time
from typing import List

from . import dispatch, models, runtime_errors

LIMITS = {"fault_rounds": 10, "fault_write_rounds": 10, "fault_incident_seconds": 1800,
          "fault_regions": 64, "fault_total_seconds": 14400}
STABILITY = 3
# Two failed confirmations, an isolated reproduction, a correction round,
# exact verification and at least one independent control. Interior blocks
# require a second control. The live request scope determines the final cost.
MIN_CORRECTION_ROUNDS = 2 + 1 + 1 + STABILITY + 1
MAX_SUBREQUESTS = 64
READ_CEILINGS = ("fault_rounds", "fault_incident_seconds", "fault_total_seconds", "fault_regions")
DEFAULTS = {item.name: item.default for item in fields(models.ProcedureSelections) if item.name in LIMITS}


def read_restrictions(config):
    """An explicitly chosen number remains binding even at the old default."""
    origins = getattr(config, "_selection_origins", {})
    return tuple(key for key in READ_CEILINGS if config.recovery != "auto"
                 or key in origins or getattr(config, key) != DEFAULTS[key])



@dataclass(frozen=True)
class LinkedObservations:
    """Retired comparison series. Numbers remain local to the original recipe."""
    identifier: str
    start: int
    end: int
    trend: str
    sources: tuple
    windows: tuple
    refinements: tuple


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
    windows: list = field(default_factory=list)
    trend: str = "initial"
    refinements: list = field(default_factory=list)
    # The runner stores results weakly. Retain only this bounded turn until
    # adjudication has checked the native bytes, then release the handles.
    live_reads: list = field(default_factory=list, repr=False, compare=False)
    ordinal: int = 0
    linked: List[LinkedObservations] = field(default_factory=list)

    def observed_trend(self, *, disqualified=False):
        current = trend(self.windows, disqualified=disqualified)
        if not self.linked:
            return current
        # Overlap joins resource accounting, never populations or rates.
        signals = {current, self.trend, *(row.trend for row in self.linked)}
        if "adverse" in signals:
            return "adverse"
        return "relapse" if "relapse" in signals else "incomparable"

    def retain_series(self, other):
        inherited = {source for row in other.linked for source in row.sources}
        self.linked.append(LinkedObservations(
            other.identifier, other.start, other.end, other.trend,
            tuple(s for s in other.sources if s not in inherited),
            tuple(other.windows), tuple(other.refinements)))
        self.linked.extend(other.linked)
        self.trend = self.observed_trend()


class Budget:
    """One overlapping-region/run-wide budget, including elapsed guard time."""
    def __init__(self, config, clock=time.monotonic):
        self.restrictions = read_restrictions(config)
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
            # Extending an existing region cannot admit the absorbed region
            # under the first region's cheaper allowance.
            item.ordinal = max(r.ordinal for r in overlaps)
            for other in overlaps[1:]:
                item.retain_series(other)
                item.rounds += other.rounds
                item.writes += other.writes
                item.subrequests += other.subrequests
                item.sources.extend(other.sources)
                self.regions.remove(other)
            return item
        self.opened += 1
        item = Incident("I%03d" % self.opened, epoch, start, end,
                        self.clock() + self.limits["fault_incident_seconds"], ordinal=self.opened)
        self.regions.append(item)
        return item

    def _require_live(self, item):
        if not any(region is item for region in self.regions):
            raise runtime_errors.CheckError("Incident is retired or belongs to another budget")

    @contextlib.contextmanager
    def investigation(self, item):
        self._require_live(item)
        if self.entered is not None:
            raise runtime_errors.CheckError("Fault investigation may not recursively dispatch")
        self.entered = self.clock()
        try:
            yield
        finally:
            item.live_reads.clear()
            self.total += max(0.0, self.clock() - self.entered)
            self.entered = None

    def remaining(self, item, write=False, *, action_seconds=None):
        self._require_live(item)
        now = self.clock()
        elapsed = max(0.0, now - self.entered) if self.entered is not None else 0.0
        # A supervised Auto observation can be scheduled after an arbitrarily
        # long queue delay. Never refresh a correction or selected ceiling.
        bounded = write or item.writes > 0
        # A specified transfer has its own finite supervision clock. The
        # default observation turn must not shorten a long independent read.
        remaining = self.limits["fault_incident_seconds"] if action_seconds is None else action_seconds
        if bounded or "fault_incident_seconds" in self.restrictions:
            remaining = min(remaining, item.deadline - now)
        if bounded or "fault_total_seconds" in self.restrictions:
            remaining = min(remaining, self.limits["fault_total_seconds"] - self.total - elapsed)
        return max(0.0, remaining)

    def _region_allowed(self, item, write):
        bounded = write or item.writes > 0 or "fault_regions" in self.restrictions
        return not bounded or item.ordinal <= self.limits["fault_regions"]

    def round_limit(self, item, write=False):
        self._require_live(item)
        count = self.limits["fault_rounds"]
        if not (write or item.writes or "fault_rounds" in self.restrictions):
            count += 2 * len(item.refinements)
        return min(count, MAX_SUBREQUESTS)

    def refine_read(self, item, identifier, start, count, logical):
        """Charge a distinct pair of questions on one descending fault path.

        This cannot renew an explicit limit, fund a correction, revisit the
        same extent or branch into a second unrelated failure tree.
        """
        self._require_live(item)
        if (item.writes or "fault_rounds" in self.restrictions or self.entered is None
                or self.round_limit(item) + 2 > MAX_SUBREQUESTS
                or not self.eligibility(item).allowed or not identifier
                or not item.sources or item.sources[-1] != identifier
                or any(key == identifier for key, _, _ in item.refinements)
                or any(type(v) is not int for v in (start, count, logical))
                or logical <= 0 or count < 2 * logical or start % logical or count % logical):
            return False
        lo, hi = item.start, item.end
        if item.refinements:
            _, lo, hi = item.refinements[-1]
        if not (lo <= start and start + count <= hi and count < hi - lo):
            return False
        item.refinements.append((identifier, start, start + count))
        return True

    def eligibility(self, item, write=False):
        remaining = self.remaining(item, write=write)
        if write and item.linked:
            return dispatch.Eligibility("merged-evidence", "Joined regions lack a single isolated correction proof")
        if not self._region_allowed(item, write):
            return dispatch.Eligibility("region-limit", "Region exceeds the approved investigation scope")
        if remaining <= 0:
            return dispatch.Eligibility("deadline", "Investigation time allowance exhausted")
        if item.rounds >= self.round_limit(item, write):
            return dispatch.Eligibility("round-limit", "Investigation round allowance exhausted")
        if write and item.writes >= self.limits["fault_write_rounds"]:
            return dispatch.Eligibility("write-limit", "Correction round allowance exhausted")
        if item.subrequests >= MAX_SUBREQUESTS:
            return dispatch.Eligibility("request-limit", "Investigation request allowance exhausted")
        return dispatch.Eligibility()

    def can_finish_correction(self, item, siblings, *, charged=False):
        """Check finite capacity, without granting time, extra rounds or permission.

        One round contains the write, two barriers and comparison. Each
        post-write control and each disjoint remainder needs another round.
        The native gate sees the write round and first request already spent.
        """
        self._require_live(item)
        if (item.linked or type(siblings) is not int or siblings not in (1, 2) or
                item.writes != int(charged) or self.entered is None or
                not self._region_allowed(item, True) or self.remaining(item, write=True) <= 0):
            return False
        reads = STABILITY + siblings
        return (item.rounds + reads + int(not charged) <= self.round_limit(item, write=True)
                and item.subrequests + reads + 3 + int(not charged) <= MAX_SUBREQUESTS
                and self.limits["fault_write_rounds"] > 0)

    def charge(self, item, write=False):
        choice = self.eligibility(item, write=write)
        if not choice.allowed:
            raise runtime_errors.CheckError("Fault-recovery allowance exhausted: " + choice.reason)
        item.rounds += 1
        item.writes += int(write)

    def request(self, item, max_seconds):
        # The final charged round can require several operations (a write,
        # barrier and comparison). Never debit another round for its settlement.
        if not item.rounds or not self._region_allowed(item, False):
            raise runtime_errors.CheckError("Request lacks a charged in-scope investigation turn")
        if type(max_seconds) not in (int, float) or max_seconds <= 0 or not math.isfinite(max_seconds):
            raise runtime_errors.CheckError("A request needs a finite positive supervision interval")
        remaining = self.remaining(item, action_seconds=max_seconds)
        if remaining <= 0 or item.subrequests >= MAX_SUBREQUESTS:
            raise runtime_errors.CheckError("Fault-recovery request or elapsed allowance exhausted")
        item.subrequests += 1
        return min(float(max_seconds), remaining)


@dataclass(frozen=True)
class Exposure:
    """One immutable, preselected, nonoverlapping set of aligned requests."""
    epoch: str
    path: str
    generation: int
    mode: str
    method: str
    load: str
    logical: int
    ranges: tuple

    def __post_init__(self):
        labels = (self.epoch, self.path, self.mode, self.method, self.load)
        if (not all(isinstance(value, str) and value for value in labels)
                or type(self.generation) is not int or self.generation < 0
                or type(self.logical) is not int or self.logical <= 0
                or not isinstance(self.ranges, tuple) or not self.ranges):
            raise ValueError("Incomplete observation recipe")
        end = 0
        for extent in self.ranges:
            if not isinstance(extent, tuple) or len(extent) != 2:
                raise ValueError("Expected an immutable offset and length")
            start, length = extent
            if (type(start) is not int or type(length) is not int or start < end or length <= 0
                    or start % self.logical or length % self.logical):
                raise ValueError("Overlapping, unordered or unaligned observation ranges")
            end = start + length


@dataclass(frozen=True)
class Sample:
    slot: int
    attempt: int
    source: str
    status: str


@dataclass(frozen=True)
class Window:
    recipe: Exposure
    number: int
    samples: tuple
    separation: str = ""
    reset: bool = False


def exposure_counts(window):
    """Reconcile by planned slot and native identity, independent of arrival order."""
    ranges = window.recipe.ranges
    slots, sources = {}, {}
    conflict = False
    for sample in window.samples:
        if (type(sample.slot) is not int or not 0 <= sample.slot < len(ranges)
                or type(sample.attempt) is not int or sample.attempt < 0
                or not isinstance(sample.source, str) or not sample.source):
            conflict = True
            continue
        key = sample.slot, sample.attempt
        if slots.setdefault(key, sample) != sample or sources.setdefault(sample.source, sample) != sample:
            conflict = True
    first = {i: s for (i, attempt), s in slots.items() if attempt == 0 and s.status in ("exact", "error")}
    failed = sorted(i for i, s in first.items() if s.status == "error")
    return {"planned": len(ranges), "observed": len(first), "failed": len(failed),
            "missing": len(ranges) - len(first), "failed_slots": failed,
            "planned_bytes": sum(length for _, length in ranges),
            "affected_bytes": sum(ranges[i][1] for i in failed),
            "retries": sum(attempt > 0 for _, attempt in slots),
            "complete": not conflict and not window.reset and len(first) == len(ranges)
                        and all(s.status in ("exact", "error") for s in slots.values())}


def trend(windows, *, disqualified=False):
    """Describe all matched observations. A candidate still needs independent proof."""
    if disqualified:
        return "adverse"
    ordered = sorted(windows, key=lambda w: w.number)
    if not ordered or any(type(w.number) is not int or w.number != i for i, w in enumerate(ordered)):
        return "incomplete"
    if any(w.recipe != ordered[0].recipe for w in ordered):
        return "incomparable"
    prior, counts, previous_bad = set(), [], set()
    for window in ordered:
        audit = exposure_counts(window)
        sources = {sample.source for sample in window.samples}
        if not audit["complete"] or prior.intersection(sources):
            return "incomplete"
        prior.update(sources)
        current = set(audit["failed_slots"])
        if (counts and not counts[-1] and current or
                any(s.attempt and s.status == "error" and s.slot not in current for s in window.samples)):
            return "relapse"
        if counts and len(current) <= counts[-1] and current - previous_bad:
            return "new-region"
        previous_bad = current
        counts.append(len(current))
    if len(counts) < 2:
        return "initial"
    if counts[-2:] == [0, 0]:
        witness = ordered[-1].separation
        if (not isinstance(witness, str) or not witness or witness in prior
                or any(w.separation == witness for w in ordered[:-1])):
            return "unseparated"
        return "stable-candidate"
    if any(b > a for a, b in zip(counts, counts[1:])):
        return "deteriorating"
    return "improving" if counts[-1] < counts[-2] else "persistent"
