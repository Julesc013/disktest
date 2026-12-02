#!/usr/bin/env python3
"""Preflight and optionally publish immutable, superseded historical archives.

The default is a read-only dry run. Only --publish creates releases. This tool
never overwrites assets, moves tags, deletes releases or changes the latest flag
of an existing release. All local and remote versions are checked before writes.
"""
import argparse
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile

from build_historical import RECOVERED, archived_metadata, build_historical
from build_release import PackageError, atomic_write, digest


ROOT = Path(__file__).resolve().parents[1]


class PublicationError(PackageError):
    pass


def require(condition, message):
    if not condition:
        raise PublicationError(message)


class GitHubCLI:
    def __init__(self, run=None):
        self.run = run or subprocess.run

    def command(self, arguments, missing_ok=False):
        result = self.run(["gh"] + list(arguments), stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, timeout=120)
        if result.returncode:
            error = result.stderr.decode("utf-8", "replace").strip()
            # A proxy, auth, rate-limit or transport error is not evidence of
            # absence. gh reports API status explicitly in stderr.
            if missing_ok and re.search(r"\bHTTP 404\b", error):
                return None
            raise PublicationError("GitHub command failed: " + error[:2000])
        return result.stdout

    def api(self, endpoint, missing_ok=False):
        body = self.command(["api", "--method", "GET", endpoint], missing_ok)
        if body is None:
            return None
        try:
            return json.loads(body)
        except (ValueError, UnicodeError) as exc:
            raise PublicationError("GitHub returned malformed JSON for " + endpoint) from exc

    def asset_bytes(self, repository, asset_id):
        require(type(asset_id) is int and asset_id > 0, "Invalid release asset identity")
        return self.command(["api", "--method", "GET", "-H", "Accept: application/octet-stream",
                             "repos/%s/releases/assets/%d" % (repository, asset_id)])


def local_archives(root, directory):
    """Compare all proposed uploads against independent deterministic rebuilds."""
    result = []
    directory = Path(directory).resolve()
    with tempfile.TemporaryDirectory(prefix="disktest-historical-preflight-") as temporary:
        for version in RECOVERED:
            metadata = archived_metadata(version)
            expected_dir = Path(temporary) / version
            _archive, provenance = build_historical(root, version, expected_dir)
            names = (metadata["archive_name"], "ARCHIVE_PROVENANCE.json", "SHA256SUMS", "ARCHIVE_NOTES.md")
            files = {}
            for name in names:
                expected = (expected_dir / name).read_bytes()
                path = directory / version / name
                require(path.is_file() and not path.is_symlink(), "Missing or linked historical artifact: " + str(path))
                require(path.stat().st_size == len(expected) and path.read_bytes() == expected,
                        "Historical artifact differs from its reviewed rebuild: " + str(path))
                files[name] = {"path": str(path), "bytes": len(expected), "sha256": digest(expected)}
            result.append({"metadata": metadata, "files": files, "provenance": provenance})
    return result


def tag_commit(client, repository, tag):
    value = client.api("repos/%s/git/ref/tags/%s" % (repository, tag), missing_ok=True)
    if value is None:
        return None
    require(isinstance(value, dict) and value.get("ref") == "refs/tags/" + tag,
            "GitHub returned an unexpected tag reference for " + tag)
    obj = value.get("object")
    visited = set()
    for _ in range(8):
        require(isinstance(obj, dict) and isinstance(obj.get("sha"), str) and
                re.fullmatch(r"[0-9a-f]{40}", obj["sha"]), "Malformed tag object for " + tag)
        if obj.get("type") == "commit":
            return obj["sha"]
        require(obj.get("type") == "tag" and obj["sha"] not in visited,
                "Unexpected or cyclic annotated tag for " + tag)
        visited.add(obj["sha"])
        annotated = client.api("repos/%s/git/tags/%s" % (repository, obj["sha"]))
        require(isinstance(annotated, dict), "Malformed annotated tag for " + tag)
        obj = annotated.get("object")
    raise PublicationError("Annotated tag nesting exceeds the review limit: " + tag)


def remote_state(client, repository, local):
    metadata = local["metadata"]
    tag, expected = metadata["tag"], metadata["commit"]
    actual = tag_commit(client, repository, tag)
    require(actual is None or actual == expected, "Existing tag points at a different historical commit: " + tag)
    release = client.api("repos/%s/releases/tags/%s" % (repository, tag), missing_ok=True)
    if release is None:
        return {"action": "create", "tag_exists": actual is not None}
    require(actual == expected, "Existing release has no matching immutable tag: " + tag)
    require(isinstance(release, dict) and release.get("tag_name") == tag and
            release.get("draft") is False and release.get("prerelease") is False,
            "Existing historical release has an unexpected identity or publication state: " + tag)
    require(type(release.get("id")) is int and release["id"] > 0, "Existing release identity is invalid")
    assets = release.get("assets")
    require(isinstance(assets, list) and all(isinstance(asset, dict) for asset in assets),
            "Existing release assets are unavailable: " + tag)
    expected_assets = set(local["files"]) - {"ARCHIVE_NOTES.md"}
    names = [asset.get("name") for asset in assets]
    require(all(isinstance(name, str) for name in names) and
            len(names) == len(set(names)) and set(names) == expected_assets,
            "Existing release assets differ from the reviewed archive set: " + tag)
    for asset in assets:
        file_info = local["files"][asset["name"]]
        require(asset.get("state") == "uploaded" and type(asset.get("size")) is int and
                asset["size"] == file_info["bytes"],
                "Existing asset has incomplete or different bytes: " + tag + "/" + asset["name"])
        supplied = asset.get("digest")
        if supplied is not None:
            require(supplied == "sha256:" + file_info["sha256"],
                    "Existing asset SHA-256 differs: " + tag + "/" + asset["name"])
        else:
            content = client.asset_bytes(repository, asset.get("id"))
            require(len(content) == file_info["bytes"] and digest(content) == file_info["sha256"],
                    "Existing asset download differs: " + tag + "/" + asset["name"])
    return {"action": "skip_verified", "tag_exists": True,
            "release_id": release["id"], "url": release.get("html_url")}


def latest_identity(client, repository):
    value = client.api("repos/%s/releases/latest" % repository)
    require(isinstance(value, dict) and type(value.get("id")) is int and
            value["id"] > 0 and isinstance(value.get("tag_name"), str) and
            bool(value["tag_name"]), "Cannot verify the current latest release")
    require(value["tag_name"] not in {"v" + version for version in RECOVERED},
            "The current latest release is itself a superseded historical version; review it first")
    return {"id": value["id"], "tag": value["tag_name"]}


def unchanged_local(local):
    for name, info in local["files"].items():
        path = Path(info["path"])
        require(path.is_file() and not path.is_symlink() and path.stat().st_size == info["bytes"] and
                digest(path.read_bytes()) == info["sha256"],
                "Historical artifact changed after preflight: " + name)


def publish_archives(repository, directory, publish=False, client=None, root=ROOT):
    require(isinstance(repository, str) and re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository),
            "Repository must use owner/name form")
    client = client or GitHubCLI()
    local = local_archives(root, directory)
    repo = client.api("repos/" + repository)
    require(isinstance(repo, dict) and str(repo.get("full_name", "")).lower() == repository.lower(),
            "Repository identity could not be verified")
    latest = latest_identity(client, repository)
    # Complete every local and remote preflight before any release creation.
    planned = [(item, remote_state(client, repository, item)) for item in local]
    rows = []
    for item, state in planned:
        metadata = item["metadata"]
        action = state["action"]
        if publish:
            unchanged_local(item)
            require(latest_identity(client, repository) == latest,
                    "Latest release changed after preflight; stop and review")
            current = remote_state(client, repository, item)
            if current["action"] == "skip_verified":
                action = "skip_verified"
            else:
                require(state["action"] == "create", "An existing historical release disappeared after preflight")
                files = item["files"]
                arguments = ["release", "create", metadata["tag"],
                             files[metadata["archive_name"]]["path"] + "#" + metadata["asset_label"],
                             files["SHA256SUMS"]["path"], files["ARCHIVE_PROVENANCE.json"]["path"],
                             "--repo", repository, "--target", metadata["commit"], "--latest=false",
                             "--title", metadata["title"], "--notes-file", files["ARCHIVE_NOTES.md"]["path"]]
                if current["tag_exists"]:
                    arguments.append("--verify-tag")
                client.command(arguments)
                confirmed = remote_state(client, repository, item)
                require(confirmed["action"] == "skip_verified", "Published historical release did not verify")
                require(latest_identity(client, repository) == latest,
                        "The latest release changed during publication; stop and review")
                action = "published_verified"
        elif action == "create":
            action = "would_create"
        rows.append({"version": metadata["version"], "tag": metadata["tag"],
                     "commit": metadata["commit"], "action": action,
                     "archive_sha256": item["provenance"]["archive_sha256"]})
    return {"schema_version": 1, "repository": repository,
            "mode": "publish" if publish else "dry_run",
            "status": "passed" if publish else "dry_run",
            "latest_release_preserved": latest, "releases": rows}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", required=True)
    parser.add_argument("--directory", type=Path, default=Path("dist/historical"))
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--publish", action="store_true", help="Create missing releases after all preflight checks pass")
    mode.add_argument("--dry-run", action="store_true", help="Validate and report without writes (the default)")
    parser.add_argument("--report-json", type=Path)
    args = parser.parse_args(argv)
    try:
        report = publish_archives(args.repo, args.directory, args.publish)
        if args.report_json:
            args.report_json.parent.mkdir(parents=True, exist_ok=True)
            atomic_write(args.report_json, (json.dumps(report, indent=2) + "\n").encode("utf-8"))
    except (PackageError, OSError, ValueError, subprocess.SubprocessError) as error:
        print("Historical publication rejected: " + str(error), file=sys.stderr)
        return 1
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
