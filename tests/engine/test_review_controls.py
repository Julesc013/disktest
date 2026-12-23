"""A22/A24/A25. Skip, review, decline and reapprove using a real foreground TTY."""
import os
import pty
import select
import signal
import sys
import time
from unittest import TestCase

from .bench import Bench
from .test_rehearsal import SCRIPT
from disktest.controls import Command, ControlRequest
from disktest.console import panel


class ReviewControls(TestCase):
    def test_interrupt_during_closeout_only_offers_actions_still_accepted(self):
        for command in (Command.END, Command.FINISH):
            with self.subTest(command=command):
                b = Bench()
                b.admit()
                s = b.session
                def request(action):
                    return s.control(ControlRequest(s.control_revision, None, action))
                self.assertTrue(request(command))
                self.assertTrue(request(Command.INTERRUPT))
                shown = panel(s, 0)
                self.assertFalse(request(Command.RESUME))
                self.assertFalse(request(Command.FINISH))
                self.assertNotIn("Resume [r]", shown)
                self.assertNotIn("Finish unit [f]", shown)
                self.assertNotIn("Skip ", shown)
                self.assertIn("Details [d] | End run [e]", shown)
                self.assertTrue(request(Command.END))

    def test_interruption_exposes_one_eligible_action_without_issuing_it(self):
        b = Bench()
        b.admit()
        s = b.session
        def request(command, method=None):
            return s.control(ControlRequest(s.control_revision, None, command, method))
        self.assertTrue(request(Command.INTERRUPT))
        self.assertNotIn("Skip ", panel(s, 0))
        self.assertIn("Resume [r] | Details [d] | Finish unit [f] | End run [e]", panel(s, 0))
        self.assertFalse(request(Command.SKIP, "baseline"))
        self.assertTrue(request(Command.RESUME))
        b.expect("baseline")
        self.assertTrue(request(Command.INTERRUPT))
        self.assertEqual(s.choose(0).method, "paused")
        self.assertIn("Skip write [s]", panel(s, 0))
        self.assertFalse(request(Command.SKIP, "zero"))
        self.assertTrue(request(Command.SKIP, "write"))
        self.assertFalse(s.panel_open)
        self.assertEqual(s.choose(0).method, "zero")
        self.assertEqual(b.spans("write"), [])

    def test_real_pause_skip_decline_and_resume_from_the_existing_review(self):
        pid, master = pty.fork()
        if not pid:
            os.execv(sys.executable, [sys.executable, "-IB", str(SCRIPT)])
        buffer = bytearray()
        transcript = bytearray()
        def answer(prompt, data):
            deadline = time.monotonic()+8
            while prompt not in buffer:
                if not select.select([master], [], [], max(0, deadline-time.monotonic()))[0]:
                    self.fail((prompt, buffer[-300:]))
                chunk = os.read(master, 4096)
                self.assertTrue(chunk)
                buffer.extend(chunk)
                transcript.extend(chunk)
            del buffer[:buffer.index(prompt)+len(prompt)]
            if data:
                os.write(master, data)
        try:
            for prompt, data in ((b"Select", b"1\n"), (b"Quality Order", b"000007\n"),
                                 (b"Brand on Quality Order", b"HPE\n"),
                                 (b"Start or change", b"yes\n"), (b"Baseline health", b"\x03"),
                                 (b"Resume", b"skip\n"), (b"Details, report", b"retry write\n"),
                                 (b"Approve remaining", b"no\n"), (b"Details, report", b"retry write\n"),
                                 (b"Approve remaining", b"approve\n"),
                                 (b"Details, report", b"exit\n"), (b"Rehearsal closed", None)):
                answer(prompt, data)
            self.assertEqual(os.waitpid(pid, 0)[1], 0)
            pid = None
            import re
            transcript = re.sub(rb"\x1b\[[0-9;]*m", b"", transcript)
            self.assertIn(b"Skip write", transcript)
            self.assertIn(b"Result                No grade", transcript)
            self.assertEqual(transcript.count(b"Approved  revision 2"), 1)
            self.assertEqual(transcript.count(b"Write sample          OK      LBA [0, 1)"), 1)
            self.assertEqual(transcript.count(b"Write zeros           OK      LBA [0, 32)"), 1)
            self.assertEqual(transcript.count(b"Write zeros           OK      LBA [0, 1)"), 1)
            self.assertEqual(transcript.count(b"Result                PASS"), 1)
        finally:
            if pid:
                try:
                    os.kill(pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                os.waitpid(pid, 0)
            os.close(master)
