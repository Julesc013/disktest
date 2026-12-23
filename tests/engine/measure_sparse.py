"""Exercise actual direct read requests and offset markers on sparse private files.

Holes let an ordinary account cross multi-GiB offsets on a small filesystem.
The timings include software, memory and hole reads. They are not disk speeds.
"""
import argparse
from contextlib import ExitStack
from io import BytesIO, StringIO
import json
import os
import resource
import stat
from time import monotonic, process_time
from unittest.mock import patch

from disktest.controls import Command
from disktest.execution import control, run_session
from disktest.report import export_prefix, verify_saved_report
from .test_direct_order import prepare
from .test_station_picker import private_station, sas_order


def exercise(size, unit):
    start, cpu = monotonic(), process_time()
    blocks, tail = divmod(size,unit)
    if tail or blocks < 16:
        raise ValueError("need a whole private test image")
    with private_station(blocks,unit) as (host,root,image,opened), ExitStack() as stack:
        # Mark both sides of a 32-bit offset and the final request. Stay
        # outside the sample, locator and partition areas at either end.
        guards = {n:n.to_bytes(unit,"big") for n in
                  (size//2//unit*unit,(1<<32)-unit,1<<32,size-(1<<20))
                  if 1<<20 <= n <= size-(1<<20)}
        with image.open("r+b",buffering=0) as data:
            for offset,mark in guards.items():
                data.seek(offset)
                if data.write(mark)!=unit:
                    raise AssertionError("short setup write")
        row,station = host.select(host.refresh(),1)
        order = stack.enter_context(sas_order.acquire_native(row,root/"leases",host.records,station=station))
        ui = prepare(order,"read",tail=True)
        info = os.fstat(order.owner.disk_fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_size!=size or len(opened)!=1
                or not os.path.samestat(info,image.stat())):
            raise AssertionError("need a private image")
        read, write = os.preadv, os.pwritev
        cursor = calls = last = 0
        samples = []

        def observe(fd,buffers,offset):
            nonlocal cursor,calls,last
            n = read(fd,buffers,offset)
            if (fd==order.owner.disk_fd and ui.session and ui.session.active
                    and ui.session.active.action.method=="read"):
                if offset!=cursor or n!=min(64<<20,size-cursor) or len(buffers)!=1:
                    raise AssertionError((offset,cursor,n))
                for pos in list(guards):
                    if cursor<=pos<cursor+n:
                        if buffers[0][pos-cursor:pos-cursor+unit]!=guards.pop(pos):
                            raise AssertionError(("wrong bytes",pos))
                calls += 1
                cursor += n
                last = n
            return n

        def record(fd,buffers,offset):
            n = write(fd,buffers,offset)
            if fd==order.owner.disk_fd:
                samples.append((offset,n))
            return n

        with patch.object(os,"preadv",observe), patch.object(os,"pwritev",record):
            run_session(lambda:order.start(ui,ui.preview), submit=order.submit, transfer=order.transfer,
                        show=None,prompt=None,repaint=None,interactive=False,
                        suspend=lambda s:s.lost or s.possible or s.concerns)
        s = ui.session
        if (guards or cursor!=size or samples!=[(0,unit),(size-unit,unit)]
                or not s.decision().complete or s.decision().grade!="PASS" or not control(s,Command.EXIT)):
            raise AssertionError((cursor,samples,s.decision()))
        out = StringIO()
        export_prefix(host.records,s.journal_witness,out,native=order.recorder)
        verify_saved_report(host.records,BytesIO(out.getvalue().encode()))
        return dict(capacity=size,unit=unit,read=cursor,requests=calls,last=last,samples=samples,
                    allocated_bytes=image.stat().st_blocks*512,peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                    cpu_seconds=process_time()-cpu,seconds=monotonic()-start,verified=True,grade=s.decision().grade)


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--large",action="store_true",help="Include the full 48 GB address range")
    args = parser.parse_args()
    print(json.dumps(exercise(24*10**6,512)),flush=True)
    if args.large:
        print(json.dumps(exercise(48*10**9,1024)),flush=True)
