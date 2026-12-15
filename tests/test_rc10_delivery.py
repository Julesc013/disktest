"""Prospective RC10 delivery/qualification regressions on synthetic receipts."""
import copy
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import assemble_validation
import check_screen_coverage_rc5 as screen_checker
import delivery_formats
import profile_release083
import publish_release
import qualify_managed_lifecycle_rc5 as lifecycle
import verify_route_gallery_rc5 as route_verifier
import validation_lanes as lanes
import verify_published_release as verifier

from disktest import events, runtime_errors, saved_settings

ROOT = Path(__file__).resolve().parents[1]
RC10 = "0.9.0-rc.10"
RC9 = "0.9.0-rc.9"
RC9_COMMIT = "430bb4ce51f4541e8ce15bb9556d540103385b74"
RC9_INSTALLER_SHA = "0aea6b203178498b86513913c7375ab6879a750dad218aaa4043b961b98c5885"
RC9_LAUNCHER_SHA = "1a8ae2b941e90e6ee3c0a15bcc8c76fbebb3943c7328658fea3930b21c7b2d20"
RC9_RUNTIME_SHA = "2b21f4a48d8d2d7328773d2b7bcd5a95f6e985e97ccd4cf8506890b676eb6c83"


class RC10DeliveryTests(unittest.TestCase):
    def test_current_recovery_journey_declines_without_start_then_uses_new_job(self):
        # Exercise the same PTY sequence and evidence reader used after the
        # managed installation. This instance uses the actual checkout CLI.
        with tempfile.TemporaryDirectory() as directory:
            env = dict(os.environ, HOME=directory, XDG_STATE_HOME=str(Path(directory) / "state"),
                       PATH=str(Path(sys.executable).parent) + os.pathsep + os.environ["PATH"])
            result = lifecycle.qualify_installed_jobs(ROOT / "run.py", ROOT, Path(directory), env, self.assertTrue)
        self.assertFalse(result["declined"]["new_job_created"])
        self.assertFalse(result["declined"]["fresh_start_approved"])
        self.assertTrue(result["declined"]["old_job_unchanged"])
        self.assertTrue(result["restarted"]["new_job_created"])
        self.assertNotEqual(result["restarted"]["job_id"], result["interrupted"]["job_id"])

    def test_reviewed_rc10_settings_compatibility_and_restrictions(self):
        for reader in (RC10, "0.9.0", "1.0.0"):
            for producer in (RC9, RC10):
                with self.subTest(reader=reader, producer=producer):
                    self.assertEqual(saved_settings.recovery_settings_semantics(producer, reader), "settings-rc3")
        for versions in (saved_settings.RECOVERY_SELECTION_EXTENSION_VERSIONS, saved_settings.REPEAT_POLICY_VERSIONS):
            self.assertIn(RC10, versions)

    def test_older_and_unreviewed_readers_cannot_accept_future_records(self):
        for producer, reader in ((RC10, RC9), ("0.9.0-rc.11", RC10), ("0.9.0", RC10), (RC10, "0.9.1")):
            with self.subTest(producer=producer, reader=reader), self.assertRaises(runtime_errors.CheckError):
                saved_settings.recovery_settings_semantics(producer, reader)
        self.assertEqual(events.resolve_log_level(RC10, "run"), ("none", "release default"))
        self.assertEqual(events.resolve_log_level(RC10, "run", saved_level="debug"), ("debug", "saved preference"))

    def test_rc10_performance_comparison_is_pinned_to_rc9(self):
        self.assertEqual(lanes.baseline_reference(RC10), "v" + RC9)
        self.assertEqual(lanes.baseline_commit(RC10), RC9_COMMIT)
        self.assertEqual(profile_release083.REFERENCE_BASELINES[RC9], (RC9_COMMIT, RC9_LAUNCHER_SHA, RC9_RUNTIME_SHA))

    def test_rc10_uses_explicit_previous_lifecycle_option(self):
        original = subprocess.run([sys.executable, "-I", "-S", "-B",
            str(ROOT / "tools/qualify_managed_lifecycle_rc5.py"), "--help"], capture_output=True, text=True, timeout=15)
        self.assertEqual(original.returncode, 0)
        self.assertIn("--rc8-source", original.stdout)
        self.assertIn("--rc9-source", original.stdout)

    def test_rc10_cannot_qualify_with_only_rc4_lifecycle_evidence(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "tools").mkdir()
            installer = root / "install.py"
            harness = root / "tools/qualify_managed_lifecycle_rc5.py"
            installer.write_bytes(b"fixture installer\n")
            harness.write_bytes(b"fixture harness\n")
            package = {"sha256": "b" * 64}
            commit = "a" * 40
            report = {"schema": 1, "status": "passed", "scope": "system", "effective_uid": 0,
                      "version": RC10, "commit": commit, "physical_target_operations": 0,
                      "actual_system_default_prefix_touched": False, "count": 52,
                      "checks": ["fixture %d" % n for n in range(52)],
                      "current_archive_sha256": package["sha256"],
                      "installer_sha256": hashlib.sha256(installer.read_bytes()).hexdigest(),
                      "harness_sha256": hashlib.sha256(harness.read_bytes()).hexdigest(),
                      "transitions": [{"action": action, "version": version} for action, version in (
                          ("historical-install", "0.9.0-rc.4"), ("upgrade", RC10), ("rollback", "0.9.0-rc.4"),
                          ("selected-downgrade", "0.9.0-rc.4"), ("uninstall", None))],
                      "entry_guards": [{"status": status} for status in (0, 125, 125, 0)]}
            with self.assertRaisesRegex(assemble_validation.ReceiptError, "previous-version"):
                assemble_validation.validate_managed_lifecycle(report, root, RC10, commit, package)
            report["workshop_transition"] = {"from": RC9, "to": RC10,
                "upgrade_transaction": "synthetic-upgrade", "cleanup_transaction": "synthetic-cleanup",
                "historical_installer_sha256": RC9_INSTALLER_SHA,
                "doctor_verified": True, "rollback_verified": True, "reupgrade_verified": True,
                "cleanup_verified": True, "uninstall_idempotent": True, "reinstall_verified": True}
            for change in ({"from": "0.9.0-rc.8"}, {"reinstall_verified": False}):
                broken = copy.deepcopy(report)
                broken["workshop_transition"].update(change)
                with self.subTest(change=change), self.assertRaises(assemble_validation.ReceiptError):
                    assemble_validation.validate_managed_lifecycle(broken, root, RC10, commit, package)
            # Independent expected source and maintenance checks. Synthetic
            # bytes avoid requiring a Git working directory in package tests.
            fixture_old_installer = b"immutable fixture installer"
            report["workshop_transition"]["historical_installer_sha256"] = hashlib.sha256(fixture_old_installer).hexdigest()
            with mock.patch.object(assemble_validation, "git", side_effect=lambda _root, command, *_args:
                                   RC9_COMMIT.encode() if command == "rev-parse" else fixture_old_installer):
                with self.assertRaisesRegex(assemble_validation.ReceiptError, "complete immutable RC9 runtime"):
                    assemble_validation.validate_managed_lifecycle(report, root, RC10, commit, package)
                report["workshop_transition"]["historical_runtime_tree_sha256"] = RC9_RUNTIME_SHA
                with self.assertRaisesRegex(assemble_validation.ReceiptError, "maintenance"):
                    assemble_validation.validate_managed_lifecycle(report, root, RC10, commit, package)
                report["workshop_transition"]["maintenance"] = {
                    "explicit_reinstall_verified": True, "missing_entry_repair_verified": True,
                    "owned_reset_verified": True, "target_free_doctor_verified": True,
                    "unrelated_operator_bytes_preserved": True}
                # A plan-only/maintenance-only package journey cannot attest
                # that an installed procedure completes or safely restarts.
                with self.assertRaisesRegex(assemble_validation.ReceiptError, "installed job journey"):
                    assemble_validation.validate_managed_lifecycle(report, root, RC10, commit, package)
                # Synthetic receipt checks only; actual installed CLI evidence
                # is independently obtained by the delivered lifecycle harness.
                runtime = "c" * 64
                def fixture_job(scenario, exit_code, capacity, identity):
                    return {"scenario": scenario, "exit": exit_code, "disposition": "pass" if not exit_code else "interrupted",
                            "target_capacity_bytes": capacity, "job_id": identity * 32, "target_epoch": identity * 24,
                            "runtime_tree_sha256": runtime, "read_intervals": [[0, capacity]] if not exit_code else [],
                            "first_stage": "baseline", "partial_io_unknown": bool(exit_code), "all_commands_settled": True,
                            "target_accessed_by_inspection": False, "operation_authorization": False, "accepted_runtime_coverage": False,
                            "records_verified": 123, **{key: "d" * 64 for key in
                                ("job_sha256", "transcript_sha256", "private_debug_sha256", "inspection_sha256")}}
                good = {"simulation_only": True, "optional_destinations_uncreated": True,
                        "recovered": fixture_job("read-resume", 0, 18*1024**3+512, "1"),
                        "interrupted": fixture_job("cancel", 130, 2*1024**3+512, "2"),
                        "restarted": dict(fixture_job("cancel", 130, 2*1024**3+512, "3"), settings_adopted=True,
                                          fresh_start_approved=True, new_job_created=True, old_job_unchanged=True),
                        "declined": {"exit":130, "settings_adopted":True, "fresh_start_approved":False,
                                     "new_job_created":False, "old_job_unchanged":True,
                                     "transcript_sha256":"e"*64, "private_debug_sha256":"f"*64}}
                report["workshop_transition"]["installed_job_journey"] = good
                with mock.patch.object(assemble_validation, "runtime_binding", return_value={"runtime_tree_sha256": runtime}):
                    assemble_validation.validate_managed_lifecycle(report, root, RC10, commit, package)
                    for part, change in (("recovered", {"read_intervals": [[0, 512]]}),
                                         ("interrupted", {"accepted_runtime_coverage": True}),
                                         ("restarted", {"job_id": good["interrupted"]["job_id"]}),
                                         ("declined", {"new_job_created": True}),
                                         ("restarted", {"fresh_start_approved": False}),
                                         ("recovered", {"runtime_tree_sha256": "0"*64})):
                        invalid = copy.deepcopy(report)
                        invalid["workshop_transition"]["installed_job_journey"][part].update(change)
                        with self.subTest(part=part, change=change), self.assertRaisesRegex(assemble_validation.ReceiptError, "installed job journey"):
                            assemble_validation.validate_managed_lifecycle(invalid, root, RC10, commit, package)
                broken = copy.deepcopy(report)
                broken["workshop_transition"]["maintenance"]["target_free_doctor_verified"] = False
                with self.assertRaisesRegex(assemble_validation.ReceiptError, "maintenance"):
                    assemble_validation.validate_managed_lifecycle(broken, root, RC10, commit, package)


    def test_rc10_progress_screen_binds_health_only_to_final_observation(self):
        # The hosted S58 running frame has only provisional native I/O. The
        # completed HDD report, not that frame, actually owns health counters.
        mapping = json.loads((ROOT / "docs/0.9.0/rc10/screen-evidence.json").read_text(encoding="utf-8"))
        screen = next(row for row in mapping["screens"] if row["screen_id"] == "S58")
        tokens = {item["frame"]: item["tokens"] for item in screen["evidence"]}
        running = tokens["native-dd-80x40-running.png"]
        self.assertNotIn("Unchanged at zero", running)
        self.assertIn("reported; result pending", running)
        self.assertIn("ETA unknown", running)
        final = tokens["hdd-80x50-conclusion.png"]
        self.assertIn("Health: before → after", final)
        self.assertIn("Unchanged at zero", final)
        self.assertIn("not accepted coverage", tokens["native-dd-80x40-paused.png"])

    def test_rc10_screen_map_does_not_fall_back_to_rc8(self):
        with tempfile.TemporaryDirectory() as temporary, \
                mock.patch.object(screen_checker, "runtime_declarations", return_value={"VERSION": RC10}):
            root = Path(temporary)
            (root / screen_checker.REGISTER).parent.mkdir(parents=True)
            (root / screen_checker.REGISTER).write_text("screen_id\nS01\n", encoding="utf-8")
            with self.assertRaises(FileNotFoundError) as missing:
                screen_checker.verify(root, require_complete=True, text_evidence=root / "capture")
            self.assertIn("rc10/", Path(missing.exception.filename).as_posix())

    def test_rc10_checks_preserved_candidate_before_even_creating_download_destination(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            client = mock.Mock()
            with mock.patch.object(verifier, "clean_snapshot"), \
                    mock.patch.object(verifier, "runtime_declarations", return_value={"VERSION": RC10}), \
                    mock.patch.object(verifier, "check_metadata", return_value=[]), \
                    mock.patch.object(verifier, "tag_commit", return_value=RC9_COMMIT), \
                    mock.patch.object(verifier, "verify_candidate_baseline", return_value={"unchanged": True}) as prior:
                with self.assertRaisesRegex(verifier.PublicationError, "new empty download destination"):
                    verifier.verify_publication(root, "owner/repo", RC9_COMMIT, root, client=client)
            self.assertEqual([call.args[-1] for call in prior.call_args_list], [
                "docs/0.9.0/rc8/receipts/rc7-public-baseline.json", "docs/0.9.0/rc9/receipts/rc8-public-baseline.json",
                "docs/0.9.0/rc10/receipts/rc9-public-baseline.json"])

    def test_rc10_routes_include_precise_correction_and_actual_current_maintenance_and_history(self):
        expected = {"rc10-correction-witness", "managed-rc10-reinstall-preview", "managed-rc10-reinstall",
                    "managed-rc10-repair-preview", "managed-rc10-repair", "managed-rc10-reset-preview",
                    "managed-rc10-reset", "managed-rc10-job-cancel", "managed-rc10-job-inspect"}
        current = route_verifier.route_rules(RC10)
        previous = route_verifier.route_rules(RC9)
        self.assertTrue(expected <= set(current), sorted(expected - set(current)))
        self.assertFalse(expected & set(previous))
        self.assertTrue(any("Authorized zero-write range" in token for token in current["rc10-correction-witness"][3]))
        self.assertTrue(any("no permission or runtime credit" in token for token in current["managed-rc10-job-inspect"][3]))
        self.assertEqual(current["managed-rc10-job-cancel"][1], 130)

    def test_rc10_route_requires_schema4_and_rejects_stale_templates(self):
        values = dict(read_depth=8, operator_log_dir="", internal_debug_dir="",
                      recovery_state_dir="", qualification_report_dir="")
        current = json.dumps({"schema_version": 4, "preferences": values}, indent=2) + "\n"
        self.assertEqual(route_verifier.verify_observation("config-template", 0, current.encode(), b"", version=RC10), current.encode())
        old = current.replace("schema_version\": 4", "schema_version\": 3")
        with self.assertRaises(ValueError):
            route_verifier.verify_observation("config-template", 0, old.encode(), b"", version=RC10)
        self.assertEqual(route_verifier.verify_observation("config-template", 0, old.encode(), b"", version=RC9), old.encode())

    def test_actual_rc10_publication_refuses_mutation_when_prior_metadata_differs(self):
        client = mock.Mock()
        local = {"product": "disktest", "version": RC10, "tag": "v" + RC10,
                 "commit": "a" * 40, "root": str(ROOT), "prerelease": True, "make_latest": False, "files": {}}
        with mock.patch.object(publish_release, "check_readiness", return_value={"required": True}), \
                mock.patch.object(publish_release, "verify_release_access"), \
                mock.patch.object(publish_release, "current_branch"), \
                mock.patch.object(publish_release, "latest_release"), \
                mock.patch.object(publish_release, "unchanged_local"), \
                mock.patch.object(publish_release, "remote_release", return_value={"state":"published", "missing_assets":[]}), \
                mock.patch.object(verifier, "preserved_candidates", side_effect=publish_release.PublicationError("Earlier candidate changed")) as prior:
            with self.assertRaisesRegex(publish_release.PublicationError, "Earlier candidate changed"):
                publish_release.publish_preflighted("owner/repo", local, "release/disktest-" + RC10, True, client)
            prior.assert_called_once_with(client, "owner/repo", Path(local["root"]), RC10)
            client.command.assert_not_called()

    def test_unreviewed_future_candidate_cannot_inherit_rc7_predecessor(self):
        for operation in (lanes.workshop_predecessor, lanes.baseline_reference, lanes.baseline_commit):
            with self.subTest(operation=operation.__name__), self.assertRaisesRegex(ValueError, "reviewed previous"):
                operation("0.9.0-rc.14")

    def test_two_digit_package_format_and_lane_matrix(self):
        self.assertEqual(delivery_formats.format_schema(RC10), 2)
        self.assertEqual(delivery_formats.payload_names(RC10), {
            "installable": "DiskTest-0.9.0-rc.10-python.zip", "pyz": "DiskTest-0.9.0-rc.10.pyz",
            "wheel": "disktest-0.9.0rc10-py3-none-any.whl", "source_archive": "disktest-0.9.0rc10.tar.zst"})
        self.assertEqual(len(lanes.python_matrix(RC10)["include"]), 9)
        self.assertEqual(len(lanes.linux_images(RC10)), 12)
