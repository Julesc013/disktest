"""Read-only Linux observations for an already opened and identified disk.

The holder supplies a reviewed physical identity, exclusive descriptor, record
directory descriptor and complete set of relevant mountinfo paths. Nothing
here opens a device or grants exclusivity. Unsupported backing stays closed.
"""
from dataclasses import dataclass, replace
import errno
import fcntl
import os
from pathlib import Path
import platform
import re
import stat
import struct
import sys
from typing import Tuple

from .geometry import SECTOR_BYTES, block_unit
from .binding import ObservationOnly, OpenView, _scope
from .picker import Drive
from .topology import Block, DeviceNumber, Edge, Topology, Use, _devnum, mounted_objects, physical_key


@dataclass(frozen=True)
class Opened:
    device: DeviceNumber
    sequence: int
    size: int
    logical: int
    readonly: bool


def _dev(value):
    return os.major(value), os.minor(value)


def opened_disk(fd, path):
    """Query only an existing block fd, on the 64-bit generic Linux ioctl ABI."""
    source = os.fstat(fd)
    node = os.stat(path)
    if (not stat.S_ISBLK(source.st_mode) or not stat.S_ISBLK(node.st_mode)
            or source.st_rdev != node.st_rdev or not os.path.samestat(source, node)):
        raise PermissionError("selected path no longer identifies the opened disk")
    if (sys.platform != "linux" or platform.machine() not in ("x86_64", "aarch64")
            or struct.calcsize("P") != 8):
        raise PermissionError("unqualified block ioctl ABI")

    def read(code, fmt):
        value = bytearray(struct.calcsize(fmt))
        if fcntl.ioctl(fd, code, value) != 0:
            raise PermissionError("unconfirmed disk observation")
        return struct.unpack(fmt, value)[0]
    # linux/fs.h BLKGETDISKSEQ, BLKGETSIZE64, BLKSSZGET and BLKROGET.
    return Opened(_dev(source.st_rdev), read(0x80081280, "=Q"), read(0x80081272, "=Q"),
                  read(0x1268, "=I"), bool(read(0x125e, "=I")))


def backing_device(fd):
    info = os.fstat(fd)
    if not stat.S_ISDIR(info.st_mode):
        raise PermissionError("evidence needs an open directory")
    return _dev(info.st_dev)


def swap_device(name, kind):
    info = os.stat(name)
    if kind == "file" and stat.S_ISREG(info.st_mode):
        return _dev(info.st_dev)
    if kind == "partition" and stat.S_ISBLK(info.st_mode):
        return _dev(info.st_rdev)
    raise PermissionError("unresolved swap storage")


class _Empty(ValueError):
    """Only a genuine EOF at byte zero can describe a restricted root."""


def _read(path, limit=4096):
    # The mount table limit is a rejection threshold, not the size of
    # every task's buffer. A short fragment can end at a valid newline.
    raw = bytearray()
    with path.open("rb", buffering=0) as source:
        while len(raw) <= limit:
            part = source.read(min(16 << 10, limit + 1 - len(raw)))
            if part is None:
                raise BlockingIOError("cannot read %s after %d bytes" % (path, len(raw)))
            if part == b"":
                break
            raw.extend(part)
    def diagnostic(reason):
        count = ("at least " if len(raw) > limit else "") + str(len(raw))
        return "%s - %s (%s bytes, limit %d)" % (path, reason, count, limit)

    if not raw:
        raise _Empty(diagnostic("empty file"))
    if len(raw) > limit:
        raise ValueError(diagnostic("byte limit exceeded"))
    if b"\x00" in raw:
        raise ValueError(diagnostic("NUL at byte %d" % raw.index(0)))
    if not raw.endswith(b"\n"):
        raise ValueError(diagnostic("missing final newline"))
    try:
        return raw.decode("utf-8", "strict")
    except UnicodeDecodeError as exc:
        raise ValueError(diagnostic("invalid UTF-8 at byte %d" % exc.start)) from None


def _number(name):
    if not re.fullmatch(r"[0-9]{1,10}:[0-9]{1,10}", name):
        raise ValueError("invalid kernel block number")
    result = tuple(map(int, name.split(":")))
    if not _devnum(result):
        raise ValueError("block number outside supported range")
    return result


def _scalar(node, name):
    value = _read(node/name)[:-1]
    if not re.fullmatch("[0-9]{1,20}", value) or int(value) >= 2**64:
        raise ValueError("%s - invalid block attribute (%d bytes)" %
                         (node/name, len(value.encode("utf-8"))+1))
    return int(value)


def _wwid(node):
    identity = None
    for path in (node/"wwid", node/"device"/"wwid"):
        try:
            value = _read(path)[:-1].strip()
        except _Empty:
            # No identifier is no evidence. Keep the object and its edges.
            # It cannot establish an evidence root or clear a SCSI peer.
            return None
        except OSError as exc:
            # Linux scsi_vpd_lun_id returns ENXIO when page 83 is
            # unavailable. Keep the node in the topology without granting
            # it a physical identity. _routes still rejects unknown disks.
            if exc.errno not in (errno.ENOENT,errno.ENXIO):
                raise
            if exc.errno == errno.ENXIO:
                return None
            continue
        if not value or not value.isprintable():
            raise ValueError("invalid world-wide identifier")
        if identity is not None and physical_key(identity) != physical_key(value):
            raise PermissionError("contradictory kernel disk identifiers")
        identity = identity or value
    return identity


def _devices(root):
    """Resolve actual sysfs parents, never infer them from a name suffix."""
    devices = (root/"devices").resolve(strict=True)
    nodes, numbers = {}, set()
    for link in (root/"dev"/"block").iterdir():
        path = link.resolve(strict=True)
        number = _number(link.name)
        if (devices not in path.parents or path in nodes or _number(_read(path/"dev")[:-1]) != number
                or number in numbers):
            raise PermissionError("inconsistent kernel device mapping")
        nodes[path] = number
        numbers.add(number)
    return nodes


def _links(node, name, nodes):
    for link in (node/name).iterdir():
        dest = link.resolve(strict=True)
        if dest not in nodes or link.name != dest.name:
            raise PermissionError("unresolved kernel dependency")
        yield nodes[dest]


def partition_entry(child, logical):
    key = child.identity.split("/")
    if len(key) != 5 or key[0] != "partition" or not all(n.isdecimal() for n in key[1:]):
        raise PermissionError("unconfirmed kernel partition identity")
    _, slot, start, length = map(int, key[1:])
    first, r = divmod(start*SECTOR_BYTES, logical)
    count, tail = divmod(length*SECTOR_BYTES, logical)
    if r or tail or not count or not first:
        raise PermissionError("unaligned kernel partition")
    return slot, (first, first+count)


def partition_map(scope, logical):
    """Decode exactly the child geometry frozen by _blocks, in the target's LBAs."""
    return tuple(sorted(partition_entry(child,logical) for child in scope.observed_children))


def _blocks(nodes, opened=None):
    selected_spans, selected_numbers = [], set()
    blocks, edges, holders, slaves = [], [], set(), set()
    for path, number in nodes.items():
        holders.update((dev, number) for dev in _links(path, "holders", nodes))
        if (path/"partition").exists():
            if path.parent not in nodes:
                raise PermissionError("unresolved partition parent")
            start, size = _scalar(path, "start"), _scalar(path, "size")
            partition = _scalar(path, "partition")
            if not partition or not size or start + size >= 2**64:
                raise ValueError("invalid partition geometry")
            if opened is not None and nodes[path.parent] == opened.device:
                # Linux partition attributes use 512-byte sectors, even
                # when the logical block size is larger.
                if (partition in selected_numbers or not start or (start+size)*SECTOR_BYTES > opened.size
                        or start*SECTOR_BYTES % opened.logical or size*SECTOR_BYTES % opened.logical):
                    raise PermissionError("ambiguous or out-of-bounds child partition")
                selected_spans.append((start, start+size))
                selected_numbers.add(partition)
            edges.append(Edge(number, nodes[path.parent], "partition"))
            # Inode and extents detect replacement or a geometry-only change
            # even if the drive instance and the device numbers persist.
            key = "partition/%d/%d/%d/%d" % (path.stat().st_ino, partition, start, size)
            blocks.append(Block(number, _scalar(path.parent, "diskseq"), key, False))
        else:
            for child in path.iterdir():
                if (not child.is_symlink() and child.is_dir() and (child/"partition").is_file()
                        and child not in nodes):
                    raise PermissionError("unlisted partition below a whole device")
            parents = tuple(_links(path, "slaves", nodes))
            slaves.update((number, dev) for dev in parents)
            wwid = _wwid(path)
            physical = bool(wwid) and not parents and "virtual" not in path.parts
            blocks.append(Block(number, _scalar(path, "diskseq"), wwid or str(path), physical))
    selected_spans.sort()
    if any(end > right for (_, end), (right, _) in zip(selected_spans, selected_spans[1:])):
        raise PermissionError("overlapping or nested partitions need a different route")
    if holders != slaves:
        raise PermissionError("kernel holder and backing lists disagree")
    edges.extend(Edge(a, b, "holder") for a, b in sorted(slaves))
    return (tuple(sorted(blocks, key=lambda b: b.device)),
            tuple(sorted(edges, key=lambda e: (e.dependent, e.backing))))


# Only single-device filesystems have a sufficiently direct st_dev mapping
# here. For example a btrfs or overlay mount needs a separate backing resolver.
_SINGLE = frozenset(("ext2", "ext3", "ext4", "xfs", "vfat", "exfat", "ntfs3", "iso9660"))
# Linux rootfs is the initial RAM filesystem. Only anonymous major zero
# mounts can take this path and none of them can supply storage evidence.
# https://docs.kernel.org/filesystems/ramfs-rootfs-initramfs.html
# The SunRPC pipe and NFS server control filesystems use get_tree_keyed
# with a network namespace key. These are anonymous kernel interfaces,
# independent of the mountpoint, mount source string and minor number.
_PSEUDO = frozenset(("rootfs", "proc", "sysfs", "tmpfs", "devtmpfs", "devpts", "ramfs", "cgroup",
                     "cgroup2", "securityfs", "pstore", "efivarfs", "bpf", "tracefs", "debugfs",
                     "configfs", "fusectl", "mqueue", "hugetlbfs", "autofs", "nsfs", "binfmt_misc",
                     "rpc_pipefs", "nfsd"))


# Linux uses anonymous superblocks for NFS and the desktop services
# below. They cannot back records or bypass the open-device survey.
# The block-backed FUSE driver has a distinct filesystem type (fuseblk).
_ANONYMOUS = frozenset(("nfs","nfs4","fuse.portal","fuse.gvfsd-fuse"))


def _coverage_gap(proc, mount, full):
    """A chroot can hide every mount from show_mountinfo (fs/proc_namespace.c).

    A complete table for the same namespace at the host root already
    covers this subtree. A different namespace, missing proof, or an
    empty host table must never borrow that conclusion. Only None means
    covered. Describe the first missing proof without logging root paths.
    """
    task = mount.parent
    if not full:
        return "no complete host mount table"
    if (mount.name != "mountinfo" or not task.name.isdecimal()
            or task.parent.name != "task" or not task.parent.parent.name.isdecimal()
            or task.parent.parent.parent != proc):
        return "unrecognised task mount table"
    try:
        before = task.stat()
        namespace = (proc/"self/ns/mnt").stat()
        root = (proc/"self/root").stat()
        other = (task/"root").stat()
        if not os.path.samestat(namespace, (task/"ns/mnt").stat()):
            return "different mount namespace"
        if not os.path.samestat(root, (proc/"1/root").stat()):
            return "PID 1 root differs from the station root"
        if other.st_dev != root.st_dev:
            return "task root on another filesystem"
        if os.path.samestat(other,root):
            return "empty task view at the same root"
        if not os.path.samestat(before,task.stat()):
            return "task changed during observation"
        return None
    except FileNotFoundError:
        task.stat()  # A retired task invalidates this sweep. Start afresh.
        return "task root or namespace evidence missing"


def _uses(mounts, swaps, records, known):
    visible = set()
    previous = None
    full = False

    def record(dev, fs, path):
        nonlocal full
        if path == "/" and mount == swaps.parent/"self/mountinfo":
            full = True
        if dev[0] == 0 and (fs in _PSEUDO or fs in _ANONYMOUS):
            return
        if fs not in _SINGLE or dev not in known:
            raise PermissionError("unresolved mounted filesystem backing %r at %r (%d:%d)" %
                                  (fs, path, *dev))
        visible.add(dev)

    for mount in mounts:
        # Read every task, even within a shared namespace. Only identical
        # adjacent text has already contributed all its uses to this sweep.
        try:
            body = _read(mount, 8 << 20)
        except _Empty as exc:
            gap = _coverage_gap(swaps.parent,mount,full)
            if gap is None:
                continue
            raise _Empty("%s - %s" % (exc,gap)) from None
        if body == previous:
            continue
        previous = body
        try:
            mounted_objects(body, visit=record)
        except (ValueError, PermissionError) as exc:
            raise type(exc)("%s - %s" % (mount, exc)) from None
    if records not in visible:
        raise PermissionError("evidence directory needs a known mounted volume")
    used = {Use(dev, "mount") for dev in visible}
    lines = _read(swaps, 1 << 20).splitlines()
    if not lines or lines[0].split() != ["Filename", "Type", "Size", "Used", "Priority"]:
        raise ValueError("%s - invalid swap inventory" % swaps)
    for line, row in enumerate(lines[1:], 2):
        fields = row.split()
        if (len(fields) != 5 or not fields[0].startswith("/") or fields[1] not in ("partition", "file")
                or not all(re.fullmatch("[0-9]{1,20}", n) for n in fields[2:4])
                or not re.fullmatch("-?[0-9]{1,10}", fields[4])
                or re.search(r"\\(?!040|011|012|134)", fields[0])):
            raise ValueError("%s - incomplete swap inventory at line %d" % (swaps, line))
        name = re.sub(r"\\([0-7]{3})", lambda m: chr(int(m[1], 8)), fields[0])
        dev = swap_device(name, fields[1])
        if dev not in known:
            raise PermissionError("unknown swap backing")
        used.add(Use(dev, "swap"))
    used.add(Use(records, "records"))
    return tuple(sorted(used, key=lambda use: (use.device, use.kind)))


def _backing(records, blocks, edges):
    parents = {b.device: set() for b in blocks}
    roots = {b.device for b in blocks if b.physical}
    for link in edges:
        parents[link.dependent].add(link.backing)
    todo, seen, backing = [records], set(), set()
    while todo:
        node = todo.pop()
        if node in seen:
            continue
        seen.add(node)
        if node in roots:
            backing.add(node)
        elif parents.get(node):
            todo.extend(parents[node])
        else:
            raise PermissionError("evidence lacks a known physical root")
    if not backing:
        raise PermissionError("missing physical evidence backing")
    chain = (records, tuple(block for block in blocks if block.device in seen),
             tuple(link for link in edges if link.dependent in seen))
    return tuple(sorted(backing)), chain


def output_backing(snapshot, fd, backing=backing_device):
    """Bind an open output directory to a mounted chain outside the target."""
    graph = snapshot.graph
    info = os.fstat(fd)
    device = backing(fd)
    if (not stat.S_ISDIR(info.st_mode) or os.get_inheritable(fd)
            or Use(device, "mount") not in graph.uses):
        raise PermissionError("output directory lacks a known mounted volume")
    roots, chain = _backing(device, graph.blocks, graph.edges)
    # Share physical alias, descendant and identity checks with the journal.
    _, identities = _scope(replace(snapshot, backing=roots))
    if backing(fd) != device or not os.path.samestat(info, os.fstat(fd)):
        raise PermissionError("output location changed during observation")
    return info.st_dev, info.st_ino, device, identities, chain


@dataclass(frozen=True, eq=False)
class LinuxView(ObservationOnly):
    drive: Drive
    disk_fd: int
    evidence_fd: int
    mountinfo: Tuple[Path, ...]
    sysfs: Path = Path("/sys")
    swaps: Path = Path("/proc/swaps")
    access: object = None

    def __call__(self, *, between=None):
        drive, target = self.drive, self.drive.target
        if type(self.mountinfo) is not tuple or not self.mountinfo:
            raise PermissionError("no mount namespaces supplied")
        inspect = opened_disk if self.access is None else self.access.opened_disk
        backing = backing_device if self.access is None else self.access.backing_device
        current = inspect(self.disk_fd, drive.path)
        if (not _devnum(drive.device) or not block_unit(target.logical)
                or type(target.blocks) is not int or target.blocks <= 0 or type(target.instance) is not int
                or current.device != drive.device or current.sequence != target.instance
                or current.logical != target.logical or current.size != target.logical * target.blocks
                or current.readonly is not False or target.exclusive is not True):
            raise PermissionError("changed disk, geometry or write scope")
        records = backing(self.evidence_fd)
        nodes = _devices(self.sysfs)
        blocks, edges = _blocks(nodes, current)
        selected = next((b for b in blocks if b.device == current.device), None)
        if (not selected or not selected.physical or target.identity != selected.identity
                or current.sequence != selected.instance):
            raise PermissionError("physical identity differs from opened disk")
        uses = _uses(self.mountinfo, self.swaps, records, set(nodes.values()))
        graph = Topology(blocks, edges, uses, True)
        def confirm():
            # Compare each pass to the original. In particular a removed
            # child could hide a replacement from any subsequent inspection.
            if (backing(self.evidence_fd) != records
                    or _uses(self.mountinfo, self.swaps, records, set(nodes.values())) != uses
                    or _devices(self.sysfs) != nodes
                    or _blocks(nodes, current) != (blocks, edges)
                    or inspect(self.disk_fd, drive.path) != current):
                raise PermissionError("identity or use changed during host observation")

        if between is not None:
            between(graph, confirm)
        # Always close the observation, even after the final task walk.
        # These comparisons cannot establish kernel exclusion.
        confirm()
        roots, chain = _backing(records, blocks, edges)
        return OpenView(target, current.device, drive.namespace, self, graph,
                        roots, observation_only=True, evidence_chain=chain)
