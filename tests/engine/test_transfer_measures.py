"""W14-05 · Prove what the regular-file harness counts for each order."""
from unittest import TestCase
from unittest.mock import patch

from .measure_requests import sample


class TransferMeasures(TestCase):
    def test_count_the_second_leg_and_exact_tail_from_returns(self):
        for mode, methods in (("read", ["read"]), ("write", ["zero"]),
                              ("verify", ["pattern", "readback"])):
            with self.subTest(mode=mode):
                row = sample(3, action=mode, request_mib=2)
                self.assertEqual([t["method"] for t in row["tickets"]], methods)
                self.assertEqual(row["threads"], 1)
                self.assertEqual(row["principal_bytes"], (0 if mode == "read" else 3 << 20))
                for t in row["tickets"]:
                    self.assertEqual(t["calls"], 2)
                    self.assertEqual(t["max_call"], 2 << 20)
                    self.assertEqual(t["data_bytes"], 3 << 20)
                    self.assertGreater(t["_inventory"], 0)

    def test_short_order_neither_slurps_image_nor_inflates_to_preference(self):
        from pathlib import Path
        read = Path.read_bytes

        def limited(path):
            if path.is_file() and path.stat().st_size >= 1 << 20:
                raise AssertionError("whole-image allocation")
            return read(path)
        with patch.object(Path, "read_bytes", limited):
            row = sample(1, extra=2, action="write", request_mib=1024)
        self.assertEqual(row["tickets"][0]["max_call"], 1 << 20)
        self.assertEqual(row["tickets"][0]["calls"], 1)
