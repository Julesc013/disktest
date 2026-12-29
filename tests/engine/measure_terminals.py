"""A22–A28. Pause half the foreground orders while the other terminals finish."""
from contextlib import ExitStack
from hashlib import sha256
import fcntl
import json
import os
from pathlib import Path
import pty
import re
import select
import signal
import struct
import sys
import termios
from tempfile import TemporaryDirectory
from time import monotonic, sleep


SCRIPT = (Path(__file__).resolve().parents[2]/"run.py")


class Terminal:
    """Use one real foreground process group and one input stream per operator."""

    def __init__(self, folder, slot, *, inherited_ignore=False, args=()):
        self.order = "%06d" % (100+slot)
        self.width = 56+slot%3
        self.pending = b""
        self.pid, self.fd = pty.fork()
        if not self.pid:
            try:
                if inherited_ignore:
                    signal.signal(signal.SIGINT, signal.SIG_IGN)
                os.chdir(folder)
                os.environ["TMPDIR"] = folder
                if SCRIPT.name == "run.py" and "--settings" not in args:
                    args = ("--demo", *args)
                os.execv(sys.executable, [sys.executable, "-IB", str(SCRIPT), *args])
            finally:
                os._exit(125)

    def close(self):
        try:
            if self.pid:
                try:
                    os.kill(self.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                os.waitpid(self.pid, 0)
        finally:
            if self.fd is not None:
                os.close(self.fd)

    def resize(self, width, height=24):
        fcntl.ioctl(self.fd, termios.TIOCSWINSZ, struct.pack("HHHH", height, width, 0, 0))

    def expect(self, prompt):
        end = monotonic()+20
        while prompt not in self.pending:
            if not select.select([self.fd], [], [], max(0, end-monotonic()))[0]:
                raise TimeoutError((self.order, prompt, self.pending[-160:]))
            chunk = os.read(self.fd, 8192)
            if not chunk or len(self.pending) > 1 << 20:
                raise ValueError("unexpected terminal stream")
            self.pending += chunk
        before, _, self.pending = self.pending.partition(prompt)
        return before

    def send(self, data):
        if os.write(self.fd, data) != len(data):
            raise OSError("short terminal input")

    def prepare(self):
        self.resize(self.width)
        for prompt, answer in ((b"Select drive", b"1"), (b"Quality Order", self.order.encode()),
                               (b"Brand on order", b"HPE"),
                               (b"Start or change", b"c"), (b"Apply", b"verify\napply")):
            self.expect(prompt)
            self.send(answer+b"\n")
        self.expect(b"Start or change")

    def pause(self):
        self.send(b"yes\n")
        self.expect(b"Approved")
        self.send(b"\x03")
        self.expect(b"Resume")
        self.resize(100)

    def finish(self, command, *, revisions=1):
        self.expect(b"Review action")
        self.send(b"report\n")
        text = self.expect(b"Review action").replace(b"\r", b"")
        raw = text[text.index(b"DiskTest 0.9 RC18   OFFLINE"):]
        # Consume only the following prompt's opening colour, outside the report.
        raw = re.sub(rb"(?:\x1b\[\?2004h|\x1b\[2K|\x1b\[[0-9;]+m)* *$", b"", raw)
        report, sep, digest = raw.rpartition(b"Report SHA-256  ")
        if not sep or digest != sha256(report).hexdigest().encode()+b"\n":
            raise ValueError("incomplete terminal report")
        rows = report.decode("utf-8").splitlines()
        expected = "No grade" if command == "end" else "PASS"
        approvals = [s for s in rows if s.startswith("Approved  ")]
        if approvals != ["Approved  revision %d" % n for n in range(1, revisions + 1)]:
            raise ValueError("wrong, duplicate or missing approval")
        for prefix, required in (("Result  ", expected), ("Quality Order  ", "QO%s  HPE" % self.order)):
            if [s for s in rows if s.startswith(prefix)] != [prefix+required]:
                raise ValueError("wrong, duplicate or missing "+prefix)
        ids = [s.split()[1] for s in rows if s.startswith("Session  ")]
        if len(ids) != 1 or not re.fullmatch("[a-f0-9]{32}", ids[0]) or "post  ok" not in rows:
            raise ValueError("missing session or final health")
        self.send(b"exit\n")
        self.expect(b"Rehearsal closed")
        status = self.wait_for_exit(3 if command == "end" else 0)
        return dict(width=self.width, order=self.order, action=command, session=ids[0], result=expected,
                    digest=digest.decode().strip(), exit=os.WEXITSTATUS(status))

    def wait_for_exit(self, expected=0):
        """The closing message can precede temporary file removal and trace sealing."""
        end = monotonic()+10
        while True:
            pid, status = os.waitpid(self.pid, os.WNOHANG)
            if pid:
                self.pid = None
                break
            if monotonic() > end:
                raise TimeoutError("terminal failed to exit")
            sleep(.01)
        if not os.WIFEXITED(status) or os.WEXITSTATUS(status) != expected:
            raise ValueError("exit disagrees with terminal outcome")
        return status


def batch(width, reverse):
    started = monotonic()
    indices = list(range(width))
    if reverse:
        indices.reverse()
    results = []
    with TemporaryDirectory() as folder:
        with ExitStack() as stack:
            terms = {}
            for i in indices:
                t = terms[i] = Terminal(folder, i)
                stack.callback(t.close)
            for t in terms.values():
                t.prepare()
            held = [(i, t) for i, t in terms.items() if i < width//2]
            running = [t for i, t in terms.items() if i >= width//2]
            for _, t in held:
                t.pause()
            for t in running:
                t.send(b"yes\n")
            results.extend(t.finish("none") for t in running)
            for i, t in held:
                t.resize(58-i%3)
                t.send(b"resume\n" if i%2 else b"end\n")
            results.extend(t.finish("resume" if i%2 else "end") for i, t in held)
        if list(Path(folder).iterdir()):
            raise ValueError("temporary order files remain")
    return dict(count=width, reverse=reverse, elapsed_s=monotonic()-started, orders=results)


def measure():
    data = [batch(w, r) for w in (8, 12, 16) for r in (False, True)]
    ids = [row["session"] for b in data for row in b["orders"]]
    if len(set(ids)) != len(ids) or len(ids) != 72:
        raise ValueError("incomplete or mixed session records")
    return data


if __name__ == "__main__":
    print(json.dumps(measure(), indent=2))
