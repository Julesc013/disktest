"""A04/A08/A09/A12/A18/A28. Match the held Linux path on both disposable providers."""
from contextlib import nullcontext
from dataclasses import replace
from io import BytesIO, StringIO
from unittest import TestCase
from unittest.mock import patch

from disktest import sas_order, workflow
from disktest.controls import Command
from disktest.execution import control
from disktest.report import export_prefix, verify_saved_report
from disktest.simulation.direct_fixture import Station, entry, trial
from .test_direct_diagnostic import start
from .test_direct_order import launch, prepare, step
from .test_native_order import Lease, kernel


class ImageRecheck(TestCase):
    def exercise(self, order, image, device, pages, point, fault):
        s = start(order,device) if point=="send" else order.begin(prepare(order,"verify",tail=True))
        self.assertEqual(step(order,s),"baseline")
        cap = pages["capacity"]
        changed = []

        def change():
            if changed:
                return
            changed.append(point)
            if fault=="active":
                device.issue = "active"
            elif fault=="failure":
                device.history.append(entry(7,code=1,address=3,sense=(3,17,0)))
            elif fault:
                data = bytearray(cap.payload)
                data[7 if fault=="size" else 12] = 63 if fault=="size" else 3
                pages["capacity"] = replace(cap,payload=bytes(data))

        if point=="review":
            while s.choose(s.clock).method!="review":
                self.assertLess(s.sequence,32)
                step(order,s)
            self.assertEqual(s.decision().grade,"PASS")
            change()
            self.assertEqual(s.review_binding(s.clock),not fault)
        elif point=="reopen":
            self.assertTrue(control(s,Command.END))
            self.assertEqual([step(order,s),step(order,s)],["verify","post"])
            def approve(*args,**kwargs):
                change()
                return "approve"
            with patch.object(workflow,"confirmation",side_effect=approve), \
                    patch.object(workflow,"say"), patch.object(workflow,"show_panel"):
                self.assertEqual(workflow.retry(s,"reopen"),not fault)
        else:
            ticket = launch(s)
            self.assertEqual(ticket.action.method,"short-self-test" if point=="send" else "write")
            check = s.check_pending_intent
            def after_intent(current):
                check(current)
                if s._diagnostic is not None and not s._diagnostic.submitted:
                    change()
            if point=="write":
                change()
            with patch.object(s,"check_pending_intent",after_intent):
                poll = order.submit(ticket,s.clock)
            self.assertEqual(device.commands,["1d2000000000"] if point=="send" and not fault else [])
            self.assertEqual(order.owner.submitted_bytes,4096 if point=="write" and not fault else 0)
            if poll:
                for _ in range(3):
                    if s.active:
                        poll(s.clock+1)
                self.assertIsNone(s.active)

        self.assertEqual(changed,[point])
        pages["capacity"] = cap
        device.history.clear()
        device.issue = None
        self.assertEqual(s.lost,bool(fault))
        if fault:
            self.assertFalse(order.owner._active)
            self.assertFalse(s.review_binding(s.clock))
            self.assertIsNone(s.decision().grade)
            if point!="review":
                self.assertFalse(any(image.read_bytes()))
        elif point!="send":
            while s.choose(s.clock).method!="review":
                self.assertLess(s.sequence,32)
                step(order,s)
            self.assertTrue(control(s,Command.EXIT))
            self.assertEqual(s.decision().grade,"PASS")
        else:
            self.assertIn("short-self-test",s.diagnostics)
            return
        text = StringIO()
        folder = order.recorder.directory
        export_prefix(folder,s.journal_witness,text,native=order.recorder)
        verify_saved_report(folder,BytesIO(text.getvalue().encode()),incomplete=bool(fault))

    def test_late_reply_changes_cannot_authorise_an_effect_or_a_pass(self):
        for held in (False,True):
            for point in ("write","send","reopen","review"):
                for fault in (None,"size","protection","active","failure"):
                    device = Station()
                    outer = patch.object(sas_order,"acquire",kernel) if held else nullcontext()
                    with self.subTest(held=held,point=point,fault=fault), outer, \
                            trial(external=Lease() if held else None,firmware=device,unit=4096,blocks=32) as row:
                        self.exercise(row[0],row[1],device,row[4],point,fault)
