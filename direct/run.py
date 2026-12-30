"""Source entry for the isolated DiskTest development tree."""

import sys
from pathlib import Path

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent / "source"))
    from disktest.cli import main

    raise SystemExit(main(sys.argv[1:]))
