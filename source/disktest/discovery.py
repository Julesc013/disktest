"""Discover a narrow, explicitly profiled direct SAS route without opening disks.

The list can only nominate an attachment for reinspection. Linux caches VPD
pages under the SCSI device. They do not replace a live identity exchange.
https://github.com/torvalds/linux/blob/master/drivers/scsi/scsi_sysfs.c
https://github.com/torvalds/linux/blob/master/Documentation/ABI/stable/sysfs-block
"""
from dataclasses import dataclass, replace
import os
from pathlib import Path
import re
from typing import Tuple
from time import monotonic

from .inventory import array_reason, DISK_TYPES, protection_type
from .geometry import SECTOR_BYTES, aligned_pair, valid_extent
from . import linux_view as host
from .evidence import _open_directory
from .linux_owner import _endpoints, _visible, _retired, _require_fresh_observation, TASK_SETTLE_SECONDS
from .model import Target, LONG_STEPS
from .picker import Drive, Inventory
from .procedure import EXTENDED_SELF_TEST, SHORT_SELF_TEST, FIRMWARE
from .sas_link import require_ports
from .sas_wire import MAX_INQUIRY, SHORT_INQUIRY, VPD_HEADER, _ascii, _designators, _vpd
from .topology import Topology, admissions, physical_key


@dataclass(frozen=True)
class Profile:
    policy: str
    vendor: str
    model: str
    revision: str
    driver: str
    logical: int
    physical: int
    blocks: int
    workloads: Tuple[str, ...]
    diagnostics: Tuple[str, ...] = ()
    media: str = "hdd"
    io_pi: int = 0
    transport: str = "SAS"
    peer: tuple = ()
    single_port: bool = False

    @classmethod
    def observed(cls, sysfs, node, *, policy, workloads, io_pi, diagnostics=(), transport="SAS", peer=(),
                 single_port=False):
        """Freeze this attachment for rechecks. A hardware catalogue is unnecessary.

        The provider independently supplies the protection it can transfer.
        Geometry, model, revision and controller are observed, never defaults.
        """
        observed = _attributes(sysfs, node, (node/"device").resolve(strict=True))
        if observed.pop("pi") != io_pi:
            raise PermissionError("provider cannot confirm the observed protection")
        result = cls(policy=policy, workloads=workloads, diagnostics=diagnostics, io_pi=io_pi,
                     transport=transport, peer=peer, single_port=single_port, **observed)
        result.validate()
        return result

    def validate(self):
        if (any(type(text) is not str or not text or not text.isprintable() or text != text.strip()
                for text in (self.policy, self.vendor, self.model, self.revision, self.driver))
                or type(self.single_port) is not bool
                or type(self.peer) is not tuple or len(self.peer) not in (0,3)
                or self.transport not in ("SAS","SATA") or array_reason(self.vendor,self.model)
                or (self.vendor.upper() == "ATA") != (self.transport == "SATA")
                or (self.transport == "SATA" and (self.media != "hdd" or self.io_pi or self.diagnostics))
                or type(self.media) is not str or self.media not in ("hdd","ssd")
                or type(self.io_pi) is not int or not 0 <= self.io_pi <= 3
                or not aligned_pair(self.logical, self.physical)
                or not valid_extent(self.blocks, self.logical) or self.blocks < 3
                or type(self.workloads) is not tuple or not self.workloads
                or any(type(w) is not str or w not in LONG_STEPS for w in self.workloads)
                or type(self.diagnostics) is not tuple
                or any(type(d) is not str or d not in FIRMWARE for d in self.diagnostics)
                or len(set(self.diagnostics)) != len(self.diagnostics)
                or ("smart" in self.workloads and EXTENDED_SELF_TEST not in self.diagnostics)
                or len(set(self.workloads)) != len(self.workloads)):
            raise PermissionError("unqualified SAS disk profile")


def _page(device, code):
    with (device/("vpd_pg%02x" % code)).open("rb") as f:
        maximum = MAX_INQUIRY if code == 0x83 else SHORT_INQUIRY
        data = f.read(maximum+1)
        if len(data) > maximum:
            raise ValueError("VPD page exceeds the supported command allocation")
        return _vpd(data, code)


def _routes(sysfs, *, only=None):
    routes = {}
    for entry in (sysfs/"class"/"scsi_device").iterdir():
        device = entry/"device"
        if host._scalar(device, "type") not in DISK_TYPES:
            continue
        other = host._wwid(device)
        if not other:
            raise PermissionError("unidentified SAS peer " + entry.name)
        key = physical_key(other)
        if only is not None and key != only:
            continue
        path = device.resolve(strict=True)
        routes.setdefault(key, {})[entry.name] = (path, path.stat().st_ino)
    return routes


def _attributes(sysfs, node, source):
    vendor, model, revision = (host._read(source/key).strip() for key in ("vendor", "model", "rev"))
    driver = host._read(sysfs/"class"/"scsi_host"/("host"+source.name.split(":")[0])/"proc_name").strip()
    logical, physical = (host._scalar(node/"queue", key+"_block_size") for key in ("logical","physical"))
    size = SECTOR_BYTES * host._scalar(node,"size")
    rotation = host._scalar(node/"queue","rotational")
    if not aligned_pair(logical, physical) or not size or size % logical or rotation not in (0, 1):
        raise PermissionError("inconsistent size, queue geometry or media class")
    return dict(vendor=vendor, model=model, revision=revision, driver=driver, logical=logical,
                physical=physical, blocks=size//logical, media="hdd" if rotation else "ssd",
                pi=protection_type(node/"device", sysfs, source))


def candidate(sysfs, node, number, profiles, *, routes=None):
    source = (node/"device").resolve(strict=True)
    address = source.name
    if (not re.fullmatch(r"sd[a-z]+", node.name)
            or not re.fullmatch(r"(?:0|[1-9][0-9]{0,9})(?::(?:0|[1-9][0-9]{0,9})){3}", address)
            or host._scalar(source, "type") or host._read(source/"state") != "running\n"
            or host._scalar(node, "ro") or host._scalar(node,"removable")):
        raise PermissionError("need a fixed online direct-access disk")
    # Linux ABI stable/sysfs-block, queue/zoned. This profile can issue
    # arbitrary writes. Require the same affirmative observation at every
    # owner inventory check, including between chunks of a single ticket.
    if host._read(node/"queue"/"zoned") != "none\n":
        raise PermissionError("direct SAS work requires a regular non-zoned queue")
    serial = _ascii(_page(source, 0x80))
    descriptors = _page(source, 0x83)
    sat = len(profiles) == 1 and type(profiles[0]) is Profile and profiles[0].transport == "SATA"
    unit, ports = _designators(descriptors, require_port=not sat)
    identifier = host._wwid(node)
    if not identifier or physical_key(identifier) != unit:
        raise PermissionError("inconsistent kernel and SAS identifiers")
    peers = (_routes(sysfs, only=unit) if routes is None else routes).get(unit)
    if peers != {address:(source, source.stat().st_ino)}:
        raise PermissionError("ambiguous SCSI logical unit")
    observed = _attributes(sysfs, node, source)
    pi = observed.pop("pi")
    matches = [p for p in profiles if type(p) is Profile and p.io_pi == pi
               and all(getattr(p,k) == v for k,v in observed.items())]
    if len(matches) != 1:
        raise PermissionError("need one matching SAS attachment and verified protection path")
    profile, = matches
    profile.validate()
    if profile.single_port and profile.transport == "SAS" and len(ports) != 1:
        raise PermissionError("dedicated station requires one SAS target port")
    if profile.peer:
        require_ports(profile.transport, profile.peer, ports, unit)
    target = Target(identifier, host._scalar(node,"diskseq"), profile.vendor, profile.media, profile.blocks,
                    profile.logical, pi, True, True, True, io_pi=profile.io_pi,
                    short_self_test_supported=SHORT_SELF_TEST in profile.diagnostics,
                    extended_self_test_supported=EXTENDED_SELF_TEST in profile.diagnostics,
                    model=profile.model, serial=serial, physical=profile.physical)
    drive = Drive(target,number,"/dev/"+node.name,profile.transport,profile.driver,profile.model,serial,"lun-"+address.split(":")[-1])
    size = len(descriptors)+VPD_HEADER
    if size > SHORT_INQUIRY:
        drive = replace(drive, identification_bytes=size)
    return drive, profile, ports


def scan(picker, records, profiles, *, proc=Path("/proc"), sysfs=Path("/sys"), backing=None, reset=None):
    """Use one visible file-table and mount scan across all picker candidates."""
    picker.current = None
    fd = _open_directory(records)
    try:
        deadline = monotonic() + TASK_SETTLE_SECONDS
        while True:
            if reset is not None:
                reset()
            try:
                survey = _survey(fd, profiles, proc, sysfs, backing)
            except OSError as exc:
                if not _retired(proc, exc):
                    raise
                survey = None
            _require_fresh_observation(monotonic(), deadline)
            if survey is not None:
                graph, drives, excluded, nodes = survey
                picker.observed = nodes,graph
                result = picker.refresh(graph, drives)
                picker.current = Inventory(result.rows, tuple(sorted(result.excluded+excluded)))
                return picker.current
    finally:
        os.close(fd)


def _survey(fd, profiles, proc, sysfs, backing):
    if backing is None:
        backing = host.backing_device
    records_dev = backing(fd)
    busy = set()
    visible = _visible(proc, (), (), observed=busy)
    nodes = host._devices(sysfs)
    # A first pass identifies possible whole disks. Revalidate the
    # selected partition numbers and geometry on the opened descriptor.
    blocks, edges = host._blocks(nodes)
    uses = host._uses(visible[1], proc/"swaps", records_dev, set(nodes.values()))
    host._backing(records_dev, blocks, edges)
    graph = Topology(blocks, edges, uses, True)
    lookup = admissions(graph)
    drives, excluded = [], []
    try:
        routes = _routes(sysfs)
    except (ValueError, OSError) as exc:
        # Never infer isolation from a partial peer survey.
        routes, route_error = None, str(exc)
    for node, number in nodes.items():
        if not re.fullmatch(r"sd[a-z]+",node.name):
            continue
        try:
            scope = lookup(number)
            if routes is None:
                raise PermissionError(route_error)
            available = profiles(node,number) if callable(profiles) else profiles
            drive, _, _ = candidate(sysfs, node, number, available, routes=routes)
            endpoints, _ = _endpoints(sysfs,scope,drive.namespace)
            if endpoints & busy:
                raise PermissionError("open disk, partition or command endpoint")
            drives.append(drive)
        except (ValueError, OSError) as exc:
            excluded.append(("/dev/"+node.name, str(exc)))
    if routes is not None and routes != _routes(sysfs):
        raise PermissionError("SCSI routing changed during discovery")
    seen = set()
    final = _visible(proc, (), (), observed=seen)
    if (nodes != host._devices(sysfs) or host._blocks(nodes) != (blocks, edges)
            or records_dev != backing(fd)):
        raise PermissionError("device inventory changed during discovery")
    if visible != final or seen != busy:
        # No drive or approval exists yet. Drop every provisional row and
        # inspect the whole new population, including any late raw opens.
        return None
    if host._uses(final[1], proc/"swaps", records_dev, set(nodes.values())) != uses:
        raise PermissionError("host inventory changed during discovery")
    return graph, drives, tuple(excluded), nodes
