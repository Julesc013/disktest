"""A22/A24–A26/A28/A29. Compare all control stimuli to rendered session facts."""
from contextlib import contextmanager
import os
import re
from pathlib import Path
import pty
import fcntl
import select
import struct
import termios
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from .bench import Bench, HDD
from .test_additional_control_traces import JournalActor, OperatorActor, finish_idle, read_review, failed_review
from .test_control_traces import CASES, ObservableActor, compare
from disktest.evidence import new_journal
from disktest.session import Session


@contextmanager
def scenario(name):
    if name == "logging":
        with TemporaryDirectory() as a, TemporaryDirectory() as b, new_journal(a) as old, new_journal(b) as fresh:
            yield JournalActor(old, fresh, Path(a), Path(b))
    elif name in ("finish", "finish-idle", "skip", "reopen", "stale-approval"):
        yield OperatorActor({"finish-idle": finish_idle, "reopen": failed_review,
                             "stale-approval": read_review}.get(name))
    else:
        yield ObservableActor()


class Console(TestCase):
    def test_all_control_rows_keep_actual_ticket_and_visible_explanation(self):
        from disktest.console import panel
        launch = Session.launch
        observed = []
        frames = 0
        def capture(owner, action, live, now, **options):
            ticket = launch(owner, action, live, now, **options)
            observed.append((ticket.sequence, ticket.action, live))
            return ticket
        for name, rows in CASES.items():
            with self.subTest(name=name), scenario(name) as actor, patch.object(Session, "launch", capture):
                responses = []
                for event, expected, _ in rows:
                    before, logged = len(observed), len(actor.launches)
                    responses.extend(actor.trace([event]))
                    self.assertEqual([a for _, a, _ in observed[before:]], actor.launches[logged:])
                    s = actor.session
                    snapshot = (s.sequence, s.control_revision, s.clock, s.decision())
                    rendered = panel(s, actor.now, width=58, unicode=False)
                    frames += 1
                    self.assertEqual(snapshot, (s.sequence, s.control_revision, s.clock, s.decision()))
                    self.assertTrue(rendered.isascii())
                    self.assertLessEqual(max(map(len, rendered.splitlines())), 58)
                    self.assertIn("Result  " + (s.decision().grade or "No grade"), rendered)
                    labels = {"verify":"Check final layout", "extended-self-test":"Extended SMART",
                              "short-self-test":"Short SMART"}
                    next_method = s.choose(actor.now).method
                    self.assertIn("Next  " + labels.get(next_method, next_method), rendered)
                    self.assertIn("Why  ", rendered)
                    if s.active:
                        method = s.active.action.method
                        self.assertIn("Worker  #%d %s" % (s.active.sequence, labels.get(method, method)), rendered)
                        self.assertIn(s.actor.value, rendered)
                    if s.possible:
                        self.assertIn("Uncertain  [%d, %d)" % s.possible, rendered)
                    if expected == "review-uncertain-persistence":
                        self.assertIn("persistence", rendered)
                    if expected in ("review-fail", "show-fail"):
                        self.assertIn("Result  FAIL", rendered)
                    if expected == "recover-off-target-store":
                        self.assertIn("off-target evidence", rendered)
                    if expected.startswith("review-missing"):
                        self.assertIn("Missing  [%s)" % expected.split("-")[-1].replace(":", ", "), rendered)
                    if expected == "draining-1" and s.lost:
                        self.assertIn("Draining  #%d" % actor.principal.sequence, rendered)
                compare(name, tuple(responses))
        self.assertEqual(frames, 68)

    def test_progress_is_credited_only_on_settlement_and_resize_preserves_rate(self):
        from disktest.console import progress, panel
        b = Bench()
        b.admit()
        b.expect("baseline write flush compare")
        s = b.session
        t = s.launch(s.choose(0), HDD, 0, limit=16)
        s.progress(t, 8192)
        self.assertIn("0%", progress(s, 1, 56))
        self.assertIn("Reported  8192", panel(s, 1, width=56))
        s.settle(t, b.perform(t.action), 2)
        self.assertIn("50%", progress(s, 2, 56))
        # Include the old 37-cell failure and the extra space for interrupt echo.
        for available in (35, 37, 55, 75, 95):
            for utf in (True, False):
                text = progress(s, 13, available, unicode=utf)
                self.assertIn("50%", text)
                self.assertIn("ETA 00:00:13", text)
                self.assertIn("█" if utf else "#", text)
                self.assertLessEqual(len(text), available)
        with patch.object(s.surface.coverage, "gaps", side_effect=AssertionError("replayed gaps")):
            for width in (12, 24, 40, 56, 57, 58, 59, 79, 118):
                for unicode in (True, False):
                    line = progress(s, 2, width, unicode=unicode)
                    self.assertLessEqual(len(line), width)
                    if width >= 56:
                        for text in ("1/1", "50%", "4 KiB/s", "ETA 00:00:02"):
                            self.assertIn(text, line)
                    if not unicode:
                        self.assertTrue(line.isascii())
                    self.assertLessEqual(max(map(len, panel(s, 2, width=width).splitlines())), width)
        b.now = 2
        b.expect("zero flush verify post review")
        self.assertIn("Result  PASS", panel(s, 2))
        self.assertNotIn("Retry", panel(s, 2))

    def test_actual_pty_replaces_only_one_line_and_plain_output_stays_clean(self):
        from disktest.console import Display
        b = Bench()
        b.admit()
        b.expect("baseline")
        master, slave = pty.openpty()
        try:
            with os.fdopen(os.dup(slave), "w", encoding="utf-8") as stream:
                display = Display(stream, term="xterm")
                for width in (58, 12, 56, 60, 80, 100, 120):
                    fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 24, width, 0, 0))
                    display.repaint(b.session, 1)
                    self.assertTrue(select.select([master], [], [], 1)[0])
                    data = os.read(master, 4096)
                    self.assertIn(b"\r", data)
                    self.assertNotIn(b"\n", data)
                    visible = re.sub(r"\x1b\[[0-9;]*m", "", data.decode().split("\x1b[2K")[-1])
                    # A foreground terminal can echo the interrupt as two cells
                    # before a Python callback can erase this row.
                    self.assertLess(len(visible+"^C"), width)
                display.finish()
                self.assertTrue(select.select([master], [], [], 1)[0])
                self.assertIn(b"\x1b[2K", os.read(master, 4096))
        finally:
            os.close(master)
            os.close(slave)
        from io import StringIO
        stream = StringIO()
        display = Display(stream, term="dumb")
        display.repaint(b.session, 0)
        display.finish()
        self.assertEqual(stream.getvalue(), "")
