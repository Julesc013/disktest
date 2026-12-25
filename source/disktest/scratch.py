"""One experimental scratch partition in a newly leased ordinary file only.

There is no path input, kernel operation or device writer. The observer injects
a topology change. Both independent metadata inspection and the reserved child
mapping must agree. Only exact metadata owned by this trial can be removed.
"""
from dataclasses import dataclass
import errno
import hashlib
import struct
import zlib

from . import ext4
from .records import ChildWrite
from .geometry import (ARRAY_BYTES, ENTRY_COUNT, ENTRY_BYTES, EXT4_CHILD_BYTES, MBR_BYTES,
                       array_blocks, block_unit)
from .disposable import _DisposableFile, BindingChanged, UNISSUED, synced_write
from .layout import inspect
from .model import LayoutState, Report, Span
from .topology import Block, _devnum


@dataclass(frozen=True)
class Reservation:
    child: Block
    span: Span
    ext4: bool = False

    def validate(self, target):
        child = self.child
        if (type(child) is not Block or child.physical is not False
                or type(child.instance) is not int or child.instance <= 0 or not _devnum(child.device)
                or type(child.identity) is not str or not child.identity.strip()
                or type(self.span) is not tuple or len(self.span) != 2
                or any(type(n) is not int for n in self.span) or not block_unit(target.logical)):
            raise PermissionError("invalid reserved partition")
        count = array_blocks(target.logical)
        if self.span != (2+count, target.blocks-1-count) or self.span[0] >= self.span[1]:
            raise PermissionError("unsupported scratch geometry")
        if type(self.ext4) is not bool or (self.ext4 and (target.logical not in (512, 4096)
                or (self.span[1]-self.span[0])*target.logical != EXT4_CHILD_BYTES)):
            raise PermissionError("unsupported disposable filesystem extent")


def _windows(target, reservation, session_id):
    unit = target.logical
    last = target.blocks-1
    low, end = reservation.span
    key = hashlib.sha512(b"DiskTest fixture GPT\0"+session_id.encode()+b"\0"+target.identity.encode()).digest()
    entries = bytearray(ARRAY_BYTES)
    entries[:48] = struct.pack("<16s16sQQ", key[:16], key[16:32], low, end-1)
    def header(own, peer, location):
        raw = bytearray(unit)
        struct.pack_into("<8sIIIIQQQQ16sQIII", raw, 0, b"EFI PART", 65536, 92, 0, 0, own, peer,
                         low, end-1, key[32:48], location, ENTRY_COUNT, ENTRY_BYTES, zlib.crc32(entries))
        struct.pack_into("<I", raw, 16, zlib.crc32(raw[:92]))
        return bytes(raw)
    boot = bytearray(unit)
    boot[447:454] = bytes([0, 2, 0, 238, 255, 255, 255])
    boot[454:462] = struct.pack("<II", 1, last)
    boot[MBR_BYTES-2:MBR_BYTES] = b"\x55\xaa"
    packed = bytes(entries).ljust(array_blocks(unit)*unit, b"\0")
    return ((end*unit, packed+header(last, 1, end)),
            (0, bytes(boot)+header(1, last, 2)+packed))


def matches(storage, unit, windows, labelled, span):
    if any(storage.read(offset, len(raw)) != (raw if labelled else bytes(len(raw))) for offset, raw in windows):
        return False
    layout = inspect(storage, unit)
    if labelled:
        return layout.kind == "gpt" and layout.partitions == (span,)
    return layout.state is LayoutState.BLANK


class ScratchFile:
    def __init__(self, session, storage, notify):
        target = session.plan.target
        if (type(storage) is not _DisposableFile or session.binding is None
                or session.binding.opened.handle is not storage or session.binding.reserve is None
                or storage.capacity != target.blocks*target.logical or not session.plan.order.scratch
                or session.plan.received_layout is not LayoutState.BLANK or not callable(notify)):
            raise PermissionError("need a reserved blank disposable file and an approved scratch trial")
        self.session, self.storage, self.notify = session, storage, notify
        self.binding = session.binding
        self.windows = _windows(target, self.binding.reserve, session.session_id)

    def _claim(self, ticket):
        s, lease = self.session, self.binding
        if (ticket.action.method not in ("label", "clear") or s.binding is not lease
                or not s.plan.order.scratch or s.plan.received_layout is not LayoutState.BLANK):
            raise PermissionError("unapproved layout operation")
        s.claim_worker(ticket)
        return self._transfer(ticket)

    @staticmethod
    def _advance(work):
        """One observation turn. Only the generator's return is a receipt."""
        try:
            next(work)
        except StopIteration as finished:
            return finished.value
        return None

    def execute(self, ticket):
        """A one-shot caller cannot retain an unfinished live worker."""
        work = self._claim(ticket)
        result = self._advance(work)
        if result is None:
            work.close()
            result = Report(self.session.plan.target, "unknown")
        return self.binding.witnessed(ticket, result)

    def submit(self, ticket, now):
        """Allow the foreground loop to service controls while the mapping catches up."""
        s = self.session
        s._check_time(now)
        work = self._claim(ticket)

        def observe(at):
            s._check_ticket(ticket)
            s._check_time(at)
            result = self._advance(work)
            if result is not None:
                s.settle(ticket, self.binding.witnessed(ticket, result), at)

        observe(now)
        return observe if s.active is ticket else None

    def _child_transfer(self, ticket, staged=None):
        s, lease, storage = self.session, self.binding, self.storage
        target = s.plan.target
        history = s.journal.history
        span = history.preview.scratch.extent
        first = span[0]
        with lease.observe_layout(ticket):
            lease.check(target)
            if not matches(storage, target.logical, self.windows, True, lease.reserve.span):
                raise PermissionError("missing approved temporary partition")
            if staged is not None:
                identity, digest, data = staged
                ext4._require_empty(storage, first)
            else:
                original = history.created_child
                if not original or original.span != span:
                    raise PermissionError("no verified child to remove")
                identity, digest = bytes.fromhex(original.uuid), original.digest
                ext4._confirm(storage, first, identity, digest)
                data = bytes(EXT4_CHILD_BYTES)
        s.check_pending_intent(ticket)
        receipt = lease.submit_child(ticket, ChildWrite(span, identity.hex(), digest), data)
        if receipt is UNISSUED:
            return UNISSUED
        if not synced_write(receipt, span):
            raise OSError("filesystem write has no synced receipt")
        storage.barrier()
        if staged is not None:
            ext4._confirm(storage, first, identity, digest)
        else:
            ext4._require_empty(storage, first)
        lease.confirm_child(ticket, checked=False)
        if staged is not None:
            try:
                ext4._verify_copy(storage, first, identity, digest)
            except ext4.CheckerUnavailable:
                lease.check(target)
                s.check_pending_intent(ticket)
                ext4._confirm(storage, first, identity, digest)
                if matches(storage, target.logical, self.windows, True, lease.reserve.span):
                    lease.defer_child(ticket)
                raise
        else:
            ext4._require_empty(storage, first)
        s.check_pending_intent(ticket)
        lease.check(target)
        if not matches(storage, target.logical, self.windows, True, lease.reserve.span):
            raise PermissionError("temporary partition changed during verification")
        if staged is not None:
            ext4._confirm(storage, first, identity, digest)
        else:
            ext4._require_empty(storage, first)
        lease.confirm_child(ticket, checked=True)

    def _before_metadata(self, ticket, *, backup_written=False):
        lease, storage, target = self.binding, self.storage, self.session.plan.target
        creating = ticket.action.method == "label"
        with lease.observe_layout(ticket):
            lease.check(target)
            if lease.reserve.ext4:
                lease.check_cleared_child()
            if not backup_written:
                if not matches(storage, target.logical, self.windows, not creating, lease.reserve.span):
                    raise PermissionError("scratch input changed")
                return
            # A valid intermediate layout consists of the completed backup
            # and the untouched front. A normal GPT parser cannot prove it.
            for index, (offset, image) in enumerate(self.windows):
                expected = image if (index == 0) == creating else bytes(len(image))
                if storage.read(offset, len(image)) != expected:
                    raise PermissionError("scratch bytes changed between windows")

    def _front_input(self, ticket, original, failure):
        """Only this live worker knows the primary call has not started."""
        lease = self.binding
        offset, primary = self.windows[1]
        size = len(primary)
        prior = bytes(size) if ticket.action.method == "label" else primary
        prefix = None
        with lease.observe_layout(ticket):
            if lease.windows != self.windows[:1]:
                raise PermissionError("another backup was observed")
            if original is None and failure in (errno.EINTR, errno.EAGAIN):
                prefix = 0
            elif type(original) is not bytes or not original or original != prior[:len(original)]:
                raise PermissionError("unconfirmed primary input")
            elif len(original) < size:
                prefix = len(original)
            if prefix is not None:
                original = self.storage.reread_input(offset, size, lambda: lease.check_file_claim(ticket))
                if original != prior:
                    raise PermissionError("primary input changed during recovery")
            # Even a complete snapshot may have outlived the last proof of
            # the backup or the empty child. Validate the entire pair again.
            self._before_metadata(ticket, backup_written=True)
        return original, prefix

    def _transfer(self, ticket):
        lease, storage, target = self.binding, self.storage, self.session.plan.target
        s = self.session
        create = ticket.action.method == "label"
        try:
            staged = None
            if lease.reserve.ext4:
                if create:
                    self._before_metadata(ticket)
                    try:
                        staged = ext4._stage()
                    except (BindingChanged, OSError, ValueError):
                        # No parent write was issued. The parent must still
                        # be unchanged before recording retryable absence.
                        self._before_metadata(ticket)
                        return Report(target, "busy", captured_for=ticket)
                elif self._child_transfer(ticket) is UNISSUED:
                    return Report(target, "busy", captured_for=ticket)
            for index, (offset, image) in enumerate(self.windows, 1):
                self._before_metadata(ticket, backup_written=index == 2)
                s.check_pending_intent(ticket)
                # A control can arrive in the creator or in the last view
                # callback. The first parent submission commits this unit.
                # Drain an issued unit and its mandatory cleanup exactly once.
                if create and index == 1 and not s.file_submission_ready(ticket):
                    return Report(target, "busy", captured_for=ticket)
                data = image if create else bytes(len(image))
                span = offset, offset+len(data)
                lease.begin_layout_write(ticket, span)
                prior = bytes(len(image)) if create else image
                receipt = lease.submit_file(
                    ticket, offset, data, first=index == 1 and (create or not lease.reserve.ext4),
                    expected=lambda raw: raw == prior,
                    observe_front=(lambda raw, failure: self._front_input(ticket, raw, failure)) if index == 2 else None)
                if receipt is UNISSUED:
                    return Report(target, "busy", captured_for=ticket)
                if not synced_write(receipt, span):
                    return Report(target, "unknown")
                # Sync and correct readback are independent observations. A
                # failed read must not remove the write from the byte count.
                lease.note_layout(ticket, self.windows[:index])
                with lease.observe_layout(ticket):
                    observed = storage.read(offset, len(data))
                    if type(observed) is not bytes or observed != data:
                        raise PermissionError("scratch readback disagrees with synced bytes")
            # Both writes are charged. A failed barrier or contradictory
            # final view must survive restored bytes and a late mapping.
            with lease.observe_layout(ticket):
                storage.barrier()
                if not matches(storage, target.logical, self.windows, create, lease.reserve.span):
                    raise PermissionError("scratch windows changed after sync")
            s.check_pending_intent(ticket)
            with lease.observe_layout(ticket):
                lease.check(target)
            self.notify(create)
            while not lease.adopt_layout(target, ticket):
                # Only the exact old view may wait. Both GPT requests have
                # already synced. Keep the staged child private and return
                # to the original intent without re-entering submission.
                yield
                s.check_pending_intent(ticket)
                with lease.observe_layout(ticket):
                    if not matches(storage, target.logical, self.windows, create, lease.reserve.span):
                        raise PermissionError("scratch windows changed while awaiting the child")
                    lease.check_cleared_child()
            if staged is not None:
                self._child_transfer(ticket, staged)
        except BindingChanged:
            return Report(None, "lost")
        except (ValueError, OSError):
            return Report(target, "unknown")
        return Report(target, "ok", captured_for=ticket)
