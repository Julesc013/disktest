"""Successor candidates retain complete source-bound qualification."""
import contextlib
import copy
import hashlib
import io
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import qualify_managed_lifecycle_rc5 as lifecycle
import assemble_validation
import validation_lanes
import verify_release08


class SuccessorQualificationTests(unittest.TestCase):
    def test_mandatory_lifecycle_receipt_rejects_missing_stale_or_partial_evidence(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "tools").mkdir()
            installer = root / "install.py"
            harness = root / "tools/qualify_managed_lifecycle_rc5.py"
            installer.write_text("synthetic installer fixture\n")
            harness.write_text("synthetic lifecycle fixture\n")
            version, commit = "0.9.0-rc.6", "a" * 40
            package = {"sha256": "b" * 64}
            report = {"schema": 1, "status": "passed", "scope": "system", "effective_uid": 0,
                      "version": version, "commit": commit, "physical_target_operations": 0,
                      "actual_system_default_prefix_touched": False, "count": 52,
                      "checks": ["synthetic check %d" % n for n in range(52)],
                      "current_archive_sha256": package["sha256"],
                      "installer_sha256": hashlib.sha256(installer.read_bytes()).hexdigest(),
                      "harness_sha256": hashlib.sha256(harness.read_bytes()).hexdigest(),
                      "transitions": [{"action": action, "version": selected} for action, selected in
                          (("historical-install", "0.9.0-rc.4"), ("upgrade", version),
                           ("rollback", "0.9.0-rc.4"), ("selected-downgrade", "0.9.0-rc.4"),
                           ("uninstall", None))],
                      "entry_guards": [{"status": code} for code in (0, 125, 125, 0)]}
            assemble_validation.validate_managed_lifecycle(report, root, version, commit, package)
            broken = [None]
            for field, value in (("version", "0.9.0-rc.5"), ("commit", "c" * 40),
                                 ("scope", "user"), ("physical_target_operations", 1),
                                 ("effective_uid", False), ("physical_target_operations", False),
                                 ("schema", True), ("count", 52.0),
                                 ("actual_system_default_prefix_touched", True),
                                 ("current_archive_sha256", "c" * 64), ("installer_sha256", "c" * 64),
                                 ("harness_sha256", "c" * 64), ("checks", []),
                                 ("transitions", report["transitions"][:-1]), ("entry_guards", [])):
                changed = copy.deepcopy(report)
                changed[field] = value
                broken.append(changed)
            for value in broken:
                with self.subTest(value=value), self.assertRaises(assemble_validation.ReceiptError):
                    assemble_validation.validate_managed_lifecycle(value, root, version, commit, package)

            candidate = "0.9.0-rc.13"
            current = copy.deepcopy(report)
            current["version"] = candidate
            current["transitions"][1]["version"] = candidate
            for uid in (None, 0, True, -1):
                with self.subTest(archive_source_uid=uid):
                    current["archive_source_uid"] = uid
                    with self.assertRaisesRegex(assemble_validation.ReceiptError, "ordinary-user-owned archive"):
                        assemble_validation.validate_managed_lifecycle(current, root, candidate, commit, package)
            current["archive_source_uid"] = 1001
            with self.assertRaisesRegex(assemble_validation.ReceiptError, "previous-version"):
                assemble_validation.validate_managed_lifecycle(current, root, candidate, commit, package)

    def test_workflow_policy_includes_rc6_and_stable_without_changing_history(self):
        for version, expected in (("0.9.0-rc.4", "false"), ("0.9.0-rc.5", "true"),
                                  ("0.9.0-rc.6", "true"), ("0.9.0", "true"), ("1.0.0", "true")):
            with self.subTest(version=version):
                output = io.StringIO()
                with contextlib.redirect_stdout(output):
                    self.assertEqual(validation_lanes.main(["--version", version, "--expanded"]), 0)
                self.assertEqual(output.getvalue(), expected + "\n")

    def test_rc6_cannot_omit_startup_capture_directory(self):
        def require(value, reason):
            if not value:
                raise ValueError(reason)
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            with self.assertRaisesRegex(ValueError, "requires actual startup captures"):
                verify_release08.verify_startup_captures(root, "0.9.0-rc.6", "unused", require)
            verify_release08.verify_startup_captures(root, "0.8.5", "unused", require)

    def test_lifecycle_uses_literal_authored_candidate_without_execution(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            for version in ("0.9.0-rc.5", "0.9.0-rc.6", "0.9.0", "1.0.0"):
                (root / "run.py").write_text(
                    'VERSION = "' + version + '"\nraise AssertionError("must not execute")\n')
                self.assertEqual(lifecycle.candidate_version(root), version)
            (root / "run.py").write_text('VERSION = "0.9.0-rc.4"\n')
            with self.assertRaises(ValueError):
                lifecycle.candidate_version(root)

    def test_lifecycle_isolated_cli_uses_only_standard_library(self):
        with tempfile.TemporaryDirectory() as temporary:
            result = subprocess.run([sys.executable, "-I", "-S", "-B", lifecycle.__file__, "--help"],
                                    cwd=temporary, capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("--current-source", result.stdout)
        self.assertNotIn("Traceback", result.stdout + result.stderr)

    def test_lifecycle_literal_authority_rejects_ambiguity_type_syntax_and_execution(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            package = root / "source/disktest"
            package.mkdir(parents=True)
            (package / "engine.py").write_text('raise AssertionError("must not execute")\n')
            marker = root / "must-not-exist"
            version_file = package / "version.py"
            version_file.write_text('VERSION = "0.9.0-rc.6"\nraise AssertionError("must not execute")\n')
            self.assertEqual(lifecycle.candidate_version(root), "0.9.0-rc.6")
            for source in ('VERSION = "0.9.0-rc.6"\nVERSION = "1.0.0"\n',
                           'VERSION = 6\n', 'VERSION = None\n', 'VERSION =\n',
                           'VERSION = "unknown"\n', 'VERSION = "0.9.0-rc.4"\n',
                           'VERSION = __import__("pathlib").Path(%r).write_text("executed")\n' % str(marker)):
                version_file.write_text(source)
                with self.subTest(source=source), self.assertRaises(ValueError):
                    lifecycle.candidate_version(root)
                self.assertFalse(marker.exists())


if __name__ == "__main__":
    unittest.main()
