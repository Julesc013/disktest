"""Linux file-only experiment. No supplied paths, target devices or live firmware."""
from contextlib import ExitStack
from dataclasses import replace
import json
import multiprocessing as mp
from multiprocessing.connection import wait
from pathlib import Path
import resource
import sys
from tempfile import TemporaryDirectory
from time import monotonic, monotonic_ns, process_time
from unittest.mock import patch

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from rc14.binding import guard
from rc14.console import panel
from rc14.controls import Command, ControlRequest
from rc14.disposable import disposable_file
from rc14.evidence import JournalUncertain, new_journal, replay
from rc14.file_provider import FileWorker
from rc14.intake import Intake
from rc14.layout import inspect
from rc14.model import LayoutObservation
from rc14.topology import Block, Topology
from rc14.checks.bench import GOOD, ORDER, RULES, HDD
from rc14.checks.test_guarded_dispatch import scope
from rc14.checks.test_file_workloads import report


def counters(name):
    lines = Path("/proc/self", name).read_text().splitlines()
    return {key: int(text.split()[0]) for key, sep, text in (row.partition(":") for row in lines)
            if sep and text.split() and text.split()[0].isdecimal()}


def _run(index, directory, start, held, release, out):
    t0, cpu0 = monotonic(), process_time()
    before = counters("io")
    unit = 4096 if index % 2 else 512
    target = replace(HDD, identity="fixture-%d" % index, logical=unit, blocks=9)
    number = (100, index)
    backing = (101, 0)
    graph = Topology((Block(number, 1, target.identity, True), Block(backing, 1, "store", True)), (), (), True)
    with ExitStack() as cleanup:
        storage = cleanup.enter_context(disposable_file(unit * 9))
        storage.write(0, b"z"*(unit*9))
        opened = replace(scope(), target=target, handle=storage, graph=graph,
                         device=number, namespace="lun-%d" % index, backing=(backing,))
        binding = cleanup.enter_context(guard(directory, lambda: opened))
        try:
            with guard(directory, lambda: opened):
                raise AssertionError("second owner acquired the active target")
        except BlockingIOError:
            pass
        root = cleanup.enter_context(TemporaryDirectory())
        store = cleanup.enter_context(new_journal(root, limit=8192, segments=16))
        session_id = (1+index).to_bytes(16, "big").hex()
        mode = "verify" if index % 2 else "write"
        intake = Intake(RULES, allow_writes=True, journal=store, binding=binding,
                        session_id=session_id, long_step=mode)
        intake.answer(target)
        intake.answer(GOOD, layout=LayoutObservation(target, inspect(storage, unit).state))
        for value in (ORDER.number, ORDER.brand, "none", "approve"):
            intake.answer(value)
        s = intake.session
        worker = FileWorker(s, storage)
        setup = monotonic()-t0
        start.wait(timeout=45)
        if index and not held.wait(45):
            raise TimeoutError("leader never acquired a running ticket")
        seconds_waited = control_us = 0
        replaced = False
        for _ in range(40):
            action = s.choose(0)
            if action.method == "review":
                break
            limit = min(2, action.span[1]-action.span[0]) if action.method == s.plan.surface else None
            ticket = s.launch(action, target, 0, limit=limit)
            if action.method == "write":
                then = monotonic_ns()
                for value in (Command.INTERRUPT, Command.RESUME):
                    request = ControlRequest(s.control_revision, ticket.sequence, value)
                    if not s.control(request):
                        raise AssertionError("current operator request refused")
                    transition = s.observe_paused if value is Command.INTERRUPT else s.observe_resumed
                    if not transition(ticket, s.actor_revision):
                        raise AssertionError("actor state did not settle")
                    panel(s, 0, width=56)
                control_us = (monotonic_ns()-then)//1000
            reply = report(s, worker, ticket)
            if not index and action.method == "write":
                then = monotonic()
                held.set()
                if not release.wait(60):
                    raise TimeoutError("controller did not release the delayed receipt")
                seconds_waited = monotonic()-then
                if s.active is not ticket or s.choose(0).method != "settle":
                    raise AssertionError("session silently released its ticket")
            if index == 1 and action.method == "write":
                try:
                    with patch("os.fsync", side_effect=OSError("fixture settlement failure")):
                        s.settle(ticket, reply, 0)
                except JournalUncertain:
                    prefix = replay(root, s.journal_witness)
                    root = cleanup.enter_context(TemporaryDirectory())
                    replacement = cleanup.enter_context(new_journal(root, limit=8192, segments=16))
                    s.recover_journal(replacement, prefix.synced, target, 0)
                    replaced = True
                else:
                    raise AssertionError("injected storage failure missed")
            else:
                s.settle(ticket, reply, 0)
        snapshot = replay(root, s.journal_witness, collect=False)
        data = storage.path.read_bytes()
        expected = worker.pattern.matches(0, data) if mode == "verify" else data == bytes(unit*9)
        if (not expected or snapshot.problem or not snapshot.verified
                or snapshot.history.review.decision != s.decision() or s.decision().grade != "PASS"
                or snapshot.history.principal_bytes != len(data) or s.attempts["write"] != 1
                or replaced != (index == 1)):
            raise AssertionError("wrong bytes, duplicate submission or unsupported review")
        after = counters("io")
        result = dict(index=index, unit=unit, grade=s.decision().grade, duplicate_excluded=True,
                      principal_bytes=snapshot.history.principal_bytes, sample_submissions=s.attempts["write"],
                      store_replaced=replaced, launches=s.sequence, journal_bytes=s.journal_witness.end,
                      pss_kib=counters("smaps_rollup")["Pss"], rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                      control_us=control_us, setup_s=setup, held_s=seconds_waited, wall_s=monotonic()-t0,
                      cpu_s=process_time()-cpu0, write_bytes=after["write_bytes"]-before["write_bytes"],
                      wchar=after["wchar"]-before["wchar"])
    out.send(result)
    out.close()


def batch(width, reverse):
    if type(width) is not int or not 1 <= width <= 16:
        raise ValueError("expected one through sixteen file sessions")
    context = mp.get_context("spawn")
    start = context.Barrier(width)
    held, release = context.Event(), context.Event()
    began = monotonic()
    workers, readers, rows = [], [], []
    with TemporaryDirectory() as root:
        try:
            for index in (reversed(range(width)) if reverse else range(width)):
                reader, writer = context.Pipe(duplex=False)
                child = context.Process(target=_run, args=(index, root, start, held, release, writer))
                child.start()
                writer.close()
                workers.append(child)
                readers.append(reader)
            if not held.wait(50):
                raise TimeoutError("start barrier")
            while readers:
                if len(readers) == 1:
                    release.set()
                ready = wait(readers, 50)
                if not ready:
                    raise TimeoutError("no independent session made progress")
                for endpoint in ready:
                    row = endpoint.recv()
                    if row["index"] == 0 and len(rows) < width-1:
                        raise AssertionError("delayed receipt escaped early")
                    rows.append(row)
                    readers.remove(endpoint)
                    endpoint.close()
            for child in workers:
                child.join(15)
                if child.exitcode != 0:
                    raise RuntimeError("child did not exit successfully")
        finally:
            release.set()
            for child in workers:
                if child.is_alive():
                    child.terminate()
                child.join(5)
            for endpoint in readers:
                endpoint.close()
    return dict(width=width, reverse=reverse, order=[r["index"] for r in rows],
                wall_s=monotonic()-began, sessions=rows)


if __name__ == "__main__":
    print(json.dumps([batch(n, order) for n in (1, 8, 12, 16) for order in (False, True)], indent=2))
