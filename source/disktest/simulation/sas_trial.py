"""A01/A02 provider fixtures. Only the scratch, data and layout bytes are real."""
from dataclasses import replace

from ..assessment import Capture
from .. import sas_capture, sas_record
from ..sas_wire import COMMANDS, Reply
from ..model import Report
from ..sas_activity import activity, DiagnosticRun, idle_history
from ..scratch import Reservation, ScratchFile
from ..topology import Block, Edge
from ..procedure import FIRMWARE, HEALTH, SHORT_SELF_TEST


def _counter(page, value, parameter=6, control=0):
    return bytes((page, 0, 0, 8, 0, parameter, control, 4)) + value.to_bytes(4, "big")


def _point(s, ticket, now, sample=0):
    index = max(4*ticket.sequence + sample, s.last_observation.sequence+1 if s.last_observation else 1)
    return Capture(s.plan.target, s.evidence_scope, index, "fixture-%d" % index, now, now)


def _vpd(number, data):
    return bytes((0, number))+len(data).to_bytes(2,"big")+data


def _replies(drive, path_count):
    # Independent virtual device bytes. A malformed reply is never fixed
    # up to fit the selected geometry by the receiving code.
    ssd = drive.target.media == "ssd"
    fields = {
        "inquiry": bytes.fromhex("00 00 06 02 1f 00 00 00")+b"HPE     Fixture         0-A ",
        "serial": _vpd(0x80, b"EXAMPLE"),
        "identity": _vpd(0x83, bytes.fromhex(
            "01030008 5000000000000001 61930008 5000000000000002")),
        "characteristics": _vpd(0xb1, (1 if ssd else 7200).to_bytes(2,"big")+bytes(58)),
        "capacity": (127 if ssd else 31).to_bytes(8,"big")+b"\x00\x00\x02\x00"+bytes(20),
        "non-medium": _counter(6, path_count, 0),
        "write-errors": _counter(2, 0), "read-errors": _counter(3, 0), "verify-errors": _counter(5, 0),
        "endurance": _counter(17, 50, 1, 3),
    }

    def read(name):
        command, size = COMMANDS[name]
        body = fields[name]
        return Reply(command, body, b"", 0, 0, 0, 0, 0, 0, size-len(body), 0, 1, size)
    return read


class SasDisk:
    """Replace only the SCSI transport with fictional responses."""
    def __init__(self, drive):
        self.drive = drive
        self.recorder = None
        self.history = ()
        self.spare = 91 if drive.target.media == "ssd" else None

    def inspect(self):
        self.initial = sas_capture.capture(self.drive, _replies(self.drive, 10))
        return self.initial.inspection(spare=self.spare)

    def attach(self, session, storage):
        self.session = session
        self.health = sas_capture.HealthStream(session, self.initial, "0:0:0:1", "epoch-1")

    def record(self, ticket, replies, sample, result=None, **details):
        if self.recorder:
            self.recorder.record(ticket, replies, sample, result, **details)
        else:
            sas_record.batch(2, self.session.session_id, ticket, replies, sample, result, **details)

    def measurement(self, ticket, now, count=10):
        replies = []
        fetch = _replies(self.drive, count)

        def read(name):
            value = fetch(name)
            replies.append(value)
            return value

        sample = None
        try:
            sample = self.health.collect(ticket, read)
            result = self.health.receive(ticket, sample, _point(self.session, ticket, now), now=now, spare=self.spare)
        except (PermissionError, ValueError):
            # No independent topology scan can recover a fictional fixture.
            result = Report(None, "lost")
        self.record(ticket, replies, sample, result)
        return result

    def log_page(self, ticket, now, index):
        entries = self.history
        if index:
            code = 0x20 if ticket.action.method == SHORT_SELF_TEST else 0x40
            result, hours = (15, 0) if index == 1 else (0, 80)
            entry = bytes((code | result, 0, 0, hours)) + b"\xff"*8 + bytes(4)
            entries = (entry,) + entries[:19]
        page = b"\x10\x00\x01\x90"+b"".join(
            bytes((0, i, 3, 16))+v for i,v in enumerate(entries, 1))+bytes(20*(20-len(entries)))
        fetch = _replies(self.drive, 10)

        def read(name):
            if name != "diagnostics":
                return fetch(name)
            command, size = COMMANDS[name]
            return Reply(command, page, b"", 0, 0, 0, 0, 0, 0, size-len(page), 0, 1, size)

        try:
            snap, batch = self.health.diagnostic(ticket, read, _point(self.session, ticket, now, index),
                                                 quiescent=index != 1)
        except sas_capture.DiagnosticLoss as error:
            self.record(ticket, error.observations, None, phase="lost")
            if index == 0 and ticket.action.method in FIRMWARE:
                self.session.refuse_diagnostic_start(ticket, now)
            else:
                self.session.settle(ticket, Report(None, "lost"), now)
            return None
        return snap, batch, entries

    def record_log(self, ticket, data, phase):
        sample, batch, _ = data
        self.record(ticket, batch.observations, batch, phase=phase, quiet=sample.quiescent)

    def dispatch(self, worker, ticket, now):
        s = self.session
        method = ticket.action.method
        if method in FIRMWARE:
            before = self.log_page(ticket, now, 0)
            if not before:
                return
            if idle_history(before[0]) is None:
                self.record_log(ticket, before, "lost")
                s.refuse_diagnostic_start(ticket, now)
                return
            self.record_log(ticket, before, "before")
            owner = DiagnosticRun(s, ticket, before[0], lun=1, accepted=True)
            def observe(clock):
                data = self.log_page(ticket, clock, 2 if owner.started else 1)
                if not data:
                    return
                report = owner.poll(data[0], now=clock)
                # Quiescence alone does not close a diagnostic. Only the
                # owner knows whether this exact page completed its order.
                self.record_log(ticket, data, owner.phase(report))
                s.settle(ticket, report, clock)
                if report.self_test is not None:
                    self.history = data[2]
            return observe
        if method in HEALTH:
            answer = self.measurement(ticket, now)
        else:
            answer = worker.execute(ticket)
        s.settle(ticket, answer, now)



class HpeSSD(SasDisk):
    """Supply fixture observations to the normal decision owner."""
    def __init__(self, drive, blank):
        super().__init__(drive)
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
        if method in ("label", "clear"):
            return self.scratch.submit(ticket, now)
        elif method == "activity":
            current = self.log_page(ticket, now, 0)
            if not current:
                return
            self.record_log(ticket, current, "activity")
            answer = activity(s, ticket, current[0], lun=1, now=now)
        elif method in HEALTH:
            count = 11 if "label" in s.proofs else 10
            answer = self.measurement(ticket, now, count)
        elif method == "path":
            # Simulated path discriminator. No error is assigned to an LBA.
            answer = Report(s.plan.target, "ok" if s.counter_change == (10, 11) else "unknown",
                            captured_for=ticket)
        else:
            answer = worker.execute(ticket)
        s.settle(ticket, answer, now)
