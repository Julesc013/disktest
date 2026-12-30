"""B08 · independent checks at the actual GPT addresses on disposable files."""
import os
import struct
import tempfile
import unittest
import zlib

from disktest import filesystem


class Layout(unittest.TestCase):
    def test_headers_entries_and_removal(self):
        size = 160 * 1024 * 1024
        for sector in (512, 4096):
            with self.subTest(logical=sector), tempfile.TemporaryFile() as f:
                f.truncate(size)
                plan = filesystem.Layout(size, sector)
                for offset, payload in plan.parts():
                    os.pwrite(f.fileno(), payload, offset)
                self.assertEqual(os.pread(f.fileno(), 2, 510), bytes((85, 170)))
                self.assertEqual(os.pread(f.fileno(), 1, 450), bytes((238,)))
                copies = []
                for offset in (sector, size-sector):
                    hdr = bytearray(os.pread(f.fileno(), 92, offset))
                    self.assertEqual(hdr[:8], b"EFI PART")
                    original, = struct.unpack_from("<I", hdr, 16)
                    hdr[16:20] = bytes(4)
                    self.assertEqual(original, zlib.crc32(hdr))
                    self.assertEqual(struct.unpack_from("<Q", hdr, 24)[0]*sector, offset)
                    start, count, stride, crc = struct.unpack_from("<QIII", hdr, 72)
                    table = os.pread(f.fileno(), count * stride, start * sector)
                    self.assertEqual(crc, zlib.crc32(table))
                    copies.append(table)
                    first, last = struct.unpack_from("<QQ", table, 32)
                    self.assertEqual(first*sector, 1048576)
                    self.assertEqual((last-first+1)*sector, 64*1048576)
                    self.assertTrue(table[128:] == bytes(len(table)-128))
                self.assertEqual(*copies)
                # Never accept an orphaned array as blank.
                for pos in (0, sector, size-sector):
                    os.pwrite(f.fileno(), bytes(sector), pos)
                self.assertFalse(plan.blank(f.fileno()))
                for offset, payload in plan.parts():
                    os.pwrite(f.fileno(), bytes(len(payload)), offset)
                self.assertTrue(plan.blank(f.fileno()))

    def test_discard_query_and_operation_are_distinct(self):
        from .guest.trace_guard import check
        prefix = '250 execve("/usr/sbin/mkfs.ext4") = 0\n'
        check(prefix + "250 ioctl(3, BLKDISCARDZEROES, [0]) = 0")
        for call in ("BLKDISCARD", "BLKSECDISCARD", "FITRIM", "AF_INET6"):
            with self.assertRaises(RuntimeError):
                check(prefix + f"250 ioctl(3, {call}, [0]) = 0")
        for op in ("sync", "syncfs"):
            with self.assertRaises(RuntimeError):
                check(prefix + f"250 ioctl(3, BLKGETSIZE64, [0]) = 0\n250 {op}(3)")

    def test_foreign_geometry_twin_cannot_be_cleaned(self):
        from disktest.model import Unsafe
        size = 160 * 1024 * 1024
        a = filesystem.Layout(size, 512)
        b = filesystem.Layout(size, 512)
        with tempfile.TemporaryFile() as f:
            f.truncate(size)
            for offset, payload in b.parts():
                os.pwrite(f.fileno(), payload, offset)
            b.require_own(f.fileno())
            with self.assertRaises(Unsafe):
                a.require_own(f.fileno())
            os.pwrite(f.fileno(), b"X", size-1024)
            with self.assertRaises(Unsafe):
                b.require_own(f.fileno())

    def test_no_new_header_after_end_during_preparation(self):
        from types import SimpleNamespace
        from unittest.mock import patch, Mock
        size = 160 * 1024 * 1024
        layout = filesystem.Layout(size, 512)
        commands = Mock(end=False, skip=False)
        commands.stop_requested.side_effect = lambda: commands.skip or commands.end
        def operation(label, fn, *args, **options):
            if fn is filesystem.clear_child:
                commands.end = True
            else:
                return fn(*args)
        commands.blocking.side_effect = operation
        with tempfile.TemporaryFile() as f, patch.object(filesystem.device, "recheck"):
            f.truncate(size)
            target = SimpleNamespace(fd=f.fileno())
            self.assertIsNone(filesystem.create_partition(target, layout, commands))
            self.assertTrue(commands.end)
            self.assertTrue(layout.blank(f.fileno()))

    def test_skip_before_format_does_not_leave_a_fictitious_ext4_owner(self):
        from types import SimpleNamespace
        from unittest.mock import Mock, patch
        from disktest.procedure import Run
        target = SimpleNamespace(device=SimpleNamespace(path="unit"))
        plan = SimpleNamespace(device=SimpleNamespace(capacity_bytes=160 * 1048576, logical_bytes=512))
        cmd = Mock(skip=False, end=False)
        cmd.stop_requested.return_value = False
        job = Run(plan, target, cmd)
        with patch.object(filesystem, "create_partition", return_value=("child", 1)), \
                patch.object(filesystem, "exercise_filesystem", return_value=False), \
                patch.object(filesystem, "clean_layout", return_value=True) as clean:
            self.assertTrue(job.layout())
            self.assertFalse(clean.call_args.args[-1])

    def test_wait_for_new_child_never_retries_a_conflicting_geometry(self):
        from disktest.model import Unsafe
        from unittest.mock import patch, Mock
        target = Mock()
        right = ("fictional1", (42, 2))
        with (patch.object(filesystem, "expected_child",
                           side_effect=[FileNotFoundError("node pending"), right]) as observe,
              patch.object(filesystem.device, "recheck")):
            self.assertEqual(filesystem.wait_for_child(target), right)
            self.assertEqual(observe.call_count, 2)
        with (patch.object(filesystem, "expected_child",
                           side_effect=[Unsafe("wrong geometry"), right]) as observe,
              patch.object(filesystem.device, "recheck")):
            with self.assertRaisesRegex(Unsafe, "wrong geometry"):
                filesystem.wait_for_child(target)
            self.assertEqual(observe.call_count, 1)

    def test_cleanup_checks_remaining_gpt_ownership_on_each_resume(self):
        from types import SimpleNamespace
        from unittest.mock import Mock, patch
        from disktest.model import Unsafe
        size = 160 * 1024 * 1024
        for sector in (512, 4096):
            for swap in (0, 1, 2):
                with self.subTest(sector=sector, swap=swap), tempfile.TemporaryFile() as f:
                    f.truncate(size)
                    ours, other = (filesystem.Layout(size, sector) for _ in range(2))
                    fd = f.fileno()
                    def install(layout):
                        for pos, data in layout.parts():
                            os.pwrite(fd, data, pos)
                        os.fsync(fd)
                    install(ours)
                    target = SimpleNamespace(fd=fd, device=SimpleNamespace(dev_id=(42, 1)))
                    cmd = Mock(skip=False, end=False)
                    writes = []
                    def dispatch(label, action, *args, **options):
                        if action is filesystem.write_checked:
                            writes.append(args[1])
                            action(*args)
                    def resume():
                        if swap == len(writes)+1:
                            install(other)
                        return False
                    cmd.stop_requested.side_effect = resume
                    cmd.blocking.side_effect = dispatch
                    with (patch.object(filesystem, "expected_child"), patch.object(filesystem, "device") as dev):
                        dev.children.return_value = []
                        if swap:
                            with self.assertRaisesRegex(Unsafe, "ownership"):
                                filesystem.clean_layout(target, ours, cmd, True)
                            other.require_own(fd)
                            self.assertEqual(len(writes), swap-1)
                        else:
                            self.assertTrue(filesystem.clean_layout(target, ours, cmd, True))
                            self.assertTrue(ours.blank(fd))

    def test_creation_preserves_replacement_between_gpt_copies(self):
        from types import SimpleNamespace
        from unittest.mock import Mock, patch
        from disktest.model import Unsafe
        size = 160 * 1024 * 1024
        for sector in (512, 4096):
            for swap in (False, True):
                with self.subTest(sector=sector, swap=swap), tempfile.TemporaryFile() as f:
                    f.truncate(size)
                    ours, other = (filesystem.Layout(size, sector) for _ in range(2))
                    fd = f.fileno()
                    target = SimpleNamespace(fd=fd, device=SimpleNamespace(dev_id=(42, 1)))
                    cmd = Mock(skip=False, end=False)
                    writes = []
                    def dispatch(label, action, *args, **options):
                        if action is filesystem.write_checked:
                            action(*args)
                            writes.append(args[1])
                    def resume():
                        if swap and len(writes) == 1:
                            for offset, data in other.parts():
                                os.pwrite(fd, data, offset)
                            os.fsync(fd)
                        return False
                    cmd.stop_requested.side_effect = resume
                    cmd.blocking.side_effect = dispatch
                    child = ("fixture1", (42, 2))
                    with (patch.object(filesystem, "wait_for_child", return_value=child),
                          patch.object(filesystem, "device")):
                        if swap:
                            with self.assertRaisesRegex(Unsafe, "ownership"):
                                filesystem.create_partition(target, ours, cmd)
                            other.require_own(fd)
                            self.assertEqual(len(writes), 1)
                        else:
                            self.assertEqual(filesystem.create_partition(target, ours, cmd), child)
                            ours.require_own(fd)
                            self.assertEqual(target.backing_ids, {(42, 1), (42, 2)})
