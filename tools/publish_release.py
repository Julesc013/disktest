#!/usr/bin/env python3
"""Verify a main-branch release, stage immutable draft assets, then publish.

The default is a read-only dry run. --publish is required for every write.
Retries may add missing assets to a matching draft, but never replace an asset,
move a tag, alter mismatched release metadata or delete an interrupted release.
"""
import argparse
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import zipfile

from build_release import (PackageError, atomic_write, build_release, checksum_text,
                           clean_snapshot, digest, git, release_version)
from publish_historical import (GitHubCLI, PublicationError, release_record, require,
                                tag_commit, verify_release_access)
from source_metadata import runtime_declarations, runtime_binding, verify_runtime_binding
from validation_lanes import RC10_LAYOUT
from validation_lanes import required_python, preview_lane, require_interpreter, require_preview_status, expanded, text_transcripts, baseline_commit
from delivery_formats import installable, title_and_labels
from release_readiness import check_readiness, required_gates


ROOT = Path(__file__).resolve().parents[1]


def validate_receipt(root, record, version, commit, package, *, delivery=None):
    """Recheck embedded evidence and its source bindings, without rerunning it.

The assembler has already verified separate CLI buffers. Their digests remain
in this attachment; publication does not pretend to recover those raw buffers.
"""
    if version=="0.9.0-rc.23":
        from qualify_candidate import validate
        require(isinstance(delivery,dict),"Current release needs an independently rebuilt delivery manifest")
        return validate(root,record,version,commit,package,delivery)
    from assemble_validation import validate_suite, validate_package, validate_native, validate_managed_lifecycle
    from qualify_software083 import build_report
    from profile_release083 import verify_report
    from validate_cli08 import EXPECTED, runtime_metadata
    source_hash = digest((root / "run.py").read_bytes())
    require(isinstance(record, dict) and record.get("schema") in (2, 3) and
            record.get("version") == version and record.get("commit") == commit and
            record.get("runtime_sha256") == source_hash and
            record.get("physical_qualification_performed") is False and
            record.get("package") == package,
            "Validation attachment is not bound to the exact version, commit and package")
    verify_runtime_binding(record, root, require)
    if (root / "tools/qualify_linux.py").is_file() and (root / "source/disktest/version.py").is_file():
        from qualify_linux import verify
        verify(record.get("linux_userspace", {}), record)
    interpreters = record.get("interpreters")
    require(isinstance(interpreters, dict) and set(interpreters) == set(required_python(version)),
            "Validation must contain the complete release interpreter matrix")
    declared_version, scenarios = runtime_metadata(root / "run.py")
    require(declared_version == version, "Runtime version changed during validation")
    lanes = dict(interpreters)
    preview = preview_lane(version)
    if preview:
        experimental = record.get("experimental_preview", {})
        require(isinstance(experimental, dict), "Missing experimental preview evidence")
        require_preview_status(version, experimental.get("attempt"), commit, require)
        lanes[preview["python"]] = experimental.get("evidence")
    with tempfile.TemporaryDirectory(prefix="disktest-publish-receipts-") as temporary:
        for python_version, evidence in lanes.items():
            require(isinstance(evidence, dict), "Malformed interpreter evidence")
            suite = evidence.get("suite")
            require(isinstance(suite, dict), "Missing suite receipt")
            validate_suite(suite, root, source_hash, python_version)
            require_interpreter(version, python_version, suite.get("python_version"), require)
            # run_suite_08.py writes this exact stable JSON representation.
            suite_path = Path(temporary) / (python_version + ".json")
            suite_path.write_text(json.dumps(suite, indent=2) + "\n", encoding="utf-8")
            validate_package(evidence.get("package", {}), suite_path, root,
                             source_hash, version, python_version)
            require_interpreter(version, python_version, evidence["package"].get("python_version"), require)
            rebuilt = build_report(root, suite, digest(suite_path.read_bytes()))
            qualification = evidence.get("qualification", {})
            require(isinstance(qualification, dict), "Malformed qualification receipt")
            without_time = lambda row: {key: value for key, value in row.items()
                                        if key != "generated_at_utc"}
            require(without_time(qualification) == without_time(rebuilt),
                    "Qualification receipt differs from its independently rebuilt mapping")
            cli = evidence.get("cli", {})
            verify_runtime_binding(cli, root, require)
            require_interpreter(version, python_version, cli.get("python_version"), require)
            require(isinstance(cli, dict) and cli.get("status") == "passed" and
                    cli.get("version") == version and cli.get("source_sha256") == source_hash and
                    cli.get("source_unchanged") is True and cli.get("harness_unchanged") is True and
                    cli.get("harness_sha256") == digest((root / "tools/validate_cli08.py").read_bytes()) and
                    cli.get("python_version", "").startswith(python_version + "."),
                    "CLI receipt is stale or unsuccessful")
            cases = cli.get("cases", [])
            require(isinstance(cases, list) and all(isinstance(row, dict) for row in cases),
                    "Malformed CLI scenario receipts")
            names = [row.get("scenario") for row in cases]
            require(all(isinstance(name, str) for name in names) and
                    len(names) == len(scenarios) and set(names) == set(scenarios),
                    "CLI receipt does not cover every reviewed scenario exactly once")
            for row in cases:
                require(row.get("status") == "passed" and
                        row.get("actual_exit") == row.get("expected_exit") == EXPECTED[row["scenario"]][0] and
                        "--simulate" in row.get("argv", []) and type(row.get("bytes")) is int and
                        row["bytes"] > 0 and isinstance(row.get("buffer_sha256"), str) and
                        re.fullmatch(r"[0-9a-f]{64}", row["buffer_sha256"]),
                        "CLI scenario outcome or retained buffer receipt is invalid")
    validate_native(record.get("native_regular_files", {}), root, source_hash)
    performance_disposition = verify_report(root, record.get("software_performance", {}), require_applied=(root / "source/disktest/version.py").is_file())
    if performance_disposition["status"] in ("accepted_exception", "budget_exceeded"):
        require(record.get("software_performance_disposition") == performance_disposition,
                "Missing or inconsistent RC7 performance exception disclosure")
    else:
        require("software_performance_disposition" not in record,
                "Unexpected performance exception disclosure")
    if expanded(version):
        require(record.get("software_performance", {}).get("baseline", {}).get("commit") == baseline_commit(version),
                "Publication requires an applied profile against immutable selected baseline")
        validate_managed_lifecycle(record.get("managed_lifecycle"), root, version, commit, package)
    if text_transcripts(version):
        from verify_rc7_text import verify_summary
        verify_summary(root, version, record.get("text_acceptance"), require)
        if version in RC10_LAYOUT:
            require(record["text_acceptance"]["route"].get("installable_sha256") == package["sha256"],
                    "Current route captures used a different delivered ZIP")


def file_info(path, label=None):
    require(path.is_file() and not path.is_symlink(), "Missing or linked publication file: " + str(path))
    content = path.read_bytes()
    return {"path": str(path), "bytes": len(content), "sha256": digest(content), "label": label}


def local_release(root, directory, commit, notes):
    root, directory = Path(root).resolve(), Path(directory).resolve()
    require(isinstance(commit, str) and re.fullmatch(r"[0-9a-f]{40}", commit),
            "The exact 40-character release commit is required")
    clean_snapshot(root, commit)
    version = runtime_declarations(root / "run.py")["VERSION"]
    notes = Path(notes).resolve()
    expected_notes = root / "docs" / ("RELEASE_" + version + ".md")
    require(notes == expected_notes, "Release notes must be the committed document for this version")
    notes_info = file_info(notes)
    notes_bytes = notes.read_bytes()
    require(notes_bytes == git(root, "show", commit + ":" + notes.relative_to(root).as_posix()),
            "Release notes differ from the release commit")
    delivery = None
    with tempfile.TemporaryDirectory(prefix="disktest-publish-package-") as temporary:
        rebuilt_dir = Path(temporary)
        if (root / "source/disktest/version.py").is_file():
            from build_formats import build_formats
            delivery = build_formats(root, rebuilt_dir, version)
            names = list(delivery["files"]) + ["DELIVERY_MANIFEST.json"]
            archive = directory / installable(delivery)
            tree = delivery["tree"]
        else:
            rebuilt, manifest = build_release(root, rebuilt_dir, version)
            archive = directory / rebuilt.name
            names = [archive.name]
            tree = manifest["tree"]
        files = {}
        for name in names:
            path = directory / name
            files[name] = file_info(path, "DiskTest " + version + " (python)" if name == archive.name else name)
            require(path.read_bytes() == (rebuilt_dir / name).read_bytes(),
                    name + " differs from an independent build of the exact commit")
    archive_info = files[archive.name]
    validation = directory / "VALIDATION.json"
    validation_info = file_info(validation, "Software validation receipts")
    from assemble_validation import read_json
    record = read_json(validation)
    package = {"file": archive.name, "bytes": archive_info["bytes"],
               "sha256": archive_info["sha256"], "commit": commit, "tree": tree}
    validate_receipt(root, record, version, commit, package, delivery=delivery)
    checksums = directory / "SHA256SUMS"
    checksums_info = file_info(checksums, "SHA-256 checksums")
    files[validation.name] = validation_info
    expected_checksums = checksum_text({name: (directory / name).read_bytes() for name in files})
    require(checksums.read_bytes() == expected_checksums,
            "SHA256SUMS must bind exactly the delivered formats and validation attachment")
    files[checksums.name] = checksums_info
    clean_snapshot(root, commit)
    candidate_title = re.fullmatch(r"([0-9]+\.[0-9]+\.[0-9]+)-rc\.([0-9]+)", version)
    title = ("DiskTest %s RC %s" % candidate_title.groups()
             if candidate_title else "DiskTest " + version)
    if text_transcripts(version):
        title, labels = title_and_labels(version)
        require(set(labels) == set(files), "Release label set differs from the actual assets")
        for name, label in labels.items():
            files[name]["label"] = label
    return {"version": version, "tag": "v" + version, "commit": commit,
            "title": title, "notes": notes_info,
            "body": notes_bytes.decode("utf-8"), "root": str(root),
            "files": files}


def unchanged_local(local):
    clean_snapshot(Path(local["root"]), local["commit"])
    for name, info in list(local["files"].items()) + [("release notes", local["notes"])]:
        path = Path(info["path"])
        require(path.is_file() and not path.is_symlink() and path.stat().st_size == info["bytes"] and
                digest(path.read_bytes()) == info["sha256"], "Publication file changed after preflight: " + name)


def current_branch(client, repository, commit, branch):
    value = client.api("repos/%s/git/ref/heads/%s" % (repository, branch))
    require(isinstance(value, dict) and value.get("ref") == "refs/heads/" + branch and
            isinstance(value.get("object"), dict) and value["object"].get("type") == "commit" and
            value["object"].get("sha") == commit, "Remote " + branch + " no longer equals the validated commit")


def current_main(client, repository, commit):
    current_branch(client, repository, commit, "main")


def latest_release(client, repository):
    value = client.api("repos/%s/releases/latest" % repository, missing_ok=True)
    if value is None:
        return None
    require(isinstance(value, dict) and type(value.get("id")) is int and value["id"] > 0 and
            isinstance(value.get("tag_name"), str) and bool(value["tag_name"]),
            "Cannot verify the current latest release")
    return {"id": value["id"], "tag": value["tag_name"]}


def remote_release(client, repository, local):
    commit = tag_commit(client, repository, local["tag"])
    require(commit is None or commit == local["commit"], "Existing release tag points at a different commit")
    release = release_record(client, repository, local["tag"])
    if release is None:
        return {"state": "absent", "tag_exists": commit is not None,
                "missing_assets": sorted(local["files"])}
    require(commit == local["commit"], "Existing release is not bound to the exact immutable tag")
    require(isinstance(release, dict) and type(release.get("id")) is int and release["id"] > 0 and
            release.get("tag_name") == local["tag"] and release.get("name") == local["title"] and
            release.get("body") == local["body"] and release.get("target_commitish") == local["commit"] and
            type(release.get("draft")) is bool and release.get("prerelease") is local.get("prerelease", False),
            "Existing release metadata differs from the reviewed release")
    assets = release.get("assets")
    require(isinstance(assets, list) and all(isinstance(row, dict) for row in assets),
            "Malformed release assets")
    names = [row.get("name") for row in assets]
    require(all(isinstance(name, str) for name in names) and len(names) == len(set(names)) and
            set(names).issubset(local["files"]), "Existing release has extra or duplicate assets")
    for asset in assets:
        expected = local["files"][asset["name"]]
        require(asset.get("state") == "uploaded" and type(asset.get("size")) is int and
                asset["size"] == expected["bytes"] and asset.get("label") == expected["label"],
                "Existing asset metadata or length differs: " + asset["name"])
        if asset.get("digest") is None:
            content = client.asset_bytes(repository, asset.get("id"))
            require(len(content) == expected["bytes"] and digest(content) == expected["sha256"],
                    "Existing asset bytes differ: " + asset["name"])
        else:
            require(asset["digest"] == "sha256:" + expected["sha256"],
                    "Existing asset SHA-256 differs: " + asset["name"])
    missing = sorted(set(local["files"]) - set(names))
    require(release["draft"] or not missing, "A published release is missing required assets")
    return {"state": "draft" if release["draft"] else "published", "tag_exists": True,
            "missing_assets": missing, "release_id": release["id"], "url": release.get("html_url")}


def release_branch(version):
    """Older prereleases retain their immutable branch contract."""
    if version in ("0.9.0-rc.17", "0.9.0-rc.18", "0.9.0-rc.19", "0.9.0-rc.20",
                   "0.9.0-rc.23", "0.9.0-rc.24", "0.9.0-rc.25", "0.9.0-rc.26") or "-" not in version.split("+", 1)[0]:
        return "main"
    return "release/disktest-" + version


def publish_current(repository, directory, commit, notes, publish=False, client=None, root=ROOT,
                    source_branch="main", prerelease=False):
    local = local_release(root, directory, commit, notes)
    version = local["version"]
    is_candidate = "-" in version.split("+", 1)[0]
    require(type(prerelease) is bool and prerelease == is_candidate,
            "Prerelease publication must agree with the runtime semantic version")
    require(source_branch == release_branch(version), "Release source must be " + release_branch(version))
    local = dict(local, prerelease=prerelease, make_latest=not prerelease, product="disktest")
    return publish_preflighted(repository, local, source_branch, publish, client)


def publish_preflighted(repository, local, source_branch, publish=False, client=None):
    """Shared immutable draft/asset transaction for already validated products."""
    require(isinstance(repository, str) and re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository),
            "Repository must use owner/name form")
    if local.get("product", "disktest") == "disktest":
        candidate = "-" in local["version"].split("+", 1)[0]
        require(local["tag"] == "v" + local["version"] and
                local.get("prerelease", False) is candidate and
                local.get("make_latest", True) is (not candidate) and
                source_branch == release_branch(local["version"]),
                "DiskTest product/version/source/latest route is inconsistent")
    else:
        require(local.get("product") == "lsblk-auto" and local["version"] == "2.0.0" and
                local["tag"] == "adaptive-lsblk-v2.0.0" and
                local.get("prerelease") is False and local.get("make_latest") is False and
                source_branch == "release/adaptive-lsblk-2.0.0",
                "Companion product/version/source/latest route is inconsistent")
    readiness = {"required": False, "status": "not_applicable"}
    if local.get("product", "disktest") == "disktest":
        readiness = (check_readiness(local["root"], local["version"]) if publish else
                     {"required": bool(required_gates(local["version"])), "status": "not_checked",
                      "reason": "Software publication dry run; reviewed release gates are enforced by --publish"})
    commit = local["commit"]
    client = client or GitHubCLI()
    repo = client.api("repos/" + repository)
    access = verify_release_access(client, repository, repo, local["tag"], commit)
    current_branch(client, repository, commit, source_branch)
    latest = latest_release(client, repository)
    state = remote_release(client, repository, local)
    original_state = state["state"]
    # Check prior publication identities before any new DiskTest tag/draft, again
    # before exposing the complete draft, and after final publication.  The
    # independent public-download verifier repeats this after fresh downloads.
    preserved = None
    if publish and local.get("product", "disktest") == "disktest":
        # Historical baselines follow the candidate series independently
        # of the producer's package layout. Use the verifier's single map.
        from verify_published_release import preserved_candidates
        preserved = preserved_candidates(client, repository, Path(local["root"]), local["version"], commit)

    def check_prior_candidates():
        if preserved is not None:
            require(preserved_candidates(client, repository, Path(local["root"]), local["version"], commit) == preserved,
                    "Prior candidate preservation changed after publication preflight")

    def ready():
        unchanged_local(local)
        if readiness.get("required"):
            require(check_readiness(local["root"], local["version"]) == readiness,
                    "Reviewed release readiness changed after preflight")
        current_branch(client, repository, commit, source_branch)
        require(latest_release(client, repository) == latest,
                "Latest release changed after preflight; stop and review")

    action = {"published": "skip_verified", "absent": "would_create",
              "draft": "would_resume"}[state["state"]]
    if publish and state["state"] != "published":
        ready()
        state = remote_release(client, repository, local)
        if not state["tag_exists"]:
            # POST creates a ref only if absent; PATCH/force are deliberately not used.
            client.command(["api", "--method", "POST", "repos/%s/git/refs" % repository,
                            "-f", "ref=refs/tags/" + local["tag"], "-f", "sha=" + commit])
            require(tag_commit(client, repository, local["tag"]) == commit,
                    "Created tag does not resolve to the validated commit")
        if state["state"] == "absent":
            ready()
            command = ["release", "create", local["tag"], "--repo", repository,
                            "--target", commit, "--verify-tag", "--draft", "--latest=false",
                            "--title", local["title"], "--notes-file", local["notes"]["path"]]
            if local.get("prerelease", False):
                command.append("--prerelease")
            client.command(command)
            state = remote_release(client, repository, local)
            require(state["state"] == "draft", "New release was not created as a verified draft")
        require(state["state"] == "draft", "Release state changed during staging; rerun to verify it")
        for name in sorted(local["files"]):
            ready()
            state = remote_release(client, repository, local)
            require(state["state"] == "draft", "Release stopped being a draft during staging")
            if name in state["missing_assets"]:
                info = local["files"][name]
                client.command(["release", "upload", local["tag"], info["path"] + "#" + info["label"],
                                "--repo", repository])
                state = remote_release(client, repository, local)
                require(state["state"] == "draft" and name not in state["missing_assets"],
                        "Uploaded draft asset did not verify")
        ready()
        state = remote_release(client, repository, local)
        require(state["state"] == "draft" and not state["missing_assets"],
                "Only a complete verified draft can be published")
        check_prior_candidates()
        client.command(["release", "edit", local["tag"], "--repo", repository,
                        "--draft=false", "--latest=" + ("true" if local.get("make_latest", True) else "false")])
        state = remote_release(client, repository, local)
        require(state["state"] == "published" and not state["missing_assets"],
                "Published release did not verify")
        expected_latest = {"id": state["release_id"], "tag": local["tag"]} if local.get("make_latest", True) else latest
        require(latest_release(client, repository) == expected_latest,
                "Published release changed the expected product/latest routing")
        action = "published_verified" if original_state == "absent" else "resumed_published_verified"
    elif state["state"] == "published":
        unchanged_local(local)
        current_branch(client, repository, commit, source_branch)
        state = remote_release(client, repository, local)
        require(state["state"] == "published", "Published release changed during verification")
    check_prior_candidates()
    return {"schema_version": 1, "repository": repository, "version": local["version"],
            "tag": local["tag"], "commit": commit, "mode": "publish" if publish else "dry_run",
            "status": "passed" if publish else "dry_run", "action": action,
            "source_branch": source_branch, "product": local.get("product", "disktest"),
            "prerelease": local.get("prerelease", False), "make_latest": local.get("make_latest", True),
            "release_readiness": readiness,
            "authorization": access,
            "release_id": state.get("release_id"), "url": state.get("url"),
            "previous_latest": latest, "missing_assets": state["missing_assets"],
            "assets": {name: {key: info[key] for key in ("bytes", "sha256", "label")}
                       for name, info in local["files"].items()}}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", required=True)
    parser.add_argument("--directory", type=Path, default=Path("dist"))
    parser.add_argument("--commit", required=True)
    parser.add_argument("--notes", required=True, type=Path)
    parser.add_argument("--source-branch", default="main")
    parser.add_argument("--prerelease", action="store_true", help="Publish an explicitly versioned candidate without changing latest")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--publish", action="store_true")
    mode.add_argument("--dry-run", action="store_true")
    parser.add_argument("--report-json", type=Path)
    args = parser.parse_args(argv)
    try:
        options = {"source_branch": args.source_branch, "prerelease": True} if args.prerelease else {}
        if not args.prerelease and args.source_branch != "main":
            options["source_branch"] = args.source_branch
        report = publish_current(args.repo, args.directory, args.commit, args.notes, args.publish, **options)
        if args.report_json:
            args.report_json.parent.mkdir(parents=True, exist_ok=True)
            atomic_write(args.report_json, (json.dumps(report, indent=2) + "\n").encode("utf-8"))
    except (PackageError, OSError, ValueError, KeyError, TypeError, RuntimeError,
            subprocess.SubprocessError, zipfile.BadZipFile) as error:
        print("Current release publication rejected: " + str(error), file=sys.stderr)
        return 1
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
