"""Entry points shared by the isolated launcher and Python packaging."""
import os
import sys

from .engine import main


def console_main():
    """The wheel belongs to an ordinary isolated environment."""
    if os.geteuid() == 0 or os.geteuid() != os.getuid():
        print("DiskTest wheel requires an ordinary user. Use a trusted managed installation.",file=sys.stderr)
        return 125
    return main()
