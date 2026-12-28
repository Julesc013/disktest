"""Full-pass work and bounded local challenges. No I/O or wall clock."""
from .coverage import Coverage
from .model import Action


class Surface:
    def __init__(self, plan):
        self.plan = plan
        self.whole = (0, plan.target.blocks)
        self.recheck_writes = False
        self.coverage = Coverage(plan.target.blocks)
        self.compare_cursor = 0
        self.disputed_readback = None  # First exact hole, independent of prior sample evidence.
        self.challenge = None  # One funded pattern correction, until independently checked.
        self.started = {}  # First issued second of each whole-surface action.
        self.read_stall = None
        self.proof = "written" if plan.surface in ("zero", "pattern") else "read"
        self.frontier = 0 if plan.surface is not None else self.whole[1]
        # Never merge scheduling units merely because coverage holes touch.
        # Insertion order is the retry rotation. Only settlement moves a unit.
        self.deferred = {}
        self.samples = dict.fromkeys(plan.procedure.samples, "write")
        self.confirmed_samples = set()
        self.sample_challenge = None
        self.disputed_samples = set()
        self.incidents = {}  # exact fault span -> retry count
        self.stability = {}
        self.write_budget = plan.write_limit_blocks
        self.retry_budget = plan.retry_write_blocks

    def restart(self, plan):
        """Loss voids completion, never a debit or outstanding challenge."""
        fresh = Surface(plan)
        fresh.write_budget -= self.plan.write_limit_blocks - self.write_budget
        fresh.retry_budget -= self.plan.retry_write_blocks - self.retry_budget
        fresh.incidents.update(self.incidents)
        # A fresh whole read may subsume the old hole. Recreate the exact
        # challenges independently, including interrupted stability waits.
        fresh.samples.update(dict.fromkeys(self.incidents, "write"))
        return fresh

    @property
    def needs_comparison(self):
        return self.plan.readback or self.recheck_writes

    def dispute_writes(self):
        # An EIO can mask changes to previously written blocks.
        # Preserve debit, exercise and persistence. Rebuild only comparison.
        self.recheck_writes = True
        self.started.pop("readback", None)
        self.coverage.record("mismatch", *self.whole)
        self.compare_cursor = 0

    @property
    def readback(self):
        return self.coverage.covers("compared", *self.whole)

    def gaps(self):
        return self.coverage.gaps(self.proof) if self.plan.surface is not None else ()

    def unsettled(self):
        return self.frontier < self.whole[1] or bool(self.deferred)

    def spans(self):
        if self.frontier < self.whole[1]:
            yield self.frontier, self.whole[1]
        yield from self.deferred.items()

    def _advance(self, span, hole):
        """Retire the exact requested prefix, rotating disputed work to the back."""
        lo, hi = span
        old_end = self.deferred.pop(lo, None)
        if old_end is None:
            if lo != self.frontier:
                raise ValueError("non-frontier request outside pending ranges")
            self.frontier = hole[1] if hole else hi
        else:
            # A checkpoint or a narrower response can leave an untouched suffix.
            end = hole[1] if hole else hi
            if end < old_end:
                self.deferred[end] = old_end
        if hole:
            self.deferred[hole[0]] = hole[1]

    def defer_read(self, span, gap=None):
        if self.plan.surface != "read":
            raise ValueError("only principal reads can defer a host outage")
        gap = gap or span
        # A host error supplies no new medium evidence. If a previously
        # disputed interval is split, retain its prior challenge on each part.
        previous = (span[0], self.deferred.get(span[0]))
        attempts = self.incidents.get(previous)
        if attempts and previous != gap and previous not in self.stability:
            self._partition_read(span, gap)
            self.incidents[gap] = attempts
        self._advance(span, gap)
        if span[0] < gap[0]:
            self.coverage.record("read", span[0], gap[0])

    def _partition_read(self, span, hole):
        # A successful prefix still owes the challenge from the wider report.
        # Keep that proof obligation separate from outstanding read coverage.
        lo, hi = span
        previous = (lo, self.deferred.get(lo))
        if previous not in self.incidents or previous in self.stability:
            return
        if previous == (hole or span):
            return
        attempts = self.incidents.pop(previous)
        prefix_end, suffix_start = hole or (hi, hi)
        if lo < prefix_end:
            prefix = (lo, prefix_end)
            self.incidents[prefix] = attempts
            self.samples[prefix] = "write"
        if suffix_start < previous[1]:
            self.incidents[(suffix_start, previous[1])] = attempts
        # The caller records the newly localised fault with its own count.

    def missing(self):
        if self.samples or self.disputed_samples:
            yield "functional sample"
        if self.plan.surface is not None and not self.coverage.covers(self.proof, *self.whole):
            yield "surface"
        if self.proof == "written" and not self.coverage.covers("persisted", *self.whole):
            yield "persistence"
        if self.needs_comparison and not self.readback:
            yield "readback"
        if self.incidents:
            yield "stability"

    def disputed_sample(self, span, eligible):
        """Reserve every other scheduled sample before spending a spare block."""
        self.samples[span] = "write"
        if eligible and not self.budget_short():
            self.sample_challenge = span
        else:
            del self.samples[span]
            self.disputed_samples.add(span)
            self.sample_challenge = None

    def sample_deficit(self, reserved=None):
        owed = sum(end - start for (start, end), stage in self.samples.items()
                   if stage == "write" and (start, end) != reserved)
        return max(0, owed - self.write_budget)

    def budget_short(self, reserved=None):
        return bool(self.sample_deficit(reserved))

    def require_funding(self):
        missing = self.sample_deficit()
        if missing:
            raise PermissionError("sample write budget short by %d blocks" % missing)
        if self.proof == "written":
            # A reinstated nonzero sample destroys an already proven zero
            # or pattern. Only the overlapping covered portion needs restoring.
            retries = sum(end - start for start, end in self.deferred.items())
            for span, stage in self.samples.items():
                if stage == "write" and self.coverage.covers("written", *span):
                    retries += span[1] - span[0]
            if retries > self.retry_budget:
                raise PermissionError("retry write budget short by %d blocks" % (retries - self.retry_budget))
        elif self.retry_budget < 0:
            raise PermissionError("retry budget already exceeded")

    def sample_work(self, only=None, skip=()):
        # Exact disputes already have a rotation order. One dictionary probe
        # suffices there. General selection retains the same stage precedence.
        if only is not None:
            stage = self.samples.get(only)
            if stage is None:
                return
            candidates = ((only, stage),)
        for method, repair in (("flush", None), ("compare", None), ("write", True), ("write", False)):
            if method in skip or (method == "write" and "compare" in skip):
                continue
            for span, pending in (self.samples.items() if only is None else candidates):
                local = span in self.incidents
                if pending != method or (repair is not None and repair != local):
                    continue
                if method == "write":
                    # Flush/compare has priority. At the write stage another
                    # waiting sample needs at least one further block.
                    cost = span[1] - span[0]
                    if cost > self.write_budget or (cost == self.write_budget and len(self.samples) > 1):
                        continue
                yield Action(method, "local challenge" if local else "functional sample", span)
                if method != "write":
                    return

    def invalidate_sample(self, span):
        if self.proof == "written" and self.coverage.covers("written", *span):
            lo, hi = span
            self.coverage.record("uncertain-write", lo, hi)
            self.deferred[lo] = hi

    def pending_persistence(self):
        if self.proof == "written":
            yield from self.coverage.pending_persistence()

    def defer_comparison(self, span, gap):
        # Only the prefix was checked successfully. Visit the untouched
        # suffix before wrapping around to the oldest outstanding interval.
        if span[0] < gap[0]:
            self.coverage.record("match", span[0], gap[0])
        self.compare_cursor = gap[1]

    def finish_sweep(self):
        if self.proof == "written" and not self.coverage.covers("persisted", *self.whole):
            return Action("flush", "persist completed principal write", self.whole)
        if self.needs_comparison and not self.readback:
            span = self.coverage.first_gap("compared", self.compare_cursor) or self.coverage.first_gap("compared")
            if self.challenge and span[0] <= self.challenge[0] < span[1]:
                if span[0] == self.challenge[0]:
                    return Action("readback", "check corrected block", self.challenge)
                span = span[0], self.challenge[0]
            return Action("readback", "ordered whole comparison", span)
        return None

    def accept(self, action, report, now):
        method, span = action.method, action.span
        if method == self.plan.surface:
            lo, hi = span
            hole = report.hole if report.result in ("fault", "interrupted-write") else None
            if (method in ("zero", "pattern") and hole and hole[1] == hi
                    and report.unsubmitted == "cancelled-before-next-request"):
                # The next byte has never been submitted. Leave it on the
                # current pass instead of inventing a corrective write.
                hi = hole[0]
                span, hole = (lo, hi), None
            if method == "read":
                self._partition_read(span, hole)
            self._advance(span, hole)
            if hole is not None:
                # The provider guarantees the exact settled prefix and the
                # implicated interval. The suffix was never attempted.
                bad, end = report.hole
                if method == "read":
                    count = self.incidents.get(report.hole, 0)
                    self.incidents[report.hole] = count + 1
                    if count and report.hole not in self.stability:
                        self.samples[report.hole] = "write"
                hi = bad
            else:
                if method == "read" and span in self.incidents and span not in self.stability:
                    self.samples[span] = "write"
            if lo < hi:
                if method in ("pattern", "zero"):
                    for sample, stage in self.samples.items():
                        if stage == "compare" and sample[0] < hi and lo < sample[1]:
                            self.samples[sample] = "write"
                    self.coverage.record("write", lo, hi)
                else:
                    self.coverage.record("read", lo, hi)
        elif method == "readback":
            self.coverage.record("match", *span)
        elif method == "flush" and self.samples.get(span) != "flush":
            self.coverage.record("barrier", *span)
        elif method == "stability":
            del self.incidents[span]
            del self.stability[span]
        elif method == "write":
            self.samples[span] = "flush"
            # A later functional sample can overlap a local repair. Its
            # comparison must settle before the stability clock can restart.
            for region in self.stability:
                if region[0] < span[1] and span[0] < region[1]:
                    self.stability[region] = None
        elif method == "flush":
            self.samples[span] = "compare"
        elif method == "compare":
            del self.samples[span]
            self.confirmed_samples.add(span)
            due = now + self.plan.stability_seconds
            for region, at in self.stability.items():
                if at is None and region[0] < span[1] and span[0] < region[1]:
                    self.stability[region] = due
            if span in self.incidents:
                self.stability[span] = due
        else:
            raise ValueError("unexpected surface operation")
