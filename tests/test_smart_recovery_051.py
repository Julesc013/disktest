"""Bounded SMART recovery using invented ATA evidence, never physical devices.

The real JSON parser, Probe and eligibility functions consume fabricated native
results.  The optional SCT messages follow smartmontools' documented/source
wording; all model, serial, capacity and health data here are synthetic.
"""
import copy
import dataclasses
import io
import json
import unittest
from unittest import mock

from disktest_core import health_observation
from disktest_core import command_builders
from disktest_core import disk_health
from disktest_core import execution_flow
from disktest_core import linux_discovery
from disktest_core import models
from disktest_core import operator_review
from disktest_core import plan_model
from disktest_core import runtime_errors
from disktest_core import terminal_ui

from test_probe import LinuxFixture
from test_workflow import ModelProbe, ModelRunner


PATH = "/dev/sdz"
MODEL = "SYNTHETIC_5200_LONG_TEST_MODEL"
SERIAL = "SYNTHETIC-SMART-051"
CAUSE = "Read SCT Status failed: scsi error unsupported scsi opcode"
OPTIONAL_MESSAGES = (
    CAUSE,
    "Read SCT Status failed: scsi error unsupported field in scsi command",
    "Write SCT Data Table failed: scsi error unsupported scsi opcode",
    "Read SCT Data Table failed: scsi error unsupported field in scsi command",
    "Write SCT (Get) Error Recovery Control Command failed: scsi error unsupported scsi opcode",
    "SCT Data Table command not supported",
)


def evidence(status=0, diagnostics=()):
    return {
        "json_format_version": [1, 0],
        "smartctl": {
            "version": [7, 4], "exit_status": status,
            "output": ["smartctl 7.4 - SYNTHETIC TEST EVIDENCE", "",
                       "Device Model: " + MODEL, "Serial Number: " + SERIAL,
                       "SMART overall-health self-assessment test result: PASSED"] + list(diagnostics),
            "messages": [{"string": item, "severity": "error"} for item in diagnostics],
        },
        "device": {"name": PATH, "info_name": PATH, "type": "sat", "protocol": "ATA"},
        "model_name": MODEL, "serial_number": SERIAL, "firmware_version": "S051",
        "wwn": {"naa": 5, "oui": 0, "id": 1},
        "user_capacity": {"blocks": 131072, "bytes": 67108864},
        "logical_block_size": 512, "physical_block_size": 4096,
        "rotation_rate": 0,
        "smart_support": {"available": True, "enabled": True},
        "smart_status": {"passed": True},
        "temperature": {"current": 30},
        "ata_smart_attributes": {
            "revision": 16,
            "table": [{"id": ident, "raw": {"value": 0, "string": "0"}}
                      for ident in (5, 187, 197, 198, 199)],
        },
        "ata_smart_data": {
            "capabilities": {"self_tests_supported": True},
            "self_test": {"status": {"value": 0, "string": "Completed without error"}},
        },
        "ata_smart_error_log": {"extended": {"revision": 1, "count": 0, "table": []}},
        "ata_smart_self_test_log": {"extended": {"revision": 1, "count": 0, "table": []}},
    }


def result(obj=None, status=None, stderr="", **flags):
    obj = evidence() if obj is None else copy.deepcopy(obj)
    code = obj.get("smartctl", {}).get("exit_status", 0) if status is None else status
    return models.CommandResult(["smartctl", "--json=o", "-x", PATH], code,
                            json.dumps(obj), stderr, **flags)


def synthetic_device(**changes):
    values = dict(path=PATH, kname="sdz", major_minor="240:0", model=MODEL,
                  serial=SERIAL, wwn="0x5000000000000001", firmware="S051",
                  protocol="ata", transport="sas", media="ssd", rpm=0,
                  logical=512, physical=4096, size=67108864, diskseq="7",
                  smart_type="sat", selftest_supported=True,
                  health=health_observation.decode_health(evidence()))
    values.update(changes)
    return models.Device(**values)


class QueueRunner:
    """Run only queued fabricated smartctl replies; reject any other command."""
    def __init__(self, replies):
        self.ui = terminal_ui.UI("never", io.StringIO())
        self.simulated = True
        self.pass_fds = []
        self.replies = list(replies)
        self.history = []
        self.diagnostics = []

    def available(self, command):
        return True

    def run(self, argv, **kwargs):
        if not argv or argv[0] != "smartctl" or not self.replies:
            raise AssertionError("Unqueued native command: %r" % (argv,))
        self.history.append(list(argv))
        return dataclasses.replace(self.replies.pop(0), argv=list(argv))

    def remember_diagnostic(self, reply, reason=""):
        self.diagnostics.append((reply, reason))


class OptionalSmartCauseTests(unittest.TestCase):
    def test_only_specific_optional_unsupported_sct_causes_are_recognized(self):
        for message in OPTIONAL_MESSAGES:
            with self.subTest(message=message):
                obj = evidence(4, [message])
                self.assertIn(message, disk_health.optional_smart_cause(obj, result(obj)))

    def test_known_secondary_sct_messages_need_a_primary_cause(self):
        companions = ["Read SCT Temperature History failed",
                      "SCT (Get) Error Recovery Control command failed"]
        for lines, accepted in ((companions, False), ([CAUSE] + companions, True)):
            with self.subTest(lines=lines):
                obj = evidence(4, lines)
                self.assertEqual(bool(disk_health.optional_smart_cause(obj, result(obj))), accepted)

    def test_status_four_is_required_and_health_failure_bits_never_clear(self):
        for code in (0, 1, 2, 5, 6, 8, 12, 20, 36, 68, 132, -2):
            with self.subTest(code=code):
                obj = evidence(code, [CAUSE])
                self.assertFalse(disk_health.optional_smart_cause(obj, result(obj)))

    def test_other_or_malformed_protocols_are_not_recoverable(self):
        for protocol in ("SCSI", "NVMe", "unknown", None, 0, [], {}):
            with self.subTest(protocol=protocol):
                obj = evidence(4, [CAUSE])
                obj["device"]["protocol"] = protocol
                self.assertFalse(disk_health.optional_smart_cause(obj, result(obj)))

    def test_interrupted_timeout_and_truncated_reports_never_classify(self):
        for flag in ("interrupted", "timed_out", "truncated"):
            with self.subTest(flag=flag):
                obj = evidence(4, [CAUSE])
                self.assertFalse(disk_health.optional_smart_cause(obj, result(obj, **{flag: True})))

    def test_unknown_checksum_and_mixed_transport_errors_never_classify(self):
        errors = [
            "Warning! SMART Attribute Data Structure error: invalid SMART checksum.",
            "Read SCT Status failed: scsi error medium or hardware error",
            "Read SMART Data failed: scsi error unsupported scsi opcode",
            "Input/output error", "Permission denied", "Operation not permitted",
            "Device or resource busy", "No such device", "Transport timeout",
            "WARNING: unexpected drive response", "Unclassified diagnostic failure",
        ]
        for error in errors:
            for channel in ("output", "messages", "stderr"):
                with self.subTest(error=error, channel=channel):
                    obj = evidence(4, [CAUSE])
                    stderr = ""
                    if channel == "output":
                        obj["smartctl"]["output"].append(error)
                    elif channel == "messages":
                        obj["smartctl"]["messages"].append({"string": error, "severity": "error"})
                    else:
                        stderr = error
                    self.assertFalse(disk_health.optional_smart_cause(obj, result(obj, stderr=stderr)))

    def test_empty_generic_or_mandatory_failure_is_not_a_known_optional_cause(self):
        for message in ("", "Command failed", "SMART support is: Unavailable",
                        "SCT Status failed", "SMART Status command failed",
                        "Read SCT Status failed: unsupported", "Read SCT Temperature History failed"):
            with self.subTest(message=message):
                obj = evidence(4, [message])
                self.assertFalse(disk_health.optional_smart_cause(obj, result(obj)))

    def test_normal_counter_headings_are_not_diagnostics(self):
        obj = evidence(4, [CAUSE])
        obj["smartctl"]["output"] += ["  5 Reallocated_Sector_Ct 0", "199 UDMA_CRC_Error_Count 0",
                                      "SMART Extended Comprehensive Error Log Version: 1",
                                      "No Errors Logged", "No self-tests have been logged."]
        self.assertTrue(disk_health.optional_smart_cause(obj, result(obj)))


class SmartResponseValidationTests(unittest.TestCase):
    def test_valid_response_retains_native_evidence_but_drops_private_witness(self):
        obj = evidence()
        obj["_disktest_scsi_sense"] = {"trusted": True, "idle": True}
        parsed = disk_health.smart_response(result(obj))
        self.assertEqual(parsed["smartctl"], obj["smartctl"])
        self.assertNotIn("_disktest_scsi_sense", parsed)
        self.assertIn("_disktest_scsi_sense", obj)

    def test_json_exit_status_must_match_exact_process_status(self):
        for code in (False, "0", 4, None, 0.0):
            with self.subTest(code=code):
                obj = evidence()
                obj["smartctl"]["exit_status"] = code
                with self.assertRaises(runtime_errors.CheckError):
                    disk_health.smart_response(result(obj, status=0))

    def test_native_output_metadata_must_have_its_declared_shape(self):
        for value in (None, "PASSED", {}, ["PASSED", None], ["PASSED", 1]):
            with self.subTest(value=value):
                obj = evidence()
                obj["smartctl"]["output"] = value
                with self.assertRaises(runtime_errors.CheckError):
                    disk_health.smart_response(result(obj))

    def test_malformed_messages_cannot_hide_an_extra_diagnostic(self):
        for value in (None, "ERROR", {}, [None], [{"string": 4}], [{"severity": "error"}]):
            with self.subTest(value=value):
                obj = evidence()
                obj["smartctl"]["messages"] = value
                with self.assertRaises(runtime_errors.CheckError):
                    disk_health.smart_response(result(obj))

    def test_truncated_duplicate_or_nonfinite_json_is_rejected(self):
        with self.assertRaises(runtime_errors.CheckError):
            disk_health.smart_response(result(evidence(), truncated=True))
        for text in ('{"smartctl":{},"smartctl":{}}', '{"temperature":NaN}', '[]', '{'):
            with self.subTest(text=text), self.assertRaises(runtime_errors.CheckError):
                disk_health.smart_response(models.CommandResult(["smartctl"], 0, text))


class CoreSmartEvidenceTests(unittest.TestCase):
    def test_complete_matching_core_evidence_and_legacy_logs_are_accepted(self):
        original = evidence(4, [CAUSE])
        for old_names in (False, True):
            with self.subTest(legacy=old_names):
                current = evidence()
                if old_names:
                    current["ata_smart_error_log"]["summary"] = current["ata_smart_error_log"].pop("extended")
                    current["ata_smart_self_test_log"]["standard"] = current["ata_smart_self_test_log"].pop("extended")
                self.assertEqual(disk_health.core_smart_evidence_error(original, current), "")

    def test_identity_geometry_and_wwn_change_or_loss_keep_hold(self):
        changes = (("model_name", "OTHER MODEL"), ("serial_number", "OTHER SERIAL"),
                   ("firmware_version", "OTHER"), ("logical_block_size", 4096),
                   ("physical_block_size", 8192), ("wwn", {"naa": 5, "oui": 0, "id": 2}),
                   ("user_capacity", {"bytes": 67109376}))
        for key, value in changes:
            for missing in (False, True):
                with self.subTest(key=key, missing=missing):
                    current = evidence()
                    if missing:
                        current.pop(key)
                    else:
                        current[key] = value
                    self.assertTrue(disk_health.core_smart_evidence_error(evidence(4, [CAUSE]), current))

    def test_both_geometry_observations_must_be_exact_numeric_values(self):
        for side in ("original", "current"):
            for key, value in (("logical_block_size", 512.0), ("physical_block_size", 4096.0),
                               ("user_capacity", {"bytes": 67108864.0})):
                with self.subTest(side=side, key=key):
                    original, current = evidence(4, [CAUSE]), evidence()
                    (original if side == "original" else current)[key] = value
                    self.assertTrue(disk_health.core_smart_evidence_error(original, current))

    def test_unavailable_disabled_or_unknown_health_is_not_recovered(self):
        for section, key in (("smart_support", "available"), ("smart_support", "enabled"),
                             ("smart_status", "passed")):
            for value in (False, None, 1, "true"):
                with self.subTest(section=section, key=key, value=value):
                    current = evidence()
                    current[section][key] = value
                    self.assertTrue(disk_health.core_smart_evidence_error(evidence(4, [CAUSE]), current))

    def test_missing_malformed_or_lost_attributes_keep_hold(self):
        for change in ("missing", "empty", "malformed", "lost", "invalid", "duplicate"):
            with self.subTest(change=change):
                original, current = evidence(4, [CAUSE]), evidence()
                if change == "missing":
                    current.pop("ata_smart_attributes")
                elif change == "empty":
                    current["ata_smart_attributes"]["table"] = []
                elif change == "malformed":
                    current["ata_smart_attributes"]["table"] = [None]
                elif change == "lost":
                    current["ata_smart_attributes"]["table"].pop(1)
                elif change == "invalid":
                    current["ata_smart_attributes"]["table"][0]["raw"]["value"] = False
                else:
                    current["ata_smart_attributes"]["table"].append(copy.deepcopy(current["ata_smart_attributes"]["table"][0]))
                self.assertTrue(disk_health.core_smart_evidence_error(original, current))

    def test_new_error_counters_or_malformed_original_cannot_be_cleared(self):
        original, current = evidence(4, [CAUSE]), evidence()
        current["ata_smart_attributes"]["table"][0]["raw"]["value"] = 1
        self.assertTrue(disk_health.core_smart_evidence_error(original, current))
        original["ata_smart_attributes"]["table"][0]["raw"]["value"] = "0"
        self.assertTrue(disk_health.core_smart_evidence_error(original, evidence()))

    def test_unknown_capability_or_test_activity_keep_hold(self):
        for change in ("capability", "state"):
            with self.subTest(change=change):
                current = evidence()
                if change == "capability":
                    current["ata_smart_data"]["capabilities"].pop("self_tests_supported")
                else:
                    current["ata_smart_data"].pop("self_test")
                self.assertTrue(disk_health.core_smart_evidence_error(evidence(4, [CAUSE]), current))

    def test_each_required_log_needs_explicit_revision_and_count(self):
        for name in ("ata_smart_error_log", "ata_smart_self_test_log"):
            for change in ("missing", "none", "revision", "count", "bool-count", "float-count", "nonempty-no-table"):
                with self.subTest(name=name, change=change):
                    current = evidence()
                    if change == "missing":
                        current.pop(name)
                    elif change == "none":
                        current[name] = None
                    elif change in ("revision", "count"):
                        current[name]["extended"].pop(change)
                    elif change == "bool-count":
                        current[name]["extended"]["count"] = False
                    elif change == "float-count":
                        current[name]["extended"]["count"] = 0.0
                    else:
                        current[name]["extended"].update(count=1, table=[])
                    self.assertTrue(disk_health.core_smart_evidence_error(evidence(4, [CAUSE]), current))

    def test_reported_error_history_is_not_made_healthy_by_zero_process_status(self):
        current = evidence()
        current["ata_smart_error_log"]["extended"].update(count=1, table=[{"error_number": 1}])
        self.assertTrue(disk_health.core_smart_evidence_error(evidence(4, [CAUSE]), current))

    def test_existing_error_or_selftest_history_cannot_disappear_in_fallback(self):
        for name in ("ata_smart_error_log", "ata_smart_self_test_log"):
            with self.subTest(name=name):
                original = evidence(4, [CAUSE])
                original[name]["extended"].update(count=1, table=[{
                    "num": 1, "type": {"value": 2, "string": "Extended offline"},
                    "status": {"value": 0, "passed": True}, "lifetime_hours": 10,
                }])
                self.assertTrue(disk_health.core_smart_evidence_error(original, evidence()))

    def test_selftest_failure_record_is_not_healthy_even_with_zero_process_status(self):
        original, current = evidence(4, [CAUSE]), evidence()
        entry = {"num": 1, "type": {"value": 2, "string": "Extended offline"},
                 "status": {"value": 96, "string": "Completed: read failure", "passed": False},
                 "lifetime_hours": 10}
        for obj in (original, current):
            obj["ata_smart_self_test_log"]["extended"].update(count=1, table=[copy.deepcopy(entry)])
        self.assertTrue(disk_health.core_smart_evidence_error(original, current))

    def test_original_rotational_media_conflict_is_not_erased_by_fallback(self):
        original = evidence(4, [CAUSE])
        original["rotation_rate"] = 7200
        self.assertTrue(disk_health.core_smart_evidence_error(original, evidence()))

    def test_reported_oem_vendor_cannot_disappear_or_change_in_fallback(self):
        for vendor in ("HP", "DGC", "SUN"):
            for replacement in (None, "ATA"):
                with self.subTest(vendor=vendor, replacement=replacement):
                    original, current = evidence(4, [CAUSE]), evidence()
                    original["vendor"] = vendor
                    if replacement is not None:
                        current["vendor"] = replacement
                    self.assertTrue(disk_health.core_smart_evidence_error(original, current))

    def test_malformed_top_level_objects_return_a_hold_reason(self):
        for bad in (None, [], "PASSED", 0):
            with self.subTest(value=bad):
                self.assertTrue(disk_health.core_smart_evidence_error(evidence(), bad))
                self.assertTrue(disk_health.core_smart_evidence_error(bad, evidence()))


class SmartProbeRecoveryTests(unittest.TestCase):
    def test_one_same_endpoint_read_only_alternative_retains_original_evidence(self):
        original = evidence(4, [CAUSE])
        runner = QueueRunner([result(original), result(evidence())])
        probe = linux_discovery.Probe(runner)
        obj, issues = probe.smart(synthetic_device(smart_type="sat,12"))
        self.assertEqual(obj["smartctl"]["exit_status"], 0)
        self.assertNotIn("a command failed", issues)
        # 0.6: complete equivalent core evidence is recovered, not an audit gap.
        self.assertFalse(probe.last_smart_limitations)
        self.assertTrue(any(CAUSE in note for note in probe.last_smart_recovered))
        self.assertEqual(runner.history, [
            ["smartctl", "--json=o", "-x", "-d", "sat,12", PATH],
            ["smartctl", "--json=o", "-i", "-H", "-c", "-A", "-g", "security", "-l", "xerror,error",
             "-l", "xselftest,selftest", "-d", "sat,12", PATH],
        ])
        self.assertTrue(any(item.returncode == 4 and CAUSE in item.stdout for item, _ in runner.diagnostics))
        for argv in runner.history:
            self.assertFalse(set(argv) & {"-a", "-T", "-b", "--badsum=ignore", "--force"})

    def test_clean_extended_response_never_runs_an_alternative(self):
        runner = QueueRunner([result(evidence())])
        probe = linux_discovery.Probe(runner)
        obj, issues = probe.smart(synthetic_device())
        self.assertEqual(len(runner.history), 1)
        self.assertFalse(issues)
        self.assertFalse(probe.last_smart_limitations)
        self.assertEqual(obj["serial_number"], SERIAL)

    def test_unclassified_or_mixed_failure_never_runs_an_alternative(self):
        for diagnostics in (["Read SMART Data failed: I/O error"], [CAUSE, "Input/output error"]):
            with self.subTest(diagnostics=diagnostics):
                runner = QueueRunner([result(evidence(4, diagnostics))])
                probe = linux_discovery.Probe(runner)
                _obj, issues = probe.smart(synthetic_device())
                self.assertEqual(len(runner.history), 1)
                self.assertIn("a command failed", issues)
                self.assertFalse(probe.last_smart_limitations)

    def test_failed_partial_or_inconsistent_core_does_not_clear_original_failure(self):
        for problem in ("status", "truncated", "wrong-serial", "stderr", "missing-log", "status-mismatch"):
            with self.subTest(problem=problem):
                core = evidence()
                flags, stderr = {}, ""
                if problem == "status":
                    core["smartctl"]["exit_status"] = 4
                elif problem == "truncated":
                    flags["truncated"] = True
                elif problem == "wrong-serial":
                    core["serial_number"] = "OTHER DISK"
                elif problem == "stderr":
                    stderr = "Permission denied"
                elif problem == "missing-log":
                    core.pop("ata_smart_self_test_log")
                else:
                    core["smartctl"]["exit_status"] = 4
                reply = result(core, status=0 if problem == "status-mismatch" else None, stderr=stderr, **flags)
                runner = QueueRunner([result(evidence(4, [CAUSE])), reply])
                probe = linux_discovery.Probe(runner)
                obj, issues = probe.smart(synthetic_device())
                self.assertEqual(len(runner.history), 2)
                self.assertIn("a command failed", issues)
                self.assertEqual(obj["smartctl"]["exit_status"], 4)
                self.assertFalse(probe.last_smart_limitations)

    def test_interrupted_or_deadline_core_never_uses_partial_results(self):
        for flags in ({"interrupted": True}, {"timed_out": True}):
            with self.subTest(flags=flags):
                runner = QueueRunner([result(evidence(4, [CAUSE])), result(evidence(), **flags)])
                probe = linux_discovery.Probe(runner)
                with self.assertRaises(runtime_errors.Cancelled):
                    probe.smart(synthetic_device())
                self.assertEqual(len(runner.history), 2)
                self.assertFalse(probe.last_smart_limitations)

    def test_a_new_device_instance_does_not_inherit_recovery_state(self):
        runner = QueueRunner([result(evidence(4, [CAUSE])), result(evidence()), result(evidence())])
        probe = linux_discovery.Probe(runner)
        probe.smart(synthetic_device())
        self.assertTrue(probe.last_smart_recovered)
        probe.smart(synthetic_device(diskseq="8"))
        self.assertFalse(probe.last_smart_limitations)
        self.assertFalse(probe.last_smart_recovered)
        self.assertEqual(len(runner.history), 3)

    def test_real_enrichment_records_recovery_without_losing_test_coverage(self):
        with LinuxFixture() as fixture:
            fixture.nodes[0].update(model=MODEL[:16], serial=SERIAL, vendor="ATA", rev="S051", rota=False)
            queue = QueueRunner([result(evidence(4, [CAUSE])), result(evidence())])
            original_run = fixture.runner.run
            fixture.runner.remember_diagnostic = queue.remember_diagnostic
            fixture.runner.run = lambda argv, **kwargs: (queue.run(argv, **kwargs) if argv[0] == "smartctl"
                                                          else original_run(argv, **kwargs))
            dev = fixture.probe.discover("sdz")
            self.assertFalse(dev.reasons)
            self.assertTrue(dev.identity_notes)
            self.assertFalse(dev.telemetry_limitations)
            self.assertTrue(dev.recovered_diagnostics)
            policy = plan_model.derive_policy(dev, models.Config())
            self.assertEqual(policy.profile, "ssd")
            self.assertFalse(any("SMART" in limitation for limitation in policy.limitations))


class OptionalSmartApprovalTests(unittest.TestCase):
    def make_execution(self, accepted, initial_gap=True):
        gap = "Optional extended SMART report unavailable: " + CAUSE
        dev = synthetic_device(telemetry_limitations=[gap] if initial_gap else [])
        cfg = models.Config(profile="read", job_check="yes", audited=True,
                        accept_optional_smart_gap=accepted, self_test="none")
        runner = ModelRunner(dev)
        probe = ModelProbe(dev, runner)
        probe.smart_object = evidence()
        probe.last_smart = evidence()
        probe.last_smart_limitations = [gap] if initial_gap else []
        probe.last_smart_recovered = []
        probe.revalidate = mock.Mock(return_value=dev)
        ex = execution_flow.Execution(dev, cfg, runner, probe)
        ex.target = mock.Mock(return_value="/SYNTHETIC-VERIFIED-TARGET")
        return ex, runner, probe, gap

    def test_gap_acceptance_defaults_false(self):
        self.assertFalse(models.Config().accept_optional_smart_gap)

    def test_optional_gap_does_not_block_safe_read_only_target_use(self):
        # 0.8: a recorded optional report gap does not veto independent reads.
        # It is still evidence, never converted into a clean qualification.
        ex, runner, probe, gap = self.make_execution(False)
        ex.preflight()
        ex.target.assert_called_once()
        probe.revalidate.assert_called()
        self.assertFalse(any(step.mutation for step in ex.plan))
        self.assertIn(gap, ex.outcome.limitations)
        self.assertFalse(ex.config.accept_optional_smart_gap)
        # Retain the baseline SMART command, without starting any workload.
        self.assertEqual(runner.history, [command_builders.smart_command(ex.device)])
        self.assertTrue(ex.conclude().startswith("DISKTEST ERROR"))

    def test_explicit_acceptance_keeps_the_limitation_and_all_other_gates(self):
        ex, runner, probe, gap = self.make_execution(True)
        ex.preflight()
        probe.revalidate.assert_called()
        ex.target.assert_called_once()
        self.assertIn(gap, ex.outcome.limitations)
        self.assertEqual(runner.history, [command_builders.smart_command(ex.device)])

    def test_fresh_gap_on_read_only_step_is_recorded_without_suppressing_reads(self):
        ex, runner, probe, gap = self.make_execution(False, initial_gap=False)
        probe.revalidate.return_value = dataclasses.replace(ex.device, telemetry_limitations=[gap])
        ex.gate()
        self.assertIn(gap, ex.outcome.limitations)
        self.assertFalse(ex.config.accept_optional_smart_gap)
        self.assertFalse(runner.history)
        self.assertTrue(ex.conclude().startswith("DISKTEST ERROR"))

    def test_fresh_gap_cannot_broaden_existing_mutation_permission(self):
        ex, runner, probe, gap = self.make_execution(False, initial_gap=False)
        probe.revalidate.return_value = dataclasses.replace(ex.device, telemetry_limitations=[gap])
        ex.active_step = models.Step("zero", "Full write", mutation=True, effect="payload")
        with self.assertRaises(runtime_errors.CheckError):
            ex.gate()
        self.assertFalse(runner.history)

    def test_plan_explains_limited_conclusion_before_approval(self):
        ex, _runner, _probe, gap = self.make_execution(False)
        operator_review.print_plan(ex.device, ex.config, ex.policy, ex.plan, ex.ui)
        shown = " ".join(ex.ui.stream.getvalue().split())
        self.assertIn(" ".join(gap.split()), shown)
        self.assertIn("Required telemetry gaps prevent PASS", shown)
        self.assertFalse(ex.config.accept_optional_smart_gap)


if __name__ == "__main__":
    unittest.main()
