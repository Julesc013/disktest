"""Scoped diagnostic continuation through real admission and execution logic.

All topology and command responses are explicitly synthetic. Initial discovery
starts with unknown command-set protocol, as the production Linux probe does.
No native subprocess or physical block device is opened by these tests.
"""
import copy
import io
import unittest
from unittest import mock

from test_foundation import dc


class NativeShapeProbe(dc.SimProbe):
    def _discover(self, reference, verbose=True):
        current = copy.deepcopy(self.runner.device)
        current.protocol, current.smart_type, current.sys_path = "unknown", "", ""
        self._enrich(current, verbose)
        return dc.scope_admission_findings(current)


def setup(scenario="diagnostic-gap", telemetry=None, **settings):
    ui = dc.UI("never", io.StringIO(), output="readable")
    runner = dc.SimRunner(scenario, ui)
    if telemetry is not None:
        native = runner.telemetry
        runner.telemetry = lambda advance=True: telemetry(native(advance))
    probe = NativeShapeProbe(runner, ui)
    device = probe.discover(runner.device.path, verbose=False)
    config = dc.Config(simulate=scenario, device=device.path, job_check="yes", audited=True,
                       no_log=True, expect_serial=device.serial, **settings)
    dc.snapshot_tool_availability(config, device, runner)
    return device, config, runner, probe, ui


def grant(device, config, now=None):
    return dc.grant_exception(device, config, dc.DIAGNOSTIC_EXCEPTION, "QO-SYNTHETIC-084",
        "Synthetic operator authorizes host work with unavailable health evidence", True,
        device.serial + " QO-SYNTHETIC-084", now=now)


class DiagnosticException084(unittest.TestCase):
    def setUp(self):
        self.native = mock.patch.object(dc.subprocess, "Popen", side_effect=AssertionError("Native subprocess forbidden"))
        self.native.start()
        self.addCleanup(self.native.stop)

    def test_first_discovery_recovers_current_activity_independently_of_missing_health(self):
        for scenario, smart_queries in (("diagnostic-gap", 1), ("diagnostic-command-gap", 2)):
            with self.subTest(scenario=scenario):
                device, config, runner, probe, _ = setup(scenario)
                self.assertEqual(device.protocol, "scsi")
                self.assertIs(device.selftest_active, False)
                self.assertTrue(device.diagnostic_gap)
                self.assertEqual([a[0] for a in runner.history].count("smartctl"), smart_queries)
                self.assertIn("sg_requests", [a[0] for a in runner.history])
                self.assertEqual([f.code for f in dc.exception_candidates(device, config)], [dc.DIAGNOSTIC_EXCEPTION])
                self.assertTrue(probe.last_smart_issues if scenario.endswith("command-gap") else not probe.last_smart_issues)

    def test_unchanged_missing_health_alone_allows_full_read_without_exception(self):
        device, config, runner, probe, ui = setup()
        result = dc.Execution(device, config, runner, probe, ui).execute()
        self.assertEqual(result.read_bytes, device.size, ui.stream.getvalue())
        self.assertEqual(result.written_bytes, 0)
        self.assertEqual(runner.payload_mutations, 0)
        self.assertIn("zero", result.required_missing)
        self.assertIn("short", result.required_missing)
        self.assertIsNone(result.final_health["passed"])
        self.assertEqual(result.verdict, "HOLD INCOMPLETE")

    def test_unknown_command_gap_does_not_silently_authorize_read_or_write(self):
        device, config, runner, probe, ui = setup("diagnostic-command-gap", allow_destructive=True, yes=True)
        result = dc.Execution(device, config, runner, probe, ui).execute()
        self.assertEqual(result.read_bytes, 0)
        self.assertEqual(result.written_bytes, 0)
        self.assertEqual(runner.payload_mutations, 0)
        self.assertFalse(result.verdict.startswith("PASS"))

    def test_double_confirmed_host_work_completes_without_erasing_qualification_gap(self):
        for scenario in ("diagnostic-gap", "diagnostic-command-gap"):
            with self.subTest(scenario=scenario):
                device, config, runner, probe, ui = setup(scenario, allow_destructive=True)
                grant(device, config)
                dc.approve_plan(device, config)
                result = dc.Execution(device, config, runner, probe, ui).execute()
                self.assertEqual(result.full_written_bytes, device.size, ui.stream.getvalue())
                self.assertEqual(result.persisted_bytes, device.size)
                self.assertEqual(result.compared_bytes, dc.GIB)
                self.assertEqual(result.verdict, "HOLD INCOMPLETE")
                self.assertIn("short", result.required_missing)
                self.assertTrue(result.limitations)
                self.assertFalse(any(a[0] == "smartctl" and "-t" in a or a[0] == "blkdiscard" for a in runner.history))
                self.assertEqual(config._exception_activation, {})

    def test_same_contract_reaches_ssd_read_and_samples_without_internal_test_credit(self):
        def missing(obj):
            obj.pop("smart_status", None)
            return obj
        device, config, runner, probe, ui = setup("sata-ssd", missing, allow_destructive=True)
        limited = dc.build_plan(device, config)
        self.assertEqual(dc.plan_name(dc.derive_policy(device, config).profile, device, limited),
                         "SSD procedure - limited coverage")
        grant(device, config)
        dc.approve_plan(device, config)
        result = dc.Execution(device, config, runner, probe, ui).execute()
        self.assertEqual(result.read_bytes, device.size, ui.stream.getvalue())
        # On this deliberately tiny disk the two samples overlap. Coverage is
        # the unique union, leaving only the initial one-MiB prefix untouched.
        self.assertEqual(result.written_bytes, device.size - dc.MIB)
        self.assertEqual(result.compared_bytes, device.size - dc.MIB)
        self.assertEqual(result.verdict, "HOLD INCOMPLETE")
        self.assertNotIn("short", result.completed)
        self.assertIn("SSD procedure - verified sample writes and full read", " ".join(ui.stream.getvalue().split()))

    def test_no_generic_yes_or_wrong_second_confirmation_grants_scope(self):
        device, config, _, _, _ = setup(yes=True, allow_destructive=True)
        for acknowledged, confirmation in ((False, device.serial + " QO-X"), (True, ""), (True, "WRONG QO-X")):
            with self.subTest(acknowledged=acknowledged, confirmation=confirmation), self.assertRaises(dc.CheckError):
                dc.grant_exception(device, config, dc.DIAGNOSTIC_EXCEPTION, "QO-X", "Synthetic reason",
                                   acknowledged, confirmation)
        self.assertEqual(config.exceptions, [])

    def test_exception_does_not_remove_oem_prohibitions_or_detach_discard_checks(self):
        device, config, runner, probe, ui = setup(brand="HPE", allow_destructive=True, discard=True, remove="scsi")
        grant(device, config)
        keys = {step.key for step in dc.build_plan(device, config)}
        self.assertTrue({"prepare", "read", "teardown"} <= keys)
        self.assertTrue(keys.isdisjoint({"front", "tail", "zero", "short", "long", "discard", "remove"}))
        result = dc.Execution(device, config, runner, probe, ui).execute()
        self.assertEqual(result.read_bytes, device.size, ui.stream.getvalue())
        self.assertEqual(result.written_bytes, 0)
        self.assertEqual(result.verdict, "HOLD INCOMPLETE")

    def test_unknown_or_active_sense_never_becomes_an_override(self):
        for state in ("active", "unknown"):
            ui = dc.UI("never", io.StringIO())
            runner = dc.SimRunner("diagnostic-gap", ui)
            original = runner.run
            def respond(argv, **kwargs):
                if argv[0] == "sg_requests":
                    if state == "active":
                        runner.selftest_active = True
                        return original(argv, **kwargs)
                    return dc.CommandResult(argv, 0, "SYNTHETIC malformed sense")
                return original(argv, **kwargs)
            runner.run = respond
            probe = NativeShapeProbe(runner, ui)
            device = probe.discover(runner.device.path, False)
            with self.subTest(state=state):
                self.assertFalse(device.diagnostic_gap)
                self.assertEqual(dc.exception_candidates(device, dc.Config()), [])

    def test_missing_smart_program_cannot_infer_native_protocol_from_transport(self):
        ui = dc.UI("never", io.StringIO())
        runner = dc.SimRunner("diagnostic-gap", ui)
        runner.available = lambda name: name != "smartctl"
        probe = NativeShapeProbe(runner, ui)
        device = probe.discover(runner.device.path, False)
        self.assertEqual(device.protocol, "unknown")
        self.assertFalse(device.diagnostic_gap)
        self.assertEqual(dc.exception_candidates(device, dc.Config()), [])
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
                self.assertEqual(dc.exception_candidates(device, config), [])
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
                self.assertTrue(dc.decode_health(probe.last_smart).get("invalid"))
                self.assertFalse(device.diagnostic_gap)
                self.assertEqual(dc.exception_candidates(device, config), [])
                self.assertEqual(dc.diagnostic_gap_evidence(device, probe.last_smart,
                    probe.last_smart_issues, probe.last_smart_query), {})
                self.assertTrue(dc.operation_gate_reasons(device, config, "zero"))

    def test_alternate_access_media_identity_and_evidence_faults_cannot_be_hidden(self):
        faults = ("permission denied", "Sense Key: Medium Error", "Sense Key: Hardware Error",
                  "Device not ready", "Invalid SMART checksum", "truncated", "identity", "duplicate-health",
                  "unknown-protocol", "changed-protocol")
        for fault in faults:
            ui = dc.UI("never", io.StringIO())
            runner = dc.SimRunner("diagnostic-command-gap", ui)
            original = runner.run
            def respond(argv, **kwargs):
                result = original(argv, **kwargs)
                if argv[0] == "smartctl" and "-a" in argv:
                    if fault == "truncated": result.truncated = True
                    elif fault in ("identity", "duplicate-health", "unknown-protocol", "changed-protocol"):
                        obj = dc.json.loads(result.stdout)
                        if fault == "identity": obj["serial_number"] = "OTHER-TARGET"
                        elif fault == "duplicate-health": obj["scsi_pending_defects"] = {"count": "invalid"}
                        else:
                            obj["device"]["protocol"] = "UNKNOWN" if fault == "unknown-protocol" else "ATA"
                            obj["smartctl"]["exit_status"] = result.returncode = 0
                        result.stdout = dc.json.dumps(obj)
                    elif fault.startswith("Sense Key"):
                        obj = dc.json.loads(result.stdout)
                        obj["smartctl"]["output"].append(fault)
                        result.stdout = dc.json.dumps(obj)
                    else: result.stderr = fault + "\n"
                return result
            runner.run = respond
            probe = NativeShapeProbe(runner, ui)
            device = probe.discover(runner.device.path, False)
            with self.subTest(fault=fault):
                self.assertEqual(len(probe.last_smart_query["attempts"]), 2)
                self.assertFalse(device.diagnostic_gap)
                self.assertEqual(dc.exception_candidates(device, dc.Config()), [])

    def test_expanded_trace_preserves_unsafe_faults_after_a_clean_core_snapshot(self):
        for fault in ("permission denied", "Sense Key: Hardware Error", "Device not ready"):
            ui = dc.UI("never", io.StringIO())
            runner = dc.SimRunner("diagnostic-command-gap", ui)
            original = runner.run
            def respond(argv, **kwargs):
                result = original(argv, **kwargs)
                if argv[0] == "smartctl" and "--json=o" in argv:
                    obj = dc.json.loads(result.stdout)
                    obj.update(vendor=runner.device.vendor, product=runner.device.model,
                               revision=runner.device.firmware, smart_support={"available": True, "enabled": True})
                    if "-a" in argv:
                        obj["smartctl"]["exit_status"] = result.returncode = 0
                    result.stdout = dc.json.dumps(obj)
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
                self.assertEqual(dc.exception_candidates(device, dc.Config()), [])

    def test_attempts_rebind_native_fields_missing_from_initial_linux_identity(self):
        for field, native_key in (("model", "model_name"), ("firmware", "firmware_version")):
            ui = dc.UI("never", io.StringIO())
            runner = dc.SimRunner("diagnostic-command-gap", ui)
            setattr(runner.device, field, "")
            original = runner.run
            def respond(argv, **kwargs):
                result = original(argv, **kwargs)
                if argv[0] == "smartctl" and "--json=o" in argv:
                    obj = dc.json.loads(result.stdout)
                    obj[native_key] = "OTHER-NATIVE-VALUE" if "-a" in argv else "PRIMARY-NATIVE-VALUE"
                    result.stdout = dc.json.dumps(obj)
                return result
            runner.run = respond
            probe = NativeShapeProbe(runner, ui)
            device = probe.discover(runner.device.path, False)
            with self.subTest(field=field):
                self.assertEqual(getattr(device, field), "PRIMARY-NATIVE-VALUE")
                self.assertEqual(len(probe.last_smart_query["attempts"]), 2)
                self.assertFalse(device.diagnostic_gap)
                self.assertEqual(dc.exception_candidates(device, dc.Config()), [])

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
        result = dc.Execution(device, config, runner, probe, ui).execute()
        self.assertEqual(result.full_written_bytes, 0, ui.stream.getvalue())
        self.assertFalse(result.verdict.startswith("PASS"))
        self.assertTrue(any("Diagnostic evidence changed" in message for message in result.warnings))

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
        result = dc.Execution(device, config, runner, probe, ui).execute()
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
        execution = dc.Execution(device, config, runner, probe, ui)
        result = execution.execute()
        self.assertEqual(result.full_written_bytes, 0, ui.stream.getvalue())
        self.assertIsNone(execution.baseline["passed"])
        self.assertFalse(result.verdict.startswith("PASS"))
        self.assertTrue(any("Diagnostic evidence changed" in message for message in result.warnings))

    def test_access_checksum_transport_and_malformed_query_evidence_are_ineligible(self):
        device, _, _, probe, _ = setup()
        self.assertTrue(dc.diagnostic_gap_evidence(device, probe.last_smart, [], probe.last_smart_query))
        for issue in ("device not ready", "Invalid SMART checksum", "Input/output error", "permission denied",
                      "SCSI idle state unresolved: unknown", "identity changed", "malformed response"):
            with self.subTest(issue=issue):
                query = copy.deepcopy(probe.last_smart_query)
                query["diagnostics"] = [issue]
                self.assertEqual(dc.diagnostic_gap_evidence(device, probe.last_smart, ["a command failed"], query), {})
        for status in (False, True, None, -1, 2, 8, 12, 256, "4"):
            with self.subTest(status=status):
                query = copy.deepcopy(probe.last_smart_query)
                query["status"] = status
                self.assertEqual(dc.diagnostic_gap_evidence(device, probe.last_smart, [], query), {})
        for diagnostics in ("checksum", None, [1]):
            query = copy.deepcopy(probe.last_smart_query)
            query["diagnostics"] = diagnostics
            self.assertEqual(dc.diagnostic_gap_evidence(device, probe.last_smart, [], query), {})

    def test_material_target_plan_and_cause_changes_invalidate_attestation(self):
        device, config, _, _, _ = setup()
        grant(device, config, now=1000)
        finding = dc.exception_candidates(device, config)[0]
        for changed in ("serial", "diskseq", "geometry", "sample", "cause"):
            target, settings = copy.deepcopy(device), copy.deepcopy(config)
            if changed == "serial": target.serial += "-OTHER"
            elif changed == "diskseq": target.diskseq += "-OTHER"
            elif changed == "geometry": target.size += 512
            elif changed == "sample": settings.sample_bytes //= 2
            else: target.diagnostic_gap["issues"].append("another unavailable observation")
            with self.subTest(changed=changed):
                self.assertFalse(dc.validate_exception(target, settings, finding, now=1001))
        self.assertTrue(dc.validate_exception(device, config, finding, now=1001))
        self.assertFalse(dc.validate_exception(device, config, finding, now=1000 + 4 * 3600))

    def test_new_diagnostic_cause_stops_further_work_after_start(self):
        device, config, runner, probe, ui = setup(allow_destructive=True)
        grant(device, config)
        dc.approve_plan(device, config)
        original = runner.telemetry
        def changed(advance=True):
            obj = original(advance)
            if runner.payload_mutations:
                obj["smartctl"]["output"].append("Warning: additional unavailable report [SYNTHETIC]")
            return obj
        runner.telemetry = changed
        result = dc.Execution(device, config, runner, probe, ui).execute()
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
        result = dc.Execution(device, config, runner, probe, ui).execute()
        self.assertEqual(result.full_written_bytes, device.size, ui.stream.getvalue())
        self.assertIn(limitation, result.limitations)
        self.assertEqual(result.verdict, "HOLD INCOMPLETE")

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
        result = dc.Execution(device, config, runner, probe, ui).execute()
        self.assertEqual(result.full_written_bytes, device.size, ui.stream.getvalue())
        self.assertEqual(result.verdict, "HOLD INCOMPLETE")


if __name__ == "__main__":
    unittest.main()
