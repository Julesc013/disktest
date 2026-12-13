"""Source-bound completion/lifecycle regressions; all targets and results synthetic."""
import copy
import dataclasses
import io
import json
import unittest
from unittest import mock

import subprocess
from disktest import command_builders
from disktest import command_contracts
from disktest import evidence_ledger
from disktest import execution_flow
from disktest import models
from disktest import recovery_control
from disktest import reporting
from disktest import result_model
from disktest import runtime_errors
from disktest import simulation
from disktest import terminal_ui

from support.workflow import complete


class CompletionContractTests(unittest.TestCase):
    def setUp(self):
        patch = mock.patch.object(subprocess, "Popen", side_effect=AssertionError("No physical/native I/O in completion fixtures"))
        patch.start()
        self.addCleanup(patch.stop)
        self.runner = simulation.SimRunner("sata-hdd", terminal_ui.UI("never", io.StringIO()))
        self.device = dataclasses.replace(self.runner.device, size=8192, block_geometry={})
        self.target = self.runner.set_target_context(self.device)
        self.outcome = result_model.Outcome()
        self.ledger = evidence_ledger.EvidenceLedger(self.outcome, self.device.size)
        self.ledger.bind(self.runner, self.target)
        self.scope = {"endpoint": self.device.path, "parent_endpoint": self.device.path,
                      "base_offset": 0, "extent": self.device.size}

    def source(self, argv=None, length=8192, stdout="", **changes):
        argv = argv or command_builders.read_command(self.device.path, length)
        start = self.runner.command_started(argv)
        values = {"returncode": 0, "stdout": stdout, "stderr": "%d bytes (synthetic) copied\n" % length}
        values.update(changes)
        return self.runner.command_finished(models.CommandResult(list(argv), **values), start)

    def record(self, source, kind="read", start=0, length=8192, **extra):
        return self.ledger.record_range(kind, start, length, source, step="read", scope=self.scope, **extra)

    def test_status_zero_missing_counts_and_control_flags_never_credit_a_range(self):
        values = ({"stderr": ""}, {"stderr": "4096 bytes copied\n"}, {"returncode": False},
                  {"truncated": True}, {"timed_out": True}, {"interrupted": True},
                  {"skipped": True}, {"stop_kind": "output-failure"}, {"actor_state": "pending"})
        for change in values:
            with self.subTest(change=change), self.assertRaises(runtime_errors.CheckError):
                self.record(self.source(**change))
        self.assertEqual(self.outcome.completion_records, [])
        self.assertEqual(self.outcome.read_bytes, 0)

    def test_dd_credit_cannot_be_joined_across_channels_or_regress(self):
        for err, out in (("819", "2 bytes copied\n"), ("", "8192 bytes copied\n"),
                         ("8192 bytes not copied\n", ""), ("8192 bytes copied incorrectly\n", ""),
                         ("8192 bytes copied\r4096 bytes copied\n8192 bytes copied\n", ""),
                         ("4096 bytes copied\n", "8192 bytes copied\n")):
            with self.subTest(stderr=err, stdout=out), self.assertRaises(runtime_errors.CheckError):
                self.record(self.source(stderr=err, stdout=out))
        self.assertEqual(self.outcome.read_bytes, 0)

    def test_dd_repeated_progress_and_exact_final_count_are_valid(self):
        self.record(self.source(stderr=(
            "\r4096 bytes (4.1 kB, 4.0 KiB) copied, 1 s\r4096 bytes copied, 2 s\n"
            "1+0 records in\n1+0 records out\n8192 bytes (8.2 kB, 8.0 KiB) copied, 3 s, 2.7 kB/s\n")))
        self.assertEqual(self.outcome.read_bytes, 8192)

    def test_misaligned_outside_malformed_and_wrong_endpoint_ranges_are_rejected(self):
        result = self.source()
        for start, length in ((1, 512), (0, 8193), (8192, 512), (0, True), (0, 8192.0)):
            with self.subTest(start=start, length=length), self.assertRaises(runtime_errors.CheckError):
                self.record(result, start=start, length=length)
        changed = dict(self.scope, endpoint="/dev/ANOTHER-SYNTHETIC-TARGET")
        with self.assertRaises(runtime_errors.CheckError):
            self.ledger.record_range("read", 0, 8192, result, step="read", scope=changed)
        self.assertEqual(self.outcome.coverage, {})

    def test_foreign_copied_stale_and_changed_terminal_sources_are_rejected(self):
        owned = self.source()
        with self.assertRaisesRegex(runtime_errors.CheckError, "copied or foreign"):
            self.record(dataclasses.replace(owned))
        other = simulation.SimRunner("sata-hdd", terminal_ui.UI("never", io.StringIO()))
        other.set_target_context(self.device)
        foreign = other.command_finished(models.CommandResult(command_builders.read_command(self.device.path, 8192), 0,
            stderr="8192 bytes copied\n"), other.command_started(command_builders.read_command(self.device.path, 8192)))
        with self.assertRaisesRegex(runtime_errors.CheckError, "owned"):
            self.record(foreign)
        later = evidence_ledger.EvidenceLedger(result_model.Outcome(), 8192)
        later.bind(self.runner, self.target)
        with self.assertRaisesRegex(runtime_errors.CheckError, "stale"):
            later.record_range("read", 0, 8192, owned, step="read", scope=self.scope)
        owned.stderr = "8192 bytes copied\nchanged after capture"
        with self.assertRaisesRegex(runtime_errors.CheckError, "changed after terminal"):
            self.record(owned)
        self.assertEqual(self.outcome.read_bytes, 0)

    def test_changed_target_epoch_or_geometry_cannot_reuse_the_same_path(self):
        for change in ({"diskseq": "NEXT-INSTANCE"}, {"logical": 4096}, {"serial": "DIFFERENT"}):
            self.runner.set_target_context(dataclasses.replace(self.device, **change))
            result = self.source()
            with self.subTest(change=change), self.assertRaisesRegex(runtime_errors.CheckError, "target epoch"):
                self.record(result)
        self.assertEqual(self.outcome.completion_records, [])

    def test_public_observation_dictionary_cannot_promote_failed_capture(self):
        result = self.source(returncode=5)
        self.runner.observations[-1].update(status=0, complete=True)
        with self.assertRaisesRegex(runtime_errors.CheckError, "successful, complete"):
            self.record(result)
        self.assertEqual(self.outcome.read_bytes, 0)

    def test_one_command_cannot_supply_duplicate_or_another_kind_of_credit(self):
        result = self.source()
        self.record(result)
        with self.assertRaisesRegex(runtime_errors.CheckError, "already supplied"):
            self.record(result)
        for kind in ("write", "compare", "persist", "deallocate"):
            with self.subTest(kind=kind), self.assertRaises(runtime_errors.CheckError):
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
        self.assertFalse(self.ledger.completed_host_pass())

    def test_valid_read_has_one_stage_predicate_and_immutable_public_projection(self):
        result = self.source()
        self.record(result)
        self.ledger.record_stage("read", "full-host-read", [result], {})
        self.assertEqual(self.ledger.assess({"read"}, "read").disposition, "pass")
        self.assertTrue(self.ledger.completed_host_pass())
        self.outcome.completion_records[0]["range_bytes"] = 1
        self.outcome.completed.clear()
        self.outcome.read_bytes = 0
        self.assertEqual(self.ledger.assess({"read"}, "read").disposition, "pass")
        self.assertEqual(self.outcome.read_bytes, 8192)
        self.assertEqual(self.outcome.completion_records[0]["range_bytes"], 8192)
        with self.assertRaisesRegex(runtime_errors.CheckError, "duplicated"):
            self.ledger.record_stage("read", "full-host-read", [result], {})

    def test_successful_query_or_metadata_command_cannot_complete_another_operation(self):
        result = self.source(["smartctl", "--json=o", "-x", self.device.path], stdout="{}", stderr="")
        for key, predicate, details in (("prepare", "scratch-topology-verified", {}),
                ("filesystem", "filesystem-checked", {}), ("teardown", "cleanup-observed", {}),
                ("short", "fresh-firmware-result", {"requested_kind": "short"}), ("read", "full-host-read", {})):
            with self.subTest(key=key), self.assertRaises(runtime_errors.CheckError):
                self.ledger.record_stage(key, predicate, [result], details)
        self.assertEqual(self.outcome.completed, [])

    def test_persistence_needs_the_exact_write_then_both_device_barriers(self):
        commands = command_builders.flush_commands(self.device, self.device.path)
        early = [self.source(argv, stderr="") for argv in commands]
        write = self.source(command_builders.zero_command(self.device.path, 8192, self.device))
        accepted = self.ledger.record_range("write", 0, 8192, write, step="zero", scope=self.scope)
        with self.assertRaisesRegex(runtime_errors.CheckError, "predates"):
            self.ledger.record_range("persist", 0, 8192, early, step="zero", scope=self.scope, dependencies=[accepted["id"]])
        barriers = [self.source(argv, stderr="") for argv in commands]
        with self.assertRaisesRegex(runtime_errors.CheckError, "required sequence"):
            self.ledger.record_range("persist", 0, 8192, [barriers[0], early[1]], step="zero",
                                     scope=self.scope, dependencies=[accepted["id"]])
        for wrong in (barriers[:1], list(reversed(barriers))):
            with self.subTest(wrong=[item.argv for item in wrong]), self.assertRaises(runtime_errors.CheckError):
                self.ledger.record_range("persist", 0, 8192, wrong, step="zero", scope=self.scope, dependencies=[accepted["id"]])
        with self.assertRaisesRegex(runtime_errors.CheckError, "dependency"):
            self.ledger.record_range("persist", 0, 8192, barriers, step="zero", scope=self.scope)
        self.ledger.record_range("persist", 0, 8192, barriers, step="zero", scope=self.scope, dependencies=[accepted["id"]])
        self.assertEqual(self.outcome.persisted_bytes, 8192)
        self.assertEqual(self.outcome.read_bytes, 0)

    def test_fio_counts_cannot_hide_short_or_dropped_io(self):
        args = command_builders.fio_commands(self.device, self.device.path, 0, 8192, "compare")[0][0]
        for field, value in (("short_ios", 1), ("drop_ios", 1), ("short_ios", False)):
            document = {"jobs": [{"error": 0, "read": {"io_bytes": 8192, field: value}, "write": {"io_bytes": 0}}]}
            result = self.source(args, stdout=json.dumps(document), stderr="")
            with self.subTest(field=field, value=value), self.assertRaisesRegex(runtime_errors.CheckError, "short, dropped"):
                self.record(result, kind="compare")
        self.assertEqual(self.outcome.compared_bytes, 0)

    def test_closure_needs_fresh_owned_matching_route_evidence(self):
        argv = ["nvme", "id-ctrl", "/dev/nvme999", "-H"]
        old_success = self.source(argv[:-1], stdout="supported", stderr="")
        failed = self.source(argv, returncode=1, stderr="id-ctrl: unknown option -H")
        finding = self.ledger.finding("capability", "Unsupported display flag", evidence=command_contracts.command_evidence(failed))
        for evidence in ({"remedy": "compatibility"}, dict(command_contracts.command_evidence(old_success), remedy="compatibility")):
            with self.subTest(evidence=evidence), self.assertRaises(runtime_errors.CheckError):
                self.ledger.resolve(finding, "claimed replacement", evidence)
        unrelated = self.source()
        with self.assertRaisesRegex(runtime_errors.CheckError, "admitted replacement"):
            self.ledger.resolve(finding, "another command succeeded", dict(command_contracts.command_evidence(unrelated), remedy="compatibility"))
        controller = recovery_control.recovery_controller(self.runner, models.Config())
        route = controller.route("optional-syntax", failed, self.target.epoch)
        alternative = controller.dispatch(route, argv[:-1], lambda: self.source(argv[:-1], stdout="supported", stderr=""))
        self.ledger.resolve(finding, "same supported report", dict(command_contracts.command_evidence(alternative), remedy="compatibility"))
        self.assertEqual(finding["state"], "resolved")
        self.assertEqual(finding["evidence"]["status"], 1)
        with self.assertRaisesRegex(runtime_errors.CheckError, "closed again"):
            self.ledger.resolve(finding, "duplicate", dict(command_contracts.command_evidence(alternative), remedy="compatibility"))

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
        engine = execution_flow.Execution(device, config, runner, probe)
        machine_events = []
        runner.ui.events.add_sink(lambda event: machine_events.append(event.as_dict()))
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
        attributed = [event for event in machine_events if event['kind'] == 'observation.attribution']
        self.assertEqual(len(attributed), 1)
        self.assertEqual(attributed[0]['payload'], json.loads(json.dumps(events[0])))
        self.assertEqual(attributed[0]['command_id'], source.provenance.command_id)
        runner.confirm_discovery_observation(source, current)
        self.assertEqual(sum(event['kind'] == 'observation.attribution' for event in machine_events), 1)
        self.assertEqual(engine.recovery.used, 1)
        for change in ({"diskseq": "REPLACED"}, {"size": device.size - 512}, {"serial": "REPLACED"}):
            with self.subTest(change=change), self.assertRaises(runtime_errors.CheckError):
                runner.confirm_discovery_observation(source, dataclasses.replace(current, **change))


class FindingLifecycleTests(unittest.TestCase):
    def test_editing_or_deleting_public_findings_cannot_close_the_original(self):
        out = result_model.Outcome(warnings=["original cause"])
        ledger = evidence_ledger.EvidenceLedger(out, 8192)
        finding = ledger.finding("capability", "original cause", evidence={"notice": "original cause", "status": 1})
        finding.update(state="resolved", resolution="forged")
        finding["evidence"]["status"] = 0
        with self.assertRaisesRegex(runtime_errors.CheckError, "outside"):
            ledger.resolve(finding, "second forgery")
        out.findings.clear()
        assessment = ledger.assess(set(), "read")
        self.assertEqual(assessment.unresolved_findings, ("F001",))
        self.assertEqual(assessment.open_notices, ("original cause",))
        self.assertEqual(out.findings[0]["evidence"]["status"], 1)
        self.assertEqual(out.findings[0]["state"], "unresolved")

    def test_initial_unknown_or_unexplained_closed_states_are_rejected(self):
        ledger = evidence_ledger.EvidenceLedger(result_model.Outcome(), 8192)
        for state in ("invented", "resolved", "not-applicable", "unsupported-optional"):
            with self.subTest(state=state), self.assertRaises(runtime_errors.CheckError):
                ledger.finding("capability", "cause", state=state)
        self.assertEqual(ledger.outcome.findings, [])
        for state in ("resolved", "not-applicable", "unsupported-optional", "observed"):
            with self.subTest(state=state), self.assertRaises(runtime_errors.CheckError):
                ledger.finding("path-or-media", "Native path fault", state=state, resolution="ignore")


if __name__ == "__main__":
    unittest.main()


class CauseBoundNoticeTests(unittest.TestCase):
    """T10-59. Published labels carry no authority to close findings."""

    def setUp(self):
        self.out = result_model.Outcome()
        self.ledger = evidence_ledger.EvidenceLedger(self.out, 8192)
        self.message = "Same wording from two diagnostic attempts"
        self.first = self.ledger.finding("capability", "original", evidence={"notice": self.message})

    def test_a_copied_label_cannot_dismiss_unrelated_evidence(self):
        self.out.warnings.append(self.message)
        self.out.failures.append(self.message)
        self.out.limitations.append(self.message)
        self.ledger.resolve(self.first, "first issue resolved", {"notice": self.message})
        self.assertEqual(self.ledger.open_notices(), [self.message] * 3)
        self.assertFalse(self.ledger.assess(set(), "read").verdict.startswith("PASS"))

    def test_only_the_registered_occurrence_closes_even_after_reordering(self):
        self.ledger.warn(self.first, self.message)
        second = self.ledger.finding("capability", "repeat")
        self.ledger.warn(second, self.message)
        self.assertNotEqual(self.first["warning"]["id"], second["warning"]["id"])
        self.out.warnings.reverse()
        self.ledger.resolve(self.first, "first issue resolved")
        self.assertEqual(self.ledger.open_notices(), [self.message])
        self.assertIs(self.ledger.open_notices()[0], self.out.warnings[0])
        self.ledger.resolve(second, "second issue resolved")
        self.assertEqual(self.ledger.open_notices(), [])
        self.assertEqual(self.out.warnings, [self.message] * 2)
        self.out.warnings.append(self.out.warnings[0])
        self.assertEqual(self.ledger.open_notices(), [self.message])

    def test_no_forged_duplicate_or_retroactive_ownership(self):
        with self.assertRaises(runtime_errors.CheckError):
            self.ledger.warn(dict(self.first), self.message)
        self.ledger.warn(self.first, self.message)
        with self.assertRaises(runtime_errors.CheckError):
            self.ledger.warn(self.first, self.message)
        closed = self.ledger.finding("capability", "closed")
        self.ledger.resolve(closed, "settled")
        with self.assertRaises(runtime_errors.CheckError):
            self.ledger.warn(closed, self.message)
        self.assertEqual(self.out.warnings, [self.message])

    def test_command_owner_requires_unambiguous_observation_not_same_arguments(self):
        def issue(command_id):
            finding = self.ledger.finding("capability", "same command", evidence={
                "argv": ["journalctl", "--dmesg"], "provenance": {"command_id": command_id}})
            self.ledger.warn(finding, self.message)
            return finding

        first, second = issue("C1"), issue("C2")
        self.assertIs(self.ledger.warning_for_command("C2"), second)
        self.assertIsNone(self.ledger.warning_for_command(""))
        self.assertIsNone(self.ledger.warning_for_command("unknown"))
        self.ledger.resolve(second, "second command resolved")
        self.assertIsNone(self.ledger.warning_for_command("C2"))
        self.assertIs(self.ledger.warning_for_command("C1"), first)
        issue("C1")
        self.assertIsNone(self.ledger.warning_for_command("C1"))
