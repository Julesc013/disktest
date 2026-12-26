"""A04–A06/A11/A28. Synthetic sysfs and proc trees, no device opens."""
from dataclasses import replace
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from disktest.binding import guard
from disktest.picker import Picker
from disktest.simulation.host_fixture import SWAPS, ROOT, TARGET, DRIVE, node, depend, host


class Host(TestCase):
    def test_small_mount_and_swap_tables_do_not_request_the_full_safety_limit(self):
        from disktest.linux_view import _read

        class Observed(BytesIO):
            def read(self, size=-1):
                requests.append(size)
                return super().read(size)

        with TemporaryDirectory() as folder:
            path = Path(folder, "observation")
            for body, limit in ((ROOT, 8 << 20), (SWAPS, 1 << 20)):
                with self.subTest(limit=limit):
                    requests = []
                    with patch.object(Path, "open", return_value=Observed(body.encode())):
                        self.assertEqual(_read(path, limit), body)
                    self.assertTrue(requests)
                    self.assertTrue(all(0 < n <= 65536 for n in requests), requests)
            # A multibyte path can cross a buffer boundary. Count bytes,
            # then decode only after the entire observation has arrived.
            body = "a" * 16383 + "π\n"
            raw = body.encode()
            path.write_bytes(raw)
            self.assertEqual(_read(path, len(raw)), body)
            with self.assertRaises(ValueError):
                _read(path, len(raw) - 1)

    def test_an_early_line_break_cannot_hide_a_later_mount_or_invalid_tail(self):
        from disktest.linux_view import _read, _uses

        class Fragmented(BytesIO):
            def read(self, size=-1):
                # The first short fragment is a complete, plausible table.
                return super().read(min(size, len(ROOT.encode())))

        class Table:
            def open(self, mode, buffering=-1):
                return Fragmented(raw)

        with TemporaryDirectory() as folder:
            swaps = Path(folder, "swaps")
            swaps.write_text(SWAPS)
            mounted = "65 31 8:1 / /foreign rw - ext4 /dev/sda1 rw\n"
            raw = (ROOT + mounted).encode()
            self.assertEqual(_read(Table(), len(raw)), raw.decode())
            seen = _uses((Table(),), swaps, (253, 0), {(253, 0), (8, 1)})
            self.assertIn(((8, 1), "mount"), {(u.device, u.kind) for u in seen})
            with self.assertRaises(ValueError):
                _read(Table(), len(raw) - 1)
            for suffix in (b"broken", b"extra\0\n", b"extra\xff\n"):
                raw = ROOT.encode() + suffix
                with self.subTest(suffix=suffix), self.assertRaises(ValueError):
                    _read(Table(), 8 << 20)
            with patch.object(Fragmented, "read", side_effect=[ROOT.encode(), None]), \
                    self.assertRaises(BlockingIOError):
                _read(Table(), 8 << 20)

    def test_unrelated_initramfs_root_does_not_hide_a_mounted_partition_or_back_evidence(self):
        # The guest supplies an anonymous initramfs and a separate state volume.
        from disktest.linux_view import _uses
        ram = "20 1 0:2 / / rw - rootfs rootfs rw\n"
        state = "31 20 8:16 / /var/lib/disktest rw - ext4 /dev/sdb rw\n"
        active = "40 20 8:1 / /media rw - ext4 /dev/sda1 rw\n"
        with TemporaryDirectory() as folder:
            mounts = Path(folder,"mountinfo")
            swaps = Path(folder,"swaps")
            swaps.write_text(SWAPS)
            def view(first,records=(8,16)):
                mounts.write_text(first+state+active)
                return {(u.device,u.kind) for u in _uses((mounts,),swaps,records,{(8,16),(8,1)})}
            for first in (ram.replace("0:2","8:1"),ram.replace("rootfs","unknown")):
                with self.assertRaises(PermissionError):
                    view(first)
            with self.assertRaises(PermissionError):
                view(ram,records=(0,2))
            self.assertEqual(view(ram),{((8,16),"records"),((8,16),"mount"),((8,1),"mount")})

    def test_each_task_is_read_even_when_adjacent_mount_tables_are_identical(self):
        from disktest import linux_view

        with host() as (observe, root, *_):
            paths = tuple(root/("view%d" % i) for i in range(65))
            for path in paths:
                path.write_text(ROOT)
            view = replace(observe, mountinfo=paths)
            with patch.object(linux_view, "_read", wraps=linux_view._read) as reads, \
                    patch.object(linux_view, "mounted_objects", wraps=linux_view.mounted_objects) as parse:
                snapshot = view()
                self.assertTrue(Picker().refresh(snapshot.graph, (DRIVE,)).rows)
                self.assertEqual([c.args[0] for c in reads.call_args_list if c.args[0] in paths], list(paths)*2)
                # The two observations are independent. No parse survives a sweep.
                self.assertEqual(parse.call_count, 2)

    def test_one_different_task_table_is_never_hidden_by_matching_neighbours(self):
        with host() as (observe, root, *_):
            paths = tuple(root/("view%d" % i) for i in range(5))
            view = replace(observe, mountinfo=paths)
            for path in paths:
                path.write_text(ROOT)
            for changed in (paths[0], paths[2], paths[-1]):
                with self.subTest(changed=changed.name):
                    changed.write_text(ROOT+"41 31 8:1 / /media rw - ext4 /dev/alias rw\n")
                    self.assertFalse(Picker().refresh(view().graph, (DRIVE,)).rows)
                    changed.write_text(ROOT+"41 31 8:1 / /media rw - ext4 /dev/alias rw")
                    with self.assertRaises(ValueError):
                        view()
                    changed.write_text(ROOT)
                    self.assertTrue(Picker().refresh(view().graph, (DRIVE,)).rows)

    def test_layered_evidence_and_approved_partition_match_picker_and_guard(self):
        with host() as (observe, root, disk, child, dm, inspect, backing):
            observed = observe()
            self.assertEqual(observed.backing, ((8, 16),))
            picker = Picker()
            listing = picker.refresh(observed.graph, (DRIVE,))
            self.assertEqual(len(listing.rows), 1)
            self.assertEqual(listing.rows[0].scope.dependants, ((8, 1),))
            with guard(root, observe) as lease:
                lease.check(TARGET)
                (root/"extra").write_text(ROOT+"41 31 8:1 / /media rw - ext4 /dev/alias rw\n")
                with self.assertRaises(PermissionError):
                    lease.check(TARGET)
                self.assertFalse(picker.refresh(observe().graph, (DRIVE,)).rows)

    def test_mount_swap_holder_and_evidence_exclude_the_same_physical_target(self):
        for kind in ("swap", "file", "holder", "records", "same-id", "alias"):
            with self.subTest(kind=kind), host() as (observe, root, disk, part, dm, opened, backing):
                with patch("disktest.linux_view.swap_device", return_value=(8, 1)):
                    if kind in ("swap", "file"):
                        typ = "partition" if kind == "swap" else "file"
                        (root/"swaps").write_text(SWAPS + "/tmp/alias "+typ+" 8 0 -2\n")
                    elif kind == "holder":
                        depend(dm, part)
                    elif kind == "records":
                        backing.return_value = (8, 1)
                    elif kind == "same-id":
                        node(root, "sdc", "8:32", TARGET.identity, 90)
                    else:
                        opened.return_value = replace(opened.return_value, device=(8, 16))
                    with self.assertRaises(PermissionError), guard(root, observe):
                        self.fail("protected route acquired")

    def test_unexplained_mutations_leave_no_live_lease(self):
        for change in ("identity", "instance", "open-sequence", "capacity", "logical", "readonly",
                       "partition", "swap-row", "orphan", "link", "namespace", "unstable-fd"):
            with self.subTest(change=change), host() as (observe, root, disk, part, dm, opened, backing):
                with guard(root, observe) as lease:
                    before = opened.return_value
                    if change == "identity":
                        (disk/"wwid").write_text("naa.8877665544332211\n")
                    elif change == "instance":
                        (disk/"diskseq").write_text("43\n")
                    elif change in ("open-sequence", "capacity", "logical", "readonly"):
                        key, val = {"open-sequence":("sequence", 43), "capacity":("size", 32768),
                                    "logical":("logical", 4096), "readonly":("readonly", True)}[change]
                        opened.return_value = replace(before, **{key: val})
                    elif change == "partition":
                        (part/"start").write_text("9\n")
                    elif change == "swap-row":
                        (root/"swaps").write_text(SWAPS + "partial row")
                    elif change == "orphan":
                        (root/"dev"/"block"/"8:17").unlink()
                    elif change == "link":
                        (dm/"slaves"/"sdb1").unlink()
                    elif change == "namespace":
                        (root/"extra").unlink()
                    else:
                        opened.side_effect = [before, replace(before, sequence=43)]
                    with self.assertRaises((OSError, ValueError)):
                        lease.check(TARGET)

    def test_actual_descriptor_reader_refuses_a_regular_file(self):
        from disktest.linux_view import opened_disk
        with TemporaryDirectory() as d:
            path = Path(d, "fixture")
            with path.open("wb") as ordinary:
                with self.assertRaises(PermissionError):
                    opened_disk(ordinary.fileno(), path)

    def test_a_complete_scan_is_never_the_execution_authority(self):
        with host() as (observe, root, disk, child, dm, inspect, backing):
            with guard(root, observe) as lease:
                lease.check(TARGET)
                with self.assertRaises(PermissionError):
                    lease.bind(object())

    def test_use_and_dependency_changes_during_collection_withdraw_the_result(self):
        for kind in ("mount", "holder", "wwid", "stable"):
            with self.subTest(kind=kind), host() as (observe, root, disk, part, dm, inspect, backing):
                def race(fd):
                    if backing.call_count == 2:
                        if kind == "mount":
                            (root/"extra").write_text(ROOT+"42 31 8:1 / /mnt rw - xfs /dev/old rw\n")
                        elif kind == "holder":
                            depend(dm, part)
                        elif kind == "wwid":
                            (disk/"wwid").write_text("naa.1122334455667788\n")
                    return 253, 0
                backing.side_effect = race
                if kind == "stable":
                    self.assertEqual(observe().target, TARGET)
                else:
                    with self.assertRaises(PermissionError):
                        observe()

    def test_unknown_or_ambiguous_backing_is_excluded(self):
        for change in ("overlay", "multi-device", "partition-past-disk", "overlap", "bad-swap-escape"):
            with self.subTest(change=change), host() as (observe, root, disk, part, dm, inspect, backing):
                if change in ("overlay", "multi-device"):
                    source = "overlay" if change == "overlay" else "btrfs"
                    (root/"mountinfo").write_text(ROOT.replace("ext4", source))
                elif change == "partition-past-disk":
                    (part/"start").write_text("31\n")
                elif change == "overlap":
                    other = node(root, "sda2", "8:2", None, None, disk)
                    (other/"partition").write_text("2\n")
                else:
                    (root/"swaps").write_text(SWAPS + "/file\\111 file 8 0 -5\n")
                with self.assertRaises((OSError, ValueError)), guard(root, observe):
                    self.fail("insufficient physical evidence")

    def test_evidence_chain_retains_intermediate_devices_and_ignores_unrelated_change(self):
        for change in ("mapper", "partition", "mount", "unrelated"):
            with self.subTest(change=change), host() as (observe, root, disk, part, dm, opened, backing):
                with guard(root, observe) as lease:
                    if change == "mapper":
                        (dm/"diskseq").write_text("99\n")
                    elif change == "partition":
                        (root/"devices"/"sdb"/"sdb1"/"start").write_text("9\n")
                    elif change == "mount":
                        backing.return_value = (8, 17)
                        (root/"extra").write_text(ROOT+"39 31 8:17 / /records rw - ext4 /dev/alias rw\n")
                    else:
                        node(root, "sdc", "8:32", "naa.0022334455667788", 70)
                        lease.check(TARGET)
                        continue
                    with self.assertRaises(PermissionError):
                        lease.check(TARGET)

    def test_missing_kernel_partition_link_is_not_an_empty_drive(self):
        with host() as (observe, root, disk, part, dm, opened, backing):
            (root/"dev"/"block"/"8:1").unlink()
            with self.assertRaises(PermissionError), guard(root, observe):
                self.fail("unlisted partition was ignored")
