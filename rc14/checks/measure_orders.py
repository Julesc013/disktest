"""A20/A23/A28. Independent CLI report checks across simultaneous orders."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Barrier
from time import monotonic

SCRIPT = str(Path(__file__).with_name("rehearse.py").resolve())
ORDERS = (("hdd", "verify"), ("hpe-ssd", "read"), ("hdd", "write"), ("hdd", "smart"),
          ("hdd", "read"), ("hpe-ssd", "auto"), ("hdd", "auto"), ("hpe-ssd", "verify"))


def check(fixture, mode, code, raw):
    """Verify order-specific invariants without calling the engine or renderer."""
    if (fixture, mode) not in ORDERS:
        raise ValueError("unknown trial")
    if (fixture, mode) == ("hpe-ssd", "verify"):
        if code != 4 or raw != b"STOP  Principal SSD write exceeds the approved full-write scope\n":
            raise ValueError("conflicting order did not stop at admission")
        return {"result":"STOP", "bytes":len(raw)}
    body, sep, digest = raw.rpartition(b"Report SHA-256  ")
    if code or not sep or digest != sha256(body).hexdigest().encode()+b"\n":
        raise ValueError("report not complete")
    lines = body.decode().splitlines()
    ids = [row.split()[1] for row in lines if row.startswith("Session  ")]
    if len(ids) != 1 or not re.fullmatch("[a-f0-9]{32}", ids[0]):
        raise ValueError("missing or mixed session identity")
    ssd = fixture == "hpe-ssd"
    blocks = 128 if ssd else 32
    method = ("read" if ssd or mode == "read" else "pattern" if mode == "verify" else
              None if mode == "smart" else "zero")
    principal = blocks*512 if method in ("zero", "pattern") else 0
    transfer = blocks*512*(2 if method == "pattern" else int(method is not None))
    required = ["Long step  %s  Principal transfer  %d bytes" % (mode, transfer), "Approved  revision 1",
                "baseline  ok", "write [0, 1)  ok", "flush [0, 1)  ok", "compare [0, 1)  ok",
                "verify  blank", "post  ok", "exit  ok",
                "Written principal  %d bytes  Initial sweep  %d bytes" % (principal, principal),
                "Charged samples  512 bytes  Charged retries  0 bytes",
                "Observed scratch metadata  %d bytes" % (68608 if ssd else 0), "Result  PASS"]
    if ssd:
        required[3:3] = ["label  ok", "activity  ok", "health  ok", "path  ok", "read [0, 128)  ok", "clear  ok"]
        required.insert(required.index("verify  blank"), "wear  ok")
    if not method:
        required.insert(required.index("verify  blank"), "extended-self-test  passed")
    if principal:
        required.insert(required.index("verify  blank"), "flush [0, 32)  ok")
    if mode == "verify":
        required.insert(required.index("verify  blank"), "readback [0, 32)  ok")
    if any(lines.count(item) != 1 for item in required) or [r for r in lines if r in required] != required:
        raise ValueError("missing, reordered or duplicate order evidence")
    scans = []
    for index, row in enumerate(lines):
        match = re.fullmatch(r"(zero|pattern|read|readback) \[([0-9]+), ([0-9]+)\)  ok", row)
        if match:
            scans.append((index, match[1], int(match[2]), int(match[3])))
    cursor = 0
    for index, op, start, end in scans:
        if op == "readback":
            if mode != "verify" or (start, end) != (0, blocks):
                raise ValueError("unexpected comparison")
            continue
        if (op != method or start != cursor or not start < end <= blocks
                or index >= lines.index("verify  blank")
                or (principal and index >= lines.index("flush [0, 32)  ok"))):
            raise ValueError("principal range gap, overlap or invalid barrier")
        cursor = end
    if cursor != (blocks if method else 0):
        raise ValueError("missing surface")
    fingerprints = [r for r in lines if r.startswith("Acquisition SHA-256  ")]
    if (len(set(fingerprints)) < 2 or lines.index(fingerprints[-1]) < lines.index("post  ok")
            or any(r.startswith(("Still required", "Confirmed failures", "discard  ")) for r in lines)):
        raise ValueError("unsettled result or no fresh closing health")
    return {"result":"PASS", "session":ids[0], "bytes":len(raw), "transfer":transfer}


def batch(width, reverse):
    if type(width) is not int or not 1 <= width <= 16 or type(reverse) is not bool:
        raise ValueError("invalid trial")
    orders = [ORDERS[n % len(ORDERS)] for n in range(width)]
    if reverse:
        orders.reverse()
    ready = Barrier(width)
    with TemporaryDirectory() as folder:
        env = dict(os.environ, TMPDIR=folder)
        def execute(pair):
            fixture, mode = pair
            args = [sys.executable, "-IB", SCRIPT, "--fixture", fixture, "--scripted", mode, "--report"]
            ready.wait(timeout=20)
            with subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=folder, env=env) as proc:
                start = monotonic()
                try:
                    out, err = proc.communicate(timeout=60)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.communicate()
                    raise
                end = monotonic()
            if err:
                raise RuntimeError(err.decode(errors="replace")[:400])
            return dict(check(fixture, mode, proc.returncode, out), fixture=fixture, mode=mode, start=start, end=end)
        with ThreadPoolExecutor(max_workers=width) as pool:
            rows = list(pool.map(execute, orders))
        if list(Path(folder).iterdir()):
            raise ValueError("unreleased file or evidence directory")
    sessions = [r["session"] for r in rows if "session" in r]
    if len(sessions) != len(set(sessions)):
        raise ValueError("cross-session identity")
    first = min(r["start"] for r in rows)
    last = max(r["end"] for r in rows)
    peak = max(sum(r["start"] <= t < r["end"] for r in rows) for t in (r["start"] for r in rows))
    for row in rows:
        row["elapsed_s"] = row.pop("end") - row.pop("start")
    return dict(width=width, reverse=reverse, overlap=peak, elapsed_s=last-first, orders=rows)


if __name__ == "__main__":
    print(json.dumps([batch(n, reverse) for n in (1, 8, 12, 16) for reverse in (False, True)], indent=2))
