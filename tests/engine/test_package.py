"""Exercise built files alone, with no installation and no inherited Python path."""
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from disktest import VERSION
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
                        self.assertIn("tests/engine/test_inline.py", archive.namelist())
                        self.assertNotIn("tests/engine/test_publication.py", archive.namelist())
                        archive.extractall(cwd)
                    product = cwd / "run.py"
                result = subprocess.run([sys.executable, "-IBS", product, "--version"],
                                        cwd=cwd, env={}, capture_output=True, text=True, check=True)
                expected = "DiskTest setup 2.0.0" if product.name.endswith("-setup.zip") else "DiskTest " + VERSION
                self.assertEqual(result.stdout.strip(), expected)

    def test_download_replay_imports_only_the_selected_copy(self):
        root = Path(__file__).resolve().parents[2]
        probe = """
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from tests.engine.fixtures.packed_suite import verify_download
package = verify_download(Path(sys.argv[2]), Path.cwd())
sys.path.insert(0, str(package))
import disktest
print(Path(disktest.__file__).is_relative_to(package))
"""
        with TemporaryDirectory() as tmp:
            directory = Path(tmp)
            subprocess.run([sys.executable, "-IBS", root / "tools/direct_archive.py", directory],
                           check=True, env={}, timeout=10)
            for file in list(directory.iterdir()):
                with self.subTest(name=file.name), TemporaryDirectory() as cwd:
                    result = subprocess.run([sys.executable, "-IBS", "-c", probe, root, file],
                                            cwd=cwd, env={}, capture_output=True, text=True,
                                            check=True, timeout=10)
                    self.assertEqual(result.stdout.strip(), "True")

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
