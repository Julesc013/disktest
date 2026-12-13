"""One application entrypoint; importing this module never imports the engine."""
import os
import sys


def main(argv=None):
    sys.dont_write_bytecode = True
    if sys.version_info < (3, 8):
        print("DiskTest requires Python 3.8 or newer.", file=sys.stderr)
        return 125
    if sys.platform != "linux":
        print("DiskTest 0.9 and 1.0 support Linux only. Native ports are planned for 2.0.", file=sys.stderr)
        return 125
    arguments = list(sys.argv[1:] if argv is None else argv)
    if arguments == ["--version"]:
        from . import version
        print("disktest " + version.VERSION)
        return 0
    if arguments in (["--help"], ["-h"]):
        from . import cli_schema
        cli_schema.argument_parser().parse_args(arguments)
        return 0
    from . import engine
    return engine.main(arguments)


def console_main():
    """Ordinary wheel consoles are unprivileged; system use has an isolated launcher."""
    sys.dont_write_bytecode = True
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        print("The wheel console is an unprivileged entrypoint. For root operations use the "
              "administrator-owned managed installation or verified source/pyz with "
              "Python -I -S.", file=sys.stderr)
        return 125
    return main()
