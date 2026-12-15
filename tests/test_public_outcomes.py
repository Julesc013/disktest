"""T10-48. Public classification is separate from the cause and process code."""
import unittest

from disktest import evidence_ledger, result_model
from support.workflow import session


class PublicOutcomeTests(unittest.TestCase):
    def test_ordinary_session_restrictions_are_not_software_failures(self):
        for name, label, code in (("usb-limited", "BLOCKED", 3), ("crc-error", "BLOCKED", 3),
                                  ("cancel", "INCOMPLETE", 130)):
            with self.subTest(name=name):
                outcome, _, screen, _ = session(name)
                self.assertEqual(outcome.assessment.public_verdict.value, label)
                self.assertEqual(result_model.outcome_exit(outcome), code)
                self.assertFalse(outcome.assessment.pass_category)
                self.assertFalse(outcome.assessment.drive_fault_confirmed)
                self.assertNotIn("DISKTEST ERROR", screen)

    def test_exact_terminal_vocabulary(self):
        self.assertEqual({item.value for item in result_model.Verdict},
                         {"PASS", "PASS · FAST", "FAIL", "HOLD", "STOP", "DISKTEST ERROR"})

    def test_synthetic_session_projection_and_exit(self):
        for name, label, code in (("sata-ssd", "PASS", 0), ("medium-error", "FAIL", 2),
                                  ("identity-change", "STOP", 2), ("emc-520", "STOP", 4),
                                  ("crc-error", "DISKTEST ERROR", 3), ("cancel", "DISKTEST ERROR", 130),
                                  ("usb-limited", "DISKTEST ERROR", 3)):
            with self.subTest(name=name):
                outcome, _, screen, _ = session(name)
                self.assertEqual(result_model.outcome_exit(outcome), code)
                self.assertEqual(outcome.assessment.public_verdict.value, label)
                self.assertNotIn("HOLD", screen)
                self.assertNotIn("hold", outcome.disposition)
                self.assertTrue(outcome.verdict.startswith(label))

    def test_failed_automation_never_becomes_a_successful_rejection(self):
        for cause in ({"internal_errors": [{"phase": "assessment"}]},
                      {"session_failures": ["journal close"]}, {"disposition": "interrupted"}):
            with self.subTest(cause=cause):
                out = result_model.Outcome(media_failed=True, **cause)
                assessment = evidence_ledger.EvidenceLedger(out, 4096).assess({"post"}, "read")
                self.assertTrue(assessment.drive_fault_confirmed)
                self.assertEqual(assessment.public_verdict.value, "DISKTEST ERROR")
                self.assertNotEqual(assessment.exit_code, 0)
