"""Installer mutations are isolated to temporary owned prefixes and startup files."""
import importlib.util
import json
import io
import os
from pathlib import Path
import subprocess
import shutil
import sys
import tempfile
import unittest
from unittest import mock
import zipfile

ROOT = Path(__file__).resolve().parent.parent
SPEC = importlib.util.spec_from_file_location("install090", ROOT / "install.py")
installer = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = installer
SPEC.loader.exec_module(installer)


class InstallFixture(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="disktools-install-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.prefix = self.root / "prefix ü with spaces"
        self.prefix.mkdir()

    def action(self, name, data, product="disktest"):
        path = self.prefix / name
        return installer.Action(path, data, 0o644, installer.file_hash(path), product, "test")


class TransactionTests(InstallFixture):
    def test_unchanged_plan_still_detects_an_edit_after_preview(self):
        path = self.prefix / 'unchanged'
        path.write_bytes(b'original')
        path.chmod(0o644)
        action = self.action('unchanged', b'original')
        path.write_bytes(b'local edit')
        with installer.Transaction(self.prefix) as transaction:
            with self.assertRaisesRegex(installer.InstallError, 'changed after preview'):
                transaction.apply([action], ['disktest'])
        self.assertEqual(path.read_bytes(), b'local edit')

    def test_permission_only_change_is_applied_and_rolls_back_exactly(self):
        path = self.prefix / 'mode-only'
        path.write_bytes(b'unchanged payload')
        path.chmod(0o644)
        action = installer.Action(path, path.read_bytes(), 0o755, installer.file_hash(path), 'disktest', 'mode-only test')
        with installer.Transaction(self.prefix) as transaction:
            result = transaction.apply([action], ['disktest'])
            self.assertEqual(result['status'], 'committed')
            self.assertEqual(path.stat().st_mode & 0o7777, 0o755)
            self.assertEqual(transaction.recover(result['transaction'], rollback=True)['status'], 'rolled-back')
        self.assertEqual(path.read_bytes(), b'unchanged payload')
        self.assertEqual(path.stat().st_mode & 0o7777, 0o644)

    def test_rollback_preserves_later_permission_edits_to_existing_and_new_files(self):
        old = self.prefix / 'existing'
        old.write_bytes(b'before')
        old.chmod(0o640)
        with installer.Transaction(self.prefix) as transaction:
            result = transaction.apply([self.action('existing', b'after'), self.action('created', b'new')], ['disktest'])
            old.chmod(0o600)
            (self.prefix / 'created').chmod(0o600)
            restored = transaction.recover(result['transaction'], rollback=True)
        self.assertEqual(restored['status'], 'rollback-pending')
        self.assertEqual(set(restored['conflicts']), {str(old), str(self.prefix / 'created')})
        self.assertEqual(old.read_bytes(), b'after')
        self.assertEqual((self.prefix / 'created').read_bytes(), b'new')
        self.assertEqual(old.stat().st_mode & 0o7777, 0o600)
        self.assertEqual((self.prefix / 'created').stat().st_mode & 0o7777, 0o600)

    def test_permission_change_after_preview_refuses_before_any_replacement(self):
        path = self.prefix / 'original'
        path.write_bytes(b'before')
        path.chmod(0o644)
        action = self.action('original', b'after')
        path.chmod(0o600)
        with installer.Transaction(self.prefix) as transaction:
            with self.assertRaisesRegex(installer.InstallError, 'changed after preview'):
                transaction.apply([self.action('new', b'must not create'), action], ['disktest'])
        self.assertEqual(path.read_bytes(), b'before')
        self.assertEqual(path.stat().st_mode & 0o7777, 0o600)
        self.assertFalse((self.prefix / 'new').exists())

    def test_committed_recovery_preserves_permission_drift_and_active_record(self):
        with installer.Transaction(self.prefix) as transaction:
            result = transaction.apply([self.action('a', b'managed')], ['disktest'])
            (self.prefix / 'a').chmod(0o600)
            installer.atomic_write(transaction.control / 'active.json', installer.json_bytes({'schema': 1, 'id': result['transaction']}), 0o600)
            restored = transaction.recover()
            self.assertEqual(restored['status'], 'committed-with-edits')
            self.assertEqual(restored['conflicts'], [str(self.prefix / 'a')])
            self.assertTrue((transaction.control / 'active.json').exists())
        self.assertEqual((self.prefix / 'a').stat().st_mode & 0o7777, 0o600)

    def test_permission_change_during_apply_preserves_later_edit_and_rolls_back_prior_file(self):
        for name in ('a', 'b'):
            path = self.prefix / name
            path.write_bytes(b'before')
            path.chmod(0o644)
        actions = [self.action('a', b'after-a'), self.action('b', b'after-b')]
        def fault(index, action):
            if index == 0:
                (self.prefix / 'b').chmod(0o600)
        with installer.Transaction(self.prefix) as transaction:
            with self.assertRaisesRegex(installer.InstallError, 'Concurrent destination edit'):
                transaction.apply(actions, ['disktest'], fault)
            restored = transaction.recover()
        self.assertEqual(restored['status'], 'rollback-pending')
        self.assertEqual(restored['conflicts'], [str(self.prefix / 'b')])
        self.assertEqual((self.prefix / 'a').read_bytes(), b'before')
        self.assertEqual((self.prefix / 'a').stat().st_mode & 0o7777, 0o644)
        self.assertEqual((self.prefix / 'b').read_bytes(), b'before')
        self.assertEqual((self.prefix / 'b').stat().st_mode & 0o7777, 0o600)

    def test_parent_symlink_change_during_apply_cannot_delete_foreign_identical_file(self):
        managed = self.prefix / 'managed'
        managed.mkdir()
        (managed / 'payload').write_bytes(b'same bytes')
        external = self.root / 'external'
        external.mkdir()
        (external / 'payload').write_bytes(b'same bytes')
        actions = [self.action('a', b'prior replacement'), self.action('managed/payload', None)]
        def fault(index, action):
            if index == 0:
                managed.rename(self.prefix / 'original-directory')
                managed.symlink_to(external, target_is_directory=True)
        with installer.Transaction(self.prefix) as transaction:
            with self.assertRaisesRegex(installer.InstallError, 'Symlink'):
                transaction.apply(actions, ['disktest'], fault)
            restored = transaction.recover()
        self.assertEqual(restored['status'], 'rollback-pending')
        self.assertEqual(len(restored['conflicts']), 1)
        self.assertIn(str(managed / 'payload'), restored['conflicts'][0])
        self.assertFalse((self.prefix / 'a').exists())
        self.assertEqual((external / 'payload').read_bytes(), b'same bytes')
        self.assertEqual((self.prefix / 'original-directory/payload').read_bytes(), b'same bytes')

    def test_missing_backup_preserves_conflict_and_restores_other_unchanged_files(self):
        for name in ('a', 'b'):
            (self.prefix / name).write_bytes(b'before')
        with installer.Transaction(self.prefix) as transaction:
            result = transaction.apply([self.action('a', b'after-a'), self.action('b', b'after-b')], ['disktest'])
            directory = transaction.control / 'transactions' / result['transaction']
            (directory / '1.before').unlink()
            restored = transaction.recover(result['transaction'], rollback=True)
        self.assertEqual(restored['status'], 'rollback-pending')
        self.assertEqual(restored['conflicts'], [str(self.prefix / 'b') + ' (backup unavailable)'])
        self.assertEqual((self.prefix / 'a').read_bytes(), b'before')
        self.assertEqual((self.prefix / 'b').read_bytes(), b'after-b')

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


class ProductTests(InstallFixture):
    def setUp(self):
        super().setUp()
        self.source = self.root / "source"
        (self.source / "tools").mkdir(parents=True)
        (self.source / "disktest.py").write_text("VERSION='0.9.0'\nimport sys,json\nprint(json.dumps(sys.argv[1:]))\nsys.exit(7)\n")
        shutil.copyfile(ROOT / "tools/disktest_launcher.py", self.source / "tools/disktest_launcher.py")
        self.python = str(Path(sys.executable).resolve())
        self.companion = ROOT / "companions/lsblk-auto-2.0.zip"

    def apply(self, planner, products=("disktest",)):
        with installer.Transaction(self.prefix) as transaction:
            return transaction.apply(planner.actions, products)

    def install(self, **kwargs):
        planner = installer.Planner(self.prefix)
        planner.install_disktest(self.source, self.python, **kwargs)
        return self.apply(planner)

    def test_preview_does_not_create_prefix_or_change_existing_provider(self):
        provider = self.root / "old provider"
        provider.write_bytes(b"#!/bin/sh\nexit 0\n")
        provider.chmod(0o755)
        unused = self.root / "unused"
        planner = installer.Planner(unused)
        planner.install_disktest(self.source, self.python, provider=provider)
        self.assertFalse(unused.exists())
        self.assertEqual(provider.read_bytes(), b"#!/bin/sh\nexit 0\n")
        self.assertEqual(planner.external[0]["ownership"], "external")
        self.assertFalse(any(action.path == provider for action in planner.actions))

    def test_external_collision_is_refused_even_for_identical_bytes(self):
        planner = installer.Planner(self.prefix)
        planner.install_disktest(self.source, self.python)
        wrapper = next(action for action in planner.actions if action.path.name == "disktest")
        wrapper.path.parent.mkdir()
        wrapper.path.write_bytes(wrapper.data)
        with self.assertRaisesRegex(installer.InstallError, "externally owned"):
            installer.Planner(self.prefix).install_disktest(self.source, self.python)

    def test_actual_installed_entry_preserves_arguments_and_exit_after_relocation(self):
        self.install()
        destination = self.root / "moved ' space ü"
        self.prefix.rename(destination)
        arguments = ["", "quoted ' operand", "$(touch never)", "--", "--version"]
        result = subprocess.run([str(destination / "bin/disktest")] + arguments, capture_output=True, text=True, timeout=5)
        self.assertEqual(result.returncode, 7, result.stderr)
        self.assertEqual(json.loads(result.stdout), arguments)
        self.assertFalse((self.root / "never").exists())

    def test_idempotent_repeat_and_update_stage_a_new_complete_version(self):
        first = self.install()
        old = json.loads((self.prefix / "share/disktools/disktest.json").read_bytes())
        self.assertEqual(self.install()["status"], "unchanged")
        with (self.source / "disktest.py").open("a") as stream:
            stream.write("# changed exact runtime identity\n")
        self.install()
        new = json.loads((self.prefix / "share/disktools/disktest.json").read_bytes())
        self.assertNotEqual(old["active_version_directory"], new["active_version_directory"])
        self.assertTrue((self.prefix / old["active_version_directory"] / "disktest.py").is_file())
        self.assertTrue(set(old["files"]).issubset(new["files"]))

    def test_startup_advisory_opt_out_and_reset_preserved_across_updates(self):
        def choices():
            manifest = json.loads((self.prefix / "share/disktools/disktest.json").read_bytes())
            config = json.loads((self.prefix / manifest["active_version_directory"] / "launcher.json").read_bytes())
            self.assertEqual(config["schema"], 2)
            self.assertEqual(config["core_inventory"], manifest["core_inventory"])
            return config["inventory"], config["core_inventory"]
        self.install()
        self.assertEqual(choices(), (False, "auto"))
        self.install(inventory=False)
        self.assertEqual(choices(), (False, "none"))
        self.assertEqual(self.install()["status"], "unchanged")
        self.assertEqual(choices(), (False, "none"))
        self.install(core_inventory="auto")
        self.assertEqual(choices(), (False, "auto"))

    def test_disk_actions_do_not_modify_or_remove_companion_or_external_config(self):
        # A separately installed/locally selected version is not DiskTest's to change.
        wrapper = self.prefix / "bin/lsblk-auto"
        installer.atomic_write(wrapper, b"#!/bin/sh\nprintf 'independent provider\\n'\n", 0o755)
        metadata = {"schema": 1, "product": "lsblk-auto", "version": "local-older-version",
                    "files": {"bin/lsblk-auto": {"sha256": installer.file_hash(wrapper), "mode": 0o755}}, "shell_blocks": []}
        installer.atomic_write(self.prefix / "share/disktools/lsblk-auto.json", installer.json_bytes(metadata), 0o600)
        companion = installer.Planner(self.prefix).load("lsblk-auto")
        watched = {name: (self.prefix / name).read_bytes() for name in companion["files"]}
        manifest = (self.prefix / "share/disktools/lsblk-auto.json").read_bytes()
        config = self.root / "existing-provider-config.json"
        config.write_bytes(b"{\"user\":\"local config\"}\n")
        installed = self.install()
        planner = installer.Planner(self.prefix)
        planner.uninstall("disktest")
        self.apply(planner)
        self.assertFalse((self.prefix / "bin/disktest").exists())
        self.assertEqual((self.prefix / "share/disktools/lsblk-auto.json").read_bytes(), manifest)
        for name, original in watched.items():
            self.assertEqual((self.prefix / name).read_bytes(), original, name)
        self.assertEqual(config.read_bytes(), b"{\"user\":\"local config\"}\n")

    def test_modified_owned_runtime_blocks_update_and_uninstall_without_loss(self):
        self.install()
        manifest = installer.Planner(self.prefix).load("disktest")
        path = self.prefix / manifest["active_version_directory"] / "disktest.py"
        path.write_bytes(b"local edits")
        for action in (lambda: self.install(), lambda: installer.Planner(self.prefix).uninstall("disktest")):
            with self.assertRaisesRegex(installer.InstallError, "locally modified"):
                action()
        self.assertEqual(path.read_bytes(), b"local edits")
        self.assertTrue((self.prefix / "bin/disktest").exists())

    def test_shell_activation_preserves_other_text_and_declines_unmanaged_function(self):
        startup = self.root / "chosen profile"
        original = b"# user's original configuration\n"
        startup.write_bytes(original)
        self.install(shell_files=(("bash", startup),))
        self.assertTrue(startup.read_bytes().startswith(original))
        for shell in ("bash", "zsh"):
            executable = shutil.which(shell)
            if not executable:
                self.skipTest(shell + " unavailable")
            program = 'function disktest { printf "%s\\n" existing; }\n. "$1"\ndisktest --version\n'
            result = subprocess.run([executable, "-c", program, "test", str(startup)], capture_output=True, text=True, timeout=5)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout, "existing\n")
        startup.write_bytes(startup.read_bytes() + b"# unrelated later edit\n")
        planner = installer.Planner(self.prefix)
        planner.uninstall("disktest")
        self.apply(planner)
        self.assertEqual(startup.read_bytes(), original + b"# unrelated later edit\n")

    def test_shell_blocks_keep_literal_paths_and_reload_without_state_leaks(self):
        self.prefix = self.root / "prefix ' @LAUNCH@ ü"
        self.prefix.mkdir()
        startup = self.root / "startup"
        self.install(shell_files=(("bash", startup),))
        for shell in ("bash", "zsh"):
            executable = shutil.which(shell)
            if not executable:
                self.skipTest(shell + " unavailable")
            program = '. "$1"\n. "$1"\nbefore=$PWD\ndisktest "" "a b" "$(printf literal)"\ncode=$?\n[ "$PWD" = "$before" ] || exit 99\n[ -z "${disktools_gate_dir-}" ] || exit 98\nexit "$code"\n'
            result = subprocess.run([executable, "-c", program, "test", str(startup)], capture_output=True, text=True, timeout=5)
            self.assertEqual(result.returncode, 7, result.stderr)
            self.assertEqual(json.loads(result.stdout), ["", "a b", "literal"])

    def test_changed_managed_block_is_preserved_and_refuses_replacement(self):
        startup = self.root / "startup"
        self.install(shell_files=(("bash", startup),))
        startup.write_bytes(startup.read_bytes().replace(b"local __disktools_managed_09=", b"local user_changed="))
        before = startup.read_bytes()
        with self.assertRaisesRegex(installer.InstallError, "locally changed"):
            self.install(shell_files=(("bash", startup),))
        self.assertEqual(startup.read_bytes(), before)

    def test_archive_rejects_traversal_symlink_duplicate_and_corrupt_companion(self):
        for names in (("../escape",), ("/absolute",), ("a//b",), ("same", "same")):
            buffer = io.BytesIO()
            with zipfile.ZipFile(buffer, "w") as archive:
                for name in names:
                    archive.writestr(name, b"test")
            with self.assertRaises(installer.InstallError):
                installer.safe_members(buffer.getvalue())
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            info = zipfile.ZipInfo("link")
            info.external_attr = 0o120777 << 16
            archive.writestr(info, "target")
        with self.assertRaises(installer.InstallError):
            installer.safe_members(buffer.getvalue())
        fake = self.root / "companion.zip"
        fake.write_bytes(buffer.getvalue())
        with self.assertRaisesRegex(installer.InstallError, "frozen"):
            installer.companion_files(fake)

    def test_exact_release_selection_rejects_other_products_drafts_missing_and_wrong_hash(self):
        payload = b"selected archive"
        tag, name = "v0.9.0", "DiskTest-0.9.0-python.zip"
        url = "https://github.com/Julesc013/disktest/releases/download/" + tag + "/" + name
        release = {"tag_name": tag, "draft": False, "prerelease": False,
                   "assets": [{"name": name, "browser_download_url": url, "size": len(payload)}]}
        seen = []
        def opener(request, timeout):
            seen.append(request.full_url)
            return io.BytesIO(json.dumps(release).encode() if "/tags/" in request.full_url else payload)
        self.assertEqual(installer.release_asset("disktest", tag, installer.digest(payload), opener=opener), payload)
        self.assertTrue(all("latest" not in value for value in seen))
        for change in ({"draft": True}, {"prerelease": True}, {"tag_name": "adaptive-lsblk-v2.0.0"}, {"assets": []}):
            with mock.patch.dict(release, change):
                with self.assertRaises(installer.InstallError):
                    installer.release_asset("disktest", tag, installer.digest(payload), opener=opener)
        with self.assertRaisesRegex(installer.InstallError, "selected identity"):
            installer.release_asset("disktest", tag, "0" * 64, opener=opener)

    def test_actual_cli_preview_apply_and_safe_version_route(self):
        target = self.root / "cli prefix"
        arguments = [sys.executable, "-B", str(ROOT / "install.py"), "--prefix", str(target), "--source", str(self.source), "--json"]
        preview = subprocess.run(arguments, capture_output=True, text=True, timeout=5)
        self.assertEqual(preview.returncode, 0, preview.stderr)
        self.assertEqual(json.loads(preview.stdout)["status"], "preview")
        self.assertFalse(target.exists())
        applied = subprocess.run(arguments + ["--apply"], capture_output=True, text=True, timeout=5)
        self.assertEqual(applied.returncode, 0, applied.stderr)
        self.assertEqual(json.loads(applied.stdout)["status"], "committed")
        result = subprocess.run([str(target / "bin/disktest"), "--version"], capture_output=True, text=True, timeout=5)
        self.assertEqual(result.returncode, 7, result.stderr)
        self.assertEqual(json.loads(result.stdout), ["--version"])

    def test_wrong_or_unavailable_interpreter_does_not_activate(self):
        with self.assertRaises((installer.InstallError, FileNotFoundError)):
            installer.interpreter_path(str(self.root / "missing"))
        with self.assertRaises(installer.InstallError):
            installer.interpreter_path("/bin/false")


if __name__ == "__main__":
    unittest.main()
