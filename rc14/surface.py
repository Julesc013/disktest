"""Full-pass work and bounded local challenges. No I/O or wall clock."""
from .coverage import Coverage
from .model import Action


class Surface:
    def __init__(self, plan):
        self.plan = plan
        self.whole = (0, plan.target.blocks)
        self.coverage = Coverage(plan.target.blocks)
        self.proof = "written" if plan.surface == "zero" else "read"
        self.frontier = 0
        self.samples = {(0, 1): "write"}
        self.incidents = {}  # exact fault span -> retry count
        self.stability = {}
        self.write_budget = plan.write_limit_blocks
        self.readback = False

    def gaps(self):
        return self.coverage.gaps(self.proof)

    def _next_span(self):
        gaps = self.gaps()
        if not gaps:
            return None
        # A known bad region is deferred. No seek backwards until the suffix runs.
        for start, end in gaps:
            if end > self.frontier:
                return max(start, self.frontier), end
        # Adjacent incidents coalesce in coverage but need distinct challenges.
        lo, hi = gaps[0]
        for start, end in self.incidents:
            if start == lo:
                return lo, min(end, hi)
        return lo, hi

    def missing(self):
        if self.samples:
            yield "functional sample"
        if self.gaps():
            yield "surface"
        if self.proof == "written" and self.coverage.gaps("persisted"):
            yield "persistence"
        if self.plan.readback and not self.readback:
            yield "readback"
        if self.incidents:
            yield "stability"

    def budget_short(self):
        return any(end - start > self.write_budget for (start, end), stage in self.samples.items()
                   if stage == "write")

    def sample_work(self, only=None):
        # A mutation must settle and its bytes be checked before a different write.
        for method, repair in (("flush", None), ("compare", None), ("write", True), ("write", False)):
            for span, pending in self.samples.items():
                if only is not None and span != only:
                    continue
                if pending != method or (repair is not None and repair != (span in self.incidents)):
                    continue
                if method == "write" and span[1] - span[0] > self.write_budget:
                    continue
                yield Action(method, "local challenge" if span in self.incidents
                             else "functional sample", span)
                if method != "write":
                    return

    def sweep(self):
        span = self._next_span()
        if span is not None:
            return Action(self.plan.surface, "missing surface coverage", span)
        if self.proof == "written" and self.coverage.gaps("persisted"):
            return Action("flush", "persist completed zero", self.whole)
        if self.plan.readback and not self.readback:
            return Action("readback", "ordered whole comparison", self.whole)
        return None

    def accept(self, action, report, now):
        method, span = action.method, action.span
        if method == self.plan.surface:
            lo, hi = span
            if report.result == "fault":
                # The provider guarantees the exact settled prefix and the
                # implicated interval. The suffix was never attempted.
                bad, end = report.hole
                if method == "read":
                    count = self.incidents.get(report.hole, 0)
                    self.incidents[report.hole] = count + 1
                    if count and report.hole not in self.stability:
                        self.samples[report.hole] = "write"
                self.frontier = max(self.frontier, end)
                hi = bad
            else:
                self.frontier = max(self.frontier, hi)
                if method == "read" and span in self.incidents and span not in self.stability:
                    self.samples[span] = "write"
            if lo < hi:
                self.coverage.record("write" if method == "zero" else "read", lo, hi)
        elif method == "readback":
            self.readback = True
        elif method == "flush" and span not in self.samples:
            self.coverage.record("barrier", *span)
        elif method == "stability":
            del self.incidents[span]
            del self.stability[span]
        elif method == "write":
            self.write_budget -= span[1] - span[0]
            self.samples[span] = "flush"
        elif method == "flush":
            self.samples[span] = "compare"
        elif method == "compare":
            del self.samples[span]
            if span in self.incidents:
                self.stability[span] = now + self.plan.stability_seconds
        else:
            raise ValueError("unexpected surface operation")
