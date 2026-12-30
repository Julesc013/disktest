"""Linux identity, target-local topology and current-use observations."""
from pathlib import Path
import os
import re
import stat
import time
import uuid

from .model import Device, Mount, Use, Unsafe

SYS = Path("/sys/dev/block")
PROC = Path("/proc")
CRITICAL = {Path(p) for p in ("/", "/home", "/boot", "/boot/efi", "/efi")}


def pair(number):
    return os.major(number), os.minor(number)


def numbers(value):
    major, minor = value.split(":")
    return int(major), int(minor)


def node(dev_id):
    return (SYS / ("%d:%d" % dev_id)).resolve(strict=True)


def optional(path):
    try:
        return path.read_text(errors="replace").strip() or None
    except OSError:
        return None


def values(path):
    return dict(line.split("=", 1) for line in (optional(path) or "").splitlines() if "=" in line)


def resolve(ref):
    name = Path(ref)
    if not name.is_absolute():
        if "/" in ref:
            raise Unsafe("Use one kernel name or an absolute /dev path")
        name = Path("/dev") / name
    path = name.resolve(strict=True)
    if Path("/dev") not in path.parents or not stat.S_ISBLK(path.stat().st_mode):
        raise Unsafe(f"{name} is not a Linux block device")
    ident = pair(path.stat().st_rdev)
    root = node(ident)
    info = values(root / "uevent")
    if (root / "partition").exists() or info.get("DEVTYPE") != "disk":
        raise Unsafe(f"{path} is not a whole disk. Name its parent device")
    props = values(Path("/run/udev/data") / ("b%d:%d" % ident))
    bus = props.get("E:ID_BUS")
    if not bus:
        bus = next((k for k in ("nvme", "mmc", "usb", "sas", "ata", "scsi")
                    if any(part.startswith(k) for part in root.parts)), None)
    hardware = root / "device"
    rotating = optional(root / "queue/rotational")
    medium = {"0": "SSD", "1": "HDD"}.get(rotating)
    seq = optional(root / "diskseq")
    return Device(path, ident, int(seq) if seq else None,
                  optional(root / "wwid") or optional(hardware / "wwid") or props.get("E:ID_WWN"),
                  optional(hardware / "model") or props.get("E:ID_MODEL"),
                  optional(hardware / "serial") or props.get("E:ID_SERIAL_SHORT"),
                  int((root / "size").read_text()) * 512,
                  int((root / "queue/logical_block_size").read_text()),
                  int((root / "queue/physical_block_size").read_text()), medium, bus, str(root))


def read_id(path):
    return numbers((path / "dev").read_text().strip())


def children(path):
    return [p for p in path.iterdir() if (p / "partition").exists()]


def related(dev_id):
    """Visit only partitions, parents and real block dependencies."""
    graph = {}
    todo = [dev_id]
    while todo:
        current = todo.pop()
        if current in graph:
            continue
        root = node(current)
        peers = [root.parent] if (root / "partition").exists() else children(root)
        for side in ("holders", "slaves"):
            directory = root / side
            if directory.exists():
                peers.extend(directory.iterdir())
        ids = frozenset(read_id(p) for p in peers)
        graph[current] = ids
        todo.extend(ids - graph.keys())
    return graph


def unescape(value):
    return re.sub(r"\\([0-7]{3})", lambda m: chr(int(m[1], 8)), value)


def parse_mounts(lines):
    result = []
    for line in lines:
        left, sep, right = line.partition(" - ")
        fields = left.split()
        if not sep or len(fields) < 6 or len(right.split()) < 3:
            raise ValueError("Invalid Linux mount information")
        result.append(Mount(int(fields[0]), numbers(fields[2]), Path(unescape(fields[4])), "station"))
    return tuple(result)


def protect(graph, mounts, boot_ids):
    live = {m.dev_id for m in mounts if m.path in CRITICAL} | set(boot_ids)
    todo = list(live & graph.keys())
    seen = set()
    while todo:
        ident = todo.pop()
        if ident not in seen:
            seen.add(ident)
            todo.extend(graph.get(ident, ()))
    return frozenset(seen)


def active_boot_guids():
    """Read the loader's current ESP and BootCurrent hard-drive device paths only."""
    efivars = Path("/sys/firmware/efi/efivars")
    active = set()
    for field in efivars.glob("LoaderDevicePartUUID-*"):
        text = field.read_bytes()[4:].decode("utf-16-le").strip("\0")
        active.add(str(uuid.UUID(text)))
    for current in efivars.glob("BootCurrent-*"):
        number = int.from_bytes(current.read_bytes()[4:6], "little")
        entry = current.with_name(f"Boot{number:04X}-" + current.name.split("-", 1)[1])
        raw = entry.read_bytes()[4:]
        pos = 6
        while pos + 2 <= len(raw) and raw[pos:pos+2] != b"\0\0":
            pos += 2
        pos += 2
        end = min(len(raw), pos + int.from_bytes(raw[4:6], "little"))
        while pos + 4 <= end:
            size = int.from_bytes(raw[pos+2:pos+4], "little")
            if size < 4 or pos + size > end:
                break
            if raw[pos:pos+2] == b"\x04\x01" and size >= 42 and raw[pos+41] == 2:
                active.add(str(uuid.UUID(bytes_le=raw[pos+24:pos+40])))
            pos += size
    return active


def protected_boot_ids(graph, issues):
    try:
        guids = active_boot_guids()
    except (OSError, ValueError) as exc:
        issues.append(f"Cannot establish current EFI boot identity — {exc}")
        return set()
    active = set()
    if guids:
        for ident in graph:
            part = node(ident)
            if not (part / "partition").exists():
                continue
            props = values(Path("/run/udev/data") / ("b%d:%d" % ident))
            entry = props.get("E:ID_PART_ENTRY_UUID")
            if entry and entry.lower() in guids:
                active.add(ident)
            if not entry and not props:
                issues.append(f"Cannot compare {part.name} with the current boot loader")
    return active


def swap_ids(lines):
    ids = set()
    for line in lines:
        name = unescape(line.split()[0])
        info = os.stat(name)
        ids.add(pair(info.st_rdev if stat.S_ISBLK(info.st_mode) else info.st_dev))
    return ids


def inspect_use(disk):
    issues, conflicts = [], []
    graph = related(disk.dev_id)
    members = frozenset(graph)
    root = node(disk.dev_id)
    # Virtual kernel files often report a length of zero. Always read their contents.
    rows = (PROC / "self/mountinfo").read_text(errors="surrogateescape").splitlines()
    mounts = parse_mounts(rows)
    if not any(m.path == Path("/") for m in mounts):
        issues.append("Cannot identify the current root mount")
    boot = protected_boot_ids(graph, issues)
    # A mount can use an anonymous device number, e.g. btrfs with several members.
    for row, mount in zip(rows, mounts):
        fs, source = row.partition(" - ")[2].split()[:2]
        if fs == "btrfs":
            for member in Path("/sys/fs/btrfs").glob("*/devices/*/dev"):
                if numbers(member.read_text().strip()) in members:
                    conflicts.append("Active btrfs member")
                    if mount.path in CRITICAL:
                        boot.add(disk.dev_id)
        if mount.dev_id not in members and source.startswith("/dev/"):
            try:
                if pair(os.stat(unescape(source)).st_rdev) in members:
                    conflicts.append(f"Active filesystem at {mount.path}")
                    if mount.path in CRITICAL:
                        boot.add(disk.dev_id)
            except OSError:
                pass  # Another device may have disappeared. Its mount ID is still recorded.
    system = protect(graph, mounts, boot)
    swaps = swap_ids((PROC / "swaps").read_text().splitlines()[1:]) & members
    held = frozenset(read_id(p) for ident in members for p in (node(ident) / "holders").glob("*"))
    mounted = tuple(sorted((m for m in mounts if m.dev_id in members),
                           key=lambda m: -len(m.path.parts)))
    for m in mounted:
        if any(n.dev_id not in members and m.path in n.path.parents for n in mounts):
            conflicts.append(f"Other storage mounted below {m.path}")
        if sum(n.path == m.path for n in mounts) > 1:
            conflicts.append(f"Stacked mounts at {m.path}")
    if optional(root / "ro") != "0":
        conflicts.append("Device is read-only or write access cannot be determined")
    if disk.generation is None:
        issues.append("Linux did not provide a disk sequence number")
    return Use(time.monotonic_ns(), members, system, frozenset(swaps), held,
               mounted, tuple(conflicts), tuple(issues))


def prepare(plan, commands):
    raise Unsafe("Physical preparation pending")
