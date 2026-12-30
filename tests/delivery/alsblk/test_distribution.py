"""Rebuild exact independent assets and exercise their extracted installer."""
import copy
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
import zipfile

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools"))
import build_companion as builder
from build_release import public_path
import qualify_companion as qualifier


class CompanionDistributionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="companion-distribution-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "repo"
        self.root.mkdir()
        for family in ("releases/alsblk", "source/alsblk", "docs/alsblk"):
            shutil.copytree(ROOT / family, self.root / family)
        for name in ("install.py", "docs/INSTALLATION.md"):
            target = self.root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / name, target)
        self.git("init", "-q")
        self.git("add", ".")
        self.git("-c", "user.name=Synthetic fixture", "-c", "user.email=fixture@example.invalid", "commit", "-qm", "Exact synthetic distribution source")

    def git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.root)] + list(args), stderr=subprocess.PIPE).decode().strip()

    def test_repeated_builds_preserve_original_and_reproduce_support_bytes(self):
        one, two = Path(self.temp.name) / "one", Path(self.temp.name) / "two"
        first, files = builder.build(self.root, one)
        second, again = builder.build(self.root, two)
        self.assertEqual(first, second)
        self.assertEqual(files, again)
        self.assertEqual(files[builder.ARCHIVE], (ROOT / "releases/alsblk/2.0.0" / builder.ARCHIVE).read_bytes())
        self.assertEqual(first["runtime_version"], "2.0")
        self.assertFalse(first["make_latest"])
        with zipfile.ZipFile(io.BytesIO(files[builder.SUPPORT_ARCHIVE])) as archive:
            names = archive.namelist()
            self.assertFalse(any(name.endswith("/run.py") for name in names))
            self.assertFalse(any("/original/" in name for name in names))
            self.assertIn("Adaptive-LSBLK-2.0.0-installer/install.py", names)
            self.assertEqual(archive.read("Adaptive-LSBLK-2.0.0-installer/releases/alsblk/2.0.0/" + builder.ARCHIVE), files[builder.ARCHIVE])

    def test_disktest_source_keeps_the_two_products_independent(self):
        for family in ("source", "releases", "docs", "tests", "tests/delivery",
                       "tests/fixtures", "tests/integration", "tools/measure"):
            members = [p for p in (ROOT / family / "alsblk").rglob("*") if p.is_file()]
            self.assertTrue(members, family)
            for item in members:
                self.assertFalse(public_path(item.relative_to(ROOT).as_posix()), item)
        self.assertTrue(public_path("tests/test_install_090.py"))
        self.assertTrue(public_path("tools/verify_companion.py"))

    def test_extracted_support_installs_only_the_companion(self):
        output = Path(self.temp.name) / "assets"
        _, files = builder.build(self.root, output)
        extracted = Path(self.temp.name) / "extracted"
        with zipfile.ZipFile(io.BytesIO(files[builder.SUPPORT_ARCHIVE])) as archive:
            archive.extractall(extracted)
        package = extracted / "Adaptive-LSBLK-2.0.0-installer"
        destination = Path(self.temp.name) / "installed companion ü"
        result = subprocess.run([sys.executable, "-I", "-S", str(package / "install.py"), "--product", "lsblk-auto",
                                 "--prefix", str(destination), "--apply", "--json"], capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["products"], ["lsblk-auto"])
        self.assertTrue((destination / "bin/lsblk-auto").exists())
        self.assertFalse((destination / "bin/disktest").exists())
        self.assertFalse((destination / "share/disktools/disktest.json").exists())

    def test_changed_frozen_archive_or_uncommitted_installer_cannot_build(self):
        path = self.root / "install.py"
        path.write_bytes(path.read_bytes() + b"\n# uncommitted edit\n")
        with self.assertRaisesRegex(builder.PackageError, "uncommitted"):
            builder.build(self.root, Path(self.temp.name) / "assets")
        self.git("checkout", "--", "install.py")
        runtime = self.root / "releases/alsblk/2.0.0" / builder.ARCHIVE
        runtime.write_bytes(runtime.read_bytes() + b"\n# changed renderer\n")
        self.git("add", ".")
        self.git("-c", "user.name=Synthetic fixture", "-c", "user.email=fixture@example.invalid", "commit", "-qm", "Deliberately invalid frozen source")
        with self.assertRaisesRegex(ValueError, "archive changed"):
            builder.build(self.root, Path(self.temp.name) / "assets")

    def test_qualification_rejects_missing_method_skip_changed_source_or_wrong_product(self):
        class Positive(unittest.TestCase):
            def test_witness(self):
                pass
        tests = unittest.TestSuite([Positive("test_witness")])
        name = next(qualifier.method_ids(tests))
        record = {"schema": 1, "report_type": "adaptive-lsblk-distribution-qualification", "status": "passed",
                  "product": "adaptive-lsblk", "package_version": "2.0.0", "runtime_version": "2.0", "commit": "a" * 40,
                  "source_unchanged": True, "source_hashes": {"install.py": "b" * 64},
                  "failure_entries": 0, "error_entries": 0, "skips": [], "test_methods_run": 1,
                  "test_outcomes": [{"test_id": name, "status": "passed"}]}
        with mock.patch.object(qualifier, "suite", return_value=tests), mock.patch.object(qualifier, "inputs", return_value=record["source_hashes"]):
            self.assertTrue(qualifier.validate(record, self.root, "a" * 40))
            for change in ({"source_hashes": {}}, {"test_outcomes": []}, {"skips": ["unverified"]},
                           {"product": "disktest"}, {"commit": "c" * 40}, {"runtime_version": "2.0.0"}):
                with self.subTest(change=change), self.assertRaises(ValueError):
                    qualifier.validate(dict(record, **change), self.root, "a" * 40)


if __name__ == "__main__":
    unittest.main()
