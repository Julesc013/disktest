"""A13/A21/A22/A28/A29. Accelerate an overnight SAS log on a private regular file.

Only the virtual clock and repeated page transport are accelerated. Submit
one fixed diagnostic at the normal substituted ioctl, acquire each poll on
the existing ticket, check the live lease, append, sync and verify on disk.
"""
from contextlib import ExitStack
from io import BytesIO, StringIO
import json
import os
from pathlib import Path
import resource
import sys
from tempfile import TemporaryDirectory
from time import monotonic, process_time
from unittest.mock import patch

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]/"source"))

from tests.engine.test_direct_diagnostic import Station
from tests.engine.test_direct_order import trial, prepare, step, launch
from tests.engine.test_sas_capture import reply
from tests.engine.test_sas_activity import page, entry
from disktest.controls import Command
from disktest.diagnostic_checkpoint import NAME, observe
from disktest.execution import control
from disktest.operator_io import export_prefix, verify_saved_report
from disktest.scheduling import deferred


def experiment(hours=63, *, watched=False, failure=False):
    if type(hours) is not int or not 1 <= hours <= 64:
        raise ValueError("need 1 to 64 hours")
    station = Station()
    start, cpu = monotonic(), process_time()
    children = resource.getrusage(resource.RUSAGE_CHILDREN)
    with ExitStack() as stack:
        records = None
        if watched:
            records = Path(stack.enter_context(TemporaryDirectory()))
            stack.enter_context(observe(records))
        order,image,root,_,pages,*_ = stack.enter_context(
            trial(firmware=station,polls=4096,records=records))
        rec = order.recorder
        allocated = os.fstat(rec.fd).st_blocks*512
        ui = prepare(order,"smart")
        s = station.s = order.start(ui,ui.preview)
        for _ in range(10):
            if s.choose(s.clock).method == "extended-self-test":
                break
            step(order,s)
        ticket = launch(s)
        poll = order.submit(ticket,s.clock)
        if station.commands != ["1d4000000000"] or not poll:
            raise AssertionError("missing issued extended self-test")
        frames = 0
        seen = 0
        original = os.pread

        def read(fd,length,offset):
            nonlocal seen
            if fd == rec.fd:
                seen += length
            return original(fd,length,offset)

        previous = rec.size
        now, due = s.clock, None
        finish = now + hours*3600
        slot = root/NAME
        witness_size = slot.stat().st_size if watched else 0
        if watched and not witness_size:
            raise AssertionError("missing diagnostic checkpoint")
        pages["diagnostics"] = reply("diagnostics",page(entry(15,hours=0)))
        with patch.object(order,"_read",pages.__getitem__), patch("os.pread",read):
            while now < finish:
                poll(now)
                if s.active is not ticket or s.decision().grade is not None:
                    raise AssertionError("premature credit or lost custody")
                frames += 1
                due = deferred(due,now,s.observation_slot)
                if not now < due.due <= now+60:
                    raise AssertionError("missing or spinning observation deadline")
                now = due.due
            if seen != rec.size-previous:
                raise AssertionError("polling amplified prefix reads")
            poll_bytes = seen
            if watched and slot.stat().st_size != witness_size:
                raise AssertionError("unbounded checkpoint growth")
            station.history.append(entry(7,hours=hours,address=127,sense=(3,17,0))
                                   if failure else entry(0,hours=hours))
            pages["diagnostics"] = reply("diagnostics",page(*station.history))
            station.running = None
            poll(now)
        if s.active or s.clock != now:
            raise AssertionError("did not close the original diagnostic")
        for _ in range(10):
            if s.choose(s.clock).method == "review":
                break
            step(order,s)
        grade = "FAIL" if failure else "PASS"
        if (s.decision().grade != grade or s.decision().missing or s.stop is not None
                or s.choose(s.clock).method != "review" or s.attempts["post"] != 1
                or s.proofs["verify"] >= s.proofs["post"] or station.commands != ["1d4000000000"]
                or image.read_bytes() != b"\xa5"*512+bytes(127*512) or not control(s,Command.EXIT)
                or slot.exists()):
            raise AssertionError("wrong final bytes, repeated command or missing final proof")
        document = StringIO()
        export_prefix(root,s.journal_witness,document,native=rec)
        report = document.getvalue().encode()
        verify_saved_report(root,BytesIO(report))
        if [row for row in report.splitlines() if row.startswith(b"Result  ")] != [b"Result  "+grade.encode()]:
            raise AssertionError("wrong exported drive grade")
        path = root/"sas.jsonl"
        # Change an old byte in place. Projecting an acknowledged report
        # must fail even though the file still has the expected length.
        with path.open("r+b") as file:
            original_byte = file.read(1)
            file.seek(0)
            file.write(bytes((original_byte[0]^1,)))
        try:
            verify_saved_report(root,BytesIO(report))
        except (ValueError,OSError):
            pass
        else:
            raise AssertionError("old changed evidence accepted")
        result = dict(virtual_s=now,active_polls=frames,poll_readback_bytes=poll_bytes,
                      settlement_read_bytes=seen-poll_bytes,grade=grade,checkpoint_bytes=witness_size,
                      native_bytes=rec.size,reserved_bytes=allocated,commands=station.commands,
                      journal_bytes=s.journal_witness.end,report_bytes=len(report))
    after = resource.getrusage(resource.RUSAGE_CHILDREN)
    result.update(elapsed_s=monotonic()-start,cpu_s=process_time()-cpu,
                  peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                  child_cpu_s=after.ru_utime+after.ru_stime-children.ru_utime-children.ru_stime)
    return result


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--overnight",action="store_true",help="exercise the independent receipt and both outcomes")
    if parser.parse_args().overnight:
        for duration in (12,24,64):
            for rejected in (False,True):
                print(json.dumps(experiment(duration,watched=True,failure=rejected)),flush=True)
    else:
        print(json.dumps(experiment(),indent=2))
