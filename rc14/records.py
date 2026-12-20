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
