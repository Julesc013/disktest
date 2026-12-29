"""A06/A16/A20. Never turn a clean cancellation into an access error or vice versa."""
import errno
import json
import os
from unittest import TestCase
from unittest.mock import patch

from disktest import sas_order, workshop
from disktest.controls import Command
from disktest.execution import control
from .test_direct_order import launch, prepare, step
from .test_health_gaps import finish
from .test_station_picker import private_station


class SkipBoundary(TestCase):
    def test_comparable_cuts_and_submitted_errors(self):
        for method in ("read","zero"):
            for cut in ("idle","before","after","error","retry"):
                with self.subTest(method=method,cut=cut):
                    self.exercise(method,cut)

    def exercise(self, method, cut):
        template = json.loads(workshop._TEMPLATE)
        template["profiles"]["hdd"].update(request_bytes=4096,zero_request_bytes=4096)
        with patch.object(workshop,"_TEMPLATE",json.dumps(template)), private_station() as (host,root,_,_):
            row,selected = host.select(host.refresh(),1)
            with sas_order.acquire_native(row,root/"leases",host.records,station=selected) as order:
                ui = prepare(order,"read" if method=="read" else "write")
                s = order.start(ui,ui.preview)
                for expected in (["baseline"] if method=="read" else ["baseline","write","flush","compare"]):
                    self.assertEqual(step(order,s),expected)

                def skip():
                    self.assertTrue(control(s,Command.INTERRUPT))
                    self.assertTrue(control(s,Command.SKIP,method))

                calls,diagnoses = [],[]
                read,write = os.preadv,os.pwritev
                def request(fd,data,offset):
                    if s.active.action.method == method:
                        calls.append(offset)
                        if cut in ("error","retry") and len(calls)==2:
                            if cut=="error":
                                skip()
                            raise OSError(errno.EIO,"submitted request")
                    elif s.active.action.method=="read":
                        diagnoses.append(offset)
                        if cut in ("before","idle"):
                            raise OSError(errno.EIO,"spurious diagnostic")
                    return (read if s.active.action.method!="zero" else write)(fd,data,offset)

                with patch.object(os,"preadv",request),patch.object(os,"pwritev",request if method=="zero" else write):
                    if cut=="idle":
                        skip()
                    elif cut=="error":
                        self.assertEqual(step(order,s),method)
                    else:
                        if cut=="retry":
                            self.assertEqual(step(order,s),method)
                            for _ in range(12):
                                action = s.choose(s.clock)
                                if action.method==method:
                                    break
                                if action.method=="wait":
                                    s.clock = action.wake
                                else:
                                    step(order,s)
                            self.assertEqual(action.method,method)
                        ticket = launch(s)
                        with order.transfer(ticket,lambda: False) as job:
                            if cut=="after":
                                job.poll(s.clock)
                            skip()
                            while not job.settled:
                                job.poll(s.clock)
                    actions,report = finish(self,order,s,limit=24)
                self.assertIsNotNone(report,(actions,s.decision()))
                if method=="zero" and cut=="after":
                    self.assertIn("cancelled-write",report)
                if cut in ("error","retry"):
                    self.assertNotIn("cancelled-write",report)
                self.assertEqual(calls,[] if cut in ("idle","before") else
                                 [0] if cut=="after" else [0,4096])
                if cut in ("idle","before"):
                    self.assertEqual(diagnoses,[])
                if cut in ("error","retry"):
                    self.assertIn("Result  No grade",report)
                    self.assertIsNone(s.decision().grade)
                else:
                    self.assertIn("Result  PASS",report)
                    self.assertTrue(s.decision().sample_for)
                    self.assertEqual(s.surface.coverage.count(s.surface.proof),8 if cut=="after" else 0)
                    self.assertFalse(s.surface.deferred)
