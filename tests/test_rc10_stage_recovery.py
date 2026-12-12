"""RC10 stage recovery: synthetic workers and exact owned native receipts only."""
import json
import unittest

from disktest_core import command_contracts, constants, models, simulation, surface_recovery
from test_evidence_07 import session


class StageFaultRunner(simulation.SimRunner):
    """One explicit settled native result, not a mocked recovery success."""
    mode = "compare"
    fault = "io"
    failed = False

    def _run(self, argv, **kwargs):
        scope = surface_recovery.checked_extent(argv, self.device.logical)
        if scope is not None and scope.mode == self.mode and not self.failed:
            self.failed = True
            self.history.append(list(argv))
            provenance = self.command_started(argv)
            self.dispatch_entered(argv, provenance.command_id)
            short = self.fault == "short"
            status = 0 if short else 1
            if argv[0] == "fio":
                offset = scope.offset
                error = 0 if short else 84 if self.fault == "pattern" else 5
                msg = ("" if short else "fio: verify failed: unexpected pattern at offset %d\n" % offset
                       if self.fault == "pattern" else
                       "fio: io_u error on file %s: Input/output error: %s offset=%s\n" %
                       (scope.endpoint, "write" if scope.mode == "sample" else "read", offset))
                out = json.dumps({"jobs": [{"error": error,
                    "read": {"io_bytes": 0}, "write": {"io_bytes": 512 if scope.mode == "sample" else 0}}]})
                result = models.CommandResult(argv, status, stdout=out, stderr=msg, actor_state="terminated")
            else:
                diagnostic = "" if short else "dd: error writing '%s': Input/output error\n" % scope.endpoint
                result = models.CommandResult(argv, status, stderr=diagnostic+"512 bytes copied, 1 s\n", actor_state="terminated")
            return self.command_finished(result, provenance)
        return super()._run(argv, **kwargs)


class StageRecoveryTests(unittest.TestCase):
    def ranges(self, exe, runner, mode):
        return [x for argv in runner.history for x in [surface_recovery.checked_extent(argv, exe.device.logical)]
                if x is not None and x.mode == mode]

    def test_compare_transient_native_recovery_reproves_expected_pattern(self):
        out, runner, ui, exe = session("sas-hdd", runner_class=StageFaultRunner, full_compare=True)
        self.assertTrue(runner.failed, ui[-3000:])
        self.assertEqual(out.disposition, "pass", ui[-4000:])
        self.assertIn("compare", out.completed)
        self.assertEqual(out.full_compared_bytes, exe.device.size)
        self.assertEqual(len(self.ranges(exe, runner, "zero")), 1)
        compares = self.ranges(exe, runner, "compare")
        self.assertGreaterEqual(len(compares), 4)
        self.assertTrue(any(row["state"] == "resolved" and
            row["events"][-1].get("evidence", {}).get("remedy") == "incident-read-recovery" for row in out.findings))

    def test_status_zero_short_compare_repeats_same_expected_pattern(self):
        class Short(StageFaultRunner):
            fault = "short"
        out, runner, ui, exe = session("sas-hdd", runner_class=Short, full_compare=True)
        self.assertEqual(out.disposition, "pass", ui[-4000:])
        self.assertEqual(out.full_compared_bytes, exe.device.size)
        self.assertEqual(len(self.ranges(exe, runner, "zero")), 1)

    def test_pattern_discrepancy_never_becomes_generic_read_retry_or_write(self):
        class Pattern(StageFaultRunner):
            fault = "pattern"
        out, runner, ui, exe = session("sas-hdd", runner_class=Pattern, full_compare=True)
        self.assertNotEqual(out.disposition, "pass", ui[-3000:])
        self.assertEqual(len(self.ranges(exe, runner, "compare")), 1)
        self.assertEqual(len(self.ranges(exe, runner, "zero")), 1)
        self.assertEqual(out.full_compared_bytes, 0)
        self.assertIn("compare", out.required_missing)

    def test_ambiguous_failed_write_diagnosis_never_dispatches_legacy_retest(self):
        for name in ("write-local-fault", "write-growing-fault"):
            with self.subTest(name=name):
                out, runner, ui, exe = session(name)
                self.assertNotEqual(out.disposition, "pass", ui[-3000:])
                self.assertEqual(len(self.ranges(exe, runner, "zero")), 1)
                self.assertEqual(len(self.ranges(exe, runner, "read")), 2)
                self.assertEqual(out.full_written_bytes, 0)
                self.assertFalse(any(row.get("route") == "surface-retest" for row in out.recovery_events))
                self.assertTrue(any(row["category"] == "path-or-media" and row["state"] not in exe.evidence.CLOSED_STATES
                                    for row in out.findings))

    def test_status_zero_short_write_retains_fault_and_no_write_credit(self):
        class Short(StageFaultRunner):
            fault = "short"
            mode = "zero"
        out, runner, ui, exe = session("sas-hdd", runner_class=Short)
        self.assertNotEqual(out.disposition, "pass", ui[-3000:])
        self.assertEqual(out.full_written_bytes, 0)
        self.assertEqual(len(self.ranges(exe, runner, "zero")), 1)
        self.assertTrue(any(row["step"] == "zero" and row["category"] == "surface-count"
                            and row["state"] not in exe.evidence.CLOSED_STATES for row in out.findings))
        self.assertEqual(exe.evidence.stage_current_ranges("zero", "write"), ())

    def test_failed_sample_retains_original_no_speculative_second_write(self):
        class Failed(StageFaultRunner):
            mode = "sample"
        out, runner, ui, exe = session("sata-ssd", runner_class=Failed)
        self.assertNotEqual(out.disposition, "pass", ui[-3000:])
        self.assertEqual(len(self.ranges(exe, runner, "sample")), 1)
        self.assertIn("front", out.required_missing)
        self.assertFalse(exe.evidence.stage_current_ranges("front", "write"))
        self.assertFalse(exe.evidence.stage_current_ranges("front", "compare"))

    def test_metadata_persistence_transient_repeats_only_barrier(self):
        class Busy(simulation.SimRunner):
            failed = False
            mkfs_seen = False
            def _run(inner, argv, **kwargs):
                if argv[0] in ("mkfs.ext4", "mke2fs"):
                    inner.mkfs_seen = True
                if inner.mkfs_seen and not inner.failed and argv[:2] == ["blockdev", "--flushbufs"]:
                    inner.failed = True
                    inner.history.append(list(argv))
                    provenance = inner.command_started(argv)
                    inner.dispatch_entered(argv, provenance.command_id)
                    return inner.command_finished(models.CommandResult(argv, 1,
                        stderr="blockdev: ioctl error on BLKFLSBUF: Device or resource busy\n",
                        actor_state="terminated"), provenance)
                return super()._run(argv, **kwargs)
        out, runner, ui, exe = session("sata-ssd", runner_class=Busy)
        self.assertTrue(runner.failed, ui[-3000:])
        self.assertEqual(out.disposition, "pass", ui[-4000:])
        self.assertIn("filesystem", out.completed)
        self.assertEqual(sum(argv[0] in ("mkfs.ext4","mke2fs") for argv in runner.history), 1)
        self.assertTrue(any(row.get("route") == "persistence-repeat" and row["state"] == "attempted"
                            for row in out.recovery_events))


    def test_failed_metadata_is_reaudited_but_never_blindly_recreated(self):
        class FailedMetadata(simulation.SimRunner):
            failed = False

            def _run(inner, argv, **kwargs):
                if argv[0] in ("mkfs.ext4", "mke2fs"):
                    inner.failed = True
                    inner.history.append(list(argv))
                    provenance = inner.command_started(argv)
                    inner.dispatch_entered(argv, provenance.command_id)
                    return inner.command_finished(models.CommandResult(argv, 1,
                        stderr="mkfs.ext4: Input/output error while writing filesystem metadata",
                        actor_state="terminated"), provenance)
                return super()._run(argv, **kwargs)
        out, runner, ui, exe = session("sata-ssd", runner_class=FailedMetadata)
        self.assertTrue(runner.failed, ui[-3000:])
        self.assertTrue(any("Observed current target layout" in note for note in out.diagnostic_notes))
        self.assertIn("filesystem", out.required_missing)
        self.assertIn("teardown", out.required_missing)
        self.assertFalse(self.ranges(exe, runner, "zero"))
        self.assertEqual(sum(argv[0] in ("mkfs.ext4", "mke2fs") for argv in runner.history), 1)
        self.assertNotEqual(out.disposition, "pass")
        # A successful read-only investigation may not fabricate cleanup.
        self.assertNotIn("teardown", out.completed)

    def test_discard_mixed_capability_media_failure_blocks_later_mutation(self):
        class MixedDiscard(simulation.SimRunner):
            failed = False

            def _run(inner, argv, **kwargs):
                if argv[0] == "blkdiscard":
                    inner.failed = True
                    inner.history.append(list(argv))
                    provenance = inner.command_started(argv)
                    inner.dispatch_entered(argv, provenance.command_id)
                    return inner.command_finished(models.CommandResult(argv, 1,
                        stderr="blkdiscard: operation not supported\nblkdiscard: Input/output error\n",
                        actor_state="terminated"), provenance)
                return super()._run(argv, **kwargs)
        out, runner, ui, exe = session("sata-ssd", runner_class=MixedDiscard, discard=True)
        self.assertTrue(runner.failed, ui[-3000:])
        fault_index = next(i for i, argv in enumerate(runner.history) if argv[0] == "blkdiscard")
        self.assertTrue(all(command_contracts.command_effect(argv) == "observe"
                            for argv in runner.history[fault_index + 1:]))
        self.assertTrue(out.path_fault)
        self.assertIn("discard", out.required_missing)
        self.assertFalse(any("unsupported or incomplete on this path" in note for note in out.limitations))
        self.assertNotEqual(out.disposition, "pass")


if __name__ == "__main__":
    unittest.main()
