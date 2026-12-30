"""Dependency-free PEP 517 backend for the ordinary DiskTest Python package.

This is development/build code. Runtime imports never depend on this module.
The managed system installer remains the supported privileged command route.
"""
import ast
import base64
import csv
import gzip
import hashlib
import io
import os
from pathlib import Path
import re
import stat
import tarfile
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[2]
STAMP = (1980, 1, 1, 0, 0, 0)
SCRIPT = b'''#!/bin/sh
# Refuse before invoking Python from this ordinary user environment.
disktest_uid=$(command -p id -u) || exit 125
disktest_real=$(command -p id -ru) || exit 125
if [ "$disktest_uid" != "$disktest_real" ] || ! [ "$disktest_uid" -gt 0 ]; then
    printf '%s\\n' 'DiskTest wheel requires an ordinary user. Use a trusted managed installation.' >&2
    exit 125
fi
case "$0" in /*) disktest_entry=$0 ;; *) disktest_entry=$PWD/$0 ;; esac
disktest_bin=$(CDPATH= cd -- "${disktest_entry%/*}" && pwd -P) || exit 125
if [ ! -x "$disktest_bin/python" ]; then
    printf '%s\\n' 'DiskTest wheel command requires an isolated environment with bin/python. Use the managed installer or a virtual environment.' >&2
    exit 125
fi
exec "$disktest_bin/python" -I -B -c 'import sys; sys.argv=sys.argv[1:]; sys.dont_write_bytecode=True; sys.pycache_prefix="/dev/null/disktest-bytecode"; from disktest.bootstrap import console_main; sys.exit(console_main())' "$disktest_entry" "$@"
'''


def version(root=None):
    root = ROOT if root is None else Path(root)
    values = [node.value.value for node in ast.parse((root / "source/disktest/version.py").read_text()).body
              if isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant)
              and any(isinstance(target, ast.Name) and target.id == "VERSION" for target in node.targets)]
    if len(values) != 1 or not isinstance(values[0], str):
        raise ValueError("Package requires one literal version authority")
    match = re.fullmatch(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)(?:-rc\.([1-9][0-9]*))?", values[0])
    if match is None:
        raise ValueError("Package version must be a stable version or an explicit rc.N")
    return ".".join(match.group(index) for index in (1, 2, 3)) + ("rc" + match[4] if match[4] else "")


def package_files(root=None):
    root = ROOT if root is None else Path(root)
    package = root / "source/disktest"
    if (package / "procedure.py").is_file() and not (package / "bootstrap.py").is_file():
        raise ValueError("This version ships as source and PYZ. Use python3 -IBS tools/direct_archive.py dist")
    if package.is_symlink() or package.parent.is_symlink():
        raise ValueError("Application package cannot contain symbolic links")
    if not all((package / name).is_file() for name in ("__init__.py", "bootstrap.py", "engine.py", "version.py")):
        raise ValueError("Incomplete application source: extract the complete source bundle")
    result = {}
    for path in sorted(package.rglob("*")):
        if "__pycache__" in path.parts or path.suffix in (".pyc", ".pyo"):
            continue
        if path.is_symlink():
            raise ValueError("Application package cannot contain symbolic links")
        if path.is_file():
            if path.stat().st_size > 64 * 1024 * 1024 or len(result) >= 512:
                raise ValueError("Application package exceeds its declared bounds")
            result[path.relative_to(root).as_posix()] = path.read_bytes()
    return result


def metadata(root=None):
    root = ROOT if root is None else Path(root)
    return ("Metadata-Version: 2.1\nName: disktest\nVersion: " + version(root) +
            "\nSummary: Linux storage qualification with guarded execution\nRequires-Python: >=3.8\n"
            "Classifier: Operating System :: POSIX :: Linux\n"
            "Description-Content-Type: text/markdown\n\n" + (root / "README.md").read_text()).encode("utf-8")


def zip_bytes(files, executable=()):
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w") as archive:
        for name, data in sorted(files.items()):
            info = zipfile.ZipInfo(name, STAMP)
            info.create_system = 3
            info.external_attr = (stat.S_IFREG | (0o755 if name in executable else 0o644)) << 16
            archive.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=6)
    return output.getvalue()


def write_artifact(directory, name, data):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=".disktest-build-", dir=str(directory))
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, str(directory / name))
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    return name


def build_wheel(wheel_directory, config_settings=None, metadata_directory=None):
    release = version()
    prefix = "disktest-" + release
    info = prefix + ".dist-info/"
    files = {name[len("source/"):]: data for name, data in package_files().items()}
    files[info + "METADATA"] = metadata()
    files[info + "WHEEL"] = b"Wheel-Version: 1.0\nGenerator: disktest_build\nRoot-Is-Purelib: true\nTag: py3-none-any\n"
    script = prefix + ".data/scripts/disktest"
    files[script] = SCRIPT
    record = io.StringIO(newline="")
    writer = csv.writer(record, lineterminator="\n")
    for name, data in sorted(files.items()):
        encoded = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=").decode("ascii")
        writer.writerow((name, "sha256=" + encoded, str(len(data))))
    writer.writerow((info + "RECORD", "", ""))
    files[info + "RECORD"] = record.getvalue().encode("utf-8")
    return write_artifact(wheel_directory, prefix + "-py3-none-any.whl", zip_bytes(files, (script,)))


def source_tar():
    release = version()
    prefix = "disktest-" + release
    files = package_files()
    for name in ("run.py", "tools/build/disktest_build.py", "pyproject.toml", "README.md",
                 "install.py", "tools/disktest_launcher.py", "tools/inventory_custody.py"):
        files[name] = (ROOT / name).read_bytes()
    files["PKG-INFO"] = metadata()
    output = io.BytesIO()
    with tarfile.open(fileobj=output, mode="w", format=tarfile.PAX_FORMAT) as archive:
        for name, data in sorted(files.items()):
            info = tarfile.TarInfo(prefix + "/" + name)
            info.size, info.mode, info.mtime = len(data), 0o644, 0
            info.uid = info.gid = 0
            info.uname = info.gname = ""
            archive.addfile(info, io.BytesIO(data))
    return output.getvalue()


def build_sdist(sdist_directory, config_settings=None):
    output = io.BytesIO()
    with gzip.GzipFile(fileobj=output, mode="wb", filename="", mtime=0) as compressed:
        compressed.write(source_tar())
    return write_artifact(sdist_directory, "disktest-" + version() + ".tar.gz", output.getvalue())


def get_requires_for_build_wheel(config_settings=None):
    return []


def get_requires_for_build_sdist(config_settings=None):
    return []
