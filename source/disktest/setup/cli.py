"""Local maintenance. Never import the order engine, discover devices or elevate."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile

from ..launcher import MAINTENANCE
from . import Problem, SETUP_VERSION
from .payload import digest, resolve_source
from .store import INSTALL, entry_of, inspect_prefix, plan_change, root_of
from .transaction import apply_change, check_active


def arguments(argv):
    command = argv[0]
    parser = argparse.ArgumentParser(prog="disktest " + command, allow_abbrev=False,
                                     description="Offline DiskTest software maintenance. No drive operations.",
                                     epilog="Commands — " + ", ".join(MAINTENANCE))
    parser.add_argument("--version", action="version", version="DiskTest setup " + SETUP_VERSION)
    parser.add_argument("--offline", action="store_true", help="local only (default)")
    scope = parser.add_mutually_exclusive_group()
    scope.add_argument("--user", action="store_const", const="user", dest="scope")
    scope.add_argument("--system", action="store_const", const="system", dest="scope")
    scope.add_argument("--scope", choices=("user", "system", "portable"))
    scope.add_argument("--portable", type=Path, metavar="DIR")
    parser.add_argument("--prefix", type=Path)
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--non-interactive", action="store_true")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--apply", "--yes", action="store_true", help="apply the selected change")
    mode.add_argument("--dry-run", action="store_true", help="preview without writing")
    parser.set_defaults(source=None, pin=None, unpin=None, setup_only=False, smoke=False,
                        verify="auto", expected_sha256=None, accept_mismatch=None, force=False)
    if command in (*INSTALL, "repair", "verify", "compare"):
        parser.add_argument("path", nargs="?", type=Path, metavar="SOURCE")
        parser.add_argument("--source", type=Path)
        parser.add_argument("--verify", choices=("auto", "required", "off"), default="auto")
        parser.add_argument("--expected-sha256")
        parser.add_argument("--force", action="store_true", help="allow an explicitly selected side build")
        parser.add_argument("--accept-mismatch", metavar="OBSERVED_SHA256")
    if command in INSTALL:
        parser.add_argument("--allow-downgrade", action="store_true")
    if command in (*INSTALL, "rollback"):
        parser.add_argument("--setup-only", action="store_true")
    if command == "versions":
        pins = parser.add_mutually_exclusive_group()
        pins.add_argument("--pin", metavar="ID")
        pins.add_argument("--unpin", metavar="ID")
    if command == "doctor":
        parser.add_argument("--smoke", action="store_true")
    args = parser.parse_args(argv[1:])
    args.action = command
    if getattr(args, "path", None):
        if args.source:
            parser.error("Supply one source")
        args.source = args.path
    if args.accept_mismatch and not args.force:
        parser.error("--accept-mismatch also requires --force")
    if args.portable and args.prefix:
        parser.error("Use --portable DIR or --scope portable --prefix DIR")
    if args.scope == "portable" and not args.prefix:
        parser.error("Portable scope needs --prefix DIR")
    if command == "compare" and not args.source:
        parser.error("Specify a local source")
    return args


def destination(args, managed):
    if args.portable:
        return "portable", args.portable.expanduser().absolute()
    if args.prefix:
        return args.scope or "custom", args.prefix.expanduser().absolute()
    if managed and not args.scope:
        return "managed", managed
    if args.scope == "system":
        return "system", Path("/usr/local")
    if not args.scope and os.geteuid() == 0:
        raise Problem("Select --system or an explicit prefix for administrator maintenance.", 4)
    user = Path.home() / ".local"
    if not args.scope and (root_of(Path("/usr/local")) / "current.json").exists():
        raise Problem("System copy detected. Choose --system or --user explicitly.", 4)
    return "user", user


def local_input():
    archive = getattr(__loader__, "archive", None)
    return Path(archive) if archive else Path(__file__).resolve().parents[3]


def launcher_bytes():
    origin = local_input()
    if origin.is_file():
        with zipfile.ZipFile(origin) as bundle:
            return bundle.read("disktest/launcher.py")
    return (origin / "source/disktest/launcher.py").read_bytes()


def usage(prefix):
    paths = [entry_of(prefix), *root_of(prefix).rglob("*")]
    return sum(p.stat().st_size for p in paths if not p.is_symlink() and p.is_file())


def render(data):
    print(f"DiskTest setup   {data['action']}   {data['outcome']}")
    for key in ("scope", "authority", "prefix", "command", "path_winner", "source_path", "origin", "integrity",
                "required_bytes", "reclaimed_bytes", "pending"):
        if data.get(key) is not None:
            print(f"  {key.replace('_', ' '):<18}{data[key]}")
    if data.get("source"):
        source = data["source"]
        print(f"  DiskTest {source['version']}   setup {source['setup_version']}   {source['payload']}")
        for reason in source["exceptions"]:
            print("  Warning — " + reason)
    for label in ("active", "proposed"):
        state = data.get(label)
        if state:
            print(f"  {label}    app {state['app']}    setup {state['setup']}")
            print(f"  rollback  {state['previous_app'] or 'none'}")
    for key, item in data.get("instances", {}).items():
        pin = "   pinned" if data.get("active") and key in data["active"]["pins"] else ""
        print(f"  {key}   app {item.get('version', '?')}   setup {item.get('setup_version', '?')}"
              f"   {item['condition']}{pin}")
    for key in ("changes", "retained", "blockers"):
        for item in data[key]:
            print(f"  {key}   {item}")
    if data.get("next"):
        print("  " + data["next"])


def process(args, managed, data, default_source=None):
    action = args.action
    scope, prefix = destination(args, managed)
    data["authority"] = "administrator" if scope == "system" else "prefix owner"
    data.update(scope=scope, prefix=str(prefix), command=str(entry_of(prefix)),
                path_winner=shutil.which("disktest"))
    view = inspect_prefix(prefix)
    old = view["current"]
    data.update(active=old, instances=view["instances"], pending=bool(view["pending"]))
    source = args.source
    if action in INSTALL and not source:
        if managed:
            raise Problem("Choose a local source for this installed command.", 2)
        source = default_source or local_input()
    package = None
    if source:
        data["source_path"] = str(source)
        package = resolve_source(source, args.verify, args.expected_sha256, args.accept_mismatch)
        info = package.info
        data.update(source=info, origin=info["origin"], integrity=info["integrity"])
    elif args.expected_sha256 or args.verify != "auto" or args.accept_mismatch:
        raise Problem("Select a source for package verification.", 2)

    if action in ("status", "doctor", "verify", "compare") or (
            action == "versions" and not (args.pin or args.unpin)):
        if action == "verify" and source:
            data["outcome"] = "checked"
            return
        if view["pending"]:
            raise Problem("Interrupted change. Inspect and run recover.", 5)
        if old:
            if view["command"] != old["launcher"] or any(
                    view["instances"][old[r]]["condition"] != "intact" for r in ("app", "setup")):
                data["outcome"] = "drift"
                raise Problem("Selected software changed. Use repair with exact local media.")
            if args.smoke:
                check_active(prefix, old, probe=True)
        elif action == "verify" or args.smoke:
            raise Problem("No installed copy at this prefix.", 4)
        if action == "compare":
            data["changes"] = ["Same program" if old and old["app"] == info["payload"] else "Different program"]
        if action == "doctor":
            data["tools"] = {name: shutil.which(name) for name in
                             ("dd", "mkfs.ext4", "mount", "umount", "blkid", "smartctl", "sg_logs", "nvme", "mmc")}
            data["changes"] = [f"Missing utility {name}" for name, path in data["tools"].items() if not path]
        data["outcome"] = "checked" if old else "absent"
        return

    launcher = launcher_bytes()
    plan = plan_change(args, view, package, launcher)
    data.update(proposed=plan["after"], changes=plan["changes"], retained=plan["retained"],
                required_bytes=len(package.data) if plan["add"] else 0)
    if not plan["changes"]:
        data["outcome"] = "unchanged"
        return
    data["outcome"] = "preview"
    if args.dry_run:
        return
    if not args.apply:
        if args.json or args.non_interactive or not sys.stdin.isatty() or not sys.stdout.isatty():
            data["next"] = "Use --apply to confirm this change."
            return
        render(data)
        try:
            if input("Apply this software change [y/N] > ").strip().lower() not in ("y", "yes"):
                data["outcome"] = "cancelled"
                return
        except EOFError:
            data["outcome"] = "cancelled"
            return
    if scope == "system" and os.geteuid() != 0:
        raise Problem("A system installation requires administrator authority.")
    if package and resolve_source(source, args.verify, args.expected_sha256, args.accept_mismatch) != package:
        raise Problem("Source changed. Review again.", 4)
    before = usage(prefix)
    apply_change(prefix, view, plan, package, launcher, recover=action == "recover")
    updated = inspect_prefix(prefix)
    data.update(outcome="applied", active=updated["current"], instances=updated["instances"],
                pending=bool(updated["pending"]), reclaimed_bytes=before - usage(prefix))
    if plan.get("remaining"):
        raise Problem("Repaired one selection. Supply exact repair media for " + plan["remaining"], 5)


def maintenance(argv, managed=None, default_source=None):
    data = dict(schema=1, action=argv[0], outcome="blocked", changes=[], retained=[], blockers=[],
                scope=None, source=None, active=None, proposed=None, origin=None, integrity=None, next=None)
    code = 0
    try:
        args = arguments(argv)
        process(args, managed, data, default_source)
    except SystemExit as exc:
        if not exc.code or "--json" not in argv:
            return exc.code
        code = exc.code
        data["blockers"].append("Invalid maintenance arguments")
    except KeyboardInterrupt:
        data["outcome"], code = "interrupted", 130
    except (Problem, OSError, ValueError, LookupError, TypeError, RecursionError, zipfile.BadZipFile,
            NotImplementedError, subprocess.SubprocessError) as exc:
        code = exc.code if isinstance(exc, Problem) else 1 if isinstance(exc, OSError) else 3
        data["blockers"].append(str(exc))
        if data["outcome"] != "drift":
            data["outcome"] = "recovery needed" if code == 5 else "blocked"
    if "--json" in argv:
        print(json.dumps(data, sort_keys=True))
    else:
        render(data)
    return code
