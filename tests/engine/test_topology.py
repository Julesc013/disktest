"""B02/B03/B04 · independent text from a fictional Linux namespace."""
import unittest
from pathlib import Path
from unittest.mock import patch
import os
from types import SimpleNamespace

from disktest import device


class Relationships(unittest.TestCase):
    def test_mounted_data_and_ignored_virtual_mount(self):
        table = device.parse_mounts([
            "3 2 0:42 / /run/rpc_pipefs rw - rpc_pipefs rpc_pipefs rw",
            "4 2 8:17 / /media/USB\\040DISK rw - ext4 /dev/sdb1 rw",
            "5 2 252:0 / / rw - ext4 /dev/dm-0 rw"])
        self.assertEqual(table[1].path, Path("/media/USB DISK"))
        self.assertEqual(table[-1].dev_id, (252, 0))
        self.assertEqual(table[1].mount_id, 4)
        with self.assertRaises(ValueError):
            device.parse_mounts(["bad mount input"])

    def test_layered_boot_and_swap(self):
        graph = {(8, 16): {(8, 17)}, (8, 17): {(8, 16), (252, 2)}, (252, 2): {(8, 17)}}
        for target in ("/", "/home", "/boot", "/efi", "/boot/efi"):
            mounts = device.parse_mounts([f"4 2 252:2 / {target} rw - ext4 /dev/dm-2 rw"])
            self.assertIn((8, 16), device.protect(graph, mounts, set()))
        self.assertIn((8, 16), device.protect(graph, [], {(8, 17)}))
        self.assertFalse(device.protect(graph, [], {(8, 19)}))
        self.assertFalse(device.protect(graph, device.parse_mounts(
            ["3 2 8:17 / /media/OS rw - ext4 /dev/sdb1 rw"]), set()))

    def test_changed_mount_cannot_inherit_approval(self):
        current = device.parse_mounts(["4 2 8:17 / /data rw - ext4 /dev/sdb1 rw"])
        changed = device.parse_mounts(["6 2 8:17 / /data rw - ext4 /dev/sdb1 rw"])
        self.assertNotEqual(current, changed)

    def test_swap_file_and_partition(self):
        def stat(path):
            return (SimpleNamespace(st_mode=0o060660, st_rdev=os.makedev(8, 4)) if path.startswith("/dev")
                    else SimpleNamespace(st_mode=0o100600, st_dev=os.makedev(8, 9)))
        with patch.object(device.os, "stat", stat):
            seen = device.swap_ids(["/dev/sda4 partition 2048 0 -2", "/home/swap file 128 0 -1"])
            self.assertEqual(seen, {(8, 4), (8, 9)})

    def test_wwid_twins_exclude_same_disk_but_not_serial_lookalikes(self):
        self.assertFalse(device.same_wwid(None, None))
        self.assertFalse(device.same_wwid("0x0000000000000000", "0x0000000000000000"))
        self.assertTrue(device.same_wwid("naa.5000C500ABCD4321", "0x5000c500abcd4321"))
        self.assertFalse(device.same_wwid("5000c500abcd4321", "5000c500abcd4322"))

    def test_live_uuid_detected_directly_without_udev(self):
        from disktest.filesystem import Layout
        import tempfile
        for logical in (512, 4096):
            plan = Layout(160 * 1048576, logical)
            with tempfile.TemporaryFile() as f:
                f.truncate(plan.size)
                for pos, block in plan.parts():
                    os.pwrite(f.fileno(), block, pos)
                self.assertIn(str(plan.part_id), device.gpt_guids(f.fileno(), logical, plan.size))
                os.pwrite(f.fileno(), bytes(logical), logical)
                self.assertIn(str(plan.part_id), device.gpt_guids(f.fileno(), logical, plan.size))

    def test_raw_writer_need_not_be_under_dev(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from disktest.model import Unsafe
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "123456789/fd").mkdir(parents=True)
            (root / "123456789/fdinfo").mkdir()
            path = root / "123456789/fd/9"
            path.touch()
            (root / "123456789/fdinfo/9").write_text("flags:\t0100002\n")
            real = Path.stat
            def stat(p, *a, **kw):
                if p == path:
                    return SimpleNamespace(st_mode=0o060600, st_rdev=os.makedev(8, 17))
                return real(p, *a, **kw)
            with patch.object(device,"PROC",root), patch.object(Path, "stat", stat), \
                    patch.object(device.os,"readlink",return_value="/tmp/special-block-node"):
                device.check_writers({(8,18)})
                with self.assertRaises(Unsafe):
                    device.check_writers({(8,17)})

    def test_unit_serial_is_not_a_scsi_designator_or_bridge_serial(self):
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as tmp:
            hw = Path(tmp)
            props = {"E:ID_SERIAL_SHORT": "5000c50012345678"}
            self.assertIsNone(device.unit_serial(hw, "scsi", props))
            props["E:ID_SCSI_SERIAL"] = "  STATION-72 "
            self.assertEqual(device.unit_serial(hw, "scsi", props), "STATION-72")
            self.assertIsNone(device.unit_serial(hw, "usb", props))
            (hw / "vpd_pg80").write_bytes(bytes([0, 128, 0, 10]) + b"STATION-70")
            self.assertEqual(device.unit_serial(hw, "scsi", props), "STATION-70")
            self.assertEqual(device.unit_serial(hw, "ata", props), "5000c50012345678")
            (hw / "vpd_pg80").write_bytes(bytes([0, 128, 0, 20]) + b"short")
            self.assertEqual(device.unit_serial(hw, "scsi", props), "STATION-72")


class Firmware(unittest.TestCase):
    def test_current_mbr_and_gpt_unknown_or_truncated_nodes(self):
        import struct
        import tempfile
        import uuid
        signature = bytes.fromhex("12345678") + bytes(12)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            current = root / "BootCurrent-test"
            current.write_bytes(bytes(4) + b"\x03\0")
            entry = root / "Boot0003-test"

            def path(kind, sig=signature):
                return struct.pack("<BBHIQQ16sBB", 4, 1, 42, 1, 2048, 100, sig, 1, kind)

            def write(node):
                entry.write_bytes(bytes(4) + struct.pack("<IH", 1, len(node)) + bytes(2) + node)

            write(path(2))
            self.assertEqual(device.active_boot_guids(root), {str(uuid.UUID(bytes_le=signature))})
            write(path(1))
            tokens = device.active_boot_guids(root)
            with tempfile.TemporaryFile() as disk:
                disk.truncate(4096)
                self.assertFalse(device.boot_matches(disk.fileno(), 512, 4096, tokens))
                os.pwrite(disk.fileno(), signature[:4], 440)
                self.assertTrue(device.boot_matches(disk.fileno(), 512, 4096, tokens))
            for node in (path(1)[:-3], path(0), path(2, bytes(16)), path(1, bytes(16)), b"x"):
                write(node)
                with self.assertRaises(ValueError):
                    device.active_boot_guids(root)
            write(b"\x7f\xff\x04\0")
            self.assertFalse(device.active_boot_guids(root))
            current.write_bytes(bytes(5))
            with self.assertRaises(ValueError):
                device.active_boot_guids(root)
