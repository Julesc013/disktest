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
    lease = Lease()
    with recording(settings, "guided") as trace, patch.object(sas_order, "acquire", kernel), \
            trial(external=lease, unit=4096) as (order, image, records, *_):
        assert order.owner.host_access is None and lease.held
        ui = order.intake(long_step="verify")
        lease.busy = branch == "busy"
        trace.code = conduct(order, ui, trace, settings, save_report=True)
        assert lease.held
        if branch == "decline":
            assert not any(image.read_bytes()) and ui.session is None and trace.code == 0
            assert not list(root.glob("*.txt"))
        else:
            passed = branch == "pass"
            assert trace.code == (0 if passed else 3)
            assert any(image.read_bytes()) == passed
            assert ui.session.decision().grade == ("PASS" if passed else None)
            assert len(order.owner.destinations) == 3
            saved, = root.glob("*.report.txt")
            log, = root.glob("*.log.txt")
            assert log.read_text().count("Approved  revision") == 1
            with saved.open("rb") as body:
                verify_saved_report(records, body, incomplete=not passed)
    assert not lease.held
    print("Verified and released", flush=True)


class OperatorWorkflow(TestCase):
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
        for branch in ("decline", "pass", "busy"):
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
                    t.expect(b"Brand on Quality Order")
                    t.send(b"HPE\n")
                    t.expect(b"Start or change")
                    t.expect(b"Exit")
                    t.send(b"exit\n" if branch == "decline" else b"\x1b[D\n")
                    if branch == "pass":
                        t.expect(b"Details, report")
                        t.send(b"\x04")
                    t.expect(b"Verified and released")
                except OSError as error:
                    self.fail((error, t.pending[-680:]))
                finally:
                    t.close()
