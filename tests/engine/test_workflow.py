"""A01/A04/A12/A24–A28. One real foreground terminal, substituted Linux calls."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from . import measure_terminals
from .test_native_order import Lease, kernel
from disktest import sas_order
from disktest.diagnostics import recording
from disktest.preferences import Preferences
from disktest.simulation.direct_fixture import trial


def foreground(branch):
    from disktest.workflow import conduct
    from disktest.operator_io import verify_saved_report

    root = Path.cwd()
    settings = Preferences(report_directory=str(root), log_directory=str(root),
                           debug_directory=str(root/"debug"), recording="verbose")

    class ObservedLease(Lease):
        stopped = False

        def observe_activity(self, scope, sequence, drive, ordinal):
            # Conflict first appears at the approved baseline. Both earlier
            # independent observations were quiet.
            self.busy = sequence > 0 and branch == "busy"
            if branch in ("lost-review", "lost-consent"):
                if sequence > 0 and not self.stopped:
                    import signal
                    self.stopped = True
                    signal.raise_signal(signal.SIGINT)
                if sequence == 0 and ordinal == (3 if branch == "lost-review" else 4):
                    self.live = False
            return super().observe_activity(scope, sequence, drive, ordinal)

    lease = ObservedLease()
    with recording(settings, "guided") as trace, patch.object(sas_order, "acquire", kernel), \
            trial(external=lease, unit=4096) as (order, image, records, *_):
        assert order.owner.host_access is None and lease.held
        ui = order.intake(long_step="verify")
        if branch.startswith("late-"):
            from disktest import workflow
            receive, control = workflow.review_command, workflow.control
            events = []
            def answer(session):
                if not lease.live:
                    return "exit"
                command = receive(session)
                if branch != "late-closing":
                    lease.live = False
                return command

            def closing(session, command, *args, **kw):
                if command is workflow.Command.EXIT and branch == "late-closing":
                    lease.live = False
                return control(session, command, *args, **kw)

            with patch.object(workflow,"review_command",answer), patch.object(workflow,"control",closing), \
                    patch.object(trace,"event",wraps=trace.event) as events:
                trace.code = conduct(order, ui, trace, settings, save_report=True)
            assert sum(c.args[0]=="incomplete" for c in events.call_args_list)==1
        else:
            trace.code = conduct(order, ui, trace, settings, save_report=True)
        assert lease.held
        if branch == "decline":
            assert not any(image.read_bytes()) and ui.session is None and trace.code == 0
            assert not list(root.glob("*.txt"))
        else:
            passed = branch == "pass"
            assert trace.code == (0 if passed else 3)
            assert any(image.read_bytes()) == (passed or branch.startswith("late-"))
            assert ui.session.decision().grade == ("PASS" if passed else None)
            assert len(order.owner.destinations) == 3
            saved, = root.glob("*.report.txt")
            log, = root.glob("*.log.txt")
            assert log.read_text().count("Approved  revision") == 1
            if branch.startswith("late-"):
                last = log.read_text().rsplit("Assessment",1)[-1]
                assert "No grade" in last and "exclusive use unconfirmed" in last and "PASS" not in last, last
            with saved.open("rb") as body:
                verify_saved_report(records, body, incomplete=not passed)
    assert not lease.held
    print("Verified and released", flush=True)


class OperatorWorkflow(TestCase):
    def test_busy_at_inspection_or_before_consent_never_reaches_approval(self):
        from disktest.simulation.direct_fixture import Station
        for issue in ("busy", "active", "foreign", "missing", "changed", None):
            station = Station(None if issue == "changed" else issue)
            with self.subTest(issue=issue), trial(firmware=station) as (order, image, records, *_):
                ui = order.intake(long_step="verify")
                ui.answer("000123")
                ui.answer("HPE")
                if issue in ("busy", "active", "foreign", "missing"):
                    with self.assertRaises(PermissionError):
                        order.prepare_records(ui)
                    self.assertIsNone(ui.preview_witness)
                else:
                    self.assertEqual(order.prepare_records(ui), records)
                    ui.answer("none")
                    if issue:
                        station.issue = "busy"
                        with self.assertRaises(PermissionError):
                            order.begin(ui)
                    else:
                        with patch.object(order, "start", return_value="approved") as start:
                            self.assertEqual(order.begin(ui), "approved")
                            start.assert_called_once_with(ui, ui.preview)
                        self.assertEqual(station.events, [(0, 1), (0, 2)])
                self.assertIsNone(ui.session)
                self.assertFalse(any(image.read_bytes()))
                self.assertFalse(station.commands)

    def test_continuation_observes_activity_before_preview_and_after_the_reply(self):
        from disktest import workflow
        from disktest.controls import Command
        from disktest.execution import control
        from disktest.evidence import replay
        from disktest.simulation.direct_fixture import Station, entry
        from .test_direct_order import step

        for fault in ("busy", "active", "changed", "failed", "hidden", "clean"):
            lease, firmware = Lease(), Station()
            with self.subTest(fault=fault), patch.object(sas_order, "acquire", kernel), \
                    trial(external=lease, firmware=firmware, unit=4096) as (order, image, records, *_):
                ui = order.intake(long_step="verify")
                ui.answer("000123")
                ui.answer("HPE")
                order.prepare_records(ui)
                ui.answer("none")
                s = order.begin(ui)
                self.assertEqual(step(order, s), "baseline")
                self.assertTrue(control(s, Command.END))
                self.assertEqual([step(order, s), step(order, s)], ["verify", "post"])
                lease.busy = fault == "busy"
                if fault == "active":
                    firmware.issue = "active"
                if fault in ("failed", "hidden"):
                    firmware.history.append(entry(7,code=1,address=2,sense=(3,17,0)))

                def answer(*_, **options):
                    lease.busy = fault == "changed"
                    return "approve"

                with patch.object(lease, "observe_activity", wraps=lease.observe_activity) as observe, \
                        patch.object(workflow, "confirmation", side_effect=answer) as prompt, \
                        patch.object(workflow, "show_panel"), patch.object(workflow, "say"):
                    if fault == "hidden":
                        observe.side_effect = OSError("independent observer stopped")
                    ok = workflow.retry(s, "reopen")
                    self.assertEqual(ok, fault == "clean")
                    self.assertEqual(prompt.called, fault in ("changed", "clean"))
                    calls = [call.args for call in observe.call_args_list]
                    self.assertEqual(len(calls), 1 + int(prompt.called))
                    self.assertEqual(len({(a[0], a[1], a[3]) for a in calls}), len(calls))
                    self.assertTrue(all(a[1] == 0 and a[2] is order.drive for a in calls))
                    self.assertFalse(s.reopening)
                    adverse = fault in ("active", "failed", "hidden")
                    self.assertEqual(s.lost, adverse)
                    self.assertEqual(s.approval_revision, 1 + int(ok))
                    self.assertEqual(replay(records, s.journal_witness).history.review.revision, s.approval_revision)
                    self.assertFalse(any(image.read_bytes()))
                    if not ok:
                        # A busy observer with unchanged history may recover.
                        # A contrary history survives restoration of both inputs.
                        observe.side_effect = None
                        firmware.history.clear()
                        firmware.issue = None
                        lease.busy = False
                        prompt.side_effect = None
                        prompt.return_value = "approve"
                        self.assertEqual(workflow.retry(s, "reopen"),not adverse)
                        if adverse:
                            self.assertFalse(order.owner._active)
                            self.assertFalse(any(image.read_bytes()))
                            self.assertIsNone(s.decision().grade)
                            continue
                    self.assertIs(order.begin(ui), s)
                    self.assertEqual(step(order, s), "write")
                    self.assertTrue(any(image.read_bytes()))

    def test_held_order_cannot_use_scripted_approval_or_a_hidden_display(self):
        from disktest.workflow import conduct
        from disktest.simulation.defaults import ORDER

        with TemporaryDirectory() as root, patch.object(sas_order, "acquire", kernel):
            settings = Preferences(debug_directory=root)
            with recording(settings, "guided") as trace, trial(external=Lease()) as (order, image, *_):
                ui = order.intake()
                for args in ({"scripted": ORDER}, {"display": "none"}):
                    with self.subTest(args=args), self.assertRaises(PermissionError):
                        conduct(order, ui, trace, settings, **args)
                    self.assertEqual(ui.prompt, "quality-order")
                    self.assertIsNone(ui.session)
                    self.assertFalse(any(image.read_bytes()))

    def test_held_order_uses_the_foreground_workflow_through_replay(self):
        from disktest.workflow import conduct
        self.assertTrue(callable(conduct))
        for branch in ("decline", "pass", "busy", "lost-review", "lost-consent",
                       "late-details", "late-report", "late-exit", "late-closing"):
            with self.subTest(branch=branch), TemporaryDirectory() as tmp:
                program = Path(tmp, "foreground.py")
                program.write_text("import sys\nsys.path.insert(0,%r)\n"
                                   "from tests.engine.test_workflow import foreground\n"
                                   "foreground(%r)\n" % (str(Path(__file__).resolve().parents[2]), branch))
                with patch.object(measure_terminals, "SCRIPT", program), patch.dict(os.environ, TERM="xterm-256color"):
                    t = measure_terminals.Terminal(tmp, 1)
                try:
                    t.resize(100)
                    t.expect(b"Quality Order")
                    t.send(b"000123\n")
                    t.expect(b"Brand on order")
                    t.send(b"HPE\n")
                    t.expect(b"Start or change")
                    t.expect(b"Exit")
                    t.send(b"exit\n" if branch == "decline" else b"\x1b[D\n")
                    if branch == "pass":
                        t.expect(b"Review action")
                        t.send(b"\x04")
                    if branch.startswith("late-"):
                        t.expect(b"Review action")
                        cmd = branch.split("-")[1]
                        t.send((cmd if cmd!="closing" else "exit").encode()+b"\n")
                        after = t.expect(b"exclusive use unconfirmed")
                        self.assertIn(b"No grade",after)
                        self.assertNotIn(b"PASS",after)
                    if branch.startswith("lost-"):
                        t.expect(b"Resume [r]")
                        t.send(b"end\n")
                        t.expect(b"Review action")
                        t.send(b"reopen\n")
                        if branch == "lost-consent":
                            t.expect(b"Approve remaining")
                            t.send(b"approve\n")
                        t.expect(b"Reopen refused")
                        # An obsolete review menu must not be required to
                        # reach incomplete closeout. EOF cannot grant work.
                        t.send(b"\x04")
                    t.expect(b"Verified and released")
                except OSError as error:
                    self.fail((error, t.pending[-680:]))
                finally:
                    t.close()
