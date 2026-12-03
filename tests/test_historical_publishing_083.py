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
        self.on_command = None
        self.push_permission = True
        self.probe_error = None

    def seed_asset(self, tag, name):
        local = self.catalog[tag]
        info = local["files"][name]
        identifier = self.next_asset
        self.next_asset += 1
        self.downloads[identifier] = Path(info["path"]).read_bytes()
        label = local["metadata"]["asset_label"] if name == local["metadata"]["archive_name"] else ""
        return {"id": identifier, "name": name, "state": "uploaded", "label": label,
                "size": info["bytes"], "digest": "sha256:" + info["sha256"]}

    def seed_release(self, tag, draft=False, asset_names=None):
        local = self.catalog[tag]
        metadata = local["metadata"]
        self.tags[tag] = {"ref": "refs/tags/" + tag,
                          "object": {"type": "commit", "sha": metadata["commit"]}}
        if asset_names is None:
            asset_names = sorted(set(local["files"]) - {"ARCHIVE_NOTES.md"})
        assets = [self.seed_asset(tag, name) for name in asset_names]
        self.releases[tag] = {"id": len(self.releases) + 1, "tag_name": tag,
                              "draft": draft, "prerelease": False, "assets": assets,
                              "name": metadata["title"], "target_commitish": metadata["commit"],
                              "body": Path(local["files"]["ARCHIVE_NOTES.md"]["path"]).read_text(),
                              "html_url": "https://example.invalid/releases/" + tag}

    def api(self, endpoint, missing_ok=False):
        self.events.append(("api", endpoint))
        if self.on_api:
            self.on_api(endpoint)
        prefix = "repos/" + REPOSITORY
        if endpoint == prefix:
            result = {"full_name": REPOSITORY}
            if self.push_permission is not None:
                result["permissions"] = {"push": self.push_permission}
        elif endpoint == prefix + "/releases/latest":
            result = self.latest
        elif endpoint.startswith(prefix + "/git/ref/tags/"):
            result = self.tags.get(endpoint.split("/git/ref/tags/", 1)[1])
        elif endpoint.startswith(prefix + "/git/tags/"):
            result = self.annotated.get(endpoint.rsplit("/", 1)[1])
        elif endpoint.startswith(prefix + "/releases/tags/"):
            result = self.releases.get(endpoint.split("/releases/tags/", 1)[1])
            if result and result["draft"]:
                result = None
        elif endpoint.startswith(prefix + "/releases?per_page=100&page="):
            page = int(endpoint.rsplit("=", 1)[1])
            result = list(self.releases.values())[(page - 1) * 100:page * 100]
        elif endpoint.startswith(prefix + "/releases/"):
            identifier = int(endpoint.rsplit("/", 1)[1])
            result = next((row for row in self.releases.values() if row["id"] == identifier), None)
        else:
            raise AssertionError("Unexpected mocked API endpoint: " + endpoint)
        if result is None and not missing_ok:
            raise publisher.PublicationError("Synthetic HTTP 404 for required object")
        return copy.deepcopy(result)

    def command(self, arguments, missing_ok=False):
        if arguments[:2] == ["api", "graphql"]:
            self.events.append(("graphql", list(arguments)))
            if not {"owner=FixtureOwner", "name=FixtureRepo"}.issubset(arguments):
                raise AssertionError("Draft lookup must use exact repository variables")
            tag = next(value.split("=", 1)[1] for value in arguments if value.startswith("tagName="))
            release = self.releases.get(tag)
            row = ({"databaseId": release["id"], "tagName": release["tag_name"],
                    "isDraft": release["draft"]} if release else None)
            return json.dumps({"data": {"repository": {"release": row}}}).encode()
        if arguments[:4] == ["api", "--method", "POST", "repos/" + REPOSITORY + "/releases/generate-notes"]:
            self.events.append(("probe", list(arguments)))
            if self.probe_error:
                raise publisher.PublicationError(self.probe_error)
            return b'{"name": "Synthetic archival notes", "body": "Not saved"}'
        self.events.append(("command", list(arguments)))
        if arguments[:3] == ["api", "--method", "POST"]:
            if arguments[3] != "repos/" + REPOSITORY + "/git/refs":
                raise AssertionError("Unexpected mutation endpoint")
            tag = next(value.split("refs/tags/", 1)[1] for value in arguments if value.startswith("ref=refs/tags/"))
            commit = next(value.split("=", 1)[1] for value in arguments if value.startswith("sha="))
            if tag in self.tags:
                raise AssertionError("Attempted overwrite of a tag")
            self.tags[tag] = {"ref": "refs/tags/" + tag, "object": {"type": "commit", "sha": commit}}
        elif arguments[:2] == ["release", "create"]:
            tag = arguments[2]
            if tag in self.releases:
                raise AssertionError("Attempted overwrite of a release")
            if "--draft" not in arguments or "--verify-tag" not in arguments or tag not in self.tags:
                raise AssertionError("Historical release must start as a draft with an existing tag")
            self.seed_release(tag, draft=True, asset_names=[])
            if self.on_create:
                self.on_create(tag)
        elif arguments[:2] == ["release", "upload"]:
            tag = arguments[2]
            release = self.releases[tag]
            name = Path(arguments[3].split("#", 1)[0]).name
            if not release["draft"] or name in {row["name"] for row in release["assets"]}:
                raise AssertionError("Upload must add a missing draft asset")
            release["assets"].append(self.seed_asset(tag, name))
        elif arguments[:2] == ["release", "edit"]:
            tag = arguments[2]
            release = self.releases[tag]
            if not release["draft"] or "--draft=false" not in arguments or "--latest=false" not in arguments:
                raise AssertionError("Only publishing a draft without changing latest is allowed")
            if {row["name"] for row in release["assets"]} != set(self.catalog[tag]["files"]) - {"ARCHIVE_NOTES.md"}:
                raise AssertionError("Incomplete historical draft was published")
            release["draft"] = False
        else:
            raise AssertionError("Unexpected mutation command")
        if self.on_command:
            self.on_command(arguments)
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
                   lambda row: row["assets"][0].update(label="changed"),
                   lambda row: row.update(name="changed"),
                   lambda row: row.update(body="changed"),
                   lambda row: row.update(target_commitish="main"),
                   lambda row: row.update(prerelease=True))
        for index, change in enumerate(changes):
            with self.subTest(change=index):
                self.client = FakeGitHub(self.catalog)
                self.client.seed_release(tag)
                change(self.client.releases[tag])
                with self.assertRaises(publisher.PublicationError):
                    self.publish(True)
                self.assertEqual(self.client.commands, [])

    def test_unlabelled_metadata_assets_accept_null_or_empty_only(self):
        for label in (None, ""):
            with self.subTest(label=label):
                self.client = FakeGitHub(self.catalog)
                for tag, local in self.client.catalog.items():
                    self.client.seed_release(tag)
                    for asset in self.client.releases[tag]["assets"]:
                        if asset["name"] != local["metadata"]["archive_name"]:
                            asset["label"] = label
                self.assertEqual({row["action"] for row in self.publish()["releases"]}, {"skip_verified"})
                self.assertEqual(self.client.commands, [])
        for name, label in (("SHA256SUMS", "unexpected label"),
                            (self.catalog[0]["metadata"]["archive_name"], ""),
                            (self.catalog[0]["metadata"]["archive_name"], None)):
            with self.subTest(name=name, label=label):
                self.client = FakeGitHub(self.catalog)
                tag = self.catalog[0]["metadata"]["tag"]
                self.client.seed_release(tag)
                next(row for row in self.client.releases[tag]["assets"] if row["name"] == name)["label"] = label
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
        self.assertEqual(len(self.client.commands), 54)
        first_write = next(index for index, event in enumerate(self.client.events)
                           if event[0] == "command")
        checked_before_write = {endpoint.rsplit("/", 1)[1]
                                for kind, endpoint in self.client.events[:first_write]
                                if kind == "api" and "/releases/tags/" in endpoint}
        self.assertEqual(checked_before_write, set(self.client.catalog))
        creates = [args for args in self.client.commands if args[:2] == ["release", "create"]]
        self.assertEqual(len(creates), 9)
        for arguments, local in zip(creates, self.catalog):
            metadata, files = local["metadata"], local["files"]
            self.assertEqual(arguments[:3], ["release", "create", metadata["tag"]])
            self.assertEqual(arguments[arguments.index("--target") + 1], metadata["commit"])
            self.assertEqual(arguments[arguments.index("--notes-file") + 1], files["ARCHIVE_NOTES.md"]["path"])
            self.assertIn("--draft", arguments)
            self.assertIn("--verify-tag", arguments)
            self.assertIn("--latest=false", arguments)
            uploads = [args for args in self.client.commands if args[:3] == ["release", "upload", metadata["tag"]]]
            self.assertEqual({args[3] for args in uploads},
                             {files[metadata["archive_name"]]["path"] + "#" + metadata["asset_label"],
                              files["SHA256SUMS"]["path"], files["ARCHIVE_PROVENANCE.json"]["path"]})
        for arguments in self.client.commands:
            self.assertNotIn("--clobber", arguments)
            self.assertNotIn("--force", arguments)
            self.assertNotIn("--latest=true", arguments)

    def test_existing_reviewed_tag_requires_verify_tag(self):
        first = self.catalog[0]["metadata"]
        self.client.tags[first["tag"]] = {"ref": "refs/tags/" + first["tag"],
                                            "object": {"type": "commit", "sha": first["commit"]}}
        self.publish(True)
        self.assertIn("--verify-tag", self.client.commands[0])
        self.assertEqual(sum(args[:3] == ["api", "--method", "POST"] for args in self.client.commands), 8)

    def test_latest_release_change_stops_further_creations(self):
        self.client.on_create = lambda _tag: self.client.latest.update(id=840, tag_name="v0.8.4")
        with self.assertRaisesRegex(publisher.PublicationError, "latest release changed"):
            self.publish(True)
        self.assertEqual(len(self.client.commands), 2)
        self.assertTrue(self.client.releases[self.catalog[0]["metadata"]["tag"]]["draft"])

    def test_partial_matching_draft_only_uploads_missing_assets(self):
        for tag in self.client.catalog:
            self.client.seed_release(tag)
        tag = self.catalog[0]["metadata"]["tag"]
        self.client.seed_release(tag, draft=True, asset_names=["SHA256SUMS"])
        original = copy.deepcopy(self.client.releases[tag]["assets"][0])
        report = self.publish()
        self.assertEqual(report["releases"][0]["action"], "would_resume")
        self.assertEqual(self.client.commands, [])
        report = self.publish(True)
        self.assertEqual(report["releases"][0]["action"], "resumed_published_verified")
        self.assertEqual(len(self.client.commands), 3)
        self.assertEqual(self.client.releases[tag]["assets"][0], original)
        self.assertFalse(self.client.releases[tag]["draft"])

    def test_interrupted_creation_upload_or_publication_can_resume(self):
        for phase in ("create", "upload", "edit"):
            with self.subTest(phase=phase):
                self.client = FakeGitHub(self.catalog)
                for tag in list(self.client.catalog)[1:]:
                    self.client.seed_release(tag)
                tag = self.catalog[0]["metadata"]["tag"]
                def interrupt(arguments):
                    if arguments[:2] == ["release", phase]:
                        raise publisher.PublicationError("Synthetic connection loss after successful mutation")
                self.client.on_command = interrupt
                with self.assertRaisesRegex(publisher.PublicationError, "connection loss"):
                    self.publish(True)
                saved = copy.deepcopy(self.client.releases[tag]["assets"])
                self.client.on_command = None
                report = self.publish(True)
                expected = "skip_verified" if phase == "edit" else "resumed_published_verified"
                self.assertEqual(report["releases"][0]["action"], expected)
                self.assertEqual(self.client.releases[tag]["assets"][:len(saved)], saved)
                self.assertEqual(sum(args[:2] == ["release", "create"] for args in self.client.commands), 1)
                self.assertEqual(sum(args[:2] == ["release", "upload"] for args in self.client.commands), 3)
                self.assertEqual(sum(args[:2] == ["release", "edit"] for args in self.client.commands), 1)
                self.assertEqual(self.client.latest, {"id": 830, "tag_name": "v0.8.3"})

    def test_mismatched_draft_cannot_be_repaired_or_replaced(self):
        tag = self.catalog[-1]["metadata"]["tag"]
        for field in ("digest", "body", "tag"):
            with self.subTest(field=field):
                self.client = FakeGitHub(self.catalog)
                self.client.seed_release(tag, draft=True, asset_names=["SHA256SUMS"])
                if field == "digest":
                    self.client.releases[tag]["assets"][0]["digest"] = "sha256:" + "0" * 64
                elif field == "body":
                    self.client.releases[tag]["body"] = "different archival notes"
                else:
                    self.client.tags[tag]["object"]["sha"] = "0" * 40
                with self.assertRaises(publisher.PublicationError):
                    self.publish(True)
                self.assertEqual(self.client.commands, [])

    def test_latest_or_local_bytes_changed_during_upload_leave_draft(self):
        for change in ("latest", "local"):
            with self.subTest(change=change):
                self.catalog = fixture_catalog(self.directory)
                self.client = FakeGitHub(self.catalog)
                tag = self.catalog[0]["metadata"]["tag"]
                path = Path(self.catalog[0]["files"]["SHA256SUMS"]["path"])
                def change_during_upload(arguments):
                    if arguments[:2] == ["release", "upload"]:
                        if change == "latest":
                            self.client.latest = {"id": 840, "tag_name": "v0.8.4"}
                        else:
                            path.write_bytes(b"changed during staging")
                self.client.on_command = change_during_upload
                with self.assertRaisesRegex(publisher.PublicationError, "changed after preflight"):
                    self.publish(True)
                self.assertTrue(self.client.releases[tag]["draft"])
                self.assertFalse(any(args[:2] == ["release", "edit"] for args in self.client.commands))

    def test_draft_visibility_requires_successful_release_authorization(self):
        self.client.push_permission = False
        self.client.probe_error = "Synthetic HTTP 403 release authorization denied"
        with self.assertRaisesRegex(publisher.PublicationError, "HTTP 403"):
            self.publish(True)
        self.assertEqual(self.client.commands, [])

    def test_installation_token_authorization_never_changes_latest(self):
        self.client.push_permission = False
        report = self.publish()
        self.assertEqual(report["authorization"]["method"], "generate_release_notes")
        self.assertEqual(self.client.commands, [])
        self.assertEqual(self.client.tags, {})
        self.assertEqual(self.client.releases, {})
        report = self.publish(True)
        self.assertEqual({row["action"] for row in report["releases"]}, {"published_verified"})
        self.assertEqual(self.client.latest, {"id": 830, "tag_name": "v0.8.3"})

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


class ReleaseAuthorizationTests(unittest.TestCase):
    def test_user_permission_metadata_cannot_replace_server_authorization(self):
        for metadata in ({}, {"permissions": None}, {"permissions": {}}, {"permissions": {"pull": True}},
                         {"permissions": {"push": False}}, {"permissions": {"push": True}}):
            with self.subTest(metadata=metadata):
                repo = dict(metadata, full_name=REPOSITORY)
                client = mock.Mock()
                client.command.return_value = b'{"name": "Generated title", "body": ""}'
                report = publisher.verify_release_access(client, REPOSITORY, repo, "v0.8.3", "a" * 40)
                self.assertEqual(report, {"method": "generate_release_notes", "repository": REPOSITORY,
                                          "tag": "v0.8.3", "commit": "a" * 40})
                client.command.assert_called_once_with(
                    ["api", "--method", "POST", "repos/" + REPOSITORY + "/releases/generate-notes",
                     "-f", "tag_name=v0.8.3", "-f", "target_commitish=" + "a" * 40])
                client.api.assert_not_called()

    def test_malformed_permission_metadata_is_never_probed(self):
        for permissions in ({"push": None}, {"push": 0}, {"push": "true"}, [], "write"):
            with self.subTest(permissions=permissions):
                client = mock.Mock()
                with self.assertRaises(publisher.PublicationError):
                    publisher.verify_release_access(client, REPOSITORY,
                        {"full_name": REPOSITORY, "permissions": permissions}, "v0.8.3", "a" * 40)
                client.command.assert_not_called()

    def test_capability_probe_denials_errors_and_malformed_responses_still_stop(self):
        for response in (b"not JSON", b"{}", b"[]", b'{"name": "", "body": ""}',
                         b'{"name": "title", "body": 1}',
                         publisher.PublicationError("HTTP 401"), publisher.PublicationError("HTTP 403"),
                         publisher.PublicationError("HTTP 404"), publisher.PublicationError("timeout")):
            with self.subTest(response=response):
                client = mock.Mock()
                if isinstance(response, Exception):
                    client.command.side_effect = response
                else:
                    client.command.return_value = response
                for metadata in ({}, {"permissions": {"push": False}}, {"permissions": {"push": True}}):
                    with self.assertRaises(publisher.PublicationError):
                        publisher.verify_release_access(client, REPOSITORY, dict(metadata, full_name=REPOSITORY),
                                                        "v0.8.3", "a" * 40)
                self.assertEqual(client.command.call_count, 3)
                self.assertEqual(client.command.call_args.args[0][3],
                                 "repos/" + REPOSITORY + "/releases/generate-notes")


class ReleaseLookupTests(unittest.TestCase):
    def test_graphql_errors_and_malformed_identity_never_mean_absence(self):
        invalid = ({"errors": [{"message": "forbidden"}], "data": {"repository": {"release": None}}},
                   {"data": {"repository": None}}, {"data": {"repository": {}}},
                   {"data": {"repository": {"release": {"databaseId": 83, "isDraft": True, "tagName": "wrong"}}}},
                   {"data": {"repository": {"release": {"databaseId": True, "isDraft": True, "tagName": "v0.8.3"}}}})
        for response in [json.dumps(value).encode() for value in invalid] + [b"not JSON"]:
            with self.subTest(response=response):
                client = mock.Mock()
                client.api.side_effect = [None, []]
                client.command.return_value = response
                with self.assertRaises(publisher.PublicationError):
                    publisher.release_record(client, REPOSITORY, "v0.8.3")
                self.assertEqual(client.api.call_count, 2)
        client = mock.Mock()
        client.api.side_effect = [None, []]
        client.command.side_effect = publisher.PublicationError("HTTP 403")
        with self.assertRaisesRegex(publisher.PublicationError, "HTTP 403"):
            publisher.release_record(client, REPOSITORY, "v0.8.3")

    def test_exact_id_fetch_checks_identity_and_propagates_missing_or_denied(self):
        for response in ({"id": 84, "tag_name": "v0.8.3"}, {"id": 83, "tag_name": "wrong"},
                         publisher.PublicationError("HTTP 404"), publisher.PublicationError("HTTP 403")):
            with self.subTest(response=response):
                client = mock.Mock()
                client.api.side_effect = [None, [], response]
                client.command.return_value = json.dumps({"data": {"repository": {"release": {
                    "databaseId": 83, "isDraft": True, "tagName": "v0.8.3"}}}}).encode()
                with self.assertRaises(publisher.PublicationError):
                    publisher.release_record(client, REPOSITORY, "v0.8.3")
                client.api.assert_called_with("repos/" + REPOSITORY + "/releases/83")

    def test_release_listing_remains_bounded_before_graphql_fallback(self):
        client = mock.Mock()
        page = [{"tag_name": "other"} for _ in range(100)]
        client.api.side_effect = [None] + [page] * 100
        with self.assertRaisesRegex(publisher.PublicationError, "bounded page limit"):
            publisher.release_record(client, REPOSITORY, "v0.8.3")
        self.assertEqual(client.api.call_count, 101)
        client.command.assert_not_called()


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
