"""Offline release and ordinary-user lifecycle tests using only disposable files."""
import contextlib
import importlib.util
import io
import json
import sys
import warnings
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
import zipfile
from fixture_release import synthetic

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
            self.assertEqual(sorted(z.namelist()), ["README.md", "__main__.py", "alsblk.example.conf",
                                                    "alsblk.py", "manifest.json", "setup.sh"])
            self.assertEqual(z.read("alsblk.py"), self.asset.read_bytes())
            for info in z.infolist():
                mode = 0o100755 if info.filename in ("alsblk.py", "setup.sh") else 0o100644
                self.assertEqual(info.external_attr >> 16, mode)
            z.extractall(self.package)

    def setup_run(self, *args, ok=True, shell="/bin/sh"):
        run = subprocess.run([shell, str(self.package / "setup.sh"), *args],
                             cwd=self.root, env=self.env, capture_output=True, timeout=10)
        self.assertEqual(run.returncode == 0, ok, (args, run.stderr, run.stdout))
        return run

    def archive_run(self, *args, archive=None):
        return subprocess.run([sys.executable, "-IBS", str(archive or self.archive), *args],
                              env=self.env, cwd=self.home, capture_output=True, timeout=10, input=b"")

    def test_shell_forwards_python_options_without_implicit_consent(self):
        for action in ("status", "verify", "install", "upgrade", "repair", "recover", "rollback", "uninstall"):
            self.assertEqual(self.setup_run(action, "--help").stdout,
                             self.archive_run(action, "--help").stdout)
        for options in (("--dry-run",), ("--json",), ("--user", "--dry-run", "--json")):
            preview = self.setup_run("install", *options)
            self.assertIn(b"preview", preview.stdout)
            self.assertFalse(list(self.home.iterdir()))
        self.setup_run("install", "--user", "--apply", "--dry-run", ok=False)
        self.assertFalse(list(self.home.iterdir()))
        self.setup_run("install", "--user")  # Historical shorthand still applies.
        self.assertEqual(json.loads(self.setup_run("verify", "--user", "--json").stdout)["outcome"], "verified")
        self.setup_run("uninstall", "--user", "--dry-run")
        self.assertTrue(self.command.is_symlink())
        self.command.resolve().unlink()
        self.setup_run("repair", "--user", "--source", str(self.asset), "--apply")
        self.assertEqual(self.command.read_bytes(), self.asset.read_bytes())
        self.setup_run("uninstall", "--user", "--apply", "--json")
        self.assertFalse(self.command.is_symlink())

    def test_zip_as_offline_entry(self):
        self.archive.chmod(0o444)
        self.dest.chmod(0o555)
        self.addCleanup(self.dest.chmod, 0o755)
        result = self.archive_run("install", "--user", "--json")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["outcome"], "preview")
        self.assertFalse(self.command.is_symlink())
        result = self.archive_run("install", "--user", "--apply", "--json")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.asset.read_bytes(), self.command.read_bytes())
        self.assertEqual(json.loads(result.stdout)["origin"], "zip")
        self.assertEqual(self.archive_run("verify", "--user").returncode, 0)
        self.assertEqual(self.archive_run("uninstall", "--apply", "--user").returncode, 0)
        self.assertFalse(self.command.is_symlink())

    def test_zip_repair_uses_identical_embedded_bytes(self):
        self.assertEqual(self.archive_run("repair", "--user", "--apply").returncode, 3)
        self.setup_run("install", "--user")
        self.command.resolve().unlink()
        run = self.archive_run("repair", "--user", "--json")
        self.assertEqual(json.loads(run.stdout)["outcome"], "preview")
        self.assertFalse(self.command.exists())
        self.assertEqual(self.archive_run("repair", "--user", "--apply").returncode, 0)
        self.assertEqual(self.command.read_bytes(), self.asset.read_bytes())
        self.command.unlink()
        self.setup_run("repair", "--user")
        self.assertEqual(self.archive_run("verify", "--user").returncode, 0)

    def test_bad_zip_fails_before_application(self):
        bad = self.root / "bad.zip"
        for case in ("duplicate", "traversal", "unknown", "link", "oversize", "tamper", "manifest"):
            with self.subTest(case=case), zipfile.ZipFile(self.archive) as z, warnings.catch_warnings():
                warnings.simplefilter("ignore", UserWarning)
                with zipfile.ZipFile(bad, "w") as dest:
                    for item in z.infolist():
                        data = z.read(item)
                        if item.filename == "alsblk.py":
                            if case == "tamper":
                                data = b"open('unexpected', 'w')\n"
                            elif case == "oversize":
                                data = b"x" * (2**20 + 1)
                            elif case == "link":
                                item.external_attr = 0o120777 << 16
                        if case == "manifest" and item.filename == "manifest.json":
                            data = b"{}"
                        dest.writestr(item, data)
                    names = {"duplicate": "README.md", "traversal": "../file", "unknown": "extra"}
                    if case in names:
                        dest.writestr(names[case], b"extra")
                result = self.archive_run("install", "--apply", "--json", archive=bad)
                self.assertEqual(result.returncode, 3, result)
                self.assertFalse(self.command.is_symlink())
                self.assertFalse((self.home / "unexpected").exists())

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
        (self.package / "alsblk.py").write_bytes(synthetic(
            self.asset.read_bytes(), extra=b'\nif sys.argv[0].endswith("/bin/alsblk"): sys.exit(7)'))
        self.setup_run("install", ok=False)
        self.assertEqual(self.command.resolve(), before)
        self.assertEqual(self.command.read_bytes(), self.asset.read_bytes())
        self.assertEqual(list(before.parent.iterdir()), [before])
