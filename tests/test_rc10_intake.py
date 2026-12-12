"""Fabricated RC10 field-shape and workflow regressions; no native device I/O."""
import copy
import dataclasses
import io
import json
import unittest
from unittest import mock

from disktest_core import admission, command_contracts, command_output, completion_checks, disk_health
from disktest_core import execution_flow, health_observation, linux_discovery, models, operator_review, plan_model
from disktest_core import runtime_errors, simulation, terminal_ui
from test_identity_051 import ata_translation
from test_probe import LinuxFixture
from test_qualification_083 import environment
from test_recovery_06 import Queue
from test_scsi_sense_051 import fixed_sense, sense_hex, install_sense_fixture
from test_smart_field_084 import capture, device as scsi_device, reply
from test_smart_recovery_051 import evidence, result, synthetic_device

MODEL = "SYNTHETIC-ATA-11-EXTENDED"
ERC = "SCT Error Recovery Control command not supported"
TIMEOUT_ROW = "188 Command_Timeout         -O--CK   100   100   000    -    0"
PHY_ROW = "0x0001  2            0  Command failed due to ICRC error"


def field_shape(status=4):
    obj = evidence(status)
    obj["smartctl"]["svn_revision"] = 5530
    obj["ata_smart_attributes"]["table"].append({
        "id": 188, "name": "Command_Timeout", "raw": {"value": 0, "string": "0"},
        "value": 100, "worst": 100, "thresh": 0, "when_failed": "",
        "flags": {"string": "-O--CK ", "value": 50}
    })
    if status == 4:
        obj["ata_sct_capabilities"] = {"value": 4133, "error_recovery_control_supported": False,
                                        "feature_control_supported": False, "data_table_supported": True}
        obj["sata_phy_event_counters"] = {"reset": False, "table": [
            {"id": 1, "name": "Command failed due to ICRC error", "size": 2, "value": 0, "overflow": False}]}
        obj["smartctl"]["output"].extend([TIMEOUT_ROW, ERC, PHY_ROW])
    return obj


class IntakeIdentity(unittest.TestCase):
    def selected(self, fixture):
        device = fixture.probe.discover("sdz", verbose=False)
        row = {key: getattr(device, key) for key in ("path", "serial", "wwn", "size", "major_minor", "diskseq")}
        row["model"] = MODEL[:16]
        row["transport"] = device.transport
        row["use"] = "unknown"
        ui = terminal_ui.UI("never", io.StringIO())
        with mock.patch.object(operator_review, "target_inventory", return_value=[row]), \
                mock.patch("builtins.input", return_value="1"):
            _path, selected = operator_review.select_target(models.Config(), fixture.runner, ui)
        return selected

    def test_selected_short_ata_model_remains_bound_through_discovery(self):
        with LinuxFixture() as fixture:
            ata_translation(fixture, MODEL)
            selected = self.selected(fixture)
            current = fixture.probe.discover("sdz", verbose=False)
            self.assertEqual(current.model, MODEL)
            self.assertEqual(current.kernel_identity["model"], MODEL[:16])
            self.assertFalse(current.reasons)
            operator_review.check_target_selection(current, selected)
            admission.expect_identity(current, models.Config(expect_model=MODEL[:16], expect_serial=current.serial))
            self.assertFalse(any(command_contracts.command_effect(argv) in ("metadata", "payload-write", "deallocate", "detach")
                                 for argv in fixture.runner.history))

    def test_changed_identity_and_arbitrary_prefix_remain_refused(self):
        with LinuxFixture() as fixture:
            ata_translation(fixture, MODEL)
            row = self.selected(fixture)
            current = fixture.probe.discover("sdz", verbose=False)
            for key, changed in (("serial", "OTHER"), ("wwn", "0x5000000000000002"),
                                 ("size", row["size"] + 512), ("major_minor", "240:83"),
                                 ("diskseq", "different"), ("model", MODEL[:15])):
                with self.subTest(key=key):
                    with self.assertRaises(runtime_errors.IdentityConflict):
                        operator_review.check_target_selection(current, dict(row, **{key: changed}))
            synthetic = copy.deepcopy(current)
            synthetic.kernel_identity = {}
            with self.assertRaises(runtime_errors.IdentityConflict):
                operator_review.check_target_selection(synthetic, row)
            with self.assertRaises(runtime_errors.IdentityConflict):
                operator_review.check_target_selection(current, dict(row, serial="", wwn=""))
            with self.assertRaises(runtime_errors.IdentityConflict):
                admission.expect_identity(current, models.Config(expect_model=MODEL[:16]))
            with self.assertRaises(runtime_errors.IdentityConflict):
                operator_review.check_target_selection(current, dict(row, logical=4096))
            synthetic = copy.deepcopy(current)
            synthetic.ata_model_binding = {}
            with self.assertRaises(runtime_errors.IdentityConflict):
                operator_review.check_target_selection(synthetic, row)


class IntakeHealth(unittest.TestCase):
    def test_inventory_only_carries_discovery_health_observation(self):
        dev, config, runner, probe, ui = environment("sata-hdd", profile="inventory")
        baseline_id = probe.last_smart["_disktest_observation"]["command_id"]
        workflow = execution_flow.Execution(dev, config, runner, probe, ui)
        outcome = workflow.execute()
        baseline = next(x for x in outcome.stage_results if x["key"] == "baseline")
        self.assertEqual(baseline["status"], "COMPLETE", ui.stream.getvalue())
        self.assertIn(baseline_id, {x["command_id"] for x in runner.observations})
        self.assertFalse(outcome.verdict.startswith("PASS"))
        self.assertEqual((outcome.read_bytes, outcome.written_bytes), (0, 0))
        self.assertFalse(any(command_contracts.command_effect(argv) in ("metadata", "payload-write", "deallocate", "detach")
                             for argv in runner.history))

    def test_earlier_owned_discovery_health_survives_later_query(self):
        dev, config, runner, probe, ui = environment("sata-hdd", profile="inventory")
        workflow = execution_flow.Execution(dev, config, runner, probe, ui)
        old = workflow.baseline_obj
        prior = probe.last_smart_result
        probe.smart(dev, announce=False)
        self.assertIsNot(prior, probe.last_smart_result)
        self.assertIs(workflow.smart_source(old), prior)
        altered = copy.deepcopy(old)
        altered["_disktest_observation"]["command_id"] = "not-owned"
        self.assertIsNone(workflow.smart_source(altered))
        altered = copy.deepcopy(probe.last_smart)
        altered["smart_status"]["passed"] = False
        self.assertIsNone(workflow.smart_source(altered))

    def test_native_discovery_epoch_is_attributed_without_a_second_query(self):
        with LinuxFixture() as fixture:
            ata_translation(fixture, MODEL)
            current = fixture.probe.discover("sdz", verbose=False)
            old = fixture.probe.last_smart_result
            captured = old.provenance.target_context
            workflow = execution_flow.Execution(current, models.Config(profile="inventory",
                simulate="independent-fixture", log_level="none"), fixture.runner, fixture.probe)
            self.assertNotEqual(captured.epoch, fixture.runner.target_context.epoch)
            before = list(fixture.runner.history)
            self.assertIs(workflow.smart_source(workflow.baseline_obj), old)
            self.assertEqual(fixture.runner.history, before)
            self.assertEqual(old.provenance.target_context, captured)

    def test_missing_capture_is_limited_and_post_still_runs(self):
        dev, config, runner, probe, ui = environment("sata-hdd", profile="inventory")
        probe.last_smart_result = None
        # A stale decoded object alone cannot be credited when the actual
        # command handle is absent.
        outcome = execution_flow.Execution(dev, config, runner, probe, ui).execute()
        self.assertEqual([(s["key"], s["status"]) for s in outcome.stage_results],
                         [("baseline", "LIMITED"), ("post", "COMPLETE")])
        self.assertFalse(outcome.verdict.startswith("PASS"))

    def test_independent_health_predicate_rejects_foreign_document(self):
        dev, config, runner, probe, ui = environment("sata-hdd", profile="inventory")
        source = probe.last_smart_result
        obj = json.loads(source.stdout)
        obj["serial_number"] = "unrelated-fixture"
        provenance = runner.command_started(source.argv)
        foreign = runner.command_finished(models.CommandResult(source.argv, 0, json.dumps(obj)), provenance)
        with self.assertRaises(runtime_errors.CheckError):
            completion_checks.validate_stage_completion("baseline", [foreign],
                {"health_available": True, "health_source_id": foreign.provenance.command_id}, runner.target_context)


class AtaOptionalRole(unittest.TestCase):
    def test_field_shape_recovers_via_independent_core(self):
        old, core = field_shape(), field_shape(0)
        core["smartctl"]["output"].append("188 Command_Timeout 0x0032 100 100 000 Old_age Always - 0")
        self.assertEqual(command_output.smart_diagnostic_lines(old, result(old)), [ERC])
        queue = Queue([result(old), result(core)])
        probe = linux_discovery.Probe(queue)
        obj, issues = probe.smart(synthetic_device(), announce=False)
        self.assertEqual([cmd[0] for cmd in queue.history], ["smartctl", "smartctl"])
        self.assertIn("-x", queue.history[0])
        self.assertNotIn("-x", queue.history[1])
        self.assertTrue({"-i", "-H", "-c", "-A", "xerror,error", "xselftest,selftest"} <= set(queue.history[1]))
        self.assertFalse(issues)
        self.assertEqual(obj["smartctl"]["exit_status"], 0)
        self.assertTrue(probe.last_smart_recovered)
        self.assertEqual([sample["status"] for sample in probe.last_smart_query["attempts"]], [4, 0])

    def test_uncorroborated_zero_or_mixed_fault_stays_unresolved(self):
        for scenario in ("phy", "phy_without_line", "phy_reset", "phy_overflow", "timeout", "capability", "capability_bits", "native", "stderr", "structured", "health-bit"):
            with self.subTest(scenario=scenario):
                old = field_shape()
                stderr = ""
                if scenario in ("phy", "phy_without_line"):
                    old["sata_phy_event_counters"]["table"][0]["value"] = 1
                    if scenario == "phy_without_line":
                        old["smartctl"]["output"].remove(PHY_ROW)
                elif scenario == "phy_reset":
                    old["sata_phy_event_counters"]["reset"] = True
                elif scenario == "phy_overflow":
                    old["sata_phy_event_counters"]["table"][0]["overflow"] = True
                elif scenario == "timeout":
                    old["ata_smart_attributes"]["table"][-1]["raw"]["value"] = 1
                elif scenario == "capability":
                    old["ata_sct_capabilities"]["error_recovery_control_supported"] = True
                elif scenario == "capability_bits":
                    old["ata_sct_capabilities"]["value"] |= 8
                elif scenario == "native":
                    old["smartctl"]["output"].append("Read SMART data failed: checksum mismatch")
                elif scenario == "stderr":
                    stderr = "Read SMART data failed: Input/output error"
                elif scenario == "structured":
                    old["smartctl"]["messages"] = [{"string": "Command failed due to ICRC error", "severity": "error"}]
                else:
                    old["smartctl"]["exit_status"] = 12
                self.assertFalse(disk_health.optional_smart_cause(old, result(old, stderr=stderr)))


    def test_unexplained_status_four_allows_read_only_core_without_erasing_failure(self):
        old, core = field_shape(), field_shape(0)
        old["smartctl"]["output"] = old["smartctl"]["output"][:-3]
        old.pop("sata_phy_event_counters")
        old.pop("ata_sct_capabilities")
        target = synthetic_device()
        target.kernel_identity = {"model": target.model, "serial": target.serial, "wwn": target.wwn}
        target.block_geometry = {"size": target.size, "logical": target.logical, "physical": target.physical,
                                 "ioctl_verified": True}
        queue = Queue([result(old), result(core)])
        probe = linux_discovery.Probe(queue)
        obj, issues = probe.smart(target, announce=False)
        self.assertEqual(obj["smartctl"]["exit_status"], 4)
        self.assertIn("a command failed", issues)
        self.assertEqual(len(queue.history), 2)
        self.assertFalse(probe.last_smart_recovered)
        self.assertEqual([sample["status"] for sample in probe.last_smart_query["attempts"]], [4, 0])

    def test_clean_core_cannot_clear_wrong_identity_or_new_timeout(self):
        for changed in ("serial_number", "timeout"):
            with self.subTest(changed=changed):
                old, core = field_shape(), field_shape(0)
                if changed == "serial_number":
                    old["serial_number"] = core["serial_number"] = "other-target"
                else:
                    core["ata_smart_attributes"]["table"][-1]["raw"]["value"] = 1
                queue = Queue([result(old), result(core)])
                probe = linux_discovery.Probe(queue)
                obj, issues = probe.smart(synthetic_device(), announce=False)
                self.assertEqual(obj["smartctl"]["exit_status"], 4)
                self.assertTrue(issues)
                self.assertFalse(probe.last_smart_recovered)
                self.assertEqual(len(probe.last_smart_query["attempts"]), 2)


class ScsiActivityRoles(unittest.TestCase):
    def test_exclusive_activity_is_not_selftest_or_idle(self):
        for ascq, expected in ((4, "format"), (9, "self-test"), (27, "sanitize")):
            with self.subTest(ascq=ascq):
                sense = models.CommandResult(["sg_requests"], 0, sense_hex(fixed_sense(2, 4, ascq)))
                observed = disk_health.scsi_activity_observation(sense)
                self.assertEqual(observed.operation, expected)
                self.assertIs(observed.ready, False)
                self.assertIs(observed.running, True if ascq == 9 else None)

    def test_exclusive_operations_hold_real_discovery_policy(self):
        for code in (4, 7, 27):
            with self.subTest(code=code), LinuxFixture() as fixture:
                install_sense_fixture(fixture, fixed_sense(2, 4, code))
                target = fixture.probe.discover("sdz", verbose=False)
                self.assertEqual(plan_model.derive_policy(target, models.Config()).profile, "inventory")
                self.assertIsNone(target.selftest_active)
                self.assertIn("H-IDLE", {finding.code for finding in target.admission_findings})

    def test_unchanged_ambiguous_pair_does_not_repeat_descriptor_question(self):
        old = capture("core")
        sense = fixed_sense()
        sense[15] = 0x80
        # Vendor-specific bytes are deliberately fabricated. The descriptor
        # envelope preserves the observed field shape 02/03/80 with SKSV=1,
        # progress=0, and therefore no independent proof of idle.
        desc = bytes([0x72,0,0,0,0,0,0,0x12, 2,6,0,0,0x80,0,0,0,
                      3,2,0,0, 0x80,4,0,0,0,0])
        class DescriptorQueue(Queue):
            def run(self, argv, **kwargs):
                if argv[0] == "sg_requests" and "--desc" in argv:
                    self.history.append(list(argv))
                    return self.command_finished(models.CommandResult(argv, 0, sense_hex(desc)), self.command_started(argv))
                return super().run(argv, **kwargs)
        queue = DescriptorQueue([reply(old), reply(old), reply(old), reply(old)],
            sense=models.CommandResult(["sg_requests"], 0, sense_hex(sense)))
        target = scsi_device()
        target.kernel_identity = {"serial": target.serial, "wwn": target.wwn}
        target.block_geometry = {"size": target.size, "logical": target.logical, "physical": target.physical,
                                 "ioctl_verified": True}
        probe = linux_discovery.Probe(queue)
        for index in range(2):
            obj, issues = probe.smart(target, announce=False)
            self.assertIsNone(disk_health.selftest_state(obj, "scsi")[0])
            self.assertTrue(any("idle state unresolved" in issue for issue in issues))
            if index == 0:
                candidate = probe.last_smart_query["activity"][1]
                self.assertEqual(candidate["descriptor_types"], (2, 3, 0x80))
                self.assertIsNone(candidate["running"])
                self.assertIsNone(candidate["exclusive"])
            else:
                self.assertTrue(probe.last_smart_query["activity_alternate_deferred"]["prior_observation_id"])
        self.assertEqual(sum(argv[0] == "sg_requests" and "--desc" in argv for argv in queue.history), 1)
        self.assertEqual(sum(argv[0] == "sg_requests" and "--desc" not in argv for argv in queue.history), 2)
        probe.smart(dataclasses.replace(target, diskseq="another-instance"), announce=False)
        self.assertEqual(sum(argv[0] == "sg_requests" and "--desc" in argv for argv in queue.history), 2)
        queue.sense = models.CommandResult(["sg_requests"], 0, sense_hex(fixed_sense(2, 4, 9)))
        obj, _issues = probe.smart(target, announce=False)
        self.assertIs(disk_health.selftest_state(obj, "scsi")[0], True)
        self.assertEqual(sum(argv[0] == "sg_requests" and "--desc" in argv for argv in queue.history), 2)


class NvmeScope(unittest.TestCase):
    def test_controller_smart_is_not_a_namespace_lba_witness(self):
        dev, config, runner, probe, ui = environment("nvme-ssd", profile="inventory")
        source = copy.deepcopy(probe.last_smart)
        source["nvme_namespaces"] = [{"id": dev.nsid, "formatted_lba_size": dev.logical, "size": {"bytes": dev.size}}]
        disk_health.validate_smart_binding(dev, source)
        self.assertEqual(health_observation.decode_health(source)["nvme_smart_scope"], "controller-wide")
        for changed in ({"id": dev.nsid + 1}, {"formatted_lba_size": dev.logical * 2}, {"size": {"bytes": dev.size + dev.logical}}):
            altered = copy.deepcopy(source)
            altered["nvme_namespaces"][0].update(changed)
            with self.assertRaises(runtime_errors.CheckError):
                disk_health.validate_smart_binding(dev, altered)
