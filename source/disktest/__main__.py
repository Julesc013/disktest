"""Start the selected local product."""
import sys

from .launcher import main


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
