"""B15 design checks on synthetic observations only. No live device access."""
import json
from pathlib import Path
import re
import unittest

import picker


SAMPLE = Path(__file__).resolve().parents[2] / "tests/engine/fixtures/menu.json"


class InlineMenu(unittest.TestCase):
    def setUp(self):
        self.fixture = json.loads(SAMPLE.read_text())
        self.drives = picker.arrange(self.fixture["observed"])

    def test_visible_and_revealed(self):
        base = picker.visible(self.drives, False)
        all_rows = picker.visible(self.drives, True)
        self.assertEqual([r.key for r in base], self.fixture["ordinary_order"])
        self.assertEqual(all_rows[:len(base)], base)
        self.assertEqual({r.key for r in all_rows}, {r[0] for r in self.fixture["observed"]})
        self.assertEqual([r.number for r in all_rows if r.number], list(range(1, 14)))
        # RC27 supersedes the original absolute exclusion, keeping its entire protection set.
        protected = self.fixture["never_display"] + self.fixture["hidden_inspection_only"]
        self.assertCountEqual([r.key for r in all_rows if not r.number], protected)
        self.assertCountEqual([r.key for r in all_rows[11:] if r.number],
                              self.fixture["hidden_extra_set"])

    def test_bad_or_unknown_use_never_gets_a_number(self):
        other = picker.arrange([["unknown-use", "usb", None, None, "unresolved"]])
        self.assertEqual(picker.visible(other, False), [])
        self.assertIsNone(picker.visible(other, True)[0].number)

    def test_extension_and_focus_leave_other_lines_alone(self):
        base = picker.frame(self.drives, False, 0, 100, 26)
        expanded = picker.frame(self.drives, True, 0, 100, 26)
        self.assertEqual(len(expanded) - len(base), 8)
        for old, new in [(base, expanded), (expanded, base)]:
            delta = picker.patch(old, new)
            self.assertNotIn("bay01", delta)
            self.assertNotIn("data-usb", delta)
            self.assertNotIn("\x1b[2J", delta)
            self.assertNotIn("?1049", delta)
        self.assertEqual(picker.patch(base, base), "")
        move = picker.patch(base, picker.frame(self.drives, False, 1, 100, 26))
        self.assertIn("bay01", move)
        self.assertIn("bay04", move)
        self.assertNotIn("bay16", move)
        self.assertNotIn("\n", move)

    def test_window_and_plain_fallback(self):
        for cols, lines in [(100, 26), (80, 24), (60, 14), (45, 8)]:
            for focus, row in enumerate(self.drives):
                view = picker.frame(self.drives, True, focus, cols, lines)
                plain = picker.frame(self.drives, True, focus, cols, lines, colour=False)
                self.assertEqual(plain, [re.sub(r"\x1b\[[0-9;]+m", "", s) for s in view])
                self.assertLessEqual(len(plain), lines - 1)
                self.assertTrue(all(len(s) < cols for s in plain), plain)
                selected = next(s for s in plain if s.startswith(">"))
                self.assertIn(row.key, selected)
                if not row.number:
                    self.assertIn("Inspect", selected)
        self.assertIn("No drives", " ".join(picker.frame([], False, -1, 80, 24)))

    def test_progress_replaces_only_its_own_line(self):
        live = picker.progress("Live", 8192, 16384)
        end = picker.progress("Ended", 4096, 16384)
        self.assertNotIn("\n", picker.patch(live, end))
        self.assertIn("4,096 / 16,384 B", end[0])
        with self.assertRaises(ValueError):
            picker.progress("Complete", 8192, 16384)
        with self.assertRaises(ValueError):
            picker.progress("Live", 8192, 4096)
        with self.assertRaises(ValueError):
            picker.progress("Live", 0, 2**61, 20)

    def test_reveal_on_short_screen_and_restore_prompt_column(self):
        old = picker.frame(self.drives, False, -1, 60, 14)
        new = picker.frame(self.drives, True, 11, 60, 14)
        self.assertIn("system", " ".join(new))
        self.assertIn("> 12", " ".join(new))
        prompt = picker.frame(self.drives, True, 11, 60, 14, colour=False)[-1]
        self.assertTrue(picker.patch(old, new).endswith(f"\x1b[{len(prompt)}C"))
        with self.assertRaises(ValueError):
            picker.frame(self.drives, False, 11, 60, 14)
        with self.assertRaises(ValueError):
            picker.frame(self.drives, False, -1, 40, 7)
