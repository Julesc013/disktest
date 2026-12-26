"""A04/A11/A12/A20/A28. The last operator poll can outlive the evidence slot."""
import os
from unittest import TestCase
from unittest.mock import patch

from disktest import direct_io
from disktest.diagnostic_checkpoint import NAME, observe
from disktest.evidence import replay
from disktest.simulation.direct_fixture import Station, trial
from disktest.simulation.host_fixture import _workspace
from .test_direct_diagnostic import start
from .test_direct_order import launch, prepare, run, step
from .test_parent_process import received
from .test_received_partitions import incoming


def replace_receipt(folder, change):
    path = folder/NAME
    body = path.read_bytes()
    if change == "replaced":
        path.rename(folder/"original")
        path.write_bytes(body)
        path.chmod(0o600)
    if change == "edited":
        path.write_bytes(body[:-1]+bytes([body[-1]^1]))


class LastHandoff(TestCase):
    def test_receipt_changes_in_the_last_control_poll_prevent_effects(self):
        for operation in ("sample","remove"):
            for change in ("clean","replaced","edited"):
                with self.subTest(operation=operation,change=change), incoming(received(512)) as (order,image,removed):
                    ui = prepare(order)
                    issue = direct_io.call
                    chosen = os.pwritev if operation=="sample" else direct_io._remove_child
                    seen, issued = [], []

                    def send(function, *args, **kwargs):
                        if function is not chosen or seen:
                            return issue(function,*args,**kwargs)
                        def execute(*values):
                            issued.append(function)
                            return function(*values)
                        check = ui.session.submission_cancelled
                        def poll(ticket):
                            answer = check(ticket)
                            if not seen:
                                seen.append(ticket.action.method)
                                replace_receipt(order.recorder.directory,change)
                            return answer
                        with patch.object(ui.session,"submission_cancelled",poll):
                            return issue(execute,*args,**kwargs)

                    with patch.object(direct_io,"call",send):
                        s = run(order,ui)
                    self.assertTrue(seen)
                    clean = change=="clean"
                    self.assertEqual(issued,[chosen] if clean else [])
                    self.assertEqual(len(removed),int(clean))
                    self.assertEqual(s.decision().grade,"PASS" if clean else None)
                    if not clean:
                        self.assertTrue(s.lost)
                        if operation=="sample":
                            self.assertEqual(image.read_bytes(),received(512))
                        self.assertEqual(replay(order.recorder.directory,s.journal_witness).history.review.decision,
                                         s.decision())

    def test_firmware_receipt_changed_after_idle_before_the_actual_command(self):
        for change in ("clean","edited","replaced"):
            with self.subTest(change=change), _workspace(512) as base:
                root = base/"kept"
                root.mkdir(mode=0o700)
                station = Station()
                with observe(root), trial(records=root, firmware=station) as (order,image,*_):
                    s = start(order,station)
                    self.assertEqual(step(order,s),"baseline")
                    ticket = launch(s)
                    check = s.submission_cancelled
                    seen = []
                    def poll(t):
                        answer = check(t)
                        if s._diagnostic is not None and not s._diagnostic.submitted:
                            seen.append(t)
                            replace_receipt(root,change)
                        return answer
                    with patch.object(s,"submission_cancelled",poll):
                        callback = order.submit(ticket,s.clock)
                    self.assertEqual(seen,[ticket])
                    self.assertEqual(len(station.commands),int(change=="clean"))
                    if change=="clean":
                        callback(1)
                        callback(2)
                    else:
                        self.assertIsNone(callback)
                        self.assertTrue(s.lost)
                    self.assertIsNone(s.active)
                    self.assertIsNone(s.decision().grade)
                    self.assertFalse(any(image.read_bytes()))
