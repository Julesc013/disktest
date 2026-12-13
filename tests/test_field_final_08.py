"""Conditional assessment of three anonymized recorded terminal buffers.

This is not a native-command replay or retrospective hardware qualification.
Only explicit text facts and old stage-completion claims are projected into
the current assessor. Missing JSON, current topology/ownership, and backend
validation are not supplied by synthetic responses.
"""
import copy
import hashlib
import unittest

from disktest import disk_health
from disktest import evidence_ledger
from disktest import execution_flow
from disktest import storage_state
from support.field_replay import REPLAY
from support.completed_logs import COMPLETED_ROOT, COMPLETED, project_completed_log


class CompletedFieldAssessment08(unittest.TestCase):
    def test_anonymized_buffers_match_manifest_and_remain_separate_cases(self):
        manifest = {item["file"]: item for item in REPLAY["manifest"]}
        self.assertEqual(len(COMPLETED["cases"]), 3)
        for record in COMPLETED["cases"]:
            data = (COMPLETED_ROOT / record["fixture_file"]).read_bytes()
            self.assertEqual(hashlib.sha256(data).hexdigest(), manifest[record["source_file"]]["fixture_sha256"])
            self.assertEqual(len(data), record["bytes"])

    def test_completed_samsung_and_cisco_conditional_assessment_uses_exact_coverage(self):
        for record in COMPLETED["cases"]:
            with self.subTest(serial=record["serial"]):
                receipt, ex = project_completed_log(record)
                self.assertEqual(receipt["before_scoped_event_closure"], "DISKTEST ERROR — INCOMPLETE")
                self.assertTrue(receipt["conditional_verdict"].startswith("PASS"))
                self.assertEqual(ex.outcome.required_missing, [])
                self.assertEqual(ex.outcome.full_written_bytes, 0)
                self.assertEqual(ex.outcome.full_compared_bytes, 0)
                self.assertEqual(ex.outcome.persisted_bytes, 0)
                self.assertEqual(ex.runner.history, [])
                self.assertNotIsInstance(ex, execution_flow.Execution)
                self.assertEqual(ex.outcome.completion_records, [])
                self.assertTrue(receipt["capture_limits"])
                self.assertEqual(receipt["actual_hardware_qualification"], "NOT ESTABLISHED BY REPLAY")

    def test_historical_hypotheses_cannot_complete_a_current_bound_ledger(self):
        for record in COMPLETED["cases"]:
            with self.subTest(serial=record["serial"]):
                _receipt, projection = project_completed_log(record)
                outcome = copy.deepcopy(projection.outcome)
                ledger = evidence_ledger.EvidenceLedger(outcome, projection.device.size)
                ledger.bind(projection.runner,
                            projection.runner.set_target_context(projection.device))
                assessment = ledger.assess(projection.required_steps,
                                           projection.policy.profile)
                self.assertNotEqual(assessment.disposition, "pass")
                self.assertIn("read", assessment.required_missing)
                self.assertEqual(outcome.read_bytes, 0)
                self.assertEqual(outcome.completed, [])
                self.assertEqual(outcome.completion_records, [])
                self.assertEqual(projection.runner.history, [])

    def test_cisco_disabled_reporting_and_unreported_metrics_are_not_rewritten(self):
        record = next(row for row in COMPLETED["cases"] if row["serial"] == "FIELD08-005")
        receipt, ex = project_completed_log(record)
        self.assertEqual(receipt["reported_smart_enabled"], [False, False])
        self.assertEqual((receipt["before"]["scsi_non_medium_errors"], receipt["after"]["scsi_non_medium_errors"]), (136, 136))
        self.assertNotIn("scsi_pending_defects", receipt["before"])
        self.assertNotIn("scsi_pending_defects", receipt["after"])

    def test_conditional_pass_cannot_survive_missing_coverage_or_unresolved_evidence(self):
        for record in COMPLETED["cases"]:
            for variant in ("short-read", "missing-final-health", "target-fault", "missing-replay-evidence"):
                with self.subTest(serial=record["serial"], variant=variant):
                    receipt, ex = project_completed_log(record)
                    if variant == "short-read":
                        ex.outcome.read_bytes -= ex.device.logical
                    elif variant == "missing-final-health":
                        after = copy.deepcopy(ex.outcome.final_health)
                        after.pop("passed")
                        _failures, warnings = disk_health.compare_health(ex.baseline, after)
                        ex.outcome.warnings += warnings
                    elif variant == "target-fault":
                        # Explicitly synthetic counterfactual, never inserted in source.
                        event = "I/O error, dev " + ex.device.kname
                        self.assertEqual(storage_state.kernel_event_scope(event, ex.device), "target")
                        ex.outcome.path_fault = True
                    else:
                        ex.outcome.limitations += receipt["capture_limits"]
                    self.assertFalse(ex.conclude().startswith("PASS"))


if __name__ == "__main__":
    unittest.main()
