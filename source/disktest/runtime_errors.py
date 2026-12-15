"""Typed operational stops, internal faults and finalization outcomes."""
import traceback
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional


class CheckError(Exception):
    """A failed safety gate or operation, never permission to continue writes."""


class DiagnosticDeadline(CheckError):
    """An expired observation is unavailable and grants no permission."""
    stop_kind = "timeout"


class MediaFinding(CheckError):
    """Keep the observed values separate from their human presentation."""
    def __init__(self, facts):
        super().__init__("New health/error evidence requires investigation before any further workload")
        self.facts = facts


class IdentityConflict(CheckError):
    """A reported identity contradicts the audited target; never a capability gap."""
    stop_kind = "identity-changed"


TARGET_STOP_KINDS = frozenset(("consumer-conflict", "target-mounted", "target-holder",
    "target-swap", "identity-changed", "geometry-changed", "device-unavailable",
    "observer-unavailable", "thermal-stop"))


class TargetStateStop(CheckError):
    """A typed, expected safety stop; diagnostic details grant no exemption."""
    def __init__(self, stop_kind, message, details=None):
        if stop_kind not in TARGET_STOP_KINDS:
            raise ValueError("Unknown target safety stop kind")
        super().__init__(message)
        self.stop_kind = stop_kind
        self.stop_details = dict(details or {})


class HealthObservationStop(TargetStateStop):
    """A matching device was observed, but its diagnostic gate refused further access."""
    def __init__(self, current, message):
        super().__init__("observer-unavailable", message)
        self.current = current


class ReaderContention(TargetStateStop):
    """All observed foreign consumers are verified read-only whole-disk FDs.

    This is a request for quiescence, never permission to ignore a consumer.
    Only a supervised boundary may resolve it through fresh observations.
    """
    def __init__(self, message, details):
        super().__init__("consumer-conflict", message, details)


class SupervisionError(CheckError):
    """An unexpected internal failure, distinct from observed target state."""
    stop_kind = "supervisor-error"

    def __init__(self, message, details=None):
        super().__init__(message)
        self.stop_details = dict(details or {})


class AuthorityConflict(CheckError):
    """The reviewed authority no longer covers the proposed operation."""
    stop_kind = "authority-conflict"


def bounded_exception_context(error):
    """Retain types, explicit causes and code locations without frame locals."""
    chain, seen = [], set()
    current = error
    while current is not None and id(current) not in seen and len(chain) < 8:
        seen.add(id(current))
        try:
            message = str(current)
        except Exception:
            message = "Exception message could not be rendered"
        frames = traceback.extract_tb(current.__traceback__, limit=12)
        chain.append({"type": type(current).__name__, "message": message[:2000],
                      "message_truncated": len(message) > 2000,
                      "frames": [{"file": Path(frame.filename).name, "line": frame.lineno,
                                  "function": frame.name} for frame in frames]})
        current = current.__cause__ or (None if current.__suppress_context__ else current.__context__)
    return {"chain": chain, "chain_truncated": current is not None}


@dataclass(frozen=True)
class FinalizationAction:
    action: str
    status: str
    error: Optional[Dict[str, Any]] = None


@dataclass
class FinalizationReport:
    """Owned cleanup outcomes; one failed action cannot suppress another."""
    actions: List[FinalizationAction] = field(default_factory=list)


class FinalizationError(CheckError):
    """Independent resource release errors, with the original causes retained."""
    def __init__(self, message, causes):
        super().__init__(message)
        self.causes = tuple(causes)


class Cancelled(CheckError):
    pass


class OperatorQuit(Cancelled):
    """Explicitly confirmed end of the run; no new optional investigation."""


class SessionStopped(Cancelled):
    """Termination or lost interactive input; only settling and finalization remain."""


class TerminationRequested(KeyboardInterrupt):
    """A typed termination request; its wording never determines resumability."""
    def __init__(self, reason, signum=None):
        super().__init__(reason)
        self.signum = signum


class ReviewRequired(CheckError):
    """Stop progression for unresolved evidence, without calling it a media defect."""
    pass


class OptionalTestUnavailable(Exception):
    """A known unsupported optional diagnostic before any firmware dispatch."""


class SurfaceFinished(Exception):
    """An intentional workload boundary, with no failed or abandoned worker."""


class SkipStep(CheckError):
    """A deliberately skipped operation, never completed test evidence."""
    pass


class JobNotReady(CheckError):
    """An operator-only work-order prerequisite has not been confirmed."""


class Back(Exception):
    pass
