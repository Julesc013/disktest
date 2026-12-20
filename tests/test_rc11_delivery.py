"""Explicit predecessor contract. Keep historical producer/reader checks."""
from pathlib import Path
import subprocess
import unittest
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

from disktest import saved_settings, runtime_errors
import profile_release083 as profiler
import validation_lanes as lanes


RC10 = "0.9.0-rc.10"
RC11 = "0.9.0-rc.11"
ROOT = Path(__file__).resolve().parents[1]


class RC11Delivery(unittest.TestCase):
    def test_previous_runtime(self):
        self.assertEqual(lanes.baseline_reference(RC11), "v" + RC10)
        self.assertEqual(lanes.baseline_commit(RC11), "4b18af7caac9975563cf6ab84566b8ef85ec42b9")
        self.assertEqual(profiler.REFERENCE_BASELINES[RC10][2],
                         "bcb3436be94fa765e33dd6ce63310b918968871d399c684700c911f193589681")
        with self.assertRaises(ValueError):
            lanes.workshop_predecessor("0.9.0-rc.15")

    def test_rc12_uses_the_actual_rc11_runtime_and_reader(self):
        version = "0.9.0-rc.12"
        self.assertEqual(lanes.baseline_reference(version), "v" + RC11)
        self.assertEqual(lanes.baseline_commit(version), "0af99477aa6f5ac4d3c9b7c81412e59c70d892ae")
        self.assertEqual(profiler.REFERENCE_BASELINES[RC11][2],
                         "a4952a74b75b4d82ff8fb1d6471a4923f93505127a08312b258d768a01b1cede")
        self.assertEqual(saved_settings.recovery_settings_semantics(RC11, version), "settings-rc3")
        with self.assertRaises(runtime_errors.CheckError):
            saved_settings.recovery_settings_semantics(version, RC11)

    def test_rc13_predecessor_without_rollback_of_saved_authority(self):
        old, new = "0.9.0-rc.12", "0.9.0-rc.13"
        self.assertEqual(lanes.baseline_reference(new), "v" + old)
        self.assertEqual(lanes.baseline_commit(new), "08935e5118e73eed58fedba7ead2b222895d0c62")
        self.assertEqual(profiler.REFERENCE_BASELINES[old][2],
                         "304950f6747b33e0a0f988e85e9f7abf8762a32f26483cc7f729266ea6ab87ae")
        self.assertEqual(saved_settings.recovery_settings_semantics(old, new), "settings-rc3")
        for producers in (saved_settings.SURFACE_SETTINGS_VERSIONS, saved_settings.REPEAT_POLICY_VERSIONS,
                          saved_settings.FAULT_LIMIT_VERSIONS, saved_settings.RECOVERY_SELECTION_EXTENSION_VERSIONS):
            self.assertIn(new, producers)
            self.assertNotIn("0.9.0-rc.14", producers)
        with self.assertRaises(runtime_errors.CheckError):
            saved_settings.recovery_settings_semantics(new, old)

    def test_explicit_recovery_reader(self):
        for version in (RC10, RC11):
            self.assertEqual(saved_settings.recovery_settings_semantics(version, RC11), "settings-rc3")
        with self.assertRaises(runtime_errors.CheckError):
            saved_settings.recovery_settings_semantics(RC11, RC10)

    def test_lifecycle_transition(self):
        help_text = subprocess.check_output([sys.executable, "-I", "-S", "-B",
            str(ROOT / "tools/qualify_managed_lifecycle_rc5.py"), "--help"], text=True)
        self.assertIn("--rc10-source", help_text)
        self.assertIn("--rc11-source", help_text)
        self.assertIn("--rc12-source", help_text)
        self.assertIn("--rc13-source", help_text)

    def test_public_rehearsal_extracts_the_pinned_predecessor_layout(self):
        import verify_published_release as verification
        for previous in ("0.9.0-rc.4", "0.9.0-rc.9", RC10, RC11, "0.9.0-rc.12"):
            with self.subTest(version=previous):
                expected = (("run.py", "source/disktest") if previous in (RC10, RC11, "0.9.0-rc.12")
                            else ("disktest.py", "disktest_core"))
                self.assertEqual(verification.predecessor_runtime(previous), expected)

    def test_rc14_comparison_pins_failed_archive_without_inheriting_its_reader(self):
        from unittest.mock import patch
        import verify_published_release as verification
        old, new = "0.9.0-rc.13", "0.9.0-rc.14"
        sha = "f57a36cc15bc15c604267685e5ee5c15dfbd0603"
        runtime = "f6ca21b31de9905a65ad7ba48b4f3beedeb300a19d86a3424751474ce7994462"
        launcher = "357d58ef72a3c4d1a55707657c793009d851ee5ffe5063468833081de87f9dba"
        self.assertEqual(lanes.workshop_predecessor(new), (old, sha))
        self.assertEqual(lanes.baseline_reference(new), "v" + old)
        self.assertEqual(lanes.baseline_commit(new), sha)
        self.assertEqual(lanes.PREDECESSOR_RUNTIME[new], runtime)
        self.assertEqual(profiler.REFERENCE_BASELINES[old], (sha, launcher, runtime))
        self.assertEqual(verification.predecessor_runtime(old), ("run.py", "source/disktest"))
        self.assertNotIn(new, lanes.RC10_LAYOUT)
        for binding, changes in ((lanes.WORKSHOP_PREDECESSORS, {new: (old, "f"*40)}),
                                 (lanes.PREDECESSOR_RUNTIME, {new: "a"*64}),
                                 (lanes.PREDECESSOR_RUNTIME, {})):
            with patch.dict(binding, changes, clear=not changes):
                with self.assertRaises(ValueError):
                    lanes.workshop_predecessor(new)
        with self.assertRaises(runtime_errors.CheckError):
            saved_settings.recovery_settings_semantics(old, new)
        with self.assertRaises(ValueError):
            lanes.workshop_predecessor("0.9.0-rc.15")

    def test_ci_selects_the_same_reviewed_predecessor_paths_as_public_readback(self):
        import verify_published_release as verification
        text = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
        selection = text.split('mkdir -p "$RUNNER_TEMP/workshop-install-source"', 1)[1].split(
            'git archive "v$previous"', 1)[0]
        for number in range(7, 14):
            previous = "0.9.0-rc.%s" % number
            with self.subTest(previous=previous):
                chosen = subprocess.check_output(
                    ["bash", "-eu", "-c", selection + 'printf "%s\\n" "${paths[@]}"'],
                    env={"previous": previous}, cwd=ROOT, text=True)
                self.assertEqual(tuple(chosen.splitlines()), verification.predecessor_runtime(previous))
