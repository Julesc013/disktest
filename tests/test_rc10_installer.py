"""RC10 installation contract using disposable prefixes and a reduced fixture.

The runtime fixture only emits a literal version. Nothing selects a drive,
accesses operator preferences, changes the real PATH or edits actual shell files.
"""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from test_install_090 import installer, ROOT


class RC10InstallerTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="rc10-install-")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.prefix = self.root / "bench prefix"
        self.source = self.root / "candidate"
        (self.source / "tools").mkdir(parents=True)
        shutil.copyfile(ROOT / "tools/disktest_launcher.py", self.source / "tools/disktest_launcher.py")
        shutil.copyfile(ROOT / "disktest_core/inventory_custody.py", self.source / "tools/inventory_custody.py")
        self.runtime("0.9.0-rc.10")
        shutil.copyfile(ROOT / "install.py", self.source / "install.py")
        self.unrelated = self.root / "unrelated.txt"
        self.unrelated.write_bytes(b"operator evidence")

    def runtime(self, version):
        (self.source / "disktest.py").write_text("VERSION=%r\nprint('disktest '+VERSION)\n" % version)

    def command(self, action, *extra, expected=0, managed=False):
        entry = ([str(self.prefix / "bin/disktest-manage")] if managed else
                 [sys.executable, "-I", "-S", "-B", str(ROOT / "install.py")] )
        args = entry + [action, "--prefix", str(self.prefix), "--json"] + list(extra)
        env = dict(os.environ, PATH=str(self.prefix / "bin") + os.pathsep + os.defpath,
                   HOME=str(self.root), XDG_CONFIG_HOME=str(self.root / "config"), XDG_STATE_HOME=str(self.root / "state"))
        result = subprocess.run(args, capture_output=True, text=True, timeout=25, env=env)
        self.assertEqual(result.returncode, expected, result.stderr + result.stdout[-1500:])
        self.assertEqual(self.unrelated.read_bytes(), b"operator evidence")
        return json.loads(result.stdout) if result.stdout.strip() else result.stderr

    def install(self, *extra):
        return self.command("install", "--source", str(self.source), "--apply", *extra)

    def manifest(self):
        return json.loads((self.prefix / "share/disktools/disktest.json").read_bytes())

    def test_selected_installer_bytes_are_staged(self):
        selected = self.source / "install.py"
        selected.write_bytes(selected.read_bytes() + b"\n# independently selected package marker\n")
        self.install()
        staged = self.prefix / self.manifest()["active_version_directory"] / "install.py"
        self.assertEqual(hashlib.sha256(staged.read_bytes()).digest(), hashlib.sha256(selected.read_bytes()).digest())

    def test_repair_missing_owned_entry_previews_then_restores(self):
        established = self.install()
        missing = self.prefix / "bin/disktest"
        original = missing.read_bytes()
        missing.unlink()
        preview = self.command("repair", "--source", str(self.source))
        self.assertFalse(preview["applied"])
        self.assertFalse(missing.exists())
        self.assertTrue(any(row["path"] == str(missing) and row["action"] == "create" for row in preview["actions"]))
        repaired = self.command("repair", "--source", str(self.source), "--apply")
        self.assertTrue(repaired["verified"])
        self.assertEqual(repaired["active_version"], established["active_version"])
        self.assertEqual(missing.read_bytes(), original)
        self.assertEqual(self.command("doctor", "--smoke", managed=True)["status"], "observed")

    def test_repair_does_not_silently_replace_changed_bytes(self):
        self.install()
        entry = self.prefix / "bin/disktest"
        entry.write_bytes(entry.read_bytes() + b"\n# local annotation\n")
        changed = entry.read_bytes()
        refused = self.command("repair", "--source", str(self.source), "--apply", expected=2)
        self.assertIn("preserved", refused)
        self.assertEqual(entry.read_bytes(), changed)

    def test_reinstall_requires_existing_matching_version(self):
        self.install()
        old = self.manifest()
        same = self.command("reinstall", "--source", str(self.source), "--apply")
        self.assertTrue(same["verified"])
        self.runtime("0.9.0-rc.11")
        self.command("reinstall", "--source", str(self.source), "--apply", expected=2)
        self.assertEqual(old, self.manifest())

    def test_reset_owned_advisory_defaults_preserves_external_files(self):
        provider = self.root / "provider"
        provider.write_bytes(b"#!/bin/sh\nexit 0\n")
        provider.chmod(0o755)
        self.install("--provider", str(provider), "--inventory-mode", "none")
        before = self.manifest()
        self.assertEqual(before["core_inventory"], "none")
        self.assertEqual(before["provider"]["argv"], [str(provider)])
        preview = self.command("reset", managed=True)
        self.assertFalse(preview["applied"])
        self.assertEqual(before, self.manifest())
        reset = self.command("reset", "--apply", managed=True)
        self.assertTrue(reset["verified"])
        after = self.manifest()
        self.assertEqual(after["core_inventory"], "auto")
        self.assertIsNone(after["provider"])
        self.assertEqual(after["version"], before["version"])
        self.assertEqual(provider.read_bytes(), b"#!/bin/sh\nexit 0\n")

    def test_status_lists_unrecorded_version_without_owning_it(self):
        self.install()
        orphan = self.prefix / "share/disktest/versions/unknown"
        orphan.mkdir()
        sentinel = orphan / "operator.txt"
        sentinel.write_text("unrecorded material")
        status = self.command("status")
        versions = status["products"][0]["versions"]
        self.assertEqual(sum(row["state"] == "active" for row in versions), 1)
        self.assertTrue(any(row["directory"] == str(orphan) and row["state"] == "unrecorded" for row in versions))
        self.command("cleanup", "--apply")
        self.assertEqual(sentinel.read_text(), "unrecorded material")

    def test_exact_upgrade_still_works_and_keeps_prior_version(self):
        initial = self.install()
        prior = self.manifest()["active_version_directory"]
        self.runtime("0.9.0-rc.11")
        upgraded = self.command("upgrade", "--source", str(self.source), "--apply")
        self.assertTrue(upgraded["verified"])
        self.assertNotEqual(initial["active_version"], upgraded["active_version"])
        self.assertTrue((self.prefix / prior / "disktest.py").is_file())
