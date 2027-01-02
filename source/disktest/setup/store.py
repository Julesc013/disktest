"""Read the selected prefix and plan changes without running installed code."""
from copy import deepcopy
import json
import os
from pathlib import Path
import re
import stat

from . import Problem, STATE_SCHEMA
from .payload import digest, MAX_PAYLOAD, read, VERSION

PRODUCT = "disktest"
MARKER = b"DiskTest managed prefix 1\n"
ROLES = ("app", "setup", "previous_app", "previous_provider", "previous_setup")
INSTALL = ("setup", "install", "update", "upgrade")


def root_of(prefix):
    return prefix / "share/disktest"


def entry_of(prefix):
    return prefix / "bin/disktest"


def encode(value):
    return (json.dumps(value, sort_keys=True, indent=2) + "\n").encode()


def valid_id(value):
    return isinstance(value, str) and bool(re.fullmatch("[0-9a-f]{64}", value))


def record(path):
    def unique(items):
        data = dict(items)
        if len(data) != len(items):
            raise ValueError("Duplicate keys")
        return data

    try:
        value = json.loads(read(path, 1024 * 1024), object_pairs_hook=unique)
    except (ValueError, Problem) as exc:
        raise Problem(f"Cannot read {path}. Preserve it and use another prefix.", 5) from exc
    if not isinstance(value, dict) or value.get("product") != PRODUCT or value.get("schema") != STATE_SCHEMA:
        raise Problem(f"Incompatible software record — {path}. Preserve this installation and use a separate prefix.", 5)
    return value


def validate(state):
    if state is None:
        return
    try:
        inventory = state["receipts"]
        if (state["product"] != PRODUCT or state["schema"] != STATE_SCHEMA
                or type(state["generation"]) is not int or state["generation"] < 1
                or not valid_id(state["launcher"]) or not isinstance(inventory, dict)
                or not all(valid_id(k) and valid_id(v) for k, v in inventory.items())
                or not isinstance(state["pins"], list) or not set(state["pins"]) <= inventory.keys()
                or not all(state[k] in inventory for k in ("app", "setup"))
                or any(state[k] is not None and state[k] not in inventory for k in ROLES)):
            raise ValueError
    except (TypeError, KeyError, ValueError) as exc:
        raise Problem("Incompatible or damaged selection. Keep this prefix intact.", 5) from exc


def regular(path):
    return not path.is_symlink() and path.is_file() and path.stat().st_nlink == 1


def inspect_instance(folder, receipt_hash, key=None):
    if not folder.exists() and not folder.is_symlink():
        return {"condition": "missing"}
    if folder.is_symlink() or not folder.is_dir():
        return {"condition": "foreign"}
    receipt, program = folder / "receipt.json", folder / "disktest.pyz"
    item = {"condition": "changed"}
    if (not regular(receipt) or receipt.stat().st_size > 1024 * 1024 or digest(read(receipt, 1024 * 1024)) != receipt_hash
            or set(folder.iterdir()) - {receipt, program}):
        return item
    info = record(receipt)
    if (info.get("payload") != (key or folder.name) or not re.fullmatch(VERSION, info.get("version", ""))):
        return item
    item.update(info)
    if regular(program) and program.stat().st_size <= MAX_PAYLOAD:
        item["observed"] = digest(read(program, MAX_PAYLOAD))
        if (item["observed"] == (key or folder.name) and stat.S_IMODE(program.stat().st_mode) == 0o644
                and stat.S_IMODE(receipt.stat().st_mode) == 0o644):
            item["condition"] = "intact"
    return item


def check_destination(prefix, writing=False):
    if ".." in prefix.parts or prefix in (Path("/"), Path("/usr"), Path("/bin"), Path("/sbin")):
        raise Problem("Use a separate prefix outside distribution-owned commands", 4)
    root = root_of(prefix)
    paths = [*reversed(prefix.parents), prefix, prefix / "bin", root.parent, root,
             root / "instances", root / "preserved"]
    for path in paths:
        if path.is_symlink() or path.exists() and not path.is_dir():
            raise Problem(f"Choose a different prefix. Unexpected path — {path}", 4)
        if writing and path.exists():
            info = path.stat()
            sticky_parent = path in prefix.parents and info.st_mode & stat.S_ISVTX and info.st_uid == 0
            if (info.st_uid not in (0, os.geteuid()) or
                    (info.st_mode & 0o022 and not sticky_parent)):
                raise Problem(f"Untrusted installation directory — {path}", 4)
    if writing and os.geteuid() and prefix == Path("/usr/local"):
        raise Problem("System installation requires an administrator", 3)


def inspect_prefix(prefix):
    check_destination(prefix)
    root, entry = root_of(prefix), entry_of(prefix)
    current, journal, lock = (root / n for n in ("current.json", "pending.json", "lock"))
    if root.exists() and any(root.iterdir()):
        if not regular(lock) or read(lock, 128) != MARKER:
            raise Problem(f"Unmanaged directory — {root}. Select a separate prefix.", 4)
    state = record(current) if current.exists() or current.is_symlink() else None
    validate(state)
    pending = record(journal) if journal.exists() or journal.is_symlink() else None
    command = None
    if entry.exists() or entry.is_symlink():
        command = "foreign"
        if regular(entry) and entry.stat().st_size <= MAX_PAYLOAD:
            command = digest(read(entry, MAX_PAYLOAD))
            if stat.S_IMODE(entry.stat().st_mode) != 0o755:
                command = "changed"
    instances = {}
    if state:
        for key, expected in state["receipts"].items():
            try:
                instances[key] = inspect_instance(root / "instances" / key, expected)
            except (OSError, Problem):
                instances[key] = {"condition": "unreadable"}
    return dict(current=state, pending=pending, command=command, instances=instances)


def order(version):
    number, _, suffix = version.partition("-")
    channel, _, revision = suffix.partition(".")
    return (*map(int, number.split(".")), ("alpha", "beta", "rc", "").index(channel), int(revision or 0))


def plan_change(args, view, package, launcher):
    """Return only the reviewed move. IDs are content digests, never directory timestamps."""
    action, old = args.action, view["current"]
    known = view["instances"]
    good = {key for key, item in known.items() if item["condition"] == "intact"}
    result = dict(before=old, after=old, remove=[], add=None, changes=[], retained=sorted(known.keys()-good))
    if action == "recover":
        if view["pending"]:
            result["changes"].append("Reconcile the interrupted transaction")
        return result
    if view["pending"]:
        raise Problem("Recovery required. Use recover from trusted media.", 5)
    if view["command"] is not None and (not old or view["command"] != old["launcher"]):
        raise Problem("Unowned or edited bin/disktest. Choose another prefix.", 4)
    if not old and action not in INSTALL:
        if action in ("uninstall", "cleanup"):
            return result
        raise Problem("No managed installation in this prefix.", 4)
    if old and view["command"] is None and action not in ("repair", "uninstall"):
        raise Problem("Launcher missing. Run repair from trusted local media.", 4)
    new = deepcopy(old) if old else dict(product=PRODUCT, schema=STATE_SCHEMA, generation=0,
                                         pins=[], receipts={}, launcher=digest(launcher),
                                         **dict.fromkeys(ROLES))
    protected = set(new["pins"]) | {new[r] for r in ROLES}
    changes = result["changes"]
    if action in INSTALL:
        info = package.info
        key = info["payload"]
        role = "setup" if args.setup_only else "app"
        if args.setup_only and not old:
            raise Problem("Install the application before a setup-only update")
        previous = new[role]
        if previous:
            field = "setup_version" if args.setup_only else "version"
            prior = known[previous].get(field)
            if prior and order(info[field]) < order(prior) and not args.allow_downgrade:
                raise Problem("Older version. Review and use --allow-downgrade to select it.")
            if prior == info[field] and previous != key and not args.force:
                raise Problem("Different bytes at this version. Review and use --force for a side build.")
        if key in known and key not in good:
            raise Problem("Selected instance changed. Use repair with exact media.")
        if not args.setup_only and key == new["app"] and new["setup"] in good:
            return result
        if not args.setup_only and new["setup"] in good and not args.allow_downgrade:
            if order(info["setup_version"]) < order(known[new["setup"]]["setup_version"]):
                raise Problem("Older setup. Review and use --allow-downgrade to select it.")
        if key not in known:
            result["add"] = key
            new["receipts"][key] = digest(encode(info))
            changes.append("Stage local copy " + key)
        if args.setup_only:
            if new["setup"] != key:
                new["previous_setup"] = new["setup"] if new["setup"] in good else None
                new["setup"] = key
                changes.append("Change setup provider only")
        elif (new["app"], new["setup"]) != (key, key):
            if new["app"] in good and new["app"] != key:
                new["previous_app"] = new["app"]
                new["previous_provider"] = new["setup"] if new["setup"] in good else new["app"]
            if new["setup"] in good and new["setup"] != key:
                new["previous_setup"] = new["setup"]
            new.update(app=key, setup=key)
            changes.append("Activate application and setup")
    elif action == "repair":
        damaged = {old[r] for r in ("app", "setup")} - good
        if damaged:
            if not package or package.info["payload"] not in damaged:
                raise Problem("Supply exact local bytes for the damaged selection")
            key = package.info["payload"]
            if damaged - {key}:
                result["remaining"], = damaged - {key}
                changes.append("Separate repair required for " + result["remaining"])
            if known[key]["condition"] in ("foreign", "unreadable"):
                raise Problem("Foreign instance path. Preserve it and choose a new prefix.", 4)
            result["add"] = key
            new["receipts"][key] = digest(encode(package.info))
            changes.append("Preserve damage and restore exact bytes for " + key)
        elif package and package.info["payload"] not in (old["app"], old["setup"]):
            raise Problem("Repair cannot substitute a different build")
    elif action == "rollback":
        if args.setup_only:
            if new["previous_setup"] not in good:
                raise Problem("No eligible setup rollback", 4)
            new["setup"], new["previous_setup"] = new["previous_setup"], new["setup"]
        else:
            if not {new["previous_app"], new["previous_provider"]} <= good:
                raise Problem("No eligible application rollback", 4)
            new["app"], new["previous_app"] = new["previous_app"], new["app"]
            new["setup"], new["previous_provider"] = new["previous_provider"], new["setup"]
        changes.append("Activate the previous verified choice")
    elif action == "versions":
        key = args.pin or args.unpin
        if key not in known:
            raise Problem("Choose an exact ID from versions", 4)
        pins = set(new["pins"])
        new["pins"] = sorted(pins | {key} if args.pin else pins - {key})
        if new["pins"] != old["pins"]:
            changes.append(("Pin " if args.pin else "Unpin ") + key)
    elif action in ("cleanup", "uninstall"):
        remove = good if action == "uninstall" else good - protected
        result["remove"] = sorted(remove)
        result["retained"] = sorted(known.keys() - remove)
        for key in result["remove"]:
            del new["receipts"][key]
            changes.append("Remove unchanged instance " + key)
        if action == "uninstall":
            result["save"] = [k for k in result["retained"] if known[k]["condition"] == "changed"]
            changes.extend("Move edited copy to share/disktest/preserved — " + k for k in result["save"])
            changes.append("Remove owned command and selection. Preserve operator files.")
            result["after"] = None
            return result
    if not view["command"]:
        if new["launcher"] != digest(launcher):
            raise Problem("Restore the original launcher from matching media")
        changes.append("Create bin/disktest")
    if changes:
        new["generation"] += 1
        validate(new)
        result["after"] = new
    return result
