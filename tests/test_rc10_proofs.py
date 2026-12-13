"""Independent RC10 field-derived proof and kernel controls (no physical I/O)."""

import dataclasses
import io
import json
import subprocess
import unittest
from unittest import mock

from disktest_core import command_builders, command_contracts, constants
from disktest_core import evidence_ledger, execution_flow, models, result_model
from disktest_core import dispatch, recovery_control
from disktest_core import runtime_errors, simulation, storage_state, terminal_ui
from support.workflow import complete, environment


class ObligationWitnesses(unittest.TestCase):
    def setUp(self):
        guard = mock.patch.object(subprocess, "Popen", side_effect=AssertionError("Physical/native I/O forbidden"))
        guard.start()
        self.addCleanup(guard.stop)
        self.runner = simulation.SimRunner("sata-hdd", terminal_ui.UI("never", io.StringIO()))
        self.device = dataclasses.replace(self.runner.device, size=8192, block_geometry={})
        self.target = self.runner.set_target_context(self.device)
        self.ledger = evidence_ledger.EvidenceLedger(result_model.Outcome(), self.device.size)
        self.ledger.bind(self.runner, self.target)
        self.scope = {"endpoint": self.device.path, "parent_endpoint": self.device.path,
                      "base_offset": 0, "extent": self.device.size}

    def source(self, argv, stdout="", stderr=""):
        return self.runner.command_finished(models.CommandResult(list(argv), 0, stdout, stderr), self.runner.command_started(argv))

    def sample(self, offset=0, length=4096):
        argv = command_builders.fio_commands(self.device, self.device.path, offset, length, "sample")[0][0]
        document = {"jobs": [{"read": {"io_bytes": length}, "write": {"io_bytes": length}, "error": 0}]}
        return self.source(argv, json.dumps(document))

    def barriers(self):
        return [self.source(argv) for argv in command_builders.flush_commands(self.device, self.device.path)]

    def test_real_plan_rejects_wrong_tail(self):
        def wrong_tail(workflow):
            length = workflow.config.sample_bytes
            workflow.fio(workflow.target(), workflow.device.size - 2 * length, length, "sample")
            workflow.operation_proof("tail", "sample-integrity")
        with mock.patch.object(execution_flow.Execution, "tail_sample", wrong_tail):
            outcome, _, _, _ = complete("hpe-hdd", sample_bytes=constants.MIB)
        self.assertIn("tail", outcome.required_missing)
        self.assertNotEqual(outcome.disposition, "pass")

    def test_real_plan_rejects_short_tail(self):
        def short_tail(workflow):
            length = workflow.config.sample_bytes // 2
            workflow.fio(workflow.target(), workflow.device.size - length, length, "sample")
            workflow.operation_proof("tail", "sample-integrity")
        with mock.patch.object(execution_flow.Execution, "tail_sample", short_tail):
            outcome, _, _, _ = complete("hpe-hdd", sample_bytes=constants.MIB)
        self.assertIn("tail", outcome.required_missing)
        self.assertNotEqual(outcome.disposition, "pass")

    def test_real_plan_rejects_new_write_without_fresh_sample_proof(self):
        original = execution_flow.Execution.tail_sample

        def changed_tail(workflow):
            original(workflow)
            length = workflow.config.sample_bytes
            start = workflow.device.size - length
            argv = command_builders.fio_commands(workflow.device, workflow.target(), start, length, "sample")[0][0]
            later, _ = workflow.surface_run(argv)
            workflow.record_range("write", start, length, later, workflow.target())
        with mock.patch.object(execution_flow.Execution, "tail_sample", changed_tail):
            outcome, _, _, _ = complete("hpe-hdd", sample_bytes=constants.MIB)
        self.assertIn("tail", outcome.required_missing)
        self.assertNotEqual(outcome.disposition, "pass")

    def test_real_plan_valid_tail_control(self):
        outcome, workflow, _, _ = complete("hpe-hdd", sample_bytes=constants.MIB)
        self.assertEqual(outcome.disposition, "pass")
        tail = [record for record in outcome.completion_records if record["step"] == "tail" and record["kind"] != "stage"]
        ranges = {(r["range_start"], r["range_bytes"]) for r in tail}
        self.assertEqual(ranges, {(workflow.device.size - constants.MIB, constants.MIB)})

    def test_crc_sample_cannot_supply_full_zero_comparison(self):
        sample = self.sample(0, 8192)
        with self.assertRaises(runtime_errors.CheckError):
            self.ledger.record_range("compare", 0, 8192, sample, step="compare", scope=self.scope)

    def test_zero_comparison_positive_control(self):
        argv = command_builders.fio_commands(self.device, self.device.path, 0, 8192, "compare")[0][0]
        result = self.source(argv, json.dumps({"jobs": [{"read": {"io_bytes": 8192}, "write": {"io_bytes": 0}, "error": 0}]}))
        self.ledger.record_range("compare", 0, 8192, result, step="compare", scope=self.scope)
        self.ledger.record_stage("compare", "full-expected-data-comparison", [result], {})
        self.assertEqual(self.ledger.assess({"compare"}, "hdd").disposition, "pass")

    def test_cross_stage_barriers_cannot_persist_sample(self):
        write = self.ledger.record_range("write", 0, 4096, self.sample(), step="tail", scope=self.scope)
        with self.assertRaises(runtime_errors.CheckError):
            self.ledger.record_range("persist", 0, 4096, self.barriers(), step="zero", scope=self.scope,
                                     dependencies=[write["id"]])

    def test_same_stage_matching_barriers_positive_control(self):
        write = self.ledger.record_range("write", 0, 4096, self.sample(), step="tail", scope=self.scope)
        self.ledger.record_range("persist", 0, 4096, self.barriers(), step="tail", scope=self.scope,
                                 dependencies=[write["id"]])
        self.assertEqual(self.ledger.outcome.persisted_bytes, 4096)

    def test_partial_overlapping_effect_invalidates_current_only(self):
        argv = command_builders.zero_range_command(self.device, self.device.path, 0, 8192)
        source = self.source(argv, stderr="8192 bytes copied\n")
        write = self.ledger.record_range("write", 0, 8192, source, step="zero", scope=self.scope)
        self.ledger.record_range("persist", 0, 8192, self.barriers(), step="zero", scope=self.scope,
                                 dependencies=[write["id"]])
        affected = command_builders.zero_range_command(self.device, self.device.path, 4096, 4096)
        self.ledger.note_effect("zero", 4096, 4096, self.scope, affected)
        self.assertEqual(self.ledger.stage_current_ranges("zero", "persist"), ((0, 4096),))
        self.assertEqual(self.ledger.outcome.current_coverage["persist"], [(0, 4096)])
        self.assertEqual(self.ledger.outcome.coverage["persist"], [(0, 8192)])
        with self.assertRaises(runtime_errors.CheckError):
            self.ledger.record_range("persist", 0, 8192, self.barriers(), step="zero", scope=self.scope,
                                     dependencies=[write["id"]])

    def test_older_observation_cannot_cover_newer_effect(self):
        argv = command_builders.read_command(self.device.path, 8192)
        result = self.source(argv, stderr="8192 bytes copied\n")
        effect = command_builders.zero_range_command(self.device, self.device.path, 4096, 4096)
        self.ledger.note_effect("zero", 4096, 4096, self.scope, effect)
        with self.assertRaises(runtime_errors.CheckError):
            self.ledger.record_range("read", 0, 8192, result, step="read", scope=self.scope)
        self.assertEqual(self.ledger.outcome.read_bytes, 0)

    def test_normal_later_phase_does_not_erase_historical_sample(self):
        outcome, workflow, _, _ = complete("sata-hdd", sample_bytes=constants.MIB)
        front = next(row for row in outcome.completion_records if row["step"] == "front" and row["kind"] == "stage")
        self.assertFalse(front["limited"])
        self.assertIn("front", outcome.completed)
        self.assertEqual(workflow.evidence.stage_current_ranges("front", "compare"), ())
        self.assertEqual(outcome.disposition, "pass")

    def test_full_read_obligation_neither_crc_nor_pattern_substitutes(self):
        sample = self.sample(0, 8192)
        with self.assertRaises(runtime_errors.CheckError):
            self.ledger.record_range("read", 0, 8192, sample, step="read", scope=self.scope)
        argv = command_builders.fio_commands(self.device, self.device.path, 0, 8192, "compare")[0][0]
        result = self.source(argv, json.dumps({"jobs": [{"read": {"io_bytes": 8192}, "write": {"io_bytes": 0}, "error": 0}]}))
        with self.assertRaises(runtime_errors.CheckError):
            self.ledger.record_range("read", 0, 8192, result, step="read", scope=self.scope)

    def incident_chain(self, short=False, intervening=False):
        self.runner.device = self.device
        argv = command_builders.read_command(self.device.path, 8192)
        original = self.runner.command_finished(models.CommandResult(argv, 0 if short else 1,
            stderr="4096 bytes copied\n" if short else "dd: error reading '%s': Input/output error\n0 bytes copied\n" % self.device.path),
            self.runner.command_started(argv))
        self.ledger.begin_obligation("read", self.scope, 0, 8192)
        finding = self.ledger.finding("command" if short else "path-or-media", "Owned bounded read failed",
            evidence=command_contracts.command_evidence(original), step="read", requirement="read")
        controller = recovery_control.recovery_controller(self.runner, models.Config())
        smart = ["smartctl", "--json=o", "-x", self.device.path]
        pre = self.source(smart, json.dumps(self.runner.telemetry(False)))
        with mock.patch.dict(dispatch.RECOVERY_ROUTES, {"fault-observation": 900.0}):
            route = controller.route("fault-observation", original, self.target.epoch)
        stable, intervening_sources = [], []
        # Fresh admitted commands may be byte-for-byte identical; the distinct
        # dispatch receipts and repeated reason establish three observations.
        for index in range(4):
            if index == 3:
                check = command_builders.read_range_command(self.device, self.device.path, 4096, 4096)
                remainder = controller.dispatch(route, check, lambda: self.runner.run(check),
                                                before_launch=lambda: None)
            check = command_builders.read_range_command(self.device, self.device.path, 0, 4096)
            recovered = controller.dispatch(route, check, lambda: self.runner.run(check),
                       before_launch=lambda: None, repeat_reason="Independent stability confirmation")
            stable.append(recovered)
            if intervening and len(stable) == 1:
                # Exact status-zero short receipt is still a failed proof.
                intervening_sources.append(self.source(check, stderr="512 bytes copied\n"))
        last = stable[-1]
        self.ledger.record_range("read", 0, 4096, last, step="read", scope=self.scope)
        self.ledger.record_range("read", 4096, 4096, remainder, step="read", scope=self.scope)
        post = self.source(smart, json.dumps(self.runner.telemetry(False)))
        # The production recovery coordinator retains these owned objects
        # through validation. Runner's native-result cache is weakly held.
        self.incident_sources = [original, pre, post, remainder] + stable + intervening_sources
        return finding, {"remedy":"incident-read-recovery", "incident_id":"synthetic-incident",
            "stable_ids":[x.provenance.command_id for x in stable[:3]],
            "challenge_id":last.provenance.command_id,
            "separation_id":remainder.provenance.command_id,
            "accepted_ids":[last.provenance.command_id, remainder.provenance.command_id],
            "health_ids":[pre.provenance.command_id,post.provenance.command_id], "kernel_id":"",
            "range_start":0,"range_bytes":4096}

    def test_complete_incident_chain_closes_generic_read_finding(self):
        finding, evidence = self.incident_chain()
        self.ledger.resolve(finding, "All independently accepted read proofs and stability succeeded", evidence)
        self.assertEqual(finding["state"], "resolved")
        self.assertEqual(finding["evidence"]["status"], 1)
        self.assertEqual(self.ledger.stage_current_ranges("read", "read"), ((0, 8192),))

    def test_complete_incident_chain_closes_exact_short_transfer_finding(self):
        finding, evidence = self.incident_chain(short=True)
        self.ledger.resolve(finding, "Complete exact replacement verified", evidence)
        self.assertEqual(finding["state"], "resolved")

    def test_incident_closure_refuses_missing_stale_or_wrong_scope_proof(self):
        finding, evidence = self.incident_chain()
        for changed in (dict(evidence, challenge_id=evidence["stable_ids"][-1]),
                        dict(evidence, challenge_id=evidence["separation_id"]),
                        dict(evidence, separation_id=evidence["stable_ids"][-1]),
                        dict(evidence, separation_id="unowned"),
                        dict(evidence, stable_ids=evidence["stable_ids"][:2]),
                        dict(evidence, stable_ids=[evidence["stable_ids"][0]] * 3),
                        dict(evidence, accepted_ids=evidence["accepted_ids"][:1]),
                        dict(evidence, range_start=4096),
                        dict(evidence, health_ids=list(reversed(evidence["health_ids"])))):
            with self.subTest(changed=changed), self.assertRaises(runtime_errors.CheckError):
                self.ledger.resolve(finding, "Unverified", changed)
        self.ledger.finding("media", "Separate reported medium request", "open-required", step="read")
        with self.assertRaises(runtime_errors.CheckError):
            self.ledger.resolve(finding, "Separate medium evidence remains", evidence)
        self.assertEqual(finding["state"], "unresolved")

    def test_incident_closure_refuses_intervening_short_read(self):
        finding, evidence = self.incident_chain(intervening=True)
        with self.assertRaises(runtime_errors.CheckError):
            self.ledger.resolve(finding, "Short read interrupted stability", evidence)
        self.assertEqual(finding["state"], "unresolved")

    def test_incident_closure_refuses_new_effect_after_stable_checks(self):
        finding, evidence = self.incident_chain()
        effect = command_builders.zero_range_command(self.device, self.device.path, 0, 4096)
        self.ledger.note_effect("read", 0, 4096, self.scope, effect)
        with self.assertRaises(runtime_errors.CheckError):
            self.ledger.resolve(finding, "A read no longer proves this generation", evidence)

    def test_incident_simulated_receipts_cannot_be_used_as_live_proof(self):
        finding, evidence = self.incident_chain()
        self.runner.simulated = False
        with self.assertRaises(runtime_errors.CheckError):
            self.ledger.resolve(finding, "No live kernel or native proof", evidence)


class FaultWitnesses(unittest.TestCase):
    def test_enodata_read_is_a_candidate_fault(self):
        argv = command_builders.read_command("/dev/synthetic", 4096)
        result = models.CommandResult(argv, 1, stderr="dd: error reading '/dev/synthetic': No data available\n0 bytes copied\n")
        self.assertIn("path-or-media", command_contracts.command_failure_causes(result))

    def test_enodata_unrelated_text_is_not_a_device_failure(self):
        for argv, stderr in ((["dd", "--help"], "No data available"), (["journalctl"], "No data available"),
                             (command_builders.read_command("/dev/synthetic", 4096), "dd: file report: No data available")):
            with self.subTest(argv=argv, stderr=stderr):
                self.assertNotIn("path-or-media", command_contracts.command_failure_causes(
                    models.CommandResult(argv, 1, stderr=stderr)))

    def test_structured_fio_media_candidate_even_without_stderr(self):
        argv = command_builders.fio_commands(models.Device("/dev/synthetic", size=8192, logical=512),
                                              "/dev/synthetic", 0, 4096, "read")[0][0]
        document = {"jobs": [{"jobname": "synthetic", "error": 61, "read": {"io_bytes": 0}, "write": {"io_bytes": 0}}]}
        result = models.CommandResult(argv, 1, json.dumps(document))
        self.assertIn("path-or-media", command_contracts.command_failure_causes(result))

    def kernel(self, logical=512, conflict=False, ambiguous=False, missing_cdb=False):
        # Synthetic absolute base, with CDB LBA in logical units, Linux block
        # position in 512-byte sectors. 2 MiB + 0.5 MiB through +0.5 MiB+64 KiB.
        device, config, runner, probe, ui = environment("hpe-hdd")
        device.logical = logical
        device.kname = "sdz"
        device.path = "/dev/sdz"
        device.sys_path = "/sys/devices/host8/target8:0:1/8:0:1:0/block/sdz"
        workflow = execution_flow.Execution(device, config, runner, probe, ui)
        runner.simulated = False  # Only enable the mocked kernel query.
        self.addCleanup(setattr, runner, "simulated", True)
        boot = "f" * 32
        workflow.kernel_context = {"boot_id": boot, "start_us": 1_000_000, "cursor": "start"}
        base, start = 2 * constants.MIB, 2 * constants.MIB + 524288
        count = 65536 // logical
        cdb = bytes([0x88, 0]) + (start // logical).to_bytes(8, "big") + count.to_bytes(4, "big") + bytes(2)
        prefix = "sd 8:0:1:0: [sdz] tag#519 "
        lines = [prefix + "FAILED Result: hostbyte=DID_OK driverbyte=DRIVER_OK",
                 prefix + "Sense Key : Medium Error [current]",
                 prefix + "Add. Sense: Unrecovered read error"]
        if not missing_cdb:
            lines.append(prefix + "CDB: Read(16) " + cdb.hex(" "))
        if ambiguous:
            lines.extend(line.replace("tag#519", "tag#520") for line in list(lines))
        lines.append("critical medium error, dev sdz, sector %s op 0x0:(READ) flags 0x0" % ((start + 4096) // 512))
        records = []
        for i, message in enumerate(lines):
            stamp = 1_100_000 + i * 5
            records.append(dict(MESSAGE=message, _BOOT_ID=boot, __MONOTONIC_TIMESTAMP=str(stamp), __CURSOR="c" + str(i),
                                _SOURCE_MONOTONIC_TIMESTAMP=str(stamp - (500_000 if conflict else 0))))
        text = "\n".join(json.dumps(row) for row in records)
        with mock.patch.object(workflow, "optional", return_value=models.CommandResult(["journalctl"], 0, text)):
            workflow.kernel_evidence()
        return workflow

    def test_source_clock_is_retained(self):
        records, gaps = storage_state.kernel_records(json.dumps({"MESSAGE": "sdz: I/O error", "_BOOT_ID": "f"*32,
            "__MONOTONIC_TIMESTAMP": "45000000", "_SOURCE_MONOTONIC_TIMESTAMP": "2500000", "__CURSOR": "c"}), structured=True)
        self.assertFalse(gaps)
        self.assertEqual(records[0].get("source_monotonic_us"), 2500000)
        self.assertEqual(records[0]["monotonic_us"], 45000000)

    def test_native_group_keeps_request_and_media_type(self):
        for logical in (512, 4096):
            with self.subTest(logical=logical):
                workflow = self.kernel(logical=logical)
                rows = workflow.outcome.findings
                self.assertEqual(len(rows), 1)
                row = rows[0]
                self.assertEqual(row["category"], "media")
                self.assertEqual(row["evidence"]["request_start"], 2 * constants.MIB + 524288)
                self.assertEqual(row["evidence"]["request_bytes"], 65536)
                self.assertEqual(row["evidence"]["reported_byte"], 2 * constants.MIB + 524288 + 4096)
                self.assertEqual(len(row["evidence"]["records"]), 5)
                self.assertFalse(workflow.outcome.path_fault)
                self.assertFalse(workflow.outcome.media_failed)

    def test_conflicting_clock_group_never_proves_command_attribution(self):
        workflow = self.kernel(conflict=True)
        rows = [row for row in workflow.outcome.findings if row["category"] == "media"]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["evidence"]["attribution"], "clock-unresolved")
        self.assertFalse(rows[0]["evidence"]["command_id"])

    def test_missing_or_ambiguous_request_cannot_assign_tagless_sector(self):
        for settings in ({"missing_cdb": True}, {"ambiguous": True}):
            with self.subTest(settings=settings):
                workflow = self.kernel(**settings)
                media = [row for row in workflow.outcome.findings if row["category"] == "media"]
                self.assertTrue(media)
                self.assertTrue(all(row["evidence"].get("reported_byte") is None for row in media
                                    if row["evidence"].get("tag") is not None))
                self.assertFalse(workflow.outcome.media_failed)

    def test_owned_interval_requires_clock_and_epoch_controls(self):
        dev = models.Device("/dev/sdz", kname="sdz", major_minor="240:1", diskseq="7",
            size=8 * constants.MIB, logical=4096, physical=4096, protocol="scsi", serial="SYNTHETIC",
            sys_path="/sys/devices/host8/target8:0:1/8:0:1:0/block/sdz")
        boot, epoch = "f"*32, "synthetic-epoch"
        prefix = "sd 8:0:1:0: [sdz] tag#99 "
        lba = 32
        cdb = bytes([0x88, 0]) + lba.to_bytes(8, "big") + (4).to_bytes(4, "big") + bytes(2)
        lines = [prefix + "FAILED Result: hostbyte=DID_OK driverbyte=DRIVER_OK",
                 prefix + "Sense Key : Medium Error [current]",
                 "sd 8:0:2:0: [sdy] tag#99 Sense Key : Medium Error [current]",
                 prefix + "CDB: Read(16) " + cdb.hex(" "),
                 "critical medium error, dev sdz, sector %d op 0x0:(READ)" % (lba * 8 + 8)]
        records = [{"message": line, "cursor": "c%d" % index, "monotonic_us": 1100000 + index,
                    "source_monotonic_us": 1100000 + index, "boot_id": boot}
                   for index, line in enumerate(lines)]
        command = {"kind": "captured", "complete": True, "actor_state": "terminated", "command_id": "captured-read",
                   "status": 1, "argv": command_builders.read_command(dev.path, dev.size),
                   "target_context": {"binding": "observed-device", "path": dev.path, "diskseq": dev.diskseq,
                       "major_minor": dev.major_minor, "identity": dev.identity(), "epoch": epoch},
                   "provenance": {"started_monotonic": 1, "finished_monotonic": 1.2}}
        group, = storage_state.scsi_media_incidents(records, dev, [command], boot, epoch)
        self.assertEqual(group.command_id, "captured-read")
        self.assertEqual(group.indices, (0, 1, 3, 4))
        self.assertEqual(group.reported_byte, 33 * 4096)
        group, = storage_state.scsi_media_incidents(records, dev, [command], boot, "later-epoch")
        self.assertEqual(group.command_id, "")
        second = dict(command, command_id="other-owned-read")
        group, = storage_state.scsi_media_incidents(records, dev, [command, second], boot, epoch)
        self.assertEqual(group.command_id, "")
        records[1]["source_monotonic_us"] = 10
        group, = storage_state.scsi_media_incidents(records, dev, [command], boot, epoch)
        self.assertEqual(group.attribution, "clock-unresolved")
        self.assertFalse(group.command_id)

    def test_mixed_medium_and_path_error_preserves_both_causes(self):
        dev = models.Device("/dev/sdz", kname="sdz", size=8192, logical=512, protocol="scsi",
            sys_path="/sys/devices/host8/target8:0:1/8:0:1:0/block/sdz")
        boot = "f"*32
        prefix = "sd 8:0:1:0: [sdz] tag#42 "
        records = [{"message": prefix + "FAILED Result: hostbyte=DID_RESET driverbyte=DRIVER_OK",
                    "monotonic_us": 1100000, "boot_id": boot},
                   {"message": prefix + "Sense Key : Medium Error [current]",
                    "monotonic_us": 1100005, "boot_id": boot}]
        group, = storage_state.scsi_media_incidents(records, dev, [], boot)
        self.assertEqual(set(group.causes), {"media", "connection"})

    def test_duplicate_cursor_conflict_preserves_both_and_reports_gap(self):
        a = {"MESSAGE": "sdz: reset", "_BOOT_ID": "f"*32, "__MONOTONIC_TIMESTAMP": "101", "__CURSOR": "same"}
        b = dict(a, MESSAGE="critical medium error, dev sdz, sector 0")
        records, gaps = storage_state.kernel_records("\n".join(map(json.dumps, [a,a,b])), "f"*32, 100, True)
        self.assertEqual(len(records), 2)
        self.assertTrue(records[-1]["cursor_conflict"])
        self.assertTrue(gaps)

    def test_competing_request_same_range_does_not_assign_untagged_sector(self):
        dev = models.Device("/dev/sdz", kname="sdz", size=8192, logical=512, protocol="scsi",
            sys_path="/sys/devices/host8/target8:0:1/8:0:1:0/block/sdz")
        boot = "f"*32
        prefix = "sd 8:0:1:0: [sdz] tag#42 "
        cdb = bytes([0x88, 0]) + (0).to_bytes(8, "big") + (8).to_bytes(4, "big") + bytes(2)
        lines = [prefix + "FAILED Result: hostbyte=DID_OK driverbyte=DRIVER_OK",
                 prefix + "Sense Key : Medium Error [current]",
                 prefix + "CDB: Read(16) " + cdb.hex(" "),
                 prefix + "FAILED Result: hostbyte=DID_OK driverbyte=DRIVER_OK", # reused tag, unknown second sense
                 prefix + "CDB: Read(16) " + cdb.hex(" "),
                 "critical medium error, dev sdz, sector 1 op 0x0:(READ)"]
        records = [{"message": line, "cursor": "c%d" % i, "monotonic_us": 1100000+i,
                    "source_monotonic_us":1100000+i,"boot_id":boot} for i,line in enumerate(lines)]
        group, = storage_state.scsi_media_incidents(records, dev, [], boot)
        self.assertIsNone(group.reported_byte)
        self.assertEqual(group.indices, (0,1,2))


if __name__ == "__main__":
    unittest.main()
