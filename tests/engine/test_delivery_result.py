"""A22/A24/A27–A29. Coverage, grade and delivery are independent."""
from contextlib import ExitStack, nullcontext, redirect_stderr, redirect_stdout
import errno
import os
import subprocess
import sys
from io import BytesIO, StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from disktest import echo, operator_io, workflow
from disktest.report import verify_saved_report
from disktest.model import Decision
from disktest.preferences import Preferences
from disktest.simulation import rehearse
from .test_diagnostics import entries
from .test_rehearsal import SCRIPT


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

    def test_scripted_pipe_loss_and_warning_backpressure_match_the_sealed_diagnostic(self):
        if os.geteuid() == 0:
            self.skipTest("requires ordinary account file permissions")
        for blocked in (None, "stdout", "stderr", "full-stderr"):
            with self.subTest(pipe=blocked), TemporaryDirectory() as folder, ExitStack() as stack:
                root = Path(folder)
                home = root/"home"
                home.mkdir(mode=0o500 if blocked and blocked.endswith("stderr") else 0o700)
                stack.callback(home.chmod, 0o700)
                outputs = dict(stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                if blocked:
                    read, write = os.pipe()
                    stack.callback(os.close, write)
                    if blocked == "full-stderr":
                        stack.callback(os.close, read)
                        # Observe actual backpressure on every supported Python.
                        # The child must inherit an ordinary blocking descriptor.
                        os.set_blocking(write, False)
                        with self.assertRaises(BlockingIOError):
                            while True:
                                os.write(write, bytes(4096))
                        with self.assertRaises(BlockingIOError):
                            os.write(write, b"x")
                        os.set_blocking(write, True)
                    else:
                        os.close(read)
                    outputs[blocked.split("-")[-1]] = write
                result = subprocess.run(
                    [sys.executable, "-IBS", str(SCRIPT), "--scripted", "read", "--report",
                     "--save-report", "--keep-evidence", str(root/"journal")],
                    env=dict(os.environ, HOME=str(home), XDG_STATE_HOME=str(root/"state"),
                             XDG_CONFIG_HOME=str(root/"config")), timeout=15, **outputs)
                trace, = (root/"state/disktest/logs").glob("session-*")
                events = entries(trace)
                self.assertEqual(result.returncode, 3 if blocked else 0)
                self.assertEqual(events[-1]["code"], result.returncode)
                self.assertEqual(sum(row["event"] == "report-unavailable" for row in events),
                                 int(blocked is not None))
                if blocked == "stdout":
                    self.assertEqual(result.stderr.count(b"Report incomplete"), 1)
                else:
                    self.assertIn(b"Result  PASS", result.stdout)
                if blocked in (None, "stdout"):
                    saved, = home.glob("*.report.txt")
                    with saved.open("rb") as body:
                        verify_saved_report(root/"journal", body)

    def test_preference_warning_never_joins_a_report_on_missing_stderr(self):
        if os.geteuid() == 0:
            self.skipTest("requires an ordinary account")
        for warning in ("open", "absent", "disconnected"):
            with self.subTest(warning=warning), TemporaryDirectory() as folder, ExitStack() as stack:
                root = Path(folder)
                settings = root/"config/disktest"
                settings.mkdir(parents=True, mode=0o700)
                prefs = settings/"preferences.json"
                prefs.write_bytes(b"{bad}\\n")
                prefs.chmod(0o600)
                cmd = [sys.executable, "-IBS", str(SCRIPT), "--scripted", "read", "--report",
                       "--keep-evidence", str(root/"journal")]
                error = subprocess.PIPE
                if warning == "absent":
                    cmd = ["/bin/sh", "-c", 'exec "$@" 2>&-', "trial"] + cmd
                if warning == "disconnected":
                    reader, error = os.pipe()
                    stack.callback(os.close, error)
                    os.close(reader)
                p = subprocess.run(cmd, env=dict(os.environ, HOME=folder, XDG_CONFIG_HOME=folder+"/config",
                                   XDG_STATE_HOME=folder+"/state"), stdout=subprocess.PIPE, stderr=error, timeout=15)
                self.assertEqual(p.returncode, 0)
                if warning == "open":
                    self.assertIn(b"Using built-in defaults", p.stderr)
                self.assertNotIn(b"Using built-in defaults", p.stdout)
                verify_saved_report(root/"journal", BytesIO(p.stdout))
