"""Optional product integration; original companion artifacts stay byte-exact."""
import importlib.util
import json
import shutil
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[3]
SPEC = importlib.util.spec_from_file_location("companion_install", ROOT / "install.py")
installer = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = installer
SPEC.loader.exec_module(installer)


class CompanionInstallationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="companion-integration-")
        self.addCleanup(self.temp.cleanup)
        self.prefix = Path(self.temp.name) / "products ü with spaces"
        self.python = str(Path(sys.executable).resolve())
        self.package = ROOT / "releases/alsblk/2.0.0/lsblk-auto-2.0.zip"

    def previous_source(self):
        # Exercise the legacy managed-product boundary with a real launcher and local runtime.
        source = Path(self.temp.name) / "managed"
        (source / "tools").mkdir(parents=True)
        (source / "run.py").write_text("VERSION='0.9.0'\nprint('DiskTest', VERSION)\n")
        for item in ("disktest_launcher.py", "inventory_custody.py"):
            shutil.copyfile(ROOT / "tools" / item, source / "tools" / item)
        return source

    def test_direct_source_cannot_be_activated_by_legacy_launcher(self):
        planner = installer.Planner(self.prefix)
        with self.assertRaisesRegex(installer.InstallError, "runs directly"):
            planner.install_disktest(ROOT, self.python)
        self.assertFalse(self.prefix.exists())

    def apply(self, planner, products):
        with installer.Transaction(self.prefix) as transaction:
            return transaction.apply(planner.actions, products)

    def test_all_original_members_and_archive_match_after_installation(self):
        planner = installer.Planner(self.prefix)
        planner.install_companion(self.package, self.python)
        self.apply(planner, ["lsblk-auto"])
        manifest = installer.Planner(self.prefix).load("lsblk-auto")
        base = self.prefix / manifest["active_version_directory"]
        with zipfile.ZipFile(self.package) as original:
            expected = {name: original.read(name) for name in original.namelist()}
        self.assertEqual({path.relative_to(base / "original").as_posix(): path.read_bytes()
                          for path in (base / "original").rglob("*") if path.is_file()}, expected)
        self.assertEqual((base / "lsblk-auto-2.0.zip").read_bytes(), self.package.read_bytes())
        result = subprocess.run([str(self.prefix / "bin/lsblk-auto"), "--auto-help"], capture_output=True, text=True, timeout=5)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("2.0", result.stdout)
        self.assertEqual(manifest["version"], "2.0.0")
        self.assertEqual(manifest["runtime_version"], "2.0")

    def test_combined_selection_coalesces_shell_blocks_and_uninstalls_independently(self):
        startup = Path(self.temp.name) / "profile"
        startup.write_text("# original shell settings\n")
        planner = installer.Planner(self.prefix)
        planner.install_companion(self.package, self.python, (("bash", startup),))
        planner.install_disktest(self.previous_source(), self.python, shell_files=(("bash", startup),))
        self.assertEqual(sum(action.path == startup for action in planner.actions), 1)
        self.apply(planner, ["disktest", "lsblk-auto"])
        before = (self.prefix / "bin/lsblk-auto").read_bytes()
        disk = installer.Planner(self.prefix).load("disktest")
        # The two products share a transaction, never an implicit choice
        # of inventory executable. Check both receipt and launcher bytes.
        self.assertIsNone(disk["provider"])
        self.assertEqual(disk["core_inventory"], "auto")
        self.assertFalse(disk["inventory"])
        launch = self.prefix / disk["active_version_directory"] / "launcher.json"
        self.assertIsNone(json.loads(launch.read_text())["provider"])
        companion = installer.Planner(self.prefix).load("lsblk-auto")
        self.assertIn("bin/lsblk-auto", companion["files"])
        self.assertNotIn("bin/lsblk-auto", disk["files"])
        planner = installer.Planner(self.prefix)
        planner.uninstall("disktest")
        self.apply(planner, ["disktest"])
        self.assertEqual((self.prefix / "bin/lsblk-auto").read_bytes(), before)
        self.assertNotIn("disktools:disktest", startup.read_text())
        self.assertIn("disktools:lsblk-auto", startup.read_text())
        planner = installer.Planner(self.prefix)
        planner.uninstall("lsblk-auto")
        self.apply(planner, ["lsblk-auto"])
        self.assertEqual(startup.read_text(), "# original shell settings\n")

    def test_disk_rollback_cannot_rollback_independently_installed_companion(self):
        disk = installer.Planner(self.prefix)
        disk.install_disktest(self.previous_source(), self.python)
        result = self.apply(disk, ["disktest"])
        companion = installer.Planner(self.prefix)
        companion.install_companion(self.package, self.python)
        self.apply(companion, ["lsblk-auto"])
        before = (self.prefix / "share/disktools/lsblk-auto.json").read_bytes()
        with installer.Transaction(self.prefix) as transaction:
            self.assertEqual(transaction.recover(result["transaction"], rollback=True)["status"], "rolled-back")
        self.assertEqual((self.prefix / "share/disktools/lsblk-auto.json").read_bytes(), before)
        self.assertTrue((self.prefix / "bin/lsblk-auto").exists())
        self.assertFalse((self.prefix / "bin/disktest").exists())


if __name__ == "__main__":
    unittest.main()
