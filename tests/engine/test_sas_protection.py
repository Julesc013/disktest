"""Do not confuse logical block bytes with an additional protection tuple."""
from dataclasses import replace
from io import BytesIO, StringIO
from unittest import TestCase
from unittest.mock import patch
import os

from disktest.controls import Command
from disktest.execution import control
from disktest.sas_wire import identify
from disktest.simulation.direct_fixture import trial
from disktest.simulation.host_fixture import PAGES, SELECTED, rig
from disktest.operator_io import export_prefix, verify_saved_report
from .test_direct_order import prepare, run
from .test_workshop_drives import CASES


class Protection(TestCase):
    def test_independent_capacity_inquiry_and_provider_agreement(self):
        inquiry = bytearray(PAGES[0])
        inquiry[5] |= 1
        capacity = bytearray(PAGES[-1])
        for kind, code in ((1,1),(2,3),(3,5)):
            capacity[12] = code
            pages = (bytes(inquiry),)+PAGES[1:-1]+(bytes(capacity),)
            drive = replace(SELECTED,target=replace(SELECTED.target,pi=kind,io_pi=kind))
            self.assertEqual(identify(drive,pages).protection,kind)
            for pi, io in ((0,0),(kind,0),(0,kind),(kind,True)):
                with self.assertRaises((PermissionError, ValueError)):
                    identify(replace(drive,target=replace(drive.target,pi=pi,io_pi=io)),pages)
            for at, value in ((12,7),(12,2),(12,0x80),(13,0x10)):
                wrong = bytearray(capacity)
                wrong[at] = value
                with self.assertRaises((ValueError, PermissionError)):
                    identify(drive, pages[:-1]+(bytes(wrong),))
            with self.assertRaises(ValueError):
                identify(drive,(PAGES[0],)+pages[1:])

    def test_captured_model_and_512e_geometry_run_through_direct_evidence(self):
        # The byte image is scaled. The model, firmware, PI and queue units are retained.
        row = CASES[0]
        with trial(unit=row["logical"],physical=row["physical"],pi=row["pi_type"],io_pi=2,
                   model=row["model"],revision=row["firmware"]) as (order, image, root, *_):
            self.assertEqual(order.drive.target.pi,2)
            self.assertEqual(order.drive.target.io_pi,2)
            self.assertEqual(order.drive.model,row["model"])
            self.assertEqual(order.owner.initial.identity.revision,row["firmware"])
            session = run(order,prepare(order,"verify",tail=True))
            self.assertEqual(session.decision().grade,"PASS")
            self.assertEqual(image.stat().st_size,128*512)
            self.assertTrue(control(session,Command.EXIT))
            report = StringIO()
            export_prefix(root,session.journal_witness,report,native=order.recorder)
            verify_saved_report(root,BytesIO(report.getvalue().encode()))

    def test_queue_protection_drift_or_disappearance_removes_existing_choice(self):
        with rig() as (scan, picker, profile, root, disk, *_):
            snapshot = scan()
            path = disk/"device"/"protection_type"
            for new in ("2","4","",None):
                if new is None:
                    path.unlink()
                else:
                    path.write_text(new+"\n")
                self.assertFalse(scan().rows)
                with self.assertRaises(PermissionError):
                    picker.select(snapshot,1)

    def test_mismatched_file_provider_never_submits_data(self):
        for pi, path in ((2,0),(2,1),(0,2),(1,True),(4,4)):
            with self.subTest(pi=pi,path=path), patch.object(os,"pwritev") as write:
                with self.assertRaises((PermissionError, ValueError)):
                    with trial(pi=pi,io_pi=path):
                        self.fail("missing or mismatched protection was accepted")
                write.assert_not_called()
