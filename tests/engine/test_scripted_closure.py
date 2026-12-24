"""A13/A19/A22/A28. No more observations exist after a scripted terminal abort."""
from contextlib import redirect_stdout
from io import BytesIO, StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from disktest.simulation import direct_fixture, rehearse
from disktest import execution
from disktest.operator_io import verify_saved_report


class Outcome(direct_fixture.Station):
    def submit(self, raw, header):
        if (raw[0] == 0x4d and self.running and self.polls == 1 and
                self.running == self.issue[0]):
            failed = direct_fixture.entry(7, code=self.running, address=7, sense=(3, 17, 0))
            aborted = direct_fixture.entry(1, code=self.running)
            self.history.insert(0, failed if self.issue[1] else aborted)
            self.running = None
        return super().submit(raw, header)


class ScriptedClosure(TestCase):
    def test_abort_does_not_wait_for_input_or_mask_a_failed_diagnostic(self):
        for affected, failed, grade in ((0, False, "PASS"), (1, True, "FAIL"),
                                        (1, False, "No grade"), (2, False, "No grade")):
            with self.subTest(affected=affected, failed=failed), TemporaryDirectory() as tmp:
                station = Outcome((affected, failed))
                now = 0.0
                def sleep(seconds):
                    nonlocal now
                    now += seconds
                    if now > 8:
                        self.fail("scripted run still waiting after both terminal observations")
                report, root = StringIO(), Path(tmp)/"records"
                with patch.object(direct_fixture, "Station", return_value=station), redirect_stdout(StringIO()), \
                        patch.object(execution, "monotonic", side_effect=lambda: now), \
                        patch.object(execution, "sleep", side_effect=sleep):
                    code = rehearse.exercise("smart", fixture="sas-direct", short_test=True, tail_sample=True,
                                              keep=root, keep_native=True, report_to=report)
                self.assertEqual(code, 0 if grade == "PASS" else 3)
                self.assertEqual(station.commands, ["1d2000000000", "1d4000000000"])
                self.assertGreaterEqual(now, 2)
                text = report.getvalue()
                self.assertIn("Result  "+grade+"\n", text)
                self.assertEqual(text.count("post  ok\n"), 1)
                self.assertEqual(text.count("exit  ok\n"), 1)
                if grade == "No grade":
                    self.assertIn(("short" if affected == 1 else "extended")+"-self-test  aborted", text)
                verify_saved_report(root, BytesIO(text.encode()))

    def test_late_loss_does_not_erase_a_confirmed_failure_or_create_one(self):
        for failed in (False, True):
            for when in ("before", "dispatch", "after"):
                class Lost(Outcome):
                    def observe_activity(self, scope, sequence, drive, ordinal):
                        # The dispatch recheck precedes acceptance. Inject
                        # an actual late loss while the extended test runs,
                        # independently of the number of pre-start checks.
                        session = self.read_session()
                        if session and session.active and session.active.action.method=="extended-self-test":
                            if when=="after" and self.running==2:
                                self.live = False
                                return None
                            if len(self.commands)==1 and ordinal=={"before":1,"dispatch":2}.get(when):
                                return None
                        return super().observe_activity(scope, sequence, drive, ordinal)

                with self.subTest(when=when, failed=failed), TemporaryDirectory() as tmp:
                    station = Lost((int(failed), True))
                    folder = Path(tmp)/"evidence"
                    report, screen = StringIO(), StringIO()
                    with patch.object(direct_fixture, "Station", return_value=station), redirect_stdout(screen):
                        code = rehearse.exercise("smart", fixture="sas-direct", short_test=True,
                                                  keep=folder, keep_native=True, report_to=report)
                    self.assertEqual(code, 3)
                    self.assertEqual(len(station.commands), 2 if when == "after" else 1)
                    raw = report.getvalue().encode()
                    grade = b"FAIL" if failed else b"No grade"
                    self.assertIn(b"Result  "+grade+b"\n", raw)
                    self.assertIn(grade.decode(), screen.getvalue().split("unconfirmed.")[-1])
                    self.assertEqual(b"Outstanding effect" in raw, when == "after")
                    verify_saved_report(folder, BytesIO(raw), incomplete=True)
                    with self.assertRaises(ValueError):
                        verify_saved_report(folder, BytesIO(raw))
                    with self.assertRaises(ValueError):
                        verify_saved_report(folder, BytesIO(raw.replace(grade, b"PASS")), incomplete=True)
