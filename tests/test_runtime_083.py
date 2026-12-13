"""Runtime evidence and capture contracts; no storage device is opened."""
import dataclasses
import io
import itertools
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

import shutil
import subprocess
from disktest_core import admission
from disktest_core import operation_catalog
from disktest_core import command_output
from disktest_core import disk_health
from disktest_core import evidence_ledger
from disktest_core import models
from disktest_core import result_model
from disktest_core import runtime_errors
from disktest_core import simulation
from disktest_core import terminal_ui

from runner_fixtures import fixture_runner


class CommandProvenanceTests(unittest.TestCase):
    def setUp(self):
        self.runner = fixture_runner(terminal_ui.UI("never", io.StringIO()), heartbeat=0)

    def test_actual_native_result_records_exact_argv_path_and_utc(self):
        result = self.runner.run(["dd", "--version"], display=False, announce=False)
        self.assertEqual(result.returncode, 0)
        p = result.provenance
        self.assertEqual(p.requested_argv, ("dd", "--version"))
        self.assertTrue(Path(p.resolved_executable).is_absolute())
        self.assertEqual(len(p.executable_identity), 5)
        self.assertTrue(p.reported_version.startswith("dd ("))
        self.assertEqual(p.version_state, "reported")
        self.assertTrue(p.started_utc.endswith("+00:00"))
        self.assertTrue(p.finished_utc.endswith("+00:00"))
        self.assertFalse(p.simulated)
        result.argv.append("changed-after-completion")
        self.assertEqual(p.requested_argv, ("dd", "--version"))
        with self.assertRaises(dataclasses.FrozenInstanceError):
            p.reported_version = "invented"
        json.dumps(dataclasses.asdict(result))

    def test_version_observation_is_not_retroactively_attached(self):
        with tempfile.TemporaryDirectory() as temp:
            tool = Path(temp) / "tool"
            tool.write_bytes(b"fixture binary")
            first = self.runner.command_started(["tool", "inspect"], str(tool))
            version = self.runner.command_started(["tool", "--version"], str(tool))
            result = models.CommandResult(["tool", "--version"], 0, "tool 3.2\n")
            self.runner.command_finished(result, version)
            later = self.runner.command_started(["tool", "inspect"], str(tool))
        self.assertEqual(first.version_state, "not-observed")
        self.assertEqual(first.reported_version, "")
        self.assertEqual(later.reported_version, "tool 3.2")
        self.assertEqual(later.version_state, "reported")

    def test_replaced_binary_does_not_inherit_old_version(self):
        with tempfile.TemporaryDirectory() as temp:
            tool = Path(temp) / "tool"
            tool.write_bytes(b"old binary")
            start = self.runner.command_started(["tool", "--version"], str(tool))
            self.runner.command_finished(models.CommandResult(["tool", "--version"], 0, "old 1\n"), start)
            replacement = Path(temp) / "replacement"
            replacement.write_bytes(b"new binary")
            os.replace(str(replacement), str(tool))
            new = self.runner.command_started(["tool", "inspect"], str(tool))
        self.assertNotEqual(start.executable_identity, new.executable_identity)
        self.assertEqual(new.version_state, "not-observed")
        self.assertEqual(new.reported_version, "")

    def test_incomplete_or_failed_version_never_populates_cache(self):
        with tempfile.TemporaryDirectory() as temp:
            tool = Path(temp) / "tool"
            tool.write_bytes(b"fixture binary")
            for flags in ({"returncode": 1}, {"truncated": True}, {"timed_out": True},
                          {"interrupted": True}, {"skipped": True}):
                with self.subTest(flags=flags):
                    data = {"returncode": 0, "stdout": "claimed 99\n"}
                    data.update(flags)
                    start = self.runner.command_started(["tool", "--version"], str(tool))
                    result = models.CommandResult(["tool", "--version"], **data)
                    self.runner.command_finished(result, start)
                    self.assertEqual(result.provenance.version_state, "not-observed")
                    self.assertEqual(self.runner.tool_versions, {})

    def test_synthetic_provenance_never_stats_or_resolves_native_tool(self):
        runner = simulation.SimRunner("sata-hdd", terminal_ui.UI("never", io.StringIO()))
        with mock.patch.object(os, "stat", side_effect=AssertionError("native stat")), \
                mock.patch.object(shutil, "which", side_effect=AssertionError("native resolution")):
            result = runner.run(["fio", "--version"], display=False, announce=False)
        self.assertTrue(result.provenance.simulated)
        self.assertEqual(result.provenance.version_state, "synthetic")
        self.assertEqual(result.provenance.resolved_executable, "")
        self.assertEqual(result.provenance.executable_identity, ())

    def test_provenance_does_not_add_native_command_launches(self):
        self.runner.run(["dd", "--version"], display=False, announce=False)
        self.runner.run(["dd", "--help"], display=False, announce=False)
        self.assertEqual(self.runner.history, [["dd", "--version"], ["dd", "--help"]])

    def test_version_bound_binary_replacement_is_rejected_before_spawn(self):
        with tempfile.TemporaryDirectory() as temp:
            tool = Path(temp) / "fixture-tool"
            tool.write_text("#!/bin/sh\nprintf 'fixture-tool 1\\n'\n")
            tool.chmod(0o700)
            first = self.runner.run([str(tool), "--version"], display=False, announce=False)
            self.assertEqual(first.returncode, 0)
            replacement = Path(temp) / "replacement"
            replacement.write_text("#!/bin/sh\nprintf 'replacement\\n'\n")
            replacement.chmod(0o700)
            os.replace(str(replacement), str(tool))
            with mock.patch.object(subprocess, "Popen") as spawn:
                with self.assertRaisesRegex(runtime_errors.CheckError, "Executable changed"):
                    self.runner.run([str(tool), "inspect"], display=False, announce=False)
            spawn.assert_not_called()
            self.assertEqual(len(self.runner.history), 1)

    def test_new_earlier_search_path_tool_cannot_inherit_prior_version(self):
        with tempfile.TemporaryDirectory() as temp:
            first, second = Path(temp) / "first", Path(temp) / "second"
            for tool in (first, second):
                tool.write_bytes(b"fixture")
            p = self.runner.command_started(["tool", "--version"], str(first))
            self.runner.command_finished(models.CommandResult(["tool", "--version"], 0, "tool 1\n"), p)
            changed = self.runner.command_started(["tool", "inspect"], str(second))
            with self.assertRaisesRegex(runtime_errors.CheckError, "Executable changed"):
                self.runner.validate_tool_binding(changed)

    def test_code_owned_short_flag_and_nvme_version_forms_record_stderr_banner(self):
        with tempfile.TemporaryDirectory() as temp:
            for argv in (["e2fsck", "-V"], ["mkfs.ext4", "-V"], ["nvme", "version"]):
                with self.subTest(argv=argv):
                    tool = Path(temp) / argv[0]
                    tool.write_bytes(b"fixture")
                    start = self.runner.command_started(argv, str(tool))
                    result = self.runner.command_finished(
                        models.CommandResult(argv, 0, stderr="\nfixture version 1\n"), start)
                    self.assertEqual(result.provenance.version_state, "reported")
                    self.assertEqual(result.provenance.reported_version, "fixture version 1")

    def test_version_like_argument_to_a_real_operation_is_not_version_evidence(self):
        with tempfile.TemporaryDirectory() as temp:
            tool = Path(temp) / "nvme"
            tool.write_bytes(b"fixture")
            argv = ["nvme", "id-ctrl", "/dev/NOT-OPENED"]
            start = self.runner.command_started(argv, str(tool))
            result = self.runner.command_finished(models.CommandResult(argv, 0, "version 1\n"), start)
            self.assertEqual(result.provenance.version_state, "not-observed")
            self.assertEqual(self.runner.tool_versions, {})


class CommandCaptureTests(unittest.TestCase):
    @staticmethod
    def frame(count):
        return json.dumps({"jobs": [{"error": 0, "read": {"io_bytes": count},
                                     "write": {"io_bytes": 0}}]}).encode("utf-8")

    def test_split_utf8_and_incomplete_final_sequence_are_preserved(self):
        capture = command_output.CommandOutputCapture(128)
        value = "Drive Ω".encode("utf-8")
        first = capture.feed("stdout", value[:-1])
        second = capture.feed("stdout", value[-1:] + b"\xf0")
        tail = capture.close("stdout")
        capture.close("stderr")
        self.assertEqual(first + second + tail, "Drive Ω\\xf0")
        stdout, stderr, truncated, frames = capture.materialize()
        self.assertEqual(stdout, "Drive Ω\\xf0")
        self.assertEqual((stderr, truncated, frames), ("", False, 0))

    def test_each_stream_is_bounded_and_truncation_remains_visible(self):
        capture = command_output.CommandOutputCapture(7)
        for _ in range(100):
            capture.feed("stdout", b"abcdefghij")
            capture.feed("stderr", b"0123456789")
        self.assertEqual(len(capture.buffers["stdout"]), 7)
        self.assertEqual(len(capture.buffers["stderr"]), 7)
        stdout, stderr, truncated, _ = capture.materialize()
        self.assertEqual((stdout, stderr), ("defghij", "3456789"))
        self.assertTrue(truncated)

    def test_complete_fio_snapshots_can_outgrow_raw_capture_without_losing_final(self):
        capture = command_output.CommandOutputCapture(256, fio_json=True)
        for count in range(100):
            frame = self.frame(count)
            for offset in range(0, len(frame), 7):
                capture.feed("stdout", frame[offset:offset + 7])
        capture.close("stdout")
        stdout, _stderr, truncated, frames = capture.materialize()
        self.assertEqual(json.loads(stdout)["jobs"][0]["read"]["io_bytes"], 99)
        self.assertEqual(frames, 99)
        self.assertTrue(capture.fio_raw_omitted)
        self.assertFalse(truncated)

    def test_incomplete_terminal_fio_frame_never_promotes_prior_snapshot(self):
        capture = command_output.CommandOutputCapture(256, fio_json=True)
        for _ in range(10):
            capture.feed("stdout", self.frame(4096))
        capture.feed("stdout", b'{"jobs": [')
        capture.close("stdout")
        stdout, stderr, truncated, frames = capture.materialize()
        self.assertTrue(truncated)
        self.assertEqual(frames, 0)
        with self.assertRaises(runtime_errors.CheckError):
            command_output.parse_fio_result(models.CommandResult(["fio"], 0, stdout, stderr, truncated=truncated))

    def test_stderr_overflow_cannot_be_hidden_by_complete_fio_snapshot(self):
        capture = command_output.CommandOutputCapture(256, fio_json=True)
        capture.feed("stdout", self.frame(4096))
        capture.feed("stderr", b"warning " * 100)
        self.assertTrue(capture.materialize()[2])

    def test_invalid_limit_or_reused_stream_is_rejected(self):
        for value in (0, -1, True, 2.5):
            with self.subTest(value=value), self.assertRaises(runtime_errors.CheckError):
                command_output.CommandOutputCapture(value)
        capture = command_output.CommandOutputCapture(10)
        capture.close("stdout")
        for action in (lambda: capture.feed("stdout", b"x"),
                       lambda: capture.close("stdout"),
                       lambda: capture.feed("unknown", b"x"),
                       lambda: capture.feed("stderr", "text")):
            with self.assertRaises(runtime_errors.CheckError):
                action()


class EvidenceLedgerTests(unittest.TestCase):
    def test_retained_finding_and_closure_do_not_alias_caller_evidence(self):
        out = result_model.Outcome()
        ledger = evidence_ledger.EvidenceLedger(out, 4096)
        original = {"argv": ["tool", "inspect"], "nested": {"status": 1}}
        finding = ledger.finding("capability", "missing observation", evidence=original)
        original["argv"].append("changed")
        original["nested"]["status"] = 0
        closed = {"argv": ["tool", "compatible"]}
        ledger.resolve(finding, "equivalent evidence retained", closed)
        closed["argv"].append("changed")
        self.assertEqual(finding["evidence"]["argv"], ["tool", "inspect"])
        self.assertEqual(finding["evidence"]["nested"]["status"], 1)
        self.assertEqual(finding["events"][1]["evidence"]["argv"], ["tool", "compatible"])
        self.assertEqual(finding["events"][0]["state"], "unresolved")
        self.assertTrue(finding["time"].endswith("+00:00"))

    def test_another_invocation_cannot_close_this_invocations_finding(self):
        first = evidence_ledger.EvidenceLedger(result_model.Outcome(), 4096)
        other = evidence_ledger.EvidenceLedger(result_model.Outcome(), 4096)
        finding = first.finding("required", "missing")
        identical_copy = dict(finding)
        for ledger, candidate in ((other, finding), (first, identical_copy)):
            with self.assertRaises(runtime_errors.CheckError):
                ledger.resolve(candidate, "unrelated success")
        self.assertEqual(finding["state"], "unresolved")

    def test_unknown_coverage_type_is_rejected_without_mutating_ledger(self):
        out = result_model.Outcome()
        ledger = evidence_ledger.EvidenceLedger(out, 4096)
        with self.assertRaises(runtime_errors.CheckError):
            ledger.record_range("full-success", 0, 4096)
        self.assertEqual(out.coverage, {})
        self.assertEqual(out.read_bytes, 0)

    def test_deallocation_retains_its_range_without_granting_test_or_persistence_credit(self):
        out = result_model.Outcome()
        ledger = evidence_ledger.EvidenceLedger(out, 4096)
        ledger.record_range("deallocate", 0, 3072)
        ledger.record_range("deallocate", 2048, 2048)
        self.assertEqual(out.coverage["deallocate"], [(0, 4096)])
        self.assertEqual((out.read_bytes, out.written_bytes, out.compared_bytes, out.persisted_bytes), (0, 0, 0, 0))
        self.assertEqual(ledger.missing_requirements({"zero", "read", "compare"}), ["compare", "read", "zero"])

    def test_coverage_types_remain_separate_and_overlap_is_not_double_counted(self):
        out = result_model.Outcome()
        ledger = evidence_ledger.EvidenceLedger(out, 4096)
        ledger.record_range("write", 0, 2048)
        ledger.record_range("write", 1024, 2048)
        ledger.record_range("persist", 0, 1024)
        ledger.record_range("compare", 0, 512)
        self.assertEqual((out.written_bytes, out.persisted_bytes, out.compared_bytes,
                          out.read_bytes), (3072, 1024, 512, 0))

    def test_float_boolean_and_zero_capacity_cannot_prove_full_coverage(self):
        for capacity, count in ((4096, 4096.0), (1, True), (0, 0)):
            with self.subTest(capacity=capacity, count=count):
                out = result_model.Outcome(completed=["read"], read_bytes=count)
                ledger = evidence_ledger.EvidenceLedger(out, capacity)
                result = ledger.assess({"read"}, "read")
                self.assertEqual(result.required_missing, ("read",))
                self.assertEqual(result.verdict, "DISKTEST ERROR — INCOMPLETE")

    def test_limited_step_and_missing_persistence_preserve_original_requirements(self):
        out = result_model.Outcome(completed=["zero:limited", "read"], full_written_bytes=4096,
                         persisted_bytes=0, read_bytes=4096)
        ledger = evidence_ledger.EvidenceLedger(out, 4096)
        self.assertEqual(ledger.missing_requirements({"zero", "read", "remove"}), ["remove", "zero"])
        self.assertEqual(ledger.missing_requirements({"zero", "read", "remove"}, True), ["zero"])

    def test_assessment_is_an_immutable_boundary_snapshot(self):
        out = result_model.Outcome(completed=["read"], read_bytes=4096)
        ledger = evidence_ledger.EvidenceLedger(out, 4096)
        first = ledger.assess({"read"}, "read")
        out.warnings.append("new evidence")
        second = ledger.assess({"read"}, "read")
        self.assertEqual(first.verdict, "PASS — PROCEDURE COMPLETED")
        self.assertEqual(first.open_notices, ())
        self.assertEqual(second.open_notices, ("new evidence",))
        with self.assertRaises(dataclasses.FrozenInstanceError):
            first.verdict = "changed"

    def test_disposition_precedence_for_all_safety_flag_combinations(self):
        names = ("stopped_unsafe", "media_failed", "thermal_fault", "path_fault")
        verdicts = ("STOPPED UNSAFE", "FAIL DRIVE", "DISKTEST ERROR — THERMAL", "DISKTEST ERROR — CONNECTION")
        for flags in itertools.product((False, True), repeat=4):
            with self.subTest(flags=flags):
                out = result_model.Outcome(completed=["read"], read_bytes=4096,
                                 **dict(zip(names, flags)))
                result = evidence_ledger.EvidenceLedger(out, 4096).assess({"read"}, "read")
                expected = next((verdict for flag, verdict in zip(flags, verdicts) if flag),
                                "PASS — PROCEDURE COMPLETED")
                self.assertEqual(result.verdict, expected)

    def test_closure_of_one_notice_does_not_close_another_or_missing_requirement(self):
        out = result_model.Outcome(warnings=["specific issue", "unrelated issue"])
        ledger = evidence_ledger.EvidenceLedger(out, 4096)
        finding = ledger.finding("capability", "specific issue", evidence={"notice": "specific issue"})
        ledger.resolve(finding, "matching observation retained")
        result = ledger.assess({"read"}, "read")
        self.assertEqual(result.open_notices, ("unrelated issue",))
        self.assertEqual(result.required_missing, ("read",))
        self.assertEqual(out.warnings, ["specific issue", "unrelated issue"])


class NativeObservationReconciliationTests(unittest.TestCase):
    def test_documented_ata_prefix_reconciliation_needs_independent_agreement(self):
        model = "SYNTHETIC-MODEL-123456789"
        for serial, expected_note in (("SYNTHETIC-SERIAL", True), ("different", False)):
            with self.subTest(serial=serial):
                dev = models.Device("/dev/NOT-OPENED", model=model[:16], serial="SYNTHETIC-SERIAL",
                                vendor="ATA", transport="sas")
                obj = {"device": {"protocol": "ATA", "type": "sat"},
                       "model_name": model, "serial_number": serial, "vendor": "ATA"}
                with mock.patch.object(os, "stat", side_effect=AssertionError("device I/O")), \
                        mock.patch.object(subprocess, "Popen", side_effect=AssertionError("native command")):
                    disk_health.reconcile_native_identity(dev, obj)
                self.assertEqual(bool(dev.identity_notes), expected_note)
                self.assertEqual(dev.protocol, "ata")
                self.assertEqual(dev.transport, "sas")
                if not expected_note:
                    self.assertTrue(any("serial disagree" in reason for reason in dev.reasons))
                    self.assertTrue(any("model disagree" in reason for reason in dev.reasons))

    def test_identity_conflict_and_native_spelling_are_both_retained(self):
        dev = models.Device("/dev/NOT-OPENED", model="kernel model", serial="kernel serial",
                        firmware="kernel firmware")
        disk_health.reconcile_native_identity(dev, {"device": {"protocol": "SCSI"},
            "product": "native model", "serial_number": "native serial", "revision": "native firmware"})
        self.assertEqual(dev.model, "native model")
        self.assertEqual(dev.serial, "native serial")
        self.assertEqual(dev.firmware, "kernel firmware")
        self.assertEqual(len(dev.reasons), 3)

    def test_geometry_conflict_does_not_replace_observed_kernel_bounds(self):
        dev = models.Device("/dev/NOT-OPENED", logical=512, physical=4096, size=8192, media="hdd")
        obj = {"logical_block_size": 4096, "physical_block_size": 8192,
               "user_capacity": {"bytes": 16384}, "rotation_rate": 0}
        with mock.patch.object(os, "stat", side_effect=AssertionError("device I/O")), \
                mock.patch.object(subprocess, "Popen", side_effect=AssertionError("native command")):
            disk_health.reconcile_native_geometry(dev, obj)
        self.assertEqual((dev.logical, dev.physical, dev.size), (512, 4096, 8192))
        self.assertEqual(dev.native_capacity["size"], 16384)
        self.assertEqual(len(dev.reasons), 4)

    def test_noninteger_geometry_is_unknown_not_coerced(self):
        for value in (True, 512.0, "512", -1, None):
            with self.subTest(value=value):
                dev = models.Device("/dev/NOT-OPENED")
                disk_health.reconcile_native_geometry(dev, {"logical_block_size": value,
                    "physical_block_size": value, "user_capacity": {"bytes": value}, "rotation_rate": value})
                self.assertEqual((dev.logical, dev.physical, dev.size), (0, 0, 0))
                self.assertEqual(dev.media, "unknown")
                self.assertIsNone(dev.native_capacity["logical"])
                self.assertIsNone(dev.native_capacity["size"])
                findings = admission.admission_findings(dev)
                self.assertEqual(len(findings), 4)
                media = [item for item in findings if item.code == "H-MEDIA"]
                self.assertEqual(len(media), 1)
                self.assertEqual(media[0].operations, operation_catalog.MUTATING_OPERATIONS)
                self.assertEqual(len([item for item in findings if item.hard]), 3)


if __name__ == "__main__":
    unittest.main()
