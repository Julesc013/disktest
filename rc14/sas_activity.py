"""Offline SAS activity adapter. No command submission or device access.

One deliberately narrow page-10h profile based on Seagate, SCSI Commands
Reference Manual 100293068J, sections 3.46 and 5.2.18, tables 340–342.
https://www.seagate.com/files/staticfiles/support/docs/manual/Interface%20manuals/100293068j.pdf#page=361
The caller supplies exact current-value transfers, independently confirmed
actor quiescence and positive command acceptance. A log is not an idle probe.
"""
from dataclasses import dataclass
from typing import Optional

from .assessment import Capture, _capture_valid
from .model import Report, SelfTestOutcome, SelfTestReceipt
from .procedure import EXTENDED_SELF_TEST
from .sas_sense import decode_sense


@dataclass(frozen=True)
class Result:
    code: int
    result: int
    segment: int
    hours: int
    address: Optional[int]
    key: int
    asc: int
    ascq: int
    vendor: int


def results(data):
    """Return the newest first or None for an incomplete or unrecognised page."""
    if (type(data) is not bytes or len(data) != 404 or data[0] & 0x7f != 0x10
            or data[1:4] != b"\x00\x01\x90"):
        return None
    records = []
    for number in range(1, 21):
        pos = 4 + (number - 1) * 20
        row = data[pos:pos+20]
        if not any(row):
            return None if any(data[pos:]) else tuple(records)
        if (int.from_bytes(row[:2], "big") != number or row[2] & 0x83 != 3
                or row[3] != 16 or row[4] & 0x10 or row[16] & 0xf0):
            return None
        code, result = row[4] >> 5, row[4] & 15
        hours = int.from_bytes(row[6:8], "big")
        address = int.from_bytes(row[8:16], "big")
        if address == (1 << 64) - 1:
            address = None
        if (code not in (0, 1, 2, 5, 6) or 8 <= result < 15
                or (result == 15 and (number != 1 or hours))
                or (result == 0 and (address is not None or any(row[16:19])))):
            return None
        records.append(Result(code, result, row[5], hours, address, *row[16:20]))
    return tuple(records)


@dataclass(frozen=True)
class Snapshot:
    capture: Capture
    lun: int
    log: bytes
    sense: Optional[bytes]
    quiescent: bool


def _current(s, sample, lun, start, now):
    if (type(sample) is not Snapshot or type(lun) is not int or not 0 <= lun < 2**64
            or type(sample.lun) is not int or sample.lun != lun or type(now) is not int):
        return False
    point = sample.capture
    return (_capture_valid(point, point) and s.plan.target.matches(point.target)
            and point.session == s.evidence_scope and start <= point.started <= point.ended <= now)


def _state(sample, log):
    sense = decode_sense(sample.sense)
    if sense.self_test_active or (log and log[0].result == 15):
        return "active"
    if sample.sense is not None and (
            sense.status != "ok" or sense.timing != "current" or sense.progress_numerator is not None
            or sense.other_command_signal or sense.fixed_flags or (sense.key, sense.asc, sense.ascq) != (0, 0, 0)):
        return "unknown"
    return "ok" if log is not None and sample.quiescent is True else "unknown"


def activity(session, ticket, sample, *, lun, now):
    if session.active is not ticket or ticket is None or ticket.action.method != "activity":
        raise PermissionError("need the active observation ticket")
    session._check_time(now)
    state = "unknown"
    if session._native_receipt is not None:
        raise PermissionError("settle the original activity observation first")
    scope = session._native_scope
    if (_current(session, sample, lun, session.launched, now)
            and (scope is None or (scope[0] == session.evidence_scope and scope[2] == lun))
            and session._accept_capture(sample.capture)):
        state = _state(sample, results(sample.log))
    report = Report(session.plan.target, state, captured_for=ticket)
    session._native_receipt = ticket, report, now
    return report


class ExtendedRun:
    """Correlate one accepted background extended test with its log transition."""

    def __init__(self, session, ticket, before, *, lun, accepted):
        if (ticket is None or ticket is not session.active or ticket.action.method != EXTENDED_SELF_TEST
                or accepted is not True or not _current(session, before, lun, 0, session.launched)):
            raise PermissionError("need the issued command and its prior observation")
        previous = results(before.log)
        if _state(before, previous) != "ok":
            raise PermissionError("earlier activity or history is unresolved")
        if session._native_scope and session._native_scope[2] != lun:
            raise PermissionError("diagnostic belongs to another unit")
        self.session, self.ticket, self._lun = session, ticket, lun
        self.older = previous[:19]
        self.last = before.capture
        self.seen = {before.capture.raw_id}
        self.started = False
        self.finished = False
        self.conflict = False
        session._register_diagnostic(ticket, self)

    @property
    def lun(self):
        return self._lun

    def poll(self, sample, *, now):
        s, t = self.session, self.ticket
        if self.finished or s.active is not t:
            raise PermissionError("the firmware ticket is no longer active")
        s._check_time(now)
        target = s.plan.target
        unknown = Report(target, "unknown", captured_for=t)
        if not _current(s, sample, self.lun, max(s.launched, self.last.ended), now):
            return unknown
        point = sample.capture
        if point.sequence <= self.last.sequence or point.raw_id in self.seen:
            return unknown
        self.last = point
        self.seen.add(point.raw_id)
        log = results(sample.log)
        if not log:
            return unknown
        if log[0].code != 2 or log[1:] != self.older:
            if self.started:
                self.conflict = True
            return unknown
        latest = log[0]
        if latest.result == 15:
            self.started = True
            return Report(target, "active", captured_for=t)
        if self.conflict or not self.started or _state(sample, log) != "ok":
            return unknown
        if latest.result == 0:
            outcome = SelfTestOutcome.PASSED
        elif latest.result in (1, 2):
            outcome = SelfTestOutcome.ABORTED
        elif (4 <= latest.result <= 7 and latest.address is not None and latest.address < target.blocks
              and (latest.key, latest.asc, latest.ascq) == (3, 0x11, 0)):
            outcome = SelfTestOutcome.MEDIA_FAILURE
        else:
            outcome = SelfTestOutcome.UNATTRIBUTED
        self.finished = True
        result = Report(target, "ok", self_test=SelfTestReceipt(t, outcome), captured_for=t)
        return s._diagnostic_reply(self, result, now)
