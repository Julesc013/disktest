"""A04–A06/A21. Measure the same direct read on small and busy fictional hosts."""
from collections import Counter
from contextlib import ExitStack
import json
import os
from pathlib import Path
import resource
import sys
from time import monotonic, process_time
from unittest.mock import patch

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tests.engine.test_direct_order import prepare, step, trial
from tests.engine.test_native_order import Lease, kernel
from disktest import linux_owner, linux_view, sas_order, sas_wire
from disktest.simulation.direct_fixture import Station
from disktest.simulation.host_fixture import ROOT, task


WINDOW = 8 << 20
UNIT = 4096
BLOCKS = 2*WINDOW // UNIT


def measure(peers, rows, requests):
    with patch.object(sas_order, "acquire", kernel), trial(
            external=Lease(), unit=UNIT, blocks=BLOCKS, window=WINDOW,
            request_bytes=WINDOW//requests, firmware=Station()) as (order, *_):
        ui = prepare(order, "read")
        session = order.start(ui, ui.preview)
        if step(order, session) != "baseline":
            raise AssertionError("missing baseline")
        proc = order.owner._proc
        body = ROOT + "".join("%d 31 0:%d / /mnt/%d rw - tmpfs tmpfs rw\n" % (i, i, i)
                              for i in range(100, 100+rows-len(ROOT.splitlines())))
        for i in range(peers):
            task(proc, 1001+i, proc/"self/ns/mnt")
        tables = [proc/"self/mountinfo", *proc.glob("[0-9]*/task/*/mountinfo")]
        for path in tables:
            path.write_text(body)

        calls = Counter()

        def count(module, name):
            original = getattr(module, name)

            def counted(*args, **kwargs):
                if name != "_read" or args[0].name == "mountinfo":
                    calls[name] += 1
                return original(*args, **kwargs)
            return patch.object(module, name, counted)

        with ExitStack() as stack:
            for module, name in ((linux_view, "_read"), (linux_view, "mounted_objects"),
                                 (linux_view, "_uses"), (linux_owner, "_visible"),
                                 (os, "preadv"), (sas_wire, "observe")):
                stack.enter_context(count(module, name))
            start, cpu = monotonic(), process_time()
            method = step(order, session)
            wall, used = monotonic()-start, process_time()-cpu
        if (method != "read" or session.lost or session.choose(session.clock).span != (BLOCKS//2, BLOCKS)
                or calls["preadv"] != requests or not calls["_uses"]
                or calls["_read"] != calls["_uses"] * len(tables)):
            raise AssertionError((session.decision(), calls))
        return dict(tasks=len(tables)-1, rows=rows, requests=requests, read_bytes=WINDOW,
                    seconds=wall, cpu=used, counts=calls, peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)


if __name__ == "__main__":
    for _ in range(3):
        for args in ((0, 2, 1), (62, 128, 1), (62, 128, 8)):
            print(json.dumps(measure(*args)), flush=True)
