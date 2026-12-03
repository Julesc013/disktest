"""Historical artifacts preserve authentic bytes without importing old extras."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
import zipfile


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import build_historical as historical


class HistoricalCatalogTests(unittest.TestCase):
    def test_only_reviewed_versions_are_publishable(self):
        self.assertEqual(tuple(historical.RECOVERED),
                         ("0.1.0", "0.2.0", "0.3.0", "0.4.0", "0.5.0", "0.5.1", "0.7.1", "0.8.0", "0.8.1"))
        self.assertEqual(historical.RECOVERED["0.1.0"]["path"], "drivecheck.py")
        for version in historical.MISSING_ORIGINALS + ("0.8.2", "0.8.3", "../0.8.1", "HEAD"):
            with self.subTest(version=version), self.assertRaises(historical.ArchiveError):
                historical.archived_metadata(version)
        for row in historical.RECOVERED.values():
            self.assertRegex(row["commit"], r"^[0-9a-f]{40}$")
            self.assertRegex(row["blob"], r"^[0-9a-f]{40}$")
            self.assertRegex(row["sha256"], r"^[0-9a-f]{64}$")
            self.assertGreater(row["bytes"], 0)


class HistoricalPackagingTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(prefix="disktest-history-test-")
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name) / "repo"
        self.root.mkdir()
        self.git("init", "-q")
        self.git("config", "user.name", "Synthetic Archive Test")
        self.git("config", "user.email", "archive-test@example.invalid")
        self.source = b'#!/usr/bin/env python3\nVERSION = "0.1.0"\nraise RuntimeError("Never execute historical runtime during packaging")\n'
        self.runtime = self.root / "drivecheck.py"
        self.runtime.write_bytes(self.source)
        self.runtime.chmod(0o755)
        (self.root / "README.md").write_text("SYNTHETIC PRIVATE OLD README MUST NOT BE PACKAGED\n")
        (self.root / "old-evidence.json").write_text('{"private_synthetic_fixture": true}\n')
        self.commit()
        self.record = self.current_record()
        patch = mock.patch.dict(historical.RECOVERED, {"0.1.0": self.record}, clear=True)
        patch.start()
        self.addCleanup(patch.stop)
        self.output = Path(self.directory.name) / "output"

    def git(self, *arguments):
        result = subprocess.run(["git", "-C", str(self.root)] + list(arguments),
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                env=dict(os.environ, GIT_AUTHOR_DATE="2001-02-03T04:05:06Z",
                                         GIT_COMMITTER_DATE="2001-02-03T04:05:06Z"))
        if result.returncode:
            raise RuntimeError(result.stderr.decode())
        return result.stdout.decode().strip()

    def commit(self):
        self.git("add", ".")
        self.git("commit", "-qm", "Synthetic archive test fixture")

    def current_record(self):
        source = self.runtime.read_bytes()
        return {"commit": self.git("rev-parse", "HEAD"), "path": "drivecheck.py",
                "blob": self.git("rev-parse", "HEAD:drivecheck.py"),
                "bytes": len(source), "sha256": historical.digest(source)}

    def test_archive_contains_only_exact_runtime_and_new_archival_metadata(self):
        path, provenance = historical.build_historical(self.root, "0.1.0", self.output)
        prefix = "DiskTest-0.1.0-python-archive/"
        with zipfile.ZipFile(path) as archive:
            self.assertEqual(set(archive.namelist()),
                             {prefix + name for name in ("drivecheck.py", "ARCHIVE_README.md", "PROVENANCE.json", "SHA256SUMS")})
            self.assertEqual(archive.read(prefix + "drivecheck.py"), self.source)
            self.assertEqual(archive.getinfo(prefix + "drivecheck.py").external_attr >> 16, 0o100755)
            self.assertNotIn(b"PRIVATE OLD README", path.read_bytes())
            internal = json.loads(archive.read(prefix + "PROVENANCE.json"))
            self.assertFalse(internal["runtime_bytes_modified"])
            self.assertFalse(internal["original_distribution_zip"])
            self.assertFalse(internal["current_regression_validation"])
            self.assertFalse(internal["physical_qualification"])
            self.assertIsNone(internal["original_publication_date"])
            self.assertIn("Superseded", archive.read(prefix + "ARCHIVE_README.md").decode())
            for row in archive.read(prefix + "SHA256SUMS").decode().splitlines():
                digest, name = row.split("  ", 1)
                self.assertEqual(digest, historical.digest(archive.read(prefix + name)))
        self.assertEqual(provenance["archive_sha256"], historical.digest(path.read_bytes()))
        self.assertEqual(provenance["archive_bytes"], path.stat().st_size)
        for row in (self.output / "SHA256SUMS").read_text().splitlines():
            digest, name = row.split("  ", 1)
            self.assertEqual(digest, historical.digest((self.output / name).read_bytes()))
        self.assertEqual(len((self.output / "SHA256SUMS").read_text().splitlines()), 2)

    def test_build_is_reproducible_and_ignores_current_worktree_runtime(self):
        first, record1 = historical.build_historical(self.root, "0.1.0", self.output)
        self.runtime.write_text('VERSION = "9.9.9"\n# Uncommitted mutable contents\n')
        second, record2 = historical.build_historical(self.root, "0.1.0", self.output / "second")
        self.assertEqual(first.read_bytes(), second.read_bytes())
        self.assertEqual(record1, record2)

    def test_wrong_reviewed_hash_length_blob_or_commit_is_rejected(self):
        alternatives = {"sha256": "0" * 64, "bytes": 1, "blob": "0" * 40, "commit": "HEAD"}
        for key, value in alternatives.items():
            original = self.record[key]
            self.record[key] = value
            with self.subTest(field=key), self.assertRaises(historical.ArchiveError):
                historical.build_historical(self.root, "0.1.0", self.output)
            self.record[key] = original
        self.assertFalse(self.output.exists())

    def test_valid_hash_cannot_hide_wrong_declared_version(self):
        self.runtime.write_bytes(self.source.replace(b'"0.1.0"', b'"0.2.0"'))
        self.commit()
        self.record.update(self.current_record())
        with self.assertRaisesRegex(historical.ArchiveError, "VERSION"):
            historical.build_historical(self.root, "0.1.0", self.output)

    def test_nonexecutable_and_unallowlisted_runtime_paths_are_rejected(self):
        self.runtime.chmod(0o644)
        self.commit()
        self.record.update(self.current_record())
        with self.assertRaisesRegex(historical.ArchiveError, "mode"):
            historical.build_historical(self.root, "0.1.0", self.output)
        self.record["path"] = "../private.py"
        with self.assertRaisesRegex(historical.ArchiveError, "allowlisted"):
            historical.build_historical(self.root, "0.1.0", self.output)

    def test_conflicting_existing_artifact_is_never_overwritten(self):
        self.output.mkdir()
        path = self.output / historical.archive_name("0.1.0")
        path.write_bytes(b"An existing unrelated artifact")
        with self.assertRaisesRegex(historical.ArchiveError, "replace an existing"):
            historical.build_historical(self.root, "0.1.0", self.output)
        self.assertEqual(path.read_bytes(), b"An existing unrelated artifact")
        self.assertFalse((self.output / "ARCHIVE_PROVENANCE.json").exists())

    def test_identical_existing_outputs_are_idempotent(self):
        first, expected = historical.build_historical(self.root, "0.1.0", self.output)
        second, actual = historical.build_historical(self.root, "0.1.0", self.output)
        self.assertEqual(first, second)
        self.assertEqual(expected, actual)

    def test_output_cannot_replace_tracked_file(self):
        target = self.root / historical.archive_name("0.1.0")
        target.write_text("Tracked output sentinel\n")
        self.commit()
        with self.assertRaisesRegex(historical.ArchiveError, "tracked file"):
            historical.build_historical(self.root, "0.1.0", self.root)
        self.assertEqual(target.read_text(), "Tracked output sentinel\n")


if __name__ == "__main__":
    unittest.main()
