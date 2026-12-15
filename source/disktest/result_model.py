"""Recorded outcome, immutable assessment and coverage arithmetic."""
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple

from . import runtime_errors


@dataclass
class Outcome:
    verdict: str = "INCOMPLETE"
    failures: List[str] = field(default_factory=list)
    limitations: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    completed: List[str] = field(default_factory=list)
    read_bytes: int = 0
    written_bytes: int = 0
    compared_bytes: int = 0
    final_state: str = "unchanged / not established"
    mutation_attempted: bool = False
    partial_io_unknown: bool = False
    stage_results: List[Dict[str, Any]] = field(default_factory=list)
    final_health: Dict[str, Any] = field(default_factory=dict)
    final_observation: Dict[str, Any] = field(default_factory=dict)
    diagnostic_notes: List[str] = field(default_factory=list)
    optional_gaps: List[str] = field(default_factory=list)
    full_written_bytes: int = 0
    full_compared_bytes: int = 0
    persisted_bytes: int = 0
    coverage: Dict[str, List[Tuple[int, int]]] = field(default_factory=dict)
    current_coverage: Dict[str, List[Tuple[int, int]]] = field(default_factory=dict)
    findings: List[Dict[str, Any]] = field(default_factory=list)
    required_missing: List[str] = field(default_factory=list)
    skipped: List[str] = field(default_factory=list)
    stopped_unsafe: bool = False
    path_fault: bool = False
    media_failed: bool = False
    thermal_fault: bool = False
    peak_temperature: Optional[float] = None
    temperature_samples: int = 0
    temperature_events: List[Dict[str, Any]] = field(default_factory=list)
    command_seconds: float = 0.0
    paused_seconds: float = 0.0
    disposition: str = "incomplete"
    assessment: Optional["OutcomeAssessment"] = None
    recovery_events: List[Dict[str, Any]] = field(default_factory=list)
    completion_records: List[Dict[str, Any]] = field(default_factory=list)
    operation_states: List[Dict[str, Any]] = field(default_factory=list)
    internal_errors: List[Dict[str, Any]] = field(default_factory=list)
    session_failures: List[str] = field(default_factory=list)
    finalization_report: List[Dict[str, Any]] = field(default_factory=list)
    session_interrupted: bool = False
    unsuccessful_firmware: bool = False
    surface: Dict[str, Dict[str, Any]] = field(default_factory=dict)


def merge_ranges(ranges, start, length, capacity):
    """Union verified byte intervals; overlapping retries never inflate coverage."""
    if any(type(v) is not int for v in (start, length, capacity)) or start < 0 or length <= 0 or capacity <= 0 or start + length > capacity:
        raise runtime_errors.CheckError("Coverage range is invalid or outside the observed capacity")
    values = list(ranges) + [(start, start + length)]
    if any(type(a) is not int or type(b) is not int or not 0 <= a < b <= capacity for a, b in values):
        raise runtime_errors.CheckError("Existing coverage contains an invalid interval")
    merged = []
    for a, b in sorted(values):
        if merged and a <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(b, merged[-1][1]))
        else:
            merged.append((a, b))
    return merged


def subtract_range(ranges, start, length):
    """Remove only the overlapping half-open bytes; input intervals stay intact."""
    end = start + length
    result = []
    for lo, hi in ranges:
        if hi <= start or lo >= end:
            result.append((lo, hi))
        else:
            if lo < start:
                result.append((lo, start))
            if hi > end:
                result.append((end, hi))
    return result


def coverage_bytes(ranges):
    return sum(end - start for start, end in ranges)


@dataclass(frozen=True)
class OutcomeAssessment:
    """One immutable assessment of the evidence available at a boundary."""
    verdict: str
    required_missing: Tuple[str, ...]
    unresolved_findings: Tuple[str, ...]
    open_notices: Tuple[str, ...]
    disposition: str = "incomplete"
    exit_code: int = 130
    pass_category: str = ""
    drive_fault_confirmed: bool = False
    execution_stopped_unsafe: bool = False
    read_dispute: str = ""

    @property
    def public_verdict(self):
        """Project the current public label independently of the process exit."""
        return public_verdict(self.disposition)


def public_verdict(disposition, schema=2):
    if schema >= 2:
        if disposition == "diagnostics-complete":
            return Verdict.DIAGNOSTICS
        if disposition in ("error-connection", "error-thermal", "error-diagnostics", "blocked-requirements"):
            return Verdict.BLOCKED
        if disposition == "interrupted":
            return Verdict.INCOMPLETE
    if disposition == 'pass-fast':
        return Verdict.FAST
    if disposition == 'hold':
        return Verdict.HOLD
    if disposition == 'pass':
        return Verdict.PASS
    if disposition == 'fail-drive':
        return Verdict.FAIL
    if disposition.startswith('stop') or disposition == 'inventory':
        return Verdict.STOP
    return Verdict.ERROR


class Verdict(str, Enum):
    PASS = 'PASS'
    FAST = 'PASS · FAST'
    HOLD = 'HOLD'
    FAIL = 'FAIL'
    STOP = 'STOP'
    INCOMPLETE = 'INCOMPLETE'
    BLOCKED = 'BLOCKED'
    DIAGNOSTICS = 'DIAGNOSTICS COMPLETE'
    ERROR = 'DISKTEST ERROR'


DISPOSITION_EXITS = {
    "diagnostics-complete": 4, "blocked-requirements": 3,
    "pass": 0, "pass-fast": 5, "hold": 6, "stop-diagnostics": 4, "stop-local": 4, "inventory": 4,
    "interrupted": 130, "incomplete": 130,
    "error-incomplete": 3, "error-diagnostics": 3, "error-thermal": 3,
    "error-connection": 3, "limited": 3,
    "stopped-unsafe": 2, "fail-drive": 2, "failure": 2,
}


def outcome_assessment(outcome):
    """Return the immutable assessment shared by display, reports and exit code."""
    if outcome.assessment is not None:
        return outcome.assessment
    disposition = outcome.disposition
    if disposition not in DISPOSITION_EXITS:
        raise runtime_errors.CheckError("Outcome has an unknown disposition")
    verdict = "INCOMPLETE" if disposition == "incomplete" else outcome.verdict
    return OutcomeAssessment(verdict, tuple(outcome.required_missing), (), (),
                             disposition, DISPOSITION_EXITS[disposition])


def result_activity(outcome, runner, command_result=None):
    """Describe observed custody separately from qualification and hardware state."""
    if getattr(runner, "simulated", False):
        native = "synthetic commands only; no real device accessed"
    elif getattr(runner, "active", None) is not None:
        native = "owned native activity remains pending; custody retained"
    elif command_result is not None and getattr(command_result, "actor_state", "") == "terminated":
        native = "last supervised native worker terminated; no owned native worker active"
    else:
        native = "no owned native worker active at this boundary"
    uncertain_test = any(row.get("key") in ("short", "long") and row.get("status") not in
                         ("COMPLETE", "NOT RUN", "NOT NEEDED") for row in outcome.stage_results)
    firmware = ("self-test completion unconfirmed; inspect current firmware state before another workload"
                if uncertain_test else "native-worker exit is not a measurement of all firmware/device activity")
    return {"native": native, "firmware": firmware,
            "runner_state": str(getattr(runner, "state", "unobserved")),
            "blocked_reason": str(getattr(runner, "blocked_reason", ""))}


def outcome_exit(outcome):
    if outcome.session_interrupted:
        return 130
    if outcome.session_failures:
        return 2
    return outcome_assessment(outcome).exit_code
