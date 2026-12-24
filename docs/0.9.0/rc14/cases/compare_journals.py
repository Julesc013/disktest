"""Compare two small sync-at-intent and sync-at-settlement storage references.

This fixture creates fresh temporary journals and uses no target device.
The SQLite control commits the same frame and checks the same historical
transition, costs and prefix digest. It is not an alternative product store.
"""
import json
import multiprocessing as mp
from dataclasses import replace
import hashlib
from pathlib import Path
import random
import sqlite3
import statistics
import sys
from tempfile import TemporaryDirectory
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[4]/"source"))

from disktest.evidence import EVIDENCE_NAME, PrefixWitness, _frame, _FRAME, _History, _record, new_journal, replay
from disktest.records import Intent, Preview, Resolution, Review, Settlement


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


def _store(folder, method, rows):
    if method == "append":
        with new_journal(folder) as store:
            put = {Preview: store.preview, Review: store.review, Intent: store.intent,
                   Settlement: store.settlement, Resolution: store.resolution}
            for row in rows:
                yield put[type(row)](row)
        return
    if method != "sqlite":
        raise ValueError("unknown reference backend")
    path = folder / "w14.sqlite"
    con = sqlite3.connect(path)
    history, digest, offset = _History(), hashlib.sha256(), 0
    try:
        mode = con.execute("PRAGMA journal_mode=DELETE").fetchone()[0]
        con.execute("PRAGMA synchronous=EXTRA")
        if mode != "delete" or con.execute("PRAGMA synchronous").fetchone()[0] != 3:
            raise RuntimeError("missing requested durability mode")
        con.execute("CREATE TABLE receipt(seq INTEGER PRIMARY KEY, payload BLOB NOT NULL)")
        con.commit()
        for identifier, row in enumerate(rows, 1):
            accepted = history.accept(row)
            frame = _frame(identifier, row)
            con.execute("INSERT INTO receipt VALUES(?,?)", (identifier, frame))
            con.commit()
            history = accepted
            offset += len(frame)
            digest.update(frame)
            yield PrefixWitness(identifier, offset, digest.hexdigest())
    finally:
        con.close()


def _inspect(folder, method, witness):
    if method == "append":
        result = replay(folder, witness)
        return result.history, result.synced
    if witness is None:
        return None, ()
    con = sqlite3.connect((folder / "w14.sqlite").as_uri() + "?mode=ro", uri=True)
    try:
        history, digest, offset = _History(), hashlib.sha256(), 0
        records = []
        for seq, frame in con.execute("SELECT seq,payload FROM receipt ORDER BY seq"):
            if seq != len(records)+1 or type(frame) is not bytes:
                break
            try:
                row = _record(frame[_FRAME.size:])
                history = history.accept(row)
                if _frame(seq, row) != frame:
                    break
            except (ValueError, KeyError, TypeError, RecursionError):
                break
            records.append(row)
            digest.update(frame)
            offset += len(frame)
            if seq == witness.sequence:
                if witness == PrefixWitness(seq, offset, digest.hexdigest()):
                    return history, tuple(records)
                break
        return None, ()
    finally:
        con.close()


def write_store(folder, method, all_events):
    for tail in _store(folder, method, all_events):
        pass
    history, records = _inspect(folder, method, tail)
    if history is None or list(records) != all_events:
        raise AssertionError("missing or mismatched committed rows")
    return (folder / (EVIDENCE_NAME if method == "append" else "w14.sqlite")).stat().st_size


def challenge(method, folder):
    """Valid complete suffixes must never extend a caller's earlier witness."""
    first = Intent("trial", "f"*64, "sample", 1, 1, "write", (0, 512), 512)
    second = replace(first, ticket=2)
    rows = [first, Settlement(first, "unknown"), Resolution(first, "absent", None, "not-submitted"),
            second, Settlement(second, "unknown"), Resolution(second, "complete", second.span, "confirmed")]
    boundaries = list(_store(folder, method, rows))
    results = dict(trusted=[], charged=[], open=[], rejected=[])
    for tail in boundaries:
        history, prefix = _inspect(folder, method, tail)
        if history is None or list(prefix) != rows[:tail.sequence]:
            raise AssertionError("wrong verified history")
        results["trusted"].append(tail.sequence)
        results["charged"].append(history.sample_bytes)
        results["open"].append(history.outstanding or history.unresolved)
    def refuse(label, claim):
        if _inspect(folder, method, claim) != (None, ()):
            raise AssertionError("accepted " + label)
        results["rejected"].append(label)
    refuse("unwitnessed", None)
    for name in ("missing", "corrupt", "foreign"):
        with TemporaryDirectory(dir=folder) as temp:
            work = Path(temp)
            witnesses = list(_store(work, method, rows[:-1] if name == "missing" else rows))
            if name == "foreign":
                claim = replace(witnesses[-1], digest="0"*64)
            else:
                claim = boundaries[-1]
            if name == "corrupt":
                if method == "append":
                    path = work / EVIDENCE_NAME
                    damaged = bytearray(path.read_bytes())
                    damaged[-1] ^= 1
                    path.write_bytes(damaged)
                else:
                    con = sqlite3.connect(work / "w14.sqlite")
                    try:
                        con.execute("UPDATE receipt SET payload=zeroblob(length(payload)) WHERE seq=6")
                        con.commit()
                    finally:
                        con.close()
            if _inspect(work, method, claim) != (None, ()):
                raise AssertionError("accepted " + name)
            results["rejected"].append(name)
    return results


def job(method, number, parent, start, output):
    folder = parent / ("job-%d" % number)
    folder.mkdir(mode=0o700)
    payload = events(number)
    start.wait()
    before = measurement()
    began = time.monotonic()
    size = write_store(folder, method, payload)
    after = measurement()
    counts = {name: after[name] - value for name, value in before.items()}
    output.put(dict(size=size, elapsed=time.monotonic() - began, **counts))


def batch(method, width):
    with TemporaryDirectory(prefix="rc14-storage-") as tmp:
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
    outcomes = []
    for backend in ("append", "sqlite"):
        with TemporaryDirectory() as root:
            outcomes.append(challenge(backend, Path(root)))
    if outcomes[0] != outcomes[1]:
        raise AssertionError("backend evidence differs")
    order = [(mode, width) for mode in ("append", "sqlite") for width in (1, 8, 12, 16)] * 4
    random.Random(174).shuffle(order)
    rows = [batch(mode, width) for mode, width in order]
    info = {}
    for mode, width in sorted(set(order)):
        sample = [row for row in rows if row["method"] == mode and row["workers"] == width]
        info[f"{mode}-{width}"] = {name: statistics.median(row[name] for row in sample)
                                 for name in ("seconds","size","wchar","write_bytes","syscw")}
    print(json.dumps({"interpreter": sys.version.split()[0],
                      "paired_checks": outcomes[0], "linux_filesystem_observations": info, "rows": rows}, indent=2))
