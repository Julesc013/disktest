"""Cooperative target and controller leases."""
import contextlib
import fcntl
import hashlib
import os
import re
import stat
from pathlib import Path

from . import disk_health
from . import runtime_errors


class Ownership:
    """Control files only. Never unlink a lock or explicitly unlock inherited FDs."""
    # Keep the legacy namespace: old and renamed releases must contend for one lock.
    def __init__(self, key, directory="/run/drivecheck", require_root=True):
        self.key, self.directory, self.require_root = key, directory, require_root
        self.fd = None

    def acquire(self):
        if not self.key:
            raise runtime_errors.AuthorityConflict("No trustworthy physical identity for ownership")
        if self.require_root and os.geteuid() != 0:
            raise runtime_errors.CheckError("Live qualification requires root; no automatic elevation")
        directory = Path(self.directory)
        try:
            directory.mkdir(mode=0o700, parents=False)
        except FileExistsError:
            pass
        st = directory.lstat()
        expected_uid = 0 if self.require_root else os.geteuid()
        if not stat.S_ISDIR(st.st_mode) or st.st_uid != expected_uid or st.st_mode & 0o022:
            raise runtime_errors.AuthorityConflict("Unsafe ownership directory: " + self.directory)
        name = hashlib.sha256(self.key.encode()).hexdigest() + ".lock"
        flags = os.O_CREAT | os.O_RDWR | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
        fd = os.open(str(directory / name), flags, 0o600)
        fst = os.fstat(fd)
        if not stat.S_ISREG(fst.st_mode) or fst.st_uid != expected_uid or fst.st_nlink != 1:
            os.close(fd)
            raise runtime_errors.AuthorityConflict("Unsafe ownership file")
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            os.close(fd)
            raise runtime_errors.TargetStateStop("consumer-conflict", "Another job already owns this physical device/controller")
        self.fd = fd
        return fd

    def close(self):
        if self.fd is not None:
            descriptor = self.fd
            # A failed close can already have released the numeric descriptor.
            # Retire ownership before attempting it; a later cleanup must never
            # close a newly reused number.
            self.fd = None
            os.close(descriptor)

    def __enter__(self):
        self.acquire()
        return self

    def __exit__(self, *args):
        self.close()


class OwnershipSet:
    """Cumulative nonblocking leases, from early kernel identity to stable ID.

    Kernel-node scope prevents two new versions probing the same live endpoint;
    canonical identity covers aliases. The unchanged legacy key also coordinates
    qualification with older releases. Acquisition never waits holding a queue.
    """
    def __init__(self, runner, directory="/run/drivecheck", require_root=True):
        self.runner, self.directory, self.require_root = runner, directory, require_root
        self.locks = {}
        self.anchor = None

    def claim(self, device, stable=False):
        anchor = (device.sys_path, device.major_minor, device.diskseq)
        if self.anchor is not None and self.anchor != anchor:
            raise runtime_errors.IdentityConflict("Device instance changed while discovery ownership was held")
        keys = {"kernel-node:" + device.major_minor}
        if device.sys_path:
            # SCSI block/generic endpoints share the /device directory.
            physical = device.sys_path.split("/block/", 1)[0]
            keys.add("kernel-physical:" + physical)
        if device.controller:
            keys.add("kernel-controller:" + device.controller)
        canonical = disk_health.normalized_wwn(device.wwn)
        if canonical:
            keys.add("canonical-unit:" + canonical)
        if stable and device.unique_id():
            keys.add(device.lock_key())
        acquired = []
        try:
            for key in sorted(keys - self.locks.keys()):
                lock = Ownership(key, self.directory, self.require_root)
                fd = lock.acquire()
                self.locks[key] = lock
                self.runner.pass_fds.append(fd)
                acquired.append(key)
        except BaseException:
            for key in reversed(acquired):
                lock = self.locks.pop(key)
                if lock.fd in self.runner.pass_fds:
                    self.runner.pass_fds.remove(lock.fd)
                lock.close()
            raise
        self.anchor = anchor

    def close(self):
        owned = list(reversed(list(self.locks.values())))
        self.locks.clear()
        self.anchor = None
        errors = []
        for lock in owned:
            if lock.fd in self.runner.pass_fds:
                self.runner.pass_fds.remove(lock.fd)
            try:
                lock.close()
            except BaseException as exc:
                errors.append(exc)
        if errors:
            raise runtime_errors.FinalizationError("One or more ownership leases could not be closed", errors) from errors[0]


def controller_scope(device):
    """Nearest kernel PCI endpoint, or an explicit local SCSI host.

    This key can pace competing work. It cannot prove a cause, device identity
    or permission. A shared upstream bridge is not a single controller.
    """
    parts = Path(device.sys_path).parts
    if (parts[:3] != ("/", "sys", "devices") or ".." in parts
            or "virtual" in parts or "SYNTHETIC" in parts):
        return ""
    for part in reversed(parts):
        if re.fullmatch(r"[0-9a-fA-F]{4}:[0-9a-fA-F]{2}:[0-9a-fA-F]{2}\.[0-7]", part):
            return part.lower()
    return next((part for part in reversed(parts) if re.fullmatch(r"host[0-9]+", part)), "")


def probe_turn(device, simulated):
    key = controller_scope(device)
    if simulated or not key:
        return contextlib.nullcontext()
    return ProbeTurn(key)


def layout_turn(device, simulated):
    """Only partition publication and removal share this controller queue."""
    key = controller_scope(device)
    if simulated or not key:
        return contextlib.nullcontext()
    return ProbeTurn("layout:" + key)


class ProbeBackoff:
    """Short waits near admission, bounded load on slow controllers.

    One instance per turn. An unavailable mutex is not progress. Only a
    newly measured position can reset the backoff. Neither the ticket nor
    this delay establishes eligibility or changes a deadline.
    """
    def __init__(self):
        self.position = None
        self.delay = 0.0

    def next_delay(self, ahead, ticket):
        if not self.delay or (ahead is not None and ahead != self.position):
            self.position = ahead
            # Spread nearby tickets over seven phases. A waiter with one
            # predecessor starts at 16–22 ms. Long waits return to 250 ms.
            self.delay = min(0.25, (16 * (ahead or 1) + int(ticket or 0) % 7) / 1000)
        else:
            self.delay = min(0.25, self.delay * 2)
        return self.delay


class ProbeTurn:
    """Cooperative FIFO for a controller operation, separate from target ownership.

    The boot-local directory mutex protects only nonblocking queue maintenance.
    Each ticket remains live until its last inherited descriptor closes. No
    elapsed timeout or PID comparison is evidence that an actor disappeared.
    """
    def __init__(self, key, directory="/run/drivecheck", require_root=True):
        self.key = key
        self.root = Path(directory)
        self.uid = 0 if require_root else os.geteuid()
        self.name = "probes-" + hashlib.sha256(key.encode()).hexdigest()
        self.fd = self.parent = None
        self.ticket = ""

    def _directory(self, fd):
        info = os.fstat(fd)
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != self.uid or info.st_mode & 0o022:
            raise runtime_errors.CheckError("Unsafe controller queue directory")
        return info.st_dev, info.st_ino

    def __enter__(self):
        if not self.key or os.geteuid() != self.uid:
            raise runtime_errors.CheckError("Missing local controller or verified account")
        flags = os.O_DIRECTORY | os.O_RDONLY | os.O_CLOEXEC | os.O_NOFOLLOW
        root = os.open(self.root, flags)
        try:
            self._directory(root)
            try:
                os.mkdir(self.name, 0o700, dir_fd=root)
            except FileExistsError:
                pass
            self.parent = os.open(self.name, flags, dir_fd=root)
            try:
                self._directory(self.parent)
            except BaseException:
                self.close()
                raise
        finally:
            os.close(root)
        return self

    def _check_ticket(self, fd, name):
        info = os.fstat(fd)
        entry = os.stat(name, dir_fd=self.parent, follow_symlinks=False)
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != self.uid
                or stat.S_IMODE(info.st_mode) != 0o600 or info.st_nlink != 1 or info.st_size
                or (entry.st_dev, entry.st_ino) != (info.st_dev, info.st_ino)):
            raise runtime_errors.CheckError("Untrusted controller probe ticket")

    def ahead(self):
        """Return the number waiting ahead, or None for a busy queue mutex."""
        if (self.parent is None or os.readlink("/proc/self/fd/" + str(self.parent)) != str(self.root / self.name)
                or self._directory(self.parent) != self._path_identity()):
            raise runtime_errors.CheckError("Controller queue moved")
        try:
            fcntl.flock(self.parent, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return None
        try:
            names = sorted(os.listdir(self.parent))
            if any(not re.fullmatch("[0-9]{20}", name) for name in names):
                raise runtime_errors.CheckError("Unknown controller queue entry")
            if self.ticket and self.ticket not in names:
                raise runtime_errors.CheckError("Missing controller probe ticket")
            if self.fd is not None:
                self._check_ticket(self.fd, self.ticket)
            ahead = 0
            flags = os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC
            for name in names:
                if name == self.ticket:
                    break
                other = os.open(name, flags, dir_fd=self.parent)
                try:
                    self._check_ticket(other, name)
                    try:
                        fcntl.flock(other, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    except BlockingIOError:
                        ahead += 1
                    else:
                        # Every participant has released this empty ticket.
                        os.unlink(name, dir_fd=self.parent)
                finally:
                    os.close(other)
            if not self.ticket:
                sequence = int(names[-1]) + 1 if names and ahead else 1
                if sequence >= 10 ** 20:
                    raise runtime_errors.CheckError("Invalid controller ticket sequence")
                self.ticket = "%020d" % sequence
                self.fd = os.open(self.ticket, flags | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=self.parent)
                fcntl.flock(self.fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                self._check_ticket(self.fd, self.ticket)
            return ahead
        finally:
            fcntl.flock(self.parent, fcntl.LOCK_UN)

    def _path_identity(self):
        info = os.stat(self.root / self.name, follow_symlinks=False)
        return info.st_dev, info.st_ino

    def close(self):
        fd, self.fd = self.fd, None
        parent, self.parent = self.parent, None
        try:
            if fd is not None:
                os.close(fd)
        finally:
            if parent is not None:
                os.close(parent)

    def __exit__(self, *args):
        self.close()
