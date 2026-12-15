"""Run the extended synthetic surface matrix without accessing physical devices.

The oracle is a table of obligations. Neither the plan nor the emitted verdict
determines expectations. Exercise the same gate on each run, including the
first clean finish and an injected active-time limit. This is not elapsed
endurance evidence.
"""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import hashlib
import itertools
import json
from pathlib import Path
import subprocess
import sys
import time
import traceback
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / item) for item in ("tests", "source", "tools", ".")]
from support.workflow import environment
from disktest import execution_flow
from source_metadata import runtime_binding

HDD = ("sata-hdd", "sas-hdd", "hpe-hdd")
READ = HDD + ("sata-ssd", "hpe-ssd", "nvme-ssd", "nvme-4kn")
COLUMNS = ("drive", "action", "area", "minimum", "cycles", "control", "expected_cycles", "expected")


def cases():
    for action, targets in (("read", READ), ("write", HDD)):
        for disk, area, minimum, count, control in itertools.product(
                targets, ("full", "key", "distributed"), ("fast", "full"), (1, 3), ("none", "cycle", "finish", "time")):
            complete = 0 if control in ("time", "finish") else 1 if control == "cycle" else count
            expected = "pass" if complete and area == "full" else "pass-fast" if minimum == "fast" else "hold"
            yield disk, action, area, minimum, count, control, complete, expected
    for disk, action in itertools.product(READ + ("sas-4kn-pi2",), ("auto", "skip", "smart-long")):
        yield disk, action, "full", "fast", 1, "none", int(action == "auto"), "pass" if action == "auto" else "pass-fast"
    for disk, minimum, count, control in itertools.product(HDD, ("fast", "full"), (1, 3), ("none", "cycle")):
        yield disk, "write-compare", "full", minimum, count, control, 1 if control == "cycle" else count, "pass"


def require(condition, reason):
    if not condition:
        raise AssertionError(reason)


def exercise(row):
    disk, action, area, minimum, count, control, complete, expected = row
    result = dict(zip(COLUMNS, row))
    try:
        with patch.object(subprocess, "Popen", side_effect=AssertionError("Native process in simulated case")):
            flow = execution_flow.Execution(*environment(disk, surface_action=action, surface_area=area,
                surface_minimum=minimum, surface_cycles=count, surface_seconds=300 if control == "time" else 0))
            gate = flow.gate
            fired = False

            def boundary():
                nonlocal fired
                observed = gate()
                session = flow.runner.surface_session
                if session and session.progress.started and not fired and control != "none" and (
                        action != "write-compare" or session.progress.stage == "compare"):
                    fired = True
                    if control == "time":
                        session.progress.clock = lambda: session.progress.origin + 300.1
                    else:
                        session.request(control)
                return observed

            flow.gate = boundary
            out = flow.execute()
        calls = flow.runner.history
        order = [stage["key"] for stage in out.stage_results]
        starts = [a for a in calls if (a[0] == "smartctl" and "-t" in a) or "device-self-test" in a]
        whole = [a for a in calls if a[0] == "dd"]
        stages = {stage: data["completed"] for stage, data in out.surface.items()}
        result.update(actual=out.disposition, completed=stages, call_count=len(calls), dd=len(whole),
                      firmware=len(starts), post=out.final_observation.get("state"))
        require(out.disposition == expected, (out.disposition, out.failures[:1], out.required_missing))
        require(not out.internal_errors and not out.session_failures and not out.partial_io_unknown, "Unsettled evidence")
        require(result["post"] == "current" and order[-1] == "post", "No current final health")
        for key in ("baseline", "prepare", "front", "filesystem", "teardown", "post"):
            require(order.count(key) == 1 and key in out.completed, "Missing or repeated " + key)
        require(sum("mklabel" in a for a in calls) == 1, "Missing or repeated GPT creation")
        if action in ("read", "write", "write-compare"):
            key = {"read": "read", "write": "zero", "write-compare": "compare"}[action]
            require(stages[key] == complete and fired == (control != "none"), "Control or cycle mismatch")
        if action in ("skip", "smart-long") or control in ("time", "finish"):
            require(not whole, "Unexpected host traversal")
        if action == "write-compare":
            require(stages["zero"] == 1, "Zero preparation repeated or missing")
        if action == "read":
            require(not any("if=/dev/zero" in a for a in whole), "Read became a write")
        if action == "skip":
            require(not any("long" in a or "2" in a and "device-self-test" in a for a in starts), "Unrequested Long")
        if action == "smart-long":
            require("long" in out.completed, "Missing firmware evidence")
        if expected == "pass-fast":
            require("tail" in out.completed, "Missing FAST tail sample")
        result.update(ok=True)
    except Exception:
        result.update(ok=False, error=traceback.format_exc()[-1000:])
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True, help="New JSON receipt outside the checkout")
    parser.add_argument("--workers", type=int, choices=range(1, 9), default=2)
    options = parser.parse_args()
    matrix = list(cases())
    require(len({row[:6] for row in matrix}) == len(matrix) == 528, "Matrix has a duplicate or missing case")
    before = runtime_binding(ROOT)
    started = time.monotonic()
    with ProcessPoolExecutor(options.workers) as pool:
        rows = list(pool.map(exercise, matrix, chunksize=2))
    passed = sum(r["ok"] for r in rows)
    stable = before == runtime_binding(ROOT)
    report = dict(schema=1, **before, harness_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                  source_unchanged=stable, physical_hardware_qualified=False, simulated=True,
                  seconds=time.monotonic() - started, counts=Counter(row.get("actual") for row in rows),
                  passed=passed, rows=rows)
    with options.output.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, indent=2)
        stream.write("\n")
    print("%d/%d simulated cases passed. Runtime unchanged %s" % (passed, len(matrix), stable))
    return int(not stable or passed != len(matrix))


if __name__ == "__main__":
    sys.exit(main())
