"""Typed intent and settlement shared by the session and evidence store."""
from dataclasses import dataclass
import hashlib
import platform
import sys
from typing import Optional, Tuple

from .geometry import EXT4_CHILD_BYTES, array_blocks, block_unit
from .model import Action, Content, Decision, Health
from .version import VERSION

OFFLINE_BUILD = "DiskTest 0.9 RC18 offline"
LINUX_BUILD = "DiskTest "+VERSION+" Linux SAS"
LINUX_SAT_BUILD = "DiskTest "+VERSION+" Linux SAT"

_Interval = Tuple[int, int]


def identity_digest(identity):
    return hashlib.sha256(identity.encode("utf-8", "surrogatepass")).hexdigest()


def metadata_sizes(unit):
    """Exact front and backup bytes in the one supported scratch profile."""
    if not block_unit(unit):
        raise ValueError("invalid metadata unit")
    table = array_blocks(unit)*unit
    return table + 2*unit, table + unit


@dataclass(frozen=True)
class ScratchScope:
    child: Tuple[int, int]
    regions: Tuple[_Interval, _Interval]
    limit: int
    child_instance: Optional[int] = None
    child_digest: Optional[str] = None
    ext4: bool = False

    @property
    def extent(self):
        return self.regions[0][1], self.regions[1][0]

    @property
    def child_limit(self):
        return 2*EXT4_CHILD_BYTES if self.ext4 else 0

    @classmethod
    def for_image(cls, child, logical, capacity):
        first, last = metadata_sizes(logical)
        if (not block_unit(logical) or type(capacity) is not int
                or capacity % logical or capacity <= first + last or type(child) is not tuple
                or len(child) != 2 or not all(type(n) is int and 0 <= n < 2**32 for n in child)):
            raise ValueError("invalid metadata scope")
        return cls(child, ((0, first), (capacity-last, capacity)), 2*(first+last))

    def matches(self, logical, capacity):
        if (type(self.regions) is not tuple or len(self.regions) != 2 or type(self.limit) is not int
                or any(type(span) is not tuple or len(span) != 2 or not all(type(k) is int for k in span)
                       for span in self.regions)):
            return False
        if self.child_instance is not None or self.child_digest is not None:
            if (type(self.child_instance) is not int or not 0 < self.child_instance < 2**63
                    or type(self.child_digest) is not str or len(self.child_digest) != 64
                    or any(c not in "0123456789abcdef" for c in self.child_digest)):
                return False
        if type(self.ext4) is not bool or (self.ext4 and (
                self.child_instance is None or logical not in (512, 4096)
                or self.extent[1] - self.extent[0] != EXT4_CHILD_BYTES)):
            return False
        expected = self.for_image(self.child, logical, capacity)
        return self.limit == expected.limit and self.regions == expected.regions


def partial_prefix(method, span, end):
    """Only a whole-write method can settle a known strict prefix."""
    return (method in ("zero", "pattern") and type(end) is int
            and span[0] < end < span[1])


def principal_change(method, span, retry):
    """Known initial sweep exposure, separate from the retry allowance."""
    if not retry and method in ("zero", "pattern") and span is not None:
        return span[1] - span[0]
    return 0


def charge(method, span, retry):
    """Reserve the same extent in the caller's units (blocks or bytes)."""
    size = span[1] - span[0] if span else 0
    return size if method == "write" else 0, size if retry else 0


@dataclass(frozen=True)
class Intent:
    session: str
    approval: str
    target: str
    generation: int
    ticket: int
    method: str
    span: _Interval
    logical: int = 1  # raw byte fixtures use unit one
    revision: int = 1
    route: str = "primary"
    retry: bool = False

    def charge(self):
        return charge(self.method, self.span, self.retry)


@dataclass(frozen=True)
class ChildWrite:
    """Image identity at creation and removal. A submission alone earns no credit."""
    span: _Interval
    uuid: str
    digest: str
    synced: bool = False
    checked: bool = False
    deferred: bool = False

    def valid(self, scope):
        return (type(self.span) is tuple and self.span == scope.extent
                and all(type(n) is int for n in self.span)
                and type(self.synced) is bool and type(self.checked) is bool
                and type(self.deferred) is bool and (not self.deferred or (self.synced and not self.checked))
                and (not self.checked or self.synced)
                and self.uuid != "0"*32 and all(
                    type(value) is str and len(value) == count and all(c in "0123456789abcdef" for c in value)
                    for value, count in ((self.uuid, 32), (self.digest, 64))))


@dataclass(frozen=True)
class Settlement:
    """Observable settled effect. Partial asserts an exact change and no others."""

    intent: Intent
    effect: str
    span: Optional[_Interval] = None
    attempted_cut: bool = False
    metadata_bytes: int = 0
    # Only an interrupted direct write carries this byte boundary. Everything
    # from here to span[1] was exposed but earns no coverage.
    failed_from: Optional[int] = None
    native_digest: Optional[str] = None
    # One submitted GPT window without its matching, synced return.
    pending_metadata: Optional[_Interval] = None
    child: Optional[ChildWrite] = None
    layout_conflict: bool = False
    # None for an ordinary pre-write read, zero for an interrupted read,
    # otherwise the exact number of matching bytes in a short first read.
    front_read_prefix: Optional[int] = None
    # Absolute ends of fully returned requests and of the last admission.
    # Equal ends mean the worker stopped between two requests.
    write_progress: Optional[_Interval] = None


@dataclass(frozen=True)
class Resolution:
    """Evidence following an uncertain settlement. Never replaces the original."""

    intent: Intent
    effect: str
    span: Optional[_Interval]
    witness: str
    checked_child: bool = False
    # A contradictory write claim is evidence only. Its span carries the
    # claimed bytes and never contributes a second debit or any coverage.
    claim: Optional[str] = None

@dataclass(frozen=True)
class CounterLink:
    """The enclosing review binds the session, revision and target scope."""
    raw_id: str
    sequence: int
    started: int
    ended: int
    domain: str
    remapped: int
    pending: int
    uncorrected: int

    @classmethod
    def from_sample(cls, sample):
        at = sample.capture
        return cls(at.raw_id, at.sequence, at.started, at.ended, sample.domain,
                   sample.remapped, sample.pending, sample.uncorrected)

    def matches(self, health, clock):
        return (type(health) is Health and type(health.media_errors) is int
                and health.media_errors == self.uncorrected
                and all(type(v) is str and v.strip() for v in (self.domain, self.raw_id))
                and all(type(n) is int and n >= 0 for n in (self.sequence, self.started, self.ended,
                                                           self.remapped, self.pending, self.uncorrected))
                and self.started <= self.ended <= clock)


@dataclass(frozen=True)
class RevisedWork:
    """The binding and immutable obligations in one new approval event."""
    long_step: str
    principal_bytes: int
    required: Tuple[str, ...]
    end_content: str
    sample_limit: int
    retry_limit: int
    generation: int
    attachment: int
    policy: str
    tail_sample: bool = False
    principal_write_limit: Optional[int] = None
    stability_seconds: Optional[int] = None
    sample_alternative: Optional[str] = None
    rule_ids: Tuple[str, ...] = ()

    @classmethod
    def from_plan(cls, plan, generation):
        unit = plan.target.logical
        return cls(plan.order.long_step, plan.procedure.principal_bytes, plan.procedure.required,
                   plan.procedure.end_content, plan.write_limit_blocks*unit, plan.retry_write_blocks*unit,
                   generation, plan.target.instance, plan.digest, plan.order.tail_sample,
                   plan.principal_write_limit, plan.stability_seconds, plan.sample_alternative, plan.rule_ids)


@dataclass(frozen=True)
class Review:
    """Read-only assessment for a settled transition. No live worker handle."""

    session: str
    approval: str
    revision: int
    ticket: int
    clock: int
    method: str
    result: str
    span: Optional[_Interval]
    health: Optional[Health]
    decision: Decision
    next_action: Action
    counter: Optional[CounterLink] = None
    content: Optional[Content] = None
    work: Optional[RevisedWork] = None
    read_hole: Optional[_Interval] = None
    wear_warning: Optional[Tuple[int, int]] = None
    native_digest: Optional[str] = None
    skipped: Tuple[str, ...] = ()
    stop: Optional[str] = None


@dataclass(frozen=True)
class Preview:
    """Intake evidence from before approval. Contains no permission to launch."""
    session: str
    approval: str
    order: Optional[str]
    brand: str
    identity: str
    maker: str
    media: str
    layout: str
    health: Health
    policy: str
    long_step: str
    principal_bytes: int
    sample_limit: int
    retry_limit: int
    required: Tuple[str, ...]
    end_content: str
    blocks: int
    logical: int
    pi: int
    discard_supported: bool
    build: str = OFFLINE_BUILD
    scratch: Optional[ScratchScope] = None
    tail_sample: bool = False
    model: Optional[str] = None
    serial: Optional[str] = None
    principal_write_limit: Optional[int] = None
    stability_seconds: Optional[int] = None
    sample_alternative: Optional[str] = None

    observed_brand: bool = False
    verify_counter: Optional[bool] = None
    ata_revision: Optional[str] = None
    native_digest: Optional[str] = None
    rule_ids: Tuple[str, ...] = ()

    # Older journals have no recorded runtime. Never infer one on replay.
    interpreter: Optional[str] = None

    @property
    def counter_label(self):
        return "available" if self.verify_counter else "unsupported"

    @property
    def reference(self):
        origin = " (observed)" if self.observed_brand else ""
        return (self.order or "No reference") + "  " + (self.brand or "No brand") + origin

    @classmethod
    def from_plan(cls, session, plan, health, *, scratch=None):
        target = plan.target
        return cls(session, plan.scope_digest, plan.order.number, plan.order.brand, target.identity,
                   target.brand, target.media, plan.received_layout.value, health, plan.digest,
                   plan.order.long_step, plan.procedure.principal_bytes, plan.write_limit_blocks * target.logical,
                   plan.retry_write_blocks * target.logical, plan.procedure.required, plan.procedure.end_content,
                   target.blocks, target.logical, target.pi, target.discard_supported, scratch=scratch,
                   tail_sample=plan.order.tail_sample, model=target.model, serial=target.serial,
                   principal_write_limit=plan.principal_write_limit, stability_seconds=plan.stability_seconds,
                   sample_alternative=plan.sample_alternative, observed_brand=plan.order.observed_brand,
                   rule_ids=plan.rule_ids, interpreter=sys.implementation.name+" "+platform.python_version())
