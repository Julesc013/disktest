"""W14-03/04 A16–20. A single changed logical block on disposable storage."""
from io import BytesIO, StringIO
import errno
import json
import os
from unittest import TestCase
from unittest.mock import patch

from disktest import sas_order, workshop
from disktest.controls import Command
from disktest.execution import control
from disktest.file_provider import Pattern
from disktest.report import export_prefix, verify_saved_report
from .test_direct_order import prepare, step
from .test_station_picker import private_station


class LocalRecheck(TestCase):
    def exercise(self, unit, again=False, *, refused=False, fail_read=False, corrective=False,
                 block=13, write_error=False, suffix_error=False, reopen=None, contrary=False, second=None):
        with private_station(blocks=64 if suffix_error or second else 32,unit=unit) as (host,root,image,_):
            row,station = host.select(host.refresh(),1)
            with sas_order.acquire_native(row,root/"leases",host.records,station=station) as order:
                ui = prepare(order, "verify")
                s = order.start(ui,ui.preview)
                while s.choose(s.clock).method != "readback":
                    step(order,s)
                    self.assertLess(s.sequence,24)
                before = image.read_bytes()
                offset = block*unit
                read,write = os.preadv,os.pwritev
                flips,attempts,reads,missed = [],[],[],[]
                if refused:
                    self.assertEqual(s.plan.retry_write_blocks,0)

                def inject(fd,data,at):
                    if s.active.action.method == "readback" and attempts:
                        reads.append(s.active.action.span)
                        if (suffix_error and (not missed or suffix_error=="persistent") and at > offset
                                and (not second or at == 22*unit)):
                            missed.append(at)
                            raise OSError(errno.EIO,"unrelated suffix error")
                    n = read(fd,data,at)
                    if ((s.active.action.method == "readback" and (not flips or again)
                            or corrective and s.active.retry) and at <= offset < at+n):
                        flips.append(at)
                        if fail_read:
                            raise OSError("host read failed")
                        data[0][offset-at+17] ^= 255
                    elif (second and attempts and s.active.action.method == "readback"
                          and at <= 21*unit < at+n and (second=="permanent" or len(flips)==1)):
                        flips.append(at)
                        data[0][21*unit-at+17] ^= 255
                    return n

                def observe(fd,data,at):
                    attempts.append((at,sum(map(len,data)),s.active.retry))
                    if write_error and (len(attempts)==1 or write_error=="repeated"):
                        raise OSError(errno.EIO,"failed corrective write")
                    return write(fd,data,at)

                expected = Pattern.reference
                def reference(pattern,first,count):
                    data = expected(pattern,first,count)
                    if (contrary and attempts and s.active.action.method == "readback"
                            and first == block and count == 1):
                        data = data[:17]+bytes([data[17]^255])+data[18:]
                    return data

                with patch("os.preadv",inject),patch("os.pwritev",observe),patch.object(Pattern,"reference",reference):
                    paused = resumed = False
                    for _ in range(28):
                        action = s.choose(s.clock)
                        if not paused and attempts and action.method == reopen:
                            self.assertTrue(control(s,Command.END))
                            paused = True
                            continue
                        if paused and not resumed and action.method == "review":
                            self.assertTrue(control(s,Command.REOPEN))
                            s.approve_reopen(s.preview_reopen())
                            resumed = True
                            continue
                        if action.method == "review" or s.possible or s.lost:
                            break
                        if action.method == "wait":
                            s.clock = action.wake
                        else:
                            step(order,s)
                        if corrective and len(flips) >= 2:
                            break
                if reopen:
                    self.assertTrue(resumed)
                self.assertTrue(flips)
                self.assertEqual(attempts,[] if refused or fail_read else [(offset,unit,True)])
                self.assertEqual(image.read_bytes(),before)
                if write_error:
                    self.assertTrue(s.possible or s.lost)
                    self.assertEqual(s.journal.history.retry_bytes,unit)
                    self.assertNotIn("comparison",s.resolutions)
                if second or refused:
                    # No authority for a further write. Finish the suffix and
                    # reach a verifiable review without an operator forcing End.
                    self.assertEqual(s.choose(s.clock).method,"review")
                    self.assertEqual(len(flips),2 if second else 1)
                    if suffix_error:
                        self.assertEqual(missed,[22*unit]*(2 if suffix_error=="persistent" else 1))
                    self.assertIn("comparison",s.concerns)
                    self.assertIsNone(s.decision().grade)
                    self.assertIn("post",s.proofs)
                    # A failed smaller read can withhold four more blocks.
                    end = 26 if suffix_error=="persistent" else 22
                    self.assertEqual(s.surface.coverage.gaps("compared"),
                                     ((21,end),) if second else ((block,block+1),))
                    self.assertTrue(control(s,Command.EXIT))
                    stream = StringIO()
                    export_prefix(order.recorder.directory,s.journal_witness,stream,native=order.recorder)
                    self.assertIn("Result  No grade",stream.getvalue())
                    verify_saved_report(order.recorder.directory,BytesIO(stream.getvalue().encode()))
                    return
                if again or corrective or write_error:
                    self.assertIn("comparison",s.concerns)
                    self.assertIsNone(s.decision().grade)
                    if again or corrective:
                        self.assertGreaterEqual(len(flips),2)
                    if corrective:
                        self.assertTrue(s.possible or s.lost)
                    if again:
                        self.assertEqual(len(flips),2)
                        self.assertEqual(s.choose(s.clock).method,"review")
                        self.assertIn("post",s.proofs)
                        self.assertEqual(s.surface.coverage.count("compared"),31)
                        self.assertTrue(control(s,Command.EXIT))
                        stream = StringIO()
                        export_prefix(order.recorder.directory,s.journal_witness,stream,native=order.recorder)
                        body = stream.getvalue()
                        self.assertIn("Result  No grade",body)
                        transfers = (32 if contrary else 31)*unit
                        self.assertIn("Successful readback  %d bytes"%transfers,body)
                        self.assertIn("Readback totals include repeat transfers",body)
                        self.assertIn("Only matching blocks count towards Verify",body)
                        verify_saved_report(order.recorder.directory,BytesIO(body.encode()))
                    return
                self.assertEqual(s.decision().grade,"PASS")
                self.assertLess(s.proofs["readback"],s.proofs["post"])
                if fail_read:
                    self.assertNotIn("comparison",s.resolutions)
                    return
                if suffix_error:
                    self.assertTrue(missed)
                    self.assertEqual(reads[0],(block,block+1))
                self.assertIn("comparison",s.resolutions)
                self.assertTrue(control(s,Command.EXIT))
                output = StringIO()
                export_prefix(order.recorder.directory,s.journal_witness,output,native=order.recorder)
                self.assertIn("Result  PASS",output.getvalue())
                self.assertIn("mismatch",output.getvalue().lower())
                self.assertIn("Readback totals include repeat transfers",output.getvalue())
                verify_saved_report(order.recorder.directory,BytesIO(output.getvalue().encode()))

    def test_matching_reader_and_checker_cannot_overrule_the_written_block(self):
        self.exercise(512,block=31,again=True,contrary=True)

    def test_one_changed_block_challenges_only_that_block(self):
        for unit in (512,4096):
            with self.subTest(unit=unit):
                self.exercise(unit)

    def test_edge_blocks_are_not_lost_or_credited_twice(self):
        self.exercise(512,block=0)
        self.exercise(512,block=31)

    def test_one_correction_cannot_fund_a_second_changed_block(self):
        template = json.loads(workshop._TEMPLATE)
        template["profiles"]["hdd"]["request_bytes"] = 4096
        with patch.object(workshop,"_TEMPLATE",json.dumps(template)):
            for change in ("once","permanent"):
                with self.subTest(change=change):
                    self.exercise(512,second=change)
            for error in ("once","persistent"):
                with self.subTest(error=error):
                    self.exercise(512,second="permanent",suffix_error=error)
            self.exercise(512,suffix_error=True)

    def test_failed_immediate_corrective_read_is_unsettled(self):
        self.exercise(512,corrective=True)

    def test_same_scope_reopen_after_retry_or_barrier_keeps_exact_challenge(self):
        for phase in ("flush","readback"):
            with self.subTest(phase=phase):
                self.exercise(512,reopen=phase)

    def test_failed_challenge_cannot_reenter_principal_recovery(self):
        for error in ("once","repeated"):
            with self.subTest(error=error):
                self.exercise(512,write_error=error)

    def test_unrelated_suffix_error_cannot_strand_a_clean_challenge(self):
        template = json.loads(workshop._TEMPLATE)
        template["profiles"]["hdd"]["request_bytes"] = 4096
        with patch.object(workshop,"_TEMPLATE",json.dumps(template)):
            self.exercise(512,suffix_error=True)

    def test_repeated_discrepancy_never_repairs_twice_or_passes(self):
        self.exercise(512,again=True)

    def test_no_retry_allowance_and_host_read_errors_cannot_authorise_writes(self):
        template = json.loads(workshop._TEMPLATE)
        template["profiles"]["hdd"]["retry_bytes"] = 0
        with patch.object(workshop,"_TEMPLATE",json.dumps(template)):
            self.exercise(512,refused=True)
        self.exercise(512,fail_read=True)
