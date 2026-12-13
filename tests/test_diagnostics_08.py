"""0.8 diagnostics regression: synthetic response injections, never disks.

Native strings/shapes follow smartmontools scsiprint/ataprint, source revision
5716 (2025), and the supplied field observations. Synthetic test identities are
not supported-model rules. Recorded field tests are kept in test_field_06.
"""
import copy
import dataclasses
import io
import json
import unittest
from unittest import mock
from disktest_core import execution_flow, health_observation
from disktest_core import command_builders
from disktest_core import command_contracts
from disktest_core import command_output
from disktest_core import disk_health
from disktest_core import linux_discovery
from disktest_core import models
from disktest_core import runtime_errors
from disktest_core import simulation
from disktest_core import storage_state

from test_smart_recovery_051 import evidence, result, synthetic_device, QueueRunner
from test_recovery_06 import scsi, reply, parsed, device as scsi_device, Queue
from test_evidence_07 import session


class ScsiHealth08(unittest.TestCase):
    def test_unknown_defect_list_bytes_never_become_count(self):
        for length in (1, 8, 520, 65536):
            obj = scsi()
            obj.pop("scsi_grown_defect_list", None)
            obj["smartctl"]["output"] += ["Grown defect list length=%s bytes [unknown number of elements]" % length]
            health = health_observation.decode_health(obj)
            self.assertNotIn("scsi_grown_defect_list", health)
            self.assertTrue(health["scsi_grown_defect_unknown"])
            self.assertEqual(health["scsi_grown_defect_bytes"], length)
            failures, reviews = disk_health.absolute_health(health)
            self.assertFalse(failures)
            self.assertTrue(any("bytes are not defects" in item for item in reviews))

    def test_conflicting_defect_native_and_numeric_report_invalid(self):
        obj = scsi()
        obj["scsi_grown_defect_list"] = 1
        obj["smartctl"]["output"] += ["Grown defect list length=1 bytes [unknown number of elements]"]
        health = health_observation.decode_health(obj)
        self.assertNotIn("scsi_grown_defect_list", health)
        self.assertTrue(health["invalid"])

    def test_wear_pending_and_nonmedium_keep_units(self):
        obj = scsi()
        obj.update(scsi_percentage_used_endurance_indicator=1,
                   scsi_pending_defects={"count": 0, "table": []})
        obj["smartctl"]["output"] = [line for line in obj["smartctl"]["output"] if not line.strip().startswith("Non-medium error count:")]
        obj["smartctl"]["output"] += ["Non-medium error count: 518"]
        h = health_observation.decode_health(obj)
        self.assertEqual(h["scsi_percentage_used_endurance_indicator"], 1)
        self.assertEqual(h["scsi_pending_defects"], 0)
        self.assertEqual(h["scsi_non_medium_errors"], 518)
        self.assertNotIn("scsi_uncorrected_verify", h) if "verify" not in obj.get("scsi_error_counter_log", {}) else None

    def test_pending_count_is_current_unacceptable_condition(self):
        h = health_observation.decode_health({"scsi_pending_defects": {"count": 2}, "smart_status": {"passed": True}})
        self.assertTrue(any("pending defects=2" in item for item in disk_health.absolute_health(h)[0]))

    def test_malformed_counts_are_unknown_not_zero(self):
        for value in (False, -1, "0", 0.0, None, [], {}):
            for name in ("scsi_pending_defects", "scsi_percentage_used_endurance_indicator"):
                obj = {name: {"count": value} if name == "scsi_pending_defects" else value}
                h = health_observation.decode_health(obj)
                self.assertNotIn(name, h)
                self.assertTrue(h["invalid"])

    def test_native_nonmedium_label_is_anchored_and_contradictions_rejected(self):
        obj = {"smartctl": {"output": ["old text Non-medium error count: 10 garbage"]}}
        self.assertNotIn("scsi_non_medium_errors", health_observation.decode_health(obj))
        obj["smartctl"]["output"] = ["Non-medium error count: 10", "Non-medium error count: 11"]
        self.assertTrue(health_observation.decode_health(obj)["invalid"])

    def test_undocumented_nonmedium_json_keys_do_not_invent_telemetry(self):
        for key in ("scsi_non_medium_errors", "scsi_non_medium_error_count"):
            for value in (0, 58888, False, "0", None):
                self.assertNotIn("scsi_non_medium_errors", health_observation.decode_health({key: value}))

    def test_newer_normalized_wear_requires_matching_alias(self):
        obj = {"endurance_used": {"current_percent": 1}, "scsi_percentage_used_endurance_indicator": 1}
        self.assertEqual(health_observation.decode_health(obj)["endurance_used"], 1)
        obj["endurance_used"]["current_percent"] = 2
        self.assertTrue(health_observation.decode_health(obj)["invalid"])
        self.assertNotIn("endurance_used", health_observation.decode_health(obj))

    def test_nvme_normalized_alias_mismatch_is_not_overwritten(self):
        obj = {"nvme_smart_health_information_log": {"percentage_used": 5, "available_spare": 99},
               "endurance_used": {"current_percent": 6}, "spare_available": {"current_percent": 100}}
        h = health_observation.decode_health(obj)
        self.assertEqual(h["percentage_used"], 5)
        self.assertEqual(h["available_spare"], 99)
        self.assertEqual(len(h["invalid"]), 2)

    def test_stable_nonmedium_count_does_not_fail_drive(self):
        h = health_observation.decode_health({"smart_status": {"passed": True}, "smartctl": {"output": ["Non-medium error count: 58888"]}})
        self.assertEqual(disk_health.compare_health(h, h), ([], []))

    def test_new_nonmedium_count_requires_investigation_not_media_fail(self):
        h = health_observation.decode_health({"smart_status": {"passed": True}, "smartctl": {"output": ["Non-medium error count: 58888"]}})
        after = dict(h, scsi_non_medium_errors=58898)
        failures, warnings = disk_health.compare_health(h, after)
        self.assertFalse(failures)
        self.assertTrue(any("non-medium errors increased" in item for item in warnings))

    def test_counter_reset_and_missing_never_silently_clear(self):
        h = {"passed": True, "attributes": {}, "scsi_non_medium_errors": 10, "endurance_used": 5}
        for after in ({"passed": True, "attributes": {}}, dict(h, scsi_non_medium_errors=0), dict(h, endurance_used=0)):
            failures, warnings = disk_health.compare_health(h, after)
            self.assertFalse(failures)
            self.assertTrue(warnings)

    def test_worn_scsi_media_gets_acceptance_review(self):
        h = health_observation.decode_health({"smart_status": {"passed": True}, "scsi_percentage_used_endurance_indicator": 100})
        failures, warnings = disk_health.absolute_health(h)
        self.assertFalse(failures)
        self.assertTrue(any("endurance" in item for item in warnings))
        self.assertFalse(any("NVMe" in item for item in warnings))

    def test_unknown_metric_remains_visible_in_comparison(self):
        h = {"scsi_grown_defect_unknown": True, "scsi_grown_defect_bytes": 1,
             "scsi_pending_defects": 0, "scsi_non_medium_errors": 518, "scsi_percentage_used_endurance_indicator": 1}
        names = [row[0] for row in disk_health.health_comparison_rows(h, h)]
        self.assertIn("Grown count unknown", names)
        self.assertIn("Non-medium errors", names)
        self.assertIn("SCSI wear used %", names)


class SmartSupplementary08(unittest.TestCase):
    CAUSES = ("Write SCT (Get) Feature Control Command failed: scsi error aborted command",
              "Read SMART Selective Self-test Log failed: scsi error aborted command")

    def test_known_read_only_query_failures_recover_clean_required_evidence(self):
        for cause in self.CAUSES:
            for code in (0, 4):
                first = evidence(code, [cause])
                runner = QueueRunner([result(first), result(evidence())])
                probe = linux_discovery.Probe(runner)
                obj, issues = probe.smart(synthetic_device())
                self.assertFalse(issues)
                self.assertFalse(probe.last_smart_findings)
                self.assertTrue(probe.last_smart_recovered)
                self.assertEqual(len(runner.history), 2)
                self.assertEqual(runner.history[1], command_builders.smart_command(synthetic_device(), core=True))
                self.assertNotIn("-x", runner.history[1])
                self.assertNotIn("-l selective", " ".join(runner.history[1]))

    def test_unrecognized_combined_codes_transport_checksum_cannot_clear(self):
        cause = self.CAUSES[0]
        for code in (1, 2, 5, 6, 8, 12, 20, 68, 132, 256, -2):
            obj = evidence(code, [cause])
            self.assertFalse(disk_health.supplementary_smart_cause(obj, result(obj)))
        for other in ("Input/output error", "invalid SMART checksum", "Permission denied", "Transport timeout", "Unclassified diagnostic failure"):
            obj = evidence(4, [cause, other])
            self.assertFalse(disk_health.supplementary_smart_cause(obj, result(obj)))

    def test_get_and_set_are_never_equivalent(self):
        obj = evidence(4, ["Write SCT (Set) Feature Control Command failed: scsi error aborted command"])
        self.assertFalse(disk_health.supplementary_smart_cause(obj, result(obj)))

    def test_incomplete_core_keeps_original_error(self):
        for status in (0, 4):
            with self.subTest(status=status):
                core = evidence()
                core.pop("serial_number")
                runner = QueueRunner([result(evidence(status, [self.CAUSES[0]])), result(core)])
                probe = linux_discovery.Probe(runner)
                obj, issues = probe.smart(synthetic_device())
                self.assertTrue(issues)
                self.assertIn("H-DIAGNOSTIC-COMMAND", [finding.code for finding in probe.last_smart_findings])
                self.assertEqual(obj["smartctl"]["exit_status"], status)
                if status == 4:
                    self.assertIn("a command failed", issues)

    def test_historical_native_test_table_is_not_query_failure(self):
        obj = evidence(0)
        obj["smartctl"]["output"] += ["# 1 Extended offline Completed: read failure 90% 123 456"]
        self.assertFalse(command_output.smart_diagnostic_lines(obj, result(obj)))
        obj["smartctl"]["output"] += ["1 mandatory query failed"]
        self.assertTrue(command_output.smart_diagnostic_lines(obj, result(obj)))
        obj["smartctl"]["messages"] += [{"string": "1 mandatory query failed", "severity": "error"}]
        self.assertTrue(command_output.smart_diagnostic_lines(obj, result(obj)))

    def test_glist_missing_is_specific_not_generic_io_failure(self):
        obj = scsi(4, ["Read defect list (12) Failed: Defect list not found"])
        self.assertTrue(disk_health.supplementary_smart_cause(parsed(obj), reply(obj)))
        obj["smartctl"]["output"] += ["SCSI INQUIRY failed: Input/output error"]
        self.assertFalse(disk_health.supplementary_smart_cause(parsed(obj), reply(obj)))

    def test_external_private_unknown_marker_is_not_trusted(self):
        obj = evidence()
        obj["_disktest_grown_defect_unknown"] = 1
        self.assertNotIn("_disktest_grown_defect_unknown", disk_health.smart_response(result(obj)))


class Kernel08(unittest.TestCase):
    def device(self):
        return models.Device("/dev/sdh", kname="sdh", protocol="scsi", serial="SYNTHETIC-KERNEL",
                        sys_path="/sys/devices/pci0000:00/0000:03:00.0/host6/target6:0:8/6:0:8:0/block/sdh",
                        controller="/sys/devices/pci0000:00/0000:03:00.0")

    def test_hung_task_guidance_is_not_a_fault_but_actual_stall_is(self):
        help_line = '"echo 0 > /proc/sys/kernel/hung_task_timeout_secs" disables this message.'
        self.assertFalse(storage_state.kernel_fault_line(help_line))
        self.assertEqual(storage_state.kernel_event_scope(help_line, self.device()), "boilerplate")
        self.assertTrue(storage_state.kernel_fault_line("INFO: task dd:3276 blocked for more than 120 seconds."))
        combined = "INFO: task dd:3276 blocked for more than 120 seconds.\n" + help_line
        self.assertTrue(storage_state.kernel_fault_line(combined))
        self.assertNotEqual(storage_state.kernel_event_scope(combined, self.device()), "boilerplate")

    def test_neighbour_error_on_same_hba_is_other_not_shared(self):
        line = "0000:03:00.0 sd 6:0:6:0: [sdf] I/O error, sector 7499401232 op DISCARD"
        self.assertEqual(storage_state.kernel_event_scope(line, self.device()), "other")

    def test_controller_wide_fault_still_affects_selected_path(self):
        line = "0000:03:00.0 controller reset failed while serving sdf"
        self.assertEqual(storage_state.kernel_event_scope(line, self.device()), "shared")

    def test_target_names_and_partitions_are_bounded_tokens(self):
        dev = self.device()
        self.assertEqual(storage_state.kernel_event_scope("sdh1: I/O error", dev), "target")
        self.assertEqual(storage_state.kernel_event_scope("sdha: I/O error", dev), "other")
        self.assertEqual(storage_state.kernel_event_scope("sd 6:0:8:0: READ failed", dev), "target")
        self.assertEqual(storage_state.kernel_event_scope("sd 6:0:80:0: READ failed", dev), "other")

    def test_json_interval_filters_boot_and_monotonic(self):
        rows = [dict(MESSAGE="sdh I/O error", _BOOT_ID="a"*32, __MONOTONIC_TIMESTAMP="99", __CURSOR="old"),
                dict(MESSAGE="sdh I/O error", _BOOT_ID="b"*32, __MONOTONIC_TIMESTAMP="101", __CURSOR="differentboot"),
                dict(MESSAGE="sdh I/O error\nSense Key: Medium Error\nCDB: Read", _BOOT_ID="a"*32, __MONOTONIC_TIMESTAMP="101", __CURSOR="current")]
        records, gaps = storage_state.kernel_records("\n".join(json.dumps(row) for row in rows), "a"*32, 100, True)
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["cursor"], "current")
        self.assertIn("Sense Key", records[0]["message"])
        self.assertTrue(gaps)

    def test_malformed_journal_field_does_not_gain_current_timestamp(self):
        for stamp in (None, False, 4.0, 4, "NaN", "-1", "1e10"):
            records, gaps = storage_state.kernel_records(json.dumps({"MESSAGE":"sdh I/O error", "__MONOTONIC_TIMESTAMP":stamp}), structured=True)
            self.assertFalse(records)
            self.assertTrue(gaps)
        for text in ('{"MESSAGE":"ok","MESSAGE":"error","__MONOTONIC_TIMESTAMP":"4"}', '[]', '{'):
            records, gaps = storage_state.kernel_records(text, structured=True)
            self.assertFalse(records)
            self.assertTrue(gaps)

    def test_other_events_and_boilerplate_do_not_change_success_disposition(self):
        out, runner, text, ex = session()
        ex.device.kname, ex.device.path = "sdh", "/dev/sdh"
        ex.kernel_epoch = ex.device.identity()
        runner.simulated = False
        lines = 'sdf: I/O error, sector 123 op DISCARD\n"echo 0 > /proc/sys/kernel/hung_task_timeout_secs" disables this message.\n'
        with mock.patch.object(ex, "optional", return_value=models.CommandResult(["journalctl"], 0, lines)):
            ex.kernel_evidence()
        self.assertTrue(ex.conclude().startswith("PASS"))
        self.assertTrue(any(item["state"] == "not-applicable" for item in ex.outcome.findings))

    def test_actual_target_fault_holds_connection_not_claims_media_failure(self):
        out, runner, text, ex = session()
        ex.device.kname = "sdz"
        ex.device.path = "/dev/sdz"
        ex.kernel_epoch = ex.device.identity()
        runner.simulated = False
        with mock.patch.object(ex, "optional", return_value=models.CommandResult(["journalctl"], 0, "sdz: I/O error\n")):
            ex.kernel_evidence()
        self.assertEqual(ex.conclude(), "DISKTEST ERROR — CONNECTION")
        self.assertFalse(ex.outcome.media_failed)

    def test_repeated_kernel_read_does_not_duplicate_findings(self):
        out, runner, text, ex = session()
        runner.simulated = False
        with mock.patch.object(ex, "optional", return_value=models.CommandResult(["journalctl"], 0, "sdf: I/O error\n")):
            ex.kernel_evidence()
            total = len(ex.outcome.findings)
            ex.kernel_evidence()
        self.assertEqual(len(ex.outcome.findings), total)


class ScopedAssessment08(unittest.TestCase):
    @staticmethod
    def captured_equivalent(ex, notice):
        """Supply explicit synthetic provenance, not an unexplained status-zero dict."""
        argv = command_builders.fio_commands(ex.device, ex.device.path, 0, ex.device.logical, "read")[0][0]
        original = ["--ioengine=libaio" if item.startswith("--ioengine=") else item for item in argv]
        failed = ex.runner.command_finished(models.CommandResult(original, 1,
            stderr="fio: libaio: io_setup failed: Function not implemented"), ex.runner.command_started(original))
        finding = ex.finding("capability", notice, evidence=dict(command_contracts.command_evidence(failed), notice=notice))
        route = ex.recovery.route("read-engine", failed, ex.evidence.target.epoch)
        document = {"jobs": [{"error": 0, "read": {"io_bytes": ex.device.logical}, "write": {"io_bytes": 0}}]}
        alternative = ex.recovery.dispatch(route, argv, lambda: ex.runner.command_finished(
            models.CommandResult(argv, 0, json.dumps(document)), ex.runner.command_started(argv)))
        return finding, dict(command_contracts.command_evidence(alternative), remedy="compatibility", range_start=0, range_bytes=ex.device.logical)

    def before_post(self, notice):
        # An equivalent fio read is material work. Preserve the original
        # closure test with a genuinely subsequent final observation.
        observations = []
        original = execution_flow.Execution.post

        def post(flow):
            flow.outcome.warnings.append(notice)
            finding, proof = self.captured_equivalent(flow, notice)
            self.assertIn(notice, flow.open_notices())
            self.assertFalse(flow.conclude().startswith("PASS"))
            flow.resolve_finding(finding, "Equivalent required evidence collected", proof)
            observations.append(finding)
            original(flow)

        with mock.patch.object(execution_flow.Execution, "post", post):
            out, _, _, flow = session()
        self.assertTrue(flow.evidence.current_post())
        return out, flow, observations[0]

    def test_equivalent_work_after_post_prevents_release_even_when_notice_closed(self):
        out, _, _, flow = session()
        notice = "Known optional command incompatibility"
        out.warnings.append(notice)
        finding, proof = self.captured_equivalent(flow, notice)
        flow.resolve_finding(finding, "Equivalent observation captured too late", proof)
        self.assertIn("post", flow.missing_requirements())
        self.assertFalse(flow.conclude().startswith("PASS"))

    def test_resolved_event_retained_without_false_hold(self):
        notice = "Known optional command incompatibility"
        out, ex, finding = self.before_post(notice)
        self.assertTrue(ex.conclude().startswith("PASS"))
        self.assertEqual(len(finding["events"]), 2)
        self.assertIn(notice, out.warnings)

    def test_closure_never_hides_different_notice_or_missing_required_coverage(self):
        out, runner, text, ex = session()
        out.warnings += ["Known optional issue", "Different unexplained problem"]
        f, proof = self.captured_equivalent(ex, "Known optional issue")
        ex.resolve_finding(f, "Proven equivalent", proof)
        self.assertEqual(ex.conclude(), "DISKTEST ERROR — INCOMPLETE")
        out, runner, text, ex = session(step_overrides={"zero": "off"})
        self.assertEqual(ex.conclude(), "DISKTEST ERROR — INCOMPLETE")
        self.assertIn("zero", out.required_missing)

    def test_evidenced_closed_notice_does_not_block_already_approved_detach(self):
        notice = "Optional command capability resolved with equivalent evidence"
        out, ex, finding = self.before_post(notice)
        ex.required_steps.add("remove")
        self.assertEqual(ex.open_notices(), [])
        with mock.patch.object(ex, "detach") as detach:
            ex.approved_detach()
        detach.assert_called_once_with()
        self.assertIn(notice, out.warnings)
        self.assertEqual(len(finding["events"]), 2)
        self.assertIn("remove", ex.missing_requirements())

    def test_unresolved_or_required_evidence_still_prevents_detach(self):
        for defect in ("failure", "limitation", "coverage", "finding", "media_failed", "path_fault", "thermal_fault", "stopped_unsafe"):
            with self.subTest(defect=defect):
                out, runner, text, ex = session(**({"step_overrides": {"zero": "off"}} if defect == "coverage" else {}))
                notice = "Optional resolved notice"
                out.warnings.append(notice)
                finding, proof = self.captured_equivalent(ex, notice)
                ex.resolve_finding(finding, "Equivalent observation retained", proof)
                ex.required_steps.add("remove")
                if defect == "failure":
                    out.failures.append("Different outstanding failure")
                elif defect == "limitation":
                    out.limitations.append("Required health evidence still missing")
                elif defect == "coverage":
                    self.assertIn("zero", ex.missing_requirements())
                elif defect == "finding":
                    ex.finding("required", "Unresolved required issue")
                else:
                    setattr(out, defect, True)
                with mock.patch.object(ex, "detach") as detach, self.assertRaises(runtime_errors.CheckError):
                    ex.approved_detach()
                detach.assert_not_called()

    def test_closed_notice_does_not_grant_removal_authorization(self):
        out, runner, text, ex = session()
        notice = "Optional resolved notice"
        out.warnings.append(notice)
        finding, proof = self.captured_equivalent(ex, notice)
        ex.resolve_finding(finding, "Equivalent observation retained", proof)
        before = list(runner.history)
        for remove, confirmed, slot in (("none", False, ""), ("scsi", False, "bay 3"), ("scsi", True, "")):
            with self.subTest(remove=remove, confirmed=confirmed, slot=slot):
                ex.config.remove, ex.config.hotplug_confirmed, ex.config.slot = remove, confirmed, slot
                with mock.patch.object(ex, "gate") as gate, self.assertRaises(runtime_errors.CheckError):
                    ex.approved_detach()
                gate.assert_not_called()
                self.assertEqual(runner.history, before)

    def test_unknown_finding_state_cannot_be_pass(self):
        out, runner, text, ex = session()
        with self.assertRaisesRegex(runtime_errors.CheckError, "lifecycle state"):
            ex.finding("required", "Unexpected state", state="mistyped-resolved")

    def test_safe_read_capability_rejection_allows_independent_final_health(self):
        class NoRead(simulation.SimRunner):
            def command_finished(self, result, provenance):
                argv = result.argv
                if argv[0] == "dd" and "of=/dev/null" in argv:
                    result = dataclasses.replace(result, returncode=1, stdout="", stderr="dd: invalid argument: direct I/O not supported")
                if argv[0] == "fio" and "--rw=read" in argv:
                    result = dataclasses.replace(result, returncode=1, stdout="", stderr="fio: unknown option --readonly")
                return super().command_finished(result, provenance)
        out, runner, text, ex = session("sata-ssd", runner_class=NoRead)
        self.assertIn("post", out.completed)
        self.assertIn("read", out.required_missing)
        self.assertEqual(out.verdict, "DISKTEST ERROR — INCOMPLETE")
        self.assertIn("continuing independent", text.lower())

    def test_capability_error_during_write_never_retried_or_continued(self):
        class BadWrite(simulation.SimRunner):
            def run(self, argv, *args, **kwargs):
                result = super().run(argv, *args, **kwargs)
                if argv[0] == "dd" and "if=/dev/zero" in argv:
                    return dataclasses.replace(result, returncode=1, stdout="", stderr="dd: Invalid argument")
                return result
        out, runner, text, ex = session(runner_class=BadWrite)
        self.assertFalse(out.verdict.startswith("PASS"))
        self.assertEqual(sum("if=/dev/zero" in a for a in runner.history), 1)
        self.assertNotIn("zero", out.completed)
        self.assertEqual(out.full_written_bytes, 0)

    def test_bounded_scope_continuation_does_not_accept_timeout(self):
        out, runner, text, ex = session()
        step = models.Step("read", "Read", effect="read", required=True)
        ex.last_result = models.CommandResult(["dd"], 1, stderr="Invalid argument", timed_out=True)
        self.assertFalse(ex.continue_independent_after(step, runtime_errors.CheckError("test")))

    def test_illegal_closure_state_is_rejected(self):
        out, runner, text, ex = session()
        f = ex.finding("test", "fault")
        with self.assertRaises(runtime_errors.CheckError):
            ex.resolve_finding(f, "", state="resolved")
        with self.assertRaises(runtime_errors.CheckError):
            ex.resolve_finding(f, "unproven", state="force-pass")

if __name__ == "__main__":
    unittest.main()
