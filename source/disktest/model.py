"""Observed facts and immutable order values. All ranges are [start, end) in bytes."""
from dataclasses import dataclass, field
from pathlib import Path
from typing import FrozenSet, Mapping, Optional, Tuple

DeviceId = Tuple[int, int]
Span = Tuple[int, int]
Graph = Mapping[DeviceId, FrozenSet[DeviceId]]


@dataclass(frozen=True)
class TargetRequest:
    reference: str
    inspect_only: bool
    observed: Optional["Device"] = None


@dataclass(frozen=True)
class Device:
    path: Path
    dev_id: DeviceId
    generation: Optional[int]
    stable_id: Optional[str]
    model: Optional[str]
    serial: Optional[str]
    capacity_bytes: int
    logical_bytes: int
    physical_bytes: int
    medium: Optional[str]
    transport: Optional[str]
    controller: Optional[str]
    # Display hints can appear after udev settles. Neither is part of target identity.
    link_hint: Optional[str] = field(default=None, compare=False)
    rpm: Optional[int] = field(default=None, compare=False)


@dataclass(frozen=True)
class Mount:
    mount_id: int
    dev_id: DeviceId
    path: Path
    namespace: str


@dataclass(frozen=True)
class Use:
    observed_ns: int
    backing_ids: FrozenSet[DeviceId]
    system_ids: FrozenSet[DeviceId]
    swap_ids: FrozenSet[DeviceId]
    holders: FrozenSet[DeviceId]
    mounts: Tuple[Mount, ...]
    conflicts: Tuple[str, ...]
    unknowns: Tuple[str, ...]


@dataclass(frozen=True)
class Health:
    observed_id: DeviceId
    phase: str
    sequence: int
    effect_epoch: int
    fields: Mapping[str, object]
    status_bits: Optional[int]
    gaps: Tuple[str, ...]
    adverse_evidence: Tuple[str, ...]
    optional: Tuple[str, ...] = ()
    conflicts: Tuple[str, ...] = ()
    unit_serial: Optional[str] = None
    protocol: Optional[str] = None
    disputed: FrozenSet[str] = frozenset()
    attachment: Optional[str] = None
    required: Tuple[str, ...] = ()


@dataclass(frozen=True)
class Order:
    reference: str
    brand: str
    mode: str
    save_log: bool
    continued_without_health: bool = False
    exceptions: Tuple[str, ...] = ()


@dataclass(frozen=True)
class Plan:
    device: Device
    use: Use
    initial_health: Health
    order: Order
    sample: Span
    layout: bool


@dataclass
class OpenTarget:
    device: Device
    fd: int
    claim_fd: int
    allowed: Span
    backing_ids: FrozenSet[DeviceId]


class Unsafe(RuntimeError):
    """The current plan cannot safely make the proposed change."""


@dataclass(frozen=True)
class Completion:
    argv: Tuple[str, ...]
    code: int
    out: str
    err: str
    timed_out: bool = False
    helper_error: bool = False
    cancelled: bool = False


@dataclass(frozen=True)
class Result:
    grade: Optional[str]
    reasons: Tuple[str, ...]
    complete: bool

    @property
    def code(self):
        if self.grade == "FAIL":
            return 1
        return 0 if self.complete and self.grade == "PASS" else 2
