"""A13/A21/A28/A29. Accelerate a 63-hour SAS log on a private regular file.

Only the virtual clock and repeated page transport are accelerated. Submit
one fixed diagnostic at the normal substituted ioctl, acquire each poll on
the existing ticket, check the live lease, append, sync and verify on disk.
"""
from io import BytesIO, StringIO
import json
import os
from pathlib import Path
import sys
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
from disktest.execution import control
from disktest.operator_io import export_prefix, verify_saved_report
from disktest.scheduling import deferred


def experiment():
    station = Station()
    start, cpu = monotonic(), process_time()
    with trial(firmware=station,polls=4096) as (order,image,root,_,pages,*_):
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
        finish = now + 63*3600
        pages["diagnostics"] = reply("diagnostics",page(entry(15,hours=0)))
        with patch.object(order,"_read",pages.__getitem__), patch("os.pread",read):
            while now < finish:
                poll(now)
                if s.active is not ticket or s.decision().grade is not None:
                    raise AssertionError("premature credit or lost custody")
                frames += 1
                due = deferred(due,now,s.observation_slot)
                now = due.due
            if seen != rec.size-previous:
                raise AssertionError("polling amplified prefix reads")
            poll_bytes = seen
            station.history.append(entry(0,hours=63))
            pages["diagnostics"] = reply("diagnostics",page(*station.history))
            station.running = None
            poll(now)
        if s.active or s.clock != now:
            raise AssertionError("did not close the original diagnostic")
        for _ in range(10):
            if s.choose(s.clock).method == "review":
                break
            step(order,s)
        if (s.decision().grade != "PASS" or station.commands != ["1d4000000000"]
                or image.read_bytes() != b"\xa5"*512+bytes(127*512) or not control(s,Command.EXIT)):
            raise AssertionError("wrong final bytes, repeated command or missing final proof")
        document = StringIO()
        export_prefix(root,s.journal_witness,document,native=rec)
        report = document.getvalue().encode()
        verify_saved_report(root,BytesIO(report))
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
        return dict(virtual_s=now,active_polls=frames,poll_readback_bytes=poll_bytes,
                    settlement_read_bytes=seen-poll_bytes,
                    native_bytes=rec.size,reserved_bytes=allocated,commands=station.commands,
                    journal_bytes=s.journal_witness.end,report_bytes=len(report),
                    elapsed_s=monotonic()-start,cpu_s=process_time()-cpu)


if __name__ == "__main__":
    print(json.dumps(experiment(),indent=2))
