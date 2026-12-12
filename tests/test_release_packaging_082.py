"""Release packages contain a deterministic, attributable committed snapshot."""
import datetime
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest import mock
import zipfile


ROOT = Path(__file__).resolve().parent.parent
SPEC = importlib.util.spec_from_file_location("disktest_release_builder", ROOT / "tools" / "build_release.py")
builder = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(builder)


class ReleasePackagingTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="disktest-package-test-")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name) / "repo"
        self.root.mkdir()
        self.output = Path(self.temporary.name) / "dist"
        self.git("init", "-q")
        self.git("config", "user.name", "DiskTest fixture")
        self.git("config", "user.email", "fixture@example.invalid")
        self.write("disktest.py", 'VERSION = "0.8.2"\n')
        self.write("README.md", "# Synthetic release fixture\n")
        self.write("docs/guide.md", "Public guide.\n")
        self.write("tests/example.txt", "Synthetic fixture.\n")
        self.write("tools/runner.py", "#!/usr/bin/env python3\n")
        self.write("evidence/private.log", "EXCLUDED PRIVATE MATERIAL\n")
        self.write("docs/private/source.txt", "EXCLUDED PRIVATE MATERIAL\n")
        self.write("unrelated.txt", "Not a package member.\n")
        self.git("add", ".")
        self.git("update-index", "--chmod=+x", "disktest.py", "tools/runner.py")
        os.chmod(str(self.root / "disktest.py"), 0o755)
        os.chmod(str(self.root / "tools/runner.py"), 0o755)
        self.commit()

    def git(self, *arguments):
        return subprocess.run(["git", "-C", str(self.root)] + list(arguments), check=True,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE).stdout

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def commit(self):
        self.git("add", ".")
        self.git("commit", "-qm", "Synthetic fixture snapshot")

    def build(self, expected_version="0.8.2"):
        return builder.build_release(self.root, self.output, expected_version)

    def test_builder_and_installer_have_matching_independent_source_budgets(self):
        from test_install_090 import installer
        for name in ("MAX_FILE","MAX_SOURCE_ARCHIVE","MAX_EXPANDED_ARCHIVE","MAX_ARCHIVE_MEMBERS"):
            self.assertEqual(getattr(builder,name),getattr(installer,name))
        # The real deterministic builder rejects an undeliverable artifact
        # before writing an output, both members and outer ZIP.
        for key,limit in (("MAX_SOURCE_ARCHIVE",100),("MAX_FILE",10),
                          ("MAX_EXPANDED_ARCHIVE",100),("MAX_ARCHIVE_MEMBERS",3)):
            with self.subTest(bound=key), mock.patch.object(builder,key,limit), \
                 self.assertRaisesRegex(builder.PackageError,"budget"):
                self.build()
            self.assertFalse(self.output.exists())

    def test_installer_omits_only_archived_galleries_and_deflates_text(self):
        for directory in ("docs/images", "docs/0.9.0/rc5/control-gallery", "docs/0.9.0/rc5/route-gallery"):
            self.write(directory + "/legacy.png", "historical capture")
        kept = ("docs/images-guide/diagram.png", "docs/0.9.0/rc5/receipts/review.json",
                "tests/fixtures/images/case.txt", "tools/capture_startup.py")
        for path in kept:
            self.write(path, "fixture line\n" * 1024)
        self.commit()
        path, manifest = self.build()
        members = {row["path"] for row in manifest["files"]}
        self.assertFalse(any(name.endswith("/legacy.png") for name in members))
        self.assertTrue(set(kept) <= members)
        with zipfile.ZipFile(path) as archive:
            self.assertIsNone(archive.testzip())
            self.assertLess(path.stat().st_size, sum(item.file_size for item in archive.infolist()) // 2)

    def test_historical_bundles_stay_in_git_without_filtering_test_inputs(self):
        for ext in ("zip", "json.gz", "tar.xz", "tar.zst"):
            self.write("docs/0.9.0/rc5/receipts/old/trial." + ext, "retained evidence")
        kept = ("tests/fixtures/receipts/prior.zip", "tools/fixture.gz", "docs/guide.zip",
                "docs/0.9.0/rc5/receipts/old/readme.md", "docs/0.9.0/rc10/receipts/new/profile.json")
        for name in kept:
            self.write(name, "keep this")
        self.commit()
        _, manifest = self.build()
        members = {row["path"] for row in manifest["files"]}
        self.assertTrue(set(kept) <= members)
        self.assertFalse(any("/old/trial." in name for name in members))

    def test_reproducible_despite_mtimes_enumeration_and_untracked_files(self):
        first, _ = self.build()
        expected = first.read_bytes()
        for path in self.root.rglob("*"):
            if path.is_file() and ".git" not in path.parts:
                os.utime(str(path), (1234567890, 1234567890))
        self.write("docs/untracked-secret.txt", "Never include untracked files.\n")
        actual_git = builder.git
        def reordered(root, *arguments):
            result = actual_git(root, *arguments)
            if arguments[0] == "ls-tree":
                return b"\0".join(reversed(result.rstrip(b"\0").split(b"\0"))) + b"\0"
            return result
        with mock.patch.object(builder, "git", side_effect=reordered):
            second, _ = self.build()
        self.assertEqual(expected, second.read_bytes())
        with zipfile.ZipFile(second) as archive:
            names = archive.namelist()
            self.assertEqual(names, sorted(names))
            self.assertFalse(any("private" in name or "untracked" in name or "evidence" in name or
                                 "unrelated" in name for name in names))

    def test_manifest_checksums_commit_time_and_executable_modes(self):
        path, manifest = self.build()
        self.assertEqual(manifest["commit"], self.git("rev-parse", "HEAD").decode().strip())
        self.assertEqual(manifest["tree"], self.git("rev-parse", "HEAD^{tree}").decode().strip())
        self.assertFalse(manifest["physical_qualification"])
        prefix = "DiskTest-0.8.2-python/"
        with zipfile.ZipFile(path) as archive:
            stored = json.loads(archive.read(prefix + "RELEASE_MANIFEST.json"))
            self.assertEqual(stored, manifest)
            records = {item["path"]: item for item in stored["files"]}
            for name, record in records.items():
                data = archive.read(prefix + name)
                self.assertEqual(len(data), record["bytes"])
                self.assertEqual(hashlib.sha256(data).hexdigest(), record["sha256"])
                self.assertEqual(archive.getinfo(prefix + name).external_attr >> 16, int(record["mode"], 8))
            self.assertEqual(records["disktest.py"]["mode"], "100755")
            self.assertEqual(manifest["runtime_sha256"], records["disktest.py"]["sha256"])
            sums = dict(line.split("  ", 1)[::-1] for line in archive.read(prefix + "SHA256SUMS").decode().splitlines())
            self.assertEqual(set(sums), set(records) | {"RELEASE_MANIFEST.json"})
            for name, value in sums.items():
                self.assertEqual(value, hashlib.sha256(archive.read(prefix + name)).hexdigest())
            moment = datetime.datetime.fromtimestamp(int(self.git("show", "-s", "--format=%ct", "HEAD")),
                                                     datetime.timezone.utc)
            expected_time = (moment.year, moment.month, moment.day, moment.hour, moment.minute, moment.second // 2 * 2)
            self.assertEqual({entry.date_time for entry in archive.infolist()}, {expected_time})
            self.assertTrue(all(entry.compress_type == zipfile.ZIP_DEFLATED for entry in archive.infolist()))
        self.assertEqual((self.output / "SHA256SUMS").read_text(),
                         hashlib.sha256(path.read_bytes()).hexdigest() + "  " + path.name + "\n")

    def test_public_todo_links_survive_archive_extraction(self):
        self.write("README.md", "# Synthetic release\n[Completion TODO](TODO.md)\n")
        self.write("docs/WORK_0.9.0.md", "[Completion TODO](../TODO.md)\n")
        self.write("TODO.md", "# Completion TODO\n[Guide](docs/guide.md)\n")
        self.commit()
        path, manifest = self.build()
        extracted = Path(self.temporary.name) / "extracted"
        with zipfile.ZipFile(path) as archive:
            archive.extractall(extracted)
        root = extracted / "DiskTest-0.8.2-python"
        self.assertEqual((root / "TODO.md").read_text(), (self.root / "TODO.md").read_text())
        self.assertTrue((root / "docs" / ".." / "TODO.md").is_file())
        self.assertTrue((root / "docs/guide.md").is_file())
        record = next(item for item in manifest["files"] if item["path"] == "TODO.md")
        self.assertEqual(record["sha256"], hashlib.sha256((root / "TODO.md").read_bytes()).hexdigest())

    def test_dirty_unstaged_and_staged_changes_are_rejected(self):
        self.write("README.md", "Uncommitted changes.\n")
        with self.assertRaisesRegex(builder.PackageError, "uncommitted"):
            self.build()
        self.git("add", "README.md")
        with self.assertRaisesRegex(builder.PackageError, "uncommitted"):
            self.build()
        self.assertFalse(self.output.exists())

    def test_symlink_is_rejected_even_outside_payload_allowlist(self):
        os.symlink("README.md", str(self.root / "unrelated-link"))
        self.commit()
        with self.assertRaisesRegex(builder.PackageError, "links and submodules"):
            self.build()

    def test_submodule_mode_is_rejected(self):
        commit = self.git("rev-parse", "HEAD").decode().strip()
        self.git("update-index", "--add", "--cacheinfo", "160000," + commit + ",docs/submodule")
        self.git("commit", "-qm", "Synthetic gitlink")
        (self.root / "docs/submodule").mkdir()
        with self.assertRaisesRegex(builder.PackageError, "links and submodules"):
            self.build()

    def test_invalid_or_executable_version_is_rejected_without_execution(self):
        for version in ('"0.08.2"', '"0.8"', '"0.8.2-01"', '"0.8.2-rc..1"',
                        '__import__("builtins").print("DO NOT EXECUTE")'):
            with self.subTest(version=version):
                self.write("disktest.py", "VERSION = " + version + "\n")
                self.commit()
                with self.assertRaises(builder.PackageError):
                    self.build(expected_version=None)

    def test_expected_release_version_must_match(self):
        with self.assertRaisesRegex(builder.PackageError, "Expected version 0.8.3"):
            self.build(expected_version="0.8.3")

    def test_output_cannot_overwrite_tracked_file(self):
        self.write("SHA256SUMS", "Historical committed file.\n")
        self.commit()
        with self.assertRaisesRegex(builder.PackageError, "replace a tracked file"):
            builder.build_release(self.root, self.root)


if __name__ == "__main__":
    unittest.main()
