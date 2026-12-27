"""A20/A23/A28. Independent CLI report checks across simultaneous orders."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Barrier
from time import monotonic

SCRIPT = str((Path(__file__).resolve().parents[2]/"run.py"))
ORDERS = (("hdd", "verify"), ("hpe-ssd", "read"), ("hdd", "write"), ("hdd", "smart"),
          ("hdd", "read"), ("hpe-ssd", "auto"), ("hdd", "auto"), ("hpe-ssd", "verify"))


# Only the two fresh subprocess.PIPE streams in execute(). The already
# open writer can still send a report when the launcher owns the pipe.
_INHERITED = """
import os, stat
for fd in (1, 2):
    assert stat.S_ISFIFO(os.fstat(fd).st_mode)
    os.fchmod(fd, 0o400)
"""


# Interpose only at the admission boundary. The same script handles parsing,
# launch, settlement, replay and export. Every admitted child must retain its
# own live lease and return the journal session ID before any can proceed.
_GATE = """
from pathlib import Path
import runpy, socket, sys
con = socket.socket(fileno=int(sys.argv[1]))
sys.argv = sys.argv[2:]
sys.path.insert(0, str(Path(sys.argv[0]).parent/"source"))
from disktest.intake import Intake
start = Intake.start
def hold(ui, preview):
    start(ui, preview)
    s = ui.session
    if not s.approved or s.sequence or s.active or not s.journal_witness:
        raise RuntimeError("unexpected work before admission barrier")
    s.binding.check(s.plan.target)
    con.sendall(s.session_id.encode("ascii"))
    if con.recv(1) != b"g":
        raise RuntimeError("incomplete admission barrier")
    con.close()
Intake.start = hold
runpy.run_path(sys.argv[0], run_name="__main__")
"""


def _effects(lines, blocks):
    approved = lines.index("Approved  revision 1")
    if [line for line in lines if line.startswith("Result  ")] != ["Result  PASS"]:
        raise ValueError("ambiguous assessment")
    expected, observed = [], []
    for i, row in enumerate(lines):
        if row.startswith(("Intent  ", "Effect  ")):
            if i <= approved:
                raise ValueError("action before approval")
            observed.append((i, row))
        event = re.fullmatch(r"(write|pattern|zero|label|clear|extended-self-test)(?: \[([0-9]+), ([0-9]+)\))?  (ok|passed)", row)
        if not event:
            continue
        if i <= approved or i+2 >= len(lines):
            raise ValueError("unapproved effect")
        ticket = re.fullmatch(r"Ticket  ([0-9]+)  Elapsed  [0-9]+s  Route  primary", lines[i+2])
        if not ticket:
            raise ValueError("missing event reference")
        low, high = (int(event[2])*512, int(event[3])*512) if event[2] else (0, blocks*512)
        expected += [(i-4, "Intent  #%s %s  bytes [%d, %d)  primary" % (ticket[1], event[1], low, high)),
                     (i-2, "Effect  #%s complete  (%d, %d)" % (ticket[1], low, high))]
    if expected != observed:
        raise ValueError("intent, settlement and event disagree")


def check(fixture, mode, code, raw):
    """Verify order-specific invariants without calling the engine or renderer."""
    segmented = fixture == "hdd-segmented"
    if segmented:
        fixture = "hdd"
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
                "Written principal  %d bytes  Initial writes  %d bytes" % (principal, principal),
                "Successful reads  %d bytes  Successful readback  %d bytes" %
                (blocks*512 if method == "read" else 0, blocks*512 if method == "pattern" else 0),
                "Charged samples  512 bytes  Charged retries  0 bytes",
                "Observed scratch metadata  %d bytes" % (68608 if ssd else 0), "Result  PASS"]
    if ssd:
        required[3:3] = ["label  ok", "activity  ok", "health  ok", "path  ok", "read [0, 128)  ok", "clear  ok"]
        required.insert(required.index("verify  blank"), "wear  ok")
    if not method:
        required.insert(required.index("verify  blank"), "extended-self-test  passed")
    if principal:
        required.insert(required.index("verify  blank"), "flush [0, 32)  ok")
    if any(lines.count(item) != 1 for item in required) or [r for r in lines if r in required] != required:
        raise ValueError("missing, reordered or duplicate order evidence")
    _effects(lines, blocks)
    scans = []
    consent = lines.index("Approved  revision 1")
    for index, row in enumerate(lines):
        if row.startswith(("baseline  ", "verify  ", "post  ", "exit  ")) and row not in required:
            raise ValueError("unexpected status in clean order")
        if row.startswith(("read [", "pattern [", "zero [", "readback [")) and index <= consent:
            raise ValueError("surface observation before approval")
        match = re.fullmatch(r"(zero|pattern|read|readback) \[([0-9]+), ([0-9]+)\)  ok", row)
        if match:
            scans.append((index, match[1], int(match[2]), int(match[3])))
    cursor = compared = 0
    for index, op, start, end in scans:
        if op == "readback":
            if (mode != "verify" or cursor != blocks or start != compared
                    or end != (min(blocks, start+4) if segmented else blocks) or end <= start
                    or not lines.index("flush [0, 32)  ok") < index < lines.index("verify  blank")):
                raise ValueError("missing, out-of-order or unbounded comparison")
            compared = end
            continue
        if (op != method or start != cursor or not start < end <= blocks
                or index >= lines.index("verify  blank")
                or (principal and index >= lines.index("flush [0, 32)  ok"))):
            raise ValueError("principal range gap, overlap or invalid barrier")
        cursor = end
    if cursor != (blocks if method else 0) or compared != (blocks if mode == "verify" else 0):
        raise ValueError("missing surface")
    fingerprints = [r for r in lines if r.startswith("Acquisition SHA-256  ")]
    if (len(fingerprints) != (4 if ssd else 2) or len(fingerprints) != len(set(fingerprints))
            or any(not re.fullmatch("Acquisition SHA-256  [a-f0-9]{64}", row) for row in fingerprints)
            or lines.index(fingerprints[-1]) < lines.index("post  ok")
            or any(r.startswith(("Still required", "Confirmed failures", "discard  ")) for r in lines)):
        raise ValueError("unsettled result or no fresh closing health")
    return {"result":"PASS", "session":ids[0], "bytes":len(raw), "transfer":transfer}


def batch(width, reverse, *, admit_all=False, inherited=False):
    if type(width) is not int or not 1 <= width <= 16 or type(reverse) is not bool:
        raise ValueError("invalid trial")
    choices = ORDERS[:-1] if admit_all else ORDERS
    orders = [choices[n % len(choices)] for n in range(width)]
    if reverse:
        orders.reverse()
    ready = Barrier(width)
    approved = Barrier(width)
    gate = _INHERITED + _GATE if inherited else _GATE
    with TemporaryDirectory() as folder, TemporaryDirectory() as home:
        env = dict(os.environ, TMPDIR=folder, HOME=home,
                   XDG_CONFIG_HOME=home+"/config", XDG_STATE_HOME=home+"/state")
        def execute(pair):
            fixture, mode = pair
            parent, child = socket.socketpair()
            with parent, child:
                args = [sys.executable, "-IB", "-c", gate, str(child.fileno()), SCRIPT,
                        "--fixture", fixture, "--scripted", mode, "--report"]
                parent.settimeout(30)
                ready.wait(timeout=20)
                start = monotonic()
                with subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=folder,
                                      env=env, pass_fds=(child.fileno(),)) as proc:
                    child.close()
                    try:
                        token = parent.recv(32, socket.MSG_WAITALL).decode("ascii")
                        if token and (not re.fullmatch("[0-9a-f]{32}", token) or proc.poll() is not None):
                            raise ValueError("invalid or inactive admission")
                        approved.wait(timeout=40)
                        if token:
                            parent.sendall(b"g")
                        out, err = proc.communicate(timeout=60)
                    except BaseException:
                        approved.abort()
                        parent.close()
                        if proc.poll() is None:
                            proc.kill()
                        proc.communicate()
                        raise
                    end = monotonic()
            if err:
                raise RuntimeError(err.decode(errors="replace")[:400])
            record = check(fixture, mode, proc.returncode, out)
            if record.get("session", "") != token:
                raise ValueError("report does not belong to an observed admission")
            return dict(record, fixture=fixture, mode=mode, start=start, end=end, observed_approval=bool(token))
        with ThreadPoolExecutor(max_workers=width) as pool:
            rows = list(pool.map(execute, orders))
        if list(Path(folder).iterdir()):
            raise ValueError("unreleased file or evidence directory")
    sessions = [r["session"] for r in rows if "session" in r]
    if len(sessions) != len(set(sessions)):
        raise ValueError("cross-session identity")
    first = min(r["start"] for r in rows)
    last = max(r["end"] for r in rows)
    peak = sum(r["observed_approval"] for r in rows)
    for row in rows:
        row["elapsed_s"] = row.pop("end") - row.pop("start")
    return dict(width=width, reverse=reverse, admit_all=admit_all, overlap=peak, elapsed_s=last-first, orders=rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inherited-output",action="store_true",
                        help="Pass writable pipes whose names do not grant a new write open")
    options = parser.parse_args()
    print(json.dumps([batch(n, reverse, admit_all=full, inherited=options.inherited_output) for full in (False, True)
                      for n in (1, 8, 12, 16) for reverse in (False, True)], indent=2))
