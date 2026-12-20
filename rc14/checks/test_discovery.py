"""A01/A04–A08. Drive discovery from independent sysfs and per-task views."""
from contextlib import contextmanager
from dataclasses import replace
import os
from unittest import TestCase

from .test_linux_owner import station
from .test_linux_view import ROOT
from .test_sas_wire import PAGES, SELECTED
from ..picker import Picker


@contextmanager
def rig(*, logical=512, blocks=128):
    from .. import discovery
    with station() as (_, root, first, second, disk, opened, image):
        (root/"dev"/"block"/"8:1").unlink()
        child = disk/"sda1"
        for path in child.iterdir():
            path.rmdir() if path.is_dir() else path.unlink()
        child.rmdir()
        (disk/"queue").mkdir()
        (root/"class"/"scsi_host"/"host0").mkdir(parents=True)
        (root/"class"/"scsi_host"/"host0"/"proc_name").write_text("mpt3sas\n")
        for field, text in (("type", 0), ("model", SELECTED.model), ("rev", "E007"),
                            ("vendor","HPE"), ("state","running"), ("wwid", SELECTED.target.identity)):
            (disk/"device"/field).write_text(str(text)+"\n")
        for page, data in zip(("vpd_pg80","vpd_pg83"), PAGES[1:3]):
            (disk/"device"/page).write_bytes(data)
        for field, text in (("wwid",SELECTED.target.identity), ("size",blocks*logical//512),
                            ("queue/logical_block_size",logical), ("queue/physical_block_size",logical),
                            ("queue/rotational",1), ("ro",0), ("removable",0)):
            (disk/field).write_text(str(text)+"\n")
        opened.return_value = replace(opened.return_value, size=blocks*logical, logical=logical)
        image.write_bytes(bytes(blocks*logical))
        # Substitute the block ioctls, but preserve the real name/open-fd
        # relationship which the host observer checks before the ioctl.
        def opened_file(fd, path):
            if path != "/dev/sda" or not os.path.samestat(os.fstat(fd), image.stat()):
                raise PermissionError("selected path differs from opened image")
            return opened.return_value
        opened.side_effect = opened_file
        profile = discovery.Profile("test-policy", "HPE", SELECTED.model, "E007", "mpt3sas", logical,
                                    logical, blocks, ("write","read","verify","auto"))
        picker = Picker()
        def scan(profiles=(profile,)):
            return discovery.scan(picker, root/"records", profiles, proc=root/"proc", sysfs=root)
        yield scan, picker, profile, root, disk, image, second


class Discovery(TestCase):
    def test_only_calibrated_sas_appears_and_the_snapshot_cannot_retarget(self):
        for unit in (512,4096):
            with rig(logical=unit) as (scan, picker, profile, root, disk, image, other):
                self.assertEqual(scan(()).rows, ())
                snapshot = scan()
                row, = snapshot.rows
                self.assertEqual(picker.select(snapshot, "/dev/sda"), picker.select(snapshot, 1))
                d = row.drive
                self.assertEqual((d.target.logical,d.target.blocks,d.target.instance), (unit,128,42))
                self.assertEqual((d.controller,d.serial,d.namespace), ("mpt3sas",SELECTED.serial,"lun-3"))
                self.assertFalse(scan((replace(profile, revision="E008"),)).rows)
                with self.assertRaises(PermissionError):
                    picker.select(snapshot,1)
                self.assertFalse(scan((profile,profile)).rows)
                self.assertFalse(scan((replace(profile, physical=unit*2),)).rows)
                self.assertFalse(scan((replace(profile, driver="other"),)).rows)

    def test_scope_activity_uncertain_identity_and_unsupported_geometry_never_numbered(self):
        for error in ("swap", "mounted", "raw", "alias", "serial", "size", "exotic", "readonly", "unknown"):
            with self.subTest(error=error), rig() as (scan, picker, profile, root, disk, image, other):
                if error == "swap":
                    from unittest.mock import patch
                    with (root/"proc"/"swaps").open("a") as output:
                        output.write("/dev/sda partition 4 0 -2\n")
                    with patch("rc14.linux_view.swap_device", return_value=(8,0)):
                        self.assertFalse(scan().rows)
                    continue
                if error == "mounted":
                    (other/"mountinfo").write_text(ROOT+"67 31 8:0 / /sibling rw - ext4 /dev/sda rw\n")
                elif error == "raw":
                    from unittest.mock import patch
                    (other/"fd"/"4").touch()
                    with patch("rc14.linux_owner._raw_device", return_value=("char",(244,3))):
                        self.assertFalse(scan().rows)
                    continue
                elif error in ("alias","unknown"):
                    extra = root/"class"/"scsi_device"/"1:0:1:3"/"device"
                    extra.mkdir(parents=True)
                    (extra/"type").write_text("0\n")
                    if error == "alias":
                        (extra/"wwid").write_text(SELECTED.target.identity.upper()+"\n")
                elif error == "serial":
                    (disk/"device"/"vpd_pg80").write_bytes(PAGES[1][:-1])
                elif error == "size":
                    (disk/"size").write_text("127\n")
                elif error == "exotic":
                    (disk/"queue"/"logical_block_size").write_text("520\n")
                else:
                    (disk/"ro").write_text("1\n")
                result = scan()
                self.assertFalse(result.rows)
                self.assertIn("/dev/sda",dict(result.excluded))

    def test_unnumbered_route_appearing_during_scan_invalidates_the_selection(self):
        from unittest.mock import patch
        from .. import discovery
        endpoints = discovery._endpoints
        with rig() as (scan,picker,profile,root,*_):
            snapshot = scan()
            def change(*args):
                result = endpoints(*args)
                extra = root/"class"/"scsi_device"/"1:0:1:3"/"device"
                extra.mkdir(parents=True)
                (extra/"type").write_text("0\n")
                (extra/"wwid").write_text(SELECTED.target.identity.upper()+"\n")
                return result
            with patch.object(discovery,"_endpoints",change), self.assertRaises(PermissionError):
                scan()
            with self.assertRaises(PermissionError):
                picker.select(snapshot,1)
            self.assertFalse(scan().rows)

    def test_numbering_does_not_enumerate_all_peers_or_rebuild_the_graph_for_every_disk(self):
        from unittest.mock import patch
        from .measure_direct import _add
        from .. import linux_view, topology
        for width in (4, 16):
            with self.subTest(width=width), rig() as (scan,picker,profile,root,disk,*_):
                for i in range(1,width):
                    _add(root,disk,i)
                with patch.object(linux_view,"_scalar",wraps=linux_view._scalar) as scalar, \
                        patch.object(topology,"physical_key",wraps=topology.physical_key) as key:
                    self.assertEqual(len(scan().rows),width)
                peers = sum("scsi_device" in row.args[0].parts and row.args[1] == "type"
                            for row in scalar.call_args_list)
                self.assertEqual(peers,2*width)
                self.assertLessEqual(key.call_count,6*(width+3))
