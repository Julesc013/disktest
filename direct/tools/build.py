"""Reproducible self-contained source ZIP and directly executable Python archive."""
import argparse
from pathlib import Path
import re
import zipfile

BASE = Path(__file__).resolve().parents[1]


def pack(path, files, launcher=False):
    with path.open("xb") as stream:
        if launcher:
            stream.write(b"#!/usr/bin/env python3\n")
        with zipfile.ZipFile(stream, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for name, content in sorted(files.items()):
                info = zipfile.ZipInfo(name)
                info.external_attr = 0o100644 << 16
                archive.writestr(info, content, compress_type=zipfile.ZIP_DEFLATED)
    if launcher:
        path.chmod(0o755)


def build(out):
    source = BASE / "source"
    package = {f.relative_to(source).as_posix(): f.read_bytes()
               for f in (source / "disktest").glob("*.py")}
    version = re.search(rb'VERSION = "([^"]+)"', package["disktest/__init__.py"])[1].decode()
    stem = "DiskTest-" + version
    out.mkdir(exist_ok=True, parents=True)
    pack(out / (stem + ".pyz"), {**package, "__main__.py": (
        b"from disktest.cli import main\nimport sys\nraise SystemExit(main(sys.argv[1:]))\n")}, True)
    files = {"source/" + f: body for f, body in package.items()}
    for name in ("run.py", "README.md"):
        files[name] = (BASE / name).read_bytes()
    pack(out / (stem + "-source.zip"), files)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    build(parser.parse_args().out)
