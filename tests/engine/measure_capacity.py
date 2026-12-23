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
    return dict(capacity_bytes=size, logical=unit, workload=mode, interval_bytes=interval,
                calls_per_full_interval=interval//p.request_for(p.surface),
                principal_bytes=whole, checkpoints=count, journal_estimate=reservation_bytes(records),
                simulated_bytes_per_second=rate, simulated_seconds=b.now, result=s.decision().grade,
                cpu_s=process_time()-cpu, elapsed_s=monotonic()-started)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--all",action="store_true",help="Include full-size TB and PB symbolic sweeps")
    parser.add_argument("--mode",choices=("read","write","verify"))
    args = parser.parse_args()
    for size, unit, rate in CASES if args.all else CASES[:2]:
        for mode in (args.mode,) if args.mode else ("read","write","verify"):
            print(json.dumps(measure(size,unit,rate,mode),sort_keys=True),flush=True)
