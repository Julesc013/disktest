"""W14-06 · A24–A27. Edit a single draft in a disposable account."""
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from .measure_terminals import SCRIPT, Terminal


class SettingsMenu(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.env = dict(HOME=tmp.name, XDG_CONFIG_HOME=tmp.name+"/cfg",
                        XDG_STATE_HOME=tmp.name+"/state", NO_COLOR="1", TERM="xterm")
        self.file = self.root/"cfg/disktest/preferences.json"

    def open(self, *args):
        with patch.dict(os.environ, self.env):
            t = Terminal(str(self.root), 2, args=("--settings", "--edit", *args))
        self.addCleanup(t.close)
        t.resize(80)
        t.expect(b"Cancel")
        return t

    def read(self, *args):
        out = subprocess.run([sys.executable, "-IBS", str(SCRIPT), "--settings", "--json", *args],
                             env=self.env, capture_output=True, timeout=15, check=True)
        return json.loads(out.stdout)

    def test_arrow_draft_and_custom_directory_save_together(self):
        t = self.open()
        t.send(b"\x1b[C\x1b[B\x1b[C\x1b[B\n")
        t.expect(b"Edit prefix")
        t.expect(b"QO")
        t.send(b"\x7f-north/\n")
        t.expect(b"Cancel")
        t.send(b"log directory\n")
        t.expect(b"New path")
        t.send(b"~/Logs Folder\n")
        t.expect(b"Logs Folder")
        t.expect(b"Cancel")
        self.assertFalse(self.file.exists())
        t.send(b"apply\n")
        t.expect(b"Settings saved")
        data = self.read()
        self.assertEqual((data["version"], data["display"], data["recording"], data["prefix"]),
                         (1, "verbose", "concise", "Q-north/"))
        self.assertEqual(data["log_directory"], str(self.root/"Logs Folder"))
        self.assertFalse((self.root/"Logs Folder").exists())
        self.assertEqual(self.file.stat().st_mode & 0o777, 0o600)

    def test_preview_cancel_reset_and_concurrent_edit_preserve_saved_choices(self):
        saved = self.read("--record","verbose","--prefix","")
        for args, token, result in (((), b"cancel", b"Current settings"),
                                    (("--preview",), b"apply", b"Settings preview")):
            t = self.open(*args)
            t.send(b"reset all\n"+token+b"\n")
            t.expect(result)
            self.assertEqual(self.read(), saved)
        t = self.open()
        changed = self.read("--display","concise")
        t.send(b"reset all\napply\n")
        t.expect(b"Settings error")
        self.assertEqual(self.read(), changed)
        t = self.open()
        t.send(b"reset all\napply\n")
        t.expect(b"Settings saved")
        current = self.read()
        self.assertEqual((current["display"],current["prefix"],current["recording"]),
                         ("normal","QO","none"))

    def test_piped_or_mixed_edit_cannot_overwrite(self):
        for args in ((), ("--record", "verbose"), ("--json",), ("--reset", "all")):
            run = subprocess.run([sys.executable, "-IBS", str(SCRIPT), "--settings", "--edit", *args],
                                 input=b"recording verbose\napply\n", env=self.env,
                                 capture_output=True, timeout=10)
            self.assertEqual(run.returncode, 2)
            self.assertNotIn(b"Traceback", run.stderr)
            self.assertFalse(self.file.exists())

    def test_saved_prefix_accepts_digits_and_remains_editable(self):
        for prefix, keys, expected in (("Q", b"001234", b"Q001234"), ("Q", b"o001234", b"Qo001234"),
                                       ("", b"001234", b"001234"), ("QO", b"\x7f\x7f001234", b"001234")):
            self.read("--prefix", prefix)
            with patch.dict(os.environ, self.env):
                t = Terminal(str(self.root), 2)
            self.addCleanup(t.close)
            t.resize(80)
            t.expect(b"Select drive")
            t.send(b"\n")
            t.expect(b"Quality Order")
            t.send(keys+b"\n")
            t.expect(b"Brand on order")
            t.send(b"\n")
            self.assertIn(expected, t.expect(b"Start or change"))
            t.send(b"exit\n")
            t.expect(b"Rehearsal closed")

    def test_plain_empty_prefix_is_selectable_by_name(self):
        self.env.update(TERM="dumb")
        t = self.open()
        t.send(b"order prefix empty\napply\n")
        t.expect(b"Settings saved")
        self.assertEqual(self.read()["prefix"], "")
