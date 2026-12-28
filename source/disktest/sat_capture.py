"""Checked SAT captures on the same held SCSI disk as the data path."""
from dataclasses import dataclass
from time import monotonic_ns

from . import sat
from .model import Health
from .sas_wire import Reply


def checked(name, reply):
    command, size = sat.COMMANDS[name]
    if (type(reply) is not Reply or reply.command != command or reply.requested != size
            or reply.resid or type(reply.payload) is not bytes or len(reply.payload) != size
            or reply.sb_len_wr != len(reply.sense)):
        raise ValueError("wrong or incomplete SAT response for " + name)
    if name == "status":
        if ((reply.status, reply.masked_status, reply.info) != (2, 1, 1)
                or reply.host_status or reply.msg_status or reply.driver_status not in (0, 8)):
            raise ValueError("no checked ATA status registers")
        return sat.threshold_met(reply.sense)
    if not reply.clean:
        raise ValueError("failed SAT command " + name)
    return reply.payload


_NAMES = {cdb: (key, {"status":"SMART RETURN STATUS","identify":"IDENTIFY DEVICE",
                     "smart":"SMART READ DATA"}.get(key,"READ LOG EXT"))
          for key,(cdb,_) in sat.COMMANDS.items()}


def describe(reply):
    key, title = _NAMES.get(reply.command,(None,"ATA PASS-THROUGH"))
    if key is not None:
        try:
            checked(key,reply)
            return title, False
        except ValueError:
            pass
    return title, True


def activity(reply):
    body = checked("smart", reply)
    test = sat.self_test(body)
    # Auto-offline enabled and offline activity in progress are different bits.
    if test >> 4 == 15 or body[362] & 0x7f == 3:
        raise PermissionError("ATA background diagnostic in progress")
    return test, body[362] & 0x7f


@dataclass(frozen=True)
class Reading:
    drive: object
    identity: sat.Identity
    observations: tuple
    started: int
    ended: int
    counts: sat.Statistics
    condition: tuple
    spare = None
    verify_counter = False
    history_reply = None

    @property
    def epoch(self):
        # A reset or a change of representation breaks comparability,
        # even if all the numeric counter values still happen to agree.
        return self.identity,self.counts.resets,tuple(r.payload[:2] for r in self.observations[3:-1])

    @property
    def received(self):
        return self.counts.written

    @property
    def fingerprint(self):
        from .sas_capture import encode_reply, station_digest
        return station_digest(("sat",self.started,self.ended,tuple(map(encode_reply,self.observations))))

    def inspection(self):
        threshold, test, offline = self.condition
        message = None
        if threshold:
            message = "SMART threshold exceeded"
        elif test or offline not in (0, 2):
            message = "ATA diagnostic needs review"
        return Health(self.counts.crc, self.counts.uncorrected, advisory=message)

    def validate(self):
        if self != _decode(self.drive,self.identity.firmware,self.observations,self.started,self.ended):
            raise PermissionError("altered ATA measurement")


def _decode(drive, firmware, replies, start, end):
    if (type(replies) is not tuple or len(replies) != len(sat.COMMANDS)+1
            or type(start) is not int or type(end) is not int or not 0 < start <= end):
        raise ValueError("invalid SAT capture interval or response count")
    first, smart, status, *logs, last = replies
    identity = sat.identity(drive,firmware,checked("identify",first))
    if identity != sat.identity(drive,firmware,checked("identify",last)):
        raise PermissionError("ATA identity changed inside the measurement")
    counts = sat.statistics(tuple(checked("log-%d" % page, reply)
                                  for page, reply in zip(sat.PAGES,logs)))
    condition = (checked("status",status), *activity(smart))
    return Reading(drive,identity,replies,start,end,counts,condition)


def begin(drive, firmware, read, *, expected=None):
    """A second command must never obscure the identity returned by the first."""
    first = read("identify")
    current = sat.identity(drive,firmware,checked("identify",first))
    if expected is not None and current != expected:
        raise PermissionError("ATA identity changed since inspection")
    smart = read("smart")
    return first,smart,activity(smart)


def capture(drive, firmware, read, *, expected=None):
    start = monotonic_ns()
    first,smart,_ = begin(drive,firmware,read,expected=expected)
    # On Python 3.8 tuple unpacking can evaluate a trailing call before
    # iterating a starred generator. Keep wire order and evidence identical.
    replies = [first, smart, read("status")]
    for page in sat.PAGES:
        replies.append(read("log-%d" % page))
    replies.append(read("identify"))
    return _decode(drive,firmware,tuple(replies),start,monotonic_ns())
