"""Independent threshold and forged-receipt controls for applied software gates."""
import copy
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import test_performance_tooling_083 as performance_tests

profile = performance_tests.profile


class PerformanceGateTests(unittest.TestCase):
    def row(self, old=1.0, new=1.0, old_rss=50000, new_rss=50000):
        return {"id": "independent-fixture", "summary": {
            "baseline": {"wall_seconds": {"median": old}, "peak_rss_kib": {"median": old_rss}},
            "current": {"wall_seconds": {"median": new}, "peak_rss_kib": {"median": new_rss}}}}

    def test_unconfigured_and_unavailable_are_not_passing(self):
        self.assertEqual(profile.evaluate_performance_gates([self.row()], 10, False)["status"], "not-configured")
        self.assertEqual(profile.evaluate_performance_gates([self.row()], 9, True)["status"], "unavailable")
        self.assertEqual(profile.evaluate_performance_gates([self.row()], 10, True)["status"], "passed")

    def test_wall_regression_needs_both_relative_and_absolute_increase(self):
        for old, new, expected in ((1, 1.15, "passed"), (.1, .124, "passed"),
                                   (2, 2.1, "passed"), (1, 1.151, "failed")):
            with self.subTest(old=old, new=new):
                self.assertEqual(profile.evaluate_performance_gates([self.row(old, new)], 10, True)["status"], expected)

    def test_rc10_distinguishes_batch_timing_observations_from_startup_and_memory(self):
        def evaluate(name, old, new, rss=50000):
            row = dict(self.row(old, new, new_rss=rss), id=name)
            return profile.evaluate_performance_gates([row], 10, True, version="0.9.0-rc.10")
        # Observed on hosted 7404865. Keep the original budget crossing visible.
        small = evaluate("ssd-default", .829849, .989841)
        self.assertEqual(small["status"], "passed")
        self.assertEqual(small["observations"][0]["case"], "ssd-default")
        self.assertEqual(small["observations"][0]["metric"], "wall_seconds")
        self.assertEqual(evaluate("hdd-default", 1, 1.251)["status"], "failed")
        self.assertEqual(evaluate("hdd-default", 1, 1.25)["status"], "passed")
        self.assertEqual(evaluate("encrypted-read", 3, 3.26)["status"], "passed")
        self.assertEqual(evaluate("plan-only-startup", .2, .24)["status"], "failed")
        self.assertEqual(evaluate("ssd-default", 1, 1.1, 60000)["status"], "failed")
        self.assertEqual(evaluate("restricted-oem", .2, .24)["status"], "failed")
        self.assertEqual(evaluate("unknown", .2, .24)["status"], "failed")

    def test_memory_uses_kib_and_both_declared_limits(self):
        for old, new, expected in ((100000, 109000, "passed"), (1000, 9000, "passed"),
                                   (50000, 59000, "failed")):
            with self.subTest(old=old, new=new):
                result = profile.evaluate_performance_gates([self.row(old_rss=old, new_rss=new)], 10, True)
                self.assertEqual(result["status"], expected)
                if expected == "failed":
                    self.assertEqual(result["failures"][0]["metric"], "peak_rss_kib")
                    self.assertEqual(result["failures"][0]["difference"], 9000)

    def test_receipt_rule_mutation_cannot_change_the_code_owned_threshold(self):
        result = profile.evaluate_performance_gates([self.row()], 10, True)
        result["rules"]["wall_seconds"]["relative_increase"] = 1000
        self.assertEqual(profile.evaluate_performance_gates([self.row(new=2)], 10, True)["status"], "failed")

    def test_release_verifier_rejects_unapplied_and_forged_gate_results(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "disktest.py").write_text('VERSION = "0.9.0-rc.3"\n')
            fixture = performance_tests.ProfileReceiptTests()
            with mock.patch.object(profile, "baseline_source", return_value=fixture.fake_baseline("0.9.0-rc.2")), \
                    mock.patch.object(profile, "measure", side_effect=fixture.fake_measure):
                measured = profile.profile(root, repeats=10)
                with self.assertRaisesRegex(profile.ProfileError, "requires applied"):
                    profile.verify_report(root, measured, require_applied=True)
                applied = profile.profile(root, repeats=10, apply_gates=True)
                self.assertEqual(profile.verify_report(root, applied, require_applied=True)["status"], "passed")
                for mutation in (lambda item: item["performance_gates"].update(status="unavailable"),
                                 lambda item: item["performance_gates"]["rules"]["wall_seconds"].update(absolute_increase=999),
                                 lambda item: item.update(performance_gate_applied=False)):
                    forged = copy.deepcopy(applied)
                    mutation(forged)
                    with self.assertRaises(profile.ProfileError):
                        profile.verify_report(root, forged, require_applied=True)

    def test_applied_run_rejects_insufficient_samples_before_measurement(self):
        with mock.patch.object(profile, "measure") as measure:
            with self.assertRaisesRegex(profile.ProfileError, "at least ten"):
                profile.profile(Path("/SYNTHETIC"), repeats=9, apply_gates=True)
            measure.assert_not_called()


if __name__ == "__main__":
    unittest.main()
