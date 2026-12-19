"""Facts at the boundary of a single session. All spans are half-open LBAs."""
from dataclasses import dataclass
from typing import Optional, Tuple

Span = Tuple[int, int]


@dataclass(frozen=True)
class Target:
    identity: str
    instance: int
    brand: str
    media: str
    blocks: int
    logical: int
    pi: int
    exclusive: bool
    ordinary: bool
    supported: bool


@dataclass(frozen=True)
class Order:
    number: str
    brand: str
    allow_writes: bool
    scratch: bool = False
    discard: bool = False


@dataclass(frozen=True)
class Health:
    non_medium: int
    media_errors: int
    life_left: Optional[int] = None
    spare: Optional[int] = None


@dataclass(frozen=True)
class Action:
    method: str
    reason: str
    span: Optional[Span] = None
    wake: Optional[int] = None


@dataclass(frozen=True)
class Report:
    """A settled observation. A progress report is never a receipt."""
    target: Optional[Target]
    result: str
    health: Optional[Health] = None
    hole: Optional[Span] = None


@dataclass(frozen=True)
class Decision:
    grade: Optional[str]
    missing: Tuple[str, ...]
    failures: Tuple[str, ...]
