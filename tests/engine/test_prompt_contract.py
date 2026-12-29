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
    def begin(self, columns=80, colour=True, args=(), *, strict=False):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        with patch.dict(os.environ, HOME=tmp.name, TERM="xterm", NO_COLOR="" if colour else "1",
                        XDG_CONFIG_HOME=tmp.name+"/cfg", XDG_STATE_HOME=tmp.name+"/state"):
            if strict:
                from disktest.preferences import Preferences, private, location, save
                save(private(location()), Preferences(), order_format="qo")
            term = Terminal(tmp.name, 3, args=args)
        self.addCleanup(term.close)
        term.resize(columns)
        term.expect(b"Select")
        term.send(b"\n")
        return term, Path(tmp.name)

    def test_prefill_is_white_and_can_be_replaced_before_fresh_approval(self):
        t, home = self.begin(strict=True)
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

    def test_narrow_entry_fields_keep_their_labels_and_approval_fits(self):
        def plain(body):
            return re.sub(rb"\x1b\[[?0-9;]*[A-Za-z]", b"", body).replace(b"\r", b"")
        for width in (12, 24):
            with self.subTest(width=width):
                t, home = self.begin(width, colour=False)
                order = plain(t.expect(b"QO"))
                t.send(b"\n")
                brand = plain(t.expect(b"HPE"))
                t.send(b"\n")
                preview = plain(t.expect(b"Exit")+b"Exit")
                t.send(b"exit\n")
                t.expect(b"closed")
                self.assertIn(b"QualityOrder", b"".join(order.split()))
                self.assertIn(b"Brandonorder", b"".join(brand.split()))
                self.assertIn(b"Startorchange", b"".join(preview.split()))
                self.assertIn(b"[No]", preview)
                self.assertLessEqual(max(map(len, preview.splitlines())), width)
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
                for name, val in ((b"Workload", b"Auto"), (b"Display", b"Normal"), (b"Save log", b"None")):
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
        self.assertIn(b"Save log  verbose", draft)
        self.assertNotIn(b"Approved", draft)
        t.expect(b"[No]")
        t.send(b"\x1b[C\n")
        t.expect(b"Cancel")
        t.send(b"read\ncancel\n")
        kept = t.expect(b"Start or change")
        self.assertNotIn(b"Revised plan", kept)
        self.assertIn(b"Current plan", kept)
        self.assertIn(b"Compare surface", kept)
        self.assertIn(b"Overwrites", kept)
        self.assertIn(b"Save log  verbose", kept)
        self.assertNotIn(b"Approved", kept)
        t.send(b"exit\n")
        t.expect(b"Rehearsal closed")

    def test_overlong_or_malformed_order_never_silently_selects_a_valid_substring(self):
        t, _ = self.begin(80, colour=False, strict=True)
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

    def test_paste_is_one_reference_and_never_a_menu_reply(self):
        for value in (b"001234", b"qo001234"):
            t, _ = self.begin(60, False, strict=True)
            t.expect(b"Quality Order")
            t.send(b"\x1b[200~"+value+b"\x1b[201~\n")
            t.expect(b"Brand on order")
            t.send(b"\n")
            self.assertIn(b"QO001234", t.expect(b"Start or change"))
            t.send(b"\x1b[200~yes\x1b[201~")
            self.assertNotIn(b"Approved", t.expect(b"Start or change"))
            t.send(b"exit\n")
            t.expect(b"Rehearsal closed")

    def test_multiline_or_overlong_paste_cannot_advance_or_inject_commands(self):
        t, _ = self.begin(60, False, strict=True)
        t.expect(b"Quality Order")
        for value, reason in ((b"001234\nHPE\nyes", b"printable"), (b"001234"*200, b"Six digits"),
                              (b"QO12\x00345", b"printable")):
            t.send(b"\x1b[200~"+value+b"\x1b[201~\n")
            self.assertNotIn(b"Brand", t.expect(reason))
            t.send(b"\x15")
        t.send(b"001234\n")
        t.expect(b"Brand on order")
        t.send(b"\n")
        t.expect(b"Start or change")
        t.send(b"exit\n")
        t.expect(b"Rehearsal closed")

    def test_long_review_choices_fit_and_all_printed_commands_can_be_typed(self):
        from . import measure_terminals
        for term in ("dumb", "xterm"):
            with TemporaryDirectory() as home, patch.dict(os.environ, HOME=home, TERM=term, NO_COLOR="1"):
                script = Path(home)/"choices.py"
                script.write_text("import sys\nsys.path.insert(0, %r)\n" % str(Path.cwd()/"source") +
                                  "from disktest.workflow import review_command\n"
                                  "from types import SimpleNamespace\n"
                                  "s=SimpleNamespace(review_options=lambda: ('short-self-test','write'))\n"
                                  "print('Selected',review_command(s))\n")
                with patch.object(measure_terminals, "SCRIPT", script):
                    t = Terminal(home, 2)
                try:
                    t.resize(60)
                    original = t.expect(b"Exit").replace(b"\x1b[2K", b"")
                    self.assertIn(b"Review action", original)
                    self.assertIn(b"Short-Self-Test", original)
                    self.assertTrue(all(len(line.decode()) < 60 for line in original.splitlines()))
                    t.send(b"retry short-self-test\n")
                    t.expect(b"Selected retry short-self-test")
                finally:
                    t.close()

    def test_typed_yes_is_visible_before_enter_and_backspace_restores_neutral(self):
        t, _ = self.begin(80, False)
        for marker in (b"Quality Order", b"Brand on order"):
            t.expect(marker)
            t.send(b"\n")
        t.expect(b"[No]")
        t.send(b"yes")
        self.assertNotIn(b"Approved", t.expect(b"[Yes]"))
        t.send(b"\x7f"*3)
        t.expect(b"[No]")
        t.send(b"\nexit\n")
        self.assertNotIn(b"Approved", t.expect(b"Rehearsal closed"))

    def test_one_arrow_repaints_only_changed_rows_and_edit_preserves_text(self):
        for width in (60, 80, 120):
            with self.subTest(width=width):
                t, _ = self.begin(width, colour=False)
                t.expect(b"Quality Order")
                t.send(b"123\x7f4\n")
                typed = t.expect(b"Brand on order")
                t.send(b"\n")
                plan = t.expect(b"Start or change")
                self.assertIn(b"124", plan)
                t.send(b"change\n")
                t.expect(b"Cancel")
                t.send(b"\x1b[B")
                moved = t.expect(b"[Off]")
                self.assertIn(b"Workload", moved)
                self.assertIn(b"Tail sample", moved)
                self.assertNotIn(b"\x1b[2K", moved)
                self.assertNotIn(b"\n", moved)
                self.assertNotIn(b"Display", moved + t.pending)
                self.assertNotIn(b"Quality Order", typed)
                t.send(b"cancel\n")
                self.assertNotIn(b"Approved", t.expect(b"Start or change"))
                t.send(b"exit\n")
                t.expect(b"Rehearsal closed")
