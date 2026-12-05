#!/usr/bin/env python3
"""Publish the exact independent companion distribution without changing latest."""
import argparse
import json
from pathlib import Path
import sys
import tempfile

from build_companion import ARCHIVE, SUPPORT_ARCHIVE, TAG, VERSION, build
from build_release import atomic_write, checksum_text, clean_snapshot, git
from publish_release import file_info, publish_preflighted
from publish_historical import PublicationError, require
from qualify_companion import validate
from assemble_validation import read_json

ROOT = Path(__file__).resolve().parent.parent


def local_release(root, directory, commit):
    root, directory = Path(root).resolve(), Path(directory).resolve()
    clean_snapshot(root, commit)
    notes = root / "docs/RELEASE_ADAPTIVE_LSBLK_2.0.0.md"
    notes_bytes = notes.read_bytes()
    require(notes_bytes == git(root, "show", commit + ":docs/RELEASE_ADAPTIVE_LSBLK_2.0.0.md"),
            "Companion notes differ from the exact source commit")
    with tempfile.TemporaryDirectory(prefix="companion-publication-") as temporary:
        manifest, rebuilt = build(root, Path(temporary))
        require(manifest["commit"] == commit, "Companion build source changed")
        for name, data in rebuilt.items():
            require((directory / name).read_bytes() == data, "Companion asset differs from independent rebuild: " + name)
    receipt = directory / "COMPANION_VALIDATION.json"
    validate(read_json(receipt), root, commit)
    files = {ARCHIVE: file_info(directory / ARCHIVE, "Original unchanged Adaptive LSBLK 2.0 archive"),
             SUPPORT_ARCHIVE: file_info(directory / SUPPORT_ARCHIVE, "Independent 2.0.0 installer distribution"),
             receipt.name: file_info(receipt, "Companion distribution qualification")}
    expected = checksum_text({name: Path(value["path"]).read_bytes() for name, value in files.items()})
    require((directory / "SHA256SUMS").read_bytes() == expected,
            "Companion checksums must bind exactly both archives and qualification")
    files["SHA256SUMS"] = file_info(directory / "SHA256SUMS", "SHA-256 checksums")
    return {"version": VERSION, "tag": TAG, "commit": commit, "title": "Adaptive LSBLK 2.0.0 (runtime 2.0)",
            "notes": file_info(notes), "body": notes_bytes.decode("utf-8"), "root": str(root), "files": files,
            "product": "lsblk-auto", "prerelease": False, "make_latest": False}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", required=True)
    parser.add_argument("--directory", type=Path, default=Path("dist-companion"))
    parser.add_argument("--commit", required=True)
    parser.add_argument("--publish", action="store_true")
    parser.add_argument("--report-json", type=Path)
    args = parser.parse_args(argv)
    try:
        local = local_release(ROOT, args.directory, args.commit)
        report = publish_preflighted(args.repo, local, "release/adaptive-lsblk-2.0.0", args.publish)
        if args.report_json:
            args.report_json.parent.mkdir(parents=True, exist_ok=True)
            atomic_write(args.report_json, (json.dumps(report, indent=2) + "\n").encode())
    except (OSError, ValueError, KeyError, RuntimeError) as error:
        print("Companion publication rejected: " + str(error), file=sys.stderr)
        return 1
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
