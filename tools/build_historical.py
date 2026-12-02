#!/usr/bin/env python3
"""Package reviewed historical runtime bytes without inventing old releases.

Only the fixed recovered commits below are eligible. The archive contains the
original runtime, newly written archival notes/provenance and checksums. It
never executes an old runtime or imports old READMEs, logs or field fixtures.
"""
import argparse
import datetime
import io
import json
from pathlib import Path
import sys
import zipfile

from build_release import PackageError, atomic_write, checksum_text, digest, git, release_version


RECOVERED = {
    "0.1.0": {
        "commit": "5430f7779fb85c204098b95199b4fd3d63a2ffa9",
        "path": "drivecheck.py", "blob": "5c38bc5ea5c3ee0471b6b5f969653e2e6e826d56",
        "bytes": 141990, "sha256": "d55017183bc53241c4debead2de9c95e39654b89e6cb4addeda403cd4e09464f",
    },
    "0.2.0": {
        "commit": "9ac995425d2ec489f8d8383c2720945df551990d",
        "path": "disktest.py", "blob": "712da5e94aa40c5d21fca04b6237cb2620f5c5d8",
        "bytes": 183067, "sha256": "8025cab4ad0020900706ca4c85c74356771524226fed252ebd3742522bef2a09",
    },
    "0.3.0": {
        "commit": "6400595d8003d6e83cc4b0c3bbc2b37e6711fcee",
        "path": "disktest.py", "blob": "eb88e3fb11e7fdbc23f6b57ebb655b0f1d3eef76",
        "bytes": 222484, "sha256": "4c9722f5562e74f1bf62e96d129d996b56665e9921ff57e79337dab2f315c6f5",
    },
    "0.4.0": {
        "commit": "4a33501c0713096d91d4557197b0bdbf6c955fe4",
        "path": "disktest.py", "blob": "a5185aec83e8904118b5a2f7f89e9e8bb3a0e72b",
        "bytes": 224291, "sha256": "636a9f84d38264f927932b13937c41bf2234fca551291795b3cecc5af2548b64",
    },
    "0.5.0": {
        "commit": "a2986229eecd3a6c19fde354ffb053ce29000620",
        "path": "disktest.py", "blob": "3033e04925ccf8f2deb9ff3a1a056903cf1dcb40",
        "bytes": 301181, "sha256": "a05b018d34d18fefce67057d72e40c05d0c517da89afa3e37e5941e5ed35d491",
    },
    "0.5.1": {
        "commit": "f132e67d57cbbd9ff6913f87a8063f8516628209",
        "path": "disktest.py", "blob": "f667a6560a6efd35ac2f21e439b1591791b6bf71",
        "bytes": 332993, "sha256": "b6cc61695fafdf16acfc78962e4461393821ed173c3eb9ba907d3fe865dfa42b",
    },
    "0.7.1": {
        "commit": "29649e46a2929c76d9c1ce6a618308a48ef87112",
        "path": "disktest.py", "blob": "5cfebc580357d6c55c671a73fcadb698cd6f3af2",
        "bytes": 521831, "sha256": "dc5823eafa37c5ab014f625c17700a34690d73da24f36926b0da8a14130fc8bc",
    },
    "0.8.0": {
        "commit": "95297c1868bae10bfc463aad1611e424ab907792",
        "path": "disktest.py", "blob": "392a31de148d105274326acec8e81ddbfb12f588",
        "bytes": 601053, "sha256": "0fc1db7266e203b033fc4e17a08674a8b9bfd87c26f47e5acf4b2cbf8c0161a2",
    },
    "0.8.1": {
        "commit": "11a9c73f6b4ba06ad4a1f0494e4e0e94b656e723",
        "path": "disktest.py", "blob": "dacae07a91ebbc27e1df539a9cafec26acbf6abf",
        "bytes": 611066, "sha256": "aeba785c263c1794852ba15364172eb72f49b3cb8e78498e96fdc7a18e0a20b1",
    },
}
MISSING_ORIGINALS = ("0.6.0", "0.7.0")
GENERATOR_RELEASE = "0.8.3"


class ArchiveError(PackageError):
    pass


def archive_name(version):
    return "DiskTest-" + version + "-python-archive.zip"


def archived_metadata(version):
    if version not in RECOVERED:
        raise ArchiveError("No reviewed authentic runtime is available for version " + str(version))
    return dict(RECOVERED[version], version=version, tag="v" + version,
                archive_name=archive_name(version),
                title="DiskTest %s — recovered source archive (superseded)" % version,
                asset_label="DiskTest %s (python, recovered runtime)" % version)


def read_runtime(root, version):
    record = archived_metadata(version)
    if record["path"] not in ("disktest.py", "drivecheck.py"):
        raise ArchiveError("Historical runtime path is not allowlisted")
    actual_commit = git(root, "rev-parse", "--verify", record["commit"] + "^{commit}").decode().strip()
    if actual_commit != record["commit"]:
        raise ArchiveError("Historical commit did not resolve to its recorded identity")
    entries = [entry for entry in git(root, "ls-tree", "-z", record["commit"], "--", record["path"]).split(b"\0") if entry]
    if len(entries) != 1:
        raise ArchiveError("Historical commit needs exactly the recorded runtime entry")
    metadata, name = entries[0].split(b"\t", 1)
    mode, kind, blob = metadata.decode("ascii").split()
    if (name.decode("utf-8") != record["path"] or mode != "100755" or
            kind != "blob" or blob != record["blob"]):
        raise ArchiveError("Historical runtime mode, path or blob differs from the reviewed source")
    source = git(root, "cat-file", "blob", blob)
    if len(source) != record["bytes"] or digest(source) != record["sha256"]:
        raise ArchiveError("Historical runtime bytes differ from the reviewed SHA-256/length")
    if release_version(source) != version:
        raise ArchiveError("Historical runtime VERSION differs from its requested archive")
    epoch = int(git(root, "show", "-s", "--format=%ct", record["commit"]))
    moment = datetime.datetime.fromtimestamp(epoch, datetime.timezone.utc)
    return record, source, moment


def notes(record):
    version = record["version"]
    return ("# DiskTest %s — recovered runtime archive\n\n"
            "**Superseded historical source. Use DiskTest 0.8.3 or a later supported release for current workshop work.**\n\n"
            "This newly assembled archive preserves the exact recovered %s runtime bytes from "
            "[commit %s](https://github.com/Julesc013/disktest/commit/%s). "
            "It is not a recovered original distribution ZIP and is not a new validation of this old runtime.\n\n"
            "## Contents and provenance\n\n"
            "- `%s` — original runtime filename and bytes, unchanged.\n"
            "- `PROVENANCE.json` — exact version, commit, Git blob, size and SHA-256.\n"
            "- `ARCHIVE_README.md` — this newly written archival explanation.\n"
            "- `SHA256SUMS` — checksums for those payload files.\n\n"
            "No historical README, raw logs, private field fixtures or old validation receipts have been bundled. "
            "No old runtime is executed by the archive builder. The recorded Git commit date describes recovery into "
            "this repository; it does not establish an original release publication date.\n\n"
            "## Validation boundary\n\n"
            "The archive builder checks fixed reviewed Git identities, exact source bytes, the declared VERSION, "
            "ZIP contents and deterministic packaging. This does **not** assert that the old runtime passes the "
            "current regression suite, has current fixes, supports current tools, or has physical/company qualification. "
            "The runtime may perform destructive disk operations; archival availability is not deployment approval.\n\n"
            "Runtime SHA-256: `%s`\n\n"
            "Runtime bytes: `%s`\n\n"
            "The separate `ARCHIVE_PROVENANCE.json` release asset additionally binds the newly assembled ZIP. "
            "The release-level `SHA256SUMS` covers that provenance asset and the ZIP. "
            "Historical releases are published without replacing the latest supported release.\n" %
            (version, version, record["commit"][:12], record["commit"], record["path"],
             record["sha256"], record["bytes"])).encode("utf-8")


def encode_json(value):
    return (json.dumps(value, indent=2, sort_keys=True) + "\n").encode("utf-8")


def build_historical(root, version, output_dir):
    """Read immutable Git objects only; return archive path and its provenance."""
    root, output_dir = Path(root).resolve(), Path(output_dir).resolve()
    record, source, moment = read_runtime(root, version)
    provenance = {
        "schema_version": 1, "document_type": "recovered_historical_runtime",
        "version": version, "source_commit": record["commit"],
        "source_git_blob": record["blob"], "runtime_path": record["path"],
        "runtime_bytes": len(source), "runtime_sha256": digest(source),
        "runtime_bytes_modified": False, "original_distribution_zip": False,
        "original_publication_date": None,
        "recovery_commit_utc": moment.isoformat(timespec="seconds"),
        "validation_scope": "Recorded Git identities, exact bytes, literal VERSION and deterministic archival packaging only",
        "current_regression_validation": False, "physical_qualification": False,
        "company_acceptance": False, "superseded": True,
        "recommended_release_minimum": GENERATOR_RELEASE,
        "archive_generator": "DiskTest %s tools/build_historical.py" % GENERATOR_RELEASE,
    }
    explanation = notes(record)
    payload = {record["path"]: source, "ARCHIVE_README.md": explanation,
               "PROVENANCE.json": encode_json(provenance)}
    payload["SHA256SUMS"] = checksum_text(payload)
    timestamp = min(max(moment, datetime.datetime(1980, 1, 1, tzinfo=datetime.timezone.utc)),
                    datetime.datetime(2107, 12, 31, 23, 59, 58, tzinfo=datetime.timezone.utc))
    date_time = (timestamp.year, timestamp.month, timestamp.day, timestamp.hour,
                 timestamp.minute, timestamp.second // 2 * 2)
    prefix = "DiskTest-" + version + "-python-archive/"
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_STORED) as archive:
        for name in sorted(payload):
            info = zipfile.ZipInfo(prefix + name, date_time=date_time)
            info.create_system = 3
            info.external_attr = int("100755" if name == record["path"] else "100644", 8) << 16
            info.compress_type = zipfile.ZIP_STORED
            archive.writestr(info, payload[name])
    archive_bytes = buffer.getvalue()
    # Verify the assembled archive independently of the writer's entry loop.
    with zipfile.ZipFile(io.BytesIO(archive_bytes)) as archive:
        expected = {prefix + name for name in payload}
        if set(archive.namelist()) != expected or len(archive.namelist()) != len(expected):
            raise ArchiveError("Historical ZIP contains missing, extra or duplicate entries")
        if archive.read(prefix + record["path"]) != source:
            raise ArchiveError("Historical ZIP runtime is not the original reviewed bytes")
        for name, data in payload.items():
            if archive.read(prefix + name) != data:
                raise ArchiveError("Historical ZIP payload verification failed: " + name)
    external = dict(provenance, archive_name=record["archive_name"],
                    archive_bytes=len(archive_bytes), archive_sha256=digest(archive_bytes),
                    archive_payload_files=sorted(payload))
    outputs = {record["archive_name"]: archive_bytes,
               "ARCHIVE_PROVENANCE.json": encode_json(external)}
    outputs["SHA256SUMS"] = checksum_text(outputs)
    outputs["ARCHIVE_NOTES.md"] = explanation
    tracked = set(git(root, "ls-files", "-z").decode("utf-8").split("\0"))
    for name, data in outputs.items():
        path = output_dir / name
        try:
            relative = path.relative_to(root).as_posix()
        except ValueError:
            relative = None
        if relative in tracked:
            raise ArchiveError("Historical output would replace a tracked file: " + str(relative))
        if path.exists() and path.read_bytes() != data:
            raise ArchiveError("Refusing to replace an existing different historical artifact: " + name)
    output_dir.mkdir(parents=True, exist_ok=True)
    for name, data in outputs.items():
        atomic_write(output_dir / name, data)
    return output_dir / record["archive_name"], external


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    choice = parser.add_mutually_exclusive_group(required=True)
    choice.add_argument("--version", choices=tuple(RECOVERED))
    choice.add_argument("--all", action="store_true", help="Build all nine reviewed historical runtime archives")
    choice.add_argument("--list-json", action="store_true", help="Print the reviewed release/commit metadata without building")
    parser.add_argument("--output-dir", type=Path, default=Path("dist/historical"))
    args = parser.parse_args(argv)
    if args.list_json:
        print(json.dumps([archived_metadata(version) for version in RECOVERED], indent=2))
        return 0
    versions = tuple(RECOVERED) if args.all else (args.version,)
    try:
        for version in versions:
            path, provenance = build_historical(Path(__file__).resolve().parents[1], version,
                                                args.output_dir / version)
            print("%s | %s | %s" % (version, provenance["archive_sha256"], path))
    except (PackageError, OSError, ValueError) as error:
        print("Historical archive rejected: " + str(error), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
