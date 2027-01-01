"""Black-box tests. The real installer only ever sees a disposable prefix."""
import json
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[3]


class Lifecycle(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.dist = Path(cls.tmp.name)
        subprocess.run([sys.executable, "-IBS", ROOT / "tools/disktwin/build.py", cls.dist], check=True)
        cls.script = cls.dist / "disktwin.py"
        cls.zip = next(cls.dist.glob("*-setup.zip"))
        cls.source = next(cls.dist.glob("*-source.zip"))

    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.home = Path(d.name)
        self.env = dict(os.environ, HOME=d.name, PATH="/usr/bin:/bin")
        self.prefix = self.home / "møve here"
        self.command = self.prefix / "bin/disktwin"
        self.store = self.prefix / "share/disktwin"

    def cli(self, *args, code=0, entry=None):
        command = [sys.executable, "-IBS", entry or self.script, *args]
        r = subprocess.run(command, env=self.env, cwd=self.home, capture_output=True,
                           timeout=15, stdin=subprocess.DEVNULL)
        self.assertEqual(r.returncode, code, (args, r.stdout, r.stderr))
        return r.stdout.decode()

    def setup(self, *args, code=0, entry=None):
        return json.loads(self.cli(*args, "--portable", self.prefix, "--json", "--apply",
                                   code=code, entry=entry))

    def state(self):
        return json.loads((self.store / "current.json").read_bytes())

    def version(self):
        return subprocess.check_output([self.command, "--version"], env=self.env, cwd=self.home).decode()

    def test_media(self):
        for source in (self.script, self.source, self.zip):
            self.assertEqual(self.setup("setup", source)["outcome"],
                             "applied" if source == self.script else "unchanged")
        self.assertIn("DiskTwin", self.version())
        self.assertEqual(self.setup(entry=self.zip)["outcome"], "unchanged")
        with zipfile.ZipFile(self.source) as z:
            z.extractall(self.home / "source")
        self.assertIn("DiskTwin", self.cli("--version", entry=self.home / "source/source/disktwin/disktwin.py"))
        with zipfile.ZipFile(self.zip) as z:
            self.assertEqual(z.read("disktwin.py"), self.script.read_bytes())

    def test_upgrade_repair(self):
        self.setup("setup")
        a = self.state()["app"]
        media = self.home / "other.py"
        for v in ("0.5.1", "0.5.2"):
            media.write_bytes(self.script.read_bytes().replace(b'VERSION = "0.5.0"', b'VERSION = "' + v.encode() + b'"'))
            self.setup("update", media, *(["--setup-only"] if v.endswith("2") else []))
        self.assertIn("0.5.1", self.version())
        self.assertNotEqual(self.state()["app"], self.state()["provider"])
        self.setup("rollback", entry=self.command)
        self.assertIn("0.5.0", self.version())
        self.assertEqual(self.state()["app"], a)
        self.setup("rollback", "--setup-only")
        self.assertIn("0.5.0", self.version())
        damaged = self.store / "instances" / a / "disktwin.py"
        damaged.write_text("edited")
        self.setup("verify", code=3)
        self.setup("repair", self.script)
        self.assertIn("0.5.0", self.version())
        self.assertEqual(damaged.read_text(), "edited")
        self.command.unlink()
        self.setup("repair")
        self.assertIn("0.5.0", self.version())

    def test_lock_and_split_repair(self):
        self.setup("setup")
        (self.store/"lock").unlink()
        for command in ("doctor", "verify", "status"):
            self.setup(command, code=3)
        self.assertEqual(self.setup("repair")["outcome"], "applied")
        self.setup("doctor", "--smoke")
        other = self.home/"provider.py"
        other.write_bytes(self.script.read_bytes() + b"\n# distinct provider\n")
        self.setup("update", other, "--force", "--setup-only")
        selector = self.state()
        self.assertNotEqual(selector["app"], selector["provider"])
        for role in ("app", "provider"):
            (self.store/"instances"/selector[role]/"disktwin.py").unlink()
        preview = json.loads(self.cli("repair", self.script, "--portable", self.prefix, "--json"))
        self.assertEqual(preview["pending_repair"], selector["provider"])
        self.assertEqual(self.setup("repair", self.script, code=3)["outcome"], "partial repair")
        self.setup("verify", code=3)
        self.setup("repair", other, "--setup-only")
        self.setup("doctor", "--smoke")
        self.assertIn("DiskTwin", self.version())

    def test_uninstall(self):
        self.setup("setup")
        for name in ("example.tar.zst", "DiskTwin-batch.json", "partial/log"):
            p = self.store / name
            p.parent.mkdir(exist_ok=True)
            p.write_bytes(b"private")
        self.setup("uninstall", entry=self.command)
        self.assertFalse(self.command.exists())
        self.assertEqual((self.store / "partial/log").read_bytes(), b"private")
        self.assertEqual((self.store / "example.tar.zst").read_bytes(), b"private")

    def test_preview_and_policy(self):
        preview = json.loads(self.cli("setup", "--portable", self.prefix, "--json"))
        self.assertEqual(preview["outcome"], "preview")
        self.assertFalse(self.prefix.exists())
        self.setup("setup", "--verify", "required", code=3)
        self.setup("setup", "--expected-sha256", "0"*64, code=3)
        self.assertFalse(self.prefix.exists())
        pin = hashlib.sha256(self.script.read_bytes()).hexdigest()
        self.setup("setup", "--verify", "required", "--expected-sha256", pin)
        self.command.write_text("preserve")
        self.setup("uninstall", code=4)
        self.assertEqual(self.command.read_text(), "preserve")

    def test_verify_pins_and_missing_receipts(self):
        import shutil
        self.setup("setup")
        self.setup("verify", "--verify", "required", code=3)
        self.setup("verify", "--expected-sha256", "0"*64, code=3)
        self.setup("verify", "--expected-sha256", hashlib.sha256(self.script.read_bytes()).hexdigest())
        shutil.rmtree(self.store/"instances"/self.state()["app"])
        self.setup("repair", self.script)
        self.assertIn("0.5.0", self.version())

    def test_busy_relocation_and_pins(self):
        import fcntl
        self.setup("setup")
        with (self.store/"lock").open() as f:
            fcntl.flock(f, fcntl.LOCK_SH)
            self.setup("uninstall", code=4)
        key = self.state()["app"]
        self.setup("versions", "--pin", key)
        moved = self.home/"relocated"
        self.prefix.rename(moved)
        self.prefix, self.command, self.store = moved, moved/"bin/disktwin", moved/"share/disktwin"
        self.assertIn("0.5.0", self.version())
        self.setup("uninstall")
        self.assertTrue((self.store/"instances"/key/"disktwin.py").exists())
        self.assertFalse(self.command.exists())

    def test_offline_and_bad_media(self):
        bad = self.home/"bad.zip"
        with zipfile.ZipFile(bad, "w") as z:
            z.writestr("../escape", b"file")
            z.writestr("__main__.py", b"raise SystemExit(73)")
        self.setup("setup", bad, code=3)
        self.assertFalse((self.home/"escape").exists())
        self.setup("setup", "--offline")
        self.setup("update", "--offline", entry=self.command, code=2)
        self.setup("recover")
        self.setup("recover")

    def test_sibling_preservation_and_foreign_owner(self):
        other = self.prefix/"bin/alsblk"
        other.parent.mkdir(parents=True)
        other.write_text("owned by someone else")
        self.setup("setup")
        self.setup("uninstall")
        self.assertEqual(other.read_text(), "owned by someone else")
        self.command.symlink_to(other)
        self.setup("setup", code=4)
        self.assertEqual(other.read_text(), "owned by someone else")


if __name__ == "__main__":
    unittest.main()
