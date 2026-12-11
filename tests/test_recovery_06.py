"""Operation-specific recovery, based on captured shapes and invented faults.

No block device or native storage tool is used. Field captures retain their
provenance in fixtures/field_06; all errors injected here are explicitly mock.
"""
import copy
import dataclasses
import io
import json
import unittest

from disktest_core import health_observation
from disktest_core import command_runner
from disktest_core import disk_health
from disktest_core import linux_discovery
from disktest_core import models
from disktest_core import runtime_errors
from disktest_core import terminal_ui

from test_field_06 import capture, ROOT
from test_smart_recovery_051 import evidence, result as ata_result, CAUSE, synthetic_device


SCSI_CAUSES = (
    "scsiPrintBackgroundResults: Failed [unsupported scsi opcode]",
    "scsiPrintGStatsPerf: Failed [unsupported field in scsi command]",
    "scsiPrintSasPhy Log Sense Failed [unsupported scsi opcode]",
)


def scsi(status=0, diagnostics=()):
    obj = capture("scsi_hdd_pi")
    obj["smartctl"]["exit_status"] = status
    obj["smartctl"]["output"] += list(diagnostics)
    obj["smartctl"]["messages"] = [{"string": item, "severity": "error"} for item in diagnostics]
    return obj


def reply(obj=None, **flags):
    obj = scsi() if obj is None else obj
    return models.CommandResult(["smartctl", "--json=o", "-x", "/dev/sdz"],
                            obj["smartctl"]["exit_status"], json.dumps(obj), **flags)


def parsed(obj):
    return disk_health.smart_response(reply(obj))


def device(**changes):
    obj = scsi()
    fields = dict(path="/dev/sdz", kname="sdz", major_minor="240:0", diskseq="7",
                  model=obj["scsi_product"], serial=obj["serial_number"],
                  firmware=obj["scsi_revision"], vendor=obj["scsi_vendor"],
                  wwn=obj["logical_unit_id"], protocol="scsi", transport="sas", media="hdd",
                  logical=4096, physical=4096, size=obj["user_capacity"]["bytes"],
                  smart_type="scsi")
    fields.update(changes)
    return models.Device(**fields)


class Queue(command_runner.Runner):
    def __init__(self, replies, sense=None):
        super().__init__(terminal_ui.UI("never", io.StringIO()))
        self.simulated = True
        self.pass_fds, self.history, self.diagnostics = [], [], []
        self.replies = list(replies)
        self.sense = sense or models.CommandResult(["sg_requests"], 0,
            (ROOT / "scsi_hdd_pi_requestsense.txt").read_text())

    def available(self, name):
        return True

    def run(self, argv, **kwargs):
        self.history.append(list(argv))
        provenance = self.command_started(argv)
        if argv[0] == "sg_requests":
            return self.command_finished(dataclasses.replace(self.sense, argv=list(argv)), provenance)
        if argv[0] != "smartctl" or not self.replies:
            raise AssertionError("Unexpected command: %r" % argv)
        return self.command_finished(dataclasses.replace(self.replies.pop(0), argv=list(argv)), provenance)

    def remember_diagnostic(self, value, reason=""):
        self.diagnostics.append((value, reason))


class ProtocolEvidenceTests(unittest.TestCase):
    def test_optional_scsi_errors_are_operation_specific_and_not_model_specific(self):
        for cause in SCSI_CAUSES:
            obj = scsi(4, [cause])
            self.assertEqual(disk_health.scsi_optional_smart_cause(obj, reply(obj)), cause)
            obj["scsi_product"] = "OTHER-VALID-MODEL"
            self.assertEqual(disk_health.scsi_optional_smart_cause(obj, reply(obj)), cause)

    def test_status4_without_an_explanation_is_not_optional(self):
        self.assertFalse(disk_health.scsi_optional_smart_cause(scsi(4), reply(scsi(4))))

    def test_noncommand_status_bits_never_clear(self):
        for status in (0, 1, 2, 5, 6, 8, 12, 20, 68, 132, 256, -2):
            obj = scsi(status, [SCSI_CAUSES[0]])
            self.assertFalse(disk_health.scsi_optional_smart_cause(obj, reply(obj)))

    def test_medium_error_invalid_response_and_unrelated_faults_remain_holds(self):
        messages = ["scsiPrintGStatsPerf: Failed [medium or hardware error]",
                    "General statistics and performance log sense, page mismatch",
                    "scsiPrintSelfTest: Failed [unsupported scsi opcode]",
                    "scsiPrintGStatsPerf log sense length is 4, too short",
                    "Input/output error", "Permission denied", "SMART checksum failure"]
        for message in messages:
            obj = scsi(4, [message])
            self.assertFalse(disk_health.scsi_optional_smart_cause(obj, reply(obj)))
            obj = scsi(4, [SCSI_CAUSES[0], message])
            self.assertFalse(disk_health.scsi_optional_smart_cause(obj, reply(obj)))

    def test_scsi_core_accepts_missing_optional_physical_size(self):
        self.assertNotIn("physical_block_size", scsi())
        self.assertEqual(disk_health.scsi_core_evidence_error(parsed(scsi(4, [SCSI_CAUSES[0]])), parsed(scsi())), "")

    def test_required_identity_geometry_and_core_counter_loss_do_not_recover(self):
        original = parsed(scsi(4, [SCSI_CAUSES[0]]))
        for name in ("vendor", "product", "revision", "serial_number", "logical_unit_id",
                     "logical_block_size", "user_capacity", "smart_support", "smart_status",
                     "scsi_error_counter_log", "scsi_self_test_0"):
            current = parsed(scsi())
            current.pop(name, None)
            self.assertTrue(disk_health.scsi_core_evidence_error(original, current), name)

    def test_pi_and_reported_physical_size_cannot_disappear(self):
        for name in ("physical_block_size", "scsi_protection_type", "scsi_protection_interval_bytes_per_lb"):
            original, current = parsed(scsi()), parsed(scsi())
            original[name] = current[name] = 4096 if name == "physical_block_size" else original.get(name)
            current.pop(name)
            self.assertTrue(disk_health.scsi_core_evidence_error(original, current), name)

    def test_core_rejects_changes_in_health_counters_and_log_history(self):
        original = parsed(scsi())
        for fault in ("media", "grown", "reset", "log", "health"):
            current = parsed(scsi())
            if fault == "media":
                current["scsi_error_counter_log"]["read"]["total_uncorrected_errors"] += 1
            elif fault == "grown":
                current["scsi_grown_defect_list"] += 1
            elif fault == "reset":
                original["scsi_error_counter_log"]["write"]["total_uncorrected_errors"] = 1
            elif fault == "log":
                current["scsi_self_test_0"]["result"]["value"] = 3
            elif fault == "health":
                current["smart_status"]["passed"] = False
            self.assertTrue(disk_health.scsi_core_evidence_error(original, current), fault)
            original = parsed(scsi())

    def test_synthetic_empty_history_can_recover_but_never_invents_completion(self):
        original, current = scsi(4, [SCSI_CAUSES[0]]), scsi()
        for obj in (original, current):
            obj.pop("scsi_self_test_0")
            obj["smartctl"]["output"] = [line for line in obj["smartctl"]["output"] if not line.startswith("#")]
            obj["smartctl"]["output"].append("No Self-tests have been logged")
        self.assertEqual(disk_health.scsi_core_evidence_error(parsed(original), parsed(current)), "")
        self.assertIsNone(disk_health.selftest_state(parsed(current), "scsi")[1])

    def test_metadata_shapes_and_alias_conflicts_cannot_hide_identity(self):
        for source, alias in (("scsi_vendor", "vendor"), ("scsi_product", "product"), ("scsi_revision", "revision")):
            obj = scsi()
            obj[alias] = "DIFFERENT"
            with self.assertRaises(runtime_errors.CheckError):
                disk_health.smart_response(reply(obj))
            obj[alias] = obj[source]
            self.assertEqual(disk_health.smart_response(reply(obj))[source], obj[alias])

    def test_malformed_device_metadata_returns_an_explained_hold(self):
        for value in ([], None, "SCSI", 1, {"protocol": []}, {"type": 3}):
            obj = scsi(); obj["device"] = value
            q = Queue([reply(obj)])
            _obj, issues = linux_discovery.Probe(q).smart(device())
            self.assertTrue(any("metadata is malformed" in issue for issue in issues))
            self.assertEqual(len(q.history), 1)

    def test_optional_drive_trip_limit_is_not_coerced_to_a_safe_zero(self):
        for value in (None, False, 0, 255, -1, "65", float("nan"), float("inf")):
            obj = scsi(); obj["temperature"]["drive_trip"] = value
            health = health_observation.decode_health(obj)
            self.assertNotIn("temperature_trip", health)
            self.assertEqual(health["invalid"], [])
        self.assertEqual(health_observation.decode_health(scsi())["temperature_trip"], 65)


class RecoveryExecutionTests(unittest.TestCase):
    def test_scsi_core_recovery_runs_same_endpoint_and_current_sense(self):
        q = Queue([reply(scsi(4, [SCSI_CAUSES[0]])), reply()]); p = linux_discovery.Probe(q)
        obj, issues = p.smart(device())
        self.assertEqual(issues, [])
        self.assertFalse(p.last_smart_limitations)
        self.assertTrue(p.last_smart_recovered)
        self.assertEqual(q.history, [["smartctl", "--json=o", "-x", "-d", "scsi", "/dev/sdz"],
                                     ["smartctl", "--json=o", "-a", "-l", "background", "-d", "scsi", "/dev/sdz"],
                                     disk_health.scsi_sense_command(device())])
        self.assertIs(disk_health.selftest_state(obj, "scsi")[0], False)
        self.assertTrue(any(item.returncode == 4 for item, _ in q.diagnostics))

    def test_ata_core_recovery_retains_extended_log_commands_and_no_false_limitation(self):
        q = Queue([ata_result(evidence(4, [CAUSE])), ata_result(evidence())]); p = linux_discovery.Probe(q)
        _obj, issues = p.smart(synthetic_device())
        self.assertEqual(issues, [])
        self.assertTrue(p.last_smart_recovered)
        self.assertFalse(p.last_smart_limitations)
        self.assertIn("xerror,error", q.history[-1]); self.assertIn("xselftest,selftest", q.history[-1])
        self.assertNotIn("-a", q.history[-1])

    def test_cached_core_rechecks_live_evidence_and_avoids_the_known_optional_failure(self):
        q = Queue([reply(scsi(4, [SCSI_CAUSES[1]])), reply(), reply()]); p = linux_discovery.Probe(q)
        p.smart(device()); _obj, issues = p.smart(device())
        self.assertFalse(issues)
        self.assertTrue(p.last_smart_recovered)
        self.assertEqual(sum("-x" in argv for argv in q.history), 1)
        self.assertEqual(sum("-a" in argv for argv in q.history), 2)
        self.assertEqual(sum(argv[0] == "sg_requests" for argv in q.history), 2)

    def test_cache_binding_changes_force_new_extended_query(self):
        for attr, value in (("diskseq", "8"), ("serial", "OTHER"), ("model", "OTHER"),
                            ("firmware", "NEW"), ("major_minor", "240:16"), ("smart_type", "")):
            q = Queue([reply(scsi(4, [SCSI_CAUSES[1]])), reply(), reply()]); p = linux_discovery.Probe(q)
            p.smart(device()); p.smart(device(**{attr: value}))
            self.assertEqual(sum("-x" in argv for argv in q.history), 2, attr)

    def test_route_is_not_cached_without_a_verified_linux_instance(self):
        q = Queue([reply(scsi(4, [SCSI_CAUSES[1]])), reply(), reply()]); p = linux_discovery.Probe(q)
        p.smart(device(diskseq="")); p.smart(device(diskseq=""))
        self.assertEqual(sum("-x" in argv for argv in q.history), 2)
        self.assertFalse(p._smart_routes)

    def test_cached_route_cannot_hide_changed_serial_counter_loss_or_a_new_fault(self):
        for fault in ("serial", "counters", "status", "health", "pi"):
            current = scsi()
            if fault == "serial": current["serial_number"] = "OTHER"
            elif fault == "counters": current.pop("scsi_error_counter_log")
            elif fault == "status": current["smartctl"]["exit_status"] = 4
            elif fault == "health": current["smart_status"]["passed"] = False
            else: current["scsi_protection_type"] = 1
            q = Queue([reply(scsi(4, [SCSI_CAUSES[1]])), reply(), reply(current)]); p = linux_discovery.Probe(q)
            p.smart(device()); _obj, issues = p.smart(device())
            self.assertTrue(any("Required SMART evidence unresolved:" in item for item in issues), fault)
            self.assertFalse(p._smart_routes)
            self.assertFalse(p.last_smart_recovered)
            self.assertEqual(sum("-a" in argv for argv in q.history), 2)

    def test_cached_route_can_observe_a_new_own_test_record_without_losing_old_history(self):
        latest = capture("scsi_hdd_pi", "latest")
        q = Queue([reply(scsi(4, [SCSI_CAUSES[1]])), reply(), reply(latest)]); p = linux_discovery.Probe(q)
        p.smart(device()); obj, issues = p.smart(device())
        self.assertEqual(issues, [])
        self.assertEqual(obj["scsi_self_test_0"]["power_on_time"]["hours"], 49051)

    def test_a_zero_exit_status_cannot_hide_a_failed_cached_selftest_record(self):
        bad = scsi(); bad["scsi_self_test_0"]["result"]["value"] = 3
        q = Queue([reply(scsi(4, [SCSI_CAUSES[1]])), reply(), reply(bad)]); p = linux_discovery.Probe(q)
        p.smart(device()); _obj, issues = p.smart(device())
        self.assertTrue(any("self-test failure history" in item for item in issues))
        self.assertFalse(p._smart_routes)

    def test_cached_scsi_history_must_retain_observed_records(self):
        original = parsed(capture("scsi_hdd_pi", "latest"))
        replaced = copy.deepcopy(original)
        replaced["scsi_self_test_1"]["power_on_time"]["hours"] = 123
        self.assertIn("history", disk_health.scsi_core_evidence_error(original, replaced, continuing=True))

    def test_full_scsi_log_may_evict_only_its_oldest_record_after_one_new_test(self):
        original = parsed(scsi())
        template = original["scsi_self_test_0"]
        for i in range(20):
            original["scsi_self_test_" + str(i)] = copy.deepcopy(template)
            original["scsi_self_test_" + str(i)]["power_on_time"]["hours"] = 100 - i
        current = copy.deepcopy(original)
        for i in range(1, 20):
            current["scsi_self_test_" + str(i)] = copy.deepcopy(original["scsi_self_test_" + str(i - 1)])
        current["scsi_self_test_0"]["power_on_time"]["hours"] = 101
        self.assertEqual(disk_health.scsi_core_evidence_error(original, current, continuing=True), "")

    def test_unchanged_generic_status4_is_investigated_but_never_declared_harmless(self):
        q = Queue([reply(scsi(4)), reply(), reply(scsi(4))]); p = linux_discovery.Probe(q)
        obj, issues = p.smart(device())
        self.assertIn("a command failed", issues)
        self.assertEqual(obj["smartctl"]["exit_status"], 4)
        self.assertFalse(p.last_smart_recovered)
        self.assertFalse(p._smart_routes)
        self.assertIn("scsiioctl,2", q.history[-1])
        self.assertEqual(len(q.history), 3)

    def test_expanded_diagnostic_can_identify_previously_hidden_optional_cause(self):
        q = Queue([reply(scsi(4)), reply(), reply(scsi(4, [SCSI_CAUSES[1]]))]); p = linux_discovery.Probe(q)
        _obj, issues = p.smart(device())
        self.assertEqual(issues, [])
        self.assertTrue(p.last_smart_recovered)

    def test_expanded_trace_with_changed_identity_cannot_explain_original_failure(self):
        trace = scsi(4, [SCSI_CAUSES[1]]); trace["serial_number"] = "REPLACED"
        q = Queue([reply(scsi(4)), reply(), reply(trace)]); p = linux_discovery.Probe(q)
        _obj, issues = p.smart(device())
        self.assertIn("a command failed", issues)
        self.assertFalse(p.last_smart_recovered)

    def test_core_failure_is_retained_and_is_not_retried_indefinitely(self):
        for flags in ({"truncated": True}, {"stderr": "Permission denied"}):
            q = Queue([reply(scsi(4, [SCSI_CAUSES[1]])), reply(**flags)]); p = linux_discovery.Probe(q)
            _obj, issues = p.smart(device())
            self.assertIn("a command failed", issues)
            self.assertFalse(p.last_smart_recovered)
            self.assertEqual(len(q.history), 2)

    def test_interruption_of_core_or_expanded_trace_never_uses_partial_evidence(self):
        for trace in (False, True):
            for flag in ("timed_out", "interrupted"):
                items = [reply(scsi(4))] if trace else [reply(scsi(4, [SCSI_CAUSES[1]]))]
                if trace: items.append(reply())
                items.append(reply(**{flag: True}))
                q = Queue(items); p = linux_discovery.Probe(q)
                with self.assertRaises(runtime_errors.Cancelled): p.smart(device())
                self.assertFalse(p.last_smart_recovered)

    def test_recovery_does_not_override_active_or_unknown_current_scsi_activity(self):
        unknown = models.CommandResult(["sg_requests"], 0, "not a sense response")
        q = Queue([reply(scsi(4, [SCSI_CAUSES[1]])), reply()], sense=unknown); p = linux_discovery.Probe(q)
        _obj, issues = p.smart(device())
        self.assertTrue(any("SCSI idle state unresolved:" in item for item in issues))


if __name__ == "__main__":
    unittest.main()
