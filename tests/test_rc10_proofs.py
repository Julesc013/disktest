"""Independent RC10 field-derived proof and kernel controls (no physical I/O)."""

import dataclasses
import io
import json
import subprocess
import unittest
from unittest import mock

from disktest_core import command_builders, command_contracts, constants
from disktest_core import evidence_ledger, execution_flow, models, result_model
from disktest_core import runtime_errors, simulation, storage_state, terminal_ui
from test_qualification_083 import complete, environment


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


if __name__ == "__main__":
    unittest.main()
