"""Anonymized workshop SMART responses; replay only, never native device I/O."""
import copy
import io
import json
from pathlib import Path
import unittest
from unittest import mock

import subprocess
from disktest_core import health_observation
from disktest_core import command_contracts
from disktest_core import command_output
from disktest_core import constants
from disktest_core import disk_health
from disktest_core import evidence_ledger
from disktest_core import execution_flow
from disktest_core import linux_discovery
from disktest_core import models
from disktest_core import capabilities
from disktest_core import plan_model
from disktest_core import result_model
from disktest_core import runtime_errors
from disktest_core import simulation
from disktest_core import terminal_ui

from test_recovery_06 import Queue


FIXTURE = Path(__file__).parent / "fixtures" / "field_084" / "scsi_optional_statistics.json"
OPTIONAL = "Device does not support General statistics and performance logging"


def capture(kind="core", with_background=True):
    stored = json.loads(FIXTURE.read_text(encoding="utf-8"))
    obj = stored[kind]
    if kind == "core" and with_background:
        # RC9 deliberately asks for the background page alongside the core
        # report if it was observed on -x. This is a synthetic derivative of
        # the two frozen observations, NOT a newly captured hardware response.
        obj["scsi_background_scan"] = copy.deepcopy(stored["extended"]["scsi_background_scan"])
    return obj


def reply(obj, **flags):
    return models.CommandResult(obj["smartctl"]["argv"], obj["smartctl"]["exit_status"],
                            json.dumps(obj), **flags)


def parsed(obj):
    return disk_health.smart_response(reply(obj))


def device():
    obj = capture()
    return models.Device(obj["device"]["name"], kname="SYNTHETIC-SCSI-084",
        major_minor="240:84", diskseq="84", model=obj["scsi_product"],
        serial=obj["serial_number"], firmware=obj["scsi_revision"],
        vendor=obj["scsi_vendor"], wwn=obj["logical_unit_id"],
        protocol="scsi", smart_type="scsi", transport="sas", media="hdd",
        logical=obj["logical_block_size"], physical=obj["physical_block_size"],
        size=obj["user_capacity"]["bytes"])


def prepend_record(obj, kind=1, status=0):
    current = copy.deepcopy(obj)
    records = [obj["scsi_self_test_" + str(i)] for i in range(5)]
    for i, record in enumerate(records, 1):
        current["scsi_self_test_" + str(i)] = copy.deepcopy(record)
    current["scsi_self_test_0"] = {
        "code": {"value": kind}, "result": {"value": status},
        "power_on_time": {"hours": 46016},
    }
    return current


class FieldSmartRecovery084(unittest.TestCase):
    def test_exact_absent_optional_page_is_classified_and_visible(self):
        obj = capture("extended")
        self.assertEqual(command_output.smart_diagnostic_lines(obj, reply(obj)), [OPTIONAL])
        self.assertEqual(disk_health.scsi_optional_smart_cause(obj, reply(obj)), OPTIONAL)
        lines, _ = command_output.diagnostic_excerpt(["Unrelated health context"] * 40 + [OPTIONAL])
        self.assertIn(OPTIONAL, lines)

    def test_field_pair_recovers_only_after_core_and_fresh_idle_evidence(self):
        # The workshop log contains no REQUEST SENSE. Queue supplies a
        # separate synthetic idle response; this is replayed admission only.
        queue = Queue([reply(capture("extended")), reply(capture())])
        probe = linux_discovery.Probe(queue)
        dev = device()
        with mock.patch.object(subprocess, "Popen", side_effect=AssertionError("native process")):
            probe._enrich(dev, verbose=False)
        self.assertFalse(dev.reasons)
        self.assertFalse(probe.last_smart_issues)
        self.assertTrue(probe.last_smart_recovered)
        self.assertIs(dev.selftest_active, False)
        self.assertEqual([argv[0] for argv in queue.history], ["smartctl", "smartctl", "sg_requests"])
        self.assertEqual(probe.last_smart["scsi_self_test_3"], capture()["scsi_self_test_3"])
        policy = plan_model.derive_policy(dev, models.Config(platform="generic-linux"))
        self.assertEqual(policy.profile, "hdd")
        self.assertEqual(dev.health["scsi_non_medium_errors"], 8)

    def test_field_recovery_reaches_normal_hdd_execution_through_real_gates(self):
        class FieldRunner(simulation.SimRunner):
            """Captured SMART pair; all topology, progress, sense and I/O are synthetic."""
            def __init__(self, ui):
                super().__init__("sas-hdd", ui)
                self.device = device()
                self.device.rpm = capture()["rotation_rate"]
                self.device.block_geometry = {"logical": self.device.logical,
                    "physical": self.device.physical, "size": self.device.size,
                    "ioctl_verified": True, "source": "SYNTHETIC topology for field replay"}
                self.recorded_history = [capture()["scsi_self_test_" + str(i)] for i in range(5)]
                self.synthetic_history = []
                self.completed_sequence = self.selftest_sequence
                self.device.health = health_observation.decode_health(capture())

            def telemetry(self, advance=True):
                if not hasattr(self, "recorded_history"):
                    return super().telemetry(advance)
                super().telemetry(advance)  # Advance only the in-memory test state.
                if self.selftest_sequence != self.completed_sequence:
                    self.synthetic_history.insert(0, {
                        "code": {"value": self.selftest_kind}, "result": {"value": 0},
                        "power_on_time": {"hours": 46016 + self.selftest_sequence},
                    })
                    self.completed_sequence = self.selftest_sequence
                obj = capture()
                for i, record in enumerate(self.synthetic_history + self.recorded_history):
                    obj["scsi_self_test_" + str(i)] = copy.deepcopy(record)
                if self.selftest_active:
                    obj["scsi_self_test_status"] = {"in_progress": True}
                obj["smartctl"]["output"].append(
                    "[SYNTHETIC] Current self-test activity/completions are generated for this replay.")
                return obj

            def run(self, argv, **kwargs):
                if argv[0] == "smartctl" and "--json=o" in argv and "-x" in argv:
                    command_contracts.validate_command_contract(argv)
                    self.history.append(list(argv))
                    provenance = self.command_started(argv)
                    obj = capture("extended")
                    obj["smartctl"]["argv"] = list(argv)
                    return self.command_finished(models.CommandResult(list(argv), 4,
                        json.dumps(obj), elapsed=0.001), provenance)
                return super().run(argv, **kwargs)

        with mock.patch.object(subprocess, "Popen", side_effect=AssertionError("native process")):
            ui = terminal_ui.UI("never", io.StringIO())
            runner = FieldRunner(ui)
            probe = simulation.SimProbe(runner, ui)
            # Use production enrichment to establish the actual failed -x /
            # successful -a recovery before simulated topology is discovered.
            probe._enrich(runner.device, verbose=False)
            dev = probe.discover(runner.device.path, verbose=False)
            config = models.Config(simulate="sas-hdd", device=dev.path, platform="generic-linux",
                allow_destructive=True, job_check="yes", audited=True, log_level="none",
                expect_serial=dev.serial)
            capabilities.snapshot_tool_availability(config, dev, runner)
            policy = plan_model.derive_policy(dev, config)
            plan_model.approve_plan(dev, config, policy)
            execution = execution_flow.Execution(dev, config, runner, probe, ui)
            outcome = execution.execute()
        self.assertEqual(policy.profile, "hdd")
        required = {"baseline", "short", "prepare", "filesystem", "front", "teardown", "zero", "post"}
        self.assertEqual(set(execution.required_steps), required)
        self.assertTrue(required <= set(outcome.completed), ui.stream.getvalue())
        self.assertEqual(outcome.verdict, "PASS — PROCEDURE COMPLETED", ui.stream.getvalue())
        self.assertEqual(outcome.full_written_bytes, dev.size)
        self.assertEqual(outcome.persisted_bytes, dev.size)
        self.assertEqual(outcome.written_bytes, dev.size)
        self.assertEqual(outcome.read_bytes, constants.GIB)
        self.assertEqual(outcome.compared_bytes, constants.GIB)
        self.assertEqual(outcome.full_compared_bytes, 0)
        self.assertFalse(outcome.required_missing)
        writes = [dict(arg.split("=", 1) for arg in argv[1:] if "=" in arg)
                  for argv in runner.history if argv[0] == "dd" and "if=/dev/zero" in argv]
        self.assertGreater(len(writes), 1)
        cursor = 0
        for options in writes:
            self.assertEqual(int(options.get("seek", "0")), cursor)
            cursor += int(options["count"])
        self.assertEqual(cursor, dev.size)
        self.assertEqual(sum("-x" in argv for argv in runner.history), 1)
        self.assertTrue(any(argv[0] == "sg_requests" for argv in runner.history))
        self.assertTrue(any(OPTIONAL in note for note in outcome.diagnostic_notes))
        histories = [value for key, value in probe.last_smart.items() if key.startswith("scsi_self_test_")]
        self.assertIn(capture()["scsi_self_test_3"], histories)
        self.assertEqual(runner.synthetic_history[0]["code"]["value"], 1)

    def test_unchanged_reserved_or_abort_history_is_not_a_new_test(self):
        for kind in (3, 4, 7):
            for status in (0, 1, 2):
                with self.subTest(kind=kind, status=status):
                    old, core = parsed(capture("extended")), parsed(capture())
                    for obj in (old, core):
                        obj["scsi_self_test_3"]["code"]["value"] = kind
                        obj["scsi_self_test_3"]["result"]["value"] = status
                    self.assertEqual(disk_health.scsi_core_evidence_error(old, core), "")
                    self.assertIsNone(disk_health.selftest_state(core, "scsi")[0])
                    outcome = result_model.Outcome()
                    self.assertIn("short", evidence_ledger.EvidenceLedger(outcome, device().size).missing_requirements({"short"}))

    def test_cached_route_retains_reserved_history_through_a_fresh_short_result(self):
        latest = prepend_record(capture())
        queue = Queue([reply(capture("extended")), reply(capture()), reply(latest)])
        probe = linux_discovery.Probe(queue)
        probe.smart(device())
        obj, issues = probe.smart(device())
        self.assertFalse(issues)
        self.assertEqual(obj["scsi_self_test_4"], capture()["scsi_self_test_3"])
        self.assertEqual(sum("-x" in argv for argv in queue.history), 1)
        self.assertEqual(sum("-a" in argv for argv in queue.history), 2)
        self.assertEqual(sum(argv[0] == "sg_requests" for argv in queue.history), 2)

    def test_requested_short_test_requires_a_fresh_matching_completion(self):
        for kind in (None, 0, 1, 2, 3, 4, 5, 6, 7):
            with self.subTest(completion_kind=kind):
                latest = capture() if kind is None else prepend_record(capture(), kind=kind)
                queue = Queue([reply(capture("extended")), reply(capture()), reply(capture()),
                    models.CommandResult(["smartctl"], 0, "Synthetic self-test accepted\n"), reply(latest)])
                probe, dev = linux_discovery.Probe(queue), device()
                probe._enrich(dev, verbose=False)
                execution = execution_flow.Execution(dev, models.Config(platform="generic-linux"), queue, probe)
                # Isolate result attribution; separate tests exercise actual
                # core recovery, identity and current idle-state admission.
                with mock.patch.object(execution, "gate"), mock.patch.object(execution, "watch_target"), \
                        mock.patch.object(subprocess, "Popen", side_effect=AssertionError("native process")):
                    if kind == 1:
                        execution.run_selftest("short")
                    else:
                        with self.assertRaises(runtime_errors.CheckError):
                            execution.run_selftest("short")
                self.assertEqual(bool(execution._stage_proof and execution._stage_proof["predicate"] == "fresh-firmware-result"), kind == 1)

    def test_changed_or_new_reserved_history_is_not_accepted_by_cached_route(self):
        old = parsed(capture())
        for current in (prepend_record(capture(), kind=7), prepend_record(capture(), kind=3),
                        prepend_record(capture(), kind=4)):
            with self.subTest(latest=current["scsi_self_test_0"]):
                self.assertTrue(disk_health.scsi_core_evidence_error(old, parsed(current), continuing=True))
        changed = copy.deepcopy(old)
        changed["scsi_self_test_3"]["power_on_time"]["hours"] += 1
        self.assertTrue(disk_health.scsi_core_evidence_error(old, changed, continuing=True))
        # Equality with an old reserved record must not make a duplicate new
        # entry acceptable, even when every historical field is identical.
        duplicate = prepend_record(capture())
        duplicate["scsi_self_test_0"] = copy.deepcopy(old["scsi_self_test_3"])
        self.assertTrue(disk_health.scsi_core_evidence_error(old, parsed(duplicate), continuing=True))
        additional = copy.deepcopy(old)
        additional["scsi_self_test_5"] = copy.deepcopy(old["scsi_self_test_3"])
        self.assertTrue(disk_health.scsi_core_evidence_error(old, additional))

    def test_malformed_active_or_failed_reserved_records_remain_unresolved(self):
        for field, value in (("code", None), ("code", True), ("code", "7"), ("code", 8),
                             ("result", None), ("result", True), ("result", "0"),
                             ("result", 3), ("result", 7), ("result", 8), ("result", 15)):
            with self.subTest(field=field, value=value):
                old, core = parsed(capture("extended")), parsed(capture())
                for obj in (old, core):
                    obj["scsi_self_test_3"][field]["value"] = value
                self.assertTrue(disk_health.scsi_core_evidence_error(old, core))

    def test_unknown_current_status_and_unavailable_sense_never_prove_idle(self):
        bad_sense = models.CommandResult(["sg_requests"], 0, "unparseable sense\n")
        queue = Queue([reply(capture("extended")), reply(capture())], sense=bad_sense)
        obj, issues = linux_discovery.Probe(queue).smart(device())
        self.assertTrue(any("SCSI idle state unresolved" in issue for issue in issues))
        self.assertIsNone(disk_health.selftest_state(obj, "scsi")[0])
        for value in ("false", 0, [], None):
            with self.subTest(value=value):
                old, core = parsed(capture()), parsed(capture())
                core["scsi_self_test_status"] = {"in_progress": value}
                self.assertTrue(disk_health.scsi_core_evidence_error(old, core))

    def test_active_sense_is_preserved_as_active_not_reclassified_idle(self):
        sense = models.CommandResult(["sg_requests"], 0,
            " 00  70 00 02 00 00 00 00 0a  00 00 00 00 04 09 00 00\n"
            " 10  00 00\n")
        queue = Queue([reply(capture("extended")), reply(capture())], sense=sense)
        obj, issues = linux_discovery.Probe(queue).smart(device())
        self.assertFalse(issues)
        self.assertIs(disk_health.selftest_state(obj, "scsi")[0], True)

    def test_optional_wording_cannot_clear_mixed_bits_or_additional_faults(self):
        for status in (0, 1, 2, 5, 6, 8, 12, 20, 68, 132, -1, 256):
            obj = capture("extended")
            obj["smartctl"]["exit_status"] = status
            with self.subTest(status=status):
                self.assertFalse(disk_health.scsi_optional_smart_cause(obj, reply(obj)))
        for message in ("SMART checksum failure", "Input/output error", "Permission denied",
                        "Transport timeout", "Read SMART Data failed: scsi error device not ready",
                        "Device does not support Self Test logging"):
            obj = capture("extended")
            obj["smartctl"]["output"].append(message)
            with self.subTest(message=message):
                self.assertFalse(disk_health.scsi_optional_smart_cause(obj, reply(obj)))
        for flags in ({"truncated": True}, {"timed_out": True}, {"interrupted": True},
                      {"stderr": "Permission denied"}):
            obj = capture("extended")
            with self.subTest(flags=flags):
                self.assertFalse(disk_health.scsi_optional_smart_cause(obj, reply(obj, **flags)))

    def test_clean_core_still_requires_matching_identity_geometry_and_counters(self):
        original = parsed(capture("extended"))
        for path, value in ((["serial_number"], "CHANGED"), (["logical_unit_id"], "0x5000000000000999"),
                            (["logical_block_size"], 4096), (["user_capacity", "bytes"], 4096),
                            (["smart_status", "passed"], False),
                            (["scsi_error_counter_log", "read", "total_uncorrected_errors"], 1)):
            current = parsed(capture())
            destination = current
            for key in path[:-1]:
                destination = destination[key]
            destination[path[-1]] = value
            with self.subTest(path=path):
                self.assertTrue(disk_health.scsi_core_evidence_error(original, current))
        for key in ("scsi_error_counter_log", "scsi_self_test_3"):
            current = parsed(capture())
            current.pop(key)
            with self.subTest(key=key):
                self.assertTrue(disk_health.scsi_core_evidence_error(original, current))

    def test_unknown_grown_defect_byte_length_survives_optional_recovery(self):
        extended, core = capture("extended"), capture()
        for obj in (extended, core):
            obj.pop("scsi_grown_defect_list")
            obj["smartctl"]["output"] = [line for line in obj["smartctl"]["output"]
                                          if not line.startswith("Elements in grown defect list:")]
        extended["smartctl"]["output"].append("Grown defect list length=1 bytes [unknown number of elements]")
        queue = Queue([reply(extended), reply(core)])
        probe = linux_discovery.Probe(queue)
        obj, issues = probe.smart(device())
        self.assertFalse(issues)
        health = health_observation.decode_health(obj)
        self.assertTrue(health["scsi_grown_defect_unknown"])
        self.assertNotIn("scsi_grown_defect_list", health)
        self.assertTrue(probe.last_smart_limitations)
        restricted = device()
        restricted.telemetry_limitations = list(probe.last_smart_limitations)
        config = models.Config(platform="generic-linux", brand="HPE", discard=True)
        policy = plan_model.derive_policy(restricted, config)
        self.assertEqual(policy.profile, "hdd")
        operations = {row.key: row.state for row in plan_model.operation_states(restricted, config, policy)}
        for key in ("zero", "discard"):
            self.assertNotEqual(operations.get(key), "ON", key)
        for key in ("front", "tail", "read"):
            self.assertEqual(operations.get(key), "ON", key)


if __name__ == "__main__":
    unittest.main()
