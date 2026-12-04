"""Check the evidence-preserving terminal replay used by preview artifacts."""
import unittest

import generate_previews_06 as preview


class TerminalReplayTests(unittest.TestCase):
    def test_carriage_return_and_erase_replace_only_the_live_row(self):
        screen = preview.TerminalCells(40, 25)
        screen.feed("Previous command evidence\r\nProgress 10%\r\x1b[KProgress 100%\r\n")
        self.assertEqual(screen.text_lines(), ["Previous command evidence", "Progress 100%", ""])

    def test_colors_come_from_captured_sgr_and_reset(self):
        screen = preview.TerminalCells(40, 25)
        screen.feed("\x1b[1;32mOK\x1b[0m result")
        self.assertEqual(screen.text_lines(), ["OK result"])
        self.assertEqual(screen.lines[0][0][1], preview.COLORS[2])
        self.assertTrue(screen.lines[0][0][3])
        self.assertEqual(screen.lines[0][2][1], preview.FOREGROUND)
        self.assertFalse(screen.lines[0][2][3])

    def test_physical_wrap_keeps_every_character_including_wide_and_combining(self):
        screen = preview.TerminalCells(4, 25)
        screen.feed("AB界C\u0301DEF")
        self.assertEqual(screen.text_lines(), ["AB界", "C\u0301DEF"])
        self.assertEqual(len(screen.lines[0]), 4)
        self.assertEqual(len(screen.lines[1]), 4)

    def test_resize_applies_after_its_captured_boundary_not_before(self):
        raw = b"old prompt: new output"
        events = [{"byte_offset": 12, "columns": 20, "rows": 25}]
        before = preview.replay(raw, 40, 25, events, 12)
        after = preview.replay(raw, 40, 25, events)
        self.assertEqual(before.columns, 40)
        self.assertEqual(before.text_lines(), ["old prompt: "])
        self.assertEqual(after.columns, 20)
        self.assertEqual("".join(after.text_lines()), "old prompt: new output")

    def test_keyboard_redraw_preserves_prior_history_and_replaces_owned_rows(self):
        screen = preview.TerminalCells(80, 4)
        screen.feed("Prior evidence\r\nStart this procedure\r\nYes | > No <\r\nEnter selects")
        screen.feed("\x1b[?2004h\r\x1b[1A\x1b[1A\r\x1b[2KStart this procedure\r\n"
                    "\r\x1b[2K> Yes < | No\r\n\r\x1b[2KEnter selects\x1b[?2004l")
        self.assertEqual(screen.text_lines(), ["Prior evidence", "Start this procedure",
                                               "> Yes < | No", "Enter selects"])

    def test_cursor_up_cannot_rewrite_rows_outside_visible_screen(self):
        screen = preview.TerminalCells(80, 2)
        screen.feed("Retained scrollback\r\nVisible first\r\nVisible last")
        screen.feed("\r\x1b[999A\x1b[2KUpdated first")
        self.assertEqual(screen.text_lines(), ["Retained scrollback", "Updated first", "Visible last"])

    def test_unrecognized_screen_controls_are_not_silently_rendered_as_evidence(self):
        for text in ("\x1b[2J", "\x1b[H", "\x07", "\x1b[38;5;123m"):
            with self.subTest(text=repr(text)), self.assertRaises(RuntimeError):
                preview.TerminalCells(80, 25).feed(text)


if __name__ == "__main__":
    unittest.main()
