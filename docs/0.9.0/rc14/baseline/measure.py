"""Offline measurement of the frozen, synthetic RC13 command only. No target input."""
import collections
import concurrent.futures
import gzip
import hashlib
import json
import os
from pathlib import Path
import platform
import statistics
import subprocess
import sys
import tempfile
import time
import zlib

FROZEN = "f57a36cc15bc15c604267685e5ee5c15dfbd0603"
RUNTIME = "f6ca21b31de9905a65ad7ba48b4f3beedeb300a19d86a3424751474ce7994462"
SCENARIOS = ("sas-hdd", "hpe-hdd", "hpe-ssd", "sata-ssd") * 2


def check_runtime(root):
    paths = [root / "run.py", *sorted((root / "source/disktest").rglob("*.py"))]
    files = {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
             for p in paths}
    binding = json.dumps({"schema": 1, "files": files}, sort_keys=True, separators=(",", ":"))
    if hashlib.sha256(binding.encode()).hexdigest() != RUNTIME:
        raise ValueError("Supply a trusted checkout of " + FROZEN)


def run(root, base, index, scenario):
    folder = base / str(index)
    folder.mkdir(mode=0o700)
    state = folder / "state"
    args = [sys.executable, "-I", "-S", "-B", str(root / "run.py"), "--simulate", scenario,
            "--yes", "--job-checked", "--allow-destructive", "--no-log", "--accept-optional-smart-gap",
            "--output", "normal", "--color", "never", "--progress", "plain"]
    env = dict(os.environ, XDG_STATE_HOME=str(state), LC_ALL="C.UTF-8")
    start = time.monotonic()
    screen = folder / "screen"
    with screen.open("wb") as out:
        child = subprocess.Popen(args, cwd=folder, env=env, stdout=out, stderr=subprocess.STDOUT)
        _, status, usage = os.wait4(child.pid, 0)
        child.returncode = os.waitstatus_to_exitcode(status)
    elapsed = time.monotonic() - start
    text = screen.read_text(encoding="utf-8")
    if child.returncode or "PASS" not in text or "SIMULATION" not in text:
        raise ValueError("Unexpected synthetic result in " + scenario)
    log, = state.glob("disktest/logs/session-*.jsonl")
    raw = log.read_bytes()
    return dict(case=index, sim=scenario, exit=child.returncode, seconds=round(elapsed, 3),
                cpu_seconds=round(usage.ru_stime + usage.ru_utime, 3), maxrss_kib=usage.ru_maxrss,
                debug_bytes=len(raw), state_bytes=sum(p.stat().st_size for p in state.rglob("*") if p.is_file()),
                private_debug_sha256=hashlib.sha256(raw).hexdigest()), raw


def blocks(raw, counter):
    block = bytearray()
    for line in raw.splitlines(keepends=True):
        if len(line) > 65536:
            raise ValueError("A complete record exceeds the experiment frame size")
        if len(block) + len(line) > 65536:
            yield bytes(block)
            block.clear()
        block.extend(line)
        counter[json.loads(line)["kind"]] += len(line)
    if block:
        yield bytes(block)


def measure(root):
    check_runtime(root)
    start = time.monotonic()
    with tempfile.TemporaryDirectory() as tmp, concurrent.futures.ThreadPoolExecutor(8) as pool:
        jobs = [pool.submit(run, root, Path(tmp), i, scenario) for i, scenario in enumerate(SCENARIOS)]
        results = [job.result() for job in jobs]
    elapsed = time.monotonic() - start
    counts = collections.Counter()
    chunks = []
    for sample, raw in results:
        events = collections.Counter()
        frames = list(blocks(raw, events))
        packed = [zlib.compress(frame, 1) for frame in frames]
        whole = gzip.compress(raw, compresslevel=1, mtime=0)
        if gzip.decompress(whole) != raw or b"".join(map(zlib.decompress, packed)) != raw:
            raise ValueError("Compression round trip failed")
        counts.update(events)
        chunks.extend(frames)
        sample.update(kinds=dict(events.most_common(5)), lines=len(raw.splitlines()),
                      zlib1_blocks=len(frames), zlib1_bytes=sum(map(len, packed)), gzip1_bytes=len(whole))
    times = []
    for _ in range(11):
        start_ns = time.process_time_ns()
        packed = [zlib.compress(frame, 1) for frame in chunks]
        times.append(round((time.process_time_ns() - start_ns) / 1e6, 3))
    if any(zlib.decompress(c) != b for c, b in zip(packed, chunks)):
        raise ValueError("Timed run changed a record")
    return dict(source_commit=FROZEN, python=platform.python_version(), zlib_runtime=zlib.ZLIB_RUNTIME_VERSION,
                seconds=round(elapsed, 3), samples=[s for s, _ in results], event_bytes=dict(counts.most_common()),
                compression_cpu_ms=times[1:], median_ms=statistics.median(times[1:]),
                scope="Simulated jobs only. Compression timing excludes filesystem, framing and database costs.")


if __name__ == "__main__":
    if len(sys.argv) != 2 or os.geteuid() == 0 or sys.platform != "linux" or sys.version_info < (3, 9):
        raise SystemExit("Run unprivileged on Linux with Python 3.9+ and one frozen checkout path")
    print(json.dumps(measure(Path(sys.argv[1]).resolve()), indent=2))
