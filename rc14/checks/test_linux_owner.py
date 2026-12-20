"""A04–A06/A23/A28. Private trees and files. No real device is passed to open."""
from dataclasses import replace
import errno
import os
import stat
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from .test_linux_view import ROOT
from .host_fixture import task, station


class ReadCustody(TestCase):
    def test_open_flags_and_non_block_refusal(self):
        from ..linux_owner import _open_selected
        from .test_linux_view import DRIVE
        with self.assertRaises(PermissionError):
            _open_selected(replace(DRIVE, path="/tmp/any"))
        with patch("os.lstat", return_value=SimpleNamespace(st_mode=stat.S_IFBLK, st_rdev=os.makedev(8, 0))), \
                patch("os.open", side_effect=OSError(errno.EBUSY, "claimed")) as call:
            with self.assertRaises(OSError):
                _open_selected(replace(DRIVE, path="/dev/sda"))
            flags = call.call_args[0][1]
            self.assertEqual(flags & os.O_ACCMODE, os.O_RDONLY)
            for flag in (os.O_EXCL, os.O_NOFOLLOW, os.O_CLOEXEC):
                self.assertTrue(flags & flag)
            self.assertFalse(flags & (os.O_TRUNC | os.O_CREAT))

    def test_second_owner_is_excluded_and_reacquisition_needs_new_custody(self):
        with station() as (acquire, root, first, second, disk, opened, image):
            with acquire() as lease:
                lease.check()
                with self.assertRaises(BlockingIOError), acquire():
                    self.fail("duplicate owner")
                with self.assertRaises(PermissionError):
                    lease.binding.bind(object())
                before = lease.disk_fd
            with self.assertRaises(OSError):
                os.fstat(before)
            with self.assertRaises(PermissionError):
                lease.check()
            with acquire() as later:
                later.check()
                self.assertIsNot(later, lease)

    def test_peer_namespaces_and_raw_aliases_are_rechecked_even_on_other_threads(self):
        from .. import linux_owner
        for kind in ("mount", "new-namespace", "hidden", "whole", "child", "sg", "bsg", "thread"):
            with self.subTest(kind=kind), station() as (acquire, root, first, second, disk, opened, image):
                with acquire() as lease:
                    if kind == "mount":
                        (second/"mountinfo").write_text(ROOT+"65 31 8:1 / /foreign rw - ext4 /dev/sda1 rw\n")
                    elif kind == "new-namespace":
                        (second/"ns"/"mnt").unlink()
                        (second/"ns"/"mnt").touch()
                    elif kind == "hidden":
                        (second/"mountinfo").unlink()
                    else:
                        if kind == "thread":
                            second = second.parent/"102"
                            (second/"fd").mkdir(parents=True)
                            (second/"ns").mkdir()
                            os.link(root/"ns2", second/"ns"/"mnt")
                            (second/"mountinfo").write_text(ROOT)
                        (second/"fd"/"7").touch()
                        typ = "char" if kind in ("sg", "bsg") else "block"
                        number = {"whole":(8,0), "child":(8,1), "sg":(21,0), "bsg":(244,3), "thread":(8,1)}[kind]
                        with patch.object(linux_owner, "_raw_device", return_value=(typ, number)):
                            with self.assertRaises(PermissionError):
                                lease.check()
                        with self.assertRaises(PermissionError):
                            lease.check()
                        continue
                    with self.assertRaises((OSError, ValueError)):
                        lease.check()

    def test_fd_reopened_for_same_inode_and_record_directory_replacement(self):
        for which in ("fd", "path", "sequence"):
            with self.subTest(which=which), station() as (acquire, root, first, second, disk, opened, image):
                with acquire() as lease:
                    if which == "fd":
                        fd = os.open(image, os.O_RDONLY)
                        try:
                            os.dup2(fd, lease.disk_fd, inheritable=False)
                        finally:
                            os.close(fd)
                    elif which == "path":
                        (root/"records").rename(root/"old")
                        (root/"records").mkdir(mode=0o700)
                    else:
                        opened.return_value = replace(opened.return_value, sequence=43)
                    with self.assertRaises(PermissionError):
                        lease.check()
                    with self.assertRaises(PermissionError):
                        lease.check()

    def test_each_mount_view_counts_even_in_the_same_namespace(self):
        for who in ("sibling", "self"):
            with self.subTest(who=who), station() as (acquire, root, first, second, disk, opened, image):
                proc = root/"proc"
                other = task(proc, 102, root/"ns")
                with acquire() as lease:
                    paths = lease._inventory()[1]
                    peer = other if first/"mountinfo" in paths else first
                    folder = proc/"self" if who == "self" else peer
                    (folder/"mountinfo").write_text(ROOT+"65 31 8:1 / /foreign rw - ext4 /dev/sda1 rw\n")
                    with self.assertRaises(PermissionError):
                        lease.check()

    def test_other_thread_cannot_hide_its_alias_behind_our_descriptor_number(self):
        from .. import linux_owner
        with station() as (acquire, root, first, second, disk, opened, image):
            proc = root/"proc"
            group = first.parent.parent.rename(proc/str(os.getpid()))
            peer = group/"task"/str(os.getpid()+100)
            (peer/"fd").mkdir(parents=True)
            (peer/"ns").mkdir()
            os.link(root/"ns", peer/"ns"/"mnt")
            (peer/"mountinfo").write_text(ROOT)
            with acquire() as lease:
                (peer/"fd"/str(lease.disk_fd)).touch()
                with patch.object(linux_owner, "_raw_device", return_value=("char", (21,0))):
                    with self.assertRaises(PermissionError):
                        lease.check()

    def test_exclusion_must_survive_an_independent_open_of_the_same_inode(self):
        import fcntl
        with station() as (acquire, root, first, second, disk, opened, image), acquire() as lease:
            with image.open("rb") as peer:
                fcntl.flock(lease.disk_fd, fcntl.LOCK_UN)
                fcntl.flock(peer.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                with self.assertRaises(PermissionError):
                    lease.check()

    def test_scsi_class_entry_must_still_point_at_the_selected_lun(self):
        with station() as (acquire, root, first, second, disk, opened, image), acquire() as lease:
            self.assertEqual(lease.address, "0:0:0:3")
            path = root/"class"/"scsi_device"/"0:0:0:3"/"device"
            path.unlink()
            path.symlink_to(root/"devices"/"sdb")
            with self.assertRaises(PermissionError):
                lease.check()

    def test_other_jobs_in_an_existing_namespace_do_not_invalidate_a_long_order(self):
        with station() as (acquire, root, first, second, disk, opened, image):
            with acquire() as lease:
                peer = task(root/"proc", 102, root/"ns")
                lease.check()
                (peer/"mountinfo").write_text(ROOT+"65 31 8:1 / /foreign rw - ext4 /dev/sda1 rw\n")
                with self.assertRaises(PermissionError):
                    lease.check()
            (peer/"mountinfo").write_text(ROOT)
            with acquire() as lease:
                (root/"proc"/"102").rename(root/"retired")
                lease.check()
                (second/"fd"/"2").touch()
                with patch("rc14.linux_owner._raw_device", return_value=("char", (21, 0))):
                    with self.assertRaises(PermissionError):
                        lease.check()
