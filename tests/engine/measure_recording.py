"""W14-06 A21/A28. Full diagnostic replay with artificial media and real files."""
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path
import resource
from tempfile import TemporaryDirectory
from time import monotonic
from types import SimpleNamespace
from unittest.mock import patch
from zlib import crc32

from disktest import archive, diagnostics, operator_files
from .measure_capacity import record_order
from .test_activity_scale import batch
from .test_operator_files import access


def encode(item):
    return json.dumps(item, ensure_ascii=True, separators=(",",":")).encode("ascii")


def records(path, trace, counts, sizes):
    codec = archive.Zstd() if path.suffix==".zst" else archive.Gzip()
    digest, pending, number = sha256(), b"", 0
    with path.open("rb") as source:
        for block in codec.read(source):
            *lines,pending = (pending+block).split(b"\n")
            for line in lines:
                number += 1
                row = json.loads(line)
                data = row["data"]
                assert data["seq"] == number and row["crc32"] == "%08x"%crc32(encode(data))
                if data["event"] == "close":
                    assert data["prefix_sha256"] == digest.hexdigest()
                    assert data["code"] == 0 and data["dropped"] == 0
                digest.update(line+b"\n")
                counts[data["event"]] += 1
                sizes[data["event"]] += len(line)+1
                yield data
    assert not pending and number == trace.number+1 and data["event"] == "close"


def measure(size, *, clocked):
    """Advance the owner's batching clock only. Real child I/O runs at replay speed."""
    start = monotonic()
    expected, actual = sha256(), sha256()
    templates = tuple(batch(n) for n in range(7))
    polls = transferred = 0
    rate = 200*10**6

    def instrument(bench, trace):
        original = bench.perform

        def observe(action):
            nonlocal polls, transferred
            if action.method in ("pattern","readback"):
                ticket = bench.session.active
                assert ticket.action == action
                count = (action.span[1]-action.span[0])*bench.session.plan.target.logical
                request = bench.session.plan.request_for(action.method)
                for offset in range(0,count,request):
                    transferred += min(request,count-offset)
                    polls += 1
                    witness,reply,station = templates[polls%len(templates)]
                    witness = dict(witness,ordinal=polls,ticket=ticket.sequence)
                    expected.update(encode((witness,reply,station)))
                    trace.activity(witness,reply,station=station)
            return original(action)
        bench.perform = observe

    with TemporaryDirectory() as home, TemporaryDirectory() as state:
        with access(Path(home)) as (_,trace,files):
            clock = SimpleNamespace(monotonic=lambda:trace.started+transferred/rate) if clocked else diagnostics.time
            pin = files.pin("log")
            try:
                with files.open("log",None,"Example","Model","FICTION",trace.identity) as (path,log), \
                        patch.object(diagnostics,"time",clock), patch.object(operator_files,"time",clock):
                    result = record_order(size,state,trace,log,instrument=instrument)
            finally:
                os.close(pin)
        closed = monotonic()
        packed, = Path(home,"debug").iterdir()
        assert packed.suffix in (".gz",".zst") and not trace.failed and not trace.lost
        assert result["simulated_bytes_per_second"] == rate and transferred == 2*size
        text = Path(path).read_text()
        for label in ("Write pattern","Compare surface"):
            assert sum(line.lstrip().startswith(label) for line in text.splitlines()) == 1
        counts, sizes = Counter(), Counter()
        rows = records(packed,trace,counts,sizes)
        for n,entry in enumerate(diagnostics.expand_activity(rows),1):
            actual.update(encode(entry))
        assert n == polls > 0 and actual.digest() == expected.digest()
        result.update(owner_clock="model" if clocked else "accelerated", codec=packed.suffix,
                      debug_bytes=sum(sizes.values()), archived_bytes=packed.stat().st_size,
                      verbose_lines=len(text.splitlines()), verbose_bytes=len(text.encode()),
                      debug_events=counts, raw_by_event=sizes, operator_close_s=closed-start,
                      polls_input=polls, polls_expanded=n, inputs_sha256=expected.hexdigest(),
                      outputs_sha256=actual.hexdigest(), verification_s=monotonic()-closed,
                      child_peak_rss_kib=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,
                      parent_peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
        return result


if __name__ == "__main__":
    for capacity,clocked in ((32*10**9,False),(20*10**12,False),(20*10**12,True)):
        print(json.dumps(measure(capacity,clocked=clocked),sort_keys=True),flush=True)
