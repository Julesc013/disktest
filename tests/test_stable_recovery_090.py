"""Stable-version settings compatibility; synthetic targets and temporary logs.

Patching the version exercises the real journal producer/parser/restore path.
It does not qualify a stable package or run any physical storage command.
"""
import copy
import dataclasses
from pathlib import Path
import stat
import tempfile
import unittest
from unittest import mock

from disktest import constants, events, execution_flow, journal, models
from disktest import result_model, runtime_errors, saved_settings
from disktest import version as version_module
from support.workflow import environment
from support.saved_record import encode_record


REVIEWED_HISTORY = ("0.8.5", "0.9.0-rc.1", "0.9.0-rc.2", "0.9.0-rc.3",
                    "0.9.0-rc.4", "0.9.0-rc.5", "0.9.0-rc.6", "0.9.0-rc.7", "0.9.0-rc.8", "0.9.0-rc.9", "0.9.0-rc.10", "0.9.0-rc.11", "0.9.0-rc.12", "0.9.0-rc.13", "0.9.0")


class StableRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.device, self.config, self.runner, self.probe, self.ui = environment("sata-hdd")

    def produced_record(self, producer, log_level="debug", **selections):
        config = dataclasses.replace(self.config, self_test="long", input_mode="line",
            sample_bytes=512 * constants.MIB, step=True, log_level=log_level,
            step_overrides={"long": "on", "read": "on", "front": "off"},
            step_parameters={"read": {"read_depth": 4}})
        config = dataclasses.replace(config, **selections)
        history = result_model.Outcome(verdict="HOLD INCOMPLETE — INTERRUPTED",
            disposition="interrupted", completed=["baseline", "zero", "read"],
            full_written_bytes=self.device.size, read_bytes=self.device.size,
            mutation_attempted=True, partial_io_unknown=True,
            stage_results=[{"key": "baseline", "status": "COMPLETE", "elapsed": 2.0}])
        if config.preserve_data:
            history.completed = ["baseline", "read"]
            history.full_written_bytes = 0
            history.mutation_attempted = False
        with tempfile.TemporaryDirectory(prefix="disktest-stable-settings-") as directory, \
                mock.patch.object(version_module, "VERSION", producer):
            log = journal.EvidenceLog(isolated=False)
            previous_log = self.ui.log
            try:
                log.open(Path(directory) / "synthetic.log.txt", lambda _fd, info: stat.S_ISDIR(info.st_mode))
                self.ui.log = log
                writer = saved_settings.RecoveryJournal(log, self.runner, self.device, config, now=100)
                stage = "read" if config.preserve_data else "zero"
                self.assertTrue(writer.checkpoint("interrupted", stage, history, now=110), writer.failure_reason)
                raw = Path(writer.path).read_bytes()
                record = saved_settings.parse_recovery_record(raw, self.device, now=120)
                self.assertEqual(record["program_version"], producer)
                self.assertEqual(record["settings"]["log_semantics_revision"], 2)
                return raw, record
            finally:
                log.close()
                self.ui.log = previous_log

    def assert_selections(self, restored, log_level, input_mode="line"):
        self.assertEqual((restored.self_test, restored.input_mode), ("long", input_mode))
        self.assertEqual(restored.sample_bytes, 512 * constants.MIB)
        self.assertTrue(restored.step)
        self.assertEqual(restored.log_level, log_level)
        self.assertEqual(restored.step_overrides, {"long": "on", "read": "on", "front": "off"})
        self.assertEqual(restored.step_parameters, {"read": {"read_depth": 4}})

    def test_stable_producers_generate_records_their_own_readers_can_restore(self):
        for version in ("0.9.0", "1.0.0"):
            for level in ("none", "debug", "verbose"):
                with self.subTest(version=version, level=level), mock.patch.object(version_module, "VERSION", version):
                    raw, _record = self.produced_record(version, level)
                    parsed = saved_settings.parse_recovery_record(raw, self.device, now=120)
                    restored = saved_settings.restore_recovery_settings(self.config, self.device, parsed)
                    self.assert_selections(restored, level)
                    self.assertFalse(restored.allow_destructive or restored.audited or restored.yes)

    def test_stable_readers_accept_only_reviewed_history_with_existing_migrations(self):
        _raw, base = self.produced_record("0.9.0-rc.5")
        for reader in ("0.9.0", "1.0.0"):
            sources = REVIEWED_HISTORY + (("1.0.0",) if reader == "1.0.0" else ())
            for producer in sources:
                record = copy.deepcopy(base)
                record["program_version"] = producer
                legacy = producer in ("0.8.5", "0.9.0-rc.1", "0.9.0-rc.2")
                if legacy:
                    record["settings"].pop("log_semantics_revision")
                    record["settings"]["values"].update(log_level="full", audit_output="readable")
                if producer == "0.8.5":
                    record["settings"]["values"].pop("input_mode")
                before = copy.deepcopy(record)
                with self.subTest(reader=reader, producer=producer), mock.patch.object(version_module, "VERSION", reader):
                    parsed = saved_settings.parse_recovery_record(encode_record(record), self.device, now=120)
                    restored = saved_settings.restore_recovery_settings(self.config, self.device, parsed)
                    self.assert_selections(restored, "debug", "auto" if producer == "0.8.5" else "line")
                    self.assertEqual(restored.audit_output, self.config.audit_output)
                    self.assertEqual(record, before)

    def test_candidate_and_older_readers_reject_actual_stable_records(self):
        for producer in ("0.9.0", "1.0.0"):
            raw, _record = self.produced_record(producer)
            readers = REVIEWED_HISTORY[:-1] + (("0.9.0",) if producer == "1.0.0" else ())
            for reader in readers:
                with self.subTest(reader=reader, producer=producer), \
                        mock.patch.object(version_module, "VERSION", reader), \
                        self.assertRaisesRegex(runtime_errors.CheckError, "not supported.*select settings afresh"):
                    saved_settings.parse_recovery_record(raw, self.device, now=120)

    def test_unknown_producers_and_readers_are_not_inferred_compatible(self):
        _raw, base = self.produced_record("0.9.0-rc.5")
        for reader in ("0.9.0", "1.0.0"):
            for producer in ("0.8.4", "0.9.0-rc.14", "0.9.0-custom", "0.9.1", "1.0.0-rc.1", "1.0.1", "1.1.0"):
                record = copy.deepcopy(base)
                record["program_version"] = producer
                with self.subTest(reader=reader, producer=producer), \
                        mock.patch.object(version_module, "VERSION", reader), \
                        self.assertRaisesRegex(runtime_errors.CheckError, "not supported.*select settings afresh"):
                    saved_settings.parse_recovery_record(encode_record(record), self.device, now=120)
        for reader in ("0.9.1", "1.0.1", "2.0.0"):
            with self.subTest(reader=reader), mock.patch.object(version_module, "VERSION", reader), \
                    self.assertRaisesRegex(runtime_errors.CheckError, "not supported.*select settings afresh"):
                saved_settings.parse_recovery_record(encode_record(base), self.device, now=120)

    def test_rc6_restores_rc5_and_own_restrictions_without_authority_or_coverage(self):
        for producer in ("0.9.0-rc.5", "0.9.0-rc.6"):
            for level in ("none", "verbose", "debug"):
                with self.subTest(producer=producer, level=level):
                    raw, _record = self.produced_record(producer, level,
                        preserve_data=True, read_engine_policy="strict")
                    original = dataclasses.replace(self.config, yes=True, audited=True,
                        allow_destructive=True, job_check="yes", approved_plan_digest="old",
                        command_backends={"read": "old"}, tool_snapshot={"old": True})
                    with mock.patch.object(version_module, "VERSION", "0.9.0-rc.6"):
                        record = saved_settings.parse_recovery_record(raw, self.device, now=120)
                        self.assertEqual(record["settings"]["selection_extensions"],
                            {"preserve_data": True, "read_engine_policy": "strict"})
                        restored = saved_settings.restore_recovery_settings(original, self.device, record)
                        self.assert_selections(restored, level)
                        self.assertTrue(restored.preserve_data)
                        self.assertEqual(restored.read_engine_policy, "strict")
                        self.assertFalse(restored.yes or restored.audited or restored.allow_destructive)
                        self.assertEqual((restored.job_check, restored.approved_plan_digest), ("unknown", ""))
                        self.assertEqual((restored.command_backends, restored.tool_snapshot), ({}, None))
                        fresh = execution_flow.Execution(self.device, restored, self.runner, self.probe, self.ui)
                        self.assertEqual((fresh.outcome.completed, fresh.outcome.coverage), ([], {}))
                        self.assertEqual((fresh.outcome.full_written_bytes, fresh.outcome.read_bytes), (0, 0))

    def test_rc6_recovery_keeps_current_restrictions_and_rejects_unknown_sources(self):
        raw, base = self.produced_record("0.9.0-rc.5")
        with mock.patch.object(version_module, "VERSION", "0.9.0-rc.6"):
            record = saved_settings.parse_recovery_record(raw, self.device, now=120)
            current = dataclasses.replace(self.config, preserve_data=True,
                read_engine_policy="strict", log_level="none", log_setup_done=True)
            restored = saved_settings.restore_recovery_settings(current, self.device, record)
            self.assertTrue(restored.preserve_data)
            self.assertEqual((restored.read_engine_policy, restored.log_level), ("strict", "none"))
            for producer in ("0.9.0-rc.7", "0.9.0-rc.8", "0.9.0", "1.0.0", "0.9.0-custom"):
                altered = copy.deepcopy(base)
                altered["program_version"] = producer
                with self.subTest(producer=producer), self.assertRaises(runtime_errors.CheckError):
                    saved_settings.parse_recovery_record(encode_record(altered), self.device, now=120)
            for field, value in (("allow_destructive", True), ("coverage", {"read": [[0, self.device.size]]})):
                altered = copy.deepcopy(base)
                altered["settings"]["values"][field] = value
                with self.subTest(field=field), self.assertRaises(runtime_errors.CheckError):
                    saved_settings.parse_recovery_record(encode_record(altered), self.device, now=120)

    def test_rc5_reader_rejects_rc6_records_and_reviewed_stable_readers_keep_extensions(self):
        raw, _record = self.produced_record("0.9.0-rc.6", preserve_data=True, read_engine_policy="strict")
        with mock.patch.object(version_module, "VERSION", "0.9.0-rc.5"), \
                self.assertRaises(runtime_errors.CheckError):
            saved_settings.parse_recovery_record(raw, self.device, now=120)
        for reader in ("0.9.0", "1.0.0"):
            with self.subTest(reader=reader), mock.patch.object(version_module, "VERSION", reader):
                record = saved_settings.parse_recovery_record(raw, self.device, now=120)
                restored = saved_settings.restore_recovery_settings(self.config, self.device, record)
                self.assertTrue(restored.preserve_data)
                self.assertEqual(restored.read_engine_policy, "strict")

    def test_rc10_real_record_round_trip_keeps_only_settings(self):
        for producer in ("0.9.0-rc.9", "0.9.0-rc.10"):
            for level in ("none", "verbose", "debug"):
                with self.subTest(producer=producer, level=level):
                    raw, _record = self.produced_record(producer, level,
                        preserve_data=True, read_engine_policy="strict", retries=0)
                    original = dataclasses.replace(self.config, yes=True, audited=True,
                        allow_destructive=True, job_check="yes", approved_plan_digest="old")
                    with mock.patch.object(version_module, "VERSION", "0.9.0-rc.10"):
                        record = saved_settings.parse_recovery_record(raw, self.device, now=120)
                        restored = saved_settings.restore_recovery_settings(original, self.device, record)
                    self.assert_selections(restored, level)
                    self.assertTrue(restored.preserve_data)
                    self.assertEqual(restored.read_engine_policy, "strict")
                    self.assertEqual(restored.retries, 0)
                    self.assertFalse(restored.yes or restored.audited or restored.allow_destructive)
                    self.assertEqual((restored.job_check, restored.approved_plan_digest), ("unknown", ""))
                    fresh = execution_flow.Execution(self.device, restored, self.runner, self.probe, self.ui)
                    self.assertEqual((fresh.outcome.completed, fresh.outcome.coverage), ([], {}))

    def test_stable_restoration_discards_authority_backends_and_completion_credit(self):
        for version in ("0.9.0", "1.0.0"):
            raw, _record = self.produced_record(version)
            original = dataclasses.replace(self.config, yes=True, audited=True, allow_destructive=True,
                job_check="yes", order_reviewed="yes", part_match="yes", system_match="yes",
                approved_plan_digest="old", exceptions=[{"confirmation": "old"}],
                _exception_activation={"pid": 1}, accept_optional_smart_gap=True,
                remove="scsi", hotplug_confirmed=True, slot="old-slot",
                command_backends={"read": "old"}, tool_features={"old": True}, tool_snapshot={"old": True})
            with self.subTest(version=version), mock.patch.object(version_module, "VERSION", version):
                record = saved_settings.parse_recovery_record(raw, self.device, now=120)
                self.assertTrue(record["summary"]["mutation_attempted"])
                self.assertTrue(record["stages"])
                restored = saved_settings.restore_recovery_settings(original, self.device, record)
                self.assertFalse(restored.yes or restored.audited or restored.allow_destructive or restored.accept_optional_smart_gap)
                self.assertEqual((restored.job_check, restored.order_reviewed, restored.part_match, restored.system_match),
                                 ("unknown", "unknown", "unknown", "unknown"))
                self.assertEqual(restored.approved_plan_digest, "")
                self.assertEqual((restored.exceptions, restored._exception_activation), ([], {}))
                self.assertEqual((restored.remove, restored.hotplug_confirmed, restored.slot), ("none", False, ""))
                self.assertEqual((restored.command_backends, restored.tool_features, restored.tool_snapshot), ({}, {}, None))
                fresh = execution_flow.Execution(self.device, restored, self.runner, self.probe, self.ui)
                self.assertEqual((fresh.outcome.completed, fresh.outcome.coverage), ([], {}))
                self.assertEqual((fresh.outcome.full_written_bytes, fresh.outcome.read_bytes), (0, 0))
                self.assertFalse(fresh.outcome.mutation_attempted or fresh.outcome.partial_io_unknown)
                self.assertTrue(original.yes and original.audited and original.allow_destructive)

    def test_folded_rc8_settings_producer_is_reviewed(self):
        self.assertEqual(saved_settings.recovery_settings_semantics("0.9.0-rc.8", "0.9.0-rc.7"), "settings-rc3")

    def test_unset_release_default_changes_without_reinterpreting_explicit_levels(self):
        for version, default in (("0.9.0-rc.6", "debug"), ("0.9.0-rc.7", "verbose"), ("0.9.0-rc.8", "verbose"), ("0.9.0-rc.9", "none"), ("0.9.0", "none"), ("1.0.0", "none")):
            with self.subTest(version=version), mock.patch.object(version_module, "VERSION", version):
                self.assertEqual(models.Config().log_level, default)
                self.assertEqual(events.resolve_log_level(version, "run"), (default, "release default"))
                for level in ("none", "debug", "verbose"):
                    self.assertEqual(models.Config(log_level=level).log_level, level)
                    self.assertEqual(events.resolve_log_level(version, "run", saved_level=level), (level, "saved preference"))

    def test_stable_reader_keeps_strict_settings_and_fresh_identity_policy_requirements(self):
        for version in ("0.9.0", "1.0.0"):
            raw, base = self.produced_record(version)
            with self.subTest(version=version), mock.patch.object(version_module, "VERSION", version):
                for key, value in (("allow_destructive", True), ("exceptions", [{"confirmation": "old"}]),
                                   ("command_backends", {"read": "old"}), ("coverage", {"read": [[0, self.device.size]]})):
                    altered = copy.deepcopy(base)
                    altered["settings"]["values"][key] = value
                    with self.subTest(key=key), self.assertRaisesRegex(runtime_errors.CheckError, "missing, unknown or authority"):
                        saved_settings.parse_recovery_record(encode_record(altered), self.device, now=120)
                with self.assertRaises(runtime_errors.IdentityConflict):
                    saved_settings.parse_recovery_record(raw, dataclasses.replace(self.device, serial="OTHER-SYNTHETIC"), now=120)
                with self.assertRaisesRegex(runtime_errors.CheckError, "policy differs"):
                    saved_settings.restore_recovery_settings(dataclasses.replace(self.config, policy_digest="a" * 64), self.device, base)
                current = dataclasses.replace(self.config, full_read_required=True, full_compare=True, full_write_required="yes")
                restored = saved_settings.restore_recovery_settings(current, self.device, base)
                self.assertTrue(restored.full_read_required and restored.full_compare)
                self.assertEqual(restored.full_write_required, "yes")


if __name__ == "__main__":
    unittest.main()
