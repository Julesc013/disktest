"""A04/A12/A23/A24. A live control panel cannot settle a blocked system call."""
from dataclasses import replace
import os
import signal
import threading
from unittest import TestCase
from unittest.mock import patch

from disktest import execution
from disktest.controls import Actor
from disktest.simulation.direct_fixture import trial
from .test_direct_order import prepare


class SlowCall(TestCase):
    def exercise(self, operation, answer):
        opened = threading.Event()
        snapshots, returned, launches = [], [], []
        delayed = []
        main = threading.get_ident()

        def show(session, now):
            self.assertEqual(threading.get_ident(),main)
            snapshots.append((session.active,session.actor,session.decision().grade,tuple(returned)))
            opened.set()

        with trial(request_bytes=8192) as (order, image, records, *rest):
            ui = prepare(order)
            original = getattr(os,operation) if operation != "command" else order.owner.host_access.submit

            def blocked(*args):
                s = ui.session
                if s and s.active and args[0] == order.owner.disk_fd:
                    method = s.active.action.method
                    launches.append((method,s.active.sequence))
                    if not delayed:
                        delayed.append(s.active)
                        os.kill(os.getpid(),signal.SIGINT)
                        returned.append(opened.wait(1.5))
                return original(*args)

            if operation == "command":
                mock = patch.object(order.owner,"host_access",replace(order.owner.host_access,submit=blocked))
            else:
                mock = patch.object(os,operation,blocked)
            with mock, patch.object(execution,"_ready",return_value=True):
                execution.run_session(lambda:order.start(ui,ui.preview), submit=order.submit,
                    transfer=order.transfer,show=show,prompt=lambda p:answer,
                    repaint=lambda *args:None,interactive=True,
                    suspend=lambda s:s.lost or s.possible or s.concerns or s.sequence>32)
            self.assertEqual(returned,[True],operation)
            self.assertEqual(snapshots[0],(delayed[0],Actor.PAUSE_REQUESTED,None,()))
            self.assertIsNone(ui.session.active)
            if answer == "resume":
                self.assertEqual(ui.session.decision().grade,"PASS")
            else:
                self.assertIsNone(ui.session.decision().grade)
                self.assertNotIn("zero",[m for m,n in launches])
            return launches

    def test_resume_during_a_delayed_request_does_not_issue_the_operation_twice(self):
        for op in ("pwritev","preadv","fsync","command"):
            with self.subTest(op=op):
                launches = self.exercise(op,"resume")
                if op == "pwritev":
                    self.assertEqual(sum(m=="write" for m,_ in launches),1)
                    self.assertEqual(sum(m=="zero" for m,_ in launches),8)

    def test_end_while_a_sample_write_is_blocked_waits_for_the_receipt(self):
        self.assertEqual(self.exercise("pwritev","end"),[("write",2)])
