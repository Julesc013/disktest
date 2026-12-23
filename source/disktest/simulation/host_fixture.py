"""Fictional Linux inventory shared by the offline tests and disposable rehearsal."""
from contextlib import contextmanager
from dataclasses import replace
import errno
import mmap
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from .defaults import HDD
from .. import linux_view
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


class ImageHost:
    """One execution owns one descriptor observation. No call history is retained."""
    image = None

    def opened_disk(self, fd, path):
        if self.image is not None and (path != "/dev/sda"
                or not os.path.samestat(os.fstat(fd), self.image.stat())):
            raise PermissionError("selected path differs from opened image")
        return self.geometry

    def backing_device(self, fd):
        return (253, 0)


def _probe(directory, unit):
    """The probe is a new file, never the selected image or a device."""
    name = directory / "alignment"
    flags = os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_RDWR | os.O_DIRECT
    fd = os.open(name, flags, 0o600)
    try:
        os.unlink(name)
        with mmap.mmap(-1, unit) as buffer:
            buffer[0] = 0x5a
            os.lseek(fd,unit,os.SEEK_SET)
            if os.writev(fd,[buffer]) != unit:
                raise OSError("short temporary storage probe")
            buffer[0] = 0
            os.lseek(fd,unit,os.SEEK_SET)
            if os.readv(fd,[buffer]) != unit or buffer[0] != 0x5a:
                raise OSError("unverified temporary storage probe")
    finally:
        os.close(fd)


@contextmanager
def _workspace(unit):
    for base in (None, "/dev/shm"):
        with TemporaryDirectory(dir=base) as directory:
            root = Path(directory)
            if unit is not None:
                try:
                    _probe(root, unit)
                except OSError as exc:
                    if exc.errno not in (errno.EINVAL, errno.EOPNOTSUPP):
                        raise
                    if base is not None:
                        raise OSError("no temporary store supports the fictional direct I/O unit") from exc
                    continue
            # Never restart an accepted trial on any storage error.
            yield root
            return


@contextmanager
def host(access=None, *, direct_unit=None):
    from ..linux_view import LinuxView, Opened
    with _workspace(direct_unit) as root:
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
        if access is not None:
            access.geometry = opened
            view = LinuxView(DRIVE, 67, 68, (mnt, other), sysfs=root, swaps=swaps, access=access)
            yield view, root, selected, part, dm, access, access.backing_device
            return
        from unittest.mock import patch
        with patch.object(linux_view, "opened_disk", return_value=opened) as inspect, \
                patch.object(linux_view, "backing_device", return_value=(253, 0)) as backing:
            view = LinuxView(DRIVE, 67, 68, (mnt, other), sysfs=root, swaps=swaps)
            yield view, root, selected, part, dm, inspect, backing


def task(proc, pid, ns):
    folder = proc/str(pid)/"task"/str(pid)
    (folder/"fd").mkdir(parents=True)
    (folder/"ns").mkdir()
    os.link(ns, folder/"ns"/"mnt")
    (folder/"mountinfo").write_text(ROOT)
    return folder


@contextmanager
def station(access=None, *, direct_unit=None):
    from .. import linux_owner as owner
    with host(access, direct_unit=direct_unit) as (view, root, disk, part, dm, opened, backing):
        proc = root/"proc"
        (proc/"self").mkdir(parents=True)
        (proc/"swaps").write_text((root/"swaps").read_text())
        ns = root/"ns"
        ns.touch()
        first = task(proc, 100, ns)
        (proc/"self"/"mountinfo").write_text(ROOT)
        (proc/"self"/"ns").mkdir()
        os.link(ns, proc/"self"/"ns"/"mnt")
        other = root/"ns2"
        other.touch()
        second = task(proc, 101, other)
        scsi = root/"devices"/"0:0:0:3"
        scsi.mkdir()
        (disk/"device").symlink_to(scsi)
        link = root/"class"/"scsi_device"/scsi.name
        link.mkdir(parents=True)
        (link/"device").symlink_to(scsi)
        (disk/"device"/"scsi_generic"/"sg0").mkdir(parents=True)
        (disk/"device"/"scsi_generic"/"sg0"/"dev").write_text("21:0\n")
        (disk/"device"/"bsg"/"0:0:0:3").mkdir(parents=True)
        (disk/"device"/"bsg"/"0:0:0:3"/"dev").write_text("244:3\n")
        drive = replace(view.drive, path="/dev/sda")
        row = Picker().refresh(view().graph, (drive,)).rows[0]
        leases = root/"leases"
        records = root/"records"
        leases.mkdir(mode=0o700)
        records.mkdir(mode=0o700)
        image = root/"fixture"
        image.write_bytes(bytes(16384))
        def acquire():
            return owner.inspect_sas(row, leases, records, proc=proc, sysfs=root)
        if access is not None:
            yield None, root, first, second, disk, opened, image
            return
        from unittest.mock import patch
        with patch.object(owner, "_open_selected", side_effect=lambda d: os.open(image, os.O_RDONLY)):
            yield acquire, root, first, second, disk, opened, image


def page(number, payload):
    return bytes([0, number])+len(payload).to_bytes(2, "big")+payload


def descriptor(ident, *, port=False):
    raw = bytes.fromhex(ident)
    return (b"\x61\x93" if port else b"\x01\x03")+bytes([0,len(raw)])+raw


NAA = "5000aabbcc112233"
PORT = "5000aabbcc112234"
SELECTED = replace(DRIVE, target=replace(DRIVE.target, identity="naa."+NAA), path="/dev/sda",
                   model="Example HDD", serial="FICTION-0001")
INQUIRY = bytes.fromhex("000006021f000000")+b"HPE     Example HDD     E007"
PAGES = (INQUIRY, page(0x80, b"FICTION-0001  "), page(0x83, descriptor(NAA)+descriptor(PORT, port=True)),
         page(0xb1, bytes.fromhex("1c20")+bytes(58)), bytes.fromhex("000000000000001f00000200")+bytes(20))


SSD_WORKLOADS = ("auto", "read")


@contextmanager
def rig(*, logical=512, blocks=128, ssd=False, physical=None, access=None, direct=False,
        pi=0, io_pi=0, model=None, revision="E007", vendor="HPE"):

    physical = logical if physical is None else physical
    from .. import discovery
    unit = logical if direct or access is not None else None
    with station(access, direct_unit=unit) as (_, root, first, second, disk, opened, image):
        (root/"dev"/"block"/"8:1").unlink()
        child = disk/"sda1"
        for path in child.iterdir():
            path.rmdir() if path.is_dir() else path.unlink()
        child.rmdir()
        (disk/"queue").mkdir()
        (root/"class"/"scsi_host"/"host0").mkdir(parents=True)
        (root/"class"/"scsi_host"/"host0"/"proc_name").write_text("mpt3sas\n")
        model = model or ("Example SSD" if ssd else SELECTED.model)
        for field, text in (("type", 0), ("model", model), ("rev", revision),
                            ("protection_type", pi), ("vendor",vendor), ("state","running"), ("wwid", SELECTED.target.identity)):
            (disk/"device"/field).write_text(str(text)+"\n")
        for page, data in zip(("vpd_pg80","vpd_pg83"), PAGES[1:3]):
            (disk/"device"/page).write_bytes(data)
        for field, text in (("wwid",SELECTED.target.identity), ("size",blocks*logical//512),
                            ("queue/logical_block_size",logical), ("queue/physical_block_size",physical),
                            ("queue/rotational",int(not ssd)), ("queue/zoned","none"),
                            ("ro",0), ("removable",0)):
            (disk/field).write_text(str(text)+"\n")
        # Establish the exact blank extent without a capacity-sized object.
        # Only the private image created by station() can reach this point.
        with image.open("wb") as blank:
            blank.truncate(blocks*logical)
        # Keep the real descriptor-to-file relationship even in the simulator.
        if access is None:
            mock_access = ImageHost()
            mock_access.geometry = opened.return_value = replace(opened.return_value, size=blocks*logical, logical=logical)
            mock_access.image = image
            opened.side_effect = mock_access.opened_disk
        else:
            access.geometry = replace(access.geometry, size=blocks*logical, logical=logical)
            access.image = image
        profile = discovery.Profile.observed(root, disk, policy="test-policy", io_pi=io_pi,
                    workloads=SSD_WORKLOADS if ssd else ("write","read","verify","auto"))
        picker = Picker()
        def scan(profiles=(profile,), *, records=None):
            return discovery.scan(picker, records or root/"records", profiles, proc=root/"proc", sysfs=root,
                                  backing=access.backing_device if access else None)
        yield scan, picker, profile, root, disk, image, second
