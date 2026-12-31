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
