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
            protected = name in data["hidden_inspection_only"] + data["never_display"]
            rows.append(picker.row(disk, restriction=use if protected else "", place=("Slot", slot)))
        ordered = picker.arrange(reversed(rows))
        normal = [r for r in ordered if not r.hidden]
        self.assertEqual([r.name for r in normal], data["ordinary_order"])
        self.assertEqual([r.number for r in normal], list(range(1, 12)))
        self.assertEqual(len(ordered), 19)
        self.assertEqual([r.number for r in ordered[:11]], [r.number for r in normal])
        self.assertCountEqual([r.name for r in ordered if not r.number],
                              data["hidden_inspection_only"] + data["never_display"])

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
