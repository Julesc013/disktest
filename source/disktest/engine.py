"""DiskTest development entry point. Physical testing is unavailable."""
import argparse
from dataclasses import asdict
import json
import sys

from .version import VERSION


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    if args == ["--version"]:
        print("disktest " + VERSION)
        return 0
    if args == ["--show-defaults"] or "--save-defaults" in args:
        from .preferences import current, configure, DIRECTORIES
        try:
            defaults = current() if args == ["--show-defaults"] else configure(args)
        except (OSError, ValueError) as exc:
            print("Cannot read saved settings. " + str(exc), file=sys.stderr)
            return 2
        values = asdict(defaults)
        for role in DIRECTORIES:
            values[role+"_directory"] = str(defaults.directory(role))
        print(json.dumps(values, sort_keys=True))
        return 0
    if "--inventory" in args or "--json" in args:
        # Reject conflicting modes before collecting any host observations.
        parser = argparse.ArgumentParser(allow_abbrev=False, description=__doc__)
        parser.add_argument("--inventory", action="store_true", required=True)
        parser.add_argument("--json", action="store_true")
        options = parser.parse_args(args)
        from .inventory import inventory, describe
        from .diagnostics import recording
        from .preferences import current, Preferences
        try:
            defaults = current()
        except (ValueError, OSError):
            defaults = Preferences()
        with recording(defaults, "inventory") as trace:
            try:
                rows = inventory()
            except OSError as exc:
                trace.event("metadata-unavailable", reason=str(exc))
                print("Metadata unavailable. " + str(exc), file=sys.stderr)
                trace.code = 2
                return 2
            for row in rows:
                trace.event("metadata", name=row.name, transport=row.transport, model=row.model,
                            logical=row.logical, physical=row.physical, size=row.size, pi=row.pi)
            trace.code = 0
        if options.json:
            print(json.dumps(dict(mode="metadata-only", devices=[asdict(row) for row in rows]),
                             ensure_ascii=True, sort_keys=True))
        else:
            print("Metadata only. No device opened or approved for testing.")
            for row in rows:
                print(describe(row))
        return 0
    if "--help" in args or "-h" in args:
        print("DiskTest " + VERSION + " development build. OFFLINE orders only.")
        print("Use --inventory [--json] for Linux metadata. No physical drive testing.")
        print("Use --show-defaults or --save-defaults --help for persistent choices and folders.")
        print("Use --version for the authored version. The options below run fictional orders.")
    from .simulation import rehearse
    return rehearse.main(args)
