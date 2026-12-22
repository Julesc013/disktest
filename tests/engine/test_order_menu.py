"""A24–28. Fresh consent belongs to one foreground prompt and one plan."""
from pathlib import Path
import os
import select
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from .measure_terminals import Terminal


class OrderMenu(TestCase):
    def guided(self, width=80, term="xterm", *, recording=None):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        home = directory.name
        with patch.dict(os.environ, HOME=home, TERM=term, NO_COLOR="1",
                        XDG_STATE_HOME=home+"/state", XDG_CONFIG_HOME=home+"/cfg"):
            t = Terminal(home, 9)
        self.addCleanup(t.close)
        t.resize(width)
        t.expect(b"Select a fictional drive")
        t.send(b"\n")
        t.expect(b"Quality Order")
        t.send(b"\n")
        t.expect(b"Brand on Quality Order")
        t.send(b"\n")
        preview = t.expect(b"Start or change")
        self.assertIn(b"No reference", preview)
        self.assertIn(b"(observed)", preview)
        self.assertNotIn(b"1 Write", preview)
        return t, Path(home)

    def test_enter_and_no_stay_quiet_arrow_enter_commits_current_plan(self):
        t, home = self.guided(60)
        t.expect(b"[No]")
        t.expect(b"Exit")
        t.send(b"\n"*256 + b"n\nNo\n")
        self.assertFalse(select.select([t.fd], [], [], .2)[0], "unchanged focus produced output")
        t.send(b"\x1b[D\n")
        t.expect(b"Approved  revision 1")
        t.expect(b"Result")
        t.expect(b"PASS")
        t.send(b"exit\n")
        t.expect(b"Rehearsal closed")
        self.assertFalse(list(home.glob("*.log.txt")))

    def test_cancel_unchanged_draft_and_paste_are_never_consent(self):
        t, home = self.guided()
        for keys in (b"\x1b[200~yes\n\x1b[201~", b"1\n", b"ye\n", b"start\n",
                     b"\x1b[Ay\n", b"y\x1b[D\n"):
            t.send(keys)
            self.assertNotIn(b"Approved", t.expect(b"Start or change"))
        for end in (b"\x1b", b"cancel\n", b"apply\n"):
            t.send(b"c\n")
            t.expect(b"Apply")
            t.send(end)
            text = t.expect(b"Start or change")
            self.assertNotIn(b"Revised plan", text)
            self.assertNotIn(b"Approved", text)
        t.send(b"E\n")
        t.expect(b"Rehearsal closed")
        self.assertFalse(list(home.glob("*.log.txt")))

    def test_right_and_down_change_once_and_discard_buffered_approval(self):
        t, home = self.guided(120)
        t.send(b"\x1b[C\n")
        t.expect(b"Apply")
        t.send(b"\x1b[C"*3 + b"apply\nyes\n")
        preview = t.expect(b"Start or change")
        self.assertEqual(preview.count(b"Revised plan"), 1)
        self.assertIn(b"Compare surface", preview)
        t.expect(b"[No]")
        t.send(b"\x1b[B\x1b[C\x1b[C\n")
        self.assertNotIn(b"Approved", t.expect(b"Rehearsal closed"))

    def test_plain_terminal_fresh_line_can_cancel(self):
        t, _ = self.guided(60, "dumb")
        self.assertNotIn(b"\x1b", t.expect(b"Exit"))
        t.send(b"no\nexit\n")
        self.assertNotIn(b"Approved", t.expect(b"Rehearsal closed"))
