"""B07/B08. Raw media, layout and byte evidence. No live commands here yet."""

from typing import Tuple

from .command import Commands
from .model import Completion, Device, OpenTarget, Plan, Span


def sample(target: OpenTarget, span: Span, commands: Commands) -> Tuple[Span, ...]:
    """Require approved write, targeted persistence and independent comparison."""
    raise NotImplementedError("B07")


def transfer(target: OpenTarget, span: Span, mode: str, commands: Commands) -> Completion:
    """Issue an aligned request including its tail. Verify counts separately."""
    raise NotImplementedError("B07")


def persist(target: OpenTarget, commands: Commands) -> None:
    """Confirm the selected target only. Never request a global barrier."""
    raise NotImplementedError("B07/B13")


def compare(target: OpenTarget, span: Span, expected: bytes, commands: Commands) -> bool:
    """Check the bounded sample independently, including length and final byte."""
    raise NotImplementedError("B07")


def observe_layout(target: OpenTarget, commands: Commands) -> Tuple[str, ...]:
    """Check signatures, both GPT copies, entry arrays and kernel child view."""
    raise NotImplementedError("B08")


def create_partition(target: OpenTarget, plan: Plan, commands: Commands) -> Device:
    """Create GPT and one partition. Verify the actual child before returning."""
    raise NotImplementedError("B08")


def clean_layout(target: OpenTarget, plan: Plan, commands: Commands) -> None:
    """Reinspect after any creation outcome. Reconcile only approved remnants."""
    raise NotImplementedError("B08")
