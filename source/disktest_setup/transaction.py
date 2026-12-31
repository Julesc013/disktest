"""One prefix lock, one activation record and a recoverable mutation."""
import fcntl
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import uuid

from . import Problem, STATE_SCHEMA
from .payload import digest, read, MAX_PAYLOAD
from .store import (MARKER, PRODUCT, check_destination, encode, entry_of, inspect_instance,
                    inspect_prefix, regular, root_of, valid_id, validate)


def sync(folder):
    fd = os.open(folder, os.O_DIRECTORY | os.O_RDONLY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def mkdir(folder):
    if not folder.exists():
        mkdir(folder.parent)
        folder.mkdir(exist_ok=True)
        sync(folder.parent)


def write(path, data, mode=0o644):
    """The temporary file lives on the destination filesystem."""
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=".disktest-")
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fchmod(fd, mode)
            os.fsync(fd)
        os.replace(name, path)
        sync(path.parent)
    finally:
        Path(name).unlink(missing_ok=True)


def journal(root, move, phase):
    move["phase"] = phase
    write(root / "pending.json", encode(move), 0o600)


def select(root, state):
    path = root / "current.json"
    if state is None:
        path.unlink(missing_ok=True)
        sync(root)
    else:
        write(path, encode(state))


def smoke(path, info, managed=False):
    """Exercise only identity commands. The writer already holds the prefix lock."""
    for args, label in ((["--version"], "DiskTest " + info["version"]),
                        (["setup", "--version"], "DiskTest setup " + info["setup_version"])):
        cmd = [sys.executable, "-IBS"]
        if managed:
            cmd += ["-c", "import runpy,sys; raise SystemExit(runpy.run_path(sys.argv[1])"
                    "['installed'](sys.argv[2:], probe=True))"]
        result = subprocess.run([*cmd, path, *args], env={"PATH": "/usr/bin:/bin"}, text=True,
                                stdin=subprocess.DEVNULL, capture_output=True, timeout=15)
        if result.returncode or result.stdout.strip() != label:
            raise Problem(f"Identity check failed for {path}. Expected {label}.", 1)


def check_active(prefix, state, probe=False):
    view = inspect_prefix(prefix)
    if view["current"] != state or view["command"] != state["launcher"]:
        raise Problem("Entry or selection differs from the approved change", 5)
    app, setup = (view["instances"][state[role]] for role in ("app", "setup"))
    if app["condition"] != "intact" or setup["condition"] != "intact":
        raise Problem("Selected application or setup changed. Use matching local media.", 5)
    if probe:
        smoke(entry_of(prefix), dict(version=app["version"], setup_version=setup["setup_version"]), True)


def remove_instance(folder, key, receipt_hash):
    """Only remove owned, unchanged files. Repeatable if interrupted between unlinks."""
    if folder.is_symlink():
        raise Problem("Unexpected instance link. Preserve it.", 5)
    if not folder.exists():
        return
    files = {folder / "receipt.json": receipt_hash, folder / "disktest.pyz": key}
    if set(folder.iterdir()) - files.keys():
        raise Problem("Unexpected files in a pending instance. Preserve them.", 5)
    for path, expected in files.items():
        if path.exists() or path.is_symlink():
            if not regular(path) or digest(read(path, MAX_PAYLOAD)) != expected:
                raise Problem("Pending instance has changed. Preserve it.", 5)
    for path in files:
        path.unlink(missing_ok=True)
    folder.rmdir()
    sync(folder.parent)


def reconcile(prefix, move):
    """Roll back before commit. Finish only already committed removals after it."""
    root, command = root_of(prefix), entry_of(prefix)
    view = inspect_prefix(prefix)
    before, after = move["before"], move["after"]
    validate(before)
    validate(after)
    phase = move["phase"]
    if (phase not in ("intent", "staged", "installed", "command", "selected", "verified", "committed")
            or view["current"] not in (before, after)
            or view["command"] not in (None, move["launcher"])
            or not valid_id(move["launcher"]) or not valid_id(move["id"])):
        raise Problem("Interrupted installation conflicts with current files. Preserve this prefix.", 5)
    dest = root / "instances"
    if phase == "committed":
        if after:
            check_active(prefix, after)
        elif view["current"] is not None:
            raise Problem("Unexpected activation after uninstall", 5)
        elif view["command"]:
            command.unlink()
            sync(command.parent)
        for key in move["remove"]:
            if not valid_id(key) or key not in before["receipts"] or (after and key in after["receipts"]):
                raise Problem("Inconsistent removal record", 5)
            remove_instance(dest / key, key, before["receipts"][key])
    else:
        key = move["add"]
        if key:
            if not valid_id(key) or key not in after["receipts"]:
                raise Problem("Unexpected staged identity", 5)
            saved = root / "preserved" / move["id"]
            stage = root / ("stage-" + move["id"])
            if not move["preserve"] or saved.exists():
                remove_instance(dest / key, key, after["receipts"][key])
            if saved.exists():
                saved.rename(dest / key)
                sync(dest)
                sync(saved.parent)
            remove_instance(stage, key, after["receipts"][key])
        if not move["had_command"] and view["command"]:
            command.unlink()
            sync(command.parent)
        select(root, before)
    (root / "pending.json").unlink()
    sync(root)


def change(prefix, plan, package, launcher):
    root, command = root_of(prefix), entry_of(prefix)
    before, after, key = plan["before"], plan["after"], plan["add"]
    dest = root / "instances"
    move = dict(product=PRODUCT, schema=STATE_SCHEMA, id=digest(uuid.uuid4().bytes),
                before=before, after=after, launcher=(before or after)["launcher"],
                had_command=command.exists(), remove=plan["remove"], add=key,
                preserve=bool(key and (dest / key).exists()))
    if key:
        if (dest / key).is_symlink() or move["preserve"] and (not before or key not in before["receipts"]):
            raise Problem("Occupied instance path. Choose a different prefix.", 4)
        if shutil.disk_usage(root).free < len(package.data) + 2 * 1024 * 1024:
            raise Problem("Insufficient free space for staging and recovery", 1)
    journal(root, move, "intent")
    if key:
        stage = root / ("stage-" + move["id"])
        stage.mkdir(mode=0o700)
        write(stage / "disktest.pyz", package.data)
        write(stage / "receipt.json", encode(package.info))
        if inspect_instance(stage, after["receipts"][key], key)["condition"] != "intact":
            raise Problem("Staged contents differ", 5)
        smoke(stage / "disktest.pyz", package.info)
        journal(root, move, "staged")
        mkdir(dest)
        if move["preserve"]:
            saved = root / "preserved"
            mkdir(saved)
            (dest / key).rename(saved / move["id"])
            sync(saved)
            sync(dest)
        stage.chmod(0o755)
        stage.rename(dest / key)
        sync(dest)
        journal(root, move, "installed")
    if after and not move["had_command"]:
        mkdir(command.parent)
        if command.exists() or command.is_symlink():
            raise Problem("Command path changed before activation", 4)
        write(command, launcher, 0o755)
    journal(root, move, "command")
    select(root, after)
    journal(root, move, "selected")
    if after:
        check_active(prefix, after, probe=True)
    journal(root, move, "verified")
    journal(root, move, "committed")
    reconcile(prefix, move)


def apply_change(prefix, expected, plan, package, launcher, recover=False):
    check_destination(prefix, writing=True)
    root = root_of(prefix)
    mkdir(root)
    lock = root / "lock"
    if not lock.exists():
        with lock.open("xb") as new:
            new.write(MARKER)
            new.flush()
            os.fchmod(new.fileno(), 0o644)
            os.fsync(new.fileno())
        sync(root)
    with lock.open("rb") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise Problem("Prefix busy. Retry after active orders or maintenance finish.", 4) from exc
        check_destination(prefix, writing=True)
        if inspect_prefix(prefix) != expected or not os.path.samestat(os.fstat(handle.fileno()), lock.stat()):
            raise Problem("State changed since preview. Review the new plan.", 4)
        if recover:
            reconcile(prefix, expected["pending"])
        else:
            try:
                change(prefix, plan, package, launcher)
            except (Exception, KeyboardInterrupt):
                pending = inspect_prefix(prefix)["pending"]
                if pending and pending["phase"] != "committed":
                    reconcile(prefix, pending)
                raise
