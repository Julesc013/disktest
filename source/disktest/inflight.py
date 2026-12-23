"""Service the foreground while one direct request owns its buffers and descriptor.

Only the blocking call runs on a helper thread. No ticket, control, evidence
or settlement is delegated. Never detach, resubmit on a timer or abandon a
buffer on the way out. Outside an interactive session the caller runs inline.
"""
from contextvars import ContextVar
import os
import threading
from time import monotonic

POLL_SECONDS = 0.05
_current = ContextVar("direct_request", default=None)


def call(function, *args, before=None, proc=None, observation=False):
    lane = _current.get()
    if lane is None:
        if before is not None:
            before()
        return function(*args)
    if observation and lane.observations is not None and before is None:
        return lane.observe(function, args)
    return lane.invoke(function, args, before, proc)


def between_batches():
    """Let the session owner serve a signal during CPU work, without I/O."""
    lane = _current.get()
    if lane is None or lane.busy:
        return
    if (lane.pending and lane.pending()) or monotonic() >= lane.refresh:
        lane._service()
        lane.refresh = monotonic() + POLL_SECONDS


def pause_preparation(session, ticket):
    """A pending choice can block here. No operation is awaiting settlement."""
    from .controls import Actor
    lane = _current.get()
    if lane is None or lane.busy or lane.pending is None:
        return
    while session.actor is Actor.PAUSE_REQUESTED:
        session.observe_paused(ticket, session.actor_revision)
        while session.actor is Actor.PAUSED:
            lane.service()
        if session.actor is Actor.RESUME_REQUESTED:
            session.observe_resumed(ticket, session.actor_revision)


class Foreground:
    def __init__(self, service, pending=None):
        self.pending = pending
        self.refresh = monotonic() + POLL_SECONDS
        self.service = service
        self.helper = None
        self.pool = self.observations = None
        self.busy = False

    def __enter__(self):
        self.token = _current.set(self)
        return self

    def __exit__(self, *exc):
        _current.reset(self.token)
        self.close()

    def close(self):
        if self.pool is not None:
            self.pool.shutdown(wait=True)
            self.pool = self.helper = None

    def _service(self):
        try:
            self.service(live=True)
        except Exception as exc:
            raise RuntimeError("control panel interrupted during direct request") from exc

    def _await(self, result):
        from concurrent.futures import wait
        while not result.done():
            _, pending = wait((result,), timeout=POLL_SECONDS)
            if pending:
                self._service()
        return result.result()

    def observe(self, function, args):
        # The owner is checking a waiting request. Use the same parked
        # helper for each required data-in command, one at a time.
        from concurrent.futures import Future
        result = Future()
        self.observations.put((result, function, args))
        return self._await(result)

    def invoke(self, function, args, before, proc):
        from concurrent.futures import ThreadPoolExecutor
        from queue import Queue
        if self.busy:
            raise RuntimeError("one direct call is still active")
        self.busy = True
        try:
            if self.pool is None:
                self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="disktest-io")

            ready, commands = threading.Event(), Queue(maxsize=1)
            admitted = inline = False

            def perform():
                self.helper = threading.current_thread()
                if before is not None:
                    ready.set()
                    for future, observe, values in iter(commands.get, None):
                        try:
                            future.set_result(observe(*values))
                        except BaseException as exc:
                            future.set_exception(exc)
                    if not admitted:
                        return
                return function(*args)

            # A queued task cannot submit an effect. The owner makes the
            # final decision after the helper is present and waiting.
            try:
                result = self.pool.submit(perform)
                if before is not None:
                    while not ready.wait(POLL_SECONDS):
                        if result.done():
                            raise RuntimeError("direct helper unavailable")
                        self._service()
                    # Never excuse an unproven handle in a visible task. On
                    # such a host retire the helper before the final checks.
                    tid = self.helper.native_id
                    inline = (proc is not None and not _shared_files(tid)
                              and (proc/str(os.getpid())/"task"/str(tid)).exists())
                    if not inline:
                        self.observations = commands
                        before()
                        admitted = True
            finally:
                self.observations = None
                commands.put(None)
            value = self._await(result)
            # Without proof of a shared file table, join this helper before
            # the caller performs any further ownership or dispatch checks.
            if not self.helper.is_alive() or not _shared_files(self.helper.native_id):
                self.close()
            if inline:
                self.close()
                token = _current.set(None)
                try:
                    before()
                    return function(*args)
                finally:
                    _current.reset(token)
            return value
        except BaseException:
            # On a panel failure, join before even the buffer's context exits.
            self.close()
            raise
        finally:
            self.busy = False


def parked_helper(group, tid):
    """Only the exact idle thread whose file table is shared with this caller."""
    lane = _current.get()
    if (lane is None or (lane.busy and lane.observations is None)
            or lane.helper is None or group != str(os.getpid())):
        return False
    helper = lane.helper
    return (tid == str(helper.native_id) and helper.is_alive()
            and _shared_files(helper.native_id) and helper.is_alive())


def _shared_files(tid):
    # Linux 6.12 include/uapi/linux/kcmp.h, scripts/syscall.tbl and
    # arch/x86/entry/syscalls/syscall_64.tbl. Match only the SAS LP64 ABIs.
    import ctypes
    import errno
    import platform
    import sys
    syscall = {"x86_64": 312, "aarch64": 272}.get(platform.machine())
    if not syscall or sys.platform != "linux" or ctypes.sizeof(ctypes.c_long) != 8:
        return False
    kcmp_files = 2
    compare = ctypes.CDLL(None, use_errno=True).syscall
    previous = ctypes.set_errno(0)
    try:
        result = compare(syscall, threading.get_native_id(), tid, kcmp_files, 0, 0)
        if result != -1 or ctypes.get_errno() != errno.ENOSYS:
            return result == 0
    finally:
        ctypes.set_errno(previous)

    # On a kernel without kcmp, look for an object that could not have
    # existed when the helper was parked. A copied descriptor table can
    # match all the old fd numbers but cannot inherit this fresh memfd.
    # Only the caller opens it. Never ask a task to open or read a device.
    if not hasattr(os, "memfd_create"):
        return False
    try:
        fd = os.memfd_create("disktest-files", os.MFD_CLOEXEC)
        try:
            other = os.stat("/proc/self/task/%d/fd/%d" % (tid, fd))
            return os.path.samestat(other, os.fstat(fd))
        finally:
            os.close(fd)
    except OSError:
        return False
