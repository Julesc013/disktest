"""Exact filenames, displayed labels and deterministic source bytes."""
import hashlib
import json
from pathlib import Path
import shutil
import tempfile
import unittest

from package_fixtures import make_package, commit_package
from build_formats import build_formats
from delivery_formats import payload_names, title_and_labels, extract_source


VERSION = "0.9.0-rc.8"


class RC8DeliveryContract(unittest.TestCase):
    def test_label_mapping_is_independent_of_filename_and_extension(self):
        names = payload_names(VERSION)
        title, labels = title_and_labels(VERSION)
        self.assertEqual(title, "DiskTest 0.9.0 RC 8")
        self.assertEqual(names, {
            "installable": "DiskTest-0.9.0-rc.8-python.zip",
            "pyz": "DiskTest-0.9.0-rc.8.pyz",
            "wheel": "disktest-0.9.0rc8-py3-none-any.whl",
            "source_archive": "disktest-0.9.0rc8.tar.zst"})
        roles = dict(zip(names.values(), ("installable", "portable", "wheel", "source")))
        roles.update({"DELIVERY_MANIFEST.json": "manifest", "SHA256SUMS": "checksums", "VALIDATION.json": "validation"})
        self.assertEqual(labels, {name: title + " (" + role + ")" for name, role in roles.items()})
        self.assertEqual(payload_names("0.9.0-rc.7")["sdist"], "disktest-0.9.0rc7.tar.gz")

    @unittest.skipUnless(shutil.which("zstd"), "Source archive encoder not locally installed")
    def test_zstandard_source_build_is_reproducible_and_rebuildable(self):
        import importlib.util
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = make_package(root / "source")
            (source / "source/disktest/version.py").write_text('VERSION = "0.9.0-rc.8"\n')
            commit_package(source)
            first, second = root / "first", root / "second"
            manifest = build_formats(source, first)
            self.assertEqual(manifest["schema"], 2)
            self.assertEqual(manifest, build_formats(source, second))
            expected = set(payload_names(VERSION).values()) | {"DELIVERY_MANIFEST.json", "SHA256SUMS"}
            self.assertEqual({x.name for x in first.iterdir()}, expected)
            self.assertEqual({x.name: x.read_bytes() for x in first.iterdir()},
                             {x.name: x.read_bytes() for x in second.iterdir()})
            for line in (first / "SHA256SUMS").read_text().splitlines():
                checksum, name = line.split("  ", 1)
                self.assertEqual(checksum, hashlib.sha256((first / name).read_bytes()).hexdigest())
            project = extract_source(first / payload_names(VERSION)["source_archive"], root / "extracted", VERSION)
            spec = importlib.util.spec_from_file_location("rc8_source_fixture_build", project / "tools/build/disktest_build.py")
            backend = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(backend)
            rebuilt = root / "rebuilt"
            rebuilt.mkdir()
            wheel = backend.build_wheel(str(rebuilt))
            self.assertEqual((rebuilt / wheel).read_bytes(), (first / wheel).read_bytes())


if __name__ == "__main__":
    unittest.main()
