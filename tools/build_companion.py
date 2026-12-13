#!/usr/bin/env python3
"""Build independent Adaptive LSBLK installer support around frozen original bytes."""
import argparse
import datetime
import io
import json
from pathlib import Path
import sys
import zipfile

from build_release import PackageError, atomic_write, checksum_text, clean_snapshot, digest, git
from verify_companion import verify, ARCHIVE_SHA256, RUNTIME_SHA256

ROOT = Path(__file__).resolve().parent.parent
VERSION = "2.0.0"
TAG = "adaptive-lsblk-v2.0.0"
ARCHIVE = "lsblk-auto-2.0.zip"
SUPPORT_ARCHIVE = "Adaptive-LSBLK-2.0.0-installer.zip"


def build(root, output):
    root, output = Path(root).resolve(), Path(output).resolve()
    commit = clean_snapshot(root)
    metadata = verify(root)
    tree = git(root, "rev-parse", commit + "^{tree}").decode().strip()
    def committed(name):
        data = git(root, "show", commit + ":" + name)
        if data != (root / name).read_bytes():
            raise PackageError("Companion input differs from committed source: " + name)
        return data
    original = committed("releases/alsblk/2.0.0/" + ARCHIVE)
    if digest(original) != ARCHIVE_SHA256:
        raise PackageError("Original companion archive identity changed")
    payload = {
        "install.py": committed("install.py"),
        "README.md": committed("docs/alsblk/README.md"),
        "docs/INSTALLATION.md": committed("docs/INSTALLATION.md"),
        "releases/alsblk/2.0.0/" + ARCHIVE: original,
        "releases/alsblk/2.0.0/adaptive-lsblk-2.0.0.json": committed("releases/alsblk/2.0.0/adaptive-lsblk-2.0.0.json"),
    }
    manifest = {"schema": 1, "product": "adaptive-lsblk", "package_version": VERSION,
                "runtime_version": "2.0", "tag": TAG, "commit": commit, "tree": tree,
                "original_archive_sha256": ARCHIVE_SHA256, "runtime_sha256": RUNTIME_SHA256,
                "original_member_count": len(metadata["files"]), "make_latest": False,
                "scope": "Independent installer support around the unchanged original companion archive",
                "files": [{"path": name, "bytes": len(data), "sha256": digest(data)}
                          for name, data in sorted(payload.items())]}
    payload["COMPANION_MANIFEST.json"] = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode()
    payload["SHA256SUMS"] = checksum_text(payload)
    timestamp = int(git(root, "show", "-s", "--format=%ct", commit))
    moment = datetime.datetime.fromtimestamp(timestamp, datetime.timezone.utc)
    date_time = (moment.year, moment.month, moment.day, moment.hour, moment.minute, moment.second // 2 * 2)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_STORED) as archive:
        for name, data in sorted(payload.items()):
            info = zipfile.ZipInfo("Adaptive-LSBLK-2.0.0-installer/" + name, date_time)
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, data)
    clean_snapshot(root, commit)
    output.mkdir(parents=True, exist_ok=True)
    result = {ARCHIVE: original, SUPPORT_ARCHIVE: buffer.getvalue()}
    for name, data in result.items():
        atomic_write(output / name, data)
    atomic_write(output / "SHA256SUMS", checksum_text(result))
    return manifest, result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=Path("dist-companion"))
    args = parser.parse_args(argv)
    try:
        manifest, files = build(ROOT, args.output_dir)
    except (OSError, ValueError, KeyError, PackageError, zipfile.BadZipFile) as error:
        print("Companion build rejected: " + str(error), file=sys.stderr)
        return 1
    print(json.dumps({"commit": manifest["commit"], "tag": TAG,
                      "assets": {name: {"bytes": len(data), "sha256": digest(data)} for name, data in files.items()}}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
