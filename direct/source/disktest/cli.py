"""B01/B04/B06. One human input path. Do not call the old launcher."""

from typing import Optional, Sequence

from .model import Attempt, Control, Device, Emit, Health, Order, Plan, Restriction, Result, TargetRequest


def main(argv: Sequence[str]) -> int:
    """Stop before arguments, prompts, logs, subprocesses or device discovery."""
    raise SystemExit("DiskTest planning scaffold only. No inspection or testing was attempted.")


def read_target(argv: Sequence[str]) -> TargetRequest:
    """Keep --inspect with a supplied or prompted name. Never infer a target."""
    raise NotImplementedError("B01")


def read_order(device: Device, health: Health) -> Order:
    """Quality Order, editable order brand and optional human transcript."""
    raise NotImplementedError("B06")


def resolve_restrictions(reasons: Sequence[Restriction], choices: Sequence[str]) -> str:
    """Offer only decisions allowed for these specific intake findings."""
    raise NotImplementedError("B05/B06")


def review(plan: Plan) -> Optional[Plan]:
    """Return only the exact plan approved at Start. Otherwise return None."""
    raise NotImplementedError("B04/B06")


def ask_control(active: Optional[Attempt], long_skip_count: int) -> Control:
    """Bind a choice to the displayed attempt and name the effect of Skip."""
    raise NotImplementedError("B09")


def show_result(result: Result, emit: Emit) -> None:
    """Retain the verdict, independent disclosures and delivery state."""
    raise NotImplementedError("B11/B12")
