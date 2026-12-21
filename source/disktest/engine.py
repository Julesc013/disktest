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
    if "--inventory" in args or "--json" in args:
        # Reject conflicting modes before collecting any host observations.
        parser = argparse.ArgumentParser(allow_abbrev=False, description=__doc__)
        parser.add_argument("--inventory", action="store_true", required=True)
        parser.add_argument("--json", action="store_true")
        options = parser.parse_args(args)
        from .inventory import inventory, describe
        try:
            rows = inventory()
        except OSError as exc:
            print("Metadata unavailable. " + str(exc), file=sys.stderr)
            return 2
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
        print("Use --version for the authored version. The options below run fictional orders.")
    from .simulation import rehearse
    return rehearse.main(args)
