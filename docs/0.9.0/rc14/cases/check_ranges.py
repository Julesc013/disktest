"""A deliberately small, exhaustive reference for toy observations. No I/O on a target.

All coordinates are already validated logical blocks for one approved pass.
A match means an independent comparison against the current expected pattern.
Coverage never establishes a grade, an incident resolution or permission.
"""
import json
from pathlib import Path


class InvalidObservation(ValueError):
    pass


def missing(case):
    size = case["blocks"]
    if type(size) is not int or not 1 <= size <= 4096:
        raise InvalidObservation("size")
    read, written, persisted, compared = set(), set(), set(), set()
    for kind, lo, hi in case["events"]:
        if type(lo) is not int or type(hi) is not int or not 0 <= lo < hi <= size:
            raise InvalidObservation("bounds")
        span = set(range(lo, hi))
        if kind in ("write", "uncertain-write", "discard", "reset"):
            written -= span
            persisted -= span
            compared -= span
            if kind == "reset":
                read -= span
            if kind == "write":
                written |= span
        elif kind == "read":
            read |= span
        elif kind == "barrier":
            persisted |= written & span
        elif kind == "match":
            compared |= persisted & span
        elif kind == "mismatch":
            compared -= span
        elif kind not in ("unknown", "reported"):
            raise InvalidObservation("kind")
    coverage = {"read": read, "persisted": persisted, "compared": compared}
    gaps = []
    for block in sorted(set(range(size)) - coverage[case["proof"]]):
        if gaps and gaps[-1][1] == block:
            gaps[-1][1] += 1
        else:
            gaps.append([block, block + 1])
    return gaps


def check(cases):
    if not cases or len({case["id"] for case in cases}) != len(cases):
        raise ValueError("Missing examples or repeated example identifier")
    rejected = 0
    for case in cases:
        if ("reject" in case) == ("gaps" in case):
            raise ValueError(case["id"] + " needs exactly one expected result")
        try:
            actual = missing(case)
        except InvalidObservation as exc:
            if str(exc) != case.get("reject"):
                raise
            rejected += 1
        else:
            if actual != case.get("gaps"):
                raise ValueError("%s got %r" % (case["id"], actual))
    return rejected


if __name__ == "__main__":
    examples = json.loads(Path(__file__).with_name("ranges.json").read_text(encoding="utf-8"))
    refused = check(examples)
    print("%d reference examples, %d expected refusals. No candidate or physical test." %
          (len(examples), refused))
