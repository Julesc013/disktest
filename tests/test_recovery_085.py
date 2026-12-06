"""Recorded settings recovery, using synthetic targets and disposable host files."""
import copy
import errno
import hashlib
import io
import json
import os
from pathlib import Path
import stat
import tempfile
import unittest
from unittest import mock

import argparse
import dataclasses
from disktest_core import command_runner
from disktest_core import constants
from disktest_core import execution_flow
from disktest_core import log_backing
from disktest_core import models
from disktest_core import journal as journal_store
from disktest_core import process_supervision
from disktest_core import recovery_control
from disktest_core import result_model
from disktest_core import runtime_errors
from disktest_core import saved_settings
from disktest_core import settings
from disktest_core import simulation
from disktest_core import terminal_ui
from disktest_core import version as version_module



def encode_record(record):
    canonical = json.dumps(record, sort_keys=True, separators=(",", ":"),
                           ensure_ascii=True, allow_nan=False).encode("ascii")
    return json.dumps({"record": record, "sha256": hashlib.sha256(canonical).hexdigest()},
                      sort_keys=True, ensure_ascii=True).encode("ascii")


class Recovery085(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="disktest-recovery-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.log = journal_store.EvidenceLog(isolated=False)
        self.ui = terminal_ui.UI("never", io.StringIO(), log=self.log)
        self.runner = simulation.SimRunner("sata-hdd", self.ui)
        self.probe = simulation.SimProbe(self.runner, self.ui)
        self.device = self.probe.discover(self.runner.device.path, verbose=False)
        self.config = models.Config(simulate="sata-hdd", device=self.device.path,
                                audited=True, job_check="yes", allow_destructive=True)
        self.log.open(self.root / "evidence.log.txt", lambda fd, info: stat.S_ISDIR(info.st_mode))
        self.addCleanup(self.close_log)
        self.journal = saved_settings.RecoveryJournal(self.log, self.runner, self.device, self.config, now=100)
        self.assertTrue(self.journal.checkpoint(stage="baseline", now=110))
        self.path = Path(self.journal.path)
        self.record = saved_settings.parse_recovery_record(self.path.read_bytes(), self.device, now=110)

    def close_log(self):
        try:
            self.log.close()
        except (runtime_errors.CheckError, OSError):
            pass

    def save_record(self, record, name="other.recovery.json"):
        path = self.root / name
        path.write_bytes(encode_record(record))
        path.chmod(0o600)
        return path

    def test_snapshot_records_context_but_no_old_authority_or_coverage(self):
        outcome = result_model.Outcome(verdict="HOLD INCOMPLETE — INTERRUPTED", disposition="interrupted",
            completed=["baseline"], full_written_bytes=self.device.size,
            mutation_attempted=True, partial_io_unknown=True,
            stage_results=[{"key": "baseline", "title": "ignored display title",
                            "status": "COMPLETE", "elapsed": 2.5}])
        self.assertTrue(self.journal.checkpoint("interrupted", "zero", outcome, "Stopped by operator", now=120))
        record = saved_settings.parse_recovery_record(self.path.read_bytes(), self.device, now=121)
        self.assertEqual(record["stages"], [{"key": "baseline", "status": "COMPLETE", "elapsed": 2.5}])
        self.assertTrue(record["summary"]["partial_io_unknown"])
        self.assertEqual(record["stage"], "zero")
        self.assertEqual(record["log"]["name"], "evidence.log.txt")
        self.assertNotIn("completed", record)
        self.assertNotIn("coverage", record)
        self.assertNotIn("allow_destructive", record["settings"]["values"])
        self.assertEqual(stat.S_IMODE(self.path.stat().st_mode), 0o600)
        self.assertEqual(self.path.stat().st_nlink, 1)
        self.assertTrue(Path(self.log.path).exists())

    def test_restore_is_new_configuration_and_cannot_inherit_approval(self):
        previous = copy.deepcopy(self.record)
        previous["settings"]["values"].update(self_test="long", sample_bytes=512 * constants.MIB,
                                               step=True, full_read_required=True)
        previous["settings"]["step_overrides"] = {"long": "on"}
        previous["settings"]["step_parameters"] = {"read": {"read_depth": 4}}
        original = dataclasses.replace(self.config, yes=True, hotplug_confirmed=True,
            slot="old-slot", remove="scsi", approved_plan_digest="old",
            exceptions=[{"confirmation": "old"}], _exception_activation={"pid": 1},
            command_backends={"old": "route"}, tool_features={"old": True},
            tool_snapshot={"old": True})
        restored = saved_settings.restore_recovery_settings(original, self.device, previous)
        self.assertIsNot(restored, original)
        self.assertEqual(restored.self_test, "long")
        self.assertEqual(restored.sample_bytes, 512 * constants.MIB)
        self.assertTrue(restored.step)
        self.assertTrue(restored.full_read_required)
        self.assertFalse(restored.yes or restored.audited or restored.allow_destructive)
        self.assertEqual(restored.job_check, "unknown")
        self.assertEqual(restored.approved_plan_digest, "")
        self.assertEqual(restored.exceptions, [])
        self.assertEqual(restored._exception_activation, {})
        self.assertEqual(restored.command_backends, {})
        self.assertEqual(restored.tool_features, {})
        self.assertIsNone(restored.tool_snapshot)
        self.assertEqual((restored.remove, restored.hotplug_confirmed, restored.slot), ("none", False, ""))
        self.assertEqual(restored.device, original.device)
        self.assertTrue(original.yes)
        fresh = execution_flow.Execution(self.device, restored, self.runner, self.probe, self.ui)
        self.assertEqual(fresh.outcome.completed, [])
        self.assertEqual(fresh.outcome.coverage, {})
        self.assertEqual(fresh.outcome.full_written_bytes, 0)
        self.assertIn("zero", [step.key for step in fresh.plan])

    def test_current_policy_and_additional_requirements_are_preserved(self):
        required = dataclasses.replace(self.config, full_read_required=True, full_compare=True,
                                         full_write_required="yes")
        restored = saved_settings.restore_recovery_settings(required, self.device, self.record)
        self.assertTrue(restored.full_read_required and restored.full_compare)
        self.assertEqual(restored.full_write_required, "yes")
        mismatched = dataclasses.replace(self.config, policy_digest="a" * 64)
        with self.assertRaisesRegex(runtime_errors.CheckError, "policy differs"):
            saved_settings.restore_recovery_settings(mismatched, self.device, self.record)
        self.assertTrue(self.config.audited)

    def test_invalid_or_authority_settings_are_rejected_transactionally(self):
        changes = (
            lambda r: r["settings"]["values"].update(allow_destructive=True),
            lambda r: r["settings"]["values"].update(sample_bytes=True),
            lambda r: r["settings"]["values"].update(read_engine="psync", read_depth=4),
            lambda r: r["settings"]["step_overrides"].update(baseline="off"),
            lambda r: r["settings"]["step_overrides"].update(remove="on"),
            lambda r: r["settings"]["step_parameters"].update(read={"argv": "arbitrary"}),
        )
        for change in changes:
            record = copy.deepcopy(self.record)
            change(record)
            with self.subTest(change=change), self.assertRaises((runtime_errors.CheckError, argparse.ArgumentTypeError)):
                saved_settings.restore_recovery_settings(self.config, self.device, record)
        self.assertTrue(self.config.audited)
        self.assertEqual(self.config.step_overrides, {})

    def test_identity_rejects_drive_geometry_protection_and_security_changes(self):
        for field, value in (("serial", "OTHER"), ("model", "OTHER"), ("wwn", "OTHER"),
                             ("firmware", "OTHER"), ("nsid", 5), ("size", self.device.size + 512),
                             ("logical", 4096), ("physical", 8192)):
            changed = copy.deepcopy(self.device)
            setattr(changed, field, value)
            with self.subTest(field=field), self.assertRaises(runtime_errors.IdentityConflict):
                saved_settings.parse_recovery_record(self.path.read_bytes(), changed, now=120)
        for field, value in (("protection", {"type": 1}), ("security", {"locked": True})):
            changed = copy.deepcopy(self.device)
            setattr(changed, field, value)
            with self.subTest(field=field), self.assertRaises(runtime_errors.IdentityConflict):
                saved_settings.parse_recovery_record(self.path.read_bytes(), changed, now=120)
        changed = copy.deepcopy(self.device)
        changed.path, changed.major_minor, changed.diskseq = "/dev/sdy", "8:224", "new-instance"
        self.assertEqual(saved_settings.parse_recovery_record(self.path.read_bytes(), changed, now=120)["identity"],
                         self.record["identity"])

    def test_strict_json_checksum_bounds_types_and_future_times(self):
        raw = self.path.read_bytes()
        variants = [b'{"record":{},"record":{},"sha256":""}', raw[:-2],
                    b"x" * (saved_settings.RECOVERY_MAX_BYTES + 1)]
        for raw_input in variants:
            with self.subTest(raw=raw_input[:50]), self.assertRaises(runtime_errors.CheckError):
                saved_settings.parse_recovery_record(raw_input, self.device, now=120)
        changes = (
            lambda r: r.update(updated_unix=121),
            lambda r: r.update(started_unix=True),
            lambda r: r.update(schema_version=True),
            lambda r: r.update(coverage={"write": [[0, self.device.size]]}),
            lambda r: r.update(stage=["zero"]),
            lambda r: r["identity"].update(nsid=False),
            lambda r: r["log"].update(name="../other.log"),
        )
        for change in changes:
            record = copy.deepcopy(self.record)
            change(record)
            with self.subTest(change=change), self.assertRaises(runtime_errors.CheckError):
                saved_settings.parse_recovery_record(encode_record(record), self.device, now=120)

    def test_known_085_settings_migrate_without_retry_or_authority_reinterpretation(self):
        record = copy.deepcopy(self.record)
        record["program_version"] = "0.8.5"
        record["settings"]["values"].pop("input_mode", None)
        before = copy.deepcopy(record)
        for retries in (0, 2, 5):
            for mode in ("auto", "ask", "stop"):
                record["settings"]["values"].update(retries=retries, recovery=mode)
                with self.subTest(retries=retries, mode=mode), mock.patch.object(version_module, "VERSION", "0.9.0-rc.1"):
                    parsed = saved_settings.parse_recovery_record(encode_record(record), self.device, now=120)
                    restored = saved_settings.restore_recovery_settings(self.config, self.device, parsed)
                    self.assertEqual((restored.retries, restored.recovery), (retries, mode))
                    self.assertFalse(restored.allow_destructive)
                    self.assertFalse(restored.yes)
                    self.assertEqual(restored.approved_plan_digest, "")
                    self.assertEqual(restored.exceptions, [])
                    if "input_mode" in settings.SETTING_BY_NAME:
                        self.assertEqual(restored.input_mode, "auto")
                    controller = recovery_control.RecoveryController(restored, self.runner)
                    self.assertEqual(controller.shared_limit, min(16, 8 * retries))
                    self.assertEqual(controller.used, 0)
        self.assertEqual(record["program_version"], before["program_version"])
        self.assertNotIn("input_mode", record["settings"]["values"])

    def test_startup_preferences_are_not_recovery_selections(self):
        original = dataclasses.replace(self.config, inventory_mode="none", inventory_timeout=7.0)
        retained = saved_settings.recovery_settings(original)
        self.assertEqual(set(retained["values"]), saved_settings.RECOVERY_RC_SETTINGS |
                         frozenset(saved_settings.RECOVERY_BOOLEAN_SETTINGS))
        self.assertNotIn("inventory_mode", retained["values"])
        self.assertNotIn("inventory_timeout", retained["values"])
        for version in ("0.9.0-rc.3", "0.9.0-rc.4", "0.9.0-rc.5"):
            record = copy.deepcopy(self.record)
            record["program_version"] = version
            parsed = saved_settings.parse_recovery_record(encode_record(record), self.device, now=120)
            restored = saved_settings.restore_recovery_settings(original, self.device, parsed)
            self.assertEqual((restored.inventory_mode, restored.inventory_timeout), ("none", 7.0))
            record["settings"]["values"]["inventory_mode"] = "stock"
            with self.assertRaisesRegex(runtime_errors.CheckError, "missing, unknown or authority"):
                saved_settings.parse_recovery_record(encode_record(record), self.device, now=120)

    def test_unreviewed_old_future_and_candidate_versions_are_rejected(self):
        for version in ("0.8.4", "0.8.5-custom", "0.9.0-rc.999", "0.10.0", "999.0.0"):
            record = copy.deepcopy(self.record)
            record["program_version"] = version
            with self.subTest(version=version), self.assertRaisesRegex(runtime_errors.CheckError, "not supported.*select settings afresh"):
                saved_settings.parse_recovery_record(encode_record(record), self.device, now=120)

    def test_legacy_migration_rejects_missing_or_added_fields(self):
        for change in (lambda v: v.pop("retries"), lambda v: v.update(input_mode="line"),
                       lambda v: v.update(allow_destructive=True)):
            record = copy.deepcopy(self.record)
            record["program_version"] = "0.8.5"
            record["settings"]["values"].pop("input_mode", None)
            change(record["settings"]["values"])
            with self.subTest(change=change), mock.patch.object(version_module, "VERSION", "0.9.0-rc.1"), self.assertRaises(runtime_errors.CheckError):
                saved_settings.parse_recovery_record(encode_record(record), self.device, now=120)

    def test_auto_discovery_is_recent_matching_unfinished_and_explicit_can_be_old(self):
        other = copy.deepcopy(self.record)
        other["identity"]["serial"] = "DIFFERENT"
        self.save_record(other, "different.recovery.json")
        finished = copy.deepcopy(self.record)
        finished["status"], finished["stage"] = "finished", ""
        self.save_record(finished, "finished.recovery.json")
        result = saved_settings.discover_recovery_records(self.root, self.device, self.runner, now=120)
        self.assertEqual([item["path"] for item in result["records"]], [str(self.path)])
        self.assertEqual(result["records"][0]["age_seconds"], 10)
        result = saved_settings.discover_recovery_records(self.root, self.device, self.runner,
                                              now=110 + saved_settings.RECOVERY_RECENT_SECONDS + 1)
        self.assertEqual(result["records"], [])
        result = saved_settings.discover_recovery_records(self.root, self.device, self.runner,
            explicit_path=str(self.path), now=110 + saved_settings.RECOVERY_RECENT_SECONDS + 1)
        self.assertEqual(result["records"][0]["record"]["run_id"], self.record["run_id"])
        with self.assertRaises(runtime_errors.CheckError):
            saved_settings.discover_recovery_records(self.root, self.device, self.runner,
                                        explicit_path=str(self.root / "different.recovery.json"), now=120)

    def test_discovery_does_not_follow_directory_or_file_links(self):
        linked_dir = self.root / "linked"
        linked_dir.symlink_to(self.root, target_is_directory=True)
        with self.assertRaises(runtime_errors.CheckError):
            saved_settings.discover_recovery_records(linked_dir, self.device, self.runner, now=120)
        link = self.root / "linked.recovery.json"
        link.symlink_to(self.path)
        with self.assertRaises(runtime_errors.CheckError):
            saved_settings.discover_recovery_records(self.root, self.device, self.runner, explicit_path=str(link), now=120)
        hard = self.root / "hard.recovery.json"
        os.link(self.path, hard)
        with self.assertRaises(runtime_errors.CheckError):
            saved_settings.discover_recovery_records(self.root, self.device, self.runner, explicit_path=str(hard), now=120)

    def test_unsafe_permissions_and_changed_file_are_rejected(self):
        self.path.chmod(0o644)
        with self.assertRaises(runtime_errors.CheckError):
            saved_settings.discover_recovery_records(self.root, self.device, self.runner, explicit_path=str(self.path), now=120)
        self.path.chmod(0o600)
        read = os.read
        changed = [False]
        def changing(fd, count):
            value = read(fd, count)
            if not changed[0]:
                changed[0] = True
                with self.path.open("ab") as stream:
                    stream.write(b" ")
            return value
        with mock.patch.object(os, "read", side_effect=changing), self.assertRaises(runtime_errors.CheckError):
            saved_settings.discover_recovery_records(self.root, self.device, self.runner, explicit_path=str(self.path), now=120)

    def test_bounded_discovery_reports_truncation(self):
        with mock.patch.object(saved_settings, "RECOVERY_MAX_ENTRIES", 0):
            result = saved_settings.discover_recovery_records(self.root, self.device, self.runner, now=120)
        self.assertTrue(result["truncated"])
        self.assertEqual(result["records"], [])

    def test_atomic_replacement_preserves_primary_log_and_removes_temp_files(self):
        primary = Path(self.log.path)
        before, observed = primary.read_bytes(), primary.stat()
        old_inode = self.path.stat().st_ino
        self.assertTrue(self.journal.checkpoint("interrupted", "zero", message="operator stopped", now=120))
        self.assertNotEqual(self.path.stat().st_ino, old_inode)
        current = primary.stat()
        self.assertEqual((current.st_dev, current.st_ino), (observed.st_dev, observed.st_ino))
        after = primary.read_bytes()
        self.assertTrue(after.startswith(before))
        appended = [json.loads(row) for row in after[len(before):].splitlines()]
        self.assertEqual([row["kind"] for row in appended], ["internal_io.start", "internal_io.terminal"])
        started, ended = appended
        self.assertEqual(started["payload"]["label"], "Saving recovery information")
        self.assertEqual(ended["payload"]["label"], started["payload"]["label"])
        self.assertEqual(started["payload"]["activity_id"], ended["payload"]["activity_id"])
        self.assertEqual(ended["sequence"], started["sequence"] + 1)
        self.assertEqual(ended["payload"]["status"], "completed")
        self.assertEqual(list(self.root.glob("*.tmp")), [])
        record = saved_settings.parse_recovery_record(self.path.read_bytes(), self.device, now=120)
        self.assertEqual(record["status"], "interrupted")
        # The new events describe writing the snapshot; they must not be
        # claimed as synchronized before the snapshot itself is constructed.
        self.assertEqual(record["log"]["bytes_synced"], len(before))
        self.assertEqual(self.log.last_synchronized_sequence, started["sequence"] - 1)

    def test_auxiliary_write_failure_keeps_previous_snapshot_without_disk_failure(self):
        before = self.path.read_bytes()
        with mock.patch.object(os, "replace", side_effect=OSError(errno.ENOSPC, "injected state filesystem full")):
            self.assertFalse(self.journal.checkpoint(stage="zero", now=120))
        self.assertEqual(self.path.read_bytes(), before)
        self.assertFalse(self.journal.enabled)
        self.assertIn("injected state filesystem full", self.journal.failure_reason)
        self.assertFalse(self.log.failed or self.ui.log_failed or self.ui.output_failed)
        self.log.write("Primary evidence remains writable.\n")
        self.assertFalse(self.journal.checkpoint(stage="zero", now=130))
        self.assertEqual(list(self.root.glob("*.tmp")), [])

    def test_existing_symlink_hardlink_or_unrelated_first_name_is_never_overwritten(self):
        victim = self.root / "unrelated.txt"
        victim.write_text("preserve this file")
        victim.chmod(0o600)
        self.path.unlink()
        self.path.symlink_to(victim)
        self.assertFalse(self.journal.checkpoint(now=120))
        self.assertEqual(victim.read_text(), "preserve this file")
        self.assertTrue(self.path.is_symlink())
        self.path.unlink()
        next_journal = saved_settings.RecoveryJournal(self.log, self.runner, self.device, self.config, now=100)
        os.link(victim, next_journal.path)
        self.assertFalse(next_journal.checkpoint(now=120))
        self.assertEqual(victim.read_text(), "preserve this file")
        self.assertEqual(Path(next_journal.path).stat().st_ino, victim.stat().st_ino)

    def test_existing_primary_log_and_supervisor_failures_propagate(self):
        with mock.patch.object(self.runner, "local_io", side_effect=runtime_errors.CheckError("supervisor failure")):
            with self.assertRaisesRegex(runtime_errors.CheckError, "supervisor failure"):
                self.journal.checkpoint(now=120)
        self.assertTrue(self.journal.enabled)
        self.runner.blocked_reason = "unconfirmed owned worker"
        with self.assertRaisesRegex(runtime_errors.CheckError, "supervision"):
            self.journal.checkpoint(now=120)
        with self.assertRaisesRegex(runtime_errors.CheckError, "supervision"):
            saved_settings.discover_recovery_records(self.root, self.device, self.runner, now=120)
        self.runner.blocked_reason = ""
        with open(self.log.path, "a") as stream:
            stream.write("external change")
        with self.assertRaises(runtime_errors.CheckError):
            self.journal.checkpoint(now=120)
        self.assertTrue(self.ui.log_failed)

    def test_no_log_creates_no_sidecar_and_unknown_geometry_disables_only_recovery(self):
        inactive = journal_store.EvidenceLog(isolated=False)
        inactive.discard()
        before = set(self.root.iterdir())
        journal = saved_settings.RecoveryJournal(inactive, self.runner, self.device, self.config, now=100)
        self.assertFalse(journal.checkpoint(now=110))
        self.assertFalse(journal.enabled)
        self.assertIn("logging is off", journal.failure_reason)
        self.assertEqual(set(self.root.iterdir()), before)
        unknown = copy.deepcopy(self.device)
        unknown.size = 0
        journal = saved_settings.RecoveryJournal(self.log, self.runner, unknown, self.config, now=100)
        self.assertFalse(journal.enabled)
        self.assertFalse(journal.checkpoint(now=110))
        self.assertFalse(self.ui.output_failed)

    def test_native_supervised_sidecar_uses_only_disposable_regular_files(self):
        runner = command_runner.Runner(self.ui)
        journal = saved_settings.RecoveryJournal(self.log, runner, self.device, self.config, now=100)
        with mock.patch.object(log_backing, "log_directory_guard", return_value={"fstype": "test-host", "volatile": False}):
            self.assertTrue(journal.checkpoint(stage="baseline", now=110))
            result = saved_settings.discover_recovery_records(self.root, self.device, runner,
                                                   explicit_path=journal.path, now=120)
        self.assertEqual(result["records"][0]["record"]["stage"], "baseline")
        self.assertEqual(Path(journal.path).stat().st_nlink, 1)

    def test_isolated_log_writer_and_sidecar_worker_keep_independent_descriptors(self):
        log = journal_store.EvidenceLog()
        ui = terminal_ui.UI("never", io.StringIO(), log=log)
        runner = command_runner.Runner(ui)
        try:
            log.open(self.root / "isolated.log.txt", lambda fd, info: stat.S_ISDIR(info.st_mode))
            writer = log._worker_pid
            self.assertIsNotNone(writer)
            journal = saved_settings.RecoveryJournal(log, runner, self.device, self.config, now=100)
            with mock.patch.object(log_backing, "log_directory_guard", return_value={"fstype": "test-host", "volatile": False}):
                self.assertTrue(journal.checkpoint(stage="baseline", now=110))
                log.write("Evidence after recovery snapshot.\n")
                self.assertTrue(journal.checkpoint("interrupted", "zero", now=120))
                record = saved_settings.discover_recovery_records(self.root, self.device, runner,
                    explicit_path=journal.path, now=121)["records"][0]["record"]
            self.assertEqual(log._worker_pid, writer)
            self.assertEqual(record["stage"], "zero")
            self.assertIn(b"Evidence after recovery snapshot.", Path(log.path).read_bytes())
            self.assertTrue(log.close())
            with self.assertRaises(ProcessLookupError):
                os.kill(writer, 0)
        finally:
            log.close()


if __name__ == "__main__":
    unittest.main()
