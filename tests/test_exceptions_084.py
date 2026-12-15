"""Scoped diagnostic continuation through real admission and execution logic.

All topology and command responses are explicitly synthetic. Initial discovery
starts with unknown command-set protocol, as the production Linux probe does.
No native subprocess or physical block device is opened by these tests.
"""
import copy
import io
import unittest
from unittest import mock

import json
import subprocess
from disktest import health_observation
from disktest import admission
from disktest import constants
from disktest import execution_flow
from disktest import models
from disktest import operation_catalog
from disktest import operator_review
from disktest import plan_model
from disktest import runtime_errors
from disktest import simulation
from disktest import terminal_ui
from disktest import text_formatting
from support.exceptions import NativeShapeProbe, setup


def grant(device, config, now=None):
    return admission.grant_exception(device, config, operation_catalog.DIAGNOSTIC_EXCEPTION, "QO-SYNTHETIC-084",
        "Synthetic operator authorizes host work with unavailable health evidence", True,
        device.serial + " QO-SYNTHETIC-084", now=now)


class DiagnosticException084(unittest.TestCase):
    def setUp(self):
        self.native = mock.patch.object(subprocess, "Popen", side_effect=AssertionError("Native subprocess forbidden"))
        self.native.start()
        self.addCleanup(self.native.stop)

    def test_wrapped_native_diagnostic_does_not_block_the_single_choice_record(self):
        for separator in ("\n", "\t"):
            message = "Read SMART page failed" + separator + "Command unsupported"
            def wrapped(argv, obj, runner):
                obj["smartctl"]["messages"] = [{"string": message, "severity": "error"}]
                return obj
            device, config, runner, probe, ui = setup("diagnostic-command-gap", query_transform=wrapped)
            with self.subTest(separator=repr(separator)):
                self.assertIn(message, device.diagnostic_gap["diagnostics"])
                preview = operator_review.exception_preview(device, config)
                self.assertIsNotNone(preview)
                approved = operator_review.accept_exception_preview(device, config, preview, ui, answer="yes")
                self.assertFalse(config.exceptions)
                record = approved.exceptions[0]
                self.assertTrue(record["reason"].isprintable())
                self.assertIn(text_formatting.safe_text(message), record["reason"])
                self.assertEqual(record["confirmation_method"], "yes-no")
                result = execution_flow.Execution(device, approved, runner, probe, ui).execute()
                self.assertEqual(result.full_written_bytes, device.size)
                self.assertEqual(result.verdict, "DISKTEST ERROR — INCOMPLETE")

    def test_first_discovery_recovers_current_activity_independently_of_missing_health(self):
        for scenario, smart_queries in (("diagnostic-gap", 1), ("diagnostic-command-gap", 2)):
            with self.subTest(scenario=scenario):
                device, config, runner, probe, _ = setup(scenario)
                self.assertEqual(device.protocol, "scsi")
                self.assertIs(device.selftest_active, False)
                self.assertTrue(device.diagnostic_gap)
                self.assertEqual([a[0] for a in runner.history].count("smartctl"), smart_queries)
                self.assertIn("sg_requests", [a[0] for a in runner.history])
                self.assertEqual([f.code for f in admission.exception_candidates(device, config)], [operation_catalog.DIAGNOSTIC_EXCEPTION])
                self.assertTrue(probe.last_smart_issues if scenario.endswith("command-gap") else not probe.last_smart_issues)

    def test_unchanged_missing_health_alone_allows_full_read_without_exception(self):
        device, config, runner, probe, ui = setup()
        result = execution_flow.Execution(device, config, runner, probe, ui).execute()
        self.assertEqual(result.read_bytes, device.size, ui.stream.getvalue())
        self.assertEqual(result.written_bytes, 0)
        self.assertEqual(runner.payload_mutations, 0)
        self.assertIn("zero", result.required_missing)
        self.assertIn("short", result.required_missing)
        self.assertIsNone(result.final_health["passed"])
        self.assertEqual(result.verdict, "DISKTEST ERROR — INCOMPLETE")

    def test_unknown_command_gap_does_not_silently_authorize_read_or_write(self):
        device, config, runner, probe, ui = setup("diagnostic-command-gap", allow_destructive=True, yes=True)
        result = execution_flow.Execution(device, config, runner, probe, ui).execute()
        self.assertEqual(result.read_bytes, 0)
        self.assertEqual(result.written_bytes, 0)
        self.assertEqual(runner.payload_mutations, 0)
        self.assertFalse(result.verdict.startswith("PASS"))

    def test_double_confirmed_host_work_completes_without_erasing_qualification_gap(self):
        for scenario in ("diagnostic-gap", "diagnostic-command-gap"):
            with self.subTest(scenario=scenario):
                device, config, runner, probe, ui = setup(scenario, allow_destructive=True)
                grant(device, config)
                plan_model.approve_plan(device, config)
                result = execution_flow.Execution(device, config, runner, probe, ui).execute()
                self.assertEqual(result.full_written_bytes, device.size, ui.stream.getvalue())
                self.assertEqual(result.persisted_bytes, device.size)
                self.assertEqual(result.compared_bytes, constants.GIB)
                expected = ("BLOCKED — REQUIRED EVIDENCE OR ACCEPTANCE" if scenario == "diagnostic-gap"
                            else "DISKTEST ERROR — INCOMPLETE")
                self.assertEqual(result.verdict, expected)
                self.assertIn("short", result.required_missing)
                self.assertTrue(result.limitations)
                self.assertFalse(any(a[0] == "smartctl" and "-t" in a or a[0] == "blkdiscard" for a in runner.history))
                self.assertEqual(config._exception_activation, {})

    def test_same_contract_reaches_ssd_read_and_samples_without_internal_test_credit(self):
        def missing(obj):
            obj.pop("smart_status", None)
            return obj
        device, config, runner, probe, ui = setup("sata-ssd", missing, allow_destructive=True)
        limited = plan_model.build_plan(device, config)
        self.assertEqual(plan_model.plan_name(plan_model.derive_policy(device, config).profile, device, limited),
                         "SSD procedure - limited coverage")
        grant(device, config)
        plan_model.approve_plan(device, config)
        result = execution_flow.Execution(device, config, runner, probe, ui).execute()
        self.assertEqual(result.read_bytes, device.size, ui.stream.getvalue())
        # On this deliberately tiny disk the two samples overlap. Coverage is
        # the unique union, leaving only the initial one-MiB prefix untouched.
        self.assertEqual(result.written_bytes, device.size - constants.MIB)
        self.assertEqual(result.compared_bytes, device.size - constants.MIB)
        self.assertEqual(result.verdict, "BLOCKED — REQUIRED EVIDENCE OR ACCEPTANCE")
        self.assertNotIn("short", result.completed)
        self.assertEqual(plan_model.plan_name(plan_model.derive_policy(device, config).profile, device, plan_model.build_plan(device, config)),
                         "SSD procedure - verified sample writes and full read")

    def test_no_generic_yes_or_wrong_second_confirmation_grants_scope(self):
        device, config, _, _, _ = setup(yes=True, allow_destructive=True)
        for acknowledged, confirmation in ((False, device.serial + " QO-X"), (True, ""), (True, "WRONG QO-X")):
            with self.subTest(acknowledged=acknowledged, confirmation=confirmation), self.assertRaises(runtime_errors.CheckError):
                admission.grant_exception(device, config, operation_catalog.DIAGNOSTIC_EXCEPTION, "QO-X", "Synthetic reason",
                                   acknowledged, confirmation)
        self.assertEqual(config.exceptions, [])

    def test_hpe_exception_keeps_missing_health_selftest_detach_and_discard_checks(self):
        device, config, runner, probe, ui = setup(brand="HPE", allow_destructive=True, discard=True, remove="scsi")
        grant(device, config)
        keys = {step.key for step in plan_model.build_plan(device, config)}
        self.assertTrue({"prepare", "front", "tail", "read", "teardown"} <= keys)
        self.assertTrue(keys.isdisjoint({"zero", "short", "long", "discard", "remove"}))
        result = execution_flow.Execution(device, config, runner, probe, ui).execute()
        self.assertEqual(result.read_bytes, device.size, ui.stream.getvalue())
        self.assertGreater(result.written_bytes, 0)
        self.assertEqual(result.full_written_bytes, 0)
        self.assertEqual(result.verdict, "DISKTEST ERROR — INCOMPLETE")

    def test_unknown_or_active_sense_never_becomes_an_override(self):
        for state in ("active", "unknown"):
            ui = terminal_ui.UI("never", io.StringIO())
            runner = simulation.SimRunner("diagnostic-gap", ui)
            original = runner.run
            def respond(argv, **kwargs):
                if argv[0] == "sg_requests":
                    if state == "active":
                        runner.selftest_active = True
                        return original(argv, **kwargs)
                    return models.CommandResult(argv, 0, "SYNTHETIC malformed sense")
                return original(argv, **kwargs)
            runner.run = respond
            probe = NativeShapeProbe(runner, ui)
            device = probe.discover(runner.device.path, False)
            with self.subTest(state=state):
                self.assertFalse(device.diagnostic_gap)
                self.assertEqual(admission.exception_candidates(device, models.Config()), [])

    def test_missing_smart_program_cannot_infer_native_protocol_from_transport(self):
        ui = terminal_ui.UI("never", io.StringIO())
        runner = simulation.SimRunner("diagnostic-gap", ui)
        runner.available = lambda name: name != "smartctl"
        probe = NativeShapeProbe(runner, ui)
        device = probe.discover(runner.device.path, False)
        self.assertEqual(device.protocol, "unknown")
        self.assertFalse(device.diagnostic_gap)
        self.assertEqual(admission.exception_candidates(device, models.Config()), [])
        self.assertFalse(any(a[0] == "sg_requests" for a in runner.history))

    def test_identity_or_geometry_contradiction_never_gets_activity_or_override(self):
        for changed in ("serial_number", "capacity"):
            def mismatch(obj):
                if changed == "capacity": obj["user_capacity"]["bytes"] += 512
                else: obj[changed] = "OTHER-SYNTHETIC-TARGET"
                return obj
            device, config, runner, _, _ = setup(telemetry=mismatch)
            with self.subTest(changed=changed):
                self.assertFalse(device.diagnostic_gap)
                self.assertEqual(admission.exception_candidates(device, config), [])
                self.assertFalse(any(a[0] == "sg_requests" for a in runner.history))

    def test_duplicate_adverse_or_contradictory_health_is_never_waivable(self):
        for damage in ("duplicate", "numeric-conflict", "malformed"):
            def contradictory(obj):
                obj.pop("smart_status", None)
                if damage == "numeric-conflict":
                    obj["scsi_percentage_used_endurance_indicator"] = 1
                    obj["endurance_used"] = {"current_percent": 2}
                    return obj
                rows = obj["ata_smart_attributes"]["table"]
                pending = next(row for row in rows if row["id"] == 197)
                if damage == "duplicate":
                    pending["raw"]["value"] = 4
                    rows.append({"id": 197, "name": "Current_Pending_Sector", "raw": {"value": 0}})
                else:
                    pending["raw"] = {"value": "unknown"}
                return obj
            device, config, _, probe, _ = setup("sas-hdd" if damage == "numeric-conflict" else "sata-hdd",
                                               contradictory, allow_destructive=True)
            with self.subTest(damage=damage):
                self.assertTrue(health_observation.decode_health(probe.last_smart).get("invalid"))
                self.assertFalse(device.diagnostic_gap)
                self.assertEqual(admission.exception_candidates(device, config), [])
                self.assertEqual(admission.diagnostic_gap_evidence(device, probe.last_smart,
                    probe.last_smart_issues, probe.last_smart_query), {})
                self.assertTrue(plan_model.operation_gate_reasons(device, config, "zero"))

    def test_alternate_access_media_identity_and_evidence_faults_cannot_be_hidden(self):
        faults = ("permission denied", "Sense Key: Medium Error", "Sense Key: Hardware Error",
                  "Device not ready", "Invalid SMART checksum", "truncated", "identity", "duplicate-health",
                  "unknown-protocol", "changed-protocol")
        for fault in faults:
            ui = terminal_ui.UI("never", io.StringIO())
            runner = simulation.SimRunner("diagnostic-command-gap", ui)
            original = runner.run
            def respond(argv, **kwargs):
                result = original(argv, **kwargs)
                if argv[0] == "smartctl" and "-a" in argv:
                    if fault == "truncated": result.truncated = True
                    elif fault in ("identity", "duplicate-health", "unknown-protocol", "changed-protocol"):
                        obj = json.loads(result.stdout)
                        if fault == "identity": obj["serial_number"] = "OTHER-TARGET"
                        elif fault == "duplicate-health": obj["scsi_pending_defects"] = {"count": "invalid"}
                        else:
                            obj["device"]["protocol"] = "UNKNOWN" if fault == "unknown-protocol" else "ATA"
                            obj["smartctl"]["exit_status"] = result.returncode = 0
                        result.stdout = json.dumps(obj)
                    elif fault.startswith("Sense Key"):
                        obj = json.loads(result.stdout)
                        obj["smartctl"]["output"].append(fault)
                        result.stdout = json.dumps(obj)
                    else: result.stderr = fault + "\n"
                return result
            runner.run = respond
            probe = NativeShapeProbe(runner, ui)
            device = probe.discover(runner.device.path, False)
            with self.subTest(fault=fault):
                self.assertEqual(len(probe.last_smart_query["attempts"]), 2)
                self.assertFalse(device.diagnostic_gap)
                self.assertEqual(admission.exception_candidates(device, models.Config()), [])

    def test_expanded_trace_preserves_unsafe_faults_after_a_clean_core_snapshot(self):
        for fault in ("permission denied", "Sense Key: Hardware Error", "Device not ready"):
            ui = terminal_ui.UI("never", io.StringIO())
            runner = simulation.SimRunner("diagnostic-command-gap", ui)
            original = runner.run
            def respond(argv, **kwargs):
                result = original(argv, **kwargs)
                if argv[0] == "smartctl" and "--json=o" in argv:
                    obj = json.loads(result.stdout)
                    obj.update(vendor=runner.device.vendor, product=runner.device.model,
                               revision=runner.device.firmware, smart_support={"available": True, "enabled": True})
                    if "-a" in argv:
                        obj["smartctl"]["exit_status"] = result.returncode = 0
                    result.stdout = json.dumps(obj)
                if argv[0] == "smartctl" and "-r" in argv:
                    result.stderr = fault + "\n"
                return result
            runner.run = respond
            probe = NativeShapeProbe(runner, ui)
            device = probe.discover(runner.device.path, False)
            with self.subTest(fault=fault):
                self.assertEqual(len(probe.last_smart_query["attempts"]), 3)
                self.assertIn(fault, probe.last_smart_query["attempts"][-1]["diagnostics"])
                self.assertFalse(device.diagnostic_gap)
                self.assertEqual(admission.exception_candidates(device, models.Config()), [])

    def test_attempts_rebind_native_fields_missing_from_initial_linux_identity(self):
        for field, native_key in (("model", "model_name"), ("firmware", "firmware_version")):
            ui = terminal_ui.UI("never", io.StringIO())
            runner = simulation.SimRunner("diagnostic-command-gap", ui)
            setattr(runner.device, field, "")
            original = runner.run
            def respond(argv, **kwargs):
                result = original(argv, **kwargs)
                if argv[0] == "smartctl" and "--json=o" in argv:
                    obj = json.loads(result.stdout)
                    obj[native_key] = "OTHER-NATIVE-VALUE" if "-a" in argv else "PRIMARY-NATIVE-VALUE"
                    result.stdout = json.dumps(obj)
                return result
            runner.run = respond
            probe = NativeShapeProbe(runner, ui)
            device = probe.discover(runner.device.path, False)
            with self.subTest(field=field):
                self.assertEqual(getattr(device, field), "PRIMARY-NATIVE-VALUE")
                self.assertEqual(len(probe.last_smart_query["attempts"]), 2)
                self.assertFalse(device.diagnostic_gap)
                self.assertEqual(admission.exception_candidates(device, models.Config()), [])

    def test_changed_alternate_cause_invalidates_existing_scope(self):
        device, config, runner, probe, ui = setup("diagnostic-command-gap", allow_destructive=True)
        grant(device, config)
        original = runner.run
        def changed(argv, **kwargs):
            result = original(argv, **kwargs)
            if runner.payload_mutations and argv[0] == "smartctl" and "-a" in argv:
                result.stderr = "Warning: another unavailable diagnostic report [SYNTHETIC]\n"
            return result
        runner.run = changed
        result = execution_flow.Execution(device, config, runner, probe, ui).execute()
        self.assertEqual(result.full_written_bytes, 0, ui.stream.getvalue())
        self.assertFalse(result.verdict.startswith("PASS"))
        self.assertTrue(any("Diagnostic evidence changed" in message for message in result.warnings))

    def test_initial_conflicting_health_snapshots_are_not_waivable(self):
        for primary, fallback in ((0, 7), (7, 0)):
            def conflicting(argv, obj, runner):
                obj["scsi_grown_defect_list"] = fallback if "-a" in argv else primary
                return obj
            device, config, _, probe, _ = setup("diagnostic-command-gap", query_transform=conflicting)
            with self.subTest(primary=primary, fallback=fallback):
                self.assertTrue(admission.diagnostic_health_conflicts(probe.last_smart_query["attempts"]))
                self.assertFalse(device.diagnostic_gap)
                self.assertEqual(admission.exception_candidates(device, config), [])
                self.assertTrue(any("health continuity unresolved" in reason for reason in device.reasons))

    def test_fallback_health_growth_stops_before_full_write_and_retains_observation(self):
        for field in ("grown", "uncorrected", "nonmedium"):
            def worsening(argv, obj, runner):
                if "-a" in argv and runner.payload_mutations:
                    if field == "grown": obj["scsi_grown_defect_list"] = 10
                    elif field == "uncorrected": obj["scsi_error_counter_log"]["read"]["total_uncorrected_errors"] = 5
                    else: obj["smartctl"]["output"].append("Non-medium error count: 3")
                elif field == "nonmedium" and "-a" in argv:
                    obj["smartctl"]["output"].append("Non-medium error count: 0")
                return obj
            device, config, runner, probe, ui = setup("diagnostic-command-gap", query_transform=worsening,
                                                     allow_destructive=True)
            grant(device, config)
            result = execution_flow.Execution(device, config, runner, probe, ui).execute()
            with self.subTest(field=field):
                self.assertEqual(result.full_written_bytes, 0, ui.stream.getvalue())
                self.assertFalse(result.verdict.startswith("PASS"))
                health_findings = [item for item in result.findings if item["category"] == "diagnostic-health"]
                self.assertTrue(health_findings, ui.stream.getvalue())
                evidence = health_findings[0]["evidence"]
                self.assertIn("-a", evidence["request"])
                self.assertNotEqual(evidence["before"], evidence["after"])
                self.assertTrue(result.failures or result.warnings)

    def test_fallback_only_counter_loss_or_reset_cannot_use_primary_missing_field(self):
        for change in ("lost", "reset", "grown"):
            def counter(argv, obj, runner):
                obj.pop("scsi_grown_defect_list", None)
                if "-a" in argv:
                    if not runner.payload_mutations: obj["scsi_grown_defect_list"] = 5
                    elif change == "reset": obj["scsi_grown_defect_list"] = 0
                    elif change == "grown": obj["scsi_grown_defect_list"] = 6
                return obj
            device, config, runner, probe, ui = setup("diagnostic-command-gap", query_transform=counter,
                                                     allow_destructive=True)
            self.assertTrue(device.diagnostic_gap)
            grant(device, config)
            result = execution_flow.Execution(device, config, runner, probe, ui).execute()
            with self.subTest(change=change):
                self.assertEqual(result.full_written_bytes, 0, ui.stream.getvalue())
                self.assertTrue(any(item["category"] == "diagnostic-health" for item in result.findings))
                self.assertFalse(result.verdict.startswith("PASS"))

    def test_complementary_missing_health_and_stable_fallback_history_still_continue(self):
        def complementary(argv, obj, runner):
            if "-a" in argv:
                obj.pop("smart_status", None)
                obj["scsi_grown_defect_list"] = 5
            else:
                obj["smart_status"] = {"passed": True}
                obj.pop("scsi_grown_defect_list", None)
            return obj
        device, config, runner, probe, ui = setup("diagnostic-command-gap", query_transform=complementary,
                                                 allow_destructive=True)
        self.assertFalse(admission.diagnostic_health_conflicts(probe.last_smart_query["attempts"]))
        grant(device, config)
        result = execution_flow.Execution(device, config, runner, probe, ui).execute()
        self.assertEqual(result.full_written_bytes, device.size, ui.stream.getvalue())
        self.assertFalse(result.verdict.startswith("PASS"))
        self.assertTrue(any("scsi_grown_defect_list=5" in message for message in result.warnings))

    def test_benign_fallback_temperature_uptime_and_endurance_changes_preserve_scope(self):
        calls = [0]
        def normal_movement(argv, obj, runner):
            calls[0] += 1
            if "-a" in argv:
                obj["temperature"] = {"current": 30 + calls[0] % 3}
                obj["power_on_time"] = {"hours": 100 + calls[0]}
                obj["scsi_percentage_used_endurance_indicator"] = 1 + calls[0] // 3
            return obj
        device, config, runner, probe, ui = setup("diagnostic-command-gap", query_transform=normal_movement,
                                                 allow_destructive=True)
        grant(device, config)
        result = execution_flow.Execution(device, config, runner, probe, ui).execute()
        self.assertEqual(result.full_written_bytes, device.size, ui.stream.getvalue())
        self.assertEqual(result.verdict, "DISKTEST ERROR — INCOMPLETE")
        self.assertFalse(any(item["category"] == "diagnostic-health" for item in result.findings))

    def test_autodetected_sat_route_remains_equivalent_when_selected_explicitly(self):
        for native_type in ("sat", "sat,12", "sat,16"):
            def sat(obj):
                obj.pop("smart_status", None)
                obj["device"]["type"] = native_type
                return obj
            device, config, runner, probe, ui = setup("sata-hdd", telemetry=sat, allow_destructive=True)
            grant(device, config)
            result = execution_flow.Execution(device, config, runner, probe, ui).execute()
            with self.subTest(native_type=native_type):
                self.assertEqual(result.full_written_bytes, device.size, ui.stream.getvalue())
                self.assertEqual(result.verdict, "DISKTEST ERROR — INCOMPLETE")
                self.assertTrue(any("-d" in argv and native_type in argv for argv in runner.history))

    def test_fallback_health_is_checked_during_cooling_before_work_resumes(self):
        cooling = [False]
        def during_cooling(argv, obj, runner):
            obj.pop("scsi_grown_defect_list", None)
            obj["temperature"] = {"current": 30}
            if "-a" in argv: obj["scsi_grown_defect_list"] = 1 if cooling[0] else 0
            return obj
        device, config, runner, probe, ui = setup("diagnostic-command-gap", query_transform=during_cooling,
                                                 allow_destructive=True, max_temperature=50, cooldown_seconds=10)
        grant(device, config)
        execution = execution_flow.Execution(device, config, runner, probe, ui)
        hot = copy.deepcopy(device)
        hot.health["temperature"] = 55
        cooling[0] = True
        with self.assertRaises(runtime_errors.CheckError):
            execution.temperature_ready(hot)
        self.assertEqual(runner.payload_mutations, 0)
        self.assertTrue(execution.outcome.media_failed)
        self.assertTrue(any(item["category"] == "diagnostic-health" for item in execution.outcome.findings))

    def test_investigation_cannot_rebase_attested_primary_or_fallback_health(self):
        for route in ("primary", "fallback"):
            changed = [False]
            def observed(argv, obj, runner):
                obj.pop("scsi_grown_defect_list", None)
                if ("-a" in argv) == (route == "fallback"):
                    obj["scsi_grown_defect_list"] = 5 if changed[0] else 0
                return obj
            device, config, runner, probe, ui = setup("diagnostic-command-gap", query_transform=observed,
                                                     allow_destructive=True)
            record = grant(device, config)
            original = copy.deepcopy(record["diagnostic_health"])
            changed[0] = True
            refreshed = operator_review.investigate_setup(device, config, probe, ui)
            finding = admission.exception_candidates(refreshed, config)[0]
            with self.subTest(route=route):
                self.assertFalse(admission.validate_exception(refreshed, config, finding))
                self.assertEqual(config.exceptions[0]["diagnostic_health"], original)
                with self.assertRaises(runtime_errors.CheckError):
                    plan_model.approve_plan(refreshed, config)
                result = execution_flow.Execution(refreshed, config, runner, probe, ui).execute()
                self.assertEqual(result.full_written_bytes, 0, ui.stream.getvalue())
                self.assertEqual(runner.payload_mutations, 0)

    def test_investigation_keeps_attested_scope_for_benign_health_movement(self):
        changed = [False]
        def observed(argv, obj, runner):
            obj["temperature"] = {"current": 35 if changed[0] else 30}
            obj["scsi_percentage_used_endurance_indicator"] = 2 if changed[0] else 1
            return obj
        device, config, runner, probe, ui = setup("diagnostic-command-gap", query_transform=observed,
                                                 allow_destructive=True)
        record = grant(device, config)
        original = copy.deepcopy(record["diagnostic_health"])
        changed[0] = True
        refreshed = operator_review.investigate_setup(device, config, probe, ui)
        finding = admission.exception_candidates(refreshed, config)[0]
        self.assertTrue(admission.validate_exception(refreshed, config, finding))
        self.assertEqual(config.exceptions[0]["diagnostic_health"], original)
        plan_model.approve_plan(refreshed, config)
        result = execution_flow.Execution(refreshed, config, runner, probe, ui).execute()
        self.assertEqual(result.full_written_bytes, refreshed.size, ui.stream.getvalue())
        self.assertEqual(result.verdict, "DISKTEST ERROR — INCOMPLETE")

    def test_discovery_adverse_fallback_cannot_be_overwritten_by_clean_retry(self):
        for operation in ("post", "refresh_partitions", "investigate"):
            dirty_once = [False]
            def observed(argv, obj, runner):
                obj.pop("scsi_grown_defect_list", None)
                if "-a" in argv:
                    obj["scsi_grown_defect_list"] = 5 if dirty_once[0] else 0
                    dirty_once[0] = False
                return obj
            device, config, runner, probe, ui = setup("diagnostic-command-gap", query_transform=observed,
                                                     allow_destructive=True)
            grant(device, config)
            execution = execution_flow.Execution(device, config, runner, probe, ui)
            dirty_once[0] = True
            with self.subTest(operation=operation):
                if operation == "investigate":
                    execution.investigate()  # Bounded diagnostics remain available after the stop.
                else:
                    with self.assertRaises(runtime_errors.CheckError):
                        getattr(execution, operation)()
                self.assertEqual(runner.payload_mutations, 0)
                self.assertTrue(execution.outcome.media_failed)
                self.assertTrue(any(item["category"] == "diagnostic-health" for item in execution.outcome.findings))

    def test_new_pending_media_fault_stops_existing_scope_before_payload_write(self):
        def missing(obj):
            obj.pop("smart_status", None)
            return obj
        device, config, runner, probe, ui = setup("sata-hdd", missing, allow_destructive=True)
        grant(device, config)
        original = runner.telemetry
        def changed(advance=True):
            obj = original(advance)
            if runner.payload_mutations:
                next(row for row in obj["ata_smart_attributes"]["table"] if row["id"] == 197)["raw"]["value"] = 4
            return obj
        runner.telemetry = changed
        result = execution_flow.Execution(device, config, runner, probe, ui).execute()
        self.assertEqual(result.written_bytes, 0, ui.stream.getvalue())
        self.assertEqual(result.full_written_bytes, 0)
        self.assertFalse(result.verdict.startswith("PASS"))

    def test_restored_healthy_observation_requires_review_without_rewriting_baseline(self):
        device, config, runner, probe, ui = setup(allow_destructive=True)
        grant(device, config)
        original = runner.telemetry
        def restored(advance=True):
            obj = original(advance)
            if runner.payload_mutations:
                obj["smart_status"] = {"passed": True}
            return obj
        runner.telemetry = restored
        execution = execution_flow.Execution(device, config, runner, probe, ui)
        result = execution.execute()
        self.assertEqual(result.full_written_bytes, 0, ui.stream.getvalue())
        self.assertIsNone(execution.baseline["passed"])
        self.assertFalse(result.verdict.startswith("PASS"))
        self.assertTrue(any("Diagnostic evidence changed" in message for message in result.warnings))

    def test_access_checksum_transport_and_malformed_query_evidence_are_ineligible(self):
        device, _, _, probe, _ = setup()
        self.assertTrue(admission.diagnostic_gap_evidence(device, probe.last_smart, [], probe.last_smart_query))
        for issue in ("device not ready", "Invalid SMART checksum", "Input/output error", "permission denied",
                      "SCSI idle state unresolved: unknown", "identity changed", "malformed response"):
            with self.subTest(issue=issue):
                query = copy.deepcopy(probe.last_smart_query)
                query["diagnostics"] = [issue]
                self.assertEqual(admission.diagnostic_gap_evidence(device, probe.last_smart, ["a command failed"], query), {})
        for status in (False, True, None, -1, 2, 8, 12, 256, "4"):
            with self.subTest(status=status):
                query = copy.deepcopy(probe.last_smart_query)
                query["status"] = status
                self.assertEqual(admission.diagnostic_gap_evidence(device, probe.last_smart, [], query), {})
        for diagnostics in ("checksum", None, [1]):
            query = copy.deepcopy(probe.last_smart_query)
            query["diagnostics"] = diagnostics
            self.assertEqual(admission.diagnostic_gap_evidence(device, probe.last_smart, [], query), {})

    def test_material_target_plan_and_cause_changes_invalidate_attestation(self):
        device, config, _, _, _ = setup()
        grant(device, config, now=1000)
        finding = admission.exception_candidates(device, config)[0]
        for changed in ("serial", "diskseq", "geometry", "sample", "cause"):
            target, settings = copy.deepcopy(device), copy.deepcopy(config)
            if changed == "serial": target.serial += "-OTHER"
            elif changed == "diskseq": target.diskseq += "-OTHER"
            elif changed == "geometry": target.size += 512
            elif changed == "sample": settings.sample_bytes //= 2
            else: target.diagnostic_gap["issues"].append("another unavailable observation")
            with self.subTest(changed=changed):
                self.assertFalse(admission.validate_exception(target, settings, finding, now=1001))
        self.assertTrue(admission.validate_exception(device, config, finding, now=1001))
        self.assertFalse(admission.validate_exception(device, config, finding, now=1000 + 4 * 3600))

    def test_partition_refresh_obeys_only_the_unchanged_approved_diagnostic_gap(self):
        for changed in (False, True):
            with self.subTest(changed=changed):
                device, config, runner, probe, ui = setup("diagnostic-command-gap", allow_destructive=True)
                grant(device, config)
                plan_model.approve_plan(device, config)
                execution = execution_flow.Execution(device, config, runner, probe, ui)
                original, observed = execution.bound_discovery, []

                def refresh():
                    current, source = original()
                    observed.append(source.provenance.command_id)
                    if changed:
                        probe.last_smart_query["diagnostics"].append("Input/output error")
                    return current, source

                with mock.patch.object(execution, "bound_discovery", refresh):
                    out = execution.execute()
                self.assertTrue(observed)
                self.assertFalse(out.internal_errors or out.verdict.startswith("PASS"))
                if changed:
                    self.assertFalse(out.written_bytes or out.full_written_bytes)
                    self.assertFalse(any(a[0] == "mkfs.ext4" for a in runner.history))
                else:
                    self.assertEqual(out.full_written_bytes, device.size)
                    self.assertEqual(out.persisted_bytes, device.size)

    def test_new_diagnostic_cause_stops_further_work_after_start(self):
        device, config, runner, probe, ui = setup(allow_destructive=True)
        grant(device, config)
        plan_model.approve_plan(device, config)
        original = runner.telemetry
        def changed(advance=True):
            obj = original(advance)
            if runner.payload_mutations:
                obj["smartctl"]["output"].append("Warning: additional unavailable report [SYNTHETIC]")
            return obj
        runner.telemetry = changed
        result = execution_flow.Execution(device, config, runner, probe, ui).execute()
        self.assertEqual(result.full_written_bytes, 0, ui.stream.getvalue())
        self.assertFalse(result.verdict.startswith("PASS"))
        self.assertTrue(any("Diagnostic evidence changed" in message for message in result.warnings))

    def test_unchanged_gap_with_optional_limitation_does_not_crash_or_gain_pass(self):
        device, config, runner, probe, ui = setup(allow_destructive=True)
        limitation = "SYNTHETIC unchanged optional observation remains unavailable"
        device.telemetry_limitations = [limitation]
        original = probe.smart
        def smart(*args, **kwargs):
            result = original(*args, **kwargs)
            probe.last_smart_limitations = [limitation]
            return result
        probe.smart = smart
        grant(device, config)
        result = execution_flow.Execution(device, config, runner, probe, ui).execute()
        self.assertEqual(result.full_written_bytes, device.size, ui.stream.getvalue())
        self.assertIn(limitation, result.limitations)
        self.assertEqual(result.verdict, "DISKTEST ERROR — INCOMPLETE")

    def test_ordinary_temperature_movement_does_not_change_scoped_cause(self):
        device, config, runner, probe, ui = setup(allow_destructive=True)
        grant(device, config)
        original = runner.telemetry
        count = [0]
        def varied(advance=True):
            obj = original(advance)
            count[0] += 1
            obj["temperature"]["current"] = 30 + count[0] % 3
            return obj
        runner.telemetry = varied
        result = execution_flow.Execution(device, config, runner, probe, ui).execute()
        self.assertEqual(result.full_written_bytes, device.size, ui.stream.getvalue())
        self.assertEqual(result.verdict, "DISKTEST ERROR — INCOMPLETE")


if __name__ == "__main__":
    unittest.main()
