"""B13. Separate CLI processes rendezvous immediately before real dd on private files."""
from concurrent.futures import ProcessPoolExecutor
import multiprocessing
from pathlib import Path
import sys
from time import monotonic
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from tests.engine.bench import Bench, CASES, LENGTH
from disktest import media


def ready(barrier):
    global starting_line
    starting_line = barrier


def run_order(index):
    cases = CASES["transport_cases"]
    case = cases[index % len(cases)]
    native = media.transfer
    arrivals = []
    check = unittest.TestCase()

    def transfer(*args):
        arrivals.append(monotonic())
        starting_line.wait(timeout=45)
        return native(*args)

    with patch.object(media, "transfer", transfer):
        work = Bench(case).run(["--device", "fictional"])
    finished = monotonic()
    check.assertEqual(len(arrivals), 1)
    check.assertEqual(work.code, 0, work.text)
    check.assertEqual(work.phases, ["initial", "final"])
    check.assertEqual(work.logs, [work.text])
    check.assertIn("Order        Complete", work.text)
    check.assertEqual(len(work.after), LENGTH)
    if case[-1] == "SSD":
        start = LENGTH // 2 // 512 * 512
        end = start + 65536
        check.assertEqual(work.before[:start], work.after[:start])
        check.assertEqual(work.before[end:], work.after[end:])
        check.assertNotEqual(work.before[start:end], work.after[start:end])
    else:
        check.assertEqual(work.after, bytes(LENGTH))
    return arrivals[0], finished


def probe(count):
    context = multiprocessing.get_context("spawn")
    barrier = context.Barrier(count)
    start = monotonic()
    with ProcessPoolExecutor(max_workers=count, mp_context=context,
                             initializer=ready, initargs=(barrier,)) as pool:
        events = list(pool.map(run_order, range(count)))
    if max(t for t, _ in events) > min(t for _, t in events):
        raise AssertionError("A peer finished before the last arrival")
    label = "process" if count == 1 else "processes"
    print(f"{count} {label}, {count * LENGTH:,} long bytes, {monotonic() - start:.2f} s. "
          "All arrived before first completion. Bytes and transcripts agree.")


if __name__ == "__main__":
    for size in (1, 8, 11, 16):
        probe(size)
