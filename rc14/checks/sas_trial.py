"""A01/A02 provider fixtures. Only the scratch, data and layout bytes are real."""
from dataclasses import replace

from ..assessment import Capture
from ..health_provider import Channel, Frame, Route
from ..model import Report
from ..sas_activity import Snapshot, activity, DiagnosticRun
from ..scratch import Reservation, ScratchFile
from ..topology import Block, Edge
from ..procedure import FIRMWARE, HEALTH, SHORT_SELF_TEST


def _counter(page, value, parameter=6, control=0):
    return bytes((page, 0, 0, 8, 0, parameter, control, 4)) + value.to_bytes(4, "big")


def _point(s, ticket, now, sample=0):
    index = max(4*ticket.sequence + sample, s.last_observation.sequence+1 if s.last_observation else 1)
    return Capture(s.plan.target, s.evidence_scope, index, "fixture-%d" % index, now, now)


def _diagnostic(s, ticket, now, index):
    # Empty page before the order, extended test in progress, then a
    # completed record with no failing LBA. Quiescence is a separate fact.
    body = bytes(400)
    if index:
        result, hours = (15, 0) if index == 1 else (0, 80)
        code = 0x20 if ticket.action.method == SHORT_SELF_TEST else 0x40
        body = bytes((0, 1, 3, 16, code | result, 0, 0, hours)) + b"\xff"*8 + bytes(384)
    return Snapshot(_point(s, ticket, now, index), 1, b"\x10\x00\x01\x90"+body, None, index != 1)


class SasDisk:
    """Inject binary replies. The normal channel and firmware owner interpret them."""
    def attach(self, session, storage):
        self.session = session
        self.health = Channel(session, Route("sas", "fixture-port", 1, "epoch-1", "fixture", "0-A"))

    def dispatch(self, worker, ticket, now):
        s = self.session
        method = ticket.action.method
        if method in FIRMWARE:
            owner = DiagnosticRun(s, ticket, _diagnostic(s, ticket, now, 0), lun=1, accepted=True)
            def observe(clock):
                sample = _diagnostic(s, ticket, clock, 2 if owner.started else 1)
                s.settle(ticket, owner.poll(sample, now=clock), clock)
            return observe
        if method in HEALTH:
            raw = (_counter(6, 10, 0), _counter(2, 0), _counter(3, 0), _counter(5, 0))
            answer = self.health.receive(Frame(self.health.route, _point(s, ticket, now), ticket, raw), now=now)
        else:
            answer = worker.execute(ticket)
        s.settle(ticket, answer, now)



class HpeSSD(SasDisk):
    """Supply fixture observations to the normal decision owner."""
    def __init__(self, blank):
        self.blank = self.current = blank
        self.reservation = Reservation(Block((8, 1), 11, "fixture-child", False), (34, 95))

    def change(self, present):
        if not present:
            self.current = self.blank
            return
        node = self.reservation.child
        edge = Edge(node.device, self.blank.device, "partition")
        graph = replace(self.blank.graph, blocks=self.blank.graph.blocks + (node,), edges=(edge,))
        self.current = replace(self.blank, graph=graph, mapping=self.reservation)

    def attach(self, session, storage):
        super().attach(session, storage)
        self.scratch = ScratchFile(session, storage, self.change)

    def dispatch(self, worker, ticket, now):
        s = self.session
        method = ticket.action.method
        if method in FIRMWARE:
            return super().dispatch(worker, ticket, now)
        point = _point(s, ticket, now)
        if method in ("label", "clear"):
            answer = self.scratch.execute(ticket)
        elif method == "activity":
            log = b"\x10\x00\x01\x90" + bytes(400)
            answer = activity(s, ticket, Snapshot(point, 1, log, None, True), lun=1, now=now)
        elif method in HEALTH:
            count = 11 if "label" in s.proofs else 10
            raw = (_counter(6, count, 0), _counter(17, 50, 1, 3))
            answer = self.health.receive(Frame(self.health.route, point, ticket, raw, media_count=0,
                                               spare=91), now=now)
        elif method == "path":
            # Simulated path discriminator. No error is assigned to an LBA.
            answer = Report(s.plan.target, "ok" if s.counter_change == (10, 11) else "unknown",
                            captured_for=ticket)
        else:
            answer = worker.execute(ticket)
        s.settle(ticket, answer, now)
