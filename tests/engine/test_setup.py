"""S01–16. Exercise the actual command in a private, Git-free directory."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
import zipfile


ROOT = Path(__file__).resolve().parents[2]
PYTHON = [sys.executable, "-IBS"]


class Distribution(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.prefix = self.root / "Station Ω"
        self.media = self.root / "downloads"
        self.source = self.root / "copy"
        self.call([*PYTHON, ROOT / "tools/direct_archive.py", self.media])
        self.pyz, = self.media.glob("*.pyz")
        self.zip, = self.media.glob("*-source.zip")
        with zipfile.ZipFile(self.zip) as bundle:
            bundle.extractall(self.source)

    def call(self, args, code=0, answer="", cwd=None):
        reply = subprocess.run(args, cwd=cwd or self.root, input=answer, env={"HOME": str(self.root)},
                               capture_output=True, text=True, timeout=20)
        self.assertEqual(reply.returncode, code, (args, reply.stdout, reply.stderr))
        return reply.stdout

    def run_json(self, *args, entry=None, **kwargs):
        return json.loads(self.call([*PYTHON, entry or self.pyz, *args, "--prefix", self.prefix,
                                     "--json"], **kwargs))

    def test_maintenance_survives_a_broken_application(self):
        (self.source / "source/disktest/cli.py").write_text("raise RuntimeError('broken application')")
        run = self.source / "run.py"
        self.assertIn("setup", self.call([*PYTHON, run, "setup", "--help"]))
        self.assertIn("setup", self.call([sys.executable, "-BS", "-m", "disktest", "setup", "--help"],
                                         cwd=self.source / "source"))
        self.call([*PYTHON, run, "--device", "setup"], code=1)
        self.assertFalse(self.prefix.exists())

    def test_three_media_one_identity_and_no_implicit_install(self):
        setup, = self.media.glob("*-setup.zip")
        with zipfile.ZipFile(setup) as bundle:
            self.assertEqual(bundle.read("disktest.pyz"), self.pyz.read_bytes())
        expected = hashlib.sha256(self.pyz.read_bytes()).hexdigest()
        for entry in (self.pyz, self.source / "run.py", setup):
            result = self.run_json(*([] if entry == setup else ["setup"]), entry=entry, answer="yes\n")
            self.assertEqual(result["outcome"], "preview")
            self.assertEqual(result["source"]["payload"], expected)
        for source in (self.zip, self.pyz, self.source, setup):
            self.assertEqual(self.run_json("verify", source)["source"]["payload"], expected)
        self.assertFalse(self.prefix.exists())

    def test_damaged_archive_and_wrong_pin_do_not_authorize_install(self):
        digest = hashlib.sha256(self.pyz.read_bytes()).hexdigest()
        self.run_json("verify", self.pyz, "--verify", "required", code=3)
        self.run_json("verify", self.pyz, "--verify", "required", "--expected-sha256", digest)
        self.run_json("setup", "--apply", "--force", "--expected-sha256", "0"*64, code=3)
        with zipfile.ZipFile(self.zip, "a") as bundle:
            bundle.writestr("../outside", "untrusted")
        self.run_json("install", self.zip, "--apply", code=3)
        self.assertFalse(self.prefix.exists())
        self.assertFalse((self.root / "outside").exists())

    def test_install_rollback_repair_pin_and_remove_the_right_files(self):
        command = self.prefix / "bin/disktest"
        root = self.prefix / "share/disktest"
        sibling = self.prefix / "bin/alsblk"
        sibling.parent.mkdir(parents=True)
        sibling.write_bytes(b"unrelated")
        first = self.run_json("install", "--apply")
        self.assertEqual(first["outcome"], "applied")
        original = first["active"]["app"]
        self.assertIn("0.9.0-rc.26", self.call([command, "--version"]))
        self.assertEqual(self.run_json("setup", "--apply")["outcome"], "unchanged")
        self.run_json("rollback", "--apply", code=4)
        self.run_json("versions", "--pin", original, "--apply")
        instances = [original]
        for rc in (27, 28):
            (self.source / "source/disktest/version.py").write_text(f'VERSION = "0.9.0-rc.{rc}"\n')
            result = self.run_json("update", self.source, "--apply", entry=command)
            instances.append(result["active"]["app"])
        old, middle, new = instances
        self.assertEqual(self.run_json("rollback", "--setup-only", "--apply")["active"]["app"], new)
        self.assertEqual(self.run_json("status")["active"]["setup"], middle)
        self.assertEqual(self.run_json("rollback", "--apply")["active"]["app"], middle)
        self.assertEqual(self.run_json("rollback", "--apply")["active"]["app"], new)
        self.assertEqual(self.run_json("cleanup", "--apply")["outcome"], "unchanged")
        self.run_json("versions", "--unpin", old, "--apply")
        self.assertGreater(self.run_json("cleanup", "--apply")["reclaimed_bytes"], 0)
        self.assertFalse((root / "instances" / old).exists())
        program = root / "instances" / new / "disktest.pyz"
        command.unlink()
        program.write_bytes(b"edited")
        self.run_json("repair", self.pyz, "--apply", code=3)
        self.run_json("repair", self.source, "--apply")
        self.assertIn("0.9.0-rc.28", self.call([command, "--version"]))
        self.run_json("uninstall", "--apply", entry=command)
        self.assertFalse(command.exists())
        self.assertEqual(sibling.read_bytes(), b"unrelated")
        self.assertIn(b"edited", [p.read_bytes() for p in root.rglob("*.pyz")])

    def test_relocated_install_and_edited_launcher(self):
        self.call([*PYTHON, self.pyz, "install", "--portable", self.prefix, "--apply"])
        self.prefix = self.prefix.rename(self.root / "Moved Ω")
        command = self.prefix / "bin/disktest"
        self.assertIn("0.9.0-rc.26", self.call([command, "--version"]))
        self.assertEqual(json.loads(self.call([command, "status", "--json"]))["prefix"], str(self.prefix))
        command.write_bytes(b"hand edited")
        self.run_json("uninstall", "--apply", code=4)
        self.assertEqual(command.read_bytes(), b"hand edited")
