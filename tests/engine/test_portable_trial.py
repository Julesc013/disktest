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
        for member in ("defaults.py", "supervision.py"):
            with self.subTest(member=member):
                self.exercise((member,))

    def exercise(self, unset):
        root = Path(__file__).resolve().parents[2]/"source"/"disktest"
        with TemporaryDirectory() as folder:
            path = Path(folder, "portable.pyz")
            with ZipFile(path, "w") as bundle:
                members = [path for path in root.rglob("*") if path.suffix in (".py", ".json")]
                for module in members:
                    before = b"__package__ = None\n" if module.name in unset else b""
                    bundle.writestr("disktest/"+module.relative_to(root).as_posix(), before+module.read_bytes())
                bundle.writestr("__main__.py", 'import runpy\nrunpy.run_module("disktest.simulation.rehearse", run_name="__main__")\n')
            for fixture, mode in (("hdd", "verify"), ("hpe-ssd", "read"), ("hpe-ssd", "verify")):
                with self.subTest(fixture=fixture, mode=mode):
                    out = subprocess.run([sys.executable, "-IBS", str(path), "--fixture", fixture,
                                          "--scripted", mode, "--report"], cwd=folder, timeout=20,
                                         env=dict(os.environ, TMPDIR=folder), capture_output=True)
                    self.assertFalse(out.stderr, out.stderr)
                    check(fixture, mode, out.returncode, out.stdout)
                    self.assertEqual(list(Path(folder).iterdir()), [path])


class RunningUpgrade(TestCase):
    """A23/A30/A31. A delayed worker must still speak the parent's protocol."""

    def test_replacing_the_tree_after_import_cannot_replace_the_next_worker(self):
        import shutil
        root = Path(__file__).resolve().parents[2]/"source"/"disktest"
        with TemporaryDirectory() as folder:
            target = Path(folder)/"disktest"
            shutil.copytree(root,target,ignore=shutil.ignore_patterns("__pycache__"))
            program = """
import os, sys
from pathlib import Path
sys.path.insert(0,os.getcwd())
from disktest.simulation.rehearse import exercise
from disktest import supervision
if sys.argv[1] == 'replace':
    source = Path(supervision.__file__)
    source.rename(source.with_suffix('.previous'))
    source.write_text('raise SystemExit(2)\\n')
raise SystemExit(exercise('verify'))
"""
            for action in ("intact","replace"):
                with self.subTest(action=action):
                    out = subprocess.run([sys.executable,"-IBS","-c",program,action],
                        cwd=folder,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                        env=dict(os.environ,HOME=folder,XDG_STATE_HOME=folder,XDG_CONFIG_HOME=folder),
                        timeout=30)
                    self.assertEqual(out.returncode,0,out.stderr[-500:])
                    self.assertIn(b"Result                PASS",out.stdout)

    def test_unavailable_memory_file_uses_the_same_private_program(self):
        from contextlib import ExitStack
        import fcntl
        from unittest.mock import patch
        from disktest import supervision
        with ExitStack() as stack, patch.object(os,"memfd_create",create=True,side_effect=OSError("unsupported")):
            fd = supervision._helper(stack)
            self.assertEqual(os.fstat(fd).st_nlink,0)
            self.assertEqual(fcntl.fcntl(fd,fcntl.F_GETFL) & os.O_ACCMODE,os.O_RDONLY)
            self.assertEqual(os.pread(fd,len(supervision._HELPER)+1,0),supervision._HELPER)
        with self.assertRaises(OSError):
            os.fstat(fd)
