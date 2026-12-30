"""B05/B10. Query for missing evidence, keeping useful partial observations."""

from typing import FrozenSet, Optional, Tuple

from .command import Commands
from .model import Arguments, Completion, Device, Health


def observe(device: Device, phase: str, effect_epoch: int, commands: Commands) -> Health:
    """Collect device-bound observations and explicitly record unavailable data."""
    raise NotImplementedError("B05/B10")


def next_query(device: Device, gaps: Tuple[str, ...],
               tried: FrozenSet[Arguments]) -> Optional[Arguments]:
    """Choose a relevant observational method or exhaust the available routes."""
    raise NotImplementedError("B05")


def parse_health(device: Device, reply: Completion, phase: str,
                 sequence: int, effect_epoch: int) -> Health:
    """Keep valid fields, scope, status bits and decoder errors distinct."""
    raise NotImplementedError("B05")


def compare_health(before: Health, after: Health) -> Tuple[str, ...]:
    """Require comparable source, identity and units to attribute a change."""
    raise NotImplementedError("B05/B10")


def missing_indicators(health: Health, required: Tuple[str, ...]) -> Tuple[str, ...]:
    """List actual missing critical fields and preserve measured zeroes."""
    raise NotImplementedError("B05/B11")
