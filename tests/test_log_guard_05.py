"""Log location safety using fake proc/sys topology; no block device is opened."""
import os
import stat
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from disktest import log_backing
from disktest import models
from disktest import runtime_errors



def mount_escape(value):
    return (value.replace("\\", r"\134").replace(" ", r"\040")
            .replace("\t", r"\011").replace("\n", r"\012"))


class LogGuardTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.sys = self.base / "sys"
        self.proc = self.base / "proc"
        for relative in ("dev/block", "dev/char", "devices", "class/block", "class/nvme"):
            (self.sys / relative).mkdir(parents=True, exist_ok=True)
        for relative in ("self/fd", "self/fdinfo"):
            (self.proc / relative).mkdir(parents=True, exist_ok=True)
        self.fd = 73
        self.status = SimpleNamespace(st_dev=os.makedev(8, 17), st_ino=123,
                                      st_mode=stat.S_IFDIR | 0o700, st_uid=1000)
        self.sda = self.block("8:0", "sda")
        self.sdb = self.block("8:16", "sdb")
        self.sdb1 = self.block("8:17", "sdb1", parent=self.sdb)
        self.device = models.Device("/dev/NEVER-OPEN", "sda", "8:0", str(self.sda))
        self.mount()

    def block(self, number, name, parent=None, virtual=False, controller=None,
              scsi=None, wwid=None):
        if parent is not None:
            node = parent / name
        elif controller:
            control = self.sys / "devices" / "pci0000:00" / "nvme" / controller
            control.mkdir(parents=True, exist_ok=True)
            if not (control / "subsystem").is_symlink():
                (control / "subsystem").symlink_to(self.sys / "class" / "nvme")
            node = control / name
        elif scsi:
            node = scsi / "block" / name
        elif virtual:
            node = self.sys / "devices" / "virtual" / "block" / name
        else:
            node = self.sys / "devices" / ("mock-host-" + name) / "block" / name
        node.mkdir(parents=True, exist_ok=True)
        (node / "slaves").mkdir()
        (node / "dev").write_text(number + "\n")
        (node / "subsystem").symlink_to(self.sys / "class" / "block")
        (self.sys / "dev" / "block" / number).symlink_to(node)
        if parent is not None:
            (node / "partition").write_text("1\n")
        if wwid:
            (node / "wwid").write_text(wwid + "\n")
        return node

    def slaves(self, node, *children):
        for child in children:
            (node / "slaves" / child.name).symlink_to(child)

    def mount(self, fstype="xfs", number="8:17", point="/srv/logs",
              actual="/srv/logs/run", options="rw", mount_id=42, extra="",
              root="/"):
        major, minor = (int(part) for part in number.split(":"))
        self.status.st_dev = os.makedev(major, minor)
        (self.proc / "self" / "fdinfo" / str(self.fd)).write_text("pos:\t0\nmnt_id:\t%d\n" % mount_id)
        link = self.proc / "self" / "fd" / str(self.fd)
        if link.is_symlink():
            link.unlink()
        link.symlink_to(actual)
        (self.proc / "self" / "mountinfo").write_text(
            "%d 1 %s %s %s rw,nosuid - %s /dev/fixture %s\n%s" %
            (mount_id, number, mount_escape(root), mount_escape(point), fstype, options, extra))

    def guard(self, device=None, supplied=None, simulated=False):
        with mock.patch.object(os, "fstat", return_value=self.status):
            return log_backing.log_directory_guard(self.fd, supplied or self.status,
                                          device or self.device, simulated,
                                          str(self.sys), str(self.proc))

    def journal(self, device_name="sdb1", journal_name="sdb1-8", task="900"):
        directory = self.sys / "fs" / "ext4" / device_name
        directory.mkdir(parents=True, exist_ok=True)
        (directory / "journal_task").write_text(task + "\n")
        if journal_name:
            (self.proc / "fs" / "jbd2" / journal_name).mkdir(parents=True, exist_ok=True)

    def test_independent_local_partition_is_permitted(self):
        result = self.guard()
        self.assertEqual(result["fstype"], "xfs")
        self.assertFalse(result["volatile"])
        self.assertIn("block:8:16", result["backing"])
        self.assertEqual(result["mount_id"], 42)

    def test_whole_disk_partition_and_sibling_partition_are_same_backing(self):
        sda1 = self.block("8:1", "sda1", parent=self.sda)
        self.block("8:2", "sda2", parent=self.sda)
        for target, mounted in ((self.device, "8:0"), (self.device, "8:1"),
                                (models.Device("/dev/NEVER-OPEN", "sda1", "8:1", str(sda1)), "8:2")):
            with self.subTest(mounted=mounted, target=target.major_minor):
                self.mount(number=mounted)
                with self.assertRaisesRegex(runtime_errors.CheckError, "shares physical backing"):
                    self.guard(target)

    def test_rc8_system_disk_explanation_precedes_log_overlap(self):
        self.block("8:1", "sda1", parent=self.sda)
        self.block("8:2", "sda2", parent=self.sda)
        self.mount(number="8:1", point="/", actual="/home/fixture/logs",
                   extra="43 1 8:2 / /boot/efi rw - vfat /dev/fixture rw\n")
        with self.assertRaises(runtime_errors.CheckError) as raised:
            self.guard()
        message = str(raised.exception)
        self.assertTrue(message.startswith("Protected system disk"), message)
        self.assertIn("/boot/efi", message)
        self.assertIn("Moving the log cannot", message)
        self.assertIn("shares physical backing", message)

    def test_dm_and_md_slaves_are_walked_recursively(self):
        mirror = self.block("9:0", "md0", virtual=True)
        mapped = self.block("253:0", "dm-0", virtual=True)
        self.slaves(mirror, self.sdb, self.sda)
        self.slaves(mapped, mirror)
        self.mount(number="253:0")
        with self.assertRaisesRegex(runtime_errors.CheckError, "shares physical backing"):
            self.guard()
        (mirror / "slaves" / "sda").unlink()
        self.assertIn("block:8:16", self.guard()["backing"])

    def test_target_virtual_dependencies_are_compared_too(self):
        mapped = self.block("253:0", "dm-0", virtual=True)
        self.slaves(mapped, self.sda, self.sdb1)
        target = models.Device("/dev/NEVER-OPEN", "dm-0", "253:0", str(mapped))
        with self.assertRaisesRegex(runtime_errors.CheckError, "shares physical backing"):
            self.guard(target)

    def test_physical_alias_wwids_cannot_bypass_exclusion(self):
        (self.sda / "wwid").write_text("naa.5000MOCK\n")
        (self.sdb / "wwid").write_text("naa.5000mock\n")
        with self.assertRaisesRegex(runtime_errors.CheckError, "shares physical backing"):
            self.guard()

    def test_nvme_namespaces_share_their_physical_controller(self):
        first = self.block("259:0", "nvme0n1", controller="nvme0")
        self.block("259:1", "nvme0n2", controller="nvme0")
        self.block("259:2", "nvme1n1", controller="nvme1")
        target = models.Device("/dev/NEVER-OPEN", "nvme0n1", "259:0", str(first))
        self.mount(number="259:1")
        with self.assertRaisesRegex(runtime_errors.CheckError, "shares physical backing"):
            self.guard(target)
        self.mount(number="259:2")
        self.assertTrue(self.guard(target)["backing"])

    def test_unknown_virtual_leaves_and_empty_mappers_are_held(self):
        for number, name in (("7:0", "loop0"), ("43:0", "nbd0"), ("253:0", "dm-0")):
            with self.subTest(name=name):
                self.block(number, name, virtual=True)
                self.mount(number=number)
                with self.assertRaisesRegex(runtime_errors.CheckError, "virtual|Virtual"):
                    self.guard()

    def test_dependency_cycles_and_broken_mappings_are_held(self):
        one = self.block("253:0", "dm-0", virtual=True)
        two = self.block("253:1", "dm-1", virtual=True)
        self.slaves(one, two)
        self.slaves(two, one)
        self.mount(number="253:0")
        with self.assertRaisesRegex(runtime_errors.CheckError, "Cyclic"):
            self.guard()
        (two / "slaves" / one.name).unlink()
        (two / "slaves" / "missing").symlink_to(self.sys / "devices" / "missing")
        with self.assertRaises(runtime_errors.CheckError):
            self.guard()

    def test_unknown_network_and_multidevice_filesystems_are_held(self):
        for filesystem in ("btrfs", "f2fs", "bcachefs", "zfs", "nfs", "cifs", "fuseblk", "overlay", "unknown"):
            with self.subTest(filesystem=filesystem):
                self.mount(fstype=filesystem)
                with self.assertRaisesRegex(runtime_errors.CheckError, "not supported"):
                    self.guard()

    def test_major_zero_requires_positive_ram_filesystem_identification(self):
        invalid_target = models.Device("/dev/NEVER-OPEN", major_minor="")
        for filesystem in ("tmpfs", "ramfs"):
            with self.subTest(filesystem=filesystem):
                self.mount(fstype=filesystem, number="0:123")
                result = self.guard(invalid_target)
                self.assertTrue(result["volatile"])
        for filesystem in ("overlay", "nfs", "btrfs", "xfs"):
            with self.subTest(filesystem=filesystem):
                self.mount(fstype=filesystem, number="0:123")
                with self.assertRaisesRegex(runtime_errors.CheckError, "unresolved backing"):
                    self.guard()

    def test_mount_id_and_escaped_bind_path_prove_actual_mount(self):
        point = "/srv/log dir\tname\nmore\\literal"
        self.mount(point=point, actual=point + "/run", root="/source dir",
                   extra="51 1 8:0 / /srv rw - xfs /dev/target rw\n")
        self.assertEqual(self.guard()["mount_id"], 42)
        records = log_backing._log_mount_records((self.proc / "self" / "mountinfo").read_text())
        self.assertEqual(records[42]["root"], "/source dir")
        self.assertEqual(records[42]["mountpoint"], point)
        self.assertEqual(log_backing._log_unescape_mount(r"\134040"), r"\040")

    def test_bind_alias_of_target_is_rejected(self):
        self.mount(number="8:0", point="/different/path", actual="/different/path/run", root="/old/subdir")
        with self.assertRaisesRegex(runtime_errors.CheckError, "shares physical backing"):
            self.guard()

    def test_bad_mount_identity_missing_fdinfo_and_wrong_path_are_held(self):
        for contents in ("pos: 0\n", "mnt_id: 42\nmnt_id: 42\n", "mnt_id: 999\n"):
            with self.subTest(contents=contents):
                self.mount()
                (self.proc / "self" / "fdinfo" / str(self.fd)).write_text(contents)
                with self.assertRaises(runtime_errors.CheckError):
                    self.guard()
        self.mount(actual="/srv/logs-other/run")
        with self.assertRaisesRegex(runtime_errors.CheckError, "cannot be matched"):
            self.guard()
        self.mount(actual="/srv/logs/run (deleted)")
        with self.assertRaises(runtime_errors.CheckError):
            self.guard()
        self.mount()
        self.status.st_dev = os.makedev(8, 0)
        with self.assertRaisesRegex(runtime_errors.CheckError, "disagree"):
            self.guard()

    def test_mount_parser_fails_closed_on_malformed_evidence(self):
        for contents in ("", "42 1 8:17 / /srv rw missing separator\n",
                         "42 1 8:17 / /srv rw - xfs x rw extra\n",
                         "42 1 8:17 / /srv\\041 rw - xfs x rw\n",
                         "42 1 8:17 / relative rw - xfs x rw\n"):
            with self.subTest(contents=contents):
                (self.proc / "self" / "mountinfo").write_text(contents)
                with self.assertRaises(runtime_errors.CheckError):
                    self.guard()
        duplicate = "42 1 8:17 / /srv/logs rw - xfs x rw\n"
        with self.assertRaisesRegex(runtime_errors.CheckError, "Ambiguous"):
            log_backing._log_mount_records(duplicate + duplicate)

    def test_held_directory_identity_and_type_are_required_even_in_simulation(self):
        supplied = SimpleNamespace(st_dev=self.status.st_dev, st_ino=999, st_mode=self.status.st_mode)
        with self.assertRaisesRegex(runtime_errors.CheckError, "verified directory"):
            self.guard(supplied=supplied, simulated=True)
        self.status.st_mode = stat.S_IFREG | 0o600
        with self.assertRaises(runtime_errors.CheckError):
            self.guard(simulated=True)

    def test_simulation_bypasses_only_real_topology(self):
        self.mount(fstype="overlay", number="0:100")
        result = self.guard(models.Device("/dev/NEVER-OPEN"), simulated=True)
        self.assertEqual(result, {"fstype": "simulation", "volatile": False, "backing": ()})

    def test_readonly_and_declared_external_devices_are_held(self):
        for option in ("ro", "rw,logdev=/dev/sda", "rw,rtdev=/dev/sda",
                       "rw,journal_dev=2048", "rw,journal_path=/dev/sda"):
            with self.subTest(option=option):
                self.mount(options=option)
                with self.assertRaises(runtime_errors.CheckError):
                    self.guard()

    def test_ext4_neighbour_disappears_after_enumeration(self):
        self.mount(fstype="ext4")
        self.journal()
        peer = self.block("8:32", "sdc")
        self.block("8:33", "sdc1", parent=peer)
        original = log_backing._log_entries
        def remove_neighbour(path, *args):
            names = original(path, *args)
            if Path(path) == self.sys / "dev/block" and "8:33" in names:
                (path / "8:33").unlink()
            return names
        with mock.patch.object(log_backing, "_log_entries", remove_neighbour):
            self.assertIn("block:8:16", self.guard()["backing"])

    def test_ext4_journal_added_during_inspection_cannot_be_missed(self):
        self.mount(fstype="ext4")
        self.journal()
        original = log_backing._log_entries
        def introduce_external(path, *args):
            listing = original(path, *args)
            if Path(path) == self.proc / "fs/jbd2":
                (path / "sda").mkdir(exist_ok=True)
            return listing
        with mock.patch.object(log_backing, "_log_entries", introduce_external):
            with self.assertRaises(runtime_errors.CheckError):
                self.guard()

    def test_ext4_internal_journal_and_explicit_no_journal_are_permitted(self):
        self.mount(fstype="ext4")
        self.journal()
        self.assertTrue(self.guard()["backing"])
        self.journal(task="<none>", journal_name=None)
        self.assertTrue(self.guard()["backing"])

    def test_ext4_external_journal_on_target_is_excluded_even_without_mount_option(self):
        self.mount(fstype="ext4")
        self.journal()
        (self.proc / "fs" / "jbd2" / "sda").mkdir()
        with self.assertRaisesRegex(runtime_errors.CheckError, "shares physical backing"):
            self.guard()

    def test_ext4_unresolved_journals_are_held(self):
        self.mount(fstype="ext4")
        with self.assertRaises(runtime_errors.CheckError):
            self.guard()
        self.journal(journal_name="missing-device-8")
        with self.assertRaisesRegex(runtime_errors.CheckError, "journal backing"):
            self.guard()
        self.journal(task="0", journal_name=None)
        with self.assertRaisesRegex(runtime_errors.CheckError, "journal status"):
            self.guard()

    def generic(self, with_block=True):
        scsi = self.sys / "devices" / "mock-scsi" / "1:0:0:0"
        endpoint = scsi / "scsi_generic" / "sg9"
        endpoint.mkdir(parents=True)
        (endpoint / "dev").write_text("21:9\n")
        (endpoint / "device").symlink_to(scsi)
        (self.sys / "dev" / "char" / "21:9").symlink_to(endpoint)
        (scsi / "block").mkdir()
        if with_block:
            self.block("8:32", "sdc", scsi=scsi)
        return models.Device("/dev/sg9", "sg9", "21:9", str(scsi),
                         peripheral="generic", sg="/dev/sg9")

    def test_generic_scsi_endpoint_uses_verified_block_children(self):
        target = self.generic()
        self.assertTrue(self.guard(target)["backing"])
        self.mount(number="8:32")
        with self.assertRaisesRegex(runtime_errors.CheckError, "shares physical backing"):
            self.guard(target)
        target.peripheral = "disk"
        with self.assertRaisesRegex(runtime_errors.CheckError, "shares physical backing"):
            self.guard(target)

    def test_generic_without_block_mapping_has_explicit_disk_log_hold(self):
        target = self.generic(with_block=False)
        with self.assertRaisesRegex(runtime_errors.CheckError, "no exposed block endpoint"):
            self.guard(target)
        self.mount(fstype="tmpfs", number="0:123")
        self.assertTrue(self.guard(target)["volatile"])

    def test_selected_target_sysfs_mismatch_is_held(self):
        self.device.sys_path = str(self.sdb)
        with self.assertRaisesRegex(runtime_errors.CheckError, "identity changed"):
            self.guard()

    def test_mount_change_during_inspection_is_held(self):
        original = log_backing._log_fd_mount
        calls = []
        def change(*args):
            record = original(*args)
            calls.append(record)
            if len(calls) == 2:
                record["mount_id"] = 43
            return record
        with mock.patch.object(log_backing, "_log_fd_mount", side_effect=change):
            with self.assertRaisesRegex(runtime_errors.CheckError, "mount changed"):
                self.guard()

    def test_kernel_evidence_reads_are_bounded(self):
        path = self.base / "bounded-evidence"
        path.write_text("X" * 100)
        with self.assertRaisesRegex(runtime_errors.CheckError, "bounded input limit"):
            log_backing._log_read_kernel(path, 16)


class VerifiedLogOwnerTests(unittest.TestCase):
    def setUp(self):
        self.status = SimpleNamespace(st_uid=1000)
        self.environment = {"SUDO_UID": "1000", "SUDO_GID": "1001", "SUDO_USER": "technician"}
        self.account = SimpleNamespace(pw_uid=1000, pw_gid=1001, pw_name="technician")

    def owner(self, environment=None, euid=0, account=None):
        return log_backing.verified_log_owner(self.status,
                                     self.environment if environment is None else environment,
                                     euid, lambda uid: account or self.account)

    def test_verified_root_sudo_caller_can_own_the_new_file(self):
        self.assertEqual(self.owner(), (1000, 1001))

    def test_nonroot_or_differently_owned_parent_keeps_default_owner(self):
        self.assertIsNone(self.owner(euid=1000))
        self.status.st_uid = 0
        self.assertIsNone(self.owner())

    def test_malformed_root_or_out_of_range_claims_are_ignored(self):
        for key, values in (("SUDO_UID", ("", "0", "-1", "+1000", "1000 ", "١٠٠٠", "4294967295", "9" * 100)),
                            ("SUDO_GID", ("", "0", "-1", "4294967295", 1001)),
                            ("SUDO_USER", ("", None, "someone-else"))):
            for value in values:
                with self.subTest(key=key, value=value):
                    environment = dict(self.environment)
                    environment[key] = value
                    self.assertIsNone(self.owner(environment))
        self.assertIsNone(self.owner({}))

    def test_passwd_uid_gid_and_name_must_all_match(self):
        for account in (SimpleNamespace(pw_uid=1002, pw_gid=1001, pw_name="technician"),
                        SimpleNamespace(pw_uid=1000, pw_gid=1002, pw_name="technician"),
                        SimpleNamespace(pw_uid=1000, pw_gid=1001, pw_name="different")):
            self.assertIsNone(self.owner(account=account))

    def test_failed_account_lookup_never_reassigns_ownership(self):
        for failure in (KeyError("missing"), OSError("mock NSS error"), OverflowError("too large")):
            with self.subTest(failure=failure):
                self.assertIsNone(log_backing.verified_log_owner(self.status, self.environment, 0,
                                                        mock.Mock(side_effect=failure)))
