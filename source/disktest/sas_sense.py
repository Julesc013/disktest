"""Pure SCSI sense observations for the documented fixed and descriptor formats.

Seagate SCSI Commands Reference 100293068J §2.4.1, tables 12–15,
17–18, 21 and 27, describes framing, validity and progress. Sections 3.16
and 3.19 describe the supported READ variants. See
https://www.seagate.com/files/staticfiles/support/docs/manual/Interface%20manuals/100293068j.pdf
T10/05-344r0 (§4.13.2, block commands descriptor) at
https://t10.org/ftp/t10/document.05/05-344r0.pdf#page=34 and T10 ASC/ASCQ
assignments at https://www.t10.org/lists/asc-num.htm.

Provide exactly the transferred bytes. Establish direct-access peripheral
type, target, LUN, generation, command, CHECK CONDITION and live scope
independently at the transport boundary. A reported read error address is one
attributable observation. Later diagnosis decides cause and qualification.
"""
from dataclasses import dataclass
from typing import Optional, Tuple


@dataclass(frozen=True)
class CommandScope:
    target: str
    lun: int
    generation: int
    ticket: int
    peripheral_type: int
    opcode: int
    span: Tuple[int, int]


@dataclass(frozen=True)
class Sense:
    status: str
    format: Optional[str] = None
    timing: Optional[str] = None
    key: Optional[int] = None
    asc: Optional[int] = None
    ascq: Optional[int] = None
    information: Optional[int] = None
    information_bytes: Optional[int] = None
    fixed_flags: int = 0
    progress_numerator: Optional[int] = None
    other_command_signal: bool = False

    @property
    def self_test_active(self):
        """A positive current 04h/09h report. Unknown activity remains unknown."""
        if self.status == "ok" and self.timing == "current" and (self.key, self.asc, self.ascq) == (2, 4, 9):
            return True
        return None


def _descriptor_fields(data, key):
    seen = set()
    position = 8
    information = progress = None
    other_command_signal = False
    while position < len(data):
        body_start = position + 2
        if body_start > len(data):
            raise ValueError("Descriptor header exceeds the declared extent")
        kind, length = data[position:body_start]
        end = body_start + length
        if end > len(data) or kind in seen:
            raise ValueError("Duplicate descriptor or invalid length")
        seen.add(kind)
        body = data[body_start:end]
        if kind == 0x00:
            if length != 10 or body[:2] != b"\x80\x00":
                raise ValueError("Invalid information descriptor")
            information = int.from_bytes(body[2:], "big")
        elif kind == 0x02:
            if length != 6 or not body[2] & 0x80:
                raise ValueError("Invalid sense-key-specific descriptor")
            if key in (0, 2):
                progress = int.from_bytes(body[3:5], "big")
        elif kind == 0x04:
            other_command_signal = True
        elif kind == 0x05:
            if length != 2:
                raise ValueError("Invalid block command descriptor length")
            other_command_signal = other_command_signal or any(body)
        position = end
    return information, progress, other_command_signal


def decode_sense(data):
    """Decode complete fields only, retaining current versus deferred timing."""
    if data is None:
        return Sense("unavailable")
    if type(data) is not bytes:
        return Sense("malformed")
    if len(data) < 1:
        return Sense("incomplete")
    code = data[0] & 0x7f
    if code not in (0x70, 0x71, 0x72, 0x73):
        return Sense("unsupported")
    fixed = code in (0x70, 0x71)
    form = "fixed" if fixed else "descriptor"
    timing = "deferred" if code in (0x71, 0x73) else "current"
    if len(data) < 8:
        return Sense("incomplete", form, timing)
    declared = 8 + data[7]
    if declared > 252 or len(data) > declared:
        return Sense("malformed", form, timing)
    if len(data) < declared or (fixed and len(data) < 14):
        return Sense("incomplete", form, timing)
    if fixed:
        key, flags = data[2] & 0x0f, data[2] & 0xf0
        information = int.from_bytes(data[3:7], "big") if data[0] & 0x80 else None
        progress = None
        if len(data) >= 16 and data[15] & 0x80:
            if len(data) < 18:
                return Sense("incomplete", form, timing)
            if key in (0, 2):
                progress = int.from_bytes(data[16:18], "big")
        return Sense("ok", form, timing, key, data[12], data[13], information,
                     4 if information is not None else None, flags, progress)
    if data[0] & 0x80 or data[1] & 0xf0 or any(data[4:7]):
        return Sense("malformed", form, timing)
    try:
        information, progress, other = _descriptor_fields(data, data[1])
    except ValueError:
        return Sense("malformed", form, timing)
    return Sense("ok", form, timing, data[1], data[2], data[3], information,
                 8 if information is not None else None, progress_numerator=progress,
                 other_command_signal=other)


def _valid_read(scope):
    if (type(scope) is not CommandScope or type(scope.target) is not str or not scope.target
            or type(scope.peripheral_type) is not int or scope.peripheral_type != 0
            or type(scope.opcode) is not int or scope.opcode not in (0x28, 0x88)
            or type(scope.span) is not tuple or len(scope.span) != 2
            or any(type(v) is not int for v in (scope.lun, scope.generation, scope.ticket, *scope.span))
            or scope.lun < 0 or scope.generation < 1 or scope.ticket < 1):
        return False
    start, end = scope.span
    address_bits, count_bits = (32, 16) if scope.opcode == 0x28 else (64, 32)
    return 0 <= start < end <= 2**address_bits and end - start < 2**count_bits


def read_error_address(sense, issued, returned, *, check_condition):
    """Return one reportable LBA only for a current, matched unrecovered READ."""
    if (check_condition is not True or not _valid_read(issued) or not _valid_read(returned)
            or issued != returned or type(sense) is not Sense or sense.status != "ok"
            or sense.timing != "current" or (sense.key, sense.asc, sense.ascq) != (3, 0x11, 0)
            or sense.fixed_flags or sense.other_command_signal or sense.information is None
            or sense.information_bytes not in (4, 8)):
        return None
    start, end = issued.span
    if end <= 2**(8 * sense.information_bytes) and start <= sense.information < end:
        return sense.information
    return None


def read_observation(data, issued, returned, capture, *, lun, check_condition, generation):
    """Translate one scoped response to an observation, never a verdict."""
    from .assessment import Capture, SurfaceEvidence
    from .model import Target

    if (not _valid_read(issued) or type(capture) is not Capture or type(capture.target) is not Target
            or type(lun) is not int or issued.lun != lun or issued.target != capture.target.identity
            or type(capture.target.instance) is not int or issued.generation != capture.target.instance
            or type(capture.sequence) is not int or issued.ticket != capture.sequence
            or type(capture.target.blocks) is not int or issued.span[1] > capture.target.blocks
            or type(generation) is not str or not generation.strip()):
        return None
    address = read_error_address(decode_sense(data), issued, returned, check_condition=check_condition)
    if address is None:
        return None
    return SurfaceEvidence(capture, "medium-fault", (address, address + 1), generation)
