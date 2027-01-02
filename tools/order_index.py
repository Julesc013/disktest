"""Index one RC25, RC26 or RC27 debug.jsonl on stdin. No device access, replay or grading."""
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
        tool = row["argv"][0].rsplit("/", 1)[-1]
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
    if kind == "settled":
        return "settled " + extent(row["extent"])
    if kind == "retry":
        return f"retry from {integer(row['offset'])}, wait {integer(row['delay_s'])}s"
    if kind == "delivery":
        human = {"closed": "closed", "failed": "failed", "not requested": "not requested"}[row["human"]]
        if row.get("another") and row["intended_exit"] is None:
            return f"human log {human}, another device requested"
        return f"human log {human}, intended exit {integer(row['intended_exit'])}"
    if kind == "order-outcome":
        grade = {None: "no grade", "PASS": "PASS", "FAIL": "FAIL"}[row["grade"]]
        if type(row["complete"]) is not bool:
            raise ValueError
        done = "yes" if row["complete"] else "no"
        remaining = row["long_outstanding"]
        tail = "" if remaining is None else ", outstanding " + extent(remaining)
        return f"recorded {grade}, complete {done}, confirmed {extent(row['long_confirmed'])}{tail}"
    if kind not in ("human", "step", "work", "work-return"):
        return kind if kind in ("attempt", "control", "sample", "work-error", "revision") else "other event"


class Evidence:
    """Check continuity independently. Never reconstruct an operator's verdict."""
    def __init__(self, row):
        self.session = row["session"]
        self.time = row["monotonic_ns"]
        self.disk = self.plan = self.attempt = self.reply = None
        self.final = self.delivered = self.assessed = False
        self.confirmed = self.attempts = 0
        self.sample = self.initial = self.unresolved = False
        self.flush = self.work = self.serial = None
        self.sample_work = []

    def accept(self, row, line):
        if (self.delivered or row["session"] != self.session or integer(row["seq"]) != line
                or row["monotonic_ns"] < self.time):
            raise ValueError
        self.time = row["monotonic_ns"]
        kind = row["kind"]
        if self.final and kind in ("work", "work-return", "sample", "launch", "attempt", "settled", "retry"):
            raise ValueError
        if kind == "work":
            if self.work is not None:
                raise ValueError
            self.work = row["operation"], row["label"], row.get("effect")
        elif kind in ("work-return", "work-error"):
            effect = row.get("effect")
            if self.work != (row["operation"], row["label"], effect):
                raise ValueError
            self.work = None
            if kind == "work-return":
                if effect == "target-flush":
                    self.flush = row["operation"]
                if self.sample_work is not None:
                    self.sample_work.append((row["operation"], effect))
        elif kind == "inspection":
            if self.disk:
                raise ValueError
            self.disk = row["device"]
        elif kind == "approved":
            disk = self.disk
            if (row["mode"] not in ("read", "zero") or not self.initial or self.plan or row["generation"] != disk["generation"] or row["device"] != disk["path"]
                    or row["capacity"] != disk["capacity_bytes"]):
                raise ValueError
            self.plan = row
        elif kind == "health":
            serial = row.get("unit_serial")
            if (row["observed_id"] != self.disk["dev_id"] or self.serial and serial and serial != self.serial
                    or self.final or row["phase"] == "initial" and self.initial):
                raise ValueError
            self.initial |= row["phase"] == "initial"
            self.serial = self.serial or serial
            self.final = row["phase"] == "final"
        elif kind == "sample":
            expected = [(row["operation"], effect) for effect in ("sample-write", "target-flush", "sample-read")]
            if (type(row["verified"]) is not bool or row["extent"] != self.plan["sample"]
                    or self.sample_work is None or row["verified"] and self.sample_work != expected):
                raise ValueError
            self.sample_work = None
            self.sample = row["verified"]
        elif kind == "attempt":
            self.attempts += 1
            if (self.final or self.attempt or row["number"] != self.attempts
                    or row["mode"] != self.plan["mode"]
                    or row["extent"] != [self.confirmed, self.plan["capacity"]]):
                raise ValueError
            self.attempt = row
            self.reply = self.flush = None
        elif kind in ("return", "launch-error") and row["argv"][0].split("/")[-1] == "dd":
            if not self.plan and {"count=0", "if=/dev/zero", "of=/dev/null"} <= set(row["argv"]):
                return
            if not self.attempt or row["operation"] != self.attempt["operation"]:
                raise ValueError
            status = 125 if row.get("overflow") else row.get("status", 127)
            self.reply = status, row.get("cancelled", False)
        elif kind == "settled":
            start, end = row["extent"]
            if (start != self.confirmed or not start <= end <= self.plan["capacity"]
                    or self.attempt["operation"] != row["operation"]
                    or type(row["cancelled"]) is not bool or type(row["status"]) is not int
                    or self.reply != (row["status"], row["cancelled"])
                    or row["cancelled"] and row["status"] >= 0):
                raise ValueError
            if end > start and self.plan["mode"] == "zero" and (
                    row["flush"] != "returned" or self.flush != row["operation"]):
                raise ValueError
            if end == self.plan["capacity"]:
                self.unresolved = row["status"] != 0
            elif not row["cancelled"]:
                self.unresolved = True
            self.confirmed, self.attempt = end, None
        elif kind == "order-outcome":
            size = self.plan["capacity"]
            remaining = [self.confirmed, size] if self.confirmed < size else None
            if (type(row["sample_verified"]) is not bool or type(row["final_observed"]) is not bool
                    or self.assessed or row["mode"] != self.plan["mode"] or self.work
                    or row["grade"] == "PASS" and (self.unresolved or self.attempt or not self.final or not self.sample)
                    or row["long_confirmed"] != [0, self.confirmed]
                    or row["long_outstanding"] != remaining or row["long_attempts"] != self.attempts
                    or row["sample_verified"] != self.sample or row["final_observed"] != self.final
                    or row["complete"] and (remaining or not self.final or not self.sample)):
                raise ValueError
            self.assessed = True
        elif kind == "delivery":
            self.delivered = True


def index(stream):
    first = pending = evidence = None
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
                if "schema" in row:
                    if row["schema"] != 2:
                        raise ValueError
                    evidence = Evidence(row)
            if kind in ("launch", "return") and (not isinstance(row["argv"], list)
                    or not row["argv"] or not all(isinstance(a, str) for a in row["argv"])):
                raise ValueError
            if evidence:
                evidence.accept(row, line)
            if kind == "launch":
                if pending is not None:
                    raise ValueError
                pending = line, row["argv"], row.get("operation")
            if kind in ("return", "launch-error"):
                if (pending is None or (kind == "return" or evidence) and row["argv"] != pending[1]
                        or evidence and row["operation"] != pending[2]):
                    raise ValueError
                pending = None
            approved |= kind == "approved"
            assessed |= kind == "order-outcome"
            description = describe(row)
            if description:
                print(f"line {line:<6} {(clock-first)/1e9:9.3f}s  {description}")
        if not line:
            raise ValueError
    except (OSError, LookupError, TypeError, ValueError, RecursionError, OverflowError, AttributeError):
        print(f"Cannot index this session at line {line or 1}. Check the original privately.", file=sys.stderr)
        return 2
    if pending:
        print(f"No return recorded for launch at line {pending[0]}. Check the helper on the station.")
    if evidence and evidence.attempt:
        print("No settlement recorded for the last transfer.")
    if not evidence or not evidence.delivered:
        print("Delivery unknown. Check the original records.")
    if not approved:
        print("No approval recorded.")
    if not assessed:
        print("No assessment recorded.")
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 1 or sys.stdin.isatty():
        raise SystemExit("Use python3 -IBS tools/order_index.py < debug.jsonl")
    raise SystemExit(index(sys.stdin.buffer))
