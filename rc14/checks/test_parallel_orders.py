"""A20/A23/A28. Treat the command line and its output as the product boundary."""
from hashlib import sha256
from unittest import TestCase
from pathlib import Path
import subprocess
import sys


class ParallelOrders(TestCase):
    def test_reports_have_independent_complete_scopes_in_a_mixed_batch(self):
        from .measure_orders import batch
        result = batch(4, False)
        self.assertEqual(len(result["orders"]), 4)
        self.assertEqual(result["overlap"], 4)
        self.assertTrue(all(r["result"] == "PASS" for r in result["orders"]))

    def test_a_valid_checksum_cannot_excuse_overlaps_gaps_or_double_charges(self):
        from .measure_orders import check
        script = Path(__file__).with_name("rehearse.py")
        out = subprocess.check_output([sys.executable, "-IB", str(script), "--scripted", "verify", "--report"],
                                      timeout=15)
        self.assertEqual(check("hdd", "verify", 0, out)["result"], "PASS")
        body, digest = out.rsplit(b"Report SHA-256  ", 1)
        for before, after in ((b"pattern [4, 8)", b"pattern [3, 8)"), (b"pattern [4, 8)", b"pattern [5, 8)"),
                              (b"Charged samples  512", b"Charged samples  1024"),
                              (b"post  ok", b"post  stale"), (b"readback [0, 32)", b"readback [0, 31)")):
            edited = body.replace(before, after)
            self.assertNotEqual(body, edited)
            with self.subTest(after=after), self.assertRaises(ValueError):
                check("hdd", "verify", 0, edited + b"Report SHA-256  " + sha256(edited).hexdigest().encode() + b"\n")
        with self.assertRaises(ValueError):
            check("hdd", "verify", 0, out[:-9])
        with self.assertRaises(ValueError):
            check("hdd", "read", 0, out)
