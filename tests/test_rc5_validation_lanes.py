"""Exact reviewed release-lane sets; no actual publication or device access."""
import copy
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import assemble_validation
import profile_release083
import publish_release
import qualify_linux
import validation_lanes as lanes


def require(condition, message):
    if not condition:
        raise ValueError(message)


class ValidationLaneTests(unittest.TestCase):
    version = "0.9.0-rc.5"

    def test_current_matrix_preserves_eight_stable_series_and_explicit_preview(self):
        required = lanes.required_python(self.version)
        self.assertEqual(set(required), {"3.%d" % n for n in range(8, 16)})
        self.assertEqual(required["3.8"], "3.8.20")
        self.assertEqual(required["3.15"], "3.15.2")
        self.assertEqual(set(lanes.required_python("0.9.0-rc.4")), {"3.8", "3.12", "3.15"})
        self.assertEqual(set(lanes.required_python("0.8.5")), {"3.8", "3.12", "3.15"})
        self.assertIsNone(lanes.preview_lane("0.9.0-rc.4"))
        matrix = lanes.python_matrix(self.version)["include"]
        self.assertEqual(len(matrix), 9)
        self.assertEqual([row["python"] for row in matrix if row["preview"]], ["3.16"])
        self.assertEqual(lanes.baseline_reference(self.version), "v0.9.0-rc.4")
        self.assertEqual(profile_release083.REFERENCE_BASELINES["0.9.0-rc.4"][0], lanes.RC4_COMMIT)
        self.assertEqual(lanes.baseline_reference("0.9.0-rc.9"), "v0.9.0-rc.8")
        self.assertEqual(profile_release083.REFERENCE_BASELINES["0.9.0-rc.8"][0], lanes.RC8_COMMIT)

    def test_same_minor_wrong_patch_or_preview_cannot_satisfy_rc5(self):
        lanes.require_interpreter(self.version, "3.8", "3.8.20", require)
        lanes.require_interpreter("0.9.0-rc.4", "3.8", "3.8.18", require)
        lanes.require_interpreter(self.version, "3.16", "3.16.0a2", require)
        for series, observed in (("3.8", "3.8.18"), ("3.12", "3.12.15"), ("3.16", "3.16.0a1"),
                                ("3.16", "3.15.2"), ("3.7", "3.7.17")):
            with self.subTest(series=series, observed=observed), self.assertRaises(ValueError):
                lanes.require_interpreter(self.version, series, observed, require)

    def test_preview_failure_is_not_an_implicit_publication_waiver(self):
        commit = "a" * 40
        status = {"commit": commit, "series": "3.16", "requested": lanes.PREVIEW["version"],
                  "experimental": True, "status": "passed", "setup_outcome": "success"}
        lanes.require_preview_status(self.version, status, commit, require)
        for changed in (dict(status, status="failed"), dict(status, status="unavailable"),
                        dict(status, commit="b" * 40), dict(status, experimental=False),
                        dict(status, setup_outcome="failure"), None):
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                lanes.require_preview_status(self.version, changed, commit, require)

    def test_assembly_rejects_old_subset_and_duplicates_before_accepting_any_receipts(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with mock.patch.object(assemble_validation, "runtime_metadata", return_value=(self.version, {})), \
                    mock.patch.object(assemble_validation, "read_json") as read:
                for series in (["3.8", "3.12", "3.15"], list(lanes.required_python(self.version)) + ["3.8"]):
                    with self.subTest(series=series), self.assertRaisesRegex(assemble_validation.ReceiptError, "exact reviewed stable interpreter matrix|Exact reviewed stable interpreter matrix"):
                        assemble_validation.assemble(root, root, series, root / "fixture.zip", "a" * 40, "fixture")
                read.assert_not_called()

    def test_publisher_independently_rejects_required_subset_and_missing_preview(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "disktest.py"
            source.write_text("fixture\n")
            version, commit, package = self.version, "a" * 40, {"fixture": True}
            record = {"schema": 3, "version": version, "commit": commit,
                      "runtime_sha256": publish_release.digest(source.read_bytes()),
                      "physical_qualification_performed": False, "package": package,
                      "interpreters": {series: {} for series in lanes.LEGACY_SERIES}}
            with mock.patch.object(publish_release, "verify_runtime_binding"), \
                    mock.patch("validate_cli08.runtime_metadata", return_value=(version, {})):
                with self.assertRaisesRegex(publish_release.PublicationError, "interpreter matrix"):
                    publish_release.validate_receipt(root, record, version, commit, package)
                record["interpreters"] = {series: {} for series in lanes.required_python(version)}
                with self.assertRaisesRegex(publish_release.PublicationError, "experimental preview"):
                    publish_release.validate_receipt(root, record, version, commit, package)

    def test_named_linux_matrix_only_allows_missing_fio_in_declared_reduced_lanes(self):
        binding = {"version": self.version, "commit": "1" * 40, "runtime_tree_sha256": "2" * 64}
        journal = {"status": "passed", "events": 4, "sha256": "a" * 64}
        row = {"status": "passed", "install_preview_apply_remove": True, "os_release": "ID=fixture",
               "routes": {route: {"version": "disktest " + self.version, "synthetic_inspection": "passed",
                                  "journal": journal} for route in ("source", "pyz", "managed")},
               "volatile_journal": journal,
               "native_regular_files": {
                   "zero": {"status": "passed", "bytes": 32 * 1024 * 1024},
                   "read": {"status": "passed", "bytes": 32 * 1024 * 1024},
                   "fio": {"status": "passed", "bytes": 32 * 1024 * 1024, "version": "fio-fixture"},
                   "ext4": {"status": "passed", "signature": "ext4", "fsck_status": 0}},
               "doctor": {"target_accessed": False, "hardware_qualification_performed": False,
                          "operation_authorization": False, "tools": [{"status": "missing"}]}}
        matrix = {lane: copy.deepcopy(dict(binding, **row, lane=lane, image=image,
                  image_identity="sha256:" + (qualify_linux.RESCUE_SHA256 if lane == "systemrescue" else "3" * 64)))
                  for lane, image in lanes.linux_images(self.version).items()}
        self.assertEqual(len(matrix), 12)
        self.assertEqual(len(lanes.linux_images("0.9.0-rc.4")), 7)
        for lane in lanes.REDUCED_FIO_LANES:
            matrix[lane]["native_regular_files"]["fio"] = {"status": "unavailable", "reason": "fixture provisioning unavailable"}
        qualify_linux.verify(matrix, binding)
        for name in ("ubi8", "ubi9", "ubi10"):
            matrix[name]["doctor"]["tools"] = [{"name": tool, "status": "missing"}
                for tool in ("mkfs.ext4", "mke2fs", "e2fsck", "fio")]
            matrix[name]["native_regular_files"]["ext4"] = {
                "status": "unavailable", "missing_tools": ["mkfs.ext4", "mke2fs", "e2fsck"],
                "reason": "fixture missing tools",
                "synthetic_planner_negative": {"status": "passed", "enabled_missing_operations": [],
                                               "target_accessed": False}}
        qualify_linux.verify(matrix, binding)
        for change in (lambda m: m.pop("ubi8"), lambda m: m["debian12"]["native_regular_files"].update(fio={"status": "unavailable", "reason": "fixture"}),
                       lambda m: m["ubi9"]["native_regular_files"].update(ext4={"status": "unavailable"}),
                       lambda m: m["ubi9"]["doctor"]["tools"][0].update(status="reported"),
                       lambda m: m["ubi9"]["native_regular_files"]["ext4"]["synthetic_planner_negative"].update(enabled_missing_operations=["mkfs"]),
                       lambda m: m["debian12"]["native_regular_files"].update(ext4=copy.deepcopy(m["ubi9"]["native_regular_files"]["ext4"]))):
            broken = copy.deepcopy(matrix)
            change(broken)
            with self.assertRaises(ValueError):
                qualify_linux.verify(broken, binding)

    def test_actual_github_matrix_output_is_valid_and_complete(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "output"
            self.assertEqual(lanes.main(["--version", self.version, "--github-output", str(target)]), 0)
            decoded = {key: json.loads(value) for key, value in
                       (line.split("=", 1) for line in target.read_text().splitlines())}
            self.assertEqual(decoded["python"], lanes.python_matrix(self.version))
            self.assertEqual(decoded["linux"], list(lanes.linux_images(self.version)))


if __name__ == "__main__":
    unittest.main()
