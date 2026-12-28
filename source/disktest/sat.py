"""ATA behind a SCSI translation layer, using ACS Device Statistics.

Page offsets, masks and field widths follow ACS log 04h as decoded by
https://github.com/smartmontools/smartmontools/blob/master/smartmontools/ataprint.cpp
The transport sector stays 512 bytes even on a 4Kn disk.
"""
from dataclasses import dataclass
from types import MappingProxyType

from .inventory import array_reason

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


def statistics_page(number, data):
    """Validate the fields already returned even if a later page is lost."""
    if (type(data) is not bytes or len(data) != SECTOR or data[2] != number
            or number not in PAGES or _uint(data, 0, 2) in (0, 65535)):
        raise ValueError("invalid ATA statistics page")
    values = {}
    for name, (page, offset, width) in STATISTICS.items():
        if page != number:
            continue
        # Never interpret invalid, normalised or alerted fields as a zero.
        if (data[offset+7] & ~SUPPORTS_NOTIFICATION != VALID_RAW
                or any(data[offset+width:offset+7])):
            raise ValueError("missing or ambiguous ATA statistic " + name)
        values[name] = _uint(data, offset, width)
    return values


def statistics(pages):
    if type(pages) is not tuple or len(pages) != len(PAGES):
        raise ValueError("incomplete ATA statistics capture")
    values = {}
    for number, raw in zip(PAGES, pages):
        values.update(statistics_page(number,raw))
    return Statistics(**values)


# SAT ATA PASS-THROUGH (16), limited to fixed observations. SMART RETURN
# STATUS needs CK_COND and no data buffer. Other commands use PIO data in.
COMMANDS = MappingProxyType({
    "identify": (bytes.fromhex("85080e0000000100000000000000ec00"), SECTOR),
    "smart": (bytes.fromhex("85080e00d000010000004f00c200b000"), SECTOR),
    "status": (bytes.fromhex("85062000da00000000004f00c200b000"), 0),
    **{"log-%d" % page: (bytes.fromhex("85090e00000001000400%02x0000002f00" % page), SECTOR)
       for page in PAGES},
})


@dataclass(frozen=True)
class Identity:
    serial: str
    firmware: str
    model: str
    wwn: str
    blocks: int
    logical: int
    physical: int
    rpm: int


def _swap(data):
    value = bytearray(data)
    value[::2], value[1::2] = data[1::2], data[::2]
    return bytes(value)


def _text(data):
    text = _swap(data).decode("ascii").strip(" ")
    if not text or not text.isprintable():
        raise ValueError("missing ATA identification text")
    return text


def _checked(raw):
    if type(raw) is not bytes or len(raw) != SECTOR or sum(raw) & 255:
        raise ValueError("invalid ATA sector or checksum")


def identity(drive, firmware, raw):
    _checked(raw)
    # ACS IDENTIFY DEVICE words 0, 82–85, 100–103, 106, 108–111, 117–118, 217, 255.
    # Word 0 bit 2 marks an incomplete reply. Security status word 128
    # bit 2 means locked. Bit 3 only freezes changes to security settings.
    if (raw[510] != 0xa5 or _uint(raw, 0, 2) & 0x8084 or raw[256] & 4
            or _uint(raw, 166, 2) & 0xc400 != 0x4400
            or _uint(raw, 168, 2) & 0xc120 != 0x4120
            or not raw[164] & raw[170] & 1):
        raise ValueError("need checked ATA identity, LBA48, WWN, GPL and active SMART")
    geometry = _uint(raw, 212, 2)
    exponent = geometry & 15
    if geometry & 0xc000 != 0x4000 or bool(geometry & 0x2000) != bool(exponent):
        raise ValueError("inconsistent ATA sector geometry")
    logical = SECTOR
    if geometry & 0x1000:
        logical = 2 * _uint(raw, 234, 4)
        if logical <= SECTOR:
            raise ValueError("invalid extended ATA sector length")
    result = Identity(_text(raw[20:40]), _text(raw[46:54]), _text(raw[54:94]),
                      "naa." + _swap(raw[216:224]).hex(), _uint(raw, 200, 8),
                      logical, logical << exponent, _uint(raw, 434, 2))
    # libata-scsi.c ata_scsiop_inq_std exposes the first 16 model
    # bytes and the last four firmware bytes unless the latter are blank.
    product = _swap(raw[54:70]).decode("ascii").strip(" ")
    revision = _swap(raw[50:54] if raw[50:54] != b"    " else raw[46:50]).decode("ascii").strip(" ")
    target = drive.target
    if (drive.transport != "SATA" or result.serial != drive.serial or drive.model != product
            or array_reason(target.brand,result.model) or result.wwn != target.identity
            or firmware not in (result.firmware, revision)
            or result.blocks != target.blocks or not 0 < result.blocks < 1 << 48
            or (logical, result.physical) != (target.logical, target.physical)
            or not 0x401 <= result.rpm < 0xffff):
        raise PermissionError("ATA identity, capacity or media differs from inventory")
    return result


def self_test(raw):
    _checked(raw)
    if _uint(raw, 0, 2) in (0, 65535):
        raise ValueError("invalid SMART data revision")
    return raw[363]


def threshold_met(sense):
    # Descriptor format, RECOVERED ERROR, ATA PASS THROUGH INFORMATION
    # AVAILABLE, one non-extended ATA return descriptor. A generic CHECK
    # CONDITION or an absent register pair must never become a healthy sample.
    if (type(sense) is not bytes or len(sense) != 22
            or sense[:12] != bytes.fromhex("7201001d0000000e090c0000")
            or sense[21] & 0xe9 != 0x40):
        raise ValueError("invalid SMART status descriptor")
    registers = sense[17], sense[19]
    if registers not in ((0x4f, 0xc2), (0xf4, 0x2c)):
        raise ValueError("unrecognised SMART return registers")
    return registers == (0xf4, 0x2c)
