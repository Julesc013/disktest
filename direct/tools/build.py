"""B14. Future offline PYZ builder. No packaging or release actions yet."""

from pathlib import Path


def build(source: Path, destination: Path) -> Path:
    """Package only the selected direct-order tree and use its normal main()."""
    raise NotImplementedError("B14: package after source entry is proven")


if __name__ == "__main__":
    raise SystemExit("Planning scaffold only. No archive was created.")
