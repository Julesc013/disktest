"""A22/A24–A28. Real terminal input generations and independent text sinks."""
from contextlib import contextmanager, redirect_stdout
from io import StringIO
import os
import select
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from disktest import workflow
from disktest.simulation import rehearse
from .measure_terminals import Terminal
from .test_file_workloads import exercise
from .test_revised_report import finish


@contextmanager
def interactive(*, inherited_ignore=False):
    with TemporaryDirectory() as tmp:
        t = Terminal(tmp, 4, inherited_ignore=inherited_ignore)
        try:
            t.prepare()
            t.resize(100)
            t.send(b"yes\n")
            t.expect(b"Baseline health")
            t.send(b"\x03")
            t.expect(b"Resume [r]")
            yield t
        finally:
            t.close()


class Foreground(TestCase):
    def test_eof_at_review_saves_the_same_report_as_exit_but_never_approves(self):
        from hashlib import sha256
        from pathlib import Path
        from disktest.preferences import Preferences
        for answer in ("exit", EOFError(), KeyboardInterrupt()):
            with self.subTest(answer=answer), TemporaryDirectory() as root:
                defaults = Preferences(report_directory=root, debug_directory=root+"/diagnostics")
                screen = StringIO()
                with patch("builtins.input", side_effect=["1", "000007", "HPE", answer, "exit"]), \
                        patch.object(rehearse, "sleep"), patch.object(workflow, "choose", return_value="yes"), \
                        redirect_stdout(screen):
                    self.assertEqual(rehearse.exercise(None, defaults=defaults, save_report=True), 0)
                saved, = Path(root).glob("*.report.txt")
                report, _, digest = saved.read_bytes().rpartition(b"Report SHA-256  ")
                self.assertEqual(digest.strip(), sha256(report).hexdigest().encode())
                self.assertIn(b"Result  PASS", report)
                self.assertEqual(report.count(b"Approved  "), 1)
        with TemporaryDirectory() as root, redirect_stdout(StringIO()), \
                patch("builtins.input", side_effect=["1", "000007", "HPE"]), \
                patch.object(workflow, "choose", side_effect=EOFError):
            defaults = Preferences(report_directory=root, debug_directory=root+"/diagnostics")
            with self.assertRaises(EOFError):
                rehearse.exercise(None, defaults=defaults, save_report=True)
            self.assertFalse(list(Path(root).glob("*.report.txt")))

    def test_queued_retry_requires_input_after_its_own_preview(self):
        with interactive() as t:
            t.send(b"skip write\nretry write\napprove\n")
            t.expect(b"Review action")
            t.send(b"retry write\napprove\n")
            t.expect(b"Approve remaining")
            if select.select([t.fd], [], [], .4)[0]:
                t.pending += os.read(t.fd, 8192)
            self.assertNotIn(b"Approved  revision 2", t.pending)
            t.send(b"\x03")
            t.expect(b"Review action")
            t.send(b"retry skipped\n")
            t.expect(b"Approve remaining")
            t.send(b"approve\n")
            t.expect(b"Approved  revision 2")
            t.expect(b"Result")
            t.expect(b"PASS")
            t.finish("resume", revisions=2)

    def test_repeated_interrupt_refreshes_without_stacking_a_second_pause(self):
        with interactive(inherited_ignore=True) as t:
            t.send(b"\x03")
            self.assertTrue(select.select([t.fd], [], [], 2)[0], "interrupt did not refresh")
            t.expect(b"Resume [r]")
            t.send(b"resume\n")
            t.expect(b"Result")
            t.expect(b"PASS")
            t.expect(b"Review action")
            t.expect(b"Exit")
            t.send(b"\x03")
            self.assertTrue(select.select([t.fd], [], [], 2)[0])
            t.finish("resume")

    def test_clean_review_cannot_prompt_for_a_noop_revision(self):
        with exercise("write") as (s, w, _, _), redirect_stdout(StringIO()):
            finish(s, w)
            before = s.journal_witness
            with patch.object(workflow, "ask", return_value="approve") as prompt:
                self.assertFalse(workflow.retry(s, "reopen"))
                prompt.assert_not_called()
            self.assertEqual(s.journal_witness, before)
            self.assertEqual(s.decision().grade, "PASS")

    def test_broken_optional_recording_warns_once_and_does_not_change_grade(self):
        for short in (True, False):
            writes = []
            class Sink:
                def write(self, text):
                    writes.append(text)
                    if not short:
                        raise OSError("full")
                    return 1
                def flush(self):
                    pass
            @contextmanager
            def fake(*args, directory_fd, report=False):
                self.assertFalse(report)
                from pathlib import Path
                import os
                self.assertTrue(os.path.samestat(os.fstat(directory_fd), Path(args[0]).stat()))
                yield Path("example.log"), Sink()

            screen = StringIO()
            inputs = ["1", "000007", "HPE", "exit"]
            with patch.object(workflow, "activity_file", fake), patch.object(rehearse, "sleep"), \
                    patch("builtins.input", side_effect=inputs), patch.object(workflow, "choose", return_value="yes"), redirect_stdout(screen):
                self.assertEqual(rehearse.exercise(None, record="verbose"), 0)
            self.assertIn("Result                PASS", screen.getvalue())
            self.assertEqual(screen.getvalue().count("Recording incomplete"), 1)
            self.assertEqual(len(writes), 1)
