"""Compare container cost on synthetic bytes only. No target or external log input."""
import hashlib
import json
import os
from pathlib import Path
import runpy
import sqlite3
import struct
import sys
import tempfile
import zlib

HEADER = struct.Struct(">II32s")
BARRIERS = {"command.start", "observation.terminal"}


def group(data, split):
    pending = bytearray()
    for line in data.splitlines(keepends=True):
        if len(line) > 65536:
            raise ValueError("One simulated event exceeds the frame limit")
        if len(pending) + len(line) > 65536:
            yield bytes(pending)
            pending.clear()
        pending.extend(line)
        if split and json.loads(line)["kind"] in BARRIERS:
            yield bytes(pending)
            pending.clear()
    if pending:
        yield bytes(pending)


def encode(data):
    body = zlib.compress(data, 1)
    return HEADER.pack(len(body), len(data), hashlib.sha256(data).digest()) + body


def decode(stream):
    pos = 0
    while pos < len(stream):
        if len(stream) - pos < HEADER.size:
            raise ValueError("Partial header")
        size, raw, digest = HEADER.unpack_from(stream, pos)
        pos += HEADER.size
        if not 0 < raw <= 65536 or not 0 < size <= len(stream) - pos:
            raise ValueError("Invalid length")
        data = zlib.decompress(stream[pos:pos + size])
        if len(data) != raw or hashlib.sha256(data).digest() != digest:
            raise ValueError("Bad frame")
        yield data
        pos += size


def compare(directory, data, split):
    frames = [encode(b) for b in group(data, split)]
    flat = directory / "frames"
    database = directory / "events.sqlite3"
    with flat.open("xb") as f:
        for frame in frames:
            f.write(frame)
    db = sqlite3.connect(database)
    try:
        db.execute("PRAGMA page_size=4096")
        db.execute("PRAGMA journal_mode=DELETE")
        db.execute("CREATE TABLE frames (seq INTEGER PRIMARY KEY, content BLOB NOT NULL)")
        with db:
            db.executemany("INSERT INTO frames VALUES (?,?)", enumerate(frames))
    finally:
        db.close()
    db = sqlite3.connect(database)
    try:
        rows = db.execute("SELECT content FROM frames ORDER BY seq")
        stored = b"".join(row[0] for row in rows)
    finally:
        db.close()
    blob = flat.read_bytes()
    if stored != blob or b"".join(decode(blob)) != data:
        raise ValueError("Round trip mismatch")
    for invalid in (blob[:-1], blob[:8] + bytes([blob[8] ^ 1]) + blob[9:]):
        try:
            list(decode(invalid))
        except ValueError:
            continue
        raise ValueError("Failed to detect a damaged last frame or altered digest")
    return len(data), len(frames), len(blob), database.stat().st_size


def trial(data_sets):
    result = {"sqlite": sqlite3.sqlite_version, "zlib": zlib.ZLIB_RUNTIME_VERSION}
    for split in (False, True):
        sizes = []
        for data in data_sets:
            with tempfile.TemporaryDirectory() as tmp:
                sizes.append(compare(Path(tmp), data, split))
        totals = map(sum, zip(*sizes))
        result["command_boundaries" if split else "packed"] = dict(zip(
            ("original_bytes", "frame_count", "framed_bytes", "sqlite_bytes"), totals))
    return result


if __name__ == "__main__":
    if len(sys.argv) != 2 or os.geteuid() == 0 or sys.platform != "linux" or sys.version_info < (3, 9):
        raise SystemExit("Run unprivileged on Linux with Python 3.9+ and a frozen checkout path")
    baseline = runpy.run_path(str(Path(__file__).with_name("measure.py")))
    root = Path(sys.argv[1]).resolve()
    baseline["check_runtime"](root)
    with tempfile.TemporaryDirectory() as tmp:
        inputs = [baseline["run"](root, Path(tmp), i, scenario)[1]
                  for i, scenario in enumerate(baseline["SCENARIOS"])]
    print(json.dumps(trial(inputs), indent=2))
