"""A28/A29. Require equal evidence semantics before comparing file costs."""
from pathlib import Path
from runpy import run_path
from tempfile import TemporaryDirectory
from unittest import TestCase

from .test_ranges import CASES


class StoreComparison(TestCase):
    def test_both_backends_handle_the_same_interruption_and_corruption(self):
        ref = run_path(str(CASES / "compare_journals.py"))
        self.assertTrue("challenge" in ref)
        results = []
        for method in ("append", "sqlite"):
            with TemporaryDirectory() as d:
                results.append(ref["challenge"](method, Path(d)))
        self.assertEqual(results[0], results[1])
        self.assertEqual(results[0]["trusted"], [1, 2, 3, 4, 5, 6])
        self.assertEqual(results[0]["rejected"], ["unwitnessed", "missing", "corrupt", "foreign"])
        self.assertEqual(results[0]["charged"], [512, 512, 0, 512, 512, 512])
        self.assertEqual(results[0]["open"], [True, True, False, True, True, False])
