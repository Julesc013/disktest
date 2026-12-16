"""A12-10/11: table bytes, process deadline and visible children are independent."""
import json
import os
import unittest
from unittest import mock

from disktest import execution_flow, models, runtime_errors, simulation
from support.gpt_image import image
from support.workflow import complete

MIB = 1024 ** 2


class PartitionSettlement(unittest.TestCase):
    def exercise(self, operation="mklabel", corrupt=False, extra_fault=False, changed_partition=False):
        class Delayed(simulation.SimRunner):
            def command_finished(self, result, provenance):
                argv = result.argv
                if operation in argv:
                    result.interrupted = result.timed_out = True
                    result.returncode = -9
                    result.stop_kind = "timeout"
                    if extra_fault:
                        result.stderr = "Input/output error"
                return super().command_finished(result, provenance)
        observations = []

        def observe(flow, expected):
            from disktest import gpt
            children = flow.runner.device.children
            child = (children[0].start, children[0].size) if children else None
            observations.append(expected)
            partition_id = b"P" * 16 if changed_partition and len(observations) == 3 else bytes(range(16))
            with image(flow.device.size, flow.device.logical, child, partition_id=partition_id) as stream:
                if corrupt:
                    os.pwrite(stream.fileno(), b"X", flow.device.size - flow.device.logical + 56)
                return gpt.inspect(stream.fileno(), flow.device.size, flow.device.logical, expected)
        with mock.patch.object(execution_flow.Execution, "observe_gpt", observe, create=True):
            return complete("hpe-hdd", Delayed)

    def test_deadline_after_complete_table_does_not_repeat_the_effect(self):
        for key in ("mklabel", "mkpart"):
            with self.subTest(key=key):
                out, flow, runner, _ = self.exercise(key)
                self.assertEqual(out.disposition, "pass", (out.failures, out.internal_errors))
                for token in ("mklabel", "mkpart"):
                    self.assertEqual(sum(token in cmd for cmd in runner.history), 1)
                self.assertEqual(out.completed[-1], "post")
                self.assertTrue({"prepare", "front", "filesystem", "teardown", "read"} <= set(out.completed))
                self.assertEqual([(f["category"], f["state"]) for f in out.findings if f["category"] == "timeout"],
                                 [("timeout", "resolved")])
                self.assertFalse(out.partial_io_unknown)
                self.assertTrue(flow.evidence.current_post())

    def test_recovered_partition_replacement_with_same_geometry_withholds_child(self):
        out, _, runner, _ = self.exercise(operation="mkpart", changed_partition=True)
        self.assertEqual(sum("mkpart" in argv for argv in runner.history), 1)
        self.assertFalse(out.internal_errors, out.internal_errors)
        self.assertNotIn("prepare", out.completed)
        self.assertNotIn(out.disposition, ("pass", "pass-fast"))
        self.assertFalse(any("--rw=write" in argv or argv[0] == "mkfs.ext4" for argv in runner.history))
        self.assertIn("post", out.completed)

    def test_bad_backup_or_mixed_io_fault_withholds_child(self):
        for options in ({"corrupt": True}, {"extra_fault": True}):
            with self.subTest(options=options):
                out, _, runner, _ = self.exercise(**options)
                self.assertNotIn("prepare", out.completed)
                self.assertNotIn(out.disposition, ("pass", "pass-fast"))
                self.assertFalse(any("mkpart" in a or "--rw=write" in a for a in runner.history))
                self.assertIn("post", out.completed)

    def test_primary_backup_geometry_integrity_and_exact_child(self):
        from disktest import gpt
        for sector in (512, 4096):
            capacity = 128 * MIB + sector
            for child in (None, (MIB, 32 * MIB)):
                with self.subTest(sector=sector, child=child), image(capacity, sector, child) as file:
                    fd = file.fileno()
                    proof = gpt.inspect(fd, capacity, sector, child)
                    self.assertEqual(proof["scratch"], list(child or ()))
                    with self.assertRaises(runtime_errors.CheckError):
                        gpt.inspect(fd, capacity, sector, (MIB, 33 * MIB))
                    for offset in (450, 462, 510, sector+16, sector*2+3, capacity-sector-1, capacity-sector+20):
                        original = os.pread(fd, 1, offset)
                        os.pwrite(fd, bytes([original[0] ^ 1]), offset)
                        with self.assertRaises(runtime_errors.CheckError):
                            gpt.inspect(fd, capacity, sector, child)
                        os.pwrite(fd, original, offset)
                    file.truncate(capacity - 1)
                    with self.assertRaises(runtime_errors.CheckError):
                        gpt.inspect(fd, capacity, sector, child)


class KernelVisibility(unittest.TestCase):
    """Model late child arrival or removal at the inventory boundary, after a successful refresh."""

    def test_unrelated_udev_work_cannot_hold_setup_or_authorise_a_mismatched_view(self):
        for condition in ("busy-queue", "udevadm-missing", "changed-view"):
            with self.subTest(condition=condition):
                class Visibility(simulation.SimRunner):
                    setup_views = 0

                    def available(self, name):
                        return False if name == "udevadm" and condition == "udevadm-missing" else super().available(name)

                    def command_finished(self, result, provenance):
                        if result.argv[:2] == ["udevadm", "settle"]:
                            result.returncode, result.stderr = 1, "Unrelated udev event is still pending"
                        if result.argv[0] == "lsblk" and self.device.children:
                            self.setup_views += 1
                            if condition == "changed-view" and self.setup_views == 2:
                                data = json.loads(result.stdout)
                                data["blockdevices"][0]["children"][0]["start"] += 8
                                result.stdout = json.dumps(data)
                        return super().command_finished(result, provenance)

                with mock.patch("subprocess.Popen", side_effect=AssertionError("Unexpected native command")):
                    out, _, runner, _ = complete("hpe-hdd", Visibility)
                self.assertFalse(any(argv[0] == "udevadm" for argv in runner.history))
                self.assertEqual(runner.setup_views, 2)
                self.assertEqual(sum("mkpart" in argv for argv in runner.history), 1)
                if condition == "changed-view":
                    self.assertNotIn("prepare", out.completed)
                    self.assertNotIn("front", out.completed)
                    self.assertNotIn("filesystem", out.completed)
                    self.assertFalse(out.disposition.startswith("pass"))
                else:
                    self.assertEqual(out.disposition, "pass", out.failures)
                    self.assertTrue({"prepare", "front", "filesystem", "teardown", "post"} <= set(out.completed))

    def run_case(self, stage, mode="", **options):
        from support.workflow import environment
        flow = execution_flow.Execution(*environment("hpe-hdd", **options))
        refresh, discover = flow.refresh_partitions, flow.probe.discover
        pending = flow.pending_parent_state
        changing = False
        samples = []

        def capture():
            nonlocal changing
            changing = flow.active_step.key == stage
            return refresh()

        def observe_pending():
            nonlocal changing
            changing = stage == "teardown"
            return pending()

        def inventory(*args, **kwargs):
            current = discover(*args, **kwargs)
            if changing and flow.active_step.key == stage:
                samples.append(current.diskseq)
                if (len(samples) == 1 or mode == "persistent" or
                        stage == "teardown" and (options.get("recovery") == "stop" or options.get("retries") == 0)):
                    current.children = [] if stage == "prepare" else [flow.partition]
                    if mode == "wrong-child":
                        current.children = [models.Child("/dev/other", "9:1", 0, 1024)]
                elif mode == "replacement":
                    current.diskseq = "changed"
                elif mode == "busy":
                    current.mounts = ["/synthetic"]
            return current

        flow.refresh_partitions = capture
        flow.pending_parent_state = observe_pending
        flow.probe.discover = inventory
        out = flow.execute()
        return out, flow.runner.history, samples

    def test_late_arrival_or_removal_uses_observations_only(self):
        for stage in ("prepare", "teardown"):
            with self.subTest(stage=stage):
                out, history, samples = self.run_case(stage)
                self.assertEqual(out.disposition, "pass", out.failures)
                self.assertGreaterEqual(len(samples), 2)
                self.assertEqual(out.assessment.pass_category, "recovered")
                self.assertEqual(out.final_observation["state"], "current")
                self.assertEqual(sum("mklabel" in a for a in history), 1)
                self.assertEqual(sum("mkpart" in a for a in history), 1)
                self.assertEqual(sum(a[0] == "mkfs.ext4" for a in history), 1)
                self.assertEqual(sum(a[:2] == ["wipefs", "--all"] for a in history), 2)
                self.assertEqual(sum(a[0] == "udevadm" for a in history), 0)
                self.assertEqual(sum(a[0] == "lsblk" for a in history), 4)

    def test_wrong_or_permanently_stale_view_never_authorises_a_workload(self):
        for stage in ("prepare", "teardown"):
            for case in (dict(mode="persistent", retries=1), dict(mode="wrong-child"),
                         dict(mode="busy"), dict(mode="replacement"), dict(recovery="stop"), dict(retries=0)):
                with self.subTest(stage=stage, case=case):
                    out, history, samples = self.run_case(stage, **case)
                    self.assertFalse(out.internal_errors, out.internal_errors)
                    self.assertNotIn(out.disposition, ("pass", "pass-fast"))
                    self.assertFalse(any(a[0] == "dd" for a in history))
                    if stage == "prepare":
                        self.assertFalse(any("--rw=write" in a or a[0] == "mkfs.ext4" for a in history))
                    if case.get("mode") in ("replacement", "busy"):
                        self.assertTrue(out.stopped_unsafe)
