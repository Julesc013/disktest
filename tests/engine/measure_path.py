"""A02/A12/A13/A21/A24/A28. A late path observation on a fictional SAS SSD.

Use a direct order on a disposable file. Advance only the clock during
deferred work. The counter changes at the wear check. The label boundary
is covered separately in test_workshop_drives. No hardware inputs.
"""
from io import BytesIO, StringIO
import json
import resource
from time import monotonic, process_time

from .test_direct_order import prepare, step
from .test_direct_ssd import Gauge
from disktest.console import status_rows
from disktest.controls import Command
from disktest.execution import control
from disktest.operator_io import export_prefix, verify_saved_report
from disktest.sas_order import PathEvent
from disktest.simulation.direct_fixture import reply, trial


def experiment(hours, unit, *, matched):
    if type(hours) is not int or not 1 <= hours <= 64 or unit not in (512,4096):
        raise ValueError("unsupported timing or sector size")
    start, cpu = monotonic(), process_time()
    deadline = hours * 3600
    gauge = Gauge()
    visits = []

    def observe(scope, ticket, drive, before, after):
        if (before,after) != (10,11) or (visits and not visits[-1] < s.clock <= visits[-1]+60):
            raise AssertionError("changed interval, spin or missed wake")
        visits.append(s.clock)
        if s.clock < deadline:
            return None
        # The adverse event is valid for an earlier interval on the same unit.
        first = before if matched else before-1
        return PathEvent(scope,ticket,drive.target.identity,drive.target.instance,
                         drive.namespace,first,first+1,"host-link-recovered","d"*64)

    gauge.observe_path = observe
    with trial(ssd=True,external=gauge,unit=unit) as (order,image,root,_,pages,*_):
        ui = prepare(order,"auto",tail=True)
        s = order.start(ui,ui.preview)
        prefix = pages["non-medium"].payload[:-1]
        # Count both the deferred wait and the observation at each wake.
        # Include the initial ramp, ordinary work and final settlement.
        for _ in range(2*hours*60+120):
            action = s.choose(s.clock)
            if action.method == "wait":
                if action.wake is None or not s.clock < action.wake <= deadline+60:
                    raise AssertionError("no bounded next observation")
                s.clock = action.wake
                continue
            if action.method == "review":
                break
            if action.method == "wear":
                pages["non-medium"] = reply("non-medium",prefix+b"\x0b")
            step(order,s)
            if s.clock < deadline and s.decision().grade is not None:
                raise AssertionError("credit before path evidence")
            if action.method == "path" and s.clock >= deadline:
                expected = "matched" if matched else "missing for this change"
                if ("Path evidence  "+expected not in status_rows(s,s.clock)
                        or s.decision().grade is not None):
                    raise AssertionError("misleading path status or premature grade")
                if not matched:
                    break
        else:
            raise AssertionError("exceeded the observation and wait budget")
        if (not visits or not deadline <= visits[-1] <= deadline+60
                or s.attempts["path"] != len(visits) or s.counter_change != (10,11)
                or s.attempts["post"] != (2 if matched else 1) or s.attempts["wear"] != 1
                or any(s.attempts[m] != 2 for m in ("read","write","flush","compare"))
                or image.read_bytes() != b"\xa5"*unit + bytes(126*unit) + b"\x5a"*unit):
            raise AssertionError("missed evidence, stale final health or repeated work")
        if matched:
            if not s.decision().complete or s.decision().grade != "PASS" or s.stop is not None:
                raise AssertionError("no natural completion")
        elif (s.decision().missing != ("path",) or s.decision().grade is not None
              or not control(s,Command.END)):
            raise AssertionError("a different interval must leave the investigation open")
        if not control(s,Command.EXIT):
            raise AssertionError("could not close reviewed order")
        document = StringIO()
        export_prefix(root,s.journal_witness,document,native=order.recorder)
        body = document.getvalue().encode()
        verify_saved_report(root,BytesIO(body))
        grade = "PASS" if matched else "No grade"
        if [line for line in body.splitlines() if line.startswith(b"Result  ")] != [b"Result  "+grade.encode()]:
            raise AssertionError("saved grade differs from the expected outcome")
        return dict(hours=hours,unit=unit,matched=matched,grade=grade,observed_s=visits[-1],
                    attempts=len(visits),post=s.attempts["post"],written_bytes=unit*2,
                    native_bytes=order.recorder.size,journal_bytes=s.journal_witness.end,
                    report_bytes=len(body),elapsed_s=monotonic()-start,cpu_s=process_time()-cpu,
                    peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)


if __name__ == "__main__":
    for duration, size in ((12,512),(24,4096),(64,512)):
        for valid in (True,False):
            print(json.dumps(experiment(duration,size,matched=valid)),flush=True)
