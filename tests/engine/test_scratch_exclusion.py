"""A04/A11/A14/A16/A28. A separate opener does not participate in our flock."""
from contextlib import contextmanager
import fcntl
import os
from pathlib import Path
import signal
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from disktest import ext4
from disktest.binding import guard
from disktest.controls import Command, ControlRequest
from disktest.evidence import replay
from .test_ext4_order import ORDER, tool, trial
from .test_scratch_file import ready, step


def peer(path):
    # No inherited target descriptions. Try a fresh open and close it without
    # changing a single byte, even on the unprotected implementation.
    code = """import os,sys
try:
    fd = os.open(sys.argv[1], os.O_RDWR | os.O_NONBLOCK)
except BlockingIOError:
    print('blocked')
else:
    os.close(fd)
    print('opened')
"""
    return subprocess.run([sys.executable, "-IBS", "-c", code, str(path)], close_fds=True,
                          check=True, stdout=subprocess.PIPE, timeout=10, text=True).stdout.strip()


class ScratchExclusion(TestCase):
    def test_preexisting_open_blocks_the_trial_before_approval(self):
        for same in (False, True):
            with self.subTest(same=same), TemporaryDirectory() as root:
                other = Path(root)/"other"
                other.touch()
                @contextmanager
                def opening(folder, observe, **kw):
                    with (observe().handle.path if same else other).open("r+b"), guard(folder, observe, **kw) as held:
                        yield held
                with patch("tests.engine.test_scratch_file.guard", opening):
                    if same:
                        with self.assertRaises(PermissionError), ready():
                            self.fail("approved with another file description open")
                    else:
                        with ready() as row:
                            self.assertTrue(row[0].approved)

    def test_peer_arrival_never_earns_the_write_or_a_later_submission(self):
        for unit in (512, 4096):
            for position in range(1, 8):
                with self.subTest(unit=unit, position=position), trial(unit) as row, patch.object(ext4, "_invoke", tool):
                    s, layout, worker, image, changes, live, folder = row
                    pwrite, submitted, outcomes = os.pwrite, [], []
                    def issue(fd, data, offset):
                        count = pwrite(fd, data, offset)
                        if fd == image._file_fd:
                            submitted.append((offset, count))
                            if len(submitted) == position:
                                outcomes.append(peer(image.path))
                        return count
                    with patch.object(os, "pwrite", issue):
                        for name in ORDER:
                            step(s, layout, worker, name)
                            if s.lost or s.possible:
                                break
                    self.assertEqual(outcomes, ["blocked"])
                    self.assertEqual(len(submitted), position)
                    self.assertTrue(s.lost)
                    self.assertIsNone(s.decision().grade)
                    state = replay(folder, s.journal_witness)
                    self.assertTrue(state.verified and state.history.unresolved)

    def test_hold_the_same_file_from_preview_through_settlement_and_exit(self):
        for at in ("before", "settlement", "after-clear", "post", "exit", "other"):
            with self.subTest(at=at), TemporaryDirectory() as root:
                other = Path(root)/"other"
                other.touch()
                old = signal.getsignal(signal.SIGIO)
                with ready() as row:
                    s, layout, worker, image, changes, live, folder = row
                    if at == "before":
                        self.assertEqual(peer(image.path), "blocked")
                        self.assertFalse(s.review_binding(0))
                    else:
                        for name in ORDER:
                            if name == "label" and at == "settlement":
                                ticket = s.launch(s.choose(0), s.plan.target, 0)
                                result = layout.execute(ticket)
                                self.assertEqual(peer(image.path), "blocked")
                                s.settle(ticket, result, 0)
                                break
                            step(s, layout, worker, name)
                            if (name, at) in (("clear", "after-clear"), ("post", "post")):
                                self.assertEqual(peer(image.path), "blocked")
                                self.assertFalse(s.review_binding(0))
                                break
                        if at in ("exit", "other"):
                            self.assertEqual(peer(other if at == "other" else image.path),
                                             "opened" if at == "other" else "blocked")
                            self.assertEqual(s.control(ControlRequest(s.control_revision, None, Command.EXIT)),
                                             at == "other")
                    self.assertEqual(s.lost, at != "other")
                    self.assertEqual(s.decision().grade, "PASS" if at == "other" else None)
                    self.assertTrue(replay(folder, s.journal_witness).verified)
                self.assertIs(signal.getsignal(signal.SIGIO), old)

    def test_lost_file_lock_or_lease_cannot_be_restored_by_a_fresh_check(self):
        for mode in ("lock", "lease"):
            with self.subTest(mode=mode), ready() as row:
                s, layout, worker, image, *_ = row
                if mode == "lock":
                    fcntl.flock(image._file_fd, fcntl.LOCK_UN)
                else:
                    fcntl.fcntl(image._file_fd, fcntl.F_SETLEASE, fcntl.F_UNLCK)
                self.assertFalse(s.review_binding(0))
                self.assertFalse(s.approved)
                self.assertTrue(s.lost)

    def test_no_replacement_of_a_foreign_notification_handler(self):
        def unrelated(*_):
            pass
        previous = signal.signal(signal.SIGIO, unrelated)
        try:
            with self.assertRaises(PermissionError), ready():
                self.fail("claimed SIGIO with an existing handler")
            self.assertIs(signal.getsignal(signal.SIGIO), unrelated)
        finally:
            signal.signal(signal.SIGIO, previous)
