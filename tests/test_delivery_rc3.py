"""Real source, executable archive and managed-command entry and isolation checks."""
import contextlib
import csv
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest
from unittest import mock
import venv
import zipfile

from package_fixtures import ROOT, make_package, commit_package

sys.path.insert(0, str(ROOT / "tools"))
from build_formats import build_formats
import test_install_090 as install_tests
installer = install_tests.installer


class DeliveryRC3Tests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="disktest-delivery-")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.source = make_package(self.root / "source with spaces")
        commit_package(self.source)
        self.output = self.root / "artifacts"
        self.manifest = build_formats(self.source, self.output)
        self.arguments = ["--version", "literal ' quotes", "$(touch forbidden)", "", "--", "--fail"]

    def run_entry(self, entry, arguments=None, environment=None, interpreter=None):
        return subprocess.run([interpreter or sys.executable, "-I", "-S", str(entry)] +
                              (self.arguments if arguments is None else arguments),
                              cwd=str(self.root), env=environment, text=True,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=8)

    def test_source_pyz_and_installed_command_preserve_literal_arguments_and_status(self):
        expected = {"argv": self.arguments, "version": "0.9.0-rc.3", "isolated": True, "site_disabled": True}
        source = self.run_entry(self.source / "disktest.py")
        portable = self.run_entry(self.output / self.manifest["formats"]["pyz"])
        prefix = self.root / "managed ' prefix"
        plan = installer.Planner(prefix)
        plan.install_disktest(self.source, str(Path(sys.executable).resolve()))
        self.assertFalse(prefix.exists(), "preview must create no installation files")
        with installer.Transaction(prefix) as transaction:
            transaction.apply(plan.actions, ["disktest"])
        installed = subprocess.run([str(prefix / "bin/disktest")] + self.arguments,
                                   cwd=str(self.root), text=True, capture_output=True, timeout=8)
        for result in (source, portable, installed):
            self.assertEqual(result.returncode, 17, result.stderr)
            self.assertEqual(json.loads(result.stdout), expected)
        manifest = json.loads((prefix / "share/disktools/disktest.json").read_text())
        self.assertFalse(manifest["inventory"])
        self.assertIn("source/disktest/engine.py", manifest["runtime_module_hashes"])
        self.assertFalse(list(self.source.rglob("*.pyc")))
        self.assertFalse(list(self.root.rglob("forbidden")))
        state = prefix / "operator-logs/session.txt"
        state.parent.mkdir()
        state.write_text("keep operator record")
        removal = installer.Planner(prefix)
        removal.uninstall("disktest")
        with installer.Transaction(prefix) as transaction:
            transaction.apply(removal.actions, ["disktest"])
        self.assertEqual(state.read_text(), "keep operator record")

    def test_portable_and_wheel_deflate_runtime_and_preserve_entry_bytes(self):
        for key in ("pyz", "wheel"):
            with self.subTest(key=key), zipfile.ZipFile(self.output / self.manifest["formats"][key]) as archive:
                name = "disktest/bootstrap.py"
                self.assertEqual(archive.read(name), (self.source / "source" / name).read_bytes())
                self.assertLess(archive.getinfo(name).compress_size, archive.getinfo(name).file_size)
                self.assertIsNone(archive.testzip())

    def test_all_formats_are_reproducible_and_wheel_records_bind_every_member(self):
        before = {name: (self.output / name).read_bytes() for name in self.manifest["files"]}
        second = build_formats(self.source, self.root / "second")
        self.assertEqual(second, self.manifest)
        for name, data in before.items():
            self.assertEqual((self.root / "second" / name).read_bytes(), data)
        wheel = self.output / self.manifest["formats"]["wheel"]
        with zipfile.ZipFile(wheel) as archive:
            record_name = next(name for name in archive.namelist() if name.endswith(".dist-info/RECORD"))
            records = list(csv.reader(io.StringIO(archive.read(record_name).decode())))
            self.assertEqual({row[0] for row in records}, set(archive.namelist()))
            for name, digest, size in records:
                if name == record_name:
                    self.assertEqual((digest, size), ("", ""))
                else:
                    import base64
                    expected = base64.urlsafe_b64encode(hashlib.sha256(archive.read(name)).digest()).rstrip(b"=").decode()
                    self.assertEqual(digest, "sha256=" + expected)
                    self.assertEqual(int(size), len(archive.read(name)))
            metadata = archive.read(record_name.replace("RECORD", "METADATA")).decode()
            self.assertIn("Version: 0.9.0rc3\n", metadata)
            self.assertIn("Requires-Python: >=3.8\n", metadata)
        with tarfile.open(self.output / self.manifest["formats"]["sdist"], "r:gz") as archive:
            self.assertIn("disktest-0.9.0rc3/source/disktest/engine.py", archive.getnames())
            self.assertFalse(any("tests/" in name or "docs/" in name for name in archive.getnames()))

    def test_wheel_offline_install_upgrade_command_and_remove_preserve_operator_files(self):
        environment = self.root / "wheel environment"
        venv.EnvBuilder(with_pip=True, symlinks=True).create(environment)
        python = environment / "bin/python"
        def pip(*arguments):
            result = subprocess.run([str(python), "-m", "pip", "--disable-pip-version-check"] + list(arguments),
                                    text=True, capture_output=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        wheel = self.output / self.manifest["formats"]["wheel"]
        pip("install", "--no-index", "--no-deps", str(wheel))
        marker = environment / "operator-record.txt"
        marker.write_text("preserve")
        command = environment / "bin/disktest"
        if os.geteuid() == 0:
            denied = subprocess.run([str(command), "--version"], text=True, capture_output=True, timeout=8)
            self.assertEqual(denied.returncode, 125)
            self.assertIn("unprivileged", denied.stderr)
            self.root.chmod(0o755)
            for path in environment.rglob("*"):
                if path.is_dir() and not path.is_symlink():
                    path.chmod(0o755)
            def ordinary_user():
                os.setgroups([])
                os.setgid(65534)
                os.setuid(65534)
            drop = ordinary_user
        else:
            drop = None
        result = subprocess.run([str(command)] + self.arguments, text=True, capture_output=True,
                                preexec_fn=drop, cwd=str(self.root), timeout=8)
        self.assertEqual(result.returncode, 17, result.stderr)
        self.assertEqual(json.loads(result.stdout)["argv"], self.arguments)
        self.assertEqual(json.loads(result.stdout)["version"], "0.9.0-rc.3")
        (self.source / "source/disktest/version.py").write_text('VERSION = "0.9.0-rc.4"\n')
        (self.source / "source/disktest/cli_schema.py").write_text("import argparse\ndef argument_parser(): return argparse.ArgumentParser()\n")
        commit_package(self.source)
        upgraded = build_formats(self.source, self.root / "upgrade")
        pip("install", "--no-index", "--no-deps", "--upgrade",
            str(self.root / "upgrade" / upgraded["formats"]["wheel"]))
        result = subprocess.run([str(command), "--version"], text=True, capture_output=True,
                                preexec_fn=drop, cwd=str(self.root), timeout=8)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "disktest 0.9.0-rc.4")
        help_result = subprocess.run([str(command), "--help"], text=True, capture_output=True,
                                     preexec_fn=drop, cwd=str(self.root), timeout=8)
        self.assertEqual(help_result.returncode, 0, help_result.stderr)
        self.assertTrue(help_result.stdout.startswith("usage: disktest "), help_result.stdout)
        pip("uninstall", "-y", "disktest")
        self.assertFalse(command.exists())
        self.assertEqual(marker.read_text(), "preserve")

    def test_initial_isolation_blocks_pythonpath_current_directory_and_site_hooks(self):
        hooks = self.root / "hooks"
        hooks.mkdir()
        marker = self.root / "hook-ran"
        for name in ("sitecustomize.py", "usercustomize.py", "json.py"):
            (hooks / name).write_text("open(%r, 'a').write(%r)\n" % (str(marker), name + "\n"))
        environment = dict(os.environ, PYTHONPATH=str(hooks))
        environment.pop("PYTHONNOUSERSITE", None)
        control = subprocess.run([sys.executable, "-c", "import json"], cwd=str(hooks), env=environment,
                                 capture_output=True, timeout=8)
        self.assertEqual(control.returncode, 0, control.stderr)
        self.assertTrue(marker.exists(), "unisolated hook positive control must actually execute")
        marker.unlink()
        for entry in (self.source / "disktest.py", self.output / self.manifest["formats"]["pyz"]):
            result = self.run_entry(entry, [], environment)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertFalse(marker.exists())
        virtual = self.root / "hook-venv"
        venv.EnvBuilder(with_pip=False, symlinks=True).create(virtual)
        site = next((virtual / "lib").glob("python*/site-packages"))
        (site / "fixture.pth").write_text("import builtins; builtins.open(%r, 'w').write('pth')\n" % str(marker))
        interpreter = virtual / "bin/python"
        control = subprocess.run([str(interpreter), "-c", "pass"], capture_output=True, timeout=8)
        self.assertEqual(control.returncode, 0, control.stderr)
        self.assertEqual(marker.read_text(), "pth")
        marker.unlink()
        result = self.run_entry(self.source / "disktest.py", [], environment, str(interpreter))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(marker.exists())

    def test_elevated_mutable_source_refuses_before_application_import(self):
        marker = self.root / "application-ran"
        engine = self.source / "source/disktest/engine.py"
        engine.write_text("open(%r, 'w').write('bad')\n" % str(marker) + engine.read_text())
        self.source.chmod(0o777)
        result = self.run_entry(self.source / "disktest.py", [])
        if os.geteuid() == 0:
            self.assertEqual(result.returncode, 125, result.stderr)
            self.assertFalse(marker.exists())
            self.assertIn("administrator-owned", result.stderr)
        else:
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue(marker.exists(), "ordinary source remains user-editable")

    def test_root_without_explicit_install_scope_refuses_before_preview(self):
        output, error = io.StringIO(), io.StringIO()
        with mock.patch.object(installer.os, "geteuid", return_value=0), contextlib.redirect_stdout(output), contextlib.redirect_stderr(error):
            code = installer.main(["--source", str(self.source)])
        self.assertEqual(code, 2)
        self.assertIn("explicit --scope", error.getvalue())
        self.assertEqual(output.getvalue(), "")


if __name__ == "__main__":
    unittest.main()
