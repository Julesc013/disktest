"""Installer mutations are isolated to temporary owned prefixes and startup files."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent.parent
SPEC = importlib.util.spec_from_file_location("install090", ROOT / "install.py")
installer = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = installer
SPEC.loader.exec_module(installer)


class TransactionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="disktools-install-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.prefix = self.root / "prefix ü with spaces"
        self.prefix.mkdir()

    def action(self, name, data, product="disktest"):
        path = self.prefix / name
        return installer.Action(path, data, 0o644, installer.file_hash(path), product, "test")

    def test_commit_and_explicit_rollback_restore_exact_bytes_and_modes(self):
        old = self.prefix / "old"
        old.write_bytes(b"original\x00bytes\n")
        old.chmod(0o640)
        with installer.Transaction(self.prefix) as transaction:
            result = transaction.apply([self.action("old", b"new"), self.action("new", b"created")], ["disktest"])
            self.assertEqual(result["status"], "committed")
            self.assertEqual(old.read_bytes(), b"new")
            self.assertEqual(transaction.recover(result["transaction"], rollback=True)["status"], "rolled-back")
        self.assertEqual(old.read_bytes(), b"original\x00bytes\n")
        self.assertEqual(old.stat().st_mode & 0o777, 0o640)
        self.assertFalse((self.prefix / "new").exists())

    def test_exception_after_activation_rolls_back_all_changed_files(self):
        (self.prefix / "a").write_bytes(b"a-before")
        def fault(index, action):
            if index == 1:
                raise RuntimeError("injected after second replacement")
        with installer.Transaction(self.prefix) as transaction:
            with self.assertRaisesRegex(RuntimeError, "injected"):
                transaction.apply([self.action("a", b"a-after"), self.action("b", b"b-after")], ["disktest"], fault)
        self.assertEqual((self.prefix / "a").read_bytes(), b"a-before")
        self.assertFalse((self.prefix / "b").exists())
        self.assertFalse((self.prefix / "share/disktools/active.json").exists())

    def test_real_process_loss_leaves_recoverable_journal(self):
        (self.prefix / "a").write_bytes(b"before")
        program = """import importlib.util,os,sys
from pathlib import Path
s=importlib.util.spec_from_file_location('installer',sys.argv[1]); m=importlib.util.module_from_spec(s); sys.modules[s.name]=m; s.loader.exec_module(m)
p=Path(sys.argv[2]); a=m.Action(p/'a',b'after',0o644,m.file_hash(p/'a'),'disktest','test')
with m.Transaction(p) as t: t.apply([a],['disktest'],lambda *_:os._exit(37))
"""
        result = subprocess.run([sys.executable, "-I", "-S", "-c", program, str(ROOT / "install.py"), str(self.prefix)], capture_output=True, timeout=5)
        self.assertEqual(result.returncode, 37, result.stderr)
        self.assertEqual((self.prefix / "a").read_bytes(), b"after")
        with installer.Transaction(self.prefix) as transaction:
            self.assertEqual(transaction.recover()["status"], "rolled-back")
        self.assertEqual((self.prefix / "a").read_bytes(), b"before")

    def test_rollback_preserves_concurrent_edit_and_retains_conflict(self):
        def fault(index, action):
            action.path.write_bytes(b"user edit after replacement")
            raise RuntimeError("stop")
        with installer.Transaction(self.prefix) as transaction:
            with self.assertRaises(RuntimeError):
                transaction.apply([self.action("a", b"managed")], ["disktest"], fault)
            result = transaction.recover()
        self.assertEqual(result["status"], "rollback-pending")
        self.assertEqual(result["conflicts"], [str(self.prefix / "a")])
        self.assertEqual((self.prefix / "a").read_bytes(), b"user edit after replacement")

    def test_changed_destination_refused_before_any_new_file(self):
        action = self.action("a", b"managed")
        action.path.write_bytes(b"concurrent")
        with installer.Transaction(self.prefix) as transaction:
            with self.assertRaisesRegex(installer.InstallError, "changed after preview"):
                transaction.apply([self.action("b", b"new"), action], ["disktest"])
        self.assertFalse((self.prefix / "b").exists())

    def test_second_installer_cannot_obtain_prefix_lock(self):
        with installer.Transaction(self.prefix):
            with self.assertRaisesRegex(installer.InstallError, "Another installer"):
                with installer.Transaction(self.prefix):
                    self.fail("lock admitted a concurrent installer")

    def test_completed_commit_recovery_clears_pointer_without_undo(self):
        with installer.Transaction(self.prefix) as transaction:
            result = transaction.apply([self.action("a", b"managed")], ["disktest"])
            installer.atomic_write(transaction.control / "active.json", installer.json_bytes({"schema": 1, "id": result["transaction"]}), 0o600)
            recovered = transaction.recover()
            self.assertEqual(recovered["status"], "committed")
            self.assertFalse((transaction.control / "active.json").exists())
        self.assertEqual((self.prefix / "a").read_bytes(), b"managed")

    def test_manual_rollback_cannot_clear_another_pending_transaction(self):
        with installer.Transaction(self.prefix) as transaction:
            result = transaction.apply([self.action("a", b"managed")], ["disktest"])
            other = {"schema": 1, "id": "20261204T000000Z-abcdef"}
            installer.atomic_write(transaction.control / "active.json", installer.json_bytes(other), 0o600)
            with self.assertRaisesRegex(installer.InstallError, "Another transaction"):
                transaction.recover(result["transaction"], rollback=True)
            self.assertEqual(json.loads((transaction.control / "active.json").read_bytes()), other)
        self.assertEqual((self.prefix / "a").read_bytes(), b"managed")

    def test_symlink_destinations_and_parent_symlinks_are_refused(self):
        real = self.root / "real"
        real.mkdir()
        alias = self.prefix / "alias"
        alias.symlink_to(real, target_is_directory=True)
        with self.assertRaisesRegex(installer.InstallError, "Symlink"):
            installer.checked_path(alias / "new")
        target = self.prefix / "target"
        target.write_bytes(b"keep")
        (self.prefix / "link").symlink_to(target)
        with installer.Transaction(self.prefix) as transaction:
            with self.assertRaises(installer.InstallError):
                transaction.apply([installer.Action(self.prefix / "link", b"replace", 0o644, installer.digest(b"keep"), "disktest", "test")], ["disktest"])
        self.assertEqual(target.read_bytes(), b"keep")


if __name__ == "__main__":
    unittest.main()
