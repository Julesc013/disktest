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

    def test_identified_restrictions_do_not_imply_an_automation_fault(self):
        for name in ("missing-host-tools", "read-backend-unavailable", "discard-error", "nvme-8k",
                     "nvme-worn", "scsi-history", "encrypted-layout", "inactive-member",
                     "missing-metadata-tools", "hpe-unknown-defects", "diagnostic-gap",
                     "sata-hdd-1536", "sata-ssd-3072"):
            with self.subTest(scenario=name):
                options = {"discard": True} if name == "discard-error" else {}
                outcome, _, _, flow = session(name, **options)
                self.assertTrue(flow.evidence.current_post())
                self.assertTrue(outcome.required_missing or outcome.assessment.open_notices)
                self.assertEqual(outcome.assessment.public_verdict.value, "BLOCKED")
                self.assertEqual(result_model.outcome_exit(outcome), 3)
                self.assertFalse(outcome.assessment.drive_fault_confirmed or outcome.assessment.pass_category)

    def test_missing_proof_does_not_become_an_administrative_blocker(self):
        outcome, _, _, flow = session("diagnostic-command-gap")
        self.assertFalse(flow.evidence.current_post())
        self.assertEqual(outcome.assessment.public_verdict.value, "DISKTEST ERROR")
        outcome, _, _, flow = session("sata-ssd")
        self.assertTrue(flow.evidence.current_post())
        # A visible COMPLETE without the underlying evidence is a software fault.
        flow.evidence._stages.pop("front")
        self.assertEqual(flow.conclude(), "DISKTEST ERROR — INCOMPLETE")
        self.assertIn("front", outcome.required_missing)
        outcome, _, _, flow = session("sata-ssd")
        outcome.warnings.append("Unattributed observation")
        self.assertEqual(flow.conclude(), "DISKTEST ERROR — INCOMPLETE")

    def test_old_decision_accepts_only_its_own_vocabulary(self):
        from disktest import decision_record, runtime_errors
        for disposition, code, current in (("interrupted", 130, "INCOMPLETE"), ("error-connection", 3, "BLOCKED"),
                                           ("error-diagnostics", 3, "BLOCKED"), ("error-thermal", 3, "BLOCKED")):
            for schema, verdict in ((1, "DISKTEST ERROR"), (2, current)):
                record = dict(schema=schema, facts_sha256="d" * 64, post={"state": "prohibited"},
                              card={"verdict": verdict},
                              result=dict(exit_code=code, disposition=disposition, verdict=verdict),
                              journals=[dict(role="internal-debug", bytes=20, sequence=1, sha256="e"*64)])
                self.assertEqual(decision_record.verify(record), ["internal-debug"])
                record["schema"] = 3 - schema
                with self.assertRaises(runtime_errors.CheckError):
                    decision_record.verify(record)

    def test_exact_terminal_vocabulary(self):
        self.assertEqual({item.value for item in result_model.Verdict},
                         {"PASS", "PASS · FAST", "FAIL", "HOLD", "STOP", "DISKTEST ERROR", "BLOCKED", "INCOMPLETE", "DIAGNOSTICS COMPLETE"})

    def test_synthetic_session_projection_and_exit(self):
        for name, label, code in (("sata-ssd", "PASS", 0), ("medium-error", "FAIL", 2),
                                  ("identity-change", "STOP", 2), ("emc-520", "STOP", 4),
                                  ("crc-error", "BLOCKED", 3), ("cancel", "INCOMPLETE", 130),
                                  ("usb-limited", "BLOCKED", 3)):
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
                self.assertEqual(assessment.public_verdict.value, "INCOMPLETE" if "disposition" in cause else "DISKTEST ERROR")
                self.assertNotEqual(assessment.exit_code, 0)
