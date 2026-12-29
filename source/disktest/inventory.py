"""Metadata-only discovery. None of these rows is an opened or approved drive.

Read the exported Linux block class, even if direct execution has no provider.
https://www.kernel.org/doc/Documentation/ABI/stable/sysfs-block
https://github.com/torvalds/linux/blob/master/drivers/nvme/host/sysfs.c
https://github.com/linux-nvme/libnvme/blob/master/src/nvme/types.h
"""
from dataclasses import dataclass
import json
import os
from pathlib import Path
from pkgutil import get_data
import stat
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
    sectors_512: Optional[int] = None
    source: str = ""
    namespace_parent: Optional[str] = None
    namespace_id: Optional[int] = None


class _ChangedAttribute(ValueError):
    pass


def _attr(path):
    try:
        expected = path.stat()
        if not stat.S_ISREG(expected.st_mode):
            return None
        with path.open("rb") as stream:
            # A path may point back to the original unit by the time open
            # returns. Verify the file itself before accepting any bytes.
            if not os.path.samestat(expected,os.fstat(stream.fileno())):
                raise _ChangedAttribute("metadata file changed during open")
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


def _object(path, *, attribute=False):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    if attribute and not stat.S_ISREG(info.st_mode):
        raise ValueError("indirect protection attribute")
    return info.st_dev, info.st_ino


def _association(device, unit, details):
    direct = _object(device/"protection_type",attribute=True)
    if details is None:
        return direct, None
    local = unit/"scsi_disk"/unit.name
    link = _object(details)
    directory = _object(local)
    if link is None and directory is None:
        return direct, None
    if directory is None or link is None or details.resolve(strict=True)!=local:
        raise ValueError("foreign or incomplete SCSI class link")
    owner = details/"device"
    if _object(owner) is not None and owner.resolve(strict=True)!=unit:
        raise ValueError("different SCSI logical unit")
    return (direct,link,directory,_object(details/"protection_type",attribute=True),
            _object(details/"protection_mode",attribute=True))


def _observed_protection(device, root, unit):
    # The outer unit can remain stable while the separately exported class
    # changes. Do not retain a type, mode or raw value from a different unit.
    details = _scsi_disk(device,root,unit)
    try:
        before = _association(device,unit,details)
        selected = _protection(device,details)
        mode = _attr(details/"protection_mode") if details is not None else None
        if before == _association(device,unit,details):
            return (*selected,mode)
    except (OSError,RuntimeError,ValueError):
        pass
    return None, None, None, "changed or invalid protection association", None


def protection_type(device, root, path):
    return _observed_protection(device,root,path)[0]


def _observe(node, root, path, instance, nsid, *, attached, block_listed):
    device, queue = node/"device", node/"queue"
    vendor = _attr(device/"vendor")
    model = _attr(device/"model")
    firmware = _first(device, RULES["firmware_fields"])
    protocol, transport = _links(device, root, vendor)
    logical = _number(queue/"logical_block_size")
    physical = _number(queue/"physical_block_size")
    sectors = _number(node/"size")
    size = None if sectors is None else sectors*SECTOR_BYTES
    pi, direct, observed, problem, mode = _observed_protection(device,root,path)
    readonly, rotation = _number(node/"ro"), _number(queue/"rotational")
    zoned = _attr(queue/"zoned")
    issues = []
    if not attached:
        issues.append("no Linux block device for this SCSI unit" if block_listed else "block inventory unavailable")
        instance = logical = physical = sectors = size = readonly = rotation = zoned = None
    parent = None
    if protocol=="nvme" and attached:
        # The disk name and the namespace identifier have different lifetimes.
        # ID zero and the all-namespaces selector never identify one namespace.
        parent = path.name if path is not None else None
        if nsid is None or not 0 < nsid < 0xffffffff:
            nsid = None
            issues.append("NVMe namespace ID unavailable or invalid")
    else:
        nsid = None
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
    if attached and not instance:
        issues.append("attachment sequence unavailable")
    if not protocol:
        issues.append("command protocol unknown")
    return Facts(node.name if attached else "scsi/"+node.name, protocol,transport,vendor,model,firmware,
                 logical,physical,size,pi,readonly,rotation,zoned,instance,tuple(issues),mode,direct,observed,
                 sectors,str(node.relative_to(root)),parent,nsid)


def _attachment(node, attached):
    # Reuse a class name or an address only while the kernel objects still
    # match. Optional diskseq is separate from the identity of a SCSI object.
    unit = _real_device(node)
    entry = node.stat()
    identifier = None
    if unit is not None:
        info = unit.stat()
        identifier = (unit,info.st_dev,info.st_ino)
    number = _number(node/"diskseq" if attached else node/"device/type")
    nsid = None
    if attached and RULES["protocol_by_bus"].get(_bus(node/"device"))=="nvme":
        nsid = _number(node/"nsid")
    return entry.st_dev, entry.st_ino, identifier, number, nsid


def _changed(node, root, attached):
    return Facts(name=node.name if attached else "scsi/"+node.name, source=str(node.relative_to(root)),
                 protocol=None,transport=None,vendor=None,model=None,firmware=None,logical=None,
                 physical=None,size=None,pi=None,readonly=None,rotational=None,zoning=None,instance=None,
                 issues=("attachment changed or inaccessible during inspection, rescan",))


def inventory(sysfs=SYSFS, *, notify=None):
    """No udev waits, discovery subprocesses, device files or health commands."""
    root = Path(sysfs).resolve(strict=True)
    seen, rows = set(), []
    block_listed = False
    for kind in ("block","scsi_device"):
        attached = kind=="block"
        try:
            entries = sorted((root/"class"/kind).iterdir())
        except OSError as exc:
            if not attached and not block_listed:
                raise OSError("Neither block nor SCSI inventory is available") from exc
            if notify is not None and (attached or not isinstance(exc,FileNotFoundError)):
                notify("class/"+kind+" unavailable, inventory may be incomplete")
            continue
        if attached:
            block_listed = True
        for node in entries:
            try:
                if attached and (node/"partition").exists():
                    continue
                start = _attachment(node, attached)
                identifier, number, nsid = start[2:]
                if not attached and (identifier is None or identifier in seen or number not in DISK_TYPES):
                    continue
                path = identifier[0] if identifier is not None else None
                row = _observe(node,root,path,number,nsid,attached=attached,block_listed=block_listed)
                if start == _attachment(node, attached):
                    rows.append(row)
                    if identifier is not None:
                        seen.add(identifier)
                    continue
            except (OSError,_ChangedAttribute):
                pass
            # A mixed row must neither describe a replacement using old facts
            # nor suppress an independently observable SCSI unit.
            rows.append(_changed(node,root,attached))
    return tuple(rows)


def describe(facts):
    summary = "%s  %s via %s  %s %s  firmware %s  %s  logical/physical %s/%s" % tuple(
        "?" if value is None else value for value in
        (facts.name, facts.protocol, facts.transport, facts.vendor, facts.model, facts.firmware,
         amount(facts.size), facts.logical, facts.physical))
    if facts.namespace_parent:
        summary += "  Parent "+facts.namespace_parent
    if facts.namespace_id is not None:
        summary += "  NSID %d" % facts.namespace_id
    if facts.protection_mode:
        summary += "  Linux " + facts.protection_mode
    return summary + "  Metadata only  " + (", ".join(facts.issues) or "live checks still required")


def drive_names(sysfs):
    """Display only. Never open or authorise an object by one of these names."""
    names = {}
    try:
        for row in inventory(sysfs):
            if row.name.startswith(("loop","ram","zram","dm-","scsi/")):
                continue
            details = [row.transport or row.protocol, row.model]
            if row.size:
                details.append(amount(row.size,"B").split(" (")[0])
            names["/dev/"+row.name] = "  ".join(value for value in details if value)
    except (OSError,ValueError):
        pass
    # Either view may be incomplete during hotplug. Keep every whole disk
    # name that we can still resolve, even after a failed attribute read.
    try:
        for entry in (sysfs/"dev/block").iterdir():
            try:
                node = entry.resolve(strict=True)
                if not (node/"partition").exists() and not node.name.startswith(("loop","ram","zram","dm-")):
                    names.setdefault("/dev/"+node.name,"")
            except (OSError,RuntimeError):
                continue
    except OSError:
        pass
    return names
