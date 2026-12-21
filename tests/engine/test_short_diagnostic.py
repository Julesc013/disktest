"""A12/A13/A20. Neither self-test can stand in for another or a host pass."""
from dataclasses import replace
from pathlib import Path
from subprocess import run
import sys
from unittest import TestCase

from .bench import Bench, HDD, ORDER
from .test_continuity import revise
from .test_sas_activity import observation, page, entry
from disktest.model import Report, SelfTestReceipt, SelfTestOutcome


SHORT, LONG = "short-self-test", "extended-self-test"


class ShortDiagnostic(TestCase):
    def test_explicit_support_is_separate_from_extended_or_surface(self):
        target = replace(HDD, extended_self_test_supported=True)
        order = replace(ORDER, short_self_test=True)
        self.assertTrue(revise(target, order).transfer)
        self.assertTrue(revise(replace(target, short_self_test_supported=1), order).transfer)
        ready = replace(HDD, short_self_test_supported=True)
        self.assertTrue(revise(ready, replace(order, extended_self_test=True)).transfer)
        self.assertFalse(revise(ready, order).transfer)
        with self.assertRaises(ValueError):
            revise(ready, replace(order, short_self_test=1))
        self.assertNotIn(SHORT, revise(ready).procedure.required)

    def test_short_needs_its_own_new_record_and_quiescence(self):
        from disktest.sas_activity import DiagnosticRun
        for code in (1, 2):
            with self.subTest(code=code):
                disk = replace(HDD, short_self_test_supported=True, extended_self_test_supported=True)
                b = Bench(disk)
                b.admit(replace(ORDER, short_self_test=True, extended_self_test=True))
                s = b.session
                b.expect("baseline")
                self.assertEqual(s.choose(0).method, SHORT)
                t = s.launch(s.choose(0), disk, 0)
                before = observation(s, 1, page(), at=0)
                owner = DiagnosticRun(s, t, before, lun=3, accepted=True)
                for i, row in ((2, entry(15, code=code, hours=0)), (3, entry(0, code=code))):
                    snap = observation(s, i, page(row), quiet=i==3)
                    s.settle(t, owner.poll(snap, now=i), i)
                    if i == 2 or code == 2:
                        self.assertEqual(s.choose(i).method, "settle")
                        self.assertNotIn(SHORT, s.proofs)
                if code == 2:
                    self.assertIs(s.active, t)
                    self.assertFalse(b.spans("write"))
                    again = observation(s, 4, page(entry(0, code=code)), quiet=True)
                    s.settle(t, owner.poll(again, now=4), 4)
                    self.assertIsNone(s.active)
                    self.assertTrue(s.possible)
                    self.assertNotIn(SHORT, s.proofs)
                    self.assertIsNone(s.decision().grade)
                    continue
                b.now = 3
                b.expect("write flush compare zero flush")
                self.assertEqual(s.choose(3).method, LONG)
                extended = s.launch(s.choose(3), disk, 3)
                s.settle(extended, Report(disk, "ok", self_test=SelfTestReceipt(t, SelfTestOutcome.PASSED)), 4)
                self.assertIs(s.active, extended)

    def test_both_firmware_claims_and_explicit_tail_from_the_terminal(self):
        script = Path(__file__).resolve().parents[2]/"run.py"
        for name, mode, switches, expected in (
                ("hdd", "smart", ["--short-test"], 0),
                ("hpe-ssd", "read", ["--short-test", "--tail-sample"], 0),
                ("hdd", "write", ["--tail-sample"], 4)):
            with self.subTest(fixture=name, mode=mode):
                out = run([sys.executable, "-IB", str(script), "--fixture", name, "--scripted", mode,
                           "--report"]+switches, capture_output=True, text=True, timeout=15)
                self.assertEqual(out.returncode, expected, out.stderr)
                if expected == 4:
                    self.assertIn("STOP", out.stdout)
                    self.assertNotIn("Approved", out.stdout)
                    continue
                body = out.stdout
                self.assertEqual(body.count("short-self-test  passed"), 1)
                self.assertLess(body.index("short-self-test  passed"), body.index("write [0, 1)"))
                if mode == "smart":
                    self.assertEqual(body.count("extended-self-test  passed"), 1)
                    self.assertNotIn("zero [", body)
                else:
                    self.assertIn("Samples  first and last logical blocks", body)
                    self.assertIn("compare [127, 128)  ok", body)
                    self.assertIn("Charged samples  1024 bytes", body)
                self.assertIn("Result  PASS", body)
