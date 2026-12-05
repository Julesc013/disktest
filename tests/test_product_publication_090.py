"""Candidate/companion routing reuses immutable publication without moving latest."""
import copy
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from test_current_publication_083 import (COMMIT, REPOSITORY, FakeCurrentGitHub,
                                          synthetic_local, publication)


class ProductGitHub(FakeCurrentGitHub):
    def api(self, endpoint, missing_ok=False):
        if "/git/ref/heads/release/" in endpoint:
            self.events.append(("api", endpoint))
            branch = endpoint.split("/git/ref/heads/", 1)[1]
            return {"ref": "refs/heads/" + branch, "object": {"type": "commit", "sha": self.main}}
        return super().api(endpoint, missing_ok)

    def seed(self, draft, names=()):
        super().seed(draft, names)
        self.release["prerelease"] = self.local.get("prerelease", False)

    def command(self, arguments, missing_ok=False):
        if list(arguments[:2]) == ["release", "edit"]:
            self.events.append(("command", list(arguments)))
            if not self.release["draft"] or len(self.release["assets"]) != len(self.local["files"]):
                raise AssertionError("Only complete verified drafts publish")
            self.release["draft"] = False
            if "--latest=true" in arguments:
                self.latest = {"id": self.release["id"], "tag_name": self.release["tag_name"]}
            return b"synthetic publish"
        return super().command(arguments, missing_ok)


class ProductPublicationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="disktest-product-publication-")
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)
        self.local = synthetic_local(self.directory)
        self.local.update(version="0.9.0-rc.1", tag="v0.9.0-rc.1", title="DiskTest 0.9.0-rc.1",
                          product="disktest", prerelease=True, make_latest=False)
        self.branch = "release/disktest-0.9.0-rc.1"
        self.client = ProductGitHub(self.local)
        for patch in (mock.patch.object(publication, "local_release", return_value=self.local),
                      mock.patch.object(publication, "clean_snapshot", return_value=COMMIT)):
            patch.start()
            self.addCleanup(patch.stop)

    def publish(self, **kwargs):
        return publication.publish_current(REPOSITORY, self.directory, COMMIT,
                    Path(self.local["notes"]["path"]), True, self.client,
                    source_branch=kwargs.get("source_branch", self.branch),
                    prerelease=kwargs.get("prerelease", True))

    def test_candidate_publishes_exact_source_as_prerelease_and_preserves_latest(self):
        previous = copy.deepcopy(self.client.latest)
        result = self.publish()
        self.assertEqual(result["source_branch"], self.branch)
        self.assertTrue(self.client.release["prerelease"])
        self.assertFalse(self.client.release["draft"])
        self.assertEqual(self.client.latest, previous)
        self.assertIn("--prerelease", next(command for command in self.client.commands if command[:2] == ["release", "create"]))
        self.assertIn("--latest=false", self.client.commands[-1])
        self.assertFalse(any("--latest=true" in command for command in self.client.commands))

    def test_runtime_version_and_exact_source_branch_are_required(self):
        for options in ({"prerelease": False}, {"source_branch": "dev"}, {"source_branch": "main"},
                        {"source_branch": "release/adaptive-lsblk-2.0.0"}):
            with self.subTest(options=options), self.assertRaises(publication.PublicationError):
                self.publish(**options)
        self.assertEqual(self.client.commands, [])
        self.client.main = "b" * 40
        with self.assertRaisesRegex(publication.PublicationError, "no longer equals"):
            self.publish()
        self.assertEqual(self.client.commands, [])

    def test_existing_stable_metadata_cannot_be_reused_as_candidate(self):
        self.client.seed(True)
        self.client.release["prerelease"] = False
        with self.assertRaisesRegex(publication.PublicationError, "metadata differs"):
            self.publish()
        self.assertEqual(self.client.commands, [])

    def test_companion_cannot_claim_disk_tag_or_change_latest(self):
        self.local.update(product="lsblk-auto", version="2.0.0", tag="adaptive-lsblk-v2.0.0",
                          title="Adaptive LSBLK 2.0.0", prerelease=False, make_latest=False)
        previous = copy.deepcopy(self.client.latest)
        result = publication.publish_preflighted(REPOSITORY, self.local, "release/adaptive-lsblk-2.0.0", True, self.client)
        self.assertEqual(result["product"], "lsblk-auto")
        self.assertEqual(self.client.latest, previous)
        self.assertFalse(self.client.release["prerelease"])
        self.assertIn("--latest=false", self.client.commands[-1])
        for key, value in (("tag", "v2.0.0"), ("make_latest", True), ("version", "2.0"), ("prerelease", True)):
            changed = dict(self.local, **{key: value})
            with self.subTest(key=key), self.assertRaises(publication.PublicationError):
                publication.publish_preflighted(REPOSITORY, changed, "release/adaptive-lsblk-2.0.0", True, self.client)

    def test_candidate_tag_and_asset_collisions_remain_immutable(self):
        self.client.tag = "b" * 40
        with self.assertRaisesRegex(publication.PublicationError, "different commit"):
            self.publish()
        self.client.seed(True, self.local["files"])
        self.client.release["assets"][0]["digest"] = "sha256:" + "b" * 64
        with self.assertRaisesRegex(publication.PublicationError, "SHA-256 differs"):
            self.publish()
        self.assertEqual(self.client.commands, [])


if __name__ == "__main__":
    unittest.main()
