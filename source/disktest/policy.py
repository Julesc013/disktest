"""All choices affecting an order live here. Device protections cannot be waived."""
from dataclasses import dataclass
from typing import Tuple

from .model import Plan, Unsafe

SAMPLE_BYTES = 64 * 1024
LAYOUT_MIN = 128 * 1024 * 1024
SUPPORTED_SECTORS = (512, 4096)


def layout_exception():
    return f"Not applicable — below {LAYOUT_MIN // (1024 * 1024)} MiB for GPT and ext4"


@dataclass(frozen=True)
class Restriction:
    code: str
    reason: str
    overridable: bool = False


# A specific workshop may add (order prefix, brand, restriction) rows.
RULES: Tuple[Tuple[str, str, Restriction], ...] = ()


def protected(use):
    if use.system_ids:
        return "active system storage"
    if use.swap_ids:
        return "active swap"
    return ""


def use_issues(use):
    issues = list(use.conflicts + use.unknowns)
    if protected(use):
        issues.append(protected(use))
    if use.holders:
        issues.append(f"active mapped consumers {sorted(use.holders)}")
    return issues


def device_rules(disk, use):
    rules = [Restriction("use", reason) for reason in use_issues(use)]
    if disk.logical_bytes not in SUPPORTED_SECTORS or disk.capacity_bytes % disk.logical_bytes:
        rules.append(Restriction("sector", "unsupported logical sector geometry"))
    if disk.capacity_bytes < 4 * SAMPLE_BYTES:
        rules.append(Restriction("size", "insufficient room for the sample"))
    return rules


def check_intake(disk, use, order):
    rules = device_rules(disk, use)
    if order.brand.strip().upper() in {"EMC", "3PAR", "SUN"}:
        rules.append(Restriction("specialist", "This order brand requires specialist handling"))
    for prefix, brand, rule in RULES:
        if order.reference.startswith(prefix) and order.brand.casefold() == brand.casefold():
            if not rule.overridable or rule.code not in order.exceptions:
                rules.append(rule)
    return rules


def resolve_order(disk, use, health, order):
    problems = check_intake(disk, use, order)
    if problems:
        raise Unsafe(problems[0].reason)
    if not health.fields and not order.continued_without_health:
        raise Unsafe("Missing health decision")
    if order.mode not in ("read", "zero"):
        raise Unsafe("Choose Read or Zero")
    start = (disk.capacity_bytes // 2 // disk.logical_bytes) * disk.logical_bytes
    return Plan(disk, use, health, order, (start, start + SAMPLE_BYTES),
                disk.capacity_bytes >= LAYOUT_MIN)
