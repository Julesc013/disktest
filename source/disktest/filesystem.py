"""One temporary GPT, an independently checked ext4 round trip, then cleanup."""
from dataclasses import dataclass, field
import fcntl
import os
from pathlib import Path
import struct
import tempfile
import time
import uuid
import zlib

from . import device, media
from .model import Unsafe
from .command import ready

MIB = 1024 * 1024
FIRST = MIB
PART_BYTES = 64 * MIB
FILE_BYTES = MIB
SIGNATURE_BYTES = 4096
TABLE_BYTES = 128 * 128
CHILD_TIMEOUT = 3.0
CHILD_POLL = 0.05
BLKRRPART = 0x125F  # Linux _IO(0x12, 95)
LINUX_DATA = uuid.UUID("0fc63daf-8483-4772-8e79-3d69d8477de4")


@dataclass(frozen=True)
class Layout:
    size: int
    sector: int
    table_id: uuid.UUID = field(default_factory=uuid.uuid4)
    part_id: uuid.UUID = field(default_factory=uuid.uuid4)

    fs_id: uuid.UUID = field(default_factory=uuid.uuid4)

    def require_own(self, fd):
        require_records(fd, self.parts())

    def require_filesystem(self, fd):
        data = media.read_back(fd, FIRST, SIGNATURE_BYTES)
        # ext4 superblock at byte 1024, s_magic at 56, s_uuid at 104.
        if (len(data) != SIGNATURE_BYTES or data[1080:1082] != bytes((83, 239))
                or data[1128:1144] != self.fs_id.bytes):
            raise Unsafe("Temporary filesystem ownership changed")

    def parts(self):
        """Protective MBR, primary and backup. All returned offsets are bytes."""
        unit = self.sector
        if unit not in (512, 4096) or self.size % unit or self.size < FIRST + PART_BYTES + MIB:
            raise Unsafe("Temporary partition does not fit safely")
        last = self.size // unit - 1
        count = TABLE_BYTES // unit
        mbr = bytearray(unit)
        struct.pack_into("<B3sB3sII", mbr, 446, 0, b"\0\2\0", 0xee,
                         b"\xff"*3, 1, min(last, 0xffffffff))
        mbr[510:512] = b"\x55\xaa"
        entries = bytearray(TABLE_BYTES)
        struct.pack_into("<16s16sQQQ", entries, 0, LINUX_DATA.bytes_le, self.part_id.bytes_le,
                         FIRST // unit, (FIRST+PART_BYTES)//unit - 1, 0)

        def header(here, peer, array):
            record = bytearray(unit)
            struct.pack_into("<8sIIIIQQQQ16sQIII", record, 0,
                             b"EFI PART", 65536, 92, 0, 0, here, peer, 2+count,
                             last-1-count, self.table_id.bytes_le, array, 128, 128,
                             zlib.crc32(entries))
            struct.pack_into("<I", record, 16, zlib.crc32(record[:92]))
            return bytes(record)

        front = bytes(mbr) + header(1, last, 2) + entries
        back = bytes(entries) + header(last, 1, last-count)
        return ((self.size-len(back), back), (0, front))

    def blank(self, fd):
        return all(media.read_back(fd, offset, len(block)) == bytes(len(block))
                   for offset, block in self.parts())


def checked(commands, arguments, **kwargs):
    result = commands.run(arguments, **kwargs)
    if result.code or result.timed_out:
        raise OSError(f"{arguments[0]} failed: {result.err.strip() or result.code}")
    return result.out.strip()


def require_records(fd, expected):
    for offset, block in expected:
        if media.read_back(fd, offset, len(block)) != block:
            raise Unsafe("GPT ownership changed. No format, mount or cleanup authorised.")


def require_clear_signature(fd):
    if media.read_back(fd, FIRST, SIGNATURE_BYTES) != bytes(SIGNATURE_BYTES):
        raise Unsafe("Temporary child signature changed or unreadable. Retain it for review.")


def write_checked(fd, start, data):
    if os.pwrite(fd, data, start) != len(data):
        raise OSError(f"Short metadata write at {start}")


def clear_child(fd):
    zeros = bytes(MIB)
    for offset in range(FIRST, FIRST + PART_BYTES, MIB):
        write_checked(fd, offset, zeros)


def reread(target, commands):
    commands.blocking("Refresh this disk's partition map", fcntl.ioctl, target.fd, BLKRRPART)


def partition_identity(target):
    root = device.node(target.device.dev_id)
    children = device.children(root)
    if not children:
        return None
    if len(children) != 1:
        raise Unsafe("Expected exactly one temporary partition")
    part = children[0]
    if (int((part / "partition").read_text()) != 1
            or int((part / "start").read_text()) * 512 != FIRST
            or int((part / "size").read_text()) * 512 != PART_BYTES):
        raise Unsafe("Kernel partition does not match approved geometry")
    ident = device.read_id(part)
    path = Path("/dev") / part.name
    return path, ident, part.stat().st_ino


def expected_child(target):
    child = partition_identity(target)
    if child is None:
        raise FileNotFoundError("Temporary partition not visible")
    path, ident, _ = child
    if device.pair(path.stat().st_rdev) != ident:
        raise Unsafe("Stale partition node")
    return child


def wait_for_child(target, commands=None):
    """Only the newly requested partition may be late. Do not wait for other disks."""
    deadline = time.monotonic() + CHILD_TIMEOUT
    while True:
        try:
            return expected_child(target)
        except FileNotFoundError as exc:
            if commands:
                commands.poll()
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise Unsafe(f"Temporary partition did not appear — {exc}") from exc
            time.sleep(min(CHILD_POLL, remaining))


def wait_removed(target, original, commands):
    """Wait only for sysfs to retire the same child. Never reissue the erase."""
    start = time.monotonic()
    while True:
        current = partition_identity(target)
        elapsed = time.monotonic() - start
        if current is None:
            commands.log.record("partition-removed", elapsed=elapsed)
            return
        if current != original:
            raise Unsafe("Kernel partition changed during removal")
        if elapsed >= CHILD_TIMEOUT:
            raise Unsafe(f"Original partition {current[0]} remains after {elapsed:.3f} s")
        commands.poll()
        device.confirm_claim(target)
        time.sleep(min(CHILD_POLL, max(0, start + CHILD_TIMEOUT - time.monotonic())))


def check_records(target, expected, child):
    # The two GPT copies can differ while the order replaces one at a time.
    device.confirm_claim(target)
    require_records(target.fd, expected)
    require_clear_signature(target.fd)
    if child and expected_child(target) != child:
        raise Unsafe("Temporary partition changed before cleanup")


def create_partition(target, layout, commands):
    commands.log.say(f"  Create GPT {layout.table_id} and partition {layout.part_id}")
    # Prepare this approved area before exposing an ext4 child. No stale filesystem mounts.
    commands.log.require_debug()
    if commands.stop_requested():
        return None
    device.recheck(target)
    records = layout.parts()
    expected = [(pos, media.read_back(target.fd, pos, len(data))) for pos, data in records]
    if any(len(old) != len(new) for (_, old), (_, new) in zip(expected, records)):
        raise Unsafe("Cannot read both GPT areas before preparation")
    if not ready(commands, device.recheck, target):
        return None
    commands.blocking("Clear the 64 MiB temporary area", clear_child, target.fd, writes=True)
    for index, (start, block) in enumerate(records):
        if not ready(commands, check_records, target, expected, False):
            media.persist(target, commands)
            return None
        commands.log.require_debug()
        commands.blocking(f"Write {len(block):,} GPT bytes at {start:,}",
                          write_checked, target.fd, start, block, writes=True)
        expected[index] = (start, block)
    media.persist(target, commands)
    layout.require_own(target.fd)
    reread(target, commands)
    child = wait_for_child(target, commands)
    target.backing_ids = frozenset({target.device.dev_id, child[1]})
    device.recheck(target)
    layout.require_own(target.fd)
    require_clear_signature(target.fd)
    commands.log.say(f"  Verified   Both table copies and {child[0]}", "ok")
    return child


def verify_child(target, child, fd, layout):
    device.recheck(target)
    layout.require_own(target.claim_fd)
    if child != expected_child(target) or device.pair(os.fstat(fd).st_rdev) != child[1]:
        raise Unsafe("Temporary child changed")
    if device.sequence(fd) != target.device.generation:
        raise Unsafe("Temporary partition belongs to another disk")


def file_check(directory, data, reading, commands):
    name = directory / "DiskTest.bin"
    if reading:
        with name.open("rb", buffering=0) as stream:
            if stream.read(len(data)+1) != data:
                raise Unsafe("Remounted file length or content mismatch")
        commands.log.say(f"  Compared   {len(data):,} bytes after remount", "ok")
        return
    commands.log.say("  Write known temporary file", "action")
    commands.log.require_debug()
    with name.open("xb", buffering=0) as stream:
        if stream.write(data) != len(data):
            raise OSError("Short write to temporary file")
        commands.log.say(f"  Wrote      {len(data):,} known bytes")
        commands.blocking("Flush file", os.fsync, stream.fileno())
    commands.log.say("  Closed     Temporary file")
    directory_fd = os.open(directory, os.O_DIRECTORY)
    try:
        commands.blocking("Flush directory", os.fsync, directory_fd)
    finally:
        os.close(directory_fd)


def mounted_child(target, ident, path):
    mounts = device.inspect_use(target.device).mounts
    if (len(mounts) != 1 or mounts[0].dev_id != ident or mounts[0].path != path
            or device.pair(path.stat().st_dev) != ident):
        raise Unsafe("Unexpected mount source. No file access or unmount authorised.")
    return mounts[0]


def exercise_filesystem(target, child, layout, commands):
    """Retain the order claim while transitioning from raw to filesystem access."""
    if child != expected_child(target):
        raise Unsafe("Temporary partition has changed")
    device.close_raw(target)
    scratch = Path(tempfile.mkdtemp(prefix="mount-", dir=commands.log.root)).resolve()
    fd = -1
    try:
        fd = os.open(child[0], os.O_RDONLY | os.O_NOFOLLOW)
        def before_format():
            verify_child(target, child, fd, layout)
            require_clear_signature(target.claim_fd)

        if not ready(commands, before_format):
            return False
        filesystem_id = str(layout.fs_id)
        ref = f"/proc/self/fd/{fd}"
        commands.log.say(f"  Create ext4 on {child[0]} via {ref}")
        checked(commands, ("mkfs.ext4", "-q", "-U", filesystem_id, "-E",
                           "nodiscard,lazy_itable_init=0,lazy_journal_init=0", ref),
                descriptors=(fd,))
        actual = checked(commands, ("blkid", "-p", "-s", "UUID", "-o", "value", ref),
                         descriptors=(fd,))
        if actual != filesystem_id:
            raise Unsafe("Formatted filesystem identity mismatch")
        commands.log.say(f"  Verified   ext4 UUID {actual}", "ok")
        data = os.urandom(FILE_BYTES)
        def before_mount():
            verify_child(target, child, fd, layout)
            layout.require_filesystem(target.claim_fd)

        for reading in (False, True):
            if not ready(commands, before_mount):
                return True
            commands.log.say("  Remount for comparison" if reading else "  Mount for writing")
            options = "nodev,nosuid,noexec,nodiscard," + ("ro" if reading else "rw")
            checked(commands, ("mount", "-i", "-c", "-t", "ext4", "-o", options, ref, str(scratch)),
                    descriptors=(fd,))
            current = mounted_child(target, child[1], scratch)
            commands.log.say(f"  Verified   {child[0]} mounted at {scratch} (id {current.mount_id})")
            try:
                def before_file():
                    device.recheck(target, mounted=current)
                    layout.require_own(target.claim_fd)
                    layout.require_filesystem(target.claim_fd)

                if ready(commands, before_file):
                    file_check(scratch, data, reading, commands)
            finally:
                # The path alone does not identify which mount would be released.
                device.recheck(target, mounted=current)
                checked(commands, ("umount", "-i", "--", str(scratch)))
            device.recheck(target)
            if scratch.is_mount() or device.pair(scratch.stat().st_dev) == child[1]:
                raise Unsafe("Temporary mount still active")
        return True
    finally:
        if fd >= 0:
            os.close(fd)
        # A failed unmount or an unrecognised object must survive for diagnosis.
        if not scratch.is_mount():
            scratch.rmdir()
        device.acquire_raw(target)


def clean_layout(target, layout, commands, original, formatted=False):
    device.recheck(target)
    if target.fd < 0:
        raise Unsafe("Raw access not recovered after temporary mount")
    if not original:
        commands.log.say("  No confirmed temporary layout. Inspect existing state only.")
        return layout.blank(target.fd) and not device.children(device.node(target.device.dev_id))

    def before_clear():
        device.recheck(target)
        layout.require_own(target.fd)
        if expected_child(target) != original:
            raise Unsafe("Temporary partition changed before cleanup")
        if formatted:
            layout.require_filesystem(target.fd)
        else:
            require_clear_signature(target.fd)

    if not ready(commands, before_clear, cleanup=True):
        return False
    commands.blocking("Remove temporary ext4 and partition contents", clear_child, target.fd, writes=True)
    # After Resume both extents must still match what this order last left there.
    expected = list(layout.parts())
    for index, (start, block) in enumerate(layout.parts()):
        if not ready(commands, check_records, target, expected, original, cleanup=True):
            media.persist(target, commands)
            return False
        cleared = bytes(len(block))
        commands.blocking(f"Clear {len(block):,} GPT / MBR bytes at {start:,}",
                          write_checked, target.fd, start, cleared, writes=True)
        expected[index] = (start, cleared)
    media.persist(target, commands)
    reread(target, commands)
    if not layout.blank(target.fd):
        raise Unsafe("GPT metadata remains")
    wait_removed(target, original, commands)
    if not layout.blank(target.fd):
        raise Unsafe("GPT metadata changed during removal")
    require_clear_signature(target.fd)
    target.backing_ids = frozenset({target.device.dev_id})
    device.recheck(target)
    commands.log.say("  Verified   ext4 signature area, both GPT copies and child removed", "ok")
    return True
