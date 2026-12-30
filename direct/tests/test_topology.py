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
