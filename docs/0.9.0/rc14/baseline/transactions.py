"""Replay synthetic RC13 logs concurrently on a temporary Linux filesystem."""
import hashlib
import json
import multiprocessing
import os
from pathlib import Path
import runpy
import sqlite3
import struct
import sys
import tempfile
import time
import zlib


def io():
    return {key: int(value) for key, value in
            (row.split(":") for row in Path("/proc/self/io").read_text().splitlines())}


def replay(folder, raw, mode, start, results):
    path = Path(folder) / "run.db"
    lines = raw.splitlines(keepends=True)
    before = io()
    cpu = time.process_time()
    flat = mode == "append"
    if flat:
        stream = path.open("xb")
    else:
        db = sqlite3.connect(path)
        db.execute("PRAGMA journal_mode=DELETE")
        db.execute("PRAGMA synchronous=FULL")
        db.execute("CREATE TABLE facts(seq INTEGER PRIMARY KEY, kind TEXT, digest BLOB)")
        db.execute("CREATE TABLE blocks(seq INTEGER PRIMARY KEY, body BLOB)")
    pending = bytearray()
    expected = []
    delays = []

    def pack():
        if pending:
            body = zlib.compress(pending, 1)
            if flat:
                stream.write(b"B" + struct.pack(">I", len(body)) + body)
            else:
                db.execute("INSERT INTO blocks(body) VALUES (?)", (body,))
            pending.clear()

    def checkpoint():
        mark = time.monotonic_ns()
        if flat:
            stream.flush()
            os.fsync(stream.fileno())
        else:
            db.commit()
        delays.append(time.monotonic_ns() - mark)

    start.wait(timeout=30)
    began = time.monotonic()
    for seq, line in enumerate(lines):
        if len(line) > 65536:
            raise ValueError("oversize record")
        if len(pending) + len(line) > 65536:
            pack()
        pending.extend(line)
        kind = json.loads(line)["kind"]
        if kind in {"command.start", "observation.terminal"}:
            fact = (seq, kind, hashlib.sha256(line).digest())
            expected.append(fact)
            if flat:
                stream.write(b"F" + struct.pack(">I", seq) + kind.encode().ljust(24) + fact[2])
            else:
                db.execute("INSERT INTO facts VALUES (?,?,?)", fact)
            if mode == "split":
                pack()
            if mode != "bulk":
                checkpoint()
    tail = bool(pending)
    pack()
    if (flat and tail) or (not flat and db.in_transaction):
        checkpoint()
    if flat:
        stream.close()
    else:
        db.close()
    end = time.monotonic()
    cpu = time.process_time() - cpu
    after = io()
    if flat:
        actual, blocks = [], []
        with path.open("rb") as src:
            while marker := src.read(1):
                value, = struct.unpack(">I", src.read(4))
                if marker == b"F":
                    actual.append((value, src.read(24).decode().rstrip(), src.read(32)))
                elif marker == b"B":
                    blocks.append(zlib.decompress(src.read(value)))
                else:
                    raise ValueError("unknown frame")
        restored = b"".join(blocks)
    else:
        db = sqlite3.connect(path)
        actual = list(db.execute("SELECT * FROM facts ORDER BY seq"))
        restored = b"".join(zlib.decompress(row[0]) for row in
                            db.execute("SELECT body FROM blocks ORDER BY seq"))
        db.close()
    if restored != raw or not expected or actual != expected:
        raise ValueError("replay mismatch")
    results.put((began, end, cpu, len(raw), path.stat().st_size, len(actual), delays,
                 after["wchar"] - before["wchar"], after["write_bytes"] - before["write_bytes"]))


def trial(data, mode):
    ctx = multiprocessing.get_context("spawn")
    start = ctx.Barrier(len(data))
    results = ctx.Queue()
    with tempfile.TemporaryDirectory() as base:
        jobs = []
        for i, raw in enumerate(data):
            folder = Path(base) / str(i)
            folder.mkdir()
            jobs.append(ctx.Process(target=replay, args=(folder, raw, mode, start, results)))
        for job in jobs:
            job.start()
        try:
            rows = [results.get(timeout=60) for job in jobs]
        finally:
            for job in jobs:
                job.join(timeout=2)
                if job.is_alive():
                    job.terminate()
                    job.join()
        if any(job.exitcode for job in jobs):
            raise RuntimeError("worker failure")
    begins, ends, cpu, raw, size, facts, delays, chars, writes = zip(*rows)
    samples = sorted(t for group in delays for t in group)
    return dict(mode=mode, sessions=len(rows), input_bytes=sum(raw), file_bytes=sum(size),
                facts=sum(facts), commits=len(samples), wchar=sum(chars), write_bytes=sum(writes),
                seconds=round(max(ends) - min(begins), 4), cpu_seconds=round(sum(cpu), 4),
                p95_commit_ms=round(samples[(95 * len(samples) - 1) // 100] / 1e6, 3))


if __name__ == "__main__":
    if len(sys.argv) != 2 or os.geteuid() == 0 or sys.platform != "linux" or sys.version_info < (3, 9):
        raise SystemExit("Use Linux, ordinary account, Python 3.9+ and trusted RC13 checkout")
    source = runpy.run_path(str(Path(__file__).with_name("measure.py")))
    root = Path(sys.argv[1]).resolve()
    source["check_runtime"](root)
    with tempfile.TemporaryDirectory() as tmp:
        data = [source["run"](root, Path(tmp), i, scenario)[1]
                for i, scenario in enumerate(source["SCENARIOS"])]
    print(json.dumps(dict(python=sys.version.split()[0], sqlite=sqlite3.sqlite_version,
                          runs=[trial(data, mode) for mode in
                                ("bulk", "split", "packed", "append", "append", "packed", "split", "bulk")]), indent=2))
