"""RC10 stage recovery: synthetic workers and exact owned native receipts only."""
import unittest

from disktest import command_contracts, models, simulation, surface_recovery
from support.workflow import session
from support.stage_faults import StageFaultRunner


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


class ComparisonContinuation(unittest.TestCase):
    """R10-23/24. The readback is not permission to repeat any zero write."""
    checkpoint = 16 * 1024**3
    size = 2 * checkpoint + 512

    def exercise(self, fault, limit, *, persistent=False, damage=""):
        from unittest.mock import patch
        from support.workflow import environment
        from disktest import execution_flow, plan_model, settings

        class FirstComparison(StageFaultRunner):
            def __init__(inner, *args):
                super().__init__(*args)
                inner.device.size = inner.device.block_geometry["size"] = self.size
                inner.fault = fault

            def _run(inner, argv, **options):
                scope = surface_recovery.checked_extent(argv, inner.device.logical)
                if persistent and scope and scope.mode == "compare":
                    inner.failed = scope.offset != 0
                return super()._run(argv, **options)

        device, config, runner, probe, ui = environment("sas-hdd", FirstComparison, full_compare=True)
        config.fault_rounds = limit
        settings.record_origin(config, "fault_rounds", "invocation")
        plan_model.approve_plan(device, config)
        engine = execution_flow.Execution(device, config, runner, probe, ui)
        current = engine.evidence.stage_current_ranges

        def ranges(step, kind):
            if step == "zero" and damage == kind and runner.failed:
                return ()
            return current(step, kind)

        with patch.object(engine.evidence, "stage_current_ranges", ranges), \
                patch("subprocess.Popen", side_effect=AssertionError("No native workers")):
            out = engine.execute()
        self.assertTrue(engine.evidence.current_post())
        self.assertIn("post", out.completed)
        self.assertFalse(out.internal_errors)
        self.assertFalse(any(incident.writes for incident in engine.fault_budget.regions))
        stages = [(scope.mode, scope.offset, scope.length) for argv in runner.history
                  for scope in [surface_recovery.checked_extent(argv, device.logical)] if scope]
        self.assertEqual([(s, n) for mode, s, n in stages if mode == "zero"],
                         [(0, self.checkpoint), (self.checkpoint, self.checkpoint), (2 * self.checkpoint, 512)])
        attempts = [(s, n) for mode, s, n in stages if mode == "compare"]
        return out, attempts, current("compare", "compare"), ui.stream.getvalue()

    def test_settled_compare_gap_keeps_all_independent_initial_comparisons(self):
        for fault in ("io", "short"):
            for limit in range(5):
                with self.subTest(fault=fault, limit=limit):
                    out, attempts, spans, text = self.exercise(fault, limit)
                    self.assertEqual(out.disposition, "error-incomplete")
                    self.assertIn("compare", out.required_missing)
                    self.assertEqual(out.full_compared_bytes, 0)
                    self.assertNotIn("entire exposed logical range independently compared", text)
                    self.assertEqual(attempts[-2:], [(self.checkpoint, self.checkpoint), (2 * self.checkpoint, 512)])
                    self.assertLessEqual(len(attempts), 3 + limit)
                    self.assertEqual(spans, ((4 * 1024**2 if limit == 4 else self.checkpoint, self.size),))
                    self.assertIn("unverified", text)

    def test_persistent_error_preserves_only_independently_compared_bytes(self):
        out, attempts, spans, text = self.exercise("io", 10, persistent=True)
        self.assertNotIn("compare", out.completed)
        self.assertEqual(out.full_compared_bytes, 0)
        self.assertEqual(spans, ((4 * 1024**2, self.size),))
        self.assertEqual(attempts[-1], (2 * self.checkpoint, 512))
        self.assertIn("Comparison incomplete at byte 0", text)
        self.assertNotIn("Zero comparison verified for bytes 0 through", text)
        self.assertIn("Zero comparison verified for bytes 17179869184 through 34359738367", text)

    def test_mismatch_or_lost_generation_proof_never_dispatches_another_compare(self):
        for fault, damage in (("pattern", ""), ("io", "write"), ("short", "persist")):
            with self.subTest(fault=fault, damage=damage):
                out, attempts, spans, _ = self.exercise(fault, 0, damage=damage)
                self.assertNotEqual(out.disposition, "pass")
                self.assertEqual(attempts, [(0, self.checkpoint)])
                self.assertEqual(spans, ())

    def test_recovered_comparison_still_proves_the_complete_surface(self):
        out, attempts, spans, _ = self.exercise("io", 5)
        self.assertEqual(out.disposition, "pass")
        self.assertEqual(out.full_compared_bytes, self.size)
        self.assertEqual(spans, ((0, self.size),))
        self.assertEqual(attempts[-1], (2 * self.checkpoint, 512))
