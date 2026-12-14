"""Versioned names for the four payloads and independent release labels."""
import io
from pathlib import Path, PurePosixPath
import re
import subprocess
import tarfile


BACKEND = "tools/build/disktest_build.py"
MAX_SOURCE_BYTES = 128 * 1024 * 1024


def format_schema(version):
    match = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)(?:-rc\.(\d+))?", version)
    if not match:
        raise ValueError("Unsupported delivery version")
    release = tuple(map(int, match.groups()[:3]))
    return 2 if release > (0, 9, 0) or release == (0, 9, 0) and (match[4] is None or int(match[4]) >= 8) else 1


def payload_names(version):
    package = version.replace("-rc.", "rc")
    current = format_schema(version) == 2
    return {
        "installable" if current else "source": "DiskTest-" + version + "-python.zip",
        "pyz": "DiskTest-" + version + ".pyz",
        "wheel": "disktest-" + package + "-py3-none-any.whl",
        "source_archive" if current else "sdist": "disktest-" + package + (".tar.zst" if current else ".tar.gz"),
    }


def installable(manifest):
    return manifest["formats"]["installable" if manifest.get("schema", 1) == 2 else "source"]


def source_archive(manifest):
    return manifest["formats"]["source_archive" if manifest.get("schema", 1) == 2 else "sdist"]


def title_and_labels(version):
    match = re.fullmatch(r"([0-9]+\.[0-9]+\.[0-9]+)-rc\.([0-9]+)", version)
    title = "DiskTest %s RC %s" % match.groups() if match else "DiskTest " + version
    formats = {"schema": format_schema(version), "formats": payload_names(version)}
    roles = {installable(formats): "installable", formats["formats"]["pyz"]: "portable",
             formats["formats"]["wheel"]: "wheel", source_archive(formats): "source",
             "DELIVERY_MANIFEST.json": "manifest", "SHA256SUMS": "checksums", "VALIDATION.json": "validation"}
    return title, {name: title + " (" + role + ")" for name, role in roles.items()}


def compress_source(tar_bytes):
    if len(tar_bytes) > MAX_SOURCE_BYTES:
        raise ValueError("Source tar exceeds expansion bound")
    # Input size is known; one deterministic encoder lane shared by the
    # Ubuntu build and rebuild jobs. Encoder identity is in the manifest.
    result = subprocess.run(["zstd", "-19", "--single-thread", "--check", "-qc", "--stream-size=" + str(len(tar_bytes))],
                            input=tar_bytes, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True, timeout=120)
    encoder = subprocess.check_output(["zstd", "--version"], text=True, timeout=10).strip()
    return result.stdout, encoder


def extract_source(path, destination, version):
    """Extract the bounded canonical source project into a new private directory."""
    path, destination = Path(path), Path(destination)
    if path.stat().st_size > MAX_SOURCE_BYTES or destination.exists():
        raise ValueError("Source archive exceeds bound or destination already exists")
    if format_schema(version) == 2:
        # Limit the decoded stream during extraction, rather than accepting a
        # potentially unbounded subprocess output. Temporary file is private.
        import tempfile
        with tempfile.TemporaryFile() as raw:
            with subprocess.Popen(["zstd", "-dqc", "--", str(path)], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as worker:
                try:
                    data = worker.stdout.read(MAX_SOURCE_BYTES + 1)
                    if len(data) > MAX_SOURCE_BYTES:
                        raise ValueError("Source archive expansion exceeds bound")
                    if worker.wait(timeout=120):
                        raise ValueError("Source archive decompression failed")
                finally:
                    if worker.poll() is None:
                        worker.kill()
                        worker.wait()
            raw.write(data)
            raw.seek(0)
            with tarfile.open(fileobj=raw, mode="r:") as archive:
                return _extract_members(archive, destination, version)
    with tarfile.open(path, mode="r:gz") as archive:
        return _extract_members(archive, destination, version)


def _extract_members(archive, destination, version):
    prefix = "disktest-" + version.replace("-rc.", "rc")
    files, total = {}, 0
    for entry in archive:
        parts = PurePosixPath(entry.name).parts
        if (not entry.isfile() or not parts or parts[0] != prefix or len(parts) < 2 or
                any(p in ("", ".", "..") or "\\" in p for p in entry.name.split("/")) or
                entry.name in files or len(files) >= 4096 or not 0 <= entry.size <= MAX_SOURCE_BYTES):
            raise ValueError("Invalid source archive member: " + entry.name)
        total += entry.size
        if total > MAX_SOURCE_BYTES:
            raise ValueError("Expanded source archive exceeds bound")
        files[entry.name] = archive.extractfile(entry).read()
    # Original RC8 and RC9 archives placed the backend at the project root.
    # Never fall back to the old path for a current source distribution.
    legacy = version in ("0.9.0-rc.8", "0.9.0-rc.9") and prefix + "/disktest_build.py" in files
    backend = "disktest_build.py" if legacy else BACKEND
    if not all(prefix + "/" + n in files for n in ("pyproject.toml", "PKG-INFO", backend, "run.py")):
        raise ValueError("Incomplete source archive")
    destination.mkdir(mode=0o700)
    for name, data in files.items():
        member = destination / name
        member.parent.mkdir(parents=True, exist_ok=True)
        with member.open("xb") as stream:
            stream.write(data)
    return destination / prefix
