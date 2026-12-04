"""Current release publication is staged, immutable and safely resumable.

These tests use synthetic bytes and mocked GitHub responses. They never invoke
gh, contact GitHub, or publish a release.
"""
import copy
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import publish_release as publication


REPOSITORY = "FixtureOwner/FixtureRepo"
COMMIT = "a" * 40


def synthetic_local(directory):
    directory = Path(directory)
    notes = directory / "notes.md"
    notes.write_text("# Synthetic release notes\n\nNo real publication.\n")
    files = {}
    for name, label in (("DiskTest-0.8.3-python.zip", "DiskTest 0.8.3 (python)"),
                        ("VALIDATION.json", "Software validation receipts"),
                        ("SHA256SUMS", "SHA-256 checksums")):
        path = directory / name
        path.write_bytes(("SYNTHETIC PUBLICATION FIXTURE " + name).encode())
        files[name] = publication.file_info(path, label)
    return {"version": "0.8.3", "tag": "v0.8.3", "commit": COMMIT,
            "title": "DiskTest 0.8.3", "notes": publication.file_info(notes),
            "body": notes.read_text(), "root": str(directory), "files": files}


class FakeCurrentGitHub:
    def __init__(self, local):
        self.local = local
        self.events = []
        self.main = COMMIT
        self.tag = None
        self.release = None
        self.latest = {"id": 82, "tag_name": "v0.8.2"}
        self.permission = True
        self.probe_error = None
        self.errors = {}
        self.downloads = {}
        self.after_command = None

    def seed(self, draft, names=()):
        self.tag = self.local["commit"]
        self.release = {"id": 83, "tag_name": self.local["tag"], "name": self.local["title"],
                        "target_commitish": self.local["commit"], "body": self.local["body"],
                        "draft": draft, "prerelease": False, "assets": [],
                        "html_url": "https://example.invalid/releases/v0.8.3"}
        for name in names:
            self.add_asset(name)

    def add_asset(self, name):
        if any(asset["name"] == name for asset in self.release["assets"]):
            raise AssertionError("Existing assets must never be replaced")
        info = self.local["files"][name]
        identifier = len(self.downloads) + 1
        self.downloads[identifier] = Path(info["path"]).read_bytes()
        self.release["assets"].append({"id": identifier, "name": name, "label": info["label"],
                                        "state": "uploaded", "size": info["bytes"],
                                        "digest": "sha256:" + info["sha256"]})

    def api(self, endpoint, missing_ok=False):
        self.events.append(("api", endpoint))
        if endpoint in self.errors:
            raise publication.PublicationError(self.errors[endpoint])
        prefix = "repos/" + REPOSITORY
        if endpoint == prefix:
            result = {"full_name": REPOSITORY}
            if self.permission is not None:
                result["permissions"] = {"push": self.permission}
        elif endpoint == prefix + "/git/ref/heads/main":
            result = {"ref": "refs/heads/main", "object": {"type": "commit", "sha": self.main}}
        elif endpoint == prefix + "/git/ref/tags/" + self.local["tag"]:
            result = ({"ref": "refs/tags/" + self.local["tag"],
                       "object": {"type": "commit", "sha": self.tag}} if self.tag else None)
        elif endpoint == prefix + "/releases/latest":
            result = self.latest
        elif endpoint == prefix + "/releases/tags/" + self.local["tag"]:
            # Faithful to the documented endpoint: a draft is not a published release.
            result = self.release if self.release and not self.release["draft"] else None
        elif endpoint == prefix + "/releases?per_page=100&page=1":
            result = [self.release] if self.release else []
        elif endpoint == prefix + "/releases/83":
            result = self.release
        else:
            raise AssertionError("Unexpected API endpoint: " + endpoint)
        if result is None and not missing_ok:
            raise publication.PublicationError("Synthetic required object HTTP 404")
        return copy.deepcopy(result)

    def command(self, arguments, missing_ok=False):
        arguments = list(arguments)
        if arguments[:2] == ["api", "graphql"]:
            self.events.append(("graphql", arguments))
            if not {"owner=FixtureOwner", "name=FixtureRepo", "tagName=" + self.local["tag"]}.issubset(arguments):
                raise AssertionError("Draft lookup must use exact repository/tag variables")
            row = ({"databaseId": self.release["id"], "tagName": self.release["tag_name"],
                    "isDraft": self.release["draft"]} if self.release else None)
            return json.dumps({"data": {"repository": {"release": row}}}).encode()
        if arguments[:4] == ["api", "--method", "POST", "repos/" + REPOSITORY + "/releases/generate-notes"]:
            self.events.append(("probe", arguments))
            if "tag_name=" + self.local["tag"] not in arguments or "target_commitish=" + COMMIT not in arguments:
                raise AssertionError("Authorization probe must use the intended release")
            if self.probe_error:
                raise publication.PublicationError(self.probe_error)
            return b'{"name": "Synthetic generated notes", "body": "Not saved"}'
        self.events.append(("command", arguments))
        if arguments[:3] == ["api", "--method", "POST"]:
            if self.tag is not None:
                raise publication.PublicationError("Synthetic HTTP 422 existing ref")
            if "ref=refs/tags/" + self.local["tag"] not in arguments or "sha=" + COMMIT not in arguments:
                raise AssertionError("Tag creation must bind the exact reference and commit")
            self.tag = COMMIT
        elif arguments[:2] == ["release", "create"]:
            if self.release or self.tag != COMMIT:
                raise AssertionError("Draft needs an existing exact tag and absent release")
            self.seed(True)
        elif arguments[:2] == ["release", "upload"]:
            if not self.release or not self.release["draft"]:
                raise AssertionError("Uploads must occur only while draft")
            path, label = arguments[3].split("#", 1)
            name = Path(path).name
            if label != self.local["files"][name]["label"]:
                raise AssertionError("Incorrect upload label")
            self.add_asset(name)
        elif arguments[:2] == ["release", "edit"]:
            if not self.release or not self.release["draft"] or len(self.release["assets"]) != 3:
                raise AssertionError("Only a complete draft can publish")
            self.release["draft"] = False
            self.latest = {"id": self.release["id"], "tag_name": self.release["tag_name"]}
        else:
            raise AssertionError("Unexpected mutation command: " + repr(arguments))
        if self.after_command:
            self.after_command(arguments)
        return b"synthetic command result\n"

    def asset_bytes(self, repository, identifier):
        self.events.append(("download", identifier))
        return self.downloads[identifier]

    @property
    def commands(self):
        return [value for kind, value in self.events if kind == "command"]


class CurrentPublicationTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="disktest-current-publication-")
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.local = synthetic_local(self.directory)
        self.client = FakeCurrentGitHub(self.local)
        for patch in (mock.patch.object(publication, "local_release", return_value=self.local),
                      mock.patch.object(publication, "clean_snapshot", return_value=COMMIT)):
            patch.start()
            self.addCleanup(patch.stop)

    def run_publication(self, publish=False):
        return publication.publish_current(REPOSITORY, self.directory, COMMIT,
                                           Path(self.local["notes"]["path"]), publish, self.client)

    def test_default_is_read_only_and_requires_visible_drafts(self):
        report = self.run_publication()
        self.assertEqual((report["mode"], report["action"]), ("dry_run", "would_create"))
        self.assertEqual(self.client.commands, [])
        self.assertIn(("api", "repos/" + REPOSITORY + "/releases?per_page=100&page=1"), self.client.events)
        self.client.permission = False
        self.client.probe_error = "Synthetic HTTP 403 release authorization denied"
        with self.assertRaisesRegex(publication.PublicationError, "HTTP 403"):
            self.run_publication(True)
        self.assertEqual(self.client.commands, [])

    def test_installation_token_with_false_push_metadata_preserves_draft_recovery(self):
        self.client.permission = False
        existing = next(iter(self.local["files"]))
        self.client.seed(True, [existing])
        before = copy.deepcopy(self.client.release)
        report = self.run_publication()
        self.assertEqual(report["action"], "would_resume")
        self.assertEqual(report["authorization"]["method"], "generate_release_notes")
        self.assertEqual(self.client.commands, [])
        self.assertEqual(self.client.release, before)
        self.assertEqual(sum(kind == "probe" for kind, _ in self.client.events), 1)
        report = self.run_publication(True)
        self.assertEqual(report["action"], "resumed_published_verified")
        self.assertEqual(sum(command[:2] == ["release", "upload"] for command in self.client.commands), 2)
        self.assertEqual(self.client.release["assets"][0], before["assets"][0])

    def test_new_release_uses_atomic_tag_and_fully_verified_draft_before_publish(self):
        report = self.run_publication(True)
        commands = self.client.commands
        self.assertEqual(report["action"], "published_verified")
        self.assertEqual(commands[0][:3], ["api", "--method", "POST"])
        self.assertIn("sha=" + COMMIT, commands[0])
        self.assertIn("--verify-tag", commands[1])
        self.assertIn("--draft", commands[1])
        self.assertIn("--latest=false", commands[1])
        self.assertEqual([command[:2] for command in commands[2:5]], [["release", "upload"]] * 3)
        self.assertEqual(commands[-1][:2], ["release", "edit"])
        self.assertIn("--draft=false", commands[-1])
        self.assertIn("--latest=true", commands[-1])
        self.assertFalse(any(token in ("--clobber", "--force", "PATCH", "DELETE")
                             for command in commands for token in command))
        self.assertEqual(self.client.latest, {"id": 83, "tag_name": "v0.8.3"})

    def test_existing_exact_tag_is_reused_without_creation_or_movement(self):
        self.client.tag = COMMIT
        self.run_publication(True)
        self.assertEqual(self.client.commands[0][:2], ["release", "create"])
        self.assertFalse(any(command[0] == "api" for command in self.client.commands))

    def test_existing_matching_published_release_is_read_only(self):
        self.client.seed(False, self.local["files"])
        report = self.run_publication(True)
        self.assertEqual(report["action"], "skip_verified")
        self.assertEqual(self.client.commands, [])

    def test_matching_draft_only_uploads_missing_assets(self):
        existing = next(iter(self.local["files"]))
        self.client.seed(True, [existing])
        report = self.run_publication(True)
        self.assertEqual(report["action"], "resumed_published_verified")
        uploads = [command for command in self.client.commands if command[:2] == ["release", "upload"]]
        self.assertEqual(len(uploads), 2)
        self.assertNotIn(existing, [Path(command[3].split("#", 1)[0]).name for command in uploads])
        self.assertEqual(self.client.commands[-1][:2], ["release", "edit"])

    def test_interruption_after_successful_upload_leaves_resumable_draft(self):
        def lost_response(arguments):
            if arguments[:2] == ["release", "upload"]:
                raise publication.PublicationError("Synthetic transport failure after asset upload")
        self.client.after_command = lost_response
        with self.assertRaisesRegex(publication.PublicationError, "transport failure"):
            self.run_publication(True)
        self.assertTrue(self.client.release["draft"])
        self.assertEqual(len(self.client.release["assets"]), 1)
        self.assertEqual(self.client.latest["tag_name"], "v0.8.2")
        self.client.after_command = None
        self.assertEqual(self.run_publication(True)["action"], "resumed_published_verified")
        self.assertEqual(sum(command[:2] == ["release", "upload"] for command in self.client.commands), 3)

    def test_draft_and_asset_list_lag_do_not_block_verified_publication(self):
        for lag in ("missing_draft", "stale_assets"):
            with self.subTest(lag=lag):
                self.client = FakeCurrentGitHub(self.local)
                real_api = self.client.api
                def lagging_api(endpoint, missing_ok=False):
                    result = real_api(endpoint, missing_ok)
                    if "/releases?" in endpoint:
                        if lag == "missing_draft":
                            return []
                        for row in result:
                            row["assets"] = []
                    return result
                self.client.api = lagging_api
                report = self.run_publication(True)
                self.assertEqual(report["action"], "published_verified")
                self.assertEqual(sum(command[:2] == ["release", "upload"]
                                     for command in self.client.commands), 3)
                self.assertIn(("api", "repos/" + REPOSITORY + "/releases/83"), self.client.events)
                self.assertEqual(len(self.client.release["assets"]), 3)

    def test_wrong_main_or_tag_refuses_before_any_mutation(self):
        for field in ("main", "tag"):
            with self.subTest(field=field):
                self.client = FakeCurrentGitHub(self.local)
                setattr(self.client, field, "b" * 40)
                with self.assertRaises(publication.PublicationError):
                    self.run_publication(True)
                self.assertEqual(self.client.commands, [])

    def test_draft_metadata_or_existing_asset_mismatch_never_gets_repaired(self):
        changes = (lambda release: release.update(body="unexpected notes"),
                   lambda release: release.update(target_commitish="main"),
                   lambda release: release.update(name="wrong title"),
                   lambda release: release["assets"][0].update(digest="sha256:" + "0" * 64),
                   lambda release: release["assets"][0].update(size=1),
                   lambda release: release["assets"][0].update(label="wrong label"),
                   lambda release: release["assets"][0].update(state="starter"),
                   lambda release: release["assets"].append(dict(release["assets"][0])),
                   lambda release: release["assets"][0].update(name="unexpected.txt"))
        for index, change in enumerate(changes):
            with self.subTest(change=index):
                self.client = FakeCurrentGitHub(self.local)
                self.client.seed(True, [next(iter(self.local["files"]))])
                change(self.client.release)
                with self.assertRaises(publication.PublicationError):
                    self.run_publication(True)
                self.assertEqual(self.client.commands, [])

    def test_incomplete_published_release_refuses_uploads(self):
        self.client.seed(False, [next(iter(self.local["files"]))])
        with self.assertRaisesRegex(publication.PublicationError, "published release is missing"):
            self.run_publication(True)
        self.assertEqual(self.client.commands, [])

    def test_latest_or_main_change_during_staging_keeps_draft(self):
        for change in (lambda: setattr(self.client, "latest", {"id": 84, "tag_name": "v0.8.4"}),
                       lambda: setattr(self.client, "main", "b" * 40)):
            with self.subTest(change=change):
                self.client = FakeCurrentGitHub(self.local)
                def change_after_upload(arguments):
                    if arguments[:2] == ["release", "upload"]:
                        change()
                self.client.after_command = change_after_upload
                with self.assertRaises(publication.PublicationError):
                    self.run_publication(True)
                self.assertTrue(self.client.release["draft"])
                self.assertFalse(any(command[:2] == ["release", "edit"] for command in self.client.commands))

    def test_file_change_after_preflight_is_not_uploaded(self):
        def change_after_creation(arguments):
            if arguments[:2] == ["release", "create"]:
                Path(self.local["files"]["VALIDATION.json"]["path"]).write_bytes(b"changed")
        self.client.after_command = change_after_creation
        with self.assertRaisesRegex(publication.PublicationError, "changed after preflight"):
            self.run_publication(True)
        self.assertFalse(any(command[:2] == ["release", "upload"] for command in self.client.commands))
        self.assertTrue(self.client.release["draft"])

    def test_network_or_auth_error_is_not_treated_as_missing(self):
        for suffix in ("/releases/latest", "/git/ref/tags/v0.8.3", "/releases/tags/v0.8.3",
                       "/releases?per_page=100&page=1"):
            with self.subTest(endpoint=suffix):
                self.client = FakeCurrentGitHub(self.local)
                self.client.errors["repos/" + REPOSITORY + suffix] = "Synthetic HTTP 403 or network error"
                with self.assertRaises(publication.PublicationError):
                    self.run_publication(True)
                self.assertEqual(self.client.commands, [])

    def test_missing_digests_require_exact_downloaded_bytes(self):
        self.client.seed(False, self.local["files"])
        for asset in self.client.release["assets"]:
            asset.pop("digest")
        self.assertEqual(self.run_publication()["action"], "skip_verified")
        self.client.downloads[1] = b"corrupt download"
        with self.assertRaisesRegex(publication.PublicationError, "asset bytes differ"):
            self.run_publication(True)
        self.assertEqual(self.client.commands, [])

    def test_first_release_may_have_no_previous_latest(self):
        self.client.latest = None
        report = self.run_publication(True)
        self.assertIsNone(report["previous_latest"])
        self.assertEqual(report["action"], "published_verified")

    def test_draft_lookup_checks_later_pages_and_rejects_ambiguous_tags(self):
        self.client.seed(True)
        unrelated = [{"tag_name": "unrelated-" + str(index)} for index in range(100)]
        client = mock.Mock()
        client.api.side_effect = [None, unrelated, [self.client.release], self.client.release]
        self.assertEqual(publication.release_record(client, REPOSITORY, "v0.8.3"), self.client.release)
        self.assertIn(mock.call("repos/" + REPOSITORY + "/releases?per_page=100&page=2"),
                      client.api.call_args_list)
        self.assertEqual(client.api.call_args.args[0], "repos/" + REPOSITORY + "/releases/83")
        client.api.side_effect = [None, [self.client.release, self.client.release]]
        with self.assertRaisesRegex(publication.PublicationError, "Multiple releases"):
            publication.release_record(client, REPOSITORY, "v0.8.3")

    def test_postpublication_asset_mismatch_is_reported_without_replacement(self):
        def damage_after_publish(arguments):
            if arguments[:2] == ["release", "edit"]:
                self.client.release["assets"][0]["digest"] = "sha256:" + "0" * 64
        self.client.after_command = damage_after_publish
        with self.assertRaisesRegex(publication.PublicationError, "SHA-256 differs"):
            self.run_publication(True)
        self.assertFalse(self.client.release["draft"])
        self.assertEqual(self.client.commands[-1][:2], ["release", "edit"])
        self.assertFalse(any("--clobber" in command for command in self.client.commands))


class CurrentLocalPreflightTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="disktest-current-local-")
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.root = self.directory / "repo"
        self.root.mkdir()
        self.git("init", "-q")
        self.git("config", "user.name", "Synthetic Publication Test")
        self.git("config", "user.email", "publication@example.invalid")
        (self.root / "disktest.py").write_text('VERSION = "0.8.3"\n')
        (self.root / "README.md").write_text("Synthetic package fixture\n")
        (self.root / "docs").mkdir()
        self.notes = self.root / "docs/RELEASE_0.8.3.md"
        self.notes.write_text("Synthetic committed release notes\n")
        self.git("add", ".")
        self.git("commit", "-qm", "Synthetic source fixture")
        self.commit = self.git("rev-parse", "HEAD")
        self.dist = self.directory / "dist"
        self.archive, self.manifest = publication.build_release(self.root, self.dist)
        self.validation = self.dist / "VALIDATION.json"
        self.validation.write_text('{"synthetic_receipt_fixture": true}\n')
        self.write_checksums()

    def git(self, *arguments):
        result = subprocess.run(["git", "-C", str(self.root)] + list(arguments),
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                env=dict(os.environ, GIT_AUTHOR_DATE="2001-02-03T04:05:06Z",
                                         GIT_COMMITTER_DATE="2001-02-03T04:05:06Z"))
        if result.returncode:
            raise RuntimeError(result.stderr.decode())
        return result.stdout.decode().strip()

    def write_checksums(self):
        (self.dist / "SHA256SUMS").write_bytes(publication.checksum_text(
            {self.archive.name: self.archive.read_bytes(), "VALIDATION.json": self.validation.read_bytes()}))

    def test_local_preflight_rebuilds_zip_and_binds_all_uploads(self):
        with mock.patch.object(publication, "validate_receipt") as validate:
            local = publication.local_release(self.root, self.dist, self.commit, self.notes)
        self.assertEqual(local["commit"], self.commit)
        self.assertEqual(set(local["files"]), {self.archive.name, "VALIDATION.json", "SHA256SUMS"})
        package = validate.call_args.args[-1]
        self.assertEqual(package["sha256"], publication.digest(self.archive.read_bytes()))
        self.assertEqual(package["commit"], self.commit)

    def test_real_rc2_preflight_uses_requested_display_title_and_semantic_tag(self):
        (self.root / "disktest.py").write_text('VERSION = "0.9.0-rc.2"\n')
        previous = self.notes
        self.notes = self.root / "docs/RELEASE_0.9.0-rc.2.md"
        previous.rename(self.notes)
        self.git("add", ".")
        self.git("commit", "-qm", "Synthetic RC2 source fixture")
        self.commit = self.git("rev-parse", "HEAD")
        self.archive, self.manifest = publication.build_release(self.root, self.dist)
        self.write_checksums()
        # Only the separate qualification receipt validator is isolated. The
        # real preflight reads committed version/notes, rebuilds the archive,
        # verifies checksums, and produces the metadata used for publication.
        with mock.patch.object(publication, "validate_receipt"):
            local = publication.local_release(self.root, self.dist, self.commit, self.notes)
        self.assertEqual(local["title"], "DiskTest 0.9.0 RC 2")
        self.assertEqual(local["tag"], "v0.9.0-rc.2")
        self.assertEqual(local["version"], "0.9.0-rc.2")
        self.assertEqual(local["commit"], self.commit)

    def test_changed_zip_even_with_updated_checksums_is_rejected_before_network(self):
        self.archive.write_bytes(self.archive.read_bytes() + b"unexpected trailing bytes")
        self.write_checksums()
        client = mock.Mock()
        with mock.patch.object(publication, "validate_receipt"), \
                self.assertRaisesRegex(publication.PublicationError, "independent build"):
            publication.publish_current(REPOSITORY, self.dist, self.commit, self.notes,
                                        True, client, self.root)
        client.api.assert_not_called()
        client.command.assert_not_called()

    def test_dirty_notes_wrong_commit_and_incomplete_checksums_refuse(self):
        with self.assertRaises(publication.PackageError):
            publication.local_release(self.root, self.dist, "b" * 40, self.notes)
        self.notes.write_text("Uncommitted notes\n")
        with self.assertRaises(publication.PackageError):
            publication.local_release(self.root, self.dist, self.commit, self.notes)
        self.git("checkout", "--", str(self.notes))
        (self.dist / "SHA256SUMS").write_text("missing checksum bindings\n")
        with mock.patch.object(publication, "validate_receipt"), \
                self.assertRaisesRegex(publication.PublicationError, "SHA256SUMS"):
            publication.local_release(self.root, self.dist, self.commit, self.notes)

    def test_validation_version_commit_package_and_physical_claim_are_bound(self):
        package = {"file": self.archive.name, "bytes": self.archive.stat().st_size,
                   "sha256": publication.digest(self.archive.read_bytes()),
                   "commit": self.commit, "tree": self.manifest["tree"]}
        base = {"schema": 2, "version": "0.8.3", "commit": self.commit,
                "runtime_sha256": publication.digest((self.root / "disktest.py").read_bytes()),
                "physical_qualification_performed": False, "package": package, "interpreters": {}}
        for field, value in (("schema", 1), ("version", "0.8.2"), ("commit", "b" * 40),
                             ("runtime_sha256", "0" * 64), ("package", {}),
                             ("physical_qualification_performed", True)):
            with self.subTest(field=field), self.assertRaisesRegex(publication.PublicationError, "bound to"):
                record = dict(base, **{field: value})
                publication.validate_receipt(self.root, record, "0.8.3", self.commit, package)
        with self.assertRaisesRegex(publication.PublicationError, "interpreter matrix"):
            publication.validate_receipt(self.root, base, "0.8.3", self.commit, package)

    def test_cli_requires_explicit_publish(self):
        with mock.patch.object(publication, "publish_current", return_value={"fixture": True}) as publish, \
                mock.patch("builtins.print"):
            self.assertEqual(publication.main(["--repo", REPOSITORY, "--commit", self.commit,
                                               "--notes", str(self.notes)]), 0)
        self.assertIs(publish.call_args.args[4], False)


if __name__ == "__main__":
    unittest.main()
