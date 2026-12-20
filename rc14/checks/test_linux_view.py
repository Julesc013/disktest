"""A04–A06/A11/A28. Synthetic sysfs and proc trees, no device opens."""
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from .bench import HDD
from ..binding import guard
from ..picker import Drive, Picker

SWAPS = "Filename\tType\tSize\tUsed\tPriority\n"
ROOT = "31 20 253:0 / / rw - ext4 /dev/mapper/root rw\n32 31 0:9 / /proc rw - proc proc rw\n"
TARGET = replace(HDD, identity="naa.0011223344556677", instance=42)
DRIVE = Drive(TARGET, (8, 0), "/dev/fixture", "SAS", "HBA", "model", "serial", "lun-3")


def node(root, name, number, identity, sequence, parent=None):
    path = (parent or root/"devices")/name
    path.mkdir(parents=True)
    (path/"dev").write_text(number+"\n")
    (path/"holders").mkdir()
    if parent is None:
        (path/"slaves").mkdir()
        (path/"diskseq").write_text(str(sequence)+"\n")
        if identity:
            (path/"wwid").write_text(identity+"\n")
    else:
        (path/"partition").write_text("1\n")
        (path/"start").write_text("8\n")
        (path/"size").write_text("16\n")
    (root/"dev"/"block"/number).symlink_to(path)
    return path


def depend(layer, base):
    (base/"holders"/layer.name).symlink_to(layer)
    (layer/"slaves"/base.name).symlink_to(base)


@contextmanager
def host():
    from ..linux_view import LinuxView, Opened
    with TemporaryDirectory() as d:
        root = Path(d)
        (root/"dev"/"block").mkdir(parents=True)
        selected = node(root, "sda", "8:0", TARGET.identity, 42)
        part = node(root, "sda1", "8:1", None, None, selected)
        records = node(root, "sdb", "8:16", "naa.0011223344556678", 19)
        system = node(root, "sdb1", "8:17", None, None, records)
        dm = node(root, "dm-0", "253:0", None, 43)
        depend(dm, system)
        mnt, other = root/"mountinfo", root/"extra"
        mnt.write_text(ROOT)
        other.write_text(ROOT)
        swaps = root/"swaps"
        swaps.write_text(SWAPS)
        opened = Opened((8, 0), 42, 16384, 512, False)
        with patch("rc14.linux_view.opened_disk", return_value=opened) as inspect, \
                patch("rc14.linux_view.backing_device", return_value=(253, 0)) as backing:
            view = LinuxView(DRIVE, 67, 68, (mnt, other), sysfs=root, swaps=swaps)
            yield view, root, selected, part, dm, inspect, backing


class Host(TestCase):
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
                with patch("rc14.linux_view.swap_device", return_value=(8, 1)):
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
        from ..linux_view import opened_disk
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
