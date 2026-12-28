"""Pure SCSI LOG SENSE decoders for individually captured SAS pages.

The caller must establish the target, selected current values, transfer length
and page support from separately attributable evidence. A supplied byte string
is the exact transferred page after removing only padding proven by transport.
Neither decoder interprets SCSI sense, establishes a media failure, or issues a
drive verdict.

Non-medium scope: Seagate SCSI Commands Reference 100293068J, §5.2.14
(https://www.seagate.com/files/staticfiles/support/docs/manual/Interface%20manuals/100293068j.pdf#page=347).
Its bounded data-counter controls are in §5.2.2.2.2. The wear scope follows
WD Ultrastar SSD400S.B SAS §16.7.11, tables 69–71
(https://documents.westerndigital.com/content/dam/doc-library/en_us/assets/public/western-digital/product/data-center-drives/ultrastar-sas-series/product-manual-ultrastar-ssd400s-b-encrypted-models.pdf#page=114).
T10/08-199r0 table 14 documents the binary-list control convention
(https://www.t10.org/ftp/t10/document.08/08-199r0.pdf#page=13).
"""
from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class Reading:
    page: int
    parameter: int
    status: str
    value: Optional[int] = None
    value_bytes: Optional[int] = None
    control: Optional[int] = None
    saturated: bool = False
    reason: str = ""


class _Malformed(ValueError):
    pass


def _parameters(data, page):
    """Yield complete parameters in wire order. Exhaustion validates the tail."""
    if type(data) is not bytes or len(data) < 4:
        raise _Malformed("Missing complete binary page header")
    if data[0] & 0x7f != page or data[1] != 0:
        raise _Malformed("Wrong page or subpage")
    declared = 4 + int.from_bytes(data[2:4], "big")
    limit = min(len(data),declared)
    offset = 4
    while offset < limit:
        header_end = offset + 4
        if header_end > limit:
            raise _Malformed("Truncated parameter header")
        code = int.from_bytes(data[offset:offset + 2], "big")
        control, length = data[offset + 2:header_end]
        end = header_end + length
        if end > limit:
            raise _Malformed("Parameter ends outside declared page")
        yield code,control,data[header_end:end]
        offset = end
    if declared != len(data):
        raise _Malformed("Truncated page" if declared > len(data) else "Bytes beyond declared page")


def _parameter(data, page, wanted):
    selected = None
    seen = set()
    for code,control,payload in _parameters(data,page):
        if code in seen:
            raise _Malformed("Repeated parameter code")
        seen.add(code)
        if code == wanted:
            selected = control,payload
    return selected


def _decode(data, unsupported, page, parameter, measure):
    if type(unsupported) is not bool or (unsupported and data is not None):
        return Reading(page, parameter, "malformed", reason="Page support and transfer evidence disagree")
    if unsupported:
        return Reading(page, parameter, "unsupported", reason="Caller established page unsupported")
    if data is None:
        return Reading(page, parameter, "unavailable", reason="No transfer evidence")
    try:
        selected = _parameter(data, page, parameter)
        if selected is None:
            return Reading(page, parameter, "absent", reason="Recognised parameter absent")
        status, value, width, saturated = measure(*selected)
    except _Malformed as error:
        return Reading(page, parameter, "malformed", reason=str(error))
    return Reading(page, parameter, status, value, width, selected[0], saturated)


def _count(control, payload):
    # The documented parameter occupies positions 0–255 including its header.
    if control & 0x03 not in (0x00, 0x02) or not 1 <= len(payload) <= 252:
        raise _Malformed("Invalid bounded counter format or length")
    count = int.from_bytes(payload, "big")
    saturated = count == (1 << (8 * len(payload))) - 1
    status = "frozen" if control & 0x80 or saturated else "value"
    return status, count, len(payload), saturated


def uncorrected_blocks(data, page):
    """Seagate 38479J §5.8.1 table 74, parameter 06h on pages 02h/03h/05h.

    https://www.seagate.com/support/disc/manuals/scsi/38479j.pdf#page=121
    """
    if type(page) is not int or page not in (2, 3, 5):
        raise ValueError("expected write, read or verify counter page")
    return _decode(data, False, page, 6, _count)


def non_medium_count(data, *, unsupported=False):
    """Decode the non-medium event count. A frozen count cannot prove stability."""
    return _decode(data, unsupported, 0x06, 0x0000, _count)


def _used(control, payload):
    if control & 0x83 != 0x03 or len(payload) != 4 or any(payload[:3]):
        raise _Malformed("Unsupported endurance parameter format, length or reserved bytes")
    used = payload[3]
    return "value", used, 1, used == 255


ENDURANCE_PAGE = 0x11


def percentage_used(data, *, unsupported=False):
    """Decode the estimate as percent used. A reported 255 denotes saturation."""
    return _decode(data, unsupported, ENDURANCE_PAGE, 0x0001, _used)


def partial_values(data,page):
    """Contradiction checks only. Never a complete page or a new baseline."""
    wanted = 1 if page==ENDURANCE_PAGE else 0 if page==6 else 6
    measure = _used if page==ENDURANCE_PAGE else _count
    try:
        for code,control,payload in _parameters(data,page):
            if code==wanted:
                try:
                    status,value,width,saturated = measure(control,payload)
                except _Malformed:
                    continue
                yield Reading(page,code,status,value,width,control,saturated)
    except _Malformed:
        return


# Seagate 100293068J section 5.2.21, Supported Log Pages (00h/00h).
# A SCSI VERIFY error page is distinct from host-side pattern comparison.
DIRECT_PAGES = frozenset((0, 2, 3, 6, 0x10, 0x18))
VERIFY_PAGE = 5
STATISTICS_PAGE = 0x19


def supported_pages(data):
    if (type(data) is not bytes or len(data) < 5 or data[0] & 0x7f or data[1]
            or int.from_bytes(data[2:4],"big") != len(data)-4):
        raise ValueError("incomplete supported log pages")
    codes = data[4:]
    if (codes != bytes(sorted(set(codes))) or codes[-1] > 0x3f
            or not DIRECT_PAGES.issubset(codes)):
        raise ValueError("inconsistent or missing required SAS log pages")
    return frozenset(codes)


def received_blocks(data):
    """LOG SENSE 19h/00h, General access statistics parameter 0001h.

    Ultrastar 7K6000 SAS 512n, table 111. All target ports, in logical
    blocks. Do not substitute the command count or transmitted blocks.
    """
    selected = _parameter(data, STATISTICS_PAGE, 1)
    if selected is None:
        raise ValueError("missing general access statistics")
    control, raw = selected
    if control != 2 or len(raw) != 64:
        raise ValueError("unsupported or frozen general access statistics")
    count = int.from_bytes(raw[16:24], "big")
    if count == (1 << 64)-1:
        raise ValueError("saturated received-block count")
    return count
