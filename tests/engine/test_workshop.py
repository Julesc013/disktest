"""W14 custody and repeated-order witnesses on disposable direct I/O."""
from contextlib import contextmanager
import unittest
from unittest.mock import patch

from disktest.simulation import direct_fixture as f
from .test_direct_order import prepare, run
from disktest.simulation.host_fixture import task
from .test_linux_view import ROOT
from disktest.execution import control, run_session
from disktest.controls import Command


class Workshop(unittest.TestCase):
    def repeat(self, mode, ssd=False):
        old_rig=f.rig
        for unit in (512,4096):
            with self.subTest(logical=unit):
                def trial():
                    return f.trial(unit=unit,ssd=ssd,external=f.SolidStation() if ssd else None)
                with trial() as (order,image,*_):
                    s=run(order,prepare(order,mode,tail=False))
                    self.assertEqual(s.decision().grade, 'PASS')
                    self.assertTrue(control(s,Command.EXIT))
                    prior=image.read_bytes()
                    self.assertEqual(any(prior),mode!='write')
                @contextmanager
                def next_image(**kw):
                    with old_rig(**kw) as ret:
                        self.assertEqual(len(prior),ret[5].stat().st_size)
                        ret[5].write_bytes(prior)
                        yield ret
                with patch.object(f,"rig",next_image):
                    try:
                        with trial() as (next_order,next_file,*_):
                            # A fresh review must not inherit prior authority.
                            self.assertIsNone(next_order.session)
                            self.assertEqual(next_file.read_bytes(),prior)
                            second = run(next_order, prepare(next_order, "read", tail=True))
                            self.assertEqual(second.decision().grade, "PASS")
                            self.assertNotEqual(s.session_id, second.session_id)
                            self.assertEqual(next_file.read_bytes()[unit:-unit], prior[unit:-unit])
                            self.assertTrue(control(second, Command.EXIT))
                    except PermissionError as e:
                        self.fail("New review inaccessible after successful "+mode+": "+str(e))

    def test_zero_retest_control(self): self.repeat("write")
    def test_hdd_read_retest(self): self.repeat("read")
    def test_ssd_auto_retest(self): self.repeat("auto", True)
    def test_verify_retest(self): self.repeat("verify")

    def activity(self, case):
        with f.trial(unit=4096) as (order,image,*_):
            root=image.parent
            ui=prepare(order,"verify",tail=True)
            def new():
                q=task(root/"proc",102,root/"ns")
                if case in ("mounted", "new-mount"):
                    (q/"mountinfo").write_text(ROOT+"67 31 8:0 / /changed rw - ext4 /dev/sda rw\n")
            original=order.owner._inventory
            scans=0
            def observed():
                nonlocal scans
                prior=original()
                scans+=1
                if case in ("between","new-mount") and scans==1: new()
                return prior
            @contextmanager
            def together(ticket,cancelled):
                with order.transfer(ticket,cancelled) as job:
                    if scans:
                        yield job
                        return
                    self.assertEqual(ticket.action.method,"write")
                    if case in ("before","mounted"): new()
                    with patch.object(order.owner,"_inventory",side_effect=observed):
                        yield job
            # Observe the first unresolved state. Deliberately cap this probe,
            # never the production retry loop.
            run_session(lambda:order.start(ui,ui.preview),submit=order.submit,transfer=together,
                        show=None,prompt=None,repaint=None,interactive=False,
                        suspend=lambda s:s.lost or s.possible or s.concerns or s.sequence>32)
            s=ui.session
            self.assertGreater(scans,0)
            if case in ("mounted", "new-mount"):
                self.assertIsNone(s.decision().grade)
                self.assertFalse(any(image.read_bytes()))
            else:
                self.assertEqual((s.lost,s.decision().grade,any(image.read_bytes())),(False,"PASS",True))

    def test_observer_clean(self): self.activity("stable")
    def test_existing_unrelated_task(self): self.activity("before")
    def test_new_unrelated_task(self): self.activity("between")
    def test_actual_mount_prevents_first_write(self): self.activity("mounted")

    def test_late_mount_prevents_first_write(self): self.activity("new-mount")

    def test_unknown_foreign_and_damaged_patterns_never_become_test_output(self):
        from dataclasses import replace
        from disktest.direct_io import _previous_output
        from disktest.file_provider import Pattern
        from .bench import HDD
        target = replace(HDD, logical=512, blocks=128)
        pattern = Pattern(bytes(16), target.identity, 1, 512)
        sample = {i: pattern.generate(i, 1) for i in range(target.blocks)}
        self.assertEqual(_previous_output(target, sample).kind, "verify")
        self.assertIsNone(_previous_output(replace(target, identity="other"), sample))
        for i in (0, 1, 2, 126, 127):
            damaged = dict(sample)
            damaged[i] = damaged[i][:-1]+bytes([damaged[i][-1]^1])
            self.assertIsNone(_previous_output(target, damaged))
        sample = {i: bytes(512) for i in sample}
        sample[0] = b"\xa5"*512
        self.assertEqual(_previous_output(target, sample).kind, "sample")
        sample[2] = b"DACstore"+bytes(504)
        self.assertIsNone(_previous_output(target, sample))

    def test_recognised_data_changed_during_review_never_starts(self):
        original = f.rig
        @contextmanager
        def repeated(**kw):
            with original(**kw) as row:
                with row[5].open("r+b") as image:
                    image.write(b"\xa5"*512)
                yield row
        with patch.object(f, "rig", repeated), f.trial() as (order, image, *_):
            ui = prepare(order, "read")
            with image.open("r+b") as data:
                data.seek(-512, 2)
                data.write(b"\x5a"*512)
            with self.assertRaises(PermissionError):
                order.start(ui, ui.preview)
            self.assertIsNone(order.session)
