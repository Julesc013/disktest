"""Exercise built files alone, with no installation and no inherited Python path."""
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
import zipfile


class OfflinePackage(unittest.TestCase):
    def test_distributions(self):
        root = Path(__file__).resolve().parents[2]
        with TemporaryDirectory() as t:
            cwd = Path(t) / "no installed package Ω"
            cwd.mkdir()
            for name in ("first", "second"):
                subprocess.run([sys.executable, "-IBS", str(root / "tools/direct_archive.py"), name],
                               cwd=cwd, check=True, env={})
            files = list((cwd / "first").iterdir())
            self.assertEqual(len(files), 3)
            for product in files:
                self.assertEqual(product.read_bytes(), (cwd / "second" / product.name).read_bytes())
                if product.name.endswith("-source.zip"):
                    with zipfile.ZipFile(product) as archive:
                        archive.extractall(cwd)
                    product = cwd / "run.py"
                result = subprocess.run([sys.executable, "-IBS", product, "--version"],
                                        cwd=cwd, env={}, capture_output=True, text=True, check=True)
                expected = "DiskTest setup 1.0.0" if product.name.endswith("-setup.zip") else "DiskTest 0.9.0-rc.26"
                self.assertEqual(result.stdout.strip(), expected)

    def test_download_replay_rejects_a_changed_copy_before_import(self):
        root = Path(__file__).resolve().parents[2]
        with TemporaryDirectory() as tmp:
            directory = Path(tmp)
            subprocess.run([sys.executable, "-IBS", root / "tools/direct_archive.py", directory],
                           check=True, env={}, timeout=10)
            for file in directory.iterdir():
                with self.subTest(name=file.name):
                    file.write_bytes(file.read_bytes() + b"changed")
                    result = subprocess.run(
                        [sys.executable, "-IBS", root / "tests/engine/fixtures/packed_suite.py", file],
                        cwd=directory, env={}, capture_output=True, text=True, timeout=10)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn("Download differs", result.stderr)
                    self.assertNotIn("Ran ", result.stderr)
