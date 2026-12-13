"""Independent evidence/disposition properties for the 0.7 operation executor."""
import contextlib
import io
import random
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from disktest_core import command_contracts
from disktest_core import execution_flow
from disktest_core import models
from disktest_core import capabilities
from disktest_core import plan_model
from disktest_core import result_model
from disktest_core import runtime_errors
from disktest_core import simulation
from disktest_core import terminal_ui



def session(scenario="sata-hdd", runner_class=simulation.SimRunner, **options):
    output = io.StringIO()
    with contextlib.redirect_stdout(output):
        ui = terminal_ui.UI(color="never")
        runner = runner_class(scenario, ui)
        probe = simulation.SimProbe(runner, ui)
        device = probe.discover(runner.device.path)
        cfg = models.Config(simulate=scenario, allow_destructive=True, job_check="yes", audited=True, **options)
        capabilities.snapshot_tool_availability(cfg, device, runner)
        policy = plan_model.derive_policy(device, cfg)
        plan_model.approve_plan(device, cfg, policy)
        engine = execution_flow.Execution(device, cfg, runner, probe, ui)
        outcome = engine.execute()
    return outcome, runner, output.getvalue(), engine


class RangeProperties(unittest.TestCase):
    def test_random_interval_union_matches_independent_byte_bitmap(self):
        rng = random.Random(7001)
        for capacity in (1, 17, 513, 4097):
            covered = set()
            ranges = []
            for _ in range(120):
                start = rng.randrange(capacity)
                length = rng.randrange(1, capacity - start + 1)
                ranges = result_model.merge_ranges(ranges, start, length, capacity)
                covered.update(range(start, start + length))
                self.assertEqual(result_model.coverage_bytes(ranges), len(covered))
                self.assertTrue(all(a < b for a, b in ranges))
                self.assertTrue(all(ranges[i][1] < ranges[i+1][0] for i in range(len(ranges)-1)))

    def test_retries_and_adjacent_ranges_do_not_duplicate_bytes(self):
        ranges = result_model.merge_ranges([], 0, 4096, 8192)
        ranges = result_model.merge_ranges(ranges, 0, 4096, 8192)
        self.assertEqual(ranges, [(0, 4096)])
        self.assertEqual(result_model.merge_ranges(ranges, 4096, 4096, 8192), [(0, 8192)])

    def test_huge_integer_ranges_are_exact(self):
        size = 2**62 + 8192
        ranges = result_model.merge_ranges([], size - 8192, 8192, size)
        self.assertEqual(ranges, [(size - 8192, size)])

    def test_invalid_types_endpoints_and_existing_intervals_are_rejected(self):
        for args in (([], True, 1, 2), ([], 0, False, 2), ([], -1, 1, 2),
                     ([], 0, 0, 2), ([], 1, 2, 2), ([], 0, 1, 0),
                     ([(0, 4)], 0, 1, 2), ([(1, 0)], 0, 1, 2)):
            with self.subTest(args=args), self.assertRaises(runtime_errors.CheckError):
                result_model.merge_ranges(*args)


class EvidenceEndToEnd(unittest.TestCase):
    def test_hdd_completes_one_full_write_without_claiming_readback(self):
        out, runner, text, engine = session()
        writes = [a for a in runner.history if a[0] == "dd" and "if=/dev/zero" in a]
        self.assertEqual(len(writes), 1)
        self.assertIn("oflag=direct", writes[0])
        self.assertEqual(out.full_written_bytes, engine.device.size)
        self.assertEqual(out.persisted_bytes, engine.device.size)
        self.assertEqual(out.full_compared_bytes, 0)
        self.assertLess(out.read_bytes, engine.device.size)
        self.assertTrue(out.verdict.startswith("PASS"))
        self.assertIn("a zero write does not prove readback", text)

    def test_ssd_completes_full_read_and_only_bounded_sample_writes(self):
        out, runner, _text, engine = session("nvme-ssd")
        self.assertEqual(out.read_bytes, engine.device.size)
        self.assertEqual(out.full_written_bytes, 0)
        self.assertFalse(any("if=/dev/zero" in a for a in runner.history))
        self.assertTrue(out.verdict.startswith("PASS"))

    def test_flush_failure_keeps_accepted_bytes_but_never_durable_full_write(self):
        out, _runner, text, engine = session("flush-error")
        self.assertEqual(out.written_bytes, engine.device.size)
        self.assertEqual(out.full_written_bytes, 0)
        self.assertLess(out.persisted_bytes, engine.device.size)
        self.assertEqual(out.verdict, "DISKTEST ERROR — CONNECTION")
        self.assertIn("synchronization failed", text)

    def test_hpe_qualifies_with_its_own_permitted_coverage(self):
        out, runner, _text, engine = session("hpe-hdd")
        self.assertTrue(out.verdict.startswith("PASS"))
        self.assertFalse(any("if=/dev/zero" in a or a[0] == "blkdiscard" for a in runner.history))
        self.assertTrue(any(a[0] == "parted" for a in runner.history))
        self.assertTrue({"front", "tail", "read"} <= set(out.completed))
        self.assertGreater(out.written_bytes, 0)
        self.assertEqual(out.full_written_bytes, 0)
        self.assertEqual(out.read_bytes, engine.device.size)

    def test_unchanged_pending_fails_without_payload_test(self):
        out, runner, _text, _engine = session("ata-pending")
        self.assertEqual(out.verdict, "FAIL DRIVE")
        self.assertFalse(any(command_contracts.command_effect(a) == "payload-write" for a in runner.history))

    def test_worn_and_historical_devices_are_not_silently_passed(self):
        for scenario in ("nvme-worn", "scsi-history"):
            with self.subTest(scenario=scenario):
                out, _r, _text, _engine = session(scenario)
                self.assertEqual(out.verdict, "DISKTEST ERROR — INCOMPLETE")
                self.assertIn("post", out.completed)
                self.assertFalse(out.media_failed)
                self.assertTrue(out.warnings)

    def test_correlated_new_media_fault_is_distinguished_from_crc_path_fault(self):
        out, _r, _t, _e = session("medium-error")
        self.assertEqual(out.verdict, "FAIL DRIVE")
        out, _r, _t, _e = session("crc-error")
        self.assertEqual(out.verdict, "DISKTEST ERROR — CONNECTION")
        self.assertFalse(out.media_failed)

    def test_async_fallback_is_equivalent_read_only_and_preserves_cause(self):
        out, runner, text, engine = session("async-fallback")
        self.assertTrue(out.verdict.startswith("PASS"))
        reads = [a for a in runner.history if a[0] == "fio" and "--rw=read" in a]
        self.assertTrue(any("--ioengine=libaio" in a for a in reads))
        self.assertTrue(any("--ioengine=psync" in a for a in reads))
        self.assertTrue(all("--readonly" in a for a in reads))
        self.assertEqual(out.read_bytes, engine.device.size)
        self.assertTrue(any(f["state"] == "resolved" and f["evidence"].get("status") == 1 for f in out.findings))
        self.assertIn("same read-only range", " ".join(text.split()))

    def test_disabled_required_write_still_reads_but_cannot_pass(self):
        out, runner, _text, engine = session(step_overrides={"zero": "off"})
        self.assertEqual(out.verdict, "DISKTEST ERROR — INCOMPLETE")
        self.assertEqual(out.read_bytes, engine.device.size)
        self.assertIn("zero", out.required_missing)
        self.assertFalse(any("if=/dev/zero" in a for a in runner.history))

    def test_explicit_comparison_satisfies_full_read_without_a_second_scan(self):
        out, runner, _text, engine = session(full_compare=True, full_read_required=True)
        self.assertTrue(out.verdict.startswith("PASS"))
        self.assertEqual(out.full_compared_bytes, engine.device.size)
        self.assertNotIn("read", [step.key for step in engine.plan])
        self.assertEqual(len([a for a in runner.history if a[0] == "dd"]), 1)

    def test_required_selftest_off_and_none_have_same_hold(self):
        for options in ({"self_test": "none"}, {"step_overrides": {"short": "off"}}):
            out, _r, _t, _e = session(**options)
            self.assertEqual(out.verdict, "DISKTEST ERROR — INCOMPLETE")
            self.assertIn("short", out.required_missing)

    def test_explicitly_unsupported_selftest_is_not_fake_media_failure(self):
        out, _r, _t, _e = session("unsupported-selftest")
        self.assertTrue(out.verdict.startswith("PASS"))
        self.assertNotIn("short", out.completed)

    def test_unsupported_discard_keeps_final_health_and_required_gap(self):
        out, runner, _t, _e = session("discard-error", discard=True)
        self.assertEqual(out.verdict, "DISKTEST ERROR — INCOMPLETE")
        self.assertIn("discard", out.required_missing)
        self.assertIn("post", out.completed)
        self.assertFalse(out.media_failed)
        self.assertEqual(len([a for a in runner.history if a[0] == "blkdiscard"]), 1)

    def test_conventional_and_protected_geometries_execute_without_format_conversion(self):
        for scenario in ("sata-hdd-1k", "sata-hdd-2k", "sas-4kn-pi2"):
            out, runner, _t, _e = session(scenario)
            with self.subTest(scenario=scenario):
                self.assertTrue(out.verdict.startswith("PASS"))
                self.assertFalse(any(a[0] in ("sg_format", "nvme-format", "hdparm-security") for a in runner.history))

    def test_native_8k_and_520_receive_diagnostics_without_any_mutating_commands(self):
        for scenario in ("scsi-8k-native", "emc-520"):
            out, runner, _t, _e = session(scenario)
            with self.subTest(scenario=scenario):
                self.assertTrue(out.verdict.startswith("STOP"))
                self.assertFalse(any(command_contracts.command_effect(a) != "observe" for a in runner.history))

    def test_runtime_skip_preserves_required_gap_and_allows_safe_cleanup(self):
        class SkipFront(simulation.SimRunner):
            def run(self, argv, *args, **kwargs):
                result = super().run(argv, *args, **kwargs)
                if argv[0] == "fio" and "--rw=write" in argv:
                    result.skipped = True
                return result
        out, runner, _t, _e = session(runner_class=SkipFront)
        self.assertEqual(out.verdict, "DISKTEST ERROR — INCOMPLETE")
        self.assertIn("front", out.required_missing)
        self.assertIn("teardown", out.completed)
        self.assertIn("post", out.completed)

    def test_identity_replacement_stops_before_more_payload_work(self):
        out, runner, _t, _e = session("identity-change")
        self.assertEqual(out.verdict, "STOPPED UNSAFE")
        self.assertFalse(any("if=/dev/zero" in a for a in runner.history))


if __name__ == "__main__":
    unittest.main()
