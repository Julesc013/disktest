"""Single-owner aligned transfers on a held descriptor, no device selection.

Use the shared byte stream for one issued checkpoint. Each poll advances at
most one bounded data request. A direct I/O error may have changed the medium.
Only an explicit barrier earns persistence, never a completed write alone.
https://man7.org/linux/man-pages/man2/open.2.html
https://man7.org/linux/man-pages/man2/write.2.html
https://docs.kernel.org/block/writeback_cache_control.html
"""
from contextlib import contextmanager
import mmap
import os

from .disposable import BindingChanged
from .file_provider import _ByteWorker, _MAX_CHUNK
from .layout import boundaries
from .model import Report
from .procedure import METHODS


def _read(owner, offset, length):
    owner.check_descriptor()
    with mmap.mmap(-1, length) as buffer:
        if os.preadv(owner.disk_fd, [buffer], offset) != length:
            raise OSError("incomplete aligned read")
        return buffer[:]


def initial_layout(owner):
    owner.check()
    target = owner.row.drive.target
    result = boundaries(target.logical*target.blocks, target.logical,
                        lambda pos, n: _read(owner, pos, n))
    owner.check()
    return result


class _Transfer(_ByteWorker):
    provider = "direct"

    def __init__(self, owner, session, ticket):
        self.owner, self.session, self.ticket = owner, session, ticket
        self.nonce = bytes.fromhex(session.session_id)
        self.storage = self
        target = session.plan.target
        self.capacity = target.logical*target.blocks
        self.unit = target.logical
        self.settled = self.uncertain = False
        self.stream = self._stream(ticket)
        self.next = ticket.action.span[0]*self.unit if ticket.action.span else None

    def _recheck(self, ticket):
        self.session._check_ticket(ticket)
        self.owner.check_descriptor()

    def _window(self, offset, length, writing):
        ticket, s = self.ticket, self.session
        self._recheck(ticket)
        if (s.binding is not self.owner.binding or s.worker_sequence != ticket.sequence
                or not 0 < length <= _MAX_CHUNK or offset % self.unit or length % self.unit
                or not 0 <= offset < offset+length <= self.capacity):
            raise BindingChanged("request outside the issued byte scope")
        if ticket.action.method == "verify" and not writing:
            return
        if ((METHODS[ticket.action.method].effect == "write") != writing
                or self.next != offset or offset+length > ticket.action.span[1]*self.unit):
            raise BindingChanged("different method, order or span")
        self.next += length

    def read(self, offset, length):
        self._window(offset, length, False)
        return _read(self.owner, offset, length)

    def write(self, offset, data):
        length = len(data)
        self._window(offset, length, True)
        with mmap.mmap(-1, length) as buffer:
            buffer[:] = data
            self.session.check_pending_intent(self.ticket)
            self.owner.check_descriptor()
            # Never issue the remainder of a short direct write.
            if os.pwritev(self.owner.disk_fd,[buffer],offset) != length:
                raise OSError("unsettled direct write")
        self.span = offset, offset+length
        return self

    def barrier(self):
        self._recheck(self.ticket)
        if self.ticket.action.method != "flush":
            raise PermissionError("need an issued persistence request")
        os.fsync(self.owner.disk_fd)

    def poll(self, now, *, timeout=0):
        if self.settled:
            return
        s, ticket = self.session, self.ticket
        s._check_ticket(ticket)
        try:
            count = next(self.stream)
        except StopIteration as result:
            report = result.value
        else:
            s.progress(ticket, count)
            return
        self.settled = True
        s.settle(ticket, s.binding.witnessed(ticket, report), now)


@contextmanager
def transfer(owner, s, ticket, cancelled):
    if (s.binding is not owner.binding or s.binding.opened.handle is not owner
            or ticket.action.method not in ("read","readback","write","pattern","zero",
                                            "verify","compare","stability","flush","probe")):
        raise PermissionError("need a byte ticket for this exact owner")
    s.claim_worker(ticket)
    job = _Transfer(owner,s,ticket)
    if cancelled() or s.submission_cancelled(ticket):
        job.settled = True
        report = Report(s.plan.target,"busy",captured_for=ticket)
        s.settle(ticket,s.binding.witnessed(ticket,report),s.clock)
    try:
        yield job
    finally:
        if not job.settled and s.active is ticket:
            job.stream.close()
            # There is no child to reap. Interrupted work cannot earn
            # coverage, absence or a second right to issue the operation.
            s.settle(ticket,Report(s.plan.target,"unknown"),s.clock)
