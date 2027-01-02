"""B15. Compare independent station observations and the ordinary command entry."""
from dataclasses import replace
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from disktest import device
from .bench import Bench
from .test_population import populate


class Selection(unittest.TestCase):
    def test_named_entry_never_reads_the_list(self):
        from disktest import picker
        with patch.object(picker, "snapshot", side_effect=AssertionError("direct path scanned")):
            for args in (["fictional"], ["--device", "fictional"], ["--inspect", "/dev/fictional"]):
                job = Bench().run(args)
                self.assertEqual(job.code, 0, job.text)

    def test_every_observed_device_and_hba_order(self):
        from disktest import picker
        data = json.loads(Path(__file__).with_name("fixtures").joinpath("menu.json").read_text())
        paths = {"sas-hba-1": "pci1/host1/port-1:2/end_device-1:2",
                 "sas-hba-2": "pci2/host2/port-2:2/end_device-2:2",
                 "scsi-hba": "pci3/host3/target3:0:0", "ata-local": "pci0/ata1/host1",
                 "pcie": "pci4/nvme/nvme0", "fc": "pci5/host5/rport-5:0-1",
                 "iscsi": "host6/session1", "mmc": "mmc_host/mmc0",
                 "usb": "usb3/3-4/host22", "unknown": "unresolved", "virtual": "virtual/block"}
        rows = []
        for number, (name, link, proto, slot, use) in enumerate(data["observed"]):
            bench = Bench()
            bench.image = Path("/dev", name)
            disk = replace(bench.resolve("fictional"), controller="/sys/devices/" + paths[link],
                           dev_id=(42, number), transport=proto, stable_id=None)
            protected = name in data["hidden_inspection_only"]
            rows.append(picker.row(disk, restriction=use if protected else "", place=("Slot", slot),
                                   mounts="/media/Data" if use == "mounted-data" else ""))
        ordered = picker.arrange(reversed(rows))
        normal = [r for r in ordered if not r.hidden]
        self.assertEqual([r.name for r in normal], data["ordinary_order"])
        self.assertEqual([r.number for r in normal if r.number], list(range(1, 9)))
        self.assertEqual(ordered[:len(normal)], normal)
        self.assertCountEqual([r.name for r in ordered if r.hidden and r.number], data["hidden_extra_set"])
        self.assertCountEqual([r.name for r in ordered if not r.number],
                              data["hidden_inspection_only"] + data["visible_inspection_only"])
        self.assertEqual([r.number for r in ordered if r.number], list(range(1, 12)))

    def test_snapshot_reads_shared_inputs_once_and_survives_unrelated_failure(self):
        from disktest import picker
        for count in (0, 1, 8, 11, 16, 48):
            with self.subTest(count=count), TemporaryDirectory() as tmp:
                root = Path(tmp)
                sysfs, proc = populate(root, count, False)
                bench = Bench()
                bench.image = Path("/dev/fictional")
                disk = bench.resolve("fictional")
                def resolve(name):
                    entry = root/"sys/class/block"/name
                    return replace(disk, path=Path("/dev", name), dev_id=device.read_id(entry),
                                   stable_id=None, controller="/sys/devices/pci/ata1")
                with (patch.object(device, "SYS", sysfs), patch.object(device, "PROC", proc),
                      patch.object(device, "resolve", side_effect=resolve),
                      patch.object(device, "active_boot_guids", return_value=set()) as boot,
                      patch.object(device, "active_swaps", wraps=device.active_swaps) as swaps,
                      patch.object(device, "check_writers", side_effect=AssertionError("process scan"))):
                    rows = picker.snapshot(root/"sys/class/block")
                self.assertEqual(len(rows), count)
                self.assertEqual(boot.call_count, 1)
                self.assertEqual(swaps.call_count, 1)
                if count:
                    self.assertEqual(rows[0].name, "fictional")
                    self.assertFalse(rows[0].hidden)
                if count > 1:
                    self.assertTrue(rows[-1].restriction)
                    self.assertIsNone(rows[-1].number)

    def test_selection_revalidates_before_health_and_never_substitutes(self):
        from disktest import picker
        for change in ({}, {"generation": 5}, {"serial": "other"}, {"capacity_bytes": 4}):
            job = Bench()
            def pick(log, inspect):
                disk = job.resolve("fictional")
                return picker.request(picker.row(replace(disk, **change)), inspect)
            with patch.object(picker, "choose", side_effect=pick):
                job.run([])
            if change:
                self.assertEqual(job.preparations, 0)
                self.assertEqual(job.phases, [])
                self.assertEqual(job.after, job.before)
                self.assertIn("changed", job.text)
            else:
                self.assertEqual(job.code, 0, job.text)
                self.assertEqual(job.preparations, 1)

    def test_anonymous_root_alias_and_all_active_btrfs_members_stay_under_h(self):
        from disktest import picker
        from types import SimpleNamespace
        import os
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            sysfs, proc = populate(root, 4, False)
            (proc/"self/mountinfo").write_text(
                "1 0 0:12 / / rw - btrfs /dev/mockroot rw\n"
                "2 1 42:3 / /media/data rw - ext4 /dev/peer3 rw\n")
            for name, minor in (("alias", 1), ("member", 2)):
                path = root/"sys/fs/btrfs/fixture/devices"/name
                path.mkdir(parents=True)
                (path/"dev").write_text(f"42:{minor}")
            original = os.stat
            def status(path, *args, **kwargs):
                if str(path) == "/dev/mockroot":
                    return SimpleNamespace(st_rdev=os.makedev(42, 1))
                if str(path) == "/dev/peer3":
                    raise FileNotFoundError
                return original(path, *args, **kwargs)
            bench = Bench()
            bench.image = Path("/dev/fictional")
            def resolve(name):
                return replace(bench.resolve("fictional"), path=Path("/dev", name),
                               dev_id=device.read_id(root/"sys/class/block"/name),
                               stable_id=None, controller="/pci/ata1")
            with (patch.object(device, "SYS", sysfs), patch.object(device, "PROC", proc),
                  patch.object(device, "resolve", side_effect=resolve), patch.object(os, "stat", status),
                  patch.object(device, "active_boot_guids", return_value=set())):
                items = picker.snapshot(root/"sys/class/block")
            self.assertTrue(all(r.hidden for r in items))
            self.assertEqual((items[0].name, items[0].number), ("peer3", 1))
            self.assertFalse(picker.request(items[0], False).inspect_only)
            self.assertEqual(items[0].mounts, "/media/data")
            for item in items[1:]:
                self.assertTrue(picker.request(item, False).inspect_only)

    def test_unreadable_child_is_not_absent_and_cannot_hide_live_backing(self):
        from disktest import picker, filesystem
        from disktest.model import OpenTarget
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            sysfs, proc = populate(root, 1, False)
            block = root/"sys/class/block"
            parent = block/"fictional"
            child = parent/"fictional1"
            child.mkdir()
            (sysfs/"42:2").symlink_to(child)
            for name, value in dict(partition="1", dev="42:2", start="2048", size="131072").items():
                (child/name).write_text(value)
            (proc/"self/mountinfo").write_text("1 0 42:2 / / rw - ext4 mockroot rw\n")
            bench = Bench()
            bench.image = Path("/dev/fictional")
            disk = replace(bench.resolve("fictional"), stable_id=None)
            target = OpenTarget(disk, -1, -1, (0, 1), frozenset([disk.dev_id]))
            with (patch.object(device, "SYS", sysfs), patch.object(device, "PROC", proc),
                  patch.object(device, "resolve", return_value=disk),
                  patch.object(device, "active_boot_guids", return_value=set())):
                self.assertTrue(device.inspect_use(disk).system_ids)
                self.assertEqual(filesystem.partition_identity(target)[1], (42, 2))
                self.assertEqual(picker.snapshot(block)[0].restriction, "System")
                for marker in (parent/"holders", parent/"slaves", child/"partition"):
                    with self.subTest(marker=marker):
                        marker.unlink(missing_ok=True)
                        marker.symlink_to(marker.name)
                        with self.assertRaises(OSError):
                            device.inspect_use(disk)
                        self.assertIsNone(picker.snapshot(block)[0].number)
                        if marker.parent == child:
                            with self.assertRaises(OSError):
                                filesystem.partition_identity(target)
                        marker.unlink()

    def test_device_link_loop_reports_an_input_error(self):
        from disktest.model import Unsafe
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/"loop"
            path.symlink_to(path.name)
            with self.assertRaises((OSError, Unsafe)):
                device.resolve(str(path))


class ControllerViews(unittest.TestCase):
    def setUp(self):
        job = Bench()
        job.image = Path("/dev/sda")
        self.disk = job.resolve("fictional")

    def test_repeated_controllers_and_protocols_are_independent(self):
        from disktest import picker
        def unit(name, bus, suffix, transport="scsi"):
            path = f"/sys/devices/pci0000:00/0000:0{bus}:00.0/host{bus}/{suffix}"
            return picker.row(replace(self.disk, path=Path("/dev", name),
                                      transport=transport, controller=path))
        rows = [unit("sdj", 2, "end_device-2:0", "sata"),
                unit("sdh", 1, "end_device-1:0"),
                unit("sdi", 1, "end_device-1:1", "pata"),
                unit("sdk", 7, "ata7", "ata")]
        for group, first, suffix in (("abcd", 3, "target3:0:0"), ("efgm", 5, "rport-5:0-1")):
            rows.extend(unit("sd" + name, first+i%2, suffix) for i, name in enumerate(group))
        ordered = picker.arrange(reversed(rows))
        self.assertEqual([r.name for r in ordered], ["sd"+c for c in "hijacbdegfmk"])
        self.assertEqual([r.link for r in ordered[:3]], ["SCSI", "PATA", "SATA"])
        self.assertTrue(all(picker.request(r, False).inspect_only for r in ordered[7:11]))
        self.assertEqual(ordered[-1].number, 8)

    def test_optional_host_evidence_and_repeated_bay_zero(self):
        from disktest import picker
        with TemporaryDirectory() as tmp, patch.object(device, "SYS", Path(tmp)/"dev/block"):
            root = Path(tmp)
            (root/"class/fc_host/host3").mkdir(parents=True)
            path = root/"0000:02:00.0/host3/target3:0:1"
            disk = replace(self.disk, controller=str(path), transport="scsi")
            remote = picker.arrange([picker.row(disk)])[0]
            self.assertEqual((remote.adapter, remote.link, remote.number), ("FC", "SCSI", None))
            self.assertFalse(remote.hidden)
            self.assertTrue(picker.request(remote, False).inspect_only)
            rows = []
            for name, bus in (("sda", 1), ("sdb", 1), ("sdc", 2)):
                path = root/f"0000:0{bus}:00.0/host1/end_device-1:1"
                disk = replace(self.disk, controller=str(path), path=Path("/dev", name))
                rows.append(picker.row(disk, place=("Bay", 0)))
            result = picker.arrange(rows)
            self.assertEqual([r.place[1] for r in result], [None, None, 0])

    def test_link_and_current_rate_are_observations(self):
        from disktest import picker
        with TemporaryDirectory() as tmp:
            port = Path(tmp)/"0000:01:00.0/host1/port-1:0"
            phy = port/"phy-1:0/sas_phy/phy-1:0"
            end = port/"end_device-1:0"
            attrs = end/"sas_device"/end.name
            for d in phy, attrs:
                d.mkdir(parents=True)
            (attrs/"target_port_protocols").write_text("stp, sata")
            (phy/"negotiated_linkrate").write_text("6.0 Gbit")
            (phy/"maximum_linkrate").write_text("12.0 Gbit")
            disk = replace(self.disk, controller=str(end/"target1:0:0"), transport="scsi")
            row = picker.row(disk)
            self.assertEqual((row.adapter, row.link, row.rate), ("SAS", "SATA", "6 Gb/s"))
            (phy/"negotiated_linkrate").unlink()
            (attrs/"target_port_protocols").write_text("ssp")
            row = picker.row(disk)
            self.assertEqual((row.link, row.rate), ("SCSI", "—"))

    def test_nvme_uses_endpoint_evidence_and_does_not_guess_connector(self):
        from disktest import picker
        with TemporaryDirectory() as tmp:
            parent = Path(tmp)/"0000:00:01.0"
            units = []
            for bus, name, slot in (("04", "nvme0n1", "2"), ("03", "nvme1n1", "")):
                pci = parent/f"0000:{bus}:00.0"
                pci.mkdir(parents=True)
                (pci/"current_link_speed").write_text("16.0 GT/s PCIe")
                (pci/"current_link_width").write_text("4")
                disk = replace(self.disk, path=Path("/dev", name), transport="nvme",
                               controller=str(pci/"nvme"/name))
                units.append(picker.row(disk, slots={pci.name.split(".")[0]: slot}))
            result = picker.arrange(units)
            self.assertEqual([r.port for r in result], ["", "PCI 2"])
            self.assertTrue(all(r.rate == "16.0 GT/s x4" and r.link == "NVMe" for r in result))

    def test_no_media_has_no_test_number_or_invented_physical_media(self):
        from disktest import picker
        from types import SimpleNamespace
        disk = replace(self.disk, controller="/sys/devices/virtual/block/loop0",
                       medium="SSD", capacity_bytes=0)
        item, = picker.arrange([picker.row(disk)])
        self.assertTrue(item.hidden)
        self.assertIsNone(item.number)
        line = picker.frame(SimpleNamespace(width=119, height=24), [item], 0, 0, "", "")[2][0]
        self.assertIn("No media", line)
        self.assertNotIn("SSD", line)

    def test_fc_host_marker_read_error_cannot_become_direct_scsi(self):
        with TemporaryDirectory() as tmp, patch.object(device, "SYS", Path(tmp)/"dev/block"):
            path = Path(tmp)/"0000:02:00.0/host3/target3:0:1"
            disk = replace(self.disk, controller=str(path), transport="scsi")
            fc = Path(tmp)/"class/fc_host/host3"
            fc.parent.mkdir(parents=True)
            self.assertEqual(device.attachment(disk), "SCSI")
            fc.symlink_to(fc.name)
            with self.assertRaises(OSError):
                device.attachment(disk)
            fc.unlink()
            fc.symlink_to("retired-host")
            with self.assertRaises(OSError):
                device.attachment(disk)
            fc.unlink()
            fc.mkdir()
            self.assertEqual(device.attachment(disk), "FC")
