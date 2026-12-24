"""ATA behind a SCSI translation layer, using ACS Device Statistics.

Page offsets, masks and field widths follow ACS log 04h as decoded by
https://github.com/smartmontools/smartmontools/blob/master/smartmontools/ataprint.cpp
The transport sector stays 512 bytes even on a 4Kn disk.
"""
from dataclasses import dataclass

SECTOR = 512
# Page, offset and width. Values count logical sectors or events, never bytes.
STATISTICS = {
    "remapped": (3, 0x20, 4),
    "pending": (3, 0x38, 4),
    "uncorrected": (4, 0x08, 4),
    "crc": (6, 0x18, 4),
    "written": (1, 0x18, 6),
    "resets": (1, 0x08, 4),
}
PAGES = tuple(sorted({page for page, _, _ in STATISTICS.values()}))
VALID_RAW = 0xc0
SUPPORTS_NOTIFICATION = 0x10


@dataclass(frozen=True)
class Statistics:
    remapped: int
    pending: int
    uncorrected: int
    crc: int
    written: int
    resets: int


def _uint(raw, offset, width):
    return int.from_bytes(raw[offset:offset+width], "little")


def statistics(pages):
    if type(pages) is not tuple or len(pages) != len(PAGES):
        raise ValueError("incomplete ATA statistics capture")
    by_page = dict(zip(PAGES, pages))
    for number, raw in by_page.items():
        if (type(raw) is not bytes or len(raw) != SECTOR or raw[2] != number
                or _uint(raw, 0, 2) in (0, 65535)):
            raise ValueError("invalid ATA statistics page")
    values = {}
    for name, (number, offset, width) in STATISTICS.items():
        data = by_page[number]
        # Never interpret invalid, normalised or alerted fields as a zero.
        if (data[offset+7] & ~SUPPORTS_NOTIFICATION != VALID_RAW
                or any(data[offset+width:offset+7])):
            raise ValueError("missing or ambiguous ATA statistic " + name)
        values[name] = _uint(data, offset, width)
    return Statistics(**values)
