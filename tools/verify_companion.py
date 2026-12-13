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


def verify(root):
    root = Path(root)
    release = root / "releases/alsblk/2.0.0"
    metadata = json.loads((release / "adaptive-lsblk-2.0.0.json").read_text(encoding="utf-8"))
    expected = {"schema": 1, "product": "adaptive-lsblk", "package_version": "2.0.0",
                "runtime_version": "2.0", "tag": "adaptive-lsblk-v2.0.0",
                "archive": "lsblk-auto-2.0.zip", "directory": "adaptive-lsblk-2.0",
                "original_archive_sha256": ARCHIVE_SHA256, "runtime_sha256": RUNTIME_SHA256}
    if any(metadata.get(key) != value for key, value in expected.items()):
        raise ValueError("Frozen component identity changed")
    archive_path = release / metadata["archive"]
    if archive_path.is_symlink() or digest(archive_path.read_bytes()) != ARCHIVE_SHA256:
        raise ValueError("Original companion archive changed")
    records = {record["path"]: record for record in metadata["files"]}
    if len(records) != 30 or len(metadata["files"]) != 30:
        raise ValueError("Frozen member catalog changed")
    frozen = root / "source/alsblk"
    actual = {path.relative_to(frozen).as_posix() for path in frozen.rglob("*") if path.is_file()}
    if frozen.is_symlink() or actual != {"lsblk-auto.py", "lsblk-auto.example.conf"}:
        raise ValueError("Unexpected or missing frozen component members")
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
            path = frozen.joinpath(*name.parts)
            if info.filename in actual and (path.is_symlink() or path.read_bytes() != data):
                raise ValueError("Frozen member changed: " + info.filename)
            if len(data) != record["bytes"] or digest(data) != record["sha256"]:
                raise ValueError("Frozen member identity changed: " + info.filename)
    if digest((frozen / "lsblk-auto.py").read_bytes()) != RUNTIME_SHA256:
        raise ValueError("Frozen runtime changed")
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
