#!/usr/bin/env python3
"""Fail-closed reviewed release gates, separate from software qualification.

The register binds every tracked input except itself by path, Git file mode,
length and bytes. Excluding that one file lets a review be committed without a
self-referential commit or content hash. A new input invalidates the review.

Gate evidence is a tracked, source-bound reviewed JSON summary with references
and hashes for its underlying records. Sanitized summaries may refer to private
physical evidence without publishing it. This verifies required decisions and
bindings; it cannot authenticate reviewers or the truth of measurements.

--fingerprint is read-only preparation, not approval. --check requires all
applicable gates passed. Publication invokes the same check only for --publish;
ordinary software validation and publication dry runs remain available.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import sys

from build_release import PackageError, clean_snapshot, git
from source_metadata import literal_declarations, runtime_binding


ROOT = Path(__file__).resolve().parents[1]
REGISTER = "docs/0.9.0/rc5/RELEASE-READINESS.json"
ALGORITHM = "sha256-tracked-inputs-v1"
SOFTWARE_GATES = tuple("R5-G%d" % number for number in range(1, 10))
STABLE_COMPONENTS = ("physical", "operator", "company", "design", "1.0-readiness")
EVIDENCE_TYPE = "disktest-release-readiness-evidence"
MAX_REVIEW_BYTES = 1024 * 1024
MAX_REVIEW_DEPTH = 64
HEX256 = re.compile(r"[0-9a-f]{64}")
# Frozen from build_historical.RECOVERED, RELEASE_0.8.2 through RELEASE_0.8.5,
# and the retained RC1--RC4 publication records. Unrecovered 0.6.0/0.7.0,
# development builds and new build-metadata variants are not historical waivers.
HISTORICAL_VERSIONS = frozenset((
    "0.1.0", "0.2.0", "0.3.0", "0.4.0", "0.5.0", "0.5.1", "0.7.1", "0.8.0", "0.8.1",
    "0.8.2", "0.8.3", "0.8.4", "0.8.5",
    "0.9.0-rc.1", "0.9.0-rc.2", "0.9.0-rc.3", "0.9.0-rc.4",
))


class ReadinessError(RuntimeError):
    pass


def require(condition, message):
    if not condition:
        raise ReadinessError(message)


def version_scope(version):
    require(isinstance(version, str), "Release readiness version must be a string")
    match = re.fullmatch(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)"
                         r"(?:-([0-9A-Za-z.-]+))?(?:\+([0-9A-Za-z.-]+))?", version)
    require(match is not None, "Invalid release readiness version")
    prerelease = match.group(4)
    for identifiers in match.group(4, 5):
        require(identifiers is None or all(identifiers.split(".")),
                "Invalid release readiness version identifiers")
    require(not prerelease or not any(value.isdigit() and len(value) > 1 and value.startswith("0")
                                     for value in prerelease.split(".")),
            "Invalid numeric prerelease identifier")
    return version not in HISTORICAL_VERSIONS, prerelease is None


def required_gates(version):
    required, stable = version_scope(version)
    return SOFTWARE_GATES + (("R5-G11",) if stable else ()) if required else ()


def safe_path(name):
    require(isinstance(name, str) and bool(name) and
            not name.startswith("/") and "\\" not in name and
            PurePosixPath(name).as_posix() == name and
            not any(part in (".", "..") for part in PurePosixPath(name).parts) and
            not any(ord(character) < 32 or ord(character) == 127 for character in name),
            "Unsafe release readiness input path")
    return name


def index_entries(root):
    raw = git(root, "ls-files", "--stage", "-z")
    entries = {}
    for row in raw.split(b"\0"):
        if not row:
            continue
        try:
            metadata, path = row.split(b"\t", 1)
            mode, object_id, stage = metadata.decode("ascii").split(" ")
            name = safe_path(path.decode("utf-8"))
        except (UnicodeError, ValueError) as error:
            raise ReadinessError("Malformed tracked release input") from error
        require(stage == "0" and name not in entries,
                "Unmerged or duplicate tracked release input: " + name)
        require(mode in ("100644", "100755") and
                re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", object_id) is not None,
                "Nonregular tracked release input: " + name)
        entries[name] = {"mode": mode, "object_id": object_id}
    require(bool(entries) and REGISTER in entries,
            "The release readiness register must be tracked before review")
    return raw, entries


def unchanged_inputs(root):
    # Compare the index with HEAD without asking Git to read arbitrary working
    # paths. read_tracked independently rejects nonregular/changed bytes and
    # modes, including assume-unchanged and skip-worktree paths.
    changed = git(root, "diff", "--cached", "--no-ext-diff", "--no-textconv",
                  "--name-only", "-z", "HEAD", "--")
    names = [name.decode("utf-8") for name in changed.split(b"\0") if name]
    require(not any(name != REGISTER for name in names),
            "Tracked release inputs are dirty; commit inputs before review")


def read_tracked(root, name, entry, retain=False):
    path = root / safe_path(name)
    signature = lambda value: (value.st_dev, value.st_ino, value.st_mode, value.st_nlink,
                               value.st_uid, value.st_gid, value.st_size,
                               value.st_mtime_ns, value.st_ctime_ns)
    for parent in path.parents:
        if parent == root:
            break
        require(parent.is_dir() and not parent.is_symlink(),
                "Linked or missing release input parent: " + name)
    try:
        observed = path.lstat()
        require(stat.S_ISREG(observed.st_mode), "Nonregular release input: " + name)
        expected_mode = "100755" if observed.st_mode & 0o111 else "100644"
        require(expected_mode == entry["mode"], "Dirty release input mode: " + name)
        descriptor = os.open(str(path), os.O_RDONLY | os.O_NONBLOCK | getattr(os, "O_NOFOLLOW", 0))
        with os.fdopen(descriptor, "rb") as source:
            before = os.fstat(source.fileno())
            require(stat.S_ISREG(before.st_mode) and
                    signature(before) == signature(observed),
                    "Release input changed while opening: " + name)
            require(not retain or before.st_size <= MAX_REVIEW_BYTES,
                    "Release review JSON is too large: " + name)
            checksum = hashlib.sha256()
            blob = hashlib.new("sha1" if len(entry["object_id"]) == 40 else "sha256")
            blob.update(("blob %d\0" % before.st_size).encode("ascii"))
            parts = []
            count = 0
            while True:
                limit = min(1024 * 1024, MAX_REVIEW_BYTES - count + 1) if retain else 1024 * 1024
                block = source.read(limit)
                if not block:
                    break
                count += len(block)
                require(not retain or count <= MAX_REVIEW_BYTES,
                        "Release review JSON is too large: " + name)
                checksum.update(block)
                blob.update(block)
                if retain:
                    parts.append(block)
            after = os.fstat(source.fileno())
        current = path.lstat()
    except OSError as error:
        raise ReadinessError("Cannot read regular tracked release input: " + name) from error
    require(count == before.st_size and signature(before) == signature(after) == signature(current),
            "Release input changed while hashing: " + name)
    require(blob.hexdigest() == entry["object_id"], "Dirty release input bytes: " + name)
    return {"path": name, "mode": entry["mode"], "bytes": count,
            "sha256": checksum.hexdigest()}, b"".join(parts) if retain else None


def reviewed_inputs(root):
    root = Path(root).resolve()
    require(Path(git(root, "rev-parse", "--show-toplevel").decode().strip()).resolve() == root,
            "Release readiness root must be the Git worktree root")
    head = git(root, "rev-parse", "--verify", "HEAD")
    unchanged_inputs(root)
    raw, entries = index_entries(root)
    records = [read_tracked(root, name, entries[name])[0]
               for name in sorted(entries) if name != REGISTER]
    require(bool(records), "No tracked release inputs to review")
    unchanged_inputs(root)
    require(index_entries(root)[0] == raw and git(root, "rev-parse", "--verify", "HEAD") == head,
            "Tracked release snapshot changed during review")
    payload = {"schema": 1, "algorithm": ALGORITHM, "files": records}
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return {"algorithm": ALGORITHM, "sha256": hashlib.sha256(encoded).hexdigest()}, entries


def load_json(raw, description):
    # CPython decoder recursion limits differ by interpreter. Bound review
    # structure before decoding, independent of those implementation limits.
    # Delimiters inside strings (including escaped quotes) do not add depth.
    require(len(raw) <= MAX_REVIEW_BYTES, "Release review JSON is too large: " + description)
    depth = 0
    quoted = escaped = False
    for value in raw:
        if quoted:
            if escaped:
                escaped = False
            elif value == 92:  # backslash
                escaped = True
            elif value == 34:  # double quote
                quoted = False
        elif value == 34:
            quoted = True
        elif value in (91, 123):  # array or object
            depth += 1
            require(depth <= MAX_REVIEW_DEPTH,
                    "Invalid JSON nesting exceeds review limit in " + description)
        elif value in (93, 125):
            depth -= 1
    def pairs(items):
        result = {}
        for key, value in items:
            require(key not in result, "Duplicate JSON key in " + description)
            result[key] = value
        return result
    def constant(value):
        raise ReadinessError("Nonfinite JSON value in " + description)
    try:
        return json.loads(raw.decode("utf-8"), object_pairs_hook=pairs, parse_constant=constant)
    except (UnicodeError, ValueError, RecursionError) as error:
        raise ReadinessError("Invalid JSON in " + description) from error


def tracked_version(root, entries):
    # Follow the common package/legacy metadata ownership using only tracked
    # paths, and feed the common literal parser bytes from a safe regular-file
    # read. Never follow an unchecked runtime metadata symlink or FIFO.
    name = ("source/disktest/version.py" if ("source/disktest/engine.py" in entries or "source/disktest/procedure.py" in entries) else
            "disktest_core/version.py" if "disktest_core/engine.py" in entries else
            "run.py" if "run.py" in entries else "disktest.py")
    require(name in entries, "Authored release version is not tracked")
    unused, raw = read_tracked(Path(root).resolve(), name, entries[name], retain=True)
    try:
        values = literal_declarations(raw.decode("utf-8"), {"VERSION"})
    except (UnicodeError, ValueError, SyntaxError, RuntimeError) as error:
        raise ReadinessError("Cannot parse the tracked authored release version") from error
    require(set(values) == {"VERSION"} and isinstance(values["VERSION"], str),
            "Missing literal authored release version")
    return values["VERSION"]


def validate_evidence(root, entries, references, version, runtime_digest, gate, component=None):
    require(isinstance(references, list) and bool(references),
            "Passed release gate has no evidence: " + gate)
    seen = set()
    for reference in references:
        require(isinstance(reference, dict) and set(reference) == {"path", "sha256"},
                "Release evidence must contain exactly path and sha256")
        name = safe_path(reference["path"])
        require(name != REGISTER and name in entries and name not in seen,
                "Missing, duplicate or self-referential release evidence: " + name)
        seen.add(name)
        info, raw = read_tracked(root, name, entries[name], retain=True)
        require(reference["sha256"] == info["sha256"], "Stale release evidence hash: " + name)
        evidence = load_json(raw, name)
        fields = {"schema", "document_type", "version", "runtime_tree_sha256", "gate", "status", "evidence_refs"}
        # Preserve the sealed RC5 through RC11 evidence formats. Every
        # subsequent prerelease needs a separate, source-specific reviewer.
        if not version_scope(version)[1] and version not in {"0.9.0-rc.%d" % i for i in range(5, 12)}:
            review = evidence.get("independent_review") if isinstance(evidence, dict) else None
            require(isinstance(review, dict) and set(review) == {"kind", "id", "source_commit", "independent"}
                    and review["kind"] in ("bot", "subagent") and review["independent"] is True
                    and isinstance(review["id"], str) and review["id"].strip() and review["id"].isprintable()
                    and isinstance(review["source_commit"], str) and re.fullmatch("[0-9a-f]{40}", review["source_commit"]),
                    "Prerelease requires an independent bot or subagent review of the frozen input: " + name)
            fields.add("independent_review")
        require(isinstance(evidence, dict) and fields.issubset(evidence) and
                set(evidence).issubset(fields | {"component", "summary"}) and
                ("summary" not in evidence or isinstance(evidence["summary"], str)) and
                type(evidence.get("schema")) is int and
                evidence["schema"] == 1 and evidence.get("document_type") == EVIDENCE_TYPE and
                evidence.get("gate") == gate and evidence.get("component") == component and
                evidence.get("status") == "passed" and evidence.get("version") == version and
                evidence.get("runtime_tree_sha256") == runtime_digest,
                "Release evidence is not a passed review of this exact source/gate: " + name)
        underlying = evidence.get("evidence_refs")
        require(isinstance(underlying, list) and bool(underlying),
                "Reviewed release evidence has no underlying records: " + name)
        for item in underlying:
            require(isinstance(item, dict) and set(item) == {"reference", "sha256"} and
                    isinstance(item["reference"], str) and bool(item["reference"].strip()) and
                    isinstance(item["sha256"], str) and HEX256.fullmatch(item["sha256"]) is not None,
                    "Underlying release evidence needs an explicit reference and SHA-256: " + name)


def check_readiness(root, version):
    expected = required_gates(version)
    if not expected:
        return {"required": False, "status": "not_required", "version": version,
                "reason": "Known immutable release before the RC5 readiness contract"}
    root = Path(root).resolve()
    clean_snapshot(root)
    binding, entries = reviewed_inputs(root)
    require(tracked_version(root, entries) == version,
            "Release readiness version differs from the authored runtime")
    register_info, raw = read_tracked(root, REGISTER, entries[REGISTER], retain=True)
    record = load_json(raw, REGISTER)
    require(isinstance(record, dict) and set(record) == {"schema", "version", "source", "gates"} and
            type(record.get("schema")) is int and record["schema"] == 1,
            "Unsupported release readiness register schema")
    require(record["version"] == version, "Release readiness register version does not match publication")
    require(record["source"] == binding, "Release readiness register has a missing or stale input fingerprint")
    rows = record["gates"]
    require(isinstance(rows, list) and all(isinstance(row, dict) for row in rows),
            "Malformed release readiness gates")
    names = [row.get("id") for row in rows]
    require(all(isinstance(name, str) for name in names) and
            len(names) == len(set(names)) and set(names) == set(expected),
            "Release readiness requires exactly the reviewed gates; missing, duplicate or unknown gate")
    runtime_digest = runtime_binding(root)["runtime_tree_sha256"]
    for row in rows:
        gate = row["id"]
        keys = {"id", "status", "components"} if gate == "R5-G11" else {"id", "status", "evidence"}
        require(set(row) == keys and row.get("status") == "passed",
                "Release readiness gate is not passed: " + gate)
        if gate != "R5-G11":
            validate_evidence(root, entries, row["evidence"], version, runtime_digest, gate)
            continue
        components = row["components"]
        require(isinstance(components, list) and all(isinstance(item, dict) for item in components),
                "Malformed stable release readiness components")
        identifiers = [item.get("id") for item in components]
        require(all(isinstance(name, str) for name in identifiers) and
                len(identifiers) == len(set(identifiers)) and set(identifiers) == set(STABLE_COMPONENTS),
                "Stable release requires physical, operator, company, design and 1.0 readiness")
        for item in components:
            require(set(item) == {"id", "status", "evidence"} and item.get("status") == "passed",
                    "Stable readiness component is not passed: " + str(item.get("id")))
            validate_evidence(root, entries, item["evidence"], version, runtime_digest, gate, item["id"])
    clean_snapshot(root)
    require(reviewed_inputs(root)[0] == binding and
            read_tracked(root, REGISTER, index_entries(root)[1][REGISTER], retain=True)[0] == register_info,
            "Release readiness changed during verification")
    return {"required": True, "status": "passed", "version": version, "source": binding,
            "register": REGISTER, "register_sha256": register_info["sha256"],
            "gates": list(expected),
            "stable_components": list(STABLE_COMPONENTS) if "R5-G11" in expected else []}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--version", help="Exact release version; defaults to the authored runtime")
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--fingerprint", action="store_true", help="Print reviewed input identity without approving it")
    modes.add_argument("--check", action="store_true", help="Require the committed release readiness review")
    args = parser.parse_args(argv)
    try:
        if args.fingerprint or args.version is None:
            binding, entries = reviewed_inputs(args.root)
        version = tracked_version(args.root, entries) if args.version is None else args.version
        version_scope(version)
        if args.fingerprint:
            result = {"schema": 1, "version": version, "source": binding,
                      "tracked_input_count": len(entries) - 1, "excluded": [REGISTER],
                      "status": "fingerprint_only"}
        else:
            result = check_readiness(args.root, version)
    except (ReadinessError, PackageError, OSError, ValueError) as error:
        print("Release readiness rejected: " + str(error), file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
