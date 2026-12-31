"""S10–11. Fail exactly one durable boundary and recover twice from loose media."""
import fcntl
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[2]


class Activation(unittest.TestCase):
    def test_interrupt_and_converge(self):
        from disktest_setup import transaction
        from disktest_setup.cli import maintenance

        self.enterContext(redirect_stdout(StringIO()))

        class Cut(BaseException):
            pass

        for phase in ("intent", "staged", "installed", "command", "selected", "verified", "committed"):
            with self.subTest(phase=phase), TemporaryDirectory() as temp:
                directory = Path(temp)
                prefix = directory / "store"
                args = ["--apply", "--prefix", str(prefix)]
                real = transaction.journal

                def interrupt(root, move, point):
                    real(root, move, point)
                    if phase == point:
                        raise Cut

                with patch.object(transaction, "journal", interrupt), self.assertRaises(Cut):
                    maintenance(["install", str(ROOT), *args])
                self.assertEqual(maintenance(["install", str(ROOT), *args]), 5)
                for _ in range(2):
                    self.assertEqual(maintenance(["recover", *args]), 0)
                self.assertFalse((prefix / "share/disktest/pending.json").exists())
                self.assertEqual((prefix / "bin/disktest").exists(), phase == "committed")
                self.assertEqual(maintenance(["install", str(ROOT), *args]), 0)
                lock = prefix / "share/disktest/lock"
                with lock.open() as handle:
                    fcntl.flock(handle, fcntl.LOCK_SH)
                    self.assertEqual(maintenance(["uninstall", *args]), 4)
                self.assertEqual(maintenance(["uninstall", *args]), 0)

    def test_upgrades_keep_one_verified_choice_and_refuse_contradictions(self):
        from disktest_setup import transaction
        from disktest_setup.cli import maintenance
        from disktest_setup.payload import pack, resolve_source
        import json
        import zipfile
        self.enterContext(redirect_stdout(StringIO()))

        class Cut(BaseException):
            pass

        with TemporaryDirectory() as temp:
            directory = Path(temp)
            prefix = directory / "store"
            args = ["--apply", "--prefix", str(prefix)]
            original = resolve_source(ROOT)
            base = directory / "original.pyz"
            base.write_bytes(original.data)
            with zipfile.ZipFile(base) as z:
                files = {name: z.read(name) for name in z.namelist()}
            files["disktest/version.py"] = b'VERSION = "0.9.0-rc.27"\n'
            upgrade = directory / "upgrade.pyz"
            upgrade.write_bytes(pack(files, True))
            old, new = original.info["payload"], resolve_source(upgrade).info["payload"]
            self.assertEqual(maintenance(["install", str(base), *args]), 0)
            command = prefix / "bin/disktest"
            selection = prefix / "share/disktest/current.json"
            real = transaction.journal
            for phase in ("intent", "staged", "installed", "command", "selected", "verified", "committed"):
                def interrupt(root, move, point):
                    real(root, move, point)
                    if phase == point:
                        raise Cut

                with self.subTest(phase=phase):
                    with patch.object(transaction, "journal", interrupt), self.assertRaises(Cut):
                        maintenance(["update", str(upgrade), *args])
                    if phase == "selected":
                        saved = command.rename(directory / "removed")
                        self.assertEqual(maintenance(["recover", *args]), 5)
                        self.assertTrue((selection.parent / "pending.json").exists())
                        saved.rename(command)
                    for _ in range(2):
                        self.assertEqual(maintenance(["recover", *args]), 0)
                    state = json.loads(selection.read_bytes())
                    self.assertEqual(state["app"], new if phase == "committed" else old)
                    self.assertEqual(maintenance(["doctor", "--smoke", *args]), 0)

    def test_stale_plan_space_and_confirmation_boundaries(self):
        from disktest_setup import cli, transaction
        from types import SimpleNamespace
        import sys
        self.enterContext(redirect_stdout(StringIO()))
        with TemporaryDirectory() as temp:
            prefix = Path(temp) / "new"
            args = ["setup", str(ROOT), "--prefix", str(prefix)]
            with (patch.object(sys.stdout, "isatty", return_value=True),
                  patch.object(sys.stdin, "isatty", return_value=True)):
                for answer in ("", "no", EOFError(), KeyboardInterrupt()):
                    with patch("builtins.input", side_effect=[answer]):
                        self.assertEqual(cli.maintenance(args), 130 if isinstance(answer, KeyboardInterrupt) else 0)
                    self.assertFalse(prefix.exists())
            args.append("--apply")
            with patch.object(transaction.shutil, "disk_usage", return_value=SimpleNamespace(free=0)):
                self.assertEqual(cli.maintenance(args), 1)
            self.assertFalse((prefix / "share/disktest/current.json").exists())
            self.assertFalse((prefix / "bin/disktest").exists())
            real = cli.apply_change

            def changed(*args, **kwargs):
                command = prefix / "bin/disktest"
                command.parent.mkdir()
                command.write_text("foreign")
                real(*args, **kwargs)

            with patch.object(cli, "apply_change", changed):
                self.assertEqual(cli.maintenance(args), 4)
            self.assertEqual((prefix / "bin/disktest").read_text(), "foreign")
