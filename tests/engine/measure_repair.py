"""Force a real partial file write under the workshop policy. No path input."""
import argparse
from contextlib import ExitStack
import errno
import json
import os
from unittest.mock import patch

from disktest.controls import Command
from disktest.evidence import replay
from disktest.execution import control
from .test_direct_order import prepare, step
from .test_station_picker import private_station, sas_order


MIB = 1 << 20
UNIT = 4096


def _corrective_reads(corrections, events):
    """Require each successful retry to sync, then read exactly its own bytes."""
    def require(ok):
        if not ok:
            raise AssertionError(("corrective proof",corrections,events))
    for event in events:
        require(type(event) is tuple and (event==("sync",) or (
                len(event)==3 and event[0] in ("write","read")
                and type(event[1]) is int and type(event[2]) is int)))
    observed = iter(events)
    read_bytes = 0
    for start,size in corrections:
        require(next(observed,None)==("write",start,size))
        require(next(observed,None)==("sync",))
        cursor = start
        while cursor < start+size:
            event = next(observed,None)
            require(event and event[0]=="read" and event[1]==cursor and 0<event[2]<=start+size-cursor)
            cursor += event[2]
            read_bytes += event[2]
    require(next(observed,None) is None)
    return read_bytes


def exercise(length, fail_at=None):
    calls, corrections, comparisons = [], [], []
    proof = []
    read, write, sync = os.preadv, os.pwritev, os.fsync
    with private_station(length//UNIT,UNIT) as (host,root,image,opened), ExitStack() as stack:
        # Leave markers across the interior, clear of label regions. A
        # no-op on an already-zero test image must not pass the file check.
        with image.open("r+b",buffering=0) as data:
            for at in range(MIB,length-MIB,8*MIB):
                data.seek(at)
                if data.write(b"x"*UNIT) != UNIT:
                    raise AssertionError("short fixture setup")
        row, station = host.select(host.refresh(),1)
        order = stack.enter_context(sas_order.acquire_native(row,root/"leases",host.records,station=station))
        ui = prepare(order,"write")
        s = order.start(ui,ui.preview)
        if len(opened) != 1 or not image.is_file() or not os.path.samestat(image.stat(),os.fstat(order.owner.disk_fd)):
            raise AssertionError("expected one disposable ordinary file")
        def submit(fd,buffers,offset):
            if fd != order.owner.disk_fd or s.active.action.method != "zero":
                return write(fd,buffers,offset)
            size = sum(map(len,buffers))
            if s.active.retry:
                corrections.append((offset,size))
                written = write(fd,buffers,offset)
                proof.append(("write",offset,written))
                return written
            else:
                calls.append((offset,size))
                if offset == fail_at:
                    # Leave one actual block on the file and a failed return.
                    with memoryview(buffers[0]) as chunk:
                        if write(fd,[chunk[:UNIT]],offset) != UNIT:
                            raise AssertionError("could not prepare the interruption")
                    raise OSError(errno.EIO,"injected error after the first block")
            return write(fd,buffers,offset)

        def retry(fd):
            return (fd == order.owner.disk_fd and s.active and s.active.retry
                    and s.active.action.method=="zero")

        def persist(fd):
            result = sync(fd)
            if retry(fd):
                proof.append(("sync",))
            return result

        def observe(fd,buffers,offset):
            n = read(fd,buffers,offset)
            if fd == order.owner.disk_fd and s.active and s.active.action.method == "readback":
                comparisons.append((offset,n))
            elif retry(fd):
                proof.append(("read",offset,n))
            return n

        stack.enter_context(patch.object(os,"pwritev",submit))
        stack.enter_context(patch.object(os,"preadv",observe))
        stack.enter_context(patch.object(os,"fsync",persist))
        # Virtual scheduling advances only to a named wake. A stalled test
        # fails instead of treating the harness budget as a product verdict.
        for _ in range(100):
            action = s.choose(s.clock)
            if action.method == "review":
                break
            if action.method == "wait" and action.wake is not None:
                s.clock = action.wake
            else:
                step(order,s)
        if not s.decision().complete or s.decision().grade != "PASS" or not control(s,Command.EXIT):
            raise AssertionError((s.decision(),s.choose(s.clock),calls,corrections))
        state = replay(host.records,s.journal_witness)
        h = state.history
        window = station.checkpoint
        request = s.plan.request_for("zero")
        retry_limit = s.plan.request_for("zero",retry=True)
        expected = []
        for first in range(0,length,window):
            end = min(first+window,length)
            expected.extend((start,min(request,end-start)) for start in range(first,end,request))
        repair = 0 if fail_at is None else dict(expected)[fail_at]
        cursor = fail_at
        for start,count in corrections:
            if start != cursor or not 0 < count <= retry_limit:
                raise AssertionError(corrections)
            cursor += count
        corrected = _corrective_reads(corrections,proof)
        compared = 0
        for start,count in comparisons:
            if start != compared or not 0 < count <= s.plan.request_for("readback"):
                raise AssertionError(comparisons)
            compared += count
        if (not state.verified or calls != expected or h.principal_bytes != length
                or h.interrupted_bytes != repair or h.retry_bytes != repair
                or sum(n for _,n in corrections) != repair
                or compared != (length if fail_at not in (None,0) else 0)):
            raise AssertionError((calls,corrections,comparisons,h.interrupted_bytes,h.retry_bytes))
        independent = 0
        with image.open("rb") as stream:
            zero = bytes(MIB)
            for start in range(0,length,MIB):
                size = min(length-start,MIB)
                if stream.read(size) != zero[:size]:
                    raise AssertionError(("unexpected content",start))
                independent += size
            if stream.read(1):
                raise AssertionError("file grew")
        return dict(length=length, window=window, failure=fail_at, principal=calls,
                    corrections=corrections, corrective_syncs=proof.count(("sync",)),
                    corrective_read_bytes=corrected, comparison_bytes=compared,
                    independent_check_bytes=independent, verified=True, grade=s.decision().grade)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--large",action="store_true",help="Cross a 1 GiB checkpoint with an unaligned MiB tail")
    args = parser.parse_args()
    size = 64*MIB if not args.large else 1088*MIB+UNIT
    offsets = (None,0,1024*MIB) if args.large else (None,0)
    for offset in offsets:
        print(json.dumps(exercise(size,offset)),flush=True)
