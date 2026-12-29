#!/usr/bin/env python3
"""Optional advisory inventory before DiskTest; the engine retains all authority.

Only bare interactive calls list inventory by default. No update, installation,
privilege escalation or device selection is performed by this launcher.
"""
import argparse
import json
import os
from pathlib import Path
import select
import signal
import stat
import sys
import time


if __name__ == "__main__":
    # Version verification runs this launcher before the transaction commits.
    # Keep its custody import from writing outside the installation manifest.
    sys.dont_write_bytecode = True


SCHEMA = 2
REENTRY = "DISKTEST_LAUNCH_DEPTH"
ADVISORY_DEFAULT = "DISKTEST_ADVISORY_DEFAULT"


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


def load_custody():
    # Source launch lives under tools/, installed launcher beside the runtime.
    # A standalone legacy/fixture delivery can carry the same explicit sidecar.
    here = Path(__file__).resolve().parent
    candidates = (here / "source/disktest/inventory_custody.py",
                  here.parent / "source/disktest/inventory_custody.py",
                  here / "inventory_custody.py")
    for candidate in candidates:
        if not candidate.is_file():
            continue
        if os.geteuid() == 0 and not trusted_path(candidate):
            raise RuntimeError("Elevated launch requires administrator-owned inventory custody code")
        import importlib.util
        spec = importlib.util.spec_from_file_location("disktest_inventory_custody", candidate)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    raise RuntimeError("DiskTest inventory custody module is missing; reinstall the complete package")


custody = load_custody()
LaunchError = custody.LaunchError
InventoryCancelled = custody.InventoryCancelled
UnknownActivity = custody.UnknownActivity
InventoryUnavailable = custody.InventoryUnavailable


def absolute_from(base, value):
    if not isinstance(value, str) or not value or "\0" in value:
        raise LaunchError("Invalid configured path")
    value = Path(value).expanduser()
    return str((base / value).absolute()) if not value.is_absolute() else str(value)


def load_config(path=None):
    base = Path(__file__).resolve().parent.parent
    data = {"schema": SCHEMA, "engine": str(base / "run.py"),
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
    with custody.InventorySupervisor(config["inventory_seconds"]) as supervisor:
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
    package = Path(engine).parent / "source/disktest"
    if package.parent.is_symlink():
        raise LaunchError("Refusing linked source directory")
    if package.exists():
        if package.is_symlink() or not package.is_dir():
            raise LaunchError("DiskTest package path is linked or unavailable")
        if not all((package / name).is_file() for name in ("__init__.py", "bootstrap.py", "engine.py", "version.py")):
            raise LaunchError("DiskTest package is incomplete; reinstall the complete selected version")
        for path in package.rglob("*"):
            if path.is_symlink() or (path.is_file() and os.geteuid() == 0 and not trusted_path(path)):
                raise LaunchError("Elevated launch requires administrator-owned application modules and resources")
    return [interpreter, "-I", "-S", engine] + list(arguments)


def run_installer(arguments):
    """Use this installed version's installer, including on upgrades from older wrappers."""
    version = Path(__file__).resolve().parent
    if version.parent.parts[-3:] != ("share", "disktest", "versions"):
        raise LaunchError("Use install.py for setup from a source checkout")
    script = version / "install.py"
    if not script.is_file() or script.is_symlink() or (os.geteuid() == 0 and not trusted_path(script)):
        raise LaunchError("Installed setup is unavailable. Use the verified release installer.")
    os.execv(sys.executable, [sys.executable, "-ISB", str(script), "--prefix", str(version.parents[3]), *arguments])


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
            custody.require_pidfd_custody()
            custody.set_subreaper(True)
            custody.set_subreaper(False)
            return 0
        if arguments and arguments[0] in ("setup", "update", "install", "upgrade", "reinstall", "repair", "reset", "status",
                                         "doctor", "cleanup", "uninstall", "remove", "recover", "rollback", "purge"):
            if args.inventory or args.adopt_provider is not None or args.gate is not None:
                raise LaunchError("Installation commands cannot run with an inventory provider")
            run_installer(arguments)
        config = load_config(args.config)
        command = engine_argv(config, arguments)
        listing = interactive() and (args.inventory or (not arguments and config["inventory"]))
        if (args.adopt_provider is None) != (args.gate is None):
            raise LaunchError("Incomplete shell provider handshake")
        if args.adopt_provider is not None and not listing:
            with custody.InventorySupervisor(0.1) as supervisor:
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
        env.pop("DISKTEST_ADVISORY_PROVIDER", None)
        if config["core_inventory"] == "none":
            env[ADVISORY_DEFAULT] = "none:configured"
        elif listing and os.geteuid() != 0:
            env[ADVISORY_DEFAULT] = "none:legacy-listing"
        elif config.get("provider"):
            env["DISKTEST_ADVISORY_PROVIDER"] = json.dumps(config["provider"])
        # Python exposes a descriptor closed before startup as None. Leave
        # it closed so the application can settle each requested output.
        for stream in (sys.stdout, sys.stderr):
            if stream is not None:
                stream.flush()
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
