"""W14-05/06 A24–A29. Optional output cannot change permission or a grade."""
from io import StringIO
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from .test_terminal_width import screen
from .test_file_workloads import exercise
from disktest.operator_io import Output

SCRIPT = Path(__file__).resolve().parents[2]/"run.py"


class Order(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.debug = self.home/"DiskTest"/"debug"

    def launch(self, *args):
        return subprocess.run([sys.executable, "-IBS", SCRIPT, *args],
                              env=dict(HOME=str(self.home), TERM="xterm", PATH=os.defpath),
                              capture_output=True, input=b"", timeout=30)

    def test_silent_order_still_has_one_private_archive(self):
        p = self.launch("--scripted", "read", "--display", "none", "--record", "none")
        self.assertEqual((p.returncode, p.stdout, p.stderr), (0, b"", b""))
        paths = list(self.debug.glob("*.debug.jsonl.*"))
        self.assertEqual(len(paths), 1)
        self.assertIn(paths[0].suffix, (".gz", ".zst"))
        self.assertEqual(paths[0].stat().st_mode & 0o777, 0o600)
        self.assertEqual(list(self.debug.iterdir()), paths)

    def test_directory_failure_preserves_the_verified_report_and_existing_file(self):
        self.debug.parent.mkdir()
        self.debug.write_bytes(b"other")
        p = self.launch("--scripted", "read", "--report")
        self.assertEqual(p.returncode, 0)
        self.assertIn(b"Report SHA-256", p.stdout)
        self.assertNotIn(b"\x1b", p.stdout)
        self.assertEqual(self.debug.read_bytes(), b"other")
        self.assertIn(b"Diagnostic", p.stderr)

    def test_colour_is_terminal_only_and_never_a_replacement_for_words(self):
        with exercise("write") as (s, _, _, _), screen(120) as (tty, resize, collect):
            for term, no_colour, expected in (("xterm", "", True), ("xterm", "1", False), ("dumb", "", False)):
                with patch.dict(os.environ, TERM=term, NO_COLOR=no_colour):
                    log = StringIO()
                    Output("normal", tty, "normal", log).emit(s.journal.history.preview, 1)
                    text = collect()
                    self.assertEqual("\x1b[" in text, expected)
                    self.assertNotIn("\x1b", log.getvalue())
                    self.assertIn("Quality Order", text)
                    self.assertIn("Approval required", text)
                    plain = re.sub(r"\x1b\[[0-9;]*m", "", text)
                    self.assertEqual(plain.split(), log.getvalue().split())
