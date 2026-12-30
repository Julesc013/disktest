#!/usr/bin/env python3
"""Verify the immutable Adaptive LSBLK 2.0 component and distribution identity."""
import hashlib
import json
from pathlib import Path, PurePosixPath
import stat
import sys
import zipfile


ARCHIVE_SHA256 = "7f82119bb3205ba2aec1347e3e357f8c99d2eae5e7a885449b75d1fc0a32c367"
RUNTIME_SHA256 = "7353784acbc85ce30788566a76e894ba18839371aa3825c3ba74110a260803ad"


def digest(data):
    return hashlib.sha256(data).hexdigest()


# The 2.0 source of truth is the immutable archive, never the active product.
CATALOG_SHA256 = "43b6e23e3faebfaa40c092d8d4438b96bd80e09e6ecff24521cb6819848e3d75"


def verify(root):
    root = Path(root)
    release = root / "releases/alsblk/2.0.0"
    catalogs = list(release.glob("*.json"))
    if (release.is_symlink() or len(catalogs) != 1 or catalogs[0].is_symlink()
            or digest(catalogs[0].read_bytes()) != CATALOG_SHA256):
        raise ValueError("Frozen component identity changed")
    metadata = json.loads(catalogs[0].read_bytes())
    if catalogs[0].name != metadata["product"] + "-2.0.0.json":
        raise ValueError("Frozen component identity changed")
    archive_path = release / metadata["archive"]
    if archive_path.is_symlink() or digest(archive_path.read_bytes()) != ARCHIVE_SHA256:
        raise ValueError("Original companion archive changed")
    records = {record["path"]: record for record in metadata["files"]}
    if len(records) != 30 or len(metadata["files"]) != 30:
        raise ValueError("Frozen member catalog changed")
    with zipfile.ZipFile(archive_path) as archive:
        infos = [item for item in archive.infolist() if not item.is_dir()]
        if len(infos) != 30 or {item.filename for item in infos} != set(records):
            raise ValueError("Original archive member catalog changed")
        for info in infos:
            name = PurePosixPath(info.filename)
            if (name.is_absolute() or ".." in name.parts or "\\" in info.filename or
                    stat.S_ISLNK(info.external_attr >> 16)):
                raise ValueError("Unsafe frozen archive member")
            data = archive.read(info)
            record = records[info.filename]
            if info.filename == "lsblk-auto.py" and digest(data) != RUNTIME_SHA256:
                raise ValueError("Frozen runtime changed")
            if len(data) != record["bytes"] or digest(data) != record["sha256"]:
                raise ValueError("Frozen member identity changed: " + info.filename)
    return metadata


def main():
    try:
        metadata = verify(Path(__file__).resolve().parent.parent)
    except (OSError, ValueError, KeyError, zipfile.BadZipFile) as error:
        print("Companion verification failed: " + str(error), file=sys.stderr)
        return 1
    print("Adaptive LSBLK package %s / runtime %s: original ZIP and %s members unchanged" %
          (metadata["package_version"], metadata["runtime_version"], len(metadata["files"])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
