"""Owned recovery route and dispatch receipts."""
import dataclasses
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

from . import runtime_errors


class RecoveryDenied(runtime_errors.CheckError):
    """Optional recovery was not admitted; the original evidence still applies."""


RECOVERY_ROUTES = {
    "optional-syntax": 2, "read-engine": 1, "smart-query": 2,
    "inventory-syntax": 1, "kernel-syntax": 1, "diagnostic-range": 2,
    "cooling": None, "existing-firmware-wait": None, "surface-resume": None, "surface-retest": 2,
    "independent-continuation": None, "investigation": None, "setup-investigation": None,
}


@dataclass
class RecoveryRoute:
    identifier: str
    kind: str
    target_epoch: str
    original_command: str
    reason: str
    limit: int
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
