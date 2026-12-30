"""W14-01/03. Count the probes on a private file. Time only software work."""
import io
import json
from pathlib import Path
from statistics import median
import sys
from tempfile import TemporaryDirectory
from time import monotonic
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from tests.engine.test_workshop_journey import journey
from disktest.command import Commands
from disktest.output import Output


REPEATS = 7
check = unittest.TestCase()


def order(root, size, case, expected):
    job, calls = journey(root, size, case, mounted=True)
    check.assertEqual(job.code, 0, job.text)
    check.assertEqual(job.selections, ["fictional"])
    check.assertEqual(job.preparations, 1)
    check.assertEqual(job.phases, ["initial", "final"])
    check.assertEqual(len(calls), expected)
    events = list(map(json.loads, job.debug[0].splitlines()))
    final, = [row for row in events if row["kind"] == "order-outcome"]
    check.assertTrue(final["complete"] and final["sample_verified"])
    return (final["monotonic_ns"] - events[0]["monotonic_ns"]) / 1_000_000


def closed_pipes(root, status):
    # Both pipes can close before the child exits. Its status is still required.
    log = Output(root, io.StringIO())
    try:
        script = ("import os,time; os.close(1); os.close(2); time.sleep(0.02); "
                  f"raise SystemExit({status})")
        before = monotonic()
        reply = Commands(log).run([sys.executable, "-IBS", "-c", script], timeout=3)
        elapsed = monotonic() - before
        check.assertEqual(reply.code, status)
        check.assertFalse(reply.timed_out)
        return elapsed * 1000
    finally:
        log.close()


def measure(name, function, *args):
    times = []
    for _ in range(REPEATS):
        with TemporaryDirectory() as directory:
            times.append(function(Path(directory), *args))
    print(f"{name:<40}{min(times):8.2f} {median(times):8.2f} {max(times):8.2f}")


if __name__ == "__main__":
    print(f"Disposable files, {REPEATS} repeats per case. Times in ms.")
    print(f"{'Case':<40}{'min':>8} {'median':>8} {'max':>8}")
    for medium, transport, calls in (("HDD", "sas", 2), ("SSD", "sas", 4), ("SSD", "sata", 2)):
        case = ("disk" if medium == "HDD" else "ssd", "sas-hba", transport, medium)
        for population in (1, 11, 24):
            label = f"{transport} {medium} {population:2} entries, {calls} SMART requests"
            measure(label, order, population, case, calls)
    for status in (0, 5):
        measure(f"Close both pipes then exit {status}", closed_pipes, status)
