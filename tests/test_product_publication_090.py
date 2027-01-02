"""Candidate/companion routing reuses immutable publication without moving latest."""
import copy
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from support.publication import (COMMIT, REPOSITORY, FakeCurrentGitHub,
                                          synthetic_local, publication)


from support.product import ProductGitHub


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

    def test_direct_build_uses_the_versioned_route_and_preserves_latest(self):
        import direct_publish as direct

        for name in direct.LABELS:
            (self.directory / name).write_bytes(name.encode())
        local = direct.release_metadata(self.directory, COMMIT)
        client = ProductGitHub(local)
        latest = copy.deepcopy(client.latest)
        if "-" not in direct.VERSION:
            self.assertFalse(local["prerelease"])
            self.assertTrue(local["make_latest"])
            self.assertEqual(publication.release_branch(direct.VERSION), "main")
            with self.assertRaises(publication.PublicationError):
                publication.publish_preflighted(REPOSITORY, local, "dev", client=client)
            return
        branch = "release/disktest-" + direct.VERSION
        self.assertEqual(publication.release_branch(direct.VERSION), branch)
        self.assertTrue(local["prerelease"])
        self.assertFalse(local["make_latest"])
        for wrong in ("dev", "main"):
            with self.subTest(branch=wrong), self.assertRaises(publication.PublicationError):
                publication.publish_preflighted(REPOSITORY, local, wrong, client=client)
        self.assertEqual(client.commands, [])
        with mock.patch.object(publication, "check_readiness", return_value={"required": True}):
            result = publication.publish_preflighted(REPOSITORY, local, branch, True, client)
            self.assertEqual(result["action"], "published_verified")
            self.assertEqual(set(result["assets"]), set(direct.LABELS))
            self.assertEqual(client.latest, latest)
            self.assertTrue(client.release["prerelease"])
            self.assertFalse(client.release["draft"])
            before = list(client.commands)
            again = publication.publish_preflighted(REPOSITORY, local, branch, True, client)
            self.assertEqual(again["action"], "skip_verified")
            self.assertEqual(client.commands, before)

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



    def test_publication_choice_must_match_current_version_and_channel(self):
        import direct_publish as direct
        checks = (("0.9.0-rc.27", "candidate", "release/disktest-0.9.0-rc.27"),
                  ("0.9.0-rc.28", "candidate", "release/disktest-0.9.0-rc.28"),
                  ("0.9.0", "stable", "main"))
        for version, channel, branch in checks:
            direct.check_route(version, channel, "refs/heads/" + branch)
            for other in ("stable", "candidate"):
                if other != channel:
                    with self.assertRaises(publication.PublicationError):
                        direct.check_route(version, other, "refs/heads/" + branch)
            with self.assertRaises(publication.PublicationError):
                direct.check_route(version, channel, "refs/heads/dev")


if __name__ == "__main__":
    unittest.main()
