"""One bounded, local snapshot. Never import code to discover what it contains."""
from dataclasses import dataclass
import hashlib
from io import BytesIO
import json
from pathlib import Path
import re
import stat
import zipfile

from . import Problem, STATE_SCHEMA

MAX_PAYLOAD = 16 * 1024 * 1024
MAX_ARCHIVE = 256 * 1024 * 1024
MAX_EXPANDED = 512 * 1024 * 1024
APP = ("__init__", "__main__", "assessment", "cli", "command", "device", "filesystem", "health",
       "media", "model", "output", "policy", "procedure", "version")
SETUP = ("__init__", "cli", "payload", "store", "transaction")
FILES = ("disktest_entry.py", *(f"disktest/{name}.py" for name in APP),
         *(f"disktest_setup/{name}.py" for name in SETUP))
# The installed launcher and RC26 media use disktest_setup inside the PYZ.
SOURCE_FILES = tuple(name.replace("disktest_setup/", "disktest/setup/") for name in FILES)
PACKAGES = ("disktest/setup/", "disktest_setup/", "disktest/")
INCOMPATIBLE = "Incompatible DiskTest inventory. Run setup from the complete, trusted distribution."
MAIN = b"from disktest_entry import main\nimport sys\nraise SystemExit(main(sys.argv[1:]))\n"
VERSION = r"[0-9]+\.[0-9]+\.[0-9]+(?:-(?:alpha|beta|rc)\.[0-9]+)?"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def pack(files, executable=False):
    buf = BytesIO()
    if executable:
        buf.write(b"#!/usr/bin/env python3\n")
    with zipfile.ZipFile(buf, "w") as archive:
        for name, content in sorted(files.items()):
            info = zipfile.ZipInfo(name)
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, content)
    return buf.getvalue()


def read(path, limit):
    if path.is_symlink() or not path.is_file() or path.stat().st_size > limit:
        raise Problem(f"Missing, linked or oversized file — {path}")
    with path.open("rb") as handle:
        data = handle.read(limit + 1)
    if len(data) > limit:
        raise Problem(f"File exceeds the input limit — {path}")
    return data


def members(archive):
    names = set()
    size = 0
    for item in archive.infolist():
        name = item.filename.rstrip("/")
        parts = name.split("/")
        size += item.file_size
        kind = stat.S_IFMT(item.external_attr >> 16)
        if (not name or set(parts) & {"", ".", ".."} or "\\" in name or ":" in parts[0]
                or item.orig_filename != item.filename or name in names or item.flag_bits & 1
                or kind not in (0, stat.S_IFREG, stat.S_IFDIR) or item.file_size > MAX_ARCHIVE
                or size > MAX_EXPANDED or len(names) >= 10000):
            raise Problem("Unsafe, duplicate or oversized archive member")
        names.add(name)
    return names


def declaration(data, key):
    found = re.findall(rf'^{key} = "({VERSION})"$', data.decode(), re.M)
    if len(found) != 1:
        raise Problem(f"Missing or ambiguous {key}")
    return found[0]


def local_members(base):
    for package in PACKAGES:
        directory = base / "source" / package
        if not directory.exists() and not directory.is_symlink():
            continue
        if directory.resolve() != directory or not directory.is_dir():
            raise Problem(INCOMPATIBLE)
        for file in directory.iterdir():
            yield package + file.name


def portable(get, names):
    # Never silently repack a newer program without its new code or data.
    names = set(names)
    nested = "disktest/setup" in names or any(n.startswith("disktest/setup/") for n in names)
    if nested and ("disktest_setup" in names or any(n.startswith("disktest_setup/") for n in names)):
        raise Problem(INCOMPATIBLE)
    inputs = SOURCE_FILES if nested else FILES
    for name in names.difference(inputs, {"disktest/setup"}):
        for package in PACKAGES:
            if name.startswith(package):
                member = name.removeprefix(package)
                if member not in ("README.md", "__pycache__") and not member.startswith("__pycache__/"):
                    raise Problem(INCOMPATIBLE)
                break
    files = {}
    total = 0
    for name, source in zip(FILES, inputs, strict=True):
        data = get("source/" + source)
        total += len(data)
        if total > MAX_PAYLOAD:
            raise Problem("Source exceeds the portable limit")
        files[name] = data
    return pack(dict(files, **{"__main__.py": MAIN}), True)


@dataclass(frozen=True)
class Package:
    data: bytes
    info: dict


def identify(data):
    if len(data) > MAX_PAYLOAD:
        raise Problem("Oversized program")
    with zipfile.ZipFile(BytesIO(data)) as archive:
        if members(archive) != set(FILES) | {"__main__.py"} or sum(
                f.file_size for f in archive.infolist()) > MAX_PAYLOAD:
            raise Problem(INCOMPATIBLE)
        files = {name: archive.read(name) for name in archive.namelist()}
    if files["__main__.py"] != MAIN:
        raise Problem("Incompatible entry protocol")
    setup = files["disktest_setup/__init__.py"]
    if re.findall(rb"^STATE_SCHEMA = ([0-9]+)$", setup, re.M) != [str(STATE_SCHEMA).encode()]:
        raise Problem("Unsupported setup state. Use compatible media.")
    return {"product": "disktest", "version": declaration(files["disktest/version.py"], "VERSION"),
            "setup_version": declaration(setup, "SETUP_VERSION"), "schema": STATE_SCHEMA,
            "payload": digest(data), "bytes": len(data)}


def from_archive(data):
    with zipfile.ZipFile(BytesIO(data)) as archive:
        names = members(archive)
        if "disktest.pyz" in names:
            if (names != {"__main__.py", "disktest.pyz", "manifest.json", "INSTALLATION.md"}
                    or archive.getinfo("manifest.json").file_size > 4096
                    or archive.getinfo("disktest.pyz").file_size > MAX_PAYLOAD):
                raise Problem("Unexpected setup ZIP contents")
            manifest = json.loads(archive.read("manifest.json"))
            if not isinstance(manifest, dict):
                raise Problem("Missing product record")
            return archive.read("disktest.pyz"), manifest
        if "disktest_entry.py" in names:
            return data, None
        roots = [name[:-6] for name in names if name == "run.py" or
                 (name.endswith("/run.py") and name.count("/") == 1)]
        if len(roots) != 1:
            raise Problem("Expected one DiskTest source root")
        def source(name):
            member = roots[0] + name
            if member not in names or archive.getinfo(member).file_size > MAX_PAYLOAD:
                raise Problem(f"Missing or oversized source — {name}")
            return archive.read(member)
        prefix = roots[0] + "source/"
        return portable(source, (n[len(prefix):] for n in names if n.startswith(prefix))), None


def resolve_source(path, verify="auto", expected=None, accept=None):
    path = Path(path).expanduser().absolute()
    embedded = None
    if path.is_dir():
        if not (path / "run.py").is_file():
            raise Problem("Choose a DiskTest directory containing run.py")
        base = path.resolve()
        def source(name):
            file = base / name
            if file.resolve() != file:
                raise Problem("Linked source member")
            return read(file, MAX_PAYLOAD)
        data = portable(source, local_members(base))
        outer, origin = digest(data), "local build"
    else:
        raw = read(path, MAX_ARCHIVE)
        data, embedded = from_archive(raw)
        outer, origin = digest(raw), "origin unverified"
    info = identify(data)
    if embedded is not None and any(embedded.get(k) != info[k] for k in
                                    ("product", "schema", "version", "setup_version", "bytes")):
        raise Problem("Setup record disagrees with the enclosed program")
    checks = []
    if expected:
        checks.append(("explicit SHA-256", expected.lower(), outer))
    if verify == "required" and (not expected or accept):
        raise Problem("Strict verification needs an independent expected SHA-256 and no override")
    if verify != "off":
        if embedded is not None:
            checks.append(("manifest", embedded.get("payload"), info["payload"]))
        sidecar = path.parent / "SHA256SUMS"
        if path.is_file() and sidecar.is_file() and not sidecar.is_symlink():
            for line in read(sidecar, 1024 * 1024).decode().splitlines():
                pair = line.split(maxsplit=1)
                if len(pair) == 2 and pair[1].lstrip("*") == path.name:
                    checks.append(("local SHA256SUMS", pair[0].lower(), outer))
    failures = [f"{name} expected {want}, observed {got}" for name, want, got in checks if want != got]
    if failures and accept != outer:
        raise Problem("Verification mismatch. " + ". ".join(failures))
    if accept and not failures:
        raise Problem("No mismatch to override")
    state = "mismatch overridden" if failures else "matched" if checks else (
        "checks skipped" if verify == "off" else "unverified")
    return Package(data, dict(info, origin=origin, integrity=state, input_sha256=outer,
                              checks=[c[0] for c in checks], exceptions=failures))
