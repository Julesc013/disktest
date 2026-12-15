"""Read-only postcondition for DiskTest's conventional GNU parted scratch GPT.

UEFI 2.9A §5. Accept a deliberately narrow subset. No repair, discovery,
opening by pathname, shell commands or authority to modify a device here.
"""
import hashlib
import os
import struct
import uuid
import zlib

from . import runtime_errors


_HEADER = struct.Struct("<8sIIIIQQQQ16sQIII")
_LINUX = uuid.UUID("0fc63daf-8483-4772-8e79-3d69d8477de4").bytes_le


def inspect(fd, capacity, sector, expected):
    """Validate both complete tables and return only bounded evidence."""
    def require(condition, reason):
        if not condition:
            raise runtime_errors.CheckError("GPT verification failed: " + reason)

    require(sector in (512, 4096) and capacity % sector == 0 and
            68 * sector <= capacity < 2**63, "unsupported geometry")
    last = capacity // sector - 1
    digest = hashlib.sha256()

    def read(lba, size):
        data = os.pread(fd, size, lba * sector)
        require(len(data) == size, "short metadata read")
        digest.update(data)
        return data

    mbr = read(0, sector)
    require(mbr[510:512] == b"\x55\xaa" and mbr[446] == 0 and mbr[450] == 238
            and struct.unpack_from("<II", mbr, 454) == (1, min(last, 0xffffffff))
            and not any(mbr[462:510]), "missing or hybrid protective MBR")

    def table(here, other):
        block = read(here, sector)
        magic, revision, size, crc, reserved, current, alternate, lo, hi, guid, lba, count, width, checksum = _HEADER.unpack_from(block)
        require((magic, revision, size, reserved) == (b"EFI PART", 65536, _HEADER.size, 0)
                and not any(block[size:]), "unsupported header")
        require(zlib.crc32(block[:16] + bytes(4) + block[20:size]) == crc, "header checksum")
        require((current, alternate) == (here, other) and any(guid), "header location or disk ID")
        require(count == 128 and width == 128, "entry geometry")
        blocks = count * width // sector
        require(lba == (2 if here == 1 else last - blocks)
                and 2 + blocks <= lo <= hi < last - blocks, "table bounds")
        data = read(lba, count * width)
        require(zlib.crc32(data) == checksum, "array checksum")
        return lo, hi, guid, data

    primary = table(1, last)
    require(primary == table(last, 1), "primary and backup disagree")
    low, high, identifier, entries = primary
    if expected is None:
        require(not any(entries), "new label is not empty")
    else:
        start, length = expected
        first, final, attributes = struct.unpack_from("<QQQ", entries, 32)
        require(entries[:16] == _LINUX and any(entries[16:32]) and entries[16:32] != identifier
                and not any(entries[128:]), "missing, different or extra partition")
        require(low <= first <= final <= high and not attributes and first * sector == start
                and (final + 1) * sector == start + length, "scratch interval or flags")
        require(entries[56:128] == "primary".encode("utf-16le").ljust(72, b"\0"), "scratch name")
    return {"media_sha256": digest.hexdigest(), "disk_id": identifier.hex(),
            "sector": sector, "capacity": capacity, "scratch": list(expected) if expected else []}
