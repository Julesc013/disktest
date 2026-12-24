"""Metadata-only discovery. None of these rows is an opened or approved drive.

Read the exported Linux block class, even if direct execution has no provider.
https://www.kernel.org/doc/Documentation/ABI/stable/sysfs-block
"""
from dataclasses import dataclass
import json
from pathlib import Path
from pkgutil import get_data
from typing import Optional, Tuple

from .geometry import aligned_pair, SECTOR_BYTES, valid_extent
from .progress import amount

RULES = json.loads(get_data(__name__.rpartition(".")[0], "hardware.json"))
DISK_TYPES = frozenset(RULES["disk_peripheral_types"])
ARRAY_NAMES = frozenset(RULES["array_names"])
SYSFS = Path("/sys")
ATTRIBUTE_LIMIT = 4096


def array_reason(vendor, model, aliases=()):
    """Exact names, plus explicit metadata markers. Never match 'Dell EMC' by substring."""
    for label in (vendor, model):
        if not isinstance(label, str):
            continue
        name = label.strip().upper()
        if name in ARRAY_NAMES or name in aliases or any(m in name for m in RULES["array_markers"]):
            return "Array required for " + name
    return None


@dataclass(frozen=True)
class Facts:
    name: str
    protocol: Optional[str]
    transport: Optional[str]
    vendor: Optional[str]
    model: Optional[str]
    firmware: Optional[str]
    logical: Optional[int]
    physical: Optional[int]
    size: Optional[int]
    pi: Optional[int]
    readonly: Optional[int]
    rotational: Optional[int]
    zoning: Optional[str]
    instance: Optional[int]
    issues: Tuple[str, ...]
    protection_mode: Optional[str] = None
    device_pi: Optional[int] = None
    class_pi: Optional[int] = None


def _attr(path):
    try:
        with path.open("rb") as stream:
            data = stream.read(ATTRIBUTE_LIMIT+1)
        if len(data) <= ATTRIBUTE_LIMIT:
            text = data.decode("utf-8").strip()
            if text and text.isprintable():
                return text
    except (OSError, UnicodeError):
        pass
    return None


def _first(node, fields):
    for key in fields:
        value = _attr(node/key)
        if value:
            return value
    return None


def _number(path):
    raw = _attr(path)
    if raw and raw.isascii() and raw.isdecimal() and len(raw) <= 20:
        return int(raw)
    return None


def _bus(node):
    try:
        return (node/"subsystem").resolve().name if (node/"subsystem").is_symlink() else None
    except (RuntimeError, OSError):
        return None


def _links(device, root, vendor):
    bus = _bus(device)
    protocol = RULES["protocol_by_bus"].get(bus)
    if bus == "scsi" and vendor and vendor.upper() == "ATA":
        protocol = "ata"
    transport = _first(device, RULES["transport_fields"])
    if transport:
        return protocol, transport.lower()
    links = RULES["transport_by_bus"]
    try:
        # The PCI controller is also an ancestor of most SAS/SATA disks.
        # Do not report its bus as a disk interface for a SCSI logical unit.
        for parent in device.resolve(strict=True).parents:
            if parent == root:
                break
            if parent.name.startswith("host") and parent.name[4:].isdecimal():
                host_links = {via for kind, via in RULES["transport_by_host_class"].items()
                              if (root/"class"/kind/parent.name).is_dir()}
                if host_links:
                    return protocol, next(iter(host_links)) if len(host_links) == 1 else None
            via = links.get(_bus(parent))
            if via and (via != "pcie" or protocol == "nvme"):
                return protocol, via
    except (RuntimeError, OSError):
        pass
    return protocol, None


def _real_device(node):
    try:
        return (node/"device").resolve(strict=True)
    except (RuntimeError, OSError):
        return None


def _scsi_disk(device, root, path):
    if path is not None and _bus(device) == "scsi":
        return root/"class"/"scsi_disk"/path.name
    return None


def _pi_source(directory):
    if directory is None:
        return None, False
    path = directory/"protection_type"
    value = _number(path)
    if value is not None:
        return value, False
    # Absence permits the other source to speak for itself. An unreadable,
    # empty or malformed attribute is contrary evidence, even beside type 0.
    try:
        path.lstat()
    except FileNotFoundError:
        return None, False
    except OSError:
        pass
    return None, True


def _protection(device, details):
    direct, invalid_device = _pi_source(device)
    observed, invalid_class = _pi_source(details)
    if invalid_class or invalid_device:
        source = "device and scsi_disk" if invalid_class and invalid_device else (
            "device" if invalid_device else "scsi_disk")
        return None, direct, observed, "invalid protection type on "+source
    if direct is not None and observed is not None and direct != observed:
        return None, direct, observed, "conflicting protection types (device %d, scsi_disk %d)" % (direct,observed)
    return observed if observed is not None else direct, direct, observed, None


def protection_type(device, root, path):
    return _protection(device, _scsi_disk(device, root, path))[0]


def _observe(node, root, path, *, attached=True):
    device, queue = node/"device", node/"queue"
    instance = _number(node/"diskseq")
    vendor = _attr(device/"vendor")
    model = _attr(device/"model")
    firmware = _first(device, RULES["firmware_fields"])
    protocol, transport = _links(device, root, vendor)
    logical = _number(queue/"logical_block_size")
    physical = _number(queue/"physical_block_size")
    sectors = _number(node/"size")
    size = None if sectors is None else sectors*SECTOR_BYTES
    details = _scsi_disk(device, root, path)
    pi, direct, observed, problem = _protection(device, details)
    mode = _attr(details/"protection_mode") if details is not None else None
    readonly, rotation = _number(node/"ro"), _number(queue/"rotational")
    zoned = _attr(queue/"zoned")
    issues = []
    if not attached:
        issues.append("no Linux block device for this SCSI unit")
        instance = logical = physical = size = readonly = rotation = zoned = None
    reason = array_reason(vendor, model)
    if reason:
        issues.append(reason)
    if (not aligned_pair(logical, physical) or not size or size % logical
            or not valid_extent(size//logical, logical)):
        issues.append("block geometry unavailable or incompatible")
    if problem:
        issues.append(problem)
    elif pi is None:
        issues.append("unconfirmed protection type")
    elif pi:
        issues.append("protection type %s requires an observed transfer path" % pi)
    if readonly != 0:
        issues.append("read-only" if readonly else "write access unknown")
    if zoned != "none":
        issues.append("zoned queue" if zoned else "zoning unknown")
    if attached and (not instance or instance != _number(node/"diskseq") or path != _real_device(node)):
        issues.append("attachment missing or changed")
    if not protocol:
        issues.append("command protocol unknown")
    return Facts(node.name if attached else "scsi/"+node.name, protocol,transport,vendor,model,firmware,logical,physical,size,pi,
                 readonly,rotation,zoned,instance,tuple(issues),mode,direct,observed)


def inventory(sysfs=SYSFS):
    """No udev waits, discovery subprocesses, device files or health commands."""
    root = Path(sysfs).resolve(strict=True)
    seen, rows = set(), []
    for node in sorted((root/"class"/"block").iterdir()):
        if (node/"partition").exists():
            continue
        path = _real_device(node)
        rows.append(_observe(node,root,path))
        seen.add(path)
    # A drive may answer INQUIRY even when sd cannot expose a block queue.
    # A class address identifies a metadata row only, never a /dev target.
    try:
        entries = sorted((root/"class"/"scsi_device").iterdir())
    except FileNotFoundError:
        entries = ()
    for node in entries:
        path = _real_device(node)
        if path is None or path in seen or _number(node/"device"/"type") not in DISK_TYPES:
            continue
        rows.append(_observe(node,root,path,attached=False))
        seen.add(path)
    return tuple(rows)


def describe(facts):
    summary = "%s  %s via %s  %s %s  firmware %s  %s  logical/physical %s/%s" % tuple(
        "?" if value is None else value for value in
        (facts.name, facts.protocol, facts.transport, facts.vendor, facts.model, facts.firmware,
         amount(facts.size), facts.logical, facts.physical))
    if facts.protection_mode:
        summary += "  Linux " + facts.protection_mode
    return summary + "  Metadata only  " + (", ".join(facts.issues) or "live checks still required")
