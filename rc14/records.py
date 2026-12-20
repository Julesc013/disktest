"""Typed intent and settlement shared by the session and evidence store."""
from dataclasses import dataclass
from typing import Optional, Tuple

_Interval = Tuple[int, int]


@dataclass(frozen=True)
class Intent:
    session: str
    approval: str
    target: str
    generation: int
    ticket: int
    method: str
    span: _Interval


@dataclass(frozen=True)
class Settlement:
    """Observable settled effect. Partial asserts an exact change and no others."""

    intent: Intent
    effect: str
    span: Optional[_Interval] = None


@dataclass(frozen=True)
class Resolution:
    """Evidence following an uncertain settlement. Never replaces the original."""

    intent: Intent
    effect: str
    span: Optional[_Interval]
    witness: str
