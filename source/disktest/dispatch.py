"""Owned recovery route and dispatch receipts."""
import dataclasses
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

from . import runtime_errors


@dataclass(frozen=True)
class Eligibility:
    """A policy or budget check only. Dispatch still requires live authority."""
    reason_code: str = ""
    reason: str = ""

    def __post_init__(self):
        if (not isinstance(self.reason_code, str) or not isinstance(self.reason, str)
                or bool(self.reason_code) != bool(self.reason)):
            raise ValueError("A refusal requires both a reason code and an explanation")

    @property
    def allowed(self):
        return not self.reason_code

    def __bool__(self):
        raise TypeError("Check eligibility.allowed explicitly")


class RecoveryDenied(runtime_errors.CheckError):
    """Optional recovery was not admitted; the original evidence still applies."""


# These bounds are elapsed seconds for a question, not a number of unrelated
# commands. Workload replay, cooling and firmware waits have their own data
# scope, repeat/time budgets at their owning procedure boundaries.
RECOVERY_ROUTES = {
    "layout-observation": 30.0, "smart-deadline": 90.0, "smart-empty": 90.0, "optional-syntax": 90.0, "read-engine": None, "smart-query": 90.0,
    "scsi-activity": 30.0, "inventory-syntax": 30.0, "kernel-syntax": 45.0, "diagnostic-range": 120.0,
    "cooling": None, "existing-firmware-wait": None, "surface-resume": None,
    "independent-continuation": None, "persistence-repeat": 300.0, "verification-repeat": 300.0, "fault-observation": None, "investigation": 225.0, "setup-investigation": 225.0,
}
POLL_ROUTES = frozenset(("cooling", "existing-firmware-wait"))
PAYLOAD_ROUTES = frozenset(("surface-resume",))
EXACT_REPEATS = frozenset(("persistence-repeat", "verification-repeat"))
HEALTH_REPEATS = frozenset(("smart-deadline", "smart-empty"))
REPEATED_ROUTES = PAYLOAD_ROUTES | EXACT_REPEATS | HEALTH_REPEATS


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
