"""Full symbolic session per capacity. No target path, device or large data allocation."""
import argparse
from dataclasses import replace
import json
from time import monotonic, process_time

from disktest.evidence import reservation_bytes
from disktest.file_provider import Pattern
from disktest.geometry import valid_extent
from disktest.progress import progress
from disktest.workshop import _rules
from .bench import Bench, HDD, ORDER

# Capacity, logical block, simulated bytes/s. These are test inputs only.
CASES = (
    (24*10**6, 512, 1*10**6),
    (48*10**9, 1024, 40*10**6),
    (36*10**12, 4096, 200*10**6),
    (24*10**15, 8192, 4*10**9),
    ((64<<50)+4096, 4096, 10*10**9),
    (96*10**15, 65536, 8*10**9),
)


def measure(size, unit, rate, mode):
    started, cpu = monotonic(), process_time()
    blocks, residue = divmod(size,unit)
    if residue or not valid_extent(blocks,unit):
        raise ValueError("need whole blocks")
    target = replace(HDD,blocks=blocks,logical=unit,physical=unit)
    rules, interval = _rules(target)
    b = Bench(target)
    b.layout = False
    b.admit(replace(ORDER,long_step=mode,tail_sample=True),policy=rules,transfer_blocks=interval//unit)
    return sweep(b, interval, rate, started, cpu)


def sweep(b, interval, rate, started, cpu):
    target = b.target
    blocks, unit = target.blocks, target.logical
    size = blocks * unit
    s = b.session
    p = s.plan
    legs = (p.surface,"readback") if p.readback else (p.surface,)
    positions = dict.fromkeys(legs,0)
    count = dict.fromkeys(legs,0)
    # Check every interval against an independent running endpoint.
    # Whole-second timestamps come from aggregate byte time, never per-call rounding.
    whole = other = 0
    while True:
        op = b.step()
        if op == "review":
            break
        if op == "wait":
            raise AssertionError(("unexpected wait", b.events[-6:]))
        if op in positions:
            lo,hi = b.calls[-1][1]
            assert lo*unit == positions[op] and hi*unit == min(size,lo*unit+interval)
            if op == "readback":
                assert positions[p.surface] == size and s.surface.coverage.covers("persisted",0,blocks)
            positions[op] = hi*unit
            count[op] += 1
            whole += (hi-lo)*unit
            if count[op] == 1 or hi == blocks:
                for width in (60,80,100,120,160):
                    line = progress(s,b.now,width,unicode=True,phase=op)
                    assert len(line) <= width and ("100%" in line) == (positions[op]==size)
        else:
            other += 1
        b.now = other + (whole+rate-1)//rate
    assert s.decision().complete and s.decision().grade=="PASS" and not b.pending
    assert whole==size*len(legs) and b.calls[-1][0]=="post"
    assert all(n == size for n in positions.values())
    # Challenge the true address above the 32-bit and binary64 boundaries.
    pattern = Pattern(bytes(16),target.identity,1,unit)
    last = pattern.generate(blocks-1,1)
    assert pattern.matches(blocks-1,last) and not pattern.matches(blocks-2,last)
    records = p.procedure.evidence_records(blocks,p.surface,interval//unit)
    return dict(capacity_bytes=size, logical=unit, workload=p.order.long_step, interval_bytes=interval,
                calls_per_full_interval=interval//p.request_for(p.surface),
                principal_bytes=whole, checkpoints=count, journal_estimate=reservation_bytes(records),
                simulated_bytes_per_second=rate, simulated_seconds=b.now, result=s.decision().grade,
                cpu_s=process_time()-cpu, elapsed_s=monotonic()-started)


def record_order(size, state, trace, log, *, instrument=None):
    """Use one symbolic order, journal, policy and renderer for both recorders."""
    from io import StringIO
    from disktest.binding import guard
    from disktest.evidence import new_journal
    from disktest.intake import Intake
    from disktest.model import LayoutObservation, LayoutState
    from disktest.operator_io import Output
    from .test_guarded_dispatch import DISK, GOOD, scope

    started, cpu = monotonic(), process_time()
    unit = 4096
    blocks, tail = divmod(size, unit)
    if tail or not valid_extent(blocks, unit):
        raise ValueError("need whole blocks")
    target = replace(DISK, blocks=blocks, logical=unit, physical=unit)
    live = replace(scope(), target=target)
    b = Bench(target)
    b.layout = False
    rules, interval = _rules(target)
    output = Output("normal", StringIO(), "verbose", log)
    if instrument is not None:
        instrument(b, trace)
    with guard(state, lambda: live) as binding, new_journal(state, reserve=True, grow=True) as journal:
        ui = Intake(rules, allow_writes=True, journal=journal, session_id=trace.identity,
                    binding=binding, tail_sample=True, long_step="verify",
                    transfer_blocks=interval//unit, output=output)
        ui.answer(target)
        ui.answer(GOOD, layout=LayoutObservation(target, LayoutState.BLANK))
        for answer in ("Batch/零.0007", "", "verbose", "approve"):
            ui.answer(answer)
        b.order = ui.preview.order
        b.allow = b.order.allow_writes
        b.plan, b.session = ui.preview, ui.session
        result = sweep(b, interval, 200*10**6, started, cpu)
        output.finish()
        trace.code = 0
        witness = b.session.journal_witness
        assert not output.lost
        result.update(journal_bytes=witness.end, frames=witness.sequence)
        return result


def recorded_verify(size):
    """Real evidence for a symbolic transfer. Omit the terminal, device and SAS polls."""
    from hashlib import sha256
    from io import StringIO
    from pathlib import Path
    from tempfile import TemporaryDirectory
    from disktest.archive import Gzip, Zstd
    from disktest.diagnostics import recording
    from disktest.preferences import Preferences

    started, cpu = monotonic(), process_time()
    log = StringIO()
    with TemporaryDirectory() as debug, TemporaryDirectory() as state:
        with recording(Preferences(debug_directory=debug), "symbolic") as trace:
            result = record_order(size, state, trace, log)
        path, = Path(debug).iterdir()
        assert path.suffix in (".gz", ".zst") and not trace.failed and not trace.lost
        assert trace.number == result["frames"]+2
        codec = Gzip() if path.suffix == ".gz" else Zstd()
        digest = sha256()
        with path.open("rb") as stream:
            for chunk in codec.read(stream):
                digest.update(chunk)
        assert digest.digest() == trace.digest.digest()
        text = log.getvalue()
        for label in ("Write pattern", "Compare surface"):
            assert sum(line.lstrip().startswith(label) for line in text.splitlines()) == 1
        result.update(debug_bytes=trace.size,
                      archived_bytes=path.stat().st_size, codec=path.suffix,
                      verbose_lines=len(text.splitlines()), verbose_bytes=len(text.encode()),
                      total_s=monotonic()-started, total_cpu_s=process_time()-cpu)
        return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--all",action="store_true",help="Include full-size TB and PB symbolic sweeps")
    parser.add_argument("--mode",choices=("read","write","verify"))
    parser.add_argument("--recorded-verify", action="store_true",
                        help="Compare real temporary log and journal costs at 32 GB and 20 TB")
    args = parser.parse_args()
    if args.recorded_verify:
        if args.all or args.mode:
            parser.error("--recorded-verify runs its own fixed pair")
        small, large = (recorded_verify(size) for size in (32*10**9, 20*10**12))
        assert small["verbose_lines"] == large["verbose_lines"] and small["frames"] < large["frames"]
        for row in (small, large):
            print(json.dumps(row, sort_keys=True))
        raise SystemExit
    for size, unit, rate in CASES if args.all else CASES[:2]:
        for mode in (args.mode,) if args.mode else ("read","write","verify"):
            print(json.dumps(measure(size,unit,rate,mode),sort_keys=True),flush=True)
