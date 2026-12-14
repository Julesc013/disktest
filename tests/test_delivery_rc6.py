"""Distribution builds preserve source and avoid copying unrelated evidence."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock
import zipfile

from package_fixtures import ROOT, make_package, commit_package

sys.path.insert(0, str(ROOT / "tools"))
from build_formats import build_formats
from build_release import PackageError


class DeliveryRC6Tests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="disktest-delivery-rc6-")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)

    def test_every_format_refuses_tracked_destination_before_any_output(self):
        names = ("DiskTest-0.9.0-rc.3-python.zip", "DiskTest-0.9.0-rc.3.pyz",
                 "disktest-0.9.0rc3-py3-none-any.whl", "disktest-0.9.0rc3.tar.gz",
                 "DELIVERY_MANIFEST.json", "SHA256SUMS")
        for index, name in enumerate(names):
            with self.subTest(output=name):
                source = make_package(self.root / str(index))
                output = source / "docs" / "owned output"
                output.mkdir(parents=True)
                original = b"existing tracked document: preserve exactly\n"
                (output / name).write_bytes(original)
                commit_package(source)
                with self.assertRaisesRegex(PackageError, "replace a tracked file"):
                    build_formats(source, output)
                self.assertEqual(sorted(path.name for path in output.iterdir()), [name])
                self.assertEqual((output / name).read_bytes(), original)

    def test_runtime_formats_skip_evidence_reads_and_source_retains_exact_evidence(self):
        source = make_package(self.root / "source")
        evidence = source / "docs" / "retained-transcript.txt"
        evidence.parent.mkdir()
        evidence_bytes = (b"Recorded synthetic transcript, retained without alteration.\n" * 32768)
        evidence.write_bytes(evidence_bytes)
        commit_package(source)
        read_names = []
        original_read = zipfile.ZipFile.read

        def observed_read(archive, name, *args, **kwargs):
            read_names.append(name)
            return original_read(archive, name, *args, **kwargs)

        with mock.patch.object(zipfile.ZipFile, "read", observed_read):
            result = build_formats(source, self.root / "formats")
        prefix = "DiskTest-0.9.0-rc.3-python/"
        self.assertTrue(read_names)
        self.assertFalse(any(name.startswith(prefix + "docs/") for name in read_names))
        self.assertFalse(any(name.startswith(prefix + "tests/") for name in read_names))
        self.assertTrue(all(name.startswith(prefix + "source/disktest/") or
                            name[len(prefix):] in {"run.py", "tools/build/disktest_build.py", "pyproject.toml", "README.md"}
                            for name in read_names))
        with zipfile.ZipFile(self.root / "formats" / result["formats"]["source"]) as archive:
            self.assertEqual(archive.read(prefix + "docs/retained-transcript.txt"), evidence_bytes)
            manifest = json.loads(archive.read(prefix + "RELEASE_MANIFEST.json"))
            entry = next(row for row in manifest["files"] if row["path"] == "docs/retained-transcript.txt")
            self.assertEqual(entry["sha256"], hashlib.sha256(evidence_bytes).hexdigest())
        with zipfile.ZipFile(self.root / "formats" / result["formats"]["pyz"]) as archive:
            self.assertIn("disktest/engine.py", archive.namelist())
            self.assertFalse(any(name.startswith("docs/") for name in archive.namelist()))


if __name__ == "__main__":
    unittest.main()
