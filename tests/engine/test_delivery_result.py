"""A22/A24/A27–A29. Coverage, grade and delivery are independent."""
from contextlib import nullcontext, redirect_stderr, redirect_stdout
import errno
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from disktest import echo, operator_io, workflow
from disktest.report import verify_saved_report
from disktest.model import Decision
from disktest.preferences import Preferences
from disktest.simulation import rehearse


class DeliveryResult(TestCase):
    def test_an_attributed_failure_can_have_no_outstanding_work(self):
        for decision, text in (
                (Decision("PASS", (), ()), "complete"),
                (Decision("FAIL", (), ("medium",)), "no checks outstanding"),
                (Decision("FAIL", ("worker",), ("medium",)), "incomplete"),
                (Decision("PASS", ("surface",), (), "read"), "incomplete"),
                (Decision(None, ("custody",), ()), "incomplete")):
            with self.subTest(decision=decision):
                self.assertEqual(decision.complete, text == "complete")
                self.assertEqual(decision.procedure_status(), "Procedure  " + text)
                fields = {line.key.strip(): line.text for line in echo._assessment(decision)}
                self.assertEqual(fields["Procedure"], text)

    def test_scripted_save_failure_is_an_output_error_even_when_the_drive_passes(self):
        original = workflow.activity_file
        for error in (None, errno.ENOSPC, errno.EACCES):
            for retain in (False, True):
                with self.subTest(error=error, retain=retain), TemporaryDirectory() as folder:
                    root = Path(folder)
                    prefs = Preferences(debug_directory=folder+"/debug", report_directory=folder)
                    out, warning = StringIO(), StringIO()

                    def destination(*args, **kwargs):
                        if kwargs.get("report") and error:
                            raise OSError(error, "report storage unavailable")
                        return original(*args, **kwargs)

                    with redirect_stdout(out), redirect_stderr(warning), \
                            patch.object(workflow, "activity_file", destination):
                        status = rehearse.exercise("read", fixture="hpe-ssd", defaults=prefs,
                                                   keep=root/"journal" if retain else None, save_report=True)
                    self.assertIn("PASS", out.getvalue())
                    self.assertEqual((root/"journal/rc14-evidence.dtf").exists(), retain)
                    self.assertEqual(len(list(root.glob("*.report.txt"))), int(not error))
                    self.assertEqual(status, 3 if error else 0)
                    if error:
                        self.assertIn("Report unavailable", warning.getvalue())
                        self.assertNotIn("Saved report", out.getvalue())
                        self.assertEqual(str(root/"journal") in warning.getvalue(), retain)

    def test_a_failed_sink_does_not_discard_the_other_requested_report(self):
        class ClosedPipe(StringIO):
            def write(self, text):
                raise BrokenPipeError()

        for failed in ("stdout", "write", "confirm"):
            with self.subTest(failed=failed), TemporaryDirectory() as folder:
                root = Path(folder)
                prefs = Preferences(debug_directory=folder+"/debug", report_directory=folder)
                output = ClosedPipe() if failed == "stdout" else StringIO()
                screen, warning = StringIO(), StringIO()
                fault = nullcontext() if failed == "stdout" else patch.object(
                    operator_io._Text, failed, side_effect=OSError(errno.ENOSPC, "delivery unavailable"))
                with redirect_stdout(screen), redirect_stderr(warning), fault:
                    status = rehearse.exercise("read", output, fixture="hpe-ssd", defaults=prefs,
                                               keep=root/"journal", save_report=True)
                self.assertEqual(status, 3)
                if failed == "stdout":
                    self.assertIn("Saved report", screen.getvalue())
                    saved, = root.glob("*.report.txt")
                    with saved.open("rb") as stream:
                        verify_saved_report(root/"journal", stream)
                else:
                    self.assertNotIn("Saved report", screen.getvalue())
                    self.assertIn("Report unavailable", warning.getvalue())
                    self.assertIn("Result  PASS", output.getvalue())
