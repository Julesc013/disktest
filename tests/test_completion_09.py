"""Source-bound completion/lifecycle regressions; all targets and results synthetic."""
import copy
import dataclasses
import io
import json
import unittest
from unittest import mock

from test_foundation import dc
from test_qualification_083 import complete


class CompletionContractTests(unittest.TestCase):
    def setUp(self):
        patch = mock.patch.object(dc.subprocess, "Popen", side_effect=AssertionError("No physical/native I/O in completion fixtures"))
        patch.start()
        self.addCleanup(patch.stop)
        self.runner = dc.SimRunner("sata-hdd", dc.UI("never", io.StringIO()))
        self.device = dataclasses.replace(self.runner.device, size=8192, block_geometry={})
        self.target = self.runner.set_target_context(self.device)
        self.outcome = dc.Outcome()
        self.ledger = dc.EvidenceLedger(self.outcome, self.device.size)
        self.ledger.bind(self.runner, self.target)
        self.scope = {"endpoint": self.device.path, "parent_endpoint": self.device.path,
                      "base_offset": 0, "extent": self.device.size}

    def source(self, argv=None, length=8192, stdout="", **changes):
        argv = argv or dc.read_command(self.device.path, length)
        start = self.runner.command_started(argv)
        values = {"returncode": 0, "stdout": stdout, "stderr": "%d bytes (synthetic) copied\n" % length}
        values.update(changes)
        return self.runner.command_finished(dc.CommandResult(list(argv), **values), start)

    def record(self, source, kind="read", start=0, length=8192, **extra):
        return self.ledger.record_range(kind, start, length, source, step="read", scope=self.scope, **extra)

    def test_status_zero_missing_counts_and_control_flags_never_credit_a_range(self):
        values = ({"stderr": ""}, {"stderr": "4096 bytes copied\n"}, {"returncode": False},
                  {"truncated": True}, {"timed_out": True}, {"interrupted": True},
                  {"skipped": True}, {"stop_kind": "output-failure"}, {"actor_state": "pending"})
        for change in values:
            with self.subTest(change=change), self.assertRaises(dc.CheckError):
                self.record(self.source(**change))
        self.assertEqual(self.outcome.completion_records, [])
        self.assertEqual(self.outcome.read_bytes, 0)

    def test_misaligned_outside_malformed_and_wrong_endpoint_ranges_are_rejected(self):
        result = self.source()
        for start, length in ((1, 512), (0, 8193), (8192, 512), (0, True), (0, 8192.0)):
            with self.subTest(start=start, length=length), self.assertRaises(dc.CheckError):
                self.record(result, start=start, length=length)
        changed = dict(self.scope, endpoint="/dev/ANOTHER-SYNTHETIC-TARGET")
        with self.assertRaises(dc.CheckError):
            self.ledger.record_range("read", 0, 8192, result, step="read", scope=changed)
        self.assertEqual(self.outcome.coverage, {})

    def test_foreign_copied_stale_and_changed_terminal_sources_are_rejected(self):
        owned = self.source()
        with self.assertRaisesRegex(dc.CheckError, "copied or foreign"):
            self.record(dataclasses.replace(owned))
        other = dc.SimRunner("sata-hdd", dc.UI("never", io.StringIO()))
        other.set_target_context(self.device)
        foreign = other.command_finished(dc.CommandResult(dc.read_command(self.device.path, 8192), 0,
            stderr="8192 bytes copied\n"), other.command_started(dc.read_command(self.device.path, 8192)))
        with self.assertRaisesRegex(dc.CheckError, "owned"):
            self.record(foreign)
        later = dc.EvidenceLedger(dc.Outcome(), 8192)
        later.bind(self.runner, self.target)
        with self.assertRaisesRegex(dc.CheckError, "stale"):
            later.record_range("read", 0, 8192, owned, step="read", scope=self.scope)
        owned.stderr = "8192 bytes copied\nchanged after capture"
        with self.assertRaisesRegex(dc.CheckError, "changed after terminal"):
            self.record(owned)
        self.assertEqual(self.outcome.read_bytes, 0)

    def test_changed_target_epoch_or_geometry_cannot_reuse_the_same_path(self):
        for change in ({"diskseq": "NEXT-INSTANCE"}, {"logical": 4096}, {"serial": "DIFFERENT"}):
            self.runner.set_target_context(dataclasses.replace(self.device, **change))
            result = self.source()
            with self.subTest(change=change), self.assertRaisesRegex(dc.CheckError, "target epoch"):
                self.record(result)
        self.assertEqual(self.outcome.completion_records, [])

    def test_public_observation_dictionary_cannot_promote_failed_capture(self):
        result = self.source(returncode=5)
        self.runner.observations[-1].update(status=0, complete=True)
        with self.assertRaisesRegex(dc.CheckError, "successful, complete"):
            self.record(result)
        self.assertEqual(self.outcome.read_bytes, 0)

    def test_one_command_cannot_supply_duplicate_or_another_kind_of_credit(self):
        result = self.source()
        self.record(result)
        with self.assertRaisesRegex(dc.CheckError, "already supplied"):
            self.record(result)
        for kind in ("write", "compare", "persist", "deallocate"):
            with self.subTest(kind=kind), self.assertRaises(dc.CheckError):
                self.record(result, kind=kind)
        self.assertEqual(self.outcome.read_bytes, 8192)
        self.assertEqual((self.outcome.written_bytes, self.outcome.compared_bytes, self.outcome.persisted_bytes), (0, 0, 0))

    def test_public_coverage_completion_and_stage_text_cannot_fabricate_pass(self):
        self.outcome.completed.append("read")
        self.outcome.read_bytes = 8192
        self.outcome.coverage["read"] = [(0, 8192)]
        self.outcome.completion_records.append({"id": "forged", "kind": "stage", "step": "read", "limited": False})
        assessment = self.ledger.assess({"read"}, "read")
        self.assertEqual(assessment.required_missing, ("read",))
        self.assertEqual(self.outcome.completed, [])
        self.assertEqual(self.outcome.completion_records, [])
        self.assertFalse(dc.completed_host_coverage(self.outcome, 8192))

    def test_valid_read_has_one_stage_predicate_and_immutable_public_projection(self):
        result = self.source()
        self.record(result)
        self.ledger.record_stage("read", "full-host-read", [result], {})
        self.assertEqual(self.ledger.assess({"read"}, "read").disposition, "pass")
        self.assertTrue(dc.completed_host_coverage(self.outcome, 8192))
        self.outcome.completion_records[0]["range_bytes"] = 1
        self.outcome.completed.clear()
        self.outcome.read_bytes = 0
        self.assertEqual(self.ledger.assess({"read"}, "read").disposition, "pass")
        self.assertEqual(self.outcome.read_bytes, 8192)
        self.assertEqual(self.outcome.completion_records[0]["range_bytes"], 8192)
        with self.assertRaisesRegex(dc.CheckError, "duplicated"):
            self.ledger.record_stage("read", "full-host-read", [result], {})

    def test_successful_query_or_metadata_command_cannot_complete_another_operation(self):
        result = self.source(["smartctl", "--json=o", "-x", self.device.path], stdout="{}", stderr="")
        for key, predicate, details in (("prepare", "scratch-topology-verified", {}),
                ("filesystem", "filesystem-checked", {}), ("teardown", "cleanup-observed", {}),
                ("short", "fresh-firmware-result", {"requested_kind": "short"}), ("read", "full-host-read", {})):
            with self.subTest(key=key), self.assertRaises(dc.CheckError):
                self.ledger.record_stage(key, predicate, [result], details)
        self.assertEqual(self.outcome.completed, [])

    def test_persistence_needs_the_exact_write_then_both_device_barriers(self):
        commands = dc.flush_commands(self.device, self.device.path)
        early = [self.source(argv, stderr="") for argv in commands]
        write = self.source(dc.zero_command(self.device.path, 8192, self.device))
        accepted = self.ledger.record_range("write", 0, 8192, write, step="zero", scope=self.scope)
        with self.assertRaisesRegex(dc.CheckError, "predates"):
            self.ledger.record_range("persist", 0, 8192, early, step="zero", scope=self.scope, dependencies=[accepted["id"]])
        barriers = [self.source(argv, stderr="") for argv in commands]
        with self.assertRaisesRegex(dc.CheckError, "required sequence"):
            self.ledger.record_range("persist", 0, 8192, [barriers[0], early[1]], step="zero",
                                     scope=self.scope, dependencies=[accepted["id"]])
        for wrong in (barriers[:1], list(reversed(barriers))):
            with self.subTest(wrong=[item.argv for item in wrong]), self.assertRaises(dc.CheckError):
                self.ledger.record_range("persist", 0, 8192, wrong, step="zero", scope=self.scope, dependencies=[accepted["id"]])
        with self.assertRaisesRegex(dc.CheckError, "dependency"):
            self.ledger.record_range("persist", 0, 8192, barriers, step="zero", scope=self.scope)
        self.ledger.record_range("persist", 0, 8192, barriers, step="zero", scope=self.scope, dependencies=[accepted["id"]])
        self.assertEqual(self.outcome.persisted_bytes, 8192)
        self.assertEqual(self.outcome.read_bytes, 0)

    def test_fio_counts_cannot_hide_short_or_dropped_io(self):
        args = dc.fio_commands(self.device, self.device.path, 0, 8192, "compare")[0][0]
        for field, value in (("short_ios", 1), ("drop_ios", 1), ("short_ios", False)):
            document = {"jobs": [{"error": 0, "read": {"io_bytes": 8192, field: value}, "write": {"io_bytes": 0}}]}
            result = self.source(args, stdout=json.dumps(document), stderr="")
            with self.subTest(field=field, value=value), self.assertRaisesRegex(dc.CheckError, "short, dropped"):
                self.record(result, kind="compare")
        self.assertEqual(self.outcome.compared_bytes, 0)

    def test_closure_needs_fresh_owned_matching_route_evidence(self):
        argv = ["nvme", "id-ctrl", "/dev/nvme999", "-H"]
        old_success = self.source(argv[:-1], stdout="supported", stderr="")
        failed = self.source(argv, returncode=1, stderr="id-ctrl: unknown option -H")
        finding = self.ledger.finding("capability", "Unsupported display flag", evidence=dc.command_evidence(failed))
        for evidence in ({"remedy": "compatibility"}, dict(dc.command_evidence(old_success), remedy="compatibility")):
            with self.subTest(evidence=evidence), self.assertRaises(dc.CheckError):
                self.ledger.resolve(finding, "claimed replacement", evidence)
        unrelated = self.source()
        with self.assertRaisesRegex(dc.CheckError, "admitted replacement"):
            self.ledger.resolve(finding, "another command succeeded", dict(dc.command_evidence(unrelated), remedy="compatibility"))
        controller = dc.recovery_controller(self.runner, dc.Config())
        route = controller.route("optional-syntax", failed, self.target.epoch)
        alternative = controller.dispatch(route, argv[:-1], lambda: self.source(argv[:-1], stdout="supported", stderr=""))
        self.ledger.resolve(finding, "same supported report", dict(dc.command_evidence(alternative), remedy="compatibility"))
        self.assertEqual(finding["state"], "resolved")
        self.assertEqual(finding["evidence"]["status"], 1)
        with self.assertRaisesRegex(dc.CheckError, "closed again"):
            self.ledger.resolve(finding, "duplicate", dict(dc.command_evidence(alternative), remedy="compatibility"))

    def test_real_synthetic_procedures_keep_each_evidence_kind_and_scope(self):
        for scenario in ("sata-hdd", "hpe-hdd", "nvme-ssd"):
            outcome, engine, runner, _ = complete(scenario)
            with self.subTest(scenario=scenario):
                self.assertEqual(outcome.disposition, "pass")
                records = outcome.completion_records
                self.assertTrue(records)
                self.assertEqual(len({item["id"] for item in records}), len(records))
                for record in records:
                    self.assertEqual(record["target_epoch"], engine.evidence.target.epoch)
                    self.assertTrue(all(identifier in runner._terminal_observations for identifier in record["source_observation_ids"]))
                stages = {item["step"] for item in records if item["kind"] == "stage"}
                self.assertEqual(stages, set(outcome.completed))
                self.assertTrue(any(item.get("scope", {}).get("base_offset", 0) > 0 for item in records))
                self.assertTrue(outcome.operation_states)
                short = next(item for item in outcome.operation_states if item["operation"] == "short")
                self.assertTrue(short["required"])
                self.assertEqual(short["completion"]["state"], "completed")

    def test_cooling_uses_verified_native_discovery_without_rewriting_capture_context(self):
        from test_exceptions_084 import setup
        phase = [False]
        def temperature(obj):
            obj["temperature"] = {"current": 35 if phase[0] else 65}
            return obj
        device, config, runner, probe, _ = setup("sata-hdd", telemetry=temperature, max_temperature=55)
        engine = dc.Execution(device, config, runner, probe)
        phase[0] = True
        current = engine.temperature_ready(device)
        self.assertEqual(current.health["temperature"], 35)
        self.assertEqual(engine.outcome.findings[0]["state"], "resolved")
        source = probe.last_smart_result
        self.assertEqual(source.provenance.target_context.protocol, "unknown")
        proof = runner.terminal_observation(source, engine.evidence.target)
        self.assertEqual(proof["target_context"]["protocol"], "unknown")
        events = [event for event in runner.observation_events if event["state"] == "target-attribution-verified"]
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["verified_target_context"]["protocol"], "ata")
        self.assertEqual(engine.recovery.used, 1)
        for change in ({"diskseq": "REPLACED"}, {"size": device.size - 512}, {"serial": "REPLACED"}):
            with self.subTest(change=change), self.assertRaises(dc.CheckError):
                runner.confirm_discovery_observation(source, dataclasses.replace(current, **change))


class FindingLifecycleTests(unittest.TestCase):
    def test_editing_or_deleting_public_findings_cannot_close_the_original(self):
        out = dc.Outcome(warnings=["original cause"])
        ledger = dc.EvidenceLedger(out, 8192)
        finding = ledger.finding("capability", "original cause", evidence={"notice": "original cause", "status": 1})
        finding.update(state="resolved", resolution="forged")
        finding["evidence"]["status"] = 0
        with self.assertRaisesRegex(dc.CheckError, "outside"):
            ledger.resolve(finding, "second forgery")
        out.findings.clear()
        assessment = ledger.assess(set(), "read")
        self.assertEqual(assessment.unresolved_findings, ("F001",))
        self.assertEqual(assessment.open_notices, ("original cause",))
        self.assertEqual(out.findings[0]["evidence"]["status"], 1)
        self.assertEqual(out.findings[0]["state"], "unresolved")

    def test_initial_unknown_or_unexplained_closed_states_are_rejected(self):
        ledger = dc.EvidenceLedger(dc.Outcome(), 8192)
        for state in ("invented", "resolved", "not-applicable", "unsupported-optional"):
            with self.subTest(state=state), self.assertRaises(dc.CheckError):
                ledger.finding("capability", "cause", state=state)
        self.assertEqual(ledger.outcome.findings, [])
        for state in ("resolved", "not-applicable", "unsupported-optional", "observed"):
            with self.subTest(state=state), self.assertRaises(dc.CheckError):
                ledger.finding("path-or-media", "Native path fault", state=state, resolution="ignore")


if __name__ == "__main__":
    unittest.main()
