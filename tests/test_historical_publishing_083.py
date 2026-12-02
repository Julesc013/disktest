"""Mocked publication cannot overwrite history or silently demote the release.

All upload bytes in these tests are synthetic parser/orchestration fixtures.
No gh subprocess, network request, or release creation occurs in the tests.
"""
import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import publish_historical as publisher


REPOSITORY = "FixtureOwner/FixtureRepo"


def synthetic_build(root, version, directory):
    """Tiny reproducible fixture; deliberately not a historical ZIP builder."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    metadata = publisher.archived_metadata(version)
    payloads = {metadata["archive_name"]: ("SYNTHETIC archive fixture " + version).encode(),
                "ARCHIVE_PROVENANCE.json": json.dumps({"fixture": version}).encode(),
                "SHA256SUMS": ("SYNTHETIC checksums fixture " + version).encode(),
                "ARCHIVE_NOTES.md": ("SYNTHETIC notes fixture " + version).encode()}
    for name, content in payloads.items():
        (directory / name).write_bytes(content)
    archive = directory / metadata["archive_name"]
    return archive, {"archive_sha256": publisher.digest(archive.read_bytes())}


def fixture_catalog(directory):
    rows = []
    for version in publisher.RECOVERED:
        output = Path(directory) / version
        _archive, provenance = synthetic_build(ROOT, version, output)
        metadata = publisher.archived_metadata(version)
        files = {path.name: {"path": str(path), "bytes": path.stat().st_size,
                             "sha256": publisher.digest(path.read_bytes())}
                 for path in output.iterdir()}
        rows.append({"metadata": metadata, "files": files, "provenance": provenance})
    return rows


class FakeGitHub:
    def __init__(self, catalog):
        self.catalog = {row["metadata"]["tag"]: row for row in catalog}
        self.events = []
        self.tags = {}
        self.annotated = {}
        self.releases = {}
        self.downloads = {}
        self.latest = {"id": 830, "tag_name": "v0.8.3"}
        self.next_asset = 1
        self.on_create = None
        self.on_api = None

    def seed_release(self, tag):
        local = self.catalog[tag]
        self.tags[tag] = {"ref": "refs/tags/" + tag,
                          "object": {"type": "commit", "sha": local["metadata"]["commit"]}}
        assets = []
        for name, info in local["files"].items():
            if name == "ARCHIVE_NOTES.md":
                continue
            identifier = self.next_asset
            self.next_asset += 1
            self.downloads[identifier] = Path(info["path"]).read_bytes()
            assets.append({"id": identifier, "name": name, "state": "uploaded",
                           "size": info["bytes"], "digest": "sha256:" + info["sha256"]})
        self.releases[tag] = {"id": len(self.releases) + 1, "tag_name": tag,
                              "draft": False, "prerelease": False, "assets": assets,
                              "html_url": "https://example.invalid/releases/" + tag}

    def api(self, endpoint, missing_ok=False):
        self.events.append(("api", endpoint))
        if self.on_api:
            self.on_api(endpoint)
        prefix = "repos/" + REPOSITORY
        if endpoint == prefix:
            result = {"full_name": REPOSITORY}
        elif endpoint == prefix + "/releases/latest":
            result = self.latest
        elif endpoint.startswith(prefix + "/git/ref/tags/"):
            result = self.tags.get(endpoint.split("/git/ref/tags/", 1)[1])
        elif endpoint.startswith(prefix + "/git/tags/"):
            result = self.annotated.get(endpoint.rsplit("/", 1)[1])
        elif endpoint.startswith(prefix + "/releases/tags/"):
            result = self.releases.get(endpoint.split("/releases/tags/", 1)[1])
        else:
            raise AssertionError("Unexpected mocked API endpoint: " + endpoint)
        if result is None and not missing_ok:
            raise publisher.PublicationError("Synthetic HTTP 404 for required object")
        return copy.deepcopy(result)

    def command(self, arguments, missing_ok=False):
        self.events.append(("command", list(arguments)))
        if arguments[:2] != ["release", "create"]:
            raise AssertionError("Only a create command is permitted")
        tag = arguments[2]
        if tag in self.releases:
            raise AssertionError("Attempted overwrite of a release")
        self.seed_release(tag)
        if self.on_create:
            self.on_create(tag)
        return b"https://example.invalid/synthetic-created-release\n"

    def asset_bytes(self, repository, identifier):
        self.events.append(("download", identifier))
        return self.downloads[identifier]

    @property
    def commands(self):
        return [value for kind, value in self.events if kind == "command"]


class HistoricalPublicationTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="disktest-publication-test-")
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.catalog = fixture_catalog(self.directory)
        self.client = FakeGitHub(self.catalog)
        patch = mock.patch.object(publisher, "local_archives", return_value=self.catalog)
        patch.start()
        self.addCleanup(patch.stop)

    def publish(self, publish=False):
        return publisher.publish_archives(REPOSITORY, self.directory,
                                          publish=publish, client=self.client)

    def test_default_dry_run_checks_every_version_and_never_creates(self):
        report = self.publish()
        self.assertEqual(report["mode"], "dry_run")
        self.assertEqual(report["status"], "dry_run")
        self.assertEqual(len(report["releases"]), 9)
        self.assertEqual({row["action"] for row in report["releases"]}, {"would_create"})
        self.assertEqual(self.client.commands, [])
        checked = {endpoint.rsplit("/", 1)[1] for kind, endpoint in self.client.events
                   if kind == "api" and "/releases/tags/" in endpoint}
        self.assertEqual(checked, set(self.client.catalog))

    def test_last_version_tag_conflict_rejects_before_any_creation(self):
        tag = self.catalog[-1]["metadata"]["tag"]
        self.client.tags[tag] = {"ref": "refs/tags/" + tag,
                                "object": {"type": "commit", "sha": "0" * 40}}
        with self.assertRaisesRegex(publisher.PublicationError, "different historical commit"):
            self.publish(True)
        self.assertEqual(self.client.commands, [])

    def test_complete_matching_existing_set_is_idempotent(self):
        for tag in self.client.catalog:
            self.client.seed_release(tag)
        report = self.publish(True)
        self.assertEqual({row["action"] for row in report["releases"]}, {"skip_verified"})
        self.assertEqual(report["latest_release_preserved"], {"id": 830, "tag": "v0.8.3"})
        self.assertEqual(self.client.commands, [])

    def test_mismatched_existing_assets_are_not_overwritten(self):
        tag = self.catalog[-1]["metadata"]["tag"]
        changes = (lambda row: row["assets"][0].update(digest="sha256:" + "0" * 64),
                   lambda row: row["assets"][0].update(size=1),
                   lambda row: row["assets"][0].update(state="new"),
                   lambda row: row["assets"].pop(),
                   lambda row: row["assets"].append(dict(row["assets"][0])),
                   lambda row: row["assets"][0].update(name=[]),
                   lambda row: row.update(draft=True),
                   lambda row: row.update(prerelease=True))
        for index, change in enumerate(changes):
            with self.subTest(change=index):
                self.client = FakeGitHub(self.catalog)
                self.client.seed_release(tag)
                change(self.client.releases[tag])
                with self.assertRaises(publisher.PublicationError):
                    self.publish(True)
                self.assertEqual(self.client.commands, [])

    def test_missing_asset_digests_are_verified_by_download(self):
        for tag in self.client.catalog:
            self.client.seed_release(tag)
            for asset in self.client.releases[tag]["assets"]:
                asset.pop("digest")
        self.assertEqual(self.publish()["status"], "dry_run")
        self.assertEqual(sum(kind == "download" for kind, _value in self.client.events), 27)
        self.client.downloads[1] = b"tampered"
        with self.assertRaisesRegex(publisher.PublicationError, "download differs"):
            self.publish(True)
        self.assertEqual(self.client.commands, [])

    def test_publish_preflights_all_nine_and_uses_reviewed_arguments(self):
        report = self.publish(True)
        self.assertEqual({row["action"] for row in report["releases"]}, {"published_verified"})
        self.assertEqual(len(self.client.commands), 9)
        first_write = next(index for index, event in enumerate(self.client.events)
                           if event[0] == "command")
        checked_before_write = {endpoint.rsplit("/", 1)[1]
                                for kind, endpoint in self.client.events[:first_write]
                                if kind == "api" and "/releases/tags/" in endpoint}
        self.assertEqual(checked_before_write, set(self.client.catalog))
        for arguments, local in zip(self.client.commands, self.catalog):
            metadata, files = local["metadata"], local["files"]
            self.assertEqual(arguments[:3], ["release", "create", metadata["tag"]])
            self.assertEqual(arguments[3], files[metadata["archive_name"]]["path"] + "#" + metadata["asset_label"])
            self.assertEqual(arguments[4:6], [files["SHA256SUMS"]["path"], files["ARCHIVE_PROVENANCE.json"]["path"]])
            self.assertEqual(arguments[arguments.index("--target") + 1], metadata["commit"])
            self.assertEqual(arguments[arguments.index("--notes-file") + 1], files["ARCHIVE_NOTES.md"]["path"])
            self.assertIn("--latest=false", arguments)
            self.assertNotIn("--clobber", arguments)
            self.assertNotIn("--force", arguments)

    def test_existing_reviewed_tag_requires_verify_tag(self):
        first = self.catalog[0]["metadata"]
        self.client.tags[first["tag"]] = {"ref": "refs/tags/" + first["tag"],
                                            "object": {"type": "commit", "sha": first["commit"]}}
        self.publish(True)
        self.assertIn("--verify-tag", self.client.commands[0])
        self.assertNotIn("--verify-tag", self.client.commands[1])

    def test_latest_release_change_stops_further_creations(self):
        self.client.on_create = lambda _tag: self.client.latest.update(id=840, tag_name="v0.8.4")
        with self.assertRaisesRegex(publisher.PublicationError, "latest release changed"):
            self.publish(True)
        self.assertEqual(len(self.client.commands), 1)

    def test_artifact_changed_during_preflight_is_not_uploaded(self):
        last_tag = self.catalog[-1]["metadata"]["tag"]
        path = Path(next(iter(self.catalog[0]["files"].values()))["path"])
        def change_after_full_preflight(endpoint):
            if endpoint.endswith("/releases/tags/" + last_tag):
                path.write_bytes(b"changed after local preflight")
        self.client.on_api = change_after_full_preflight
        with self.assertRaisesRegex(publisher.PublicationError, "changed after preflight"):
            self.publish(True)
        self.assertEqual(self.client.commands, [])

    def test_annotated_tags_resolve_and_cycles_refuse(self):
        metadata = self.catalog[0]["metadata"]
        self.client.tags[metadata["tag"]] = {"ref": "refs/tags/" + metadata["tag"],
                                            "object": {"type": "tag", "sha": "a" * 40}}
        self.client.annotated["a" * 40] = {"object": {"type": "commit", "sha": metadata["commit"]}}
        self.assertEqual(publisher.tag_commit(self.client, REPOSITORY, metadata["tag"]), metadata["commit"])
        self.client.annotated["a" * 40] = {"object": {"type": "tag", "sha": "a" * 40}}
        with self.assertRaisesRegex(publisher.PublicationError, "cyclic"):
            self.publish(True)
        self.assertEqual(self.client.commands, [])


class GitHubCommandTests(unittest.TestCase):
    def test_only_explicit_http_404_can_mean_missing(self):
        for error in (b"gh: Not Found (HTTP 404)", b"gh: 404 Not Found (HTTP 404)"):
            runner = mock.Mock(return_value=subprocess.CompletedProcess(["gh"], 1, b"", error))
            client = publisher.GitHubCLI(runner)
            self.assertIsNone(client.api("repos/owner/repo/git/ref/tags/v0.1.0", missing_ok=True))
            self.assertEqual(runner.call_args.args[0][:4], ["gh", "api", "--method", "GET"])
        for error in (b"Not Found", b"HTTP 401", b"HTTP 403", b"HTTP 429", b"HTTP 500",
                      b"connection timed out", b"Could not resolve host"):
            with self.subTest(error=error):
                runner = mock.Mock(return_value=subprocess.CompletedProcess(["gh"], 1, b"", error))
                with self.assertRaises(publisher.PublicationError):
                    publisher.GitHubCLI(runner).api("repos/owner/repo", missing_ok=True)

    def test_required_404_and_malformed_json_refuse(self):
        runner = mock.Mock(return_value=subprocess.CompletedProcess(["gh"], 1, b"", b"HTTP 404"))
        with self.assertRaises(publisher.PublicationError):
            publisher.GitHubCLI(runner).api("repos/owner/repo")
        runner.return_value = subprocess.CompletedProcess(["gh"], 0, b"not JSON", b"")
        with self.assertRaisesRegex(publisher.PublicationError, "malformed JSON"):
            publisher.GitHubCLI(runner).api("repos/owner/repo")

    def test_cli_without_publish_is_explicitly_read_only(self):
        with mock.patch.object(publisher, "publish_archives", return_value={"fixture": True}) as publish, \
                mock.patch("builtins.print"):
            self.assertEqual(publisher.main(["--repo", REPOSITORY]), 0)
        self.assertIs(publish.call_args.args[2], False)


class LocalPublicationPreflightTests(unittest.TestCase):
    def test_all_local_outputs_must_match_independent_rebuilds(self):
        with tempfile.TemporaryDirectory(prefix="disktest-preflight-test-") as temporary:
            directory = Path(temporary)
            fixture_catalog(directory)
            with mock.patch.object(publisher, "build_historical", side_effect=synthetic_build):
                self.assertEqual(len(publisher.local_archives(ROOT, directory)), 9)
                last = tuple(publisher.RECOVERED)[-1]
                target = directory / last / "ARCHIVE_PROVENANCE.json"
                target.write_bytes(b"different provenance")
                client = mock.Mock()
                with self.assertRaisesRegex(publisher.PublicationError, "differs from its reviewed rebuild"):
                    publisher.publish_archives(REPOSITORY, directory, publish=True, client=client)
                client.api.assert_not_called()
                client.command.assert_not_called()


if __name__ == "__main__":
    unittest.main()
