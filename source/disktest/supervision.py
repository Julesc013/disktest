"""Single-ticket Linux byte trial on an already leased disposable file.

The isolated parent sets PR_SET_CHILD_SUBREAPER before starting its own
children. Only that parent waits for the adopted grandchildren. References:
https://man7.org/linux/man-pages/man2/PR_SET_CHILD_SUBREAPER.2const.html
https://man7.org/linux/man-pages/man2/waitpid.2.html
No device path, command line from the order, or process-wide signal handler.
"""
from contextlib import contextmanager, ExitStack
import ctypes
import fcntl
import hashlib
import os
import select
import signal
import stat
import struct
import subprocess
import sys
from tempfile import TemporaryFile
from time import monotonic

# The isolated worker runs as a file. Keep its on-media format here so the
# in-process reader and the isolated writer consume the same version.
DOMAIN = b"DiskTest/verify/v2\0"
LOCATOR = b"DiskTest-v2\0"
LOCATOR_BLOCK = 1
NONCE_BYTES = 16
GENERATION_BYTES = 8
BOOT_SIGNATURE = 510
_MAX_IO = 1 << 20
_MAX_DIAGNOSTICS = 1 << 22
_MOTION = struct.Struct(">Q")
# A readback receipt always identifies the digest interval, in logical blocks.
_READBACK = struct.Struct(">QQ32s32s")
_MAX_STATUS = 3 + _READBACK.size
_MOTION_INTERVAL = 0.5


def _matches(fd, folder, capacity):
    opened = os.fstat(fd)
    directory = os.fstat(folder)
    return (stat.S_ISREG(opened.st_mode) and opened.st_nlink == 1 and opened.st_size == capacity
            and opened.st_uid == os.geteuid() and stat.S_IMODE(opened.st_mode) == 0o600
            and stat.S_ISDIR(directory.st_mode) and directory.st_uid == os.geteuid()
            and stat.S_IMODE(directory.st_mode) == 0o700
            and os.path.samestat(opened, os.stat("target", dir_fd=folder, follow_symlinks=False)))


def generate_pattern(seed, first, count, unit):
    """Produce absolute-LBA pattern bytes. The reader uses separate packing."""
    payload = b"".join(hashlib.shake_256(seed + struct.pack(">Q", i)).digest(unit)
                       for i in range(first, first+count))
    if first == 0:
        payload = payload[:BOOT_SIGNATURE] + bytes(2) + payload[BOOT_SIGNATURE+2:]
    if first <= LOCATOR_BLOCK < first+count:
        at = (LOCATOR_BLOCK-first)*unit
        stamp = LOCATOR + seed[len(DOMAIN):len(DOMAIN)+NONCE_BYTES] + seed[-12:-4]
        payload = payload[:at] + stamp + payload[at+len(stamp):]
    return payload


def reference_pattern(seed, first, count, unit):
    def reference(i):
        raw = hashlib.shake_256(seed + i.to_bytes(8, "big")).digest(unit)
        if i == 0:
            return raw[:BOOT_SIGNATURE] + b"\x00\x00" + raw[BOOT_SIGNATURE+2:]
        if i == LOCATOR_BLOCK:
            nonce, _, generation, _ = struct.unpack(">16s32sQI", seed[len(DOMAIN):])
            stamp = LOCATOR + nonce + generation.to_bytes(GENERATION_BYTES, "big")
            return stamp + raw[len(stamp):]
        return raw
    return b"".join(reference(i) for i in range(first, first+count))


def _recipe(worker, method, start, stop):
    if method == "pattern":
        return b"P"+worker.pattern.producer_seed()
    if method == "readback":
        return b"C"+worker.pattern.checker_seed() if worker.session.plan.surface == "pattern" else b"R"
    if method == "zero":
        return b"Z"
    if method == "write":
        plan = worker.session.plan
        return b"T" if plan.order.tail_sample and stop == plan.target.blocks else b"A"
    if method == "read":
        return b"D"
    raise ValueError("invalid stream method")


def _receive(pipe, size):
    data = bytearray()
    while len(data) < size:
        chunk = os.read(pipe, size-len(data))
        if not chunk:
            break
        data.extend(chunk)
    return data


def _transfer(fd, offset, length, held, noise, folder, capacity, recipe, unit, result_fd, meter, pipe):
    if held:
        child = os.fork()
        if not child:
            os.close(1)
            os.close(2)
            os.close(result_fd)
            # Retain the file description and lease while the leader exits.
            os._exit(0 if os.read(0, 1) == b"y" else 1)
    while noise:
        noise -= os.write(2, b"d" * min(16384, noise))
    kind = recipe[:1]
    writing = kind in (b"A", b"T", b"P", b"Z")
    actual = hashlib.sha256()
    expected = hashlib.sha256()
    end = offset+length
    next_update = 0.0
    for pos in range(offset, end, _MAX_IO):
        size = min(_MAX_IO, end-pos)
        if not _matches(fd, folder, capacity):
            return 1
        if not writing:
            data = os.pread(fd, size, pos) if pipe < 0 else _receive(pipe, size)
            if len(data) != size:
                return 1
            if kind != b"D":
                check = reference_pattern(recipe[1:], pos//unit, size//unit, unit) if kind == b"C" else bytes(size)
                if data != check and pos+size < end:
                    if not _matches(fd, folder, capacity):
                        return 1
                    entry = _READBACK.pack(pos//unit, (pos+size)//unit,
                                           hashlib.sha256(data).digest(), hashlib.sha256(check).digest())
                    return int(os.write(result_fd, entry) != len(entry))
                expected.update(check)
        else:
            if kind == b"P":
                data = generate_pattern(recipe[1:], pos//unit, size//unit, unit)
            elif kind == b"Z":
                data = bytes(size)
            elif kind == b"T" and pos+size == end:
                data = b"\xa5"*(size-unit)+b"\x5a"*unit
            else:
                data = b"\xa5"*size
            sent = 0
            while sent < size:
                if sent and not _matches(fd, folder, capacity):
                    return 1
                done = os.pwrite(fd, memoryview(data)[sent:], pos+sent)
                if not 0 < done <= size-sent:
                    return 1
                sent += done
        if kind != b"D":
            actual.update(data)
        if meter >= 0:
            now = monotonic()
            if now >= next_update or pos + size == end:
                # A slow screen must never delay the transfer or its receipt.
                next_update = now + _MOTION_INTERVAL
                try:
                    os.write(meter, _MOTION.pack(pos + size - offset))
                except OSError:
                    pass
    if writing:
        os.fsync(fd)
    if not _matches(fd, folder, capacity):
        return 1
    if kind != b"D":
        content = actual.digest() if writing else _READBACK.pack(
            offset//unit, end//unit, actual.digest(), expected.digest())
        if os.write(result_fd, content) != len(content):
            return 1
    return 0


def _supervisor(fd, offset, length, held, noise, folder, capacity, unit, source, digest, meter, pipe):
    opened = os.fstat(fd)
    if (not stat.S_ISREG(opened.st_mode) or unit <= 0 or _MAX_IO % unit
            or not 0 <= offset < offset+length <= opened.st_size == capacity
            or offset % unit or length % unit or capacity % unit
            or held not in (0, 1) or not 0 <= noise <= _MAX_DIAGNOSTICS):
        return 2
    recipe = b"D"
    if source >= 0:
        staged = os.fstat(source)
        if (not stat.S_ISREG(staged.st_mode) or not 0 < staged.st_size <= 256
                or staged.st_nlink or staged.st_uid != os.geteuid()):
            return 2
        record = os.pread(source, 257, 0)
        os.close(source)
        if (len(record) != staged.st_size or int.from_bytes(hashlib.sha256(record).digest(), "big") != digest
                or record[:28] != struct.pack(">QQQI", offset, length, capacity, unit)):
            return 2
        recipe = record[28:]
        if recipe[:1] in (b"P", b"C"):
            if (not recipe[1:].startswith(DOMAIN)
                    or len(recipe[1:]) != len(DOMAIN)+60
                    or int.from_bytes(recipe[-4:], "big") != unit):
                return 2
        elif recipe not in (b"A", b"T", b"Z", b"R"):
            return 2
    writing = recipe[:1] in (b"A", b"T", b"Z", b"P")
    # musl includes O_PATH in O_ACCMODE, glibc omits it. Distinguish
    # identity from data access on both sides of a leased read.
    mask = os.O_ACCMODE | os.O_PATH
    access = fcntl.fcntl(fd, fcntl.F_GETFL) & mask
    if pipe >= 0:
        if (writing or access != os.O_PATH or not stat.S_ISFIFO(os.fstat(pipe).st_mode)
                or fcntl.fcntl(pipe, fcntl.F_GETFL) & mask != os.O_RDONLY):
            return 2
    elif access != (os.O_RDWR if writing else os.O_RDONLY):
        return 2
    if not _matches(fd, folder, capacity):
        return 2
    # Linux UAPI linux/prctl.h. This process owns no unrelated children.
    signal.signal(signal.SIGCHLD, signal.SIG_DFL)
    if ctypes.CDLL(None).prctl(36, 1, 0, 0, 0) != 0 or os.read(0, 1) != b"g":
        return 2
    reader, writer = os.pipe()
    leader = os.fork()
    if not leader:
        try:
            os.close(reader)
            os._exit(_transfer(fd, offset, length, held, noise, folder, capacity, recipe, unit, writer, meter, pipe))
        finally:
            os._exit(2)
    os.close(writer)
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
    digests = os.read(reader, _READBACK.size + 1)
    os.close(reader)
    required = 32 if writing else 0 if recipe == b"D" else _READBACK.size
    ok = ok and count == 1+held and len(digests) == required
    os.write(1, bytes([count, int(ok)]) + (digests if ok else b""))
    return 0


class _PinnedRead:
    """Feed a read-only child from the leased description, one pipe turn at a time."""

    def __init__(self, stack, storage, offset, length):
        self.storage = storage
        self.pos, self.end = offset, offset+length
        incoming, outgoing = os.pipe2(os.O_CLOEXEC)
        self.reader = stack.enter_context(os.fdopen(incoming, "rb", buffering=0))
        self.writer = stack.enter_context(os.fdopen(outgoing, "wb", buffering=0))
        os.set_blocking(outgoing, False)

    def send(self):
        from .disposable import BindingChanged
        try:
            # A sole writer, POLLOUT and a request no larger than PIPE_BUF
            # avoid queuing a pass or blocking the operator on a slow child.
            size = min(self.end-self.pos, select.PIPE_BUF)
            data = self.storage.read(self.pos, size)
            if type(data) is not bytes or len(data) != size or self.writer.write(data) != size:
                raise OSError("incomplete transfer to the isolated reader")
            self.pos += size
        except (BindingChanged, OSError, ValueError):
            self.writer.close()
        if self.pos == self.end:
            self.writer.close()


class Transfer:
    """Drain at most one bounded chunk per stream per turn."""
    def __init__(self, owner, ticket, receiver, process, held, confirm, meter, feed=None):
        self.feed = feed
        self.meter = meter
        self.confirm = confirm
        self.owner, self.ticket, self.receiver = owner, ticket, receiver
        self.process, self.held = process, held
        self.diagnostic_bytes = self.reaped = 0
        self.tail = self.status = b""
        self.started = self.settled = self.uncertain = False
        self.refusal = "gate-lost"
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
        if type(timeout) not in (int, float) or not 0 <= timeout <= 0.25:
            raise ValueError("need a bounded observation turn")
        if self.started or self.owner.active is self.ticket:
            self.owner.observe_worker_time(self.ticket, now)
        else:
            # An unstarted helper can outlive a denied ticket. Reaping it
            # must not advance the clock of another operation.
            self.owner._check_time(now)
        events = select.poll()
        streams = {stream.fileno(): stream for stream in self.sources}
        for fd in streams:
            events.register(fd, select.POLLIN)
        outgoing = None
        if self.feed is not None and self.started and not self.feed.writer.closed:
            outgoing = self.feed.writer.fileno()
            events.register(outgoing, select.POLLOUT)
        for fd, _ in events.poll(round(timeout * 1000)) if streams else ():
            if fd == outgoing:
                self.feed.send()
                continue
            stream = streams[fd]
            try:
                block = os.read(fd, 65536)
            except (BlockingIOError, InterruptedError):
                continue
            if not block:
                self.sources.remove(stream)
                stream.close()
            elif stream is self.process.stderr:
                self.diagnostic_bytes += len(block)
                self.tail = (self.tail + block)[-4096:]
            else:
                self.status = (self.status + block)[:_MAX_STATUS+1]
        if self.meter is not None and self.owner.active is self.ticket:
            try:
                updates = os.read(self.meter, 65536)
            except OSError:
                updates = b""
            if updates and len(updates) % _MOTION.size == 0:
                count, = _MOTION.unpack(updates[-_MOTION.size:])
                start, stop = self.ticket.action.span
                if (self.owner.last_progress or 0) < count <= (stop-start)*self.owner.plan.target.logical:
                    self.owner.progress(self.ticket, count)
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
            # An unavailable intent has already revoked this ticket. Only
            # exact-prefix recovery can persist that particular refusal.
            if self.owner.active is self.ticket:
                self.owner.complete_supervised_io(self.receiver, self.ticket, self.refusal, now)
            return
        method = self.ticket.action.method
        required = 0 if method == "read" else _READBACK.size if method == "readback" else 32
        if (status != 0 or len(self.status) < 3 or not self.leader_exited
                or len(self.status) != 3 + (required if self.status[2] else 0)
                or self.status[1] not in (1, 2) or self.status[2] not in (0, 1)):
            self.uncertain = True
            self.owner.observe_uncertain(self.ticket)
            return
        self.reaped = self.status[1]
        result = "ok" if self.status[2] == 1 and self.reaped == 1+self.held else "unknown"
        from .disposable import BindingChanged
        try:
            self.owner.binding.opened.handle._check()
            self.owner.binding.check(self.owner.plan.target)
            if result == "ok" and self.confirm is not None:
                self.confirm()
        except (BindingChanged, OSError, ValueError):
            result = "lost"
        if (result == "ok" and self.feed is not None and self.feed.pos != self.feed.end
                and method == "read"):
            result = "unknown"
        content = discrepancy = None
        if result == "ok" and required:
            from .model import Content
            if method == "readback":
                first, end, actual, expected = _READBACK.unpack(self.status[3:])
                lo, hi = self.ticket.action.span
                if (first, end) != (lo, hi):
                    chunk = _MAX_IO // self.owner.plan.target.logical
                    if not (lo <= first < end < hi and end-first == chunk
                            and (first-lo) % chunk == 0 and actual != expected):
                        self.uncertain = True
                        self.owner.observe_uncertain(self.ticket)
                        return
                    discrepancy = first, end
                content = Content(actual.hex(), "file-reader", expected.hex(), "file-checker")
            else:
                content = Content(self.status[3:].hex(), "file-writer")
        self.settled = True
        self.owner.complete_supervised_io(self.receiver, self.ticket, result, now, content=content,
                                          discrepancy=discrepancy)


def supervised_read(session, ticket, storage, *, hold=False, noise=0, cancelled=None):
    return _supervised(session, ticket, storage, False, hold, noise, cancelled)


def supervised_write(session, ticket, storage, *, hold=False, noise=0, cancelled=None):
    return _supervised(session, ticket, storage, True, hold, noise, cancelled)


# Capture the launcher's own module once. A long order must not reload a
# different worker protocol from an upgraded directory or portable archive.
_HELPER = None if __name__ == "__main__" else __spec__.loader.get_data(__file__)


def _helper(stack):
    """Pass only a read-only snapshot of the imported provider to the worker."""
    try:
        stage = os.fdopen(os.memfd_create("disktest-supervision"), "wb")
    except (AttributeError, OSError):
        stage = TemporaryFile()
    with stage:
        if stage.write(_HELPER) != len(_HELPER):
            raise OSError("incomplete worker program")
        stage.flush()
        fd = os.open("/proc/self/fd/%d" % stage.fileno(), os.O_RDONLY)
        stack.callback(os.close, fd)
    return fd


@contextmanager
def _supervised(session, ticket, storage, writing, hold, noise, cancelled):
    """No path or caller payload. Only fixture controls can delay a descendant."""
    from .disposable import BindingChanged, _DisposableFile
    from .file_provider import FileWorker
    from .geometry import block_unit
    session._check_ticket(ticket)
    methods = ("write", "pattern", "zero") if writing else ("read", "readback")
    if (type(storage) is not _DisposableFile or session.binding is None
            or session.binding.opened.handle is not storage or ticket.action.method not in methods
            or session.worker_sequence >= ticket.sequence):
        raise PermissionError("need an unclaimed and owned ordinary-file transfer")
    target = session.plan.target
    start, stop = ticket.action.span
    offset = start*target.logical
    length = (stop-start)*target.logical
    if (not block_unit(target.logical) or storage.capacity != target.blocks*target.logical or not 0 <= offset < offset+length <= storage.capacity
            or type(hold) is not bool or type(noise) is not int or not 0 <= noise <= _MAX_DIAGNOSTICS):
        raise ValueError("invalid file trial window")
    with ExitStack() as stack:
        receiver = session.claim_supervised_io(ticket)
        proc = None
        try:
            source = folder = pipe = -1
            feed = None
            digest = 0
            arm = confirm = None
            locks = session.binding.inherited()
            if ticket.action.method != "read":
                # Stage a fixed-size, range-bound description, never a full
                # pass. Only the isolated worker expands it to actual bytes.
                worker = FileWorker(session, storage)
                record = (struct.pack(">QQQI", offset, length, storage.capacity, target.logical)
                          + _recipe(worker, ticket.action.method, start, stop))
                digest = int.from_bytes(hashlib.sha256(record).digest(), "big")
                staged = stack.enter_context(TemporaryFile())
                if staged.write(record) != len(record):
                    raise OSError("short staging write")
                staged.flush()
                source = staged.fileno()
                locks += (source,)
            if writing:
                fd, folder, arm, confirm = stack.enter_context(storage._writer(offset, length))
            else:
                # A fresh read-only open would break our own write lease.
                # Keep the data description in the owner and give the helper
                # a non-I/O identity pin and only the read end of a pipe.
                leased = storage._check_image is not None
                fd = stack.enter_context(storage.reader(identity_only=leased))
                if leased:
                    feed = _PinnedRead(stack, storage, offset, length)
                    pipe = feed.reader.fileno()
                    locks += (pipe,)
                folder = storage._directory_fd
            locks += (folder,)
            # Separate untrusted UI hints from the exact settlement stream.
            meter, sender = None, -1
            if length > _MAX_IO:
                try:
                    meter, sender = os.pipe2(os.O_NONBLOCK | os.O_CLOEXEC)
                except OSError:
                    pass
                else:
                    stack.callback(os.close, meter)
                    stack.callback(os.close, sender)
                    locks += (sender,)
            helper = _helper(stack)
            # Popen installs the child's three pipes on 0..2. A process
            # started without a standard stream can own a private file there.
            # Keep that file description and its lease under a spare number
            # in both the argument vector and the inheritance list.
            aliases = {}
            for original in (fd,) + locks + (helper,):
                if 0 <= original < 3 and original not in aliases:
                    alias = fcntl.fcntl(original, fcntl.F_DUPFD_CLOEXEC, 3)
                    stack.callback(os.close, alias)
                    aliases[original] = alias
            if aliases:
                locks = tuple(aliases.get(item, item) for item in locks)
                fd, folder, source, sender, helper, pipe = (
                    aliases.get(item, item) for item in (fd, folder, source, sender, helper, pipe))
            args = (fd, offset, length, int(hold), noise, folder, storage.capacity, target.logical,
                    source, digest, sender, pipe)
            command = [sys.executable, "-I", "-B", "-S", "/proc/self/fd/%d" % helper, *map(str, args)]
            proc = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                    stderr=subprocess.PIPE, bufsize=0, start_new_session=True,
                                    close_fds=True, pass_fds=(fd,) + locks + (helper,))
            if feed is not None:
                feed.reader.close()
            job = Transfer(session, ticket, receiver, proc, hold, confirm, meter, feed)
        except (BindingChanged, OSError, ValueError) as error:
            # Even an unusable stream set belongs to the parent. No gate
            # has been sent. Closing stdin makes the isolated helper exit.
            if proc is not None:
                proc.stdin.close()
                proc.wait()
                proc.stdout.close()
                proc.stderr.close()
            status = "gate-lost" if isinstance(error, BindingChanged) else "not-started"
            session.complete_supervised_io(receiver, ticket, status, session.clock)
            raise
        try:
            session.binding.check(target)
            storage._check()
            job.refusal = "not-started"
            session.check_supervised_gate(receiver, ticket)
            # Poll before arming. A callback can handle End or lose the
            # journal or lease even when its return value is False.
            stop = cancelled is not None and cancelled()
            try:
                session.binding.check(target)
                storage._check()
                if writing and session.plan.order.scratch:
                    # A sample cannot erase evidence of a returned partition.
                    # Recheck the original child and both cleared windows
                    # after the last callback and before helper permission.
                    session.binding.check_scratch_end(session)
            except (BindingChanged, OSError, ValueError):
                job.refusal = "gate-lost"
                stop = True
            if not stop:
                try:
                    session.check_supervised_gate(receiver, ticket)
                except PermissionError:
                    if session.journal_failed:
                        raise
                    stop = True
            if not stop:
                try:
                    if arm is not None:
                        arm()
                    else:
                        storage._check()
                except BindingChanged:
                    job.refusal = "gate-lost"
                    stop = True
            if stop:
                proc.stdin.close()
                yield job
                return
            # After this point a failed delivery cannot prove non-submission.
            job.started = True
            if proc.stdin.write(b"g") != 1:
                raise OSError("unconfirmed gate delivery")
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
