"""Single-owner aligned transfers on a held descriptor, no device selection.

Use the shared byte stream for one issued checkpoint. Each poll advances at
most one bounded data request. A direct I/O error may have changed the medium.
Only an explicit barrier earns persistence, never a completed write alone.
https://man7.org/linux/man-pages/man2/open.2.html
https://man7.org/linux/man-pages/man2/write.2.html
https://docs.kernel.org/block/writeback_cache_control.html
"""
from contextlib import contextmanager, ExitStack
from dataclasses import replace
import ctypes
import errno
import hashlib
import mmap
import os
from time import sleep

from . import linux_station, linux_view
from .controls import Actor
from .geometry import ZERO_BUFFER_BYTES, IO_BUFFER_BYTES
from .inflight import call, between_batches, pause_preparation
from .disposable import BindingChanged
from .file_provider import _ByteWorker, IncompleteRead, Pattern
from .layout import Layout, boundaries
from .supervision import LOCATOR, LOCATOR_BLOCK, NONCE_BYTES, GENERATION_BYTES
from .model import Report, LayoutState
from .procedure import METHODS


def _dispatch(owner, function, *args, observe=None):
    """Admit a read or flush on the owner thread with the helper parked."""
    def ready():
        if observe is not None:
            observe()
        owner.check_dispatch()
    return call(function, owner.disk_fd, *args, before=ready, proc=owner._proc)


def _remove_child(fd, slot):
    """A busy map earns no credit and may be retried under the same owner."""
    try:
        linux_station.remove_partition(fd,slot)
    except OSError as exc:
        if exc.errno != errno.EBUSY:
            raise
        return False
    return True


def _read_into(owner, offset, buffer, observe=None):
    if _dispatch(owner, os.preadv, [buffer], offset, observe=observe) != len(buffer):
        raise IncompleteRead("incomplete aligned read")


@contextmanager
def _aligned_buffer(length, unit):
    """mmap aligns only to a page. Larger LBAs also constrain the base address."""
    padding = 0 if mmap.PAGESIZE % unit == 0 else unit-1
    with mmap.mmap(-1, length+padding) as mapping:
        start = -ctypes.addressof(ctypes.c_char.from_buffer(mapping)) % unit
        with memoryview(mapping)[start:start+length] as view:
            yield view


@contextmanager
def _aligned_read(owner, offset, length, *, observe=None):
    with _aligned_buffer(length, owner.row.drive.target.logical) as buffer:
        _read_into(owner, offset, buffer, observe)
        yield buffer


def _read(owner, offset, length):
    with _aligned_read(owner, offset, length) as buffer:
        return bytes(buffer)


def _previous_output(target, sample):
    """Recognise only exact sample windows or the current drive's pattern.

    The locator identifies a recipe, never an approval. Rebuild every
    inspected block independently. A label or partial GPT takes priority.
    """
    unit = target.logical
    stamp = sample[LOCATOR_BLOCK]
    pattern = None
    if stamp.startswith(LOCATOR):
        begin = len(LOCATOR)
        end = begin + NONCE_BYTES
        generation = int.from_bytes(stamp[end:end+GENERATION_BYTES], "big")
        if generation == 0:
            return None
        pattern = Pattern(stamp[begin:end], target.identity, generation, unit)
    fingerprints = []
    for number, raw in sample.items():
        marker = ((number == 0 and raw == b"\xa5"*unit)
                  or (number == target.blocks-1 and raw == b"\x5a"*unit))
        if not marker and not (pattern.matches(number, raw) if pattern else not any(raw)):
            return None
        fingerprints.append((number, hashlib.sha256(raw).digest()))
    if not pattern and sample[0] != b"\xa5"*unit:
        return None
    return Layout(LayoutState.TEST_DATA, "verify" if pattern else "sample",
                  fingerprints=tuple(fingerprints))


def initial_layout(owner):
    target = owner.row.drive.target
    unit = target.logical
    sample = {}
    def capture(pos, n):
        raw = _read(owner, pos, n)
        for offset in range(0, n, unit):
            sample[(pos+offset)//unit] = raw[offset:offset+unit]
        return raw
    try:
        result = boundaries(unit*target.blocks, unit, capture)
        if result.kind == "unrecognised-content":
            result = _previous_output(target, sample) or result
    except BindingChanged as exc:
        raise PermissionError("scope changed during layout inspection") from exc
    owner.check()
    if result.kind in ("gpt", "mbr"):
        if tuple(sorted(zip(result.slots, result.partitions))) != linux_view.partition_map(owner.row.scope, unit):
            raise PermissionError("kernel partitions differ from the received layout")
        return replace(result, fingerprints=tuple((n, hashlib.sha256(data).digest())
                                                  for n, data in sorted(sample.items())))
    if owner.row.scope.dependants or result.state is LayoutState.LABELLED:
        raise PermissionError("unconfirmed partition table or unexpected kernel children")
    return result


class _GateClosed(Exception):
    def __init__(self, lost):
        self.lost = lost


class _ReadStopped(Exception):
    """Last successful principal byte. The suffix has never been submitted."""


class _InterruptedWrite(Exception):
    """One returned EIO with a settled worker and exact submitted range."""


class _Transfer(_ByteWorker):
    provider = "direct"

    def __init__(self, owner, session, ticket, cancelled):
        self.cancelled = cancelled
        self.completed = self.ordinal = 0
        self.admitted_end = None
        self.owner, self.session, self.ticket = owner, session, ticket
        self.nonce = bytes.fromhex(session.session_id)
        self.storage = self
        self.received = (dict(owner.layout.fingerprints) if owner.layout.state is LayoutState.TEST_DATA else {})
        target = session.plan.target
        self.capacity = target.logical*target.blocks
        self.unit = target.logical
        self.request_bytes = session.plan.request_for(ticket.action.method, retry=ticket.retry)
        self.first_request_bytes = session.request_size(ticket)
        self.settled = self.uncertain = False
        self.stream = self._stream(ticket)
        self.next = ticket.action.span[0]*self.unit if ticket.action.span else None
        self.returned_end = self.next

    def _recheck(self, ticket):
        self.session._check_ticket(ticket)
        self.owner.check_descriptor()

    def _window(self, offset, length, writing):
        ticket, s = self.ticket, self.session
        self._recheck(ticket)
        if (s.binding is not self.owner.binding or s.worker_sequence != ticket.sequence
                or not 0 < length <= self.request_bytes or offset % self.unit or length % self.unit
                or not 0 <= offset < offset+length <= self.capacity):
            raise BindingChanged("request outside the issued byte scope")
        if ticket.action.method == "verify" and not writing:
            return
        if ((METHODS[ticket.action.method].effect == "write") != writing
                or self.next != offset or offset+length > ticket.action.span[1]*self.unit):
            raise BindingChanged("different method, order or span")
        self.next += length

    def _idle(self):
        self.ordinal += 1
        try:
            self.owner.require_idle(self.session, self.ticket, self.ordinal, before_io=True)
        except (OSError, ValueError) as exc:
            self.owner.revoke()
            raise BindingChanged("conflicting firmware activity") from exc

    def read(self, offset, length):
        # Only the small layout reader needs to retain a copy beyond this call.
        with self._read_request(offset, length) as data:
            return bytes(data)

    def _read_request(self, offset, length):
        self._window(offset, length, False)
        def observe():
            self._idle()
            # End and Skip drain just the outstanding request. Finish retains
            # its agreed checkpoint. Do not suppress independent closure reads.
            if (self.ticket.action.method in ("read", "readback")
                    and self.session.actor is Actor.DRAINING):
                raise _ReadStopped(offset)
        return _aligned_read(self.owner, offset, length, observe=observe)

    def _require_running(self):
        s = self.session
        if (s.actor is not Actor.RUNNING or s.active is not self.ticket
                or not s.approved or s.lost or s.journal_failed or s.effect_conflict or s.possible):
            raise _GateClosed(False)

    def _confirm_change(self):
        # A callback can change the host independently of its return value.
        # Observe it again after the control and journal checks, while the
        # helper is still parked. Never poll a callback after this walk.
        self._require_running()
        self.session.confirm_checkpoint(self.ticket)
        try:
            self.owner.check_reserved_scope(effect=True)
        except (OSError, ValueError) as exc:
            # A failed store check does not show that a drive disappeared.
            # Preserve a possible earlier submission on a multi-call ticket.
            raise _GateClosed(self.admitted_end is not None) from exc
        if self.session.journal is not self.owner.journal:
            raise BindingChanged("submission journal changed")
        # Link observations can service the panel while the helper waits.
        # Accept Resume or Finish only on this same, still active ticket.
        s = self.session
        if s.active is self.ticket and s.actor is Actor.RESUME_REQUESTED:
            s.observe_resumed(self.ticket, s.actor_revision)
        self._require_running()

    def _layout(self, ticket):
        result = super()._layout(ticket)
        if result.result != "kernel-child":
            return result
        # Endpoint bytes match the requested result. Refreshing a kernel map
        # still requires a confirmed complete replacement and the same owner.
        s, owner = self.session, self.owner
        target = s.plan.target
        if (owner.layout.state is not LayoutState.LABELLED or s.plan.surface not in ("zero", "pattern")
                or not owner.layout.fingerprint or s.plan.received_fingerprint != owner.layout.fingerprint
                or not s.surface.coverage.covers("persisted", 0, target.blocks)):
            return result

        def admit():
            self._idle()
            self._recheck(ticket)
            self._require_running()
            if self.cancelled() or s.submission_cancelled(ticket):
                raise _GateClosed(False)
            owner.check_dispatch()
            self._confirm_change()
        try:
            received = set(zip(owner.layout.slots,owner.layout.partitions))
            for child in owner.row.scope.observed_children:
                slot, extent = linux_view.partition_entry(child,target.logical)
                if (slot,extent) not in received:
                    raise BindingChanged("partition absent from approved layout")
                if not call(_remove_child, owner.disk_fd, slot, before=admit, proc=owner._proc):
                    owner.check_dispatch()
                    return result
                owner.confirm_removed_child(child)
        except (OSError, ValueError, BindingChanged):
            owner.revoke()
            return Report(None, "lost")
        return Report(target, "blank", captured_for=ticket)

    def _admit_write(self):
        s, t = self.session, self.ticket
        try:
            s.check_pending_intent(t)
            self._idle()
            # A fresh command may have been received during the last link
            # observation. Acknowledge Resume or Finish on this same ticket.
            if s.actor is Actor.RESUME_REQUESTED:
                s.observe_resumed(t, s.actor_revision)
            self.owner.check_dispatch()
            cancelled = self.cancelled() or s.submission_cancelled(t)
        except (BindingChanged, OSError, ValueError) as exc:
            raise _GateClosed(True) from exc
        # A callback can change the session independently of its return.
        # Never claim an absence once this ticket has started a request.
        try:
            s.check_pending_intent(t)
        except (ValueError, OSError) as exc:
            raise _GateClosed(self.admitted_end is not None) from exc
        if cancelled:
            raise _GateClosed(False)
        try:
            self._confirm_change()
            self.owner.confirm_write_window()
        except (BindingChanged, OSError, ValueError) as exc:
            raise _GateClosed(True) from exc
        # _window advances next before admission. A denied request must
        # never move the recorded boundary of possible writes.
        self.admitted_end = self.next

    def _write_request(self, ticket, first, count, actual):
        offset, length = first*self.unit, count*self.unit
        self._window(offset, length, True)
        with ExitStack() as stack:
            if ticket.action.method == "zero":
                # Each iovec points at the same aligned, anonymous zero pages.
                # Reads and unique pattern bytes must never overlap this way.
                parts = max(1, os.sysconf("SC_IOV_MAX"))
                tile = max(ZERO_BUFFER_BYTES, ((count+parts-1)//parts)*self.unit)
                tile = min(tile, length)
                full, tail = divmod(length, tile)
                buffers = [stack.enter_context(_aligned_buffer(tile, self.unit))] * full
                if tail:
                    buffers.append(stack.enter_context(_aligned_buffer(tail, self.unit)))
            else:
                buffer = stack.enter_context(_aligned_buffer(length, self.unit))
                for delta in range(0, length, IO_BUFFER_BYTES):
                    size = min(IO_BUFFER_BYTES, length-delta)
                    buffer[delta:delta+size] = self._payload(
                        ticket.action.method, first+delta//self.unit, size//self.unit)
                    between_batches()
                    if self.session.actor is Actor.PAUSE_REQUESTED:
                        pause_preparation(self.session, ticket)
                    if self.session.actor is Actor.DRAINING:
                        raise _GateClosed(False)
                buffers = [buffer]
            self.session.check_pending_intent(ticket)
            stack.enter_context(self.owner.write_window())
            # Never issue the remainder of a short direct write.
            try:
                written = call(os.pwritev, self.owner.disk_fd, buffers, offset,
                               before=self._admit_write, proc=self.owner._proc)
            except OSError as exc:
                # An error may still have changed the entire submitted range.
                self.owner.observe_write(length)
                if (exc.errno != errno.EIO or self.ticket.action.method not in ("zero", "pattern")
                        or (ticket.retry and ticket.action.span != (first, first+count))):
                    raise
                # An EIO may have changed any part of this request. Do not
                # infer its content, its absence or an unsubmitted suffix
                # inside the request. No second write on the same ticket.
                self._fence()
                raise _InterruptedWrite(offset, length) from exc
            # Keep a syscall receipt even if the following station observation,
            # digest or corrective read fails. None of these bytes earns
            # coverage until ordinary settlement. Never extend a short return.
            if written == length:
                self.returned_end = offset + length
            self.owner.observe_write(written)
            if written != length:
                raise OSError("unsettled direct write")
            for part in buffers:
                with memoryview(part) as view:
                    for start in range(0, len(view), IO_BUFFER_BYTES):
                        actual.update(view[start:start+IO_BUFFER_BYTES])
                        between_batches()
            if ticket.retry:
                # Hash submitted data before reusing any of the aligned pages.
                self._confirm(ticket.action.method, offset, buffers)
        self.completed += length

    def _confirm(self, method, offset, buffers):
        self._fence()
        # A vector of overlapping zero pages can only be read back one
        # part at a time. Regenerate the reference independently of the
        # overwritten mapping, including the absolute LBA of every batch.
        for part in buffers:
            _read_into(self.owner, offset, part, self._idle)
            for pos in range(0, len(part), IO_BUFFER_BYTES):
                size = min(IO_BUFFER_BYTES, len(part)-pos)
                want = self._payload(method, (offset+pos)//self.unit, size//self.unit)
                if part[pos:pos+size] != want:
                    raise OSError("corrective readback differs")
                between_batches()
            offset += len(part)

    def _fence(self):
        def observe():
            self.session.check_pending_intent(self.ticket)
            self._idle()
        _dispatch(self.owner, os.fsync, observe=observe)
        self.owner.check_dispatch()

    def barrier(self):
        self._recheck(self.ticket)
        if self.ticket.action.method != "flush":
            raise PermissionError("need an issued persistence request")
        _dispatch(self.owner, os.fsync, observe=self._idle)

    def poll(self, now, *, timeout=0):
        if self.settled:
            return
        s, ticket = self.session, self.ticket
        s._check_ticket(ticket)
        if s.actor is Actor.PAUSE_REQUESTED:
            s.observe_paused(ticket, s.actor_revision)
        if s.actor is Actor.PAUSED:
            sleep(min(0.05,timeout))
            return
        if s.actor is Actor.RESUME_REQUESTED:
            s.observe_resumed(ticket, s.actor_revision)
        try:
            count = next(self.stream)
        except _ReadStopped as stop:
            report = Report(s.plan.target, "interrupted-read", captured_for=ticket,
                            hole=(stop.args[0]//self.unit, ticket.action.span[1]))
        except _InterruptedWrite as cut:
            offset, length = cut.args
            report = Report(s.plan.target, "interrupted-write", captured_for=ticket,
                            hole=(offset//self.unit, (offset+length)//self.unit))
        except _GateClosed as stop:
            self.settled = True
            if stop.lost:
                report = Report(None,"lost")
            elif not self.completed:
                report = Report(s.plan.target,"busy",captured_for=ticket)
            else:
                lo, hi = ticket.action.span
                report = Report(s.plan.target,"fault",hole=(lo+self.completed//self.unit,hi),
                                unsubmitted="cancelled-before-next-request",captured_for=ticket)
        except StopIteration as result:
            report = result.value
        else:
            s.progress(ticket, count)
            return
        self.settled = True
        if (METHODS[ticket.action.method].effect == "write" and self.admitted_end is None
                and report.result in ("lost", "unknown")):
            s._deny_dispatch(ticket, now)
            return
        self._deliver(report, now)

    def _deliver(self, report, now):
        # Settlement can still lose custody or the journal acknowledgement.
        # Capture progress before either can turn a cut into an unknown.
        ticket, s = self.ticket, self.session
        progress = None
        if (self.admitted_end is not None and ticket.action.method in ("zero", "pattern")
                and report.result in ("lost", "unknown", "fault", "interrupted-write")):
            progress = self.returned_end, self.admitted_end
        s.settle(ticket, s.binding.witnessed(ticket, report, write_progress=progress), now)


class _Progress:
    """Expose only the foreground protocol. The byte sink belongs to the recipe."""
    __slots__ = ("__worker",)

    def __init__(self, worker):
        self.__worker = worker

    @property
    def settled(self):
        return self.__worker.settled

    @property
    def uncertain(self):
        return self.__worker.uncertain

    def poll(self, now, *, timeout=0):
        self.__worker.poll(now,timeout=timeout)


@contextmanager
def transfer(owner, s, ticket, cancelled):
    if (s.active is not ticket or ticket is None or s.binding is not owner.binding or s.binding.opened.handle is not owner
            or ticket.action.method not in ("read","readback","write","pattern","zero",
                                            "verify","compare","stability","flush","probe")):
        raise PermissionError("need a byte ticket for this exact owner")
    s.claim_worker(ticket)
    job = _Transfer(owner,s,ticket,cancelled)
    if cancelled() or s.submission_cancelled(ticket):
        job.settled = True
        report = Report(s.plan.target,"busy",captured_for=ticket)
        s.settle(ticket,s.binding.witnessed(ticket,report),s.clock)
    try:
        yield _Progress(job)
    finally:
        if not job.settled and s.active is ticket:
            job.stream.close()
            # There is no child to reap. Interrupted work cannot earn
            # coverage, absence or a second right to issue the operation.
            job._deliver(Report(s.plan.target, "unknown"), s.clock)
