"""A01/A04–A08. Drive discovery from independent sysfs and per-task views."""
from dataclasses import replace
from unittest import TestCase

from .test_linux_view import ROOT
from .test_sas_wire import PAGES, SELECTED
from disktest.simulation.host_fixture import rig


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

    def test_unqualified_zone_models_and_incomplete_observations_are_not_numbered(self):
        # A06/F06. The profiled byte provider requires unrestricted addressing.
        for unit in (512, 4096):
            with rig(logical=unit) as (scan, picker, profile, root, disk, image, other):
                path = disk/"queue"/"zoned"
                for value in (b"none\n", b"host-managed\n", b"host-aware\n", b"other\n",
                              b"none", b"none\nnone\n", None, b"none\n"):
                    with self.subTest(unit=unit, value=value):
                        if value is None:
                            path.unlink()
                        else:
                            path.write_bytes(value)
                        inventory = scan()
                        if value == b"none\n":
                            self.assertEqual(len(inventory.rows), 1)
                        else:
                            self.assertFalse(inventory.rows)
                            self.assertIn("/dev/sda", dict(inventory.excluded))
                self.assertFalse(any(image.read_bytes()))

    def test_scope_activity_uncertain_identity_and_unsupported_geometry_never_numbered(self):
        for error in ("swap", "mounted", "raw", "alias", "serial", "size", "exotic", "readonly", "unknown"):
            with self.subTest(error=error), rig() as (scan, picker, profile, root, disk, image, other):
                if error == "swap":
                    from unittest.mock import patch
                    with (root/"proc"/"swaps").open("a") as output:
                        output.write("/dev/sda partition 4 0 -2\n")
                    with patch("disktest.linux_view.swap_device", return_value=(8,0)):
                        self.assertFalse(scan().rows)
                    continue
                if error == "mounted":
                    (other/"mountinfo").write_text(ROOT+"67 31 8:0 / /sibling rw - ext4 /dev/sda rw\n")
                elif error == "raw":
                    from unittest.mock import patch
                    (other/"fd"/"4").touch()
                    with patch("disktest.linux_owner._raw_device", return_value=("char",(244,3))):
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
        from disktest import discovery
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
        from disktest import linux_view, topology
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

    def test_other_orders_starting_mid_scan_get_reinspected_before_numbering(self):
        from unittest.mock import patch
        from disktest import discovery
        from disktest.simulation.host_fixture import task
        visible = discovery._visible
        for mounted in (False, True):
            with self.subTest(mounted=mounted), rig() as (scan, picker, profile, root, *_):
                def appearing(*args, **kwargs):
                    state = visible(*args, **kwargs)
                    if not (root/"proc"/"102").exists():
                        peer = task(root/"proc",102,root/"ns")
                        if mounted:
                            (peer/"mountinfo").write_text(ROOT+"65 31 8:0 / /foreign rw - ext4 /dev/sda rw\n")
                    return state
                with patch.object(discovery, "_visible", side_effect=appearing) as query:
                    result = scan()
                self.assertEqual(len(result.rows), int(not mounted))
                self.assertGreaterEqual(query.call_count,4)

    def test_retired_task_in_a_partial_scan_never_exempts_a_live_peer(self):
        from unittest.mock import patch
        from disktest import linux_view
        from disktest.simulation.host_fixture import task
        read = linux_view._read
        with rig() as (scan, picker, profile, root, *rest):
            peer = task(root/"proc",102,root/"ns")
            def retire(path, *args):
                if path == peer/"mountinfo":
                    (root/"proc"/"102").rename(root/"done")
                return read(path,*args)
            with patch.object(linux_view,"_read",side_effect=retire):
                snapshot = scan()
            self.assertEqual(len(snapshot.rows),1)
            (rest[-1]/"mountinfo").unlink()
            with self.assertRaises(OSError):
                scan()
            with self.assertRaises(PermissionError):
                picker.select(snapshot,1)

    def test_empty_thread_list_cannot_reuse_picker_or_skip_an_arriving_mount(self):
        import os
        from unittest.mock import patch
        from disktest.simulation.host_fixture import task
        for outcome in ("gone", "live", "mounted"):
            with self.subTest(outcome=outcome), rig() as (scan, picker, profile, root, *_):
                initial = scan()
                proc = root/"proc"
                peer = task(proc, 312, root/"ns")
                listing = os.listdir
                def disappear(path):
                    if path == peer.parent:
                        if outcome != "live":
                            (proc/"312").rename(root/"old")
                            if outcome == "mounted":
                                late = task(proc, 313, root/"ns")
                                (late/"mountinfo").write_text(ROOT+"65 31 8:0 / /late rw - ext4 /dev/sda rw\n")
                        return []
                    return listing(path)
                with patch.object(os, "listdir", side_effect=disappear):
                    if outcome == "live":
                        with self.assertRaises(PermissionError):
                            scan()
                    else:
                        self.assertEqual(len(scan().rows), int(outcome == "gone"))
                with self.assertRaises(PermissionError):
                    picker.select(initial, 1)

    def test_unsettled_population_has_no_stale_picker_after_the_deadline(self):
        from unittest.mock import patch
        from disktest import discovery
        from disktest.simulation.host_fixture import task
        visible = discovery._visible
        with rig() as (scan, picker, profile, root, *_):
            snapshot = scan()
            def changing(*args, **kwargs):
                state = visible(*args, **kwargs)
                task(root/"proc",200+len(state[1]),root/"ns")
                return state
            with patch.object(discovery,"_visible",side_effect=changing), \
                    patch.object(discovery,"monotonic",side_effect=[0,discovery.TASK_SETTLE_SECONDS]), \
                    self.assertRaisesRegex(PermissionError,"consistent task"):
                scan()
            with self.assertRaises(PermissionError):
                picker.select(snapshot,1)
