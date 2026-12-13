"""Public verification uses only reads and rejects inconsistent downloaded evidence."""
import copy
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from package_fixtures import ROOT, make_package, commit_package

sys.path.insert(0, str(ROOT / "tools"))
import verify_published_release as verification
from build_formats import build_formats

REPOSITORY = "FixtureOwner/FixtureRepo"
COMMIT = "a" * 40
VERSION = "0.9.0-rc.6"


def release_fixture(version=VERSION, commit=COMMIT, identifier=6):
    payloads = {name: ("synthetic public asset " + name).encode() for name in verification.asset_names(version)}
    payloads["DELIVERY_MANIFEST.json"] = json.dumps({"formats": {}, "runtime_tree_sha256": "c" * 64}).encode()
    tag = "v" + version
    assets = [{"name": name, "id": index + 1, "size": len(data), "digest": "sha256:" + verification.digest(data),
               "state": "uploaded", "label": name, "download_count": 1,
               "browser_download_url": "https://github.com/" + REPOSITORY + "/releases/download/" + tag + "/" + name}
              for index, (name, data) in enumerate(sorted(payloads.items()))]
    record = {"id": identifier, "tag_name": tag, "target_commitish": commit, "draft": False, "prerelease": True,
              "immutable": False, "html_url": "https://github.com/" + REPOSITORY + "/releases/tag/" + tag,
              "published_at": "2026-12-09T00:00:00Z", "assets": assets,
              "name": "Fixture release", "body": "Fixture notes"}
    local = {"version": version, "tag": tag, "commit": commit, "title": record["name"], "body": record["body"],
             "files": {row["name"]: {"bytes": row["size"], "sha256": row["digest"][7:], "label": row["label"]}
                       for row in assets}}
    return record, payloads, local


class ReadOnlyGitHub:
    def __init__(self, release):
        self.releases = {release["tag_name"]: release}
        self.latest = {"tag_name": "v0.8.5", "draft": False, "prerelease": False}
        self.main = {"commit": {"sha": "b" * 40}}
        self.comparisons = {}
        self.reads = []

    def api(self, endpoint, missing_ok=False):
        self.reads.append(endpoint)
        prefix = "repos/" + REPOSITORY
        if endpoint.startswith(prefix + "/releases/tags/"):
            row = copy.deepcopy(self.releases[endpoint.split("/releases/tags/", 1)[1]])
            for asset in row["assets"]:
                asset["download_count"] += len(self.reads)
            return row
        if endpoint.startswith(prefix + "/git/ref/tags/"):
            tag = endpoint.split("/git/ref/tags/", 1)[1]
            return {"ref": "refs/tags/" + tag,
                    "object": {"type": "commit", "sha": self.releases[tag]["target_commitish"]}}
        if endpoint == prefix + "/releases/latest":
            return copy.deepcopy(self.latest)
        if endpoint == prefix + "/branches/main":
            return copy.deepcopy(self.main)
        if endpoint.startswith(prefix + "/compare/"):
            return copy.deepcopy(self.comparisons.get(endpoint.split("/compare/", 1)[1]))
        raise AssertionError("Unexpected non-read route: " + endpoint)


class PublicVerificationRC6Tests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="disktest-public-verifier-")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.release, self.payloads, self.local = release_fixture()
        self.client = ReadOnlyGitHub(self.release)
        self.downloaded = []
        self.rebuilt = mock.Mock(return_value=self.local)
        for patch in (mock.patch.object(verification, "clean_snapshot", return_value=COMMIT),
                      mock.patch.object(verification, "runtime_declarations", return_value={"VERSION": VERSION}),
                      mock.patch.object(verification, "local_release", self.rebuilt),
                      mock.patch.object(verification, "check_readiness", return_value={"status": "passed"}),
                      mock.patch.object(verification, "verify_screen", return_value={"closed_screen_contracts": 82}),
                      mock.patch.object(verification, "git", return_value=b"cccccccccccccccccccccccccccccccccccccccc\n")):
            patch.start()
            self.addCleanup(patch.stop)

    def download(self, url, path, expected_bytes):
        self.downloaded.append(url)
        path.write_bytes(self.payloads[path.name])

    def verify(self, previous=None):
        return verification.verify_publication(self.root, REPOSITORY, COMMIT, self.root / "download", previous,
                                               self.client, self.download,
                                               lambda directory, manifest, version: [{"check": "synthetic smoke seam", "exit": 0}])

    def previous_receipt(self):
        old, _, _ = release_fixture("0.9.0-rc.5", "e" * 40, 5)
        self.client.releases[old["tag_name"]] = old
        return {"status": "passed", "version": "0.9.0-rc.5", "tag": old["tag_name"], "commit": "e" * 40,
                "release_id": 5, "published_at": old["published_at"], "latest_stable": "v0.8.5", "main_commit": "b" * 40,
                "assets": [{"name": row["name"], "bytes": row["size"], "sha256": row["digest"][7:]} for row in old["assets"]]}

    def readme_main_update(self):
        self.client.main["commit"]["sha"] = "f" * 40
        comparison = {"status": "ahead", "base_commit": {"sha": "b" * 40},
                      "merge_base_commit": {"sha": "b" * 40}, "ahead_by": 1, "behind_by": 0, "total_commits": 1,
                      "files": [{"filename": "README.md", "status": "modified", "sha": "1" * 40}]}
        self.client.comparisons["b" * 40 + "..." + "f" * 40] = comparison
        return comparison

    def test_complete_downloads_rebuild_readiness_and_source_bound_verification(self):
        result = self.verify()
        self.assertEqual(result["status"], "passed")
        self.assertTrue(result["anonymous_public_downloads"])
        self.assertFalse(result["github_immutable_flag"])
        self.assertFalse(result["physical_qualification"])
        self.assertEqual({row["name"] for row in result["assets"]}, verification.asset_names(VERSION))
        self.assertEqual(len(self.downloaded), 7)
        self.rebuilt.assert_called_once_with(self.root, self.root / "download", COMMIT,
                                            self.root / "docs" / ("RELEASE_" + VERSION + ".md"))
        self.assertTrue(all("/releases/tags/" in route or "/git/ref/tags/" in route for route in self.client.reads))

    def test_changed_public_bytes_refuse_before_receipt_rebuild(self):
        self.payloads["DELIVERY_MANIFEST.json"] = b"wrong bytes"
        with self.assertRaisesRegex(verification.PublicationError, "downloaded bytes differ"):
            self.verify()
        self.rebuilt.assert_not_called()

    def test_release_flags_asset_set_urls_and_tag_are_checked_before_download(self):
        variants = (lambda row: row.update(immutable=True), lambda row: row.update(draft=True),
                    lambda row: row["assets"].pop(),
                    lambda row: row["assets"][0].update(browser_download_url="https://example.invalid/file"),
                    lambda row: row["assets"][0].update(size=verification.MAX_ASSET_BYTES + 1),
                    lambda row: row.update(target_commitish="d" * 40))
        for change in variants:
            with self.subTest(change=change):
                candidate = copy.deepcopy(self.release)
                change(candidate)
                self.client.releases["v" + VERSION] = candidate
                with self.assertRaises(verification.PublicationError):
                    self.verify()
                self.assertFalse((self.root / "download").exists())
                self.assertEqual(self.downloaded, [])

    def test_previous_candidate_assets_stable_pointer_and_main_are_preserved(self):
        old, _, _ = release_fixture("0.9.0-rc.5", "e" * 40, 5)
        self.client.releases[old["tag_name"]] = old
        receipt = {"status": "passed", "version": "0.9.0-rc.5", "tag": old["tag_name"], "commit": "e" * 40,
                   "release_id": 5, "published_at": old["published_at"], "latest_stable": "v0.8.5", "main_commit": "b" * 40,
                   "assets": [{"name": row["name"], "bytes": row["size"], "sha256": row["digest"][7:]} for row in old["assets"]]}
        result = self.verify(receipt)
        self.assertTrue(result["preserved_release"]["assets_unchanged"])
        self.assertEqual(result["preserved_release"]["tag"], "v0.9.0-rc.5")
        old["assets"][0]["digest"] = "sha256:" + "f" * 64
        with self.assertRaisesRegex(verification.PublicationError, "asset identity changed"):
            verification.preserve_previous(self.client, REPOSITORY, receipt)
        old["assets"][0]["digest"] = "sha256:" + receipt["assets"][0]["sha256"]
        self.client.latest["tag_name"] = "v0.9.0"
        with self.assertRaisesRegex(verification.PublicationError, "Latest stable"):
            verification.preserve_previous(self.client, REPOSITORY, receipt)
        self.client.latest["tag_name"] = "v0.8.5"
        self.client.main["commit"]["sha"] = "f" * 40
        with self.assertRaisesRegex(verification.PublicationError, "Stable main"):
            verification.preserve_previous(self.client, REPOSITORY, receipt)

    def test_download_is_anonymous_bounded_and_does_not_replace_existing_files(self):
        for index, body in enumerate((b"abc", b"ab", b"abcd")):
            path = self.root / ("asset-" + str(index))
            with mock.patch.object(verification.urllib.request, "urlopen", return_value=io.BytesIO(body)) as opened:
                if len(body) == 3:
                    verification.download_public("https://github.com/fixture", path, 3)
                    self.assertEqual(path.read_bytes(), body)
                else:
                    with self.assertRaises(verification.PublicationError):
                        verification.download_public("https://github.com/fixture", path, 3)
                self.assertNotIn("Authorization", dict(opened.call_args[0][0].header_items()))
        with mock.patch.object(verification.urllib.request, "urlopen", return_value=io.BytesIO(b"xyz")):
            with self.assertRaises(FileExistsError):
                verification.download_public("https://github.com/fixture", self.root / "asset-0", 3)
        self.assertEqual((self.root / "asset-0").read_bytes(), b"abc")

    def test_main_accepts_only_reviewed_agent_instructions_with_readme(self):
        repository = "Julesc013/disktest"
        baseline = "bb5dda89f516231fb27edff3dd56f7c3e63a52c2"
        with mock.patch.dict(globals(), REPOSITORY=repository):
            receipt = self.previous_receipt()
            receipt["main_commit"] = baseline
            comparison = self.readme_main_update()
            for key in ("base_commit", "merge_base_commit"):
                comparison[key]["sha"] = baseline
            self.client.comparisons[baseline + "..." + "f" * 40] = comparison
            row = {"filename": "AGENTS.md", "status": "added", "sha": "92908e6f704e9f298d8777bb78646c3be137bafb"}
            comparison["files"].append(row)
            result = verification.preserve_previous(self.client, repository, receipt)
            self.assertEqual(result["main_diff_scope"], "README.md and pinned AGENTS.md")
            for change in ({"sha": "0" * 40}, {"filename": "runtime.py"}, {"status": "renamed"}, {"previous_filename": "x"}):
                with self.subTest(change=change), mock.patch.dict(row, change):
                    with self.assertRaises(verification.PublicationError):
                        verification.preserve_previous(self.client, repository, receipt)
            comparison["files"].append({"filename": "disktest.py", "status": "modified", "sha": "1" * 40})
            with self.assertRaises(verification.PublicationError):
                verification.preserve_previous(self.client, repository, receipt)

    def test_previous_release_allows_descendant_readme_only_main_and_records_scope(self):
        receipt = self.previous_receipt()
        self.readme_main_update()
        result = self.verify(receipt)["preserved_release"]
        self.assertEqual(result["main_commit"], "f" * 40)
        self.assertEqual(result["main_baseline_commit"], "b" * 40)
        self.assertEqual(result["main_diff_scope"], "README.md-only")
        self.assertTrue(result["main_stable_code_preserved"])
        self.assertTrue(result["assets_unchanged"])
        self.assertEqual(result["latest_stable"], "v0.8.5")

    def test_main_code_change_divergence_and_malformed_comparisons_refuse(self):
        receipt = self.previous_receipt()
        good = copy.deepcopy(self.readme_main_update())
        key = "b" * 40 + "..." + "f" * 40
        variants = (None, [], {},
                    dict(good, status="diverged"), dict(good, status="behind"),
                    dict(good, merge_base_commit={"sha": "2" * 40}),
                    dict(good, base_commit={"sha": "2" * 40}),
                    dict(good, ahead_by=True), dict(good, behind_by=True),
                    dict(good, total_commits=True), dict(good, total_commits=2),
                    dict(good, files=[]), dict(good, files=None), dict(good, files=[None]),
                    dict(good, files=[{"filename": "disktest.py", "status": "modified", "sha": "1" * 40}]),
                    dict(good, files=good["files"] + [{"filename": "disktest.py", "status": "modified", "sha": "2" * 40}]),
                    dict(good, files=[dict(good["files"][0], status="renamed")]),
                    dict(good, files=[dict(good["files"][0], previous_filename="disktest.py")]),
                    dict(good, files=[dict(good["files"][0], sha="invalid")]))
        for comparison in variants:
            with self.subTest(comparison=comparison):
                self.client.comparisons[key] = comparison
                with self.assertRaisesRegex(verification.PublicationError, "Stable main"):
                    verification.preserve_previous(self.client, REPOSITORY, receipt)

    def test_readme_only_main_movement_during_verification_still_refuses(self):
        receipt = self.previous_receipt()
        original_download = self.download

        def download_then_move(url, path, expected_bytes):
            original_download(url, path, expected_bytes)
            self.readme_main_update()

        self.download = download_then_move
        with self.assertRaisesRegex(verification.PublicationError, "Preserved release state changed"):
            self.verify(receipt)


class ActualPublicEntrySmokeTests(unittest.TestCase):
    def test_actual_disposable_source_pyz_and_offline_wheel_smoke(self):
        with tempfile.TemporaryDirectory(prefix="disktest-public-entry-fixture-") as temporary:
            root = Path(temporary)
            source = make_package(root / "source")
            (source / "source/disktest/cli_schema.py").write_text("import argparse\ndef argument_parser(): return argparse.ArgumentParser()\n")
            (source / "source/disktest/engine.py").write_text(
                'from .version import VERSION\nSCENARIOS={"sata-ssd":"synthetic"}\n'
                'def main(argv=None):\n    print("SIMULATION - no real device access")\n    return 0\n')
            commit_package(source)
            directory = root / "formats"
            manifest = build_formats(source, directory)
            if os.geteuid() == 0:
                root.chmod(0o755)
                directory.chmod(0o755)
                for path in directory.iterdir():
                    path.chmod(0o644)

                def ordinary_account():
                    os.setgroups([])
                    os.setgid(65534)
                    os.setuid(65534)

                script = ("import json,sys; from pathlib import Path; sys.path.insert(0,sys.argv[1]); "
                          "from verify_published_release import smoke_entries; "
                          "directory=Path(sys.argv[2]); "
                          "manifest=json.loads((directory/'DELIVERY_MANIFEST.json').read_text()); "
                          "print(json.dumps(smoke_entries(directory,manifest,'0.9.0-rc.3')))")
                process = subprocess.run([sys.executable, "-B", "-c", script, str(ROOT / "tools"), str(directory)],
                                         cwd=str(root), preexec_fn=ordinary_account, stdout=subprocess.PIPE,
                                         stderr=subprocess.PIPE, text=True, timeout=120)
                self.assertEqual(process.returncode, 0, process.stderr)
                result = json.loads(process.stdout)
            else:
                result = verification.smoke_entries(directory, manifest, "0.9.0-rc.3")
            self.assertEqual(len(result), 8)
            self.assertTrue(all(row["exit"] == 0 for row in result))


if __name__ == "__main__":
    unittest.main()
