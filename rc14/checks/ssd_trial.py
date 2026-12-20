"""A02 provider fixtures. Only the scratch, data and layout bytes are real."""
from dataclasses import replace

from ..assessment import Capture
from ..health_provider import Channel, Frame, Route
from ..model import Report
from ..sas_activity import Snapshot, activity
from ..scratch import Reservation, ScratchFile
from ..supervision import supervised_read
from ..topology import Block, Edge
from .test_sas_logs import page, parameter


class HpeSSD:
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
        self.session = session
        self.storage = storage
        self.scratch = ScratchFile(session, storage, self.change)
        self.health = Channel(session, Route("sas", "fixture-port", 1, "epoch-1", "fixture", "0-A"))

    def dispatch(self, worker, ticket, now):
        s = self.session
        method = ticket.action.method
        if method == "read":
            with supervised_read(s, ticket, self.storage) as job:
                while not (job.settled or job.uncertain):
                    job.poll(now, timeout=0.05)
                if job.uncertain:
                    raise RuntimeError("the disposable reader could not establish complete custody")
            return
        point = Capture(s.plan.target, s.evidence_scope, ticket.sequence, "fixture-%d" % ticket.sequence, now, now)
        if method in ("label", "clear"):
            answer = self.scratch.execute(ticket)
        elif method == "activity":
            log = b"\x10\x00\x01\x90" + bytes(400)
            answer = activity(s, ticket, Snapshot(point, 1, log, None, True), lun=1, now=now)
        elif method in ("baseline", "health", "wear", "post", "monitor"):
            count = 11 if "label" in s.proofs else 10
            raw = (page(6, parameter(0, 0, count.to_bytes(4, "big"))),
                   page(17, parameter(1, 3, bytes([0, 0, 0, 50]))))
            answer = self.health.receive(Frame(self.health.route, point, ticket, raw, media_count=0,
                                               spare=91), now=now)
        elif method == "path":
            # Simulated path discriminator. No error is assigned to an LBA.
            answer = Report(s.plan.target, "ok" if s.counter_change == (10, 11) else "unknown",
                            captured_for=ticket)
        else:
            answer = worker.execute(ticket)
        s.settle(ticket, answer, now)
