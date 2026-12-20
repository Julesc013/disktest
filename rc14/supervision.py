"""Single-ticket Linux read trial on an already leased disposable file.

The isolated parent sets PR_SET_CHILD_SUBREAPER before starting its own
children. Only that parent waits for the adopted grandchildren. References:
https://man7.org/linux/man-pages/man2/PR_SET_CHILD_SUBREAPER.2const.html
https://man7.org/linux/man-pages/man2/waitpid.2.html
No device path, command line from the order, or process-wide signal handler.
"""
from contextlib import contextmanager
import ctypes
import fcntl
import os
from pathlib import Path
import select
import signal
import stat
import subprocess
import sys

_MAX_READ = 1 << 20
_MAX_DIAGNOSTICS = 1 << 22


def _read_child(fd, offset, length, held, noise):
    if held:
        child = os.fork()
        if not child:
            os.close(1)
            os.close(2)
            # Retain the read description and lease while the leader exits.
            os._exit(0 if os.read(0, 1) == b"y" else 1)
    while noise:
        noise -= os.write(2, b"d" * min(16384, noise))
    return 0 if len(os.pread(fd, length, offset)) == length else 1


def _supervisor(fd, offset, length, held, noise):
    opened = os.fstat(fd)
    if (not stat.S_ISREG(opened.st_mode) or fcntl.fcntl(fd, fcntl.F_GETFL) & os.O_ACCMODE != os.O_RDONLY
            or not 0 <= offset < offset+length <= opened.st_size or length > _MAX_READ
            or held not in (0, 1) or not 0 <= noise <= _MAX_DIAGNOSTICS):
        return 2
    # Linux UAPI linux/prctl.h. This process owns no unrelated children.
    signal.signal(signal.SIGCHLD, signal.SIG_DFL)
    if ctypes.CDLL(None).prctl(36, 1, 0, 0, 0) != 0 or os.read(0, 1) != b"g":
        return 2
    leader = os.fork()
    if not leader:
        try:
            os._exit(_read_child(fd, offset, length, held, noise))
        finally:
            os._exit(2)
    os.close(2)
    _, status = os.waitpid(leader, 0)
    count = 1
    ok = status == 0
    os.write(1, b"L")
    while True:
        try:
            _, status = os.waitpid(-1, 0)
        except ChildProcessError:
            break
        ok = ok and status == 0
        count += 1
    os.write(1, bytes([count, int(ok and count == 1+held)]))
    return 0


class Reader:
    """Drain at most one bounded chunk per stream per turn."""
    def __init__(self, owner, ticket, receiver, process, held):
        self.owner, self.ticket, self.receiver = owner, ticket, receiver
        self.process, self.held = process, held
        self.diagnostic_bytes = self.reaped = 0
        self.tail = self.status = b""
        self.started = self.settled = self.uncertain = False
        self.sources = {process.stdout, process.stderr}
        for stream in self.sources:
            os.set_blocking(stream.fileno(), False)

    @property
    def leader_exited(self):
        return self.status.startswith(b"L") and self.process.stderr not in self.sources

    def release(self, *, success=True):
        if type(success) is not bool or not self.held or self.process.stdin.closed:
            raise PermissionError("no waiting test descendant")
        try:
            self.process.stdin.write(b"y" if success else b"n")
        except BrokenPipeError:
            pass
        finally:
            self.process.stdin.close()

    def poll(self, now, *, timeout=0):
        if self.settled or self.uncertain:
            return
        self.owner._check_time(now)
        if type(timeout) not in (int, float) or not 0 <= timeout <= 0.25:
            raise ValueError("need a bounded observation turn")
        ready = select.select(list(self.sources), [], [], timeout)[0] if self.sources else ()
        for stream in ready:
            block = os.read(stream.fileno(), 65536)
            if not block:
                self.sources.remove(stream)
                stream.close()
            elif stream is self.process.stderr:
                self.diagnostic_bytes += len(block)
                self.tail = (self.tail + block)[-4096:]
            else:
                self.status = (self.status + block)[:4]
        if self.sources:
            return
        try:
            status = self.process.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            return
        if not self.process.stdin.closed:
            self.process.stdin.close()
        if not self.started:
            # The gate was never sent. The isolated supervisor has exited
            # without permission to fork its worker.
            self.settled = True
            self.owner.complete_supervised_read(self.receiver, self.ticket, "lost", now)
            return
        if (status != 0 or len(self.status) != 3 or not self.leader_exited
                or self.status[1] not in (1, 2) or self.status[2] not in (0, 1)):
            self.uncertain = True
            self.owner.observe_uncertain(self.ticket)
            return
        self.reaped = self.status[1]
        result = "ok" if self.status[2] == 1 and self.reaped == 1+self.held else "unknown"
        from .disposable import BindingChanged
        try:
            self.owner.binding.opened.handle._check()
        except (BindingChanged, OSError):
            result = "lost"
        self.settled = True
        self.owner.complete_supervised_read(self.receiver, self.ticket, result, now)


@contextmanager
def supervised_read(session, ticket, storage, *, hold=False, noise=0):
    """Start one fixed read helper. Only fixture controls can delay its child."""
    from .disposable import _DisposableFile
    session._check_ticket(ticket)
    if (type(storage) is not _DisposableFile or session.binding is None
            or session.binding.opened.handle is not storage or ticket.action.method != "read"):
        raise PermissionError("need an owned disposable read")
    target = session.plan.target
    start, stop = ticket.action.span
    length = (stop-start)*target.logical
    if (storage.capacity != target.blocks*target.logical or length > _MAX_READ
            or type(hold) is not bool or type(noise) is not int or not 0 <= noise <= _MAX_DIAGNOSTICS):
        raise ValueError("invalid file trial window")
    with storage.reader() as fd:
        receiver = session.claim_supervised_read(ticket)
        locks = tuple(descriptor for _, descriptor in session.binding.locks)
        command = [sys.executable, "-I", "-B", "-S", str(Path(__file__).resolve()), str(fd),
                   str(start*target.logical), str(length), str(int(hold)), str(noise)]
        try:
            proc = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                    stderr=subprocess.PIPE, bufsize=0, start_new_session=True,
                                    close_fds=True, pass_fds=(fd,) + locks)
        except OSError:
            session.complete_supervised_read(receiver, ticket, "unknown", session.clock)
            raise
        job = Reader(session, ticket, receiver, proc, hold)
        try:
            session.binding.check(target)
            storage._check()
            # Set before attempting delivery. An interrupted write is not
            # affirmative evidence that the worker never started.
            job.started = True
            proc.stdin.write(b"g")
            if not hold:
                proc.stdin.close()
            yield job
        finally:
            if not proc.stdin.closed:
                proc.stdin.close()
            while not job.settled and not job.uncertain:
                job.poll(session.clock, timeout=0.05)


if __name__ == "__main__":
    sys.exit(_supervisor(*map(int, sys.argv[1:])))
