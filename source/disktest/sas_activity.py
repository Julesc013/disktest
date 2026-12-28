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
from .procedure import FIRMWARE, SHORT_SELF_TEST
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


@dataclass(frozen=True)
class _OlderParameter:
    """An uninterpreted older entry can only take part in history comparison."""
    raw: bytes


def _numbered(row, number):
    return len(row) == 20 and int.from_bytes(row[:2], "big") == number and row[3] == 16


def _parameter(row):
    """Decode the fields of a framed parameter, without awarding credit."""
    address = int.from_bytes(row[8:16], "big")
    return Result(row[4] >> 5, row[4] & 15, row[5], int.from_bytes(row[6:8], "big"),
                  None if address == (1 << 64) - 1 else address, *row[16:20])


def _first_parameter(data):
    # This reader supplies contradictions only. A returned address or
    # sense field still matters when control bits or result codes are
    # invalid. Never interpret another page, index or truncated record.
    if (type(data) is not bytes or len(data) < 24 or data[0] & 0x7f != 0x10
            or data[1] or int.from_bytes(data[2:4], "big") < 20):
        return None
    row = data[4:24]
    return _parameter(row) if _numbered(row, 1) and any(row[4:]) else None


def results(data):
    """Return the newest first or None for an incomplete or unrecognised page."""
    if (type(data) is not bytes or len(data) != 404 or data[0] & 0x7f != 0x10
            or data[1:4] != b"\x00\x01\x90"):
        return None
    records = []
    indexed_tail = False
    for number in range(1, 21):
        pos = 4 + (number - 1) * 20
        row = data[pos:pos+20]
        if not any(row):
            return None if indexed_tail or any(data[pos:]) else tuple(records)
        if (not _numbered(row, number) or row[2] & 0x83 != 3
                or row[4] & 0x10 or row[16] & 0xf0):
            return None
        # Some drives preserve the parameter headers in unused slots
        # (see smartmontools scsiprint.cpp). Require an uninterrupted
        # series of ordered, empty payloads all the way to slot twenty.
        if not any(row[4:]):
            indexed_tail = True
            continue
        if indexed_tail:
            return None
        record = _parameter(row)
        # Preserve the observed older code 7 only as uninterpreted history.
        failure_fields = record.address is not None or any(row[16:19])
        if number > 1 and record.code == 7 and record.result == 0 and not failure_fields:
            records.append(_OlderParameter(row[2:]))
            continue
        if (record.code not in (0, 1, 2, 5, 6) or 8 <= record.result < 15
                or (record.result == 15 and (number != 1 or record.hours))
                or (record.result == 0 and failure_fields)):
            return None
        records.append(record)
    return tuple(records)


@dataclass(frozen=True)
class Snapshot:
    capture: Capture
    lun: int
    log: bytes
    sense: Optional[bytes]
    quiescent: bool
    # A failed command can return a complete first parameter. Keep those
    # bytes out of every successful history, idle and attribution check.
    unconfirmed_log: bytes = b""


def _current(s, sample, lun, start, now):
    source = s._acquisition
    if source is not None:
        held, source.snapshot = source.snapshot, None
        if (not held or held[0] is not s.active or held[1] is not sample
                or source.scope != s.evidence_scope or source.route.unit != lun):
            return False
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
    if (_current(session, sample, lun, session.launched, now)
            and session._scsi_scope(lun)
            and session._accept_capture(sample.capture)):
        state = _state(sample, results(sample.log))
    report = Report(session.plan.target, state, captured_for=ticket)
    session._native_receipt = ticket, report, now
    return report


def idle_history(sample):
    previous = results(sample.log)
    return previous if _state(sample, previous) == "ok" else None


class DiagnosticRun:
    """Correlate one accepted background diagnostic with its log transition."""

    def __init__(self, session, ticket, before, *, lun, accepted):
        from .binding import DirectOwner
        direct = session.binding is not None and isinstance(session.binding.opened.handle, DirectOwner)
        # Direct execution acquires ownership before entering the ioctl. Only
        # the scripted model can supply a prior acceptance assertion.
        if (ticket is None or ticket is not session.active or ticket.action.method not in FIRMWARE
                or accepted is not (None if direct else True)
                or not _current(session, before, lun, 0, session.launched)):
            raise PermissionError("need the issued command and its prior observation")
        previous = idle_history(before)
        if previous is None:
            raise PermissionError("earlier activity or history is unresolved")
        if not session._scsi_scope(lun):
            raise PermissionError("diagnostic belongs to another unit")
        self.session, self.ticket, self._lun = session, ticket, lun
        self.submitted = self.accepted = accepted is True
        self.previous = previous
        self.previous_page = before.log
        if session._diagnostic is not None or not session._accept_capture(before.capture):
            raise PermissionError("stale prior diagnostic history or duplicate ownership")
        self.terminal = None
        self.failure_address = None
        self.failure_signal = False
        self.disputed = False
        self.started = False
        self.observed_activity = False
        self.finished = False
        self.conflict = False
        self.idle_without_match = False
        session._register_diagnostic(ticket, self)

    @staticmethod
    def phase(report):
        if report.result == "lost":
            return "lost"
        if report.self_test is not None:
            return "terminal"
        return "active" if report.result == "active" else "pending"

    @property
    def lun(self):
        return self._lun

    def _prior_prefix(self, data):
        # Even identical results create a new row, shifting history down
        # one slot. An isolated first record cannot distinguish the two.
        # Require a byte-exact old prefix and a complete later payload that
        # rules out that shift. Skip each four-byte parameter header.
        if not self.previous_page.startswith(data):
            return False
        return any(data[pos+4:pos+20] != data[pos-16:pos]
                   for pos in range(24, len(data)-19, 20))

    def _compare_result(self, latest):
        """Retain contradictions. Only a complete history advances the test."""
        # Page 10h reports the *first* failing address. It may become
        # known later, but once known it cannot move or disappear. A
        # disagreement invalidates attribution, not the duty to drain.
        if self.failure_address is not None and latest.address != self.failure_address:
            self.disputed = True
        if latest.result == 15:
            if self.terminal is not None:
                self.conflict = True
            if self.failure_address is None:
                self.failure_address = latest.address
            # A failure segment or sense can precede an address. A later
            # clean entry cannot silently retract the earlier indication.
            self.failure_signal |= bool(latest.segment or latest.key or latest.asc or latest.ascq)
            return
        if latest.result == 0 and (self.failure_signal or latest.segment):
            self.disputed = True
        if self.terminal is None:
            self.terminal = latest
        elif latest != self.terminal:
            self.disputed = True

    def poll(self, sample, *, now):
        s, t = self.session, self.ticket
        if not self.accepted or self.finished or s.active is not t:
            raise PermissionError("the firmware ticket is no longer active")
        s._check_time(now)
        target = s.plan.target
        unknown = Report(target, "unknown", captured_for=t)
        if (not _current(s, sample, self.lun, s.launched, now)
                or not s._accept_capture(sample.capture)):
            return unknown
        expected = 1 if t.action.method == SHORT_SELF_TEST else 2
        log = results(sample.log)
        # A short history can recover. If the independent observer is
        # repeatedly quiet and there is still no attributable result,
        # withdraw as unresolved. Never bound a genuinely active test by
        # the number of polls, and never turn missing data into a verdict.
        if log is None:
            # Neither a torn tail nor a transport error can retract a
            # returned contradiction. A prefix never earns completion.
            partial = sample.unconfirmed_log or sample.log
            first = _first_parameter(partial)
            quiet = (sample.quiescent is True and not decode_sense(sample.sense).self_test_active
                     and not (first and first.result == 15))
            if first and ((self.started and quiet) or not self._prior_prefix(partial)):
                if first.code != expected:
                    self.conflict = True
                else:
                    self._compare_result(first)
            if self.idle_without_match and quiet:
                self.finished = True
                return Report(None, "lost", captured_for=t)
            self.idle_without_match = quiet
            return unknown
        state = _state(sample, log)
        # Any observed actor needs a corroborated end on conflicting
        # history. Only activity for this command can earn start credit.
        self.observed_activity |= state == "active"
        idle = state == "ok"
        corroborated = self.idle_without_match and idle
        self.idle_without_match = False
        if not self.started and log == self.previous:
            # A single stale pre-command copy may precede real activity.
            # Only distinct current, independently quiet observations can
            # corroborate this state. Elapsed time supplies no such proof.
            self.idle_without_match = idle
            if corroborated:
                self.finished = True
                return Report(None, "lost", captured_for=t)
            return unknown
        if (not log or log[0].code != expected or log[1:] != self.previous[:19]
                or (not self.started and log[0].result != 15)):
            # A different new result cannot be a harmless stale copy of
            # the pre-command log. A later matching pair cannot repair it.
            self.conflict = True
            self.idle_without_match = idle
            if idle and (not self.observed_activity or corroborated):
                # The history already advanced and the independent actor is
                # quiet. No future observation can supply the missed start.
                self.finished = True
                return Report(None, "lost", captured_for=t)
            return unknown
        latest = log[0]
        self._compare_result(latest)
        if latest.result == 15:
            self.started = True
            return Report(target, "active", captured_for=t)
        medium = (latest.key, latest.asc, latest.ascq) == (3, 0x11, 0)
        if _state(sample, log) != "ok":
            return unknown
        if self.conflict:
            # The actor is idle but its result cannot be attributed. Leave
            # the issued effect unresolved, with no licence to resubmit it.
            self.finished = True
            return Report(None, "lost", captured_for=t)
        if self.disputed:
            # Custody may end even when the observations cannot agree on
            # the outcome. No contradictory pair can certify a verdict.
            outcome = SelfTestOutcome.UNATTRIBUTED
        elif latest.result == 0:
            outcome = SelfTestOutcome.PASSED
        elif latest.result in (1, 2):
            outcome = SelfTestOutcome.ABORTED
        elif 4 <= latest.result <= 7 and latest.address is not None and latest.address < target.blocks and medium:
            outcome = SelfTestOutcome.MEDIA_FAILURE
        else:
            outcome = SelfTestOutcome.UNATTRIBUTED
        self.finished = True
        result = Report(target, "ok", self_test=SelfTestReceipt(t, outcome), captured_for=t)
        return s._diagnostic_reply(self, result, now)
