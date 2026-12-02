"""A qualification receipt must describe the actual per-method outcomes."""
import importlib.util
import io
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock


ROOT = Path(__file__).resolve().parent.parent
SPEC = importlib.util.spec_from_file_location("suite_receipts_083", ROOT / "tests/run_suite_08.py")
receipts = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(receipts)
with mock.patch.object(sys, "path", [str(ROOT / "tools")] + sys.path):
    from assemble_validation import ReceiptError, contained, expected_inputs, read_json, validate_suite


class TestMethodReceipts(unittest.TestCase):
    def execute_case(self, case):
        return unittest.TextTestRunner(stream=io.StringIO(),
                                       resultclass=receipts.EvidenceTestResult).run(
            unittest.defaultTestLoader.loadTestsFromTestCase(case))

    def test_success_failure_error_and_skip_are_individually_retained(self):
        class Cases(unittest.TestCase):
            def test_ok(self):
                self.assertTrue(True)

            def test_fail(self):
                self.fail("deliberate fixture failure")

            def test_error(self):
                raise ValueError("deliberate fixture error")

            @unittest.skip("missing fixture capability")
            def test_skip(self):
                pass

        result = self.execute_case(Cases)
        actual = {row["test_id"].rsplit(".", 1)[-1]: row["status"] for row in result.test_outcomes}
        self.assertEqual(actual, {"test_ok": "passed", "test_fail": "failed",
                                  "test_error": "error", "test_skip": "skipped"})
        self.assertEqual(len(result.test_outcomes), result.testsRun)
        self.assertTrue(all(row["duration_seconds"] >= 0 for row in result.test_outcomes))

    def test_failed_subtest_cannot_be_erased_by_successful_later_subtest(self):
        class Cases(unittest.TestCase):
            def test_subtests(self):
                for value in (False, True):
                    with self.subTest(value=value):
                        self.assertTrue(value)

        result = self.execute_case(Cases)
        self.assertEqual(len(result.test_outcomes), 1)
        self.assertEqual(result.test_outcomes[0]["status"], "failed")
        self.assertIn("value=False", result.test_outcomes[0]["reasons"][0])

    def test_skipped_subtest_does_not_claim_full_method_pass(self):
        class Cases(unittest.TestCase):
            def test_subtests(self):
                with self.subTest(value="missing"):
                    self.skipTest("required branch unavailable")
                with self.subTest(value="present"):
                    self.assertTrue(True)

        result = self.execute_case(Cases)
        self.assertEqual(result.test_outcomes[0]["status"], "skipped")
        self.assertEqual(len(result.test_outcomes), 1)

    def test_expected_failure_is_not_reported_as_successful_evidence(self):
        class Cases(unittest.TestCase):
            @unittest.expectedFailure
            def test_expected(self):
                self.fail("expected fixture failure")

            @unittest.expectedFailure
            def test_unexpected(self):
                pass

        result = self.execute_case(Cases)
        self.assertEqual([row["status"] for row in result.test_outcomes],
                         ["expected_failure", "unexpected_success"])

    def test_revision_binds_release_tools_and_physical_template(self):
        inputs = receipts.revision()
        self.assertIn("tools/build_release.py", inputs)
        self.assertIn("tools/verify_release08.py", inputs)
        self.assertIn("docs/PHYSICAL_QUALIFICATION_TEMPLATE.json", inputs)
        self.assertTrue(all(len(value) == 64 for value in inputs.values()))


class ReleaseEvidenceGateTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="disktest-receipt-")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        for name in ("tests/test_one.py", "tests/fixtures/record.json", "tools/tool.py",
                     "docs/PHYSICAL_QUALIFICATION_TEMPLATE.json", "policy.example.json",
                     "preferences.example.json"):
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("{}\n")
        self.report = {"schema": 2, "status": "passed", "suite_successful": True,
                       "source_tests_and_fixtures_unchanged": True, "source_sha256": "a" * 64,
                       "test_outcomes_complete_and_unique": True, "python_version": "3.12.16",
                       "failure_entries": 0, "error_entries": 0, "skips": [], "expected_failures": [],
                       "unexpected_successes": [], "changed_files": [], "test_methods_run": 1,
                       "test_outcomes": [{"test_id": "test_one.Example.test_safety", "status": "passed"}]}
        self.report.update(expected_inputs(self.root))

    def validate(self, report=None):
        return validate_suite(self.report if report is None else report, self.root, "a" * 64, "3.12")

    def test_complete_passing_evidence_is_accepted(self):
        self.validate()

    def test_passed_label_cannot_hide_skip_error_failure_or_duplicate_outcome(self):
        for status in ("skipped", "failed", "error", "expected_failure", "unexpected_success", "running"):
            with self.subTest(status=status):
                report = copy.deepcopy(self.report)
                report["test_outcomes"][0]["status"] = status
                with self.assertRaises(ReceiptError):
                    self.validate(report)
        report = copy.deepcopy(self.report)
        report["test_outcomes"] *= 2
        report["test_methods_run"] = 2
        with self.assertRaisesRegex(ReceiptError, "one explicit passing"):
            self.validate(report)

    def test_removed_input_new_test_or_changed_tool_invalidates_receipt(self):
        for field in ("test_source_hashes", "tool_source_hashes", "document_hashes", "fixture_and_config_hashes"):
            with self.subTest(field=field):
                report = copy.deepcopy(self.report)
                report[field] = {}
                with self.assertRaisesRegex(ReceiptError, "complete current"):
                    self.validate(report)
        (self.root / "tests/test_new.py").write_text("# newly added coverage\n")
        with self.assertRaises(ReceiptError):
            self.validate()

    def test_interpreter_mismatch_and_stale_source_are_rejected(self):
        for field, value in (("python_version", "3.8.20"), ("source_sha256", "b" * 64),
                             ("source_tests_and_fixtures_unchanged", False), ("schema", 1)):
            with self.subTest(field=field):
                report = copy.deepcopy(self.report)
                report[field] = value
                with self.assertRaises(ReceiptError):
                    self.validate(report)

    def test_duplicate_json_fields_are_not_silently_overwritten(self):
        path = self.root / "ambiguous.json"
        path.write_text('{"status":"failed","status":"passed"}')
        with self.assertRaisesRegex(ReceiptError, "Duplicate JSON"):
            read_json(path)

    def test_receipt_paths_cannot_escape_or_follow_a_symlink(self):
        path = self.root / "link.json"
        path.symlink_to(self.root / "policy.example.json")
        for name in ("../external.json", str(self.root / "policy.example.json"), "link.json", "a\\b"):
            with self.subTest(name=name), self.assertRaises(ReceiptError):
                contained(self.root, name)


if __name__ == "__main__":
    unittest.main()
