#!/usr/bin/python3 -IBS
"""Common router. The installed copy also selects and holds the managed program."""
import sys

MAINTENANCE = ("setup", "install", "update", "upgrade", "status", "versions", "verify",
               "compare", "doctor", "repair", "rollback", "recover", "cleanup", "uninstall")


def main(argv, prefix=None):
    if argv and argv[0] in MAINTENANCE:
        from disktest.setup.cli import maintenance
        return maintenance(argv, prefix)
    from disktest.cli import main as order
    return order(argv)


def installed(argv, *, probe=False):
    import fcntl
    import hashlib
    import json
    from pathlib import Path
    import re

    prefix = Path(__file__).resolve().parents[1]
    root = prefix / "share/disktest"
    role = "setup" if argv and argv[0] in MAINTENANCE else "app"
    try:
        with (root / "lock").open("rb") as lock:
            if probe and argv not in (["--version"], ["setup", "--version"]):
                raise ValueError("Only an identity probe is allowed")
            if not probe:
                fcntl.flock(lock, fcntl.LOCK_SH | fcntl.LOCK_NB)
            if not probe and (root / "pending.json").exists() and role == "app":
                raise ValueError("Interrupted installation. Use recover from trusted local media.")
            state = json.loads((root / "current.json").read_bytes())
            key = state[role]
            if state["schema"] != 2 or not re.fullmatch("[0-9a-f]{64}", key):
                raise ValueError("Incompatible selection")
            path = root / "instances" / key / "disktest.pyz"
            if path.resolve() != path or path.stat().st_size > 16 * 1024 * 1024:
                raise ValueError("Unrecognised program")
            if hashlib.sha256(path.read_bytes()).hexdigest() != key:
                raise ValueError("Selected program has changed")
            sys.path.insert(0, str(path))
            if role == "app":
                return main(argv, prefix)
            # Load setup while protected. It will obtain an exclusive lock and
            # revalidate the prefix before making a change.
            from disktest.setup.cli import maintenance
        return maintenance(argv, prefix)
    except BlockingIOError:
        print("DiskTest installation busy. Retry after maintenance.", file=sys.stderr)
        return 4
    except (OSError, KeyError, TypeError, ValueError, ImportError) as exc:
        print(f"Cannot launch DiskTest in {prefix} — {exc}. Use status from a local copy.", file=sys.stderr)
        return 5


if __name__ == "__main__":
    args = sys.argv[1:]
    probe = args[:1] == ["--check-installed-identity"]
    raise SystemExit(installed(args[1:] if probe else args, probe=probe))
