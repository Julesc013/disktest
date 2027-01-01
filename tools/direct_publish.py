"""Bind the RC26 distributions to the guest and reuse the reviewed publication transaction."""
import argparse
import json
import os
import re
from pathlib import Path
import subprocess
import tempfile
import zipfile

from build_release import clean_snapshot, digest
from direct_archive import build
from publish_release import file_info, publish_preflighted, release_branch, require

ROOT = Path(__file__).resolve().parents[1]
VERSION = "0.9.0-rc.26"
PORTABLE = "DiskTest-" + VERSION + ".pyz"
SOURCE = "DiskTest-" + VERSION + "-source.zip"
SETUP = "DiskTest-" + VERSION + "-setup.zip"
LABELS = {SETUP: "Offline setup (ZIP)", PORTABLE: "Portable single file (Python)", SOURCE: "Runnable source (ZIP)",
          "SHA256SUMS": "Optional SHA-256 checksums"}
WITNESSES = ("Verified offline user and system setup, independent launch and ordinary refusal.",
             "Verified complete installed order and transcript.",
             "Verified system removal after managed orders.",
             "Direct inspection and refusal passed.", "Busy ordinary mount refused without testing.",
             "Competing writer refused before unmount.", "Changed mount set refused before unmount.",
             "Independent assessment records matched all 27 completed and interrupted sessions.",
             "Verified controller mptsas ", "Verified controller ahci ",
             "Verified controller usb-storage ", "Verified controller nvme ",
             "Eight SAS orders overlapped on one controller.",
             "Second order through alias refused before unmount.", "Active swap retained.",
             "Interrupt settled and disclosed two skips", "Interrupt settled and disclosed End",
             "Ten peers completed before the throttled eleventh order.", "DISKTEST_SYNTHETIC_COMPLETE")


def smoke(directory):
    directory = directory.resolve()
    with tempfile.TemporaryDirectory() as tmp:
        with zipfile.ZipFile(directory / SOURCE) as z:
            z.extractall(tmp)
        for path in (directory / PORTABLE, Path(tmp) / "run.py"):
            reply = subprocess.run(["python3", "-IBS", str(path), "--version"], cwd=tmp,
                                   check=True, timeout=15, capture_output=True, text=True)
            require(reply.stdout.strip() == "DiskTest " + VERSION, "Wrong version in " + path.name)
        with zipfile.ZipFile(directory / SETUP) as z:
            require(z.read("disktest.pyz") == (directory / PORTABLE).read_bytes(), "Setup payload differs")
        subprocess.run(["python3", "-IBS", str(directory / SETUP), "--prefix", tmp, "--dry-run"],
                       cwd=tmp, check=True, timeout=15, capture_output=True)


def prepare(directory, console=None):
    require(release_branch(VERSION) == "main", "Direct candidate must publish from main: " + VERSION)
    build(directory)
    lines = []
    for name in sorted((SOURCE, PORTABLE, SETUP)):
        value = digest((directory / name).read_bytes())
        lines.append(value + "  " + name + "\n")
        if console is not None:
            require(value + "  /delivery/" + name in console, "Different guest payload: " + name)
    if console is not None:
        for witness in WITNESSES:
            require(witness in console, "Guest missing " + witness)
        receipts = re.findall(r"^Verified full SAS order (sd[a-z]+) ([0-9]+)\r?$", console, re.M)
        require(len({name for name, _ in receipts}) == 8 and
                sorted(int(size) for _, size in receipts) == [128 * 1048576] * 7 + [132 * 1048576],
                "Expected eight distinct full SAS order receipts with the approved capacities")
        require(console.count("Independent verification passed for") == 2 and
                " 512 zero" in console and " 4096 read" in console, "Missing full device check")
    with (directory / "SHA256SUMS").open("x", encoding="ascii") as stream:
        stream.writelines(lines)
    print("".join(lines), end="")
    smoke(directory)


def compare(expected, supplied):
    for directory in (expected, supplied):
        require(set(p.name for p in directory.iterdir()) == set(LABELS), "Unexpected build file set")
    for name in LABELS:
        require(not (supplied / name).is_symlink() and
                (expected / name).read_bytes() == (supplied / name).read_bytes(),
                "Release differs from reviewed build: " + name)


def release_metadata(directory, commit):
    notes = ROOT / ("docs/RELEASE_" + VERSION + ".md")
    return dict(version=VERSION, tag="v" + VERSION, commit=commit, title="DiskTest 0.9 RC26",
                notes=file_info(notes), body=notes.read_text(encoding="utf-8"), root=str(ROOT),
                files={name: file_info(directory / name, label) for name, label in LABELS.items()},
                prerelease=True, make_latest=False)


def publish(directory):
    commit = clean_snapshot(ROOT, os.environ["GITHUB_SHA"])
    require(os.environ["GITHUB_REF"] == "refs/heads/main", "Only the current main commit can publish")
    meta = release_metadata(directory, commit)
    result = publish_preflighted(os.environ["GITHUB_REPOSITORY"], meta, "main", publish=True)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prepare", type=Path, required=True)
    parser.add_argument("--console", type=Path)
    parser.add_argument("--compare", type=Path)
    parser.add_argument("--publish", action="store_true")
    args = parser.parse_args()
    if args.publish and not (args.console and args.compare):
        parser.error("Publication requires the independent build and the guest console")
    dest = args.prepare.resolve()
    prepare(dest, args.console.read_text(errors="replace") if args.console else None)
    if args.compare:
        compare(dest, args.compare)
    if args.publish:
        publish(dest)
