"""Use the same entry point for package and eventual archive launches."""

import sys

from disktest_entry import main

if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
