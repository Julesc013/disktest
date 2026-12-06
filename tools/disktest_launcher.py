#!/usr/bin/env python3
"""Optional advisory inventory before DiskTest; the engine retains all authority.

Only bare interactive calls list inventory by default. No update, installation,
privilege escalation or device selection is performed by this launcher.
"""
import argparse
import ctypes
import errno
import json
import os
from pathlib import Path
import select
import signal
import stat
import subprocess
import sys
import time


SCHEMA = 2
REENTRY = "DISKTEST_LAUNCH_DEPTH"
ADVISORY_DEFAULT = "DISKTEST_ADVISORY_DEFAULT"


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


def trusted_path(path, executable=False):
    """Root may use only root-owned paths with no replaceable ancestor."""
    path = Path(path).absolute()
    try:
        resolved = path.resolve(strict=True)
        if not resolved.is_file():
            return False
        for item in (path, resolved):
            for parent in (item,) + tuple(item.parents):
                # Following a link first would trust its target's owner while
                # an unprivileged owner could still replace the lexical link
                # under a sticky directory. Check each link itself as well as
                # the fully resolved target and its ancestors.
                info = parent.lstat()
                if info.st_uid != 0:
                    return False
                if stat.S_ISLNK(info.st_mode):
                    continue  # Link mode bits do not grant replacement rights.
                if info.st_mode & 0o022:
                    # Root-owned entries beneath a root-owned sticky directory
                    # cannot be renamed by an unrelated user (for example /tmp).
                    if not (parent != item and stat.S_ISDIR(info.st_mode) and info.st_mode & stat.S_ISVTX):
                        return False
        return not executable or os.access(str(resolved), os.X_OK)
    except (OSError, RuntimeError):
        return False


def absolute_from(base, value):
    if not isinstance(value, str) or not value or "\0" in value:
        raise LaunchError("Invalid configured path")
    value = Path(value).expanduser()
    return str((base / value).absolute()) if not value.is_absolute() else str(value)


def load_config(path=None):
    base = Path(__file__).resolve().parent.parent
    data = {"schema": SCHEMA, "engine": str(base / "disktest.py"),
            "interpreter": sys.executable, "inventory": False, "core_inventory": "auto",
            "inventory_seconds": 10.0, "provider": None}
    if path is None:
        return data
    path = Path(path).absolute()
    if os.geteuid() == 0 and not trusted_path(path):
        raise LaunchError("Elevated launch requires an administrator-owned configuration")
    try:
        raw = path.read_bytes()
        if len(raw) > 65536:
            raise ValueError("configuration exceeds 64 KiB")
        incoming = json.loads(raw.decode("utf-8"))
    except (OSError, UnicodeError, ValueError) as error:
        raise LaunchError("Cannot read launcher configuration: " + str(error)) from error
    if not isinstance(incoming, dict) or set(incoming) - set(data):
        raise LaunchError("Unsupported launcher configuration schema or fields")
    schema = incoming.get("schema")
    if (type(schema) is not int or schema not in (1, SCHEMA) or
            ("core_inventory" in incoming) != (schema == SCHEMA)):
        raise LaunchError("Unsupported launcher configuration schema or fields")
    data.update(incoming)
    if data["core_inventory"] not in ("auto", "none"):
        raise LaunchError("Invalid startup advisory inventory preference")
    for key in ("engine", "interpreter"):
        data[key] = absolute_from(path.parent, data[key])
    if type(data["inventory"]) is not bool:
        raise LaunchError("Inventory preference must be a boolean")
    budget = data["inventory_seconds"]
    if isinstance(budget, bool) or not isinstance(budget, (int, float)) or not 0.1 <= budget <= 30:
        raise LaunchError("Inventory budget must be 0.1–30 seconds")
    provider = data["provider"]
    if provider is not None:
        if (not isinstance(provider, dict) or set(provider) != {"argv", "ownership"} or
                provider["ownership"] not in ("external", "managed") or
                not isinstance(provider["argv"], list) or not provider["argv"] or
                len(provider["argv"]) > 32 or any(not isinstance(x, str) or "\0" in x for x in provider["argv"])):
            data["provider"] = None
            data["provider_error"] = "Malformed optional provider ignored; native inventory will be used"
            return data
        provider = dict(provider)
        provider["argv"] = list(provider["argv"])
        provider["argv"][0] = absolute_from(path.parent, provider["argv"][0])
        # Managed Python providers have a known script operand; arbitrary
        # external argv stays literal, including options and empty arguments.
        if provider["ownership"] == "managed" and len(provider["argv"]) == 3 and provider["argv"][1] == "-S":
            provider["argv"][2] = absolute_from(path.parent, provider["argv"][2])
        data["provider"] = provider
    return data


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


def interactive():
    return os.isatty(0) and os.isatty(1)


def native_inventory_argv():
    for path in (Path("/usr/bin/lsblk"), Path("/bin/lsblk")):
        if path.is_file() and os.access(str(path), os.X_OK):
            return [str(path.resolve()), "--output", "NAME,SIZE,TYPE"]
    return None


def kernel_inventory(root=Path("/sys/class/block")):
    try:
        rows = []
        for item in sorted(root.iterdir()):
            if len(rows) >= 256:
                break
            try:
                size = int((item / "size").read_text().strip()) * 512
            except (OSError, ValueError):
                size = None
            name = "".join(c if c.isprintable() else "?" for c in item.name)
            rows.append((name, "unknown" if size is None else str(size)))
        if not rows:
            return False
        print("Basic kernel inventory — names and bytes; DiskTest checks targets independently")
        for name, size in rows:
            print("  %s  %s" % (name, size))
        return True
    except OSError:
        return False


def same_file(left, right):
    try:
        return os.path.samefile(left, right)
    except (OSError, ValueError):
        return False


def provider_is_recursive(argv, engine):
    forbidden = (str(Path(__file__).resolve()), engine)
    return any(same_file(value, target) for value in argv if value for target in forbidden)


def inventory(config, adopted_pid=None, gate=None):
    try:
        supervised_inventory(config, adopted_pid, gate)
    except InventoryUnavailable as error:
        # A shell handshake already has a child, so it cannot claim this
        # no-actor route. The gated child's own deadline prevents a leak.
        if adopted_pid is not None:
            raise
        try:
            os.waitid(os.P_ALL, 0, os.WEXITED | os.WNOHANG | os.WNOWAIT)
        except ChildProcessError:
            pass
        except (OSError, AttributeError) as wait_error:
            raise UnknownActivity("Cannot establish an empty inventory child set") from wait_error
        else:
            raise UnknownActivity("Existing inventory activity prevents an unsupervised fallback") from error
        print("Supervised inventory unavailable; using basic kernel inventory.", file=sys.stderr)
        if not kernel_inventory():
            print("Inventory unavailable. DiskTest will check targets independently.", file=sys.stderr)


def supervised_inventory(config, adopted_pid=None, gate=None):
    """Return only after all provider activity has ended; no parsing of its table."""
    # Elevation never confers trust on a user's alias, function or config route.
    if os.geteuid() == 0:
        if adopted_pid is not None:
            raise LaunchError("Elevated launch cannot adopt a user shell inventory provider")
        return
    if config.get("provider_error"):
        print(config["provider_error"], file=sys.stderr)
    with InventorySupervisor(config["inventory_seconds"]) as supervisor:
        if adopted_pid is not None:
            result = supervisor.adopt(adopted_pid, gate, 6.0)
            if result == 0:
                return
            if result in (130, 129, 143):
                raise InventoryCancelled(result - 128)
            print("Selected shell inventory did not complete; trying native inventory.", file=sys.stderr)
        elif config.get("provider"):
            argv = config["provider"]["argv"]
            if provider_is_recursive(argv, config["engine"]):
                print("Recursive inventory provider ignored; trying native inventory.", file=sys.stderr)
            else:
                result = supervisor.run(argv, 6.0)
                if result == 0:
                    return
                if result in (130, 129, 143):
                    raise InventoryCancelled(result - 128)
                print("Selected inventory did not complete; trying native inventory.", file=sys.stderr)
        native = native_inventory_argv()
        if native is not None:
            result = supervisor.run(native, 3.0)
            if result == 0:
                return
            if result in (130, 129, 143):
                raise InventoryCancelled(result - 128)
        if supervisor.cancelled:
            raise InventoryCancelled(supervisor.cancelled)
        if not kernel_inventory():
            print("Inventory unavailable. DiskTest will check targets independently.", file=sys.stderr)


def resume_after_interrupt():
    """A fresh explicit Yes is required to start the engine after cancellation."""
    if not interactive():
        return False
    cancelled = [0]
    handlers = {}
    def caught(signum, _frame):
        cancelled[0] = signum
    for signum in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        handlers[signum] = signal.signal(signum, caught)
    try:
        import termios
        quitting = False
        while True:
            termios.tcflush(0, termios.TCIFLUSH)
            prompt = "Quit the launcher? [y/N] " if quitting else "Inventory stopped. Continue to DiskTest? [y/N] "
            print(prompt, end="", file=sys.stderr, flush=True)
            line = bytearray()
            while True:
                if cancelled[0] in (signal.SIGTERM, signal.SIGHUP):
                    return False
                if cancelled[0] == signal.SIGINT:
                    cancelled[0] = 0
                    quitting = False
                    print("", file=sys.stderr)
                    break
                ready, _, _ = select.select([0], [], [], 0.1)
                if not ready:
                    continue
                part = os.read(0, 1)
                if not part:
                    return False
                if part in (b"\n", b"\r"):
                    answer = line.decode("utf-8", "replace").strip().lower()
                    if answer in ("y", "yes"):
                        return not quitting
                    if answer in ("", "n", "no"):
                        quitting = not quitting
                    else:
                        print("Choose Yes or No.", file=sys.stderr)
                    break
                line.extend(part)
                if len(line) > 4096:
                    termios.tcflush(0, termios.TCIFLUSH)
                    print("Input was too long; choose again.", file=sys.stderr)
                    break
    except (OSError, termios.error):
        return False
    finally:
        for signum, handler in handlers.items():
            signal.signal(signum, handler)


def engine_argv(config, arguments):
    engine = config["engine"]
    interpreter = config["interpreter"]
    if not Path(engine).is_file() or not os.access(interpreter, os.X_OK):
        raise LaunchError("DiskTest runtime or Python interpreter is unavailable")
    if os.geteuid() == 0 and not (trusted_path(engine) and trusted_path(interpreter, True)):
        raise LaunchError("Elevated launch requires administrator-owned runtime and interpreter paths; use a managed system installation")
    package = Path(engine).parent / "disktest_core"
    if package.exists():
        if package.is_symlink() or not package.is_dir():
            raise LaunchError("DiskTest package path is linked or unavailable")
        if not all((package / name).is_file() for name in ("__init__.py", "bootstrap.py", "engine.py", "version.py")):
            raise LaunchError("DiskTest package is incomplete; reinstall the complete selected version")
        for path in package.rglob("*"):
            if path.is_symlink() or (path.is_file() and os.geteuid() == 0 and not trusted_path(path)):
                raise LaunchError("Elevated launch requires administrator-owned application modules and resources")
    return [interpreter, "-I", "-S", engine] + list(arguments)


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    # The delimiter belongs to the launcher. Everything afterward is forwarded
    # byte-for-byte as argv elements, with no second engine argument parser.
    if "--" in argv:
        split = argv.index("--")
        launch_args, arguments = argv[:split], argv[split + 1:]
    else:
        launch_args, arguments = argv, []
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config")
    parser.add_argument("--inventory", action="store_true", help="Explicitly list inventory for an interactive invocation")
    parser.add_argument("--check-inventory-custody", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--adopt-provider", type=int, help=argparse.SUPPRESS)
    parser.add_argument("--gate", help=argparse.SUPPRESS)
    args = parser.parse_args(launch_args)
    try:
        if os.environ.get(REENTRY):
            raise LaunchError("Inventory launcher re-entry refused")
        if args.check_inventory_custody:
            if args.config or args.inventory or args.adopt_provider is not None or args.gate or arguments:
                raise LaunchError("Inventory custody preflight cannot include a launch request")
            require_pidfd_custody()
            set_subreaper(True)
            set_subreaper(False)
            return 0
        config = load_config(args.config)
        command = engine_argv(config, arguments)
        listing = interactive() and (args.inventory or (not arguments and config["inventory"]))
        if (args.adopt_provider is None) != (args.gate is None):
            raise LaunchError("Incomplete shell provider handshake")
        if args.adopt_provider is not None and not listing:
            with InventorySupervisor(0.1) as supervisor:
                supervisor.stop()
            raise LaunchError("Shell inventory was requested outside interactive listing")
        if listing:
            try:
                inventory(config, args.adopt_provider, args.gate)
            except InventoryCancelled as error:
                if error.signum != signal.SIGINT or not resume_after_interrupt():
                    return 128 + error.signum
        # Advisory preference only, not trusted evidence that an actor settled.
        # The managed launcher owns this default and never forwards an inherited
        # marker. Root skips the legacy external listing, so core Auto remains.
        env = os.environ.copy()
        env.pop(ADVISORY_DEFAULT, None)
        if config["core_inventory"] == "none":
            env[ADVISORY_DEFAULT] = "none:configured"
        elif listing and os.geteuid() != 0:
            env[ADVISORY_DEFAULT] = "none:legacy-listing"
        sys.stdout.flush()
        sys.stderr.flush()
        # No cleanup after exec can replace the engine's observed exit status.
        os.execve(command[0], command, env)
    except KeyboardInterrupt:
        return 130
    except (LaunchError, OSError, ValueError) as error:
        print("DiskTest launcher: " + str(error), file=sys.stderr)
        return 125
    return 0


if __name__ == "__main__":
    sys.exit(main())
