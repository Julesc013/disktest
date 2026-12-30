"""B07/B11. Pure evaluation. No process, filesystem or terminal operations."""

from typing import Sequence, Tuple

from .model import Fact, Health, Plan, Result, Span


def assess(plan: Plan, facts: Sequence[Fact]) -> Result:
    """Separate condition, requested completion, contents and delivery."""
    raise NotImplementedError("B11")


def outstanding(plan: Plan, facts: Sequence[Fact]) -> Tuple[str, ...]:
    """Identify absent proof and unmet return obligations without inventing faults."""
    raise NotImplementedError("B11")


def covered(required: Span, confirmed: Sequence[Span]) -> Tuple[Span, ...]:
    """Return disjoint confirmed ranges for one identity, operation and generation."""
    raise NotImplementedError("B07")


def disclosures(limited: bool, health: Sequence[Health],
                required: Tuple[str, ...]) -> Tuple[str, ...]:
    """Combine limited coverage and missing health. Keep genuine findings intact."""
    raise NotImplementedError("B11")
