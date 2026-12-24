"""A04/A11/A12/A16/A28. Revoke at the end of a real, successful observation."""
from io import StringIO
import os
import signal
from unittest import TestCase
from unittest.mock import patch

from disktest import binding, ext4
from disktest.controls import Command, ControlRequest
from disktest.evidence import replay
from disktest.report import export_prefix
from .test_direct_order import prepare, run, trial as direct
from .test_ext4_order import ORDER, tool, trial
from .test_scratch_exclusion import peer
from .test_scratch_file import ready, step


class LeaseBreak(TestCase):
    def test_arrival_as_last_lock_snapshot_returns(self):
        for point in ("label", "exit"):
            with self.subTest(point=point):
                last = self.snapshot(point, None)
                self.assertGreater(last, 0)
                self.snapshot(point, last)

    def snapshot(self, point, cut):
        with ready() as (s, layout, worker, image, _, _, root):
            for name in (ORDER if point == "exit" else ["baseline"]):
                step(s, layout, worker, name)
            lock, submit, final = binding._has_lock, os.pwrite, s.journal.verify_final
            checks, writes, arrivals = [], [], []
            armed = point == "label"
            def verify(witness):
                nonlocal armed
                final(witness)
                armed = True
            def observe(*args, **kwargs):
                result = lock(*args, **kwargs)
                if armed and not writes and result and kwargs.get("leased"):
                    checks.append(True)
                    if len(checks) == cut:
                        arrivals.append(peer(image.path))
                return result
            def record(fd, data, offset):
                if fd == image._file_fd:
                    writes.append(offset)
                return submit(fd, data, offset)
            with patch.object(binding, "_has_lock", observe), patch.object(os, "pwrite", record), \
                    patch.object(s.journal, "verify_final", verify):
                if point == "exit":
                    accepted = s.control(ControlRequest(s.control_revision, None, Command.EXIT))
                else:
                    step(s, layout, worker, "label")
            self.assertEqual(arrivals, ["blocked"] if cut else [])
            self.assertEqual(writes, [] if cut or point == "exit" else [layout.windows[0][0], 0])
            self.assertEqual(s.lost, bool(cut))
            state = replay(root, s.journal_witness)
            self.assertTrue(state.verified)
            if point == "exit":
                self.assertIs(accepted, not cut)
                self.assertIs(s.closed, not cut)
                self.assertEqual(s.decision().grade, None if cut else "PASS")
                self.assertEqual(state.history.review.method, "custody" if cut else "exit")
                out = StringIO()
                export_prefix(root, s.journal_witness, out)
                self.assertEqual("Result  PASS" in out.getvalue(), not cut)
            return len(checks)

    def test_waiting_opener_cannot_acquire_inside_the_submitted_call(self):
        with ready() as (s, layout, worker, image, *_):
            step(s, layout, worker, "baseline")
            submit, arrivals = os.pwrite, []
            def record(fd, data, offset):
                if fd == image._file_fd:
                    arrivals.extend([peer(image.path), peer(image.path)])
                return submit(fd, data, offset)
            with patch.object(os, "pwrite", record):
                step(s, layout, worker, "label")
            self.assertEqual(arrivals, ["blocked", "blocked"])
            self.assertTrue(s.lost)
            self.assertIsNone(s.decision().grade)

    def test_peer_during_clear_review_becomes_custody_loss(self):
        with trial() as (s, layout, worker, image, _, _, root), patch.object(ext4, "_invoke", tool):
            for name in ORDER[:ORDER.index("clear")+1]:
                step(s, layout, worker, name)
            original, arrivals = os.pread, []
            def read(fd, count, offset):
                data = original(fd, count, offset)
                if fd == image._file_fd and not arrivals:
                    arrivals.append(peer(image.path))
                return data
            with patch.object(os, "pread", read):
                accepted = s.review_binding(0)
            self.assertEqual(arrivals, ["blocked"])
            self.assertFalse(accepted or s.approved)
            self.assertTrue(s.lost)
            self.assertEqual(replay(root, s.journal_witness).history.review.method, "custody")

    def test_no_approval_when_notification_is_masked(self):
        mask = signal.pthread_sigmask(signal.SIG_BLOCK, {signal.SIGIO})
        try:
            with self.assertRaises(PermissionError), ready():
                self.fail("SIGIO masked during admission")
        finally:
            signal.pthread_sigmask(signal.SIG_SETMASK, mask)

    def test_direct_owner_rechecked_after_poll(self):
        for arrival in (False, True):
            with self.subTest(arrival=arrival), direct(unit=4096) as (order, image, root, *_):
                ui = prepare(order, "write")
                transfer, arrivals = order.transfer, []
                def watch(ticket, cancelled):
                    def poll():
                        answer = cancelled()
                        if arrival and order.owner.image_leased and not arrivals:
                            arrivals.append(peer(image))
                        return answer
                    return transfer(ticket, poll)
                with patch.object(order, "transfer", watch), patch.object(os, "pwritev", wraps=os.pwritev) as write:
                    s = run(order, ui)
                self.assertEqual(arrivals, ["blocked"] if arrival else [])
                self.assertEqual(bool(write.call_count), not arrival)
                self.assertEqual(s.decision().grade, None if arrival else "PASS")
                self.assertTrue(replay(root, s.journal_witness).verified)
