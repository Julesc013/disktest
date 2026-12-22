"""Sparse coverage for a single immutable geometry, target and pass."""
from bisect import bisect_left
from typing import List

from .model import Span


class _Runs:
    """Sorted disjoint intervals. The common sequential prefix costs one pair."""

    def __init__(self):
        self.spans = []  # type: List[Span]
        self.count = 0

    def _splice(self, start, stop, new):
        removed = sum(self.spans[i][1] - self.spans[i][0] for i in range(start, stop))
        self.count += sum(hi - lo for lo, hi in new) - removed
        self.spans[start:stop] = new

    def _first(self, lo):
        index = bisect_left(self.spans, (lo,))
        if index and self.spans[index - 1][1] > lo:
            index -= 1
        return index

    def add(self, lo, hi):
        spans = self.spans
        start = self._first(lo)
        if start and spans[start - 1][1] == lo:
            start -= 1
        stop = bisect_left(spans, (hi + 1,))
        if start < stop:
            lo = min(lo, spans[start][0])
            hi = max(hi, spans[stop - 1][1])
        self._splice(start, stop, [(lo, hi)])

    def remove(self, lo, hi):
        spans = self.spans
        start = self._first(lo)
        stop = bisect_left(spans, (hi,))
        if start < stop:
            left, right = spans[start][0], spans[stop - 1][1]
            self._splice(start, stop, [(a, b) for a, b in ((left, lo), (hi, right)) if a < b])

    def intersections(self, lo, hi):
        for index in range(self._first(lo), len(self.spans)):
            start, stop = self.spans[index]
            if start >= hi:
                break
            yield max(lo, start), min(hi, stop)

    def missing(self, lo, hi):
        for start, stop in self.intersections(lo, hi):
            if lo < start:
                yield lo, start
            lo = stop
        if lo < hi:
            yield lo, hi


class Coverage:
    """Historical read exercise is distinct from current proof of contents."""

    def __init__(self, blocks):
        if type(blocks) is not int or blocks <= 0:
            raise ValueError("size")
        self.blocks = blocks
        self._facts = {key: _Runs() for key in ("read", "written", "persisted", "compared")}

    def record(self, kind, lo, hi):
        if type(lo) is not int or type(hi) is not int or not 0 <= lo < hi <= self.blocks:
            raise ValueError("bounds")
        facts = self._facts
        if kind in ("write", "uncertain-write", "discard", "reset"):
            for key, runs in facts.items():
                if key != "read" or kind == "reset":
                    runs.remove(lo, hi)
            if kind == "write":
                facts["written"].add(lo, hi)
        elif kind == "read":
            facts["read"].add(lo, hi)
        elif kind in ("barrier", "match"):
            source, dest = (("written", "persisted") if kind == "barrier"
                            else ("persisted", "compared"))
            for start, stop in facts[source].intersections(lo, hi):
                facts[dest].add(start, stop)
        elif kind == "mismatch":
            facts["compared"].remove(lo, hi)
        elif kind not in ("unknown", "reported"):
            raise ValueError("kind")

    def covers(self, proof, lo, hi):
        if type(lo) is not int or type(hi) is not int or not 0 <= lo < hi <= self.blocks:
            raise ValueError("bounds")
        return next(self._facts[proof].missing(lo, hi), None) is None

    def count(self, proof):
        return self._facts[proof].count

    def first_gap(self, proof, start=0):
        return next(self._facts[proof].missing(start, self.blocks), None)

    def gaps(self, proof):
        return tuple(self._facts[proof].missing(0, self.blocks))

    def pending_persistence(self):
        for lo, hi in self._facts["written"].spans:
            yield from self._facts["persisted"].missing(lo, hi)
