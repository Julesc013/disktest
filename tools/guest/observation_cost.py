"""Bounded elapsed and thread CPU diagnostics for the isolated Debian guest."""
from contextlib import contextmanager
import re
from sys import monitoring
from threading import get_ident
from time import monotonic_ns, thread_time_ns


def timing_lines(transcript):
    """Forward only fixed labels and numeric fields from a successful PTY."""
    for line in transcript.splitlines():
        if re.fullmatch(rb"Observation-us (scan|held) (peak|refusal|expiry)( [0-9]{1,20}){12}", line):
            yield line.decode("ascii")


class _Report:
    """Keep the slowest, first refused and first expired observations per route."""

    def __init__(self):
        self.counts = {}
        self.samples = {}

    def complete(self, kind, failed, expired, times):
        totals = self.counts.setdefault(kind, [0, 0, 0])
        totals[0] += 1
        totals[1] += int(failed)
        totals[2] += int(expired)
        sample = [totals[0], *times]
        rows = self.samples.setdefault(kind, {})
        if "peak" not in rows or sample[1] > rows["peak"][1]:
            rows["peak"] = sample
        if expired:
            rows.setdefault("expiry", sample)
        elif failed:
            rows.setdefault("refusal", sample)

    def lines(self):
        return [" ".join(map(str, ("Observation-us", kind, event, *self.counts[kind], *sample)))
                for kind, rows in self.samples.items() for event, sample in rows.items()]


@contextmanager
def measure():
    """Observe the calling thread without changing the clock or wrapping a decision."""
    from disktest import discovery, linux_owner, linux_view, sas_order

    roots = {discovery.scan.__code__: "scan", linux_owner._Custody._view.__code__: "held"}
    phases = {fn.__code__: index for index, group in enumerate((
        (linux_owner._visible,), (linux_view._uses,), (linux_view._devices, linux_view._blocks),
        (linux_owner._endpoints, discovery._routes, sas_order._match),
    )) for fn in group}
    deadline = linux_owner._require_fresh_observation.__code__
    watched = set(roots) | set(phases) | {deadline}
    report = _Report()
    thread = get_ident()
    stack = []
    other = 4
    costs = []
    last = cpu = sweeps = 0
    expired = False

    def tick():
        nonlocal last
        now = monotonic_ns()//1000
        costs[phases.get(stack[-1], other)] += now-last
        last = now

    def start(code, offset):
        nonlocal last, cpu, sweeps, expired
        if get_ident() != thread:
            return
        if stack:
            tick()
        elif code in roots:
            costs[:] = [0]*5
            last = monotonic_ns()//1000
            cpu = thread_time_ns()//1000
            sweeps = 0
            expired = False
        else:
            return
        if phases.get(code) == 0:
            sweeps += 1
        stack.append(code)

    def finish(code, offset, value, failed=False):
        if not stack or code is not stack[-1] or get_ident() != thread:
            return
        tick()
        stack.pop()
        if not stack:
            used = thread_time_ns()//1000 - cpu
            report.complete(roots[code], failed, expired, (sum(costs), used, *costs, sweeps))

    def unwind(code, offset, exception):
        nonlocal expired
        if stack and code is stack[-1] and get_ident() == thread:
            if code is deadline:
                expired = True
            finish(code, offset, None, True)

    # PY_UNWIND is global. Start and return callbacks are local to watched code.
    events = monitoring.events
    tool = 4
    monitoring.use_tool_id(tool, "guest observation cost")
    try:
        monitoring.register_callback(tool, events.PY_START, start)
        monitoring.register_callback(tool, events.PY_RETURN, finish)
        monitoring.register_callback(tool, events.PY_UNWIND, unwind)
        monitoring.set_events(tool, events.PY_UNWIND)
        for code in watched:
            monitoring.set_local_events(tool, code, events.PY_START | events.PY_RETURN)
        yield report
    finally:
        monitoring.set_events(tool, 0)
        for code in watched:
            monitoring.set_local_events(tool, code, 0)
        for event in (events.PY_START, events.PY_RETURN, events.PY_UNWIND):
            monitoring.register_callback(tool, event, None)
        monitoring.free_tool_id(tool)
