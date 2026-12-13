"""Bounded observed source identity for source folders and executable archives."""
import datetime
import hashlib
import json
import os
from pathlib import Path
import stat
import zipfile

MAX_FILE = 64 * 1024 * 1024
MAX_FILES = 512


def read_stable(path):
    descriptor = os.open(str(path), os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    try:
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode) or not 0 <= before.st_size <= MAX_FILE:
            raise ValueError("Source identity requires bounded regular files")
        with os.fdopen(descriptor, "rb", closefd=False) as stream:
            data = stream.read(MAX_FILE + 1)
        after = os.fstat(descriptor)
        identity = lambda item: (item.st_dev, item.st_ino, item.st_size, item.st_mtime_ns, item.st_ctime_ns)
        if identity(before) != identity(after) or len(data) != after.st_size:
            raise ValueError("Application source changed during identity collection")
        return data
    finally:
        os.close(descriptor)


def source_identity():
    package = Path(__file__).parent
    root = package.parent
    entries = {}
    if root.is_file():
        archive_bytes = read_stable(root)
        import io
        with zipfile.ZipFile(io.BytesIO(archive_bytes)) as archive:
            seen = set()
            for entry in archive.infolist():
                name = entry.filename
                if name in seen or len(seen) >= MAX_FILES:
                    raise ValueError("Duplicate or excessive portable source members")
                seen.add(name)
                if name == "__main__.py":
                    name = "disktest.py"
                elif not name.startswith("disktest/") or name.endswith("/_build.json"):
                    continue
                else:
                    name = "source/" + name
                if entry.file_size > MAX_FILE or stat.S_ISLNK(entry.external_attr >> 16):
                    raise ValueError("Unsafe portable source member")
                entries[name] = archive.read(entry)
        artifact = {"path": str(root), "sha256": hashlib.sha256(archive_bytes).hexdigest(),
                    "bytes": len(archive_bytes), "route": "pyz"}
    else:
        # Retain the same logical member names across the source, managed,
        # wheel and portable layouts. Never hash a neighbouring product.
        if root.name == "source":
            root = root.parent
        for path in sorted(package.rglob("*")):
            if "__pycache__" in path.parts or path.suffix in (".pyc", ".pyo") or path.name == "_build.json":
                continue
            if path.is_symlink():
                raise ValueError("Linked runtime source is not an observed ordinary package")
            if path.is_file():
                if len(entries) >= MAX_FILES:
                    raise ValueError("Application source inventory exceeds its bound")
                entries["source/disktest/" + path.relative_to(package).as_posix()] = read_stable(path)
        launcher = root / "disktest.py"
        if launcher.is_file():
            entries["disktest.py"] = read_stable(launcher)
        artifact = {"path": str(root), "bytes": sum(len(value) for value in entries.values()),
                    "route": "source-or-managed" if launcher.is_file() else "wheel"}
    hashes = {name: hashlib.sha256(value).hexdigest() for name, value in sorted(entries.items())}
    encoded = json.dumps({"schema": 1, "files": hashes}, sort_keys=True, separators=(",", ":")).encode("utf-8")
    tree = hashlib.sha256(encoded).hexdigest()
    artifact.setdefault("sha256", tree)
    artifact.update(runtime_source_schema=1, runtime_source_hashes=hashes,
                    runtime_tree_sha256=tree,
                    observed_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"))
    return artifact
