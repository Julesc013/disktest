"""A24–A28. Test the same CLI from outside the source directory."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from stat import S_IMODE
from subprocess import run
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase

from .test_rehearsal import SCRIPT


def invoke(root, *arguments, data=b""):
    return run([sys.executable, "-IB", str(SCRIPT), *arguments], input=data, cwd=root, timeout=20,
               capture_output=True)


class Entry(TestCase):
    def test_guided_approval_is_never_read_from_a_pipe(self):
        with TemporaryDirectory() as root:
            for data in (b"1\n000007\nHPE\nnone\nverify\nstart\nexit\n",
                         b"1\n000007\nHPE\nnone\nstart\nskip write\nretry write\napprove\nexit\n"):
                r = invoke(root, data=data)
                self.assertEqual(r.returncode, 2)
                self.assertIn(b"terminal", r.stderr)
                self.assertNotIn(b"Approved", r.stdout)
                self.assertFalse(list(Path(root).iterdir()))
            self.assertEqual(invoke(root, "--scripted", "read").returncode, 0)

    def test_preview_distinguishes_the_order_and_layout_and_explains_auto(self):
        for drive, method, words in (("hdd", "auto", b"Auto selected Write"),
                                     ("hpe-ssd", "auto", b"Auto selected Read"),
                                     ("hdd", "smart", b"Extended SMART"),
                                     ("hdd", "verify", b"Verify")):
            with self.subTest(fixture=drive, method=method), TemporaryDirectory() as root:
                r = invoke(root, "--scripted", method, "--fixture", drive)
                self.assertEqual(r.returncode, 0, r.stderr)
                before = r.stdout.split(b"Approved  revision 1")[0]
                self.assertIn(words, before)
                self.assertIn(b"Check final layout", before)
                self.assertIn(b"Check final layout  blank", r.stdout)
                self.assertNotIn(b"verify  blank", r.stdout)

    def test_simultaneous_debug_recordings_keep_individual_sessions_and_separate_reports(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            def start(i):
                return invoke(root, "--scripted", "read", "--display", "none", "--record", "debug",
                              "--log-directory", tmp, "--keep-evidence", "case%d" % i, "--report")
            with ThreadPoolExecutor(max_workers=4) as pool:
                runs = list(pool.map(start, range(4)))
            for i, out in enumerate(runs):
                self.assertEqual(out.returncode, 0, out.stderr)
                self.assertFalse(out.stderr)
                self.assertTrue(out.stdout.startswith(b"DiskTest 0.9 RC14   OFFLINE"))
                check = invoke(root, "--verify-report", "case%d" % i, data=out.stdout)
                self.assertEqual(check.returncode, 0, check.stderr)
            files = list(root.glob("QO000007_HPE_Fixture_EXAMPLE*.log.txt"))
            self.assertEqual(len(files), 4)
            for file in files:
                self.assertEqual(S_IMODE(file.stat().st_mode), 0o600)
                data = file.read_bytes()
                self.assertEqual(data.count(b"Approved  revision 1"), 1)
                self.assertIn(b"Evidence frame", data)
                self.assertIn(b"Result  PASS", data)
                self.assertNotIn(b"\x1b", data)
                self.assertEqual(sum(out.stdout.split(b"Session  ")[1][:32] in data for out in runs), 1)

    def test_no_silent_drop_or_hidden_consent(self):
        with TemporaryDirectory() as tmp:
            for args in (("--record", "normal"), ("--log-directory", tmp),
                         ("--log-directory", tmp, "--record", "none")):
                self.assertEqual(invoke(tmp, "--scripted", "write", *args).returncode, 2)
                self.assertFalse(list(Path(tmp).iterdir()))
            r = invoke(tmp, "--scripted", "read", "--record", "normal",
                       "--log-directory", tmp, "--display", "none")
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(r.stdout, b"")
            self.assertEqual(len(list(Path(tmp).glob("*.log.txt"))), 1)
