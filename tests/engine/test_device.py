"""B02–B04 · A restriction must precede any preparation."""
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from dataclasses import replace

from disktest import device
from disktest.model import Mount, Unsafe

from .bench import Bench, CASES


class DeviceUse(unittest.TestCase):
    def release(self, disk, before, commands):
        target = Mock(device=disk, claim_fd=10)
        with (patch.object(device, "same_target", return_value=True),
              patch.object(device, "check_writers")):
            device.release_mounts(target, before, commands)

    def test_protected_twin_of_each_transport(self):
        for case in CASES["transport_cases"]:
            with self.subTest(attachment=case[0]):
                job = Bench(case, system=True).run(["fictional"])
                self.assertEqual(job.phases, ["initial"])
                self.assertIn("Inspection only", job.text)
                self.assertNotIn("Start", job.text)
                self.assertEqual(job.preparations, 0)
                self.assertTrue(job.before == job.after)

    def test_actual_writer(self):
        job = Bench(conflict=True).run(["fictional"])
        self.assertIn("competing writer", job.text)
        self.assertEqual(job.preparations, 0)

    def test_mounted_data_and_consent(self):
        mount = Mount(17, (42, 2), Path("/media/Ordinary"), "station")
        bench = Bench()
        bench.image = Path("fictional")
        disk = bench.resolve("fictional")
        use = bench.use(disk)
        before = replace(use, mounts=(mount,))
        commands = Mock(interrupted=False, waiting=False)
        commands.run.return_value.code = 0
        commands.run.return_value.timed_out = False
        with patch.object(device, "inspect_use", side_effect=[before, use]):
            self.release(disk, before, commands)
        self.assertEqual(commands.run.call_count, 1)
        self.assertIn(str(mount.path), commands.run.call_args.args[0])
        commands.reset_mock()
        for other in (replace(mount, mount_id=49), replace(mount, path=Path("/boot"))):
            with patch.object(device, "inspect_use", return_value=replace(before, mounts=(other,))):
                with self.assertRaises(Unsafe):
                    self.release(disk, before, commands)
        commands.run.assert_not_called()
        commands.run.return_value.code = 32
        with patch.object(device, "inspect_use", return_value=before):
            with self.assertRaises(Unsafe):
                self.release(disk, before, commands)
        self.assertEqual(commands.run.call_count, 1)

    def test_remount_invalidates_release(self):
        bench = Bench()
        bench.image = Path("fictional")
        disk = bench.resolve("fictional")
        mount = Mount(12, disk.dev_id, Path("/media/Disk"), "station")
        use = replace(bench.use(disk), mounts=(mount,))
        commands = Mock(interrupted=False, waiting=False)
        commands.run.return_value.code = 0
        commands.run.return_value.timed_out = False
        with patch.object(device, "inspect_use", return_value=use):
            with self.assertRaises(Unsafe):
                self.release(disk, use, commands)
        self.assertEqual(commands.run.call_count, 1)

    def test_new_writer_after_acquisition_blocks_next_operation(self):
        from types import SimpleNamespace
        bench = Bench()
        bench.image = Path("fictional")
        disk = bench.resolve("fictional")
        state = bench.use(disk)
        with patch.object(device, "same_target", return_value=True), \
                patch.object(device, "inspect_use", return_value=state), \
                patch.object(device, "check_writers", side_effect=[None, Unsafe("Competing writer")]) as check:
            target = SimpleNamespace(device=disk, claim_fd=91, backing_ids=state.backing_ids)
            device.recheck(target)
            with self.assertRaisesRegex(Unsafe, "Competing writer"):
                device.recheck(target)
            self.assertEqual(check.call_count, 2)
            check.assert_called_with(state.backing_ids)
