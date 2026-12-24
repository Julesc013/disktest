"""Linux file-only experiment. No supplied paths, target devices or live firmware."""
import argparse
from contextlib import ExitStack, nullcontext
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
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]/"source"))

from disktest.binding import guard
from disktest.console import panel
from disktest.controls import Command, ControlRequest
from disktest.disposable import disposable_file
from disktest.evidence import JournalUncertain, new_journal, replay
from disktest.file_provider import FileWorker
from disktest.intake import Intake
from disktest.layout import inspect
from disktest.model import LayoutObservation
from disktest.supervision import supervised_write
from disktest.topology import Block, Topology
from tests.engine.bench import GOOD, ORDER, RULES, HDD
from tests.engine.test_guarded_dispatch import scope
from tests.engine.test_file_workloads import report


def counters(name, pid="self"):
    lines = Path("/proc", str(pid), name).read_text().splitlines()
    return {key: int(text.split()[0]) for key, sep, text in (row.partition(":") for row in lines)
            if sep and text.split() and text.split()[0].isdecimal()}


def _run(index, directory, start, held, release, out, supervised):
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
        seconds_waited = control_us = helpers = reaped = helper_time = 0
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
            delay = not index and action.method == "write"
            fail = index == 1 and action.method == "write"
            use_helper = supervised and action.method in ("write", "pattern", "zero")
            helper = supervised_write(s, ticket, storage, hold=delay) if use_helper else nullcontext()
            began = monotonic()
            with helper as job:
                if use_helper:
                    helpers += 1
                else:
                    reply = report(s, worker, ticket)
                if delay:
                    if use_helper:
                        while not job.leader_exited:
                            if job.uncertain or job.settled or monotonic()-began > 45:
                                raise RuntimeError("missing delayed descendant")
                            job.poll(0, timeout=0.05)
                    then = monotonic()
                    held.set()
                    if not release.wait(60):
                        raise TimeoutError("controller did not release the delayed receipt")
                    seconds_waited = monotonic()-then
                    if s.active is not ticket or s.choose(0).method != "settle":
                        raise AssertionError("session silently released its ticket")
                    if use_helper:
                        job.release()
                fault = patch("os.fsync", side_effect=OSError("fixture settlement failure")) if fail else nullcontext()
                try:
                    with fault:
                        if use_helper:
                            while not job.settled:
                                if job.uncertain or monotonic()-began-seconds_waited > 45:
                                    raise RuntimeError("missing supervised transfer receipt")
                                job.poll(0, timeout=0.05)
                        else:
                            s.settle(ticket, reply, 0)
                except JournalUncertain:
                    if not fail:
                        raise
                    prefix = replay(root, s.journal_witness)
                    root = cleanup.enter_context(TemporaryDirectory())
                    replacement = cleanup.enter_context(new_journal(root, limit=8192, segments=16))
                    s.recover_journal(replacement, prefix.synced, target, 0)
                    replaced = True
                else:
                    if fail:
                        raise AssertionError("injected storage failure missed")
                if use_helper:
                    reaped += job.reaped
                    helper_time += monotonic()-began
        if supervised and (helpers != 6 or reaped != 6 + (index == 0)):
            raise AssertionError("wrong helper or child count")
        snapshot = replay(root, s.journal_witness, collect=False)
        data = storage.path.read_bytes()
        expected = worker.pattern.matches(0, data) if mode == "verify" else data == bytes(unit*9)
        if (not expected or snapshot.problem or not snapshot.verified
                or snapshot.history.review.decision != s.decision() or s.decision().grade != "PASS"
                or snapshot.history.principal_bytes != len(data) or s.attempts["write"] != 1
                or replaced != (index == 1)):
            raise AssertionError("wrong bytes, duplicate submission or unsupported review")
        after = counters("io")
        children = resource.getrusage(resource.RUSAGE_CHILDREN)
        result = dict(helpers=helpers, reaped=reaped, helper_wall_s=helper_time,
                      children_cpu_s=children.ru_utime+children.ru_stime, children_peak_kib=children.ru_maxrss,
                      index=index, unit=unit, grade=s.decision().grade, duplicate_excluded=True,
                      principal_bytes=snapshot.history.principal_bytes, sample_submissions=s.attempts["write"],
                      store_replaced=replaced, launches=s.sequence, journal_bytes=s.journal_witness.end,
                      pss_kib=counters("smaps_rollup")["Pss"], rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                      control_us=control_us, setup_s=setup, held_s=seconds_waited, wall_s=monotonic()-t0,
                      cpu_s=process_time()-cpu0, write_bytes=after["write_bytes"]-before["write_bytes"],
                      wchar=after["wchar"]-before["wchar"])
    out.send(result)
    out.close()


def batch(width, reverse, *, supervised=False):
    if type(supervised) is not bool or type(reverse) is not bool:
        raise ValueError("expected explicit boolean trial options")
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
                child = context.Process(target=_run, args=(index, root, start, held, release, writer, supervised))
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
    return dict(width=width, reverse=reverse, supervised=supervised, order=[r["index"] for r in rows],
                wall_s=monotonic()-began, sessions=rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--supervised", action="store_true", help="hold a live descendant in each batch")
    options = parser.parse_args()
    print(json.dumps([batch(n, order, supervised=options.supervised)
                      for n in (1, 8, 12, 16) for order in (False, True)], indent=2))
