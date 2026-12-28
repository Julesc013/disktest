"""Bounded ordinary-file trials only. No path argument or device operations."""
from contextlib import contextmanager
from dataclasses import dataclass
import errno
import hashlib
import struct

from .supervision import DOMAIN
from .inflight import between_batches
from .geometry import block_unit, IO_BUFFER_BYTES, MAX_REQUEST_BYTES
from .disposable import BindingChanged, _DisposableFile, UNISSUED, synced_write
from .layout import boundaries
from .model import Content, LayoutState, Report

_MAX_CHUNK = IO_BUFFER_BYTES


class IncompleteRead(OSError):
    """The provider returned fewer bytes than the issued request."""


@dataclass(frozen=True)
class Pattern:
    """v2 keys every logical block by run, target, pass, unit and absolute LBA."""
    nonce: bytes
    identity: str
    number: int
    logical: int

    def __post_init__(self):
        if (type(self.nonce) is not bytes or len(self.nonce) != 16
                or type(self.identity) is not str or not self.identity.strip()
                or type(self.number) is not int or not 0 < self.number < 2**64
                or not block_unit(self.logical)):
            raise ValueError("invalid v2 generation")

    def _check(self, first, count):
        if (type(first) is not int or first < 0 or type(count) is not int or count <= 0
                or first + count > 2**64 or count * self.logical > MAX_REQUEST_BYTES):
            raise ValueError("invalid pattern window")

    def producer_seed(self):
        key = hashlib.sha256(self.identity.encode()).digest()
        return DOMAIN + struct.pack(">16s32sQI", self.nonce, key, self.number, self.logical)

    def checker_seed(self):
        seed = DOMAIN + self.nonce + hashlib.sha256(self.identity.encode()).digest()
        return seed + self.number.to_bytes(8, "big") + self.logical.to_bytes(4, "big")

    def generate(self, first, count):
        from .supervision import generate_pattern
        self._check(first, count)
        return generate_pattern(self.producer_seed(), first, count, self.logical)

    def reference(self, first, count):
        """Construct the checker's bytes without using the producer's packing."""
        from .supervision import reference_pattern
        self._check(first, count)
        return reference_pattern(self.checker_seed(), first, count, self.logical)

    def matches(self, first, payload):
        if type(payload) is not bytes or not payload or len(payload) % self.logical:
            return False
        return self.reference(first, len(payload)//self.logical) == payload


class _ByteWorker:
    """Shared recipes and closure checks. A concrete owner supplies the I/O."""
    provider = "file"

    @property
    def pattern(self):
        target = self.session.plan.target
        return Pattern(self.nonce, target.identity, self.session.content_generation, target.logical)

    def _payload(self, method, first, count):
        if method == "pattern":
            return self.pattern.generate(first, count)
        if method not in ("write", "zero"):
            raise ValueError("not a byte write")
        plan = self.session.plan
        unit = plan.target.logical
        if method == "zero":
            return bytes(count*unit)
        if plan.order.tail_sample and first+count == plan.target.blocks:
            return b"\xa5"*((count-1)*unit) + b"\x5a"*unit
        return b"\xa5"*(count*unit)

    def _expected(self, block, data):
        s = self.session
        if s.plan.surface == "pattern" and s.surface.coverage.covers("persisted", block, block+1):
            return self.pattern.matches(block, data)
        if (any(lo <= block < hi for lo, hi in s.surface.confirmed_samples)
                and not s.surface.coverage.covers("written", block, block+1)):
            marker = 0x5A if s.plan.order.tail_sample and block == s.plan.target.blocks-1 else 0xA5
            return data == bytes([marker])*s.plan.target.logical
        if not s.surface.coverage.covers("written", block, block+1):
            previous = getattr(self, "received", None)
            if previous:
                return previous.get(block) == hashlib.sha256(data).digest()
        return not any(data)

    def _layout(self, ticket):
        s = self.session
        try:
            # Layout ranges may span several approved requests. Use the same
            # guarded reader for each piece, including the short final piece.
            request = getattr(self, "request_bytes", _MAX_CHUNK)
            def read(offset, length):
                chunks = []
                for delta in range(0, length, request):
                    size = min(request, length-delta)
                    chunk = self.storage.read(offset+delta, size)
                    if type(chunk) is not bytes or len(chunk) != size:
                        raise OSError("short layout read")
                    chunks.append(chunk)
                return b"".join(chunks)
            if s.plan.order.scratch and ("clear" in s.proofs or "label" not in s.proofs):
                s.binding.check_cleared_child()
            media = boundaries(self.storage.capacity, s.plan.target.logical, read,
                               expected=self._expected)
        except BindingChanged:
            return Report(None, "lost")
        except (ValueError, OSError):
            return Report(s.plan.target, "unknown")
        if media.state is not LayoutState.BLANK:
            result = media.kind
        elif s.binding.scope[0].observed_children:
            result = "kernel-child"
        else:
            result = "blank"
        return Report(s.plan.target, result, captured_for=ticket)

    def _write_request(self, ticket, first, count, actual):
        data = self._payload(ticket.action.method, first, count)
        self.session.check_pending_intent(ticket)
        unit = self.session.plan.target.logical
        offset = first*unit
        if self.session.plan.order.scratch:
            # A sample must never erase evidence of a label that reappeared
            # after removal. Include already compared endpoint samples.
            self.session.binding.check(self.session.plan.target)
            if self._layout(ticket).result != "blank":
                raise BindingChanged("scratch endpoints changed before sample")
        # A signal can arrive during the last layout or intent read. Only
        # a wholly unissued ticket can carry an absence receipt.
        if first == ticket.action.span[0] and not self.session.file_submission_ready(ticket):
            return Report(self.session.plan.target, "busy", captured_for=ticket)
        if len(data) != count*unit:
            raise OSError("incomplete write buffer")
        def expected(raw):
            return all(self._expected(first+i, raw[i*unit:(i+1)*unit]) for i in range(count))
        sample = self.session.plan.order.scratch and ticket.action.method == "write"
        receipt = self.session.binding.submit_file(ticket, offset, data, first=first == ticket.action.span[0],
                                                   expected=expected if sample else None)
        if receipt is UNISSUED:
            return Report(self.session.plan.target, "busy", captured_for=ticket)
        if not synced_write(receipt, (offset, offset+count*unit)):
            raise OSError("incomplete write")
        actual.update(data)

    @contextmanager
    def _read_request(self, offset, length):
        data = self.storage.read(offset, length)
        if type(data) is not bytes or len(data) != length:
            raise IncompleteRead("incomplete request")
        yield data

    def _comparisons(self, ticket, first, count, data):
        """Check bounded pieces at absolute LBAs, independently of submission size."""
        s, method = self.session, ticket.action.method
        unit = s.plan.target.logical
        principal = method == "readback" or (method == "probe"
                    and s.surface.coverage.covers("written", *ticket.action.span))
        pattern = self.pattern if principal and s.plan.surface == "pattern" else None
        for start in range(first, first+count, IO_BUFFER_BYTES//unit):
            n = min(IO_BUFFER_BYTES//unit, first+count-start)
            if pattern:
                reference = pattern.reference(start, n)
            else:
                reference = bytes([0 if principal else 0xA5]) * (n*unit)
                if (not principal and s.plan.order.tail_sample
                        and start+n == s.plan.target.blocks):
                    reference = reference[:-unit] + bytes([0x5A])*unit
            index = (start-first)*unit
            # Keep the comparison independent of the aligned mapping, including early mismatch returns.
            yield (start,start+n), bytes(data[index:index+n*unit]), reference

    def _check_read(self, ticket, first, count, actual, expected):
        method = ticket.action.method
        target = self.session.plan.target
        equal = True
        with self._read_request(first*target.logical, count*target.logical) as data:
            if method == "read":
                return True, None
            for span, part, reference in self._comparisons(ticket, first, count, data):
                different = part != reference
                local = method == "readback" and self.session.plan.retry_verify_mismatch
                if different and (local or method == "readback" and span != ticket.action.span):
                    if local:
                        # Preserve the checked prefix and leave the rest for the next read.
                        unit = target.logical
                        pos = next(i for i in range(0,len(part),unit)
                                   if part[i:i+unit] != reference[i:i+unit])
                        block = span[0] + pos//unit
                        span = (block, block+1)
                        part, reference = part[pos:pos+unit], reference[pos:pos+unit]
                    # Only the disputed piece enters this receipt. Later
                    # bytes were transferred but were never compared.
                    content = Content(hashlib.sha256(part).hexdigest(), self.provider+"-reader",
                                      hashlib.sha256(reference).hexdigest(), self.provider+"-checker")
                    return False, Report(target, "mismatch", captured_for=ticket, hole=span, content=content)
                expected.update(reference)
                actual.update(part)
                equal = equal and not different
                between_batches()
        return equal, None

    def _stream(self, ticket):
        s = self.session
        target, method = s.plan.target, ticket.action.method
        if method == "verify":
            return self._layout(ticket)
        lo, hi = ticket.action.span
        unit = target.logical
        actual, expected = hashlib.sha256(), hashlib.sha256()
        matched = True
        try:
            if method == "flush":
                self.storage.barrier()
            else:
                ceiling = getattr(self, "request_bytes", _MAX_CHUNK) // unit
                blocks = getattr(self, "first_request_bytes", ceiling*unit) // unit
                first = lo
                while first < hi:
                    if first != lo:
                        try:
                            self._recheck(ticket)
                        except (OSError, ValueError):
                            return Report(None, "lost")
                    count = min(blocks, hi-first)
                    if method in ("write", "pattern", "zero"):
                        report = self._write_request(ticket, first, count, actual)
                        if report is not None:
                            return report
                    else:
                        try:
                            equal, report = self._check_read(ticket, first, count, actual, expected)
                            if report is not None:
                                return report
                            matched = matched and equal
                        except OSError as exc:
                            if (s.transfer_blocks is not None and (method == "readback"
                                    or (method == s.plan.surface == "read"
                                        and (count < hi-lo or exc.errno == errno.EIO
                                             or isinstance(exc, IncompleteRead))))):
                                return Report(target, "interrupted-read", hole=(first, first+count),
                                              captured_for=ticket)
                            return Report(target, "unknown", captured_for=ticket)
                    first += count
                    # A small recovery probe is local. Regain throughput on
                    # the same ticket as soon as complete requests return.
                    blocks = min(ceiling, blocks*2)
                    yield (first-lo)*unit
        except BindingChanged:
            return Report(None, "lost")
        except OSError:
            return Report(target, "unknown", captured_for=ticket)
        content = None
        if method in ("write", "pattern", "zero"):
            content = Content(actual.hexdigest(), self.provider+"-writer")
        elif method in ("compare", "stability", "readback"):
            content = Content(actual.hexdigest(), self.provider+"-reader", expected.hexdigest(), self.provider+"-checker")
        return Report(target, "ok" if matched else "mismatch", captured_for=ticket, content=content)


class FileWorker(_ByteWorker):
    """An additional byte provider for tickets issued by the guarded Session."""

    def __init__(self, session, storage):
        target = session.plan.target
        if (type(storage) is not _DisposableFile or session.binding is None
                or session.binding.opened.handle is not storage
                or storage.capacity != target.blocks * target.logical):
            raise PermissionError("requires the exact leased ordinary file")
        self.session = session
        self.storage = storage
        self.nonce = bytes.fromhex(session.session_id)
        if len(self.nonce) != 16:
            raise ValueError("need a 16-byte trial nonce")

    def check_end_state(self):
        if self._layout(None).result != "blank":
            raise PermissionError("layout or sample changed since verification")

    def _recheck(self, ticket):
        self.session.binding.check(self.session.plan.target)

    def _transfer(self, ticket):
        stream = self._stream(ticket)
        while True:
            try:
                next(stream)
            except StopIteration as result:
                return result.value

    def execute(self, ticket):
        s = self.session
        method = ticket.action.method
        if method not in ("read", "write", "zero", "pattern", "compare", "flush", "stability", "readback", "verify", "probe"):
            raise ValueError("not a byte operation")
        if s.binding.opened.handle is not self.storage:
            raise PermissionError("worker belongs to an earlier binding")
        s.claim_worker(ticket)
        return s.binding.witnessed(ticket, self._transfer(ticket))
