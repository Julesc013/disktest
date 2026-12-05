"""Repeated observations remain auditable without repeated warning floods."""
import copy
import unittest
from unittest import mock

import sys
from disktest_core import runtime_errors

from test_workflow import execution


class ObservationPresentationTests(unittest.TestCase):
    def test_unchanged_review_is_printed_and_retained_once_across_polls(self):
        exe, _, _ = execution(profile="read")
        exe.baseline["percentage_used"] = 120
        current = copy.deepcopy(exe.baseline)
        for _ in range(100):
            exe.check_health_delta(current)
        matching = [item for item in exe.outcome.warnings if "endurance used" in item]
        self.assertEqual(len(matching), 1)
        self.assertEqual(exe.ui.stream.getvalue().count("Health finding:"), 1)
        self.assertTrue(exe.open_notices())
        self.assertFalse(exe.conclude().startswith("PASS"))

    def test_temperature_off_is_a_setting_not_a_missing_optional_guard(self):
        exe, _, _ = execution(profile="read", max_temperature=0)
        self.assertFalse(any(item.startswith("Temperature guard:") for item in exe.outcome.optional_gaps))

    def test_temperature_hold_before_first_stage_does_not_claim_partial_transfer(self):
        exe, runner, _ = execution(profile="hdd", max_temperature=45, cooldown_seconds=0)
        exe.device.health["temperature"] = 45
        outcome = exe.execute()
        self.assertEqual(outcome.verdict, "HOLD INCOMPLETE — THERMAL")
        self.assertFalse(outcome.partial_io_unknown)
        self.assertFalse(outcome.mutation_attempted)
        self.assertFalse(any(row[0] in ("dd", "parted", "wipefs", "mkfs.ext4") for row in runner.history))
        self.assertNotIn("An incomplete operation may have transferred", exe.ui.stream.getvalue())

    def test_cancellation_before_first_stage_does_not_claim_partial_transfer(self):
        exe, _, _ = execution(profile="hdd")
        with mock.patch.object(exe, "preflight", side_effect=runtime_errors.Cancelled("Stopped before work")):
            outcome = exe.execute()
        self.assertFalse(outcome.partial_io_unknown)
        self.assertFalse(outcome.mutation_attempted)
        self.assertIn("INTERRUPTED", outcome.verdict)

    def test_stop_after_completed_write_keeps_coverage_without_invented_partial_io(self):
        exe, _, _ = execution(profile="hdd", step=True)
        def stop_after_zero(stage):
            if stage == "zero":
                raise runtime_errors.Cancelled("Stopped after the completed full zero write")
        with mock.patch.object(sys.stdin, "isatty", return_value=True), mock.patch.object(exe, "boundary", side_effect=stop_after_zero):
            outcome = exe.execute()
        self.assertTrue(outcome.mutation_attempted)
        self.assertFalse(outcome.partial_io_unknown)
        self.assertEqual(outcome.full_written_bytes, exe.device.size)
        self.assertEqual(outcome.persisted_bytes, exe.device.size)
        self.assertIn("INTERRUPTED", outcome.verdict)
        self.assertNotIn("partial changes possible", outcome.final_state)


if __name__ == "__main__":
    unittest.main()
