"""Typed intent and settlement shared by the session and evidence store."""
from dataclasses import dataclass
from typing import Optional, Tuple

from .model import Action, Decision, Health

_Interval = Tuple[int, int]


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
class Settlement:
    """Observable settled effect. Partial asserts an exact change and no others."""

    intent: Intent
    effect: str
    span: Optional[_Interval] = None
    attempted_cut: bool = False


@dataclass(frozen=True)
class Resolution:
    """Evidence following an uncertain settlement. Never replaces the original."""

    intent: Intent
    effect: str
    span: Optional[_Interval]
    witness: str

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


@dataclass(frozen=True)
class Preview:
    """Intake evidence from before approval. Contains no permission to launch."""
    session: str
    approval: str
    order: str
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
    build: str = "DiskTest 0.9 RC14 offline"

    @classmethod
    def from_plan(cls, session, plan, health):
        target = plan.target
        return cls(session, plan.scope_digest, plan.order.number, plan.order.brand, target.identity,
                   target.brand, target.media, plan.received_layout.value, health, plan.digest,
                   plan.order.long_step, plan.procedure.principal_bytes, plan.write_limit_blocks * target.logical,
                   plan.retry_write_blocks * target.logical, plan.procedure.required, plan.procedure.end_content)
