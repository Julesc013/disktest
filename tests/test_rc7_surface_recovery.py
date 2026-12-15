"""RC7 exact bounded replay and diagnostic evidence. Synthetic targets and disposable regular files only."""
import concurrent.futures
import dataclasses
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from disktest import command_builders, command_contracts, constants, models
from disktest import result_model, runtime_errors, simulation, surface_recovery
from support.workflow import session


ROOT = Path(__file__).resolve().parents[1]
GIB, MIB = constants.GIB, constants.MIB


class ExactReplayTests(unittest.TestCase):
    def extents(self, runner, workflow, mode):
        return [scope for argv in runner.history
                for scope in [surface_recovery.checked_extent(argv, workflow.device.logical)]
                if scope is not None and scope.mode == mode]

    def test_read_and_zero_resume_from_admitted_checkpoint_not_failed_progress(self):
        for scenario, mode, overlap, kind in (
                ("read-resume", "read", GIB, "read"),
                ("write-resume", "zero", 64 * MIB, "persist")):
            with self.subTest(scenario=scenario):
                out, runner, text, workflow = session(scenario)
                self.assertEqual(out.verdict, "PASS — PROCEDURE COMPLETED", text)
                self.assertEqual(out.coverage[kind], [(0, workflow.device.size)])
                self.assertEqual(result_model.coverage_bytes(out.coverage[kind]), workflow.device.size)
                ranges = self.extents(runner, workflow, mode)
                self.assertEqual(ranges[0].offset, 0)
                self.assertEqual(ranges[0].length, 16 * GIB)
                self.assertEqual(ranges[1].offset, 16 * GIB)
                self.assertEqual(ranges[2].offset, 16 * GIB - overlap)
                self.assertEqual(ranges[2].offset + ranges[2].length, ranges[1].offset + ranges[1].length)
                findings = [f for f in out.findings if f["category"] == "surface-interruption"]
                self.assertEqual(len(findings), 1)
                self.assertEqual(findings[0]["state"], "resolved")
                self.assertEqual(sum(e["state"] == "attempted" and e["route"] == "surface-resume"
                                     for e in out.recovery_events), 1)
                if mode == "zero":
                    self.assertEqual(out.full_written_bytes, workflow.device.size)
                    self.assertEqual(out.persisted_bytes, workflow.device.size)

    def test_dd_read_has_same_overlap_and_unique_coverage(self):
        class DDOnly(simulation.SimRunner):
            def available(self, name):
                return name != "fio" and super().available(name)
        out, runner, text, workflow = session("read-resume", runner_class=DDOnly, preserve_data=True)
        self.assertEqual(out.disposition, "blocked-requirements", text)  # Preservation leaves destructive requirements unperformed.
        self.assertIn("read", out.completed)
        self.assertNotIn("read", out.required_missing)
        ranges = self.extents(runner, workflow, "read")
        self.assertEqual([s.offset for s in ranges], [0, 16 * GIB, 15 * GIB])
        self.assertEqual(out.coverage["read"], [(0, workflow.device.size)])
        self.assertEqual(out.written_bytes, 0)

    def test_recovery_denial_never_credits_interrupted_extent(self):
        for options in ({"recovery": "stop"}, {"retries": 0}, {"recovery": "ask"}):
            with self.subTest(options=options):
                out, runner, _, workflow = session("write-resume", **options)
                self.assertNotEqual(out.disposition, "pass")
                self.assertEqual(out.coverage["persist"], [(0, 16 * GIB)])
                self.assertEqual(out.full_written_bytes, 0)
                self.assertEqual(len(self.extents(runner, workflow, "zero")), 2)
                self.assertFalse(any(e["state"] == "attempted" and e["route"] == "surface-resume"
                                     for e in out.recovery_events))

    def test_local_write_fault_is_read_only_diagnosed_retaining_uncertainty(self):
        out, runner, _, workflow = session("write-local-fault")
        self.assertEqual(out.disposition, "error-connection")
        ranges = self.extents(runner, workflow, "zero")
        self.assertEqual(len(ranges), 1)  # No unqualified terminal-only mutation retry.
        reads = self.extents(runner, workflow, "read")
        self.assertEqual(len(reads), 2)
        self.assertTrue(all(x.offset == GIB and x.length == 4 * MIB for x in reads))
        self.assertFalse(any(e["route"] == "surface-retest" for e in out.recovery_events))
        self.assertEqual(out.full_written_bytes, 0)
        self.assertTrue(any(f["category"] == "path-or-media" and f["state"] == "unresolved" for f in out.findings))
        self.assertEqual(sum(f["category"] == "diagnostic" for f in out.findings), 2)
        out, runner, _, workflow = session("write-growing-fault")
        self.assertEqual(out.disposition, "fail-drive")
        self.assertEqual(len(self.extents(runner, workflow, "zero")), 1)
        self.assertEqual(len(self.extents(runner, workflow, "read")), 2)

    def test_persistence_failure_cannot_close_an_interrupted_zero_range(self):
        class BadFinalBarrier(simulation.SimRunner):
            def run(self, argv, **kwargs):
                if self.surface_faulted and self.bulk_written and argv[:2] == ["blockdev", "--flushbufs"]:
                    self.history.append(list(argv))
                    return self.command_finished(models.CommandResult(list(argv), 1,
                        stderr="blockdev: Input/output error"), self.command_started(argv))
                return super().run(argv, **kwargs)
        out, _, text, workflow = session("write-resume", runner_class=BadFinalBarrier)
        self.assertNotEqual(out.disposition, "pass", text)
        self.assertEqual(out.coverage["persist"], [(0, 16 * GIB)])
        self.assertEqual(out.full_written_bytes, 0)
        self.assertTrue(any(f["category"] == "surface-interruption" and f["state"] == "unresolved"
                            for f in out.findings))

    def test_ambiguous_recurring_read_error_gets_two_rereads_not_false_pass(self):
        class AmbiguousRead(simulation.SimRunner):
            def run(self, argv, **kwargs):
                scope = surface_recovery.checked_extent(argv, self.device.logical)
                if scope is not None and scope.mode == "read":
                    self.history.append(list(argv))
                    provenance = self.command_started(argv)
                    self.dispatch_entered(argv, provenance.command_id)
                    # The separate prefix probe can be exactly one sector.
                    # An offset equal to that length belongs to the next request.
                    error_at = scope.offset + min(512, scope.length - self.device.logical)
                    evidence = ("fio: io_u error on file %s: Input/output error: read offset=%s" %
                                (scope.endpoint, error_at) if argv[0] == "fio" else
                                "dd: error reading '%s': Input/output error\n0 bytes copied, 1 s" % scope.endpoint)
                    # A reported request address is not a terminal fio result.
                    # Exercise recurring *owned* EIO with a complete native frame.
                    report = json.dumps({"jobs": [{"jobname": "disktest", "error": 5,
                        "read": {"io_bytes": 0}, "write": {"io_bytes": 0}}]}) if argv[0] == "fio" else ""
                    return self.command_finished(models.CommandResult(list(argv), 1, stdout=report, stderr=evidence), provenance)
                return super().run(argv, **kwargs)
        out, runner, text, workflow = session("sata-ssd", runner_class=AmbiguousRead)
        self.assertEqual(out.disposition, "error-incomplete", text)
        ranges = self.extents(runner, workflow, "read")
        # RC10 continues both independent siblings. Neither of them is
        # another retry of the 4 MiB suspect window. The original request
        # ends before the separately approved final logical sector.
        end = 2 * GIB
        self.assertEqual([(r.offset, r.length) for r in ranges[:5]], [
            (0, end), (512, 4 * MIB), (512, 4 * MIB), (0, 512),
            (512 + 4 * MIB, end - 512 - 4 * MIB)])
        self.assertEqual([(r.offset, r.length) for r in ranges[5:]], [(end, 512)] * 3)
        self.assertFalse(workflow.evidence.stage_current_ranges("read", "read"))
        self.assertIn("read:limited", out.completed)
        self.assertIn("long", out.completed)
        self.assertIn("post", out.completed)
        self.assertTrue(workflow.evidence.current_post())
        self.assertFalse(any(r.writes for r in workflow.fault_budget.regions))
        self.assertEqual(ranges[1], ranges[2])
        self.assertEqual((ranges[1].offset, ranges[1].length), (512, 4 * MIB))
        self.assertIn("read", out.required_missing)
        self.assertFalse(out.media_failed)

    def test_only_pure_settled_interruption_is_retryable(self):
        device = simulation.simulated_device("sata-hdd")
        argv = command_builders.read_range_command(device, device.path, 0, MIB)
        result = models.CommandResult(argv, -2, actor_state="terminated", timed_out=True,
                                      interrupted=True, stop_kind="timeout")
        self.assertTrue(surface_recovery.retryable(result, device.logical))
        for changes in ({"skipped": True}, {"actor_state": "pending"}, {"truncated": True},
                        {"cleanup_causes": ("unresolved",)}, {"stop_kind": "identity-changed"},
                        {"stderr": "Input/output error"}, {"timed_out": False}, {"returncode": 0}):
            with self.subTest(changes=changes):
                self.assertFalse(surface_recovery.retryable(dataclasses.replace(result, **changes), device.logical))
        replaced = surface_recovery.resume_command(argv, device.logical, 0)
        self.assertEqual(replaced, argv)
        with self.assertRaises(runtime_errors.CheckError):
            surface_recovery.resume_command(argv, device.logical, MIB)

    def test_aligned_ranges_and_native_fault_boundaries(self):
        device = simulation.simulated_device("write-resume")
        for logical in (512, 1024, 1536, 2048, 3072, 4096, 8192):
            length = 18 * GIB // logical * logical + logical
            geometry = dataclasses.replace(device, size=length, logical=logical, physical=logical,
                block_geometry={"logical": logical, "physical": logical, "size": length, "ioctl_verified": True})
            with self.subTest(logical=logical):
                ranges = command_builders.checkpoint_ranges(length, logical)
                self.assertEqual(sum(size for offset, size in ranges), length)
                cursor = 0
                for offset, size in ranges:
                    self.assertEqual(offset, cursor)
                    self.assertEqual(size % logical, 0)
                    argv = command_builders.zero_range_command(geometry, geometry.path, offset, size)
                    scope = surface_recovery.extent(argv, logical)
                    self.assertEqual((scope.offset, scope.length), (offset, size))
                    self.assertEqual(scope.block % logical, 0)
                    cursor += size
        original = command_builders.zero_range_command(device, device.path, GIB, MIB)
        failed = models.CommandResult(original, 1, stderr="dd: error writing x: Input/output error\n512 bytes copied",
                                      actor_state="terminated")
        start, length, _ = surface_recovery.fault_window(failed, device.logical)
        self.assertEqual((start, length), (GIB + 512, MIB - 512))
        self.assertIsNone(surface_recovery.fault_window(dataclasses.replace(failed, stderr="1048576 bytes copied"), device.logical))
        self.assertIsNone(surface_recovery.fault_window(dataclasses.replace(failed, stderr="no address"), device.logical))
        disallowed = [a.replace("of="+device.path, "of=/SYNTHETIC-other") for a in original]
        self.assertFalse(surface_recovery.allowed_resume(original, disallowed, device))
        # No recovery route can admit the former terminal-only mutation.
        from disktest import dispatch
        self.assertNotIn("surface-retest", dispatch.RECOVERY_ROUTES)
        self.assertNotIn("surface-retest", dispatch.PAYLOAD_ROUTES)

    def test_fresh_native_error_log_requires_a_target_address(self):
        device = simulation.simulated_device("sata-hdd")
        before = {"ata_smart_error_log": {"extended": {"count": 9}}}
        after = {"ata_smart_error_log": {"extended": {"count": 10, "table": [
            {"error_number": 10, "error_description": "UNC at LBA = 0x20 = 32"},
            {"error_number": 9, "error_description": "UNC at LBA = 0x24 = 36"},
            {"error_number": 10, "error_description": "UNC at LBA = 0x28 = 41"},
            {"error_number": 10, "error_description": "ICRC"}]}}}
        self.assertEqual([(start, length) for start, length, _ in surface_recovery.health_windows(before, after, device)],
                         [(32 * device.logical, 4 * MIB)])
        self.assertEqual(surface_recovery.health_windows(after, after, device), [])
        device = simulation.simulated_device("nvme-ssd")
        before = {"nvme_smart_health_information_log": {"num_err_log_entries": 8}}
        row = {"error_count": 9, "nsid": device.nsid, "lba": {"value": 32},
               "status_field": {"status_code_type": 2}}
        after = {"nvme_smart_health_information_log": {"num_err_log_entries": 9},
                 "nvme_error_information_log": {"table": [row, dict(row, nsid=device.nsid+1), dict(row, error_count=8)]}}
        self.assertEqual(len(surface_recovery.health_windows(before, after, device)), 1)
        row["status_field"]["status_code_type"] = 0
        self.assertEqual(surface_recovery.health_windows(before, after, device), [])


@unittest.skipUnless(shutil.which("dd"), "native GNU dd unavailable")
class DisposableAndConcurrentTests(unittest.TestCase):
    def test_eight_independent_disposable_file_zero_ranges_and_reads(self):
        device = dataclasses.replace(simulation.simulated_device("sata-hdd"), size=8*MIB,
            logical=4096, physical=4096, block_geometry={"logical":4096,"physical":4096,
                                                        "size":8*MIB,"ioctl_verified":True})
        with tempfile.TemporaryDirectory(prefix="rc7-disposable-") as directory:
            def exercise(index):
                path = Path(directory) / ("file-%d" % index)
                fill = bytes([index + 1])
                path.write_bytes(fill * device.size)
                start, count = 2*MIB, 4*MIB
                write = command_builders.zero_range_command(device, str(path), start, count)
                read = command_builders.read_range_command(device, str(path), start, count)
                for argv in (write, read):
                    command_contracts.validate_command_contract(argv)
                    result = subprocess.run(argv, capture_output=True, check=True, timeout=45)
                    self.assertIn(("%d bytes" % count).encode(), result.stderr)
                actual = path.read_bytes()
                self.assertEqual(actual[:start], fill*start)
                self.assertEqual(actual[start:start+count], b"\0"*count)
                self.assertEqual(actual[start+count:], fill*(device.size-start-count))
            with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
                list(pool.map(exercise, range(8)))

    def test_eight_simulations_keep_independent_logs_and_target_results(self):
        cases = ("read-resume", "write-resume", "write-local-fault", "write-growing-fault",
                 "sata-hdd", "nvme-ssd", "emc-520", "sed-locked")
        codes = (0, 0, 3, 2, 0, 0, 4, 4)
        with tempfile.TemporaryDirectory(prefix="rc7-eight-synthetic-") as directory:
            def exercise(pair):
                scenario, code = pair
                log = Path(directory) / (scenario+".log")
                run = subprocess.run([sys.executable, "-I", "-S", "-B", str(ROOT/"run.py"),
                    "--simulate", scenario, "--yes", "--job-checked", "--allow-destructive", "--color", "never",
                    "--progress", "plain", "--log-level", "debug", "--log", str(log)],
                    capture_output=True, text=True, timeout=120)
                self.assertEqual(run.returncode, code, run.stdout[-2000:]+run.stderr[-1000:])
                self.assertTrue(log.is_file(), run.stdout[-1000:])
                serial = simulation.simulated_device(scenario).serial
                self.assertIn(serial, log.read_text())
                self.assertIn("Why:", run.stdout)
                self.assertIn("Next:", run.stdout)
                return (scenario, log.stat().st_ino, serial)
            with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
                results = list(pool.map(exercise, zip(cases, codes)))
            self.assertEqual(len(set(row[1] for row in results)), 8)


if __name__ == "__main__":
    unittest.main()
