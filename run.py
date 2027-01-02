"""Source entry for DiskTest."""

import sys
from pathlib import Path

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent / "source"))
    from disktest.__main__ import main

    raise SystemExit(main(sys.argv[1:]))
