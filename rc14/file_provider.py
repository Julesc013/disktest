"""Bounded ordinary-file trials only. No path argument or device operations."""
from dataclasses import dataclass
import hashlib
import struct

from .disposable import BindingChanged, _DisposableFile
from .model import Report

_MAX_CHUNK = 1 << 20


@dataclass(frozen=True)
class Pattern:
    """v1 keys every logical block by run, target, pass, unit and absolute LBA."""
    nonce: bytes
    identity: str
    number: int
    logical: int

    def __post_init__(self):
        if (type(self.nonce) is not bytes or len(self.nonce) != 16
                or type(self.identity) is not str or not self.identity.strip()
                or type(self.number) is not int or not 0 < self.number < 2**64
                or type(self.logical) is not int or self.logical not in (512, 4096)):
            raise ValueError("invalid v1 generation")

    def _check(self, first, count):
        if (type(first) is not int or first < 0 or type(count) is not int or count <= 0
                or first + count > 2**64 or count * self.logical > _MAX_CHUNK):
            raise ValueError("invalid pattern window")

    def generate(self, first, count):
        self._check(first, count)
        key = hashlib.sha256(self.identity.encode()).digest()
        prefix = b"DiskTest/verify/v1\0" + struct.pack(">16s32sQI", self.nonce, key, self.number, self.logical)
        return b"".join(hashlib.shake_256(prefix + struct.pack(">Q", i)).digest(self.logical)
                        for i in range(first, first+count))

    def matches(self, first, payload):
        if type(payload) is not bytes or not payload or len(payload) % self.logical:
            return False
        self._check(first, len(payload)//self.logical)
        # Derive the expected address independently of the producer's packing.
        seed = b"DiskTest/verify/v1\0" + self.nonce + hashlib.sha256(self.identity.encode()).digest()
        seed += self.number.to_bytes(8, "big") + self.logical.to_bytes(4, "big")
        for offset in range(0, len(payload), self.logical):
            block = first + offset // self.logical
            expected = hashlib.shake_256(seed + block.to_bytes(8, "big")).digest(self.logical)
            if payload[offset:offset+self.logical] != expected:
                return False
        return True


class FileWorker:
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

    @property
    def pattern(self):
        target = self.session.plan.target
        return Pattern(self.nonce, target.identity, self.session.content_generation, target.logical)

    def execute(self, ticket):
        s = self.session
        target = s.plan.target
        method = ticket.action.method
        if method not in ("read", "write", "zero", "pattern", "compare", "flush", "stability", "readback"):
            raise ValueError("not a byte operation")
        if s.binding.opened.handle is not self.storage:
            raise PermissionError("worker belongs to an earlier binding")
        s.claim_worker(ticket)
        lo, hi = ticket.action.span
        unit = target.logical
        try:
            if method == "flush":
                self.storage.barrier()
            else:
                blocks = _MAX_CHUNK // unit
                for first in range(lo, hi, blocks):
                    if first != lo:
                        try:
                            s.binding.check(target)
                        except (OSError, ValueError):
                            return Report(None, "lost")
                    count = min(blocks, hi-first)
                    offset = first * unit
                    length = count * unit
                    if method in ("write", "pattern", "zero"):
                        if method == "pattern":
                            data = self.pattern.generate(first, count)
                        else:
                            data = bytes([0xA5 if method == "write" else 0]) * length
                        if self.storage.write(offset, data).span != (offset, offset+length):
                            return Report(target, "unknown")
                    else:
                        data = self.storage.read(offset, length)
                        if type(data) is not bytes or len(data) != length:
                            return Report(target, "unknown")
                        if method == "read":
                            continue
                        if method == "readback" and s.plan.surface == "pattern":
                            matches = self.pattern.matches(first, data)
                        else:
                            matches = data == bytes([0 if method == "readback" else 0xA5]) * length
                        if not matches:
                            return Report(target, "mismatch")
        except BindingChanged:
            return Report(None, "lost")
        except OSError:
            return Report(target, "unknown")
        return Report(target, "ok", captured_for=ticket)
