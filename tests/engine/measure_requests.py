"""Observe the direct provider on new regular files. No device or path input.

Run once per fresh process to compare peak RSS. Synthetic SAS replies and
host inventory, real O_DIRECT calls. The independent file check is untimed.
"""
import argparse
from collections import Counter
import contextlib
import hashlib
import json
import os
import resource
import subprocess
import sys
import threading
import time
from unittest.mock import patch

from disktest.controls import Command
from disktest.evidence import replay
from disktest.execution import control
from disktest.inflight import Foreground
from disktest.simulation.direct_fixture import trial
from disktest.simulation.host_fixture import task
from .test_direct_order import prepare, run

MIB = 1 << 20
UNIT = 4096
METHODS = ("zero", "read", "pattern", "readback")


def _check_image(path, session, action, size):
    """Independent fixed-memory oracle for these one-pass fixtures."""
    sid = bytes.fromhex(session.session_id)
    generation = (1).to_bytes(8, "big")
    digest = hashlib.sha256(session.plan.target.identity.encode()).digest()
    seed = b"DiskTest/verify/v2\0" + sid + digest + generation + UNIT.to_bytes(4, "big")
    stamp = b"DiskTest-v2\0" + sid + generation
    with path.open("rb") as image:
        for block in range(size // UNIT):
            if action == "verify":
                want = hashlib.shake_256(seed + block.to_bytes(8, "big")).digest(UNIT)
                if block == 0:
                    want = want[:510] + bytes(2) + want[512:]
                elif block == 1:
                    want = stamp + want[len(stamp):]
            elif action == "read" and block == 0:
                want = b"\xa5" * UNIT
            else:
                want = bytes(UNIT)
            if image.read(UNIT) != want:
                raise AssertionError(("file content", block))
        if image.read(1):
            raise AssertionError("file grew")


def sample(mib, extra=0, action="write", request_mib=64):
    size = mib * MIB
    start = time.monotonic()
    with trial(unit=UNIT, blocks=size // UNIT, window=size, request_bytes=request_mib * MIB) as row:
        order, image, root, _, _, issued, _ = row
        for n in range(extra):
            task(image.parent / "proc", 1000 + n, image.parent / "ns")
        ui = prepare(order, action)
        transfer = order.transfer
        tickets = []
        active = None
        workers = set()
        pulses = 0

        def pulse(**kwargs):
            nonlocal pulses
            pulses += 1

        def wrap(name, original):
            def traced(*args, **kwargs):
                if active is None:
                    return original(*args, **kwargs)
                active[name] += 1
                if name == "fsync":
                    active["target_flush" if args[0] == order.owner.disk_fd else "off_target_flush"] += 1
                if name not in ("preadv", "pwritev"):
                    return original(*args, **kwargs)
                if args[0] != order.owner.disk_fd:
                    raise AssertionError("unexpected descriptor")
                workers.add(threading.get_ident())
                before = time.monotonic()
                n = original(*args, **kwargs)
                active["longest_s"] = max(active["longest_s"], time.monotonic() - before)
                active["calls"] += 1
                active["data_bytes"] += n
                active["max_call"] = max(active["max_call"], n)
                return n
            return traced

        @contextlib.contextmanager
        def timed(ticket, cancelled):
            nonlocal active
            with transfer(ticket, cancelled) as worker:
                if ticket.action.method not in METHODS:
                    yield worker
                    return
                active = Counter()
                t0, c0 = time.monotonic(), time.process_time()
                try:
                    yield worker
                finally:
                    tickets.append(dict(active, method=ticket.action.method,
                                        wall_s=time.monotonic()-t0, cpu_s=time.process_time()-c0))
                    active = None

        with contextlib.ExitStack() as stack:
            for obj, method in ((order.owner, "_inventory"), (order.owner, "check_dispatch"),
                                (order.owner, "require_idle"), (order.recorder, "verify"),
                                (os, "pwritev"), (os, "preadv"), (os, "fsync")):
                stack.enter_context(patch.object(obj, method, wrap(method, getattr(obj, method))))
            stack.enter_context(patch.object(order, "transfer", timed))
            stack.enter_context(patch.object(subprocess, "Popen", side_effect=AssertionError("child")))
            stack.enter_context(Foreground(pulse))
            session = run(order, ui)
        order_s = time.monotonic() - start
        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        if session.decision().grade != "PASS" or not session.decision().complete or not control(session, Command.EXIT):
            raise AssertionError(session.decision())
        history = replay(root, session.journal_witness).history
        if (history.principal_bytes != (0 if action == "read" else size)
                or sum(t["data_bytes"] for t in tickets) != size * (2 if action == "verify" else 1)):
            raise AssertionError("inconsistent transfer or replay")
        _check_image(image, session, action, size)
        return dict(request_mib=request_mib, mib=mib, extra_tasks=extra, workload=action,
                    principal_bytes=history.principal_bytes, order_s=order_s, peak_kib=peak,
                    tickets=tickets, threads=len(workers), pulses=pulses, sas_commands=len(issued))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--large", action="store_true",
                        help="include 1 GiB files and a 1 GiB distinct buffer per Read or Verify process")
    parser.add_argument("--repeat", type=int, default=1)
    parser.add_argument("--one", nargs=3, metavar=("WORKLOAD", "MIB", "REQUEST_MIB"))
    args = parser.parse_args()
    if args.one:
        action, size, request = args.one
        print(json.dumps(sample(int(size), action=action, request_mib=int(request))))
        return
    matrix = [(64, (1, 8, 16, 32, 64))]
    if args.large:
        matrix.append((1024, (8, 16, 32, 64, 128, 256, 512, 1024)))
    for rep in range(args.repeat):
        for size, requests in matrix:
            for action in ("write", "read", "verify"):
                for request in requests[rep % len(requests):] + requests[:rep % len(requests)]:
                    cmd = [sys.executable, "-B", "-m", __spec__.name, "--one", action, str(size), str(request)]
                    row = json.loads(subprocess.check_output(cmd))
                    print(json.dumps(dict(rep=rep+1, **row)), flush=True)


if __name__ == "__main__":
    main()
