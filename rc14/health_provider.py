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
from typing import Optional

from .assessment import Capture, _capture_valid
from .model import Health, Report
from .procedure import HEALTH
from .sas_logs import non_medium_count, percentage_used, uncorrected_blocks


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


def _ata(frame, fields):
    payload = frame.payload
    if type(payload) is not bytes or not 0 < len(payload) <= 1 << 20:
        raise ValueError("missing or oversize ATA capture")
    data = json.loads(payload.decode("utf-8"), object_pairs_hook=_pairs, parse_constant=_invalid)
    if (data["model_name"] != fields.model or data["firmware_version"] != fields.firmware
            or data["serial_number"] != frame.capture.target.identity):
        raise ValueError("underlying device was not confirmed")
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
    media, life, spare = (values[n]["raw"]["value"] for n in (fields.media, fields.life, fields.spare))
    if not (_uint(media, 2**64-1) and _uint(life, 100 if fields.remaining else 255) and _uint(spare, 100)):
        raise ValueError("unrecognised units")
    health = Health(frame.path_count, media, life if fields.remaining else None,
                    spare, None if fields.remaining else life)
    # Command failure, pending log investigation and device status are distinct.
    # Leave adverse captured fields visible without assigning a verdict here.
    healthy = data["smart_status"]["passed"] is True
    if status & 0xf8 or not healthy:
        health = replace(health, advisory="SMART status 0x%02x" % status)
    return health, status == 0 and healthy


def _nvme(frame):
    raw = frame.payload
    if type(raw) is not bytes or len(raw) != 512 or max(raw[3], raw[4]) > 100:
        raise ValueError("invalid health page")
    flags = raw[0]
    # Bytes 176–191 are error-information entries, not transport errors.
    health = Health(frame.path_count, int.from_bytes(raw[160:176], "little"),
                    spare=raw[3], life_used=raw[5],
                    advisory="temperature" if flags & 2 else None)
    if flags & ~2 or raw[3] < raw[4]:
        return replace(health, advisory="NVMe warning 0x%02x, spare %d, threshold %d" %
                       (flags, raw[3], raw[4])), False
    return health, True


def _disk_errors(session, frame):
    pages = frame.payload
    if type(pages) is not tuple or len(pages) > 8:
        return Health(None, None, advisory="ambiguous SCSI response envelope"), False
    # Decode useful pages by page code even when a missing neighbour
    # shifted the tuple. Only an exact complete response can grant credit.
    previous = session.scsi_counters
    expected = (6, 2, 3, 5)
    observed = []
    changed = False
    for raw in pages:
        if type(raw) is not bytes or not 4 <= len(raw) <= 65539 or raw[0] & 0x7f not in expected:
            continue
        code = raw[0] & 0x7f
        value = non_medium_count(raw) if code == 6 else uncorrected_blocks(raw, code)
        if value.status != "value":
            continue
        index = expected.index(code)
        if (previous and value != previous[index]) or (not previous and index and value.value):
            changed = True
        observed.append(value)
    if (len(pages) != 4 or tuple(n.page for n in observed) != expected or frame.media_count is not None
            or frame.spare is not None or frame.path_count is not None):
        if changed:
            return Health(None, None, advisory="SCSI counter changed in a partial response"), False
        raise ValueError("missing, malformed or frozen counter")
    vector = tuple(observed)
    path, *counts = vector
    health = Health(path.value, sum(n.value for n in counts))
    if previous and any(
            old.value_bytes != new.value_bytes or old.control != new.control or new.value < old.value
            for old, new in zip(previous, vector)):
        return replace(health, advisory="SCSI counter reset or format change"), False
    if not frame.exit_status:
        session.scsi_counters = vector
    return health, True


def _scsi(frame):
    if (type(frame.payload) is not tuple or len(frame.payload) != 2
            or any(type(data) is not bytes or len(data) > 65539 for data in frame.payload)):
        raise ValueError("expected two scoped SCSI pages")
    non_medium, used = non_medium_count(frame.payload[0]), percentage_used(frame.payload[1])
    if not _uint(frame.media_count, 2**128-1) or not _uint(frame.spare, 100):
        raise ValueError("missing supplemental field")
    return (Health(non_medium.value, frame.media_count, spare=frame.spare, life_used=used.value),
            non_medium.status == used.status == "value")


@dataclass(frozen=True, init=False, eq=False)
class Channel:
    """One approved observation stream. This adapter never issues a verdict."""
    def __init__(self, session, route, *, attributes=None, per_namespace=False):
        if (not _valid(route) or route.protocol not in ("ata", "sat", "sas", "scsi", "fc", "nvme")
                or (session.plan.target.media != "ssd" and
                    (session.plan.target.media != "hdd" or route.protocol not in ("sas", "scsi", "fc")))
                or not session.approved):
            raise ValueError("need an approved, scoped health route")
        if route.protocol in ("ata", "sat"):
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
        try:
            if kind in ("sas", "scsi", "fc"):
                health, valid = _disk_errors(s, frame) if target.media == "hdd" else _scsi(frame)
                raw = tuple(data if type(data) is bytes and len(data) <= 65539 else b""
                            for data in frame.payload[:8]) if type(frame.payload) is tuple else ()
            else:
                if not _uint(frame.path_count, 2**128-1) or (kind == "nvme" and not self.namespaced):
                    return unknown
                health, valid = _nvme(frame) if kind == "nvme" else _ata(frame, self.attributes)
                raw = (frame.payload,)
        except (ValueError, TypeError, KeyError, RecursionError, OverflowError):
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
        return Report(target, "ok" if valid and not frame.exit_status else "unknown", health, captured_for=ticket)
