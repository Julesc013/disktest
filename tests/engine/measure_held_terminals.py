"""W14-05/06. Real foreground groups and operator processes, substituted devices.

Hold all orders at review with their own files. Reject replacement exports
in one order and close one PTY. Every unaffected neighbour must still pass.
"""
from contextlib import ExitStack
import json
from pathlib import Path
import os
import sys
from tempfile import TemporaryDirectory
from time import monotonic

if not __package__:
    sys.path.insert(0,str(Path(__file__).resolve().parents[2]))

from tests.engine.test_diagnostics import decoded, entries
from tests.engine.test_held_terminals import prepare, terminal, verify
from tests.engine.measure_sessions import counters


def batch(count, adverse):
    start = monotonic()
    jobs = []
    ids = set()
    metrics = []
    with ExitStack() as stack:
        for i in range(count):
            base = stack.enter_context(TemporaryDirectory())
            protocol = "sat" if i%2 else "sas"
            t = stack.enter_context(terminal(base,i,protocol))
            jobs.append((Path(base),t))
        for _,t in jobs:
            prepare(t)
        approved = monotonic()
        for _,t in jobs:
            t.send(b"yes\n")
        for _,t in jobs:
            t.expect(b"Review action")
        ready = monotonic()
        # All owners are alive at once. The child only writes user files.
        pss = 0
        for root,t in jobs:
            child = int((root/"writer.pid").read_text())
            assert counters("status",child)["PPid"] == t.pid
            for pid in (t.pid,child):
                pss += counters("smaps_rollup",pid)["Pss"]
        if adverse:
            root = jobs[0][0]
            (root/"reports").rename(root/"moved")
            (root/"reports").mkdir(mode=0o700)
        for i,(_,t) in enumerate(jobs):
            if adverse and i == count-1:
                os.close(t.fd)
                t.fd = None
            else:
                t.send(b"exit\n")
        for i,(root,t) in enumerate(jobs):
            if adverse and i == 0:
                assert b"Saved report" not in t.expect(b"Report unavailable")
            t.wait_for_exit()
            archive, = (root/"debug").glob("session-*")
            log, = (root/"logs").glob("*.log.txt")
            if adverse and i == 0:
                assert not any((root/"reports").iterdir()) and not any((root/"moved").iterdir())
                rows = entries(archive)
                assert sum(r["event"]=="report-unavailable" for r in rows)==1
                assert all(r["event"]!="saved-report" for r in rows)
                assert rows[-1]["event"]=="close" and rows[-1]["code"]==0 and not rows[-1]["dropped"]
                job, = (root/"host").iterdir()
                assert rows[0]["id"] == job.name
                identifier = job.name
            else:
                identifier = verify(root,0)
            assert identifier in archive.name and identifier in log.name and b"PASS" in log.read_bytes()
            ids.add(identifier)
            metrics.append((log.stat().st_size,len(decoded(archive)),archive.stat().st_size))
        assert len(ids) == count
    print(json.dumps(dict(pairs=count,adverse=adverse,reports=count-int(adverse),pss_kib=pss,
                          max_bytes=dict(zip(("log","debug","archive"),map(max,zip(*metrics)))),
                          intake_s=round(approved-start,3),execute_s=round(ready-approved,3),
                          close_s=round(monotonic()-ready,3)),sort_keys=True),flush=True)


if __name__ == "__main__":
    for width in (1,8,12,16):
        batch(width,False)
        if width > 1:
            batch(width,True)
