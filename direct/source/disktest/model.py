"""Order vocabulary for review. No parsing, policy evaluation or host access."""

from dataclasses import dataclass
from pathlib import Path
from typing import Callable, FrozenSet, Literal, Mapping, Optional, Tuple, Union

DeviceId = Tuple[int, int]  # Kernel major and minor within this observation.
Span = Tuple[int, int]  # [start, end) in bytes.
Graph = Mapping[DeviceId, FrozenSet[DeviceId]]
Arguments = Tuple[str, ...]


@dataclass(frozen=True)
class TargetRequest:
    reference: str
    inspect_only: bool  # Applies even to a device that could be tested.


@dataclass(frozen=True)
class Device:
    path: Path
    dev_id: DeviceId
    generation: Optional[int]
    stable_id: Optional[str]
    model: Optional[str]
    serial: Optional[str]
    capacity_bytes: Optional[int]
    logical_bytes: Optional[int]
    physical_bytes: Optional[int]
    medium: Optional[str]
    transport: Optional[str]
    controller: Optional[str]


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
    fields: Mapping[str, object]  # Carry units and source scope with the value.
    status_bits: Optional[int]
    gaps: Tuple[str, ...]
    adverse_evidence: Tuple[str, ...]


@dataclass(frozen=True)
class Restriction:
    code: str
    reason: str
    disposition: Literal["technical", "fixed", "overridable", "missing-health"]


@dataclass(frozen=True)
class Order:
    reference: str
    brand: str
    requested_mode: str
    return_state: str
    save_log: bool
    accepted_exceptions: Tuple[str, ...]
    continued_without_health: bool


@dataclass(frozen=True)
class Policy:
    sample_spans: Tuple[Span, ...]
    critical_indicators: Tuple[str, ...]
    wear_warn_used: int
    wear_reject_used: int
    overridable_rules: FrozenSet[str]
    discard_enabled: bool = False


@dataclass(frozen=True)
class Step:
    step_id: str
    kind: str
    span: Optional[Span]


@dataclass(frozen=True)
class Plan:
    revision: int
    device: Device
    order: Order
    initial_health: Health
    mode: str
    policy_snapshot: Policy
    steps: Tuple[Step, ...]
    effects: Tuple[str, ...]
    mounts_to_release: Tuple[Mount, ...]
    required_proof: Tuple[str, ...]
    required_end_state: str
    file_test_bytes: int


@dataclass(frozen=True)
class OpenTarget:
    """Live only. A descriptor or saved identity can never stand in for consent."""

    device: Device
    fd: int
    claim_fd: int
    allowed: Span


@dataclass(frozen=True)
class Completion:
    argv: Arguments
    launched: bool
    exit_code: Optional[int]
    signal: Optional[int]
    errno: Optional[int]
    output_refs: Tuple[Path, ...]
    bytes_reported: Optional[int]
    settled: bool


@dataclass(frozen=True)
class Attempt:
    step: Step
    attempt_no: int
    started_ns: int
    finished_ns: Optional[int]
    outcome: Literal["running", "pending", "completed", "failed", "skipped", "unavailable"]
    reason: str
    retry_at_ns: Optional[int]
    confirmed: Tuple[Span, ...]


@dataclass(frozen=True)
class Control:
    step_id: Optional[str]
    attempt_no: Optional[int]
    choice: Literal["resume", "skip", "end"]


@dataclass(frozen=True)
class FileProof:
    child_id: DeviceId
    first_mount: Mount
    second_mount: Optional[Mount]
    expected_bytes: int
    bytes_written: int
    flush_confirmed: bool
    bytes_compared: int
    matched: bool
    released: bool


@dataclass(frozen=True)
class Fact:
    sequence: int
    observed_ns: int
    stage: str
    operation: str
    detail: str
    reason: Optional[str]
    argv: Optional[Arguments]
    observation: Optional[Union[Use, Health, Attempt, Completion, FileProof, Control]]


Emit = Callable[[Fact], None]


@dataclass(frozen=True)
class Result:
    grade: Optional[Literal["PASS", "FAIL"]]
    basis: Tuple[str, ...]
    limited_coverage: bool
    missing_critical: Tuple[str, ...]
    missing_optional: Tuple[str, ...]
    remaining: Tuple[Span, ...]
    content: str
    procedure_status: str
    delivery_status: str
