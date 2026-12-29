"""A04–A06/A23/A28. Private trees and files. No real device is passed to open."""
from dataclasses import replace
import errno
import os
import stat
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from .test_linux_view import ROOT
from disktest.simulation.host_fixture import task, station


class ReadCustody(TestCase):
    def test_open_flags_and_non_block_refusal(self):
        from disktest.linux_owner import _open_selected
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

    def test_each_peer_descriptor_uses_its_open_directory_and_reports_disappearance(self):
        from disktest import linux_owner
        with station() as (_, root, _, other, *rest):
            proc = root/"proc"
            link = other/"fd"/"90"
            link.symlink_to(other/"mountinfo")
            observed = []
            original = linux_owner._raw_device
            def check(entry):
                observed.append((entry.name, entry.path))
                return original(entry)

            with patch.object(linux_owner, "_raw_device", check):
                linux_owner._visible(proc, set(), ())
            self.assertEqual(observed, [("90", "90")])

            def retire(entry):
                link.unlink()
                return original(entry)

            with patch.object(linux_owner, "_raw_device", retire), self.assertRaises(FileNotFoundError) as failed:
                linux_owner._visible(proc, set(), ())
            self.assertEqual(failed.exception.filename, str(link))
            self.assertTrue(linux_owner._retired(proc, failed.exception))
            # A reused number or an unreadable live entry cannot clear a peer.
            link.symlink_to(other/"missing")
            self.assertFalse(linux_owner._retired(proc, failed.exception))
            with self.assertRaises(FileNotFoundError):
                linux_owner._visible(proc, set(), ())
            with patch.object(linux_owner, "_raw_device", return_value=("block", (8, 0))), self.assertRaises(PermissionError):
                linux_owner._visible(proc, {("block", (8, 0))}, ())

    def test_peer_namespaces_and_raw_aliases_are_rechecked_even_on_other_threads(self):
        from disktest import linux_owner
        for kind in ("mount", "new-namespace", "hidden", "whole", "child", "sg", "bsg", "thread"):
            with self.subTest(kind=kind), station() as (acquire, root, first, second, disk, opened, image):
                with acquire() as lease:
                    if kind == "mount":
                        (second/"mountinfo").write_text(ROOT+"65 31 8:1 / /foreign rw - ext4 /dev/sda1 rw\n")
                    elif kind == "new-namespace":
                        (second/"ns"/"mnt").unlink()
                        (second/"ns"/"mnt").touch()
                        (second/"mountinfo").write_text(ROOT+"68 31 8:1 / /other rw - ext4 /dev/sda1 rw\n")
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
        from disktest import linux_owner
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
                with patch("disktest.linux_owner._raw_device", return_value=("char", (21, 0))):
                    with self.assertRaises(PermissionError):
                        lease.check()

    def test_peer_terminated_while_reading_mounts_triggers_fresh_scan(self):
        from disktest import linux_view
        with station() as (acquire, root, *_), acquire() as lease:
            peer = task(root/"proc", 102, root/"ns")
            read = linux_view._read
            def retire(path, *args):
                if path == peer/"mountinfo":
                    (root/"proc"/"102").rename(root/"done")
                return read(path, *args)
            with patch.object(linux_view, "_read", side_effect=retire):
                lease.check()
            self.assertTrue((root/"done").is_dir())

    def test_empty_task_directory_requires_confirmed_group_retirement_and_new_sweeps(self):
        for sweep in (1, 2, 3):
            for outcome in ("gone", "live", "threads-only", "reused", "new-mount", "deadline"):
                with self.subTest(sweep=sweep, outcome=outcome), station() as (acquire, root, *_), acquire() as lease:
                    proc = root/"proc"
                    peer = task(proc, 312, root/"ns")
                    listing = os.listdir
                    visits, populations = [], []
                    def retire(path):
                        entries = listing(path)
                        if path == proc:
                            populations.append(tuple(entries))
                        if path == peer.parent:
                            visits.append(1)
                            if len(visits) == sweep:
                                if outcome == "threads-only":
                                    peer.parent.rename(root/"old")
                                elif outcome != "live":
                                    (proc/"312").rename(root/"old")
                                    if outcome == "reused":
                                        task(proc, 312, root/"ns")
                                    if outcome == "new-mount":
                                        late = task(proc, 313, root/"ns")
                                        (late/"mountinfo").write_text(ROOT+"65 31 8:1 / /late rw - ext4 /dev/sda1 rw\n")
                                return []
                        return entries
                    times = [0.0, 10.0 if outcome == "deadline" else 0.1, 0.2]
                    with patch.object(os, "listdir", side_effect=retire), \
                            patch("disktest.linux_owner.monotonic", side_effect=times):
                        if outcome == "gone":
                            lease.check()
                            self.assertEqual(len(populations), sweep+3)
                        else:
                            with self.assertRaises(OSError):
                                lease.check()
                            if outcome == "new-mount":
                                self.assertIn("313", populations[-1])
                            if outcome == "deadline":
                                self.assertEqual(len(populations), sweep)
                    self.assertEqual(len(visits), sweep)
                    if outcome != "gone":
                        with self.assertRaises(PermissionError):
                            lease.check()

    def test_continuous_churn_never_reuses_last_good_observation(self):
        with station() as (acquire, root, *_), acquire() as lease:
            observe = lease._inventory
            def change():
                prior = observe()
                task(root/"proc", 102, root/"ns")
                return prior
            with patch.object(lease, "_inventory", side_effect=[change(), observe()]), \
                    patch("disktest.linux_owner.monotonic", side_effect=[0.0, 10.0]):
                with self.assertRaisesRegex(PermissionError, "consistent task"):
                    lease.check()
            with self.assertRaises(PermissionError):
                lease.check()

    def test_zombie_without_namespace_can_retire_only_with_an_empty_file_table(self):
        # A04/A12. An unreaped sibling is not a missing live namespace.
        for state, leak, allow in (("Z (zombie)",False,True), ("S (sleeping)",False,False),
                                   ("Z (zombie)",True,False), ("Z",False,False)):
            with self.subTest(state=state, leak=leak), station() as (acquire, root, *_):
                late = task(root/"proc", 203, root/"ns")
                (late/"ns"/"mnt").unlink()
                (late/"mountinfo").unlink()
                (late/"status").write_text("Name:\ttest\nState:\t"+state+"\nPid:\t203\n")
                if leak:
                    (late/"fd"/"9").touch()
                if allow:
                    with acquire() as lease:
                        lease.check()
                else:
                    with self.assertRaises(OSError), acquire():
                        self.fail("unknown visibility granted custody")

    def test_only_confirmed_retirement_can_discard_a_failed_mount_open(self):
        from disktest import linux_view
        for reason in (errno.EINVAL,errno.ESRCH,errno.EIO):
            for retire in (True,False):
                with self.subTest(reason=reason,retire=retire), station() as (take,root,*_), take() as lease:
                    proc = root/"proc"
                    peer = task(proc,211,root/"ns")
                    read = linux_view._read
                    def finish(path,*args):
                        if path == peer/"mountinfo":
                            if retire:
                                (proc/"211").rename(root/"gone")
                            raise OSError(reason,"mount inventory",str(path))
                        return read(path,*args)
                    with patch.object(linux_view,"_read",side_effect=finish):
                        if retire and reason != errno.EIO:
                            lease.check()
                        else:
                            with self.assertRaises(OSError):
                                lease.check()
