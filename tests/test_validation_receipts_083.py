"""A qualification receipt must describe the actual per-method outcomes."""
import importlib.util
import io
import copy
import json
import hashlib
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile
from unittest import mock


ROOT = Path(__file__).resolve().parent.parent
SPEC = importlib.util.spec_from_file_location("suite_receipts_083", ROOT / "tests/run_suite_08.py")
receipts = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(receipts)
with mock.patch.object(sys, "path", [str(ROOT / "tools")] + sys.path):
    from assemble_validation import ReceiptError, contained, expected_inputs, read_json, validate_suite, validate_cli, validate_archive
    import assemble_validation as assembly
    from build_release import build_release
    from validate_cli08 import check_cli_result


class NativeValidation(unittest.TestCase):
    def test_source_binding_alone_does_not_establish_any_native_coverage(self):
        digest = assembly.digest(ROOT / "run.py")
        report = dict(assembly.runtime_binding(ROOT), status="passed", schema=2, source_sha256=digest,
                      harness_sha256=assembly.digest(ROOT / "tests/native_08/run_native_file_checks.py"),
                      python_version="3.12.0", native_executables_unchanged=True, harness_unchanged=True,
                      source_unchanged=True, failure=None, unavailable=[])
        for count in (1, 67):
            with self.subTest(count=count):
                report.update(checks=["one check"] * count, commands=[
                    dict(expected_success=True, returncode=0, command_builder_argv=["fio", "--version"])] * count)
                with self.assertRaises(ReceiptError):
                    assembly.validate_native(report, ROOT, digest)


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
        self.assertIn("tools/download_validation.sh", inputs)
        self.assertIn("install.py", inputs)
        self.assertIn("tools/verify_release08.py", inputs)
        self.assertIn("docs/PHYSICAL_QUALIFICATION_TEMPLATE.json", inputs)
        self.assertTrue(all(len(value) == 64 for value in inputs.values()))
        groups = receipts.input_hash_groups(inputs)
        self.assertIn("tools/download_validation.sh", groups["tool_source_hashes"])
        self.assertNotIn("tools/download_validation.sh", groups["fixture_and_config_hashes"])
        self.assertEqual(groups, expected_inputs(ROOT))


class ReleaseEvidenceGateTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="disktest-receipt-")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        for name in ("tests/test_one.py", "tests/fixtures/record.json", "tools/tool.py",
                     "docs/PHYSICAL_QUALIFICATION_TEMPLATE.json", "examples/disktest/policy.example.json",
                     "examples/disktest/preferences.example.json", "install.py"):
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("{}\n")
        (self.root / "tests/test_one.py").write_text("class Example:\n    def test_safety(self):\n        pass\n")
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
        for field in ("test_source_hashes", "tool_source_hashes", "support_source_hashes", "document_hashes", "fixture_and_config_hashes"):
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

    def test_receipt_cannot_hide_an_unexecuted_method_by_adjusting_its_own_count(self):
        with (self.root / "tests/test_one.py").open("a") as stream:
            stream.write("    def test_missing(self):\n        pass\n")
        self.report.update(expected_inputs(self.root))
        with self.assertRaisesRegex(ReceiptError, "complete current test catalog"):
            self.validate()

    def cli_fixture(self):
        (self.root / "tools/validate_cli08.py").write_text("# Explicit receipt parser fixture\n")
        buffer = self.root / "medium-error.txt"
        buffer.write_text("SYNTHETIC\nResult\n------------\nDrive failed required checks\n"
                          "  Why: Recorded fixture media error\n  Next: Keep the drive out of service\n")
        row = {"scenario": "medium-error", "argv": ["python", "fixture.py", "--simulate", "medium-error"],
               "expected_exit": 2, "actual_exit": 2, "expected_disposition": "FAIL DRIVE", "status": "passed",
               "buffer": buffer.name, "bytes": buffer.stat().st_size,
               "buffer_sha256": hashlib.sha256(buffer.read_bytes()).hexdigest()}
        report = {"status": "passed", "version": "0.8.3", "source_sha256": "a" * 64,
                  "source_unchanged": True, "harness_unchanged": True, "python_version": "3.12.16",
                  "harness_sha256": hashlib.sha256((self.root / "tools/validate_cli08.py").read_bytes()).hexdigest(),
                  "cases": [row]}
        return report, buffer

    def test_qualification_must_bind_one_closed_history_and_final_observation_per_cli_result(self):
        report, buffer = self.cli_fixture()
        report["version"] = "0.9.0-rc.10"
        identifier, job = "b" * 64, "d" * 32
        buffer.write_text("Job state: /fixture/job-" + job + ".job.jsonl | history\n" +
                          buffer.read_text() + "  Decision ID: " + identifier + "\n")
        row = report["cases"][0]
        evidence = dict(job_id=job, decision_id=identifier, job_sha256="a" * 64, debug_sha256="c" * 64,
                        post="current", status="closed", verdict="FAIL", exit_code=2)
        row.update(history=evidence, bytes=buffer.stat().st_size,
                   buffer_sha256=hashlib.sha256(buffer.read_bytes()).hexdigest())
        with mock.patch.object(assembly, "runtime_metadata", return_value=(report["version"], ("medium-error",))):
            validate_cli(report, self.root, self.root, "a" * 64, "3.12")
            for changed in (None, dict(status="incomplete"), dict(job_id="0" * 32),
                            dict(decision_id="0" * 64), dict(debug_sha256="bad"),
                            dict(post="prohibited"), dict(verdict="PASS"), dict(exit_code=False)):
                row["history"] = dict(evidence, **changed) if changed else None
                with self.subTest(changed=changed), self.assertRaises(ReceiptError):
                    validate_cli(report, self.root, self.root, "a" * 64, "3.12")

    def test_cli_expected_result_cannot_be_redefined_by_the_receipt(self):
        report, _buffer = self.cli_fixture()
        with mock.patch.object(assembly, "runtime_metadata", return_value=("0.8.3", ("medium-error",))):
            validate_cli(report, self.root, self.root, "a" * 64, "3.12")
            report["cases"][0].update(expected_exit=0, actual_exit=0, expected_disposition="PASS")
            with self.assertRaisesRegex(ReceiptError, "code-owned"):
                validate_cli(report, self.root, self.root, "a" * 64, "3.12")

    def test_cli_buffer_and_exact_simulated_scenario_are_rechecked(self):
        report, buffer = self.cli_fixture()
        with mock.patch.object(assembly, "runtime_metadata", return_value=("0.8.3", ("medium-error",))):
            report["cases"][0]["argv"][-1] = "sata-hdd"
            with self.assertRaises(ReceiptError):
                validate_cli(report, self.root, self.root, "a" * 64, "3.12")

            report["cases"][0]["argv"][-1] = "medium-error"
            buffer.write_text("SYNTHETIC\nResult\n------------\nRequired tests completed\n"
                              "  Why: All required checks completed\n  Next: Review the work order\n")
            report["cases"][0].update(bytes=buffer.stat().st_size,
                                      buffer_sha256=hashlib.sha256(buffer.read_bytes()).hexdigest())
            with self.assertRaisesRegex(ReceiptError, "contradicts"):
                validate_cli(report, self.root, self.root, "a" * 64, "3.12")

    def test_wrapped_command_cannot_hide_a_writer_in_a_read_only_cli_receipt(self):
        card = ("SYNTHETIC\nResult\n------------\nBLOCKED — Not qualified for release\n"
                "  Why: Encrypted layout preserved\n  Next: Ask the data owner\n")
        self.assertTrue(check_cli_result("encrypted-layout", 3, card))
        wrapped = "[12:34:56] CMD [SYNTHETIC] dd\n               if=/dev/zero of=/dev/SYNTHETIC\n"
        self.assertFalse(check_cli_result("encrypted-layout", 3, wrapped + card))

    def test_diagnostic_command_gap_requires_all_four_zero_coverage_facts(self):
        card = ("SYNTHETIC\nResult\n------------\nNot qualified for release\n"
                "  Why: Required diagnostics failed\n"
                "  Coverage: 0 unique bytes read; 0 written; 0 compared; 0 persisted\n"
                "  Next: Resolve the missing evidence\n"
                "  Logical reads: 0 / 2147484160 unique bytes\n")
        self.assertTrue(check_cli_result("diagnostic-command-gap", 3, card))
        for fact in ("0 unique bytes read", "0 written", "0 compared", "0 persisted"):
            with self.subTest(changed=fact):
                self.assertFalse(check_cli_result("diagnostic-command-gap", 3,
                    card.replace(fact, fact.replace("0", "1", 1))))
        self.assertFalse(check_cli_result("diagnostic-command-gap", 3,
            card.replace("Coverage: 0 unique bytes read; 0 written; 0 compared; 0 persisted", "Coverage: unavailable")))

    def test_duplicate_json_fields_are_not_silently_overwritten(self):
        path = self.root / "ambiguous.json"
        path.write_text('{"status":"failed","status":"passed"}')
        with self.assertRaisesRegex(ReceiptError, "Duplicate JSON"):
            read_json(path)

    def test_receipt_paths_cannot_escape_or_follow_a_symlink(self):
        path = self.root / "link.json"
        path.symlink_to(self.root / "examples/disktest/policy.example.json")
        for name in ("../external.json", str(self.root / "examples/disktest/policy.example.json"), "link.json", "a\\b"):
            with self.subTest(name=name), self.assertRaises(ReceiptError):
                contained(self.root, name)


class AssembledArchiveBindingTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="disktest-archive-gate-")
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name) / "repo"
        self.root.mkdir()
        self.output = Path(self.temporary.name) / "output"
        self.git("init", "-q")
        self.git("config", "user.name", "Synthetic fixture")
        self.git("config", "user.email", "fixture@example.invalid")
        (self.root / "run.py").write_text('VERSION = "0.8.3"\n')
        (self.root / "README.md").write_text("# Synthetic package fixture\n")
        self.git("add", ".")
        self.git("commit", "-qm", "Synthetic committed fixture")
        self.commit = self.git("rev-parse", "HEAD").decode().strip()
        self.archive, _manifest = build_release(self.root, self.output, "0.8.3")

    def git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.root)] + list(args), stderr=subprocess.PIPE)

    def test_exact_committed_archive_is_accepted(self):
        result = validate_archive(self.archive, self.root, "0.8.3", self.commit)
        self.assertEqual(result["sha256"], hashlib.sha256(self.archive.read_bytes()).hexdigest())

    def test_altered_internal_checksums_are_rejected_even_with_matching_payload(self):
        with zipfile.ZipFile(self.archive) as archive:
            entries = [(info, archive.read(info.filename)) for info in archive.infolist()]
        with zipfile.ZipFile(self.archive, "w") as archive:
            for info, data in entries:
                archive.writestr(info, b"invalid checksums\n" if info.filename.endswith("/SHA256SUMS") else data)
        with self.assertRaisesRegex(ReceiptError, "complete deterministic"):
            validate_archive(self.archive, self.root, "0.8.3", self.commit)

    def test_omitting_a_committed_public_file_cannot_shrink_the_release_contract(self):
        with zipfile.ZipFile(self.archive) as archive:
            entries = [(info, archive.read(info.filename)) for info in archive.infolist()]
        with zipfile.ZipFile(self.archive, "w") as archive:
            for info, data in entries:
                if info.filename.endswith("/README.md"):
                    continue
                if info.filename.endswith("/RELEASE_MANIFEST.json"):
                    manifest = json.loads(data)
                    manifest["files"] = [row for row in manifest["files"] if row["path"] != "README.md"]
                    data = json.dumps(manifest).encode()
                archive.writestr(info, data)
        with self.assertRaisesRegex(ReceiptError, "complete deterministic"):
            validate_archive(self.archive, self.root, "0.8.3", self.commit)


if __name__ == "__main__":
    unittest.main()
