"""Bind a finite sequence of SAS observations to the selected LUN and its owner."""
from dataclasses import asdict, dataclass, fields, replace
from hashlib import sha256
import json
import re
from time import monotonic_ns
from typing import Optional, Tuple

from . import sat, sat_capture
from .health_provider import Channel, Frame, Route, disk_health
from .model import Report
from .picker import Drive
from .sas_logs import STATISTICS_PAGE, VERIFY_PAGE, received_blocks, supported_pages
from .sas_wire import (CommandIOError, CommandTimeout, COMMANDS, Identity, Reply, command_for, identify,
                       identity_command, observe)
from .procedure import FIRMWARE, HEALTH

_IDENTITY = ("inquiry","serial","identity","characteristics","capacity")
_COUNTERS = ("non-medium","write-errors","read-errors","verify-errors")


_FIELDS = tuple(f.name for f in fields(Reply))
_DURATION = _FIELDS.index("duration_ms")
_REQUESTED = _FIELDS.index("requested")


def station_digest(wire):
    return sha256(json.dumps(wire,separators=(",",":")).encode("ascii")).hexdigest()


def confirm_identity(drive, expected, read):
    """Check the selected attachment through the same open command path."""
    bodies = []
    for name in _IDENTITY:
        reply = read(name)
        if not reply.clean:
            raise PermissionError("incomplete live SAS identity")
        bodies.append(reply.payload)
    if identify(drive,tuple(bodies)) != expected:
        raise PermissionError("live drive identity changed")


def diagnostic_support(drive, read):
    """SPC REPORT SUPPORTED OPERATION CODES and current Control mode page.

    Seagate 100293068J tables 155–156, 187–188 and Control page 0Ah.
    A standard SEND DIAGNOSTIC must evaluate the entire self-test code
    field. The extended-test time is advisory, never a completion limit.
    Neither observation can substitute for live history and acceptance.
    """
    if drive.transport != "SAS":
        return None
    def payload(name):
        reply = read(name)
        _validate(name,reply,drive)
        return reply.payload if reply.clean else b""
    usage = payload("diagnostic-support")
    if (len(usage) != 10 or usage[:5] != bytes.fromhex("000300061d")
            or usage[5] & 0xe0 != 0xe0):
        return None
    control = payload("self-test-control")
    if (len(control) != 20 or control[:3] != b"\x00\x12\x00" or control[3] & ~0x10
            or any(control[4:8]) or control[8] & 0x7f != 10 or control[9] != 10
            or control[18:20] == bytes(2)):
        return None
    # Keep the full supported-command response and the invariant time.
    # Other Control page settings are outside the approved operation.
    return usage, int.from_bytes(control[18:20],"big")


def timing_width(reply, station):
    """Match actual command order, including a variable VPD allocation."""
    if not station:
        return 0
    if len(station)==2:
        return 2 if reply is None else 3
    if reply is None or len(station) not in (4,7,9):
        return 0
    names = ("diagnostics","request-sense","ports")
    if len(station) in (4,9):
        names += ("phy-control","ports")
    if len(station) in (7,9):
        names += _IDENTITY
    for row,name in zip((reply,*station),names):
        if type(row) not in (tuple,list) or len(row)!=len(_FIELDS):
            return 0
        size = row[_REQUESTED]
        try:
            command,allocation = identity_command(size) if name=="identity" else COMMANDS[name]
        except ValueError:
            return 0
        if type(size) is not int or size!=allocation or row[0]!=command.hex():
            return 0
    return len(names)


def idle_signature(witness, reply, station):
    """Separate reconstructible timings from the ordered observations."""
    fields = {k:v for k,v in witness.items() if k != "ordinal"}
    if witness["idle"] is True and timing_width(reply,station):
        rows = station if reply is None else (reply, *station)
        if (all(type(row) is tuple and len(row)==len(_FIELDS)
                and type(row[_DURATION]) is int and row[_DURATION]>=0 for row in rows)
                and witness.get("evidence")==station_digest(station)):
            del fields["evidence"]
            stable = tuple(row[:_DURATION]+row[_DURATION+1:] for row in rows)
            return (fields,stable),tuple(row[_DURATION] for row in rows)
    return (fields,reply,station),None


def retime(witness, reply, station, times):
    """Rebuild an encoded idle response without changing the stored source."""
    if (not times or len(times)!=timing_width(reply,station)
            or any(type(t) is not int or t<0 for t in times)
            or witness.get("evidence")!=station_digest(station)):
        raise ValueError("invalid SAS timings or reference")
    rows = [list(r) for r in (station if reply is None else (reply,*station))]
    for row, duration in zip(rows,times):
        if len(row)!=len(_FIELDS):
            raise ValueError("incomplete SAS timing source")
        row[_DURATION] = duration
    history = None if reply is None else rows.pop(0)
    return [dict(witness,evidence=station_digest(rows)),history,rows]


def _closing_prefix(witness, reply, station, batch):
    """Only a complete idle SAS dispatch has the matching pre-identity group."""
    scope = witness.get("scope")
    if (witness.get("idle") is not True or type(witness.get("ticket")) is not int
            or witness["ticket"] <= 0 or type(batch) is not dict
            or batch.get("phase") != "recheck" or type(batch.get("ticket")) is not int
            or type(scope) is not str or not re.fullmatch("[0-9a-f]{32}:[0-9]+:[0-9a-f]{64}", scope)
            or batch["ticket"] != witness["ticket"] or batch.get("session") != scope.partition(":")[0]
            or timing_width(reply, station) not in (8, 10)
            or witness.get("evidence") != station_digest(station)):
        return None
    return (reply, *station[:-len(_IDENTITY)])


def compact_recheck(witness, reply, station, batch):
    """Compare actual bytes and status, including both corroborating reads."""
    prefix = _closing_prefix(witness, reply, station, batch)
    rows = batch.get("replies") if prefix else None
    if type(rows) is not list or len(rows) < len(prefix):
        return None
    times = []
    for actual, original in zip(rows, prefix):
        if (type(actual) is not tuple or len(actual) != len(_FIELDS)
                or type(actual[_DURATION]) is not int or actual[_DURATION] < 0
                or actual[:_DURATION] != original[:_DURATION]
                or actual[_DURATION+1:] != original[_DURATION+1:]):
            return None
        times.append(actual[_DURATION])
    # Keep separate measurements (including a changing block count) verbatim.
    return dict(batch, replies=rows[len(prefix):]), times


def expand_recheck(witness, reply, station, batch, times):
    prefix = _closing_prefix(witness, reply, station, batch)
    if (not prefix or type(batch.get("replies")) is not list or type(times) is not list
            or len(times) != len(prefix) or any(type(t) is not int or t < 0 for t in times)):
        raise ValueError("invalid closing SAS command reference")
    rows = [list(r) for r in prefix]
    for row, duration in zip(rows, times):
        row[_DURATION] = duration
    return dict(batch, replies=rows+batch["replies"])


def encode_reply(reply):
    return tuple(value.hex() if type(value) is bytes else value
                 for value in (getattr(reply, name) for name in _FIELDS))


@dataclass(frozen=True)
class SpareEvent:
    """Separate station evidence. Percentage used on page 11h cannot supply this field."""
    session: str
    ticket: int
    identity: str
    instance: int
    namespace: str
    observed_ns: int
    percentage: int
    evidence: str
    ocp: Optional[str] = None

    def check(self, drive, session, ticket, start, end):
        if (drive.target.media != "ssd" or type(self.session) is not str or self.session != session
                or type(self.ticket) is not int or self.ticket != ticket
                or type(self.identity) is not str or self.identity != drive.target.identity
                or type(self.instance) is not int or self.instance != drive.target.instance
                or type(self.namespace) is not str or self.namespace != drive.namespace
                or type(self.observed_ns) is not int or not start <= self.observed_ns <= end
                or type(self.percentage) is not int or not 0 <= self.percentage <= 100
                or type(self.evidence) is not str or not re.fullmatch("[0-9a-f]{64}", self.evidence)):
            raise PermissionError("missing or unrelated spare capacity observation")


@dataclass(frozen=True)
class Reading:
    drive: Drive
    identity: Identity
    observations: Tuple[Reply, ...]
    started: int
    ended: int
    includes_history: bool = False
    spare: Optional[SpareEvent] = None
    history_error: Optional[int] = None

    def spare_value(self, supplied=None):
        if self.spare is None:
            return supplied
        if supplied is not None:
            raise PermissionError("competing sources of spare capacity")
        return self.spare.percentage

    @property
    def counters(self):
        end = len(_IDENTITY) + int(self.includes_history)
        return self.observations[len(_IDENTITY):-end]

    @property
    def directory(self):
        item = self.observations[len(_IDENTITY)]
        if item.command != COMMANDS["supported"][0]:
            return None
        if not item.clean:
            raise ValueError("unsuccessful log directory observation")
        return supported_pages(item.payload)

    @property
    def verify_counter(self):
        pages = self.directory
        return VERIFY_PAGE in pages if pages is not None else None

    @property
    def received(self):
        if STATISTICS_PAGE not in (self.directory or ()):
            return None
        reply = self.counters[1]
        if reply.command != COMMANDS["statistics"][0] or not reply.clean:
            raise ValueError("unavailable received-block measurement")
        return received_blocks(reply.payload)

    @property
    def history_reply(self):
        return self.observations[-len(_IDENTITY)-1] if self.includes_history else None

    @property
    def pages(self):
        # Retain even an unsuccessful command's body for adverse evidence.
        # Inspection requires complete status. Frame.exit_status prevents
        # any such batch from earning credit or advancing counter history.
        return tuple(x.payload for x in self.counters if x.command != COMMANDS["statistics"][0])

    @property
    def complete(self):
        return self.history_error is None and all(x.clean for x in self.observations)

    def encode(self):
        envelope = (self.drive.target.identity, self.drive.target.instance, self.drive.namespace,
                    self.started, self.ended, tuple(map(encode_reply, self.observations)))
        if self.spare is not None:
            envelope += (asdict(self.spare),)
        if self.history_error is not None:
            envelope += ((COMMANDS["diagnostics"][0].hex(), self.history_error),)
        return json.dumps(envelope, separators=(",",":"), ensure_ascii=True).encode("ascii")

    @property
    def fingerprint(self):
        return sha256(self.encode()).hexdigest()

    def validate(self):
        if (type(self.started) is not int or type(self.ended) is not int
                or not 0 <= self.started <= self.ended or type(self.observations) is not tuple
                or type(self.includes_history) is not bool or len(self.observations) <= len(_IDENTITY)
                or type(self.observations[len(_IDENTITY)]) is not Reply):
            raise ValueError("incomplete acquisition")
        names = _commands(self.drive,self.includes_history,self.verify_counter,
                          statistics=STATISTICS_PAGE in (self.directory or ()))
        if len(self.observations) != len(names):
            raise ValueError("incomplete acquisition")
        for name, reply in zip(names,self.observations):
            _validate(name, reply, self.drive)
        for group in (self.observations[:len(_IDENTITY)], self.observations[-len(_IDENTITY):]):
            if identify(self.drive, tuple(x.payload for x in group)) != self.identity:
                raise PermissionError("SAS attachment differs from the recorded replies")

    def inspection(self, *, spare=None):
        self.validate()
        if not self.complete:
            raise PermissionError("incomplete SAS inspection status")
        health, valid, _ = disk_health(None, self.pages, self.drive.target.media, self.spare_value(spare))
        if not valid:
            raise PermissionError("incomplete SAS inspection counters")
        return health


def _commands(drive,history=False,verify=None,*,statistics=True):
    extra = ("endurance",) if drive.target.media == "ssd" else ()
    scope = ("supported",) if verify is not None else ()
    if scope and statistics:
        scope += ("statistics",)
    counters = _COUNTERS[:-1] if verify is False else _COUNTERS
    return _IDENTITY + scope + counters + extra + (("diagnostics",) if history else ()) + _IDENTITY


def _validate(name, reply, drive):
    command, allocation = command_for(name, drive)
    widths = (8, 8, 8, 16, 16, 32, 32, 8, 32, 32)
    if (type(reply) is not Reply or type(reply.command) is not bytes or reply.command != command
            or reply.requested != allocation or type(reply.payload) is not bytes
            or len(reply.payload) > allocation or type(reply.sense) is not bytes or len(reply.sense) > 96):
        raise ValueError("wrong SAS observation for "+name)
    for field, bits in zip(fields(Reply)[3:], widths):
        value = getattr(reply, field.name)
        lower = -(1 << 31) if field.name == "resid" else 0
        if type(value) is not int or not lower <= value < lower + (1 << bits):
            raise ValueError("invalid SG_IO "+field.name)
    if name in _IDENTITY and not reply.clean:
        raise ValueError("unsuccessful SAS observation for "+name)


def capture(drive, read, *, observe_spare=None, discover=False):
    """Collect actual returned bodies in order. Never retry a request here."""
    return _collect(drive, read, _commands(drive,verify=True if discover else None), observe_spare=observe_spare)


def _collect(drive, read, names, *, evidence=None, observe_spare=None, polling=False):
    if evidence is None:
        evidence = []
    start = monotonic_ns()
    spare = None
    history_error = None
    verify, statistics = True, False
    for name in names:
        if name == "statistics" and not statistics:
            continue
        if name == "verify-errors" and not verify:
            continue
        try:
            reply = read(name)
        except (CommandIOError, CommandTimeout) as exc:
            # A returned observation error has no reply. Finish the identity
            # bracket, without inventing a successful empty transfer. An
            # owner check, removal or another command still aborts the batch.
            if not polling or name != "diagnostics" or exc.errno is None:
                raise
            history_error = exc.errno
            continue
        _validate(name, reply, drive)
        evidence.append(reply)
        if name == "supported":
            if not reply.clean:
                raise ValueError("indeterminate SAS log support")
            pages = supported_pages(reply.payload)
            verify, statistics = VERIFY_PAGE in pages, STATISTICS_PAGE in pages
        if name == "endurance" and observe_spare is not None:
            spare = observe_spare()
        if len(evidence) == len(_IDENTITY):
            first = identify(drive, tuple(x.payload for x in evidence))
    closing = tuple(x.payload for x in evidence[-len(_IDENTITY):])
    if first != identify(drive, closing):
        raise PermissionError("SAS identity changed across the measurement")
    return Reading(drive, first, tuple(evidence), start, monotonic_ns(), spare=spare,
                   history_error=history_error)


def read_inspection(lease, *, timeout_ms):
    """Observe the exclusively held descriptor, never a selection by path."""
    try:
        return capture(lease.row.drive, lambda name: observe(lease, name, timeout_ms=timeout_ms))
    except (PermissionError, ValueError):
        lease.revoke()
        raise


@dataclass
class _Acquisition:
    scope: str
    route: Route
    first: object
    last: int
    issued: int = 0
    pending: object = None
    frame: object = None
    snapshot: object = None


class MissingTelemetry(Exception):
    """Only a fresh ticket can replace this incomplete health observation."""


def health_read(initial, read, attempts, *, traffic=None, path=False):
    """Recognise a missing read-only page without trusting part of a batch.

    Acquisition stopped at this command. A retry may not erase a contradictory
    prefix, changed drive, failed ownership check or missing firmware witness.
    No synthetic reply and no retry inside the command worker.
    """
    ata = type(initial) is sat_capture.Reading
    allowed = ("smart","log-1","log-3","log-4","log-6") if ata else (
        "supported", *_COUNTERS, "endurance")

    def prior(index):
        return initial.observations[index] if index < len(initial.observations) else None

    def same(old, current):
        # Compare against the last complete measurement. Never consume a
        # transfer allowance or promote counter history from a partial batch.
        if old is None or current.command != old.command:
            return False
        if ata:
            if current.command == sat.COMMANDS["smart"][0]:
                return sat_capture.activity(current) == sat_capture.activity(old)
            for page in sat.PAGES:
                name = "log-%d" % page
                if current.command != sat.COMMANDS[name][0]:
                    continue
                data = sat_capture.checked(name,current)
                if data[:2] != old.payload[:2]:
                    return False
                now = sat.statistics_page(page,data)
                before = sat.statistics_page(page,old.payload)
                if page == 1 and traffic is not None:
                    traffic(now.pop("written"))
                    del before["written"]
                return now == before
        elif (traffic is not None and current.command == COMMANDS["statistics"][0]
              and current.clean and current.requested == old.requested):
            traffic(received_blocks(current.payload))
            return True
        return replace(current,duration_ms=old.duration_ms) == old

    def observe(name):
        n = len(attempts)
        expected = prior(n)
        try:
            value = read(name)
        except (CommandIOError,CommandTimeout) as exc:
            if (name in allowed and expected is not None
                    and all(same(prior(i),r) for i,r in enumerate(attempts))):
                raise MissingTelemetry(name) from exc
            raise
        attempts.append(value)
        # A truncated directory cannot decide which counters are required.
        # For SAT the transport size is fixed. SCSI counter pages already
        # have an independent partial-response decoder in disk_health.
        # A full residual is a missing observation, never a clean reading.
        # This exception is limited to the same monitor commands as EIO.
        if (name in allowed and (ata or path or name=="supported") and expected is not None
                and type(value) is Reply and value.transfer_accounted and value.command == expected.command
                and value.requested == expected.requested and len(value.payload)<len(expected.payload)
                and expected.payload.startswith(value.payload)
                and all(same(prior(i),r) for i,r in enumerate(attempts[:-1]))):
            raise MissingTelemetry(name)
        return value

    return observe


class DiagnosticLoss(PermissionError):
    """Preserve the replies actually received, even before the final check."""
    def __init__(self, observations):
        super().__init__("SAS diagnostic attachment unconfirmed")
        self.observations = tuple(observations)


class HealthStream:
    def __init__(self, session, first, address, epoch):
        ata = type(first) is sat_capture.Reading
        if ((not ata and (type(first) is not Reading or not first.complete))
                or not session.plan.target.matches(first.drive.target)
                or type(address) is not str or not re.fullmatch(r"(?:0|[1-9][0-9]{0,9})(?::(?:0|[1-9][0-9]{0,9})){3}",address)):
            raise PermissionError("need the inspected target and canonical SCSI address")
        first.validate()
        lun = int(address.split(":")[-1])
        if first.drive.namespace != "lun-%d" % lun:
            raise PermissionError("different SCSI logical unit")
        route = (Route("sat", address, lun, epoch, first.identity.model, first.identity.firmware) if ata else
                 Route("sas", address, lun, epoch, first.identity.model, first.identity.revision))
        current = session._acquisition
        vector = None
        scope = session.evidence_scope
        if ata:
            if session.inspection != first.inspection():
                raise PermissionError("ATA intake differs from the reviewed measurement")
            if current is None or current.scope != scope:
                current = _Acquisition(scope, route, first, first.ended)
            elif current.first != first or current.route != route:
                raise PermissionError("cannot replace ATA intake within an approval")
        elif current is None or current.scope != scope:
            # Keep each error page and its representation. A sum can
            # conceal a drop on one page and a rise on another.
            media = first.drive.target.media
            spare = session.inspection.spare if media == "ssd" and session.inspection else None
            if first.spare is not None:
                first.spare.check(first.drive, session.session_id, 0, first.started, first.ended)
                if first.spare.percentage != spare:
                    raise PermissionError("different initial spare capacity")
            health, valid, vector = disk_health(None, first.pages, media, spare)
            if not valid or (session.inspection is not None and health != session.inspection):
                raise PermissionError("SAS measurements differ from the reviewed intake")
            current = _Acquisition(scope, route, first, first.ended)
        elif current.first != first or current.route != route:
            raise PermissionError("cannot replace SAS intake within an approval")
        self.channel = Channel(session, route, attributes=first.identity if ata else None)
        if session.scsi_counters is None and vector is not None:
            # Only the first verified acquisition can seed the trend. A new
            # decoder or approval must not replay intake over newer readings.
            if first.drive.target.media == "ssd":
                session._observe_counters(replace(health, source=self.channel.domain,
                                                  observation=first.fingerprint))
            session.scsi_counters = vector
        self.state = session._acquisition = current

    def _check(self, ticket):
        owner = self.channel.session
        owner._check_ticket(ticket)
        if (ticket.action.method not in HEALTH or owner._acquisition is not self.state
                or self.state.scope != owner.evidence_scope or owner._native_receipt is not None):
            raise PermissionError("not a current SAS health ticket")
        return owner

    def diagnostic(self, ticket, read, point, *, quiescent=False, observe_idle=None):
        """Read log page 10h. Its bytes cannot establish external quiescence."""
        from .sas_activity import Snapshot
        owner, state = self.channel.session, self.state
        owner._check_ticket(ticket)
        if (ticket.action.method not in FIRMWARE | {"activity"} or owner._acquisition is not state
                or owner.evidence_scope != state.scope or owner._native_receipt is not None):
            raise PermissionError("need the current diagnostic observation owner")
        state.snapshot = None
        evidence = []
        active = owner._diagnostic
        polling = active is not None and active.ticket is ticket and active.accepted and not active.finished
        try:
            measurement = _collect(state.first.drive, read, _IDENTITY + ("diagnostics",) + _IDENTITY,
                                   evidence=evidence, polling=polling)
        except (OSError, ValueError) as error:
            raise DiagnosticLoss(evidence) from error
        owner._check_ticket(ticket)
        if (measurement.identity != state.first.identity or measurement.started <= state.last
                or owner._acquisition is not state or owner.evidence_scope != state.scope):
            raise DiagnosticLoss(evidence)
        state.last = measurement.ended
        if observe_idle is not None:
            quiescent = observe_idle()
            owner._check_ticket(ticket)
        point = replace(point, raw_id=measurement.fingerprint)
        # Keep the observer independent. A failed log is still unreadable,
        # but cannot erase separate evidence that the command went quiet.
        log, unconfirmed, sense = b"", b"", None
        if measurement.history_error is None:
            reply, = measurement.counters
            sense = reply.sense or None
            if reply.clean:
                log = reply.payload
            elif polling:
                unconfirmed = reply.payload
        sample = Snapshot(point, state.route.unit, log, sense, quiescent is True,
                          unconfirmed_log=unconfirmed)
        state.snapshot = ticket, sample
        return sample, measurement

    def collect(self, ticket, read, *, terminal_log=None, observe_spare=None, include_history=False):
        """Reserve one collection before the first command, even on error."""
        self._check(ticket)
        state = self.state
        if ticket.sequence <= state.issued:
            raise PermissionError("SAS acquisition already attempted")
        state.issued, state.pending = ticket.sequence, None
        start = monotonic_ns()
        discover = state.first.verify_counter is not None
        if state.route.protocol == "sat":
            if terminal_log is not None or include_history or observe_spare:
                raise PermissionError("unexpected SAS inputs for ATA measurement")
            sample = sat_capture.capture(state.first.drive,state.route.firmware,read,expected=state.first.identity)
            if sample.epoch != state.first.epoch:
                raise PermissionError("changed ATA identity, statistics revision or power-on epoch")
        elif terminal_log is None and not include_history:
            sample = capture(state.first.drive, read, observe_spare=observe_spare,discover=discover)
        else:
            # Include page 10h inside the same two identity checks and the
            # acquisition fingerprint, without treating it as an error counter.
            drive = state.first.drive
            sample = replace(_collect(drive,read,_commands(drive,True,True if discover else None),
                                      observe_spare=observe_spare),includes_history=True)
            latest = sample.history_reply
            if not latest.clean or (terminal_log is not None and latest.payload != terminal_log):
                raise PermissionError("completed diagnostic history changed before health closure")
        self._check(ticket)
        sample.validate()
        if sample.verify_counter != state.first.verify_counter:
            raise PermissionError("SAS counter scope changed during the order")
        if state.first.spare is not None:
            if type(sample.spare) is not SpareEvent:
                raise PermissionError("lost spare capacity source")
            sample.spare.check(sample.drive, state.first.spare.session, ticket.sequence, sample.started, sample.ended)
        if sample.started <= state.last or not start <= sample.started <= sample.ended <= monotonic_ns():
            raise PermissionError("SAS collection outside the issued measurement")
        state.last = sample.ended
        state.pending = ticket, sample, sample.fingerprint
        return sample

    def receive(self, ticket, sample, point, *, now, spare=None):
        owner = self._check(ticket)
        state = self.state
        pending, state.pending = state.pending, None
        if (pending is None or pending[0] is not ticket or pending[1] is not sample
                or sample.fingerprint != pending[2]):
            return Report(owner.plan.target, "stale", captured_for=ticket)
        if sample.drive != state.first.drive or sample.identity != state.first.identity:
            return Report(None, "lost")
        # Bind both identity checks and transport metadata to the acquisition.
        point = replace(point, raw_id=sample.fingerprint)
        if state.route.protocol == "sat":
            if spare is not None:
                raise PermissionError("unexpected spare gauge for ATA disk")
            frame = Frame(self.channel.route, point, ticket, sample)
        else:
            frame = Frame(self.channel.route, point, ticket, sample.pages, spare=sample.spare_value(spare),
                          exit_status=int(not sample.complete))
            if sample.spare is not None and frame.spare != sample.spare.percentage:
                raise PermissionError("SAS SSD spare share changed during receipt")
        state.frame = frame
        try:
            return self.channel.receive(frame, now=now)
        finally:
            state.frame = None
