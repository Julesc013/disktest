"""A05/A06/A09/A24/A27. Numbers apply to one view. Preferences carry no authority."""
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from .bench import HDD
from disktest.topology import Block, Topology, Use


class IntakeViews(TestCase):
    def test_all_sas_controllers_before_other_disks_and_usb_bridges_last(self):
        from disktest.picker import Drive, Picker
        links = [("SATA","USB"),("NVMe","PCIe"),("PATA","IDE"),("SAS","SAS"),
                 ("SATA","mpt3sas")]+[("SATA","SAS")]*8+[("SATA","AHCI")]
        blocks, drives = [], []
        for number,(transport,controller) in enumerate(links):
            unit = replace(HDD,identity="unit-%02d"%number,instance=number+1)
            key = (8,number*16)
            blocks.append(Block(key,unit.instance,unit.identity,True))
            drives.append(Drive(unit,key,"/dev/mock%d"%number,transport,controller,
                                "fixture","serial-%d"%number,"lun-1"))
        graph = Topology(tuple(blocks),(),(),True)
        for devices in (drives,list(reversed(drives))):
            result = Picker().refresh(graph,devices)
            self.assertEqual([r.drive for r in result.rows[10:]],[drives[-1],*drives[2::-1]])
            self.assertEqual({r.drive for r in result.rows[:10]},set(drives[3:13]))

    def test_group_aliases_exclude_busy_and_expire_numbers(self):
        from disktest.picker import Drive, Picker
        blocks, drives = [], []
        for number in range(16):
            key = (8, number*16)
            disk = replace(HDD, identity="unit-%02d" % number, instance=number+1)
            blocks.append(Block(key, disk.instance, disk.identity, True))
            protocol = ("SATA", "USB", "SAS", "SATA")[number % 4]
            controller = "SAS" if number % 4 in (2, 3) else "AHCI"
            drives.append(Drive(disk, key, "/dev/mock%d" % number, protocol, controller,
                                "fixture", "serial-%d" % number, "lun-1"))
        uses = (Use(blocks[0].device, "mount"), Use(blocks[1].device, "swap"),
                Use(blocks[2].device, "records"))
        graph = Topology(tuple(blocks), (), uses, True)
        drives.append(replace(drives[6], path="/dev/by-id/six"))
        picker = Picker()
        first = picker.refresh(graph, tuple(reversed(drives)))
        self.assertEqual(len(first.rows), 13)
        self.assertEqual([r.drive.controller for r in first.rows[:7]],["SAS"]*7)
        self.assertEqual([r.drive.transport for r in first.rows[7:]],["SATA"]*3+["USB"]*3)
        self.assertEqual(first.rows[1].drive.target, drives[6].target)
        self.assertEqual(first.rows[1].paths, ("/dev/by-id/six", "/dev/mock6"))
        self.assertEqual(picker.select(first, 2), picker.select(first, "/dev/mock6"))
        for value in (0, -1, True, 14, "/dev/mock0", "/dev/mock1", "/dev/mock2"):
            with self.assertRaises(PermissionError):
                picker.select(first, value)
        self.assertEqual(len(first.excluded), 3)
        busy = replace(graph, uses=uses+(Use(blocks[6].device, "mount"),))
        newer = picker.refresh(busy, tuple(drives))
        with self.assertRaises(PermissionError):
            picker.select(first, 2)
        with self.assertRaises(PermissionError):
            picker.select(newer, "/dev/by-id/six")
        self.assertNotEqual(picker.select(newer, 2).drive.target, drives[6].target)
        with self.assertRaises(ValueError):
            picker.refresh(graph, tuple(drives)+(replace(drives[7], path="/dev/mock6"),))
        with self.assertRaises(PermissionError):
            picker.select(newer, 1)

    def test_preferences_are_conditional_atomic_and_never_approval(self):
        from disktest.preferences import load, save
        with TemporaryDirectory() as root:
            initial = load(root)
            self.assertEqual((initial.version, initial.display, initial.recording), (0, "normal", "none"))
            current = save(root, initial, recording="verbose", prefix="", long_step="verify")
            self.assertEqual(load(root), current)
            self.assertEqual(current.version, 1)
            with self.assertRaisesRegex(ValueError, "changed"):
                save(root, initial, display="concise")
            for key in ("target", "approval", "remaining", "pid", "version", "allow_writes"):
                with self.assertRaises(ValueError):
                    save(root, current, **{key: True})
            for changed in (dict(display="unknown"), dict(prefix="bad\nline"), dict(long_step="erase"),
                            dict(recording=True)):
                with self.assertRaises(ValueError):
                    save(root, current, **changed)
            with patch("os.replace", side_effect=OSError("interrupted")), self.assertRaises(OSError):
                save(root, current, recording="normal")
            self.assertEqual(load(root), current)
            self.assertEqual(len(list(Path(root).iterdir())), 2)

    def test_preferences_refuse_links_duplicate_fields_and_future_schema(self):
        from disktest.preferences import load, save
        with TemporaryDirectory() as root:
            save(root, load(root), display="concise")
            path, = list(Path(root).glob("*.json"))
            old = path.read_text()
            for bad in ('{"version":9,'+old[1:], '{"schema":2}', old[:-2]+',"approved":true}'):
                path.write_text(bad)
                with self.assertRaises(ValueError):
                    load(root)
            path.unlink()
            other = Path(root, "outside")
            other.write_text(old)
            path.symlink_to(other)
            with self.assertRaises(OSError):
                load(root)
            self.assertEqual(other.read_text(), old)
