"""Linux experiment A19/A23/A28/A29. Private ordinary files only, no target arguments."""
import fcntl
import hashlib
import json
import multiprocessing
import os
from pathlib import Path
import platform
import resource
import struct
import sys
import tempfile
import time

BLOCK = 4096
COUNT = 256
BASE = 2 ** 32 - 3  # synthetic logical address, never a real file offset
TIMEOUT = 45  # a harness watchdog, never a product deadline


def check(ok, why):
    if not ok:
        raise AssertionError(why)


def generate(slot, first, stop):
    return b"".join(hashlib.shake_128(struct.pack(">IIQ", slot, 7, BASE + i)).digest(BLOCK)
                    for i in range(first, stop))


def matches(data, slot, version=7):
    if len(data) != COUNT * BLOCK:
        return False
    prefix = slot.to_bytes(4, "big") + version.to_bytes(4, "big")
    for i in range(COUNT):
        expected = hashlib.shake_128(prefix + (BASE + i).to_bytes(8, "big")).digest(BLOCK)
        if data[i * BLOCK:(i + 1) * BLOCK] != expected:
            return False
    return True


def write_bytes(f, payload):
    check(f.write(payload) == len(payload), "short write")
    os.fsync(f.fileno())


def worker(root, slot, barrier, release, receipts):
    path = root / str(slot)
    with path.open("xb", buffering=0) as f:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        write_bytes(f, generate(slot, 0, COUNT // 2))
        barrier.wait(TIMEOUT)
        if slot == 0:
            check(release.wait(TIMEOUT), "siblings did not finish")
        write_bytes(f, generate(slot, COUNT // 2, COUNT))
    data = path.read_bytes()
    check(matches(data, slot), "wrong bytes")
    check(not matches(data[BLOCK:2*BLOCK] + data[:BLOCK] + data[2*BLOCK:], slot), "swap missed")
    check(not matches(data, slot, 6), "stale pass missed")
    check(not matches(data[:-1], slot), "short block missed")
    use = resource.getrusage(resource.RUSAGE_SELF)
    receipts.put((slot, round(use.ru_utime + use.ru_stime, 5), use.ru_maxrss))


def finish(processes):
    for proc in processes:
        proc.join(2)
        if proc.is_alive():
            proc.terminate()
            proc.join(2)
        if proc.is_alive():
            proc.kill()
            proc.join(2)
        check(not proc.is_alive(), "unsettled test child")


def run(context, count, reverse):
    start = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="rc14-workers-") as directory:
        root = Path(directory)
        barrier, release, receipts = context.Barrier(count + 1), context.Event(), context.Queue()
        jobs, results = [], []
        try:
            for slot in (reversed(range(count)) if reverse else range(count)):
                proc = context.Process(target=worker, args=(root, slot, barrier, release, receipts))
                proc.start()
                jobs.append(proc)
            barrier.wait(TIMEOUT)
            os.link(root / "0", root / "alias")
            with (root / "alias").open("rb") as alias:
                try:
                    fcntl.flock(alias, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    pass
                else:
                    raise AssertionError("duplicate writer admitted on the same inode")
            results = [receipts.get(timeout=TIMEOUT) for _ in range(count - 1)]
            check(sorted(r[0] for r in results) == list(range(1, count)), "unexpected completion")
            check((root / "0").stat().st_size == COUNT * BLOCK // 2, "stalled job changed")
            release.set()
            results.append(receipts.get(timeout=TIMEOUT))
            check(results[-1][0] == 0, "missing last job")
        finally:
            release.set()
            finish(jobs)
            receipts.close()
            receipts.join_thread()
        check(all(job.exitcode == 0 for job in jobs), "child exit")
        for slot in range(count):
            check(matches((root / str(slot)).read_bytes(), slot), "independent parent check")
        with (root / "alias").open("rb") as alias:
            fcntl.flock(alias, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return dict(workers=count, reverse=reverse, before_release=len(results)-1,
                    bytes_rechecked=BLOCK*COUNT*count, rejected_corruptions=3*count,
                    elapsed_s=round(time.monotonic()-start, 5),
                    child_cpu_s=round(sum(r[1] for r in results), 5),
                    largest_child_rss_kib=max(r[2] for r in results))


def interrupt(root, step):
    with (root / "intent").open("xb", buffering=0) as f:
        write_bytes(f, b"write fake target\n")
    if step == 0:
        os._exit(71)
    with (root / "target").open("xb", buffering=0) as f:
        write_bytes(f, b"x")
    if step == 1:
        os._exit(72)
    with (root / "receipt").open("xb", buffering=0) as f:
        write_bytes(f, b"observed x\n")


def cut(context, step):
    with tempfile.TemporaryDirectory(prefix="rc14-cut-") as directory:
        root = Path(directory)
        child = context.Process(target=interrupt, args=(root, step))
        child.start()
        child.join(TIMEOUT)
        finish([child])
        check(child.exitcode == (71, 72, 0)[step], "unexpected exit")
        facts = sorted(p.name for p in root.iterdir())
        check(facts == (["intent"], ["intent", "target"], ["intent", "receipt", "target"])[step],
              "unexpected evidence")
        return facts


if __name__ == "__main__":
    if len(sys.argv) != 1 or sys.platform != "linux" or os.geteuid() == 0:
        raise SystemExit("Use an ordinary account on Linux, without arguments.")
    ctx = multiprocessing.get_context("spawn")
    print(json.dumps(dict(python=platform.python_version(), scope="disposable ordinary files",
                          order_tests=[run(ctx, count, reverse) for count in (1, 8, 12, 16)
                                       for reverse in (False, True)],
                          exit_tests=[cut(ctx, step) for step in range(3)]), indent=2))
