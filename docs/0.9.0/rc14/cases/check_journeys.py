"""Independent RC14 design witnesses. No devices, subprocesses or product imports."""
from dataclasses import dataclass, replace
from typing import Tuple


# Each row is an external stimulus and the next observable response. The clock
# is absolute virtual seconds. A prefix ending in WAIT is an open session.
@dataclass(frozen=True)
class Example:
    name: str
    rows: Tuple[Tuple[int, str, str], ...]


INTAKE = (
    (0, "launch", "picker"),
    (1, "select-original", "inspect"),
    (2, "healthy", "quality-order"),
    (3, "QO000001", "order-brand"),
)
HDD = INTAKE + (
    (4, "HPE", "recording"),
    (5, "normal", "log-header-and-preview"),
    (6, "approve", "sample"),
    (7, "sample-compared", "zero"),
)
SSD = INTAKE + (
    (4, "HPE", "recording"),
    (5, "normal", "log-header-and-preview"),
    (6, "approve", "temporary-label"),
    (7, "settled-nonmedium-plus-one", "investigate"),
)
# A03 uses half-open logical blocks, 14,000,000,000,000 bytes exactly.
BLOCKS = 14_000_000_000_000 // 512
LEFT, RIGHT = 1_000_000, 1_000_008
PARTIAL = HDD + ((8, "settled-prefix", "suffix"),)
LOST = HDD + (
    (8, "lost-mid-write", "wait"),
    (9, "replacement-at-node", "wait"),
    (10, "interrupt", "show-uncertain-range"),
)
CASES = (
    Example("A01", HDD + (
        (8, "write-complete", "flush"), (9, "durable", "inspect-layout"),
        (10, "blank", "final-health"), (11, "clean", "pass"))),
    Example("A01/order", INTAKE + ((4, "3PAR", "transfer"),)),
    Example("A01/barrier", HDD + (
        (8, "write-complete", "flush"), (9, "flush-unknown", "investigate"))),
    Example("A02", SSD + (
        (8, "idle-bound-safe", "read-all"),
        (9, "read-complete", "reconcile-label"),
        (10, "layout-settled", "sample"),
        (11, "sample-compared", "review-wear-and-path"),
        (12, "synthetic-path-cleared-wear-ok", "discard"),
        (13, "discard-settled", "inspect-layout"),
        (14, "blank", "final-health"), (15, "clean", "pass"))),
    Example("A02/busy", SSD + ((8, "firmware-active", "wait"),)),
    Example("A02/path", SSD + (
        (8, "idle-bound-safe", "read-all"), (9, "read-complete", "reconcile-label"),
        (10, "layout-settled", "sample"), (11, "sample-compared", "review-wear-and-path"),
        (12, "cause-unresolved", "investigate"))),
    Example("A02/medium", SSD + (
        (8, "idle-bound-safe", "read-all"), (9, "confirmed-repeated-medium", "fail-and-localise"),
        (10, "approved-local-window", "retry-read"))),
    Example("A03", PARTIAL + (
        (9, "suffix-settled", "gap-only"), (10, "gap-settled", "flush"),
        (11, "durable", "inspect-layout"), (12, "blank", "final-health"),
        (13, "clean", "pass"))),
    Example("A03/progress", HDD + ((8, "progress-only", "wait"),)),
    Example("A03/barrier", PARTIAL + (
        (9, "suffix-settled", "gap-only"), (10, "gap-settled", "flush"),
        (11, "flush-unknown", "investigate"))),
    Example("A04", LOST + ((50_408, "replacement-at-node", "wait"),)),
    Example("A04/return", LOST + (
        (11, "resume-monitoring", "wait"), (50_408, "original-returned", "observe-only"),
        (50_409, "prior-actor-settled", "request-new-approval"))),
)


def compare(example, observed):
    """Compare a projected trace, including the absence of extra effects."""
    for index in range(max(len(example.rows), len(observed))):
        want = example.rows[index:index + 1]
        got = tuple(observed[index:index + 1])
        if want != got:
            raise ValueError(f"{example.name} event {index + 1}: expected {want}, got {got}")


def audit(example):
    """Check independent safety properties of these specific paper journeys."""
    time = -1
    seen = set()
    spans = []
    for tick, stimulus, response in example.rows:
        if tick < time or "terminal" in seen:
            raise ValueError("clock reversal or action after completion")
        time = tick
        seen.add(stimulus)
        if "lost-mid-write" in seen and response not in {
            "wait", "show-uncertain-range", "observe-only", "request-new-approval"
        }:
            raise ValueError("lost custody")
        if response in {"sample", "zero", "temporary-label", "discard", "suffix", "gap-only"}:
            if "approve" not in seen or "3PAR" in seen or "firmware-active" in seen:
                raise ValueError("unapproved effect")
        if response == "discard" and "synthetic-path-cleared-wear-ok" not in seen:
            raise ValueError("unresolved incident")
        if stimulus == "settled-prefix":
            spans.append((0, LEFT))
        if stimulus == "suffix-settled":
            spans.append((RIGHT, BLOCKS))
        if stimulus == "gap-settled":
            spans.append((LEFT, RIGHT))
        if response == "pass":
            if not {"approve", "sample-compared", "blank", "clean", "final-health"} <= seen:
                raise ValueError("missing common evidence")
            if "temporary-label" in seen:
                if not {"read-complete", "synthetic-path-cleared-wear-ok", "discard-settled"} <= seen:
                    raise ValueError("missing SSD evidence")
            elif "durable" not in seen or "flush-unknown" in seen:
                raise ValueError("unproved persistence")
            elif "write-complete" not in seen:
                end = 0
                for start, stop in sorted(spans):
                    if start != end or stop <= start:
                        raise ValueError("gap or duplicate")
                    end = stop
                if end != BLOCKS:
                    raise ValueError("incomplete coverage")
        seen.add(response)
        if response in {"transfer", "pass"}:
            seen.add("terminal")


def main():
    mutations = 0
    for case in CASES:
        audit(case)
        for i, (tick, stimulus, _) in enumerate(case.rows):
            changed = case.rows[:i] + ((tick, stimulus, "unexpected"),) + case.rows[i + 1:]
            try:
                compare(case, changed)
            except ValueError as error:
                if f"event {i + 1}:" not in str(error):
                    raise
                mutations += 1
            else:
                raise AssertionError(case.name)
    by_name = {case.name: case for case in CASES}
    adverse = {
        "A01/order": "zero", "A01/barrier": "pass", "A02/path": "discard",
        "A02/busy": "sample", "A03/barrier": "pass", "A04": "zero",
        "A04/return": "discard",
    }
    for name, action in adverse.items():
        case = by_name[name]
        tick, stimulus, _ = case.rows[-1]
        try:
            audit(replace(case, rows=case.rows[:-1] + ((tick, stimulus, action),)))
        except ValueError:
            continue
        raise AssertionError(name)
    full = by_name["A03"]
    for wrong in ("suffix-settled", "progress-only"):
        rows = tuple((t, wrong if event == "gap-settled" else event, action)
                     for t, event, action in full.rows)
        try:
            audit(replace(full, rows=rows))
        except ValueError as error:
            if "gap or duplicate" not in str(error):
                raise
        else:
            raise AssertionError(wrong)
    print("2 false coverage claims rejected")
    print(len(CASES), "journeys,", mutations, "first divergences,", len(adverse), "unsafe variants rejected")


if __name__ == "__main__":
    main()
