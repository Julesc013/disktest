"""A24–A27. One terminal row for both the live and permanent surfaces."""
from io import StringIO
import os
import re
from unittest import TestCase
from unittest.mock import patch

from disktest.console import Display, TTY_MARGIN, panel, progress
from disktest.operator_io import Output
from .bench import Bench, HDD
from .test_terminal_width import screen


def plain(value):
    return re.sub(r"\x1b\[[0-9;]*m", "", value)


class ProgressLayout(TestCase):
    def setUp(self):
        bench = Bench()
        bench.admit()
        bench.expect("baseline write flush compare")
        self.session = bench.session
        self.ticket = self.session.launch(self.session.choose(0), HDD, 0, limit=16)
        self.bench = bench

    def test_phase_leads_whole_decades_and_leaves_interrupt_headroom(self):
        session = self.session
        session.settle(self.ticket, self.bench.perform(self.ticket.action), 2)
        for columns, cells in ((60,10), (80,20), (100,30), (120,50), (160,60)):
            for utf in (True, False):
                positions = set()
                for seconds in (2, 1804, 34*3600+8, 64*3600+10):
                    width = columns - TTY_MARGIN - 2
                    row = progress(session, seconds, width, unicode=utf)
                    left, right = ("│", "│") if utf else ("[", "]")
                    self.assertTrue(row.startswith("Write"), row)
                    self.assertLess(row.index("%"), row.index(left))
                    self.assertEqual(row.rindex(right) - row.index(left) - 1, cells)
                    self.assertNotIn("›" if utf else ">", row)
                    self.assertEqual(row.count("█" if utf else "#"), cells//2)
                    self.assertLessEqual(len(row), width)
                    self.assertIn("50%", row)
                    self.assertIn("ETA ", row)
                    self.assertIn("/s", row)
                    if seconds == 34*3600+8:
                        # Keep the phase at 60 columns. Details retains the elapsed time.
                        self.assertEqual(row.count("34:00:08"), 1 if columns == 60 else 2)
                        self.assertIn("Elapsed  34:00:08", panel(session, seconds, width=columns))
                    positions.add((row.index(left), row.index("%"), row.index("ETA"), row.index("/s")))
                self.assertEqual(len(positions), 1)

    def test_live_and_saved_rows_match_after_resize_even_with_colour_off(self):
        with screen(80) as (tty, resize, collect):
            for term, disabled in (("xterm", ""), ("xterm", "1"), ("dumb","")):
                with patch.dict(os.environ, TERM=term, NO_COLOR=disabled):
                    display = Display(tty)
                    for n in (60, 160, 80, 100, 120, 60):
                        resize(n)
                        display.repaint(self.session, 5)
                        live = collect()
                        if term == "dumb":
                            self.assertEqual(live, "")
                        else:
                            self.assertEqual("\x1b[1;96m" in live, not disabled)
                        log = StringIO()
                        Output("normal", tty, "verbose", log).snapshot(self.session, 5)
                        saved = collect()
                        self.assertEqual(plain(saved), log.getvalue())
                        self.assertTrue(log.getvalue().startswith("  Write"))
                        if live:
                            self.assertEqual(plain(live.split("\x1b[2K")[-1])+"\n", log.getvalue())
                        else:
                            self.assertTrue(saved.isascii())
                            self.assertNotIn("\x1b", saved)

    def test_unconfirmed_work_is_never_credited_or_given_a_completion_eta(self):
        idle = {width: progress(self.session, 19, width) for width in range(1, 202)}
        self.session.progress(self.ticket, 8192)
        for width in range(1,202):
            text = progress(self.session, 19, width)
            self.assertLessEqual(len(text),width)
            self.assertEqual(text, idle[width])
            self.assertTrue(text.isascii())
            if "[" in text:
                self.assertEqual((text.index("]")-text.index("[")-1)%10, 0)
                self.assertNotIn("#", text)
            if width >= 55:
                self.assertIn("  0%", text)
                self.assertIn("ETA --:--:--", text)

    def test_large_window_reports_work_separately_until_settlement(self):
        from dataclasses import replace
        from disktest.workshop import _rules
        from .bench import ORDER
        unit = 4096
        target = replace(HDD,logical=unit,physical=unit,blocks=1<<44)
        rules,window = _rules(target)
        bench = Bench(target)
        bench.layout = False
        bench.admit(replace(ORDER,long_step="write"),policy=rules,transfer_blocks=window//unit)
        bench.expect("baseline write flush compare")
        s = bench.session
        ticket = s.launch(s.choose(0),target,0)
        self.assertEqual(ticket.action.span,(0,window//unit))
        positions = {}
        for done in (0,1<<30,15<<30,window):
            if done:
                s.progress(ticket,done)
            for columns in (60,80,100,120,160):
                width = columns-TTY_MARGIN-2
                for utf in (True,False):
                    text = progress(s,19,width,unicode=utf)
                    status = "Unconfirmed" if columns == 160 else "Pending"
                    self.assertIn(status,text)
                    self.assertIn("%d GiB" % (done >> 30) if done else "0 B",text)
                    self.assertLessEqual(len(text),width)
                    self.assertIn("  0%",text)
                    self.assertNotIn("█" if utf else "#",text)
                    self.assertNotIn("/s",text)
                    if columns>=80:
                        self.assertIn("ETA --:--:--",text)
                    start = text.index("│" if utf else "[")
                    cells = text.rindex("│" if utf else "]") - start - 1
                    self.assertEqual(cells, {60:10,80:20,100:30,120:50,160:60}[columns])
                    pos = (start,text.index(status))
                    self.assertEqual(pos,positions.setdefault(columns,pos))
            self.assertEqual(s.surface.coverage.count(s.surface.proof),0)
        s.settle(ticket,bench.perform(ticket.action),20)
        self.assertEqual(s.surface.coverage.count(s.surface.proof),window//unit)
        settled = progress(s,20,115)
        self.assertNotIn("Unconfirmed",settled)
        self.assertIn("/s",settled)

    def test_rounded_equal_totals_cannot_imply_the_last_block_has_settled(self):
        from disktest.progress import Meter
        for size,unit,left in ((24_000_000,512,"512 B"),(48*10**9,1024,"1 KiB"),
                               (36*10**12,4096,"4 KiB"),(8<<50,512,"512 B"),
                               (96*10**15,65536,"64 KiB")):
            for utf in (False,True):
                with self.subTest(size=size,unit=unit,unicode=utf):
                    def row(done):
                        return Meter(done,size,3600,1,1,"Read").row(155,utf)
                    pending,settled = row(size-unit),row(size)
                    self.assertTrue(pending.endswith(left+" left"),pending)
                    self.assertIn("99%",pending)
                    self.assertEqual(pending.count("█" if utf else "#"),59)
                    self.assertIn("100%",settled)
                    self.assertNotIn(" left",settled)
                    self.assertIn(" / ",settled)
                    self.assertIn(" / ",row(size//2))
                    self.assertEqual(len(pending),len(settled))
