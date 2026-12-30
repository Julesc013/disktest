"""B04–B06. Pure resolution of site choices within technical limits."""

from typing import Optional, Tuple

from .model import Device, Health, Order, Plan, Policy, Restriction, Use


def defaults() -> Policy:
    """Declare named workshop defaults. Leave discard off and sample scope explicit."""
    raise NotImplementedError("B06")


def check_intake(device: Device, use: Use, health: Health, order: Order,
                 policy: Policy) -> Tuple[Restriction, ...]:
    """Combine findings before review. Never allow a site override of system use."""
    raise NotImplementedError("B02/B05/B06")


def resolve_order(device: Device, use: Use, health: Health, order: Order,
                  policy: Policy, revision: int) -> Plan:
    """Set exact steps, effects, proof and return conditions for this revision."""
    raise NotImplementedError("B06")


def allowed_effect(plan: Plan, effect: str) -> Optional[str]:
    """Return the policy refusal, if any. Current device checks remain separate."""
    raise NotImplementedError("B06")
