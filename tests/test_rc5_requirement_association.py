"""Method-receipt association is literal, not semantic requirement acceptance."""
import copy
import csv
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
SPEC = importlib.util.spec_from_file_location("associate_rc5_requirements",
                                               ROOT / "tools/associate_rc5_requirements.py")
audit = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(audit)
from source_metadata import runtime_binding_from_hashes


class InheritedAssociationTests(unittest.TestCase):
    def setUp(self):
        self.expected = {group: {} for group in audit.HASH_GROUPS}
        self.expected["runtime_source_hashes"] = {"disktest.py": "a" * 64}
        self.expected["test_source_hashes"] = {"tests/test_fixture.py": "b" * 64,
                                              "tests/run_suite_08.py": "c" * 64,
                                              "tests/test_not_run.py": "d" * 64}
        self.passed = "test_fixture.TestRoute.test_passed"
        self.skipped = "test_fixture.TestRoute.test_skipped"
        self.suite = {"schema": 3, **self.expected,
                      **runtime_binding_from_hashes(self.expected["runtime_source_hashes"]),
                      "source_sha256": "a" * 64,
                      "source_tests_and_fixtures_unchanged": True,
                      "test_outcomes_complete_and_unique": True,
                      "changed_files": [], "test_methods_run": 2,
                      "suite_successful": True, "status": "passed",
                      "test_outcomes": [{"test_id": self.passed, "status": "passed"},
                                        {"test_id": self.skipped, "status": "skipped"}]}

    def catalog(self, suite=None):
        methods = audit.verify_suite(self.suite if suite is None else suite, self.expected)
        return audit.inventory_catalog(self.expected, {"fixture_lane": methods})

    def test_literal_method_reference_is_distinct_from_module_and_companion(self):
        catalog = self.catalog()
        explicit = audit.classify_reference("tests/test_fixture.py:TestRoute.test_passed", catalog)
        self.assertEqual(explicit["kind"], "explicit_method")
        self.assertEqual(explicit["test_id"], self.passed)
        module = audit.classify_reference("tests/test_fixture.py", catalog)
        self.assertEqual(module["kind"], "module_association")
        self.assertEqual(module["observed_method_count"], 2)
        self.assertNotIn("test_id", module)
        missing = audit.classify_reference("tests/test_fixture.py:TestRoute.test_other", catalog)
        self.assertEqual(missing["kind"], "explicit_method_not_in_receipt")
        for ref, kind in (("tests/test_absent.py", "test_not_in_source_receipt"),
                          ("tests/run_suite_08.py", "test_support_or_unexecuted"),
                          ("tests/test_not_run.py", "test_support_or_unexecuted"),
                          ("companions/tests/test_distribution.py", "independent_companion"),
                          ("../STABLE-ACCEPTANCE.md", "external_acceptance_reference"),
                          ("../../PHYSICAL_QUALIFICATION_TEMPLATE.json", "external_acceptance_reference"),
                          ("tools/profile_release083.py", "tool_or_harness_reference"),
                          ("docs/scope.md", "document_or_receipt_reference")):
            with self.subTest(ref=ref):
                self.assertEqual(audit.classify_reference(ref, catalog)["kind"], kind)

    def test_skips_and_failures_never_become_passing_associations(self):
        catalog = self.catalog()
        row = audit.classify_reference("tests/test_fixture.py:TestRoute.test_skipped", catalog)
        self.assertEqual(row["outcomes"], {"fixture_lane": "skipped"})
        changed = copy.deepcopy(self.suite)
        changed["test_outcomes"][0]["status"] = "failed"
        # A false aggregate success may not mask the retained failed method.
        with self.assertRaisesRegex(ValueError, "status contradicts"):
            self.catalog(changed)
        changed.update(suite_successful=False, status="failed")
        failed = audit.classify_reference("tests/test_fixture.py:TestRoute.test_passed", self.catalog(changed))
        self.assertEqual(failed["outcomes"], {"fixture_lane": "failed"})

    def test_changed_stale_duplicate_and_incomplete_receipts_are_rejected(self):
        for mutation in ("source", "changed", "duplicate", "incomplete", "running"):
            with self.subTest(mutation=mutation):
                changed = copy.deepcopy(self.suite)
                if mutation == "source":
                    changed["test_source_hashes"]["tests/test_fixture.py"] = "e" * 64
                elif mutation == "changed":
                    changed["changed_files"] = ["tests/test_fixture.py"]
                elif mutation == "duplicate":
                    changed["test_outcomes"][1]["test_id"] = self.passed
                elif mutation == "incomplete":
                    changed["test_methods_run"] = 3
                elif mutation == "running":
                    changed["test_outcomes"][1]["status"] = "running"
                with self.assertRaises(ValueError):
                    self.catalog(changed)

    def test_unmatched_receipt_method_is_not_inferred_from_similar_path(self):
        changed = copy.deepcopy(self.suite)
        changed["test_outcomes"][1]["test_id"] = "test_fixture_typo.TestRoute.test_skipped"
        with self.assertRaisesRegex(ValueError, "no exact source module"):
            self.catalog(changed)

    def test_all_inherited_rows_and_work_references_remain_accounted(self):
        registers = []
        for path in audit.REGISTERS:
            with (ROOT / path).open(encoding="utf-8", newline="") as stream:
                registers.append(list(csv.DictReader(stream)))
        mapped = audit.associations(*registers, self.catalog())
        self.assertEqual(len(mapped), 172)
        self.assertTrue(all(not row["semantic_requirement_acceptance_attested"] for row in mapped))
        self.assertTrue(any(row["independent_companion_reference"] for row in mapped))
        self.assertTrue(any(row["external_or_deferred"] for row in mapped))
        with self.assertRaisesRegex(ValueError, "traceability"):
            audit.associations(registers[0], registers[1][:-1], registers[2], self.catalog())
        bad = copy.deepcopy(registers[1])
        bad[0]["rc5_work_items"] = "UNKNOWN"
        with self.assertRaisesRegex(ValueError, "unknown or missing work item"):
            audit.associations(registers[0], bad, registers[2], self.catalog())

    def test_archive_and_json_binding_preserve_actual_bytes_and_refuse_ambiguity(self):
        with tempfile.TemporaryDirectory() as cwd:
            path = Path(cwd) / "receipt.zip"
            payload = json.dumps({"schema": 3}).encode()
            with zipfile.ZipFile(path, "w") as archive:
                archive.writestr("VALIDATION.json", payload)
            report, binding = audit.load_report(path, True)
            self.assertEqual(report["schema"], 3)
            self.assertEqual(binding, {"input_sha256": audit.digest(path.read_bytes()),
                                       "json_sha256": audit.digest(payload)})
            with zipfile.ZipFile(path, "w") as archive:
                archive.writestr("another.json", payload)
            with self.assertRaisesRegex(ValueError, "one bounded VALIDATION"):
                audit.load_report(path, True)
            path = Path(cwd) / "receipt.json"
            path.write_bytes(b'{"schema": 3, "schema": 2}')
            with self.assertRaisesRegex(ValueError, "Duplicate JSON field"):
                audit.load_report(path)


if __name__ == "__main__":
    unittest.main()
