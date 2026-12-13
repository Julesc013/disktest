"""Measure Linux process queueing with simulated drives and private host files."""
import argparse
import json
import math
import multiprocessing
import os
from pathlib import Path
import resource
import statistics
import sys
import tempfile
import time
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[2]
WIDTHS = (1, 2, 8, 16)
CAPACITY = 2 * 1024 ** 3 + 512  # HPE fixture, including the trailing sector


def require(condition, message):
    if not condition:
        raise ValueError(message)


def controller(group):
    return "0000:%02x:00.0" % (3 + group)


def worker(directory, number, group, ready, channel):
    from disktest import ownership_locks
    from support.read_faults import ReadFaultRunner
    from support.workflow import session

    turns = []

    class TimedTurn(ownership_locks.ProbeTurn):
        def __init__(self, device, simulated):
            require(simulated and device.serial.startswith("SIM"), "Synthetic workers only")
            super().__init__(controller(group), directory=directory, require_root=False)
            self.row = dict(worker=number, group=group, step=len(turns) + 1, polled=0, waiting_ns=time.monotonic_ns())
            turns.append(self.row)

        def ahead(self):
            row = self.row
            row["polled"] += 1
            if row["polled"] == 1 and row["step"] == 1:
                ready.wait(timeout=30)
                row["waiting_ns"] = time.monotonic_ns()
            ahead = super().ahead()
            if self.ticket and "ticket" not in row:
                row.update(ticket=int(self.ticket), sampled_ns=time.monotonic_ns())
            if ahead == 0:
                row.update(start_ns=time.monotonic_ns())
                # One deliberately slower participant. No physical I/O.
                time.sleep(0.075 if number == 0 else 0.007)
            return ahead

        def __exit__(self, *args):
            self.row["end_ns"] = time.monotonic_ns()
            return super().__exit__(*args)

    try:
        # Simulation ordinarily omits controller tickets. Substitute private
        # files at that adapter alone. The production coordinator runs intact.
        with patch.object(ownership_locks, "probe_turn", TimedTurn):
            outcome, runner, text, flow = session("hpe-hdd", runner_class=ReadFaultRunner)
        usage = resource.getrusage(resource.RUSAGE_SELF)
        require(not runner.pass_fds and not runner.active and not runner.firmware_actor, "Unsettled worker")
        require(not outcome.internal_errors and len(runner.read_attempts) == 7, "Unexpected recovery sequence")
        require(not any("if=/dev/zero" in cmd for cmd in runner.history), "Unexpected correction")
        intervals = flow.evidence.stage_current_ranges("read", "read")
        require(tuple(intervals) == ((0, CAPACITY),), "Wrong verified range")
        channel.put(dict(worker=number, pid=os.getpid(), group=group, turns=turns, disposition=outcome.disposition,
                         current_post=flow.evidence.current_post(), confirmed_read=intervals[0][1],
                         cpu_s=usage.ru_utime + usage.ru_stime, peak_kib=usage.ru_maxrss,
                         terminal_bytes=len(text.encode())))
    except BaseException as exc:
        channel.put(dict(worker=number, failure=type(exc).__name__ + " " + str(exc)))
        raise


def score(width, groups, workers):
    """Reconcile measured intervals without relying on PID or completion order."""
    require(width in WIDTHS and groups in {1, min(2, width), width}, "Unsupported test configuration")
    require(len(workers) == width and {w["worker"] for w in workers} == set(range(width))
            and len({w["pid"] for w in workers}) == width, "Missing or repeated worker")
    rows = []
    revisits = []
    for w in workers:
        require(w["group"] == w["worker"] % groups and w["disposition"] == "pass"
                and w["current_post"] is True and w["confirmed_read"] == CAPACITY, "Incomplete target evidence")
        require(len(w["turns"]) == 6, "Missing or repeated turn")
        previous = None
        for step, row in enumerate(w["turns"], 1):
            require((row["worker"], row["group"], row["step"]) == (w["worker"], w["group"], step),
                    "Crossed turn or wrong sequence")
            require(all(type(row[k]) is int and row[k] > 0 for k in
                        ("waiting_ns", "sampled_ns", "start_ns", "end_ns", "polled", "ticket"))
                    and row["waiting_ns"] <= row["sampled_ns"] <= row["start_ns"] < row["end_ns"],
                    "Invalid timing or admission")
            if previous is not None:
                require(previous <= row["waiting_ns"], "Worker overlapped its own next request")
                revisits.append(row["start_ns"] - previous)
            previous = row["end_ns"]
            rows.append(row)
    rows.sort(key=lambda r: r["start_ns"])
    for group in range(groups):
        series = [r for r in rows if r["group"] == group]
        require(series[0]["ticket"] == 1, "Unexpected first ticket")
        for a, b in zip(series, series[1:]):
            require(a["end_ns"] <= b["start_ns"], "Overlapping same-controller turns")
            # Ticket numbering may restart after an empty queue.
            require(b["ticket"] == a["ticket"] + 1 or
                    (b["ticket"] == 1 and b["sampled_ns"] >= a["end_ns"]), "Broken ticket order")
    overlaps = sum(a["group"] != b["group"] and a["end_ns"] > b["start_ns"]
                   for i, a in enumerate(rows) for b in rows[i + 1:])
    waits = sorted((r["start_ns"] - r["waiting_ns"]) / 1e6 for r in rows)
    return dict(turns=len(rows), polls=sum(r["polled"] for r in rows), overlapping_different_groups=overlaps,
                wait_median_ms=statistics.median(waits), wait_p95_ms=waits[math.ceil(len(waits) * .95) - 1],
                wait_max_ms=max(waits), revisit_max_ms=max(revisits) / 1e6)


def trial(width, groups):
    from disktest.ownership_locks import ProbeTurn
    ctx = multiprocessing.get_context("fork")
    with tempfile.TemporaryDirectory(prefix="disktest-probe-") as folder:
        directory = Path(folder).resolve()
        ready, channel = ctx.Barrier(width), ctx.Queue()
        jobs = [ctx.Process(target=worker, args=(directory, i, i % groups, ready, channel)) for i in range(width)]
        started = time.monotonic()
        workers = []
        try:
            for job in jobs:
                job.start()
            for _ in jobs:
                result = channel.get(timeout=120)
                require("failure" not in result, result.get("failure"))
                workers.append(result)
            for job in jobs:
                job.join(timeout=10)
                require(job.exitcode == 0, "Worker did not settle")
        finally:
            for job in jobs:
                if job.is_alive():
                    job.terminate()
                    job.join()
            channel.close()
        elapsed = time.monotonic() - started
        workers.sort(key=lambda w: w["worker"])
        checked = score(width, groups, workers)
        for group in range(groups):
            with ProbeTurn(controller(group), directory=directory, require_root=False) as turn:
                require(turn.ahead() == 0 and int(turn.ticket) == 1, "Live ticket after worker settlement")
        return dict(width=width, groups=groups, elapsed_s=elapsed, cleared_groups=groups, workers=workers, **checked)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--width", type=int, choices=WIDTHS, help="Run one configuration with --groups")
    parser.add_argument("--groups", type=int, choices=WIDTHS, help="One, two or one per worker")
    args = parser.parse_args()
    if (args.width is None) != (args.groups is None) or args.width and args.groups not in (1, 2, args.width):
        parser.error("Supply a compatible width and group count together")
    if args.width and args.groups > args.width:
        parser.error("More groups than workers")
    sys.path[:0] = [str(ROOT / name) for name in ("source", "tests", "tools")]
    from source_metadata import runtime_binding
    runtime = runtime_binding(ROOT)["runtime_tree_sha256"]
    for width in (args.width,) if args.width else WIDTHS:
        for groups in (args.groups,) if args.groups else sorted({1, min(2, width), width}):
            result = trial(width, groups)
            require(runtime_binding(ROOT)["runtime_tree_sha256"] == runtime, "Runtime changed during trial")
            print(json.dumps(dict(schema=1, runtime=runtime, physical_qualification=False, **result),
                             sort_keys=True, allow_nan=False), flush=True)


if __name__ == "__main__":
    main()
