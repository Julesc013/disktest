"""Linux identity, target-local topology and current-use observations."""
from contextlib import contextmanager
from pathlib import Path
import ctypes
import fcntl
import sys
import os
import re
import stat
import struct
import zlib
import time
import uuid

from . import policy
from .model import Device, Mount, OpenTarget, Use, Unsafe

SYS = Path("/sys/dev/block")
PROC = Path("/proc")
CRITICAL = {Path(p) for p in ("/", "/home", "/boot", "/boot/efi", "/efi")}


def pair(number):
    return os.major(number), os.minor(number)


def numbers(value):
    major, minor = value.split(":")
    return int(major), int(minor)


def real_path(path):
    try:
        return path.resolve(strict=True)
    except RuntimeError as exc:  # Python 3.11–3.12 report symlink loops this way.
        raise Unsafe(f"Cannot resolve device path {path} — {exc}") from exc


def node(dev_id):
    return real_path(SYS / ("%d:%d" % dev_id))


def optional(path):
    try:
        return path.read_text(errors="replace").strip() or None
    except OSError:
        return None


def values(path):
    return dict(line.split("=", 1) for line in (optional(path) or "").splitlines() if "=" in line)


def unit_serial(hardware, bus, props):
    """Compare only unit serials. A USB bridge and a page 83 ID are different identities."""
    if bus == "usb":
        return None
    serial = optional(hardware / "serial")
    if serial:
        return serial
    if bus in ("ata", "nvme", "mmc"):
        return props.get("E:ID_SERIAL_SHORT")
    try:
        page = (hardware / "vpd_pg80").read_bytes()
        if (len(page) >= 4 and page[1] == 0x80
                and len(page) == int.from_bytes(page[2:4], "big") + 4):
            value = page[4:].decode("ascii").strip(" \0")
            if value and value.isprintable():
                return value
    except (OSError, UnicodeError):
        pass
    return props.get("E:ID_SCSI_SERIAL", "").strip() or None


REMOTE = ("FC", "iSCSI", "NVMe-oF")


def attachment(disk):
    """Identify the host path, independently of a bridge's reported drive protocol."""
    path = (disk.controller or "").lower() + "/"
    bus = (disk.transport or "").lower()
    host = re.search(r"/(host[0-9]+)/", path)
    classes = SYS.parent.parent / "class"
    if "/rport-" in path or bus in ("fc", "fibre") or (
            host and present(classes / "fc_host" / host[1])):
        return "FC"
    if re.search(r"/session\d+/", path) or bus == "iscsi":
        return "iSCSI"
    if "/nvme-fabrics/" in path:
        return "NVMe-oF"
    if "/usb" in path or bus == "usb":
        return "USB"
    if "/virtual/" in path:
        return "Virtual"
    if ("/end_device-" in path or "/sas" in path or bus == "sas" or
            (host and (classes / "sas_host" / host[1]).exists())):
        return "SAS"
    if "/nvme" in path or bus == "nvme":
        return "NVMe"
    if "/mmc" in path or bus == "mmc":
        return "MMC"
    if re.search(r"/(ata|ide)\d+/", path):
        return "ATA"
    if "/target" in path or bus == "scsi":
        return "SCSI"
    return "ATA" if bus in ("ata", "sata", "pata", "ide") else "Unknown"


def drive_hints(props):
    """Keep only explicit device-side evidence. Missing bus data cannot imply PATA."""
    link = None
    if props.get("E:ID_ATA_SATA") == "1":
        link = "SATA"
    elif props.get("E:ID_ATA") == "1":
        link = "ATA"
    rpm = props.get("E:ID_ATA_ROTATION_RATE_RPM", "")
    return link, int(rpm) if re.fullmatch(r"[1-9]\d{2,4}", rpm) else None


def unit_id(root, props):
    return optional(root / "wwid") or optional(root / "device/wwid") or props.get("E:ID_WWN")


def resolve(ref):
    name = Path(ref)
    if not name.is_absolute():
        if "/" in ref:
            raise Unsafe("Use one kernel name or an absolute /dev path")
        name = Path("/dev") / name
    path = real_path(name)
    if Path("/dev") not in path.parents or not stat.S_ISBLK(path.stat().st_mode):
        raise Unsafe(f"{name} is not a Linux block device")
    ident = pair(path.stat().st_rdev)
    root = node(ident)
    info = values(root / "uevent")
    if is_partition(root) or info.get("DEVTYPE") != "disk":
        raise Unsafe(f"{path} is not a whole disk. Name its parent device")
    props = values(Path("/run/udev/data") / ("b%d:%d" % ident))
    bus = props.get("E:ID_BUS")
    if any(p.startswith("usb") for p in root.parts):
        bus = "usb"
    if not bus:
        bus = next((k for k in ("nvme", "mmc", "usb", "sas", "ata", "scsi")
                    if any(part.startswith(k) for part in root.parts)), None)
    hardware = root / "device"
    rotating = optional(root / "queue/rotational")
    medium = {"0": "SSD", "1": "HDD"}.get(rotating)
    seq = optional(root / "diskseq")
    return Device(path, ident, int(seq) if seq else None,
                  unit_id(root, props),
                  optional(hardware / "model") or props.get("E:ID_MODEL"),
                  unit_serial(hardware, bus, props),
                  int((root / "size").read_text()) * 512,
                  int((root / "queue/logical_block_size").read_text()),
                  int((root / "queue/physical_block_size").read_text()), medium, bus, str(root),
                  *drive_hints(props))


def read_id(path):
    return numbers((path / "dev").read_text().strip())


def present(path):
    # Path.exists can suppress I/O and permission errors. Only a missing
    # marker or a non-directory sysfs attribute is evidence of absence.
    try:
        path.stat()
    except FileNotFoundError:
        # A dangling class link is evidence of an unresolved host. Treat only
        # a missing directory entry as absent, even during hot removal.
        try:
            path.lstat()
        except FileNotFoundError:
            return False
        raise
    return True


def is_partition(path):
    try:
        return present(path / "partition")
    except NotADirectoryError:
        return False  # A whole disk's children include regular sysfs attributes.


def entries(path):
    """Some sysfs directories are optional. An unreadable directory is not empty."""
    try:
        return list(path.iterdir())
    except FileNotFoundError:
        return []


def children(path):
    return [p for p in path.iterdir() if is_partition(p)]


def related(dev_id):
    """Visit only partitions, parents and real block dependencies."""
    graph = {}
    todo = [dev_id]
    while todo:
        current = todo.pop()
        if current in graph:
            continue
        root = node(current)
        peers = [root.parent] if is_partition(root) else children(root)
        for side in ("holders", "slaves"):
            peers.extend(entries(root / side))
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


def boot_signature(raw, kind):
    if kind == 2 and len(raw) == 16 and any(raw):
        return str(uuid.UUID(bytes_le=raw))
    if kind == 1 and len(raw) >= 4 and any(raw[:4]):
        return "mbr:" + raw[:4].hex()
    raise ValueError("Unresolved boot disk signature")


def active_boot_guids(efivars=None):
    """Read the loader and BootCurrent only. A hard drive node can name an MBR."""
    if efivars is None:
        efivars = Path("/sys/firmware/efi/efivars")
    active = set()
    variables = entries(efivars)
    for field in variables:
        if not field.name.startswith("LoaderDevicePartUUID-"):
            continue
        text = field.read_bytes()[4:].decode("utf-16-le").strip("\0")
        if re.fullmatch(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{2}", text):
            active.add(boot_signature(bytes.fromhex(text[:8])[::-1], 1))
        else:
            active.add(boot_signature(uuid.UUID(text).bytes_le, 2))
    for current in variables:
        if not current.name.startswith("BootCurrent-"):
            continue
        value = current.read_bytes()
        if len(value) != 6:
            raise ValueError("Invalid BootCurrent")
        number = int.from_bytes(value[4:], "little")
        entry = current.with_name(f"Boot{number:04X}-" + current.name.split("-", 1)[1])
        raw = entry.read_bytes()[4:]
        pos = 6
        while pos + 2 <= len(raw) and raw[pos:pos+2] != b"\0\0":
            pos += 2
        pos += 2
        end = pos + int.from_bytes(raw[4:6], "little")
        if end > len(raw):
            raise ValueError("Incomplete current boot entry")
        while pos < end:
            size = int.from_bytes(raw[pos+2:pos+4], "little")
            if size < 4 or pos + size > end:
                raise ValueError("Invalid current boot path")
            if raw[pos:pos+2] == b"\x04\x01":
                if size != 42:
                    raise ValueError("Invalid boot disk path")
                active.add(boot_signature(raw[pos+24:pos+40], raw[pos+41]))
            pos += size
    return active


def boot_matches(fd, unit, size, tokens):
    if any(t.startswith("mbr:") for t in tokens):
        signature = os.pread(fd, 4, 440)
        if len(signature) != 4:
            raise ValueError("Short boot sector")
        if "mbr:" + signature.hex() in tokens:
            return True
    return any(not t.startswith("mbr:") for t in tokens) and bool(tokens & gpt_guids(fd, unit, size))


def same_wwid(left, right):
    def canonical(raw):
        key = re.sub(r"^(?:0x|naa\.|eui\.)", "", (raw or "").strip().lower())
        return key if len(key) >= 8 and key.strip("0-.") else None
    return bool(canonical(left) and canonical(left) == canonical(right))


def peer_identity(root):
    """A retiring peer can still identify the selected unit after losing its number."""
    try:
        ident = read_id(root)
    except (ValueError, OSError):
        ident = None
    props = values(Path("/run/udev/data") / ("b%d:%d" % ident)) if ident else {}
    return ident, unit_id(root, props)


def other_paths(disk):
    if not disk.stable_id:
        return
    for root in entries(Path("/sys/class/block")):
        if root.name == disk.path.name:
            continue
        try:
            if is_partition(root):
                continue
        except OSError:
            pass  # Still check for a matching identifier before dismissing a peer.
        other, identifier = peer_identity(root)
        if other == disk.dev_id or not same_wwid(disk.stable_id, identifier):
            continue
        if other is None:
            raise Unsafe(f"Multiple paths to the same device. Cannot identify {root.name}")
        yield other


def gpt_guids(fd, unit, size):
    """Decode actual GPT entries even on a station without a running udev daemon."""
    found = set()
    entries = []
    if unit not in (512, 4096) or size < 3*unit:
        raise ValueError("Unknown GPT geometry")
    for pos in (unit, size-unit):
        header = bytearray(os.pread(fd, unit, pos))
        if len(header) != unit:
            raise ValueError("Short GPT observation")
        if header[:8] != b"EFI PART":
            continue
        length, crc = struct.unpack_from("<II", header, 12)
        header[16:20] = bytes(4)
        if not 92 <= length <= unit or zlib.crc32(header[:length]) != crc:
            raise ValueError("GPT header checksum mismatch")
        lba, count, stride, expected = struct.unpack_from("<QIII", header, 72)
        total = count*stride
        if not (128 <= stride and 0 < total <= 4*1024*1024 and lba*unit + total <= size):
            raise ValueError("Invalid GPT entry extent")
        block = os.pread(fd, total, lba*unit)
        if len(block) != total or zlib.crc32(block) != expected:
            raise ValueError("GPT entry checksum mismatch")
        entries.append(block)
        for i in range(0, total, stride):
            if any(block[i:i+16]):
                found.add(str(uuid.UUID(bytes_le=block[i+16:i+32])))
    if len(entries) == 2 and entries[0] != entries[1]:
        raise ValueError("Contradictory GPT copies")
    if not entries and os.pread(fd, 1, 450) == b"\xee":
        raise ValueError("Protective MBR without readable GPT")
    return found


def protected_boot_ids(graph, issues, guids=None):
    active = set()
    try:
        if guids is None:
            guids = active_boot_guids()
        if not guids:
            return active
        for ident in graph:
            root = node(ident)
            if is_partition(root):
                continue
            name = values(root / "uevent")["DEVNAME"]
            unit = int((root / "queue/logical_block_size").read_text())
            size = int((root / "size").read_text()) * 512
            with (Path("/dev") / name).open("rb", buffering=0) as source:
                if pair(os.fstat(source.fileno()).st_rdev) != ident:
                    raise ValueError("Boot observation changed identity")
                if boot_matches(source.fileno(), unit, size, guids):
                    active.add(ident)
    except (OSError, KeyError, ValueError) as exc:
        issues.append(f"Cannot establish current EFI boot identity — {exc}")
    return active


def swap_ids(lines):
    ids = set()
    for line in lines:
        name = unescape(line.split()[0])
        info = os.stat(name)
        ids.add(pair(info.st_rdev if stat.S_ISBLK(info.st_mode) else info.st_dev))
    return ids


def active_swaps(issues):
    # A swap entry can retire between reading /proc/swaps and stat(). Take
    # one fresh snapshot. Never infer that a still-unresolved entry is safe.
    for attempt in range(2):
        try:
            rows = (PROC / "swaps").read_text(errors="surrogateescape").splitlines()
            if not rows or not rows[0].startswith("Filename"):
                raise ValueError("unrecognised swap table")
            return swap_ids(rows[1:])
        except (OSError, ValueError, IndexError) as exc:
            if attempt:
                issues.append(f"Cannot establish active swap backing — {exc}")
    return set()


def indirect_mounts(rows, mounts):
    """Match anonymous mount IDs and multi-device filesystems once per observation."""
    extra, groups = {}, None
    for row, mount in zip(rows, mounts):
        fs, source = row.partition(" - ")[2].split()[:2]
        mounted = None
        if source.startswith("/dev/"):
            try:
                mounted = pair(os.stat(unescape(source)).st_rdev)
            except OSError:
                pass  # A retired source name does not invalidate an observed mount ID.
            if mounted and mounted != mount.dev_id:
                extra.setdefault(mounted, set()).add(mount.path)
        if fs == "btrfs":
            if groups is None:
                base = SYS.parent.parent / "fs/btrfs"
                groups = [{read_id(d) for d in entries(group/"devices")}
                          for group in entries(base)]
            for members in groups:
                for member in members:
                    paths = extra.setdefault(member, set())
                    if mounted in members or mount.dev_id in members:
                        paths.add(mount.path)
    return extra


def indirect_use(extra, graph, boot):
    issues = []
    for member in graph.keys() & extra.keys():
        paths = extra[member]
        if paths & CRITICAL:
            boot.add(member)
        if paths:
            issues.append("Active filesystem at " + ", ".join(map(str, sorted(paths))))
        else:
            issues.append("Active btrfs member. Resolve all mounts before testing")
    return issues


def inspect_use(disk):
    issues, conflicts = [], []
    graph = related(disk.dev_id)
    for alias in other_paths(disk):
        graph.update(related(alias))
        conflicts.append(f"Multiple paths to the same device including {alias}. Use an exclusive unit.")
    members = frozenset(graph)
    if attachment(disk) in REMOTE:
        conflicts.append("Remote storage needs external single-writer ownership evidence")
    root = node(disk.dev_id)
    # Virtual kernel files often report a length of zero. Always read their contents.
    rows = (PROC / "self/mountinfo").read_text(errors="surrogateescape").splitlines()
    mounts = parse_mounts(rows)
    if not any(m.path == Path("/") for m in mounts):
        issues.append("Cannot identify the current root mount")
    boot = protected_boot_ids(graph, issues)
    conflicts.extend(indirect_use(indirect_mounts(rows, mounts), graph, boot))
    system = protect(graph, mounts, boot)
    swaps = active_swaps(issues) & members
    held = frozenset(read_id(p) for ident in members for p in entries(node(ident) / "holders"))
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


def require_same_use(disk, expected, mounts):
    current = inspect_use(disk)
    reasons = policy.use_issues(current)
    if current.mounts != mounts:
        reasons.append("mounts changed to " + (", ".join(
            f"{m.path} (id {m.mount_id})" for m in current.mounts) or "none"))
    if current.backing_ids != expected.backing_ids:
        reasons.append(f"backing devices changed to {sorted(current.backing_ids)}")
    if reasons:
        raise Unsafe(f"Active use or mount identity changed for {disk.path}. "
                     + ". ".join(reasons) + ". Review again.")


def release_mounts(target, expected, commands):
    disk = target.device
    pending = expected.mounts
    while True:
        commands.preparing()
        if not same_target(disk, target.claim_fd):
            raise Unsafe("Disk changed during preparation. Check mounts already released.")
        require_same_use(disk, expected, pending)
        check_writers(expected.backing_ids)
        if not pending:
            return
        if commands.interrupted or commands.waiting:
            continue  # Resume repeats the mount and writer checks.
        mount = pending[0]
        reply = commands.run(("umount", "-i", "--", str(mount.path)), writes=True)
        if reply.code or reply.timed_out:
            raise Unsafe(f"Cannot release {mount.path}. Close active users and review again.")
        commands.log.say(f"  Released   {mount.path}", "ok")
        pending = pending[1:]


BLKGETDISKSEQ = 0x80081280  # Linux _IOR(0x12, 128, __u64)
CLONE_NEWNS = 0x00020000


def sequence(fd):
    return int.from_bytes(fcntl.ioctl(fd, BLKGETDISKSEQ, bytes(8)), sys.byteorder)


def same_target(device, fd):
    info = os.fstat(fd)
    if not stat.S_ISBLK(info.st_mode) or pair(info.st_rdev) != device.dev_id:
        return False
    seq = sequence(fd)
    return (seq == device.generation and resolve(str(device.path)) == device
            and os.lseek(fd, 0, os.SEEK_END) == device.capacity_bytes)


def check_writers(ids):
    """Ignore unrelated vanished fd entries. Reject an observed writable alias."""
    for task in PROC.iterdir():
        if not task.name.isdecimal() or task.name == str(os.getpid()):
            continue
        try:
            files = list((task / "fd").iterdir())
        except (FileNotFoundError, ProcessLookupError):
            continue
        for entry in files:
            try:
                if not os.readlink(entry).startswith("/"):
                    continue
                status = entry.stat()
                if stat.S_ISBLK(status.st_mode) and pair(status.st_rdev) in ids:
                    info = (task / "fdinfo" / entry.name).read_text()
                    flags = next((s[6:].strip() for s in info.splitlines() if s.startswith("flags:")), "")
                    if not flags or int(flags, 8) & os.O_ACCMODE:
                        raise Unsafe(f"Competing writer on target — process {task.name}")
            except (FileNotFoundError, ProcessLookupError):
                continue


def confirm_claim(target):
    if not same_target(target.device, target.claim_fd):
        raise Unsafe("Disk changed after approval")
    check_writers(target.backing_ids)


def recheck(target, *, mounted=None):
    confirm_claim(target)
    use = inspect_use(target.device)
    reasons = policy.use_issues(use)
    if use.backing_ids != target.backing_ids:
        reasons.append(f"backing devices changed to {sorted(use.backing_ids)}")
    if use.mounts != ((mounted,) if mounted else ()):
        reasons.append("unexpected mount state — " +
                       (", ".join(f"{m.path} (id {m.mount_id})" for m in use.mounts) or "no expected mount"))
    if reasons:
        raise Unsafe("Active target use changed. " + ". ".join(reasons) + ". No further writes.")


def acquire_raw(target):
    if target.fd != -1:
        raise Unsafe("Raw descriptor already held")
    recheck(target)
    fd = os.open(target.device.path, os.O_RDWR | os.O_EXCL | os.O_NOFOLLOW)
    try:
        if not same_target(target.device, fd):
            raise Unsafe("Exclusive open returned a different device")
        target.fd = fd
    except BaseException:
        os.close(fd)
        raise


def close_raw(target):
    if target.fd >= 0:
        fd, target.fd = target.fd, -1
        os.close(fd)


def private_mounts(commands):
    libc = ctypes.CDLL(None, use_errno=True)
    if libc.unshare(CLONE_NEWNS):
        raise OSError(ctypes.get_errno(), "Cannot isolate the order's mount namespace")
    if commands.run(("mount", "--make-rprivate", "/")).code:
        raise Unsafe("Cannot isolate temporary mount propagation")


@contextmanager
def prepare(plan, commands):
    from . import health
    disk = plan.device
    if os.geteuid() != 0:
        raise Unsafe("Physical work requires administrator access. Run this local copy with sudo.")
    if pair(commands.log.root.stat().st_dev) in plan.use.backing_ids:
        raise Unsafe("Choose a log directory outside the selected device")
    claim = os.open(disk.path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    target = OpenTarget(disk, -1, claim, (0, disk.capacity_bytes), plan.use.backing_ids)
    try:
        try:
            fcntl.flock(claim, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise Unsafe(f"Another session holds {disk.path}. No mounts released.") from exc
        if not same_target(disk, claim):
            raise Unsafe("Disk changed before preparation")
        health.confirm_unit(plan, commands)
        release_mounts(target, plan.use, commands)
        if plan.layout:
            private_mounts(commands)
        acquire_raw(target)
        recheck(target)
        commands.log.say("  Confirmed   Original disk, unmounted, exclusive raw access", "ok")
        yield target
    finally:
        try:
            close_raw(target)
        finally:
            os.close(claim)
