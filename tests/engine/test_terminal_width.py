"""A24–A28. Resize a real pseudoterminal between preview, Start and review."""
from contextlib import contextmanager
import fcntl
from io import StringIO
import os
import pty
import re
import struct
import termios
from unittest import TestCase
from unittest.mock import patch

from .test_file_workloads import exercise, report
from disktest import workflow
from disktest.operator_io import Output


@contextmanager
def screen(width):
    read, write = pty.openpty()
    def resize(n):
        fcntl.ioctl(write, termios.TIOCSWINSZ, struct.pack("HHHH", 24, n, 0, 0))
    def collect():
        os.set_blocking(read, False)
        pieces = []
        while True:
            try:
                pieces.append(os.read(read, 8192))
            except BlockingIOError:
                return b"".join(pieces).decode("utf-8").replace("\r", "")
    try:
        resize(width)
        with os.fdopen(write, "w", encoding="utf-8", closefd=False) as stream:
            yield stream, resize, collect
    finally:
        os.close(write)
        os.close(read)


class TerminalWidth(TestCase):
    def test_long_results_do_not_run_into_the_address(self):
        from types import SimpleNamespace
        from disktest.echo import _step
        for status in ("mismatch","interrupted-read","cancelled-read"):
            row = SimpleNamespace(method="readback",result=status,decision=SimpleNamespace(failures=()))
            label = "Stopped before next read" if status == "cancelled-read" else status
            self.assertIn(label+" LBA [8, 9)",next(_step(row,(8,9),512)).text)

    def test_preview_and_updates_fit_live_width_without_changing_the_recording(self):
        with exercise("write") as (s, worker, root, file), screen(56) as (tty, resize, collect):
            for n in (56, 57, 58, 42, 118):
                resize(n)
                recording = StringIO()
                out = Output("verbose", tty, "verbose", recording)
                for seq, row in enumerate((s.journal.history.preview, s.journal.history.review), 1):
                    out.emit(row, seq)
                text = collect()
                self.assertTrue(text)
                self.assertLessEqual(max(map(len, re.sub(r"\x1b\[[0-9;]*m", "", text).splitlines())), n)
                self.assertIn("Quality Order", text)
                self.assertIn("Approved", text)
                self.assertIn(s.plan.scope_digest, recording.getvalue())
                self.assertIn("Principal transfer    4608 bytes", recording.getvalue())
                self.assertEqual(out.lost, set())

    def test_reopen_panel_and_remaining_credits_follow_a_resized_tty(self):
        with exercise("write") as (s, worker, root, file), screen(120) as (tty, resize, collect):
            for _ in range(30):
                choice = s.choose(0)
                if choice.method == "review":
                    break
                ticket = s.launch(choice, s.plan.target, 0)
                s.settle(ticket, report(s, worker, ticket), 0)
            self.assertEqual(s.decision().grade, "PASS")
            for n in (58, 56, 57):
                resize(n)
                with patch("sys.stdout", tty), patch("builtins.input", return_value="no"):
                    self.assertFalse(workflow.retry(s, "reopen"))
                tty.flush()
                shown = collect()
                self.assertIn("Remaining sample allowance", shown)
                self.assertLessEqual(max(map(len, re.sub(r"\x1b\[[0-9;]*m", "", shown).splitlines())), n)
                self.assertEqual(s.approval_revision, 1)

    def test_current_plan_at_every_size_is_required_before_any_new_choice(self):
        with exercise("read") as (session, *_), screen(80) as (tty, resize, collect):
            header = session.journal.history.preview
            for level in ("concise", "normal", "verbose"):
                for width in (12, 24, 40, 56, 57, 58, 59, 79, 80, 118, 120, 160):
                    with self.subTest(level=level, width=width):
                        resize(width)
                        out = Output(level, tty, "none", None)
                        out.draft = []
                        with self.assertRaises(PermissionError):
                            out.review([], lambda _: self.fail("no plan"))
                        out.emit(header, 1)
                        collect()
                        for answer in ("change", "yes"):
                            self.assertEqual(out.review([], lambda _: answer), answer)
                            body = re.sub(r"\x1b\[[0-9;]*[mAJ]", "", collect())
                            text = "".join(body.split())
                            self.assertIn("Approvalrequired", text)
                            self.assertIn("Overwrites", text)
                            self.assertLessEqual(max(map(len, body.splitlines())), width)
                        out.lost.add("screen")
                        with self.assertRaises(PermissionError):
                            out.review([], lambda _: self.fail("lost display"))
                        collect()
