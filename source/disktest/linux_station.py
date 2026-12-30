"""Custody of one direct SAS attachment on a single Linux host.

Linux drivers/scsi/sg.c requires write access for an exclusive generic
open. We hold that descriptor without sending commands through it. The
block descriptor, aliases, mounts and remote link are checked separately.
https://github.com/torvalds/linux/blob/v6.12/drivers/scsi/scsi_transport_sas.c
"""
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from pathlib import Path
import ctypes
import fcntl
import os
import re
import select
import stat

from . import sas_link, sas_wire, sat_capture
from .evidence import _check_file, _open_directory, observer
from .geometry import SECTOR_BYTES
from .inventory import protection_type
from .binding import _same_description
from .linux_owner import _endpoints
from .linux_view import _dev, _number, _read, _scalar
from .sas_capture import confirm_identity, encode_reply, station_digest
from .topology import physical_key


# scsi_transport_sas.c prints a comma-separated bitfield in table order.
SATA_PROTOCOLS = ("sata", "sata, stp", "stp")


@dataclass(frozen=True)
class Attachment:
    unit: tuple
    endpoint: str
    number: tuple
    peer: tuple
    io_pi: int
    protection_mode: str
    attributes: tuple
    protocol: str = ""

    @property
    def transport(self):
        if self.protocol in SATA_PROTOCOLS:
            return "SATA"
        # With no attribute, SAS still requires complete VPD, a matching
        # live target port and SAS transport log at acquisition. An explicit
        # conflicting protocol must never be treated as missing.
        if self.protocol in ("ssp", ""):
            return "SAS"
        raise PermissionError("ambiguous or non-disk SAS target protocol")


def _integrity(root, source):
    """Match sd's transfer mode on this LUN, independent of READ CAPACITY.

    Linux sd.c protection_mode_show reports the host's DIF type after any
    fallback. A DIX-only type 0 path cannot handle a protected medium.
    https://github.com/torvalds/linux/blob/v6.12/drivers/scsi/sd.c
    """
    pi = protection_type(source, root, source)
    if pi not in sas_wire.PROTECTION_CODES.values():
        raise PermissionError("SCSI protection type is unknown")
    direct = source/"protection_type"
    entry = root/"class"/"scsi_disk"/source.name
    local = source/"scsi_disk"/source.name
    attributes = []

    def checked(path):
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode):
            raise PermissionError("indirect protection attribute")
        attributes.append((path,info.st_ino))
        return path

    if os.path.lexists(direct):
        checked(direct)
        if _scalar(source,direct.name) != pi:
            raise PermissionError("contradictory SCSI protection type")
        # Some unprotected units expose only a direct type. Never ignore
        # a partial, broken or contradictory class observation.
        if pi == 0 and not os.path.lexists(entry) and not os.path.lexists(local):
            return pi, "", (), tuple(attributes)
    if entry.resolve(strict=True) != local:
        raise PermissionError("SCSI protection belongs to another attachment")
    checked(local/"protection_type")
    mode = _read(checked(local/"protection_mode"))[:-1]
    allowed = ("dif%d" % pi, "dix%d" % pi) if pi else ("none", "dix0")
    if _scalar(local,"protection_type") != pi or mode not in allowed:
        raise PermissionError("host transfer mode does not match PI type %d" % pi)
    return pi, mode, (local,), tuple(attributes)


def _address(node):
    value = _read(node/"sas_address").rstrip("\n")
    if not re.fullmatch(r"0x5[0-9a-f]{15}", value):
        raise PermissionError("unknown SAS address")
    return "naa."+value[2:]


def attachment(root, device):
    """Require a single host phy directly linked to this SCSI end device."""
    source = (root/"dev"/"block"/("%d:%d" % device)/"device").resolve(strict=True)
    end = source.parent.parent
    port = end.parent
    host = port.parent
    bus = source.name.split(":")[0]
    if (not re.fullmatch(r"[0-9]+", bus) or host.name != "host"+bus
            or not re.fullmatch("port-"+bus+r":[0-9]+",port.name)
            or not re.fullmatch("end_device-"+bus+r":[0-9]+",end.name)):
        raise PermissionError("SAS route is not a direct HBA port")

    def attributes(node, kind):
        path = (root/"class"/kind/node.name).resolve(strict=True)
        if path != node/kind/node.name:
            raise PermissionError("SAS class route changed")
        return path

    links = tuple(port.glob("phy-*"))
    if len(links) != 1 or _scalar(attributes(port,"sas_port"),"num_phys") != 1:
        raise PermissionError("ambiguous SAS port")
    phy = links[0].resolve(strict=True)
    if (phy.parent != host or not re.fullmatch("phy-"+bus+r":[0-9]+",phy.name)
            or (phy/"port").resolve(strict=True) != port):
        raise PermissionError("unrelated initiator phy")
    local = attributes(phy,"sas_phy")
    remote = attributes(end,"sas_device")
    peer = (_address(remote), _address(local), _scalar(local,"phy_identifier"))
    protocols = remote/"target_port_protocols"
    protocol = ""
    if os.path.lexists(protocols):
        protocol = _read(protocols)[:-1]
        if not protocol:
            raise PermissionError("empty target port protocol")
    try:
        generic = tuple((source/"scsi_generic").iterdir())
    except FileNotFoundError as exc:
        raise PermissionError("SCSI generic endpoint unavailable. Check Linux sg support.") from exc
    if len(generic) != 1 or not re.fullmatch("sg[0-9]+",generic[0].name):
        raise PermissionError("need one SCSI generic endpoint")
    sg = generic[0]
    number = _number(_read(sg/"dev").strip())
    pi, mode, extra, attributes = _integrity(root, source)
    unit = tuple((path, path.stat().st_ino) for path in (source, port, phy, sg, *extra))
    if protocol:
        attributes += ((protocols,protocols.lstat().st_ino),)
    return Attachment(unit, "/dev/"+sg.name, number, peer, pi, mode, attributes, protocol)


def _named_generic(fd, path, number):
    named, opened = os.lstat(path), os.fstat(fd)
    return (stat.S_ISCHR(named.st_mode) and stat.S_ISCHR(opened.st_mode)
            and named.st_rdev == opened.st_rdev and _dev(opened.st_rdev) == number
            and os.path.samestat(named, opened))


def _open_generic(path, number):
    info = os.lstat(path)
    if (not re.fullmatch("/dev/sg[0-9]+",path) or not stat.S_ISCHR(info.st_mode)
            or _dev(info.st_rdev) != number):
        raise PermissionError("wrong SCSI generic endpoint")
    fd = os.open(path, os.O_RDWR | os.O_EXCL | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
    try:
        if not os.path.samestat(info, os.fstat(fd)) or not _named_generic(fd, path, number):
            raise PermissionError("command endpoint changed during acquisition")
        return fd
    except BaseException:
        os.close(fd)
        raise


# linux/blkpg.h and block/partitions/core.c bdev_del_partition().
# BLKRRPART scans by opening the disk again. New opens stay denied through
# review. Remove only a checked, superseded kernel slot on the held disk.
_BLKPG = 0x1269
_BLKPG_DEL_PARTITION = 2


class _Partition(ctypes.Structure):
    _fields_ = (("start",ctypes.c_longlong), ("length",ctypes.c_longlong),
                ("pno",ctypes.c_int), ("devname",ctypes.c_char*64), ("volname",ctypes.c_char*64))


class _PartitionRequest(ctypes.Structure):
    _fields_ = (("op",ctypes.c_int), ("flags",ctypes.c_int), ("datalen",ctypes.c_int),
                ("data",ctypes.c_void_p))


def remove_partition(fd, slot):
    if (type(slot) is not int or not 0 < slot < 1 << 31
            or not stat.S_ISBLK(os.fstat(fd).st_mode)):
        raise PermissionError("need the original partition slot on a block device")
    partition = _Partition(pno=slot)
    request = _PartitionRequest(_BLKPG_DEL_PARTITION,0,ctypes.sizeof(partition),ctypes.addressof(partition))
    if fcntl.ioctl(fd, _BLKPG, request) != 0:
        raise PermissionError("unconfirmed kernel partition removal")


def _changes(path):
    # Linux block/stat.html. Fields 7 and 14 use 512-byte units even on
    # 4Kn. Counters are approximate. Absence of excess never proves custody.
    values = _read(path).split()
    if (len(values) not in (11, 15) and len(values) < 17
            or not all(v.isascii() and v.isdecimal() for v in values)):
        raise ValueError("invalid block accounting")
    return int(values[6]), tuple(map(int, values[11:14]))


# linux/inotify.h. Watch the inodes behind the open descriptions, including
# hard links. A writable close can disappear between two /proc observations.
# Never consume an event. Overflow, invalidation or loss also stays readable.
_CLOSE_WRITE = 0x00000008
_CLOSE_NOWRITE = 0x00000010
_OPEN = 0x00000020
_DELETE_SELF = 0x00000400
_MOVE_SELF = 0x00000800


class _WriterWatch:
    """An extra contradiction check. Separate device nodes and ports need their own checks."""

    def __init__(self, stack, disk, generic, peers, records):
        libc = ctypes.CDLL(None, use_errno=True)
        self.fd = libc.inotify_init1(os.O_CLOEXEC | os.O_NONBLOCK)
        if self.fd < 0:
            raise OSError(ctypes.get_errno(), "cannot monitor station writers")
        stack.callback(os.close, self.fd)
        self.pin = os.dup(self.fd)
        stack.callback(os.close, self.pin)
        self.poll = select.poll()
        self.poll.register(self.fd, select.POLLIN)
        def monitor(fd, events):
            path = os.fsencode("/proc/self/fd/%d" % fd)
            if libc.inotify_add_watch(self.fd, path, events | _DELETE_SELF | _MOVE_SELF) < 0:
                raise OSError(ctypes.get_errno(), "cannot monitor the held station scope")

        # The owner already has its descriptors. Another open of a command
        # endpoint contradicts exclusive use even if it closes before the
        # next inventory. Keep read-only image inspection independent.
        command = _OPEN | _CLOSE_NOWRITE | _CLOSE_WRITE
        monitor(disk, _CLOSE_WRITE)
        monitor(generic, command)
        for fd, (_, _, child) in peers.items():
            monitor(fd, command if child is None else _CLOSE_WRITE)
        # Only watch the folder itself. Creating journal files, writing
        # receipts and unrelated changes inside it are expected.
        monitor(records, 0)
        self.check()

    def check(self):
        if (not _same_description(self.fd, self.pin) or self.poll.poll(0)
                or os.get_inheritable(self.fd) or os.get_inheritable(self.pin)):
            raise PermissionError("station use, evidence location or watch changed")


def _peer_node(root, name, number, block):
    kind = "block" if block else "char"
    expected = stat.S_ISBLK if block else stat.S_ISCHR
    device = root/"dev"/kind/("%d:%d" % number)
    node = os.lstat(name)
    if (not expected(node.st_mode) or _dev(node.st_rdev) != number
            or device.resolve(strict=True).name != os.path.basename(name)):
        raise PermissionError("unconfirmed secondary device node")
    return name, node


def _peer_paths(owner):
    """Name only the already reviewed partitions and command endpoints."""
    row, root = owner.row, owner._sysfs
    _, address = _endpoints(root, row.scope, row.drive.namespace)
    for kind, name, _, number in address[-1]:
        if kind == "bsg":
            yield _peer_node(root, "/dev/bsg/"+name, number, False), None
    for number in row.scope.dependants:
        name = (root/"dev"/"block"/("%d:%d" % number)).resolve(strict=True).name
        if not re.fullmatch(re.escape(row.drive.path) + r"[1-9][0-9]*", "/dev/"+name):
            raise PermissionError("unexpected partition node")
        yield _peer_node(root, "/dev/"+name, number, True), number


def _pin_path(stack, path):
    fd = os.open(path, os.O_PATH | os.O_NOFOLLOW | os.O_CLOEXEC)
    stack.callback(os.close, fd)
    return fd


def _pin_peers(stack, owner):
    # O_PATH references the inode without opening another data or command
    # channel. Keep the old partition inodes watched even after removal.
    pins = {}
    for (path, info), child in _peer_paths(owner):
        pins[_pin_path(stack,path)] = path, info, child
    return pins


def _check_peers(pins, scope):
    for fd, (path, info, child) in pins.items():
        if (os.get_inheritable(fd) or not fcntl.fcntl(fd, fcntl.F_GETFL) & os.O_PATH
                or not os.path.samestat(os.fstat(fd), info)):
            raise PermissionError("secondary device reference changed")
        try:
            current = os.lstat(path)
        except FileNotFoundError:
            if child is not None and child not in scope.dependants:
                continue
            raise
        if not os.path.samestat(current, info):
            raise PermissionError("secondary device name changed")


def _protect_devices(stack, disk, generic, scope):
    # The test harness substitutes both descriptors with private files.
    # No file or partial substitution may load a kernel device program.
    block, command = os.fstat(disk), os.fstat(generic)
    if stat.S_ISREG(block.st_mode) and stat.S_ISREG(command.st_mode):
        return None
    if (not stat.S_ISBLK(block.st_mode) or not stat.S_ISCHR(command.st_mode)
            or ("block",_dev(block.st_rdev)) not in scope or ("char",_dev(command.st_rdev)) not in scope):
        raise PermissionError("device scope differs from held descriptors")
    from .device_access import protect
    return protect(stack, scope)


@dataclass(frozen=True)
class Bench:
    """Boot-local administrator scope, independent of the device access guard."""
    path: Path
    address: str
    witness: tuple

    @staticmethod
    def _identity(info):
        _check_file(info)
        return info.st_dev, info.st_ino, info.st_ctime_ns, info.st_size

    @classmethod
    def admit(cls, folder, route):
        try:
            root = _open_directory(folder)
            try:
                fd = os.open("initiators", os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW, dir_fd=root)
            finally:
                os.close(root)
            with os.fdopen(fd, "rb") as source:
                witness = cls._identity(os.fstat(fd))
                data = source.read(4097)
        except OSError as exc:
            raise PermissionError("a private bench initiator list is required") from exc
        address = route.peer[1]
        if len(data) > 4096 or not re.fullmatch(rb"(?:naa\.5[0-9a-f]{15}\n)+", data):
            raise PermissionError("invalid bench initiator list")
        entries = data.splitlines()
        if len(set(entries)) != len(entries) or address.encode("ascii") not in entries:
            raise PermissionError("initiator absent or duplicated in bench scope")
        claimed = cls(folder/"initiators", address, witness)
        claimed.check(route)
        return claimed

    def check(self, route):
        try:
            same = self._identity(self.path.lstat()) == self.witness
        except OSError:
            same = False
        if not same or self.address != route.peer[1]:
            raise PermissionError("bench initiator scope changed")


_NOT_ARMED = object()


class LinuxLease:
    """Never recover a lost open by reacquiring the same name."""
    held = False
    owner = None

    def __init__(self, expected=None, *, dedicated=False, bench=None):
        self.dedicated = dedicated
        self.bench = bench
        self.confirm_cable = None
        self.live_peer = None
        self.expected = expected
        self._reset_observations()

    def _reset_observations(self):
        """An initial inspection or a new hold starts without prior readings."""
        self.counters = self.port_map = self.spare_pool = self.target_errors = None
        self.link_reset = False

    @contextmanager
    def hold(self, drive):
        from .sas_order import SYSFS
        if self.held:
            raise BlockingIOError("station already claimed")
        self.drive, self.pid, self.root = drive, os.getpid(), SYSFS
        self.route = route = attachment(SYSFS, drive.device)
        if ((self.expected is not None and self.expected != route)
                or route.io_pi != drive.target.pi or route.io_pi != drive.target.io_pi):
            raise PermissionError("attachment changed before acquisition")
        if self.dedicated:
            if self.bench is None:
                raise PermissionError("missing bench initiator scope")
            self.bench.check(route)
        self.stat = SYSFS/"dev"/"block"/("%d:%d" % drive.device)/"stat"
        self._reset_observations()
        self.watch = None
        self.observe_changes()
        with ExitStack() as stack:
            self.fd = _open_generic(route.endpoint, route.number)
            stack.callback(os.close, self.fd)
            self.pin = os.dup(self.fd)
            stack.callback(os.close, self.pin)
            # Keep attributes pinned for the lifetime of the lease. A changed
            # timestamp is contrary evidence. A stable one does not prove
            # continuity of driver state. Never rely on inotify for sysfs.
            self.integrity = {}
            for path, inode in route.attributes:
                fd = _pin_path(stack,path)
                info = os.fstat(fd)
                if info.st_ino != inode or not stat.S_ISREG(info.st_mode):
                    raise PermissionError("protection attribute changed before acquisition")
                self.integrity[fd] = info
            self.stack, self.watch = stack, None
            self.access = self._original_access = _NOT_ARMED
            self._lost = False
            self.held = True
            try:
                self.check(drive)
                yield self
            finally:
                self.held, self.owner = False, None
                self.stack = self.watch = None
                self.access = self._original_access = _NOT_ARMED

    def check(self, drive):
        if not self.held or self._lost:
            raise PermissionError("independent SCSI command custody lost")
        try:
            self._verify(drive)
        except BaseException:
            # A station check can run outside the owner's inventory. Once
            # it sees a contradiction a later clean sample cannot repair it.
            self._lost = True
            if self.owner is not None:
                self.owner.revoke()
            raise
        return True

    def _verify(self, drive):
        if self.dedicated:
            self.bench.check(self.route)
        if (self.pid != os.getpid() or drive is not self.drive
                or not _same_description(self.fd, self.pin)
                or os.get_inheritable(self.fd) or os.get_inheritable(self.pin)
                or not _named_generic(self.fd, self.route.endpoint, self.route.number)
                or self.route != attachment(self.root,drive.device)):
            raise PermissionError("independent SCSI command custody lost")
        for fd, before in self.integrity.items():
            now = os.fstat(fd)
            if (not os.path.samestat(before,now) or now.st_ctime_ns != before.st_ctime_ns
                    or os.get_inheritable(fd) or not fcntl.fcntl(fd,fcntl.F_GETFL) & os.O_PATH):
                raise PermissionError("changed protection attribute")
        if self.owner is not None:
            self.watch.check()
            if self.access is not self._original_access:
                raise PermissionError("lost original device control reference")
            if self.access is not _NOT_ARMED and self.access is not None:
                self.access.check()
            _check_peers(self.peers, self.owner.row.scope)

    def observe_changes(self, written=0):
        """Reject contradictions, with no credit carried over to another call."""
        if self.watch is not None:
            self.watch.check()
        try:
            sectors, discard = _changes(self.stat)
        except FileNotFoundError:
            if self.counters is not None:
                raise
            return
        if self.counters is None:
            # Late availability cannot tell us anything about past work.
            self.counters = sectors, discard
            return
        previous, before = self.counters
        if not 0 <= (sectors-previous)*SECTOR_BYTES <= written or discard != before:
            raise PermissionError("unexpected block write, discard or counter reset")
        self.counters = sectors, discard

    def bind(self, owner):
        self.check(owner.row.drive)
        if (self.owner is not None or owner.host_access is not None
                or owner.row.drive.transport != self.route.transport):
            raise PermissionError("cannot bind SAS lease to the selected port")
        sas_link.require_ports(self.route.transport, self.route.peer, owner.ports,
                               physical_key(owner.row.drive.target.identity))
        if self.dedicated and self.route.transport == "SAS" and owner.ports != (self.route.peer[0],):
            raise PermissionError("dedicated SAS orders require a single target port designator")
        self.peers = _pin_peers(self.stack, owner)
        self.watch = _WriterWatch(self.stack, owner.disk_fd, self.fd, self.peers, owner._folder)
        _check_peers(self.peers, owner.row.scope)
        self.owner = owner
        return (self.fd, self.pin, *self.peers, *self.integrity)

    def isolate(self, owner):
        """Apply only after the complete admission survey, before inspection.

        Recheck for pre-existing descriptors after linking. The original
        partition numbers remain protected through removal and final review.
        """
        if owner is not self.owner or self.access is not _NOT_ARMED:
            raise PermissionError("different station owner")
        # Called synchronously on entry to _hold. Its guard has just checked
        # the acquired scope and all locks. Check again after arming below.
        self.access = self._original_access = _protect_devices(
            self.stack,owner.disk_fd,self.fd,owner._scope[1])
        if self.dedicated and self.access is None:
            raise PermissionError("no kernel device access guard for the selected paths")
        owner.check()

    def observe_spare(self, session, ticket, drive):
        from .sas_spare import measure
        self.check(drive)
        if (not self.dedicated or self.owner is None or self.access in (None,_NOT_ARMED)
                or drive.target.media != "ssd" or drive.transport != "SAS"):
            raise PermissionError("missing managed SAS SSD route")
        current, event = measure(self.owner,session,ticket,drive,self.spare_pool)
        self.check(drive)
        self.spare_pool = current
        return event

    def _observe_link_errors(self, page):
        # Dispatch and idle checks can observe a port while the scheduler
        # is waiting to retry an unrelated health command. Counter rollback
        # on any such page breaks continuity for this lease. It only rules
        # out link attribution, never independent work or a drive by itself.
        current = sas_link.link_errors(page)
        if self.target_errors is not None:
            self.link_reset |= current is None or any(
                new < old for old, new in zip(self.target_errors, current))
        self.target_errors = current

    def link_sample(self, scope, sequence, count, *, before=None):
        """Do not rely on an optional HBA statistic for ordinary admission."""
        self.check(self.drive)
        phy = self.route.unit[2][0]
        node = phy/"sas_phy"/phy.name
        def read():
            # The kernel can refresh each attribute separately. Reject
            # conflicting snapshots, unavailable values and integer wrap.
            return tuple(_scalar(node,name) for name in (
                "invalid_dword_count", "running_disparity_error_count",
                "loss_of_dword_sync_count", "phy_reset_problem_count"))
        try:
            host = read()
            if max(host) >= 2**32 or host != read():
                host = None
        except (OSError,ValueError):
            host = None
        if before is not None and self.drive.transport == "SAS" and host is not None:
            # The drive's aggregate counter must not predate a link event.
            # Refresh the target port before reading any health fields.
            reply = before("ports")
            if (not reply.clean or self.port_map is None or
                    sas_link.confirm(reply.payload,self.live_peer or self.route.peer,self.port_map,before,
                                     unit=self.owner.initial.identity.unit_id) != self.port_map):
                raise PermissionError("changed connection before the health measurement")
            self._observe_link_errors(reply.payload)
        self.check(self.drive)
        target = None if self.link_reset else self.target_errors
        return sas_link.LinkSample(scope,sequence,count,host,target)

    def observe_activity(self, scope, sequence, drive, ordinal):
        return self.sample(scope,sequence,drive,ordinal,history=False)[1]

    def _link(self, read):
        sense = read("request-sense")
        ports = read("ports")
        if not ports.clean:
            raise ValueError("SAS port query did not complete cleanly")
        expected = self.live_peer or self.route.peer
        unit = self.owner.initial.identity.unit_id
        # Dedicated direct HBA only. Linux may expose the controller address
        # on each PHY while the disk observes the individual port address.
        # Bind the exact live peer once. Never re-learn it during the order.
        if self.dedicated and self.confirm_cable and self.live_peer is None:
            active, rows = sas_link.survey(ports.payload)
            if len(rows)>2 or active[0]!=expected[0] or active[1]==unit:
                raise PermissionError("Selected target port changed")
            if active!=expected:
                if (self.drive.controller.lower() not in ("mpt2sas","mpt3sas")
                        or active[1][:-1]!=expected[1][:-1]):
                    raise PermissionError("Different SAS initiator")
            if (len(rows)>1 or active!=expected) and not self.confirm_cable(expected,active):
                raise PermissionError("Direct cable not confirmed")
            self.live_peer = expected = active
        current = sas_link.confirm(ports.payload, expected, self.port_map, read,unit=unit)
        if self.dedicated and len(current.ports)!=1 and not self.live_peer:
            raise PermissionError("dedicated station requires a single-port SAS target")
        self._observe_link_errors(ports.payload)
        return sense, current

    def confirm_idle_link(self, read):
        """A closing observation can only confirm an already inspected connection."""
        if self.port_map is None or self.owner.quiet_log is None:
            raise PermissionError("no inspected SAS link or diagnostic history")
        history = read("diagnostics")
        if not history.clean or history.payload != self.owner.quiet_log:
            raise PermissionError("diagnostic history changed before submission")
        sense, current = self._link(read)
        if current != self.port_map or not sense.clean or not sas_link.quiet(sense.payload):
            raise PermissionError("SAS connection or activity changed before submission")

    def sample(self, scope, sequence, drive, ordinal, *, history, before_io=False):
        from .sas_order import ActivityEvent
        self.check(drive)
        if not self.owner or self.owner.recorder is None:
            raise PermissionError("unbound SAS activity observation")
        session = self.owner.binding._session
        expected = session.evidence_scope if session else self.owner.recorder.session
        if (scope != expected or (sequence and (not session or session.active is None
                                                or session.active.sequence != sequence))):
            raise PermissionError("wrong approval or ticket for activity observation")
        if drive.transport == "SATA":
            if not history:
                raise PermissionError("SAT requires an idle and identity pair")
            if not before_io:
                self.owner.check()
            replies = []

            def read(name):
                reply = sas_wire._observe(self.owner,name,sas_wire.COMMAND_TIMEOUT_MS,True)
                replies.append(reply)
                return reply

            trace = observer.get()
            failure = None
            try:
                first = self.owner.initial
                _,_,condition = sat_capture.begin(drive,first.identity.firmware,read,expected=first.identity)
                self.check(drive)
                if condition != first.condition[1:]:
                    raise PermissionError("ATA diagnostic activity changed")
            except (OSError,ValueError) as exc:
                # Losing a SMART read can be transient. Losing a trustworthy
                # identity or seeing foreign activity invalidates the claim.
                if isinstance(exc,(PermissionError,ValueError)):
                    self.owner.revoke()
                failure = str(exc)
                raise
            finally:
                wire = tuple(map(encode_reply,replies))
                if trace is not None and failure is not None:
                    trace.commands.observe(replies)
                    trace.event("sat-station",session=scope,ticket=sequence,ordinal=ordinal,
                                replies=wire,reason=failure)
            return None, ActivityEvent(scope,sequence,drive.target.identity,drive.target.instance,
                                       drive.namespace,ordinal,True,station_digest(wire)),wire,tuple(replies)
        log = failure = None
        received = []

        def read_link(name):
            reply = sas_wire._observe(self.owner,name,sas_wire.COMMAND_TIMEOUT_MS,history)
            received.append(reply)
            return reply

        try:
            # A batch still checks its pinned descriptors around every ioctl.
            # Data commands have a complete, separate pre-dispatch survey.
            if history:
                if not self.owner.command_pins:
                    raise PermissionError("unbound SAS command endpoint")
                if not before_io:
                    self.owner.check()
                log = sas_wire._observe(self.owner,"diagnostics",sas_wire.COMMAND_TIMEOUT_MS,True)
            sense, current = self._link(read_link)
            idle = sense.clean and sas_link.quiet(sense.payload)
            if not history and not idle and not (sense.clean and sas_link.progressing(sense.payload)):
                # A later clean sense must never erase a lost witness or
                # contradict a fault observed during a firmware command.
                raise PermissionError("unresolved SAS activity observation")
            if before_io:
                # Cached VPD and port addresses can stay unchanged when
                # the live unit or its block protection changes. Check the
                # complete identity on the held descriptor before dispatch.
                confirm_identity(drive,self.owner.initial.identity,read_link)
            self.check(drive)
            self.port_map = current
        except (ValueError,OSError) as exc:
            # Missing corroboration, including a lost closing command, must
            # withdraw before diagnostics or a second approval attempt.
            self.owner.revoke()
            failure = str(exc)
            raise PermissionError(failure) from exc
        finally:
            wire = tuple(map(encode_reply,received))
            digest = station_digest(wire)
            trace = observer.get()
            # For a complete idle batch the owner checks history and activity
            # before publishing anything, including the command counters.
            replies = ((log,) if log is not None else ()) + tuple(received)
            if trace is not None and (failure is not None or not history):
                trace.commands.observe(replies)
                trace.event("sas-station", session=scope, ticket=sequence, ordinal=ordinal,
                            replies=wire, evidence=digest, history=encode_reply(log) if log is not None else None,
                            reason=failure)
        return log, ActivityEvent(scope,sequence,drive.target.identity,drive.target.instance,
                             drive.namespace,ordinal,idle,digest), wire, replies
