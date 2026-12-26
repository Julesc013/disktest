"""One-way evidence handoff for direct SAS diagnostics.

Fork before acquisition. Only the live owner knows which journal calls returned
and which native replies were retained. The observer keeps one such joint
receipt in memory. On issuer loss it saves that receipt, never a digest made
from a recovered source. Loss of both processes is outside this guarantee.
"""
from contextlib import ExitStack, contextmanager
from contextvars import ContextVar
import fcntl
from hashlib import sha256
import os
import signal
import socket
import struct
from time import monotonic, sleep

from .evidence import EVIDENCE_NAME, PrefixWitness, _check_file, _identity, _open_directory
from .report import DiagnosticCheckpoint, export_prefix, verify_saved_report
from .sas_record import _NAME as NATIVE


NAME = "diagnostic.checkpoint"
TIMEOUT = 5.0
# Version, folder identity, two (device, inode, length, change time) stamps,
# journal sequence and the two acknowledged SHA-256 values.
_PACKET = struct.Struct(">4s2Q4Q4QQ32s32s")
_FILE = struct.Struct(">2Q%ds32s" % _PACKET.size)
_current = ContextVar("direct_diagnostic_watch", default=None)


def _stamp(info):
    _check_file(info)
    return (*_identity(info), info.st_size, info.st_ctime_ns)


def _check(folder, data):
    magic, dev, ino, *fields = _PACKET.unpack(data)
    if magic != b"DTW1" or (dev, ino) != _identity(os.fstat(folder)):
        raise ValueError("diagnostic checkpoint refers to a different store")
    for offset, name in ((0, EVIDENCE_NAME), (4, NATIVE)):
        stamp = _stamp(os.stat(name, dir_fd=folder, follow_symlinks=False))
        if tuple(fields[offset:offset+4]) != stamp:
            raise ValueError("diagnostic evidence changed since the last handoff: "+name)
    sequence, journal, native = fields[8:]
    return DiagnosticCheckpoint(PrefixWitness(sequence, fields[2], journal.hex()),
                                fields[6], native.hex())


def _save(folder, data):
    fd = os.open(NAME, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=folder)
    try:
        info = os.fstat(fd)
        _check_file(info)
        body = _FILE.pack(*_identity(info), data, sha256(data).digest())
        if os.write(fd, body) != len(body):
            raise OSError("short diagnostic checkpoint write")
        os.fsync(fd)
        os.fsync(folder)
    finally:
        os.close(fd)


def _serve(folder, peer):
    # No inherited device, operator file, terminal, pipe or lease handles.
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    for name in os.listdir("/proc/self/fd"):
        fd = int(name)
        if fd not in (folder, peer.fileno()):
            try:
                os.close(fd)
            except OSError:
                pass
    last = None
    try:
        while True:
            packet = peer.recv(_PACKET.size+1)
            if not packet:
                return
            if packet == b"closed":
                last = None
            else:
                if len(packet) != _PACKET.size:
                    raise ValueError("incomplete diagnostic checkpoint")
                _check(folder, packet)
                last = packet
            peer.sendall(b"ok")
    except (BrokenPipeError, ConnectionResetError):
        pass
    finally:
        if last is not None:
            _save(folder, last)


class _Watch:
    def __init__(self, channel, folder, pid):
        self.channel = channel
        self.pid = pid
        self.folder = _identity(os.fstat(folder))
        self.failed = False

    def disconnect(self):
        self.channel.close()

    def finish(self):
        self.disconnect()
        deadline = monotonic()+TIMEOUT
        terminated = False
        while True:
            child, status = os.waitpid(self.pid, os.WNOHANG)
            if child:
                return status == 0
            if monotonic() >= deadline:
                # Only this unreaped observer belongs to us. Never signal
                # a device worker or wait indefinitely for a stopped peer.
                if terminated:
                    return False
                os.kill(self.pid, signal.SIGKILL)
                terminated = True
                deadline = monotonic()+TIMEOUT
            sleep(0.01)

    def submit(self, journal, witness, recorder, closed):
        if self.failed:
            return False
        try:
            if closed:
                packet = b"closed"
            else:
                entry = journal.acknowledged_file(witness)
                recorder.check()
                packet = _PACKET.pack(b"DTW1", *self.folder, *_stamp(entry), *_stamp(os.fstat(recorder.fd)),
                                      witness.sequence, bytes.fromhex(witness.digest), recorder.digest.digest())
            if self.channel.send(packet) != len(packet) or self.channel.recv(3) != b"ok":
                raise OSError("diagnostic handoff incomplete")
            return True
        except (OSError, ValueError, struct.error):
            # A lost observer may prevent the next start, never the collection
            # or settlement of a command which has already been accepted.
            from .diagnostics import _warning
            self.failed = True
            self.disconnect()
            _warning("Diagnostic checkpoint unavailable. No new self-test can start.")
            return False


def bind(session, recorder):
    watch = _current.get()
    if watch is not None:
        if watch.folder != _identity(os.fstat(recorder.root)):
            raise PermissionError("diagnostic observer covers another order")
        session.diagnostic_handoff = lambda closed: watch.submit(
            session.journal, session.journal_witness, recorder, closed)


@contextmanager
def _locked(directory):
    folder = _open_directory(directory)
    try:
        try:
            fcntl.flock(folder, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise PermissionError("diagnostic observation or recovery still active") from exc
        yield folder
    finally:
        os.close(folder)


@contextmanager
def observe(directory):
    """Start before opening the target. One independent observer per order."""
    if _current.get() is not None or len(os.listdir("/proc/self/task")) != 1:
        raise PermissionError("start diagnostic observation before other orders or workers")
    with _locked(directory) as folder, ExitStack() as stack:
        try:
            os.stat(NAME, dir_fd=folder, follow_symlinks=False)
        except FileNotFoundError:
            pass
        else:
            raise FileExistsError("existing diagnostic checkpoint")
        channel, peer = socket.socketpair(type=socket.SOCK_SEQPACKET)
        stack.enter_context(channel)
        stack.enter_context(peer)
        channel.settimeout(TIMEOUT)
        pid = os.fork()
        if not pid:
            try:
                _serve(folder, peer)
            except BaseException:
                os._exit(1)
            os._exit(0)
        peer.close()
        watch = _Watch(channel, folder, pid)
        token = _current.set(watch)
        try:
            yield watch
        finally:
            _current.reset(token)
            if not watch.finish() and not watch.failed:
                from .diagnostics import _warning
                _warning("Diagnostic observer stopped without confirming its checkpoint.")


@contextmanager
def _retained(directory):
    with _locked(directory) as folder, ExitStack() as stack:
        fd = os.open(NAME, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW, dir_fd=folder)
        stack.callback(os.close, fd)
        stamp = _stamp(os.fstat(fd))
        body = os.pread(fd, _FILE.size+1, 0)
        if len(body) != _FILE.size:
            raise ValueError("incomplete diagnostic checkpoint")
        dev, ino, data, digest = _FILE.unpack(body)
        if (dev, ino) != stamp[:2] or sha256(data).digest() != digest:
            raise ValueError("diagnostic checkpoint changed or replaced")

        def check():
            if (not os.path.samestat(os.fstat(folder), os.lstat(directory))
                    or _stamp(os.stat(NAME, dir_fd=folder, follow_symlinks=False)) != stamp):
                raise ValueError("diagnostic store changed during recovery")
            return _check(folder, data)

        yield check()
        check()


def recover(directory, destination):
    with _retained(directory) as proof:
        export_prefix(directory, proof, destination)


def verify(directory, source):
    with _retained(directory) as proof:
        return verify_saved_report(directory, source, incomplete=True, checkpoint=proof)
