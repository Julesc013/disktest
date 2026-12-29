"""Ordinary development commands. The managed workshop entry is separate."""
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
    if any(arg.split("=",1)[0]=="--collect" for arg in args):
        from .collect import command
        return command(args)
    if any(mode in args for mode in ("--settings", "--save-defaults", "--show-defaults")):
        from .settings import command
        return command(args)
    if "--inventory" in args or "--json" in args:
        # Reject conflicting modes before collecting any host observations.
        parser = argparse.ArgumentParser(allow_abbrev=False, description=__doc__)
        parser.add_argument("--inventory", action="store_true", required=True)
        parser.add_argument("--json", action="store_true")
        options = parser.parse_args(args)
        from datetime import datetime, timezone
        from .inventory import inventory, describe
        from .diagnostics import recording
        from .preferences import current, Preferences
        from .terminal import write_message
        try:
            defaults = current()
        except (ValueError, OSError):
            defaults = Preferences()
        with recording(defaults, "inventory") as trace:
            observed_at = datetime.now(timezone.utc).isoformat()
            warnings = []
            try:
                rows = inventory(notify=warnings.append)
            except OSError as exc:
                trace.event("metadata-unavailable", reason=str(exc))
                write_message(sys.stderr, "Metadata unavailable. " + str(exc) + "\n")
                trace.code = 2
                return 2
            trace.event("inventory", observed_at=observed_at, warnings=warnings)
            for row in rows:
                trace.event("metadata", **asdict(row))
            if options.json:
                text = json.dumps(dict(mode="metadata-only", observed_at=observed_at, warnings=warnings,
                                       devices=[asdict(row) for row in rows]),
                                  ensure_ascii=True, sort_keys=True)
            else:
                text = "\n".join(("Metadata only. No device opened or approved for testing.",
                                  "Observed "+observed_at, *("Warning  "+w for w in warnings),
                                  *(describe(row) for row in rows)))
            if not write_message(sys.stdout, text+"\n"):
                trace.event("output-lost", sink="inventory")
                write_message(sys.stderr, "Inventory incomplete. Output was unavailable.\n")
                trace.code = 3
            else:
                trace.code = 0
            return trace.code
    if "--help" in args or "-h" in args:
        print("DiskTest " + VERSION + " for Linux. Run sudo disktest to choose a physical drive.")
        print("Use --inventory [--json] for Linux metadata.")
        print("On a dedicated station use --workshop for the physical picker. Administrator approval is required.")
        print("From the source folder, portable file or installed command use setup, update, status or doctor.")
        print("A physical Read or Extended SMART order can overwrite data during the functional sample.")
        print("Use --settings or --settings --help for persistent choices and folders.")
        print("Use --collect SESSION to copy private diagnostics, log and report for one run into a local ZIP.")
        print("Use --version to check the installed version. --demo and --scripted run OFFLINE fictional orders.")
    from .simulation import rehearse
    return rehearse.main(args)
