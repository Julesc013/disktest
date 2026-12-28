"""Offline, ticket-bound health observations, with no discovery or commands.

Field references for the narrow binary and structured fixtures:
https://learn.microsoft.com/en-us/windows/win32/api/nvme/ns-nvme-nvme_health_info_log
https://learn.microsoft.com/en-us/windows/win32/api/nvme/ns-nvme-nvme_identify_controller_data
https://manpages.debian.org/trixie/smartmontools/smartctl.8.en.html
See sas_logs.py for the two supported LOG SENSE page formats.

An endpoint, identity, command status, epoch, supplemental counts and field
definitions are independent inputs. Only reviewed direct-scope data can be
used. No default ATA attribute IDs, translation assumptions or device profiles.
"""
from dataclasses import asdict, dataclass, replace
import hashlib
import json
from typing import Optional, Tuple

from . import sat, sat_capture
from .geometry import block_unit
from .assessment import Capture, CounterSample, _capture_valid
from .model import Health, Report
from .procedure import HEALTH
from .sas_logs import (ENDURANCE_PAGE, VERIFY_PAGE, non_medium_count, partial_values, percentage_used,
                       supported_pages, uncorrected_blocks)

MAX_ATA_RESPONSE_BYTES = 1 << 20
NVME_HEALTH_LOG_BYTES = 512


@dataclass(frozen=True)
class Route:
    protocol: str
    endpoint: str
    unit: int
    epoch: str
    model: str
    firmware: str


@dataclass(frozen=True)
class Attributes:
    model: str
    firmware: str
    media: int
    life: int
    spare: int
    remaining: bool


@dataclass(frozen=True)
class DiskAttributes:
    """An explicit calibration for one ATA disk model and firmware.

    Each (ID, name) identifies a raw field. The roles, in order, are
    remapped blocks, pending blocks, reported errors, offline uncorrectable
    blocks and interface CRC errors. No model acquires an implicit map.
    """
    model: str
    firmware: str
    fields: Tuple[Tuple[int, str], ...]
    units: str

    def check(self, route):
        if ((route.model, route.firmware) != (self.model, self.firmware) or self.units != "logical-blocks"
                or type(self.fields) is not tuple or len(self.fields) != 5 or any(
                    type(row) is not tuple or len(row) != 2 or not _uint(row[0], 255) or not row[0]
                    or type(row[1]) is not str or not row[1].strip() for row in self.fields)
                or len({row[0] for row in self.fields}) != 5 or len({row[1] for row in self.fields}) != 5):
            raise ValueError("incomplete or mismatched HDD counter profile")


@dataclass(frozen=True)
class Frame:
    route: Route
    capture: Capture
    ticket: object
    payload: object
    path_count: Optional[int] = None
    media_count: Optional[int] = None
    spare: Optional[int] = None
    exit_status: int = 0


def _uint(value, maximum):
    return type(value) is int and 0 <= value <= maximum


def _valid(route):
    return (type(route) is Route and all(type(field) is str and field.strip() and len(field) <= 128
            for field in (route.protocol, route.endpoint, route.epoch, route.model, route.firmware))
            and _uint(route.unit, 2**64-1))


def _pairs(items):
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError("duplicate field")
        result[key] = value
    return result


def _invalid(value):
    raise ValueError("nonstandard number")


def _ata_envelope(frame, fields):
    payload = frame.payload
    if type(payload) is not bytes or not 0 < len(payload) <= MAX_ATA_RESPONSE_BYTES:
        raise ValueError("missing or oversize ATA capture")
    data = json.loads(payload.decode("utf-8"), object_pairs_hook=_pairs, parse_constant=_invalid)
    if (data["model_name"] != fields.model or data["firmware_version"] != fields.firmware
            or data["serial_number"] != frame.capture.target.identity):
        raise ValueError("underlying device was not confirmed")
    return data


def _ata_data(frame, data):
    status = data["smartctl"]["exit_status"]
    if not _uint(status, 255) or status != frame.exit_status or status & 3:
        raise ValueError("unbound ATA command response")
    table = data["ata_smart_attributes"]["table"]
    if type(table) is not list or len(table) > 255:
        raise ValueError("invalid attribute set")
    values = {}
    for item in table:
        key = item["id"]
        if not _uint(key, 255) or not key or key in values:
            raise ValueError("ambiguous attribute")
        values[key] = item
    return data, status, values


def _ata(frame, fields):
    data, status, values = _ata_data(frame, _ata_envelope(frame, fields))

    def gauge(key, limit):
        row = values.get(key)
        raw = row.get("raw") if type(row) is dict else None
        value = raw.get("value") if type(raw) is dict else None
        return value if _uint(value, limit) else None

    media = gauge(fields.media, 2**64-1)
    life = gauge(fields.life, 100 if fields.remaining else 255)
    spare = gauge(fields.spare, 100)
    health = Health(frame.path_count, media, life if fields.remaining else None,
                    spare, None if fields.remaining else life)
    # Command failure, pending log investigation and device status are distinct.
    # Leave adverse captured fields visible without assigning a verdict here.
    smart = data.get("smart_status")
    passed = smart.get("passed") if type(smart) is dict else None
    if status & 0xf8 or passed is False:
        health = replace(health, advisory="SMART status 0x%02x" % status)
    return health, status == 0 and passed is True and None not in (media, life, spare)


def _partial_ata(data, fields, session, status):
    # A second look at the independently scoped fields after a companion
    # parse failure. Never publish credit from this path. Compare every
    # usable occurrence, including both sides of an ambiguous duplicate.
    def get(source, key):
        return source.get(key) if type(source) is dict else None
    prior = session.trend.last
    counts = (prior.remapped, prior.pending, prior.uncorrected) if prior else (0, 0, 0)
    path = session.previous.get("non_medium")
    previous = counts + (0, path.non_medium if path else 0)
    table = get(data.get("ata_smart_attributes"), "table")
    test = get(get(data.get("ata_smart_data"), "self_test"), "status")
    adverse = bool(status & 0xf8 or get(data.get("smart_status"), "passed") is False
                   or get(test, "passed") is False or get(test, "value") not in (None, 0))
    if type(table) is list:
        if len(table) > 255:
            adverse = True
        for row in table[:255]:
            key = get(row, "id")
            number = get(get(row, "raw"), "value")
            if not _uint(key, 255):
                continue
            for (expected, name), before in zip(fields.fields, previous):
                if key == expected and (get(row, "name") != name or not _uint(number, 2**64-1)
                                        or number != before):
                    adverse = True
    message = "ATA adverse evidence in incomplete response" if adverse else None
    return Health(None, None, advisory=message), False, None


def _ata_disk(frame, fields, domain, session):
    data = _ata_envelope(frame, fields)
    try:
        return _disk_attributes(frame, data, fields, domain)
    except (AttributeError, ValueError, TypeError, KeyError, OverflowError):
        return _partial_ata(data, fields, session, frame.exit_status)


def _disk_attributes(frame, data, fields, domain):
    data, status, values = _ata_data(frame, data)
    t = frame.capture.target
    unit, capacity = data["logical_block_size"], data["user_capacity"]
    if (data["device"]["protocol"] != "ATA" or data["device"]["type"] != frame.route.protocol
            or not block_unit(unit) or unit != t.logical or not _uint(capacity["blocks"], 2**63-1)
            or capacity["blocks"] != t.blocks or not _uint(capacity["bytes"], 2**63-1)
            or capacity["bytes"] != t.blocks*t.logical
            or not _uint(data["rotation_rate"], 65534) or data["rotation_rate"] <= 1
            or any(x is not None for x in (frame.path_count, frame.media_count, frame.spare))):
        raise ValueError("incompatible HDD route, capacity or field source")
    observed = []
    for key, name in fields.fields:
        row = values.get(key)
        if type(row) is not dict or row.get("name") != name or type(row.get("raw")) is not dict:
            raise ValueError("incomplete ATA counter map")
        raw = row["raw"].get("value")
        if not _uint(raw, 2**64-1):
            raise ValueError("invalid ATA counter")
        observed.append(raw)
    remapped, pending, errors, offline, crc = observed
    counters = CounterSample(frame.capture, domain, remapped, pending, errors)
    support = data["smart_support"]
    test = data["ata_smart_data"]["self_test"]["status"]
    # This is health evidence only. A historical test result can never
    # settle an ordered diagnostic, and an active test cannot certify idle.
    clean = (status == 0 and support["available"] is True and support["enabled"] is True
             and data["smart_status"]["passed"] is True and not offline and test.get("passed") is True
             and type(test.get("value")) is int and test["value"] == 0)
    warning = None if clean else "ATA status, offline error or diagnostic needs review"
    return Health(crc, errors, advisory=warning), clean, counters


def _nvme(frame):
    raw = frame.payload
    if type(raw) is not bytes or len(raw) != NVME_HEALTH_LOG_BYTES:
        raise ValueError("invalid health page")
    flags = raw[0]
    spare = raw[3] if raw[3] <= 100 else None
    comparable = spare is not None and raw[4] <= 100
    # Bytes 176–191 are error-information entries, not transport errors.
    health = Health(frame.path_count, int.from_bytes(raw[160:176], "little"),
                    spare=spare, life_used=raw[5],
                    advisory="temperature" if flags & 2 else None)
    if flags & ~2 or (comparable and spare < raw[4]):
        return replace(health, advisory="NVMe warning 0x%02x, spare %d, threshold %d" %
                       (flags, raw[3], raw[4])), False
    return health, comparable


def disk_health(previous, pages, media, spare=None):
    """The same bounded counter rules at intake, baseline and closure."""
    if type(pages) is not tuple or len(pages) > 8:
        return Health(None, None, advisory="ambiguous SCSI response envelope"), False, None
    # Decode useful pages by page code even when a missing neighbour
    # shifted the tuple. Only an exact complete response can grant credit.
    expected = (6, 2, 3, VERIFY_PAGE)
    prior = tuple(item.page for item in previous) if previous else ()
    comparable = True
    changed = False
    if pages and type(pages[0]) is bytes and pages[0] and pages[0][0] & 0x7f == 0:
        try:
            directory = supported_pages(pages[0])
        except ValueError:
            # A damaged header can even make an error page resemble a
            # directory. Inspect its neighbours under the last known scope.
            comparable = False
        else:
            if VERIFY_PAGE not in directory:
                expected = expected[:-1]
            if media == "ssd" and ENDURANCE_PAGE not in directory:
                comparable = False
            if prior and prior != expected:
                changed = True
        pages = pages[1:]
    if prior and prior != expected:
        comparable = False
        expected = prior
    wear = None
    if (media == "ssd" and pages and type(pages[-1]) is bytes and pages[-1]
            and pages[-1][0] & 0x7f == ENDURANCE_PAGE):
        wear = percentage_used(pages[-1])
        if wear.status=="malformed":
            comparable = False
            for value in partial_values(pages[-1],ENDURANCE_PAGE):
                if wear.status=="value" and wear!=value:
                    changed = True
                wear = value
        pages = pages[:-1]
    observed = []
    for raw in pages:
        if type(raw) is not bytes or not 4 <= len(raw) <= 65539 or raw[0] & 0x7f not in expected:
            continue
        code = raw[0] & 0x7f
        value = non_medium_count(raw) if code == 6 else uncorrected_blocks(raw, code)
        index = expected.index(code)
        if value.status=="malformed":
            comparable = False
            for field in partial_values(raw,code):
                if (field!=previous[index] if previous else index and field.value):
                    changed = True
            continue
        if value.status == "frozen":
            # The DU bit or a saturated value prevents a fresh comparison.
            # An intact but different numeric observation still contradicts
            # the last good reading, even if the next acquisition looks clean.
            if previous:
                old = previous[index]
                if (value.value != old.value or value.value_bytes != old.value_bytes
                        or value.control & 0x7f != old.control):
                    changed = True
            elif value.value:
                changed = True
            continue
        if value.status != "value":
            continue
        if (previous and value != previous[index]) or (not previous and index and value.value):
            changed = True
        observed.append(value)
    if (not comparable or len(pages) != len(expected) or tuple(n.page for n in observed) != expected
            or (media == "ssd" and (not wear or wear.status != "value" or not _uint(spare, 100)))
            or (media == "hdd" and spare is not None)):
        # An unrelated damaged counter must not erase a readable gauge.
        # Keep observations for contradiction checks only, never advance
        # the complete vector or award a partial health ticket.
        used = wear.value if wear and wear.status == "value" else None
        available = spare if media == "ssd" and _uint(spare, 100) else None
        if changed or used is not None or available is not None:
            warning = "SCSI counter changed in a partial response" if changed else None
            return Health(None, None, life_used=used, spare=available, advisory=warning), False, None
        raise ValueError("missing, malformed or frozen counter")
    vector = tuple(observed)
    path, *counts = vector
    health = Health(path.value, sum(n.value for n in counts))
    if media == "ssd":
        health = replace(health, life_used=wear.value, spare=spare)
    if previous and any(
            old.value_bytes != new.value_bytes or old.control != new.control or new.value < old.value
            for old, new in zip(previous, vector)):
        return replace(health, advisory="SCSI counter reset or format change"), False, None
    return health, True, vector


def _disk_errors(session, frame):
    if frame.media_count is not None or frame.path_count is not None:
        raise ValueError("unexpected supplemental error count")
    health, valid, vector = disk_health(session.scsi_counters, frame.payload,
                                         session.plan.target.media, frame.spare)
    if valid and not frame.exit_status:
        session.scsi_counters = vector
    return health, valid


def _scsi(frame):
    if (type(frame.payload) is not tuple or len(frame.payload) != 2
            or any(type(data) is not bytes or len(data) > 65539 for data in frame.payload)):
        raise ValueError("expected two scoped SCSI pages")
    non_medium, used = non_medium_count(frame.payload[0]), percentage_used(frame.payload[1])
    if ((frame.media_count is not None and not _uint(frame.media_count, 2**128-1))
            or (frame.spare is not None and not _uint(frame.spare, 100))):
        raise ValueError("invalid supplemental field")
    return (Health(non_medium.value, frame.media_count, spare=frame.spare, life_used=used.value),
            frame.media_count is not None and frame.spare is not None and non_medium.status == used.status == "value")


@dataclass(frozen=True, init=False, eq=False)
class Channel:
    """One approved observation stream. This adapter never issues a verdict."""
    def __init__(self, session, route, *, attributes=None, per_namespace=False):
        if (not _valid(route) or route.protocol not in ("ata", "sat", "sas", "scsi", "fc", "nvme")
                or (session.plan.target.media != "ssd" and
                    (session.plan.target.media != "hdd" or route.protocol not in ("sas", "scsi", "fc", "ata", "sat")))
                or not session.approved):
            raise ValueError("need an approved, scoped health route")
        if route.protocol == "sat" and type(attributes) is sat.Identity:
            t = session.plan.target
            if (t.media != "hdd" or (route.model,route.firmware) != (attributes.model,attributes.firmware)
                    or (t.identity,t.serial,t.blocks,t.logical,t.physical) != (
                        attributes.wwn,attributes.serial,attributes.blocks,attributes.logical,attributes.physical)):
                raise ValueError("ATA geometry or identity differs from target")
        elif route.protocol in ("ata", "sat") and session.plan.target.media == "hdd":
            if type(attributes) is not DiskAttributes:
                raise ValueError("ATA HDD requires an explicit calibration")
            attributes.check(route)
        elif route.protocol in ("ata", "sat"):
            if type(attributes) is not Attributes:
                raise ValueError("ATA requires an explicit field profile")
            keys = attributes.media, attributes.life, attributes.spare
            if ((route.model, route.firmware) != (attributes.model, attributes.firmware)
                    or not all(_uint(n, 255) and n > 0 for n in keys) or len(set(keys)) != 3
                    or type(attributes.remaining) is not bool):
                raise ValueError("profile differs from device or field definitions")
        elif attributes is not None:
            raise ValueError("unexpected attribute map")
        namespaced = per_namespace is True and 0 < route.unit < 0xffffffff
        identity = [asdict(route), asdict(attributes) if attributes else None, namespaced]
        domain = route.protocol + "-" + hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()
        object.__setattr__(self, "session", session)
        object.__setattr__(self, "scope", session.evidence_scope)
        object.__setattr__(self, "route", route)
        object.__setattr__(self, "attributes", attributes)
        object.__setattr__(self, "namespaced", namespaced)
        object.__setattr__(self, "domain", domain)
        session._bind_observations(self.scope, domain, route.unit, route.protocol)

    def receive(self, frame, *, now):
        s = self.session
        acquisition = s._acquisition
        if (acquisition is not None and acquisition.scope == s.evidence_scope
                and (frame is None or acquisition.frame is not frame)):
            raise PermissionError("need the issued SCSI acquisition")
        if s._native_receipt is not None:
            raise PermissionError("settle the original acquisition before another observation")
        report = self._decode(frame, now)
        s._native_receipt = s.active, report, now
        return report

    def _decode(self, frame, now):
        s = self.session
        s._check_time(now)
        ticket, target = s.active, s.plan.target
        if ticket is None or ticket.action.method not in HEALTH:
            raise PermissionError("only active health observations")
        unknown = Report(target, "unknown", captured_for=ticket)
        if (type(frame) is not Frame or frame.ticket is not ticket or not _valid(frame.route)
                or frame.route != self.route or s.evidence_scope != self.scope
                or s._native_scope != (self.scope, self.domain, self.route.unit, self.route.protocol)
                or not _uint(frame.exit_status, 255)):
            return unknown
        at = frame.capture
        if (not _capture_valid(at, at) or at.session != self.scope or not target.matches(at.target)
                or not s.launched <= at.started <= at.ended <= now or not s._accept_capture(at)):
            return unknown
        kind = self.route.protocol
        counters = None
        try:
            if kind in ("sas", "scsi", "fc"):
                # The separate two-page SSD adapter supplies an external media
                # counter. Directory, VERIFY support and wear vary independently.
                supplemental = target.media == "ssd" and (frame.media_count is not None or frame.path_count is not None)
                health, valid = _scsi(frame) if supplemental else _disk_errors(s, frame)
                raw = tuple(data if type(data) is bytes and len(data) <= 65539 else b""
                            for data in frame.payload[:8]) if type(frame.payload) is tuple else ()
            elif type(self.attributes) is sat.Identity:
                sample = frame.payload
                if (s._acquisition is None or s._acquisition.frame is not frame
                        or type(sample) is not sat_capture.Reading or sample.identity != self.attributes
                        or at.raw_id != sample.fingerprint or not target.matches(sample.drive.target)
                        or any(v is not None for v in (frame.spare, frame.path_count, frame.media_count))):
                    return unknown
                sample.validate()
                stats = sample.counts
                counters = CounterSample(at,self.domain,stats.remapped,stats.pending,stats.uncorrected)
                health = sample.inspection()
                # A ticket-zero observation cannot earn baseline credit.
                # It can still contradict the first in-order observation.
                if s.trend.original is None:
                    initial = s._acquisition.first
                    before = initial.counts
                    if initial.inspection().advisory:
                        s._retain("native-warning", s.inspection)
                    if before.pending:
                        s._retain("pending-defects", s.inspection)
                    if before.remapped != stats.remapped:
                        reason = "counter-regression" if stats.remapped < before.remapped else "pre-baseline-change"
                        s._retain(reason, health, s.inspection)
                valid = health.advisory is None
                raw = (sample.fingerprint.encode("ascii"),)
            elif target.media == "hdd":
                health, valid, counters = _ata_disk(frame, self.attributes, self.domain, s)
                raw = (frame.payload,)
            else:
                if kind == "nvme" and not self.namespaced:
                    return unknown
                # A missing independent transport count prevents credit.
                # The scoped device response can still contradict a retry.
                health, valid = _nvme(frame) if kind == "nvme" else _ata(frame, self.attributes)
                valid = valid and frame.path_count is not None
                raw = (frame.payload,)
        except (ValueError, TypeError, KeyError, AttributeError, RecursionError, OverflowError):
            return unknown
        # The same binary pages with different external counters, capture
        # bounds or scope must not have the same acquisition fingerprint.
        extra = (frame.path_count, frame.media_count, frame.spare)
        if not all(value is None or _uint(value, 2**128-1) for value in extra):
            return unknown
        context = (self.domain, self.scope, ticket.sequence, at.sequence, at.raw_id,
                   at.started, at.ended, frame.exit_status, extra)
        digest = hashlib.sha256(b"DiskTest health v2\x00")
        for block in (json.dumps(context, separators=(",", ":")).encode("ascii"),) + raw:
            digest.update(len(block).to_bytes(8, "big"))
            digest.update(block)
        health = replace(health, source=self.domain, observation=digest.hexdigest())
        return Report(target, "ok" if valid and not frame.exit_status else "unknown",
                      health, captured_for=ticket, counters=counters)
