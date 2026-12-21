"""W14-05/06. Exercise shared diagnostic storage with real Linux processes.

Run python3 -B -m tests.engine.measure_archives from a checkout. Every
writer has its own private file. All share the same temporary directory.
The file size limit below injects an OS failure into one child only.
"""
from hashlib import sha256
import json
from multiprocessing import get_context
import os
from pathlib import Path
import resource
import signal
from tempfile import TemporaryDirectory
from time import monotonic
from zlib import crc32

from disktest import archive
from disktest.diagnostics import recording
from disktest.preferences import Preferences

EVENTS = 4096
FAULTS = ("ok", "full", "killed", "ok")
PARTIAL = b'{"crc32":"'


def _writer(folder, number, gate):
    fault = FAULTS[number % len(FAULTS)]
    with recording(Preferences(debug_directory=folder), "load", slot=number) as trace:
        gate.wait(timeout=120)
        for i in range(EVENTS):
            trace.event("checkpoint", slot=number, position=i, digest=sha256(str(i).encode()).hexdigest())
        if fault == "killed":
            os.write(trace.raw.fileno(), PARTIAL)
            os.kill(os.getpid(), signal.SIGKILL)
        if fault == "full":
            _, hard = resource.getrlimit(resource.RLIMIT_FSIZE)
            signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
            resource.setrlimit(resource.RLIMIT_FSIZE, (trace.size+len(PARTIAL), hard))
            trace.event("exhaustion", slot=number)
            if not trace.failed:
                raise AssertionError("size fault missed")
        elif trace.failed:
            raise AssertionError("unexpected writer loss")


def inspect(path):
    codec = archive.Zstd() if path.suffix == ".zst" else archive.Gzip()
    with path.open("rb") as source:
        plain = b"".join(codec.read(source))
    digest = sha256()
    slot = None
    lines = plain.splitlines(keepends=True)
    if len(lines) != EVENTS + 2:
        raise ValueError("missing or extra events")
    for n, raw in enumerate(lines, 1):
        item = json.loads(raw)
        data = item["data"]
        payload = raw.split(b',"data":', 1)[1][:-2]
        if data["seq"] != n or "%08x" % crc32(payload) != item["crc32"]:
            raise ValueError("bad frame")
        if n == 1:
            slot = data["settings"]["slot"]
            if data["id"] not in path.name:
                raise ValueError("wrong file")
        elif n <= EVENTS+1:
            if (data["slot"], data["position"], data["digest"]) != (
                    slot, n-2, sha256(str(n-2).encode()).hexdigest()):
                raise ValueError("mixed sessions or reordered data")
        elif FAULTS[slot % len(FAULTS)] == "ok":
            if data["event"] != "close" or data["prefix_sha256"] != digest.hexdigest() or data["dropped"]:
                raise ValueError("invalid close")
        elif data["event"] != "interrupted" or bytes.fromhex(data["partial_hex"]) != PARTIAL:
            raise ValueError("lost partial bytes")
        digest.update(raw)
    return slot, len(plain), path.stat().st_size


def batch(width):
    with TemporaryDirectory() as folder:
        ctx = get_context("spawn")
        gate = ctx.Barrier(width)
        processes = [ctx.Process(target=_writer, args=(folder, n, gate)) for n in range(width)]
        start = monotonic()
        for job in processes:
            job.start()
        for n, job in enumerate(processes):
            job.join()
            expected = -signal.SIGKILL if FAULTS[n % len(FAULTS)] == "killed" else 0
            if job.exitcode != expected:
                raise RuntimeError((job.exitcode, expected))
        elapsed = monotonic()-start
        recovered = []
        while list(Path(folder).glob("*.jsonl")):
            if len(recovered) >= width:
                raise RuntimeError("stranded writers")
            with recording(Preferences(debug_directory=folder), "restart") as trace:
                pass
            recovered.append(trace.path)
        files = set(Path(folder).iterdir()) - set(recovered)
        results = [inspect(p) for p in files]
        if sorted(r[0] for r in results) != list(range(width)):
            raise ValueError("lost or duplicate session")
        return dict(writers=width, seconds=round(elapsed, 3), restarts=len(recovered),
                    events=width*EVENTS, partial=sum(FAULTS[n % len(FAULTS)] != "ok" for n in range(width)),
                    raw_bytes=sum(r[1] for r in results), stored_bytes=sum(r[2] for r in results))


def large():
    with TemporaryDirectory() as folder:
        with recording(Preferences(debug_directory=folder), "large") as trace:
            for i in range(70):
                trace.event("evidence", ordinal=i, payload="A"*(1 << 20))
        path, = Path(folder).iterdir()
        codec = archive.Zstd() if path.suffix == ".zst" else archive.Gzip()
        digest = sha256()
        with path.open("rb") as source:
            for block in codec.read(source):
                digest.update(block)
        if trace.size <= 64 << 20 or digest.digest() != trace.digest.digest() or trace.lost:
            raise ValueError("large diagnostic round trip failed")
        return dict(raw_bytes=trace.size, stored_bytes=path.stat().st_size, sha256=digest.hexdigest())


if __name__ == "__main__":
    print(json.dumps(dict(concurrency=[batch(w) for w in (1,8,12,16)], large=large()), indent=2))
