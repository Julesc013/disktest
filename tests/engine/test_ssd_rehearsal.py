"""A02/A06/A11/A13/A17/A20/A28. One actual terminal invocation of the SSD case."""
import hashlib
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase

from .test_rehearsal import SCRIPT


class SSDRehearsal(TestCase):
    def setUp(self):
        home = TemporaryDirectory()
        self.addCleanup(home.cleanup)
        self.env = dict(os.environ, HOME=home.name, XDG_STATE_HOME=home.name+"/state",
                        XDG_CONFIG_HOME=home.name+"/config")

    def test_hpe_label_path_read_and_end_review_in_one_process(self):
        for step in ("auto", "read"):
            with self.subTest(step=step), TemporaryDirectory() as folder:
                run = subprocess.run([sys.executable, "-IB", str(SCRIPT), "--fixture", "hpe-ssd",
                                      "--scripted", step, "--report"], cwd=folder, env=self.env,
                                     capture_output=True, timeout=15)
                self.assertEqual(run.returncode, 0, run.stderr)
                self.assertEqual(run.stderr, b"")
                self.assertFalse(list(Path(folder).iterdir()))
                data, digest = run.stdout.rsplit(b"Report SHA-256  ", 1)
                self.assertEqual(hashlib.sha256(data).hexdigest().encode(), digest.strip())
                body = data.decode()
                cursor = 0
                for event in ("Scratch metadata  68608 bytes", "Approved  revision 1",
                              "non_medium=10", "label  ok", "activity  ok", "non_medium=11",
                              "path  ok", "read [0, 128)  ok", "clear  ok", "write [0, 1)  ok",
                              "flush [0, 1)  ok", "compare [0, 1)  ok", "wear  ok",
                              "verify  blank", "post  ok", "Observed scratch metadata  68608 bytes",
                              "Result  PASS"):
                    cursor = body.index(event, cursor) + len(event)
                self.assertIn("Health source  sas-", body)
                self.assertEqual(body.count("read [0, 128)  ok"), 1)
                self.assertEqual(body.count("Result  PASS"), 1)
                for forbidden in ("zero [", "pattern [", "discard  ok"):
                    self.assertNotIn(forbidden, body)

    def test_fixture_does_not_grant_a_conflicting_principal(self):
        for step in ("smart", "write", "verify"):
            run = subprocess.run([sys.executable, "-IB", str(SCRIPT), "--fixture", "hpe-ssd",
                                  "--scripted", step], env=self.env, capture_output=True, timeout=10)
            self.assertEqual(run.returncode, 4)
            self.assertIn(b"STOP", run.stdout)
            self.assertNotIn(b"Approved", run.stdout)
