#!/usr/bin/env python3
"""Build the two independent alsblk downloads, or compare existing files to source."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import re
import stat
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "source" / "alsblk"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def payloads(source=SOURCE):
    expected = {"alsblk.py", "setup.sh", "alsblk.example.conf", "__main__.py", "README.md"}
    actual = {p.name for p in source.iterdir() if p.name != "__pycache__"}
    if source.is_symlink() or actual != expected:
        raise ValueError("unexpected source tree")
    for name in expected:
        if not (source / name).is_file() or (source / name).is_symlink():
            raise ValueError("expected regular source file " + name)
    runtime = (source / "alsblk.py").read_bytes()
    setup = (source / "setup.sh").read_bytes()
    versions = re.findall(rb'^VERSION = "([0-9]+\.[0-9]+\.[0-9]+(?:-rc\.[0-9]+)?)"$', runtime, re.M)
    if len(versions) != 1 or setup.count(b"\nexpected=source\n") != 1:
        raise ValueError("ambiguous version or installer template")
    version = versions[0].decode("ascii")
    setup = setup.replace(b"\nexpected=source\n", b"\nexpected=" + digest(runtime).encode() + b"\n")
    members = {name: (source / name).read_bytes() for name in sorted(expected)}
    members.update({"setup.sh": setup, "alsblk.py": runtime})
    for data in members.values():
        if re.search(rb"adaptive[-_]?lsblk", data, re.I):
            raise ValueError("obsolete technical name in active product")
    manifest = {key: dict(size=len(data), sha256=digest(data)) for key, data in members.items()}
    members["manifest.json"] = (json.dumps(dict(product="alsblk", schema=1, files=manifest),
                                           sort_keys=True, indent=2) + "\n").encode()
    archive = io.BytesIO()
    # Stored members make release bytes independent of the zlib version.
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_STORED) as bundle:
        for name, data in sorted(members.items()):
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.create_system = 3
            mode = 0o755 if name in ("alsblk.py", "setup.sh") else 0o644
            info.external_attr = (stat.S_IFREG | mode) << 16
            bundle.writestr(info, data)
    return version, {"alsblk.py": runtime, "alsblk-setup-v%s.zip" % version: archive.getvalue()}


def build(dest, check=False, tag=None):
    version, files = payloads()
    if tag and tag != "alsblk-v" + version:
        raise ValueError("tag and source version disagree")
    if not check:
        dest.mkdir(parents=True, exist_ok=True)
        if dest.is_symlink() or any(dest.iterdir()):
            raise ValueError("build requires a fresh output directory")
        for name, data in files.items():
            path = dest / name
            with path.open("xb") as output:
                output.write(data)
            path.chmod(0o755 if name == "alsblk.py" else 0o644)
    if dest.is_symlink() or set(p.name for p in dest.iterdir()) != set(files):
        raise ValueError("unexpected release files")
    for name, data in files.items():
        path = dest / name
        if path.is_symlink() or not path.is_file() or path.read_bytes() != data:
            raise ValueError("asset differs from source build: " + name)
        print(digest(data) + "  " + name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--tag")
    args = parser.parse_args()
    try:
        build(args.directory, args.check, args.tag)
    except (OSError, ValueError) as exc:
        sys.exit(str(exc))
