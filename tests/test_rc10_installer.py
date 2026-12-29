"""RC10 installation contract using disposable prefixes and a reduced fixture.

The runtime fixture only emits a literal version. Nothing selects a drive,
accesses operator preferences, changes the real PATH or edits actual shell files.
"""
import hashlib
import json
import os
from pathlib import Path
import pty
import re
import select
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock
import zipfile

from support.installation import installer, ROOT


class RC10InstallerTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="rc10-install-")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.prefix = self.root / "bench prefix"
        self.source = self.root / "candidate"
        (self.source / "tools").mkdir(parents=True)
        shutil.copyfile(ROOT / "tools/disktest_launcher.py", self.source / "tools/disktest_launcher.py")
        shutil.copyfile(ROOT / "tools/inventory_custody.py", self.source / "tools/inventory_custody.py")
        self.runtime("0.9.0-rc.10")
        shutil.copyfile(ROOT / "install.py", self.source / "install.py")
        self.unrelated = self.root / "unrelated.txt"
        self.unrelated.write_bytes(b"operator evidence")

    def runtime(self, version):
        (self.source / "run.py").write_text("VERSION=%r\nprint('disktest '+VERSION)\n" % version)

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

    def archive(self):
        # Independent small package writer, using the documented member/hash
        # contract rather than the production builder or unpack helper.
        version = "0.9.0-rc.10"
        top = "DiskTest-" + version + "-python/"
        files = {path.relative_to(self.source).as_posix(): path.read_bytes()
                 for path in self.source.rglob("*") if path.is_file()}
        def sha(data):
            return hashlib.sha256(data).hexdigest()
        manifest = {"schema": 1, "version": version,
                    "runtime_sha256": sha(files["run.py"]),
                    "files": [{"path": name, "sha256": sha(data), "bytes": len(data), "mode": "100644"}
                              for name, data in sorted(files.items())]}
        files["RELEASE_MANIFEST.json"] = json.dumps(manifest).encode("utf-8")
        files["SHA256SUMS"] = "".join(sha(files[name]) + "  " + name + "\n" for name in sorted(files)).encode("utf-8")
        path = self.root / "archive with spaces.zip"
        with zipfile.ZipFile(path, "w") as archive:
            for name, data in files.items():
                archive.writestr(top + name, data)
        return path, sha(path.read_bytes())

    def test_portable_preview_and_installed_commands_survive_a_move(self):
        import shlex
        self.prefix = self.root / "bench's portable copy"
        args = [sys.executable, "-I", "-S", "-B", str(self.source / "install.py"),
                "install", "--scope", "portable", "--prefix", str(self.prefix)]
        def invoke(command):
            run = subprocess.run(command, cwd=self.root, capture_output=True, text=True, timeout=25)
            self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
            return run.stdout

        preview = invoke(args)
        self.assertFalse(self.prefix.exists())
        self.assertIn("Preview only", preview)
        self.assertNotIn("Check installation:", preview)
        applied = invoke(args + ["--apply"])
        for label, suffix, command in (("Check installation", "disktest", ["--version"]),
                                       ("Manage installation", "disktest-manage", ["status"])):
            line = next((line for line in applied.splitlines() if line.startswith(label + ": ")), "")
            self.assertEqual(shlex.split(line.partition(": ")[2]), [str(self.prefix / "bin" / suffix)] + command)
            invoke(shlex.split(line.partition(": ")[2]))
        moved = self.root / "moved prefix"
        self.prefix.rename(moved)
        self.assertIn("0.9.0-rc.10", invoke([str(moved / "bin/disktest"), "--version"]))
        status = json.loads(invoke([str(moved / "bin/disktest-manage"), "status", "--json"]))
        self.assertEqual(status["prefix"], str(moved))
        self.assertEqual(status["products"][0]["state"], "record-matches")
        self.assertFalse(self.prefix.exists())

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

    def test_repair_exact_mode_drift(self):
        self.install()
        entry = self.prefix / "bin/disktest"
        original = entry.read_bytes()
        entry.chmod(0o644)
        preview = self.command("repair", "--source", str(self.source))
        row = next(row for row in preview["actions"] if row["path"] == str(entry))
        self.assertEqual(row["action"], "replace")
        self.assertEqual(entry.stat().st_mode & 0o777, 0o644)
        self.assertTrue(self.command("repair", "--source", str(self.source), "--apply")["verified"])
        self.assertEqual(entry.stat().st_mode & 0o777, 0o755)
        self.assertEqual(entry.read_bytes(), original)

    def test_repair_does_not_silently_replace_changed_bytes(self):
        self.install()
        entry = self.prefix / "bin/disktest"
        entry.write_bytes(entry.read_bytes() + b"\n# local annotation\n")
        changed = entry.read_bytes()
        refused = self.command("repair", "--source", str(self.source), "--apply", expected=2)
        self.assertIn("preserved", refused)
        self.assertEqual(entry.read_bytes(), changed)

    def test_explicit_modified_repair_retains_exact_before_image(self):
        self.install()
        entry = self.prefix / "bin/disktest"
        original = entry.read_bytes()
        changed = original + b"\n# intentional operator annotation\n"
        entry.write_bytes(changed)
        preview = self.command("repair", "--source", str(self.source), "--replace-modified")
        self.assertFalse(preview["applied"])
        row = next(row for row in preview["actions"] if row["path"] == str(entry))
        self.assertEqual(row["before_sha256"], hashlib.sha256(changed).hexdigest())
        self.assertEqual(row["after_sha256"], hashlib.sha256(original).hexdigest())
        self.assertEqual(entry.read_bytes(), changed)
        repaired = self.command("repair", "--source", str(self.source), "--replace-modified", "--apply")
        self.assertEqual(entry.read_bytes(), original)
        history = self.prefix / "share/disktools/transactions" / repaired["transaction"]
        journal = json.loads((history / "journal.json").read_bytes())
        row = next(row for row in journal["entries"] if row["path"] == str(entry))
        self.assertEqual((history / (str(row["index"]) + ".before")).read_bytes(), changed)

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
        self.assertTrue((self.prefix / prior / "run.py").is_file())

    def test_local_zip_preview_accepts_no_pin_and_enforces_any_supplied_digest(self):
        archive, sha = self.archive()
        self.assertEqual(self.command("install", "--source", str(archive))["status"], "preview")
        self.assertFalse(self.prefix.exists())
        self.command("install", "--source", str(archive), "--expected-sha256", "0" * 64, expected=2)
        self.assertFalse(self.prefix.exists())
        result = self.command("install", "--source", str(archive), "--expected-sha256", sha, "--apply")
        self.assertTrue(result["verified"])

    def test_documented_zip_entry_verifies_before_staging_and_installs(self):
        archive, sha = self.archive()
        guide = (ROOT / "docs/INSTALLATION.md").read_text()
        loader = re.search(r"-c '(# DiskTest verified ZIP entry\n.*?)' \\", guide, re.DOTALL)
        self.assertIsNotNone(loader, "The installation guide needs the exact tested, bounded ZIP entry")
        args = [sys.executable, "-I", "-S", "-B", "-c", loader.group(1), str(archive)]
        destination = ["setup", "--scope", "custom", "--prefix", str(self.prefix), "--json"]
        for digest, flags, expected in (("0" * 64, [], 2), (sha, [], 0), (sha, ["--apply"], 0)):
            result = subprocess.run(args + [digest] + destination + flags, text=True, capture_output=True, timeout=25)
            self.assertEqual(result.returncode, expected, result.stderr + result.stdout[-1500:])
            self.assertEqual(self.prefix.exists(), bool(flags))
        self.assertTrue(self.command("doctor", "--smoke", managed=True)["executables_launched"])

    def test_documented_zip_entry_interactive_confirmation_default_cancel(self):
        archive, sha = self.archive()
        guide = (ROOT / "docs/INSTALLATION.md").read_text()
        loader = re.search(r"-c '(# DiskTest verified ZIP entry\n.*?)' \\", guide, re.DOTALL).group(1)
        args = [sys.executable, "-I", "-S", "-B", "-c", loader, str(archive), sha,
                "setup", "--scope", "custom", "--prefix", str(self.prefix)]
        for answer, installed in ((b"\n", False), (b"APPLY\n", True)):
            master, slave = pty.openpty()
            process = subprocess.Popen(args, stdin=slave, stdout=slave, stderr=slave)
            try:
                os.close(slave)
                raw, answered = bytearray(), False
                deadline = time.monotonic() + 20
                while time.monotonic() < deadline:
                    if not select.select([master], [], [], 0.1)[0]:
                        if process.poll() is not None:
                            break
                        continue
                    try:
                        chunk = os.read(master, 4096)
                    except OSError:
                        break  # PTY closed on Linux.
                    if not chunk:
                        break
                    raw.extend(chunk)
                    if not answered and b"Type APPLY to commit this plan [cancel]" in raw:
                        self.assertFalse(self.prefix.exists())
                        os.write(master, answer)
                        answered = True
                self.assertTrue(answered, raw[-1000:])
                self.assertEqual(process.wait(timeout=5), 0, raw[-1000:])
                self.assertEqual(self.prefix.exists(), installed)
                self.assertIn(b"Status: committed" if installed else b"Preview only", raw)
            finally:
                os.close(master)
                if process.poll() is None:
                    process.terminate()
                    process.wait(timeout=5)

    def test_purge_only_explicit_rolled_back_history_and_preserves_unrelated(self):
        installed = self.install()
        tx = installed["transaction"]
        self.command("rollback", "--transaction", tx, "--apply")
        directory = self.prefix / "share/disktools/transactions" / tx
        self.assertTrue(directory.is_dir())
        preview = self.command("purge", "--transaction", tx)
        self.assertEqual(preview["status"], "preview")
        self.assertTrue(directory.is_dir())
        self.command("purge", "--transaction", tx, "--apply", expected=2)
        self.assertTrue(directory.is_dir())
        result = self.command("purge", "--transaction", tx, "--confirm-purge", tx, "--apply")
        self.assertEqual(result["status"], "purged")
        self.assertFalse(directory.exists())

    def test_purge_never_removes_current_complete_rollback_or_unknown_material(self):
        tx = self.install()["transaction"]
        directory = self.prefix / "share/disktools/transactions" / tx
        self.command("purge", "--transaction", tx, "--confirm-purge", tx, "--apply", expected=2)
        self.assertTrue(directory.is_dir())
        self.command("rollback", "--transaction", tx, "--apply")
        unknown = directory / "operator.txt"
        unknown.write_bytes(b"retained note")
        self.command("purge", "--transaction", tx, "--confirm-purge", tx, "--apply", expected=2)
        self.assertEqual(unknown.read_bytes(), b"retained note")

    def test_interrupted_purge_remains_visible_and_never_claims_complete(self):
        tx = self.install()["transaction"]
        self.command("rollback", "--transaction", tx, "--apply")
        with installer.Transaction(self.prefix) as transaction:
            with mock.patch.object(installer, "durable_unlink", side_effect=OSError("fixture interruption")):
                with self.assertRaisesRegex(installer.InstallError, "purge incomplete"):
                    transaction.purge_history(tx, ["disktest"], apply=True, confirmation=tx)
        status = self.command("status", expected=2)
        self.assertEqual(status["status"], "attention")
        pending = status["pending_history_purges"]
        self.assertEqual(len(pending), 1)
        self.assertTrue((Path(pending[0]) / "journal.json").is_file())

    def test_managed_waiting_process_is_observed_and_maintenance_deferred(self):
        (self.source / "run.py").write_text(
            "VERSION='0.9.0-rc.10'\nimport sys,time\n"
            "if '--fixture-wait' in sys.argv:\n    print('ready',flush=True)\n    time.sleep(20)\n"
            "else:\n    print('disktest '+VERSION)\n")
        installed = self.install()
        process = subprocess.Popen([str(self.prefix / "bin/disktest"), "--fixture-wait"],
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        try:
            self.assertTrue(select.select([process.stdout], [], [], 5)[0], "Managed fixture failed to start")
            self.assertEqual(process.stdout.readline().strip(), "ready")
            self.assertIsNone(process.poll())
            status = self.command("status")
            self.assertIn("active managed process " + str(process.pid), status["products"][0]["managed_process_observation"])
            self.command("reinstall", "--source", str(self.source), "--apply", expected=2)
            self.command("uninstall", "--apply", expected=2)
            self.command("rollback", "--transaction", installed["transaction"], "--apply", expected=2)
            self.assertIsNone(process.poll())
        finally:
            if process.poll() is None:
                process.terminate()
            process.communicate(timeout=5)
