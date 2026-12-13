"""Performance receipts are source-bound measurements, never hardware proof."""
import copy
import importlib.util
import math
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("profile_release083", ROOT / "tools/profile_release083.py")
profile = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(profile)


class ProfileBoundaryTests(unittest.TestCase):
    def test_every_case_uses_a_synthetic_fixture_and_no_target_or_doctor(self):
        for case in profile.CASES:
            with self.subTest(case=case["id"]):
                argv = profile.command_for(Path("run.py"), case)
                self.assertEqual(argv[1:3], ["-I", "-B"])
                self.assertIn("--simulate", argv)
                self.assertEqual(argv[argv.index("--simulate") + 1], case["scenario"])
                self.assertIn("--no-log", argv)
                self.assertNotIn("--device", argv)
                self.assertNotIn("--doctor", argv)
                self.assertNotIn("--doctor-json", argv)

    def test_pass_word_alone_cannot_replace_expected_coverage(self):
        case = profile.CASES[0]
        row = {"actual_exit": 0, "timed_out": False, "output_complete": True}
        checks = profile.validate_output(case, row, "SYNTHETIC FINAL CONCLUSION — PASS", "")
        self.assertFalse(checks["expected_disposition_and_coverage"])
        complete = "SYNTHETIC " + " ".join(case["required"])
        self.assertTrue(all(profile.validate_output(case, row, complete, "").values()))
        row["timed_out"] = True
        self.assertFalse(all(profile.validate_output(case, row, complete, "").values()))

    def test_plan_preview_is_rejected_if_it_executes_a_synthetic_command(self):
        case = next(item for item in profile.CASES if item["plan_only"])
        row = {"actual_exit": 0, "timed_out": False, "output_complete": True}
        text = "SYNTHETIC " + " ".join(case["required"]) + "\nCMD [SYNTHETIC] dd"
        self.assertFalse(profile.validate_output(case, row, text, "")["plan_did_not_execute"])

    def test_baseline_and_current_use_their_own_explicit_result_contracts(self):
        case = profile.CASES[0]
        row = {"actual_exit": 0, "timed_out": False, "output_complete": True}
        historical = "SYNTHETIC " + " ".join(case["baseline_required"])
        current = "SYNTHETIC " + " ".join(case["required"])
        self.assertTrue(all(profile.validate_output(case, row, historical, "", variant="baseline").values()))
        self.assertFalse(profile.validate_output(case, row, historical, "")["expected_disposition_and_coverage"])
        self.assertTrue(all(profile.validate_output(case, row, current, "").values()))
        self.assertTrue(profile.validate_output(case, row, current, "", variant="baseline")["expected_disposition_and_coverage"])

    def test_baseline_ref_cannot_inject_git_options_or_revision_paths(self):
        with mock.patch.object(profile.subprocess, "check_output") as query:
            for value in ("--help", "v0.8.5:other.py", "v0.8.5^{tree}", "x; touch thing", ""):
                with self.subTest(value=value), self.assertRaises(profile.ProfileError):
                    profile.baseline_source(ROOT, value)
            query.assert_not_called()

    def test_current_version_requires_one_literal_semantic_version(self):
        for version in ("0.8.3", "0.8.4-dev.1", "0.8.4", "1.0.0-rc.2+build.01"):
            with self.subTest(version=version):
                self.assertEqual(profile.literal_version(('VERSION = %r\n' % version).encode()), version)
        for source in (b'', b'VERSION = True\n', b'VERSION = ["0.8.4"]\n',
                       b'VERSION = str("0.8.4")\n', b'VERSION = "0.8.4"\nVERSION = "0.8.4"\n',
                       b'VERSION = ""\n', b'VERSION = "v0.8.4"\n', b'VERSION = "0.8.04"\n',
                       b'VERSION = "0.8.4-dev.01"\n', b'VERSION = "0.8.4-dev..1"\n',
                       b'VERSION = "0.8.4+build..1"\n', b'VERSION = (\n', b'\xff'):
            with self.subTest(source=source), self.assertRaises(profile.ProfileError):
                profile.literal_version(source)

    def test_baseline_still_requires_published_version_085(self):
        for version in ("0.8.3", "0.8.4-dev.1", "0.8.4"):
            with self.subTest(version=version), mock.patch.object(profile.subprocess, "check_output",
                    return_value=("a" * 40 + "\n").encode()), mock.patch.object(profile, "read_baseline_files",
                        return_value={"disktest.py": ('VERSION = %r\n' % version).encode()}):
                with self.assertRaisesRegex(profile.ProfileError, "baseline must declare an approved published version"):
                    profile.baseline_source(ROOT, "v0.8.5")

    def test_same_version_cannot_substitute_another_baseline_commit_or_bytes(self):
        for commit in (profile.BASELINE_COMMIT, "b" * 40):
            with self.subTest(commit=commit), mock.patch.object(profile.subprocess, "check_output",
                    return_value=(commit + "\n").encode()), mock.patch.object(profile, "read_baseline_files",
                        return_value={"disktest.py": b'VERSION = "0.8.5"\n'}):
                with self.assertRaisesRegex(profile.ProfileError, "reviewed immutable"):
                    profile.baseline_source(ROOT, "v0.8.5")

    def test_historical_git_reader_is_independent_of_the_current_package_filter(self):
        import build_release
        files = {"disktest.py": b"historical launcher", "disktest_core/version.py": b"old version",
                 "disktest_core/engine.py": b"old engine"}
        objects = {name: str(i) * 40 for i, name in enumerate(files, 1)}
        blobs = {objects[name]: content for name, content in files.items()}
        listing = b"".join(("100644 blob %s\t%s\0" % (oid, name)).encode() for name, oid in objects.items())
        with mock.patch.object(build_release, "git", return_value=listing), \
                mock.patch.object(build_release, "read_git_blobs", return_value=blobs):
            self.assertEqual(profile.read_baseline_files(ROOT, "a" * 40), files)
        for path in ("run.py", "source/disktest/version.py", "disktest_core/../escape.py",
                     "disktest_core/__pycache__/engine.pyc", "disktest_core/tool.sh"):
            extra = ("100644 blob %s\t%s\0" % (objects["disktest.py"], path)).encode()
            with self.subTest(path=path), mock.patch.object(build_release, "git", return_value=listing + extra), \
                    mock.patch.object(build_release, "read_git_blobs", return_value=blobs), \
                    self.assertRaises(profile.ProfileError):
                profile.read_baseline_files(ROOT, "a" * 40)

    def test_packaged_baseline_binds_every_member_not_only_the_launcher(self):
        # Use a disposable synthetic package to prove the binding independently
        # of whether a downloaded source ZIP contains a Git checkout.
        files = {"disktest.py": b"entry point", "disktest_core/version.py": b'VERSION = "0.9.0-rc.3"\n',
                 "disktest_core/engine.py": b"fixture core"}
        commit = "a" * 40
        binding = profile.runtime_binding_from_hashes({k: profile.digest(v) for k, v in files.items()})
        expected = (commit, profile.digest(files["disktest.py"]), binding["runtime_tree_sha256"])
        with mock.patch.dict(profile.REFERENCE_BASELINES, {"0.9.0-rc.3": expected}), \
                mock.patch.object(profile.subprocess, "check_output", return_value=(commit + "\n").encode()), \
                mock.patch.object(profile, "read_baseline_files", return_value=files):
            bundle = profile.baseline_source(ROOT, "v0.9.0-rc.3")
            self.assertEqual(bundle["binding"], binding)
            self.assertEqual(profile.baseline_receipt(bundle, "v0.9.0-rc.3")["runtime_source_hashes"],
                             binding["runtime_source_hashes"])
            files["disktest_core/engine.py"] = b"changed core, same launcher"
            with self.assertRaisesRegex(profile.ProfileError, "complete runtime tree"):
                profile.baseline_source(ROOT, "v0.9.0-rc.3")

    @unittest.skipUnless(sys.platform == "linux" and hasattr(os, "wait4"), "Linux per-child accounting")
    def test_actual_fresh_python_child_has_individual_cpu_rss_and_output_receipt(self):
        row, stdout, stderr = profile.measure([sys.executable, "-I", "-B", "-c", "print('fresh child')"], 3, ROOT)
        self.assertEqual(row["actual_exit"], 0)
        self.assertEqual(stdout, "fresh child\n")
        self.assertEqual(stderr, "")
        self.assertEqual(row["stdout_sha256"], profile.digest(b"fresh child\n"))
        self.assertGreater(row["wall_seconds"], 0)
        self.assertGreater(row["peak_rss_kib"], 0)
        self.assertGreater(row["collector_rss_kib_before_launch"], 0)
        self.assertGreaterEqual(row["cpu_seconds"], 0)
        self.assertTrue(math.isfinite(row["cpu_seconds"]))

    @unittest.skipUnless(sys.platform == "linux" and hasattr(os, "wait4"), "Linux per-child accounting")
    def test_large_parent_allocation_does_not_become_the_trivial_childs_peak_rss(self):
        # Reproduces the artifact: directly forking after parsing the large
        # runtime gave every child the main profiler's pre-exec RSS floor.
        padding = bytearray(64 * 1024 * 1024)
        for offset in range(0, len(padding), 4096):
            padding[offset] = 1
        parent_rss = profile._resident_kib()
        row, stdout, _stderr = profile.measure(
            [sys.executable, "-I", "-B", "-c", "print('isolated')"], 3, ROOT)
        self.assertEqual(stdout, "isolated\n")
        self.assertLess(row["peak_rss_kib"], parent_rss - 32 * 1024)
        self.assertLess(row["collector_rss_kib_before_launch"], parent_rss - 32 * 1024)

    @unittest.skipUnless(sys.platform == "linux" and hasattr(os, "wait4"), "Linux per-child accounting")
    def test_timed_out_child_is_killed_reaped_and_cannot_supply_success(self):
        row, _stdout, _stderr = profile.measure([sys.executable, "-I", "-B", "-c", "import time; time.sleep(5)"], .05, ROOT)
        self.assertTrue(row["timed_out"])
        self.assertLess(row["actual_exit"], 0)
        self.assertLess(row["wall_seconds"], 3)


class ProfileReceiptTests(unittest.TestCase):
    def fake_baseline(self, version="0.8.5"):
        files = {"disktest.py": ('VERSION = %r\n' % version).encode()}
        return {"commit": "a" * 40, "version": version, "files": files,
                "binding": profile.runtime_binding_from_hashes({k: profile.digest(v) for k, v in files.items()})}

    def fake_measure(self, argv, timeout, cwd):
        scenario = argv[argv.index("--simulate") + 1]
        case = next(item for item in profile.CASES if item["scenario"] == scenario and
                    item["plan_only"] == ("--plan-only" in argv))
        required = case.get("baseline_required", case["required"]) if Path(argv[4]).parent.name == "baseline" else case["required"]
        stdout = "SYNTHETIC " + " ".join(required)
        row = {"actual_exit": case["exit"], "timed_out": False, "output_complete": True,
               "wall_seconds": .75, "user_cpu_seconds": .25, "system_cpu_seconds": .25,
               "cpu_seconds": .5, "peak_rss_kib": 512,
               "collector_rss_kib_before_launch": 256,
               "stdout_bytes": len(stdout.encode()), "stderr_bytes": 0,
               "stdout_sha256": profile.digest(stdout.encode()), "stderr_sha256": profile.digest(b"")}
        return row, stdout, ""

    def test_later_development_and_stable_versions_are_bound_to_the_current_source(self):
        for version in ("0.8.4-dev.1", "0.8.4"):
            with self.subTest(version=version), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                source = ('VERSION = %r\n' % version).encode()
                (root / "run.py").write_bytes(source)
                with mock.patch.object(profile, "baseline_source", return_value=self.fake_baseline()), \
                        mock.patch.object(profile, "measure", side_effect=self.fake_measure):
                    report = profile.profile(root, repeats=1)
                    self.assertEqual(report["version"], version)
                    self.assertEqual(report["source_sha256"], profile.digest(source))
                    self.assertEqual(report["baseline"]["version"], "0.8.5")
                    self.assertEqual(profile.verify_report(root, report)["measured_processes"], 10)
                    for wrong_version in (None, True, "0.8.3", version + "-mismatched"):
                        changed = copy.deepcopy(report)
                        changed["version"] = wrong_version
                        with self.subTest(receipt_version=wrong_version), self.assertRaisesRegex(
                                profile.ProfileError, "version differs from the runtime"):
                            profile.verify_report(root, changed)

    def test_rc7_compares_recorded_work_and_requires_raw_witnesses(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "run.py").write_text('VERSION = "0.9.0-rc.7"\n')
            def measured(script, case, role, comparable, timeout, cwd):
                self.assertTrue(comparable)
                argv = profile.recording_arguments(script, case, role, comparable)
                self.assertEqual("--no-log" in argv, role == "current")
                self.assertEqual("--log" in argv, role == "baseline")
                row, stdout, stderr = self.fake_measure(argv, timeout, cwd)
                row["recording"] = {"bytes": 100, "events": 2, "sha256": "a"*64, "closed": True}
                return row, stdout, stderr
            with mock.patch.object(profile, "baseline_source", return_value=self.fake_baseline()), \
                    mock.patch.object(profile, "measure_case", side_effect=measured):
                report = profile.profile(root, repeats=1)
                self.assertEqual(profile.verify_report(root, report)["measured_processes"], 10)
                self.assertEqual(report["measurement"]["recording_scope"], "one-raw-debug-journal-per-process")
                report["cases"][0]["samples"]["current"][0].pop("recording")
                with self.assertRaisesRegex(profile.ProfileError, "raw journal witness"):
                    profile.verify_report(root, report)

    def test_rc7_timing_exception_is_narrow_and_never_a_pass(self):
        report = {"version": "0.9.0-rc.7", "status": "failed",
                  "runtime_tree_sha256": "ffdc774a43df04be4bac6402dd6074a8f5f9edf084d4a78ad93e90ef4fac7a5a",
                  "baseline": {"commit": profile.REFERENCE_BASELINES["0.9.0-rc.4"][0]}}
        gates = {"applied": True, "status": "failed",
                 "failures": [{"case": "restricted-oem", "metric": "wall_seconds",
                               "difference": .2205, "ratio": 1.3384}]}
        self.assertTrue(profile.accepted_rc7_performance_exception(report, gates))
        self.assertEqual(report["status"], "failed")
        self.assertEqual(gates["status"], "failed")
        for key, value in (("version", "0.9.0-rc.8"), ("version", "0.9.0"),
                           ("runtime_tree_sha256", "0"*64), ("status", "passed"),
                           ("baseline", {"commit": "b"*40})):
            altered = dict(report, **{key: value})
            self.assertFalse(profile.accepted_rc7_performance_exception(altered, gates))
        for key, value in (("case", "hdd-default"), ("metric", "peak_rss_kib"),
                           ("difference", .51), ("ratio", 1.51)):
            altered = copy.deepcopy(gates)
            altered["failures"][0][key] = value
            self.assertFalse(profile.accepted_rc7_performance_exception(report, altered))
        self.assertFalse(profile.accepted_rc7_performance_exception(report,
                         dict(gates, failures=gates["failures"] * 2)))
        self.assertFalse(profile.accepted_rc7_performance_exception(report,
                         dict(gates, applied=False)))

    def test_receipt_verifier_rejects_stale_sources_forged_counts_and_contradictory_metrics(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "run.py").write_text('VERSION = "0.8.3"\n')
            with mock.patch.object(profile, "baseline_source", return_value=self.fake_baseline()), \
                    mock.patch.object(profile, "measure", side_effect=self.fake_measure):
                report = profile.profile(root, repeats=2)
                self.assertEqual(profile.verify_report(root, report)["measured_processes"], 20)
                alterations = (
                    lambda item: item.update(source_sha256="0" * 64),
                    lambda item: item.update(harness_sha256="0" * 64),
                    lambda item: item["baseline"].update(commit="b" * 40),
                    lambda item: item["baseline"].update(runtime_tree_sha256="b" * 64),
                    lambda item: item["measurement"].update(repeats_per_source_and_case=3),
                    lambda item: item["measurement"].update(collector_resources_included=True),
                    lambda item: item["cases"][0]["samples"]["current"][0].pop("collector_rss_kib_before_launch"),
                    lambda item: item["cases"][0]["samples"]["current"][0].update(cpu_seconds=float("inf")),
                    lambda item: item["cases"][0]["samples"]["current"][0].update(peak_rss_kib=True),
                    lambda item: item["cases"][0]["summary"]["current"]["wall_seconds"].update(median=0),
                    lambda item: item["cases"][0]["samples"]["current"][0]["checks"].pop("expected_exit"),
                    lambda item: item.update(physical_qualification_performed=True),
                    lambda item: item["cases"][0]["arguments"].remove("--simulate"),
                )
                for index, alter in enumerate(alterations):
                    with self.subTest(alteration=index):
                        changed = copy.deepcopy(report)
                        alter(changed)
                        with self.assertRaises(profile.ProfileError):
                            profile.verify_report(root, changed)


if __name__ == "__main__":
    unittest.main()
