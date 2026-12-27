"""A20/A23/A28. Treat the command line and its output as the product boundary."""
from hashlib import sha256
from unittest import TestCase
from pathlib import Path
import subprocess
import sys


class ParallelOrders(TestCase):
    def test_hdd_and_ssd_keep_separate_reports_on_inherited_pipes(self):
        from .measure_orders import batch
        group = batch(2, True, inherited=True)
        self.assertEqual(group["overlap"], 2)
        self.assertEqual([(o["fixture"], o["result"]) for o in group["orders"]],
                         [("hpe-ssd","PASS"),("hdd","PASS")])

    def test_reports_have_independent_complete_scopes_in_a_mixed_batch(self):
        from .measure_orders import batch
        result = batch(4, False)
        self.assertEqual(len(result["orders"]), 4)
        self.assertEqual(result["overlap"], 4)
        self.assertTrue(all(r["result"] == "PASS" for r in result["orders"]))

    def test_a_valid_checksum_cannot_excuse_overlaps_gaps_or_double_charges(self):
        from .measure_orders import check
        script = Path(__file__).resolve().parents[2]/"run.py"
        out = subprocess.check_output([sys.executable, "-IB", str(script), "--fixture", "hdd-segmented", "--scripted", "verify", "--report"],
                                      timeout=15)
        self.assertEqual(check("hdd-segmented", "verify", 0, out)["result"], "PASS")
        body, digest = out.rsplit(b"Report SHA-256  ", 1)
        for before, after in ((b"pattern [4, 8)", b"pattern [3, 8)"), (b"pattern [4, 8)", b"pattern [5, 8)"),
                              (b"Charged samples  512", b"Charged samples  1024"),
                              (b"post  ok", b"post  stale"), (b"readback [28, 32)", b"readback [28, 31)"),
                              (b"readback [4, 8)", b"readback [3, 8)"),
                              (b"readback [0, 4)", b"readback [0, 32)")):
            edited = body.replace(before, after)
            self.assertNotEqual(body, edited)
            with self.subTest(after=after), self.assertRaises(ValueError):
                check("hdd-segmented", "verify", 0, edited + b"Report SHA-256  " + sha256(edited).hexdigest().encode() + b"\n")
        with self.assertRaises(ValueError):
            check("hdd-segmented", "verify", 0, out[:-9])
        with self.assertRaises(ValueError):
            check("hdd-segmented", "read", 0, out)

    def test_stop_is_never_counted_as_an_active_order(self):
        from .measure_orders import batch
        result = batch(8, False)
        self.assertEqual(sum(r["result"] == "STOP" for r in result["orders"]), 1)
        self.assertEqual(result["overlap"], 7)
        self.assertEqual(sum(r["observed_approval"] for r in result["orders"]), 7)

    def test_contradictions_cannot_be_repaired_by_recomputing_the_footer(self):
        from .measure_orders import check
        script = Path(__file__).resolve().parents[2]/"run.py"
        output = subprocess.check_output([sys.executable, "-IB", str(script), "--fixture", "hdd-segmented", "--scripted", "verify", "--report"],
                                         timeout=15)
        body = output.rsplit(b"Report SHA-256  ", 1)[0]
        sample = b"pattern [0, 4)  ok\n"
        changes = [body.replace(b"Result  PASS", b"Result  No grade\nResult  PASS"),
                   body.replace(b"Effect  #2 complete", b"Effect  #2 absent"),
                   body.replace(b"Acquisition SHA-256  ", b"Acquisition SHA-256  nonsense"),
                   body.replace(sample, b"").replace(b"Approved  revision 1", sample+b"Approved  revision 1"),
                   body.replace(b"Effect  #5 complete  (0, 2048)", b"Effect  #5 complete  (0, 8192)")]
        for i, data in enumerate(changes):
            self.assertNotEqual(data, body)
            with self.subTest(change=i), self.assertRaises(ValueError):
                check("hdd-segmented", "verify", 0, data+b"Report SHA-256  "+sha256(data).hexdigest().encode()+b"\n")

    def test_every_reported_observation_follows_consent_and_has_one_outcome(self):
        from .measure_orders import check
        script = Path(__file__).resolve().parents[2]/"run.py"
        out = subprocess.check_output([sys.executable, "-IB", str(script), "--fixture", "hdd-segmented", "--scripted", "read", "--report"],
                                      timeout=15)
        body = out.rsplit(b"Report SHA-256  ", 1)[0]
        first = b"read [0, 4)  ok\n"
        self.assertEqual(body.count(first), 1)
        for edit in (body.replace(b"post  ok", b"post  stale\npost  ok"),
                     body.replace(first, b"").replace(b"Approved  revision", first+b"Approved  revision")):
            with self.subTest(edit=sha256(edit).hexdigest()), self.assertRaises(ValueError):
                check("hdd-segmented", "read", 0, edit+b"Report SHA-256  "+sha256(edit).hexdigest().encode()+b"\n")
