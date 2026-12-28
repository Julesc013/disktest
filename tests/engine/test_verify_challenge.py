"""W14-03/04 A16–20. A single changed logical block on disposable storage."""
from io import BytesIO, StringIO
import os
from unittest import TestCase
from unittest.mock import patch

from disktest import sas_order
from disktest.controls import Command
from disktest.execution import control
from disktest.report import export_prefix, verify_saved_report
from .test_direct_order import prepare, step
from .test_station_picker import private_station


class LocalRecheck(TestCase):
    def exercise(self, unit, again=False, *, refused=False, fail_read=False):
        with private_station(unit=unit) as (host,root,image,_):
            row,station = host.select(host.refresh(),1)
            with sas_order.acquire_native(row,root/"leases",host.records,station=station) as order:
                ui = prepare(order, "verify")
                s = order.start(ui,ui.preview)
                while s.choose(s.clock).method != "readback":
                    step(order,s)
                    self.assertLess(s.sequence,24)
                before = image.read_bytes()
                offset = 13*unit
                read,write = os.preadv,os.pwritev
                flips,attempts = [],[]
                if refused:
                    s.surface.retry_budget = 0

                def inject(fd,data,at):
                    n = read(fd,data,at)
                    if (s.active.action.method == "readback" and at <= offset < at+n
                            and (not flips or again)):
                        flips.append(at)
                        if fail_read:
                            raise OSError("host read failed")
                        data[0][offset-at+17] ^= 255
                    return n

                def observe(fd,data,at):
                    attempts.append((at,sum(map(len,data)),s.active.retry))
                    return write(fd,data,at)

                with patch("os.preadv",inject),patch("os.pwritev",observe):
                    for _ in range(18):
                        action = s.choose(s.clock)
                        if action.method == "review" or s.possible or s.lost:
                            break
                        if action.method == "wait":
                            s.clock = action.wake
                        else:
                            step(order,s)
                        if len(flips) >= 2:
                            break
                self.assertTrue(flips)
                self.assertEqual(attempts,[] if refused or fail_read else [(offset,unit,True)])
                self.assertEqual(image.read_bytes(),before)
                if again or refused:
                    self.assertIn("comparison",s.concerns)
                    self.assertIsNone(s.decision().grade)
                    if again:
                        self.assertGreaterEqual(len(flips),2)
                    return
                self.assertEqual(s.decision().grade,"PASS")
                self.assertLess(s.proofs["readback"],s.proofs["post"])
                if fail_read:
                    self.assertNotIn("comparison",s.resolutions)
                    return
                self.assertIn("comparison",s.resolutions)
                self.assertTrue(control(s,Command.EXIT))
                output = StringIO()
                export_prefix(order.recorder.directory,s.journal_witness,output,native=order.recorder)
                self.assertIn("Result  PASS",output.getvalue())
                self.assertIn("mismatch",output.getvalue().lower())
                verify_saved_report(order.recorder.directory,BytesIO(output.getvalue().encode()))

    def test_one_changed_block_challenges_only_that_block(self):
        for unit in (512,4096):
            with self.subTest(unit=unit):
                self.exercise(unit)

    def test_repeated_discrepancy_never_repairs_twice_or_passes(self):
        self.exercise(512,again=True)

    def test_no_retry_allowance_and_host_read_errors_cannot_authorise_writes(self):
        self.exercise(512,refused=True)
        self.exercise(512,fail_read=True)
