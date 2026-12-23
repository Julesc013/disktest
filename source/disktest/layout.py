"""Read-only layout checks on the held provider.

UEFI specification chapter 5, especially tables 5.5 and 5.6.
https://uefi.org/specs/UEFI/2.11/05_GUID_Partition_Table_Format.html
Only the canonical 128 x 128-byte array at each end is decoded. Unsupported
metadata and partial pairs remain unknown. Blank describes these inspected
locations in a known trial image, never the absence of all ownership markers.
"""
from dataclasses import dataclass
import hashlib
import struct
from typing import Tuple
import zlib

from .geometry import ARRAY_BYTES, ENTRY_COUNT, ENTRY_BYTES, MBR_BYTES, array_blocks, block_unit
from .disposable import _DisposableFile
from .model import LayoutState, Span


@dataclass(frozen=True)
class Layout:
    state: LayoutState
    kind: str
    partitions: Tuple[Span, ...] = ()
    fingerprints: Tuple[Tuple[int, bytes], ...] = ()
    slots: Tuple[int, ...] = ()

    @property
    def fingerprint(self):
        if not self.fingerprints:
            return None
        digest = hashlib.sha256()
        for number, data in self.fingerprints:
            digest.update(number.to_bytes(8,"big"))
            digest.update(data)
        return digest.hexdigest()


def _header(raw, own, other, start, first, last, table):
    signature, revision, size, crc, reserved, here, peer, low, high, guid, base, count, width, entries = (
        struct.unpack_from("<8sIIIIQQQQ16sQIII", raw))
    if (signature != b"EFI PART" or revision != 0x10000 or size != 92 or reserved or any(raw[92:])
            or (here, peer, base) != (own, other, start) or not first <= low <= high <= last
            or not any(guid) or count != ENTRY_COUNT or width != ENTRY_BYTES
            or zlib.crc32(raw[:16]+bytes(4)+raw[20:92]) != crc or zlib.crc32(table) != entries):
        return None
    return low, high, guid


def _entries(table, low, high, disk):
    spans = []
    identifiers = {disk}
    for offset in range(0, ARRAY_BYTES, ENTRY_BYTES):
        item = table[offset:offset+ENTRY_BYTES]
        if not any(item):
            continue
        kind, guid, start, end = struct.unpack_from("<16s16sQQ", item)
        if not any(kind) or not any(guid) or guid in identifiers or not low <= start <= end <= high:
            return None
        identifiers.add(guid)
        spans.append((start, end+1, offset//ENTRY_BYTES+1))
    return _map(spans)


def _map(spans):
    """Keep the on-disk slot number even when partitions are out of order."""
    spans.sort()
    if any(left[1] > right[0] for left, right in zip(spans, spans[1:])):
        return None
    return tuple((a, b) for a, b, _ in spans), tuple(slot for _, _, slot in spans)


def _primary(boot, blocks):
    """Only ordinary primary MBR entries. No EBR chain, hybrid or protective labels."""
    extents, active = [], 0
    for slot in range(4):
        entry = boot[446+slot*16:462+slot*16]
        if not any(entry):
            continue
        start, length = struct.unpack_from("<II", entry, 8)
        active += entry[0] == 0x80
        if (entry[0] not in (0, 0x80) or active > 1 or entry[4] in (0, 5, 0x0f, 0x85, 0xee)
                or not start or not length or start+length > min(blocks, 1 << 32)):
            return None
        extents.append((start, start+length, slot+1))
    return _map(extents) if extents else None


def inspect(storage, unit, *, expected=None):
    if (type(storage) is not _DisposableFile or not block_unit(unit)
            or storage.capacity % unit or storage.capacity < 3*unit):
        raise ValueError("unsupported ordinary-file geometry")
    return boundaries(storage.capacity, unit, storage.read, expected=expected)


def boundaries(capacity, unit, read, *, expected=None):
    """Decode bounded endpoint windows on the held provider's read channel."""
    if (type(capacity) is not int or not block_unit(unit)
            or capacity % unit or capacity < 3*unit):
        raise ValueError("unsupported layout geometry")
    blocks = capacity // unit
    count = array_blocks(unit)
    end = blocks-1
    front, back = min(blocks, 2+count), max(0, end-count)
    windows = ((0, front), (back, blocks)) if front <= back else ((0, blocks),)
    sample = {}
    for start, stop in windows:
        raw = read(start*unit, (stop-start)*unit)
        if type(raw) is not bytes or len(raw) != (stop-start)*unit:
            return Layout(LayoutState.UNKNOWN, "short-read")
        for n in range(start, stop):
            offset = (n-start)*unit
            sample[n] = raw[offset:offset+unit]
    boot = sample[0]
    signed = boot[MBR_BYTES-2:MBR_BYTES] == b"\x55\xaa"
    protective = any(boot[450+16*n] == 238 for n in range(4))
    if sample[1][:8] == b"EFI PART" or sample[end][:8] == b"EFI PART" or (signed and protective):
        if (not signed or boot[446] or boot[450] != 238 or any(boot[462:510]) or any(boot[MBR_BYTES:])
                or struct.unpack_from("<II", boot, 454) != (1, min(end, 0xffffffff)) or front >= back):
            return Layout(LayoutState.UNKNOWN, "incomplete-gpt")
        a = b"".join(sample[i] for i in range(2, front))
        b = b"".join(sample[i] for i in range(back, end))
        if any(a[ARRAY_BYTES:]) or any(b[ARRAY_BYTES:]):
            return Layout(LayoutState.UNKNOWN, "gpt-padding")
        a, b = a[:ARRAY_BYTES], b[:ARRAY_BYTES]
        primary = _header(sample[1], 1, end, 2, front, back-1, a)
        backup = _header(sample[end], end, 1, back, front, back-1, b)
        if primary is None or primary != backup or a != b:
            return Layout(LayoutState.UNKNOWN, "inconsistent-gpt")
        extents = _entries(a, *primary)
        if extents is None:
            return Layout(LayoutState.UNKNOWN, "invalid-partitions")
        return Layout(LayoutState.LABELLED, "gpt", extents[0], slots=extents[1])
    if signed:
        primary = _primary(boot, blocks)
        if primary is not None:
            return Layout(LayoutState.LABELLED, "mbr", primary[0], slots=primary[1])
        return Layout(LayoutState.LABELLED, "mbr-signature")
    for n, data in sample.items():
        # Zero is valid only where the settled recipe permits it. A lost
        # sample or pattern can otherwise look like an empty metadata block.
        matches = not any(data) if expected is None else expected(n, data)
        if matches is not True:
            return Layout(LayoutState.UNKNOWN, "unrecognised-content")
    return Layout(LayoutState.BLANK, "blank")
