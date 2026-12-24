"""W14-05 A21/A23/A28. Concurrent native owners on independent synthetic hosts.

Every child has its own fabricated host and private disposable data file.
This complements measure_direct's same-host test. No device or policy access.
"""
from concurrent.futures import ProcessPoolExecutor
from contextlib import contextmanager
from io import BytesIO, StringIO
import json
import multiprocessing as mp
from pathlib import Path
import resource
from statistics import median
import sys
from tempfile import TemporaryDirectory
from time import monotonic, process_time

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]/"source"))

from disktest.controls import Command
from disktest.diagnostics import recording
from disktest.evidence import replay
from disktest.execution import control
from disktest.operator_io import export_prefix, verify_saved_report
from disktest.preferences import Preferences
from disktest.report import verified_review
from tests.engine.measure_sessions import counters
from tests.engine.test_diagnostics import decoded
from tests.engine.test_direct_order import prepare, run
from tests.engine.test_sas_protection import kernel_mode
from tests.engine.test_sat_order import disk, open_order, threshold
from tests.engine.test_station_picker import private_station
from tests.engine.test_workshop_drives import CASES, FIELD_MODELS

ATA = [c for c in CASES+FIELD_MODELS if c["case"] in (4,5,6,121)]
SAS = [c for c in CASES if c["pi_type"] == 2]
MIB = 1 << 20


def initialise(barrier):
    global ready
    ready = barrier


@contextmanager
def image(index, inject, amount):
    case = ATA[index//2%len(ATA)] if index%2 == 0 else SAS[index//2%len(SAS)]
    unit = case["logical"]
    args = dict(blocks=amount//unit,unit=unit,model=case["model"],revision=case["firmware"])
    if case["protocol"] == "ata":
        with disk(**args) as (host,root,_,_,data,_):
            if inject and index == 0:
                original = data["status"]
                data["status"] = lambda names: threshold() if names.count("status") >= 4 else original
            yield host,root,unit
    else:
        with private_station(**args,physical=case["physical"],wire_pi=case["pi_type"]) as (host,root,*_):
            kernel_mode(root,case["pi_type"],"dif2")
            yield host,root,unit


def exercise(job):
    index, inject, amount = job
    started, cpu = monotonic(), process_time()
    before = counters("io")["write_bytes"]
    with TemporaryDirectory() as home:
        with recording(Preferences(debug_directory=home),"guided") as trace, \
                image(index,inject,amount) as (host,root,unit), open_order(host,root) as order:
            ui = prepare(order,"verify",tail=True)
            # All descriptors and stores must coexist before any order starts.
            pss = counters("smaps_rollup")["Pss"]
            ready.wait(timeout=180)
            session = run(order,ui)
            result = session.decision()
            fault = inject and index == 0
            if fault:
                assert result.grade is None and "native-warning" in session.concerns, result
            else:
                assert result.grade == "PASS" and result.complete, result
            reason,_ = verified_review(host.records,session)
            assert bool(reason) == fault
            if not reason:
                assert control(session,Command.EXIT)
            state = replay(host.records,session.journal_witness)
            assert state.history.principal_bytes == amount and state.history.sample_bytes == 2*unit
            output = StringIO()
            export_prefix(host.records,session.journal_witness,output,native=order.recorder)
            text = output.getvalue().encode()
            verify_saved_report(host.records,BytesIO(text),incomplete=fault)
            record = dict(index=index,transport=order.drive.transport,scope=session.session_id,
                          qualified=result.grade=="PASS",principal_bytes=amount,
                          journal=session.journal_witness.end,native=order.recorder.size,report=len(text))
        record.update(debug=trace.path.stat().st_size,raw=len(decoded(trace.path)),
                      cpu_s=round(process_time()-cpu,3),wall_s=round(monotonic()-started,3),
                      initial_pss_kib=pss,peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                      host_written=counters("io")["write_bytes"]-before)
        return record


def batch(count, inject, size):
    ctx = mp.get_context("spawn")
    start = monotonic()
    with ProcessPoolExecutor(count,mp_context=ctx,initializer=initialise,initargs=(ctx.Barrier(count),)) as pool:
        rows = list(pool.map(exercise,((i,inject,size) for i in range(count))))
    assert len({r["scope"] for r in rows}) == count
    assert sum(r["qualified"] for r in rows) == count-int(inject)
    summary = dict(concurrent=count,late_fault=inject,elapsed=round(monotonic()-start,3),
                   pass_count=count-int(inject),principal_per_order=size)
    for key in ("journal","native","report","debug","raw","cpu_s","wall_s","initial_pss_kib",
                "peak_rss_kib","host_written"):
        values = [r[key] for r in rows]
        summary[key] = [min(values),median(values),max(values)]
    print(json.dumps(summary,sort_keys=True),flush=True)


if __name__ == "__main__":
    batch(1,False,65*MIB)
    for width in (8,12,16):
        for injected in (False,True):
            batch(width,injected,16*MIB)
