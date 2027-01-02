"""Source and module entry. The installed launcher keeps its original PYZ imports."""
import sys

from disktest_entry import MAINTENANCE


def main(argv):
    if argv and argv[0] in MAINTENANCE:
        from .setup.cli import maintenance
        return maintenance(argv)
    from .cli import main as order
    return order(argv)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
