"""Adversarial checks of the software/physical evidence boundary.

Temporary miniature repositories and invented receipts below are parser test
inputs only. They are never saved or offered as executed release evidence.
"""
import copy
import hashlib
import json
import sys
import tempfile
import unittest
from collections import defaultdict
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import qualify_software083 as qualification
from qualification_catalog import CASES, CHECKS


class QualificationReceiptTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(prefix="disktest-qualification-test-")
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.write("disktest.py", 'VERSION = "0.8.3"\n')
        # These miniature declared test methods deliberately do no work. Their
        # invented outcomes exist solely to test the receipt verifier's rules.
        methods = defaultdict(lambda: defaultdict(set))
        for entry in list(CASES.values()) + list(CHECKS.values()):
            for test_id in entry["tests"]:
                module, cls, method = test_id.split(".")
                methods[module][cls].add(method)
        for module, classes in methods.items():
            source = ""
            for cls, names in sorted(classes.items()):
                source += "class %s:\n" % cls
                for name in sorted(names):
                    source += "    def %s(self):\n        pass\n" % name
            self.write("tests/" + module + ".py", source)
        self.write("tools/qualify_software083.py", "# Synthetic parser-test input\n")
        self.write("tools/qualification_catalog.py", "# Synthetic parser-test input\n")
        self.write(qualification.TEMPLATE, (ROOT / qualification.TEMPLATE).read_text())
        self.receipt = self.fresh_receipt()

    def write(self, name, contents):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(contents, encoding="utf-8")

    def fresh_receipt(self):
        ids = sorted(qualification.test_catalog(self.root))
        return {
            "schema": 2, "status": "passed", "suite_successful": True,
            "source_tests_and_fixtures_unchanged": True,
            "test_outcomes_complete_and_unique": True,
            "source_sha256": qualification.sha(self.root / "disktest.py"),
            "failure_entries": 0, "error_entries": 0, "unexpected_successes": [],
            "test_methods_run": len(ids),
            "test_outcomes": [{"test_id": name, "status": "passed"} for name in ids],
            "test_source_hashes": {str(p.relative_to(self.root)): qualification.sha(p)
                                   for p in (self.root / "tests").rglob("*.py")},
            "tool_source_hashes": {str(p.relative_to(self.root)): qualification.sha(p)
                                   for p in (self.root / "tools").rglob("*.py")},
            "fixture_and_config_hashes": {},
            "document_hashes": {qualification.TEMPLATE: qualification.sha(self.root / qualification.TEMPLATE)},
            "python_version": "parser-test-fixture",
        }

    def build(self, receipt=None):
        receipt = self.receipt if receipt is None else receipt
        digest = hashlib.sha256(json.dumps(receipt, sort_keys=True).encode()).hexdigest()
        return qualification.build_report(self.root, receipt, digest)

    def test_all_190_links_keep_physical_results_unexecuted(self):
        report = self.build()
        self.assertEqual(report["mapped_cases"], 19)
        self.assertEqual(report["mapped_checks"], 190)
        self.assertEqual(len({(row["case_id"], row["check_id"]) for row in report["checks"]}), 190)
        self.assertEqual(report["physical_checks_executed"], 0)
        self.assertEqual(report["physical_qualification_status"], "pending")
        self.assertIs(report["physical_release_approved"], False)
        self.assertTrue(all(row["physical_status"] == "not_run" and row["remaining_physical_observation"]
                            and row["case_boundary"] for row in report["checks"]))

    def test_mapped_skip_failure_or_missing_execution_is_rejected(self):
        for status in ("skipped", "failed", "error", "expected_failure", "unexpected_success", "running"):
            with self.subTest(status=status):
                receipt = copy.deepcopy(self.receipt)
                receipt["test_outcomes"][0]["status"] = status
                with self.assertRaises(qualification.QualificationError):
                    self.build(receipt)
        receipt = copy.deepcopy(self.receipt)
        receipt["test_outcomes"].pop()
        receipt["test_methods_run"] -= 1
        with self.assertRaisesRegex(qualification.QualificationError, "complete current test catalog"):
            self.build(receipt)

    def test_receipt_cannot_omit_unmapped_tests_and_restate_the_total(self):
        self.write("tests/test_unmapped.py", "class Other:\n    def test_extra(self):\n        pass\n")
        receipt = self.fresh_receipt()
        receipt["test_outcomes"] = [row for row in receipt["test_outcomes"]
                                    if row["test_id"] != "test_unmapped.Other.test_extra"]
        receipt["test_methods_run"] = len(receipt["test_outcomes"])
        with self.assertRaisesRegex(qualification.QualificationError, "complete current test catalog"):
            self.build(receipt)

    def test_duplicate_incomplete_or_old_receipts_are_rejected(self):
        mutations = (
            lambda r: r.update(schema=1),
            lambda r: r.update(test_outcomes_complete_and_unique=False),
            lambda r: r.update(source_tests_and_fixtures_unchanged=False),
            lambda r: r.update(test_methods_run=9999),
            lambda r: r["test_outcomes"].append(copy.deepcopy(r["test_outcomes"][0])),
        )
        for mutation in mutations:
            receipt = copy.deepcopy(self.receipt)
            mutation(receipt)
            with self.subTest(receipt=mutation), self.assertRaises(qualification.QualificationError):
                self.build(receipt)

    def test_stale_runtime_tests_tools_or_template_cannot_reuse_receipt(self):
        paths = ("disktest.py", next(iter(self.receipt["test_source_hashes"])),
                 "tools/qualification_catalog.py", qualification.TEMPLATE)
        for name in paths:
            original = (self.root / name).read_text()
            self.write(name, original + "\n")
            with self.subTest(path=name), self.assertRaises(qualification.QualificationError):
                self.build()
            self.write(name, original)

    def test_unbound_extra_source_or_missing_hash_is_rejected(self):
        for directory, field in (("tools", "tool_source_hashes"), ("tests", "test_source_hashes")):
            path = directory + "/new_unexecuted.py"
            self.write(path, "# Added after the recorded suite\n")
            with self.assertRaisesRegex(qualification.QualificationError, "complete current"):
                self.build()
            (self.root / path).unlink()
            receipt = copy.deepcopy(self.receipt)
            receipt[field].pop(next(iter(receipt[field])))
            with self.assertRaises(qualification.QualificationError):
                self.build(receipt)

    def test_new_fixture_or_changed_config_is_rejected(self):
        self.write("tests/fixtures/new.json", "{}\n")
        with self.assertRaisesRegex(qualification.QualificationError, "complete fixture"):
            self.build()
        receipt = copy.deepcopy(self.receipt)
        receipt["fixture_and_config_hashes"]["tests/fixtures/new.json"] = qualification.sha(
            self.root / "tests/fixtures/new.json")
        self.write("tests/fixtures/new.json", '{"changed": true}\n')
        with self.assertRaisesRegex(qualification.QualificationError, "changed"):
            self.build(receipt)

    def test_python_fixture_is_bound_as_test_source_without_duplicate_data_hash(self):
        self.write("tests/fixtures/python_fixture.py", "SYNTHETIC_FIXTURE = True\n")
        receipt = self.fresh_receipt()
        self.assertIn("tests/fixtures/python_fixture.py", receipt["test_source_hashes"])
        self.assertNotIn("tests/fixtures/python_fixture.py", receipt["fixture_and_config_hashes"])
        self.assertEqual(self.build(receipt)["mapped_checks"], 190)

    def test_completed_physical_rows_or_approval_cannot_be_mixed_into_software_map(self):
        template = json.loads((self.root / qualification.TEMPLATE).read_text())
        mutations = (
            lambda t: t.update(release_approved=True),
            lambda t: t.update(qualification_status="passed"),
            lambda t: t["cases"][0].update(status="passed"),
            lambda t: t["cases"][0]["checks"][0].update(status="passed"),
            lambda t: t["cases"].pop(),
            lambda t: t["cases"][0]["checks"].pop(),
        )
        for mutation in mutations:
            altered = copy.deepcopy(template)
            mutation(altered)
            self.write(qualification.TEMPLATE, json.dumps(altered))
            with self.subTest(mutation=mutation), self.assertRaises(qualification.QualificationError):
                self.build(self.fresh_receipt())

    def test_receipt_cannot_reference_files_outside_source_tree(self):
        receipt = copy.deepcopy(self.receipt)
        receipt["tool_source_hashes"]["tools/../../outside.py"] = "0" * 64
        with self.assertRaises(qualification.QualificationError):
            self.build(receipt)


if __name__ == "__main__":
    unittest.main()
