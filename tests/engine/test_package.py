"""Exercise built files alone, with no installation and no inherited Python path."""
from pathlib import Path
import contextlib
import hashlib
import io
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
                self.assertEqual(result.stdout.strip(), "DiskTest 0.9.0-rc.25")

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

    def test_publication_cannot_accept_missing_duplicate_or_short_sas_receipts(self):
        root = Path(__file__).resolve().parents[2]
        sys.path.insert(0, str(root / "tools"))
        self.addCleanup(sys.path.pop, 0)
        import direct_publish as delivery
        from publish_historical import PublicationError
        with TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            base = Path(tmp)
            delivery.build(base)
            keys = [hashlib.sha256(p.read_bytes()).hexdigest() + "  /delivery/" + p.name
                    for p in base.iterdir()]
            keys.extend(delivery.WITNESSES)
            keys.extend(["Independent verification passed for sda 512 zero",
                         "Independent verification passed for sdb 4096 read"])
            sas = [f"Verified full SAS order sd{letter} {size * 1048576}"
                   for letter, size in zip("cdefghij", [132] + [128] * 7)]
            delivery.prepare(base / "correct", "\n".join(keys + sas))
            bad = [sas[:-1], sas[:-1] + [sas[1]], sas[:-1] + ["Verified full SAS order sdj 512"]]
            for i, records in enumerate(bad):
                with self.subTest(case=i), self.assertRaises(PublicationError):
                    delivery.prepare(base / f"bad-{i}", "\n".join(keys + records))
