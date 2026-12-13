"""Canonical outcomes are independent of friendly headings and export format."""
import dataclasses
import unittest

from disktest_core import evidence_ledger
from disktest_core import result_model

from test_qualification_083 import complete


class CanonicalAssessmentTests(unittest.TestCase):
    def test_explicit_dispositions_preserve_exit_contract(self):
        fixtures = {"pass": 0, "inventory": 4, "stop-diagnostics": 4,
                    "error-diagnostics": 3, "incomplete": 130, "interrupted": 130,
                    "limited": 3, "error-connection": 3, "error-incomplete": 3,
                    "fail-drive": 2, "stopped-unsafe": 2, "failure": 2}
        for disposition, expected in fixtures.items():
            with self.subTest(disposition=disposition):
                self.assertEqual(result_model.outcome_exit(result_model.Outcome(
                    verdict="Arbitrary display wording", disposition=disposition)), expected)

    def test_display_pass_cannot_grant_a_disposition(self):
        outcome = result_model.Outcome(verdict="PASS — misleading")
        self.assertEqual(result_model.outcome_exit(outcome), 130)
        self.assertEqual(result_model.outcome_assessment(outcome).verdict, "INCOMPLETE")

    def test_executed_assessment_survives_friendly_heading_change(self):
        outcome, workflow, runner, text = complete("sata-ssd")
        self.assertEqual(outcome.disposition, "pass", text)
        assessment = result_model.outcome_assessment(outcome)
        self.assertIs(assessment, outcome.assessment)
        self.assertEqual(assessment.exit_code, 0)
        outcome.verdict = "Required tests completed"
        self.assertEqual(result_model.outcome_exit(outcome), 0)
        self.assertEqual(dataclasses.asdict(assessment)["disposition"], "pass")
        with self.assertRaises(dataclasses.FrozenInstanceError):
            assessment.exit_code = 2

    def test_canonical_flags_and_requirements_agree_with_exit(self):
        cases = (({"stopped_unsafe": True}, "stopped-unsafe", 2),
                 ({"media_failed": True}, "fail-drive", 2),
                 ({"thermal_fault": True}, "error-thermal", 3),
                 ({"path_fault": True}, "error-connection", 3),
                 ({"disposition": "interrupted"}, "interrupted", 130),
                 ({}, "error-incomplete", 3))
        for flags, expected, status in cases:
            with self.subTest(flags=flags):
                outcome = result_model.Outcome(**flags)
                assessment = evidence_ledger.EvidenceLedger(outcome, 4096).assess({"read"}, "read")
                outcome.assessment, outcome.disposition = assessment, assessment.disposition
                outcome.verdict = "Presentation wording cannot decide the result"
                self.assertEqual(assessment.disposition, expected)
                self.assertEqual(assessment.required_missing, ("read",))
                self.assertEqual(result_model.outcome_exit(outcome), status)


if __name__ == "__main__":
    unittest.main()
