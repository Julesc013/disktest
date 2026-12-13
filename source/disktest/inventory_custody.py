"""Shared advisory-provider custody, used by the common runtime and launcher.

A dedicated single-purpose supervisor owns its descendants until ECHILD. It
must not be run in a process owning unrelated children (e.g. the journal).
Stable pidfd child checks precede signals; a missing prerequisite is not a
successful observation. Provider output is bounded and does not confer target
authority.
"""
import base64
import ctypes
import errno
import os
from pathlib import Path
import selectors
import signal
import stat
import subprocess
import sys
import time

REENTRY = "DISKTEST_LAUNCH_DEPTH"


class LaunchError(Exception):
    pass


class InventoryCancelled(LaunchError):
    def __init__(self, signum):
        self.signum = signum
        super().__init__("Inventory cancelled")


class UnknownActivity(LaunchError):
    pass


class InventoryUnavailable(LaunchError):
    """A supervision capability failed before any provider was launched."""


def set_subreaper(enabled):
    """Linux child custody includes grandchildren that detach their session."""
    if not sys.platform.startswith("linux"):
        raise LaunchError("Supervised inventory requires Linux; use direct engine launch")
    libc = ctypes.CDLL(None, use_errno=True)
    if libc.prctl(36, int(bool(enabled)), 0, 0, 0) != 0:
        raise LaunchError("Cannot establish inventory child custody: " + os.strerror(ctypes.get_errno()))


def _libc_pidfd_call(name, number, arguments):
    """Python 3.8 adapter; never degrade stable handles to numeric kill()."""
    if not sys.platform.startswith("linux"):
        raise OSError(errno.ENOSYS, "pidfd supervision requires Linux")
    libc = ctypes.CDLL(None, use_errno=True)
    function = getattr(libc, name, None)
    if function is not None:
        function.argtypes = [type(value) for value in arguments]
        function.restype = ctypes.c_int
        result = function(*arguments)
    else:
        # These numbers are shared by the Linux x86-64 and asm-generic AArch64
        # ABIs. Other ABIs need a libc/Python wrapper or explicit qualification.
        if os.uname().machine not in ("x86_64", "aarch64") or ctypes.sizeof(ctypes.c_void_p) != 8:
            raise OSError(errno.ENOSYS, "No qualified pidfd syscall adapter for this architecture")
        function = libc.syscall
        function.restype = ctypes.c_long
        result = function(ctypes.c_long(number), *arguments)
    if result < 0:
        code = ctypes.get_errno()
        raise OSError(code, os.strerror(code))
    return int(result)


def pidfd_open(pid):
    function = getattr(os, "pidfd_open", None)
    if function is not None:
        return function(pid, 0)
    return _libc_pidfd_call("pidfd_open", 434, (ctypes.c_int(pid), ctypes.c_uint(0)))


def pidfd_send_signal(descriptor, signum):
    function = getattr(signal, "pidfd_send_signal", None)
    if function is not None:
        function(descriptor, signum, None, 0)
        return
    _libc_pidfd_call("pidfd_send_signal", 424,
                    (ctypes.c_int(descriptor), ctypes.c_int(signum), ctypes.c_void_p(), ctypes.c_uint(0)))


def child_status(descriptor):
    # P_PIDFD is Linux idtype value 3; Python 3.8 lacks the named constant.
    return os.waitid(getattr(os, "P_PIDFD", 3), descriptor, os.WEXITED | os.WNOHANG | os.WNOWAIT)


def require_pidfd_custody():
    """Prove the handle and kernel child check before releasing a provider."""
    descriptor = None
    try:
        descriptor = pidfd_open(os.getpid())
        pidfd_send_signal(descriptor, 0)
        try:
            child_status(descriptor)
        except ChildProcessError:
            return  # The launcher cannot be its own child.
        raise InventoryUnavailable("Kernel pidfd child ownership check returned an invalid result")
    except (OSError, AttributeError) as error:
        raise InventoryUnavailable("Supervised inventory requires usable pidfd open, signal and child-wait support; "
                                   "use a direct engine invocation: " + str(error)) from error
    finally:
        if descriptor is not None:
            os.close(descriptor)


def signal_owned_child(pid, expected, signum):
    """Signal only a kernel-confirmed direct/adopted child through its handle.

    A PPID snapshot locates candidates but never authorizes a signal. Indirect
    descendants become direct children after their parent exits under subreaper
    custody. A blocked parent may prevent that adoption and causes an explicit
    unresolved-activity refusal, rather than a race-prone numeric signal.
    """
    descriptor = None
    try:
        descriptor = pidfd_open(pid)
        try:
            ended = child_status(descriptor)
        except ChildProcessError:
            return False
        current = process_record(pid)
        if current is None or current[1] != expected[1]:
            return False
        if ended is not None:
            return True  # Keep waitable exit status for the supervisor's reap.
        pidfd_send_signal(descriptor, signum)
        if signum == signal.SIGTERM:
            # Queue termination before resuming a stopped process.
            pidfd_send_signal(descriptor, signal.SIGCONT)
        return True
    except ProcessLookupError:
        return False
    except (OSError, AttributeError) as error:
        raise UnknownActivity("Cannot signal owned inventory activity through its pidfd: " + str(error)) from error
    finally:
        if descriptor is not None:
            os.close(descriptor)


def process_record(pid):
    try:
        fields = Path("/proc/%s/stat" % pid).read_text().rsplit(")", 1)[1].split()
        return int(fields[1]), int(fields[19]), fields[0]
    except FileNotFoundError:
        return None
    except (OSError, ValueError, IndexError) as error:
        raise UnknownActivity("Cannot observe owned inventory process %s" % pid) from error


def owned_processes():
    """Bounded PPID observation; kernel waitpid decides whether children remain.

    /proc/PID/task/PID/children is optional in Linux configurations. Its absence
    must never be interpreted as an empty process tree. PPID snapshots locate
    candidates for kernel child/handle checks; only ECHILD establishes reaped
    completion.
    """
    records = {}
    try:
        entries = list(Path("/proc").iterdir())
    except OSError as error:
        raise UnknownActivity("Inventory process observation is unavailable") from error
    if len(entries) > 100000:
        raise UnknownActivity("Inventory process observation exceeded its bound")
    for path in entries:
        if path.name.isdigit():
            try:
                record = process_record(int(path.name))
            except UnknownActivity:
                # An unrelated hidden process is not a provider. A hidden
                # owned child still prevents completion through waitpid and
                # therefore ends in an explicit unresolved-activity refusal.
                continue
            if record is not None:
                records[int(path.name)] = record
    found, parents = {}, {os.getpid()}
    while True:
        additions = {pid: record for pid, record in records.items()
                     if pid not in found and record[0] in parents}
        if not additions:
            break
        found.update(additions)
        parents.update(additions)
        if len(found) > 1024:
            raise UnknownActivity("Inventory provider exceeded the supported process limit")
    return found


def status_code(status):
    if os.WIFEXITED(status):
        return os.WEXITSTATUS(status)
    if os.WIFSIGNALED(status):
        return 128 + os.WTERMSIG(status)
    return 125


class InventorySupervisor:
    """Dedicated subreaper: no next route until all owned actors are reaped."""
    def __init__(self, seconds):
        self.deadline = time.monotonic() + seconds
        self.cancelled = 0
        self.handlers = {}
        self.statuses = {}
        self.children_present = False

    def __enter__(self):
        require_pidfd_custody()
        try:
            set_subreaper(True)
        except LaunchError as error:
            raise InventoryUnavailable(str(error)) from error
        for signum in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            self.handlers[signum] = signal.signal(signum, self.on_signal)
        return self

    def on_signal(self, signum, _frame):
        if signum != signal.SIGINT or not self.cancelled:
            self.cancelled = signum

    def reap(self):
        while True:
            try:
                pid, status = os.waitpid(-1, os.WNOHANG)
            except ChildProcessError:
                self.children_present = False
                break
            except InterruptedError:
                continue
            if not pid:
                self.children_present = True
                break
            # Preserve the route leader's first reaped status even if its
            # numeric PID is later reused by another descendant in this route.
            self.statuses.setdefault(pid, status_code(status))

    def stop(self):
        deadline = time.monotonic() + 2.0
        kill_at = time.monotonic() + 0.6
        while True:
            self.reap()
            actors = owned_processes()
            if not actors and not self.children_present:
                return
            signum = signal.SIGKILL if time.monotonic() >= kill_at else signal.SIGTERM
            for pid, record in actors.items():
                signal_owned_child(pid, record, signum)
            if time.monotonic() >= deadline:
                raise UnknownActivity("Inventory activity remains unresolved; DiskTest was not started")
            time.sleep(0.02)

    def wait(self, pid, route_seconds):
        deadline = min(self.deadline, time.monotonic() + route_seconds)
        while True:
            self.reap()
            actors = owned_processes()
            if self.cancelled:
                self.stop()
                raise InventoryCancelled(self.cancelled)
            if not actors and not self.children_present:
                if pid not in self.statuses:
                    raise UnknownActivity("Inventory result was lost; DiskTest was not started")
                return self.statuses[pid]
            if time.monotonic() >= deadline:
                self.stop()
                return 124
            time.sleep(0.02)

    def run(self, argv, seconds):
        if time.monotonic() >= self.deadline:
            return 124
        self.statuses.clear()
        env = os.environ.copy()
        env[REENTRY] = "1"
        try:
            child = subprocess.Popen(argv, stdin=subprocess.DEVNULL, env=env,
                                     start_new_session=True, close_fds=True)
        except OSError:
            return 127
        try:
            result = self.wait(child.pid, seconds)
            child.returncode = result
            return result
        finally:
            if child.pid in self.statuses:
                child.returncode = self.statuses[child.pid]

    def run_capture(self, argv, seconds, environment, identity=None, limit=256 * 1024):
        """Capture literal-argv advisory output while retaining descendant custody.

        This runs inside a dedicated subreaper helper. The caller may only
        accept a settled receipt from that helper; missing/partial receipts
        are not compatibility failures. A bounded overflow stops the provider
        rather than allowing an unbounded local-I/O message.
        """
        if os.geteuid() == 0 and (identity is None or
                any(type(value) is not int or value <= 0 for value in identity) or len(identity) != 2):
            raise InventoryUnavailable("No ordinary account available for external advisory inventory")
        self.statuses.clear()
        deadline = min(self.deadline, time.monotonic() + seconds)
        if self.cancelled:
            raise InventoryCancelled(self.cancelled)
        streams = {name: bytearray() for name in ("stdout", "stderr")}
        launched, truncated, status = False, False, "not-launched"
        code, reason = 127, ""
        child = None
        selector = selectors.DefaultSelector()
        def become_ordinary_account():
            # The dedicated helper is single-threaded. External inventory
            # never runs with the elevated storage authority. No supplementary
            # administrator/storage groups or inherited application FDs.
            if identity is not None:
                uid, gid = identity
                os.setgroups([])
                os.setgid(gid)
                os.setuid(uid)
            # External advisory code cannot regain authority through set-id
            # or file-capability executables.
            libc = ctypes.CDLL(None, use_errno=True)
            if libc.prctl(38, 1, 0, 0, 0) != 0:
                raise OSError(ctypes.get_errno(), "Cannot restrict advisory privilege transitions")
            os.umask(0o077)
        try:
            try:
                child = subprocess.Popen(argv, stdin=subprocess.DEVNULL,
                    stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=environment,
                    start_new_session=True, close_fds=True, cwd=environment.get("HOME") or os.sep,
                    preexec_fn=become_ordinary_account)
            except OSError as exc:
                reason = str(exc)
            if child is not None:
                launched = True
                for name in streams:
                    pipe = getattr(child, name)
                    os.set_blocking(pipe.fileno(), False)
                    selector.register(pipe, selectors.EVENT_READ, name)
                settled_at = None
                while True:
                    now = time.monotonic()
                    self.reap()
                    actors = owned_processes()
                    if self.cancelled:
                        self.stop()
                        status, code = "cancelled", 128 + self.cancelled
                        break
                    if not actors and not self.children_present:
                        if child.pid not in self.statuses:
                            raise UnknownActivity("Inventory provider exit status was not retained")
                        if settled_at is None:
                            settled_at = now
                        if not selector.get_map():
                            code = self.statuses[child.pid]
                            status = "completed" if code == 0 else "failed"
                            break
                        if now - settled_at > .25:
                            raise UnknownActivity("Advisory provider output has not settled after child exit")
                    if settled_at is None and now >= deadline:
                        self.stop()
                        status, code = "timeout", 124
                        break
                    for key, _mask in selector.select(.02):
                        try:
                            data = os.read(key.fileobj.fileno(), 65536)
                        except BlockingIOError:
                            continue
                        if not data:
                            selector.unregister(key.fileobj)
                            continue
                        remaining = limit - sum(len(buf) for buf in streams.values())
                        streams[key.data].extend(data[:remaining])
                        if len(data) > remaining:
                            truncated = True
                            self.stop()
                            status, code = "output-limit", 125
                            break
                    if truncated:
                        break
                # A timeout/cancel may leave bounded pipe data after all
                # descendants were reaped. Retain it once, without crediting
                # complete observation or waiting indefinitely for output.
                end = time.monotonic() + .25
                while selector.get_map() and time.monotonic() < end:
                    for key, _mask in selector.select(.01):
                        try:
                            data = os.read(key.fileobj.fileno(), 65536)
                        except BlockingIOError:
                            continue
                        if not data:
                            selector.unregister(key.fileobj)
                            continue
                        remaining = limit - sum(len(buf) for buf in streams.values())
                        streams[key.data].extend(data[:remaining])
                        truncated = truncated or len(data) > remaining
                self.reap()
                if self.children_present or owned_processes() or selector.get_map():
                    raise UnknownActivity("Inventory provider custody/output remains unresolved")
                child.returncode = self.statuses.get(child.pid, code)
        finally:
            selector.close()
            if child is not None:
                for name in streams:
                    getattr(child, name).close()
                if child.pid in self.statuses:
                    child.returncode = self.statuses[child.pid]
        return {"status": status, "returncode": code, "launched": launched,
                "settled": True, "truncated": truncated, "reason": reason,
                "streams": {name: base64.b64encode(bytes(data)).decode("ascii")
                            for name, data in streams.items()}}

    def adopt(self, pid, gate, seconds):
        self.statuses.clear()
        record = process_record(pid)
        if record is None or record[0] != os.getpid():
            raise LaunchError("Shell inventory provider is not this launcher's child")
        gate = Path(gate)
        info, parent = gate.lstat(), gate.parent.stat()
        if (not stat.S_ISFIFO(info.st_mode) or info.st_uid != os.getuid() or
                parent.st_uid != os.getuid() or parent.st_mode & 0o077 or gate.is_symlink()):
            raise LaunchError("Unsafe shell inventory handshake")
        # The inherited shell child has performed no provider work: it is
        # blocked at this FIFO until subreaper custody and handlers exist.
        os.setpgid(pid, pid)
        try:
            while True:
                try:
                    descriptor = os.open(str(gate), os.O_WRONLY | os.O_NONBLOCK)
                    break
                except OSError as error:
                    if error.errno != errno.ENXIO or time.monotonic() >= self.deadline or self.cancelled:
                        raise
                    time.sleep(0.01)
            try:
                os.write(descriptor, b"go\n")
            finally:
                os.close(descriptor)
            return self.wait(pid, seconds)
        finally:
            gate.unlink(missing_ok=True)
            try:
                gate.parent.rmdir()
            except OSError:
                pass

    def __exit__(self, kind, error, traceback):
        try:
            self.reap()
            if self.children_present or owned_processes():
                self.stop()
        finally:
            for signum, handler in self.handlers.items():
                signal.signal(signum, handler)
            set_subreaper(False)
