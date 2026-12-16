"""Installer mutations are isolated to temporary owned prefixes and startup files."""
import contextlib
import json
import io
import os
from pathlib import Path
import subprocess
import shutil
import sys
import unittest
from unittest import mock
import zipfile

from support.installation import ROOT, installer, InstallFixture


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

    def test_preview_names_real_pending_record_and_does_not_mutate(self):
        path = self.prefix / "a"
        path.write_bytes(b"before")
        program = """import importlib.util,os,sys
from pathlib import Path
s=importlib.util.spec_from_file_location('installer',sys.argv[1]); m=importlib.util.module_from_spec(s); sys.modules[s.name]=m; s.loader.exec_module(m)
p=Path(sys.argv[2]); a=m.Action(p/'a',b'after',0o644,m.file_hash(p/'a'),'disktest','test')
with m.Transaction(p) as t: t.apply([a],['disktest'],lambda *_:os._exit(37))
"""
        result = subprocess.run([sys.executable, "-I", "-S", "-c", program, str(ROOT / "install.py"), str(self.prefix)], capture_output=True, timeout=10)
        self.assertEqual(result.returncode, 37, result.stderr)
        files = lambda: {str(p.relative_to(self.prefix)): p.read_bytes() for p in self.prefix.rglob("*") if p.is_file()}
        before = files()
        command = [sys.executable, "-I", "-S", str(ROOT / "install.py"), "recover", "--scope", "custom", "--prefix", str(self.prefix)]
        preview = subprocess.run(command, capture_output=True, text=True, timeout=10)
        self.assertEqual(preview.returncode, 0, preview.stderr)
        document = json.loads(preview.stdout)
        self.assertFalse(document["writes_performed"])
        self.assertEqual(document["journal_status"], "applying")
        self.assertEqual(document["transaction"], json.loads(before["share/disktools/active.json"])["id"])
        self.assertEqual(document["scope"], "custom")
        self.assertEqual(before, files())
        result = subprocess.run(command + ["--apply"], capture_output=True, text=True, timeout=10)
        self.assertEqual(json.loads(result.stdout)["status"], "rolled-back")
        self.assertEqual(path.read_bytes(), b"before")
        self.assertFalse((self.prefix / "share/disktools/active.json").exists())

    def test_empty_recovery_preview_no_directory_or_lock_and_does_not_imply_apply(self):
        prefix = self.root / "not-created"
        report = installer.Transaction(prefix).preview_recovery()
        self.assertIsNone(report["transaction"])
        self.assertEqual(report["journal_status"], "none-observed")
        self.assertFalse(prefix.exists())
        self.assertIn("no --apply", report["next"])

    def test_named_recovery_preview_refuses_invalid_or_missing_record(self):
        with self.assertRaises(installer.InstallError):
            installer.Transaction(self.prefix).preview_recovery("../other", rollback=True)
        with self.assertRaises(installer.InstallError):
            installer.Transaction(self.prefix).preview_recovery("20261207T000000Z-abcdef123456", rollback=True)
        self.assertFalse((self.prefix / "share").exists())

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
    def test_trusted_system_manager_accepts_only_the_reviewed_archive_as_data(self):
        files = {path.relative_to(self.source).as_posix(): path.read_bytes()
                 for path in self.source.rglob("*") if path.is_file()}
        files["install.py"] = b'raise AssertionError("Archive installer must not run during preview")\n'
        records = [{"path": name, "sha256": installer.digest(data), "bytes": len(data), "mode": "100644"}
                   for name, data in files.items()]
        files["RELEASE_MANIFEST.json"] = installer.json_bytes({"schema": 1, "version": "0.9.0", "files": records,
                                                              "runtime_sha256": installer.digest(files["run.py"])})
        files["SHA256SUMS"] = "".join(installer.digest(data) + "  " + name + "\n"
                                     for name, data in sorted(files.items())).encode("utf-8")
        download = self.root / "user download"
        download.mkdir()
        package = download / "DiskTest release.zip"
        with zipfile.ZipFile(package, "w") as archive:
            for name, data in files.items():
                archive.writestr("DiskTest-0.9.0-python/" + name, data)
        expected = installer.digest(package.read_bytes())

        def ownership(path):
            path = Path(path)
            if download in path.parents or path == self.source:
                raise installer.InstallError("Fixture path is not administrator-controlled")
            return path

        run = subprocess.run

        def interpreter_only(command, **options):
            self.assertEqual(command, [self.python, "-I", "-S", "-c",
                                       "import json,sys; print(json.dumps(list(sys.version_info[:2])))"])
            return run(command, **options)

        argv = ["setup", "--scope", "system", "--prefix", str(self.prefix), "--json"]
        for source, checksum, status, error in (
                (package, expected, 0, None), (package, "0" * 64, 2, "differs from expected SHA-256"),
                (package, None, 2, "independently selected"),
                (self.source, None, 2, "administrator-controlled")):
            with self.subTest(source=source, checksum=checksum):
                args = argv + ["--source", str(source)]
                if checksum:
                    args += ["--expected-sha256", checksum]
                stdout, stderr = io.StringIO(), io.StringIO()
                with mock.patch.object(installer.os, "geteuid", return_value=0), \
                        mock.patch.object(installer, "checked_path", side_effect=ownership), \
                        mock.patch.object(installer.subprocess, "run", side_effect=interpreter_only) as invoked, \
                        contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                    self.assertEqual(installer.main(args), status, stderr.getvalue())
                self.assertEqual(list(self.prefix.iterdir()), [])
                self.assertEqual(invoked.call_count, int(error is None))
                if error:
                    self.assertIn(error, stderr.getvalue())
                else:
                    preview = json.loads(stdout.getvalue())
                    self.assertEqual(preview["selected_products"][0]["selected_version"], "0.9.0")
                    self.assertFalse(preview["applied"] or preview["writes_performed"])

    def test_source_archive_acquisition_is_separately_bounded(self):
        path = self.root / "source.zip"
        path.write_bytes(b"0123456789ab")
        with mock.patch.object(installer,"MAX_FILE",8), mock.patch.object(installer,"MAX_SOURCE_ARCHIVE",16):
            with self.assertRaises(installer.InstallError):
                installer.read_file(path)
            self.assertEqual(installer.read_file(path,limit=installer.MAX_SOURCE_ARCHIVE),path.read_bytes())
            path.write_bytes(b"x"*17)
            with self.assertRaises(installer.InstallError):
                installer.read_file(path,limit=installer.MAX_SOURCE_ARCHIVE)
            with self.assertRaisesRegex(installer.InstallError,"acquisition size"):
                installer.unpack_disktest(b"x"*17,self.root/"unpack")
            with self.assertRaises(installer.InstallError):
                installer.read_file(path,limit=17)

    def test_member_and_expanded_bounds_independent_of_source_acquisition(self):
        def bundle(entries):
            stream=io.BytesIO()
            with zipfile.ZipFile(stream,"w") as z:
                for name,data in entries:z.writestr(name,data)
            return stream.getvalue()
        with mock.patch.object(installer,"MAX_FILE",8), mock.patch.object(installer,"MAX_EXPANDED_ARCHIVE",12), \
             mock.patch.object(installer,"MAX_ARCHIVE_MEMBERS",3):
            self.assertEqual(installer.safe_members(bundle([("a",b"x"*6),("b",b"y"*6)])),
                             {"a":b"x"*6,"b":b"y"*6})
            for entries in ([("a",b"x"*9)], [("a",b"x"*7),("b",b"y"*7)],
                            [("a",b""),("b",b""),("c",b""),("d",b"")]):
                with self.subTest(entries=entries), self.assertRaises(installer.InstallError):
                    installer.safe_members(bundle(entries))

    def setUp(self):
        super().setUp()
        self.source = self.root / "source"
        (self.source / "tools").mkdir(parents=True)
        (self.source / "run.py").write_text("VERSION='0.9.0'\nimport sys,json\nprint(json.dumps(sys.argv[1:]))\nsys.exit(7)\n")
        shutil.copyfile(ROOT / "tools/disktest_launcher.py", self.source / "tools/disktest_launcher.py")
        shutil.copyfile(ROOT / "source/disktest/inventory_custody.py", self.source / "tools/inventory_custody.py")
        self.python = str(Path(sys.executable).resolve())
        self.companion = ROOT / "releases/alsblk/2.0.0/lsblk-auto-2.0.zip"

    def apply(self, planner, products=("disktest",)):
        with installer.Transaction(self.prefix) as transaction:
            return transaction.apply(planner.actions, products)

    def install(self, **kwargs):
        planner = installer.Planner(self.prefix)
        planner.install_disktest(self.source, self.python, **kwargs)
        return self.apply(planner)

    def observe_status(self, prefix=None, expected=0, extra=()):
        result = subprocess.run([sys.executable, "-I", "-S", str(ROOT / "install.py"), "status",
                                 "--prefix", str(prefix or self.prefix), "--product", "both", "--json"] + list(extra),
                                capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, expected, result.stderr + result.stdout[-1000:])
        return json.loads(result.stdout)

    def test_status_without_installation_has_no_writes_or_lock(self):
        missing = self.root / "not-created"
        result = self.observe_status(missing)
        self.assertEqual(result["status"], "observed")
        self.assertTrue(all(row["state"] == "not-installed" for row in result["products"]))
        self.assertFalse(result["writes_performed"] or result["physical_target_accessed"] or result["executables_launched"])
        self.assertFalse(missing.exists())

    def test_status_reports_actual_managed_drift_and_active_record_without_repair(self):
        shell = self.root / "startup"
        shell.write_text("# user's existing text\n")
        installed = self.install(shell_files=(("bash", shell),))
        evidence = self.observe_status()
        product = evidence["products"][0]
        self.assertEqual(product["version"], "0.9.0")
        self.assertEqual(product["state"], "record-matches")
        self.assertEqual(product["core_inventory"], "auto")
        self.assertEqual(product["shell_blocks"][0]["state"], "record-matches")
        entry = self.prefix / "bin/disktest"
        before = entry.read_bytes()
        entry.chmod(0o700)
        shell_state = shell.read_bytes() + b"# unrelated addition\n"
        shell.write_bytes(shell_state)
        active = self.prefix / "share/disktools/active.json"
        installer.atomic_write(active, installer.json_bytes({"schema": 1, "id": installed["transaction"]}), 0o600)
        active_before = active.read_bytes()
        result = self.observe_status(expected=2)
        self.assertEqual(result["status"], "attention")
        self.assertEqual(result["active_transaction"]["transaction"], installed["transaction"])
        self.assertEqual(result["products"][0]["state"], "drift-or-unavailable")
        row = next(row for row in result["products"][0]["files"] if row["path"] == str(entry))
        self.assertEqual(row["state"], "changed-mode")
        self.assertEqual(result["products"][0]["shell_blocks"][0]["state"], "record-matches")
        self.assertEqual((entry.read_bytes(), entry.stat().st_mode & 0o777, shell.read_bytes(), active.read_bytes()),
                         (before, 0o700, shell_state, active_before))

    def test_status_refuses_invalid_manifest_and_nonregular_files_without_hanging(self):
        manifest = self.prefix / "share/disktools/disktest.json"
        manifest.parent.mkdir(parents=True)
        manifest.write_text("[]")
        result = self.observe_status(expected=2)
        self.assertEqual(result["products"][0]["state"], "manifest-unavailable")
        self.assertEqual(manifest.read_text(), "[]")
        manifest.unlink()
        os.mkfifo(str(manifest), 0o600)
        result = self.observe_status(expected=2)
        self.assertEqual(result["products"][0]["state"], "manifest-unavailable")
        self.assertTrue(manifest.exists())

    def test_status_rejects_ambiguous_and_deeply_nested_ownership_json(self):
        self.install()
        manifest = self.prefix / "share/disktools/disktest.json"
        original = manifest.read_text()
        invalid = (
            '{"version":"ambiguous",' + original[1:],
            '{"unused":NaN,' + original[1:],
            '{"unused":1e999,' + original[1:],
            '{"unused":' + '[' * 1100 + '0' + ']' * 1100 + ',' + original[1:],
        )
        for raw in invalid:
            with self.subTest(prefix=raw[:40]):
                manifest.write_text(raw)
                result = self.observe_status(expected=2)
                self.assertEqual(result["products"][0]["state"], "manifest-unavailable")
                self.assertEqual(manifest.read_text(), raw)

    def test_status_does_not_hide_an_entrypoint_omitted_from_ownership(self):
        self.install()
        manifest = self.prefix / "share/disktools/disktest.json"
        value = json.loads(manifest.read_text())
        del value["files"]["bin/disktest"]
        manifest.write_bytes(installer.json_bytes(value))
        entry = self.prefix / "bin/disktest"
        entry.write_bytes(b"unrecorded replacement")
        result = self.observe_status(expected=2)
        self.assertEqual(result["products"][0]["state"], "manifest-unavailable")
        self.assertEqual(entry.read_bytes(), b"unrecorded replacement")

    def test_status_does_not_combine_mode_and_hash_across_a_concurrent_edit(self):
        self.install()
        entry = self.prefix / "bin/disktest"
        original_open = installer.os.open

        def change_permissions_before_open(path, flags, *args, **kwargs):
            if str(path) == str(entry):
                entry.chmod(0o700)
            return original_open(path, flags, *args, **kwargs)

        with mock.patch.object(installer.os, "open", side_effect=change_permissions_before_open):
            result = installer.Planner(self.prefix).status("disktest")
        row = next(row for row in result["files"] if row["path"] == str(entry))
        self.assertIn(row["state"], ("unavailable", "changed-mode"))
        self.assertEqual(result["state"], "drift-or-unavailable")

    def test_status_rejects_malformed_active_records_without_recovery(self):
        active = self.prefix / "share/disktools/active.json"
        active.parent.mkdir(parents=True)
        transaction = "20261206T120000Z-0123456789ab"
        for raw in (
                json.dumps({"schema": True, "id": transaction}),
                '{"schema":0,"schema":1,"id":' + json.dumps(transaction) + '}',
                '{"schema":1,"id":' + json.dumps(transaction) + ',"unused":Infinity}'):
            with self.subTest(raw=raw):
                active.write_text(raw)
                result = self.observe_status(expected=2)
                self.assertEqual(result["active_transaction"]["state"], "unavailable")
                self.assertEqual(active.read_text(), raw)
        self.assertFalse((active.parent / "install.lock").exists())

    def test_status_reports_missing_bytes_shell_and_nonregular_drift(self):
        shell = self.root / "startup"
        shell.write_text("# preexisting text\n")
        self.install(shell_files=(("bash", shell),))
        entry = self.prefix / "bin/disktest"
        inventory = self.prefix / "bin/disktest-inventory"
        entry.write_bytes(b"local replacement")
        inventory.unlink()
        shell.write_text("# managed block was removed\n")
        result = self.observe_status(expected=2)["products"][0]
        states = {row["path"]: row["state"] for row in result["files"]}
        self.assertEqual(states[str(entry)], "changed-bytes")
        self.assertEqual(states[str(inventory)], "missing")
        self.assertEqual(result["shell_blocks"][0]["state"], "changed-or-unavailable")

        entry.unlink()
        entry.symlink_to(shell)
        os.mkfifo(str(inventory), 0o600)
        shell.unlink()
        os.mkfifo(str(shell), 0o600)
        result = self.observe_status(expected=2)["products"][0]
        states = {row["path"]: row["state"] for row in result["files"]}
        self.assertEqual(states[str(entry)], "unavailable")
        self.assertEqual(states[str(inventory)], "unavailable")
        self.assertEqual(result["shell_blocks"][0]["state"], "changed-or-unavailable")
        self.assertTrue(entry.is_symlink())

    def test_status_does_not_enter_execution_download_or_mutation_routes(self):
        self.install()
        output = io.StringIO()
        with contextlib.ExitStack() as stack:
            for owner, attribute in ((installer, "Transaction"), (installer, "atomic_write"),
                                     (installer, "interpreter_path"), (installer.subprocess, "run"),
                                     (installer.subprocess, "Popen"), (installer.urllib.request, "urlopen"),
                                     (installer.tempfile, "TemporaryDirectory")):
                stack.enter_context(mock.patch.object(owner, attribute,
                    side_effect=AssertionError("Status entered " + attribute)))
            stack.enter_context(contextlib.redirect_stdout(output))
            code = installer.main(["status", "--prefix", str(self.prefix), "--json",
                                   "--interpreter", str(self.root / "unavailable-interpreter")])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(output.getvalue())["status"], "observed")

    def test_status_unmanaged_entry_is_not_executed_and_apply_is_rejected(self):
        marker = self.root / "unmanaged-ran"
        entry = self.prefix / "bin/disktest"
        entry.parent.mkdir()
        entry.write_text("#!/bin/sh\ntouch %s\n" % str(marker))
        entry.chmod(0o755)
        result = self.observe_status(expected=2)
        self.assertEqual(result["products"][0]["state"], "unmanaged-entrypoints")
        self.assertFalse(marker.exists())
        denied = subprocess.run([sys.executable, "-I", "-S", str(ROOT / "install.py"), "status",
                                 "--prefix", str(self.prefix), "--apply"], capture_output=True, text=True, timeout=10)
        self.assertEqual(denied.returncode, 2)
        self.assertFalse((self.prefix / "share").exists())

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
        with (self.source / "run.py").open("a") as stream:
            stream.write("# changed exact runtime identity\n")
        self.install()
        new = json.loads((self.prefix / "share/disktools/disktest.json").read_bytes())
        self.assertNotEqual(old["active_version_directory"], new["active_version_directory"])
        self.assertTrue((self.prefix / old["active_version_directory"] / "run.py").is_file())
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
        path = self.prefix / manifest["active_version_directory"] / "run.py"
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
        preview = subprocess.run(arguments, capture_output=True, text=True, timeout=10)
        self.assertEqual(preview.returncode, 0, preview.stderr)
        self.assertEqual(json.loads(preview.stdout)["status"], "preview")
        self.assertFalse(target.exists())
        # Existing fixture intentionally exits 7 for --version. Installation
        # must roll it back instead of claiming a successful activation.
        failed = subprocess.run(arguments + ["--apply"], capture_output=True, text=True, timeout=10)
        self.assertNotEqual(failed.returncode, 0)
        self.assertIn("Actual installed entry", failed.stderr)
        self.assertFalse((target / "bin/disktest").exists())
        pending = installer.observe_status(target, "custom", ["disktest"])
        self.assertEqual(pending["active_transaction"]["state"], "none-observed")
        self.assertEqual(pending["products"][0]["state"], "not-installed")
        with self.subTest(verification="rejected"):
            self.assertEqual(list(target.rglob("*.pyc")), [], "Rollback left unrecorded launcher bytecode")
        # Repair the deliberately simulated source entry, then verify commit.
        (self.source / "run.py").write_text("VERSION='0.9.0'\nimport sys\nprint('disktest '+VERSION)\n")
        applied = subprocess.run(arguments + ["--apply"], capture_output=True, text=True, timeout=10)
        self.assertEqual(applied.returncode, 0, applied.stderr)
        result = json.loads(applied.stdout)
        self.assertEqual(result["status"], "committed")
        self.assertTrue(result["verified"])
        self.assertEqual(result["active_version"], "0.9.0")
        result = subprocess.run([str(target / "bin/disktest-manage"), "doctor", "--smoke", "--json"], capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(json.loads(result.stdout)["executables_launched"])
        with self.subTest(verification="accepted"):
            self.assertEqual(list(target.rglob("*.pyc")), [], "Version verification wrote outside the installed manifest")

    def test_preview_displays_scope_versions_and_actual_path_resolution(self):
        args = [sys.executable, "-I", "-S", str(ROOT / "install.py"), "install", "--scope", "custom", "--prefix", str(self.prefix),
                "--source", str(self.source), "--native-inventory", "--disktest-shell", "none"]
        result = subprocess.run(args, capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Scope: custom", result.stdout)
        self.assertIn("recorded version: none | selected version: 0.9.0", result.stdout)
        self.assertFalse((self.prefix / "bin").exists())
        self.install()
        result = subprocess.run(args, capture_output=True, text=True, timeout=15)
        self.assertIn("recorded version: 0.9.0 | selected version: 0.9.0", result.stdout)
        env = dict(os.environ, PATH=str(self.prefix / "bin") + os.pathsep + os.defpath)
        result = subprocess.run([sys.executable, "-I", "-S", str(ROOT / "install.py"), "status", "--scope", "custom", "--prefix", str(self.prefix)],
                                env=env, capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Scope: custom", result.stdout)
        self.assertIn("Recorded provider: native inventory", result.stdout)
        self.assertIn("PATH: " + json.dumps(str(self.prefix / "bin/disktest"), ensure_ascii=True), result.stdout)

    def test_uninstall_uses_recorded_ownership_even_if_runtime_interpreter_is_missing(self):
        self.install()
        log = self.prefix / "operator.log"
        preferences = self.prefix / "preferences.json"
        log.write_bytes(b"operator log stays\n")
        preferences.write_bytes(b"{\"operator\":true}\n")
        bad_archive = self.root / "not-a-source.zip"
        bad_archive.write_bytes(b"not a ZIP")
        args = [sys.executable, "-I", "-S", str(ROOT / "install.py"), "uninstall", "--scope", "custom", "--prefix", str(self.prefix),
                "--source", str(bad_archive), "--interpreter", str(self.root / "unavailable-interpreter")]
        preview = subprocess.run(args, capture_output=True, text=True, timeout=15)
        self.assertEqual(preview.returncode, 0, preview.stderr)
        self.assertIn("Python: not required to remove recorded files", preview.stdout)
        self.assertTrue((self.prefix / "bin/disktest").is_file())
        applied = subprocess.run(args + ["--apply"], capture_output=True, text=True, timeout=15)
        self.assertEqual(applied.returncode, 0, applied.stderr)
        self.assertFalse((self.prefix / "bin/disktest").exists())
        self.assertEqual(log.read_bytes(), b"operator log stays\n")
        self.assertEqual(preferences.read_bytes(), b"{\"operator\":true}\n")

    @unittest.skipIf(os.geteuid() == 0, "permission refusal requires ordinary-account filesystem semantics")
    def test_readonly_prefix_apply_refuses_with_remedy_and_no_created_files(self):
        self.prefix.chmod(0o500)
        try:
            args = [sys.executable, "-I", "-S", str(ROOT / "install.py"), "install", "--scope", "custom", "--prefix", str(self.prefix),
                    "--source", str(self.source), "--no-inventory", "--disktest-shell", "none", "--apply", "--json"]
            denied = subprocess.run(args, capture_output=True, text=True, timeout=15)
            self.assertEqual(denied.returncode, 2, denied.stdout)
            self.assertFalse(denied.stdout)
            self.assertIn("Permission denied", denied.stderr)
            self.assertIn("Choose a writable owned", denied.stderr)
            self.assertIn("Check status and pending recovery", denied.stderr)
            self.assertFalse(list(self.prefix.iterdir()))
        finally:
            self.prefix.chmod(0o700)

    def test_wrong_or_unavailable_interpreter_does_not_activate(self):
        with self.assertRaises((installer.InstallError, FileNotFoundError)):
            installer.interpreter_path(str(self.root / "missing"))
        with self.assertRaises(installer.InstallError):
            installer.interpreter_path("/bin/false")


if __name__ == "__main__":
    unittest.main()
