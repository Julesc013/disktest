"""Cooperative target and controller leases."""
import fcntl
import hashlib
import os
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
