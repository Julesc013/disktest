"""B01/B09/B10. One order loop, one active attempt and a short pending list."""

from dataclasses import dataclass
from typing import Dict, List, Optional

from .command import Commands
from .model import Attempt, Control, Fact, Health, OpenTarget, Plan, Result, Step


@dataclass
class Run:
    """Order-local state. Never recover permissions from persisted evidence."""

    plan: Plan
    target: OpenTarget
    commands: Commands
    active: Optional[Attempt]
    pending: List[Step]
    latest_attempt: Dict[str, Attempt]  # Per step. Full history goes to private evidence.
    facts: List[Fact]  # Assessment summaries and unresolved evidence only.
    last_health: Health
    effect_epoch: int
    long_skip_count: int
    end_requested: bool
    stop_pending: bool


def execute(plan: Plan, target: OpenTarget, commands: Commands) -> Result:
    """Walk the approved order. Preserve outstanding effects and final health."""
    raise NotImplementedError("B01/B09")


def attempt(run: Run, step: Step) -> Attempt:
    """Recheck scope, bind one attempt and preserve the actual failure boundary."""
    raise NotImplementedError("B03/B10")


def apply_control(run: Run, choice: Control) -> None:
    """Reject stale controls. Defer the first long Skip, honour the second permanently."""
    raise NotImplementedError("B09")


def checkpoint(run: Run, phase: str) -> Health:
    """Observe before revisit, between failures and after work without recursion."""
    raise NotImplementedError("B10")


def revisit(run: Run, now_ns: int) -> Optional[Step]:
    """Select the first due independent gap. Never restart deliberately omitted work."""
    raise NotImplementedError("B09/B10")


def finish(run: Run, reason: str) -> Result:
    """Settle, reconcile authorised effects, obtain final health and assess."""
    raise NotImplementedError("B10/B11")
