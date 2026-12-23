"""W14-06 · A24–A27. Screen cells and real foreground editing, without any drives."""
from pathlib import Path
import os
import re
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from disktest.echo import field
from .measure_terminals import Terminal

COLOUR = re.compile(rb"\x1b\[[0-9;]*m")
COLUMN = field("Order", "value").plain().index("value")


class PromptContract(TestCase):
    def begin(self, columns=80, colour=True, args=()):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        with patch.dict(os.environ, HOME=tmp.name, TERM="xterm", NO_COLOR="" if colour else "1",
                        XDG_CONFIG_HOME=tmp.name+"/cfg", XDG_STATE_HOME=tmp.name+"/state"):
            term = Terminal(tmp.name, 3, args=args)
        self.addCleanup(term.close)
        term.resize(columns)
        term.expect(b"Select")
        term.send(b"\n")
        return term, Path(tmp.name)

    def test_prefill_is_white_and_can_be_replaced_before_fresh_approval(self):
        t, home = self.begin()
        before = t.expect(b"QO")
        self.assertTrue(before.endswith(b"\x1b[97m"), before[-120:])
        self.assertEqual(len(COLOUR.sub(b"", before.split(b"\r")[-1]).split(b"\x1b[2K")[-1]), COLUMN)
        t.send(b"\x7f\x7fqo00124\x1b[D3\x1b[C\n")
        t.expect(b"Brand")
        t.send(b"\n")
        self.assertIn(b"QO001234", t.expect(b"Start or change"))
        t.send(b"exit\n")
        t.expect(b"Rehearsal closed")
        self.assertFalse(list(home.glob("*.log.txt")))

    def test_selected_values_are_aligned_in_both_directions(self):
        for width in (60, 80, 120):
            t, _ = self.begin(width, colour=False)
            t.expect(b"Quality Order")
            t.send(b"\n")
            t.expect(b"Brand")
            t.send(b"\n")
            t.expect(b"Start or change")
            t.send(b"c\n")
            rows = t.expect(b"Cancel").replace(b"\x1b[2K", b"").splitlines()
            self.assertTrue(any(b"Auto" in l for l in rows))
            for line in rows:
                for name, val in ((b"Workload", b"Auto"), (b"Display", b"Normal"), (b"Recording", b"None")):
                    if name in line and val in line:
                        self.assertEqual(line.index(name), 2, line)
                        self.assertEqual(line.index(val), COLUMN, line)
            t.send(b"cancel\n")
            t.expect(b"Start or change")
            t.send(b"exit\n")
            t.expect(b"Rehearsal closed")

    def test_one_ineligible_choice_preserves_prior_edits_and_requires_fresh_consent(self):
        t, _ = self.begin(80, colour=False, args=("--fixture", "hdd-segmented"))
        t.expect(b"Quality Order")
        t.send(b"\n")
        t.expect(b"Brand")
        t.send(b"\n")
        t.expect(b"Start or change")
        t.send(b"c\n")
        t.expect(b"Cancel")
        t.send(b"verify\nrecording verbose\ntail sample on\n")
        t.expect(b"two distinct blocks")
        t.send(b"apply\nyes\n")
        draft = t.expect(b"Start or change")
        self.assertIn(b"Compare surface", draft)
        self.assertIn(b"Recording  verbose", draft)
        self.assertNotIn(b"Approved", draft)
        t.expect(b"[No]")
        t.send(b"\x1b[C\n")
        t.expect(b"Cancel")
        t.send(b"read\ncancel\n")
        self.assertNotIn(b"Revised plan", t.expect(b"Start or change"))
        t.send(b"exit\n")
        t.expect(b"Rehearsal closed")

    def test_overlong_or_malformed_order_never_silently_selects_a_valid_substring(self):
        t, _ = self.begin(80, colour=False)
        t.expect(b"Quality Order")
        for invalid in (b"1234567\n", b"12*3456\n"):
            t.send(invalid)
            self.assertNotIn(b"Brand on order", t.expect(b"Six digits"))
            t.send(b"\x15")
        t.send(b"QO001234\n")
        t.expect(b"Brand on order")
        t.send(b"\n")
        self.assertIn(b"QO001234", t.expect(b"Start or change"))
        t.send(b"exit\n")
        t.expect(b"Rehearsal closed")

    def test_details_does_not_repaint_a_settled_bar_into_the_log(self):
        t, home = self.begin(80, colour=False, args=("--record", "normal"))
        for marker, reply in ((b"Quality Order", b"\n"), (b"Brand on order", b"\n"),
                              (b"Start or change", b"change\n"), (b"Cancel", b"verify\napply\n"),
                              (b"Start or change", b"yes\n")):
            t.expect(marker)
            t.send(reply)
        t.expect(b"Review action")
        t.send(b"d\n")
        self.assertIn(b"Procedure", t.expect(b"Review action"))
        t.send(b"exit\n")
        t.expect(b"Rehearsal closed")
        log, = home.glob("*.log.txt")
        bars = [s for s in log.read_text().splitlines() if "ETA " in s]
        self.assertEqual([s.split()[0] for s in bars], ["Write", "Compare"])
        self.assertTrue(all("100%" in s and s.index("│") == COLUMN for s in bars))

    def test_focused_choice_stays_in_its_column(self):
        t, _ = self.begin(60, colour=False)
        t.expect(b"Quality Order")
        t.send(b"\n")
        t.expect(b"Brand on order")
        t.send(b"\n")
        t.expect(b"Start or change")
        menu = t.expect(b"Exit")
        t.send(b"\x1b[D")
        t.expect(b"Start or change")
        focused = t.expect(b"Exit")
        self.assertEqual(menu.index(b"Yes"), focused.index(b"Yes"))
        self.assertEqual(menu.index(b"No"), focused.index(b"No"))
        t.send(b"\x1b[C\nexit\n")
        t.expect(b"Rehearsal closed")
