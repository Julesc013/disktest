"""Black-box setup contract. Only disposable homes and a recording backend."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from fixture_release import synthetic

SOURCE = Path(__file__).resolve().parents[3] / "source/alsblk/alsblk.py"


class Maintenance(unittest.TestCase):
    def setUp(self):
        self.assertNotEqual(os.geteuid(), 0)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name) / "home ü"
        self.home.mkdir()
        self.exe = self.home / ".local/bin/alsblk"
        self.store = self.home / ".local/share/alsblk"
        self.file = self.home / "media.py"
        self.file.write_bytes(SOURCE.read_bytes())
        self.backend = self.home / "fake-lsblk"
        self.backend.write_text('#!/bin/sh\nprintf "%s\\n" "$@" > "$HOME/seen"\nexit 17\n')
        self.backend.chmod(0o755)
        self.env = dict(HOME=str(self.home), ALSBLK_REAL=str(self.backend),
                        PATH=os.environ["PATH"], LC_ALL="C.UTF-8")
        config = self.home / ".config/alsblk/alsblk.conf"
        config.parent.mkdir(parents=True)
        config.write_text("deliberately invalid\n")

    def invoke(self, *args, media=None):
        return subprocess.run([sys.executable, "-IBS", str(media or self.file), *args],
                              env=self.env, cwd=self.home.parent, input=b"",
                              capture_output=True, timeout=10)

    def setup_cmd(self, *args, code=0, media=None):
        run = self.invoke("--auto-setup", *args, "--json", media=media)
        self.assertEqual(run.returncode, code, (args, run.stdout, run.stderr))
        self.assertFalse((self.home / "seen").exists())
        answer = json.loads(run.stdout)
        for field in ("schema", "action", "outcome", "scope", "active", "proposed",
                      "integrity", "origin", "changes", "retained", "blockers", "next"):
            self.assertIn(field, answer)
        return answer

    def test_operands_stay_native(self):
        for verb in ("install uninstall upgrade update status version help repair recover "
                     "rollback verify setup check remove").split() + ["--", "--help", "--version"]:
            result = self.invoke(verb, "setup")
            self.assertEqual(result.returncode, 17)
            self.assertEqual((self.home / "seen").read_text().splitlines(), [verb, "setup"])
        self.assertFalse(self.store.exists())

    def test_only_explicit_setup_and_consent(self):
        self.assertEqual(self.invoke("--auto-setup").returncode, 0)
        self.assertEqual(self.invoke("--auto-setup", "install").returncode, 0)
        self.assertEqual(self.setup_cmd("install")["outcome"], "preview")
        self.setup_cmd("install", "--apply", "--dry-run", code=2)
        self.setup_cmd("update", "--apply", code=2)
        self.assertFalse(self.exe.parent.exists())
        self.assertFalse(self.store.exists())
        self.env["LSBLK_AUTO_ACTIVE"] = "lsblk-auto-v2"
        self.assertNotEqual(self.invoke("--auto-setup", "install", "--apply").returncode, 0)
        self.assertFalse(self.store.exists())

    def test_portable_lifecycle(self):
        self.setup_cmd("verify", code=3)
        self.assertEqual(self.setup_cmd("install", "--user", "--apply")["outcome"], "applied")
        self.assertEqual(self.exe.read_bytes(), self.file.read_bytes())
        self.assertFalse(os.path.isabs(os.readlink(self.exe)))
        self.file.unlink()
        status = self.setup_cmd("status", media=self.exe)
        self.assertEqual(status["active"], status["copies"]["user"]["active"])
        self.assertEqual(status["integrity"], "ok")
        self.setup_cmd("verify", media=self.exe)
        self.assertEqual(self.setup_cmd("install", "--apply", media=self.exe)["outcome"], "unchanged")
        self.setup_cmd("rollback", "--apply", code=3, media=self.exe)
        self.setup_cmd("uninstall", "--apply", media=self.exe)
        self.assertFalse(self.exe.is_symlink())
        self.assertTrue((self.home / ".config/alsblk/alsblk.conf").exists())

    def test_unknown_legacy_and_edited_files_survive(self):
        self.exe.parent.mkdir(parents=True)
        link = "../share/alsblk/" + "1" * 64 + ".py"
        self.exe.symlink_to(link)
        self.assertIn("2.1", str(self.setup_cmd("install", "--apply", code=3)))
        self.assertEqual(os.readlink(self.exe), link)
        self.exe.unlink()
        self.setup_cmd("install", "--apply")
        self.exe.write_text("edited")
        for action in ("verify", "install", "uninstall"):
            self.setup_cmd(action, "--apply", code=3)
        self.assertEqual(self.exe.read_text(), "edited")

    def test_upgrade_and_swap(self):
        self.setup_cmd("install", "--apply")
        first = self.exe.resolve()
        for version in ("8.0.0", "9.0.0"):
            self.file.write_bytes(synthetic(SOURCE.read_bytes(), version))
            self.setup_cmd("install", "--apply")
            selected = self.exe.resolve()
            self.assertNotEqual(selected, first)
            self.setup_cmd("rollback", "--apply")
            self.assertNotEqual(self.exe.resolve(), selected)
            self.setup_cmd("rollback", "--apply")
            self.assertEqual(self.exe.resolve(), selected)
            self.setup_cmd("install", "--apply", code=3, media=SOURCE)
        self.assertFalse(first.exists())
        self.assertEqual(len(list(self.store.glob("versions/*/alsblk.py"))), 2)
        self.file.write_bytes(self.file.read_bytes() + b"\n# same version, changed file\n")
        self.setup_cmd("install", "--apply", code=3)

    def test_upgrade_requires_existing_install_and_accepts_release_after_candidate(self):
        self.setup_cmd("upgrade", "--user", "--apply", code=3)
        self.assertFalse(self.store.exists())
        self.setup_cmd("install", "--user", "--apply")
        old = self.exe.read_bytes()
        self.file.write_bytes(synthetic(old))
        self.setup_cmd("upgrade", "--user", "--sha256", "1" * 64, "--apply", code=3)
        self.assertEqual(self.exe.read_bytes(), old)
        self.assertEqual(self.setup_cmd("upgrade", "--user")["outcome"], "preview")
        self.assertEqual(self.exe.read_bytes(), old)
        self.assertEqual(self.setup_cmd("upgrade", "--user", "--apply")["outcome"], "applied")
        self.assertEqual(self.exe.read_bytes(), self.file.read_bytes())
        self.setup_cmd("upgrade", "--user", "--apply", code=3, media=SOURCE)
        self.setup_cmd("rollback", "--user", "--apply")
        self.assertEqual(self.exe.read_bytes(), old)
        self.setup_cmd("upgrade", "--user", "--apply")
        self.assertEqual(self.exe.read_bytes(), self.file.read_bytes())
        self.assertEqual(len(list(self.store.glob("versions/*/alsblk.py"))), 2)

    def test_offline_commands_on_ascii_streams_and_non_ascii_paths(self):
        for args, marker in ((["--usage"], b"Adaptive List Block Devices"),
                             (["--auto-help"], b"Adaptive List Block Devices"),
                             (["--about"], b"media.py"),
                             (["--setup", "status"], b"inspected"),
                             (["--setup", "install", "--user", "--apply"], b"applied"),
                             (["--setup", "verify", "--user"], b"verified")):
            with self.subTest(args=args):
                # -I ignores PYTHONIOENCODING. Exercise an ordinary standalone invocation.
                run = subprocess.run([sys.executable, "-BS", str(self.file), *args],
                                     env=dict(self.env, PYTHONIOENCODING="ascii"),
                                     cwd=self.home.parent, input=b"", capture_output=True, timeout=10)
                self.assertEqual(run.returncode, 0, run.stderr)
                self.assertIn(marker, run.stdout)
                self.assertTrue(run.stdout.isascii())
        self.assertEqual(self.setup_cmd("verify", "--user")["integrity"], "ok")
        self.assertFalse((self.home / "seen").exists())

    def test_action_help_and_explicit_scopes(self):
        for action in ("status", "verify", "install", "upgrade", "repair", "rollback", "recover", "uninstall"):
            run = self.invoke("--setup", action, "--help")
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertIn(b"alsblk --setup " + action.encode(), run.stdout)
        self.assertNotIn(b"--both", self.invoke("--setup", "repair", "--help").stdout)
        for args in (("upgr", "--help"), ("install", "--apply", "--help"),
                     ("upgrade", "--source", str(self.file)), ("repair", "--both"),
                     ("status", "--user", "--user"), ("repair", "--source", "--apply")):
            self.assertEqual(self.invoke("--setup", *args).returncode, 2)
        self.assertFalse(self.store.exists())
        self.assertFalse((self.home / "seen").exists())
        self.assertNotIn(b"/usr/local/bin/alsblk", self.invoke("--setup", "status", "--user").stdout)

    def test_repair_never_installs_or_upgrades_and_handles_missing_rollback(self):
        self.setup_cmd("repair", "--apply", code=3)
        self.assertFalse(self.store.exists())
        self.setup_cmd("install", "--apply")
        old = self.exe.resolve()
        prior = self.home / "old.py"
        prior.write_bytes(self.file.read_bytes())
        self.file.write_bytes(synthetic(prior.read_bytes()))
        self.assertEqual(self.setup_cmd("repair", "--apply")["outcome"], "unchanged")
        self.assertEqual(self.exe.resolve(), old)
        self.setup_cmd("upgrade", "--apply")
        active = self.exe.resolve()
        state = self.store / "state.json"
        receipt = state.read_bytes(), state.stat().st_mtime_ns
        old.unlink()
        self.assertEqual(self.setup_cmd("status", "--user")["integrity"], "damaged")
        for action in ("install", "upgrade", "uninstall", "verify", "rollback", "recover", "repair"):
            self.setup_cmd(action, "--apply", code=3)
        self.setup_cmd("repair", "--source", str(self.file), "--apply", code=3)
        self.assertFalse(old.exists())
        plan = self.setup_cmd("repair", "--source", str(prior))
        self.assertEqual(plan["outcome"], "preview")
        self.assertIn(str(old), " ".join(plan["changes"]))
        self.assertFalse(old.exists())
        self.assertEqual(self.setup_cmd("repair", "--source", str(prior), "--apply")["outcome"], "applied")
        self.assertEqual((state.read_bytes(), state.stat().st_mtime_ns), receipt)
        self.assertEqual(self.exe.resolve(), active)
        self.assertEqual(old.read_bytes(), prior.read_bytes())
        self.setup_cmd("verify")
        self.setup_cmd("rollback", "--apply")
        self.assertEqual(self.exe.resolve(), old)

    def test_repair_preflights_all_missing_files_and_preserves_edits(self):
        self.setup_cmd("install", "--apply")
        previous = self.exe.resolve()
        prior = self.home / "prior.py"
        prior.write_bytes(self.file.read_bytes())
        self.file.write_bytes(synthetic(prior.read_bytes()))
        self.setup_cmd("upgrade", "--apply")
        current = self.exe.resolve()
        previous.unlink()
        current.unlink()
        self.exe.unlink()
        self.setup_cmd("repair", "--apply", code=3)
        self.assertFalse(current.exists() or self.exe.is_symlink())
        self.setup_cmd("repair", "--source", str(prior), "--apply")
        self.assertEqual(self.exe.read_bytes(), self.file.read_bytes())
        self.assertEqual(previous.read_bytes(), prior.read_bytes())
        previous.chmod(0o644)
        current.chmod(0o744)
        self.exe.unlink()
        self.setup_cmd("repair", "--apply")
        self.setup_cmd("verify")
        self.assertEqual(self.exe.resolve(), current)
        self.assertEqual(self.setup_cmd("repair", "--apply")["outcome"], "unchanged")
        previous.write_bytes(b"local notes")
        self.setup_cmd("repair", "--source", str(prior), "--apply", code=3)
        self.assertEqual(previous.read_bytes(), b"local notes")
        self.assertEqual(current.read_bytes(), self.file.read_bytes())
