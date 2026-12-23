"""Typed UI requests and observed worker states for one session."""
from dataclasses import dataclass
from enum import Enum
from typing import Optional


class DispatchWithdrawn(PermissionError):
    """The pre-issue check refused the operation and recorded the loss."""


class Command(Enum):
    INTERRUPT = "interrupt"
    RESUME = "resume"
    FINISH = "finish"
    END = "end"
    SKIP = "skip"
    REOPEN = "reopen"
    DECLINE = "decline"
    EXIT = "exit"


class Actor(Enum):
    IDLE = "idle"
    RUNNING = "running"
    PAUSE_REQUESTED = "pause-requested"
    PAUSED = "paused"
    RESUME_REQUESTED = "resume-requested"
    DRAINING = "draining"
    UNCERTAIN = "uncertain"


@dataclass(frozen=True)
class ControlRequest:
    revision: int
    ticket: Optional[int]
    command: Command
    method: Optional[str] = None


@dataclass(frozen=True)
class ControlStatus:
    revision: int
    ticket: Optional[int]
    actor: Actor
    actor_revision: int
    panel_open: bool
    ending: bool
    inspection: Optional[str] = None
    draining_ticket: Optional[int] = None


@dataclass(frozen=True)
class ReopenPreview:
    plan: object
    revision: int
    method: Optional[str]
    expires_at: Optional[int] = None


class Effect(Enum):
    ABSENT = "absent"
    COMPLETE = "complete"
    PARTIAL = "partial"
    INTERRUPTED = "interrupted"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class EffectReceipt:
    ticket: object
    target: object
    worker_settled: bool
    effect: Effect
    witness: str
    prefix_end: Optional[int] = None
