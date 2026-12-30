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
            self.assertEqual(len(files), 2)
            for product in files:
                self.assertEqual(product.read_bytes(), (cwd / "second" / product.name).read_bytes())
                if product.suffix == ".zip":
                    with zipfile.ZipFile(product) as archive:
                        archive.extractall(cwd)
                    product = cwd / "run.py"
                result = subprocess.run([sys.executable, "-IBS", product, "--version"],
                                        cwd=cwd, env={}, capture_output=True, text=True, check=True)
                self.assertEqual(result.stdout.strip(), "DiskTest 0.9.0-rc.24")
