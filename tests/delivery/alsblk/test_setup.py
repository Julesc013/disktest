"""Offline release and ordinary-user lifecycle tests using only disposable files."""
import contextlib
import importlib.util
import io
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location("alsblk_build", ROOT / "tools/alsblk/build.py")
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)


class StandalonePackage(unittest.TestCase):
    def setUp(self):
        if os.geteuid() == 0:
            self.fail("run user-scope setup checks as an ordinary user")
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.package = self.root / "install ü"
        self.dest = self.root / "assets"
        self.home = self.root / "test home"
        self.home.mkdir()
        self.command = self.home / ".local/bin/alsblk"
        self.env = dict(HOME=str(self.home), LC_ALL="C.UTF-8", PATH=os.environ["PATH"])
        self.asset = self.dest / "alsblk.py"
        self.version, _ = builder.payloads()
        with contextlib.redirect_stdout(io.StringIO()):
            builder.build(self.dest, tag="alsblk-v" + self.version)
        self.archive = next(self.dest.glob("*.zip"))
        with zipfile.ZipFile(self.archive) as z:
            self.assertEqual(z.namelist(), ["alsblk.py", "setup.sh"])
            self.assertEqual(z.read("alsblk.py"), self.asset.read_bytes())
            self.assertTrue(all(i.external_attr >> 16 == 0o100755 for i in z.infolist()))
            z.extractall(self.package)

    def setup_run(self, *args, ok=True, shell="/bin/sh"):
        run = subprocess.run([shell, str(self.package / "setup.sh"), *args],
                             cwd=self.root, env=self.env, capture_output=True, timeout=10)
        self.assertEqual(run.returncode == 0, ok, (args, run.stderr, run.stdout))

    def test_reproducible_and_strict_inputs(self):
        other = self.root / "two"
        with contextlib.redirect_stdout(io.StringIO()):
            builder.build(other)
            builder.build(other, check=True)
            self.assertEqual(self.archive.read_bytes(), (other / self.archive.name).read_bytes())
            with self.assertRaises(ValueError):
                builder.build(other)
            with self.assertRaises(ValueError):
                builder.build(other, check=True, tag="v2.1.0")
            (other / "alsblk.py").write_bytes(b"tampered")
            with self.assertRaises(ValueError):
                builder.build(other, check=True)
        source = self.root / "source"
        shutil.copytree(builder.SOURCE, source)
        (source / "alsblk.py").unlink()
        (source / "alsblk.py").symlink_to(self.asset)
        with self.assertRaises(ValueError):
            builder.payloads(source)

    def test_install_run_and_remove(self):
        self.setup_run("install")
        before = self.command.resolve()
        self.setup_run("install", "--user", shell="/bin/bash")
        self.assertEqual(before, self.command.resolve())
        self.assertEqual(self.command.read_bytes(), self.asset.read_bytes())
        result = subprocess.check_output([str(self.command), "--auto-version"], env=self.env)
        self.assertEqual(result.decode().splitlines(), ["alsblk " + self.version, str(before)])
        self.assertNotIn("lsblk", os.listdir(self.command.parent))
        self.assertFalse((self.home / ".bashrc").exists())
        self.setup_run("uninstall")
        self.setup_run("uninstall", "--user")
        self.assertFalse(self.command.is_symlink())
        self.assertFalse(before.exists())

    def test_unowned_and_changed_files_survive(self):
        self.command.parent.mkdir(parents=True)
        self.command.write_text("manual")
        self.setup_run("install", ok=False)
        self.setup_run("uninstall", ok=False)
        self.assertEqual(self.command.read_text(), "manual")
        self.command.unlink()
        self.command.symlink_to(self.asset)
        self.setup_run("install", ok=False)
        self.setup_run("uninstall", ok=False)
        self.assertEqual(self.command.resolve(), self.asset)
        self.command.unlink()
        self.setup_run("install")
        self.command.write_text("operator edit")
        self.setup_run("uninstall", ok=False)
        self.setup_run("install", ok=False)
        self.assertEqual(self.command.read_text(), "operator edit")

    def test_payload_check_and_scope_errors(self):
        self.setup_run("install", "--unknown", ok=False)
        self.setup_run("install", "--system", ok=False)
        (self.package / "alsblk.py").write_text("altered")
        self.setup_run("install", ok=False)
        self.assertFalse(self.command.exists())

    def test_roll_back_user_if_system_step_fails(self):
        # Keep the stub first on the isolated PATH. No privilege is requested.
        stub = self.root / "sudo"
        stub.write_text("#!/bin/sh\nexit 1\n")
        stub.chmod(0o755)
        self.env["PATH"] = str(self.root) + ":" + self.env["PATH"]
        self.setup_run("install", "--both", ok=False)
        self.assertFalse(self.command.is_symlink())
        self.setup_run("install")
        before = self.command.resolve()
        self.setup_run("uninstall", "--both", ok=False)
        self.assertEqual(self.command.resolve(), before)
        self.assertEqual(self.command.read_bytes(), self.asset.read_bytes())

    def test_rollback_upgrade_if_activation_fails(self):
        self.setup_run("install")
        before = self.command.resolve()
        # Exercise a local build which passes staging but fails from the activated path.
        shutil.copyfile(builder.SOURCE / "setup.sh", self.package / "setup.sh")
        (self.package / "alsblk.py").write_text(
            "#!/usr/bin/env python3\nimport sys\n"
            "if sys.argv[0].endswith('/bin/alsblk'): sys.exit(7)\n"
            "print('alsblk 2.2.0')\n")
        self.setup_run("install", ok=False)
        self.assertEqual(self.command.resolve(), before)
        self.assertEqual(self.command.read_bytes(), self.asset.read_bytes())
        self.assertEqual(list(before.parent.iterdir()), [before])
