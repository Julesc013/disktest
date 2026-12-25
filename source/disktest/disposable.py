"""Linux regular-file reference for W14-03, scoped to fresh temporary storage.

A flock excludes cooperating writers. Reserved scratch orders also take a
kernel write lease against independent opens of this private regular file.
Neither mechanism establishes production block-device ownership.
A synced receipt records successful fsync on this
file during this context, with no promise about unobserved crash outcomes.
"""
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
import errno
import fcntl
import os
import signal
from pathlib import Path
import stat
import tempfile
from threading import RLock
from typing import Tuple


_MAX_TEST_BYTES = 16 * 1024 * 1024
_NAME = "target"


class BindingChanged(RuntimeError):
    """The original workspace or file can no longer be used for dispatch."""


# Only the provider that stopped before its first system call can return this.
UNISSUED = object()


class UncertainWrite(OSError):
    """The attempted byte interval may have changed without a synced receipt."""

    def __init__(self, span):
        self.span = span
        super().__init__("Unsettled write in byte interval [%d, %d)" % span)


@dataclass(frozen=True)
class SyncedWrite:
    span: Tuple[int, int]


def synced_write(receipt, span):
    """A completed request needs the provider's exact integer byte range."""
    return (type(receipt) is SyncedWrite and type(receipt.span) is tuple
            and len(receipt.span) == 2 and all(type(n) is int for n in receipt.span)
            and receipt.span == span)


def _identity(info):
    return info.st_dev, info.st_ino


def _remove_owned_file(directory_fd, binding):
    try:
        named = os.stat(_NAME, dir_fd=directory_fd, follow_symlinks=False)
        if _identity(named) == binding:
            os.unlink(_NAME, dir_fd=directory_fd)
    except FileNotFoundError:
        pass


def _remove_owned_directory(path, binding):
    try:
        named = path.lstat()
        if _identity(named) == binding and stat.S_ISDIR(named.st_mode):
            path.rmdir()
    except FileNotFoundError:
        pass
    except OSError as exc:
        if exc.errno not in (errno.ENOTEMPTY, errno.EEXIST):
            raise


@contextmanager
def image_lease(fd, revoke, *, settle=False):
    """One foreground owner of a private regular image. Never for block devices.

    https://man7.org/linux/man-pages/man2/F_SETLEASE.2const.html
    """
    previous = signal.getsignal(signal.SIGIO)
    if (previous not in (signal.SIG_DFL, signal.SIG_IGN)
            or signal.SIGIO in signal.pthread_sigmask(signal.SIG_BLOCK, ())
            or signal.SIGIO in signal.sigpending()):
        revoke()
        raise BindingChanged("image lease notification unavailable")
    held = broken = False

    def release():
        nonlocal held
        if held:
            held = False
            try:
                fcntl.fcntl(fd, fcntl.F_SETLEASE, fcntl.F_UNLCK)
            except BlockingIOError:
                revoke()
                if fcntl.fcntl(fd, fcntl.F_GETLEASE) != fcntl.F_UNLCK:
                    raise

    def conflict(*_):
        nonlocal broken
        broken = True
        revoke()
        # Do not release from the handler. An admitted request can still
        # be executing on another thread. Unwind the owner first.

    def check():
        # F_GETLEASE exposes a pending break before SIGIO delivery.
        if (fcntl.fcntl(fd, fcntl.F_GETLEASE) != fcntl.F_WRLCK
                or signal.getsignal(signal.SIGIO) is not conflict or broken):
            revoke()
            raise BindingChanged("image opened during submission")

    try:
        signal.signal(signal.SIGIO, conflict)
    except ValueError as exc:
        revoke()
        raise BindingChanged("image lease needs the foreground owner") from exc
    try:
        try:
            fcntl.fcntl(fd, fcntl.F_SETLEASE, fcntl.F_WRLCK)
            held = True
        except OSError as exc:
            revoke()
            raise BindingChanged("cannot isolate the submitted image write") from exc
        try:
            check()
            yield check
        finally:
            try:
                if settle:
                    check()
            finally:
                release()
    finally:
        if signal.getsignal(signal.SIGIO) is conflict:
            # A caller can block delivery after admission. Drain a pending
            # lease notification while we still own the handler, after the
            # kernel lease is gone. Leave the caller's current mask alone.
            if (signal.SIGIO in signal.pthread_sigmask(signal.SIG_BLOCK, ())
                    and signal.SIGIO in signal.sigpending()):
                signal.sigtimedwait({signal.SIGIO}, 0)
                revoke()
                broken = True
            signal.signal(signal.SIGIO, previous)
    if settle and broken:
        raise BindingChanged("image lease broken during settlement")


class _DisposableFile:
    def __init__(self, path, directory_fd, directory_id, file_fd, file_id, capacity):
        self._path = path
        self._directory_fd = directory_fd
        self._directory_id = directory_id
        self._file_fd = file_fd
        self._file_id = file_id
        self._capacity = capacity
        self._owner = os.geteuid()
        # A continuation observation may inspect the same file. A nested
        # write still sees the outstanding interval and cannot submit.
        self._lock = RLock()
        self._before_suffix = None
        self._check_image = None
        self._first_call = None
        self._invalid = False
        self._uncertain = None

    @property
    def path(self):
        return self._path

    def _span(self, offset, length):
        if (type(offset) is not int or type(length) is not int
                or offset < 0 or length < 1 or offset + length > self._capacity):
            raise ValueError("Requested bytes fall outside the disposable file")
        return offset, offset + length

    def _check(self):
        if self._invalid:
            raise BindingChanged("Disposable file context is closed or previously lost its binding")
        try:
            directory = self._path.parent.lstat()
            current = os.stat(_NAME, dir_fd=self._directory_fd, follow_symlinks=False)
            opened = os.fstat(self._file_fd)
        except OSError as exc:
            self._invalid = True
            raise BindingChanged("Could not observe the original disposable file") from exc
        if (_identity(directory) != self._directory_id or not stat.S_ISDIR(directory.st_mode)
                or stat.S_IMODE(directory.st_mode) != 0o700 or directory.st_uid != self._owner
                or _identity(current) != self._file_id or _identity(opened) != self._file_id
                or not stat.S_ISREG(opened.st_mode) or opened.st_uid != self._owner
                or stat.S_IMODE(opened.st_mode) != 0o600
                or opened.st_nlink != 1 or opened.st_size != self._capacity):
            self._invalid = True
            raise BindingChanged("Disposable workspace, file identity or geometry has changed")

        if self._check_image is not None:
            self._check_image()

    @property
    def capacity(self):
        return self._capacity

    @contextmanager
    def reader(self, *, identity_only=False):
        """An O_PATH handle can establish identity without opening for I/O."""
        with self._lock:
            self._check()
            if self._uncertain is not None:
                raise UncertainWrite(self._uncertain)
            access = os.O_PATH if identity_only else os.O_RDONLY | os.O_NONBLOCK
            fd = os.open(_NAME, access | os.O_NOFOLLOW, dir_fd=self._directory_fd)
            try:
                opened = os.fstat(fd)
                if not stat.S_ISREG(opened.st_mode) or _identity(opened) != self._file_id:
                    raise BindingChanged("read descriptor differs from the leased file")
                self._check()
                yield fd
            finally:
                os.close(fd)

    @contextmanager
    def _writer(self, offset, length):
        """One inherited description. Only the supervisor can confirm its span."""
        span = self._span(offset, length)
        with self._lock:
            self._check()
            if self._uncertain is not None:
                raise UncertainWrite(self._uncertain)
            def arm():
                self._check()
                self._uncertain = span
            def confirm():
                self._check()
                if self._uncertain is not span:
                    raise PermissionError("wrong disposable write interval")
                self._uncertain = None
            yield self._file_fd, self._directory_fd, arm, confirm

    def barrier(self):
        with self._lock:
            self._check()
            if self._uncertain is not None:
                raise UncertainWrite(self._uncertain)
            os.fsync(self._file_fd)
            self._check()

    def read(self, offset, length):
        self._span(offset, length)
        with self._lock:
            self._check()
            data = os.pread(self._file_fd, length, offset)
            self._check()
            if len(data) != length:
                raise OSError(errno.EIO, "Short read on the disposable file")
            return data

    def reread_input(self, offset, length, check_claim):
        """Observe the whole pending input through a different read interface."""
        span = self._span(offset, length)
        with self._lock:
            if self._first_call is None or self._uncertain != span:
                raise PermissionError("no pending file input")
            buffer = bytearray(length)
            done = 0
            while done < length:
                check_claim()
                self._check()
                n = os.preadv(self._file_fd, [memoryview(buffer)[done:]], offset+done)
                self._check()
                if type(n) is not int or not 0 < n <= length-done:
                    raise OSError(errno.EIO, "no valid progress while observing file input")
                done += n
            check_claim()
            return bytes(buffer)

    def submit(self, offset, data, first_call):
        """Scope the initial permission check to this transfer and worker."""
        with self._lock:
            if self._first_call is not None:
                raise PermissionError("nested file submission")
            self._first_call = first_call
            try:
                return self.write(offset, data)
            finally:
                self._first_call = None

    def write(self, offset, data):
        if type(data) is not bytes:
            raise ValueError("A disposable write requires immutable bytes")
        span = self._span(offset, len(data))
        with self._lock:
            self._check()
            if self._uncertain is not None:
                raise UncertainWrite(self._uncertain)
            self._uncertain = span
            before_suffix = self._before_suffix
            try:
                # Only the requested interval is relevant. Retain its
                # original contents so a short return cannot hide a change
                # to an earlier fragment or overwrite a changed suffix.
                failure = None
                try:
                    original = os.pread(self._file_fd, len(data), offset)
                except OSError as exc:
                    if self._first_call is None:
                        raise
                    original, failure = None, exc.errno
                self._check()
                if self._first_call is not None:
                    original = self._first_call(original, failure)
                    if original is UNISSUED:
                        # This owner witnessed refusal before any call. The
                        # session separately checks for simultaneous loss.
                        self._uncertain = None
                        return UNISSUED
                if type(original) is not bytes or len(original) != len(data):
                    raise OSError(errno.EIO, "Incomplete initial file observation")
                def confirm_input(end):
                    observed = os.pread(self._file_fd, len(data), span[0])
                    if (type(observed) is not bytes or len(observed) != len(data)
                            or memoryview(observed)[:end] != memoryview(data)[:end]
                            or memoryview(observed)[end:] != memoryview(original)[end:]):
                        raise OSError(errno.EIO, "file request changed before submission")

                # The admission callback can itself observe a changed image.
                # Pin the original through its return, even for the first call.
                if self._first_call is not None:
                    confirm_input(0)
                remaining = memoryview(data)
                while remaining:
                    if before_suffix is not self._before_suffix:
                        raise PermissionError("Disposable write lease changed")
                    self._check()
                    written = os.pwrite(self._file_fd, remaining, offset)
                    if type(written) is not int or not 0 < written <= len(remaining):
                        raise OSError(errno.EIO, "No valid write progress")
                    if written < len(remaining):
                        self._check()
                        end = offset + written - span[0]
                        confirm_input(end)
                        if before_suffix is not None:
                            before_suffix()
                            confirm_input(end)
                    offset += written
                    remaining = remaining[written:]
                self._check()
                os.fsync(self._file_fd)
                self._check()
            except (OSError, ValueError, BindingChanged) as exc:
                raise UncertainWrite(span) from exc
            self._uncertain = None
            return SyncedWrite(span)


@contextmanager
def disposable_file(capacity):
    """Create and lease a new private regular file with exactly capacity bytes.

    This API has no argument for paths, devices, or existing targets. A lost
    identity ends its dispatch authority. Uncertain write effects permit
    observation through the original binding and suspend all subsequent writes.
    """
    if type(capacity) is not int or not 0 < capacity <= _MAX_TEST_BYTES:
        raise ValueError("Disposable capacity must be an integer between 1 and 16 MiB")
    directory = Path(tempfile.mkdtemp(prefix="disktest-rc14-")).absolute()
    directory_id = _identity(directory.lstat())
    with ExitStack() as cleanup:
        cleanup.callback(_remove_owned_directory, directory, directory_id)
        directory_fd = os.open(directory, os.O_RDONLY | os.O_NOFOLLOW | os.O_DIRECTORY)
        cleanup.callback(os.close, directory_fd)
        folder = os.fstat(directory_fd)
        if (_identity(folder) != directory_id or stat.S_IMODE(folder.st_mode) != 0o700
                or folder.st_uid != os.geteuid()):
            raise BindingChanged("New workspace identity or permissions failed validation")
        file_fd = os.open(
            _NAME, os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=directory_fd)
        cleanup.callback(os.close, file_fd)
        initial = os.fstat(file_fd)
        file_id = _identity(initial)
        cleanup.callback(_remove_owned_file, directory_fd, file_id)
        if not stat.S_ISREG(initial.st_mode) or initial.st_nlink != 1:
            raise BindingChanged("New file is not an unaliased regular file")
        fcntl.flock(file_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        os.ftruncate(file_fd, capacity)
        target = _DisposableFile(directory / _NAME, directory_fd, directory_id, file_fd, file_id, capacity)
        target._check()
        try:
            yield target
        finally:
            with target._lock:
                target._invalid = True
