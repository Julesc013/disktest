"""Index one RC25 debug.jsonl on stdin. No device access, replay or grading."""
import json
import sys


HELPERS = {"dd", "mkfs.ext4", "mount", "umount", "blkid", "smartctl", "sg_logs", "nvme", "mmc"}
PHASES = {"initial", "after failure", "return", "final"}


def integer(value):
    if type(value) is not int:
        raise ValueError
    return value


def extent(bounds):
    start, end = bounds
    if not 0 <= integer(start) <= integer(end):
        raise ValueError
    return f"[{start}, {end})"


def describe(row):
    kind = row["kind"]
    if kind in ("started", "inspection", "approved", "override", "order-error", "stopped"):
        return kind
    if kind == "health":
        phase = row["phase"]
        if phase not in PHASES:
            phase = "other"
        return f"{phase} health, {len(row['fields'])} fields, {len(row['gaps'])} gaps"
    if kind in ("launch", "return"):
        tool = row["argv"][0]
        if tool not in HELPERS:
            tool = "other helper"
        if kind == "launch":
            return "launch " + tool
        labels = "".join(" " + label for key, label in (
            ("timed_out", "timeout"), ("cancelled", "cancelled"), ("overflow", "overflow")
        ) if row.get(key))
        return f"{tool} exit {integer(row['status'])}{labels}"
    if kind == "launch-error":
        return f"launch error, errno {integer(row['errno'])}"
    if kind == "order-outcome":
        grade = {None: "no grade", "PASS": "PASS", "FAIL": "FAIL"}[row["grade"]]
        if type(row["complete"]) is not bool:
            raise ValueError
        done = "yes" if row["complete"] else "no"
        remaining = row["long_outstanding"]
        tail = "" if remaining is None else ", outstanding " + extent(remaining)
        return f"recorded {grade}, complete {done}, confirmed {extent(row['long_confirmed'])}{tail}"
    if kind != "human":
        return "other event"


def index(stream):
    first = pending = None
    approved = assessed = False
    line = 0
    try:
        for line, raw in enumerate(stream, 1):
            row = json.loads(raw)
            kind = row["kind"]
            clock = integer(row["monotonic_ns"])
            if (kind == "started") != (line == 1):
                raise ValueError
            if line == 1:
                first = clock
            if kind == "launch":
                if pending is not None:
                    raise ValueError
                pending = line, row["argv"]
            if kind in ("return", "launch-error"):
                if pending is None or kind == "return" and row["argv"] != pending[1]:
                    raise ValueError
                pending = None
            approved |= kind == "approved"
            assessed |= kind == "order-outcome"
            description = describe(row)
            if description:
                print(f"line {line:<6} {(clock-first)/1e9:9.3f}s  {description}")
        if not line:
            raise ValueError
    except (OSError, LookupError, TypeError, ValueError, RecursionError, OverflowError):
        print(f"Cannot index this session at line {line or 1}. Check the original privately.", file=sys.stderr)
        return 2
    if pending:
        print(f"No return recorded for launch at line {pending[0]}. Check the helper on the station.")
    if not approved:
        print("No approval recorded.")
    if not assessed:
        print("No assessment recorded.")
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 1 or sys.stdin.isatty():
        raise SystemExit("Use python3 -IBS tools/order_index.py < debug.jsonl")
    raise SystemExit(index(sys.stdin.buffer))
