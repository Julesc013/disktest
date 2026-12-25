"""A04/A11/A14/A16/A23/A28. A reader must not break its own order's lease."""
from contextlib import redirect_stdout
from io import BytesIO, StringIO
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from disktest.controls import Command
from disktest.evidence import replay
from disktest.report import verify_saved_report
from disktest.session import Session
from disktest.simulation.rehearse import exercise
from disktest.supervision import supervised_read, supervised_write
from .test_scratch_exclusion import peer
from .test_scratch_file import ready, step


class LeasedReader(TestCase):
    def test_order_exports_the_last_review_even_if_exit_loses_the_image(self):
        for case in ("clean", "before", "after"):
            with self.subTest(case=case), TemporaryDirectory() as tmp, redirect_stdout(StringIO()):
                keep, report = Path(tmp)/"records", StringIO()
                original, outcomes = Session.control, []
                def intercept(s, request):
                    if request.command is not Command.EXIT:
                        return original(s, request)
                    image = s.binding.opened.handle
                    verify = s.journal.verify_final
                    def late(witness):
                        verify(witness)
                        if case == "after":
                            self.assertEqual(peer(image.path), "blocked")
                    if case == "before":
                        self.assertEqual(peer(image.path), "blocked")
                    with patch.object(s.journal, "verify_final", late):
                        outcomes.append(original(s, request))
                    result = replay(keep, s.journal_witness)
                    self.assertTrue(result.verified)
                    self.assertEqual(result.history.review.method, "exit" if case == "clean" else "custody")
                    return outcomes[-1]
                with patch.object(Session, "control", intercept):
                    code = exercise("read", report, fixture="hpe-ssd", keep=keep)
                self.assertEqual(outcomes, [case == "clean"])
                self.assertEqual(code, 0 if case == "clean" else 3)
                body = report.getvalue().encode()
                self.assertIn(b"Result  PASS" if case == "clean" else b"Result  No grade", body)
                verify_saved_report(keep, BytesIO(body), incomplete=bool(code))

    def test_transfer_uses_the_held_image_until_the_last_descendant(self):
        for unit in (512, 4096):
            for when in ("never", "after", "before", "write-gate"):
                with self.subTest(unit=unit, when=when), ready(unit) as row:
                    s, layout, worker, image, _, _, root = row
                    for name in "baseline label activity health".split():
                        step(s, layout, worker, name)
                    if when == "write-gate":
                        step(s, layout, worker, "read")
                        step(s, layout, worker, "clear")
                    ticket = s.launch(s.choose(0), s.plan.target, 0)
                    def cancelled():
                        if when in ("before", "write-gate"):
                            self.assertEqual(peer(image.path), "blocked")
                        return False
                    launch = supervised_write if when == "write-gate" else supervised_read
                    with launch(s, ticket, image, hold=True, noise=65536, cancelled=cancelled) as job:
                        for _ in range(512):
                            if job.leader_exited or job.settled or job.uncertain:
                                break
                            job.poll(0, timeout=.02)
                        if when in ("before", "write-gate"):
                            self.assertFalse(job.started)
                        else:
                            self.assertTrue(job.leader_exited)
                            if when == "after":
                                self.assertEqual(peer(image.path), "blocked")
                            job.release()
                    self.assertTrue(job.settled)
                    self.assertEqual(s.lost, when != "never")
                    self.assertTrue(replay(root, s.journal_witness).verified)
                    if when == "write-gate":
                        self.assertEqual(os.pread(image._file_fd, unit, 0), bytes(unit))
                    if when == "never":
                        self.assertEqual(s.choose(0).method, "clear")
                        self.assertEqual(job.reaped, 2)

    def test_public_sample_requires_the_complete_blank_layout_after_the_last_poll(self):
        from disktest.simulation.rehearse import FileOrder
        for point in ("clean", "front", "backup"):
            with self.subTest(point=point), TemporaryDirectory() as tmp, redirect_stdout(StringIO()):
                keep, report = Path(tmp)/"records", StringIO()
                transfer, seen = FileOrder.transfer, []
                def watch(order, ticket, cancelled):
                    if ticket.action.method != "write":
                        return transfer(order, ticket, cancelled)
                    def poll():
                        answer = cancelled()
                        if not seen:
                            seen.append(order.worker.session)
                            if point != "clean":
                                pos = 0 if point == "front" else order.file.capacity-1
                                self.assertEqual(os.pwrite(order.file._file_fd, b"!", pos), 1)
                        return answer
                    return transfer(order, ticket, poll)
                complete = Session.complete_supervised_io
                def settle(session, receiver, ticket, result, now, **kw):
                    complete(session, receiver, ticket, result, now, **kw)
                    if ticket.action.method == "write" and point != "clean":
                        self.assertEqual(session.journal.history.sample_bytes, 0)
                with patch.object(FileOrder, "transfer", watch), patch.object(Session, "complete_supervised_io", settle):
                    code = exercise("read", report, fixture="hpe-ssd", keep=keep)
                self.assertEqual(len(seen), 1)
                session = seen[0]
                state = replay(keep, session.journal_witness)
                self.assertTrue(state.verified)
                self.assertEqual(state.history.sample_bytes, 512 if point == "clean" else 0)
                self.assertEqual(code, 0 if point == "clean" else 3)
                self.assertEqual(session.decision().grade, "PASS" if point == "clean" else None)
                self.assertFalse(state.history.unresolved)
                verify_saved_report(keep, BytesIO(report.getvalue().encode()), incomplete=bool(code))
