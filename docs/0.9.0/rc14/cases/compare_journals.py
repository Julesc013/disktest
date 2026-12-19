"""Compare two small sync-at-intent and sync-at-settlement storage references.

This fixture creates fresh temporary journals and uses no target device. The
SQLite control uses individual commits and equality replay. It does not yet
implement all append framing, prefix validation and interruption behaviour.
"""
import json
import multiprocessing as mp
from dataclasses import asdict
from pathlib import Path
import random
import sqlite3
import statistics
import sys
from tempfile import TemporaryDirectory
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))

from rc14.evidence import EVIDENCE_NAME, new_journal, replay
from rc14.records import Intent, Settlement


def encoded(item):
    return json.dumps(asdict(item), sort_keys=True, separators=(",", ":")).encode()


def events(job):
    body = []
    for cycle in range(24):
        span = cycle * 8192, (cycle + 1) * 8192
        intent = Intent("session-%d" % job, "0" * 64, "fictional-device-%d" % job,
                        1, cycle + 1, "zero", span)
        body.extend((intent, Settlement(intent, "complete", span)))
    return body


def measurement():
    result = {}
    for line in Path("/proc/self/io").read_text().splitlines():
        name, value = line.split(":", 1)
        if name in {"wchar","write_bytes","syscw"}:
            result[name] = int(value)
    return result


def write_append(folder, all_events):
    with new_journal(folder) as store:
        for row in all_events:
            tail = store.intent(row) if type(row) is Intent else store.settlement(row)
    records = replay(folder, tail)
    assert records.verified and list(records.synced) == all_events
    return (folder / EVIDENCE_NAME).stat().st_size


def write_sqlite(folder, all_events):
    path = folder / "w14.sqlite"
    con = sqlite3.connect(path)
    try:
        assert con.execute("PRAGMA journal_mode=DELETE").fetchone()[0] == "delete"
        con.execute("PRAGMA synchronous=EXTRA")
        assert con.execute("PRAGMA synchronous").fetchone()[0] == 3
        con.execute("CREATE TABLE receipt(seq INTEGER PRIMARY KEY, payload BLOB NOT NULL)")
        con.commit()
        for identifier, row in enumerate(all_events, 1):
            con.execute("INSERT INTO receipt VALUES(?,?)", (identifier, encoded(row)))
            con.commit()
    finally:
        con.close()
    # Compare every replayed payload against independent event identities.
    con = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)
    try:
        assert list(con.execute("SELECT payload FROM receipt ORDER BY seq")) == [(encoded(row),) for row in all_events]
    finally:
        con.close()
    return path.stat().st_size


def job(method, number, parent, start, output):
    folder = parent / ("job-%d" % number)
    folder.mkdir(mode=0o700)
    payload = events(number)
    start.wait()
    before = measurement()
    began = time.monotonic()
    write = write_append if method == "append" else write_sqlite
    size = write(folder, payload)
    after = measurement()
    counts = {name: after[name] - value for name, value in before.items()}
    output.put(dict(size=size, elapsed=time.monotonic() - began, **counts))


def batch(method, width):
    with TemporaryDirectory(prefix="asimov-storage-") as tmp:
        start = mp.Barrier(width + 1, timeout=15)
        output = mp.Queue()
        jobs = [mp.Process(target=job, args=(method, number, Path(tmp), start, output))
                for number in range(width)]
        begin = time.monotonic()
        for process in jobs:
            process.start()
        try:
            start.wait()
            rows = [output.get(timeout=15) for _ in jobs]
            for process in jobs:
                process.join(timeout=10)
                assert process.exitcode == 0
            totals = {field: sum(row[field] for row in rows)
                      for field in ("size", "wchar", "write_bytes", "syscw")}
            return dict(method=method, workers=width, seconds=time.monotonic() - begin,
                        records=width * 48, largest_job_seconds=max(row["elapsed"] for row in rows), **totals)
        finally:
            for process in jobs:
                if process.is_alive():
                    process.terminate()
                process.join(timeout=3)
            output.close()


if __name__ == "__main__":
    order = [(mode, width) for mode in ("append", "sqlite") for width in (1, 8, 12, 16)] * 4
    random.Random(174).shuffle(order)
    rows = [batch(mode, width) for mode, width in order]
    info = {}
    for mode, width in sorted(set(order)):
        sample = [row for row in rows if row["method"] == mode and row["workers"] == width]
        info[f"{mode}-{width}"] = {name: statistics.median(row[name] for row in sample)
                                 for name in ("seconds","size","wchar","write_bytes","syscw")}
    print(json.dumps({"interpreter": sys.version.split()[0],
                      "linux_filesystem_observations": info, "rows": rows}, indent=2))
