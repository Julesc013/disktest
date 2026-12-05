"""Independent package membership, Git framing and interrupted-write witnesses."""
import hashlib
import io
from pathlib import Path
import sys
import unittest
from unittest import mock
import zipfile

import test_release_packaging_082 as package_fixture

builder = package_fixture.builder

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import verify_release08 as verifier


class PackageIntegrityRC3Tests(unittest.TestCase):
    setUp = package_fixture.ReleasePackagingTests.setUp
    git = package_fixture.ReleasePackagingTests.git
    write = package_fixture.ReleasePackagingTests.write
    commit = package_fixture.ReleasePackagingTests.commit
    build = package_fixture.ReleasePackagingTests.build

    def test_nested_checksum_is_payload_and_missing_or_extra_file_is_rejected(self):
        self.write("docs/receipts/SHA256SUMS", "An ordinary retained receipt.\n")
        self.commit()
        archive, manifest = self.build()
        extracted = self.output / "extracted"
        with zipfile.ZipFile(archive) as package:
            package.extractall(extracted)
        root = extracted / "DiskTest-0.8.2-python"
        def require(value, message):
            self.assertTrue(value, message)
        self.assertIn("docs/receipts/SHA256SUMS", {item["path"] for item in manifest["files"]})
        self.assertRegex(verifier.verify_checksums(root, require), r"^verified [0-9]+ payload files$")
        receipt = root / "docs/receipts/SHA256SUMS"
        receipt.unlink()
        with self.assertRaisesRegex(AssertionError, "Delivered checksum"):
            verifier.verify_checksums(root, require)
        receipt.write_text("An ordinary retained receipt.\n")
        (root / "docs/receipts/extra").write_text("unlisted")
        with self.assertRaisesRegex(AssertionError, "every delivered payload"):
            verifier.verify_checksums(root, require)

    def test_batch_reader_is_one_process_for_many_members_and_keeps_exact_bytes(self):
        for index in range(100):
            self.write("docs/many/%03d.txt" % index, "Item %d\n" % index)
        self.commit()
        actual = builder.subprocess.Popen
        calls = []
        def observed(argv, **kwargs):
            calls.append(list(argv))
            return actual(argv, **kwargs)
        with mock.patch.object(builder.subprocess, "Popen", side_effect=observed):
            archive, manifest = self.build()
        batches = [item for item in calls if item[-2:] == ["cat-file", "--batch"]]
        self.assertEqual(len(batches), 1)
        self.assertFalse(any("blob" in item for item in calls))
        with zipfile.ZipFile(archive) as package:
            for index in range(100):
                self.assertEqual(package.read("DiskTest-0.8.2-python/docs/many/%03d.txt" % index),
                                 ("Item %d\n" % index).encode())

    def test_failed_sync_preserves_previous_archive_and_removes_temporary(self):
        path, _ = self.build()
        before = path.read_bytes()
        with mock.patch.object(builder.os, "fsync", side_effect=OSError("injected sync failure")):
            with self.assertRaisesRegex(OSError, "injected sync failure"):
                builder.atomic_write(path, b"uncommitted replacement")
        self.assertEqual(path.read_bytes(), before)
        self.assertFalse(list(path.parent.glob(".disktest-package-*")))


class BatchFramingRC3Tests(unittest.TestCase):
    def read(self, response, identifier=None):
        data = b"payload\0with binary\n"
        identifier = identifier or hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()
        process = mock.Mock()
        process.stdin = io.BytesIO()
        process.stdout = io.BytesIO(response)
        process.wait.return_value = 0
        process.poll.return_value = 0
        with mock.patch.object(builder.subprocess, "Popen", return_value=process):
            return builder.read_git_blobs(Path("."), [identifier])

    def test_valid_binary_object_is_independently_verified(self):
        data = b"payload\0with binary\n"
        identifier = hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()
        response = (identifier + " blob %d\n" % len(data)).encode() + data + b"\n"
        self.assertEqual(self.read(response), {identifier: data})

    def test_malformed_missing_oversized_short_wrong_hash_and_trailing_objects_reject(self):
        identifier = "a" * 40
        cases = [b"missing\n", (identifier + " tree 1\nx\n").encode(),
                 (identifier + " blob 67108865\n").encode(),
                 (identifier + " blob 2\nx\n").encode(),
                 (identifier + " blob 1\nx\n").encode()]
        for value in cases:
            with self.subTest(value=value[:80]), self.assertRaises(builder.PackageError):
                self.read(value, identifier)
        data = b"payload\0with binary\n"
        identifier = hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()
        response = (identifier + " blob %d\n" % len(data)).encode() + data + b"\nextra"
        with self.assertRaisesRegex(builder.PackageError, "trailing"):
            self.read(response)


if __name__ == "__main__":
    unittest.main()
