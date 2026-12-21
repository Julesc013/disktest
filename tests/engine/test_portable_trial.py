"""A30/A31. A portable trial cannot reach back to the source directory."""
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase
from zipfile import ZipFile

from .measure_orders import check


class PortableTrial(TestCase):
    def test_zip_resources_and_helper_run_without_any_extracted_checkout(self):
        self.exercise(())

    def test_legacy_zip_loader_can_leave_package_unset_during_import(self):
        # Earlier zipimport implementations set package metadata after
        # executing the module. Keep the real relocated name and loader.
        for member in ("bench.py", "supervision.py"):
            with self.subTest(member=member):
                self.exercise((member,))

    def exercise(self, unset):
        root = Path(__file__).resolve().parents[1]
        with TemporaryDirectory() as folder:
            path = Path(folder, "portable.pyz")
            with ZipFile(path, "w") as bundle:
                members = list(root.glob("*.py"))
                members += [root/"checks"/name for name in
                            ("__init__.py", "bench.py", "trial.json", "sas_trial.py", "rehearse.py")]
                for module in members:
                    before = b"__package__ = None\n" if module.name in unset else b""
                    bundle.writestr("disktest/"+module.relative_to(root).as_posix(), before+module.read_bytes())
                bundle.writestr("__main__.py", 'import runpy\nrunpy.run_module("disktest.checks.rehearse", run_name="__main__")\n')
            for fixture, mode in (("hdd", "verify"), ("hpe-ssd", "read"), ("hpe-ssd", "verify")):
                with self.subTest(fixture=fixture, mode=mode):
                    out = subprocess.run([sys.executable, "-IBS", str(path), "--fixture", fixture,
                                          "--scripted", mode, "--report"], cwd=folder, timeout=20,
                                         env=dict(os.environ, TMPDIR=folder), capture_output=True)
                    self.assertFalse(out.stderr, out.stderr)
                    check(fixture, mode, out.returncode, out.stdout)
                    self.assertEqual(list(Path(folder).iterdir()), [path])
