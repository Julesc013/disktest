"""Bind a finite sequence of SAS observations to the selected LUN and its owner."""
from dataclasses import dataclass, fields, replace
from hashlib import sha256
import json
import re
from time import monotonic_ns
from typing import Tuple

from .health_provider import Channel, Frame, Route, disk_health
from .model import Report
from .picker import Drive
from .sas_wire import COMMANDS, Identity, Reply, identify, observe
from .procedure import HEALTH

_IDENTITY = ("inquiry","serial","identity","characteristics","capacity")
_COUNTERS = ("non-medium","write-errors","read-errors","verify-errors")


@dataclass(frozen=True)
class Reading:
    drive: Drive
    identity: Identity
    observations: Tuple[Reply, ...]
    started: int
    ended: int

    @property
    def counters(self):
        return self.observations[len(_IDENTITY):-len(_IDENTITY)]

    @property
    def pages(self):
        # Keep positions, including unavailable neighbours. Never normalise
        # the remaining counters into a different operation.
        return tuple(x.payload if x.clean else None for x in self.counters)

    @property
    def complete(self):
        return all(x.clean for x in self.observations)

    def encode(self):
        def encode_reply(reply):
            return tuple(value.hex() if type(value) is bytes else value
                         for value in (getattr(reply, f.name) for f in fields(Reply)))
        envelope = (self.drive.target.identity, self.drive.target.instance, self.drive.namespace,
                    self.started, self.ended, tuple(map(encode_reply, self.observations)))
        return json.dumps(envelope, separators=(",",":"), ensure_ascii=True).encode("ascii")

    @property
    def fingerprint(self):
        return sha256(self.encode()).hexdigest()

    def inspection(self, *, spare=None):
        if not self.complete:
            raise PermissionError("incomplete SAS inspection status")
        health, valid, _ = disk_health(None, self.pages, self.drive.target.media, spare)
        if not valid:
            raise PermissionError("incomplete SAS inspection counters")
        return health


def capture(drive, read):
    """Collect actual returned bodies in order. Never retry a request here."""
    evidence = []
    def collect(names, *, mandatory=False):
        result = []
        for name in names:
            reply = read(name)
            command, allocation = COMMANDS[name]
            if (type(reply) is not Reply or reply.command != command or reply.requested != allocation
                    or type(reply.payload) is not bytes or len(reply.payload) > allocation
                    or type(reply.sense) is not bytes or len(reply.sense) > 96
                    or (mandatory and not reply.clean)):
                raise ValueError("wrong or unsuccessful SAS observation for "+name)
            evidence.append(reply)
            result.append(reply.payload)
        return tuple(result)
    start = monotonic_ns()
    first = identify(drive, collect(_IDENTITY, mandatory=True))
    collect(_COUNTERS + (("endurance",) if drive.target.media == "ssd" else ()))
    final = identify(drive, collect(_IDENTITY, mandatory=True))
    if first != final:
        raise PermissionError("SAS identity changed across the measurement")
    return Reading(drive, first, tuple(evidence), start, monotonic_ns())


def read_inspection(lease, *, timeout_ms):
    """Observe the exclusively held descriptor, never a selection by path."""
    return capture(lease.row.drive, lambda name: observe(lease, name, timeout_ms=timeout_ms))


class HealthStream:
    def __init__(self, session, first, address, epoch):
        if (type(first) is not Reading or not first.complete
                or not session.plan.target.matches(first.drive.target)
                or type(address) is not str or not re.fullmatch(r"(?:0|[1-9][0-9]{0,9})(?::(?:0|[1-9][0-9]{0,9})){3}",address)):
            raise PermissionError("need the inspected target and canonical SCSI address")
        lun = int(address.split(":")[-1])
        if first.drive.namespace != "lun-%d" % lun:
            raise PermissionError("different SCSI logical unit")
        route = Route("sas", address, lun, epoch, first.identity.model, first.identity.revision)
        self.channel = Channel(session, route)
        self.initial = first
        self.last = first.ended

    def receive(self, ticket, sample, point, *, now, spare=None):
        owner = self.channel.session
        owner._check_ticket(ticket)
        if ticket.action.method not in HEALTH:
            raise PermissionError("not a current health ticket")
        if (type(sample) is not Reading or sample.drive != self.initial.drive
                or sample.identity != self.initial.identity):
            return Report(None, "lost")
        if sample.started <= self.last or sample.ended < sample.started:
            return Report(owner.plan.target, "stale", captured_for=ticket)
        self.last = sample.ended
        # Bind both identity checks and transport metadata to the acquisition.
        point = replace(point, raw_id=sample.fingerprint)
        frame = Frame(self.channel.route, point, ticket, sample.pages, spare=spare,
                      exit_status=int(not sample.complete))
        return self.channel.receive(frame, now=now)
