"""Scratch range binding through native step gates and live sysfs observation.

All block-device stat records are synthetic and all topology files disposable.
No host disk or loop device is opened or modified.
"""
import copy
import dataclasses
import unittest
from unittest import mock

from disktest_core import constants
from disktest_core import models
from disktest_core import runtime_errors
from disktest_core import storage_state

from test_workflow import execution
from test_enterprise_071 import TargetTree, block_record, synthetic_os_stats


class ScratchEffectBoundaryTests(unittest.TestCase):
    def prepared(self):
        exe, runner, probe = execution(profile="hdd")
        exe.active_step = next(s for s in exe.plan if s.key == "prepare")
        exe.prepare()
        self.assertIsNotNone(exe.partition)
        return exe, runner, probe

    def test_remapped_same_number_child_cannot_receive_front_or_filesystem_write(self):
        for change in ("start", "size", "path", "number", "missing", "extra"):
            for operation in ("front", "filesystem"):
                with self.subTest(change=change, operation=operation):
                    exe, runner, probe = self.prepared()
                    expected = exe.partition
                    current = copy.deepcopy(exe.device)
                    if change == "start":
                        current.children[0].start += exe.device.logical
                    elif change == "size":
                        current.children[0].size -= exe.device.logical
                    elif change == "path":
                        current.children[0].path += "-replacement"
                    elif change == "number":
                        current.children[0].major_minor = "240:2"
                    elif change == "missing":
                        current.children = []
                    else:
                        current.children.append(models.Child(exe.device.path + "2", "240:2", 40 * constants.MIB, constants.MIB))
                    exe.active_step = next(s for s in exe.plan if s.key == operation)
                    before = list(runner.history)
                    with mock.patch.object(probe, "revalidate", return_value=current):
                        with self.assertRaisesRegex(runtime_errors.CheckError, "Scratch partition binding changed"):
                            exe.run_operation(exe.active_step)
                    self.assertEqual(runner.history, before)
                    self.assertIs(exe.partition, expected)

    def test_prepare_front_filesystem_teardown_complete_without_false_binding_hold(self):
        exe, runner, probe = self.prepared()
        for key in ("front", "filesystem", "teardown"):
            exe.active_step = next(s for s in exe.plan if s.key == key)
            exe.run_operation(exe.active_step)
        self.assertIsNone(exe.partition)
        self.assertFalse(exe._topology_pending)
        self.assertEqual(exe.device.children, [])
        self.assertTrue(any(argv[0] == "fio" for argv in runner.history))
        self.assertTrue(any(argv[0] in ("mkfs.ext4", "mke2fs") for argv in runner.history))
        self.assertTrue(any(argv[:2] == ["wipefs", "--all"] for argv in runner.history))

    def test_failed_cleanup_retains_pending_topology_and_blocks_another_effect(self):
        exe, runner, probe = self.prepared()
        runner.fault = "lingering-partition"
        exe.active_step = next(s for s in exe.plan if s.key == "teardown")
        with self.assertRaisesRegex(runtime_errors.CheckError, "Partition children remain"):
            exe.teardown()
        self.assertTrue(exe._topology_pending)
        self.assertIsNotNone(exe.partition)
        before = list(runner.history)
        with self.assertRaisesRegex(runtime_errors.CheckError, "transition is incomplete"):
            exe.gate()
        with self.assertRaisesRegex(runtime_errors.CheckError, "incomplete topology transition"):
            exe.part_target()
        self.assertEqual(runner.history, before)

    def test_cooling_revalidates_scratch_range_after_temperature_has_fallen(self):
        exe, runner, probe = self.prepared()
        exe.config.max_temperature = None  # Test the explicitly enabled guard.
        exe.active_step = next(s for s in exe.plan if s.key == "front")
        exe.device.health["temperature"] = 60
        current = copy.deepcopy(exe.device)
        current.health["temperature"] = 30
        current.children[0].start += exe.device.logical
        with mock.patch.object(probe, "revalidate", return_value=current):
            with self.assertRaisesRegex(runtime_errors.CheckError, "Scratch partition binding changed"):
                exe.temperature_ready(exe.device)

    def test_live_observer_receives_scratch_binding_except_narrow_cleanup_transition(self):
        exe, runner, probe = self.prepared()
        runner.simulated = False
        self.assertIsNone(runner.active_pgid)
        runner.local_io = lambda _label, callback, **_kwargs: callback()
        state = {"device_numbers": ["240:0", "240:1"], "namespaces_checked": 0,
                 "processes_observed": 0, "temperatures": []}
        with mock.patch.object(storage_state, "collect_target_state", return_value=state) as observe:
            exe.watch_target(force=True)
            self.assertIs(observe.call_args.kwargs["expected_child"], exe.partition)
            exe._topology_pending = True
            exe.watch_target(force=True)
            self.assertNotIn("expected_child", observe.call_args.kwargs)
        self.assertEqual(observe.call_count, 2)


class LiveScratchTopologyTests(unittest.TestCase):
    def setUp(self):
        self.tree = TargetTree()
        self.addCleanup(self.tree.close)
        self.node = self.tree.child()
        self.child = models.Child(str(self.tree.root / "TEST1"), "240:1", constants.MIB, 4 * constants.MIB)
        self.tree.put(self.node / "start", self.child.start // 512)
        self.tree.put(self.node / "size", self.child.size // 512)

    def observe(self, records=None):
        with synthetic_os_stats(records or {self.child.path: block_record("240:1")}):
            return self.tree.observe(expected_child=self.child)

    def test_original_exact_range_is_accepted_without_opening_a_device(self):
        self.assertEqual(self.observe()["device_numbers"], ["240:0", "240:1"])

    def test_live_remap_at_same_device_number_is_detected(self):
        for field, original in (("start", self.child.start), ("size", self.child.size)):
            with self.subTest(field=field):
                self.tree.put(self.node / field, original // 512 + 1)
                with self.assertRaisesRegex(runtime_errors.CheckError, "Scratch partition binding changed"):
                    self.observe()
                self.tree.put(self.node / field, original // 512)

    def test_sysfs_units_remain_512_bytes_for_4kn_devices(self):
        self.tree.device.logical = 4096
        self.tree.device.physical = 4096
        self.tree.put(self.tree.node / "queue/logical_block_size", "4096")
        self.tree.put(self.tree.node / "queue/physical_block_size", "4096")
        self.assertEqual(self.observe()["device_numbers"], ["240:0", "240:1"])

    def test_named_partition_node_cannot_be_reused_for_another_number_or_regular_file(self):
        with self.assertRaisesRegex(runtime_errors.CheckError, "device-node binding changed"):
            self.observe({self.child.path: block_record("240:2")})
        record = block_record("240:1")
        record.st_mode = 0o100600
        with self.assertRaisesRegex(runtime_errors.CheckError, "device-node binding changed"):
            self.observe({self.child.path: record})

    def test_extra_child_is_not_silently_admitted_during_an_active_scratch_stage(self):
        other = self.tree.child("240:2", "TEST2")
        self.tree.put(other / "start", 10 * constants.MIB // 512)
        self.tree.put(other / "size", constants.MIB // 512)
        with self.assertRaisesRegex(runtime_errors.CheckError, "Scratch partition binding changed"):
            self.observe()

    def test_missing_or_renamed_expected_child_is_not_unrelated_churn(self):
        self.node.rename(self.node.with_name("TEST2"))
        with self.assertRaisesRegex(runtime_errors.CheckError, "Scratch partition binding changed"):
            self.observe()
        self.tree.put(self.node.with_name("TEST2") / "partition", "1")
        (self.node.with_name("TEST2") / "partition").unlink()
        with self.assertRaisesRegex(runtime_errors.CheckError, "Scratch partition binding changed"):
            self.observe()

    def test_unknown_child_geometry_never_passes_binding(self):
        for field, raw in (("size", "0"), ("size", "unknown"), ("start", "1.5")):
            with self.subTest(field=field, raw=raw):
                original = (self.node / field).read_text()
                self.tree.put(self.node / field, raw)
                with self.assertRaisesRegex(runtime_errors.CheckError, "geometry.*malformed"):
                    self.observe()
                self.tree.put(self.node / field, original)


if __name__ == "__main__":
    unittest.main()
