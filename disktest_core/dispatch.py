"""Owned recovery route and dispatch receipts."""
import dataclasses
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

from . import runtime_errors


class RecoveryDenied(runtime_errors.CheckError):
    """Optional recovery was not admitted; the original evidence still applies."""


# These bounds are elapsed seconds for a question, not a number of unrelated
# commands. Workload replay, cooling and firmware waits have their own data
# scope, repeat/time budgets at their owning procedure boundaries.
RECOVERY_ROUTES = {
    "optional-syntax": 90.0, "read-engine": None, "smart-query": 90.0,
    "scsi-activity": 30.0, "inventory-syntax": 30.0, "kernel-syntax": 45.0, "diagnostic-range": 120.0,
    "cooling": None, "existing-firmware-wait": None, "surface-resume": None, "surface-retest": 120.0,
    "independent-continuation": None, "persistence-repeat": 300.0, "fault-observation": None, "investigation": 225.0, "setup-investigation": 225.0,
}
POLL_ROUTES = frozenset(("cooling", "existing-firmware-wait"))
PAYLOAD_ROUTES = frozenset(("surface-resume", "surface-retest"))
REPEATED_ROUTES = PAYLOAD_ROUTES | {"persistence-repeat"}


@dataclass
class RecoveryRoute:
    identifier: str
    kind: str
    target_epoch: str
    original_command: str
    reason: str
    repeat_limit: int
    deadline_monotonic: Optional[float] = None
    attempts: int = 0
    decision: Optional[bool] = None
    attempted_argv: List[Tuple[str, ...]] = field(default_factory=list)


@dataclass(frozen=True)
class DispatchReceipt:
    reservation_id: str
    owner_id: str
    route_id: str
    invocation_id: str
    argv: Tuple[str, ...]
    entered: bool = False
    spawn_attempted: bool = False
    launched: bool = False
    settled: bool = False
    command_id: str = ""
    pid: Optional[int] = None
    simulated: bool = False


@dataclass
class DispatchReservation:
    """One code-owned dispatch transition; diagnostic history has no authority."""
    reservation_id: str
    owner_id: str
    route_id: str
    invocation_id: str
    argv: Tuple[str, ...]
    entered: bool = False
    spawn_attempted: bool = False
    launched: bool = False
    settled: bool = False
    command_id: str = ""
    pid: Optional[int] = None
    simulated: bool = False

    def receipt(self):
        return DispatchReceipt(**dataclasses.asdict(self))
