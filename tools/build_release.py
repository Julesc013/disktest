#!/usr/bin/env python3
"""Build a reproducible public release from a clean, committed Git snapshot."""
import argparse
import ast
import datetime
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
import tempfile
import zipfile


# Match the self-contained managed installer's reviewed acquisition/member
# contract. A build must not succeed with an archive its own installer refuses.
MAX_SOURCE_ARCHIVE = 128 * 1024 * 1024
MAX_FILE = 64 * 1024 * 1024
MAX_EXPANDED_ARCHIVE = 128 * 1024 * 1024
MAX_ARCHIVE_MEMBERS = 4096

ROOT_FILES = frozenset(("run.py", "install.py", "README.md", "CONTRIBUTING.md", "CHANGELOG.md", "TODO.md",
                        "AGENTS.md", "pyproject.toml"))
# Examples must be opted into individually. Never package workbench settings.
PUBLIC_EXAMPLES = frozenset(("examples/disktest/policy.example.json",
                             "examples/disktest/preferences.example.json"))
PUBLIC_DIRS = frozenset(("docs", "tests", "tools"))
# Historical image evidence remains accessible at its original Git revision.
# Current releases qualify actual text independently of these three galleries.
ARCHIVED_GALLERIES = ("docs/images/", "docs/0.9.0/rc5/control-gallery/", "docs/0.9.0/rc5/route-gallery/")
EXCLUDED_PARTS = frozenset(("__pycache__", "evidence", "private", "raw_private",
                            "raw-logs", "raw_logs", ".git"))


class PackageError(Exception):
    pass


def git(root, *arguments):
    result = subprocess.run(["git", "-C", str(root)] + list(arguments),
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if result.returncode:
        raise PackageError("Git command failed: " + result.stderr.decode("utf-8", "replace").strip())
    return result.stdout


def clean_snapshot(root, expected_commit=None):
    if git(root, "status", "--porcelain", "--untracked-files=no"):
        raise PackageError("Tracked files have uncommitted changes; commit before packaging.")
    commit = git(root, "rev-parse", "--verify", "HEAD").decode("ascii").strip()
    if expected_commit is not None and commit != expected_commit:
        raise PackageError("HEAD changed while packaging; rebuild the new committed revision.")
    return commit


ALSBLK_INPUTS = ("source/alsblk/", "releases/alsblk/", "tests/alsblk/", "tests/fixtures/alsblk/",
                 "tests/delivery/alsblk/", "tests/integration/alsblk/", "docs/alsblk/", "tools/measure/alsblk/", "tools/alsblk/")


def adaptive_input(path):
    return PurePosixPath(path).as_posix().startswith(ALSBLK_INPUTS)


def public_path(name):
    parts = PurePosixPath(name).parts
    if (not parts or name.startswith("/") or "\\" in name or
            any(part in (".", "..") for part in parts) or
            any(ord(character) < 32 or ord(character) == 127 for character in name)):
        raise PackageError("Nonportable or unsafe tracked path: " + repr(name))
    # Keep historical review bundles in the exact source tree. Never filter
    # by extension outside the documentation receipt directories.
    if (parts[0] == "docs" and "receipts" in parts[1:-1]
            and name.endswith((".zip", ".gz", ".xz", ".zst"))):
        return False
    # The CI-only synthetic HBA and private VM bootstrap belong to the
    # repository. They are never operator or installation tools.
    if name.startswith("tools/guest/"):
        return False
    return (not adaptive_input(name) and not name.startswith(ARCHIVED_GALLERIES) and not EXCLUDED_PARTS.intersection(parts) and not name.endswith((".pyc", ".pyo")) and
            (name in ROOT_FILES or name in PUBLIC_EXAMPLES or parts[0] in PUBLIC_DIRS or name.startswith("source/disktest/")))


def release_version(source):
    try:
        assignments = [node.value for node in ast.parse(source.decode("utf-8")).body
                       if isinstance(node, ast.Assign) and
                       any(isinstance(target, ast.Name) and target.id == "VERSION"
                           for target in node.targets)]
    except (UnicodeError, SyntaxError) as error:
        raise PackageError("Cannot parse committed runtime: " + str(error)) from error
    if (len(assignments) != 1 or not isinstance(assignments[0], ast.Constant) or
            not isinstance(assignments[0].value, str)):
        raise PackageError("Runtime must declare one literal VERSION string.")
    version = assignments[0].value
    match = re.fullmatch(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)"
                         r"(?:-([0-9A-Za-z.-]+))?(?:\+([0-9A-Za-z.-]+))?", version)
    if not match:
        raise PackageError("Runtime VERSION must use semantic versioning.")
    for identifiers in match.group(4, 5):
        if identifiers is not None and any(not item for item in identifiers.split(".")):
            raise PackageError("Runtime VERSION contains an empty identifier.")
    if match.group(4) and any(item.isdigit() and len(item) > 1 and item.startswith("0")
                             for item in match.group(4).split(".")):
        raise PackageError("Numeric prerelease identifiers cannot have leading zeroes.")
    return version


def digest(data):
    return hashlib.sha256(data).hexdigest()


def read_git_blobs(root, object_ids):
    """Read immutable blobs in one bounded Git process, checking its wire format.

    Object identifiers come from ls-tree, never caller-supplied rev expressions.
    One request/response pair is consumed before sending the next request so a
    large source tree cannot deadlock two full pipes or buffer a second archive.
    """
    requested = list(dict.fromkeys(object_ids))
    if any(re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", value) is None for value in requested):
        raise PackageError("Invalid Git blob identifier")
    if not requested:
        return {}
    result = {}
    with tempfile.TemporaryFile() as errors:
        process = subprocess.Popen(["git", "-C", str(root), "cat-file", "--batch"],
                                   stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                   stderr=errors)
        try:
            for object_id in requested:
                process.stdin.write((object_id + "\n").encode("ascii"))
                process.stdin.flush()
                header = process.stdout.readline(256)
                match = re.fullmatch(rb"([0-9a-f]{40}|[0-9a-f]{64}) blob ([0-9]+)\n", header)
                if match is None or match[1].decode("ascii") != object_id:
                    raise PackageError("Malformed or mismatched Git batch object header")
                size = int(match[2])
                if size > 64 * 1024 * 1024:
                    raise PackageError("Public source member exceeds the 64 MiB bound")
                data = process.stdout.read(size)
                if len(data) != size or process.stdout.read(1) != b"\n":
                    raise PackageError("Truncated Git batch object")
                algorithm = hashlib.sha1 if len(object_id) == 40 else hashlib.sha256
                observed = algorithm(b"blob " + str(size).encode("ascii") + b"\0" + data).hexdigest()
                if observed != object_id:
                    raise PackageError("Git batch object content does not match its identifier")
                result[object_id] = data
            process.stdin.close()
            if process.stdout.read(1):
                raise PackageError("Unexpected trailing Git batch output")
            if process.wait(timeout=30):
                raise PackageError("Git batch object reader failed")
        except (OSError, ValueError, subprocess.TimeoutExpired) as error:
            raise PackageError("Cannot read committed Git blobs: " + str(error)) from error
        finally:
            if process.poll() is None:
                process.kill()
                process.wait()
            if not process.stdin.closed:
                process.stdin.close()
            process.stdout.close()
    return result


def checksum_text(files):
    return "".join(digest(files[name]) + "  " + name + "\n" for name in sorted(files)).encode("utf-8")


def atomic_write(path, data):
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=str(path.parent), prefix=".disktest-package-", delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(str(temporary), str(path))
    finally:
        if temporary is not None and temporary.exists():
            temporary.unlink()


def build_release(root, output_dir, expected_version=None):
    root, output_dir = Path(root).resolve(), Path(output_dir).resolve()
    commit = clean_snapshot(root)
    tree = git(root, "rev-parse", commit + "^{tree}").decode("ascii").strip()
    payload, modes, tracked, objects = {}, {}, set(), {}
    for entry in git(root, "ls-tree", "-rz", commit).split(b"\0"):
        if not entry:
            continue
        metadata, raw_name = entry.split(b"\t", 1)
        mode, kind, object_id = metadata.decode("ascii").split()
        try:
            name = raw_name.decode("utf-8")
        except UnicodeError as error:
            raise PackageError("Tracked paths must be UTF-8.") from error
        tracked.add(name)
        if kind != "blob" or mode not in ("100644", "100755"):
            raise PackageError("Unsupported tracked mode/type (links and submodules are forbidden): " + name)
        if public_path(name):
            objects[name] = object_id
            modes[name] = mode
    blobs = read_git_blobs(root, objects.values())
    payload = {name: blobs[object_id] for name, object_id in objects.items()}
    if not {"run.py", "README.md"}.issubset(payload):
        raise PackageError("The committed release must contain run.py and README.md.")
    version = release_version(payload.get("source/disktest/version.py", payload["run.py"]))
    if expected_version is not None and version != expected_version:
        raise PackageError("Expected version %s; committed runtime is %s." % (expected_version, version))
    package_name = "DiskTest-" + version + "-python"
    archive_name = package_name + ".zip"
    for name in (archive_name, "SHA256SUMS"):
        try:
            relative = (output_dir / name).relative_to(root).as_posix()
        except ValueError:
            continue
        if relative in tracked:
            raise PackageError("Package output would replace a tracked file: " + relative)

    manifest = {
        "schema": 1, "version": version, "commit": commit, "tree": tree,
        "runtime_sha256": digest(payload["run.py"]),
        "files": [{"path": name, "bytes": len(payload[name]),
                   "sha256": digest(payload[name]), "mode": modes[name]} for name in sorted(payload)],
        "scope": "Committed public source package; validation results are reported separately.",
        "physical_qualification": False,
    }
    payload["RELEASE_MANIFEST.json"] = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode("utf-8")
    payload["SHA256SUMS"] = checksum_text(payload)
    if (len(payload) > MAX_ARCHIVE_MEMBERS or
            any(len(data) > MAX_FILE for data in payload.values()) or
            sum(len(data) for data in payload.values()) > MAX_EXPANDED_ARCHIVE):
        raise PackageError("Committed public source exceeds installer member/expanded archive budget.")
    timestamp = int(git(root, "show", "-s", "--format=%ct", commit))
    moment = datetime.datetime.fromtimestamp(timestamp, datetime.timezone.utc)
    moment = min(max(moment, datetime.datetime(1980, 1, 1, tzinfo=datetime.timezone.utc)),
                 datetime.datetime(2107, 12, 31, 23, 59, 58, tzinfo=datetime.timezone.utc))
    date_time = (moment.year, moment.month, moment.day, moment.hour, moment.minute, moment.second // 2 * 2)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name in sorted(payload):
            info = zipfile.ZipInfo(package_name + "/" + name, date_time=date_time)
            info.create_system = 3
            info.external_attr = int(modes.get(name, "100644"), 8) << 16
            archive.writestr(info, payload[name], compress_type=zipfile.ZIP_DEFLATED, compresslevel=6)
    clean_snapshot(root, commit)
    archive_bytes = buffer.getvalue()
    if len(archive_bytes) > MAX_SOURCE_ARCHIVE:
        raise PackageError("Committed source ZIP exceeds the managed installer acquisition budget.")
    output_dir.mkdir(parents=True, exist_ok=True)
    archive_path = output_dir / archive_name
    atomic_write(archive_path, archive_bytes)
    atomic_write(output_dir / "SHA256SUMS", checksum_text({archive_name: archive_bytes}))
    return archive_path, manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=Path("dist"))
    parser.add_argument("--expect-version", help="Require this version, for example the release tag without its v prefix")
    args = parser.parse_args()
    try:
        path, manifest = build_release(Path(__file__).resolve().parent.parent,
                                       args.output_dir, args.expect_version)
    except (PackageError, OSError, ValueError) as error:
        print("build_release: " + str(error), file=sys.stderr)
        return 1
    print("Package: " + str(path))
    print("Version: %s | commit: %s" % (manifest["version"], manifest["commit"]))
    print("SHA-256: " + digest(path.read_bytes()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
