"""A24/A30. Exercise the actual staged launcher, no external prefix or user history."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase

ROOT = Path(__file__).resolve().parents[2]


class InstallerClosure(TestCase):
    def test_missing_launcher_dependency_is_named_and_never_activated(self):
        with TemporaryDirectory() as d:
            work = Path(d)
            source, dest = work/"stage", work/"install"
            (source/"tools").mkdir(parents=True)
            for name in ("install.py","run.py","tools/disktest_launcher.py"):
                shutil.copyfile(ROOT/name,source/name)
            shutil.copytree(ROOT/"source/disktest",source/"source/disktest")
            command = [sys.executable,"-IBS",source/"install.py","install","--source",source,
                       "--prefix",dest,"--product","disktest","--apply","--json"]
            def install():
                return subprocess.run(command,cwd=d,env={"HOME":d,"PATH":os.defpath},
                                      capture_output=True,timeout=60)
            missing = install()
            self.assertNotEqual(missing.returncode,0)
            self.assertFalse((dest/"bin/disktest").exists())
            shutil.copyfile(ROOT/"tools/inventory_custody.py",source/"tools/inventory_custody.py")
            complete = install()
            self.assertEqual(complete.returncode,0,complete.stderr)
            self.assertTrue((dest/"bin/disktest").is_file())
            self.assertIn(b"inventory custody module is missing",missing.stderr)

    def test_setup_distinguishes_personal_copies_from_workshop_launchers(self):
        with TemporaryDirectory() as d:
            dest = Path(d)/"personal"
            result = subprocess.run([sys.executable,"-IBS",ROOT/"install.py","setup",
                                     "--prefix",dest,"--source",ROOT,"--scope","user","--apply"],
                                    cwd=d,env={"HOME":d,"PATH":os.defpath},capture_output=True,timeout=60)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertIn(b"--demo",result.stdout)
            self.assertIn(b"--workshop",result.stdout)
            self.assertIn(b"/bin/disktest status",result.stdout)
            self.assertNotIn(b"sudo ",result.stdout)
