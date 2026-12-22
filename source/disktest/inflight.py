"""Service the foreground while one direct request owns its buffers and descriptor.

Only the blocking call runs on a helper thread. No ticket, control, evidence
or settlement is delegated. Never detach, resubmit on a timer or abandon a
buffer on the way out. Outside an interactive session the caller runs inline.
"""
from contextvars import ContextVar
import os
import threading

POLL_SECONDS = 0.05
_current = ContextVar("direct_request", default=None)


def call(function, *args):
    lane = _current.get()
    if lane is None:
        return function(*args)
    return lane.invoke(function, args)


class Foreground:
    def __init__(self, service):
        self.service = service
        self.helper = None
        self.pool = None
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

    def invoke(self, function, args):
        from concurrent.futures import ThreadPoolExecutor, wait
        if self.busy:
            raise RuntimeError("one direct call is still active")
        self.busy = True
        try:
            if self.pool is None:
                self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="disktest-io")

            def perform():
                self.helper = threading.current_thread()
                return function(*args)

            result = self.pool.submit(perform)
            while not result.done():
                _, pending = wait((result,), timeout=POLL_SECONDS)
                if pending:
                    try:
                        self.service(live=True)
                    except Exception as exc:
                        raise RuntimeError("control panel interrupted during direct request") from exc
            # Without proof of a shared file table, join this helper before
            # the caller performs any further ownership or dispatch checks.
            if not self.helper.is_alive() or not _shared_files(self.helper.native_id):
                self.close()
            return result.result()
        except BaseException:
            # On a panel failure, join before even the buffer's context exits.
            self.close()
            raise
        finally:
            self.busy = False


def parked_helper(group, tid):
    """Only the exact idle thread whose file table is shared with this caller."""
    lane = _current.get()
    if lane is None or lane.busy or lane.helper is None or group != str(os.getpid()):
        return False
    helper = lane.helper
    return (tid == str(helper.native_id) and helper.is_alive()
            and _shared_files(helper.native_id) and helper.is_alive())


def _shared_files(tid):
    # Linux 6.12 include/uapi/linux/kcmp.h, scripts/syscall.tbl and
    # arch/x86/entry/syscalls/syscall_64.tbl. Match only the SAS LP64 ABIs.
    import ctypes
    import platform
    import sys
    syscall = {"x86_64": 312, "aarch64": 272}.get(platform.machine())
    if not syscall or sys.platform != "linux" or ctypes.sizeof(ctypes.c_long) != 8:
        return False
    kcmp_files = 2
    return ctypes.CDLL(None).syscall(syscall, threading.get_native_id(), tid, kcmp_files, 0, 0) == 0
