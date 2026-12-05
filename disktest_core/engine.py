#!/usr/bin/env python3
"""Disktest: Linux drive qualification with optional evidence logging, Python 3.8+.

No shell evaluation, automatic privilege escalation, firmware
changes, sector conversion, sanitize, controller resets or speculative repairs.
Simulation is a separate backend using the same policy/planner/workflow.
"""
import argparse
import dataclasses
import copy
import codecs
import contextlib
import datetime
import errno
import fcntl
import hashlib
import io
import json
import math
import os
import re
import selectors
import shlex
import shutil
import signal
import socket
import struct
import stat
import subprocess
import sys
import termios
import time
import textwrap
import threading
import traceback
import pwd
import unicodedata
import weakref
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from disktest_core.usage import UsageEvidence, UsageAssessment, LayoutSummary, assess_usage, summarize_layout
from disktest_core.requests import CommandRequest, RequestError, normalize_request
from disktest_core.events import EventStream, DISPLAY_LEVELS, LOG_LEVELS, render_event, default_log_level, resolve_log_level

from disktest_core.provenance import source_identity as report_source_identity
from disktest_core.version import VERSION
MIB = 1024 ** 2
GIB = 1024 ** 3
MAX_JSON_NESTING = 128
PROFILES = ("inventory", "read", "metadata", "hdd", "ssd")
KNOWN_HP_MODELS = ("MM2000JEFRC", "LK0200GEYMR")
SAFE_PATH = "/usr/sbin:/usr/bin:/sbin:/bin"


class CheckError(Exception):
    """A failed safety gate or operation, never permission to continue writes."""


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


@dataclass(frozen=True)
class ControlRequest:
    kind: str
    generation: int
    reason: str = ""
    signum: Optional[int] = None


@dataclass
class ControlMailbox:
    """Single-thread invocation control; stop always takes priority over pause."""
    generation: int = 0
    pause_generation: int = 0
    consumed_generation: int = 0
    stop_request: Optional[ControlRequest] = None

    @property
    def pause_pending(self):
        return self.stop_request is None and self.pause_generation > self.consumed_generation

    def request_pause(self):
        if self.stop_request is None:
            self.generation += 1
            self.pause_generation = self.generation

    def request_stop(self, reason, signum=None):
        if self.stop_request is None:
            self.generation += 1
            self.stop_request = ControlRequest("stop", self.generation, str(reason), signum)
        return self.stop_request

    def consume_pause(self):
        observed = self.pause_generation
        if self.stop_request is not None or observed <= self.consumed_generation:
            return False
        # A signal arriving after this snapshot receives a newer generation
        # and remains pending, instead of being cleared with the old request.
        self.consumed_generation = observed
        return True

    def clear_pause(self):
        self.consume_pause()


# The binding is the signal adapter's current invocation, restored by main().
# Native/local-I/O supervisors retain their distinct worker-custody owners.
CONTROL_MAILBOX = ControlMailbox()
CONTROL_ACTIVE = False


def _raise_if_session_stopped(runner):
    if getattr(runner, "quit_confirmed", False):
        raise OperatorQuit("Operator confirmed quit; no further native commands will run")
    if getattr(runner, "stop_reason", ""):
        raise SessionStopped(runner.stop_reason)
    mailbox = getattr(runner, "control", CONTROL_MAILBOX)
    if mailbox.stop_request is not None:
        raise SessionStopped(mailbox.stop_request.reason)


class ReviewRequired(CheckError):
    """Stop progression for unresolved evidence, without calling it a media defect."""
    pass


class SkipStep(CheckError):
    """A deliberately skipped operation, never completed test evidence."""
    pass


class JobNotReady(CheckError):
    """An operator-only work-order prerequisite has not been confirmed."""


class Back(Exception):
    pass


@dataclass
class Child:
    path: str
    major_minor: str
    start: int
    size: int
    mounts: List[str] = field(default_factory=list)
    holders: List[str] = field(default_factory=list)


@dataclass(frozen=True)
class AdmissionFinding:
    """An observation restricts named operations, never unrelated evidence.

    Codes and affected operations are code-owned. A policy file cannot create
    executable commands or turn a hard safety finding into a waiver.
    """
    code: str
    category: str
    message: str
    operations: Tuple[str, ...] = ()
    hard: bool = True
    waivable: bool = False
    source: str = "observed"


@dataclass
class Device:
    path: str
    kname: str = ""
    major_minor: str = ""
    sys_path: str = ""
    vendor: str = ""
    model: str = ""
    serial: str = ""
    wwn: str = ""
    firmware: str = ""
    protocol: str = "unknown"
    transport: str = "unknown"
    media: str = "unknown"
    rpm: Optional[int] = None
    logical: int = 0
    physical: int = 0
    size: int = 0
    controller: str = ""
    nsid: int = 0
    sg: str = ""
    peripheral: str = "disk"
    readonly: bool = False
    zoned: str = "none"
    diskseq: str = ""
    children: List[Child] = field(default_factory=list)
    mounts: List[str] = field(default_factory=list)
    holders: List[str] = field(default_factory=list)
    aliases: List[str] = field(default_factory=list)
    reasons: List[str] = field(default_factory=list)
    health: Dict[str, Any] = field(default_factory=dict)
    smart_type: str = ""
    selftest_supported: Optional[bool] = None
    selftest_source: str = ""
    kernel_identity: Dict[str, str] = field(default_factory=dict)
    identity_notes: List[str] = field(default_factory=list)
    telemetry_limitations: List[str] = field(default_factory=list)
    selftest_estimates: Dict[str, int] = field(default_factory=dict)
    selftest_active: Optional[bool] = None
    recovered_diagnostics: List[str] = field(default_factory=list)
    protection: Dict[str, Any] = field(default_factory=dict)
    block_geometry: Dict[str, Any] = field(default_factory=dict)
    native_capacity: Dict[str, Any] = field(default_factory=dict)
    admission_findings: List[AdmissionFinding] = field(default_factory=list)
    storage_signatures: List[Dict[str, str]] = field(default_factory=list)
    usage_evidence: List[UsageEvidence] = field(default_factory=list)
    usage_checked: bool = False
    signature_probe_complete: bool = False
    security: Dict[str, Any] = field(default_factory=dict)
    diagnostic_gap: Dict[str, Any] = field(default_factory=dict)
    diagnostic_health: List[Dict[str, Any]] = field(default_factory=list)

    def identity(self):
        return (self.serial, self.model, self.wwn, self.size, self.logical,
                self.physical, self.major_minor, self.diskseq, self.controller, self.nsid,
                self.protection.get("type"), self.protection.get("bytes_per_logical_block"),
                tuple(sorted(self.protection.get("kernel", {}).items())),
                security_fingerprint(self.security))

    def unique_id(self):
        return self.wwn or (self.serial + "|" + self.model if self.serial and self.model else "")

    def lock_key(self):
        if self.protocol == "nvme":
            return "nvme-physical:" + self.serial + "|" + self.model
        return "physical:" + self.unique_id()


@dataclass
class Config:
    device: str = ""
    command: str = "wizard"
    # Executor scope is derived automatically for every public invocation.
    # Explicit narrower scopes remain internal for policy/engine regression tests.
    profile: str = "auto"
    brand: str = ""
    job_check: str = "unknown"
    platform: str = "generic-linux"
    order_ref: str = ""
    part_number: str = ""
    order_reviewed: str = "unknown"
    part_match: str = "unknown"
    target_system: str = ""
    system_match: str = "unknown"
    full_write_required: str = "unknown"
    policy_file: str = ""
    policy_data: Dict[str, Any] = field(default_factory=dict, repr=False)
    policy_digest: str = ""
    expect_serial: str = ""
    expect_id: str = ""
    expect_model: str = ""
    expect_protocol: str = ""
    expect_transport: str = ""
    expect_media: str = ""
    expect_vendor: str = ""
    expect_firmware: str = ""
    expect_rpm: Optional[int] = None
    expect_logical: Optional[int] = None
    expect_physical: Optional[int] = None
    expect_size: Optional[int] = None
    allow_destructive: bool = False
    yes: bool = False
    plan_only: bool = False
    simulate: str = ""
    self_test: str = "short"
    discard: bool = False
    remove: str = "none"
    sample_bytes: int = GIB
    scratch_bytes: int = GIB
    timeout: float = 0.0
    selftest_timeout: float = 0.0  # auto: device estimate plus margin, bounded
    poll_seconds: float = 30.0
    heartbeat: float = 15.0
    # Off by default. None selects the explicit automatic workshop guard.
    max_temperature: Optional[float] = 0.0
    color: str = "auto"
    input_mode: str = "auto"
    interactive: bool = False
    audited: bool = False
    hotplug_confirmed: bool = False
    slot: str = ""
    recovery: str = "auto"
    step: bool = False
    audit_output: str = "normal"
    progress: str = "auto"
    log_path: Optional[str] = None
    no_log: bool = False
    log_level: str = "debug"
    log_setup_done: bool = False
    log_origin: str = "release default"
    log_explicit: bool = False
    control_terminal: bool = False
    report_path: Optional[str] = None
    tool_snapshot: Optional[Dict[str, bool]] = field(default=None, repr=False)
    advanced: bool = False
    accept_optional_smart_gap: bool = False
    command_backends: Dict[str, str] = field(default_factory=dict, repr=False)
    # Preferences never grant permission. Evaluated operations and required
    # evidence are derived independently from these selections.
    step_overrides: Dict[str, str] = field(default_factory=dict)
    step_parameters: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    full_read_required: bool = False
    full_compare: bool = False
    retries: int = 2
    read_engine: str = "auto"
    read_depth: int = 0
    approved_plan_digest: str = ""
    tool_features: Dict[str, Any] = field(default_factory=dict, repr=False)
    preferences_file: str = ""
    preferences_digest: str = ""
    watch_seconds: float = 15.0
    stall_seconds: float = 300.0
    cooldown_seconds: float = 900.0
    # Session-specific operator attestations. Never loaded from preferences.
    exceptions: List[Dict[str, Any]] = field(default_factory=list, repr=False)
    _exception_activation: Dict[str, Any] = field(default_factory=dict, repr=False)


class FrozenSettingsMap(dict):
    """An immutable dict-shaped snapshot for existing pure validation consumers."""
    def _immutable(self, *args, **kwargs):
        raise TypeError("Effective operation settings are immutable")

    __setitem__ = __delitem__ = clear = pop = popitem = setdefault = update = _immutable
    __ior__ = _immutable

    def __deepcopy__(self, memo):
        return self


def _freeze_settings_value(value):
    if value is None or type(value) in (str, bool, int, float, bytes) or isinstance(value, FrozenSettingsMap):
        return value
    if isinstance(value, dict):
        return FrozenSettingsMap({key: _freeze_settings_value(item) for key, item in value.items()})
    if isinstance(value, (list, tuple)):
        return tuple(_freeze_settings_value(item) for item in value)
    if isinstance(value, (set, frozenset)):
        return frozenset(_freeze_settings_value(item) for item in value)
    return copy.deepcopy(value)


@dataclass
class EffectiveOperationSettings(Config):
    """Detached immutable compatibility view for one evaluated operation.

    Only declared input/snapshot fields are copied. Live resources and dynamic
    coordinator attributes stay with the session. Existing independent approval
    validators may read frozen authority bindings; this view cannot alter them.
    """
    def __post_init__(self):
        for item in dataclasses.fields(self):
            object.__setattr__(self, item.name, _freeze_settings_value(getattr(self, item.name)))
        object.__setattr__(self, "_sealed", True)

    def __setattr__(self, name, value):
        if getattr(self, "_sealed", False):
            raise dataclasses.FrozenInstanceError("Effective operation settings are immutable")
        object.__setattr__(self, name, value)


@dataclass(frozen=True)
class TargetContext:
    """Immutable attribution snapshot; observing it does not grant authority."""
    epoch: str
    path: str
    identity: Tuple[Any, ...] = ()
    binding: str = "unverified-reference"
    major_minor: str = ""
    diskseq: str = ""
    sys_path: str = ""
    controller: str = ""
    nsid: int = 0
    sg: str = ""
    protocol: str = ""
    size: int = 0
    logical: int = 0
    physical: int = 0
    readonly: bool = False
    mounts: Tuple[str, ...] = ()
    holders: Tuple[str, ...] = ()


@dataclass(frozen=True)
class CommandProvenance:
    """Immutable execution facts; an unobserved tool version stays explicit.

    File metadata binds a reported version to the executable observed for this
    invocation. It is provenance, not a binary signature or a trust assertion.
    Synthetic results never borrow a native executable's identity.
    """
    requested_argv: Tuple[str, ...]
    resolved_executable: str
    executable_identity: Tuple[int, ...]
    reported_version: str
    version_state: str
    started_utc: str
    finished_utc: str = ""
    simulated: bool = False
    command_id: str = ""
    target_context: Optional[TargetContext] = None
    started_monotonic: Optional[float] = None
    finished_monotonic: Optional[float] = None


@dataclass
class CommandResult:
    argv: List[str]
    returncode: int
    stdout: str = ""
    stderr: str = ""
    elapsed: float = 0.0
    interrupted: bool = False
    timed_out: bool = False
    truncated: bool = False
    pause_seconds: float = 0.0
    skipped: bool = False
    pause_requested: bool = False
    progress_frames_omitted: int = 0
    provenance: Optional[CommandProvenance] = None
    stalled: bool = False
    stall_reason: str = ""
    process_model: str = ""
    stop_kind: str = ""
    stop_details: Dict[str, object] = field(default_factory=dict)
    cleanup_causes: List[Dict[str, object]] = field(default_factory=list)
    actor_state: str = "unobserved"
    recovery_route_id: str = ""
    recovery_owner_id: str = ""
    dispatch_receipt: Optional["DispatchReceipt"] = None


@dataclass
class Policy:
    profile: str
    reasons: List[str] = field(default_factory=list)
    limitations: List[str] = field(default_factory=list)
    required_keys: Tuple[str, ...] = ()
    notes: List[str] = field(default_factory=list)
    blocked: Dict[str, str] = field(default_factory=dict)
    acceptance_gaps: List[str] = field(default_factory=list)
    transfer_required: bool = False


@dataclass
class Step:
    key: str
    title: str
    mutation: bool = False
    required: bool = False
    effect: str = "observe"
    depends_on: Tuple[str, ...] = ()
    state: str = "ON"
    reason: str = ""
    handler: str = ""
    condition: str = ""


@dataclass(frozen=True)
class OperationSpec:
    """One source of operation labels, effects, dependencies and editor fields.

    The registry contains data, never executable policy expressions. Builders
    and validators below own command semantics and enforce backend contracts.
    """
    key: str
    title: str
    effect: str = "observe"
    dependencies: Tuple[str, ...] = ()
    parameters: Tuple[str, ...] = ()
    handler: str = ""
    arguments: Tuple[str, ...] = ()
    tool_roles: Tuple[str, ...] = ()


OPERATIONS = (
    OperationSpec("baseline", "Initial identity and health evidence", handler="baseline_evidence"),
    OperationSpec("short", "Short internal self-test", "self-test", parameters=("selftest_timeout", "poll_seconds"), handler="run_selftest", arguments=("short",),
                  tool_roles=("selftest-tool",)),
    OperationSpec("prepare", "Temporary GPT and scratch partition", "metadata", parameters=("scratch_bytes",), handler="prepare",
                  tool_roles=("parted", "refresh-tool", "udevadm", "wipefs", "blockdev", "barrier-tool")),
    OperationSpec("front", "Front sample write and comparison", "payload", ("prepare",), ("sample_bytes",), "front_sample",
                  tool_roles=("fio", "blockdev", "barrier-tool")),
    OperationSpec("filesystem", "Temporary ext4 creation and read-only check", "metadata", ("prepare",), handler="filesystem",
                  tool_roles=("filesystem-tool", "e2fsck", "blockdev", "barrier-tool")),
    OperationSpec("teardown", "Required temporary metadata cleanup", "metadata", ("prepare",), handler="teardown",
                  tool_roles=("wipefs", "refresh-tool", "udevadm", "blockdev", "barrier-tool")),
    OperationSpec("zero", "One full zero write with persistence", "payload", parameters=("timeout",), handler="zero",
                  tool_roles=("dd", "blockdev", "barrier-tool")),
    OperationSpec("compare", "Full zero readback and comparison", "read", ("zero",), ("timeout",), "compare_full_zero",
                  tool_roles=("fio",)),
    OperationSpec("tail", "Tail sample write and comparison", "payload", parameters=("sample_bytes",), handler="tail_sample",
                  tool_roles=("fio", "blockdev", "barrier-tool")),
    OperationSpec("read", "One full logical read", "read", parameters=("timeout", "read_engine", "read_depth"), handler="full_read",
                  tool_roles=("read-tool",)),
    OperationSpec("long", "Extended internal self-test", "self-test", parameters=("selftest_timeout", "poll_seconds"), handler="run_selftest", arguments=("long",),
                  tool_roles=("selftest-tool",)),
    OperationSpec("discard", "Optional final deallocation", "deallocate", ("front", "tail", "read"), ("timeout",), "final_discard",
                  tool_roles=("blkdiscard", "blockdev", "barrier-tool")),
    OperationSpec("post", "Final health, coverage and conclusion", handler="post"),
    OperationSpec("remove", "Approved local SCSI detach", "detach", handler="approved_detach",
                  tool_roles=("sg_start", "sg_sync", "blockdev")),
)
OPERATION_BY_KEY = {item.key: item for item in OPERATIONS}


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
    diagnostic_notes: List[str] = field(default_factory=list)
    optional_gaps: List[str] = field(default_factory=list)
    full_written_bytes: int = 0
    full_compared_bytes: int = 0
    persisted_bytes: int = 0
    coverage: Dict[str, List[Tuple[int, int]]] = field(default_factory=dict)
    findings: List[Dict[str, Any]] = field(default_factory=list)
    required_missing: List[str] = field(default_factory=list)
    skipped: List[str] = field(default_factory=list)
    stopped_unsafe: bool = False
    path_fault: bool = False
    media_failed: bool = False
    thermal_fault: bool = False
    peak_temperature: Optional[float] = None
    temperature_samples: int = 0
    command_seconds: float = 0.0
    paused_seconds: float = 0.0
    disposition: str = ""
    assessment: Optional["OutcomeAssessment"] = None
    recovery_events: List[Dict[str, Any]] = field(default_factory=list)
    completion_records: List[Dict[str, Any]] = field(default_factory=list)
    operation_states: List[Dict[str, Any]] = field(default_factory=list)
    internal_errors: List[Dict[str, Any]] = field(default_factory=list)
    session_failures: List[str] = field(default_factory=list)
    finalization_report: List[Dict[str, Any]] = field(default_factory=list)
    session_interrupted: bool = False


def merge_ranges(ranges, start, length, capacity):
    """Union verified byte intervals; overlapping retries never inflate coverage."""
    if any(type(v) is not int for v in (start, length, capacity)) or start < 0 or length <= 0 or capacity <= 0 or start + length > capacity:
        raise CheckError("Coverage range is invalid or outside the observed capacity")
    values = list(ranges) + [(start, start + length)]
    if any(type(a) is not int or type(b) is not int or not 0 <= a < b <= capacity for a, b in values):
        raise CheckError("Existing coverage contains an invalid interval")
    merged = []
    for a, b in sorted(values):
        if merged and a <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(b, merged[-1][1]))
        else:
            merged.append((a, b))
    return merged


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


DISPOSITION_EXITS = {
    "pass": 0, "transfer-diagnostics": 4, "inventory": 4,
    "interrupted": 130, "incomplete": 130,
    "hold-incomplete": 3, "hold-diagnostics": 3, "hold-thermal": 3,
    "hold-connection": 3, "limited": 3,
    "stopped-unsafe": 2, "fail-drive": 2, "failure": 2,
}


def legacy_outcome_disposition(verdict):
    """Compatibility adapter for callers constructing historical Outcome text.

    Executed procedures set their canonical disposition at assessment. New
    presentation text and optional reports do not go through this adapter.
    """
    if verdict.startswith("PASS"):
        return "pass"
    for prefix, code in (("STOPPED UNSAFE", "stopped-unsafe"), ("FAIL DRIVE", "fail-drive"),
                         ("HOLD CONNECTION", "hold-connection"), ("HOLD THERMAL", "hold-thermal"),
                         ("HOLD TEMPERATURE", "hold-thermal"), ("HOLD — DIAGNOSTICS ONLY", "hold-diagnostics")):
        if verdict.startswith(prefix):
            return code
    if verdict.startswith(("INVENTORY", "TRANSFER")):
        return "inventory" if verdict.startswith("INVENTORY") else "transfer-diagnostics"
    if "INTERRUPTED" in verdict or verdict.startswith("INCOMPLETE"):
        return "interrupted" if "INTERRUPTED" in verdict else "incomplete"
    if verdict.startswith(("LIMITED", "HOLD")):
        return "limited" if verdict.startswith("LIMITED") else "hold-incomplete"
    return "failure"


def outcome_assessment(outcome):
    """Return the immutable assessment shared by display, reports and exit code."""
    if outcome.assessment is not None:
        return outcome.assessment
    disposition = outcome.disposition or legacy_outcome_disposition(outcome.verdict)
    return OutcomeAssessment(outcome.verdict, tuple(outcome.required_missing), (), (),
                             disposition, DISPOSITION_EXITS.get(disposition, 2))


class EvidenceLedger:
    """Own findings, exact coverage and disposition independently of execution.

    Device probing and native operations cannot grant PASS through presentation.
    The ledger reads only recorded facts and the independently derived required
    steps. Original evidence is copied before retention, so a caller's mutable
    argv or observation dictionary cannot rewrite an earlier finding.
    """
    CLOSED_STATES = frozenset(("resolved", "not-applicable", "unsupported-optional", "observed"))
    CLOSURE_STATES = frozenset(("resolved", "not-applicable", "unsupported-optional"))
    COVERAGE_FIELDS = {"read": "read_bytes", "write": "written_bytes",
                       "compare": "compared_bytes", "persist": "persisted_bytes",
                       "deallocate": None}

    def __init__(self, outcome, capacity, runner=None, target=None):
        self.outcome = outcome
        self.capacity = capacity
        self.runner, self.target = runner, target
        self.strict = runner is not None
        self._findings = []
        self._finding_views = []
        self._ranges = {}
        self._completions = []
        self._stages = {}
        self.not_before = time.monotonic()

    def bind(self, runner, target):
        if self._completions or self._stages:
            raise CheckError("Completed evidence cannot be rebound to another invocation or target")
        self.runner, self.target, self.strict = runner, target, True
        self.outcome._evidence_ledger = self

    def completed_host_pass(self):
        kinds = {"zero": ("write", "persist"), "read": ("read",), "compare": ("compare",)}
        return any(key in self._stages and not self._stages[key]["limited"] and self._stage_full(key, values)
                   for key, values in kinds.items())

    def source(self, value, successful=True, since=None):
        if not self.strict or self.target is None or not callable(getattr(self.runner, "terminal_observation", None)):
            raise CheckError("Completion needs an observed target and owned terminal provenance")
        return self.runner.terminal_observation(value, self.target, successful=successful, since=since)

    def command_record(self, evidence, successful=False, since=None):
        provenance = evidence.get("provenance") if isinstance(evidence, dict) else None
        identifier = provenance.get("command_id") if isinstance(provenance, dict) else None
        record = self.source(identifier, successful=successful, since=since)
        raw = json.dumps({"stdout": evidence.get("stdout"), "stderr": evidence.get("stderr")},
                         sort_keys=True, ensure_ascii=False).encode("utf-8")
        if (evidence.get("argv") != record["argv"] or evidence.get("status") != record["status"] or
                provenance != record["provenance"] or hashlib.sha256(raw).hexdigest() != record["raw_reference"]["sha256"]):
            raise CheckError("Finding evidence differs from its retained native observation")
        return record

    def publish_completion(self):
        self.outcome.completion_records[:] = copy.deepcopy(self._completions)
        if self.strict:
            self.outcome.coverage = copy.deepcopy(self._ranges)
            for kind, counter in self.COVERAGE_FIELDS.items():
                if counter is not None:
                    setattr(self.outcome, counter, coverage_bytes(self._ranges.get(kind, [])))
            self.outcome.completed[:] = [key + (":limited" if row["limited"] else "") for key, row in self._stages.items()]
            self.outcome.full_written_bytes = self.capacity if self._stage_full("zero", ("write", "persist")) else 0
            self.outcome.full_compared_bytes = self.capacity if self._stage_full("compare", ("compare",)) else 0

    def _stage_full(self, step, kinds):
        if type(self.capacity) is not int or self.capacity <= 0:
            return False
        for kind in kinds:
            ranges = []
            for record in self._completions:
                if record["kind"] == kind and record["step"] == step:
                    ranges = merge_ranges(ranges, record["range_start"], record["range_bytes"], self.capacity)
            if ranges != [(0, self.capacity)]:
                return False
        return True

    def _owned_finding(self, finding):
        for view, record in zip(self._finding_views, self._findings):
            if view is finding:
                if view != record:
                    raise CheckError("Finding projection changed outside its recorded lifecycle")
                return record
        raise CheckError("Finding transition must refer to an event owned by this invocation")

    def publish_findings(self):
        # The dictionaries exposed for presentation are copies, never the
        # authority for closure. Restore them from retained event history.
        for view, record in zip(self._finding_views, self._findings):
            view.clear()
            view.update(copy.deepcopy(record))
        self.outcome.findings[:] = self._finding_views

    @staticmethod
    def timestamp():
        return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="microseconds")

    def finding(self, category, summary, state="unresolved", resolution="", evidence=None,
                step="setup", requirement=""):
        states = self.CLOSED_STATES | {"unresolved", "investigating", "open-required"}
        if (not isinstance(category, str) or not category or state not in states or
                state in self.CLOSURE_STATES and not resolution):
            raise CheckError("Finding needs a known lifecycle state and an explicit closure reason")
        initial_closed = {"not-applicable": "kernel-context", "unsupported-optional": "optional-capability", "observed": "diagnostic"}
        if state in self.CLOSED_STATES and initial_closed.get(state) != category:
            raise CheckError("A finding cannot be created with an unsupported closed lifecycle")
        stamp = self.timestamp()
        item = {"id": "F%03d" % (len(self._findings) + 1), "category": category,
                "step": step, "summary": str(summary), "state": state,
                "resolution": str(resolution), "evidence": copy.deepcopy(evidence or {}),
                "requirement": requirement,
                "events": [{"state": state, "resolution": str(resolution), "time": stamp}],
                "time": stamp, "created_monotonic": time.monotonic(),
                "target_epoch": self.target.epoch if self.target is not None else "",
                "source_observation_ids": [evidence["provenance"]["command_id"]]
                    if isinstance(evidence, dict) and isinstance(evidence.get("provenance"), dict)
                    and evidence["provenance"].get("command_id") else []}
        self._findings.append(copy.deepcopy(item))
        self._finding_views.append(item)
        self.outcome.findings.append(item)
        if self.runner is not None:
            self.runner.ui.event('finding.created', item, 'debug')
        return item

    def resolve(self, finding, resolution, evidence=None, state="resolved"):
        self._owned_finding(finding)
        if state not in self.CLOSURE_STATES or not resolution:
            raise CheckError("Finding closure needs an explicit supported state and resolution")
        return self.transition(finding, state, resolution, evidence)

    def transition(self, finding, state, resolution, evidence=None):
        record = self._owned_finding(finding)
        if state not in self.CLOSURE_STATES | {"unresolved", "investigating", "open-required"}:
            raise CheckError("Unsupported finding transition")
        if record.get("state") in self.CLOSURE_STATES:
            raise CheckError("A closed finding cannot be closed again or rewritten")
        if state in self.CLOSURE_STATES:
            if not resolution:
                raise CheckError("Finding closure needs an explicit resolution")
            causes = set(record.get("evidence", {}).get("causes", ())) | {record.get("category")}
            if evidence and evidence.get("remedy") == "compatibility" and causes - {"capability", "command", "access"}:
                raise CheckError("Compatibility evidence cannot close another material cause")
            if causes & {"path-or-media", "media", "connection"}:
                raise CheckError("A later successful command cannot close a recorded path/media fault")
            if self.strict:
                self.validate_closure(record, state, evidence or {})
        event = {"state": state, "resolution": str(resolution),
                 "evidence": copy.deepcopy(evidence or {}), "time": self.timestamp()}
        record["events"].append(copy.deepcopy(event))
        record.update(state=state, resolution=str(resolution))
        finding.clear()
        finding.update(copy.deepcopy(record))
        if self.runner is not None:
            self.runner.ui.event('finding.transition', {'finding_id': record['id'], 'transition': event}, 'debug')
        return copy.deepcopy(event)

    def validate_closure(self, finding, state, evidence):
        category, remedy = finding["category"], evidence.get("remedy")
        if category in ("capability", "access", "command"):
            original = self.command_record(finding["evidence"])
            if remedy == "compatibility" and state == "resolved":
                replacement = self.command_record(evidence, successful=True,
                                                  since=original["provenance"]["finished_monotonic"])
                if replacement["command_id"] == original["command_id"]:
                    raise CheckError("A failed observation cannot serve as its own successful replacement")
                controller = vars(self.runner).get("recovery_controller")
                source = self.runner._terminal_sources.get(replacement["command_id"])
                route = next((item for item in getattr(controller, "routes", {}).values()
                              if item.original_command == original["command_id"] and
                              item.identifier == getattr(source, "recovery_route_id", "")), None)
                receipt = getattr(source, "dispatch_receipt", None)
                if (route is None or getattr(source, "recovery_owner_id", "") != controller.identifier
                        or not isinstance(receipt, DispatchReceipt)
                        or controller.dispatch_receipts.get(receipt.reservation_id) != receipt):
                    raise CheckError("Compatibility closure needs this failure's admitted replacement route")
                original_result = CommandResult(original["argv"], original["status"],
                    finding["evidence"]["stdout"], finding["evidence"]["stderr"], actor_state=original["actor_state"])
                if route.kind == "read-engine":
                    if not fio_read_initialization_rejected(original["argv"], original_result):
                        raise CheckError("Equivalent read closure has no pure pre-transfer initialization rejection")
                    wanted = ["--ioengine=psync" if item.startswith("--ioengine=") else
                              "--iodepth=1" if item.startswith("--iodepth=") else item for item in original["argv"]]
                    options = {part.split("=", 1)[0]: part.split("=", 1)[1] for part in wanted if "=" in part}
                    if any(not re.fullmatch(r"\d+", options.get(name, "")) for name in ("--offset", "--size")):
                        raise CheckError("Equivalent read closure has malformed original byte bounds")
                    if (replacement["argv"] != wanted or evidence.get("range_start") != int(options.get("--offset", "-1")) or
                            evidence.get("range_bytes") != int(options.get("--size", "-1"))):
                        raise CheckError("Equivalent read closure changed its original range or command contract")
                    fio_coverage(parse_fio_result(source), evidence["range_bytes"], "read")
                elif route.kind == "optional-syntax":
                    if compatibility_rejection(original_result, original["argv"]):
                        raise CheckError("The original optional failure has a disqualifying cause")
                    def scope(argv):
                        forms = {("id", "ctrl"): "id-ctrl", ("id", "ns"): "id-ns", ("log", "smart"): "smart-log",
                                 ("log", "error"): "error-log", ("log", "fw"): "fw-log", ("log", "self-test"): "self-test-log"}
                        parts = list(argv)
                        if tuple(parts[1:3]) in forms:
                            parts[1:3] = [forms[tuple(parts[1:3])]]
                        return [item for item in parts if item not in ("-H", "--human-readable")]
                    if original["argv"][0] != "nvme" or scope(original["argv"]) != scope(replacement["argv"]):
                        raise CheckError("Optional compatibility closure changed the native report or endpoint scope")
                elif route.kind == "kernel-syntax" and compatibility_rejection(original_result, original["argv"]):
                    raise CheckError("The original kernel query has a disqualifying cause")
                elif route.kind != "kernel-syntax":
                    raise CheckError("This recovery route cannot close a command compatibility finding")
            elif remedy == "classified-capability" and evidence.get("requirement_preserved") is True:
                current = self.command_record(evidence)
                if current["command_id"] != original["command_id"]:
                    raise CheckError("Capability classification must retain its own failed attempt")
            elif state == "unsupported-optional" and remedy == "unsupported-optional":
                self.command_record(evidence)
                result = CommandResult(evidence["argv"], evidence["status"], evidence["stdout"], evidence["stderr"], actor_state=evidence.get("actor_state", "unobserved"))
                if not optional_diagnostic_unsupported(result) or set(evidence.get("causes", ())) - {"capability", "command"}:
                    raise CheckError("An optional gap cannot absorb another command fault")
            else:
                raise CheckError("Command finding closure has no supported cause-specific proof")
            return
        if category not in ("temperature", "firmware-temperature", "existing-operation"):
            raise CheckError("No supported closure rule for this finding category")
        observation = self.command_record(evidence, since=finding["created_monotonic"])
        source = self.runner._terminal_sources.get(observation["command_id"])
        if source is None or Path(source.argv[0]).name != "smartctl" or "--json=o" not in source.argv:
            raise CheckError("Current-state closure needs the fresh matching SMART result")
        if not observation["complete"] or observation["actor_state"] != "terminated":
            raise CheckError("Incomplete current-state evidence cannot close a finding")
        obj, health = smart_response(source), decode_health(smart_response(source))
        if category == "firmware-temperature":
            if type(health.get("critical_warning")) is not int or health["critical_warning"] != 0 or health.get("passed") is not True:
                raise CheckError("Firmware temperature closure needs a fresh clear critical flag and passed health")
        elif category == "temperature":
            value, limit = health.get("temperature"), evidence.get("threshold")
            if (type(value) not in (int, float) or type(limit) not in (int, float) or
                    not math.isfinite(value) or not math.isfinite(limit) or value >= limit - 3.0 or evidence.get("temperature") != value):
                raise CheckError("Cooling closure lacks fresh sufficient thermal margin")
        else:
            sense_id = evidence.get("sense_observation_id")
            if sense_id:
                self.source(sense_id, since=observation["provenance"]["finished_monotonic"])
                sense = self.runner._terminal_sources.get(sense_id)
                if sense is None or Path(sense.argv[0]).name != "sg_requests":
                    raise CheckError("Firmware idle closure has no matching REQUEST SENSE evidence")
                running, summary = scsi_sense_state(sense)
                obj["_disktest_scsi_sense"] = {"running": running, "summary": summary}
            if selftest_state(obj, self.target.protocol)[0] is not False:
                raise CheckError("Firmware activity closure needs fresh current idle evidence")

    def open_findings(self):
        return [copy.deepcopy(item) for item in self._findings if item["state"] not in self.CLOSED_STATES]

    def record_range(self, kind, start, length, source=None, step="", scope=None, dependencies=()):
        if kind not in self.COVERAGE_FIELDS:
            raise CheckError("Unknown coverage kind: " + str(kind))
        ranges = merge_ranges(self._ranges.get(kind, []), start, length, self.capacity)
        if self.strict:
            logical = self.target.logical if self.target is not None else 0
            if type(logical) is not int or logical <= 0 or start % logical or length % logical:
                raise CheckError("Completion range is not aligned to the observed logical geometry")
            if not isinstance(scope, dict) or set(scope) != {"endpoint", "parent_endpoint", "base_offset", "extent"}:
                raise CheckError("Completion requires an explicit parent or child endpoint scope")
            base, extent = scope["base_offset"], scope["extent"]
            if (any(not isinstance(scope[name], str) or not scope[name] for name in ("endpoint", "parent_endpoint")) or
                    type(base) is not int or type(extent) is not int or base < 0 or extent <= 0 or
                    base % logical or extent % logical or base + extent > self.capacity or
                    not base <= start < start + length <= base + extent):
                raise CheckError("Completion exceeds the validated endpoint scope")
            sources = list(source) if isinstance(source, (list, tuple)) else [source]
            records = [self.source(item, since=self.not_before) for item in sources]
            ids = [item["command_id"] for item in records]
            if not ids or len(set(ids)) != len(ids):
                raise CheckError("Completion sources are missing or duplicated")
            if any(previous["provenance"]["finished_monotonic"] > current["provenance"]["started_monotonic"]
                   for previous, current in zip(records, records[1:])):
                raise CheckError("Completion commands were not captured in their required sequence")
            if any(item["kind"] == kind and item["source_observation_ids"] == ids for item in self._completions):
                raise CheckError("This command already supplied that completion kind")
            predicate = validate_range_completion(kind, start, length, sources, scope, self.target)
            dependency_ids = []
            for dependency in dependencies:
                match = next((item for item in self._completions if item["id"] == dependency), None)
                if match is None or match["kind"] != "write" or match["range_start"] != start or match["range_bytes"] != length:
                    raise CheckError("Persistence must reference the accepted write of this exact range")
                if match["completed_monotonic"] > records[0]["provenance"]["started_monotonic"]:
                    raise CheckError("Persistence barrier predates its write completion")
                dependency_ids.append(dependency)
            if kind == "persist" and len(dependency_ids) != 1:
                raise CheckError("Persistence needs one exact accepted-write dependency")
            record = {"id": "E%04d" % (len(self._completions) + 1), "kind": kind,
                "step": step, "predicate": predicate, "range_start": start, "range_bytes": length,
                "logical": logical, "capacity": self.capacity, "target_epoch": self.target.epoch,
                "scope": copy.deepcopy(scope), "source_observation_ids": ids,
                "dependencies": dependency_ids, "completed_monotonic": records[-1]["provenance"]["finished_monotonic"],
                "time": self.timestamp()}
            self._completions.append(record)
        else:
            record = None
        self._ranges[kind] = ranges
        self.outcome.coverage[kind] = copy.deepcopy(ranges)
        counter = self.COVERAGE_FIELDS[kind]
        if counter is not None:
            setattr(self.outcome, counter, coverage_bytes(ranges))
        self.outcome.completion_records[:] = copy.deepcopy(self._completions)
        return copy.deepcopy(record)

    def record_stage(self, key, predicate, sources, details, limited=False, since=None):
        predicates = {"baseline": "diagnostics-retained", "inventory": "diagnostics-retained",
            "post": "health-delta-assessed", "short": "fresh-firmware-result", "long": "fresh-firmware-result",
            "prepare": "scratch-topology-verified", "filesystem": "filesystem-checked",
            "teardown": "cleanup-observed", "front": "sample-integrity", "tail": "sample-integrity",
            "zero": "full-write-persisted", "compare": "full-expected-data-comparison", "read": "full-host-read",
            "discard": "deallocation-completed", "remove": "local-detach-observed"}
        if key in self._stages or predicates.get(key) != predicate or type(limited) is not bool or not isinstance(details, dict):
            raise CheckError("Stage completion is duplicated or has no supported evidence predicate")
        observations = [self.source(item, successful=False,
            since=None if key in ("baseline", "inventory") else since) for item in sources]
        identifiers = [item["command_id"] for item in observations]
        if len(set(identifiers)) != len(identifiers):
            raise CheckError("Stage completion contains duplicate sources")
        if any(not item["complete"] or item["actor_state"] != "terminated" or item["cleanup_causes"] for item in observations):
            raise CheckError("Stage completion has incomplete or unresolved native evidence")
        if not limited:
            needed = {"zero": ("write", "persist"), "compare": ("compare",), "read": ("read",), "discard": ("deallocate",)}.get(key)
            if needed and not self._stage_full(key, needed):
                raise CheckError("Stage completion lacks its exact independently recorded full range")
            if key in ("front", "tail"):
                kinds = {item["kind"] for item in self._completions if item["step"] == key}
                if not {"write", "read", "compare", "persist"} <= kinds:
                    raise CheckError("Sample completion lacks separate write, readback, comparison or persistence evidence")
            if key not in ("baseline", "inventory", "post", "remove") and not observations:
                raise CheckError("Stage completion has no owned command observations")
            validate_stage_completion(key, sources, details, self.target)
        row = {"id": "E%04d" % (len(self._completions) + 1), "kind": "stage", "step": key,
            "predicate": predicate, "target_epoch": self.target.epoch, "limited": limited,
            "source_observation_ids": identifiers, "details": copy.deepcopy(details), "time": self.timestamp()}
        self._stages[key] = copy.deepcopy(row)
        self._completions.append(row)
        self.publish_completion()
        return copy.deepcopy(row)

    def missing_requirements(self, required, ignore_remove=False):
        if self.strict:
            self.publish_completion()
        complete = {key for key in self.outcome.completed if ":" not in key}
        required = set(required) - ({"remove"} if ignore_remove else set())
        missing = required - complete
        def exact_capacity(value):
            return type(value) is int and type(self.capacity) is int and self.capacity > 0 and value == self.capacity
        checks = (("zero", exact_capacity(self.outcome.full_written_bytes) and exact_capacity(self.outcome.persisted_bytes)),
                  ("read", exact_capacity(self.outcome.read_bytes)),
                  ("compare", exact_capacity(self.outcome.full_compared_bytes)))
        missing.update(key for key, satisfied in checks if key in required and not satisfied)
        return sorted(missing)

    def open_notices(self):
        closed_messages = {str(item.get("evidence", {}).get("notice", "")) for item in self._findings
                           if item.get("state") in self.CLOSURE_STATES and item.get("resolution")}
        closed_messages.update(str(event.get("evidence", {}).get("notice", ""))
            for item in self._findings for event in item.get("events", [])
            if event.get("state") in self.CLOSURE_STATES and event.get("resolution"))
        return [message for bucket in (self.outcome.failures, self.outcome.warnings, self.outcome.limitations)
                for message in bucket if message not in closed_messages]

    def assess(self, required, profile, transfer_required=False):
        self.publish_findings()
        if self.strict:
            self.publish_completion()
        missing = tuple(self.missing_requirements(required))
        notices = tuple(self.open_notices())
        findings = tuple(item["id"] for item in self.open_findings())
        out = self.outcome
        if out.stopped_unsafe:
            verdict, disposition = "STOPPED UNSAFE", "stopped-unsafe"
        elif out.media_failed:
            verdict, disposition = "FAIL DRIVE", "fail-drive"
        elif out.thermal_fault:
            verdict, disposition = "HOLD INCOMPLETE — THERMAL", "hold-thermal"
        elif out.path_fault:
            verdict, disposition = "HOLD CONNECTION", "hold-connection"
        elif profile == "inventory":
            verdict = ("TRANSFER — DIAGNOSTICS ONLY" if transfer_required is True
                       else "HOLD — DIAGNOSTICS ONLY")
            disposition = "transfer-diagnostics" if transfer_required is True else "hold-diagnostics"
        elif missing or notices or findings:
            interrupted = out.disposition == "interrupted" or not out.disposition and "INTERRUPTED" in out.verdict
            verdict = "HOLD INCOMPLETE" + (" — INTERRUPTED" if interrupted else "")
            disposition = "interrupted" if interrupted else "hold-incomplete"
        else:
            verdict, disposition = "PASS — PROCEDURE COMPLETED", "pass"
        return OutcomeAssessment(verdict, missing, findings, notices, disposition, DISPOSITION_EXITS[disposition])


def validate_command_contract(argv):
    """Reject storage operations outside the built-in preservation contract.

    This is an execution-boundary check, independent of plan approval. It is
    intentionally a closed grammar for utilities that can change device
    configuration. It does not replace target binding, leases or range checks.
    Unknown shell/interpreter commands are never constructed by the workflow;
    Runner also serves disposable process-supervision tests outside that flow.
    """
    if (not isinstance(argv, (list, tuple)) or not argv or
            any(not isinstance(value, str) or not value or "\x00" in value for value in argv)):
        raise CheckError("Command contract requires a nonempty argument vector")
    name, args = Path(argv[0]).name, list(argv[1:])
    def reject(detail):
        raise AuthorityConflict("Preservation contract rejects %s: %s" % (name, detail))
    # A pure documentation query has no device operand. A version flag mixed
    # with mutating flags is deliberately not an escape from validation.
    if (args in (["--version"], ["--help"], ["-V"]) or name == "fio" and args in (["--enghelp"], ["--cmdhelp=thread"])
            or name == "nvme" and args == ["version"]):
        return
    if name == "zpool" and args == ["status", "-P", "-L"]:
        return  # Active-membership observation only; never -c scripts/import/clear.
    never = {"sg_format", "sg_sanitize", "sg_raw", "sg_write_same", "sg_write_x",
             "sg_write_long", "sg_write_buffer", "sg_reset", "sg_unmap",
             "sg_opcodes", "sg_senddiag", "sg_modes", "sg_wr_mode", "sg_sat_set_features",
             "sg_sat_phy_event", "sedutil-cli", "sedutil", "nvme-format", "hdparm-security",
             "cryptsetup", "cryptsetup-reencrypt", "blkzone", "badblocks", "shred",
             "sgdisk", "gdisk", "fdisk", "sfdisk", "zpool", "mdadm", "dmsetup", "sync"}
    if (name in never or name.startswith("sg_") and name not in
            ("sg_inq", "sg_readcap", "sg_logs", "sg_requests", "sg_sync", "sg_start")
            or name.startswith("mkfs.") and name != "mkfs.ext4"):
        reject("format/security/controller configuration or unvalidated mutation is not a Disktest operation")
    if name == "hdparm":
        if len(args) != 2 or args[0] not in ("-I", "-F") or args[1].startswith("-"):
            reject("only IDENTIFY (-I) and device cache flush (-F) are permitted")
    elif name == "smartctl":
        singles = {"-x", "--xall", "-a", "--all", "-i", "--info", "-H", "--health",
                   "-c", "--capabilities", "-A", "--attributes", "-j", "--json"}
        values = {"-d": None, "--device": None,
                  "-g": {"all", "security"}, "--get": {"all", "security"},
                  "-r": {"ioctl,2", "scsiioctl,2", "ataioctl,2"}, "--report": {"ioctl,2", "scsiioctl,2", "ataioctl,2"},
                  "-t": {"short", "long"}, "--test": {"short", "long"},
                  "-l": {"error", "selftest", "xerror,error", "xselftest,selftest", "background", "defects", "ssd", "sasphy", "selective"},
                  "--log": {"error", "selftest", "xerror,error", "xselftest,selftest", "background", "defects", "ssd", "sasphy", "selective"}}
        index, targets = 0, 0
        while index < len(args):
            value = args[index]
            if not value.startswith("-"):
                targets += 1
                if index != len(args) - 1:
                    reject("device must be the final argument")
            elif value in singles or re.fullmatch(r"--json=[cgiosuv]*", value):
                pass
            else:
                option, sep, operand = value.partition("=")
                if option not in values:
                    reject("unreviewed option " + option)
                if not sep:
                    index += 1
                    if index >= len(args):
                        reject("missing option argument")
                    operand = args[index]
                allowed = values[option]
                if allowed is None:
                    if operand not in ("ata", "scsi", "nvme", "sat", "sat,12", "sat,16", "auto"):
                        reject("unverified passthrough route")
                elif operand not in allowed:
                    reject("unreviewed option argument")
            index += 1
        if targets != 1:
            reject("one explicit target is required")
    elif name == "nvme":
        legacy = {("id", "ctrl"): "id-ctrl", ("id", "ns"): "id-ns",
                  ("log", "smart"): "smart-log", ("log", "error"): "error-log",
                  ("log", "fw"): "fw-log", ("log", "self-test"): "self-test-log"}
        if tuple(args[:2]) in legacy:
            args = [legacy[tuple(args[:2])]] + args[2:]
        allowed = {"id-ctrl", "id-ns", "smart-log", "error-log", "self-test-log", "fw-log", "flush", "device-self-test"}
        if len(args) < 2 or args[0] not in allowed or args[1].startswith("-"):
            reject("only bounded Identify/log/flush/self-test commands are permitted")
        verb, opts = args[0], args[2:]
        if verb in ("id-ctrl", "id-ns"):
            valid = opts in ([], ["-H"], ["--human-readable"], ["--output-format=json"])
        elif verb in ("smart-log", "flush"):
            valid = len(opts) == 2 and opts[0] == "-n" and opts[1].isascii() and opts[1].isdecimal() and 1 <= int(opts[1]) <= 2 ** 32 - 1
            valid = valid or verb == "smart-log" and not opts
        elif verb == "device-self-test":
            valid = (len(opts) == 4 and opts[0] == "-n" and opts[1].isascii() and opts[1].isdecimal()
                     and 1 <= int(opts[1]) <= 2 ** 32 - 1 and opts[2] == "-s" and opts[3] in ("1", "2"))
        elif verb == "error-log":
            valid = opts in ([], ["-e", "16"])
        else:
            valid = not opts
        if not valid:
            reject("unreviewed option, namespace or self-test action")
    elif name in ("sg_inq", "sg_readcap", "sg_logs", "sg_requests", "sg_sync", "sg_start"):
        allowed = {"sg_inq": ([], ["--page=0x80"], ["--page=0x83"]),
                   "sg_readcap": ([], ["--readonly"], ["--long", "--readonly"], ["--readonly", "--long"]),
                   "sg_logs": (["--list"], ["--all"]),
                   "sg_requests": (["--hex", "--maxlen=252"],),
                   "sg_sync": ([],), "sg_start": (["--readonly", "--stop"],)}
        if not args or args[-1].startswith("-") or args[:-1] not in allowed[name]:
            reject("only the declared diagnostic/flush/local-stop form is permitted")
    elif name in ("mkfs.ext4", "mke2fs"):
        prefix = ["-t", "ext4"] if name == "mke2fs" else []
        expected = prefix + ["-E", "nodiscard,lazy_itable_init=1,lazy_journal_init=1"]
        if len(args) != len(expected) + 1 or args[:-1] != expected or args[-1].startswith("-"):
            reject("only reviewed scratch ext4 metadata with discard disabled is permitted")
    elif name == "e2fsck":
        if len(args) != 3 or args[:2] != ["-f", "-n"] or args[-1].startswith("-"):
            reject("only a non-modifying filesystem check is permitted")
    elif name == "blockdev":
        if not args or args[-1].startswith("-") or args[:-1] not in (["--getss", "--getpbsz", "--getsize64"], ["--flushbufs"], ["--rereadpt"]):
            reject("only geometry, target flush and partition reread are permitted")
    elif name == "blkdiscard":
        if (len(args) != 6 or args[:3] != ["--verbose", "--offset", "0"] or args[3] != "--length"
                or not args[4].isascii() or not args[4].isdecimal() or not 0 < int(args[4]) <= 2 ** 63 - 1 or args[5].startswith("-")):
            reject("only an exact bounded ordinary discard is permitted; force/secure/zeroout are forbidden")
    elif name == "wipefs":
        if not args or args[-1].startswith("-") or args[:-1] not in (["--json"], ["--no-act", "--json"], ["--all"]):
            reject("only signature inspection or reviewed metadata cleanup is permitted")
    elif name == "parted":
        valid = len(args) == 4 and args[0] == "--script" and args[2:] == ["mklabel", "gpt"]
        valid = valid or (len(args) == 9 and args[0] == "--script" and args[2:7] == ["unit", "B", "mkpart", "primary", "ext4"]
                          and all(re.fullmatch(r"[0-9]+B", value) for value in args[7:]))
        if not valid or args[1].startswith("-"):
            reject("only reviewed temporary GPT and exact scratch partition commands are permitted")
    elif name == "fio":
        # Engine modules, helper programs, external iologs and extra output files
        # can bypass operation effects. They are never accepted as fallbacks.
        keys = {"name", "filename", "ioengine", "iodepth", "numjobs", "direct", "offset", "size", "bs", "rw", "allow_file_create",
                "verify_state_save", "verify_dump", "verify_fatal", "exitall_on_error", "eta", "output-format", "verify", "do_verify",
                "refill_buffers", "end_fsync", "verify_pattern", "status-interval", "readonly", "rate", "thread"}
        opts = {}
        for value in args:
            if not value.startswith("--"):
                reject("job files and positional arguments are not permitted")
            key, _, data = value[2:].partition("=")
            if key not in keys or key in opts:
                reject("unknown or duplicate workload option")
            opts[key] = data
        if opts.get("ioengine", "psync") not in ("psync", "libaio", "io_uring") or opts.get("rw") not in ("read", "write"):
            reject("unreviewed workload engine or operation")
        if opts.get("numjobs", "1") != "1" or opts.get("direct", "0") not in ("0", "1"):
            reject("unreviewed workload concurrency or direct-I/O setting")
        if opts.get("thread") != "1":
            reject("workloads require explicit thread=1; forked job sessions are not a qualified process model")
        if opts.get("rw") == "read" and ("readonly" not in opts or opts["readonly"]):
            reject("read workloads must carry fio's readonly guard")
        if "readonly" in opts and opts["readonly"]:
            reject("readonly is a flag, not a configurable Boolean")
        # The built-in jobs suppress auxiliary files even when logging is off.
        # Reject altered values at the execution boundary as well as in builders.
        for key, expected in (("allow_file_create", "0"), ("verify_state_save", "0"),
                              ("verify_dump", "0"), ("verify_fatal", "1"),
                              ("exitall_on_error", "1")):
            if key in opts and opts[key] != expected:
                reject("unreviewed value for fio safety option " + key)
        for key in ("offset", "size", "iodepth", "numjobs"):
            if key in opts and (not opts[key].isascii() or not opts[key].isdecimal() or int(opts[key]) > 2 ** 63 - 1):
                reject("workload bounds must be exact nonnegative integers")
        if not 1 <= int(opts.get("iodepth", "1")) <= 64 or int(opts.get("size", "0")) <= 0:
            reject("workload size/depth exceeds the supported contract")
        if opts.get("rw") == "write" and (opts.get("allow_file_create") != "0" or opts.get("end_fsync") != "1"):
            reject("write workloads require existing-file and persistence guards")
        if "filename" not in opts or not opts["filename"] or ":" in opts["filename"]:
            reject("one explicit target is required")
    elif name == "dmesg":
        if not (args == ["--version"] or len(args) == 5 and args[0] == "--since" and args[2:] == ["--time-format", "iso", "--color=never"]):
            reject("only the bounded read-only kernel interval query is permitted")
    elif name == "dd":
        opts = {}
        for value in args:
            key, sep, data = value.partition("=")
            if not sep or key in opts or key not in {"if", "of", "bs", "count", "iflag", "oflag", "conv", "status", "skip"}:
                reject("unreviewed or duplicate dd argument")
            opts[key] = data
        if not {"if", "of", "count"} <= set(opts) or not opts["count"].isascii() or not opts["count"].isdecimal() or not 0 < int(opts["count"]) <= 2 ** 63 - 1:
            reject("one bounded input and output are required")
        for option, allowed in (("iflag", {"direct", "fullblock", "count_bytes", "skip_bytes"}),
                                ("oflag", {"direct"}), ("conv", {"fdatasync", "nocreat"})):
            if option in opts and (not opts[option] or not set(opts[option].split(",")) <= allowed):
                reject("unreviewed I/O flags, error masking or write effects")
        if "skip" in opts and (not opts["skip"].isascii() or not opts["skip"].isdecimal()):
            reject("read offset must be an exact nonnegative integer")
        if "status" in opts and opts["status"] not in ("progress", "none"):
            reject("unreviewed progress mode")
        if opts["of"] != "/dev/null" and (opts["if"] != "/dev/zero" or not {"fdatasync", "nocreat"} <= set(opts.get("conv", "").split(","))):
            reject("payload writes must use the bounded zero writer with persistence and no-create guards")


def command_effect(argv):
    """Defense in depth for argv generated by a declared operation backend."""
    validate_command_contract(argv)
    name = Path(argv[0]).name
    if name in ("parted", "sfdisk", "mkfs.ext4", "mke2fs") or name == "wipefs" and "--all" in argv:
        return "metadata"
    if name in ("blkdiscard", "sg_unmap") or name == "nvme" and "dsm" in argv:
        return "deallocate"
    if name == "dd" and any(x.startswith("of=") and x != "of=/dev/null" for x in argv):
        return "payload-write"
    if name == "fio" and any(x in ("--rw=write", "--rw=randwrite", "--rw=readwrite", "--rw=randrw", "--do_verify=1") for x in argv):
        return "payload-write"
    return "observe"


def diagnostic_context_line(line):
    """Exclude explicit identity/history/example/zero-counter context from faults."""
    return bool(re.match(r"^\s*(?:Device Model|Model(?: Number| Family)?|Product|Vendor|Serial(?: Number)?|WWN|Example|Usage|Historical(?: error)?|History)\s*:", line, re.I)
                # This SCSI SMART field is a lifetime cumulative counter. Its
                # change is assessed by compare_health; the word 'medium'
                # inside 'Non-medium' is not a current native read failure.
                or re.fullmatch(r"\s*Non-medium error count\s*:\s*\d+\s*", line, re.I)
                or re.fullmatch(r"\s*[A-Za-z /_-]*(?:error|failure)(?:s| count| counter)*\s*[:=]\s*0\s*", line, re.I)
                or re.fullmatch(r"\s*No (?:medium|media|I/O|transport|connection) errors?(?: (?:reported|observed|recorded|detected))?[.!]?\s*", line, re.I))


def command_failure_text(result):
    """Use recognized diagnostic structure instead of scanning quoted identifiers."""
    lines = result.stdout.splitlines()
    if result.stdout.lstrip().startswith("{"):
        try:
            data = json.loads(result.stdout)
            if isinstance(data, dict) and isinstance(data.get("smartctl"), dict):
                lines = smart_diagnostic_lines(data, result)
            elif isinstance(data, dict) and isinstance(data.get("jobs"), list):
                lines = []  # fio counts/error fields are validated separately; job names are data.
        except (ValueError, TypeError, RecursionError):
            pass
    lines += result.stderr.splitlines()
    return "\n".join(line for line in lines if not diagnostic_context_line(line)).lower()


def command_failure_causes(result):
    """Retain every material command cause; transport EIO is not media proof.

    Ordering chooses the primary display cause only. It never gives a weaker
    compatibility or access message permission to erase a simultaneous fault.
    Callers interpreting successful structured health/history use their native
    parsers; this function classifies a failed attempt, not a drive's health.
    """
    text = command_failure_text(result)
    causes = []
    stop_kind = getattr(result, "stop_kind", "")
    if isinstance(stop_kind, str) and stop_kind:
        causes.append(stop_kind)
    if result.interrupted or getattr(result, "skipped", False):
        causes.append("operator")
    if result.timed_out:
        causes.append("timeout")
    if result.truncated:
        causes.append("evidence")
    if re.search(r"input/output error|i/o error|remote i/o|transport error|connection reset|no such device|timed? ?out|medium error|unrecovered read", text):
        causes.append("path-or-media")
    if re.search(r"permission denied|operation not permitted|device or resource busy|resource temporarily unavailable", text):
        causes.append("access")
    if re.search(r"unrecognized option|unknown option|invalid option|illegal option|unsupported option|not supported|not implemented|invalid argument|(?:unknown|unrecognized|invalid) (?:sub)?command|\bdeprecated\b", text):
        causes.append("capability")
    return tuple(dict.fromkeys(causes)) or ("command",)


def command_failure_kind(result):
    """Backward-compatible primary category; decisions use all causes."""
    return command_failure_causes(result)[0]


def command_evidence(result):
    """A detached record of the exact failed/successful attempt, including raw evidence."""
    provenance = getattr(result, "provenance", None)
    return {"argv": list(result.argv), "status": result.returncode,
            "stdout": result.stdout, "stderr": result.stderr,
            "causes": list(command_failure_causes(result)) if result.returncode else [],
            "complete": not (result.truncated or result.interrupted or result.timed_out),
            "stop_kind": getattr(result, "stop_kind", ""),
            "actor_state": getattr(result, "actor_state", "unobserved"),
            "provenance": dataclasses.asdict(provenance) if provenance is not None else None}


def compatibility_rejection(result, argv=None, allowed_causes=("capability",), runner=None):
    """One fail-closed admission guard for code-owned compatibility alternatives.

    Returning an empty string establishes eligibility only. The caller still
    owns target revalidation, the exact alternative, mode/budget and completion.
    """
    if result is None:
        return "No terminal evidence for the failed attempt"
    if argv is not None and list(result.argv) != list(argv):
        return "The terminal evidence belongs to another command"
    if (type(result.returncode) is not int or result.returncode < 0 or
            result.interrupted or result.timed_out or result.truncated or
            getattr(result, "skipped", False) or getattr(result, "stop_kind", "") or
            getattr(result, "actor_state", "unobserved") in ("pending", "active", "unknown")):
        return "The attempt has incomplete evidence, a stop or unresolved actor activity"
    if runner is not None:
        state = vars(runner)
        if state.get("active") is not None or state.get("blocked_reason"):
            return "Native activity or supervision is unresolved"
        ui = state.get("ui")
        if ui is not None and (getattr(ui, "output_failed", False) or getattr(ui, "log_failed", False)):
            return "Evidence output is unavailable"
    if set(command_failure_causes(result)) - set(allowed_causes):
        return "The original attempt contains a cause outside this compatibility remedy"
    return ""


def fio_read_initialization_rejected(argv, result, runner=None):
    """Prove a pure, pre-transfer async-read rejection before selecting psync."""
    if (not argv or Path(argv[0]).name != "fio" or "--rw=read" not in argv or
            not any(option in argv for option in ("--ioengine=libaio", "--ioengine=io_uring")) or
            result is None or not result.returncode or
            compatibility_rejection(result, argv, ("capability", "access"), runner)):
        return False
    # An access cause is allowed only for this known engine-initialization
    # contract. A generic permission denial remains a non-recoverable fault.
    message = result.stderr + "\n" + result.stdout
    signature = re.search(r"(?:io_uring|libaio)[^\r\n]*(?:not supported|not implemented|operation not permitted)|"
                          r"io_setup[^\r\n]*(?:not supported|not implemented)|"
                          r"(?:io_uring|libaio)[^\r\n]*io_queue_init[^\r\n]*operation not permitted", message, re.I)
    if not signature or getattr(result, "progress_frames_omitted", 0):
        return False
    if "access" in command_failure_causes(result):
        for line in message.splitlines():
            if (re.search(r"permission denied|operation not permitted|device or resource busy|resource temporarily unavailable", line, re.I)
                    and not re.search(r"(?:io_uring|libaio).*operation not permitted", line, re.I)):
                return False
    if not result.stdout.strip():
        return True
    # fio may emit one final JSON document for a rejected engine. Unknown or
    # partial output cannot prove zero work, and a progress snapshot is not final.
    try:
        data = json.loads(result.stdout)
        jobs = data.get("jobs") if isinstance(data, dict) else None
        if not isinstance(jobs, list) or len(jobs) != 1 or not isinstance(jobs[0], dict):
            return False
        job = jobs[0]
        if type(job.get("error")) is not int or job["error"] <= 0:
            return False
        for direction in ("read", "write"):
            stats = job.get(direction)
            if not isinstance(stats, dict) or type(stats.get("io_bytes")) is not int or stats["io_bytes"] != 0:
                return False
            if any(key in stats and (type(stats[key]) is not int or stats[key] != 0)
                   for key in ("total_ios", "short_ios", "drop_ios")):
                return False
        return True
    except (TypeError, ValueError):
        return False


class RecoveryDenied(CheckError):
    """Optional recovery was not admitted; the original evidence still applies."""


RECOVERY_ROUTES = {
    "optional-syntax": 2, "read-engine": 1, "smart-query": 2,
    "inventory-syntax": 1, "kernel-syntax": 1, "diagnostic-range": 2,
    "cooling": None, "existing-firmware-wait": None,
    "independent-continuation": None, "investigation": None, "setup-investigation": None,
}


def validate_recovery_command(argv):
    """Recovery contexts cannot dispatch a mutation, firmware start or unknown adapter."""
    effect = command_effect(argv)
    name = Path(argv[0]).name
    allowed = {"smartctl", "lsblk", "journalctl", "dmesg", "nvme", "dd", "fio",
               "sg_inq", "sg_readcap", "sg_logs", "sg_requests", "hdparm", "lspci", "lsusb"}
    if effect != "observe" or name not in allowed:
        raise CheckError("Optional recovery admits only the code-owned read-only diagnostic adapters")
    if (name == "nvme" and any(arg in ("flush", "device-self-test") for arg in argv[1:]) or
            name == "smartctl" and any(arg in ("-t", "--test") or arg.startswith(("--test=", "-t=")) for arg in argv[1:]) or
            name == "hdparm" and argv[1:2] != ["-I"]):
        raise CheckError("Optional recovery cannot start firmware activity or perform a cache/state change")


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


class RecoveryController:
    """One invocation's optional recovery choices and additional-command budget.

    A route is bound to its original failed logical attempt and target epoch.
    Required containment/current-state observations use an explicit safety
    context; a failed safety query's optional replacement creates its own route
    and is charged normally. Merely calling a retry 'investigation' does not
    exempt it. Reservations are released only for a refusal before dispatch.
    """
    def __init__(self, config, runner, ui=None):
        self.runner, self.ui = runner, ui or runner.ui
        self.identifier = os.urandom(8).hex()
        self.used = 0
        self.events = []
        self.routes = {}
        self.origins = []
        self.active_route = None
        self.dispatch_depth = 0
        self.dispatch_route = None
        self.dispatch_sequence = 0
        self.dispatch_receipts = {}
        self.configure(config)

    def configure(self, config):
        if config.recovery not in ("auto", "ask", "stop") or type(config.retries) is not int or not 0 <= config.retries <= 5:
            raise CheckError("Recovery requires auto/ask/stop and 0 through 5 additional attempts")
        self.config = config
        self.shared_limit = min(16, 8 * config.retries)

    @property
    def remaining(self):
        return max(0, self.shared_limit - self.used)

    @remaining.setter
    def remaining(self, value):
        if type(value) is not int or not 0 <= value <= self.remaining:
            raise CheckError("Recovery allowance cannot be increased by resetting a counter")
        self.used = self.shared_limit - value

    def event(self, route, state, **details):
        record = {"route_id": route.identifier, "route": route.kind,
                  "target_epoch": route.target_epoch, "original_command": route.original_command,
                  "state": state, "time": EvidenceLedger.timestamp(),
                  "route_attempts": route.attempts, "route_limit": route.limit,
                  "shared_used": self.used, "shared_limit": self.shared_limit}
        record.update(copy.deepcopy(details))
        self.events.append(record)
        self.ui.event('recovery.transition', record, 'debug')
        return record

    def route(self, kind, original=None, target_epoch="", reason="", cap=None):
        if self.active_route is not None:
            return self.active_route
        inherited = getattr(original, "recovery_route_id", "")
        if inherited:
            receipt = getattr(original, "dispatch_receipt", None)
            if (getattr(original, "recovery_owner_id", "") != self.identifier
                    or not isinstance(receipt, DispatchReceipt)
                    or self.dispatch_receipts.get(receipt.reservation_id) != receipt
                    or receipt.route_id != inherited or receipt.owner_id != self.identifier):
                raise CheckError("Recovery evidence belongs to another invocation")
            route = next((item for item in self.routes.values() if item.identifier == inherited), None)
            if route is not None:
                return route
        provenance = getattr(original, "provenance", None)
        target = getattr(provenance, "target_context", None)
        if target is not None:
            target_epoch = target.epoch
        command = getattr(provenance, "command_id", "")
        if not command and original is not None:
            index = next((index for index, source in enumerate(self.origins) if source is original), None)
            if index is None:
                index = len(self.origins)
                self.origins.append(original)
            command = "unrecorded-result-%03d" % (index + 1)
        command = command or "state:" + kind
        key = (command, str(target_epoch))
        if key not in self.routes:
            if kind not in RECOVERY_ROUTES:
                raise CheckError("Unknown recovery route: " + str(kind))
            declared = RECOVERY_ROUTES[kind]
            limit = min(self.config.retries, declared if declared is not None else self.config.retries,
                        cap if cap is not None else self.config.retries)
            route = RecoveryRoute("R%03d" % (len(self.routes) + 1), kind, str(target_epoch), command, reason, limit)
            seconds = {"optional-syntax": 90.0, "smart-query": 90.0, "inventory-syntax": 30.0,
                       "kernel-syntax": 45.0, "diagnostic-range": 120.0,
                       "investigation": 225.0, "setup-investigation": 225.0}.get(kind)
            if seconds is not None:
                route.deadline_monotonic = time.monotonic() + seconds
            self.routes[key] = route
            self.event(route, "proposed", reason=reason)
        return self.routes[key]

    def available(self, route):
        if not any(item is route for item in self.routes.values()):
            raise CheckError("Recovery route belongs to another invocation")
        if self.config.recovery == "stop":
            return "Optional recovery is disabled by --recovery stop"
        if route.attempts >= route.limit or self.remaining <= 0:
            return "Optional recovery allowance is exhausted"
        if route.deadline_monotonic is not None and time.monotonic() >= route.deadline_monotonic:
            return "Optional recovery time allowance is exhausted"
        state = vars(self.runner)
        if state.get("active") is not None or state.get("blocked_reason"):
            return "Native activity or supervision is unresolved"
        if self.ui.output_failed or self.ui.log_failed:
            return "Evidence output is unavailable"
        if route.decision is False:
            return "Optional recovery was declined"
        return ""

    def authorize(self, route):
        refusal = self.available(route)
        if refusal:
            self.event(route, "not-admitted", reason=refusal)
            raise RecoveryDenied(refusal)
        if route.decision is None:
            if self.config.recovery == "ask":
                if vars(self.runner).get("interactive") is not True:
                    route.decision = False
                    self.event(route, "not-admitted", reason="Ask requires an explicit interactive recovery decision")
                    raise RecoveryDenied("Optional recovery needs an interactive choice with --recovery ask")
                self.ui.text(route.reason or "A bounded read-only alternative is available.", role="recovery")
                try:
                    prompt = "Wait for cooling before this step" if route.kind == "cooling" else "Attempt this bounded recovery"
                    accepted = self.ui.question(prompt, "no", ("yes", "no"),
                                                quit_on_no=route.kind == "cooling") == "yes"
                except Back:
                    accepted = False
                except OperatorQuit:
                    route.decision = False
                    self.event(route, "declined", mode="ask", reason="Operator confirmed quit")
                    raise
                route.decision = accepted
                self.event(route, "accepted" if accepted else "declined", mode="ask")
                if not accepted:
                    if route.kind == "cooling":
                        raise OperatorQuit("Operator confirmed quit while the temperature remained above the stop threshold")
                    raise RecoveryDenied("Optional recovery was declined; original evidence retained")
            else:
                route.decision = True
                self.event(route, "accepted", mode="auto")

    @contextlib.contextmanager
    def context(self, route):
        self.authorize(route)
        previous, self.active_route = self.active_route, route
        try:
            yield route
        finally:
            self.active_route = previous

    @contextlib.contextmanager
    def safety(self):
        previous, self.active_route = self.active_route, None
        try:
            yield
        finally:
            self.active_route = previous

    def dispatch(self, route, argv, callback, before_launch=None):
        validate_recovery_command(argv)
        refusal = self.available(route)
        if refusal:
            self.event(route, "not-admitted", reason=refusal)
            raise RecoveryDenied(refusal)
        if before_launch is not None:
            try:
                with self.safety():
                    before_launch()
            except BaseException as exc:
                self.event(route, "not-admitted", reason=str(exc))
                raise
        self.authorize(route)
        arguments = tuple(argv)
        # Repeating an exact query can be a bounded readiness/range observation.
        # Syntax alternatives, however, cannot cycle through the same argv.
        if route.kind in ("optional-syntax", "read-engine", "smart-query", "inventory-syntax", "kernel-syntax") and arguments in route.attempted_argv:
            self.event(route, "not-admitted", reason="Equivalent adapter cycle", argv=list(argv))
            raise RecoveryDenied("This compatibility command was already attempted for the same failure")
        route.attempts += 1
        self.used += 1
        route.attempted_argv.append(arguments)
        self.event(route, "reserved", argv=list(argv))
        self.dispatch_sequence += 1
        reservation = DispatchReservation("D%06d" % self.dispatch_sequence,
            self.identifier, route.identifier, getattr(self.runner, "invocation_id", ""), arguments)
        self.dispatch_depth += 1
        previous_dispatch, self.dispatch_route = self.dispatch_route, route
        previous_reservation = getattr(self.runner, "dispatch_reservation", None)
        self.runner.dispatch_reservation = reservation

        def attach(result):
            if isinstance(result, CommandResult):
                # A returned/exception-attached terminal result proves an
                # attempted dispatch even for an explicitly synthetic fixture.
                reservation.entered = True
                reservation.settled = result.actor_state == "terminated"
                reservation.command_id = getattr(result.provenance, "command_id", "")
                result.recovery_route_id = route.identifier
                result.recovery_owner_id = self.identifier
                result.dispatch_receipt = reservation.receipt()
                self.dispatch_receipts[reservation.reservation_id] = result.dispatch_receipt

        try:
            result = callback()
        except BaseException as exc:
            terminal = getattr(exc, "command_result", None)
            attach(terminal)
            if not reservation.entered:
                route.attempts -= 1
                self.used -= 1
                route.attempted_argv.pop()
                self.event(route, "reservation-released", argv=list(argv), reason=str(exc),
                           dispatch=dataclasses.asdict(reservation.receipt()))
            else:
                self.event(route, "attempted", argv=list(argv), reason=str(exc),
                           dispatch=dataclasses.asdict(reservation.receipt()))
            raise
        finally:
            self.dispatch_receipts[reservation.reservation_id] = reservation.receipt()
            self.runner.dispatch_reservation = previous_reservation
            self.dispatch_depth -= 1
            self.dispatch_route = previous_dispatch
        attach(result)
        self.event(route, "attempted", argv=list(argv), status=getattr(result, "returncode", None),
                   command_id=getattr(getattr(result, "provenance", None), "command_id", ""),
                   dispatch=dataclasses.asdict(reservation.receipt()))
        return result

    def run(self, route, argv, before_launch=None, **kwargs):
        kwargs["timeout"] = self.timeout(route, kwargs.get("timeout", 0))
        return self.dispatch(route, argv, lambda: self.runner.run(argv, **kwargs), before_launch)

    @staticmethod
    def timeout(route, requested):
        if route.deadline_monotonic is None:
            return requested
        remaining = max(0.001, route.deadline_monotonic - time.monotonic())
        return min(float(requested), remaining) if requested else remaining


def recovery_controller(runner, config=None):
    controller = vars(runner).get("recovery_controller")
    if not isinstance(controller, RecoveryController):
        controller = RecoveryController(config or Config(), runner)
        runner.recovery_controller = controller
    elif config is not None:
        controller.configure(config)
    return controller


def safe_text(value):
    """Render identifiers without allowing device strings to control a terminal."""
    value = str(value)
    if value.isprintable():
        return value
    return "".join(c if c.isprintable() else "\\x%02x" % ord(c) for c in str(value))


def safe_output(text):
    """Keep line structure while exposing terminal-control bytes as visible escapes."""
    text = str(text)
    if text.replace("\n", "").replace("\t", "").isprintable():
        return text
    def escaped(char):
        value = ord(char)
        if char in "\n\t" or char.isprintable():
            return char
        return ("\\x%02x" if value <= 255 else "\\u%04x" if value <= 65535 else "\\U%08x") % value
    return "".join(escaped(char) for char in str(text))


# Optional evidence logging. This fragment uses the program's existing stdlib
# imports, CheckError, and safe_output; no third-party package is required.

LOG_CATEGORIES = ("display", "native", "debug", "progress")


def suggested_log_name(brand, model, serial):
    """Portable identity-derived filename; its components never become paths."""
    import unicodedata

    def component(value, fallback, limit):
        original = str(value or "")
        plain = unicodedata.normalize("NFKD", original).encode("ascii", "ignore").decode("ascii")
        clean = re.sub(r"[^A-Za-z0-9_-]+", "_", plain)
        clean = re.sub(r"_+", "_", clean).strip("_-") or fallback
        if len(clean) > limit:
            clean = clean[:limit - 9].rstrip("_-") + "_" + hashlib.sha256(original.encode("utf-8", "surrogatepass")).hexdigest()[:8]
        return clean

    return "_".join((component(brand, "UNKNOWN-BRAND", 32),
                     component(model, "UNKNOWN-MODEL", 80),
                     component(serial, "UNKNOWN-SERIAL", 64))) + ".log.txt"


class EvidenceLog:
    """Opt-in, exclusive, plain-text evidence with an independent detail level.

    Before open(), a bounded in-memory prelude retains all categories. It does
    not touch a filesystem. A declined log is discarded. If the prelude exceeds
    either bound, open() refuses to claim a complete beginning for this attempt.

    The caller must validate the held parent directory against the current disk
    using directory_guard(fd, stat), both at open and after target changes.
    Guards may raise CheckError or return False. A successful guard may return
    None. The log is not a tamper-proof or crash-proof audit system.
    """
    def __init__(self, level="debug", max_buffer_bytes=4 * 1024 * 1024,
                 max_buffer_records=4096, isolated=True):
        if type(max_buffer_bytes) is not int or max_buffer_bytes <= 0:
            raise CheckError("Log prelude byte limit must be a positive integer")
        if type(max_buffer_records) is not int or max_buffer_records <= 0:
            raise CheckError("Log prelude record limit must be a positive integer")
        self.fd = None
        self.directory_fd = None
        self.isolated = bool(isolated)
        self.io_timeout = 30.0
        self.io_heartbeat = 5.0
        self._worker_pid = None
        self._worker_socket = None
        self._worker_child = False
        self.path = ""
        self.filename = ""
        self.failed = False
        self.failure_reason = ""
        self.closed = False
        self.closed_cleanly = False
        self.discarded = False
        self.prelude_truncated = False
        self.max_buffer_bytes = max_buffer_bytes
        self.max_buffer_records = max_buffer_records
        self.buffered_bytes = 0
        self._prelude = []
        self.bytes_written = 0
        self._file_identity = None
        self._owner = None
        self.directory_observation = {}
        self._level = "debug"
        self.events = EventStream(self.accept_event)
        self.last_written_sequence = 0
        self.last_synchronized_sequence = 0
        self.level = level

    @staticmethod
    def _io_notice(message):
        """Best-effort nonblocking stderr; never recurse through the audit log."""
        data = ("\n[Audit I/O] " + safe_text(message) + "\n").encode("utf-8", "backslashreplace")
        flags = None
        try:
            flags = fcntl.fcntl(2, fcntl.F_GETFL)
            fcntl.fcntl(2, fcntl.F_SETFL, flags | os.O_NONBLOCK)
            os.write(2, data[:2048])
        except (OSError, ValueError):
            pass
        finally:
            if flags is not None:
                try:
                    fcntl.fcntl(2, fcntl.F_SETFL, flags)
                except OSError:
                    pass

    def _start_worker(self):
        """One private local writer; no shell, network, pickle or extra files."""
        if not self.isolated or self._worker_child or self._worker_pid is not None:
            return
        if threading.active_count() != 1:
            raise CheckError('The audit writer requires the single-threaded control process')
        old_handlers = {sig: signal.getsignal(sig) for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)}
        pending = [None]
        def requested(signum, _frame):
            if pending[0] not in (signal.SIGTERM, signal.SIGHUP):
                pending[0] = signum
        # Cover the fork-to-tracked-PID window too: a termination request may
        # never leave an unowned writer silently waiting on its command socket.
        signal.signal(signal.SIGINT, requested)
        try:
            for sig in (signal.SIGTERM, signal.SIGHUP):
                signal.signal(sig, requested)
            self._spawn_worker()
            if pending[0] is not None:
                if pending[0] == signal.SIGINT and sys.stdin.isatty():
                    CONTROL_MAILBOX.request_pause()
                else:
                    raise SessionStopped(signal.Signals(pending[0]).name + ' requested an orderly stop while starting the audit writer')
        except BaseException:
            self.failed = True
            self.failure_reason = 'Evidence log initialization did not establish a ready writer'
            self._stop_worker()
            raise
        finally:
            for sig, handler in old_handlers.items():
                signal.signal(sig, handler)

    def _spawn_worker(self):
        parent, child = socket.socketpair()
        try:
            pid = os.fork()
        except BaseException:
            parent.close()
            child.close()
            raise
        if pid == 0:
            parent.close()
            self._worker_child = True
            try:
                os.setsid()
                for signum in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
                    signal.signal(signum, signal.SIG_DFL)
                # The writer must not retain unrelated native output pipes or
                # test-device ownership. Its sole target is the verified log.
                keep = sorted(set((child.fileno(), self.fd, self.directory_fd)))
                previous = 0
                for fd in keep:
                    os.closerange(previous, fd)
                    previous = fd + 1
                os.closerange(previous, max(previous, int(os.sysconf("SC_OPEN_MAX"))))
                child.setblocking(True)
                def receive(count):
                    data = bytearray()
                    while len(data) < count:
                        chunk = child.recv(count - len(data))
                        if not chunk:
                            raise EOFError()
                        data.extend(chunk)
                    return bytes(data)
                while True:
                    length = struct.unpack("!I", receive(4))[0]
                    if not 0 < length <= 8 * MIB:
                        break
                    request = json.loads(receive(length).decode("utf-8"))
                    operation = request.get("operation")
                    try:
                        if operation == "write":
                            self._write_bytes_direct(request["text"].encode("utf-8"))
                        elif operation == "verify":
                            self._verify_file_direct()
                        elif operation in ("sync", "directory-sync"):
                            self._verify_file_direct()
                            os.fsync(self.fd if operation == "sync" else self.directory_fd)
                        elif operation != "close":
                            raise CheckError("Invalid local audit operation")
                        response = {"ok": True, "bytes_written": self.bytes_written}
                    except Exception as exc:
                        response = {"ok": False, "bytes_written": self.bytes_written,
                                    "error": safe_text(str(exc))[:4096]}
                    payload = json.dumps(response, ensure_ascii=True).encode("ascii")
                    child.sendall(struct.pack("!I", len(payload)) + payload)
                    if operation == "close":
                        break
            except BaseException:
                pass
            finally:
                os._exit(0)
        child.close()
        parent.setblocking(False)
        self._worker_pid, self._worker_socket = pid, parent
        # A forked PID is not proof of a ready writer. Wait for its first
        # verified acknowledgement after unrelated descriptors are closed.
        self._worker_request("verify")

    def _worker_exited(self):
        if self._worker_pid is None:
            return True
        try:
            pid, _status = os.waitpid(self._worker_pid, os.WNOHANG)
        except ChildProcessError:
            pid = self._worker_pid
        if pid:
            self._worker_pid = None
            return True
        return False

    def _stop_worker(self):
        if self._worker_socket is not None:
            self._worker_socket.close()
            self._worker_socket = None
        if self._worker_pid is None:
            return
        started = last_notice = time.monotonic()
        sent_kill = False
        try:
            os.kill(self._worker_pid, signal.SIGTERM)
        except OSError:
            pass
        while not self._worker_exited():
            now = time.monotonic()
            if not sent_kill and now - started >= 2.0:
                try:
                    os.kill(self._worker_pid, signal.SIGKILL)
                except OSError:
                    pass
                sent_kill = True
            if now - last_notice >= self.io_heartbeat:
                self._io_notice("Waiting for the audit writer to exit; a kernel-blocked write cannot be assumed cancelled. No later test step may start.")
                last_notice = now
            time.sleep(0.05)

    def _worker_request(self, operation, text=None):
        """Acknowledged bounded IPC; main thread observes time and interrupts."""
        if self._worker_socket is None:
            raise CheckError("Audit worker is unavailable")
        request = {"operation": operation}
        if text is not None:
            request["text"] = text
        payload = json.dumps(request, ensure_ascii=True).encode("ascii")
        if len(payload) > 8 * MIB:
            self._fail("one audit record exceeds the bounded writer message size")
        pending = [None]
        old_handlers = {sig: signal.getsignal(sig) for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)}
        def requested(signum, _frame):
            if pending[0] not in (signal.SIGTERM, signal.SIGHUP):
                pending[0] = signum
        selector = selectors.DefaultSelector()
        started = last_notice = time.monotonic()
        outgoing = memoryview(struct.pack("!I", len(payload)) + payload)
        received = bytearray()
        wanted = None
        cancelled = False
        try:
            for sig in old_handlers:
                signal.signal(sig, requested)
            selector.register(self._worker_socket, selectors.EVENT_READ | selectors.EVENT_WRITE)
            while True:
                now = time.monotonic()
                if pending[0] is not None:
                    signum, pending[0] = pending[0], None
                    if signum == signal.SIGINT and sys.stdin.isatty():
                        CONTROL_MAILBOX.request_pause()
                        self._io_notice("Pause requested while saving evidence; waiting for this operation, then the pause menu.")
                    else:
                        cancelled = True
                        raise CheckError(signal.Signals(signum).name + " requested an orderly stop while saving audit evidence")
                if now - started >= self.io_timeout:
                    raise CheckError("audit %s exceeded %.1fs; durability/completion is unconfirmed" % (operation, self.io_timeout))
                if now - last_notice >= self.io_heartbeat:
                    self._io_notice("%s still active (%.1fs); waiting for the writer acknowledgement, no completion claimed" % (operation, now - started))
                    last_notice = now
                wait_for = min(0.2, max(0.01, self.io_heartbeat), max(0.01, self.io_timeout - (now - started)))
                for _key, ready in selector.select(wait_for):
                    if ready & selectors.EVENT_WRITE and outgoing:
                        try:
                            count = self._worker_socket.send(outgoing)
                            outgoing = outgoing[count:]
                        except BlockingIOError:
                            pass
                        if not outgoing:
                            selector.modify(self._worker_socket, selectors.EVENT_READ)
                    if ready & selectors.EVENT_READ:
                        try:
                            part = self._worker_socket.recv(65536)
                        except BlockingIOError:
                            continue
                        if not part:
                            raise CheckError("audit writer exited without a completed acknowledgement")
                        received.extend(part)
                        if wanted is None and len(received) >= 4:
                            wanted = struct.unpack("!I", received[:4])[0]
                            del received[:4]
                            if not 0 < wanted <= 16384:
                                raise CheckError("invalid audit acknowledgement length")
                        if wanted is not None and len(received) >= wanted:
                            if len(received) != wanted:
                                raise CheckError("unexpected extra audit acknowledgement bytes")
                            response = json.loads(received.decode("ascii"))
                            count = response.get("bytes_written")
                            if type(count) is not int or count < self.bytes_written:
                                raise CheckError("audit acknowledgement has invalid byte accounting")
                            self.bytes_written = count
                            if response.get("ok") is not True:
                                prefix = "cannot synchronize the new log directory entry: " if operation == "directory-sync" else ""
                                raise CheckError(prefix + response.get("error", "audit worker operation failed"))
                            return
                if self._worker_exited():
                    raise CheckError("audit writer stopped before its result was received")
        except BaseException as exc:
            self._stop_worker()
            if isinstance(exc, (KeyboardInterrupt, Cancelled, SystemExit)):
                self.failed = True
                self.failure_reason = "Evidence log interrupted before confirmed completion"
                raise
            if cancelled:
                self.failed = True
                self.failure_reason = "Evidence log incomplete: " + str(exc)
                raise SessionStopped(self.failure_reason) from exc
            self._fail(str(exc), exc)
        finally:
            selector.close()
            for sig, handler in old_handlers.items():
                signal.signal(sig, handler)

    def _verify_file(self):
        if self._worker_socket is not None and not self._worker_child:
            self._worker_request("verify")
        else:
            self._verify_file_direct()

    def _write_bytes(self, data):
        if self._worker_socket is not None and not self._worker_child:
            self._worker_request("write", data.decode("utf-8"))
        else:
            self._write_bytes_direct(data)

    @property
    def active(self):
        return self.fd is not None and not self.closed

    @property
    def buffered_records(self):
        return len(self._prelude)

    @property
    def level(self):
        return self._level

    @level.setter
    def level(self, value):
        if value not in LOG_LEVELS:
            raise CheckError("Unknown log level; choose none, concise, normal, verbose or debug")
        if self.active and self._level != value:
            raise CheckError("Changing a live log projection requires finalizing its segment at a settled boundary")
        self._level = value

    @staticmethod
    def _stamp():
        return datetime.datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S %Z")

    def _accept(self, category):
        return self.level != 'none' and (category in ("display", "progress") or
            self.level in ("verbose", "debug") or category == 'native' and self.level == 'normal')

    def _fail(self, reason, cause=None):
        self.failed = True
        self.failure_reason = "Evidence log failed: " + str(reason)
        error = CheckError(self.failure_reason + "; stop further workload. The existing file may contain only a partial record.")
        if cause is None:
            raise error
        raise error from cause

    def _verify_file_direct(self):
        """Detect lost/replaced/modified destinations before extending evidence."""
        if self.failed:
            raise CheckError(self.failure_reason + "; logging remains blocked")
        if not self.active:
            raise CheckError("Evidence log is not open")
        try:
            if os.readlink("/proc/self/fd/" + str(self.directory_fd)) != str(Path(self.path).parent):
                raise CheckError("the log parent directory was moved or detached from its selected path")
            current = os.fstat(self.fd)
            entry = os.stat(self.filename, dir_fd=self.directory_fd, follow_symlinks=False)
            identity = (current.st_dev, current.st_ino)
            if not stat.S_ISREG(current.st_mode) or not stat.S_ISREG(entry.st_mode):
                raise CheckError("the destination is no longer a regular file")
            if identity != self._file_identity or (entry.st_dev, entry.st_ino) != identity:
                raise CheckError("the named log file was replaced or moved")
            if current.st_nlink != 1 or current.st_size != self.bytes_written:
                raise CheckError("the log was unlinked, linked elsewhere or its size changed externally")
            if (current.st_uid, current.st_gid) != self._owner or stat.S_IMODE(current.st_mode) != 0o600:
                raise CheckError("log ownership or private permissions changed")
        except (OSError, ValueError, CheckError) as exc:
            self._fail(str(exc), exc)

    def _write_bytes_direct(self, data):
        self._verify_file()
        view = memoryview(data)
        offset = 0
        try:
            while offset < len(view):
                try:
                    count = os.write(self.fd, view[offset:])
                except InterruptedError:
                    continue
                if not isinstance(count, int) or count <= 0:
                    raise OSError(errno.EIO, "log write made no progress")
                self.bytes_written += count
                offset += count
        except (OSError, ValueError) as exc:
            self._fail(str(exc), exc)

    def write(self, text, category="display"):
        """Publish application text once, before any projection is selected."""
        if category not in LOG_CATEGORIES:
            raise CheckError("Unknown evidence-log category: " + str(category))
        clean = safe_output(text)
        result = None
        for offset in range(0, len(clean), 65536):
            result = self.events.emit('message', {'text': clean[offset:offset + 65536]}, category)
        return result

    def accept_event(self, event):
        if self.discarded or self.level == 'none':
            return
        if self.failed:
            raise CheckError(self.failure_reason + "; logging remains blocked")
        if self.closed:
            raise CheckError("Evidence log was already closed; later evidence cannot be recorded")
        if self.active:
            data = render_event(event, self.level).encode('utf-8')
            if data:
                self._write_bytes(data)
                self.last_written_sequence = event.as_dict()['sequence']
            return
        data_size = len(event.json_line.encode('utf-8'))
        if self.prelude_truncated:
            return
        if self.buffered_bytes + data_size > self.max_buffer_bytes or len(self._prelude) >= self.max_buffer_records:
            self.prelude_truncated = True
            self._prelude.clear()
            self.buffered_bytes = 0
            return
        self._prelude.append(event)
        self.buffered_bytes += data_size

    def open(self, path, directory_guard, owner=None):
        """Create and initialize the requested log outside the control process.

        The same no-follow/identity/backing rules are used by the direct helper;
        only its location changes. No file descriptor or usable path is accepted
        before secure creation, initial evidence and initial fsync complete.
        """
        if not self.isolated or self._worker_child:
            return self._open_direct(path, directory_guard, owner)
        def create():
            self.isolated = False
            try:
                self.events._sinks = [self.accept_event]
                self._open_direct(path, directory_guard, owner)
                return {'path': self.path, 'filename': self.filename,
                        'file_identity': self._file_identity, 'owner': self._owner,
                        'bytes_written': self.bytes_written, 'event_sequence': self.events.sequence,
                        'last_written_sequence': self.last_written_sequence,
                        'last_synchronized_sequence': self.last_synchronized_sequence,
                        'directory_observation': self.directory_observation}, (self.fd, self.directory_fd)
            except BaseException as exc:
                exc.local_io_details = {'failed': self.failed, 'failure_reason': self.failure_reason}
                raise
        try:
            result, descriptors = supervised_io('Create evidence log', create,
                timeout=self.io_timeout, heartbeat=self.io_heartbeat, descriptor_count=2,
                notice=self._io_notice)
        except (CheckError, OSError) as exc:
            details = getattr(exc, 'local_io_details', None)
            if not isinstance(details, dict) or details.get('failed'):
                self.failed = True
                self.failure_reason = ('Requested log initialization is incomplete: ' + str(exc) +
                                       '; a new partial file may remain and will not be overwritten')
            raise
        self.fd, self.directory_fd = descriptors
        self.path, self.filename = result['path'], result['filename']
        self._file_identity, self._owner = tuple(result['file_identity']), tuple(result['owner'])
        self.bytes_written = result['bytes_written']
        self.events.sequence = max(self.events.sequence, result['event_sequence'])
        self.last_written_sequence = result['last_written_sequence']
        self.last_synchronized_sequence = result['last_synchronized_sequence']
        self.directory_observation = result['directory_observation']
        self._prelude = []
        self.buffered_bytes = 0
        try:
            self._start_worker()
        except (OSError, ValueError) as exc:
            self._fail('cannot start the supervised audit writer: ' + str(exc), exc)
        return self.path

    def _open_direct(self, path, directory_guard, owner=None):
        """Create one new private file after validating its opened directory.

        Existing files, symlink components and final symlinks are never followed
        or overwritten. owner, if supplied, is a caller-verified (uid, gid) pair;
        this class does not trust SUDO_* or infer another user's identity.
        """
        if self.active or self.closed or self.discarded or self.failed:
            raise CheckError("This evidence-log session cannot open another destination")
        if self.prelude_truncated:
            raise CheckError("Initial evidence exceeded the bounded pre-log buffer. A complete log cannot be created for this attempt; no log file was created.")
        if not callable(directory_guard):
            raise CheckError("A target-filesystem safety check is required before creating a log")
        if owner is not None and (not isinstance(owner, tuple) or len(owner) != 2 or
                                  any(type(n) is not int or not 0 <= n <= 2 ** 32 - 2 for n in owner)):
            raise CheckError("Log owner must be an explicitly verified nonnegative (uid, gid) pair")
        try:
            value = os.fspath(path)
        except TypeError as exc:
            raise CheckError("Log destination must be a filesystem path") from exc
        if not isinstance(value, str) or not value.strip() or any(not c.isprintable() for c in value):
            raise CheckError("Log destination must be a nonempty path without control characters")
        if value.endswith(os.sep):
            raise CheckError("Log destination must include a filename")
        absolute = os.path.abspath(value)
        parts = Path(absolute).parts
        if len(parts) < 2 or parts[-1] in (".", ".."):
            raise CheckError("Log destination must include a filename")
        if not hasattr(os, "O_NOFOLLOW") or not hasattr(os, "O_DIRECTORY"):
            raise CheckError("Safe log creation requires no-follow directory descriptors")
        directory = None
        descriptor = None
        created = False
        try:
            directory = os.open(os.sep, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
            for component in parts[1:-1]:
                child = os.open(component, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
                                dir_fd=directory)
                os.close(directory)
                directory = child
            observation = directory_guard(directory, os.fstat(directory))
            if observation is False:
                raise CheckError("Log directory is not confirmed separate from the tested disk")
            self.directory_observation = observation if isinstance(observation, dict) else {}
            descriptor = os.open(parts[-1], os.O_WRONLY | os.O_CREAT | os.O_EXCL |
                                 os.O_NOFOLLOW | os.O_CLOEXEC, 0o600, dir_fd=directory)
            created = True
            file_stat = os.fstat(descriptor)
            if not stat.S_ISREG(file_stat.st_mode) or file_stat.st_nlink != 1:
                raise CheckError("New log destination is not a private regular file")
            os.fchmod(descriptor, 0o600)
            if owner is not None:
                os.fchown(descriptor, owner[0], owner[1])
            file_stat = os.fstat(descriptor)
            expected_owner = owner or (file_stat.st_uid, file_stat.st_gid)
            if (file_stat.st_uid, file_stat.st_gid) != expected_owner:
                raise CheckError("New log ownership was not established")
        except BaseException as exc:
            if descriptor is not None:
                os.close(descriptor)
            if directory is not None:
                os.close(directory)
            if created:
                self.failed = True
                self.failure_reason = "Requested log creation failed after creating the new file: " + str(exc)
            if isinstance(exc, (KeyboardInterrupt, SystemExit, Cancelled)):
                raise
            if not isinstance(exc, (OSError, ValueError, OverflowError, CheckError)):
                raise
            suffix = " A new empty file may remain; it will never be overwritten automatically." if created else " No log file was created."
            raise CheckError("Cannot create evidence log %s: %s.%s" % (safe_output(absolute), exc, suffix)) from exc
        self.fd, self.directory_fd = descriptor, directory
        self.path, self.filename = absolute, parts[-1]
        self._file_identity = (file_stat.st_dev, file_stat.st_ino)
        self._owner = expected_owner
        try:
            self._start_worker()
        except (OSError, ValueError) as exc:
            self._fail("cannot start the supervised audit writer: " + str(exc), exc)
        prelude = self._prelude
        self._prelude = []
        self.buffered_bytes = 0
        self._write_open_content(prelude)
        self.checkpoint()
        try:
            if self._worker_socket is not None:
                self._worker_request("directory-sync")
            else:
                os.fsync(self.directory_fd)  # Persist the directory entry too.
        except (OSError, ValueError) as exc:
            self._fail("cannot synchronize the new log directory entry: " + str(exc), exc)
        return self.path

    def _write_open_content(self, prelude):
        """Replay the bounded prelude before the opening event, preserving order."""
        for event in prelude:
            self.accept_event(event)
        self.events.emit('journal.open', {'path': self.path, 'level': self.level,
            'coverage': 'complete-application-events' if self.level in ('verbose', 'debug') else 'filtered-summary',
            'representation': 'jsonl' if self.level == 'debug' else 'human-readable',
            'native_bytes': 'base64 chunks in JSONL; reversible bytes literals in verbose',
            'persistence': 'volatile' if self.directory_observation.get('volatile') else 'local-filesystem',
            'prelude': 'bounded application observations; interpreter/pre-sink failures are outside coverage',
            'prior_target_writes': 'Journal setup writes precede target admission and are not undone by reselection'})

    def _write_close_content(self):
        self.events.emit('journal.close', {'path': self.path, 'level': self.level,
            'last_written_sequence': self.last_written_sequence,
            'last_synchronized_sequence': self.last_synchronized_sequence,
            'status': 'close requested; synchronization follows this event'})

    def validate_location(self, directory_guard, *, selecting=False):
        """Revalidate for the current target, especially after Back/reselection."""
        if not self.active:
            return
        self._verify_file()
        try:
            def validate():
                return callable(directory_guard) and directory_guard(self.directory_fd, os.fstat(self.directory_fd)) is not False
            allowed = supervised_io('Verify evidence destination', validate,
                timeout=self.io_timeout, heartbeat=self.io_heartbeat,
                pass_fds=(self.directory_fd,), notice=self._io_notice) if self.isolated else validate()
            if not allowed:
                raise CheckError("Log directory is not confirmed separate from the current tested disk")
        except (OSError, ValueError, CheckError) as exc:
            reason = 'Log and target independence could not be established: ' + str(exc)
            if not selecting:
                self._fail(reason, exc)
            raise CheckError(reason) from exc

    def checkpoint(self):
        """Synchronize evidence at stage boundaries rather than each chunk."""
        if not self.active:
            return
        try:
            if self._worker_socket is not None:
                self._worker_request("sync")
            else:
                self._verify_file_direct()
                os.fsync(self.fd)
            self.last_synchronized_sequence = self.last_written_sequence
        except (OSError, ValueError) as exc:
            self._fail(str(exc), exc)

    def discard(self):
        if self.active:
            raise CheckError("An active requested evidence log cannot be silently disabled")
        self._prelude.clear()
        self.buffered_bytes = 0
        self.discarded = True

    def close(self):
        if self.closed:
            return self.closed_cleanly
        try:
            if self.active and not self.failed:
                self._write_close_content()
                self.checkpoint()
                self.closed_cleanly = True
        finally:
            self._stop_worker()
            if self.fd is not None:
                os.close(self.fd)
                self.fd = None
            if self.directory_fd is not None:
                os.close(self.directory_fd)
                self.directory_fd = None
            self._prelude.clear()
            self.buffered_bytes = 0
            self.closed = True
        return self.closed_cleanly


QUALIFICATION_SCHEMA_VERSION = 1
QUALIFICATION_MAX_BYTES = 16 * MIB


class QualificationFile(EvidenceLog):
    """One JSON document using the existing exclusive private-file boundary.

    This is created inside a supervised local worker. It shares no-follow path,
    target-storage, owner, collision, inode and synchronization checks with the
    evidence log; only the document's content and lack of a text footer differ.
    """
    def __init__(self, payload):
        super().__init__(isolated=False)
        if not isinstance(payload, bytes) or not 0 < len(payload) <= QUALIFICATION_MAX_BYTES:
            raise CheckError("Qualification document exceeds its bounded size or is not encoded bytes")
        self.payload = payload

    def _write_open_content(self, prelude):
        if prelude:
            raise CheckError("A qualification document cannot contain unstructured prelude records")
        self._write_bytes(self.payload)

    def _write_close_content(self):
        pass  # The complete JSON document is already written; close still fsyncs.


# Optional recovery records restore selections for a new run, never completion
# evidence, old approval or an interrupted native worker.
RECOVERY_MAX_BYTES = 64 * 1024
RECOVERY_MAX_ENTRIES = 4096
RECOVERY_MAX_RECORDS = 128
RECOVERY_RECENT_SECONDS = 24 * 3600
RECOVERY_SUFFIX = ".recovery.json"
RECOVERY_BOOLEAN_SETTINGS = ("step", "full_read_required", "full_compare", "discard")
RECOVERY_085_SETTINGS = frozenset(("self_test", "sample_bytes", "scratch_bytes", "read_engine", "read_depth",
    "timeout", "selftest_timeout", "poll_seconds", "heartbeat", "watch_seconds", "stall_seconds",
    "cooldown_seconds", "max_temperature", "recovery", "retries", "audit_output", "log_level", "progress", "color"))
RECOVERY_VERSION_SEMANTICS = {
    "0.8.5": "settings-085",
    "0.9.0-rc.1": "settings-rc1-rc2",
    "0.9.0-rc.2": "settings-rc1-rc2",
    "0.9.0-rc.3": "settings-rc3",
}
# Explicit reviewed reader/source pairs. Unknown versions are not assumed
# compatible merely because a release string has the same prefix or shape.
RECOVERY_COMPATIBILITY = {
    "0.8.5": frozenset(("0.8.5",)),
    "0.9.0-rc.1": frozenset(("0.8.5", "0.9.0-rc.1")),
    "0.9.0-rc.2": frozenset(("0.8.5", "0.9.0-rc.1", "0.9.0-rc.2")),
    "0.9.0-rc.3": frozenset(("0.8.5", "0.9.0-rc.1", "0.9.0-rc.2", "0.9.0-rc.3")),
}


def recovery_settings_semantics(program_version, reader_version=None):
    reader_version = VERSION if reader_version is None else reader_version
    if program_version not in RECOVERY_COMPATIBILITY.get(reader_version, ()):
        raise CheckError("Recovery settings from DiskTest %s are not supported by %s; keep the old evidence and select settings afresh" %
                         (safe_text(str(program_version)), reader_version))
    return RECOVERY_VERSION_SEMANTICS[program_version]


def recovery_identity(device):
    """Stable drive/namespace facts; a new path or diskseq is freshly audited."""
    if (not device.unique_id() or not device.model or
            any(type(value) is not int or value <= 0 for value in
                (device.size, device.logical, device.physical))):
        raise CheckError("Recovery needs a unique observed drive and complete geometry")
    facts = {name: getattr(device, name) for name in
             ("serial", "model", "wwn", "firmware", "protocol", "media", "nsid",
              "size", "logical", "physical")}
    facts["protection"] = {name: device.protection.get(name) for name in
                           ("type", "bytes_per_logical_block", "kernel")}
    facts["security"] = security_fingerprint(device.security)
    # JSON normalization makes tuples identical before and after file storage.
    return json.loads(json.dumps(facts, sort_keys=True, allow_nan=False))


def recovery_settings(config):
    """Allowlisted selections only; paths, policy and attestations stay fresh."""
    values = {name: getattr(config, name) for name in SETTING_BY_NAME}
    values["max_temperature"] = temperature_setting(config)
    values["audit_output"] = {"full": "debug", "compact": "concise", "readable": "concise", "native": "verbose"}.get(
        config.audit_output, config.audit_output)
    values.update({name: getattr(config, name) for name in RECOVERY_BOOLEAN_SETTINGS})
    return {"values": values, "step_overrides": copy.deepcopy(config.step_overrides),
            "step_parameters": copy.deepcopy(config.step_parameters), "log_semantics_revision": 2}


def _validated_recovery_settings(settings, program_version=None):
    program_version = VERSION if program_version is None else program_version
    semantics = recovery_settings_semantics(program_version)
    if not isinstance(settings, dict) or set(settings) not in (
            {"values", "step_overrides", "step_parameters"},
            {"values", "step_overrides", "step_parameters", "log_semantics_revision"}):
        raise CheckError("Recovery settings have an unsupported shape")
    log_revision = settings.get('log_semantics_revision', 1)
    if type(log_revision) is not int or log_revision not in (1, 2):
        raise CheckError('Recovery logging semantics revision is unsupported')
    values, overrides, parameters = (settings[name] for name in
                                     ("values", "step_overrides", "step_parameters"))
    legacy = semantics == "settings-085" and program_version != VERSION
    allowed = (set(RECOVERY_085_SETTINGS) if legacy else set(SETTING_BY_NAME)) | set(RECOVERY_BOOLEAN_SETTINGS)
    if not isinstance(values, dict) or set(values) != allowed:
        raise CheckError("Recovery contains missing, unknown or authority settings")
    parsed = {}
    for name, value in values.items():
        if log_revision == 1 and name in ('audit_output', 'log_level'):
            value = {'readable': 'concise', 'native': 'verbose', 'compact': 'concise', 'full': 'debug'}.get(value, value)
        if name in RECOVERY_BOOLEAN_SETTINGS:
            if type(value) is not bool:
                raise CheckError("Recovery Boolean setting is malformed: " + name)
            parsed[name] = value
        else:
            parsed[name] = setting_value(name, value)
    if legacy and "input_mode" in SETTING_BY_NAME:
        parsed["input_mode"] = "auto"
    if not isinstance(overrides, dict) or not isinstance(parameters, dict):
        raise CheckError("Recovery step selections must be mappings")
    selected, local = {}, {}
    for key, value in overrides.items():
        if not isinstance(key, str) or not isinstance(value, str):
            raise CheckError("Recovery step selection is malformed")
        name, choice = parse_step_selection(key + "=" + value)
        selected[name] = choice
    for key, fields in parameters.items():
        if key not in OPERATION_BY_KEY or not isinstance(fields, dict):
            raise CheckError("Recovery has an unknown operation")
        local[key] = {}
        for name, value in fields.items():
            if name not in OPERATION_BY_KEY[key].parameters:
                raise CheckError("Recovery has an unsupported operation parameter")
            local[key][name] = parameter_value(name, value)
    candidate = dataclasses.replace(Config(), **parsed, step_overrides=selected,
                                    step_parameters=local)
    validate_config(candidate)
    for key in local:
        validate_config(step_config(candidate, key))
    return parsed, selected, local


def _validate_recovery_payload(record, device, now=None):
    fields = {"schema_version", "document_type", "program_version", "run_id",
              "started_unix", "updated_unix", "identity", "settings", "policy_digest",
              "status", "stage", "stages", "plan_keys", "summary", "log"}
    if not isinstance(record, dict) or set(record) != fields:
        raise CheckError("Recovery record has missing or unknown fields")
    if (type(record["schema_version"]) is not int or record["schema_version"] != 1
            or record["document_type"] != "disktest-settings-recovery"):
        raise CheckError("Unsupported recovery record format")
    if (not isinstance(record["program_version"], str) or
            not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+(?:-[0-9A-Za-z.-]+)?", record["program_version"])
            or not isinstance(record["run_id"], str) or not re.fullmatch(r"[0-9a-f]{32}", record["run_id"])):
        raise CheckError("Recovery record version or session identity is malformed")
    current = time.time() if now is None else now
    times = (record["started_unix"], record["updated_unix"], current)
    if (any(type(value) not in (int, float) or not math.isfinite(value) or value < 0 for value in times)
            or not record["started_unix"] <= record["updated_unix"] <= current):
        raise CheckError("Recovery record timestamps are invalid or in the future")
    if (not isinstance(record["identity"], dict) or
            json.dumps(record["identity"], sort_keys=True, allow_nan=False) !=
            json.dumps(recovery_identity(device), sort_keys=True, allow_nan=False)):
        raise IdentityConflict("Recovery record belongs to different drive, geometry, protection or security observations")
    if not isinstance(record["status"], str) or record["status"] not in ("running", "interrupted", "stopped", "finished"):
        raise CheckError("Recovery run status is malformed")
    if not isinstance(record["stage"], str) or record["stage"] and record["stage"] not in OPERATION_BY_KEY:
        raise CheckError("Recovery active stage is unknown")
    plan = record["plan_keys"]
    if (not isinstance(plan, list) or len(plan) > len(OPERATIONS)
            or any(not isinstance(key, str) or key not in OPERATION_BY_KEY for key in plan)
            or len(set(plan)) != len(plan) or record["stage"] and record["stage"] not in plan):
        raise CheckError("Recovery recorded plan is malformed")
    stages = record["stages"]
    if not isinstance(stages, list) or len(stages) > len(OPERATIONS):
        raise CheckError("Recovery stage history exceeds its bound")
    seen = set()
    for row in stages:
        if (not isinstance(row, dict) or set(row) != {"key", "status", "elapsed"}
                or not isinstance(row["key"], str) or row["key"] not in plan or row["key"] in seen
                or row["status"] not in ("COMPLETE", "LIMITED", "SKIPPED", "UNAVAILABLE", "NOT RUN", "NOT NEEDED", "STOPPED", "INTERRUPTED")
                or type(row["elapsed"]) not in (int, float) or not math.isfinite(row["elapsed"])
                or not 0 <= row["elapsed"] <= 366 * 24 * 3600):
            raise CheckError("Recovery stage history is malformed")
        seen.add(row["key"])
    summary = record["summary"]
    if (not isinstance(summary, dict) or set(summary) != {"verdict", "message", "partial_io_unknown", "mutation_attempted"}
            or any(type(summary[name]) is not bool for name in ("partial_io_unknown", "mutation_attempted"))
            or any(not isinstance(summary[name], str) or len(summary[name]) > 1024
                   or any(not char.isprintable() for char in summary[name]) for name in ("verdict", "message"))):
        raise CheckError("Recovery summary is malformed")
    log = record["log"]
    if (not isinstance(log, dict) or set(log) != {"name", "bytes_synced"}
            or not isinstance(log["name"], str) or not log["name"] or log["name"] in (".", "..")
            or "/" in log["name"] or "\\" in log["name"] or len(log["name"]) > 255
            or any(not char.isprintable() for char in log["name"])
            or type(log["bytes_synced"]) is not int or not 0 <= log["bytes_synced"] <= 2 ** 63 - 1):
        raise CheckError("Recovery log reference is malformed")
    if (not isinstance(record["policy_digest"], str) or
            record["policy_digest"] and not re.fullmatch(r"[0-9a-f]{64}", record["policy_digest"])):
        raise CheckError("Recovery policy observation is malformed")
    _validated_recovery_settings(record["settings"], record["program_version"])
    return copy.deepcopy(record)


def parse_recovery_record(raw, device, now=None):
    """Bounded strict data parsing; the checksum detects corruption, not authority."""
    if not isinstance(raw, bytes) or not raw or len(raw) > RECOVERY_MAX_BYTES:
        raise CheckError("Recovery record must be nonempty JSON of at most 64KiB")
    try:
        envelope = strict_json_loads(raw.decode("utf-8", "strict"))
        if not isinstance(envelope, dict) or set(envelope) != {"record", "sha256"}:
            raise CheckError("Recovery envelope is malformed")
        canonical = json.dumps(envelope["record"], sort_keys=True, separators=(",", ":"),
                               ensure_ascii=True, allow_nan=False).encode("ascii")
        if envelope["sha256"] != hashlib.sha256(canonical).hexdigest():
            raise CheckError("Recovery record checksum does not match")
        return _validate_recovery_payload(envelope["record"], device, now)
    except (UnicodeError, ValueError, TypeError, RecursionError, argparse.ArgumentTypeError) as exc:
        raise CheckError("Cannot read recovery record: " + str(exc)) from exc


def restore_recovery_settings(config, device, record):
    """Restore selections transactionally; a new run starts with no old authority."""
    record = _validate_recovery_payload(record, device)
    if record["policy_digest"] != config.policy_digest:
        raise CheckError("Recovery policy differs from the currently loaded policy; select settings afresh")
    values, overrides, parameters = _validated_recovery_settings(record["settings"], record["program_version"])
    # The established invocation sink is an explicit current choice. Restoring
    # old target settings cannot silently change its projection or enablement.
    if config.log_setup_done:
        values['log_level'] = config.log_level
    # New invocation requirements cannot be weakened by an earlier selection.
    for name in ("full_read_required", "full_compare"):
        values[name] = bool(values[name] or getattr(config, name))
    candidate = dataclasses.replace(config, **values, step_overrides=overrides,
        step_parameters=parameters, yes=False, audited=False, job_check="unknown",
        allow_destructive=False, approved_plan_digest="", exceptions=[],
        _exception_activation={}, accept_optional_smart_gap=False, remove="none",
        hotplug_confirmed=False, slot="", order_reviewed="unknown", part_match="unknown",
        system_match="unknown", command_backends={}, tool_features={}, tool_snapshot=None)
    validate_config(candidate, device)
    for key in candidate.step_parameters:
        validate_config(step_config(candidate, key), device)
    return candidate


def _recovery_open_directory(directory, device, simulated):
    """Hold every path component without following links, then check backing."""
    path = os.path.abspath(os.path.expanduser(os.fspath(directory)))
    if not isinstance(path, str) or any(not char.isprintable() for char in path):
        raise CheckError("Recovery directory must be a path without controls")
    descriptor = os.open(os.sep, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    try:
        for component in Path(path).parts[1:]:
            child = os.open(component, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW |
                            os.O_CLOEXEC, dir_fd=descriptor)
            os.close(descriptor)
            descriptor = child
        status = os.fstat(descriptor)
        if log_directory_guard(descriptor, status, device, simulated=simulated) is False:
            raise CheckError("Recovery directory is not separate from the target")
        return descriptor, path, status
    except BaseException:
        os.close(descriptor)
        raise


def _read_recovery_file(directory_fd, name, allowed_owners, device, now):
    descriptor = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK |
                         os.O_CLOEXEC, dir_fd=directory_fd)
    try:
        before = os.fstat(descriptor)
        if (not stat.S_ISREG(before.st_mode) or before.st_nlink != 1
                or before.st_uid not in allowed_owners or stat.S_IMODE(before.st_mode) != 0o600
                or not 0 < before.st_size <= RECOVERY_MAX_BYTES):
            raise CheckError("Recovery file must be an owned private regular file, one link, at most 64KiB")
        raw = bytearray()
        while len(raw) <= RECOVERY_MAX_BYTES:
            part = os.read(descriptor, min(16384, RECOVERY_MAX_BYTES + 1 - len(raw)))
            if not part:
                break
            raw.extend(part)
        after = os.fstat(descriptor)
        entry = os.stat(name, dir_fd=directory_fd, follow_symlinks=False)
        def identity(value):
            return (value.st_dev, value.st_ino, value.st_size, value.st_mtime_ns,
                    value.st_ctime_ns, value.st_mode, value.st_nlink, value.st_uid, value.st_gid)
        if (identity(before) != identity(after) or identity(after) != identity(entry)
                or len(raw) != before.st_size):
            raise CheckError("Recovery file changed while being read")
        return parse_recovery_record(bytes(raw), device, now)
    finally:
        os.close(descriptor)


def discover_recovery_records(directory, device, runner, explicit_path="", now=None):
    """Inspect one selected directory; recent records are suggestions, not authority.

    An explicit file can be older or finished. Automatic discovery returns only
    unfinished matching records updated within 24 hours, newest first. Neither
    path reads old command text or transfers any prior completion into a run.
    """
    current = time.time() if now is None else now
    recovery_identity(device)  # Reject an unbound target before filesystem work.
    if type(current) not in (int, float) or not math.isfinite(current) or current < 0:
        raise CheckError("Cannot establish recovery record age")
    if explicit_path:
        path = os.path.abspath(os.path.expanduser(os.fspath(explicit_path)))
        directory, explicit_name = str(Path(path).parent), Path(path).name
    else:
        explicit_name = ""

    def inspect():
        descriptor = None
        try:
            descriptor, path, parent = _recovery_open_directory(directory, device, runner.simulated)
            owner = verified_log_owner(parent)
            allowed = {os.geteuid()} | ({owner[0]} if owner is not None else set())
            result = {"records": [], "warnings": [], "truncated": False, "directory": path}
            if explicit_name:
                names = [explicit_name]
            else:
                candidates = []
                with os.scandir(descriptor) as entries:
                    for count, entry in enumerate(entries):
                        if count >= RECOVERY_MAX_ENTRIES:
                            result["truncated"] = True
                            break
                        if not entry.name.endswith(RECOVERY_SUFFIX):
                            continue
                        try:
                            observed = entry.stat(follow_symlinks=False)
                        except OSError:
                            continue  # A vanished optional record is not a target fault.
                        candidates.append((observed.st_mtime_ns, entry.name))
                        if len(candidates) > RECOVERY_MAX_RECORDS:
                            candidates.sort(reverse=True)
                            candidates.pop()
                            result["truncated"] = True
                names = [name for _, name in sorted(candidates, reverse=True)]
            for name in names:
                try:
                    record = _read_recovery_file(descriptor, name, allowed, device, current)
                except Cancelled:
                    raise
                except IdentityConflict:
                    if explicit_name:
                        raise
                    continue
                except (CheckError, OSError, ValueError, TypeError, argparse.ArgumentTypeError) as exc:
                    if explicit_name:
                        raise
                    if len(result["warnings"]) < 8:
                        result["warnings"].append(safe_text(name + ": " + str(exc))[:240])
                    continue
                age = current - record["updated_unix"]
                if not explicit_name and (age > RECOVERY_RECENT_SECONDS or record["status"] == "finished"):
                    continue
                result["records"].append({"record": record, "path": os.path.join(path, name),
                                          "age_seconds": age})
            result["records"].sort(key=lambda item: item["record"]["updated_unix"], reverse=True)
            if len(result["records"]) > 5:
                result["truncated"] = True
                result["records"] = result["records"][:5]
            return result
        except Cancelled:
            raise
        except (CheckError, OSError, ValueError, TypeError, argparse.ArgumentTypeError) as exc:
            return {"error": safe_text(str(exc))[:1024]}
        finally:
            if descriptor is not None:
                os.close(descriptor)
    # A supervisor exception propagates; it is not downgraded to an optional
    # journal error while an owned worker or existing output failure is active.
    if getattr(runner, "blocked_reason", "") or runner.ui.output_failed or runner.ui.log_failed:
        raise CheckError("Recovery discovery cannot bypass failed command/output supervision")
    result = runner.local_io("Checking recorded runs", inspect, timeout=30.0)
    if result.get("error"):
        raise CheckError("Recovery information unavailable: " + result["error"])
    return result


class RecoveryJournal:
    """Optional atomic settings/history sidecar; it never grants execution credit."""
    def __init__(self, log, runner, device, config, now=None):
        self.log, self.runner, self.device = log, runner, device
        self.enabled = bool(log is not None and log.active)
        self.failure_reason = "" if self.enabled else "Recovery unavailable: file logging is off"
        self.path = ""
        self._file_identity = None
        self._sequence = 0
        self._run_id = os.urandom(16).hex()
        self._started = time.time() if now is None else now
        if self.enabled:
            try:
                self._identity = recovery_identity(device)
                self._settings = recovery_settings(config)
                self._policy_digest = config.policy_digest
                self._plan_keys = [step.key for step in build_plan(device, config)]
                self._filename = "disktest-" + self._run_id + RECOVERY_SUFFIX
                self.path = os.path.join(str(Path(log.path).parent), self._filename)
            except (CheckError, ValueError, TypeError, argparse.ArgumentTypeError) as exc:
                self.enabled = False
                self.failure_reason = "Recovery unavailable: " + safe_text(str(exc))

    def checkpoint(self, status="running", stage="", outcome=None, message="", now=None):
        """Sync the primary log first; an auxiliary write failure disables only this journal.

        Errors raised by the existing log or I/O supervisor are not swallowed.
        Expected auxiliary filesystem errors are returned by its supervised
        worker as data, after the worker has exited.
        """
        if (getattr(self.runner, "blocked_reason", "") or self.runner.ui.output_failed
                or self.runner.ui.log_failed or self.log is not None and self.log.failed):
            raise CheckError("Recovery checkpoint cannot bypass failed command/output supervision")
        if not self.enabled:
            return False
        if self.runner.ui.log is not self.log or not self.log.active:
            raise CheckError("Recovery journal lost its active evidence log")
        checkpoint_log(self.runner.ui, self.device, self.runner)
        current = time.time() if now is None else now
        stages = [{"key": row["key"], "status": row["status"], "elapsed": row["elapsed"]}
                  for row in getattr(outcome, "stage_results", ())]
        record = {"schema_version": 1, "document_type": "disktest-settings-recovery",
            "program_version": VERSION, "run_id": self._run_id,
            "started_unix": self._started, "updated_unix": current,
            "identity": self._identity, "settings": self._settings,
            "policy_digest": self._policy_digest, "status": status, "stage": stage,
            "stages": stages, "plan_keys": self._plan_keys,
            "summary": {"verdict": safe_text(getattr(outcome, "verdict", ""))[:1024],
                        "message": safe_text(message)[:1024],
                        "partial_io_unknown": bool(getattr(outcome, "partial_io_unknown", False)),
                        "mutation_attempted": bool(getattr(outcome, "mutation_attempted", False))},
            "log": {"name": self.log.filename, "bytes_synced": self.log.bytes_written}}
        try:
            _validate_recovery_payload(record, self.device, current)
            canonical = json.dumps(record, sort_keys=True, separators=(",", ":"),
                                   ensure_ascii=True, allow_nan=False).encode("ascii")
            raw = (json.dumps({"record": record, "sha256": hashlib.sha256(canonical).hexdigest()},
                              sort_keys=True, ensure_ascii=True, allow_nan=False) + "\n").encode("ascii")
            if len(raw) > RECOVERY_MAX_BYTES:
                raise CheckError("Recovery record exceeded 64KiB")
        except (CheckError, ValueError, TypeError, argparse.ArgumentTypeError) as exc:
            self.enabled = False
            self.failure_reason = "Recovery unavailable: " + safe_text(str(exc))
            return False
        directory = self.log.directory_fd
        expected, owner = self._file_identity, self.log._owner
        self._sequence += 1
        temporary = ".disktest-recovery-" + self._run_id + "-" + str(self._sequence) + ".tmp"
        filename = self._filename

        def write_snapshot():
            descriptor = None
            created_identity = None
            def verify_previous():
                old = os.stat(filename, dir_fd=directory, follow_symlinks=False)
                if (not stat.S_ISREG(old.st_mode) or old.st_nlink != 1
                        or (old.st_dev, old.st_ino) != tuple(expected)
                        or (old.st_uid, old.st_gid) != owner or stat.S_IMODE(old.st_mode) != 0o600):
                    raise CheckError("Recovery destination was replaced, linked or changed")
            try:
                parent = os.fstat(directory)
                if os.readlink("/proc/self/fd/" + str(directory)) != str(Path(self.log.path).parent):
                    raise CheckError("Recovery directory was moved from its selected location")
                if log_directory_guard(directory, parent, self.device, simulated=self.runner.simulated) is False:
                    raise CheckError("Recovery destination is not separate from the target")
                if expected is not None:
                    verify_previous()
                descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL |
                                     os.O_NOFOLLOW | os.O_CLOEXEC, 0o600, dir_fd=directory)
                initial = os.fstat(descriptor)
                created_identity = (initial.st_dev, initial.st_ino)
                os.fchmod(descriptor, 0o600)
                if (initial.st_uid, initial.st_gid) != owner:
                    os.fchown(descriptor, owner[0], owner[1])
                offset = 0
                while offset < len(raw):
                    count = os.write(descriptor, raw[offset:])
                    if type(count) is not int or count <= 0:
                        raise OSError(errno.EIO, "Recovery write made no progress")
                    offset += count
                os.fsync(descriptor)
                current_file = os.fstat(descriptor)
                named_file = os.stat(temporary, dir_fd=directory, follow_symlinks=False)
                if (not stat.S_ISREG(named_file.st_mode) or named_file.st_nlink != 1
                        or (named_file.st_dev, named_file.st_ino) != created_identity
                        or current_file.st_size != len(raw) or (current_file.st_uid, current_file.st_gid) != owner
                        or stat.S_IMODE(current_file.st_mode) != 0o600):
                    raise CheckError("Recovery temporary file changed before publication")
                if expected is None:
                    # A first snapshot can never overwrite an existing name.
                    os.link(temporary, filename, src_dir_fd=directory, dst_dir_fd=directory,
                            follow_symlinks=False)
                    os.unlink(temporary, dir_fd=directory)
                else:
                    verify_previous()
                    os.replace(temporary, filename, src_dir_fd=directory, dst_dir_fd=directory)
                published = os.stat(filename, dir_fd=directory, follow_symlinks=False)
                if (not stat.S_ISREG(published.st_mode) or published.st_nlink != 1
                        or (published.st_dev, published.st_ino) != created_identity):
                    raise CheckError("Recovery snapshot publication could not be verified")
                os.fsync(directory)
                return {"ok": True, "identity": list(created_identity)}
            except Cancelled:
                raise
            except (CheckError, OSError, ValueError) as exc:
                return {"ok": False, "error": safe_text(str(exc))[:1024]}
            finally:
                if descriptor is not None:
                    os.close(descriptor)
                if created_identity is not None:
                    try:
                        remaining = os.stat(temporary, dir_fd=directory, follow_symlinks=False)
                        if (remaining.st_dev, remaining.st_ino) == created_identity:
                            os.unlink(temporary, dir_fd=directory)
                    except OSError:
                        pass
        result = self.runner.local_io("Saving recovery information", write_snapshot,
            timeout=30.0, pass_fds=(directory,))
        if not result.get("ok"):
            self.enabled = False
            self.failure_reason = "Recovery unavailable: " + result.get("error", "snapshot was not confirmed")
            return False
        self._file_identity = tuple(result["identity"])
        return True


# Linux log-destination verification. Reads procfs/sysfs only; never opens a
# block device. The caller supplies the already-held parent directory FD.


def _log_read_kernel(path, limit=65536):
    try:
        with open(str(path), "r", encoding="utf-8", errors="surrogateescape") as stream:
            value = stream.read(limit + 1)
    except (OSError, ValueError) as exc:
        raise CheckError("Cannot establish log backing from %s: %s" % (path, exc))
    if len(value) > limit:
        raise CheckError("Log backing evidence exceeds its bounded input limit: %s" % path)
    return value


def _log_optional_kernel(path):
    try:
        os.stat(str(path))
    except FileNotFoundError:
        return None
    except OSError as exc:
        raise CheckError("Cannot inspect log backing evidence %s: %s" % (path, exc))
    return _log_read_kernel(path, 4096).strip()


def _log_entries(path, limit=4096):
    try:
        result = []
        with os.scandir(str(path)) as entries:
            for entry in entries:
                if len(result) >= limit:
                    raise CheckError("Log backing topology exceeds its inspection limit: %s" % path)
                result.append(entry.name)
        return sorted(result)
    except OSError as exc:
        raise CheckError("Cannot enumerate log backing topology %s: %s" % (path, exc))


def _log_unescape_mount(value):
    """Decode exactly the four escapes emitted for proc mount path fields."""
    escapes = {"040": " ", "011": "\t", "012": "\n", "134": "\\"}
    if re.search(r"\\(?!040|011|012|134)", value):
        raise CheckError("Unrecognized escape in log mount evidence")
    return re.sub(r"\\(040|011|012|134)", lambda match: escapes[match.group(1)], value)


def _log_mount_records(text):
    records = {}
    for line in text.splitlines():
        fields = line.split()
        try:
            separator = fields.index("-")
        except ValueError:
            raise CheckError("Malformed mountinfo while checking log destination")
        if (separator < 6 or len(fields) != separator + 4
                or not re.fullmatch(r"[0-9]+", fields[0])
                or not re.fullmatch(r"[0-9]+", fields[1])
                or not re.fullmatch(r"[0-9]+:[0-9]+", fields[2])):
            raise CheckError("Malformed mountinfo while checking log destination")
        mount_id = int(fields[0])
        root, point = (_log_unescape_mount(fields[index]) for index in (3, 4))
        if (mount_id <= 0 or mount_id in records or not root.startswith("/")
                or not point.startswith("/") or "\0" in root + point
                or os.path.normpath(point) != point):
            raise CheckError("Ambiguous mountinfo while checking log destination")
        records[mount_id] = {
            "mount_id": mount_id, "major_minor": fields[2], "root": root,
            "mountpoint": point, "fstype": fields[separator + 1],
            "options": fields[5].split(",") + fields[separator + 3].split(","),
        }
    return records


def _log_fd_mount(parent_fd, parent_stat, proc_root):
    base = Path(proc_root) / "self"
    info = _log_read_kernel(base / "fdinfo" / str(parent_fd))
    ids = re.findall(r"^mnt_id:\s*([0-9]+)\s*$", info, re.MULTILINE)
    if len(ids) != 1:
        raise CheckError("Held log directory has no unique kernel mount ID")
    mount_id = int(ids[0])
    records = _log_mount_records(_log_read_kernel(base / "mountinfo", 16 * 1024 * 1024))
    if mount_id not in records:
        raise CheckError("Held log directory mount is absent or changed; select another destination")
    record = records[mount_id]
    major_minor = "%s:%s" % (os.major(parent_stat.st_dev), os.minor(parent_stat.st_dev))
    if record["major_minor"] != major_minor:
        raise CheckError("Held log directory and mount backing disagree")
    try:
        actual = os.readlink(str(base / "fd" / str(parent_fd)))
    except OSError as exc:
        raise CheckError("Cannot resolve the held log directory: %s" % exc)
    if (not actual.startswith("/") or actual.endswith(" (deleted)")
            or os.path.normpath(actual) != actual
            or os.path.commonpath((actual, record["mountpoint"])) != record["mountpoint"]):
        raise CheckError("Held log directory path cannot be matched to its mount")
    if "ro" in record["options"]:
        raise CheckError("Log destination filesystem is read-only")
    return record


def _log_block_node(major_minor, sys_root):
    if not isinstance(major_minor, str) or not re.fullmatch(r"[0-9]{1,10}:[0-9]{1,10}", major_minor):
        raise CheckError("No valid kernel block identity for log backing comparison")
    root = Path(sys_root).resolve()
    try:
        node = (root / "dev" / "block" / major_minor).resolve(strict=True)
        node.relative_to(root / "devices")
        subsystem = (node / "subsystem").resolve(strict=True).name
    except (OSError, RuntimeError, ValueError) as exc:
        raise CheckError("Unresolved block backing %s: %s" % (major_minor, exc))
    if subsystem != "block" or _log_read_kernel(node / "dev", 4096).strip() != major_minor:
        raise CheckError("Kernel block identity changed while checking log destination")
    return node


def _log_block_backing(major_minor, sys_root="/sys"):
    """Physical identities exposed by Linux, including partitions and dm/md.

    Unknown virtual leaves (loop, network block, etc.) are not independent disks.
    WWIDs catch visible aliases; NVMe namespaces share a controller identity.
    Hardware-hidden sharing cannot be proved from Linux and remains a boundary.
    """
    root = Path(sys_root).resolve()
    cache, visiting = {}, set()

    def walk(number):
        if number in cache:
            return cache[number]
        if number in visiting or len(visiting) >= 64 or len(cache) >= 4096:
            raise CheckError("Cyclic or excessive log backing dependencies")
        visiting.add(number)
        node = _log_block_node(number, root)
        partition = _log_optional_kernel(node / "partition")
        if partition is not None:
            if not re.fullmatch(r"[1-9][0-9]*", partition):
                raise CheckError("Invalid partition identity in log backing topology")
            parent_number = None
            for ancestor in node.parents:
                if ancestor == root / "devices" or ancestor == root:
                    break
                subsystem = ancestor / "subsystem"
                if (subsystem.is_symlink() and subsystem.resolve().name == "block"
                        and (ancestor / "dev").is_file()):
                    parent_number = _log_read_kernel(ancestor / "dev", 4096).strip()
                    if _log_block_node(parent_number, root) != ancestor:
                        raise CheckError("Partition parent changed during log safety check")
                    break
            if not parent_number:
                raise CheckError("Partition has no proven whole-disk parent for log safety")
            result = walk(parent_number)
        else:
            slave_names = _log_entries(node / "slaves")
            virtual = (root / "devices" / "virtual") in node.parents
            if virtual and not re.fullmatch(r"(?:dm-[0-9]+|md[0-9]+)", node.name):
                raise CheckError("Unresolved virtual block backing for log destination: " + node.name)
            if slave_names:
                result = set()
                for name in slave_names:
                    child = (node / "slaves" / name).resolve(strict=True)
                    child_number = _log_read_kernel(child / "dev", 4096).strip()
                    if child != _log_block_node(child_number, root):
                        raise CheckError("Block slave changed during log safety check")
                    result.update(walk(child_number))
            else:
                if virtual:
                    raise CheckError("Virtual block device has no proven physical slaves: " + node.name)
                result = {"block:" + number, "path:" + str(node)}
                for attribute in (node / "wwid", node / "device" / "wwid"):
                    wwid = _log_optional_kernel(attribute)
                    if wwid:
                        result.add("wwid:" + wwid.lower())
                if re.fullmatch(r"nvme[0-9]+(?:c[0-9]+)?n[0-9]+", node.name):
                    controllers = []
                    for ancestor in node.parents:
                        if ancestor == root / "devices" or ancestor == root:
                            break
                        subsystem = ancestor / "subsystem"
                        if (re.fullmatch(r"nvme[0-9]+", ancestor.name)
                                and subsystem.is_symlink() and subsystem.resolve().name == "nvme"):
                            controllers.append(ancestor)
                    if len(controllers) != 1:
                        raise CheckError("NVMe physical-controller backing cannot be established for log safety")
                    result.add("nvme-controller:" + str(controllers[0]))
        visiting.remove(number)
        cache[number] = set(result)
        return cache[number]

    try:
        return walk(major_minor)
    except (OSError, RuntimeError, ValueError) as exc:
        raise CheckError("Cannot complete log block backing inspection: %s" % exc)


def _log_target_backing(device, sys_root):
    generic = (getattr(device, "peripheral", "disk") == "generic"
               or bool(getattr(device, "sg", "")) and device.sg == device.path)
    if not generic:
        node = _log_block_node(getattr(device, "major_minor", ""), sys_root)
        if getattr(device, "sys_path", "") and node != Path(device.sys_path).resolve():
            raise CheckError("Selected disk identity changed before log creation")
        return _log_block_backing(device.major_minor, sys_root)
    root = Path(sys_root).resolve()
    number = getattr(device, "major_minor", "")
    if not re.fullmatch(r"[0-9]{1,10}:[0-9]{1,10}", number):
        raise CheckError("Generic disk has no valid character-device mapping for log safety")
    try:
        endpoint = (root / "dev" / "char" / number).resolve(strict=True)
        endpoint.relative_to(root / "devices")
        if _log_read_kernel(endpoint / "dev", 4096).strip() != number:
            raise CheckError("Generic disk identity changed before log creation")
        scsi = (endpoint / "device").resolve(strict=True)
        scsi.relative_to(root / "devices")
        if not getattr(device, "sys_path", "") or scsi != Path(device.sys_path).resolve():
            raise CheckError("Generic disk SCSI mapping changed before log creation")
        children = _log_entries(scsi / "block")
        if not children:
            raise CheckError("Generic disk has no exposed block endpoint; disk-backed log independence is unproved")
        result = set()
        for name in children:
            node = (scsi / "block" / name).resolve(strict=True)
            child_number = _log_read_kernel(node / "dev", 4096).strip()
            if node != _log_block_node(child_number, root):
                raise CheckError("Generic-to-block mapping changed before log creation")
            result.update(_log_block_backing(child_number, root))
        return result
    except (OSError, RuntimeError, ValueError) as exc:
        raise CheckError("Generic disk backing cannot be proved for this log destination: %s" % exc)


def _log_ext_journal_backing(filesystem_number, sys_root, proc_root):
    """Conservatively include every visible JBD2 journal, including externals.

    ext4 mountinfo omits the external-journal device. A named internal journal
    can be mapped through its '-<inode>' suffix; an external journal uses only
    the device name. Unknown/ambiguous entries are a hold, never ignored.
    """
    root = Path(sys_root).resolve()
    filesystem_node = _log_block_node(filesystem_number, root)
    task = _log_optional_kernel(root / "fs" / "ext4" / filesystem_node.name / "journal_task")
    if task == "<none>":
        return set()
    if task is not None and not re.fullmatch(r"[1-9][0-9]*", task):
        raise CheckError("Log filesystem journal status is not established")
    journals = _log_entries(Path(proc_root) / "fs" / "jbd2")
    if not journals:
        raise CheckError("No visible JBD2 journal evidence for the log filesystem")
    blocks = {}
    for number in _log_entries(root / "dev" / "block"):
        node = _log_block_node(number, root)
        blocks.setdefault(node.name, []).append(number)
    backing = set()
    for journal in journals:
        candidates = []
        for name, numbers in blocks.items():
            if journal == name or (journal.startswith(name + "-")
                                   and journal[len(name) + 1:].isdigit()):
                candidates.extend(numbers)
        if len(candidates) != 1:
            raise CheckError("JBD2 journal backing is unresolved or ambiguous: " + journal)
        backing.update(_log_block_backing(candidates[0], root))
    return backing


def log_directory_guard(parent_fd, parent_stat, device, simulated=False,
                        sys_root="/sys", proc_root="/proc"):
    """Reject a log destination that can write to the selected physical disk.

    Call before file creation and again before preflight/target reselection.
    The held FD and its mount ID establish the actual filesystem, including bind
    mounts. Unresolved backing is a hold. Simulations only bypass real topology.
    Results describe the checked mount; tmpfs/ramfs logs are volatile.
    """
    try:
        actual = os.fstat(parent_fd)
    except OSError as exc:
        raise CheckError("Cannot inspect held log directory: %s" % exc)
    if (not stat.S_ISDIR(actual.st_mode) or not stat.S_ISDIR(parent_stat.st_mode)
            or (actual.st_dev, actual.st_ino) != (parent_stat.st_dev, parent_stat.st_ino)):
        raise CheckError("Held log destination is not the verified directory")
    if simulated:
        return {"fstype": "simulation", "volatile": False, "backing": ()}
    record = _log_fd_mount(parent_fd, actual, proc_root)
    fs = record["fstype"]
    if os.major(actual.st_dev) == 0:
        if fs not in ("tmpfs", "ramfs"):
            raise CheckError("Log filesystem %s has unresolved backing; use an independent local disk or tmpfs" % fs)
        return {"fstype": fs, "volatile": True, "backing": (), "mount_id": record["mount_id"]}
    if fs not in ("ext2", "ext3", "ext4", "xfs", "vfat", "msdos", "exfat", "ntfs3"):
        raise CheckError("Log filesystem %s is not supported by the backing safety check" % fs)
    external_keys = {"logdev", "rtdev", "journal_dev", "journal_path"}
    if any(option.split("=", 1)[0] in external_keys for option in record["options"]):
        raise CheckError("Log filesystem declares an external journal/log/realtime device; select another destination")
    target = _log_target_backing(device, sys_root) if device is not None else set()
    backing = _log_block_backing(record["major_minor"], sys_root)
    if fs in ("ext3", "ext4"):
        backing.update(_log_ext_journal_backing(record["major_minor"], sys_root, proc_root))
    if not backing or device is not None and not target:
        raise CheckError("Physical backing of the log destination and selected disk was not established")
    if target.intersection(backing):
        raise CheckError("Log destination shares physical backing with the selected test disk; choose another disk")
    # Re-read mount association after topology inspection. An unmount/overmount
    # must not turn a previous successful lookup into permission to create.
    again = _log_fd_mount(parent_fd, os.fstat(parent_fd), proc_root)
    if again != record:
        raise CheckError("Log mount changed during its safety check")
    return {"fstype": fs, "volatile": False, "backing": tuple(sorted(backing)),
            "mount_id": record["mount_id"], "protected_before_target": device is None}


def verified_log_owner(parent_stat, environ=None, euid=None, pwd_lookup=None):
    """Return a strictly verified sudo caller owner; otherwise retain EUID owner.

    This does not grant permission or validate a directory path. EvidenceLog
    applies the result only to its newly and exclusively created regular file.
    """
    if euid is None:
        euid = os.geteuid()
    if euid != 0:
        return None
    environ = os.environ if environ is None else environ
    uid_text, gid_text, user = (environ.get(key, "") for key in ("SUDO_UID", "SUDO_GID", "SUDO_USER"))
    if (not isinstance(uid_text, str) or not isinstance(gid_text, str)
            or not re.fullmatch(r"[0-9]{1,10}", uid_text)
            or not re.fullmatch(r"[0-9]{1,10}", gid_text)
            or not isinstance(user, str) or not user):
        return None
    uid, gid = int(uid_text), int(gid_text)
    if not (0 < uid < 2 ** 32 - 1 and 0 < gid < 2 ** 32 - 1) or parent_stat.st_uid != uid:
        return None
    if pwd_lookup is None:
        import pwd
        pwd_lookup = pwd.getpwuid
    try:
        account = pwd_lookup(uid)
    except (KeyError, OSError, OverflowError, ValueError):
        return None
    if account.pw_uid != uid or account.pw_gid != gid or account.pw_name != user:
        return None
    return uid, gid



def size_text(n):
    return "%s B (%.3f GiB)" % (format(int(n), ","), int(n) / GIB)


def parse_size(value):
    m = re.fullmatch(r"\s*(\d+)\s*(B|KiB|MiB|GiB|TiB)?\s*", str(value), re.I)
    if not m:
        raise argparse.ArgumentTypeError("Use integer bytes or KiB/MiB/GiB/TiB; no fractional sizes")
    n = int(m.group(1)) * {None: 1, "b": 1, "kib": 1024, "mib": MIB,
                          "gib": GIB, "tib": 1024 ** 4}[(m.group(2) or "b").lower()]
    if n <= 0 or n > 2 ** 63 - 1:
        raise argparse.ArgumentTypeError("Size must be between 1 and 2^63-1 bytes")
    return n


def progress_text(done, total, elapsed=None):
    """Presentation-only average-rate ETA; byte totals remain exact integers."""
    bounded = max(0, min(done, total))
    fraction = bounded / total if total else 0.0
    filled = int(fraction * 24)
    bar = "[" + "#" * filled + "-" * (24 - filled) + "]"
    eta = "unknown"
    if elapsed is not None and elapsed > 0 and done > 0:
        seconds = max(0, int((total - bounded) * elapsed / done))
        eta = "~%02d:%02d:%02d at observed average rate" % (seconds // 3600, seconds // 60 % 60, seconds % 60)
    return "%s %6.2f%% (%s/%s); ETA %s" % (bar, 100 * fraction, done, total, eta)


def nvme_selftest_capability(identify, device):
    """Return explicit Device Self-test support from identity-matched OACS bit 4.

    Reference: libnvme src/nvme/types.h, nvme_id_ctrl_oacs,
    NVME_CTRL_OACS_DSTS_SHIFT=4. Missing/invalid data is never unsupported.
    """
    if not isinstance(identify, dict):
        raise CheckError("NVMe Identify Controller response is not an object")
    for key, observed in (("sn", device.serial), ("mn", device.model)):
        value = identify.get(key)
        if not isinstance(value, str) or not value.strip() or not observed:
            raise CheckError("NVMe capability requires a reported and previously audited " + key)
        if " ".join(value.split()) != " ".join(observed.split()):
            raise IdentityConflict("NVMe Identify Controller %s conflicts with the audited target" % key)
    if "fr" in identify:
        revision = identify["fr"]
        if not isinstance(revision, str) or not revision.strip():
            raise CheckError("Malformed NVMe Identify Controller firmware revision")
        if device.firmware and revision.strip() != device.firmware.strip():
            raise IdentityConflict("NVMe Identify Controller firmware conflicts with the audited target")
    oacs = exact_int(identify.get("oacs"))
    if oacs is None or oacs > 0xffff:
        raise CheckError("NVMe OACS must be an exact unsigned 16-bit JSON integer")
    return bool(oacs & (1 << 4))



def selftest_percent(obj, protocol):
    try:
        if protocol == "ata":
            remaining = obj.get("ata_smart_data", {}).get("self_test", {}).get("status", {}).get("remaining_percent")
            if exact_int(remaining) is not None and remaining <= 100:
                return 100 - remaining
        elif protocol == "nvme":
            complete = obj.get("nvme_self_test_log", {}).get("current_self_test_completion_percent")
            if exact_int(complete) is not None and complete <= 100:
                return complete
        elif protocol == "scsi":
            for line in obj.get("smartctl", {}).get("output", []):
                match = re.search(r"Self-test execution status:.*?(\d+)% of test remaining", str(line))
                if match and int(match.group(1)) <= 100:
                    return 100 - int(match.group(1))
    except (AttributeError, TypeError, ValueError):
        pass
    return None


def display_cells(value):
    """Conservative terminal cells, without a third-party width dependency."""
    count = 0
    for char in str(value):
        if unicodedata.combining(char):
            continue
        count += 2 if unicodedata.east_asian_width(char) in ("W", "F") else 1
    return count


def clip_cells(value, width):
    result, used = [], 0
    for char in str(value):
        cells = 0 if unicodedata.combining(char) else 2 if unicodedata.east_asian_width(char) in ("W", "F") else 1
        if used + cells > max(0, width):
            break
        result.append(char)
        used += cells
    return "".join(result)


def wrap_cells(value, width, initial_indent="", subsequent_indent=""):
    """Wrap whitespace-normalized prose in linear character work.

    A glyph wider than the available row is emitted intact; width is never a
    reason to discard a character. Indents are caller-owned and may themselves
    exceed the requested width. Commands use their separate exact renderer.
    """
    width = max(1, width)
    result, line = [], initial_indent
    prefix = initial_indent
    prefix_width = display_cells(prefix)
    continuation_width = display_cells(subsequent_indent)
    used = prefix_width
    for word in str(value).split():
        cells = [0 if unicodedata.combining(char) else
                 2 if unicodedata.east_asian_width(char) in ("W", "F") else 1
                 for char in word]
        word_width = sum(cells)
        separator = " " if used > prefix_width else ""
        if used + len(separator) + word_width <= width:
            line += separator + word
            used += len(separator) + word_width
            continue
        if line != prefix:
            result.append(line)
            prefix, prefix_width = subsequent_indent, continuation_width
            line, used = prefix, prefix_width
        start = 0
        while prefix_width + word_width > width:
            room = max(1, width - prefix_width)
            end, taken = start, 0
            while end < len(word) and taken + cells[end] <= room:
                taken += cells[end]
                end += 1
            if end == start:
                end, taken = start + 1, cells[start]
            result.append(prefix + word[start:end])
            start, word_width = end, word_width - taken
            prefix, prefix_width = subsequent_indent, continuation_width
            line, used = prefix, prefix_width
            if start == len(word):
                break
        line += word[start:]
        used += word_width
    if line != prefix or not result:
        result.append(line)
    return result


def compact_transfer(done, total, elapsed, width, label="Transfer"):
    def amount(value):
        for unit, divisor in (("TiB", 1024 ** 4), ("GiB", 1024 ** 3), ("MiB", 1024 ** 2), ("KiB", 1024)):
            if value >= divisor:
                return ("%.2f" % (value / divisor)).rstrip("0").rstrip(".") + unit
        return str(value) + "B"
    def duration(seconds):
        seconds = max(0, int(seconds))
        if seconds >= 3600:
            return "%dh%02dm" % (seconds // 3600, seconds // 60 % 60)
        return "%dm%02ds" % (seconds // 60, seconds % 60)
    bounded = max(0, min(done, total))
    fraction = bounded / total if total else 0.0
    valid_time = isinstance(elapsed, (int, float)) and math.isfinite(elapsed) and elapsed > 0
    eta = "?" if not valid_time or done <= 0 else "~" + duration((total - bounded) * elapsed / done)
    percent = "%5.1f%%" % (fraction * 100)
    sizes = amount(done) + "/" + amount(total)
    rate = amount(int(done / elapsed)) + "/s" if valid_time and done > 0 else "rate ?"
    bar_size = 16 if width >= 100 else 10
    filled = int(fraction * bar_size)
    bar = "[" + "#" * filled + "-" * (bar_size - filled) + "]"
    candidates = (
        "%s %s %s %s %s ETA %s | %s elapsed" % (label, bar, percent, sizes, rate, eta, duration(elapsed) if valid_time else "?"),
        "%s %s %s %s %s ETA %s" % (label, bar, percent, sizes, rate, eta),
        "%s %s %s %s ETA %s" % (label, percent, sizes, rate, eta),
        "%s %s ETA %s" % (percent, sizes, eta),
        "%s ETA %s" % (percent, eta),
    )
    return next((item for item in candidates if display_cells(item) <= width), clip_cells(candidates[-1], width))


# ANSI SGR roles are presentation only. Keep default foreground for important
# values so the user's light/dark terminal palette remains authoritative.
# Reference: https://invisible-island.net/xterm/ctlseqs/ctlseqs.html (SGR).
UI_PALETTE = {
    "normal": "", "strong": "1", "section": "1;36", "command": "1;36",
    "success": "1;32", "warning": "1;33", "danger": "1;31",
    "recovery": "1;35", "activity": "1;36", "secondary": "2",
}
UI_LEVEL_ROLES = {"PASS": "success", "WARN": "warning", "FAIL": "danger",
                  "STEP": "strong", "RECOVERY": "recovery", "WAIT": "activity"}
UI_STATE_ROLES = {"ON": "strong", "AUTO": "strong", "REQUIRED": "strong",
                  "OFF": "secondary", "UNSUPPORTED": "warning", "PROHIBITED": "danger",
                  "BLOCKED": "warning", "AVAILABLE": "strong", "RESOLVED": "success",
                  "COMPLETE": "success", "PASS": "success", "FAILED": "danger",
                  "SKIPPED": "warning", "INCOMPLETE": "warning", "RUNNING": "activity"}
DISPLAY_MAX_COLUMNS = 100
NORMAL_NATIVE_LINES = 8


@dataclass(frozen=True)
class UIAction:
    """A displayed action identifier, never an execution capability."""
    key: str
    label: str
    mnemonic: str = ""
    aliases: Tuple[str, ...] = ()


@dataclass(frozen=True)
class UIPanel:
    """One question projected into either keyboard or line interaction."""
    label: str
    actions: Tuple[UIAction, ...] = ()
    default: str = ""
    escape: str = "back"
    show_choices: bool = True
    input_hint: str = ""


@dataclass(frozen=True)
class InputEvent:
    kind: str
    text: str = ""


class TerminalInputDecoder:
    """Bounded byte decoder; partial escape/UTF-8 bytes never become Yes.

    This distinguishes advertised bracketed paste. Unbracketed paste cannot
    universally be distinguished from typing, so fresh input generations and
    protected defaults remain necessary independent boundaries.
    """
    ESCAPE_WAIT = 0.20
    UTF8_WAIT = 0.50
    PASTE_WAIT = 3.0
    LIMIT = 8192
    KEYS = {
        b'\x1b[A': 'previous', b'\x1b[B': 'next', b'\x1b[C': 'next', b'\x1b[D': 'previous',
        b'\x1bOA': 'previous', b'\x1bOB': 'next', b'\x1bOC': 'next', b'\x1bOD': 'previous',
        b'\x1b[Z': 'previous', b'\x1b[H': 'home', b'\x1b[F': 'end',
        b'\x1bOH': 'home', b'\x1bOF': 'end', b'\x1b[1~': 'home', b'\x1b[4~': 'end',
        b'\x1b[3~': 'delete',
    }

    def __init__(self):
        self.clear()

    def clear(self):
        self.pending = b''
        self.since = None
        self.pasting = False
        self.paste_rejected = False
        self.last_cr = False

    def feed(self, data=b'', now=None):
        now = time.monotonic() if now is None else now
        if data and not self.pending:
            self.since = now
        self.pending += data
        events = []
        while self.pending or self.pasting:
            age = now - (self.since if self.since is not None else now)
            if self.pasting:
                end = self.pending.find(b'\x1b[201~')
                if end >= 0:
                    if not self.paste_rejected:
                        events.append(InputEvent('paste', self.pending[:end].decode('utf-8', 'replace')))
                    self.pending = self.pending[end + 6:]
                    self.pasting = self.paste_rejected = False
                    self.since = now
                    continue
                if len(self.pending) > self.LIMIT:
                    self.pending = self.pending[-5:]
                    self.paste_rejected = True
                    events.append(InputEvent('discard', 'Paste exceeds the input limit'))
                if age >= self.PASTE_WAIT:
                    self.clear()
                    events.append(InputEvent('discard', 'Incomplete paste discarded'))
                break
            if self.pending.startswith(b'\x1b[200~'):
                self.pending = self.pending[6:]
                self.pasting = True
                self.since = now
                continue
            if len(self.pending) > self.LIMIT:
                self.clear()
                events.append(InputEvent('discard', 'Queued input exceeds the input limit'))
                break
            if self.pending.startswith(b'\x1b'):
                matched = next((key for key in self.KEYS if self.pending.startswith(key)), None)
                if matched:
                    events.append(InputEvent(self.KEYS[matched]))
                    self.pending = self.pending[len(matched):]
                    self.since = now
                    continue
                prefixes = tuple(self.KEYS) + (b'\x1b[200~', b'\x1b[201~')
                if any(key.startswith(self.pending) for key in prefixes) and age < self.ESCAPE_WAIT:
                    break
                if self.pending == b'\x1b':
                    events.append(InputEvent('escape'))
                    self.pending = b''
                elif self.pending.startswith(b'\x1b['):
                    final = next((index for index in range(2, len(self.pending))
                                  if 0x40 <= self.pending[index] <= 0x7e), None)
                    if final is None and age < self.ESCAPE_WAIT and len(self.pending) < 64:
                        break
                    self.pending = self.pending[final + 1:] if final is not None else b''
                    events.append(InputEvent('discard', 'Unsupported or incomplete key sequence'))
                else:
                    count = 3 if self.pending.startswith(b'\x1bO') else 2
                    if len(self.pending) < count and age < self.ESCAPE_WAIT:
                        break
                    self.pending = self.pending[count:]
                    events.append(InputEvent('discard', 'Unsupported key sequence'))
                self.since = now
                continue
            byte = self.pending[0]
            if byte < 128:
                self.pending = self.pending[1:]
                if byte == 10 and self.last_cr:
                    self.last_cr = False
                    continue
                self.last_cr = byte == 13
                if byte in (10, 13):
                    events.append(InputEvent('enter'))
                elif byte == 9:
                    events.append(InputEvent('next'))
                elif byte in (8, 127):
                    events.append(InputEvent('backspace'))
                elif byte == 21:
                    events.append(InputEvent('clear'))
                elif byte == 3:
                    events.append(InputEvent('interrupt'))
                elif byte == 4:
                    events.append(InputEvent('eof'))
                elif byte >= 32:
                    events.append(InputEvent('text', chr(byte)))
                self.since = now
                continue
            length = 2 if 0xc2 <= byte <= 0xdf else 3 if 0xe0 <= byte <= 0xef else 4 if 0xf0 <= byte <= 0xf4 else 1
            if len(self.pending) < length and age < self.UTF8_WAIT:
                break
            try:
                text = self.pending[:length].decode('utf-8', 'strict')
                if len(self.pending) < length:
                    raise UnicodeError('Incomplete UTF-8')
            except UnicodeError:
                events.append(InputEvent('discard', 'Invalid or incomplete UTF-8 input'))
                self.pending = self.pending[length:]
            else:
                events.append(InputEvent('text', text))
                self.pending = self.pending[length:]
            self.since = now
        if not self.pending and not self.pasting:
            self.since = None
        return events


class ControlInput:
    """Own a prompt's terminal mode and translate bytes into semantic choices.

    Runner may feed bytes from its own selector; this class never owns a
    process, grants authority, or blocks in feed/poll. Each reset starts a new
    input generation with a safe default and discards old queued responses.
    """
    def __init__(self, ui, panel, fd, keyboard):
        self.ui, self.fd, self.keyboard = ui, fd, keyboard
        self.saved_termios = None
        self.closed = False
        self.rows = 0
        self.size = None
        self.decoder = TerminalInputDecoder()
        self.line_buffer = b''
        try:
            if keyboard:
                self.saved_termios = termios.tcgetattr(fd)
                mode = copy.deepcopy(self.saved_termios)
                mode[0] &= ~(termios.ICRNL | termios.INLCR | termios.IGNCR | termios.IXON)
                mode[3] &= ~(termios.ICANON | termios.ECHO)
                mode[6][termios.VMIN], mode[6][termios.VTIME] = 1, 0
                # Ctrl+C remains a signal. Suspend is not an untracked escape
                # from the terminal restoration/worker-custody boundary.
                mode[6][termios.VSUSP] = b'\x00'
                termios.tcsetattr(fd, termios.TCSANOW, mode)
                ui._emit('\x1b[?2004h')
            ui._control = self
            self.reset(panel.label, panel.actions, panel.default, panel.escape, panel.show_choices, panel.input_hint)
        except BaseException:
            self.close()
            raise

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        self.close()

    def reset(self, label, choices, default='no', escape='back', show_choices=True, input_hint=''):
        self.end_region()
        self.panel = self.ui.panel(label, choices, default, escape, show_choices, input_hint)
        self.decoder.clear()
        self.line_buffer = b''
        self.text, self.cursor = '', 0
        keys = [action.key for action in self.panel.actions]
        self.focus = keys.index(default) if default in keys else 0
        self.notice = ''
        self.ui._input_generation += 1
        self.generation = self.ui._input_generation
        try:
            termios.tcflush(self.fd, termios.TCIFLUSH)
        except (OSError, termios.error):
            pass
        self.render()

    def end_region(self):
        if self.rows:
            self.ui._emit('\n')
        self.rows = 0

    def render(self):
        if self.closed:
            return
        if self.ui._progress_active:
            self.ui.finish_progress()
        self.ui._refresh_terminal()
        if not self.keyboard:
            if not self.rows:
                if self.panel.input_hint:
                    self.ui.text(self.panel.input_hint, role='secondary')
                if self.panel.show_choices and self.panel.actions:
                    self.ui.text(self.ui.choice_text(self.panel), role='strong')
                prompt = self.ui.prompt_text(self.panel)
                rows = wrap_cells(safe_text(prompt), self.ui.width)
                if display_cells(rows[-1]) < self.ui.width:
                    rows[-1] += ' '
                self.ui._emit(self.ui._role('\n'.join(rows), 'section'))
                self.rows = 1
            return
        width = self.ui.width
        rows = []
        escape = ('stay here' if self.panel.escape == 'stay' else
                  'No' if self.panel.escape == 'no' else 'Back')
        if self.notice:
            rows.extend(wrap_cells(self.notice, width))
        if self.panel.actions:
            help_line = 'Arrows/Tab: focus | Enter: select | Esc: ' + escape
            rows.extend(wrap_cells(help_line, width))
            if self.panel.show_choices:
                rows.extend(wrap_cells(safe_text(self.ui.choice_text(self.panel, self.focus)), width))
            selected = self.panel.actions[self.focus].key
        else:
            rows.extend(wrap_cells('Enter: accept | Esc: ' + escape, width))
            selected = self.panel.default
        if self.panel.input_hint:
            rows.extend(wrap_cells(safe_text(self.panel.input_hint), width))
        rows.extend(wrap_cells(safe_text(self.ui.prompt_text(self.panel, selected) + self.text), width))
        if not self.text and display_cells(rows[-1]) < width:
            rows[-1] += ' '
        size = (width, self.ui.height)
        if self.rows and self.size != size:
            # Reflow makes old cursor coordinates unreliable. Retain history
            # and begin a new owned region, never clear the terminal screen.
            self.end_region()
        old_rows = self.rows
        if old_rows:
            self.ui._emit('\r' + '\x1b[1A' * (old_rows - 1))
        total = max(old_rows, len(rows))
        for index in range(total):
            self.ui._emit('\r\x1b[2K' + (rows[index] if index < len(rows) else '') + ('\n' if index + 1 < total else ''))
        if total > len(rows):
            self.ui._emit('\x1b[1A' * (total - len(rows)))
        self.rows, self.size = len(rows), size

    def _lookup(self, value):
        value = value.lower()
        return next((action.key for action in self.panel.actions
                     if value in (action.key.lower(), action.label.lower(), action.mnemonic.lower()) + action.aliases and value), None)

    def _discard(self, message):
        self.text, self.cursor = '', 0
        keys = [action.key for action in self.panel.actions]
        self.focus = keys.index(self.panel.default) if self.panel.default in keys else 0
        self.notice = message + '; choose again.'
        self.render()

    def feed(self, data, now=None):
        if self.closed or self.generation != self.ui._input_generation:
            return None
        if not self.keyboard:
            self.line_buffer = (self.line_buffer + data)[-TerminalInputDecoder.LIMIT:]
            if b'\n' not in self.line_buffer:
                return None
            answer, tail = self.line_buffer.split(b'\n', 1)
            self.line_buffer = b''
            if b'\n' in tail or b'\x1b[200~' in answer:
                self.end_region()
                self.ui.text('Queued or pasted choices discarded; enter one fresh response.', role='warning')
                self.render()
                return None
            self.end_region()
            value = answer.decode('utf-8', 'replace').strip()
            matched = self._lookup(value)
            return matched if matched is not None else value
        events = self.decoder.feed(data, now)
        if sum(event.kind == 'enter' for event in events) > 1:
            self.decoder.clear()
            self._discard('Multiple queued submissions discarded')
            return None
        pasted = any(event.kind == 'paste' for event in events)
        for event in events:
            kind = event.kind
            if kind == 'interrupt':
                raise KeyboardInterrupt()
            if kind == 'eof':
                raise EOFError()
            if kind == 'escape':
                self.end_region()
                return '\x1b'
            if kind == 'enter':
                if pasted:
                    continue
                value = (self._lookup(self.text) or self.text) if self.text else (self.panel.actions[self.focus].key if self.panel.actions else self.panel.default)
                self.decoder.clear()
                self.end_region()
                return value
            if kind == 'paste':
                if self.panel.actions:
                    self._discard('Pasted text cannot select an action')
                else:
                    clean = ''.join(char for char in event.text if char.isprintable())
                    self.text = (self.text[:self.cursor] + clean + self.text[self.cursor:])[:TerminalInputDecoder.LIMIT]
                    self.cursor = min(len(self.text), self.cursor + len(clean))
                continue
            if kind == 'discard':
                self._discard(event.text)
                self.decoder.clear()
                return None
            if kind in ('next', 'previous') and self.panel.actions:
                self.focus = (self.focus + (1 if kind == 'next' else -1)) % len(self.panel.actions)
                self.text, self.cursor = '', 0
                self.notice = ''
            elif kind == 'text':
                self.text = (self.text[:self.cursor] + event.text + self.text[self.cursor:])[:TerminalInputDecoder.LIMIT]
                self.cursor = min(len(self.text), self.cursor + len(event.text))
                match = self._lookup(self.text)
                if match:
                    self.focus = next(index for index, action in enumerate(self.panel.actions) if action.key == match)
                self.notice = ''
            elif kind == 'backspace' and self.cursor:
                self.text = self.text[:self.cursor - 1] + self.text[self.cursor:]
                self.cursor -= 1
            elif kind == 'clear':
                self.text, self.cursor = '', 0
            elif kind == 'home':
                self.cursor = 0
            elif kind == 'end':
                self.cursor = len(self.text)
            elif kind == 'delete':
                self.text = self.text[:self.cursor] + self.text[self.cursor + 1:]
        if events or not self.rows or self.size != (self.ui.width, self.ui.height):
            self.render()
        return None

    def poll(self, now=None):
        self.ui._refresh_terminal()
        if not self.rows:
            self.render()
        return self.feed(b'', now)

    def read(self):
        with selectors.DefaultSelector() as selector:
            selector.register(self.fd, selectors.EVENT_READ)
            while True:
                for _key, _mask in selector.select(0.05):
                    try:
                        data = os.read(self.fd, 4096)
                    except OSError as exc:
                        if exc.errno == errno.EIO:
                            raise EOFError() from exc
                        raise
                    if not data:
                        raise EOFError()
                    value = self.feed(data)
                    if value is not None:
                        return value
                value = self.poll()
                if value is not None:
                    return value

    def close(self):
        if self.closed:
            return
        self.closed = True
        try:
            self.end_region()
        finally:
            if self.saved_termios is not None:
                try:
                    termios.tcsetattr(self.fd, termios.TCSANOW, self.saved_termios)
                except (OSError, termios.error):
                    self.ui._fallback('Terminal input ended; saved terminal mode could not be restored.\n')
                self.ui._emit('\x1b[?2004l')
            if getattr(self.ui, '_control', None) is self:
                self.ui._control = None


class UI:
    """Readable evidence with one optional live row and an independent plain log."""
    def __init__(self, color="auto", stream=None, output="normal", progress="auto", log=None, input_mode="auto"):
        self.stream = stream if stream is not None else sys.stdout
        self.output_failed = False
        self.log_failed = False
        self._log = log
        self.events = log.events if log is not None else EventStream()
        self.events.add_sink(self._display_event)
        self.machine_stream = self.stream
        self.control_stream = None
        self.sink_timeout = 2.0
        self.output = output
        self.quiet_depth = 0
        self.color_mode = color
        self.progress_mode = progress
        self.input_mode = input_mode
        self._control = None
        self._input_generation = 0
        self.width = 80
        self.height = 24
        self.color = False
        self.live = False
        self._line_open = False
        self._progress_active = False
        self._progress_width = None
        self._progress_last = ""
        self._progress_log_last = ""
        self._progress_last_shown = None
        self._progress_last_logged = None
        self._last_transfer_at = None
        self._native_log_open = False
        self._native_log_category = "native"
        self._refresh_terminal()

    @property
    def log(self):
        return self._log

    @log.setter
    def log(self, value):
        previous = getattr(self, '_log', None)
        if hasattr(self, 'events'):
            if previous is not None:
                self.events.remove_sink(previous.accept_event)
            if value is not None:
                value.events = self.events
                self.events.add_sink(value.accept_event)
        self._log = value

    def event(self, kind, payload=None, category='display', command_id=''):
        try:
            return self.events.emit(kind, payload, category, command_id)
        except (CheckError, OSError, ValueError) as exc:
            self.log_failed = bool(self.log is not None and self.log.failed)
            self.output_failed = True
            self._fallback(('AUDIT LOG FAILED' if self.log_failed else 'AUDIT DELIVERY FAILED') + ': no new work is permitted; settle current custody.\n')
            raise CheckError('Application event delivery failed: ' + str(exc)) from exc

    def _display_event(self, event):
        if self.output == 'debug':
            self._write_stream(self.machine_stream, event.json_line)
        elif self.output == 'verbose':
            data = event.as_dict()
            if data['kind'] != 'message':
                self._write_stream(self.stream, render_event(event, 'verbose'))
            elif data['category'] == 'debug':
                value = render_event(event, 'verbose')
                for line in value.splitlines(keepends=True):
                    body = line.rstrip('\n')
                    if not body.startswith('$ '):
                        body = '\n'.join(wrap_cells(body, self.width))
                    self._write_stream(self.stream, body + ('\n' if line.endswith('\n') else ''))

    def _write_stream(self, stream, text):
        """Bound pipe/terminal backpressure without a writer thread or spool."""
        try:
            fd = stream.fileno()
        except (AttributeError, OSError, ValueError, io.UnsupportedOperation):
            stream.write(text)
            stream.flush()
            return
        encoding = getattr(stream, 'encoding', None) or 'utf-8'
        data = text.encode(encoding, 'backslashreplace')
        previous = fcntl.fcntl(fd, fcntl.F_GETFL)
        selector = selectors.SelectSelector()
        deadline = time.monotonic() + self.sink_timeout
        try:
            fcntl.fcntl(fd, fcntl.F_SETFL, previous | os.O_NONBLOCK)
            selector.register(fd, selectors.EVENT_WRITE)
            offset = 0
            while offset < len(data):
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise OSError(errno.ETIMEDOUT, 'terminal/pipe sink did not accept its bounded record')
                try:
                    count = os.write(fd, data[offset:])
                    if count <= 0:
                        raise OSError(errno.EIO, 'terminal/pipe sink made no progress')
                    offset += count
                except (BlockingIOError, InterruptedError):
                    selector.select(min(0.05, remaining))
        finally:
            selector.close()
            fcntl.fcntl(fd, fcntl.F_SETFL, previous)

    @property
    def debug(self):
        return self.output in ("debug", "full")

    @property
    def show_native(self):
        return self.output in ("normal", "verbose", "native", "debug", "full")

    @property
    def detailed(self):
        return self.output in ("verbose", "native", "debug", "full")

    def _refresh_terminal(self):
        try:
            tty = bool(self.stream.isatty())
        except (AttributeError, OSError, ValueError):
            tty = False
        try:
            size = os.get_terminal_size(self.stream.fileno()) if tty else shutil.get_terminal_size((80, 24))
        except (AttributeError, OSError, ValueError):
            size = shutil.get_terminal_size((80, 24))
        self.width = max(1, min(DISPLAY_MAX_COLUMNS, size.columns if size.columns > 0 else 80))
        self.height = max(1, size.lines if size.lines > 0 else 24)
        term = os.environ.get("TERM", "").lower()
        known_ansi = term.startswith(("xterm", "screen", "tmux", "rxvt", "linux", "ansi", "vt100", "vt102", "vt220", "cygwin", "foot", "alacritty", "wezterm", "kitty", "st-"))
        self.keyboard_available = tty and known_ansi and self.input_mode != 'line' and self.width >= 32 and self.height >= 4
        auto_color = tty and known_ansi and not term.startswith(("vt100", "vt102", "vt220")) and "NO_COLOR" not in os.environ
        self.color = self.color_mode == "always" or (self.color_mode == "auto" and auto_color)
        self.live = tty and known_ansi and self.progress_mode != "plain" and self.width >= 32 and self.height >= 3

    def _terminal_text(self, text):
        encoding = getattr(self.stream, "encoding", None) or "utf-8"
        try:
            return str(text).encode(encoding, "backslashreplace").decode(encoding)
        except LookupError:
            return str(text).encode("ascii", "backslashreplace").decode("ascii")

    def _style(self, value, code):
        return "\033[" + code + "m" + value + "\033[0m" if self.color and code else value

    def _role(self, value, role=None):
        """Apply an explicit semantic role after measurement; never classify data."""
        return self._style(value, UI_PALETTE[role or "normal"])

    @contextlib.contextmanager
    def inspection(self):
        self.quiet_depth += 1
        try:
            yield
        finally:
            self.quiet_depth -= 1

    def _fallback(self, text):
        try:
            stream = sys.stderr
            encoding = getattr(stream, "encoding", None) or "utf-8"
            clean = safe_output(text).encode(encoding, "backslashreplace").decode(encoding)
            stream.write(clean)
            stream.flush()
        except (AttributeError, OSError, ValueError, LookupError):
            pass

    def _emit(self, text):
        if self.output == 'debug' and self.control_stream is None:
            return
        if self.output_failed:
            self._fallback(text)
            return
        try:
            text = self._terminal_text(text)
            self._write_stream(self.control_stream if self.output == 'debug' else self.stream, text)
            if text:
                self._line_open = not text.endswith("\n")
        except (OSError, ValueError) as exc:
            self.output_failed = True
            self._progress_active = False
            self._fallback("AUDIT OUTPUT FAILED: stopping the active command; no later command is permitted.\n")
            raise CheckError("Terminal audit output failed: " + str(exc)) from exc

    def record(self, text, category="display", _native=False):
        """One semantic message before terminal wrapping or log projection."""
        if self.log_failed or self.output_failed:
            return None  # Further work is blocked; the emergency summary goes to stderr.
        if self.quiet_depth and category in ("display", "native"):
            category = "debug"
        clean = safe_output(text)
        result = None
        for offset in range(0, len(clean), 65536):
            result = self.event('message', {'text': clean[offset:offset + 65536]}, category)
        return result

    def log_native(self, text, machine=False, stream="stdout"):
        # Standalone reports have no native command stream of their own.
        self.record(text, 'debug' if machine else 'native')

    def finish_progress(self, log=True):
        if log and self._progress_last and self._progress_last != self._progress_log_last:
            self.record(self._stamp() + " progress " + self._progress_last + "\n", "progress")
            self._progress_log_last = self._progress_last
        if self._progress_active:
            self._emit("\n")
        self._progress_active = False
        self._progress_width = None
        self._progress_last = ""
        self._progress_last_shown = None
        self._progress_last_logged = None
        self._progress_log_last = ""
        self._last_transfer_at = None

    def _begin_output(self):
        if self._control is not None:
            self._control.end_region()
        self.finish_progress()
        self._refresh_terminal()
        if self._line_open:
            self._emit("\n")

    def _stamp(self):
        return "[" + datetime.datetime.now().astimezone().strftime("%H:%M:%S") + "]"

    def text(self, text="", indent="", role=None, log=True):
        clean_lines = [safe_text(line) for line in str(text).splitlines()] or [""]
        visible = not self.quiet_depth or self.debug
        if visible:
            self._begin_output()
        if log:
            self.record("\n".join(indent + line for line in clean_lines) + "\n")
        if not visible:
            return
        for clean in clean_lines:
            clean = self._terminal_text(clean)
            list_prefix = re.match(r"\s*\d+\.\s+", clean)
            continuation = indent + (" " * len(list_prefix.group(0)) if list_prefix else "")
            if display_cells(continuation) >= self.width - 2:
                continuation = ""
            initial = indent if display_cells(indent) < self.width - 1 else ""
            self._emit(self._role("\n".join(wrap_cells(clean, self.width, initial, continuation)), role) + "\n")

    def section(self, title, role="section"):
        clean = safe_text(title)
        visible = not self.quiet_depth or self.debug
        if visible:
            self._begin_output()
        self.record("\n" + clean + "\n" + "-" * min(80, max(12, display_cells(clean))) + "\n")
        if not visible:
            return
        clean = self._terminal_text(clean)
        lines = wrap_cells(clean, self.width)
        self._emit("\n" + self._role("\n".join(lines), role) + "\n")
        self._emit(self._role("-" * min(self.width, max(12, display_cells(clean))), "secondary") + "\n")

    def subheading(self, title):
        """A compact, unnumbered group label; never an editable menu item."""
        self.text(title, role="section")

    def menu_item(self, key, label, value="", role="strong"):
        """Align a setting and its value without relying on colour or width."""
        key, label, value = (safe_text(str(part)) for part in (key, label, value))
        visible = not self.quiet_depth or self.debug
        if visible:
            self._begin_output()
        self.record("  %s  %s%s\n" % (key, label, ": " + value if value else ""))
        if not visible:
            return
        key, label, value = (self._terminal_text(part) for part in (key, label, value))
        prefix = "  " + key.rjust(2) + "  "
        label_width = max(27, display_cells(label))
        if value and self.width >= label_width + display_cells(prefix) + 18:
            lead = prefix + label + " " * (label_width - display_cells(label) + 2)
            rows = wrap_cells(value, self.width, lead, " " * display_cells(lead))
            self._emit(self._role(prefix, "section") + label +
                       " " * (label_width - display_cells(label) + 2) +
                       self._role(rows[0][len(lead):], role) + "\n")
            for row in rows[1:]:
                self._emit(self._role(row, role) + "\n")
        else:
            # Narrow terminals use a hanging label/value row, not a table
            # whose columns push the value off screen.
            body = label + (": " + value if value else "")
            initial = prefix if display_cells(prefix) < self.width - 4 else ""
            continuation = " " * display_cells(initial)
            rows = wrap_cells(body, self.width, initial, continuation)
            first = rows[0]
            self._emit(self._role(first[:len(initial)], "section") +
                       self._role(first[len(initial):], role) + "\n")
            for row in rows[1:]:
                self._emit(self._role(row, role) + "\n")

    def field(self, name, value, role=None):
        label, text = safe_text(name) + ":", safe_text(value)
        visible = not self.quiet_depth or self.debug
        if visible:
            self._begin_output()
        self.record("  " + label + " " + text + "\n")
        if not visible:
            return
        label, text = self._terminal_text(label), self._terminal_text(text)
        prefix = "  " + label.ljust(10) + " "
        if display_cells(prefix) >= self.width // 2:
            for line in wrap_cells(label, self.width, "  " if self.width > 4 else "", ""):
                self._emit(self._role(line, "section") + "\n")
            self._emit(self._role("\n".join(wrap_cells(text, self.width, "    " if self.width > 8 else "", "    " if self.width > 8 else "")), role) + "\n")
        else:
            continuation = "  " if self.width < 60 else " " * display_cells(prefix)
            lines = wrap_cells(text, self.width, prefix, continuation)
            first = lines[0]
            self._emit(self._role(first[:len(prefix)], "section") + self._role(first[len(prefix):], role) + "\n")
            if len(lines) > 1:
                self._emit(self._role("\n".join(lines[1:]), role) + "\n")

    def command(self, argv, label="", log=True):
        """Render exact shell arguments without inserting prose line breaks.

        Terminal soft wrapping is harmless; adding a newline inside a path or
        an unquoted argument changes the command. Exact commands are therefore
        an explicit exception to the ordinary 100-column prose limit.
        """
        if not isinstance(argv, (list, tuple)) or not argv or not all(isinstance(arg, str) for arg in argv):
            raise CheckError("Command display requires a nonempty argument vector")
        command = shlex.join(argv)
        if any(ord(char) < 32 or ord(char) == 127 for char in command):
            # Never turn a terminal-control character into executable output
            # while labelling its escaped representation an exact command.
            self.field(label or "Command", "Contains control characters; see the escaped argument list below.", role="warning")
            self.text(json.dumps(list(argv), ensure_ascii=True), role="command", log=log)
            return
        if label:
            self.text(label + ":", role="strong", log=log)
        visible = not self.quiet_depth or self.debug
        if visible:
            self._begin_output()
        if log:
            self.record("$ " + command + "\n")
        if visible:
            self._emit(self._role("$ " + command, "command") + "\n")

    def operation(self, number, state, title, required=False, reason=""):
        """Selection is never green success: ON means planned, not verified."""
        state = safe_text(state).upper()
        self.text("%2d. %-11s %s%s" % (number, state, title, " *" if required else ""),
                  role=UI_STATE_ROLES.get(state, "normal"))
        if reason:
            self.text(reason, "    ", role="warning" if state in ("UNSUPPORTED", "PROHIBITED", "BLOCKED") else "secondary")

    def verdict(self, text, role):
        """The evidence evaluator supplies both text and semantic disposition."""
        self.say("FINAL CONCLUSION — " + str(text), role=role)

    def result(self, result, why, next_action, verdict="", role="warning", target="", next_command=None, facts=()):
        """A plain final decision; the canonical assessment stays in the audit log."""
        self.record("Result guidance: " + json.dumps({"result": str(result), "why": str(why),
                    "next": str(next_action), "target": str(target), "verdict": str(verdict), "facts": list(facts)},
                    sort_keys=True, ensure_ascii=False) + "\n", "debug")
        if verdict:
            self.record(self._stamp() + " FINAL CONCLUSION — " + safe_text(verdict) + "\n")
        self.section("Result", role=role)
        self.text(result, role=role)
        if target:
            self.field("Target", target, role="strong")
        self.field("Why", why)
        for label, value in facts:
            self.field(label, value)
        self.field("Next", next_action, role="strong")
        if next_command:
            self.command(next_command)

    def result_footer(self, result, next_action, role="warning"):
        """Keep the outcome actionable after detail without a second report."""
        self.field("Result", result, role=role)
        self.field("Next", next_action, role="strong")

    def say(self, text, level="INFO", role=None):
        clean = safe_text(text)
        label = {"INFO": "", "PASS": "OK", "WARN": "NOTE", "FAIL": "STOP", "STEP": "STEP"}.get(level, level)
        prefix = self._stamp() + " " + ((label + "  ") if label else "")
        visible = not self.quiet_depth or self.debug
        if visible:
            self._begin_output()
        self.record(prefix + clean + "\n")
        if not visible:
            return
        clean = self._terminal_text(clean)
        body_role = role or UI_LEVEL_ROLES.get(level, "normal")
        stamp = prefix[:11]
        rendered_prefix = self._role(stamp, "secondary") + self._role(prefix[11:], body_role)
        if clean.startswith("$ ") or clean.startswith("CMD "):
            body_role = "command"
            marker = "$ " if clean.startswith("$ ") else "CMD [SYNTHETIC] " if clean.startswith("CMD [SYNTHETIC] ") else "CMD "
            prefix += marker
            clean = clean[len(marker):]
            rendered_prefix += self._role(marker, "command")
            self._emit(rendered_prefix + self._role(clean, body_role) + "\n")
            return
        if display_cells(prefix) >= self.width - 8:
            self._emit(self._role("\n".join(wrap_cells(prefix.rstrip(), self.width)), body_role) + "\n")
            self._emit(self._role("\n".join(wrap_cells(clean, self.width)), body_role) + "\n")
            return
        continuation = "  " if self.width < 60 else " " * display_cells(prefix)
        lines = wrap_cells(clean, self.width, prefix, continuation)
        self._emit(rendered_prefix + self._role(lines[0][len(prefix):], body_role) + "\n")
        if len(lines) > 1:
            self._emit(self._role("\n".join(lines[1:]), body_role) + "\n")

    def raw(self, text, log=True, category="native"):
        clean = safe_output(text)
        if not clean:
            return
        visible = not self.quiet_depth or self.debug
        if visible:
            if self._control is not None:
                self._control.end_region()
            self.finish_progress()
        if log:
            self.record(clean, category)
        if not visible:
            return
        self._emit(clean)

    def native_report(self, text, log=True, omitted=False):
        """Bound the normal display; preserve the original response in the log."""
        if log:
            self.record(text, "native")
        if not self.show_native:
            return
        if self.detailed:
            self.raw(text, log=False)
            return
        self._refresh_terminal()
        selected, shortened = diagnostic_excerpt(str(text).splitlines(), NORMAL_NATIVE_LINES,
                                                 line_limit=max(55, self.width * 2 - 25))
        shortened = shortened or omitted
        for line in selected:
            clean = safe_text(line)
            bound = max(80, self.width * 2)
            if display_cells(clean) > bound:
                clean = clip_cells(clean, bound - 18) + " [line shortened]"
                shortened = True
            self.text(clean, log=False)
        if shortened:
            log = self.log
            retained = bool(log is not None and getattr(log, "active", False)
                            and getattr(log, "level", "") in ("verbose", "debug")
                            and not self.log_failed and not getattr(log, "failed", False))
            self.text("Native detail omitted from this display; " +
                      ("the complete response is retained in the log." if retained else
                       "no complete file log is active. Use --output verbose to show full reports."),
                      role="secondary")

    def progress(self, value, force=False, final=False, category="progress", log_text=None):
        now = time.monotonic()
        clean = safe_text(value)
        recorded = safe_text(log_text if log_text is not None else value)
        self._progress_last = recorded
        if final or self._progress_last_logged is None or now - self._progress_last_logged >= 15:
            self.record(self._stamp() + " progress " + recorded + "\n", category)
            self._progress_last_logged = now
            self._progress_log_last = recorded
        if self.quiet_depth and not self.debug:
            return
        self._refresh_terminal()
        if self._progress_active and (not self.live or self._progress_width != self.width):
            # A resize may have reflowed the old row. Never erase earlier rows
            # speculatively; start a new bounded row at the current cursor.
            self._emit("\n")
            self._progress_active = False
            self._progress_last_shown = None
        interval = 1.0 if self.live else 15.0
        if not (force or final or self._progress_last_shown is None or now - self._progress_last_shown >= interval):
            return
        if self._control is not None:
            self._control.end_region()
        if self.live:
            if not self._progress_active and self._line_open:
                self._emit("\n")
            row = clip_cells(self._terminal_text(clean), self.width - 1)
            self._emit("\r\033[K" + self._role(row, "activity"))
            self._progress_active = True
            self._progress_width = self.width
        else:
            if self._line_open:
                self._emit("\n")
            self._emit("\n".join(wrap_cells(self._stamp() + " " + self._terminal_text(clean), self.width)) + "\n")
        self._progress_last_shown = now
        if final:
            self.finish_progress(log=False)

    def transfer(self, done, total, elapsed=None, label="Transfer", force=False, final=False):
        self._refresh_terminal()
        if type(done) is not int or type(total) is not int or done < 0 or total <= 0:
            self.progress(label + ": transfer progress unavailable", force=force, final=final)
            return
        row = compact_transfer(done, total, elapsed, max(1, self.width - 1), safe_text(label))
        valid_time = isinstance(elapsed, (int, float)) and math.isfinite(elapsed) and elapsed >= 0
        record = "%s: reported=%s bytes; total=%s bytes; elapsed=%s seconds; provisional until command/coverage validation; %s" % (
            label, done, total, "%.3f" % elapsed if valid_time else "unknown", row)
        self.progress(row, force=force, final=final, log_text=record)
        if not final:
            self._last_transfer_at = time.monotonic()

    def heartbeat(self, value, force=False):
        if not force and self._last_transfer_at is not None and time.monotonic() - self._last_transfer_at < 15:
            return
        self.progress(value, force=force)

    @staticmethod
    def panel(label, choices=(), default="", escape="back", show_choices=True, input_hint=""):
        labels = {"yes": "Yes", "no": "No", "options": "Options", "details": "Details",
                  "change": "Change drive", "help": "Help", "quit": "Quit", "back": "Back",
                  "skip": "Skip step", "limited": "Keep original scope", "0": "Back"}
        mnemonics = {"yes": "y", "no": "n", "options": "o", "details": "d", "change": "c",
                     "help": "h", "quit": "q", "back": "b", "skip": "s", "0": "0"}
        actions = tuple(choice if isinstance(choice, UIAction) else UIAction(
            str(choice), labels.get(str(choice), str(choice).replace('_', ' ').capitalize()),
            mnemonics.get(str(choice), str(choice) if str(choice).isdigit() else "")) for choice in (choices or ()))
        return UIPanel(str(label), actions, str(default), str(escape), show_choices, str(input_hint))

    @staticmethod
    def prompt_text(panel, selected=None):
        """Only the question and the action/value Enter will currently accept."""
        selected = panel.default if selected is None else selected
        label = next((action.label for action in panel.actions if action.key == selected), selected)
        return panel.label + (" [" + str(label) + "]" if label != "" else "") + ": "

    @staticmethod
    def choice_text(panel, focus=None):
        """One complete visible action strip, separate from the input line."""
        choices = []
        for index, action in enumerate(panel.actions):
            shortcut = action.mnemonic or (action.key if action.key.lower() != action.label.lower() else "")
            label = action.label + (" [" + shortcut + "]" if shortcut else "")
            choices.append("> " + label + " <" if index == focus else label)
        return " | ".join(choices)

    def control_input(self, label, choices=(), default="no", escape="back", fd=None, show_choices=True, input_hint=""):
        """A nonblocking semantic adapter shared by questions and Runner."""
        try:
            if fd is None:
                fd = sys.stdin.fileno()
                if not sys.stdin.isatty() or not os.isatty(fd):
                    return None
        except (AttributeError, OSError, ValueError):
            return None
        self._refresh_terminal()
        return ControlInput(self, self.panel(label, choices, default, escape, show_choices, input_hint), fd, self.keyboard_available and os.isatty(fd))

    def question(self, label, default="", choices=None, hint="", validator=None, help_text="", show_choices=True, back_value=None,
                 quit_on_no=False, _quit_confirmation=False, escape_value=None, aliases=None, actions=None, focus=None):
        self._begin_output()
        if hint:
            self.text(hint)
        # Freeform metadata keeps accepted formats and ranges, but the input
        # line needs only its short label and default. Render the guidance
        # beside every fresh decision, after keyboard help and any warning.
        input_hint = ""
        formats = re.fullmatch(r"(.+?)\s+\(([^()]*)\)", str(label)) if not choices else None
        if formats:
            label, accepted = formats.groups()
            input_hint = "Input: " + accepted
        def confirm_quit():
            return self.question("Quit this run?", "no", ("yes", "no"),
                hint="No returns to the pending decision; no work starts.",
                help_text="Yes ends this run safely. No returns to the pending decision without approving it.",
                _quit_confirmation=True) == "yes"
        binary = bool(choices and default in ("yes", "no") and "yes" in choices and "no" in choices)
        panel = self.panel(label, actions if actions is not None else choices, default,
                           "no" if _quit_confirmation else escape_value or "back", show_choices, input_hint)
        while True:
            if CONTROL_MAILBOX.consume_pause():
                self.text("Paused at this question. No new work has been approved.", role="warning")
                if not _quit_confirmation and confirm_quit():
                    raise OperatorQuit("Operator confirmed quit")
                continue
            self._refresh_terminal()
            plain_prompt = safe_text(self.prompt_text(panel))
            try:
                previous_interrupt = None
                if threading.current_thread() is threading.main_thread():
                    previous_interrupt = signal.signal(signal.SIGINT, signal.default_int_handler)
                try:
                    # A pause queued during rendering must not be lost when
                    # input temporarily takes ownership of interactive Ctrl+C.
                    if CONTROL_MAILBOX.consume_pause():
                        raise KeyboardInterrupt()
                    control = self.control_input(label, panel.actions, default, panel.escape,
                                                 show_choices=show_choices, input_hint=panel.input_hint)
                    if control is None:
                        if panel.input_hint:
                            self.text(panel.input_hint, role="secondary")
                        if panel.show_choices and panel.actions:
                            self.text(self.choice_text(panel), role="strong")
                        rows = wrap_cells(self._terminal_text(plain_prompt), self.width)
                        if len(rows) > 1:
                            self._emit(self._role("\n".join(rows[:-1]) + "\n", "section"))
                        if display_cells(rows[-1]) < self.width:
                            rows[-1] += " "
                        rendered_prompt = self._role(rows[-1], "section")
                        if self.control_stream is not None:
                            self._emit(rendered_prompt)
                            answer = input().strip()
                        else:
                            answer = input(rendered_prompt).strip()
                    else:
                        with control:
                            keys = [item.key for item in control.panel.actions]
                            if focus in keys and control.keyboard and not binary:
                                control.focus = keys.index(focus)
                                control.render()
                            answer = control.read().strip()
                finally:
                    if previous_interrupt is not None:
                        signal.signal(signal.SIGINT, previous_interrupt)
            except EOFError:
                self.record(plain_prompt + "<end of input>\n")
                raise SessionStopped("Input ended; no further work was approved")
            except KeyboardInterrupt as exc:
                # input() owns this terminal line; its interrupted prompt and
                # echoed ^C are not tracked by ordinary UI output bookkeeping.
                self._emit("\n")
                self.record(plain_prompt + "<interrupted>\n")
                # SIGTERM's orderly-stop handler supplies a reason. A normal
                # Ctrl+C has none and opens controls without losing this input.
                if isinstance(exc, TerminationRequested):
                    raise SessionStopped(str(exc))
                self.text("Still paused. No returns to the pending decision." if _quit_confirmation
                          else "Paused at this question. No new work has been approved.", role="warning")
                if not _quit_confirmation and confirm_quit():
                    raise OperatorQuit("Operator confirmed quit")
                continue
            self.record(plain_prompt + safe_text(answer) + "\n")
            if CONTROL_MAILBOX.pause_pending:
                # A pause during durable prompt recording must be reviewed
                # before the entered answer can approve or end this run.
                continue
            lowered = answer.lower()
            if lowered == '\x1b':
                if _quit_confirmation:
                    return "no"
                if escape_value == "stay":
                    self.text("Review remains open. Choose an action; nothing was approved.")
                    continue
                if escape_value is not None:
                    return escape_value
                if back_value is not None:
                    return back_value
                raise Back()
            if aliases and lowered in aliases:
                answer = lowered = aliases[lowered]
            # Displayed labels and shortcuts have identical meanings in line
            # and keyboard modes. Merely rendering an action grants no authority.
            matched = next((item.key for item in panel.actions if lowered and lowered in
                            (item.key.lower(), item.label.lower(), item.mnemonic.lower()) + item.aliases), None)
            if matched is not None:
                answer = lowered = matched
            if lowered in ("back", "b"):
                if _quit_confirmation:
                    return "no"
                if escape_value == "stay":
                    self.text("This view has no parent. Choose an action; nothing was approved.")
                    continue
                if back_value is not None:
                    return back_value
                raise Back()
            if lowered in ("quit", "q", "exit", "stop") and (not choices or lowered not in choices):
                if _quit_confirmation:
                    self.text("Choose Yes to quit. No returns to the pending decision.")
                elif confirm_quit():
                    raise OperatorQuit("Operator confirmed quit")
                continue
            if choices and "commands" in choices and lowered not in choices and any(word in lowered for word in ("command", "what steps", "show the plan")):
                return "commands"
            if lowered in ("help", "?") and choices and "help" in choices:
                return "help"
            if lowered in ("help", "?") or (choices and lowered not in choices and answer and ("?" in answer or any(word in lowered for word in ("what ", "don't know", "dont know", "no idea", "do not know", "understand", "meaning")))):
                if choices and "commands" in choices and "command" in lowered:
                    return "commands"
                fallback = ("Enter selects the bracketed choice. Back returns; q asks to quit."
                            if binary else "Enter accepts the value in brackets; back returns, q asks to quit.")
                self.text(help_text or hint or fallback)
                continue
            answer = answer or str(default)
            if choices:
                alias = {"y": "yes", "n": "no"}.get(answer.lower())
                if alias in choices:
                    answer = alias
            if choices and answer.lower() not in choices:
                self.text("Choose a displayed option; ? for help.", role="warning")
                continue
            if choices:
                answer = answer.lower()
            if quit_on_no and answer == "no" and not confirm_quit():
                continue
            if validator:
                try:
                    return validator(answer)
                except Cancelled:
                    raise
                except (ValueError, CheckError, argparse.ArgumentTypeError) as exc:
                    self.text(str(exc))
                    continue
            return answer.lower() if choices else answer

    def pause(self, label="Next action", help_text=""):
        """Resume an already approved procedure; this never grants new authority."""
        def entered(value):
            if value:
                raise CheckError("Press Enter to continue; q or Ctrl+C opens quit controls.")
            return None
        return self.question(label, validator=entered,
                             actions=(UIAction("", "Continue", "Enter"), UIAction("back", "Back", "b"),
                                      UIAction("quit", "Quit", "q")),
                             help_text=help_text or "Enter resumes the approved procedure; back reviews it, q or Ctrl+C opens quit controls.")


def native_warning_lines(result):
    """Recognize explicit tool warnings; do not infer faults from counter headings."""
    pattern = re.compile(r"^\s*(?:[A-Za-z0-9_.-]+:\s+)?(?:warning|error|fatal):\s*\S", re.I)
    return [line for line in (result.stdout + "\n" + result.stderr).splitlines() if pattern.search(line)]


def diagnostic_excerpt(lines, limit=16, line_limit=1000):
    """Select presentation context, never classify a command as safe or healthy.

    Error text is often near the beginning or middle of an extended report.
    Keep matching lines with adjacent context instead of an unrelated tail.
    Full native bytes remain in the command result and the optional debug log.
    """
    lines = [str(line) for line in lines]
    pattern = re.compile(r"(?:\b(?:failed|failure|unsupported|denied|checksum|malformed|"
                         r"unavailable|invalid|mismatch)\b|\b(?:cannot|unable to|not supported|does not support|"
                         r"not available|not found|too short|timed? out|unknown option|scsi error|"
                         r"input/output error|I/O error)\b|"
                         r"\b(?:warning|error|fatal):)", re.I)
    matches = [i for i, line in enumerate(lines) if pattern.search(line)]
    if matches:
        critical = re.compile(r"\b(?:fatal|checksum|mismatch|denied|input/output error|I/O error)\b", re.I)
        priority = sorted(matches, key=lambda index: (not bool(critical.search(lines[index])), index))
        chosen = set(priority[:limit])
        for index in matches:
            for neighbor in (index - 1, index + 1):
                if len(chosen) < limit and 0 <= neighbor < len(lines) and lines[neighbor].strip():
                    chosen.add(neighbor)
        selected = [lines[i] for i in sorted(chosen)]
    elif len(lines) > limit:
        selected = (lines[:1] if limit == 1 else lines[:limit // 2]
                    + ["... middle of response omitted ..."] + lines[-max(1, limit - limit // 2 - 1):])
    else:
        selected = lines
    shortened = len(selected) < len(lines) or any(len(line) > line_limit for line in selected)
    def shorten(line):
        if len(line) <= line_limit:
            return line
        match = pattern.search(line)
        start = max(0, match.start() - line_limit // 3) if match else 0
        return ("... " if start else "") + line[start:start + line_limit] + " [line shortened]"
    return tuple(shorten(line) for line in selected), shortened


def progress_log_chunk(text, after_cr=False):
    """Normalize known native progress CRs across chunks, for logging only."""
    value = str(text)
    if not value:
        return value, after_cr
    ends_cr = value.endswith("\r")
    if after_cr and value.startswith("\n"):
        value = value[1:]
    return value.replace("\r\n", "\n").replace("\r", "\n"), ends_cr


def dd_completion_text(text):
    """Select native final record/byte lines without inventing completion."""
    lines = str(text).replace("\r", "\n").splitlines()
    selected = {}
    for index, line in enumerate(lines):
        match = re.search(r"records (in|out)$", line)
        if match:
            selected[match.group(1)] = index
        elif re.match(r"^\d+ bytes.*copied,", line):
            selected["bytes"] = index
    return "".join(lines[index] + "\n" for index in sorted(selected.values()))


def extract_smart_native(obj):
    """Return the already captured smartctl --json=o body, never query a device.

    This is presentation, not health evidence validation.  The caller must still
    apply Probe.smart/health gates to the original result.  None means the native
    body is absent or malformed; it does not mean healthy, empty, or unsupported.
    """
    if not isinstance(obj, dict) or not isinstance(obj.get("smartctl"), dict):
        return None
    lines = obj["smartctl"].get("output")
    if (not isinstance(lines, list) or not lines or
            any(not isinstance(line, str) for line in lines) or
            not any(line.strip() for line in lines)):
        return None
    return safe_output("\n".join(lines) + "\n")


def fio_result_lines(obj):
    """Render useful fio JSON fields without establishing verification success.

    Exact byte/error checks belong to Execution.fio.  Missing, malformed, or
    nonfinite optional presentation fields are explicitly unavailable or omitted;
    no absent field is silently converted to a successful zero.
    """
    unavailable = ["fio result details unavailable: unrecognized job result; no verification conclusion from this display."]
    if not isinstance(obj, dict):
        return unavailable
    jobs = obj.get("jobs")
    if not isinstance(jobs, list) or len(jobs) != 1 or not isinstance(jobs[0], dict):
        return unavailable
    job = jobs[0]
    name = job.get("jobname")
    error = exact_int(job.get("error"))
    lines = ["fio job: %s; reported error code: %s" %
             (safe_text(name) if isinstance(name, str) and name else "not supplied",
              str(error) if error is not None else "unavailable")]
    for direction in ("read", "write"):
        stats = job.get(direction)
        if not isinstance(stats, dict):
            lines.append("  %s: result fields unavailable" % direction)
            continue
        count = exact_int(stats.get("io_bytes"))
        detail = ["%s bytes" % format(count, ",") if count is not None else "byte count unavailable"]
        bandwidth = exact_int(stats.get("bw_bytes"))
        if bandwidth is not None:
            detail.append("%s bytes/s" % format(bandwidth, ","))
        runtime = exact_int(stats.get("runtime"))
        if runtime is not None:
            detail.append("runtime %s ms" % format(runtime, ","))
        ios = exact_int(stats.get("total_ios"))
        if ios is not None:
            detail.append("%s completed I/Os" % format(ios, ","))
        for key, label in (("short_ios", "short I/Os"), ("drop_ios", "dropped I/Os")):
            value = exact_int(stats.get(key))
            if value:
                detail.append("%s %s REPORTED" % (format(value, ","), label))
        lines.append("  %s: %s" % (direction, "; ".join(detail)))
    lines.append("  Verification verdict uses the checked error code and exact planned read/write byte counts.")
    return lines


def readonly_diagnostic_fallback(argv, result):
    """Offer one evidence-triggered compatibility alternative, never execute it.

    Only optional NVMe Identify and selected log reads are eligible.  Callers
    bound the total attempts, retain every command/result, and reapply ordinary
    warning checks.  This helper is not for mandatory identity/health parsing,
    self-test starts, flushes, recovery writes, format/reset, or arbitrary flags.
    """
    if (not isinstance(argv, (list, tuple)) or len(argv) < 3 or
            any(not isinstance(arg, str) for arg in argv) or argv[0] != "nvme" or
            compatibility_rejection(result, argv)):
        return None
    legacy = {
        "id-ctrl": ("id", "ctrl"), "id-ns": ("id", "ns"),
        "smart-log": ("log", "smart"), "error-log": ("log", "error"),
        "fw-log": ("log", "fw"), "self-test-log": ("log", "self-test"),
    }
    if argv[1] in legacy:
        name, tail, old_form = argv[1], list(argv[2:]), True
    elif len(argv) >= 4 and tuple(argv[1:3]) in legacy.values():
        name = next(key for key, value in legacy.items() if value == tuple(argv[1:3]))
        tail, old_form = list(argv[3:]), False
    else:
        return None
    # Restrict the entire argument shape, including namespace/log entry bounds.
    # Never strip an arbitrary rejected option such as readonly, timeout or JSON.
    if not tail or not re.fullmatch(r"/dev/nvme[0-9]+(?:n[0-9]+)?", tail[0]):
        return None
    options = tail[1:]
    if name in ("id-ctrl", "id-ns"):
        valid = options in ([], ["-H"], ["--human-readable"])
    elif name == "smart-log":
        valid = (not options or len(options) == 2 and options[0] == "-n" and
                 re.fullmatch(r"[1-9][0-9]{0,9}", options[1]) is not None and
                 int(options[1]) <= 4294967295)
    elif name == "error-log":
        valid = options in ([], ["-e", "16"])
    else:
        valid = not options
    if not valid:
        return None
    output = result.stdout + "\n" + result.stderr
    if re.search(r"permission denied|operation not permitted|input/output error|i/o error|"
                 r"nvme status|invalid[_ ](?:field|opcode)|ioctl|critical|media error|"
                 r"device or resource busy|no such device|timed? ?out|timeout|"
                 r"not a (?:block|character) device", output, re.I):
        return None
    display_flag = next((flag for flag in ("-H", "--human-readable") if flag in options), None)
    flag_pattern = (r"(?:-H|['\"`]H['\"`])" if display_flag == "-H" else
                    re.escape(display_flag) if display_flag else r"(?!)")
    # Mixed compatibility text plus an unrelated explicit warning/error never
    # qualifies.  In particular a later successful retry must not launder an
    # original controller fault.  Every attempted result remains auditable.
    notices = [line for line in output.splitlines()
               if re.search(r"\b(?:warning|error|fatal)\s*:", line, re.I)]
    for line in notices:
        flag_notice = (display_flag and re.search(flag_pattern, line) and
                       re.search(r"(?:unknown|unrecognized|invalid|illegal) option|\bdeprecated\b", line, re.I))
        name_notice = (old_form and name in line and
                       (re.search(r"(?:unknown|unrecognized|invalid) (?:sub)?command|(?:sub)?command.*not (?:found|recognized)", line, re.I) or
                        re.search(r"\bdeprecated\b", line, re.I) and " ".join(legacy[name]) in line))
        if not (flag_notice or name_notice):
            return None
    if display_flag:
        # Diagnostic text must name this exact display flag, not any option.
        for line in output.splitlines():
            if (re.search(flag_pattern, line) and
                    (result.returncode != 0 and re.search(r"(?:unknown|unrecognized|invalid|illegal) option", line, re.I) or
                     re.search(r"\bdeprecated\b", line, re.I))):
                replacement = list(argv)
                replacement.remove(display_flag)
                return replacement, "This tool rejected/deprecated its display-only flag; repeat the same read-only query without that formatting option."
    if old_form:
        for line in output.splitlines():
            if (name in line and
                    (result.returncode != 0 and re.search(r"(?:unknown|unrecognized|invalid) (?:sub)?command|(?:sub)?command.*not (?:found|recognized)", line, re.I) or
                     re.search(r"\bdeprecated\b", line, re.I) and " ".join(legacy[name]) in line)):
                return (["nvme"] + list(legacy[name]) + tail,
                        "This tool reports the legacy query name unavailable/deprecated; repeat its documented read-only Identify/log equivalent.")
    return None


class FioJSONStream:
    """Bounded, linear framing for fio's concatenated JSON snapshots.

    Framing visits each supplied character once and decodes only complete
    objects. Strict semantic parsing remains independent of framing; progress
    never establishes completed work. UTF-8 bytes, nesting and incomplete EOF
    are bounded separately. A sticky failure cannot be healed by a later frame.
    """
    def __init__(self, limit=2 * MIB):
        self.limit = max(1, limit)
        self._text = io.StringIO()
        self._bytes = 0
        self._depth = 0
        self._quoted = False
        self._escaped = False
        self.last_text = ''
        self.last_data = None
        self.frames = 0
        self.error = ''
        self.framing_character_visits = 0

    @property
    def buffer(self):
        """A diagnostic snapshot; the streaming loop never copies its prefix."""
        return self._text.getvalue()

    def feed(self, text):
        if self.error:
            return
        if not isinstance(text, str):
            raise TypeError('fio stream fragments must be decoded text')
        start = 0 if self._depth else None
        for index, char in enumerate(text):
            self.framing_character_visits += 1
            if not self._depth:
                if char.isspace():
                    continue
                if char != '{':
                    self.error = 'Unexpected non-JSON text in fio result stream'
                    break
                start = index
            scalar = ord(char)
            if 0xD800 <= scalar <= 0xDFFF:
                self.error = 'Invalid Unicode scalar in fio JSON document'
                break
            self._bytes += 1 if scalar < 128 else 2 if scalar < 2048 else 3 if scalar < 65536 else 4
            if self._bytes > self.limit:
                self.error = 'fio JSON document exceeds the bounded capture limit'
                break
            if self._quoted:
                if self._escaped:
                    self._escaped = False
                elif char == '\\':
                    self._escaped = True
                elif char == '"':
                    self._quoted = False
            elif char == '"':
                self._quoted = True
            elif char in '[{':
                self._depth += 1
                if self._depth > MAX_JSON_NESTING:
                    self.error = 'Invalid fio JSON document: maximum nesting depth exceeded'
                    break
            elif char in ']}':
                self._depth -= 1
                if not self._depth:
                    self._text.write(text[start:index + 1])
                    frame = self._text.getvalue()
                    try:
                        obj = strict_json_loads(frame)
                    except (ValueError, TypeError, RecursionError):
                        self.error = 'Ambiguous or malformed fio JSON document'
                        break
                    if not isinstance(obj, dict) or not isinstance(obj.get('jobs'), list):
                        self.error = 'fio JSON document has no job results'
                        break
                    self.last_text, self.last_data = frame, obj
                    self.frames += 1
                    self._text = io.StringIO()
                    self._bytes = 0
                    start = None
        if not self.error and start is not None:
            self._text.write(text[start:])
        elif self.error:
            # Already retained fragments are bounded. The failing fragment is
            # deliberately not copied; terminal validation reports the failure.
            self._text = io.StringIO(self._text.getvalue()[:self.limit])

    def finish(self):
        if self.error:
            raise CheckError(self.error)
        if self._depth or self.last_data is None or not self.last_data.get('jobs'):
            raise CheckError('Missing or incomplete terminal fio JSON result')
        return self.last_data


class CommandOutputCapture:
    """Bounded byte capture and incremental decoding, independent of process I/O.

    Draining a pipe and retaining evidence are separate responsibilities. This
    object never runs a command, grants coverage or treats a progress frame as
    completion. The supervisor owns those decisions.
    """
    def __init__(self, limit, fio_json=False):
        if type(limit) is not int or limit <= 0:
            raise CheckError("Command capture limit must be a positive byte count")
        self.limit = limit
        self.buffers = {name: bytearray() for name in ("stdout", "stderr")}
        self.decoders = {name: codecs.getincrementaldecoder("utf-8")("backslashreplace")
                         for name in self.buffers}
        self.closed = set()
        self.truncated = False
        self.fio_raw_omitted = False
        self.fio = FioJSONStream(min(limit, 2 * MIB)) if fio_json else None

    def feed(self, stream, data):
        if stream not in self.buffers or stream in self.closed:
            raise CheckError("Output arrived for an unknown or closed command stream")
        if not isinstance(data, bytes):
            raise CheckError("Command output capture requires bytes")
        target = self.buffers[stream]
        target.extend(data)
        limit = min(self.limit, 2 * MIB) if self.fio and stream == "stdout" else self.limit
        if len(target) > limit:
            del target[:-limit]
            if self.fio and stream == "stdout":
                self.fio_raw_omitted = True
            else:
                self.truncated = True
        text = self.decoders[stream].decode(data, final=False)
        if self.fio and stream == "stdout":
            self.fio.feed(text)
        return text

    def close(self, stream):
        if stream not in self.buffers or stream in self.closed:
            raise CheckError("Command stream was closed more than once or is unknown")
        self.closed.add(stream)
        text = self.decoders[stream].decode(b"", final=True)
        if self.fio and stream == "stdout":
            self.fio.feed(text)
        return text

    def materialize(self):
        stdout = self.buffers["stdout"].decode("utf-8", "backslashreplace")
        stderr = self.buffers["stderr"].decode("utf-8", "backslashreplace")
        truncated, frames_omitted = self.truncated, 0
        if self.fio:
            try:
                self.fio.finish()
                stdout = self.fio.last_text + "\n"
                frames_omitted = max(0, self.fio.frames - 1)
            except CheckError:
                truncated = truncated or self.fio_raw_omitted
        return stdout, stderr, truncated, frames_omitted


def parse_fio_result(result):
    """Require supervised completion before accepting the last native object.

    Call fio_coverage afterwards for exact bytes, job status and read-only proof.
    Early/periodic objects are never promoted after interruption or a nonzero exit.
    """
    if (result.returncode != 0 or result.interrupted or result.timed_out or
            getattr(result, 'skipped', False) or result.truncated):
        raise CheckError('fio did not establish an uninterrupted complete command result')
    parser = FioJSONStream()
    parser.feed(result.stdout)
    return parser.finish()


def fio_progress_total(argv):
    """Presentation-only byte total for a single explicit finite fio job."""
    values = {}
    for arg in argv[1:]:
        if arg.startswith('--') and '=' in arg:
            key, value = arg[2:].split('=', 1)
            values[key] = value
    if not values.get('size', '').isdecimal() or values.get('numjobs', '1') != '1':
        return None
    total = int(values['size'])
    if total <= 0 or values.get('rw') not in ('read', 'write'):
        return None
    if (values.get('rw') == 'write' and values.get('do_verify', '1') == '1' and
            values.get('verify', '0') not in ('0', 'none')):
        total *= 2
    return total


def transfer_work_label(argv):
    """Name a command's reported work, never its accepted evidence credit."""
    if argv and Path(argv[0]).name == "fio":
        values = dict(part[2:].split("=", 1) for part in argv[1:] if part.startswith("--") and "=" in part)
        if (values.get("rw") == "write" and values.get("do_verify", "1") == "1"
                and values.get("verify", "0") not in ("0", "none")):
            return "Sample write + read"
        return "Host read" if values.get("rw") == "read" else "Host write"
    if argv and Path(argv[0]).name == "dd":
        return "Host write" if "if=/dev/zero" in argv else "Host read"
    return "Transfer"


def owned_group_states(pgid):
    """Inspect our session/process group; zombies have no open I/O or locks.

    A stop signal being sent is not proof of suspension. /proc state is an
    observation of userspace workers, never proof that queued hardware I/O has
    quiesced. If /proc cannot establish an empty group, killpg(0) is conservative.
    """
    states = []
    seen_group = False
    try:
        entries = list(Path('/proc').iterdir())
        for entry in entries:
            if not entry.name.isdecimal():
                continue
            try:
                value = (entry / 'stat').read_text()
                fields = value[value.rfind(')') + 2:].split()
                if len(fields) >= 4 and int(fields[2]) == pgid and int(fields[3]) == pgid:
                    seen_group = True
                    # Threaded fio has one process and multiple kernel tasks.
                    # A stopped/zombie leader alone does not establish that
                    # every submitting task is stopped/exited.
                    try:
                        tasks = list((entry / 'task').iterdir())
                        for task in tasks:
                            try:
                                raw = (task / 'stat').read_text()
                                state = raw[raw.rfind(')') + 2:].split()[0]
                                if state not in ('Z', 'X'):
                                    states.append(state)
                            except (FileNotFoundError, ProcessLookupError):
                                continue
                            except (OSError, ValueError, IndexError):
                                states.append('?')
                        if not tasks and fields[0] not in ('Z', 'X'):
                            states.append('?')
                    except (FileNotFoundError, ProcessLookupError):
                        continue
                    except OSError:
                        states.append('?')
            except (OSError, ValueError, IndexError):
                continue
    except OSError:
        pass
    if not states and not seen_group:
        try:
            os.killpg(pgid, 0)
            states.append('?')
        except ProcessLookupError:
            pass
        except OSError:
            states.append('?')
    return states


def supervised_io(label, callback, timeout=30.0, heartbeat=5.0, pass_fds=(),
                  descriptor_count=0, notice=None, control=None, pause_allowed=None):
    """Run one blocking local-I/O callback in a private, reaped worker.

    Values cross a bounded JSON channel; descriptors use SCM_RIGHTS. The callback
    must not call Runner/UI or depend on changing parent memory. For descriptor
    results return (JSON value, fd tuple), with the exact declared descriptor
    count. The main process never treats a deadline/signal as actual quiescence.
    This is an internal operation boundary, not an executable plugin interface.
    An active read-only observer may supply a parent-side control notification:
    pause/stop requests reach its native worker before this helper settles.
    """
    if not callable(callback) or type(descriptor_count) is not int or not 0 <= descriptor_count <= 8:
        raise CheckError('Invalid supervised local-I/O contract')
    if control is not None and not callable(control):
        raise CheckError('Invalid local-I/O control notification')
    if pause_allowed is not None and type(pause_allowed) is not bool:
        raise CheckError('Invalid local-I/O pause capability')
    if (not isinstance(timeout, (int, float)) or isinstance(timeout, bool) or
            not math.isfinite(timeout) or timeout <= 0 or
            not isinstance(heartbeat, (int, float)) or isinstance(heartbeat, bool) or
            not math.isfinite(heartbeat) or heartbeat <= 0):
        raise CheckError('Local-I/O deadline and heartbeat must be finite positive seconds')
    if threading.active_count() != 1:
        raise CheckError('Supervised local I/O requires the single-threaded control process')
    if any(type(fd) is not int or fd < 0 for fd in pass_fds):
        raise CheckError('Invalid inherited local-I/O descriptor')
    kept = tuple(sorted(set(pass_fds)))
    for fd in kept:
        os.fstat(fd)
    old_handlers = {sig: signal.getsignal(sig) for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)}
    pending = [None]
    def requested(signum, _frame):
        if pending[0] not in (signal.SIGTERM, signal.SIGHUP):
            pending[0] = signum
    # Installing here also rejects a non-main-thread call before any fork.
    signal.signal(signal.SIGINT, requested)
    parent = child = selector = None
    pid = None
    reaped = False
    quiescent = False
    exit_status = None
    received_fds = []
    accepted = False
    response = bytearray()
    response_length = None
    eof = False
    failure = None
    control_errors = []
    started = last_notice = time.monotonic()
    stop_at = None
    max_message = 2 * MIB
    notify = notice or EvidenceLog._io_notice
    def can_pause():
        return sys.stdin.isatty() if pause_allowed is None else pause_allowed
    def announce(message):
        notify(safe_text(label) + ': ' + message)
    def notify_control(event):
        nonlocal failure
        if control is None:
            return
        try:
            control(event)
        except BaseException as exc:
            # A notification defect cannot abandon the observation worker.
            # Preserve any earlier stop while proceeding with its settlement.
            item = {'event': event, 'exception_type': type(exc).__name__,
                    'message': safe_text(str(exc))[:1024]}
            if item not in control_errors and len(control_errors) < 8:
                control_errors.append(item)
            if failure is None:
                failure = SupervisionError('Local observation control notification failed',
                                           {'observer_control_errors': list(control_errors)})
            else:
                failure.stop_details = dict(getattr(failure, 'stop_details', {}),
                                            observer_control_errors=list(control_errors))
    def request_stop():
        nonlocal stop_at
        if stop_at is None:
            stop_at = time.monotonic()
            notify_control('stop')
            try:
                os.kill(pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
            try:
                os.killpg(pid, signal.SIGTERM)
                os.killpg(pid, signal.SIGCONT)
            except ProcessLookupError:
                pass
    def poll_exit():
        nonlocal reaped, quiescent, exit_status
        if not reaped:
            try:
                observed, status = os.waitpid(pid, os.WNOHANG)
                reaped = bool(observed)
                if observed:
                    exit_status = status
            except ChildProcessError:
                reaped = True
        quiescent = reaped and not owned_group_states(pid)
        return quiescent
    try:
        for sig in (signal.SIGTERM, signal.SIGHUP):
            signal.signal(sig, requested)
        if pending[0] is not None and (pending[0] != signal.SIGINT or not can_pause()):
            raise SessionStopped(signal.Signals(pending[0]).name + ' requested an orderly stop before local-I/O launch')
        parent, child = socket.socketpair()
        pid = os.fork()
        if pid == 0:
            parent.close()
            try:
                os.setsid()
                for sig in old_handlers:
                    signal.signal(sig, signal.SIG_DFL)
                keep = sorted(set(kept + (child.fileno(),)))
                previous = 0
                for fd in keep:
                    os.closerange(previous, fd)
                    previous = fd + 1
                os.closerange(previous, max(previous, int(os.sysconf('SC_OPEN_MAX'))))
                fds = ()
                try:
                    value = callback()
                    if descriptor_count:
                        value, fds = value
                        if not isinstance(fds, (tuple, list)) or len(fds) != descriptor_count:
                            raise CheckError('Wrong local-I/O descriptor count')
                        if any(type(fd) is not int or fd < 0 for fd in fds):
                            raise CheckError('Invalid local-I/O result descriptor')
                        for fd in fds:
                            os.fstat(fd)
                    result = {'ok': True, 'value': value}
                    payload = json.dumps(result, ensure_ascii=True, allow_nan=False).encode('ascii')
                    if len(payload) > max_message:
                        raise CheckError('Local-I/O result exceeded bounded message size')
                except BaseException as exc:
                    fds = ()
                    result = {'ok': False, 'error': safe_text(str(exc))[:4096],
                              'kind': type(exc).__name__, 'errno': getattr(exc, 'errno', None),
                              'details': getattr(exc, 'local_io_details', None),
                              'category': 'guard' if isinstance(exc, CheckError) else
                                          'os-error' if isinstance(exc, OSError) else 'internal',
                              'stop_kind': getattr(exc, 'stop_kind', ''),
                              'stop_details': getattr(exc, 'stop_details', {})}
                    payload = json.dumps(result, ensure_ascii=True, allow_nan=False).encode('ascii')
                packet = struct.pack('!I', len(payload)) + payload
                ancillary = [(socket.SOL_SOCKET, socket.SCM_RIGHTS,
                              struct.pack('%di' % len(fds), *fds))] if fds else []
                count = child.sendmsg([packet], ancillary)
                if count < len(packet):
                    child.sendall(packet[count:])
            except BaseException:
                pass
            finally:
                os._exit(0)
        child.close()
        child = None
        parent.setblocking(False)
        selector = selectors.DefaultSelector()
        selector.register(parent, selectors.EVENT_READ)
        while True:
            now = time.monotonic()
            if pending[0] is not None:
                signum, pending[0] = pending[0], None
                if signum == signal.SIGINT and can_pause() and failure is None:
                    CONTROL_MAILBOX.request_pause()
                    notify_control('pause')
                    announce('pause requested; this local operation must reach its boundary first')
                else:
                    if not isinstance(failure, SessionStopped):
                        previous_failure = '; earlier condition: ' + str(failure) if failure is not None else ''
                        failure = SessionStopped(signal.Signals(signum).name +
                            ' requested an orderly stop during ' + safe_text(label) + previous_failure)
                    request_stop()
            if failure is None and now - started >= timeout:
                failure = CheckError('%s exceeded %.1fs; no result/completion is credited' % (safe_text(label), timeout))
                request_stop()
            if failure is not None and stop_at is None:
                request_stop()
            if stop_at is not None:
                notify_control('settling')
            if stop_at is not None and now - stop_at >= 2:
                try:
                    os.killpg(pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
            if now - last_notice >= heartbeat:
                announce(('stop pending; ownership retained until actual worker exit' if failure else
                          'still active; result and completion remain unconfirmed') + ' (%.1fs)' % (now - started))
                last_notice = now
            for _key, _event in selector.select(min(0.1, heartbeat)):
                try:
                    data, ancillary, flags, _address = parent.recvmsg(65536, socket.CMSG_SPACE(8 * struct.calcsize('i')),
                                                                    getattr(socket, 'MSG_CMSG_CLOEXEC', 0))
                except BlockingIOError:
                    continue
                for level, kind, value in ancillary:
                    if level != socket.SOL_SOCKET or kind != socket.SCM_RIGHTS or len(value) % struct.calcsize('i'):
                        failure = failure or CheckError('Invalid local-I/O descriptor message')
                        continue
                    for offset in range(0, len(value), struct.calcsize('i')):
                        fd = struct.unpack('i', value[offset:offset + struct.calcsize('i')])[0]
                        os.set_inheritable(fd, False)
                        received_fds.append(fd)
                if flags & (getattr(socket, 'MSG_CTRUNC', 0) | getattr(socket, 'MSG_TRUNC', 0)):
                    failure = failure or CheckError('Truncated local-I/O message')
                if len(received_fds) > descriptor_count:
                    failure = failure or CheckError('Unexpected local-I/O descriptors')
                if not data:
                    eof = True
                    selector.unregister(parent)
                else:
                    response.extend(data)
                    if response_length is None and len(response) >= 4:
                        response_length = struct.unpack('!I', response[:4])[0]
                        del response[:4]
                        if not 0 < response_length <= max_message:
                            failure = failure or CheckError('Invalid local-I/O response length')
                    if len(response) > max_message or (response_length is not None and len(response) > response_length):
                        failure = failure or CheckError('Excess local-I/O response bytes')
                    if len(response) > max_message:
                        del response[max_message:]
                if failure is not None:
                    request_stop()
            if poll_exit() and eof:
                break
        if failure is not None:
            raise failure
        if exit_status != 0:
            raise CheckError('Local-I/O worker did not exit successfully')
        if response_length is None or len(response) != response_length:
            raise CheckError('Local-I/O worker exited without a complete result')
        try:
            result = strict_json_loads(response.decode('ascii'))
        except (ValueError, UnicodeError, RecursionError) as exc:
            raise CheckError('Malformed local-I/O result') from exc
        if not isinstance(result, dict) or type(result.get('ok')) is not bool:
            raise CheckError('Malformed local-I/O acknowledgement')
        if result['ok'] is not True:
            number = result.get('errno')
            message = result.get('error', 'Local-I/O failed')
            kind, stop_kind = result.get('kind'), result.get('stop_kind', '')
            details = result.get('stop_details', {})
            if (not isinstance(message, str) or not isinstance(details, dict) or
                    not isinstance(kind, str) or not isinstance(stop_kind, str)):
                raise SupervisionError('Malformed local-I/O error evidence')
            known_errors = {'SessionStopped': SessionStopped, 'Cancelled': Cancelled,
                            'OperatorQuit': OperatorQuit, 'SkipStep': SkipStep,
                            'IdentityConflict': IdentityConflict, 'ReviewRequired': ReviewRequired}
            if kind in known_errors:
                error = known_errors[kind](message)
                error.stop_details = details
            elif stop_kind in TARGET_STOP_KINDS:
                error = TargetStateStop(stop_kind, message, details)
            elif result.get('category') == 'guard' and stop_kind != 'supervisor-error':
                error = CheckError(message)
            elif result.get('category') == 'os-error' and type(number) is int:
                error = OSError(number, message)
            else:
                error = SupervisionError(message, dict(details, exception_type=kind))
            error.local_io_details = result.get('details')
            raise error
        if len(received_fds) != descriptor_count:
            raise CheckError('Local-I/O response lacks required descriptors')
        accepted = True
        return (result.get('value'), tuple(received_fds)) if descriptor_count else result.get('value')
    finally:
        if pid and not quiescent:
            # No asynchronous orphan release: even audit/UI failures retain
            # ownership until the local worker can no longer perform I/O.
            try:
                request_stop()
                waited = last = time.monotonic()
                while not poll_exit():
                    now = time.monotonic()
                    notify_control('settling')
                    if now - waited >= 2:
                        try:
                            os.killpg(pid, signal.SIGKILL)
                        except ProcessLookupError:
                            pass
                    if now - last >= heartbeat:
                        EvidenceLog._io_notice(safe_text(label) + ': waiting for blocked local worker to exit; ownership retained')
                        last = now
                    time.sleep(0.05)
            except OSError:
                # Failure to establish worker quiescence is never a safe release.
                while not poll_exit():
                    notify_control('settling')
                    EvidenceLog._io_notice(safe_text(label) + ': cannot establish local worker exit; ownership retained')
                    time.sleep(min(heartbeat, 1.0))
        if selector is not None:
            selector.close()
        for endpoint in (parent, child):
            if endpoint is not None:
                endpoint.close()
        if not accepted:
            for fd in received_fds:
                try:
                    os.close(fd)
                except OSError:
                    pass
        for sig, handler in old_handlers.items():
            signal.signal(sig, handler)


NATIVE_PROCESS_MODELS = frozenset((
    "smartctl", "lsblk", "blockdev", "fuser", "dd", "fio", "wipefs", "parted",
    "partprobe", "udevadm", "mkfs.ext4", "mke2fs", "e2fsck", "sg_requests",
    "sg_sync", "sg_readcap", "sg_inq", "sg_logs", "sg_start", "hdparm", "nvme",
    "blkdiscard", "journalctl", "dmesg", "zpool"))


def command_process_model(argv):
    """Admit only the finite code-owned native utility/process configurations.

    Commands are still checked by their preservation grammar and tool identity.
    These utilities run in the launched session; fio workloads explicitly use
    one thread job rather than a new-session forked job. No arbitrary shell,
    interpreter, job file, helper program or external engine is a production
    backend. This is not a universal descendant/daemon containment mechanism.
    """
    name = Path(argv[0]).name
    if name not in NATIVE_PROCESS_MODELS:
        raise CheckError("No qualified native process model for backend: " + name)
    return "threaded-session" if name == "fio" and "--thread=1" in argv else "same-session"


class Runner:
    """One supervisor for commands, output, deadlines and interactive pauses.

    Workers have a private session and inherit ownership FDs. Cancellation and
    skipping never return while a managed worker can still issue I/O. A kernel
    blocked task may survive every signal; its ownership remains held.
    """
    simulated = False

    def __init__(self, ui=None, heartbeat=15.0):
        self.ui = ui or UI()
        self.heartbeat = heartbeat
        self.pass_fds = []
        self.history = []
        self.command_seconds = 0.0
        self.paused_seconds = 0.0
        self.last_result = None
        self.dispatch_reservation = None
        self.capture_limit = 16 * MIB
        self.active = None
        self._active_observer_control = None
        self._active_observer_can_pause = False
        self.audit_output = 'normal'
        self.pending_diagnostics = []
        self.diagnostics_evicted = 0
        self.last_visible_argv = None
        self.interactive = False
        self.pause_mode = 'boundary'
        self.resume_check = None
        self.blocked_reason = ""
        self.operation_label = ''
        self.target_label = ''
        self.cancel_grace = 10.0
        self.kill_grace = 30.0
        self.tick_check = None
        self.tick_interval = 30.0
        self.stall_seconds = 300.0
        self.state = 'quiescent'
        self.control = CONTROL_MAILBOX if CONTROL_ACTIVE else ControlMailbox()
        self.quit_confirmed = False
        self.stop_reason = ''
        self.tool_versions = {}
        self.tool_bindings = {}
        self.invocation_id = os.urandom(8).hex()
        self.command_sequence = 0
        self.diagnostic_sequence = 0
        self.target_context = None
        self.observations = []
        self.observation_events = []
        self._observation_ids = set()
        self._terminal_observations = {}
        self._terminal_sources = weakref.WeakValueDictionary()
        self._observation_target_bindings = {}
        self._presented_diagnostics = set()

    def set_target_context(self, device=None, reference=""):
        """Attach the observed target scope without any extra probe or command."""
        if device is None:
            payload = {"reference": str(reference)}
            fields = {"path": str(reference)}
        else:
            payload = {"path": device.path, "identity": device.identity(), "sys_path": device.sys_path}
            fields = {"path": device.path, "identity": tuple(device.identity()),
                      "binding": "observed-device", "major_minor": device.major_minor,
                      "diskseq": device.diskseq, "sys_path": device.sys_path,
                      "controller": device.controller, "nsid": device.nsid, "sg": device.sg, "protocol": device.protocol,
                      "size": device.size, "logical": device.logical, "physical": device.physical,
                      "readonly": device.readonly, "mounts": tuple(device.mounts), "holders": tuple(device.holders)}
        epoch = hashlib.sha256((self.invocation_id + json.dumps(payload, sort_keys=True)).encode("utf-8")).hexdigest()[:24]
        self.target_context = TargetContext(epoch=epoch, **fields)
        self.ui.events.bind_target(epoch, dataclasses.asdict(self.target_context))
        return self.target_context

    def observation_record(self, result):
        provenance = result.provenance
        source = dataclasses.asdict(provenance) if provenance is not None else {}
        command_id = source.get("command_id", "")
        token = command_id or getattr(result, "_diagnostic_id", "")
        if not token:
            self.diagnostic_sequence += 1
            token = "D%s-%06d" % (self.invocation_id, self.diagnostic_sequence)
            result._diagnostic_id = token
        raw = json.dumps({"stdout": result.stdout, "stderr": result.stderr}, sort_keys=True, ensure_ascii=False).encode("utf-8")
        log = getattr(self.ui, "log", None)
        logged = bool(log and log.active and not log.failed and log.level in ('verbose', 'debug'))
        return {"id": token, "command_id": command_id, "kind": "synthetic" if source.get("simulated") else "captured",
                "argv": list(result.argv), "status": result.returncode,
                "captured_start_utc": source.get("started_utc", ""),
                "captured_end_utc": source.get("finished_utc", ""),
                "target_context": source.get("target_context"),
                "complete": bool(source.get("finished_utc")) and not (result.truncated or result.interrupted or result.timed_out or result.skipped or result.stop_kind),
                "capture_truncated": result.truncated, "stop_kind": result.stop_kind,
                "stop_details": copy.deepcopy(result.stop_details), "cleanup_causes": copy.deepcopy(result.cleanup_causes),
                "causes": list(command_failure_causes(result)) if result.returncode or result.stop_kind else [],
                "actor_state": result.actor_state, "provenance": source or None,
                "process_model": result.process_model, "elapsed_seconds": result.elapsed,
                "paused_seconds": result.pause_seconds,
                "raw_reference": {"sha256": hashlib.sha256(raw).hexdigest(),
                    "retention": "complete-event-log-and-result" if logged else "bounded-result-only",
                    "log_path": str(log.path) if logged else ""}}

    def record_observation(self, result):
        record = self.observation_record(result)
        if not record["command_id"] or record["command_id"] in self._observation_ids:
            raise CheckError("A terminal observation needs one unique command identity")
        self._observation_ids.add(record["command_id"])
        self._terminal_observations[record["command_id"]] = copy.deepcopy(record)
        self._terminal_sources[record["command_id"]] = result
        self.observations.append(copy.deepcopy(record))
        self.ui.event('observation.terminal', record, 'debug', record['command_id'])
        for entry in self.pending_diagnostics:
            if entry.get("source_result") is result:
                entry["observation"] = copy.deepcopy(record)

    def annotate_observation(self, result):
        """Retain a later output/cleanup failure without inventing a second command."""
        record = self.observation_record(result)
        identifier = record["command_id"]
        if self._terminal_sources.get(identifier) is not result:
            raise CheckError("Terminal annotation does not belong to this invocation")
        self._terminal_observations[identifier] = copy.deepcopy(record)
        prior = next((item for item in self.observations if item["id"] == record["id"]), None)
        if prior is not None and prior != record:
            self.observation_events.append({"observation_id": record["id"], "state": "terminal-annotation",
                                            "stop_kind": result.stop_kind, "time": EvidenceLedger.timestamp()})
            prior.update(copy.deepcopy(record))
            for entry in self.pending_diagnostics:
                if entry.get("source_result") is result:
                    entry["observation"] = copy.deepcopy(record)

    def terminal_observation(self, source, target=None, successful=False, since=None):
        """Validate a retained terminal source, not a mutable report dictionary."""
        identifier = source if isinstance(source, str) else getattr(getattr(source, "provenance", None), "command_id", "")
        record = self._terminal_observations.get(identifier)
        if record is None:
            raise CheckError("Completion needs a terminal observation owned by this invocation")
        if not isinstance(source, str):
            if self._terminal_sources.get(identifier) is not source:
                raise CheckError("Completion source is a copied or foreign command result")
            current = self.observation_record(source)
            fields = ("argv", "status", "complete", "capture_truncated", "stop_kind", "stop_details",
                      "cleanup_causes", "causes", "actor_state", "provenance", "process_model")
            if any(current[name] != record[name] for name in fields) or current["raw_reference"]["sha256"] != record["raw_reference"]["sha256"]:
                raise CheckError("Completion source changed after terminal evidence was retained")
        provenance = record.get("provenance") or {}
        if not provenance or tuple(record["argv"]) != tuple(provenance.get("requested_argv", ())):
            raise CheckError("Terminal command and provenance disagree")
        if target is not None:
            context = record.get("target_context") or {}
            expected = dataclasses.asdict(target)
            fields = ("epoch", "identity", "binding", "path", "major_minor", "diskseq", "sys_path",
                      "controller", "nsid", "sg", "protocol", "size", "logical", "physical")
            original_matches = all(context.get(name) == expected[name] for name in fields)
            verified = self._observation_target_bindings.get(identifier, {})
            verified_matches = all(verified.get(name) == expected[name] for name in fields)
            if expected["binding"] != "observed-device" or not (original_matches or verified_matches):
                raise CheckError("Completion belongs to another target epoch, scope or geometry")
        start, end = provenance.get("started_monotonic"), provenance.get("finished_monotonic")
        if (type(start) not in (int, float) or type(end) not in (int, float) or
                not math.isfinite(start) or not math.isfinite(end) or start > end):
            raise CheckError("Completion observation has no valid monotonic capture interval")
        if since is not None and start < since:
            raise CheckError("Completion observation is stale for this operation")
        if successful and (type(record["status"]) is not int or record["status"] != 0 or
                not record["complete"] or record["actor_state"] != "terminated" or record["cleanup_causes"]):
            raise CheckError("Completion needs successful, complete evidence after established termination")
        return copy.deepcopy(record)

    def confirm_discovery_observation(self, source, device):
        """Retain later verified attribution without rewriting the captured context.

        Native discovery learns protocol and identity from its SMART response.
        After revalidation establishes that device, bind the original response
        through its unchanged kernel instance/scope and native identity fields.
        This adds no command, freshness, completed work or execution authority.
        """
        record = self.terminal_observation(source)
        captured = record.get("target_context") or {}
        fields = ("path", "major_minor", "diskseq", "sys_path", "controller", "nsid", "sg", "size", "logical", "physical")
        if (captured.get("binding") != "observed-device" or
                any(captured.get(name) != getattr(device, name) for name in fields) or
                captured.get("protocol") not in ("", "unknown", device.protocol)):
            raise CheckError("Discovery attribution has a changed kernel target, scope or geometry")
        if (not record["complete"] or record["actor_state"] != "terminated" or record["cleanup_causes"] or
                Path(source.argv[0]).name != "smartctl" or "--json=o" not in source.argv or source.argv[-1] != device.path):
            raise CheckError("Discovery attribution needs the complete matching native SMART observation")
        validate_smart_binding(device, smart_response(source))
        context = dataclasses.asdict(self.set_target_context(device))
        if context == captured:
            return
        identifier = record["command_id"]
        previous = self._observation_target_bindings.get(identifier)
        if previous is not None and previous != context:
            raise CheckError("A captured observation cannot be attributed to another verified target")
        if previous is None:
            self._observation_target_bindings[identifier] = copy.deepcopy(context)
            self.observation_events.append({"observation_id": identifier, "state": "target-attribution-verified",
                "captured_target_context": copy.deepcopy(captured), "verified_target_context": copy.deepcopy(context),
                "time": EvidenceLedger.timestamp()})

    def mark_diagnostic_recovered(self, original, equivalent, reason):
        before, after = self.observation_record(original), self.observation_record(equivalent)
        event = {"observation_id": before["id"], "state": "recovered-optional",
                 "equivalent_observation_id": after["id"], "reason": str(reason), "time": EvidenceLedger.timestamp()}
        self.observation_events.append(event)
        self.ui.event('observation.recovery', event, 'debug', before['command_id'])
        for entry in self.pending_diagnostics:
            if entry.get("source_result") is original:
                entry["recovery"] = copy.deepcopy(event)

    def process_model(self, argv):
        return command_process_model(argv)

    def dispatch_entered(self, argv, command_id=""):
        """Record the charge boundary before announcement and native spawn."""
        reservation = self.dispatch_reservation
        if reservation is None:
            return
        if reservation.argv != tuple(argv):
            raise AuthorityConflict("Recovery dispatch does not match its reserved command")
        if reservation.entered and reservation.command_id != command_id:
            raise AuthorityConflict("A recovery reservation cannot launch a second command")
        reservation.entered = True
        reservation.command_id = command_id
        reservation.simulated = self.simulated

    def command_started(self, argv, executable=""):
        """Snapshot provenance without running another utility or target probe."""
        identity = ()
        version, version_state = "", "not-observed"
        if self.simulated:
            executable, version_state = "", "synthetic"
        elif executable:
            try:
                observed = os.stat(executable)
                identity = (observed.st_dev, observed.st_ino, observed.st_size,
                            observed.st_mtime_ns, observed.st_ctime_ns)
            except OSError:
                pass  # Launch still fails through the supervised Popen path.
            cached = self.tool_versions.get(executable)
            if identity and cached is not None and cached[0] == identity:
                version, version_state = cached[1], "reported"
        self.command_sequence += 1
        provenance = CommandProvenance(tuple(argv), executable, identity, version, version_state,
            datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="microseconds"),
            simulated=self.simulated, command_id="C%s-%06d" % (self.invocation_id, self.command_sequence),
            target_context=self.target_context, started_monotonic=time.monotonic())
        self.ui.events.start_command(provenance.command_id, argv, executable=executable,
                                     supplied_input=None, simulated=self.simulated)
        return provenance

    def command_finished(self, result, provenance):
        """Attach immutable provenance and retain version observations by file."""
        version, state = provenance.reported_version, provenance.version_state
        arguments = provenance.requested_argv[1:]
        name = Path(provenance.requested_argv[0]).name
        known_query = next((query for tool, _category, query in HOST_TOOL_QUERIES if tool == name), None)
        version_query = arguments == ("--version",) or arguments == known_query
        if (version_query
                and result.returncode == 0 and not (result.interrupted or result.timed_out or
                    result.truncated or result.skipped)):
            lines = [line.strip() for line in (result.stdout + "\n" + result.stderr).splitlines()
                     if line.strip()]
            if lines:
                version = safe_text(lines[0])[:512]
                if not provenance.simulated and provenance.executable_identity:
                    state = "reported"
                    self.tool_versions[provenance.resolved_executable] = (
                        provenance.executable_identity, version)
                    self.tool_bindings[provenance.requested_argv[0]] = (
                        provenance.resolved_executable, provenance.executable_identity)
        result.provenance = dataclasses.replace(provenance, reported_version=version,
            version_state=state,
            finished_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="microseconds"),
            finished_monotonic=time.monotonic())
        self.last_result = result
        if self.simulated and result.actor_state == "unobserved":
            result.actor_state = "terminated"
        self.record_observation(result)
        if self.simulated:
            for stream in ('stdout', 'stderr'):
                if self.ui.events.has_open_stream(provenance.command_id, stream):
                    self.ui.events.native_bytes(provenance.command_id, stream,
                                                getattr(result, stream).encode('utf-8', 'surrogatepass'))
                    self.ui.events.close_stream(provenance.command_id, stream, complete=True)
        if not any(arg.startswith("--json") or arg == "--output-format=json" for arg in provenance.requested_argv):
            excerpt = (result.stderr or result.stdout)[:512]
            if excerpt:
                self.ui.event("command.excerpt", {"text": safe_output(excerpt),
                              "truncated": result.truncated or len(result.stderr or result.stdout) > 512},
                              "native", provenance.command_id)
        self.ui.events.finish_command(provenance.command_id, {
            'status': result.returncode, 'interrupted': result.interrupted,
            'timed_out': result.timed_out, 'stop_kind': result.stop_kind,
            'actor_state': result.actor_state, 'elapsed_seconds': result.elapsed,
            'capture_truncated': result.truncated, 'cleanup_causes': result.cleanup_causes})
        self.ui.record("Command provenance: " + json.dumps(dataclasses.asdict(result.provenance),
                       sort_keys=True) + "\n", "debug")
        return result

    def validate_tool_binding(self, provenance):
        """A changed executable cannot inherit an earlier capability decision."""
        if provenance.simulated:
            return
        binding = self.tool_bindings.get(provenance.requested_argv[0])
        if binding is not None and binding != (provenance.resolved_executable,
                                                provenance.executable_identity):
            raise CheckError("Executable changed after its capability observation: " +
                             provenance.requested_argv[0] +
                             "; start a new invocation and review the tools and plan again")

    @property
    def active_pid(self):
        return self.active.pid if self.active is not None else None

    @property
    def active_pgid(self):
        return self.active_pid

    def available(self, name):
        return shutil.which(name, path=SAFE_PATH) is not None

    def local_io(self, label, callback, timeout=30.0, descriptor_count=0,
                 allow_active=False, pass_fds=()):
        """Supervise an internal blocking observation or descriptor open.

        allow_active is reserved for read-only monitoring of the currently owned
        target. It does not replace or mutate the active native-worker record.
        """
        if self.active is not None and not allow_active:
            raise CheckError('Nested local I/O requires an explicit read-only monitoring boundary')
        if self.simulated:
            return callback()
        owner = self.active if allow_active else None
        if owner is not None and not callable(self._active_observer_control):
            raise SupervisionError('Active observation lacks its native control contract')
        def notice(message):
            quiet = self.ui.quiet_depth
            self.ui.quiet_depth = 0
            try:
                self.ui.say(message, 'WARN' if 'stop pending' in message else 'STEP')
            finally:
                self.ui.quiet_depth = quiet
        try:
            options = dict(timeout=timeout, heartbeat=min(max(self.heartbeat, 0.1), 5.0),
                           pass_fds=tuple(self.pass_fds) + tuple(pass_fds),
                           descriptor_count=descriptor_count, notice=notice)
            if owner is not None:
                options['control'] = self._active_observer_control
                options['pause_allowed'] = self._active_observer_can_pause
            return supervised_io(label, callback, **options)
        except SessionStopped as exc:
            self.stop_reason = str(exc)
            raise
        except (TargetStateStop, SupervisionError, Cancelled):
            raise
        except (CheckError, OSError, UnicodeError) as exc:
            if allow_active:
                raise TargetStateStop('observer-unavailable', str(exc),
                    dict(getattr(exc, 'stop_details', {}), exception_type=type(exc).__name__)) from exc
            raise

    def display_native(self, argv, requested=True):
        mode = self.audit_output
        if mode in ('debug', 'full'):
            return True
        machine = any(str(x).startswith('--json') or str(x) == '--output-format=json' for x in argv)
        if machine:
            return False
        if Path(str(argv[0])).name == 'dd' and 'status=progress' in argv:
            return False
        if mode in ('verbose', 'native'):
            return requested
        return False

    def present_native_result(self, result, requested=True):
        """Normal mode shows a completed excerpt instead of an unbounded stream."""
        argv = result.argv
        machine = any(str(x).startswith('--json') or str(x) == '--output-format=json' for x in argv)
        command = Path(str(argv[0])).name
        if (self.audit_output != 'normal' or not requested or machine
                or command in ('nvme', 'lspci', 'sg_logs', 'sg_vpd', 'sg_inq', 'hdparm', 'journalctl')
                or (command == 'dd' and 'status=progress' in argv)):
            return False
        text = result.stdout + ('\n' if result.stdout and result.stderr and not result.stdout.endswith('\n') else '') + result.stderr
        if text:
            self.ui.native_report(text, log=False)
        return bool(text)

    def remember_diagnostic(self, result, reason=''):
        """Keep bounded failure context while a routine probe is quiet."""
        lines = result.stderr.splitlines()
        if result.stdout:
            if result.stdout.lstrip().startswith('{'):
                try:
                    data = json.loads(result.stdout)
                    metadata = data.get('smartctl', {}) if isinstance(data, dict) else {}
                    messages = metadata.get('messages', []) if isinstance(metadata, dict) else []
                    lines += [message['string'] for message in messages if isinstance(message, dict) and isinstance(message.get('string'), str)] if isinstance(messages, list) else []
                    lines += smart_diagnostic_lines(data, result)
                    native = extract_smart_native(data)
                    if native:
                        lines += native.splitlines()
                    lines = list(dict.fromkeys(lines))
                except (ValueError, TypeError, RecursionError):
                    pass
                if not lines:
                    lines = ['Machine response did not establish a usable result; --output debug shows the raw body.']
            else:
                lines += result.stdout.splitlines()
        selected, shortened = diagnostic_excerpt(lines)
        observation = self.observation_record(result)
        if observation["id"] in self._presented_diagnostics:
            return
        entry = next((entry for entry in self.pending_diagnostics if entry.get("source_result") is result), None)
        if entry is None:
            entry = {"source_result": result}
            self.pending_diagnostics.append(entry)
        entry.update(observation=observation, reason=str(reason), lines=selected, shortened=shortened)
        self.ui.event('diagnostic.retained', {'observation': observation, 'reason': str(reason),
                      'excerpt': selected, 'excerpt_shortened': shortened}, 'debug')
        evicted = max(0, len(self.pending_diagnostics) - 16)
        if evicted:
            self.diagnostics_evicted += evicted
            self.ui.event('diagnostic.excerpt_evicted', {'count': evicted,
                          'total': self.diagnostics_evicted, 'retained': 16,
                          'meaning': 'Only the bounded display queue; full selected events remain governed by the sink contract'}, 'display')
            self.pending_diagnostics = self.pending_diagnostics[-16:]

    def show_diagnostics(self):
        pending, self.pending_diagnostics = self.pending_diagnostics, []
        if self.diagnostics_evicted:
            self.ui.text('%s earlier diagnostic excerpts were evicted from the bounded display queue. '
                         'This display is incomplete; only a healthy complete log retains all observed events.' % self.diagnostics_evicted,
                         role='warning')
            self.diagnostics_evicted = 0
        for entry in pending:
            observation = entry["observation"]
            argv, status = observation["argv"], observation["status"]
            reason, lines, shortened = entry["reason"], entry["lines"], entry["shortened"]
            self._presented_diagnostics.add(observation["id"])
            capture = observation["captured_end_utc"] or observation["captured_start_utc"]
            self.ui.text("Captured diagnostic %s | %s" % (observation["id"], capture or "capture time not recorded"), role="secondary")
            context = observation.get("target_context") or {}
            if context:
                self.ui.text("Captured target: %s | epoch %s" % (context.get("path", "unknown"), context.get("epoch", "unknown")), role="secondary")
            self.ui.text("Captured source: " + shlex.join(argv))
            self.ui.text('Diagnostic status %s%s%s' % (status, ': ' + reason if reason else '',
                         '; incomplete capture/operation' if not observation["complete"] else '; completed capture'))
            recovery = entry.get("recovery")
            if recovery and not self.ui.debug:
                self.ui.text("Recovered optional query: %s. Equivalent observation %s; original status retained." %
                             (recovery["reason"], recovery["equivalent_observation_id"]), role="recovery")
                continue
            if argv and Path(argv[0]).name == 'smartctl' and status:
                self.ui.text('SMART status: ' + '; '.join(smart_exit_bits(status)))
            if self.ui.output == 'normal':
                self.ui.native_report('\n'.join(lines) + '\n', log=False, omitted=shortened)
            else:
                for line in lines:
                    self.ui.text(line, '  ')
            if shortened and self.ui.output != 'normal':
                self.ui.text('Selected diagnostic context shown; --output debug or a debug log retains the complete response.')
        return bool(pending)

    def report_suppressed_error(self, result, displayed):
        if not result.returncode:
            notices = native_warning_lines(result)
            if notices and not displayed:
                if self.ui.quiet_depth and not self.ui.debug:
                    self.remember_diagnostic(result, 'Native warning requires review')
                else:
                    if self.ui.output == 'normal':
                        self.ui.native_report('\n'.join(notices) + '\n', log=False)
                    else:
                        for line in notices:
                            self.ui.say(line, 'WARN')
            return
        if Path(result.argv[0]).name == 'fuser' and result.returncode == 1 and not result.stderr.strip():
            return
        if self.ui.quiet_depth and not self.ui.debug:
            self.remember_diagnostic(result)
        elif not displayed:
            self.remember_diagnostic(result)
            self.show_diagnostics()

    def _interactive_input(self):
        try:
            fd = sys.stdin.fileno()
            return fd if self.interactive and sys.stdin.isatty() and os.isatty(fd) else None
        except (AttributeError, OSError, ValueError):
            return None

    def _pause_display(self, state, command='', progress='', elapsed=0.0, autonomous=False, controls=True):
        self.ui.finish_progress()
        self.ui.section('Procedure paused' if state == 'paused' else 'Pause requested')
        if self.target_label:
            self.ui.field('Target', self.target_label)
        self.ui.field('Activity', self.operation_label or 'Current command')
        self.ui.field('State', state)
        if command:
            self.ui.say('$ ' + command)
        self.ui.field('Elapsed', '%.1fs wall time; ownership retained' % elapsed)
        if progress:
            self.ui.text(progress)
        if autonomous:
            self.ui.text('Firmware activity continues. Only progression to the next operation is paused.')
        elif state in ('paused', 'pause requested', 'kernel-blocked'):
            self.ui.text('Suspending userspace does not cancel queued I/O or prove persistence.')
        else:
            self.ui.text('This command finishes at its safe boundary; no next command starts while this menu is open.')
        if controls:
            self._pause_controls()

    def _pause_controls(self, quitting=False, control=None):
        if quitting:
            self.ui.text('No returns to Resume; no work restarts.', role='secondary')
        else:
            self.ui.text('Ctrl+C keeps these controls open.', role='secondary')
        panel = self.ui.panel('Quit this run?' if quitting else 'Resume this run',
                              ('yes', 'no') if quitting else ('yes', 'no', 'skip'), 'no', 'no')
        if control is not None:
            control.reset(panel.label, panel.actions, panel.default, panel.escape)
        else:
            self.ui.text(self.ui.choice_text(panel), role='strong')
            self.ui.text(self.ui.prompt_text(panel), role='strong')

    @staticmethod
    def _pause_choice(choice, quitting=False):
        if choice == '\x1b':
            choice = 'no'
        if quitting:
            if choice in ('y', 'yes'):
                return 'quit'
            if choice in ('', 'n', 'no', 'b', 'back'):
                return 'review'
            return 'invalid'
        if choice in ('y', 'yes', 'r', 'resume'):
            return 'resume'
        if choice in ('', 'n', 'no', 'c', 'cancel', 'q', 'quit', 'stop', 'exit'):
            return 'confirm'
        return 'skip' if choice in ('s', 'skip') else 'invalid'

    def pause_point(self, label='', autonomous=False):
        """Interactive hold at an existing safe boundary, e.g. a firmware wait.

        Consume a deferred request in ordinary code, never a signal handler. SIGTERM,
        SIGHUP and EOF cancel without an unanswered prompt.
        """
        fd = self._interactive_input()
        if fd is None:
            self.stop_reason = 'Interrupted without an interactive terminal'
            raise SessionStopped(self.stop_reason)
        old_label = self.operation_label
        old_quiet = self.ui.quiet_depth
        self.ui.quiet_depth = 0
        if label:
            self.operation_label = label
        old_handlers = {s: signal.getsignal(s) for s in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)}
        pending = [False, False]
        def request(signum, _frame):
            pending[0 if signum == signal.SIGINT else 1] = True
            if signum != signal.SIGINT and not self.stop_reason:
                self.stop_reason = signal.Signals(signum).name + ' requested an orderly stop'
        selector = None
        control = None
        started = time.monotonic()
        last_check = started
        try:
            for signum in old_handlers:
                signal.signal(signum, request)
            selector = selectors.DefaultSelector()
            selector.register(fd, selectors.EVENT_READ)
            self.state = 'waiting' if autonomous else 'paused'
            self._pause_display(self.state, autonomous=autonomous, controls=False)
            control = self.ui.control_input('Resume this run', ('yes', 'no', 'skip'), default='no', escape='no', fd=fd)
            quitting = False
            while True:
                now = time.monotonic()
                if CONTROL_MAILBOX.consume_pause():
                    pending[0] = True
                if self.tick_check and now - last_check >= self.tick_interval:
                    self.tick_check()
                    last_check = now
                if pending[1]:
                    raise SessionStopped(self.stop_reason or 'Termination requested while paused')
                if pending[0]:
                    pending[0] = False
                    self.ui.text('Still paused.')
                    self._pause_controls(quitting, control)
                answers = []
                for _key, _event in selector.select(0.25):
                    data = os.read(fd, 4096)
                    if not data:
                        self.stop_reason = 'Terminal input ended while paused'
                        raise SessionStopped(self.stop_reason)
                    try:
                        answer = control.feed(data)
                    except EOFError:
                        self.stop_reason = 'Terminal input ended while paused'
                        raise SessionStopped(self.stop_reason)
                    except KeyboardInterrupt:
                        pending[0] = True
                        continue
                    if answer is not None:
                        answers.append(answer)
                if not answers:
                    answer = control.poll()
                    if answer is not None:
                        answers.append(answer)
                for answer in answers[:1]:
                    choice = answer.strip().lower()
                    self.ui.record('Pause action%s: %s\n' % (' (quit confirmation)' if quitting else '', safe_text(choice) or 'no'))
                    action = self._pause_choice(choice, quitting)
                    if action == 'resume':
                        if self.resume_check:
                            self.resume_check()
                        if pending[0] or pending[1] or CONTROL_MAILBOX.pause_pending:
                            continue
                        self.ui.say('Resuming at the existing boundary; completed work is retained.')
                        return time.monotonic() - started
                    if action == 'skip':
                        raise SkipStep('Operator skipped this step at a safe boundary')
                    if action == 'quit':
                        raise OperatorQuit('Operator confirmed quit at a safe boundary')
                    if action in ('confirm', 'review'):
                        quitting = action == 'confirm'
                    else:
                        self.ui.text('Choose a displayed action.', role='warning')
                    self._pause_controls(quitting, control)
        finally:
            original_error = sys.exc_info()[1]
            close_error = None
            try:
                if control is not None:
                    control.close()
            except Exception as exc:
                close_error = exc
            finally:
                if selector:
                    selector.close()
                for signum, handler in old_handlers.items():
                    signal.signal(signum, handler)
                if pending[0]:
                    CONTROL_MAILBOX.request_pause()
                self.operation_label = old_label
                self.ui.quiet_depth = old_quiet
                self.state = 'quiescent'
            if close_error is not None:
                if original_error is None:
                    raise close_error
                self.ui._fallback('Terminal cleanup also failed after the original stop: ' + safe_text(close_error) + '\n')

    def run(self, argv, timeout=0.0, display=True, announce=True):
        _raise_if_session_stopped(self)
        controller = vars(self).get("recovery_controller")
        if isinstance(controller, RecoveryController) and controller.dispatch_route is not None:
            timeout = controller.timeout(controller.dispatch_route, timeout)
        if isinstance(controller, RecoveryController) and controller.active_route is not None and not controller.dispatch_depth:
            return controller.dispatch(controller.active_route, argv,
                lambda: self._run(argv, timeout=controller.timeout(controller.active_route, timeout), display=display, announce=announce))
        return self._run(argv, timeout=timeout, display=display, announce=announce)

    def _run(self, argv, timeout=0.0, display=True, announce=True):
        _raise_if_session_stopped(self)
        if getattr(self, 'blocked_reason', '') or getattr(self.ui, 'output_failed', False):
            raise CheckError('Native commands disabled after audit/supervision failure; start a newly audited invocation')
        if self.active is not None:
            raise CheckError('Nested command launch during active supervision is prohibited')
        argv = [str(x) for x in argv]
        validate_command_contract(argv)
        process_model = self.process_model(argv)
        if process_model not in ("same-session", "threaded-session"):
            raise CheckError("Native backend returned an unqualified process model")
        if not argv or not self.available(argv[0]):
            raise CheckError('Required executable unavailable: ' + (argv[0] if argv else '<empty>'))
        requested_display = display
        display = self.display_native(argv, display)
        announce = announce or self.audit_output in ('debug', 'full')
        machine = any(x.startswith('--json') or x == '--output-format=json' for x in argv)
        native_progress = Path(argv[0]).name == 'dd' and 'status=progress' in argv
        capture = CommandOutputCapture(self.capture_limit,
            fio_json=Path(argv[0]).name == 'fio' and '--output-format=json' in argv)
        fio_stream = capture.fio
        progress_interval = 1.0 if native_progress else None
        if fio_stream:
            interval = next((part.split('=', 1)[1] for part in argv
                             if part.startswith('--status-interval=')), '')
            if interval.isdecimal() and int(interval) > 0:
                progress_interval = float(interval)
        # Do not turn a short preference into a timeout before the next native
        # status report is due. No watchdog is inferred for quiet commands.
        watchdog_limit = (max(self.stall_seconds, 2 * progress_interval)
                          if self.stall_seconds > 0 and progress_interval else 0.0)
        fio_frames_seen = 0
        real_argv = [shutil.which(argv[0], path=SAFE_PATH)] + argv[1:]
        provenance = self.command_started(argv, real_argv[0])
        self.validate_tool_binding(provenance)
        self.dispatch_entered(argv, provenance.command_id)
        self.history.append(list(argv))
        if announce:
            self.ui.say('$ ' + shlex.join(argv))
            if not self.ui.quiet_depth or self.ui.debug:
                self.last_visible_argv = tuple(argv)
        else:
            self.ui.record(self.ui._stamp() + ' $ ' + shlex.join(argv) + '\n', 'debug')
        started = time.monotonic()
        # Utility execution must not inherit Python injection, shell startup,
        # dynamic loader or application-specific override variables.
        env = dict(PATH=SAFE_PATH, LC_ALL='C', LANG='C', PAGER='cat',
                   SYSTEMD_PAGER='cat', TERM=os.environ.get('TERM', 'dumb'))
        proc = sel = None
        last_output = last_heartbeat = last_progress = last_check = started
        progress_tail = ''
        progress_total = progress_measurement = None
        progress_high_water = 0
        progress_active_at = None
        stall_reason = ''
        if native_progress and any(part.startswith('iflag=') and 'count_bytes' in part for part in argv):
            count_arg = next((part[6:] for part in argv if part.startswith('count=')), '')
            if count_arg.isdecimal():
                progress_total = int(count_arg)
        if fio_stream:
            progress_total = fio_progress_total(argv)
        progress_label = transfer_work_label(argv)
        if progress_total is not None and announce:
            self.ui.field("Progress", progress_label + "; reported bytes await command completion and coverage/persistence validation.")
        interrupted = timed_out = skipped = ever_paused = False
        failure = original_failure = None
        cleanup_causes = []
        code = None
        stopping = None
        sent_term = sent_kill = False
        pause_pending = cancel_pending = False
        pause_seconds = 0.0
        paused_at = None
        menu = False
        quitting = False
        menu_quiet = None
        stdin_registered = False
        control = None
        stdin_fd = self._interactive_input()
        pause_capable = self.pause_mode == 'worker'
        last_pause_state = ''
        old_handlers = {s: signal.getsignal(s) for s in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)}

        def output_chunk(text, stream):
            if text and display:
                self.ui.raw(text, log=False)

        def signal_child(signum):
            if proc is not None:
                try:
                    os.killpg(proc.pid, signum)
                    return True
                except OSError:
                    pass
            return False

        def worker_alive():
            # Do not reap the leader until its whole group and output have
            # settled. Holding the waitable PID prevents numeric PID/group
            # reuse from transferring later signals to an unrelated process.
            if proc.returncode is not None:
                return False
            result = os.waitid(os.P_PID, proc.pid, os.WEXITED | os.WNOHANG | os.WNOWAIT)
            return result is None or result.si_pid == 0

        def secondary(exc, phase):
            item = {'phase': phase, 'exception_type': type(exc).__name__,
                    'message': safe_text(str(exc))[:4096]}
            try:
                self.ui.event('command.cleanup_failure', item, 'debug', provenance.command_id)
            except Exception:
                pass  # The failed delivery is itself a held session condition.
            if item not in cleanup_causes:
                if len(cleanup_causes) < 32:
                    cleanup_causes.append(item)
                else:
                    cleanup_causes[-1]['later_causes_omitted'] = cleanup_causes[-1].get('later_causes_omitted', 0) + 1

        def classify_stop(exc):
            if getattr(self.ui, 'output_failed', False):
                return 'output-failure'
            if getattr(exc, 'stop_kind', ''):
                return exc.stop_kind
            if isinstance(exc, SkipStep):
                return 'operator-skip'
            if isinstance(exc, (Cancelled, KeyboardInterrupt, SystemExit)):
                return 'operator-interruption'
            return 'guard-stop' if isinstance(exc, CheckError) else 'supervisor-error'

        def retain_failure(exc):
            nonlocal failure, original_failure
            kind = classify_stop(exc)
            if failure is not None:
                secondary(exc, 'additional-stop')
                return
            original_failure = exc
            failure = exc if isinstance(exc, (CheckError, KeyboardInterrupt, SystemExit)) else SupervisionError(
                'Command supervision failed: ' + str(exc), {'exception_type': type(exc).__name__})
            failure.stop_kind = kind
            failure.stop_details = dict(getattr(exc, 'stop_details', {}))
            failure.stop_details.setdefault('exception_type', type(exc).__name__)
            prefix = ('Target safety stop: ' if kind in TARGET_STOP_KINDS or kind == 'guard-stop' else
                      'Command output failed: ' if kind == 'output-failure' else 'Command supervision failed: ')
            self.blocked_reason = prefix + str(exc)

        def emergency_notice(message):
            # A renderer/logger may be the failed component. Terminate any
            # open progress line before this independent bounded fallback.
            try:
                sys.stderr.write('\nDISKTEST: ' + safe_text(message)[:4096] + '\n')
                sys.stderr.flush()
            except (OSError, ValueError):
                pass

        def request(signum, _frame):
            # Flags only: no UI, logging, locks, process inspection or signals.
            nonlocal pause_pending, cancel_pending
            if signum == signal.SIGINT and stdin_fd is not None and stopping is None:
                pause_pending = True
            else:
                cancel_pending = True
                if not self.stop_reason:
                    self.stop_reason = signal.Signals(signum).name + ' requested an orderly stop'

        def finish_pause(now):
            nonlocal paused_at, pause_seconds
            if paused_at is not None:
                pause_seconds += max(0.0, now - paused_at)
                paused_at = None

        def stop(now, skip=False):
            nonlocal interrupted, skipped, stopping, menu, stdin_registered, control
            interrupted = True
            skipped = skipped or skip
            finish_pause(now)
            if stopping is None:
                stopping = now
                # Queue termination before continuing a suspended worker so its
                # signal handler can finish. No further operation is authorized.
                signal_child(signal.SIGINT)
                signal_child(signal.SIGCONT)
            menu = False
            if stdin_registered:
                sel.unregister(stdin_fd)
                stdin_registered = False
            if control is not None:
                control.close()
                control = None
            self.state = 'skip requested' if skipped else 'cancelling'
            self.ui.say(('Skip' if skipped else 'Cancel') + ' requested; waiting for actual worker exit. Ownership retained; partial work is not a pass.', 'WARN')

        def observation_control(event):
            # A local required observer may still be settling. Keep one native
            # stop clock and pause accounting while its parent forwards control
            # requests; no renderer or new command is involved here.
            nonlocal pause_pending, ever_paused, interrupted, stopping, sent_term, sent_kill
            now = time.monotonic()
            if event == 'pause' and stopping is None:
                pause_pending = ever_paused = True
                if pause_capable:
                    signal_child(signal.SIGSTOP)
                    self.state = 'pause requested'
                return
            if event == 'stop':
                interrupted = True
                finish_pause(now)
                if stopping is None:
                    stopping = now
                    signal_child(signal.SIGINT)
                    signal_child(signal.SIGCONT)
                self.state = 'stop pending'
            if stopping is not None:
                if now - stopping >= self.cancel_grace and not sent_term:
                    sent_term = True
                    signal_child(signal.SIGTERM)
                    signal_child(signal.SIGCONT)
                if now - stopping >= self.kill_grace and not sent_kill:
                    sent_kill = True
                    signal_child(signal.SIGKILL)

        def choose_pause_action(choice):
            nonlocal menu, quitting, stdin_registered, menu_quiet, control
            self.ui.record('Pause action%s: %s\n' % (' (quit confirmation)' if quitting else '', safe_text(choice) or 'no'))
            action = self._pause_choice(choice.strip().lower(), quitting)
            if action == 'resume':
                if self.resume_check:
                    self.resume_check()  # Preserve the typed guard failure in cleanup.
                if pause_pending or cancel_pending or CONTROL_MAILBOX.pause_pending:
                    self._pause_controls(quitting, control)
                    return
                finish_pause(time.monotonic())
                if control is not None:
                    control.close()
                    control = None
                if pause_capable:
                    signal_child(signal.SIGCONT)
                menu = False
                sel.unregister(stdin_fd)
                stdin_registered = False
                self.state = 'running' if worker_alive() else 'completed'
                self.ui.say('Resuming the same worker; completed progress is retained.')
                if menu_quiet is not None:
                    self.ui.quiet_depth = menu_quiet
                    menu_quiet = None
            elif action == 'skip':
                stop(time.monotonic(), skip=True)
            elif action == 'quit':
                self.quit_confirmed = True
                stop(time.monotonic())
            else:
                if action in ('confirm', 'review'):
                    quitting = action == 'confirm'
                else:
                    self.ui.text('Choose a displayed action.', role='warning')
                self._pause_controls(quitting, control)

        def finish_after_failure():
            """Drain/reap even when selector creation or audit output failed."""
            stop_started = stopping if stopping is not None else time.monotonic()
            signal_child(signal.SIGINT)
            signal_child(signal.SIGCONT)
            pipes = []
            for stream, pipe in (('stdout', proc.stdout), ('stderr', proc.stderr)):
                if pipe is not None and not pipe.closed:
                    try:
                        os.set_blocking(pipe.fileno(), False)
                        pipes.append((stream, pipe))
                    except (OSError, ValueError) as exc:
                        secondary(exc, 'prepare-output-drain')
                        with contextlib.suppress(OSError, ValueError):
                            pipe.close()
            term_sent, kill_sent = sent_term, sent_kill
            disabled_capture = set()
            last_notice = stop_started
            while True:
                try:
                    active = worker_alive() or bool(owned_group_states(proc.pid))
                except Exception as exc:
                    secondary(exc, 'observe-worker-exit')
                    active = True
                if not (active or pipes):
                    return proc.wait()
                self.state = 'stop pending'
                duration = time.monotonic() - stop_started
                if duration >= self.cancel_grace and not term_sent:
                    term_sent = True
                    signal_child(signal.SIGTERM)
                    signal_child(signal.SIGCONT)
                if duration >= self.kill_grace and not kill_sent:
                    kill_sent = True
                    signal_child(signal.SIGKILL)
                had_data = False
                for stream, pipe in list(pipes):
                    try:
                        data = os.read(pipe.fileno(), 65536)
                    except BlockingIOError:
                        continue
                    except (OSError, ValueError) as exc:
                        secondary(exc, 'drain-' + stream)
                        data = b''
                    if data:
                        had_data = True
                        try:
                            self.ui.events.native_bytes(provenance.command_id, stream, data)
                        except Exception as exc:
                            secondary(exc, 'raw-event-' + stream)
                        if stream not in disabled_capture:
                            try:
                                capture.feed(stream, data)
                            except Exception as exc:
                                secondary(exc, 'capture-' + stream)
                                disabled_capture.add(stream)
                                capture.truncated = True
                    else:
                        try:
                            self.ui.events.close_stream(provenance.command_id, stream, complete=True)
                        except Exception as exc:
                            secondary(exc, 'raw-close-' + stream)
                        if stream not in capture.closed and stream not in disabled_capture:
                            try:
                                capture.close(stream)
                            except Exception as exc:
                                secondary(exc, 'capture-close-' + stream)
                                capture.truncated = True
                        with contextlib.suppress(OSError, ValueError):
                            pipe.close()
                        pipes.remove((stream, pipe))
                if time.monotonic() - last_notice >= max(1.0, min(self.heartbeat, 5.0)):
                    emergency_notice('stop pending; ownership retained until all supported worker tasks exit')
                    last_notice = time.monotonic()
                if not had_data:
                    time.sleep(0.05)

        # A non-main-thread caller fails here before creating any worker.
        signal.signal(signal.SIGINT, request)
        try:
            for signum in (signal.SIGTERM, signal.SIGHUP):
                signal.signal(signum, request)
            if CONTROL_MAILBOX.consume_pause():
                if stdin_fd is not None:
                    pause_pending = True
                else:
                    cancel_pending = True
                    self.stop_reason = 'Interrupted without an interactive terminal'
            if cancel_pending:
                raise SessionStopped(self.stop_reason or 'Stopped before command launch')
            while pause_pending or CONTROL_MAILBOX.pause_pending:
                CONTROL_MAILBOX.clear_pause()
                pause_pending = False
                ever_paused = True
                pause_seconds += self.pause_point('Before command launch')
                if cancel_pending:
                    raise SessionStopped(self.stop_reason or 'Stopped before command launch')
            self.state = 'preparing'
            if self.dispatch_reservation is not None:
                self.dispatch_reservation.spawn_attempted = True
            proc = subprocess.Popen(real_argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                    stderr=subprocess.PIPE, env=env, shell=False,
                                    start_new_session=True, pass_fds=tuple(self.pass_fds))
            self.active = proc
            if self.dispatch_reservation is not None:
                self.dispatch_reservation.launched = True
                self.dispatch_reservation.pid = proc.pid
            self._active_observer_control = observation_control
            self._active_observer_can_pause = stdin_fd is not None
            self.state = 'running'
            sel = selectors.DefaultSelector()
            sel.register(proc.stdout, selectors.EVENT_READ, 'stdout')
            sel.register(proc.stderr, selectors.EVENT_READ, 'stderr')
            while True:
                now = time.monotonic()
                if CONTROL_MAILBOX.consume_pause():
                    if stdin_fd is not None:
                        pause_pending = True
                    else:
                        cancel_pending = True
                        self.stop_reason = 'Interrupted without an interactive terminal'
                if self.tick_check and stopping is None and now - last_check >= self.tick_interval:
                    self.tick_check()
                    last_check = now
                leader_running = worker_alive()
                group_states = owned_group_states(proc.pid) if menu or not leader_running else ['?']
                group_running = leader_running or bool(group_states)
                output_open = any(key.data != 'input' for key in sel.get_map().values())
                if not (group_running or output_open or menu or pause_pending or cancel_pending):
                    break
                if cancel_pending:
                    cancel_pending = False
                    stop(now)
                if pause_pending:
                    pause_pending = False
                    ever_paused = True
                    if stopping is None:
                        if not menu:
                            menu = True
                            quitting = False
                            menu_quiet = self.ui.quiet_depth
                            self.ui.quiet_depth = 0
                            if pause_capable and group_running:
                                signal_child(signal.SIGSTOP)
                            sel.register(stdin_fd, selectors.EVENT_READ, 'input')
                            stdin_registered = True
                            self.state = 'pause requested' if pause_capable and group_running else 'waiting' if group_running else 'completed'
                            last_pause_state = self.state
                            progress = progress_text(progress_measurement[0], progress_total, progress_measurement[1]) if progress_measurement else 'No completed byte count reported; ETA unknown.'
                            self._pause_display(self.state, shlex.join(argv), progress, now - started, controls=False)
                            control = self.ui.control_input('Resume this run', ('yes', 'no', 'skip'), default='no', escape='no', fd=stdin_fd)
                        else:
                            self.ui.text('Still paused.')
                            self._pause_controls(quitting, control)
                if menu:
                    if pause_capable and group_running:
                        state = ('paused' if group_states and all(s in ('T', 't') for s in group_states) else
                                 'kernel-blocked' if 'D' in group_states else 'pause requested')
                    else:
                        state = 'waiting' if group_running else 'completed'
                    if state == 'paused' and paused_at is None:
                        paused_at = now
                    elif state != 'paused':
                        finish_pause(now)
                    if state != last_pause_state:
                        self.state = last_pause_state = state
                        self.ui.say('Worker state: %s. %s' % (state, 'Userspace suspended; queued I/O may still complete.' if state == 'paused' else 'Command finished; its result is retained.' if state == 'completed' else 'Ownership retained; hardware quiescence is not established.'))
                active_elapsed = now - started - pause_seconds - (now - paused_at if paused_at is not None else 0)
                if timeout and active_elapsed >= timeout and stopping is None and group_running:
                    timed_out = True
                    stop(now)
                    self.ui.say('Command deadline exceeded; requesting stop, not claiming quiescence.', 'WARN')
                if stopping is not None:
                    if now - stopping >= self.cancel_grace and not sent_term:
                        sent_term = True
                        signal_child(signal.SIGTERM)
                        signal_child(signal.SIGCONT)
                        self.ui.say('Termination grace expired; SIGTERM sent to the owned worker group.', 'WARN')
                    if now - stopping >= self.kill_grace and not sent_kill:
                        sent_kill = True
                        signal_child(signal.SIGKILL)
                        self.ui.say('SIGKILL requested for the owned group; kernel-blocked I/O may remain. Waiting with ownership retained.', 'WARN')
                if menu and control is not None:
                    choice = control.poll(now)
                    if choice is not None:
                        choose_pause_action(choice)
                for key, _mask in sel.select(0.1):
                    if key.data == 'input':
                        data = os.read(stdin_fd, 4096)
                        if not data:
                            self.stop_reason = 'Terminal input ended while paused'
                            stop(time.monotonic())
                            continue
                        try:
                            choice = control.feed(data)
                        except EOFError:
                            self.stop_reason = 'Terminal input ended while paused'
                            stop(time.monotonic())
                            continue
                        except KeyboardInterrupt:
                            pause_pending = True
                            continue
                        if choice is not None:
                            choose_pause_action(choice)
                        continue
                    data = os.read(key.fileobj.fileno(), 65536)
                    if not data:
                        self.ui.events.close_stream(provenance.command_id, key.data, complete=True)
                        tail = capture.close(key.data)
                        output_chunk(tail, key.data)
                        sel.unregister(key.fileobj)
                        key.fileobj.close()
                        continue
                    last_output = now
                    self.ui.events.native_bytes(provenance.command_id, key.data, data)
                    decoded = capture.feed(key.data, data)
                    output_chunk(decoded, key.data)
                    if fio_stream and key.data == 'stdout':
                        if fio_stream.frames > fio_frames_seen and progress_total is not None:
                            fio_frames_seen = fio_stream.frames
                            jobs = fio_stream.last_data.get('jobs', [])
                            counts = [job.get(direction, {}).get('io_bytes') for job in jobs if isinstance(job, dict) for direction in ('read', 'write') if isinstance(job.get(direction), dict)]
                            if len(counts) == 2 * len(jobs) and all(type(n) is int and n >= 0 for n in counts):
                                transferred = sum(counts)
                                seconds = max(.001, now - started - pause_seconds - (now - paused_at if paused_at is not None else 0))
                                progress_measurement = (transferred, seconds)
                                if transferred > progress_high_water:
                                    progress_high_water = transferred
                                    progress_active_at = seconds
                                if not menu:
                                    self.ui.transfer(transferred, progress_total, seconds, label=progress_label)
                                    last_progress = now
                    if native_progress and progress_total is not None and key.data == 'stderr':
                        progress_tail = (progress_tail + decoded)[-8192:]
                        measurements = re.findall(r'(?:^|[\r\n])(\d+) bytes[^\r\n]*copied,\s*([0-9.]+)\s*s', progress_tail)
                        if measurements:
                            transferred, native_seconds = int(measurements[-1][0]), float(measurements[-1][1])
                            if math.isfinite(native_seconds) and native_seconds > 0:
                                progress_measurement = (transferred, native_seconds)
                                if transferred > progress_high_water:
                                    progress_high_water = transferred
                                    progress_active_at = max(0.0, now - started - pause_seconds -
                                                            (now - paused_at if paused_at is not None else 0))
                                if not menu and (now - last_progress >= 1 or transferred >= progress_total):
                                    self.ui.transfer(transferred, progress_total, native_seconds, label=progress_label)
                                    last_progress = now
                                    progress_tail = ''
                # Drain available progress before judging it stale. A bounded
                # target observation may have occupied the controller while a
                # healthy native worker continued to report bytes into its pipe.
                now = time.monotonic()
                active_elapsed = now - started - pause_seconds - (now - paused_at if paused_at is not None else 0)
                if (stopping is None and group_running and progress_active_at is not None and
                        progress_total is not None and progress_high_water < progress_total and
                        watchdog_limit and active_elapsed - progress_active_at >= watchdog_limit):
                    timed_out = True
                    stall_reason = ('No increase in reported transfer bytes for %.1fs at %s of %s bytes; '
                                    'the transfer is incomplete, not proof of a defective drive.' %
                                    (active_elapsed - progress_active_at, progress_high_water, progress_total))
                    stop(now)
                    self.ui.say(stall_reason + ' Stopping the owned worker before further investigation.', 'WARN')
                if self.heartbeat > 0 and (not display or now - last_output >= self.heartbeat) and now - last_progress >= self.heartbeat and now - last_heartbeat >= self.heartbeat:
                    detail = 'stop pending, lock retained' if stopping is not None else 'paused; ownership retained' if menu else 'waiting for native result'
                    if stopping is None and not menu and progress_measurement is not None and progress_total is not None and progress_measurement[0] >= progress_total:
                        detail = 'all transfer bytes reported; awaiting native completion / required persistence; ETA unknown'
                    self.ui.heartbeat('%s still active; elapsed %.0fs; %s' % (Path(argv[0]).name, now - started, detail))
                    last_heartbeat = now
            code = proc.wait()
        except BaseException as exc:
            if isinstance(exc, SkipStep) and proc is None:
                raise  # No worker was launched; independent approved work remains eligible.
            retain_failure(exc)
            interrupted = True
            finish_pause(time.monotonic())
            if proc is not None:
                self.state = 'stop pending'
                emergency_notice(self.blocked_reason + '; requesting stop and retaining ownership until the supported worker tasks exit')
                while code is None:
                    try:
                        code = finish_after_failure()
                    except BaseException as cleanup_error:
                        # A second internal failure cannot unwind ownership
                        # while the first worker's exit is still unestablished.
                        secondary(cleanup_error, 'worker-settlement')
                        self.state = 'stop pending'
                        emergency_notice('worker settlement remains unconfirmed; retaining custody and retrying exit observation')
                        time.sleep(0.1)
        finally:
            if control is not None:
                try:
                    control.close()
                except Exception as exc:
                    secondary(exc, 'restore-terminal-input')
            for signum, handler in old_handlers.items():
                try:
                    signal.signal(signum, handler)
                except (OSError, ValueError) as exc:
                    secondary(exc, 'restore-signal-handler')
            if pause_pending:
                # A late SIGINT after the loop's final exit decision still
                # belongs to the pending outer boundary, not a new command.
                CONTROL_MAILBOX.request_pause()
                ever_paused = True
            if sel is not None:
                try:
                    sel.close()
                except Exception as exc:
                    secondary(exc, 'close-selector')
            if proc is not None:
                for pipe in (proc.stdout, proc.stderr):
                    if pipe is not None and not pipe.closed:
                        try:
                            pipe.close()
                        except (OSError, ValueError) as exc:
                            secondary(exc, 'close-output-pipe')
            # Both normal completion and failure cleanup reach this boundary
            # only after actual wait/reap and complete supported-group exit.
            self.active = None
            self._active_observer_control = None
            self._active_observer_can_pause = False
            if menu_quiet is not None:
                self.ui.quiet_depth = menu_quiet
            self.state = 'quiescent'
        if proc is None:
            if failure is not None:
                if failure is original_failure:
                    raise failure
                raise failure from original_failure
            raise SupervisionError('Command launch ended without a worker or result')
        elapsed = time.monotonic() - started
        try:
            stdout, stderr, truncated, frames_omitted = capture.materialize()
        except BaseException as exc:
            if failure is not None:
                secondary(exc, 'finalize-capture')
            else:
                retain_failure(exc if isinstance(exc, (KeyboardInterrupt, SystemExit)) else
                    SupervisionError('Command capture finalization failed: ' + str(exc),
                                     {'exception_type': type(exc).__name__}))
            # Recover only already-bounded bytes; no final JSON frame or
            # completed coverage is inferred after failed materialization.
            try:
                stdout = bytes(capture.buffers['stdout']).decode('utf-8', 'backslashreplace')
                stderr = bytes(capture.buffers['stderr']).decode('utf-8', 'backslashreplace')
            except Exception as recovery_error:
                secondary(recovery_error, 'recover-capture')
                stdout = stderr = ''
            truncated, frames_omitted = True, 0
        result = CommandResult(argv, code, stdout, stderr, elapsed,
                               interrupted, timed_out, truncated, pause_seconds, skipped, ever_paused, frames_omitted)
        result.stalled = bool(stall_reason)
        result.stall_reason = stall_reason
        result.process_model = process_model
        result.actor_state = 'terminated'
        result.stop_kind = (getattr(failure, 'stop_kind', '') if failure is not None else
                            'operator-skip' if skipped else 'timeout' if timed_out else
                            'operator-interruption' if interrupted else '')
        result.stop_details = dict(getattr(failure, 'stop_details', {}))
        result.cleanup_causes = cleanup_causes
        self.command_seconds += max(0.0, elapsed - pause_seconds)
        self.paused_seconds += max(0.0, pause_seconds)
        self.last_result = result

        def update_failure_result(terminal=False):
            result.interrupted = True
            result.stop_kind = failure.stop_kind
            result.stop_details = dict(failure.stop_details)
            failure.command_result = result
            failure.cleanup_causes = result.cleanup_causes
            if terminal:
                if result.provenance is None:
                    result.provenance = dataclasses.replace(provenance,
                        finished_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="microseconds"),
                        finished_monotonic=time.monotonic())
                if result.provenance.command_id not in self._observation_ids:
                    # A failed terminal callback may have raised before its
                    # in-memory capture. Keep one owned record without calling
                    # that callback again or discarding the original stop.
                    self.record_observation(result)
                else:
                    self.annotate_observation(result)

        if cleanup_causes and failure is None:
            retain_failure(SupervisionError('Command cleanup did not finish cleanly',
                                           {'cleanup_causes': list(cleanup_causes)}))
        if failure is not None:
            update_failure_result()
        # Exactly one terminal callback follows every launched and settled
        # command, before optional display. Provenance is attached in memory
        # before this callback attempts its potentially failed output sink.
        try:
            self.command_finished(result, provenance)
        except BaseException as exc:
            if failure is not None:
                secondary(exc, 'terminal-evidence-output')
            else:
                retain_failure(exc)
            update_failure_result(terminal=True)
        if failure is not None:
            if failure is original_failure:
                raise failure
            raise failure from original_failure
        try:
            if frames_omitted:
                self.ui.record('fio progress: %s intermediate native JSON snapshots were rendered as progress; the complete final object is retained for validation.\n' % frames_omitted, 'debug')
            if progress_measurement is not None:
                self.ui.transfer(progress_measurement[0], progress_total, progress_measurement[1], label=progress_label, final=True)
            else:
                self.ui.finish_progress()
            if native_progress and not display:
                footer = dd_completion_text(result.stderr)
                if footer:
                    self.ui.record(footer, 'native')
                    if self.ui.show_native:
                        self.ui.native_report(footer, log=False)
            presented = self.present_native_result(result, requested_display)
            self.report_suppressed_error(result, display or presented)
            suffix = ', skipped' if skipped else ', cancelled/deadline' if interrupted or timed_out else ''
            if pause_seconds:
                suffix += ', paused=%.2fs' % pause_seconds
            if announce:
                self.ui.say('Command ended: status=%s, elapsed=%.2fs%s' % (code, elapsed, suffix),
                            'INFO' if code == 0 and not interrupted and not timed_out else 'WARN')
            else:
                self.ui.record(self.ui._stamp() + ' Command ended: status=%s, elapsed=%.2fs%s\n' % (code, elapsed, suffix), 'debug')
        except BaseException as exc:
            retain_failure(exc)
            update_failure_result(terminal=True)
            emergency_notice(self.blocked_reason + '; terminal command evidence retained in memory')
            if failure is original_failure:
                raise failure
            raise failure from original_failure
        return result

class Ownership:
    """Control files only. Never unlink a lock or explicitly unlock inherited FDs."""
    # Keep the legacy namespace: old and renamed releases must contend for one lock.
    def __init__(self, key, directory="/run/drivecheck", require_root=True):
        self.key, self.directory, self.require_root = key, directory, require_root
        self.fd = None

    def acquire(self):
        if not self.key:
            raise AuthorityConflict("No trustworthy physical identity for ownership")
        if self.require_root and os.geteuid() != 0:
            raise CheckError("Live qualification requires root; no automatic elevation")
        directory = Path(self.directory)
        try:
            directory.mkdir(mode=0o700, parents=False)
        except FileExistsError:
            pass
        st = directory.lstat()
        expected_uid = 0 if self.require_root else os.geteuid()
        if not stat.S_ISDIR(st.st_mode) or st.st_uid != expected_uid or st.st_mode & 0o022:
            raise AuthorityConflict("Unsafe ownership directory: " + self.directory)
        name = hashlib.sha256(self.key.encode()).hexdigest() + ".lock"
        flags = os.O_CREAT | os.O_RDWR | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
        fd = os.open(str(directory / name), flags, 0o600)
        fst = os.fstat(fd)
        if not stat.S_ISREG(fst.st_mode) or fst.st_uid != expected_uid or fst.st_nlink != 1:
            os.close(fd)
            raise AuthorityConflict("Unsafe ownership file")
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            os.close(fd)
            raise TargetStateStop("consumer-conflict", "Another job already owns this physical device/controller")
        self.fd = fd
        return fd

    def close(self):
        if self.fd is not None:
            descriptor = self.fd
            # A failed close can already have released the numeric descriptor.
            # Retire ownership before attempting it; a later cleanup must never
            # close a newly reused number.
            self.fd = None
            os.close(descriptor)

    def __enter__(self):
        self.acquire()
        return self

    def __exit__(self, *args):
        self.close()


class OwnershipSet:
    """Cumulative nonblocking leases, from early kernel identity to stable ID.

    Kernel-node scope prevents two new versions probing the same live endpoint;
    canonical identity covers aliases. The unchanged legacy key also coordinates
    qualification with older releases. Acquisition never waits holding a queue.
    """
    def __init__(self, runner, directory="/run/drivecheck", require_root=True):
        self.runner, self.directory, self.require_root = runner, directory, require_root
        self.locks = {}
        self.anchor = None

    def claim(self, device, stable=False):
        anchor = (device.sys_path, device.major_minor, device.diskseq)
        if self.anchor is not None and self.anchor != anchor:
            raise IdentityConflict("Device instance changed while discovery ownership was held")
        keys = {"kernel-node:" + device.major_minor}
        if device.sys_path:
            # SCSI block/generic endpoints share the /device directory.
            physical = device.sys_path.split("/block/", 1)[0]
            keys.add("kernel-physical:" + physical)
        if device.controller:
            keys.add("kernel-controller:" + device.controller)
        canonical = normalized_wwn(device.wwn)
        if canonical:
            keys.add("canonical-unit:" + canonical)
        if stable and device.unique_id():
            keys.add(device.lock_key())
        acquired = []
        try:
            for key in sorted(keys - self.locks.keys()):
                lock = Ownership(key, self.directory, self.require_root)
                fd = lock.acquire()
                self.locks[key] = lock
                self.runner.pass_fds.append(fd)
                acquired.append(key)
        except BaseException:
            for key in reversed(acquired):
                lock = self.locks.pop(key)
                if lock.fd in self.runner.pass_fds:
                    self.runner.pass_fds.remove(lock.fd)
                lock.close()
            raise
        self.anchor = anchor

    def close(self):
        owned = list(reversed(list(self.locks.values())))
        self.locks.clear()
        self.anchor = None
        errors = []
        for lock in owned:
            if lock.fd in self.runner.pass_fds:
                self.runner.pass_fds.remove(lock.fd)
            try:
                lock.close()
            except BaseException as exc:
                errors.append(exc)
        if errors:
            raise FinalizationError("One or more ownership leases could not be closed", errors) from errors[0]


def read_text(path, default=""):
    try:
        return Path(path).read_text().strip()
    except (OSError, UnicodeError):
        return default


def int_value(value, default=0):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def exact_int(value):
    """Accept a JSON integer without float/bool/string coercion."""
    return value if type(value) is int and value >= 0 else None


def bounded_json_text(text):
    """Bound container depth before decoding, including incomplete documents.

    Parser recursion limits vary by interpreter and are not an evidence limit.
    Strings and escapes cannot add nesting. Stop at the first closed root so
    concatenated fio snapshots are checked once each; the decoder still owns
    syntax and trailing-data validation.
    """
    if isinstance(text, (bytes, bytearray)):
        text = text.decode(json.detect_encoding(text), 'surrogatepass')
    elif not isinstance(text, str):
        raise TypeError('JSON input must be str, bytes or bytearray')
    depth = 0
    quoted = escaped = False
    for char in text:
        if quoted:
            if escaped:
                escaped = False
            elif char == '\\':
                escaped = True
            elif char == '"':
                quoted = False
        elif char == '"':
            quoted = True
        elif char in '[{':
            depth += 1
            if depth > MAX_JSON_NESTING:
                raise ValueError('JSON exceeds the maximum nesting depth of %d' % MAX_JSON_NESTING)
        elif char in ']}':
            depth -= 1
            if depth <= 0:
                break
    return text


def strict_json_loads(text):
    """Reject excessive depth, duplicate fields and nonfinite JSON numbers."""
    text = bounded_json_text(text)
    def unique_object(pairs):
        obj = {}
        for key, value in pairs:
            if key in obj:
                raise ValueError("Duplicate JSON object key: " + key)
            obj[key] = value
        return obj
    def forbidden_constant(value):
        raise ValueError("Nonfinite JSON constant: " + value)
    def finite_float(value):
        number = float(value)
        if not math.isfinite(number):
            raise ValueError("Nonfinite JSON number: " + value)
        return number
    return json.loads(text, object_pairs_hook=unique_object, parse_constant=forbidden_constant,
                      parse_float=finite_float)


def parse_json(result):
    if result.truncated:
        raise CheckError("Machine response exceeded in-memory limit; cannot audit it reliably")
    try:
        obj = strict_json_loads(result.stdout)
    except (ValueError, TypeError, RecursionError) as exc:
        raise CheckError("Missing/malformed JSON from " + (result.argv[0] if result.argv else "<unknown>")) from exc
    if not isinstance(obj, dict):
        raise CheckError("Expected a JSON object from " + (result.argv[0] if result.argv else "<unknown>"))
    return obj


def smart_exit_bits(code):
    names = ("invalid invocation", "device open/identity failed", "a command failed",
             "current health failure", "current attribute threshold failure",
             "historical threshold failure", "historical error records", "self-test failure records")
    return [name for bit, name in enumerate(names) if code & (1 << bit)] if code >= 0 else ["process terminated"]


def scsi_sense_state(result):
    """Decode one successful sg_requests --hex --maxlen=252 response.

    Primary: https://github.com/doug-gilbert/sg3_utils/blob/master/doc/sg_requests.8
    and lib/sg_lib.c (sg_scsi_normalize_sense / dStrHexFp) in the same repository.
    A clean sense response establishes idle only, never a completed test.
    """
    unknown = (None, "REQUEST SENSE did not establish a complete, clean current state")
    if (type(result.returncode) is not int or result.returncode != 0 or
            result.interrupted or result.timed_out or result.truncated or
            not isinstance(result.stdout, str) or not isinstance(result.stderr, str) or
            result.stderr.strip() or len(result.stdout) > 4096):
        return unknown
    data, previous = bytearray(), 16
    for line in result.stdout.splitlines():
        if not line.strip():
            continue
        match = re.fullmatch(r"[ ]*([0-9a-fA-F]{2,4})[ ]{2,}(.+?) *", line)
        if not match or int(match[1], 16) != len(data) or previous != 16:
            return unknown
        columns = re.split(r" {3,}", match[2], maxsplit=1)
        tokens = columns[0].split()
        if not 1 <= len(tokens) <= 16 or any(not re.fullmatch(r"[0-9a-fA-F]{2}", t) for t in tokens):
            return unknown
        row = bytes(int(t, 16) for t in tokens)
        if len(columns) == 2:
            ascii_text = columns[1].rstrip(" ")
            if ascii_text.startswith("|") and ascii_text.endswith("|"):
                ascii_text = ascii_text[1:-1]
            expected = "".join(chr(b) if 32 <= b <= 126 else "." for b in row).rstrip(" ")
            if ascii_text != expected:
                return unknown
        data.extend(row)
        previous = len(row)
        if len(data) > 252:
            return unknown
    if len(data) < 8 or (data[0] & 0x7f) not in (0x70, 0x72):
        return unknown
    extent = 8 + data[7]
    if extent > len(data) or any(data[extent:]):
        return unknown
    if (data[0] & 0x7f) == 0x70:
        if extent < 14 or data[2] & 0xf0:
            return unknown
        key, asc, ascq = data[2] & 15, data[12], data[13]
        progress = extent >= 18 and bool(data[15] & 0x80)
    else:
        if data[0] != 0x72 or data[1] & 0xf0 or data[4] or data[5] or data[6]:
            return unknown  # SDAT_OVFL: potentially omitted evidence
        key, asc, ascq = data[1] & 15, data[2], data[3]
        progress, pos = False, 8
        while pos < extent:
            if pos + 2 > extent or pos + 2 + data[pos + 1] > extent:
                return unknown
            progress = progress or data[pos] in (0x02, 0x0a)
            pos += 2 + data[pos + 1]
    if (asc, ascq) == (0x04, 0x09):
        return True, "REQUEST SENSE reports a self-test in progress (ASC/ASCQ 04/09)"
    if (key, asc, ascq) == (0, 0, 0) and not progress:
        return False, "REQUEST SENSE reports NO SENSE, ASC/ASCQ 00/00; no completion result inferred"
    return None, "REQUEST SENSE requires review: key=%02x ASC/ASCQ=%02x/%02x" % (key, asc, ascq)


def scsi_empty_selftest_log(obj):
    """Qualify a successful empty SCSI history for a separate idle probe.

    https://github.com/smartmontools/smartmontools/blob/main/src/scsiprint.cpp
    prints this exact empty-history marker.
    Its in_progress=false default does NOT prove REQUEST SENSE succeeded.
    """
    if not isinstance(obj, dict) or any(re.fullmatch(r"scsi_self_test_\d+", str(k)) for k in obj):
        return False
    meta, device, health = obj.get("smartctl"), obj.get("device"), obj.get("smart_status")
    if not all(isinstance(x, dict) for x in (meta, device, health)):
        return False
    if (type(meta.get("exit_status")) is not int or meta["exit_status"] != 0 or
            device.get("protocol") != "SCSI" or health.get("passed") is not True):
        return False
    lines, messages = meta.get("output"), meta.get("messages", [])
    if (not isinstance(lines, list) or not all(isinstance(x, str) for x in lines) or
            not isinstance(messages, list) or messages):
        return False
    status = obj.get("scsi_self_test_status", {})
    if not isinstance(status, dict) or (status and
            (set(status) != {"in_progress"} or status["in_progress"] is not False)):
        return False
    if any(re.search(r"Self-test execution status:|\b(?:failed|failure|fatal)\b|^\s*(?:Warning|Error)[:!]", x, re.I) for x in lines):
        return False
    return sum(x.strip() == "No Self-tests have been logged" for x in lines) == 1


def scsi_idle_probe_needed(obj):
    """An old completed test is not proof that another test is idle now."""
    try:
        status = obj.get("smartctl", {}).get("exit_status")
        state = obj.get("scsi_self_test_status", {})
        if (obj.get("device", {}).get("protocol") != "SCSI" or type(status) is not int
                or status < 0 or status > 255 or status & 31 or obj.get("smart_status", {}).get("passed") is not True
                or not isinstance(state, dict) or "in_progress" in state and type(state["in_progress"]) is not bool):
            return False
        running, record, _summary = selftest_state(obj, "scsi")
        return running is not True and (record is not None or scsi_empty_selftest_log(obj))
    except (AttributeError, TypeError):
        return False


def scsi_sense_command(device):
    return ["sg_requests", "--hex", "--maxlen=252", device.path]


def smart_diagnostic_lines(obj, result):
    """Native table rows are evidence; structured diagnostics are never discarded."""
    metadata = obj.get("smartctl", {}) if isinstance(obj, dict) else {}
    if not isinstance(metadata, dict):
        return []
    body = metadata.get("output", [])
    native = [line for line in body if isinstance(line, str)] if isinstance(body, list) else []
    lines = [line for line in native if not re.match(r"^\s*#\s*\d+\s+(?:Extended|Short|Conveyance|Selective|Vendor|Offline|Background)\b", line, re.I)
             and not re.match(r"^\s*(?:No Errors Logged|SMART .*Log (?:Version|Structure)|Error counter log:)", line, re.I)]
    messages = metadata.get("messages", [])
    if isinstance(messages, list):
        lines += [item["string"] for item in messages if isinstance(item, dict) and isinstance(item.get("string"), str)]
    lines += result.stderr.splitlines()
    signal = re.compile(r"\bfailed\b|\bfailure\b|\bchecksum\b|\bunsupported\b|\bnot supported\b|\bdoes not support\b|\bI/O\b|input/output|transport error|connection reset|medium error|unrecovered read|permission denied|operation not permitted|no such device|timed? out|timeout|device.{0,20}busy|page mismatch|too short|log truncated|^\s*(?:warning|error|fatal)[:!]", re.I)
    return list(dict.fromkeys(line.strip() for line in lines if signal.search(line) and not diagnostic_context_line(line)))


def optional_smart_cause(obj, result):
    """Only source-known optional SCT unsupported responses can be reviewed.

    Status 4 also covers checksum and mandatory command errors. Neither a
    healthy summary nor operator approval alone can classify those as benign.
    See smartmontools ataprint.cpp/atacmds.cpp and the smartctl exit-status docs.
    """
    if result.returncode != 4 or result.interrupted or result.timed_out or result.truncated:
        return ""
    if not isinstance(obj.get("device"), dict) or str(obj["device"].get("protocol", "")).lower() != "ata":
        return ""
    lines = smart_diagnostic_lines(obj, result)
    cause = re.compile(r"(?:Read SCT Status|Write SCT Data Table|Read SCT Data Table|Write SCT \(Get\) Error Recovery Control Command) failed: scsi error (?:unsupported scsi opcode|unsupported field in scsi command)$")
    primary = [line for line in lines if cause.fullmatch(line) or line == "SCT Data Table command not supported"]
    companions = {"Read SCT Temperature History failed", "SCT (Get) Error Recovery Control command failed"}
    if not primary or any(line not in primary and line not in companions for line in lines):
        return ""
    if any(line.strip() and line.strip() not in primary and line.strip() not in companions for line in result.stderr.splitlines()):
        return ""
    return "; ".join(primary)


def scsi_optional_smart_cause(obj, result):
    """An unsupported OPTIONAL page is different from invalid or unreadable data.

    These callers are part of SCSI -x, outside -a's health/identity/attributes/
    error/self-test contract. Their exact native wording is from upstream
    smartmontools/src/scsiprint.cpp. No device/model-specific exception applies.
    """
    if (result.returncode != 4 or result.interrupted or result.timed_out or result.truncated or
            obj.get("device", {}).get("protocol") != "SCSI"):
        return ""
    lines = smart_diagnostic_lines(obj, result)
    unsupported = r"(?:unsupported scsi opcode|unsupported field in scsi command)"
    pattern = re.compile(r"(?:scsiPrintBackgroundResults|scsiPrintGStatsPerf|scsiPrintSasPhy)(?::| Log Sense) Failed \[" + unsupported + r"\]", re.I)
    # scsiprint.cpp also raises OPTIONAL_CMD / FAILSMART when the supported
    # page inventory omits this page; no failed LOG SENSE wording is emitted.
    absent = "Device does not support General statistics and performance logging"
    primary = [line for line in lines if pattern.fullmatch(line) or line == absent]
    if (not primary or len(primary) != len(lines) or
            any(line.strip() and line.strip() not in primary for line in result.stderr.splitlines())):
        return ""
    return "; ".join(primary)



def supplementary_smart_cause(obj, result):
    """Recognize specific read-only supplementary failures, never arbitrary bit 2.

    The native strings are emitted by smartmontools atacmds/ataprint/scsiprint.
    Get Feature Control reads a setting; this tool never asks to set it. A
    clean independent core snapshot is still mandatory before using a route.
    A defect-list failure is a missing health metric, not zero defects.
    """
    if result.returncode not in (0, 4) or result.interrupted or result.timed_out or result.truncated:
        return ""
    protocol = str(obj.get("device", {}).get("protocol", "")).lower()
    patterns = {
        "ata": (
            r"Write SCT \(Get\) Feature Control Command failed: scsi error (?:aborted command|unsupported scsi opcode|unsupported field in scsi command)",
            r"Read SMART Selective Self-test Log failed: scsi error (?:aborted command|unsupported scsi opcode|unsupported field in scsi command)",
        ),
        "scsi": (
            r"Read defect list \((?:10|12)\) Failed: (?:Defect list not found|unsupported scsi opcode|unsupported field in scsi command)",
        ),
    }
    diagnostics = smart_diagnostic_lines(obj, result)
    primary = [line for line in diagnostics if any(re.fullmatch(pattern, line, re.I) for pattern in patterns.get(protocol, ()))]
    companions = {"Wt Cache Reorder: Unknown (SCT Feature Control command failed)",
                  "SCT Write Cache Control: Unknown (SCT Feature Control command failed)"}
    if not primary or any(line not in primary and line not in companions for line in diagnostics):
        return ""
    if any(line.strip() and line.strip() not in primary and line.strip() not in companions for line in result.stderr.splitlines()):
        return ""
    return "; ".join(primary)


def smart_response(result):
    obj = parse_json(result)
    device = obj.get("device", {})
    if (not isinstance(device, dict) or any(key in device and not isinstance(device[key], str)
                                           for key in ("protocol", "type", "name"))):
        raise CheckError("smartctl device identity/protocol metadata is malformed")
    metadata = obj.get("smartctl", {})
    if (not isinstance(metadata, dict) or not isinstance(metadata.get("output", []), list)
            or any(not isinstance(line, str) for line in metadata.get("output", []))):
        raise CheckError("smartctl metadata/output malformed; result cannot establish health")
    messages = metadata.get("messages", [])
    if not isinstance(messages, list) or any(not isinstance(item, dict) or not isinstance(item.get("string"), str) for item in messages):
        raise CheckError("smartctl diagnostic messages are malformed")
    if "exit_status" in metadata and (type(metadata["exit_status"]) is not int or metadata["exit_status"] != result.returncode):
        raise CheckError("smartctl process and JSON exit status disagree")
    # Internal witnesses must only be made by this program, never trusted from JSON.
    obj.pop("_disktest_scsi_sense", None)
    obj.pop("_disktest_smart_argv", None)
    obj.pop("_disktest_grown_defect_unknown", None)
    # smartctl 7.x's SCSI schema prefixes these facts. Preserve its raw fields
    # while presenting the established canonical names to every identity gate.
    for source, target in (("scsi_vendor", "vendor"), ("scsi_product", "product"),
                           ("scsi_revision", "revision")):
        if source in obj:
            if not isinstance(obj[source], str) or not obj[source].strip():
                raise CheckError("Malformed SCSI identity field: " + source)
            if target in obj and obj[target] != obj[source]:
                raise CheckError("Contradictory SCSI identity aliases: %s / %s" % (source, target))
            obj[target] = obj[source]
    return obj


def scsi_core_evidence_error(original, current, continuing=False):
    """Validate -a's actual evidence; missing fields never become zero counters."""
    def need(condition, reason):
        if not condition:
            raise CheckError(reason)
    try:
        for sample in (original, current):
            need(sample.get("device", {}).get("protocol") == "SCSI", "core response is not SCSI")
        for key in ("vendor", "product", "revision", "serial_number"):
            value = current.get(key)
            need(isinstance(value, str) and bool(value.strip()) and value == original.get(key),
                 "core identity changed or is missing: " + key)
        need(smart_wwn(current) == smart_wwn(original), "core WWN changed or disappeared")
        for key in ("logical_block_size", "rotation_rate", "physical_block_size",
                    "scsi_protection_type", "scsi_protection_interval_bytes_per_lb"):
            if key == "logical_block_size" or key in original or key in current:
                value = exact_int(current.get(key))
                need(value is not None and value == exact_int(original.get(key)),
                     "core geometry/media evidence changed or is missing: " + key)
                need(key != "logical_block_size" or value > 0, "core logical block size is invalid")
        for sample in (original, current):
            size = sample.get("user_capacity", {}).get("bytes")
            need(exact_int(size) is not None and size > 0, "core capacity is missing or invalid")
            blocks = sample.get("user_capacity", {}).get("blocks")
            if blocks is not None:
                need(exact_int(blocks) is not None and blocks * sample["logical_block_size"] == size,
                     "core block count and capacity disagree")
            need(sample.get("smart_support", {}).get("available") is True and
                 sample["smart_support"].get("enabled") is True, "SMART availability/enabled state is not proven")
            need(sample.get("smart_status", {}).get("passed") is True, "current healthy SMART status is not established")
        need(current["user_capacity"]["bytes"] == original["user_capacity"]["bytes"], "core capacity changed")
        before, after = decode_health(original), decode_health(current)
        need(not before.get("invalid") and not after.get("invalid"), "core or original health fields are malformed")
        for kind in ("read", "write"):
            need("scsi_uncorrected_" + kind in after, "core SCSI error counter is missing: " + kind)
        failures, warnings = compare_health(before, after)
        existing_reviews = set(absolute_health(before)[1])
        new_warnings = [message for message in warnings if message not in existing_reviews]
        need(not failures and not new_warnings, "health changed between queries: " + "; ".join(failures + new_warnings))
        old_records = {key: value for key, value in original.items() if re.fullmatch(r"scsi_self_test_\d+", key)}
        records = {key: value for key, value in current.items() if re.fullmatch(r"scsi_self_test_\d+", key)}
        need(bool(records) or scsi_empty_selftest_log(current), "core self-test history is unavailable")
        need(len(records) >= len(old_records), "core query lost self-test history")
        for key, record in records.items():
            need(isinstance(record, dict), "core self-test record is malformed")
            status = exact_int(record.get("result", {}).get("value"))
            kind = exact_int(record.get("code", {}).get("value"))
            need(status is not None and (status <= 7 or status == 15) and kind is not None and kind <= 7,
                 "core self-test status/type is malformed or reserved")
            need(status not in (3, 4, 5, 6, 7), "core self-test failure history requires separate review")
            if kind in (3, 4, 7):
                # Reserved/abort TYPE fields in old completed/aborted records
                # are not failed RESULT fields. Retain them verbatim, but do
                # not accept a new, changed or active unknown-type operation.
                # run_selftest separately requires a fresh requested type 1/2.
                retained_record = (record in old_records.values() if continuing
                                   else record == old_records.get(key))
                need(status in (0, 1, 2) and retained_record,
                     "new, changed or active reserved/abort self-test history requires separate review")
        if not continuing:
            need(all(records.get(key) == value for key, value in old_records.items()), "self-test history changed during recovery")
        elif old_records:
            # SCSI exposes a bounded 20-entry newest-first log. One newly run
            # test may shift entries and evict the oldest full-log entry; an
            # in-progress entry may become its completion. Other rewrites are
            # not continuity and must not silently replace observed history.
            old = [old_records.get("scsi_self_test_" + str(i)) for i in range(len(old_records))]
            new = [records.get("scsi_self_test_" + str(i)) for i in range(len(records))]
            need(len(new) <= 20 and len(old) <= 20 and None not in old and None not in new,
                 "SCSI self-test history indexes/length are malformed")
            if old and old[0].get("result", {}).get("value") == 15:
                old = old[1:]
            retained = any(new[added:] == old[:len(new) - added] and
                           (len(new) == 20 or len(new) - added == len(old)) and
                           all(record["code"]["value"] not in (3, 4, 7) for record in new[:added])
                           for added in (0, 1) if added <= len(new))
            need(retained, "SCSI self-test history was replaced or lost on the cached route")
        state = current.get("scsi_self_test_status", {})
        need(isinstance(state, dict) and ("in_progress" not in state or type(state["in_progress"]) is bool),
             "core self-test activity fields are malformed")
        return ""
    except (CheckError, AttributeError, KeyError, TypeError, ValueError) as exc:
        return str(exc) or "core SCSI evidence is malformed"


def core_smart_evidence_error(original, current):
    """Verify the narrower query retained all evidence needed by this ATA run."""
    def need(condition, reason):
        if not condition:
            raise CheckError(reason)
    try:
        need(current.get("device", {}).get("protocol", "").lower() == "ata", "core response is not ATA")
        for key in ("model_name", "serial_number", "firmware_version"):
            value = current.get(key)
            need(isinstance(value, str) and bool(value.strip()) and value == original.get(key), "core identity changed or is missing: " + key)
        for key in ("vendor", "product", "rotation_rate"):
            need(key not in original and key not in current or
                 key in original and key in current and type(original[key]) is type(current[key]) and original[key] == current[key],
                 "core identity/media evidence changed or disappeared: " + key)
        need(smart_wwn(current) == smart_wwn(original), "core WWN changed or disappeared")
        for key in ("logical_block_size", "physical_block_size"):
            need(exact_int(current.get(key)) is not None and exact_int(original.get(key)) is not None and current[key] > 0 and current[key] == original.get(key), "core geometry changed or is missing: " + key)
        size = current.get("user_capacity", {}).get("bytes")
        old_size = original.get("user_capacity", {}).get("bytes")
        need(exact_int(size) is not None and exact_int(old_size) is not None and size > 0 and size == old_size, "core capacity changed or is missing")
        need(current.get("smart_support", {}).get("available") is True and current["smart_support"].get("enabled") is True, "SMART availability/enabled state is not proven")
        need(current.get("smart_status", {}).get("passed") is True and original.get("smart_status", {}).get("passed") is True, "current healthy SMART status is not established")
        compare_security(security_observation(original), current)
        table = current.get("ata_smart_attributes", {}).get("table")
        need(isinstance(table, list) and bool(table), "core ATA attributes are missing")
        before, after = decode_health(original), decode_health(current)
        need(not before.get("invalid") and not after.get("invalid"), "core or original health fields are malformed")
        need(set(before.get("attributes", {})) <= set(after.get("attributes", {})), "core query lost ATA counters")
        failures, warnings = compare_health(before, after)
        need(not failures and not warnings, "health changed between extended and core queries: " + "; ".join(failures + warnings))
        supported = current.get("ata_smart_data", {}).get("capabilities", {}).get("self_tests_supported")
        need(type(supported) is bool, "core self-test capability is unknown")
        need(original.get("ata_smart_data", {}).get("capabilities", {}).get("self_tests_supported") is supported,
             "self-test capability changed between queries")
        running, record, _summary = selftest_state(current, "ata")
        need(running is not None and selftest_state(original, "ata")[0] is not None, "core or original self-test activity is unknown")
        for sample in (original, current):
            active, latest, _description = selftest_state(sample, "ata")
            need(active is True or latest is None or latest[0] is True, "latest self-test failure requires separate review")
        for key, variants in (("ata_smart_error_log", ("extended", "summary")),
                              ("ata_smart_self_test_log", ("extended", "standard"))):
            log = current.get(key, {})
            need(isinstance(log, dict), "core log malformed: " + key)
            entries = [log[name] for name in variants if name in log]
            need(bool(entries), "core log missing: " + key)
            for entry in entries:
                need(isinstance(entry, dict), "core log entry malformed: " + key)
                count = exact_int(entry.get("count"))
                need(count is not None and exact_int(entry.get("revision")) is not None, "core log lacks explicit count/revision: " + key)
                need(count == 0 or isinstance(entry.get("table"), list) and bool(entry["table"]), "core nonempty log has no records: " + key)
                if key == "ata_smart_error_log":
                    need(count == 0, "core error history needs separate review")
            old_log = original.get(key, {})
            need(isinstance(old_log, dict), "original log malformed: " + key)
            old_counts = [exact_int(old_log[name].get("count")) for name in variants
                          if name in old_log and isinstance(old_log[name], dict)]
            need(all(count is not None for count in old_counts), "original log count is malformed: " + key)
            need(not old_counts or max(old_counts) <= max(entry["count"] for entry in entries), "core query lost earlier history: " + key)
        return ""
    except (CheckError, AttributeError, KeyError, TypeError, ValueError) as exc:
        return str(exc) or "core SMART evidence is malformed"


def decode_health(data):
    out = {"passed": None, "attributes": {}, "attribute_details": {}, "invalid": []}
    def mapping(value, label):
        if not isinstance(value, dict):
            out["invalid"].append("Malformed telemetry object: " + label)
            return {}
        return value
    def number(value, label):
        number = exact_int(value)
        if number is None:
            out["invalid"].append("Invalid/missing numeric telemetry: " + label)
        return number
    data = mapping(data, "root")
    status = mapping(data.get("smart_status", {}), "smart_status")
    if "passed" in status:
        if type(status["passed"]) is bool:
            out["passed"] = status["passed"]
        else:
            out["invalid"].append("Malformed overall health result")
    attributes = mapping(data.get("ata_smart_attributes", {}), "ata_smart_attributes")
    table = attributes.get("table", [])
    if not isinstance(table, list):
        out["invalid"].append("Malformed ATA attribute table")
        table = []
    for entry in table:
        item = mapping(entry, "ATA attribute entry")
        ident = number(item.get("id"), "ATA attribute ID")
        raw = mapping(item.get("raw", {}), "ATA raw attribute")
        value = number(raw.get("value"), "ATA attribute " + str(ident))
        if ident is not None and value is not None:
            if str(ident) in out["attributes"]:
                out["invalid"].append("Duplicate ATA health attribute ID: " + str(ident))
            out["attributes"][str(ident)] = value
            out["attribute_details"][str(ident)] = {
                key: copy.deepcopy(item[key]) for key in ("name", "value", "worst", "thresh", "when_failed", "flags", "raw") if key in item}
    if "scsi_grown_defect_list" in data:
        value = number(data["scsi_grown_defect_list"], "scsi_grown_defect_list")
        if value is not None:
            out["scsi_grown_defect_list"] = value
    native = extract_smart_native(data) or ""
    if type(data.get("_disktest_grown_defect_unknown")) is int:
        out["scsi_grown_defect_unknown"] = True
        out["scsi_grown_defect_bytes"] = data["_disktest_grown_defect_unknown"]
    unknown_defects = re.search(r"^\s*Grown defect list length=(\d+) bytes \[unknown number of elements\]\s*$", native, re.M)
    if unknown_defects:
        out["scsi_grown_defect_unknown"] = True
        out["scsi_grown_defect_bytes"] = int(unknown_defects[1])
        if "scsi_grown_defect_list" in out:
            out["invalid"].append("Native defect-list format reports unknown elements but JSON supplies an element count")
            out.pop("scsi_grown_defect_list", None)
    if "scsi_pending_defects" in data:
        entry = mapping(data["scsi_pending_defects"], "scsi_pending_defects")
        value = number(entry.get("count"), "scsi_pending_defects.count")
        if value is not None:
            out["scsi_pending_defects"] = value
    if "scsi_percentage_used_endurance_indicator" in data:
        value = number(data["scsi_percentage_used_endurance_indicator"], "scsi_percentage_used_endurance_indicator")
        if value is not None and value <= 255:
            out["scsi_percentage_used_endurance_indicator"] = value
        elif value is not None:
            out["invalid"].append("SCSI endurance indicator exceeds its byte range")
    # Current smartctl emits this counter only in native output (scsiprint.cpp).
    # An exact anchored label is a source; do not guess undocumented JSON keys.
    nonmedium = re.findall(r"^\s*Non-medium error count:\s*(\d+)\s*$", native, re.M)
    reported = [int(item) for item in nonmedium]
    if reported:
        if len(set(reported)) == 1:
            out["scsi_non_medium_errors"] = reported[0]
        else:
            out["invalid"].append("Contradictory SCSI non-medium error counts")
    for kind, entry in mapping(data.get("scsi_error_counter_log", {}), "scsi_error_counter_log").items():
        item = mapping(entry, "SCSI error counter " + kind)
        value = number(item.get("total_uncorrected_errors"), "SCSI uncorrected " + kind)
        if value is not None:
            out["scsi_uncorrected_" + kind] = value
    nv = mapping(data.get("nvme_smart_health_information_log", {}), "nvme_smart_health_information_log")
    for name in ("critical_warning", "media_errors", "num_err_log_entries", "percentage_used", "available_spare", "available_spare_threshold"):
        if name in nv:
            value = number(nv[name], name)
            if value is not None:
                out[name] = value
    # smartctl 7.5 supplies protocol-neutral normalized metrics. Preserve their
    # units and reject contradictory aliases instead of guessing precedence.
    for group, target, legacy in (("endurance_used", "endurance_used", "scsi_percentage_used_endurance_indicator"),
                                   ("spare_available", "available_spare", "available_spare")):
        if group in data:
            entry = mapping(data[group], group)
            value = number(entry.get("current_percent"), group + ".current_percent")
            if value is not None:
                aliases = [out[name] for name in (legacy, "percentage_used" if group == "endurance_used" else target) if name in out]
                if aliases and any(item != value for item in aliases):
                    out["invalid"].append("Contradictory normalized and protocol-specific health metric: " + group)
                else:
                    out[target] = value
    if "temperature" in data:
        temperature = data["temperature"]
        temp = temperature.get("current") if isinstance(temperature, dict) else None
        if type(temp) not in (int, float) or not math.isfinite(temp) or not -80 <= temp <= 200:
            # Temperature is an optional observation when the guard is off.
            # Keep its diagnostic separate from required media/health fields;
            # an enabled guard still rejects a missing usable reading.
            out["temperature_note"] = "Current temperature is unavailable or malformed; no reading inferred"
        else:
            out["temperature"] = temp
        trip = data["temperature"].get("drive_trip") if isinstance(data["temperature"], dict) else None
        if type(trip) in (int, float) and math.isfinite(trip) and 0 < trip < 255:
            out["temperature_trip"] = trip
        elif trip is not None:
            out["temperature_limit_note"] = "Reported temperature trip limit is unavailable/invalid; configured policy limit applies"
    return out


def ata_counter_known(health, key):
    """Recognize conventional smartmontools counter names, not just numeric IDs."""
    if "attribute_details" not in health:
        return True  # Legacy compact observations explicitly supply conventional counters.
    name = str(health.get("attribute_details", {}).get(key, {}).get("name", "")).lower()
    terms = {"5": "realloc", "187": "uncorrect", "197": "pending", "198": "uncorrect", "199": "crc"}
    return bool(name and terms.get(key, "\x00") in name and not any(term in name for term in ("vendor", "unknown", "_rate")))


THERMAL_WARNING_NOTICE = "NVMe temperature-critical warning is active; firmware reports a temperature condition requiring final review"


def thermal_warning(health):
    value = health.get("critical_warning", 0)
    return type(value) is int and bool(value & 2)


def thermal_only_health(health):
    """Only the exact NVMe temperature bit may follow the thermal setting.

    Do not mask any mixed critical bits, malformed values, ATA failure or
    independent media/health fields. Those are assessed separately.
    """
    value = health.get("critical_warning")
    return type(value) is int and value == 2


def runtime_smart_issues_allowed(health, config, final=False):
    allowed = {"historical threshold failure", "historical error records", "self-test failure records"}
    if final:
        allowed |= {"current health failure", "current attribute threshold failure"}
    elif config.max_temperature == 0 and thermal_only_health(health):
        allowed.add("current health failure")
    return allowed


def absolute_health(health):
    """Current defects and acceptance questions remain visible even without a delta.

    ATA raw attributes are vendor-defined: the established workshop counters
    are used only when smartmontools identifies their conventional names (or a
    compact fixture has no names). Reallocations and historical errors alone
    are not proof of a currently failing device. No invented wear score.
    """
    failures, reviews = [], []
    critical = health.get("critical_warning", 0)
    thermal_only = thermal_only_health(health)
    if thermal_only:
        reviews.append(THERMAL_WARNING_NOTICE)
    elif health.get("passed") is False or critical:
        failures.append("Device reports current health/critical warning")
    attrs = health.get("attributes", {})
    details = health.get("attribute_details", {})
    conventional = {"197": ("pending", "pending sectors"), "198": ("uncorrect", "offline uncorrectable sectors")}
    for key, (pattern, label) in conventional.items():
        value = attrs.get(key)
        name = str(details.get(key, {}).get("name", "")).lower()
        if type(value) is int and value > 0:
            if ata_counter_known(health, key):
                failures.append("Unacceptable current media condition: %s=%s (present before or after testing)" % (label, value))
            else:
                reviews.append("Vendor-specific ATA attribute %s=%s needs its model definition; not assumed to be a standard sector counter" % (key, value))
    for key, item in details.items():
        failure = str(item.get("when_failed", "")).lower()
        value, threshold = item.get("value"), item.get("thresh")
        current_threshold = type(value) is int and type(threshold) is int and threshold > 0 and value <= threshold
        if failure in ("now", "failing_now") or current_threshold:
            failures.append("Manufacturer ATA threshold currently failed: attribute %s (%s)" % (key, item.get("name", "unnamed")))
        elif failure in ("past", "in_the_past"):
            reviews.append("Manufacturer ATA threshold failed historically: attribute %s; original record retained" % key)
    for key, label in (("5", "reallocated sectors"), ("187", "reported uncorrectable history")):
        value = attrs.get(key)
        if type(value) is int and value > 0:
            label = label if ata_counter_known(health, key) else "vendor-specific attribute %s (%s)" % (key, details.get(key, {}).get("name", "unreported meaning"))
            reviews.append("Existing ATA %s=%s; site acceptance/history must be resolved, an unchanged value is not a clean bill of health" % (label, value))
    spare, threshold = health.get("available_spare"), health.get("available_spare_threshold")
    if type(spare) is int and type(threshold) is int and spare < threshold:
        failures.append("NVMe available spare %s%% is below the reported threshold %s%%" % (spare, threshold))
    if health.get("scsi_grown_defect_unknown"):
        reviews.append("Grown-defect element count is unavailable: the reported %s-byte list has an unknown format; bytes are not defects" % health.get("scsi_grown_defect_bytes", "unknown"))
    pending = health.get("scsi_pending_defects")
    if type(pending) is int and pending > 0:
        failures.append("Unacceptable current media condition: SCSI pending defects=%s" % pending)
    used = health.get("endurance_used", health.get("scsi_percentage_used_endurance_indicator", health.get("percentage_used")))
    if type(used) is int and used >= 100:
        reviews.append("Estimated endurance used=%s%%; rated endurance has been consumed, deployment acceptance is required" % used)
    if type(spare) is int and spare < 100 and threshold is None:
        reviews.append("NVMe available spare=%s%% but its threshold was not reported; spare condition is not established" % spare)
    for key, value in health.items():
        if key in ("scsi_grown_defect_list", "media_errors") or key.startswith("scsi_uncorrected_"):
            if type(value) is int and value > 0:
                reviews.append("Existing %s=%s; inspect history and applicable acceptance criteria even if unchanged" % (key, value))
    return list(dict.fromkeys(failures)), list(dict.fromkeys(reviews))


def compare_health(before, after):
    failures, warnings = absolute_health(after)
    warnings += before.get("invalid", []) + after.get("invalid", [])
    if after.get("passed") is None and "critical_warning" not in after:
        warnings.append("Current overall health was not established")
    # A generic overall-health Boolean cannot replace previously observed
    # critical/spare evidence. Missing or malformed values are never zero.
    for key in ("critical_warning", "available_spare", "available_spare_threshold"):
        if key in before or key in after:
            if exact_int(before.get(key)) is None or exact_int(after.get(key)) is None:
                warnings.append("Health field lacks a comparable before/after value: " + key)
    for key in set(before) | set(after):
        if key.startswith("scsi_uncorrected_") or key == "media_errors":
            if key not in before or key not in after:
                warnings.append("Counter lacks a comparable before/after value: " + key)
            elif after[key] > before[key]:
                failures.append("New %s: %s -> %s" % (key, before.get(key, 0), after[key]))
            elif after[key] < before[key]:
                warnings.append("Counter decreased/reset; historical continuity uncertain: " + key)
    a, b = before.get("attributes", {}), after.get("attributes", {})
    for key in ("5", "187", "197", "198", "199"):
        if key in a and key in b and a[key] != b[key] and (not ata_counter_known(before, key) or not ata_counter_known(after, key)):
            warnings.append("Vendor-specific ATA attribute %s changed: %s -> %s; its raw meaning is not a verified sector/path counter" % (key, a[key], b[key]))
            continue
        if key in a and key not in b:
            warnings.append("ATA counter unavailable after test: " + key)
        elif key in b and key not in a:
            warnings.append("ATA counter has no baseline: " + key)
        elif key in b and b[key] > a[key]:
            msg = "ATA attribute %s increased: %s -> %s" % (key, a.get(key, 0), b[key])
            (warnings if key == "199" else failures).append(msg)
        elif key in b and b[key] < a[key] and key in ("5", "187", "199"):
            # Pending/offline-uncorrectable attributes (197/198) may legitimately
            # change after rewriting/reassessment; do not call their fall a reset.
            warnings.append("ATA cumulative counter decreased/reset; historical continuity uncertain: " + key)
    for key, message, bucket in (("scsi_grown_defect_list", "Grown-defect count increased during test", failures),
                                 ("num_err_log_entries", "NVMe error-log count increased; inspect recorded command status before attributing cause", warnings)):
        if key in before or key in after:
            if key not in before or key not in after:
                warnings.append("Counter lacks a comparable before/after value: " + key)
            elif after[key] > before[key]:
                bucket.append(message)
            elif after[key] < before[key]:
                warnings.append("Counter decreased/reset; historical continuity uncertain: " + key)
    for key in ("scsi_non_medium_errors", "endurance_used", "scsi_percentage_used_endurance_indicator", "percentage_used"):
        if key not in before and key not in after:
            continue
        if key not in before or key not in after:
            warnings.append("Counter lacks a comparable before/after value: " + key)
        elif after[key] < before[key]:
            warnings.append("Counter decreased/reset; historical continuity uncertain: " + key)
        elif key == "scsi_non_medium_errors" and after[key] > before[key]:
            warnings.append("SCSI non-medium errors increased: %s -> %s; investigate command/path evidence, not assumed media failure" % (before[key], after[key]))
    return list(dict.fromkeys(failures)), list(dict.fromkeys(warnings))


def normalized_wwn(value):
    """Normalize only complete 64/128-bit hex IDs, never guessed substrings."""
    if not isinstance(value, str):
        return ""
    text = value.strip()
    if re.fullmatch(r"(?:0[xX])?(?:[0-9a-fA-F]{16}|[0-9a-fA-F]{32})", text):
        digits = text[2:] if text[:2].lower() == "0x" else text
        if int(digits, 16):
            return "0x" + digits.lower()
    return ""


def absent_wwn(value):
    return value is None or value == "" or (isinstance(value, str) and
            (not value.strip() or re.fullmatch(r"(?:0[xX])?(?:0{16}|0{32})", value.strip()) is not None))


def smart_wwn(obj):
    """Read the reported unit ID without inventing a missing identity."""
    found = []
    unit = obj.get("logical_unit_id")
    if not absent_wwn(unit):
        if not normalized_wwn(unit):
            raise CheckError("Malformed device WWN logical_unit_id")
        found.append(normalized_wwn(unit))
    value = obj.get("wwn")
    if not absent_wwn(value) and value != {}:
        if not isinstance(value, dict):
            raise CheckError("Malformed device WWN structure")
        numbers = [value.get(key) for key in ("naa", "oui", "id")]
        if all(type(number) is int and number >= 0 for number in numbers):
            naa, oui, unique = numbers
            if naa < 16 and oui < 2 ** 24 and unique < 2 ** 36:
                if any(numbers):
                    found.append("0x%01x%06x%09x" % (naa, oui, unique))
            else:
                raise CheckError("Malformed device WWN numeric range")
        else:
            raise CheckError("Malformed device WWN numeric fields")
    if len(set(found)) > 1:
        raise CheckError("Device reports contradictory WWN identities")
    return found[0] if found else ""


def ata_inquiry_model(kernel_model, full_model, protocol):
    """A representation relation, not proof of physical identity.

    Linux's SCSI inquiry model is 16 bytes; ATA IDENTIFY has 40 bytes.
    A separate serial/WWN agreement is required by the caller. Do not accept
    arbitrary prefixes, case changes, non-ASCII bytes or a different protocol.
    """
    return (protocol == "ata" and isinstance(kernel_model, str) and isinstance(full_model, str)
            and len(kernel_model) == 16 and 16 < len(full_model) <= 40
            and all(32 <= ord(char) < 127 for char in full_model)
            and kernel_model == full_model[:16])


def independent_block_geometry(path, expected_major_minor):
    """Read-only Linux ioctl fallback, called inside a supervised local worker.

    These generic Linux BLK ioctls return data-block bytes, physical-block bytes
    and capacity bytes. No format/security/control command is issued.
    """
    if sys.platform != "linux" or os.uname().machine not in (
            "x86_64", "i386", "i486", "i586", "i686", "aarch64", "armv7l", "armv8l", "riscv64"):
        raise CheckError("This architecture's ioctl encoding is not validated; use blockdev")
    fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | getattr(os, "O_CLOEXEC", 0))
    try:
        observed = os.fstat(fd)
        number = "%s:%s" % (os.major(observed.st_rdev), os.minor(observed.st_rdev))
        if not stat.S_ISBLK(observed.st_mode) or number != expected_major_minor:
            raise CheckError("Geometry ioctl opened a different device")
        logical = struct.unpack("=I", fcntl.ioctl(fd, 0x1268, bytes(4)))[0]  # BLKSSZGET
        physical = struct.unpack("=I", fcntl.ioctl(fd, 0x127b, bytes(4)))[0]  # BLKPBSZGET
        # BLKGETSIZE64 is _IOR(0x12,114,size_t); payload is always u64.
        request = 0x80001272 | (struct.calcsize("P") << 16)
        size = struct.unpack("=Q", fcntl.ioctl(fd, request, bytes(8)))[0]
        if logical <= 0 or physical <= 0 or size <= 0 or size % logical:
            raise CheckError("Independent block ioctl geometry is invalid")
        return {"logical": logical, "physical": physical, "size": size}
    finally:
        os.close(fd)


def reconcile_native_identity(dev, obj):
    """Reconcile supplied kernel/native identities without further device I/O."""
    dtype = obj.get("device", {}).get("type", "")
    protocol = str(obj.get("device", {}).get("protocol", "")).lower()
    if protocol == "ata":
        dev.protocol = "ata"
        dev.smart_type = dtype if dtype in ("ata", "sat", "sat,12", "sat,16") else ""
    elif protocol == "scsi":
        dev.protocol, dev.smart_type = "scsi", "scsi"
    elif protocol == "nvme":
        dev.protocol = "nvme" if dev.controller else "nvme-bridge"
        dev.smart_type = dtype
    try:
        reported_wwn = smart_wwn(obj)
    except CheckError as exc:
        dev.reasons.append(str(exc))
        reported_wwn = ""
    kernel_wwn = "" if absent_wwn(dev.wwn) else normalized_wwn(dev.wwn) or dev.wwn
    if reported_wwn and kernel_wwn and reported_wwn != kernel_wwn:
        dev.reasons.append("Kernel and device WWN disagree: %s / %s" % (dev.wwn, reported_wwn))
    reported_serial = obj.get("serial_number")
    serial_agrees = bool(isinstance(reported_serial, str) and dev.serial
                         and dev.serial == reported_serial.strip())
    wwn_agrees = bool(normalized_wwn(kernel_wwn) and reported_wwn == kernel_wwn)
    # Compare normalized IDs, but retain valid source spelling in the bound
    # identity/lock key so existing participating versions share the anchor.
    unit_id = obj.get("logical_unit_id")
    dev.wwn = dev.wwn if kernel_wwn else (unit_id.strip() if normalized_wwn(unit_id) else reported_wwn)
    for attribute, observed in (("serial", obj.get("serial_number")),
                                ("model", obj.get("model_name") or obj.get("product")),
                                ("vendor", obj.get("vendor"))):
        if observed is None or observed == "":
            continue
        if not isinstance(observed, str):
            dev.reasons.append("Malformed device identity: " + attribute)
            continue
        observed = observed.strip()
        previous = getattr(dev, attribute)
        # Whitespace differences in fixed-width inquiry fields are harmless;
        # identity disagreements are not overrides of the kernel observation.
        if previous and " ".join(previous.split()) != " ".join(observed.split()):
            if attribute == "model" and (serial_agrees or wwn_agrees) and ata_inquiry_model(previous, observed, dev.protocol):
                dev.identity_notes.append("Model display reconciled: Linux reports the 16-character prefix %s; ATA reports %s. The %s also matches. Confirm the full model and serial below." %
                                          (previous, observed, "serial" if serial_agrees else "WWN"))
            else:
                dev.reasons.append("Kernel and device %s disagree: %s / %s" %
                                   (attribute, previous, observed))
        setattr(dev, attribute, observed)
    firmware = obj.get("firmware_version") or obj.get("revision")
    if firmware:
        if not isinstance(firmware, str):
            dev.reasons.append("Malformed device identity: firmware")
        elif dev.firmware and dev.firmware.strip() != firmware.strip():
            dev.reasons.append("Kernel and device firmware disagree: %s / %s" % (dev.firmware, firmware))
        else:
            dev.firmware = firmware.strip()


def reconcile_native_geometry(dev, obj):
    """Retain exact native geometry/media observations and contradictions."""
    for attr, key in (("logical", "logical_block_size"), ("physical", "physical_block_size")):
        value = exact_int(obj.get(key))
        if key in obj and (value is None or value <= 0):
            dev.reasons.append("Malformed device geometry: " + key)
        elif value and getattr(dev, attr) and value != getattr(dev, attr):
            dev.reasons.append("Contradictory %s block sizes: kernel=%s telemetry=%s" % (attr, getattr(dev, attr), value))
        elif value:
            setattr(dev, attr, value)
    capacity = obj.get("user_capacity", {})
    reported = exact_int(capacity.get("bytes"))
    dev.native_capacity = {"logical": exact_int(obj.get("logical_block_size")), "size": reported,
                           "source": "SMART native capacity; does not establish Linux block access"}
    if "bytes" in capacity and (reported is None or reported <= 0):
        dev.reasons.append("Malformed device capacity")
    if reported and dev.size and reported != dev.size:
        dev.reasons.append("Kernel and device capacity disagree")
    if not dev.size and reported:
        dev.size = reported
    if "rotation_rate" in obj:
        rpm = exact_int(obj["rotation_rate"])
        if rpm is None or rpm == 1:
            dev.reasons.append("Malformed or unresolved rotational speed")
        else:
            actual_media = "ssd" if rpm == 0 else "hdd"
            if dev.media != "unknown" and dev.media != actual_media:
                dev.reasons.append("Kernel and device rotational-media indications disagree")
            dev.rpm, dev.media = rpm, actual_media
    pdt = obj.get("device_type", {})
    if isinstance(pdt, dict) and "scsi_value" in pdt:
        if exact_int(pdt["scsi_value"]) is None:
            dev.reasons.append("Malformed SCSI peripheral device type")
        elif pdt["scsi_value"] != 0:
            dev.peripheral = "scsi-type-" + str(pdt["scsi_value"])


class Probe:
    def __init__(self, runner, ui=None):
        self.runner = runner
        self.ui = ui or runner.ui
        self.recovery = recovery_controller(runner)
        self.last_smart = {}
        self.last_smart_result = None
        self.last_smart_issues = []
        self.last_smart_limitations = []
        self.last_smart_recovered = []
        self.last_smart_query = {}
        self._smart_routes = {}
        self.exclusive_discovery = False
        self.ownership = None
        self.recovery_observation_route = None

    @contextlib.contextmanager
    def recovery_observation(self, route):
        """Charge the optional health recheck, keeping fresh admission checks explicit."""
        self.recovery.authorize(route)
        previous, self.recovery_observation_route = self.recovery_observation_route, route
        try:
            with self.recovery.safety():
                yield
        finally:
            self.recovery_observation_route = previous

    def claim(self, device, stable=False):
        if self.runner.simulated or not self.exclusive_discovery:
            return
        if self.ownership is None:
            self.ownership = OwnershipSet(self.runner)
        self.ownership.claim(device, stable=stable)

    def release(self):
        if self.ownership is not None:
            ownership = self.ownership
            self.ownership = None
            ownership.close()

    def smart(self, device, announce=True):
        try:
            if not self.ui.debug:
                with self.ui.inspection():
                    return self._smart(device, announce=announce)
            return self._smart(device, announce=announce)
        except Cancelled:
            # The captured SMART response remains in Runner observations, but
            # an interrupted required activity query cannot leave a reusable
            # 'current' health/idle snapshot on Probe.
            self.last_smart, self.last_smart_result = {}, None
            self.last_sense_result = None
            raise
        except RecoveryDenied as exc:
            self.last_smart_issues.append("Optional SMART recovery not admitted: " + str(exc))
            # Current autonomous activity remains a separate required safety
            # observation; denying an optional report never proves it idle.
            with self.recovery.safety():
                self._observe_scsi_activity(device, self.last_smart, self.last_smart_issues)
            return self.last_smart, self.last_smart_issues

    def _smart(self, device, announce=True):
        if hasattr(self.runner, "set_target_context"):
            self.runner.set_target_context(device)
        self.last_smart = {}
        self.last_smart_issues = []
        self.last_smart_limitations = []
        self.last_smart_recovered = []
        self.last_smart_query = {}
        # Cache a command route, never live health, mount state or identity.
        # Without a Linux instance number and independent identity, do not cache.
        key = ((device.path, device.major_minor, device.diskseq, device.serial,
                normalized_wwn(device.wwn), device.model, device.vendor, device.firmware,
                device.size, device.logical, device.physical, device.controller,
                device.nsid, device.smart_type) if device.diskseq and device.major_minor
               and (device.serial or normalized_wwn(device.wwn)) else None)
        cached = self._smart_routes.get(key) if key else None
        args = list(cached["argv"]) if cached else smart_command(device)
        if not self.runner.available("smartctl"):
            self.last_smart_issues = ["smartctl unavailable; health telemetry not established"]
            return {}, self.last_smart_issues
        result = (self.recovery.run(self.recovery_observation_route, args, timeout=45, display=False, announce=True)
                  if self.recovery_observation_route is not None else
                  self.runner.run(args, timeout=45, display=False, announce=True))
        self.last_smart_result = result
        if result.returncode and self.ui.quiet_depth and not self.ui.debug and hasattr(self.runner, "remember_diagnostic"):
            self.runner.remember_diagnostic(result)
        if result.interrupted or result.timed_out or result.returncode < 0:
            self.ui.native_report(result.stdout + result.stderr)
            raise Cancelled("SMART query interrupted, killed or deadline exceeded; stale or partial output is not valid evidence")
        try:
            obj = smart_response(result)
        except CheckError as exc:
            self.ui.native_report(result.stdout + result.stderr)
            if hasattr(self.runner, "remember_diagnostic"):
                self.runner.remember_diagnostic(result, str(exc))
            self.last_smart_issues = ["smartctl response unavailable or not machine-readable: " + str(exc)]
            return {}, self.last_smart_issues
        issues = smart_exit_bits(result.returncode)
        self.last_smart_query = {"complete": not result.truncated,
            "status": result.returncode, "diagnostics": smart_diagnostic_lines(obj, result),
            "attempts": [diagnostic_attempt(device, obj, result)]}
        native = extract_smart_native(obj) or ""
        if native_warning_lines(CommandResult(args, result.returncode, native, result.stderr)):
            issues.append("native warning requires review")
        protocol = str(obj.get("device", {}).get("protocol", "")).lower()
        comparison_target = dataclasses.replace(device, protocol=protocol) if device.protocol in ("", "unknown") and protocol in ("ata", "scsi", "nvme") else device
        validate_core = scsi_core_evidence_error if protocol == "scsi" else core_smart_evidence_error
        if cached:
            problem = validate_core(cached["evidence"], obj, continuing=True) if protocol == "scsi" else validate_core(cached["evidence"], obj)
            if result.returncode or result.stderr.strip() or smart_diagnostic_lines(obj, result) or problem:
                self._smart_routes.pop(key, None)
                issues.append("Required SMART evidence unresolved: cached diagnostic route failed validation: " +
                              (problem or "command status/native diagnostic"))
            else:
                self.last_smart_recovered = [cached["note"]]
                self.last_smart_limitations = list(cached.get("limitations", []))
                if "_disktest_grown_defect_unknown" in cached["evidence"]:
                    obj["_disktest_grown_defect_unknown"] = cached["evidence"]["_disktest_grown_defect_unknown"]
                cached["evidence"] = copy.deepcopy(obj)
        cause = optional_smart_cause(obj, result) or scsi_optional_smart_cause(obj, result) or supplementary_smart_cause(obj, result)
        obj["_disktest_smart_argv"] = list(args)
        if hasattr(self.runner, "observation_record"):
            obj["_disktest_observation"] = self.runner.observation_record(result)
        self.last_smart, self.last_smart_issues = obj, issues
        investigate_scsi = (not cached and protocol == "scsi" and result.returncode == 4
                            and not result.truncated and not smart_diagnostic_lines(obj, result)
                            and not result.stderr.strip())
        if (not cached and (cause or investigate_scsi)
                and not compatibility_rejection(result, args, ("capability", "command"), self.runner)):
            # One read-only alternative, on the same node and with the same
            # explicitly selected device type. Never retry failed test/writes.
            core_args = smart_command(dataclasses.replace(device, protocol=protocol), core=True)
            route = self.recovery_observation_route or self.recovery.route("smart-query", result, repr(device.identity()),
                "Collect the supported narrower read-only SMART query; original command and required evidence remain recorded.", cap=2)
            alternative = self.recovery.run(route, core_args, timeout=45, display=False, announce=True)
            if alternative.interrupted or alternative.timed_out or alternative.returncode < 0:
                raise Cancelled("Core SMART query did not complete; no testing can be approved")
            attempt = diagnostic_attempt(comparison_target, None, alternative)
            self.last_smart_query["attempts"].append(attempt)
            try:
                core = smart_response(alternative)
                attempt.update(diagnostic_attempt(comparison_target, core, alternative))
                if alternative.returncode != 0 or alternative.stderr.strip() or smart_diagnostic_lines(core, alternative):
                    raise CheckError("Core SMART query reported an error or unresolved diagnostic")
                problem = validate_core(obj, core)
                if problem:
                    raise CheckError(problem)
                if not cause:
                    # A successful second snapshot cannot explain a prior
                    # unknown error. Request one expanded read-only trace; only
                    # an identified optional unsupported operation may recover.
                    trace_args = args[:-1] + ["-r", "scsiioctl,2", args[-1]]
                    trace = self.recovery.run(route, trace_args, timeout=45, display=False, announce=True)
                    if trace.interrupted or trace.timed_out or trace.returncode < 0:
                        raise Cancelled("Expanded SCSI diagnostic did not complete; no testing can be approved")
                    trace_attempt = diagnostic_attempt(comparison_target, None, trace)
                    self.last_smart_query["attempts"].append(trace_attempt)
                    traced = smart_response(trace)
                    trace_attempt.update(diagnostic_attempt(comparison_target, traced, trace))
                    cause = scsi_optional_smart_cause(traced, trace)
                    if hasattr(self.runner, "remember_diagnostic"):
                        self.runner.remember_diagnostic(trace, "Expanded read-only SCSI diagnostic; original status-4 cause requires classification")
                    if not cause or validate_core(traced, core):
                        raise CheckError("the original extended failure remains unclassified; clean core evidence alone cannot explain it")
            except Cancelled:
                raise
            except CheckError as exc:
                if hasattr(self.runner, "remember_diagnostic"):
                    self.runner.remember_diagnostic(alternative, "Core SMART evidence could not resolve the hold: " + str(exc))
                issues.append("core SMART fallback did not establish complete required evidence: " + str(exc))
            else:
                note = "Recovered SMART diagnostics: %s. Required identity, geometry, health and error/self-test evidence verified with %s; no required test coverage lost." % (cause, shlex.join(core_args))
                if hasattr(self.runner, "mark_diagnostic_recovered"):
                    self.runner.mark_diagnostic_recovered(result, alternative, cause)
                self.last_smart_recovered = [note]
                original_health = decode_health(obj)
                if original_health.get("scsi_grown_defect_unknown"):
                    self.last_smart_limitations.append("Grown-defect element count remains unknown; the native byte length is not a count")
                    core["_disktest_grown_defect_unknown"] = original_health["scsi_grown_defect_bytes"]
                obj = core
                args = core_args
                result = alternative
                issues = []
                if key:
                    if len(self._smart_routes) >= 4:
                        self._smart_routes.pop(next(iter(self._smart_routes)))
                    self._smart_routes[key] = {"argv": list(args), "evidence": copy.deepcopy(core), "note": note,
                                               "limitations": list(self.last_smart_limitations)}
        self._observe_scsi_activity(device, obj, issues)
        obj["_disktest_smart_argv"] = list(args)
        if hasattr(self.runner, "observation_record"):
            obj["_disktest_observation"] = self.runner.observation_record(result)
        self.last_smart = obj
        self.last_smart_result = result
        self.last_smart_issues = issues
        if issues and announce:
            self.ui.say("SMART status decoded: " + "; ".join(issues), "WARN")
        return obj, issues

    def _observe_scsi_activity(self, device, obj, issues):
        """Current activity is a separate observation, not a reward for SMART success.

        A missing health field must not prevent the supported same-endpoint
        REQUEST SENSE query. Its strict decoder still rejects not-ready,
        malformed and ambiguous sense data; TUR readiness is not an idle proof.
        """
        self.last_sense_result = None
        history_issues = {"historical threshold failure", "historical error records", "self-test failure records"}
        activity_target = device
        independently_bound = False
        try:
            protocol = str(obj.get("device", {}).get("protocol") or device.protocol).lower()
            # First discovery has not reconciled protocol yet. A valid native
            # response can supply it, while the independent kernel identity,
            # instance and geometry must still match before this extra query.
            if device.protocol in ("", "unknown") and protocol in ("ata", "scsi", "nvme"):
                activity_target = dataclasses.replace(device, protocol=protocol)
            independently_bound = independent_diagnostic_target(activity_target)
            if obj.get("device"):
                validate_smart_binding(activity_target, obj)
        except (CheckError, AttributeError, TypeError):
            independently_bound = False
            protocol = ""
        usual = not (set(issues) - history_issues) and scsi_idle_probe_needed(obj)
        separate = (protocol == "scsi" and independently_bound and
                    selftest_state(obj, "scsi")[0] is not True)
        if usual or separate:
            if self.runner.available("sg_requests"):
                sense = self.runner.run(scsi_sense_command(activity_target), timeout=30,
                                        display=False, announce=True)
                self.last_sense_result = sense
                if sense.interrupted or sense.timed_out or sense.returncode < 0:
                    raise Cancelled("SCSI idle-state query did not complete; no test can start")
                state, explanation = scsi_sense_state(sense)
                if state is None:
                    issues.append("SCSI idle state unresolved: " + explanation)
                    if hasattr(self.runner, "remember_diagnostic"):
                        self.runner.remember_diagnostic(sense, explanation)
                else:
                    obj["_disktest_scsi_sense"] = {"running": state, "summary": explanation}
            else:
                issues.append("SCSI idle state unresolved: sg_requests from sg3-utils is needed for a fresh current-state check; an empty log or an old completed record cannot prove idle")

    def discover(self, reference, verbose=True):
        _raise_if_session_stopped(self.runner)
        if hasattr(self.runner, "set_target_context"):
            self.runner.set_target_context(reference=reference)
        try:
            with self.ui.inspection():
                current = self._discover(reference, verbose=verbose)
        except CheckError:
            _raise_if_session_stopped(self.runner)
            raise
        _raise_if_session_stopped(self.runner)
        if hasattr(self.runner, "set_target_context"):
            self.runner.set_target_context(current)
        return current

    def _discover(self, reference, verbose=True):
        if not isinstance(reference, str) or not reference:
            raise CheckError("A nonempty exact device reference is required")
        path = reference if reference.startswith("/") else "/dev/" + reference
        if not path.startswith("/dev/") or "\x00" in path:
            raise CheckError("Target must be an exact /dev device reference")
        path = os.path.realpath(path)
        if not path.startswith("/dev/"):
            raise CheckError("Device reference resolves outside /dev")
        try:
            st = os.stat(path)
        except OSError as exc:
            raise CheckError("Cannot inspect exact target %s: %s; names are never guessed" % (path, exc))
        generic_class = Path("/sys/class/scsi_generic", Path(path).name)
        bsg_class = Path("/sys/class/bsg", Path(path).name)
        if stat.S_ISCHR(st.st_mode) and (generic_class.exists() or bsg_class.exists()):
            dev = Device(path, Path(path).name, "%s:%s" % (os.major(st.st_rdev), os.minor(st.st_rdev)),
                         peripheral="generic", sg=path, protocol="scsi")
            classpath = generic_class if generic_class.exists() else bsg_class
            if read_text(classpath / "dev") != dev.major_minor:
                raise CheckError("Generic endpoint does not match its sysfs device number")
            syspath = classpath / "device"
            dev.sys_path = os.path.realpath(str(syspath))
            verify_selected_log_backing(self.ui, dev)
            dev.vendor = read_text(syspath / "vendor")
            dev.model = read_text(syspath / "model")
            dev.firmware = read_text(syspath / "rev")
            dev.reasons.append("Generic endpoint has no proven ordinary block-data target")
            self.claim(dev)
            self._enrich(dev, verbose)
            scope_admission_findings(dev)
            self.claim(dev, stable=True)
            return dev
        if not stat.S_ISBLK(st.st_mode):
            raise CheckError("Target is not a block device or mapped SCSI generic endpoint")
        number = "%s:%s" % (os.major(st.st_rdev), os.minor(st.st_rdev))
        verify_selected_log_backing(self.ui, Device(path, Path(path).name, number))
        columns = "NAME,KNAME,MAJ:MIN,TYPE,SIZE,MODEL,SERIAL,VENDOR,REV,TRAN,ROTA,RO,LOG-SEC,PHY-SEC,MOUNTPOINTS,WWN,PKNAME,FSTYPE"
        result = self.runner.run(["lsblk", "--bytes", "--json", "--paths", "--output", columns],
                                 timeout=30, display=verbose, announce=True)
        legacy_columns = False
        if (result.returncode > 0 and not compatibility_rejection(result, result.argv, ("capability", "command"), self.runner)
                and re.search(r"unknown column[^\n]*(?:MOUNTPOINTS|WWN|ROTA|VENDOR|REV|FSTYPE|PKNAME)",
                              result.stderr + result.stdout, re.I)):
            # One documented representation fallback. Every omitted identity
            # field still needs native corroboration; namespace use is checked
            # below even when this old lsblk exposes only one mountpoint.
            self.ui.native_report(result.stdout + result.stderr)
            self.ui.say("lsblk lacks an optional inventory column; retrying core JSON fields with native/sysfs corroboration", "RECOVERY")
            core_columns = "NAME,KNAME,MAJ:MIN,TYPE,SIZE,MODEL,SERIAL,TRAN,RO,LOG-SEC,PHY-SEC,MOUNTPOINT"
            route = self.recovery.route("inventory-syntax", result, path,
                "Repeat the same read-only inventory with supported core columns and native/sysfs corroboration.", cap=1)
            result = self.recovery.run(route, ["lsblk", "--bytes", "--json", "--paths", "--output", core_columns],
                                       timeout=30, display=verbose, announce=True)
            legacy_columns = True
        if result.returncode or result.interrupted or result.timed_out:
            self.ui.native_report(result.stdout + result.stderr)
            raise CheckError("lsblk inventory failed; update tool compatibility before testing")
        obj = parse_json(result)
        nodes = []
        def walk(items):
            if not isinstance(items, list):
                raise CheckError("Block inventory has a malformed device list")
            for item in items:
                if not isinstance(item, dict):
                    raise CheckError("Block inventory contains a non-object device")
                if legacy_columns and "mountpoint" in item:
                    if item["mountpoint"] is not None and not isinstance(item["mountpoint"], str):
                        raise CheckError("Legacy mountpoint inventory is malformed")
                    item["mountpoints"] = [item["mountpoint"]]
                nodes.append(item)
                walk(item.get("children") or [])
        walk(obj.get("blockdevices", []))
        major_minor = "%s:%s" % (os.major(st.st_rdev), os.minor(st.st_rdev))
        matches = [x for x in nodes if x.get("maj:min") == major_minor]
        if not matches:
            raise CheckError("Target absent from block inventory")
        item = matches[0]
        def exact_nonnegative(value):
            if isinstance(value, bool):
                return None
            if isinstance(value, int) and value >= 0:
                return value
            if isinstance(value, str) and value.isdecimal():
                return int(value)
            return None
        kname = Path(item.get("kname") or path).name
        sys_path = os.path.realpath("/sys/dev/block/" + major_minor)
        syspath = Path(sys_path)
        rota = item.get("rota")
        dev = Device(path, kname, major_minor, sys_path,
                     str(item.get("vendor") or "").strip(), str(item.get("model") or "").strip(),
                     str(item.get("serial") or "").strip(), str(item.get("wwn") or "").strip(),
                     str(item.get("rev") or "").strip(), transport=str(item.get("tran") or "unknown"),
                     media="hdd" if rota is True or rota == 1 else "ssd" if rota is False or rota == 0 else "unknown",
                     logical=int_value(item.get("log-sec")), physical=int_value(item.get("phy-sec")),
                     size=int_value(item.get("size")), readonly=bool(item.get("ro")),
                     zoned=read_text(syspath / "queue/zoned", "unknown"), diskseq=read_text(syspath / "diskseq"))
        if legacy_columns:
            dev.identity_notes.append("Older lsblk JSON columns: omitted identity/classification fields require native corroboration; all visible mount namespaces remain checked")
        if read_text(syspath / "dev") != major_minor or syspath.name != kname:
            dev.reasons.append("Kernel inventory and sysfs target mapping disagree")
        if not dev.diskseq or not dev.diskseq.isdecimal():
            dev.reasons.append("Kernel disk sequence number unavailable; replacement cannot be audited")
        for part in syspath.parts:
            if re.fullmatch(r"nvme\d+", part):
                dev.controller = "/dev/" + part
        self.claim(dev)
        if not isinstance(rota, (bool, int)) or rota not in (True, False, 0, 1):
            dev.reasons.append("Rotational-media indication is unavailable or malformed")
        if not isinstance(item.get("ro"), (bool, int)) or item.get("ro") not in (True, False, 0, 1):
            dev.reasons.append("Read-only state is unavailable or malformed")
        for column, sysfile, factor in (("size", "size", 512), ("log-sec", "queue/logical_block_size", 1),
                                         ("phy-sec", "queue/physical_block_size", 1)):
            observed = exact_nonnegative(item.get(column))
            kernel = exact_nonnegative(read_text(syspath / sysfile))
            if observed is None or observed <= 0 or kernel is None or kernel * factor != observed:
                dev.reasons.append("Exact %s geometry is missing, invalid or contradicts sysfs" % column)
        dev.block_geometry = {"logical": dev.logical, "physical": dev.physical, "size": dev.size,
                              "source": "lsblk + sysfs", "ioctl_verified": False}
        if self.runner.available("blockdev"):
            geometry = self.runner.run(["blockdev", "--getss", "--getpbsz", "--getsize64", path], timeout=30, display=False)
            fields = geometry.stdout.split()
            if (geometry.returncode == 0 and not geometry.interrupted and not geometry.timed_out and not geometry.truncated
                    and len(fields) == 3 and all(x.isdecimal() for x in fields)
                    and tuple(map(int, fields)) == (dev.logical, dev.physical, dev.size) and dev.size > 0):
                dev.block_geometry.update(ioctl_verified=True, source="lsblk + sysfs + blockdev ioctls")
            else:
                dev.reasons.append("Independent block ioctl geometry is unavailable or contradicts Linux inventory")
        else:
            try:
                geometry = self.runner.local_io("Reading independent block geometry with Linux ioctls",
                    lambda: independent_block_geometry(path, major_minor), timeout=30.0)
                if geometry != {"logical": dev.logical, "physical": dev.physical, "size": dev.size}:
                    raise CheckError("Kernel ioctl geometry contradicts inventory")
                dev.block_geometry.update(ioctl_verified=True, source="lsblk + sysfs + supervised Linux ioctls")
                dev.identity_notes.append("blockdev unavailable: independent geometry verified with read-only Linux ioctls")
            except (AttributeError, CheckError, OSError) as exc:
                dev.reasons.append("Independent exposed-geometry verification is incomplete: %s" % exc)
        for name, relative in (("discard_granularity", "queue/discard_granularity"),
                               ("discard_max_bytes", "queue/discard_max_bytes"),
                               ("discard_max_hw_bytes", "queue/discard_max_hw_bytes"),
                               ("discard_alignment", "discard_alignment"),
                               ("max_sectors_kb", "queue/max_sectors_kb")):
            raw = read_text(syspath / relative)
            if raw.isdecimal():
                dev.block_geometry[name] = int(raw)
        if item.get("type") != "disk":
            dev.reasons.append("Target type %s is not a direct whole disk" % item.get("type"))
        if not isinstance(item.get("mountpoints"), list):
            dev.reasons.append("Target mountpoint inventory is unavailable or malformed")
        dev.mounts = [str(x) for x in (item.get("mountpoints") or []) if x]
        try:
            dev.holders = [x.name for x in (syspath / "holders").iterdir()]
        except OSError:
            dev.reasons.append("Cannot establish holder state")
        signature_paths = [path]
        for c in item.get("children") or []:
            cpath = str(c.get("name") or "")
            cmajor = str(c.get("maj:min") or "")
            csyspath = Path(os.path.realpath("/sys/dev/block/" + cmajor))
            cmounts = [str(x) for x in (c.get("mountpoints") or []) if x]
            if not isinstance(c.get("mountpoints"), list):
                dev.reasons.append("Child mountpoint inventory is unavailable or malformed")
            try:
                cstat = os.stat(cpath)
                child_mm = "%s:%s" % (os.major(cstat.st_rdev), os.minor(cstat.st_rdev))
                if not stat.S_ISBLK(cstat.st_mode) or child_mm != cmajor:
                    dev.reasons.append("Child device node does not match inventory: " + cpath)
                elif c.get("type") == "part" and csyspath.parent == syspath and cpath.startswith("/dev/"):
                    signature_paths.append(cpath)
            except OSError:
                dev.reasons.append("Cannot inspect child device node: " + cpath)
            if c.get("type") == "part" and csyspath.parent != syspath:
                dev.reasons.append("Child partition does not belong to verified target: " + cpath)
            child_start = exact_nonnegative(read_text(csyspath / "start"))
            child_size = exact_nonnegative(c.get("size"))
            if child_start is None or child_size is None or child_size <= 0:
                dev.reasons.append("Child geometry is missing or malformed: " + cpath)
            elif child_start * 512 + child_size > dev.size:
                dev.reasons.append("Child geometry extends beyond target: " + cpath)
            try:
                holders = [x.name for x in (csyspath / "holders").iterdir()]
            except OSError:
                holders = ["unreadable-holder-state"]
            dev.children.append(Child(cpath, cmajor, int_value(read_text(csyspath / "start")) * 512,
                                      int_value(c.get("size")), cmounts, holders))
            if c.get("type") != "part" or c.get("children"):
                dev.reasons.append("Stacked/active child storage requires separate deactivation")
        # lsblk may be stale. Require its partition set to match immediate sysfs children.
        kernel_partitions = set()
        try:
            for entry in syspath.iterdir():
                try:
                    (entry / "partition").stat()
                except (FileNotFoundError, NotADirectoryError):
                    continue
                except OSError:
                    dev.reasons.append("Cannot audit a possible sysfs partition")
                    continue
                identifier = read_text(entry / "dev")
                if not re.fullmatch(r"\d+:\d+", identifier):
                    dev.reasons.append("Sysfs partition device number is missing/malformed")
                else:
                    kernel_partitions.add(identifier)
            listed_partitions = {str(child.get("maj:min")) for child in item.get("children") or [] if child.get("type") == "part"}
            if kernel_partitions != listed_partitions:
                dev.reasons.append("Sysfs and lsblk partition sets disagree; hidden/stale child topology")
        except OSError:
            dev.reasons.append("Cannot enumerate exact sysfs partition topology")
        if dev.controller:
            dev.protocol, dev.smart_type = "nvme", "nvme"
            dev.nsid = int_value(read_text(syspath / "nsid", read_text(syspath / "device/nsid")))
            if not dev.nsid:
                dev.reasons.append("NVMe namespace ID could not be established")
        else:
            generic = syspath / "device/scsi_generic"
            try:
                names = list(generic.iterdir())
                if len(names) == 1:
                    dev.sg = "/dev/" + names[0].name
            except OSError:
                pass
            pdt = read_text(syspath / "device/type", "0")
            if pdt != "0":
                dev.peripheral = "scsi-type-" + pdt
        # Cheap topology and ownership inputs are re-read on every gate.
        swaps = read_text("/proc/swaps", "UNREADABLE")
        if swaps == "UNREADABLE":
            record_usage_evidence(dev, "swap-unavailable", "unknown", "Cannot inspect swap state")
        targets = {path} | {os.path.realpath(c.path) for c in dev.children}
        target_ids = {major_minor} | {c.major_minor for c in dev.children}
        for line in swaps.splitlines()[1:]:
            fields = line.split()
            if not fields:
                continue
            swap_path = re.sub(r"\\([0-7]{3})", lambda match: chr(int(match.group(1), 8)), fields[0])
            if os.path.realpath(swap_path) in targets:
                record_usage_evidence(dev, "active-swap", "active", "Target or child is active swap", endpoint=swap_path, role="swap")
                continue
            try:
                swap_stat = os.stat(swap_path)
                number = swap_stat.st_rdev if stat.S_ISBLK(swap_stat.st_mode) else swap_stat.st_dev
                if "%s:%s" % (os.major(number), os.minor(number)) in target_ids:
                    record_usage_evidence(dev, "swap-backing", "active", "An active swap file/device is backed by this target", endpoint=swap_path, role="swap backing")
            except OSError:
                record_usage_evidence(dev, "swap-backing-unknown", "unknown", "Cannot resolve an active swap backing device; ownership is uncertain")
        zfs_loaded = Path("/sys/module/zfs").exists()
        # Mountpoints alone miss other mount namespaces and multi-device filesystems.
        # Inspect every visible namespace, deduplicating the usual single namespace.
        namespace_seen = set()
        try:
            processes = list(Path("/proc").iterdir())
        except OSError:
            processes = []
            record_usage_evidence(dev, "namespace-inventory", "unknown", "Cannot enumerate process mount namespaces")
        for process in processes:
            if not process.name.isdecimal():
                continue
            try:
                ns = (process / "ns/mnt").stat()
                nsid = (ns.st_dev, ns.st_ino)
                if nsid in namespace_seen:
                    continue
                mountinfo = (process / "mountinfo").read_text()
                namespace_seen.add(nsid)
            except FileNotFoundError:
                continue  # Process exited during this read-only survey.
            except (OSError, UnicodeError):
                record_usage_evidence(dev, "namespace-unavailable", "unknown", "Cannot inspect a visible process mount namespace")
                continue
            for line in mountinfo.splitlines():
                fields = line.split()
                if len(fields) < 6 or "-" not in fields:
                    record_usage_evidence(dev, "namespace-malformed", "unknown", "A mount namespace returned malformed mount information")
                elif fields[2] in target_ids:
                    record_usage_evidence(dev, "namespace-mounted", "active", "Target or child is mounted in process namespace " + process.name, endpoint=fields[4], role="root mount in visible namespace" if fields[4] == "/" else "boot mount in visible namespace" if fields[4] in ("/boot", "/boot/efi") else "")
        btrfs = Path("/sys/fs/btrfs")
        if btrfs.exists():
            try:
                for filesystem in btrfs.iterdir():
                    members = filesystem / "devices"
                    if not members.exists():
                        continue
                    for member in members.iterdir():
                        member_id = read_text(member / "dev")
                        if not member_id:
                            record_usage_evidence(dev, "btrfs-backing-unknown", "unknown", "Cannot resolve an active Btrfs member")
                        elif member_id in target_ids:
                            record_usage_evidence(dev, "btrfs-member", "active", "Target or child is a mounted Btrfs filesystem member")
            except OSError:
                record_usage_evidence(dev, "btrfs-unavailable", "unknown", "Cannot audit mounted Btrfs member state")
        # Observe current signatures without blkid's cache. Existing members and
        # encryption containers restrict writes; they do not prohibit useful reads.
        member_types = {"btrfs", "zfs_member", "lvm1_member", "lvm2_member", "bcache",
                        "bcachefs", "ceph_bluestore", "drbd", "vdo", "vmfs", "vmfs_volume_member",
                        "mpath_member", "crypto_luks"}
        dev.signature_probe_complete = bool(self.runner.available("wipefs"))
        if not dev.signature_probe_complete:
            dev.admission_findings.append(AdmissionFinding("H-SIGNATURE-PROBE", "existing-layout",
                "wipefs unavailable; current storage membership cannot be audited", MUTATING_OPERATIONS, False))
        else:
            for candidate in signature_paths:
                signature = self.runner.run(["wipefs", "--no-act", "--json", candidate], timeout=30,
                                            display=verbose, announce=True)
                if signature.returncode or signature.interrupted or signature.timed_out:
                    dev.admission_findings.append(AdmissionFinding("H-SIGNATURE-PROBE", "existing-layout",
                        "Current signature probe failed: " + candidate, MUTATING_OPERATIONS, False))
                    continue
                try:
                    records = parse_json(signature).get("signatures")
                    if not isinstance(records, list):
                        raise CheckError("Signature result lacks a list")
                    for record in records:
                        if not isinstance(record, dict) or not isinstance(record.get("type"), str):
                            raise CheckError("Malformed signature record")
                        kind = record["type"].lower()
                        dev.storage_signatures.append({"type": kind, "path": candidate, "source": "wipefs --no-act"})
                except CheckError:
                    dev.admission_findings.append(AdmissionFinding("H-SIGNATURE-PROBE", "existing-layout",
                        "Current signatures are not machine-auditable: " + candidate, MUTATING_OPERATIONS, False))
        for candidate in [item] + (item.get("children") or []):
            cached = str(candidate.get("fstype") or "").lower()
            if cached in member_types or cached in ("bitlocker", "bitlocker_volume") or cached.endswith("_raid_member"):
                dev.storage_signatures.append({"type": cached, "path": str(candidate.get("name") or path), "source": "lsblk"})
        if zfs_loaded and any(record["type"] == "zfs_member" for record in dev.storage_signatures):
            if not self.runner.available("zpool"):
                record_usage_evidence(dev, "zfs-unavailable", "unknown", "This target has a ZFS member signature and ZFS is loaded; zpool is unavailable to establish whether it is active")
            else:
                active = self.runner.run(["zpool", "status", "-P", "-L"], timeout=30, display=False, announce=True)
                try:
                    if active.interrupted or active.timed_out or active.truncated or active.returncode != 0:
                        raise CheckError("Current ZFS pool membership could not be established")
                    if active.stderr.strip() and active.stderr.strip().lower() != "no pools available":
                        raise CheckError("ZFS pool inventory reported an unresolved diagnostic")
                    if not active.stdout.strip() and "no pools available" not in active.stderr.lower():
                        raise CheckError("ZFS pool inventory is empty without a verified no-pools result")
                    for member_path in re.findall(r"(?m)^\s*(/\S+)\s+", active.stdout):
                        value = os.stat(member_path)
                        if not stat.S_ISBLK(value.st_mode):
                            continue
                        identifier = "%s:%s" % (os.major(value.st_rdev), os.minor(value.st_rdev))
                        if identifier in target_ids:
                            record_usage_evidence(dev, "zfs-active", "active", "Target or child is an active ZFS pool member")
                except (CheckError, OSError) as exc:
                    record_usage_evidence(dev, "zfs-inactive-unknown", "unknown", "Cannot prove this ZFS member inactive: " + str(exc))
        if dev.transport in ("fc", "iscsi", "fcoe") or "virtual" in sys_path or "multipath" in sys_path:
            record_usage_evidence(dev, "shared-topology", "unknown", "Shared/virtual/fabric topology requires a dedicated external ownership procedure")
        dev.usage_checked = not any(item.state == "unknown" for item in dev.usage_evidence)
        dev.signature_probe_complete = dev.signature_probe_complete and not any(
            item.code == "H-SIGNATURE-PROBE" for item in dev.admission_findings)
        self._enrich(dev, verbose)
        scope_admission_findings(dev)
        self.claim(dev, stable=True)
        for other in nodes:
            if other.get("type") != "disk" or other.get("maj:min") == major_minor:
                continue
            other_wwn = str(other.get("wwn") or "").strip()
            same = bool(dev.wwn and (normalized_wwn(other_wwn) or other_wwn) == (normalized_wwn(dev.wwn) or dev.wwn))
            other_model = str(other.get("model") or "").strip()
            same_model = (other_model == dev.model or
                          ata_inquiry_model(other_model, dev.model, dev.protocol))
            same = same or bool(dev.serial and dev.model and str(other.get("serial") or "").strip() == dev.serial
                                and same_model)
            if dev.controller:
                other_mm = str(other.get("maj:min") or "")
                other_sys = Path(os.path.realpath("/sys/dev/block/" + other_mm))
                same_controller = Path(dev.controller).name in other_sys.parts
                if same or same_controller:
                    dev.reasons.append("Multiple namespaces/paths share the NVMe drive/controller; whole-controller ownership is unresolved")
            elif same:
                dev.aliases.append(str(other.get("name")))
        dev.reasons = list(dict.fromkeys(dev.reasons))
        if verbose:
            self.ui.say("Inventory: " + json.dumps(dataclasses.asdict(dev), ensure_ascii=True, sort_keys=True))
        return dev

    def nvme_selftest_support(self, device, announce=True):
        """Read native OACS when SMART JSON omitted the structured capability."""
        device.selftest_supported = None
        if not device.controller or not self.runner.available("nvme"):
            device.selftest_source = "Unknown: native NVMe controller mapping or nvme utility unavailable"
            device.reasons.append("NVMe self-test capability is unknown; unsupported cannot be assumed")
            return
        result = self.runner.run(nvme_identify_command(device, machine=True), timeout=45,
                                 display=False, announce=True)
        if result.interrupted or result.timed_out or result.returncode < 0:
            raise Cancelled("NVMe capability query did not finish; partial output is not valid evidence")
        try:
            if result.returncode != 0:
                raise CheckError("Native NVMe Identify Controller failed with status %s" % result.returncode)
            if native_warning_lines(result):
                raise CheckError("Native NVMe Identify Controller reported a warning: " + "; ".join(native_warning_lines(result)))
            identify = parse_json(result)
            device.selftest_supported = nvme_selftest_capability(identify, device)
            device.selftest_source = "Native Identify Controller OACS=0x%04x, bit 4=%s" % (
                identify["oacs"], 1 if device.selftest_supported else 0)
            if announce:
                self.ui.say("NVMe device self-test: %s (%s)" %
                            ("supported" if device.selftest_supported else "not supported", device.selftest_source))
        except CheckError as exc:
            device.selftest_source = "Unknown: " + str(exc)
            if isinstance(exc, IdentityConflict):
                device.admission_findings.append(AdmissionFinding("H-CONTROLLER-IDENTITY", "identity",
                    str(exc), ACTIVE_OPERATIONS))
            else:
                device.reasons.append("NVMe self-test capability could not be established: " + str(exc))
            if announce:
                self.ui.say(device.selftest_source, "WARN")

    def _enrich(self, dev, verbose):
        dev.kernel_identity = {key: getattr(dev, key) for key in ("serial", "model", "vendor", "wwn")}
        obj, issues = self.smart(dev, announce=verbose)
        dev.telemetry_limitations = list(self.last_smart_limitations)
        dev.recovered_diagnostics = list(self.last_smart_recovered)
        dev.selftest_estimates = reported_selftest_seconds(obj)
        integrity = {}
        if dev.sys_path:
            for name in ("format", "device_is_integrity_capable", "protection_interval_bytes",
                         "tag_size", "read_verify", "write_generate"):
                try:
                    integrity[name] = (Path(dev.sys_path) / "integrity" / name).read_text().strip()
                except FileNotFoundError:
                    pass  # Optional kernel attributes vary between versions.
                except OSError as exc:
                    dev.reasons.append("Cannot read exposed block-integrity metadata %s: %s" % (name, exc))
        dev.security = security_observation(obj)
        dev.reasons.extend("Security configuration unresolved: " + issue for issue in dev.security["issues"])
        if dev.security.get("locked") is True:
            dev.reasons.append("Security configuration locked: payload access is unavailable; no automatic unlock or reset is permitted")
        dev.protection = protection_observation(obj, integrity)
        dev.reasons.extend(dev.protection["issues"])
        dev.reasons += [issue for issue in issues if issue.startswith(("SCSI idle state unresolved:", "Required SMART evidence unresolved:"))]
        if "native warning requires review" in issues:
            dev.reasons.append("Identity/health command reported a native warning; inspect the diagnostic before testing")
        for key in ("device", "smart_status", "user_capacity", "ata_smart_data", "ata_smart_attributes",
                    "nvme_smart_health_information_log", "scsi_error_counter_log"):
            if key in obj and not isinstance(obj[key], dict):
                dev.reasons.append("Malformed telemetry object: " + key)
                return
        reconcile_native_identity(dev, obj)
        reconcile_native_geometry(dev, obj)
        # SMART success is a required observation, not the absence of a failure bit.
        passed = obj.get("smart_status", {}).get("passed")
        if passed is not True and passed is not False:
            dev.reasons.append("Current health assessment is unavailable or malformed")
        attribute_table = obj.get("ata_smart_attributes", {}).get("table", [])
        if not isinstance(attribute_table, list):
            dev.reasons.append("Malformed ATA health-attribute table")
            return
        for entry in attribute_table:
            if not isinstance(entry, dict) or not isinstance(entry.get("raw"), dict):
                dev.reasons.append("Malformed ATA health attribute")
                return
            if exact_int(entry.get("id")) is None or exact_int(entry["raw"].get("value")) is None:
                dev.reasons.append("ATA health attribute lacks an exact numeric value")
                return
        for kind, counters in obj.get("scsi_error_counter_log", {}).items():
            if not isinstance(counters, dict):
                dev.reasons.append("Malformed SCSI error counters: " + str(kind))
                return
            if "total_uncorrected_errors" in counters and exact_int(counters["total_uncorrected_errors"]) is None:
                dev.reasons.append("Malformed SCSI uncorrected-error count")
                return
        for name in ("critical_warning", "media_errors", "num_err_log_entries", "percentage_used", "available_spare"):
            nv = obj.get("nvme_smart_health_information_log", {})
            if name in nv and exact_int(nv[name]) is None:
                dev.reasons.append("Malformed NVMe health counter: " + name)
                return
        if "scsi_grown_defect_list" in obj and exact_int(obj["scsi_grown_defect_list"]) is None:
            dev.reasons.append("Malformed grown-defect count")
            return
        dev.health = decode_health(obj)
        if dev.health.get("invalid"):
            dev.reasons.append("Health telemetry contains malformed or unavailable numeric fields")
        if not obj:
            dev.reasons.append("Identity/health passthrough unavailable")
        if thermal_only_health(dev.health):
            dev.admission_findings.append(AdmissionFinding("H-TEMPERATURE-CRITICAL", "temperature",
                THERMAL_WARNING_NOTICE, ACTIVE_OPERATIONS, False, False, "current NVMe health report"))
        elif obj.get("smart_status", {}).get("passed") is False or dev.health.get("critical_warning", 0):
            dev.reasons.append("Current health failure requires diagnosis before qualification")
        if "current attribute threshold failure" in issues:
            dev.reasons.append("Current SMART attribute threshold failure requires diagnosis before qualification")
        if dev.protocol == "ata":
            capabilities = obj.get("ata_smart_data", {}).get("capabilities", {})
            if isinstance(capabilities, dict):
                supported = capabilities.get("self_tests_supported")
                dev.selftest_supported = supported if isinstance(supported, bool) else None
        elif dev.protocol == "nvme":
            capabilities = obj.get("nvme_optional_admin_commands", {})
            supported = capabilities.get("self_test") if isinstance(capabilities, dict) else None
            if type(supported) is bool:
                dev.selftest_supported = supported
                dev.selftest_source = "SMART structured NVMe optional-admin self_test capability"
            else:
                self.nvme_selftest_support(dev, announce=verbose)
        elif dev.protocol == "scsi" and isinstance(obj.get("_disktest_scsi_sense"), dict):
            witness = obj["_disktest_scsi_sense"]
            dev.selftest_source = ("Empty SCSI self-test history; " if "scsi_self_test_0" not in obj else "Current SCSI state; ") + witness["summary"]
        dev.selftest_active = selftest_state(obj, dev.protocol)[0]
        if dev.protocol not in ("ata", "scsi", "nvme"):
            dev.reasons.append("Command set is not established as native ATA/SCSI/NVMe")
        if issues and any(x in issues for x in ("invalid invocation", "device open/identity failed", "a command failed")):
            dev.reasons.append("One or more health/identity commands failed; inspect before active qualification")
        record_diagnostic_admission(dev, obj, issues, self.last_smart_query)

    def revalidate(self, expected):
        with self.ui.inspection():
            return self._revalidate(expected)

    def _revalidate(self, expected):
        current = self.discover(expected.path, verbose=False)
        if current.identity() != expected.identity():
            raise IdentityConflict("Target identity, geometry, instance or controller changed; binding invalidated")
        for attribute in ("firmware", "protocol", "transport", "peripheral", "sg"):
            if getattr(current, attribute) != getattr(expected, attribute):
                raise IdentityConflict("Target %s changed; the approved procedure is no longer valid" % attribute)
        if (type(current.selftest_supported) is bool and type(expected.selftest_supported) is bool
                and current.selftest_supported != expected.selftest_supported):
            raise CheckError("Target selftest_supported changed between known capability observations; review the contradictory evidence before continuing")
        running, _record, _status = selftest_state(self.last_smart, current.protocol)
        if running is True:
            raise TargetStateStop("consumer-conflict", "An autonomous self-test is active; no overlapping workload or removal is authorized")
        if running is None and current.selftest_supported is not False:
            raise TargetStateStop("observer-unavailable", "Autonomous self-test activity cannot be established; no overlapping workload is authorized")
        busy = current.mounts + current.holders + [finding.message for finding in admission_findings(current)
            if finding.hard and set(ACTIVE_OPERATIONS) <= set(finding.operations)]
        busy += ["multipath alias " + x for x in current.aliases]
        for child in current.children:
            busy += child.mounts + child.holders
        if busy:
            raise TargetStateStop("consumer-conflict", "Target is not exclusively eligible: " + "; ".join(busy))
        paths = list(dict.fromkeys([current.path] + [c.path for c in current.children] +
                                  [path for path in (current.sg, current.controller) if path]))
        if not self.runner.available("fuser"):
            owner_pid = os.getpid()
            self.runner.local_io("Checking target process users through /proc",
                lambda: collect_target_state(current, owned_pids=(owner_pid,)), timeout=30.0)
        else:
            # A brief unrelated monitor open may disappear. Retry the same
            # nonmutating check twice; persistent owners are never overridden.
            for attempt in range(3):
                result = self.runner.run(["fuser"] + paths, timeout=15, display=False, announce=True)
                if result.returncode not in (0, 1) or result.interrupted or result.timed_out or result.truncated:
                    raise TargetStateStop("observer-unavailable", "Process-user check failed")
                if result.returncode == 1 and result.stderr.strip():
                    raise TargetStateStop("observer-unavailable", "Process-user check reported diagnostic errors")
                users = {int(x) for x in re.findall(r"\b\d+\b", result.stdout)}
                if result.returncode == 0 and not users:
                    raise TargetStateStop("observer-unavailable", "Process-user check found use without an auditable PID")
                foreign = users - {os.getpid()}
                if not foreign:
                    break
                if attempt == 2:
                    raise TargetStateStop("consumer-conflict", "Other processes hold target: " + ", ".join(str(x) for x in sorted(foreign)))
                self.ui.say("Target is briefly open by PID %s; waiting 0.25s before rechecking (%s/2)" %
                            (", ".join(str(x) for x in sorted(foreign)), attempt + 1), "RECOVERY")
                if not self.runner.simulated:
                    time.sleep(0.25)
        if not self.runner.simulated:
            # A momentary kernel exclusive claim catches uses such as detached mounts.
            # Do not retain it: native tools may need their own O_EXCL open.
            def exclusive_probe():
                exclusive = os.open(current.path, os.O_RDONLY | os.O_EXCL | os.O_NONBLOCK | getattr(os, "O_CLOEXEC", 0))
                try:
                    opened = os.fstat(exclusive)
                    actual = "%s:%s" % (os.major(opened.st_rdev), os.minor(opened.st_rdev))
                    if not stat.S_ISBLK(opened.st_mode) or actual != current.major_minor:
                        raise IdentityConflict("Exclusive-open target binding changed")
                    return {"major_minor": actual}
                finally:
                    os.close(exclusive)
            try:
                self.runner.local_io("Checking kernel exclusive use", exclusive_probe, timeout=30.0)
            except OSError as exc:
                raise TargetStateStop("observer-unavailable", "Kernel exclusive-use probe failed: %s" % exc)
        return current


def brand_flags(device, declared=""):
    text = " ".join((device.vendor, device.model, declared,
                     device.kernel_identity.get("vendor", ""), device.kernel_identity.get("model", ""))).upper()
    tokens = set(re.findall(r"[A-Z0-9]+", text))
    flags = set()
    if tokens & {"EMC", "DGC", "CLARIION", "SYMMETRIX"}:
        flags.add("emc")
    if "SUN" in tokens or re.search(r"SUN\d+(?:\.\d+)?[GMT]?", device.model.upper()):
        flags.add("sun")
    if tokens & {"HP", "HPE", "HEWLETT"} or any(model in text for model in KNOWN_HP_MODELS):
        flags.add("hpe")
    return flags


def selftest_skip_reason(device, config):
    if device.selftest_supported is False:
        return "explicitly unsupported by this device"
    if device.protocol == "nvme" and config.tool_snapshot is not None and not config.tool_snapshot.get("nvme", False):
        return "nvme-cli is unavailable; no internal test will be started"
    return ""


def reported_selftest_seconds(obj):
    """Planning estimates only; malformed/unknown values grant no completion."""
    found = {}
    try:
        minutes = obj.get("ata_smart_data", {}).get("self_test", {}).get("polling_minutes", {})
        for kind, key in (("short", "short"), ("long", "extended")):
            value = minutes.get(key)
            if type(value) is int and 0 < value <= 65535:
                found[kind] = value * 60
        value = obj.get("scsi_extended_self_test_seconds")
        if type(value) is int and 0 < value <= 2 ** 32 - 1:
            found["long"] = value
    except (AttributeError, TypeError):
        pass
    return found


def selftest_wait_seconds(device, config, kind):
    if config.selftest_timeout:
        return finite_number(config.selftest_timeout, False)
    estimate = device.selftest_estimates.get(kind)
    if type(estimate) is not int or estimate <= 0:
        return 14400.0
    if estimate > 604800:
        raise CheckError("Device self-test estimate exceeds the automatic 7-day wait limit. Review it and set --selftest-timeout SECONDS explicitly before testing.")
    return float(max(14400, min(604800, (estimate * 3 + 1) // 2 + 1800)))


def selftest_wait_description(device, config, kind):
    wait = selftest_wait_seconds(device, config, kind)
    estimate = device.selftest_estimates.get(kind)
    def duration(value):
        return "%.1f hours" % (value / 3600) if value >= 3600 else "%.1f minutes" % (value / 60) if value >= 60 else "%.0f seconds" % value
    text = "%s self-test wait: %s, at most %.0f seconds (%s)" % (kind, "auto" if not config.selftest_timeout else "operator-selected", wait, duration(wait))
    text += "; device estimate %.0f seconds (%s)" % (estimate, duration(estimate)) if estimate else "; no usable device estimate"
    if estimate and estimate > wait:
        text += ". WARNING: this selected wait is shorter than the device estimate; expiry leaves the result incomplete"
    return text + ". This is a maximum wait deadline, not an expected completion time."


def required_tools(device, config, profile):
    if profile == "inventory":
        return set()
    # The independent ioctl and /proc consumer backends are internal fallbacks.
    # Signature discovery is needed for mutations, not for an ordinary read.
    needed = {"lsblk", "smartctl"}
    policy = derive_policy(device, config)
    effective = config if policy.profile == profile else dataclasses.replace(config, profile=profile)
    policy = policy if effective is config else derive_policy(device, effective)
    for step in build_plan(device, effective, policy):
        needed.update(operation_tools(device, config, step.key))
    return needed


def snapshot_tool_availability(config, device, runner):
    names = {"smartctl", "blockdev", "fuser", "lsblk", "wipefs", "parted", "udevadm",
             "e2fsck", "sg_requests", "sg_start", "sg_sync", "hdparm", "blkdiscard"}
    names |= {argv[0] for argv in diagnostic_commands(device)}
    names |= {"nvme", "journalctl", "dmesg", "mke2fs", "partprobe", "mkfs.ext4", "dd", "fio"}
    config.tool_snapshot = {name: bool(runner.available(name)) for name in sorted(names)}
    choices = (("read", "dd", "fio"), ("mkfs", "mkfs.ext4", "mke2fs"),
               ("refresh", "partprobe", "blockdev"), ("kernel", "journalctl", "dmesg"))
    config.command_backends = {purpose: preferred if config.tool_snapshot.get(preferred) else
                               alternative if config.tool_snapshot.get(alternative) else preferred
                               for purpose, preferred, alternative in choices}
    if config.tool_snapshot.get("dd") and "dd_version" not in config.tool_features:
        if runner.simulated:
            config.tool_features["dd_version"] = "GNU coreutils (synthetic)"
        else:
            with runner.ui.inspection():
                version = runner.run(["dd", "--version"], timeout=15, display=False)
            config.tool_features["dd_version"] = (version.stdout.splitlines()[0] if
                version.returncode == 0 and not (version.interrupted or version.timed_out or version.truncated)
                and re.search(r"^dd \((?:GNU )?coreutils\) [0-9]", version.stdout) else "unverified")
    if config.tool_features.get("dd_version") == "unverified":
        config.tool_snapshot["dd"] = False
        config.command_backends["read"] = "fio"
    # Capability probes are read-only and cached for this invocation. Merely
    # finding an executable called fio does not identify Flexible I/O Tester.
    if config.tool_snapshot.get("fio") and "fio_version" not in config.tool_features:
        with runner.ui.inspection():
            version = runner.run(["fio", "--version"], timeout=15, display=False)
        if version.returncode == 0 and not (version.interrupted or version.timed_out or version.truncated) and re.fullmatch(r"fio-\d[^\n]*\n?", version.stdout):
            config.tool_features["fio_version"] = version.stdout.strip()
            if runner.simulated:
                config.tool_features["fio_engines"] = ["psync", "libaio"]
                config.tool_features["fio_status_interval"] = True
            else:
                with runner.ui.inspection():
                    engines = runner.run(["fio", "--enghelp"], timeout=15, display=False)
                    help_result = runner.run(["fio", "--help"], timeout=15, display=False)
                config.tool_features["fio_engines"] = [engine for engine in ("psync", "libaio", "io_uring")
                    if engines.returncode == 0 and not (engines.interrupted or engines.timed_out or engines.truncated)
                    and re.search(r"(?m)^\s*" + engine + r"\s*$", engines.stdout)]
                config.tool_features["fio_status_interval"] = bool(
                    help_result.returncode == 0 and not (help_result.interrupted or help_result.timed_out or help_result.truncated)
                    and "--status-interval" in help_result.stdout)
        else:
            config.tool_features["fio_version"] = "unverified"
            config.tool_features["fio_engines"] = []
    if config.tool_features.get("fio_version") == "unverified":
        config.tool_snapshot["fio"] = False
    if config.tool_snapshot.get("fio") and "fio_thread" not in config.tool_features:
        if runner.simulated:
            config.tool_features["fio_thread"] = True
        else:
            with runner.ui.inspection():
                thread_help = runner.run(["fio", "--cmdhelp=thread"], timeout=15, display=False)
            config.tool_features["fio_thread"] = bool(
                thread_help.returncode == 0 and not (thread_help.interrupted or thread_help.timed_out or thread_help.truncated)
                and re.search(r"(?m)^\s*thread:\s*Use threads instead of processes\s*$", thread_help.stdout)
                and re.search(r"(?m)^\s*type:.*boolean", thread_help.stdout))
    if config.tool_features.get("fio_thread") is False:
        config.tool_snapshot["fio"] = False
    if device.media == "ssd" and config.tool_snapshot.get("fio") and config.tool_features.get("fio_engines"):
        config.command_backends["read"] = "fio"
    if config.command_backends.get("read") == "fio" and not config.tool_snapshot.get("fio"):
        config.command_backends["read"] = "dd"


def backend_notes(config):
    """Choices are fixed before approval; failed writes never select another writer."""
    alternatives = {"read": ("dd", "fio", "Direct reads use fio with exact byte validation"),
                    "mkfs": ("mkfs.ext4", "mke2fs", "ext4 creation uses mke2fs -t ext4 with the same no-discard options"),
                    "refresh": ("partprobe", "blockdev", "Partition refresh uses blockdev --rereadpt followed by udev settle"),
                    "kernel": ("journalctl", "dmesg", "Kernel evidence uses dmesg for the requested run interval")}
    notes = [description + "; " + preferred + " is unavailable."
            for purpose, (preferred, alternative, description) in alternatives.items()
            if config.command_backends.get(purpose) == alternative and
            not (purpose == "read" and (config.tool_snapshot or {}).get("dd"))]
    if config.command_backends.get("read") == "fio":
        notes.append("Full reads use the verified Flexible I/O Tester; engine/depth are printed in the exact command. A compiled async engine can still be unavailable on this kernel.")
    if config.tool_features.get("fio_version") == "unverified":
        notes.append("The executable named fio did not establish the Flexible I/O Tester version contract. Dependent tests remain unavailable; this is not a drive failure.")
    elif config.tool_features.get("fio_thread") is False:
        notes.append("fio did not establish explicit thread-job support. Dependent work remains unavailable because its process-control contract is unverified; this is not a drive failure.")
    if config.tool_features.get("dd_version") == "unverified":
        notes.append("The dd executable did not establish the GNU coreutils contract for exact byte counts, direct I/O and progress. Only verified alternative read operations remain available.")
    return notes


def temperature_limit(device, config):
    """Workshop stop policy, not a claim about a manufacturer's operating rating."""
    if config.max_temperature == 0:
        return None, "off — observation only; no temperature-triggered pause or stop"
    if config.max_temperature is not None:
        return config.max_temperature, "operator setting"
    current = device.health.get("temperature")
    if type(current) not in (int, float) or not math.isfinite(current):
        return None, "automatic guard unavailable: no baseline temperature reading"
    limit = 55.0 if device.media == "hdd" else 70.0 if device.media == "ssd" else None
    trip = device.health.get("temperature_trip")
    if type(trip) in (int, float) and math.isfinite(trip) and 0 < trip < 255:
        if limit is None or trip < limit:
            return float(trip), "reported device trip threshold"
    return limit, "automatic %s workshop policy" % device.media.upper()


def temperature_guard(device, config, current_health):
    limit, _source = temperature_limit(device, config)
    if limit is None:
        return
    trip = current_health.get("temperature_trip")
    if config.max_temperature is None and type(trip) in (int, float) and math.isfinite(trip) and 0 < trip < limit:
        limit = trip  # A newly reported lower threshold may tighten, never relax, the reviewed limit.
    value = current_health.get("temperature")
    if type(value) not in (int, float) or not math.isfinite(value):
        raise TargetStateStop("observer-unavailable", "Temperature guard was active but current temperature is unavailable")
    if value >= limit:
        raise TargetStateStop("thermal-stop", "Temperature %.1fC reached the %.1fC stop threshold" % (value, limit),
                              {"temperature_celsius": value, "limit_celsius": limit})


def temperature_setting(config):
    """One explicit representation for the editor, plan and conclusion."""
    if config.max_temperature is None:
        return "auto"
    if config.max_temperature == 0:
        return "off"
    return "%g" % config.max_temperature


def optional_diagnostic_unsupported(result):
    """Recognize an unavailable extra report, never a generic command or I/O failure."""
    if result.returncode <= 0 or compatibility_rejection(result, result.argv, ("capability", "command")):
        return False
    if not result.argv or Path(result.argv[0]).name not in ("sg_logs", "sg_inq", "sg_readcap", "nvme", "hdparm"):
        return False
    text = result.stdout + "\n" + result.stderr
    if re.search(r"checksum|input/output|\bI/O\b|medium error|hardware error|timed? out|timeout|permission denied|not permitted|device busy|disconnect|reset|aborted|not ready|unit attention|short (?:transfer|read)|malformed|corrupt|unexpected|missing sense", text, re.I):
        return False
    supported_error = r"(?:invalid|unsupported) (?:command operation code|operation code|opcode)|(?:unsupported|not supported) (?:log |page|field|command)|(?:command|log page|log|page|feature) (?:is )?not supported|unrecognized (?:option|argument)|unknown option|invalid option"
    if not re.search(supported_error, text, re.I):
        return False
    for line in text.splitlines():
        if re.search(r"\b(?:error|warning|failed|failure|sense key)\b", line, re.I):
            if not re.search(supported_error, line, re.I) and not re.fullmatch(r"\s*Sense key:\s*Illegal Request\s*", line, re.I):
                # A numeric counter heading is data, not another diagnostic.
                if not re.fullmatch(r"\s*[A-Za-z -]*(?:error|failure)(?: count| counter|s)\s*[:=]\s*0\s*", line, re.I):
                    return False
    return True


def constrain_to_available_tools(policy, device, config):
    """Missing tools remove dependent effects; original obligations survive."""
    if policy.profile == "inventory" or config.tool_snapshot is None:
        return
    safety_tools = {"lsblk", "smartctl"}
    missing = sorted(name for name in safety_tools
                     if not config.tool_snapshot.get(name, False))
    if missing:
        for key in ACTIVE_OPERATIONS:
            policy.blocked[key] = "Required current identity/health tools unavailable: " + ", ".join(missing)
    if not config.tool_snapshot.get("wipefs", False):
        for key in MUTATING_OPERATIONS:
            policy.blocked[key] = "Current signatures cannot be audited without wipefs; preserve existing layout and continue available reads"


SECURITY_FIELDS = ("state", "supported", "enabled", "locked", "frozen", "pw_level_max", "pw_attempts_exceeded", "master_password_id")


def security_observation(obj):
    """Observe ATA access control without inferring TCG encryption/key state.

    smartctl's ata_security.state is IDENTIFY word 128: bits 0..3 report
    supported/enabled/locked/frozen. Missing data stays unknown. SED model names
    and encryption capability do not prove a locked drive or a configured key.
    No unlock, password, revert or Security Send command is issued here.
    """
    out = {"reported": False, "protocol": "unreported", "issues": [],
           "source": "SMART ATA security; TCG/encryption keys are not inspected"}
    out.update((key, None) for key in SECURITY_FIELDS)
    if not isinstance(obj, dict):
        out["issues"].append("security source is malformed")
        return out
    if "ata_security" not in obj:
        return out
    out["reported"], out["protocol"] = True, "ata"
    value = obj["ata_security"]
    if not isinstance(value, dict):
        out["issues"].append("ATA security report is not an object")
        return out
    state = value.get("state")
    valid_state = type(state) is int and 0 <= state <= 65535
    if "state" in value and not valid_state:
        out["issues"].append("ATA security state is not an exact 16-bit value")
    if valid_state:
        out["state"] = state
        out["pw_level_max"] = bool(state & 0x0100)
        out["pw_attempts_exceeded"] = bool(state & 0x0010)
        for index, key in enumerate(("supported", "enabled", "locked", "frozen")):
            out[key] = bool(state & (1 << index))
    for key in SECURITY_FIELDS:
        if key not in value:
            continue
        observed = value[key]
        valid = type(observed) is int and 0 <= observed <= 65535 if key in ("state", "master_password_id") else type(observed) is bool
        if not valid:
            out["issues"].append("malformed ATA security field: " + key)
        elif out[key] is not None and out[key] != observed:
            out["issues"].append("contradictory ATA security field: " + key)
        else:
            out[key] = observed
    if out["supported"] is False and any(out[key] is True for key in ("enabled", "locked", "frozen")):
        out["issues"].append("unsupported ATA security contradicts enabled/locked/frozen state")
    if out["locked"] is True and out["enabled"] is False:
        out["issues"].append("locked ATA security contradicts disabled state")
    return out


def security_fingerprint(observation):
    """Known configuration facts only, no native strings or invented defaults."""
    if not isinstance(observation, dict) or observation.get("issues"):
        return ()
    return tuple((key, observation[key]) for key in SECURITY_FIELDS if observation.get(key) is not None)


def compare_security(expected, obj):
    """Every known security fact must remain present and equal on revalidation."""
    current = security_observation(obj)
    if current["issues"] and security_fingerprint(expected):
        raise CheckError("Security configuration unresolved: " + "; ".join(current["issues"]))
    for key, value in security_fingerprint(expected):
        if current.get(key) != value:
            raise CheckError("Fresh SMART query changed or omitted known security configuration: " + key)
    return current


def security_lines(observation):
    if not isinstance(observation, dict) or not observation.get("reported"):
        return ["Security/encryption configuration: unreported; no unlock, key change or erase is performed"]
    labels = []
    for key in ("supported", "enabled", "locked", "frozen"):
        value = observation.get(key)
        labels.append("%s=%s" % (key, "yes" if value is True else "no" if value is False else "unknown"))
    lines = ["ATA security: " + "; ".join(labels),
             "ATA access-control state does not establish TCG encryption/key state; all security configuration is preserved"]
    lines.extend("Security configuration unresolved: " + issue for issue in observation.get("issues", []))
    return lines


def protection_observation(obj, kernel=None):
    """Keep data-sector geometry separate from optional protection metadata.

    `kernel` contains values read from this already-bound disk's integrity/
    directory. Missing files mean unreported, not disabled or verified.
    This helper neither changes settings nor establishes end-to-end coverage.
    """
    out = {"type": None, "bytes_per_logical_block": None, "kernel": {}, "issues": []}
    if not isinstance(obj, dict):
        out["issues"].append("Protection telemetry is not an object")
        return out
    for source, target, low, high in (
            ("scsi_protection_type", "type", 0, 3),
            ("scsi_protection_interval_bytes_per_lb", "bytes_per_logical_block", 0, 2 ** 32 - 1)):
        if source in obj:
            value = obj[source]
            if type(value) is int and low <= value <= high:
                out[target] = value
            else:
                out["issues"].append("Malformed protection telemetry: " + source)
    kind, length = out["type"], out["bytes_per_logical_block"]
    if (kind == 0 and length not in (None, 0)) or (kind in (1, 2, 3) and length == 0):
        out["issues"].append("Protection type and metadata length disagree")
    if kernel is None:
        return out
    if not isinstance(kernel, dict):
        out["issues"].append("Kernel integrity observations are malformed")
        return out
    for key in ("format", "device_is_integrity_capable", "protection_interval_bytes",
                "tag_size", "read_verify", "write_generate"):
        if key not in kernel:
            continue
        value = kernel[key]
        valid = isinstance(value, str) and len(value) <= 128
        text = value.strip() if valid else ""
        if key == "format":
            valid = valid and bool(text) and all(32 <= ord(c) <= 126 for c in text)
            parsed = text
        else:
            valid = valid and bool(text) and text.isascii() and text.isdecimal()
            parsed = int(text) if valid else None
            ceiling = 1 if key in ("read_verify", "write_generate", "device_is_integrity_capable") else 2 ** 32 - 1
            valid = valid and parsed <= ceiling
        if valid:
            out["kernel"][key] = parsed
        else:
            out["issues"].append("Malformed kernel integrity field: " + key)
    return out


def protection_lines(observation):
    """Concise reported facts; deliberately no invented verified PI status."""
    kind = observation.get("type")
    length = observation.get("bytes_per_logical_block")
    kernel = observation.get("kernel", {})
    lines = []
    if kind is not None or length is not None:
        lines.append("Device protection: type %s; %s metadata bytes per logical block" %
                     (kind if kind is not None else "unreported", length if length is not None else "unreported"))
    if kernel:
        fields = ["%s=%s" % (key, value) for key, value in kernel.items()]
        lines.append("Kernel integrity: " + "; ".join(fields))
    if kind in (1, 2, 3) or (kernel.get("format") not in (None, "none")):
        lines.append("Protection metadata is separate from logical data bytes; end-to-end PI verification is not established by this workload")
    lines.extend(observation.get("issues", []))
    return lines


def conventional_block_length(value):
    """The byte-addressed backends require a power-of-two data block.

    This is a backend arithmetic condition, not a drive-model allowlist or proof
    that the kernel exposes that format. Protection bytes are separate facts.
    """
    return type(value) is int and 512 <= value <= 1024 * 1024 and value & (value - 1) == 0


def block_geometry_reason(device):
    if not conventional_block_length(device.logical):
        return "Logical data length %s B is not supported by these ordinary Linux I/O backends; collect native capacity/protection evidence without converting format" % device.logical
    if type(device.size) is not int or device.size <= 0 or device.size > 2 ** 63 - 1 or device.size % device.logical:
        return "Missing, invalid or contradictory capacity/alignment"
    observed = device.block_geometry
    if observed and (observed.get("logical") != device.logical or observed.get("size") != device.size):
        return "Native capacity/format is not exposed consistently by the Linux block endpoint"
    if device.logical > os.sysconf("SC_PAGE_SIZE") and observed.get("ioctl_verified") is not True:
        return "This logical block exceeds the host page size and has no independently verified Linux block geometry; collect native diagnostics for a specialist route"
    return ""


ACTIVE_OPERATIONS = ("short", "prepare", "front", "filesystem", "teardown", "zero",
                     "compare", "tail", "read", "long", "discard", "remove")
MUTATING_OPERATIONS = ("prepare", "front", "filesystem", "teardown", "zero", "tail", "discard", "remove")
HOST_TEST_OPERATIONS = ("prepare", "front", "filesystem", "teardown", "zero", "compare", "tail", "read")
DIAGNOSTIC_EXCEPTION = "H-DIAGNOSTIC-EVIDENCE"


def independent_diagnostic_target(device):
    """An observed Linux identity/instance and geometry, independent of health."""
    identity = device.kernel_identity
    serial = identity.get("serial") if isinstance(identity, dict) else None
    wwn = normalized_wwn(identity.get("wwn")) if isinstance(identity, dict) else ""
    anchor = bool(serial and serial == device.serial or wwn and wwn == normalized_wwn(device.wwn))
    geometry = device.block_geometry
    return bool(anchor and device.unique_id() and device.diskseq and device.major_minor
                and device.peripheral == "disk" and device.protocol in ("ata", "scsi", "nvme")
                and not block_geometry_reason(device) and isinstance(geometry, dict)
                and geometry.get("size") == device.size and geometry.get("logical") == device.logical)


def diagnostic_attempt(device, obj, result):
    """Keep stable safety facts from every query, including failed alternatives.

    A generic fallback error must never hide access, media, identity or decoding
    failures. Temperatures and ordinary changing counters are deliberately not
    part of this cause record; their existing live health-delta gate remains.
    """
    binding_error = "No complete decoded SMART response"
    protocol = device.protocol
    health, running = {}, None
    if isinstance(obj, dict):
        protocol = obj.get("device", {}).get("protocol", "") if isinstance(obj.get("device"), dict) else ""
        target = dataclasses.replace(device, protocol=str(protocol).lower()) if device.protocol in ("", "unknown") else device
        try:
            if target.protocol not in ("ata", "scsi", "nvme"):
                raise CheckError("Fresh SMART response has an unknown command-set protocol")
            validate_smart_binding(target, obj)
            binding_error = ""
        except CheckError as exc:
            binding_error = str(exc)
        health = decode_health(obj)
        running = selftest_state(obj, target.protocol)[0]
    native = extract_smart_native(obj) if isinstance(obj, dict) else None
    lines = (native if native is not None else result.stdout).splitlines()
    # A reported numeric counter is an observation, not a newly emitted fault.
    lines = [line for line in lines if not re.fullmatch(r"\s*Non-medium error count\s*:\s*[0-9]+\s*", line, re.I)]
    classified = dataclasses.replace(result, stdout="\n".join(lines))
    diagnostics = smart_diagnostic_lines(obj, result) + result.stderr.splitlines()
    faults = r"checksum|input/output|\bI/O\b|medium error|hardware error|timed? out|timeout|permission denied|not permitted|access denied|device busy|disconnect|connection reset|bus reset|not ready|unit attention|short (?:transfer|read)|malformed|corrupt|mismatch|identity.*(?:changed|disagree)|security.*(?:locked|failed|unresolved)"
    diagnostics += [line for line in lines if re.search(faults, line, re.I)]
    # Initial discovery may autodetect the same command set that later queries
    # select explicitly. Preserve request semantics without expiring authority
    # solely because smartctl's equivalent '-d scsi' route became explicit.
    request = list(result.argv)
    selected_type = str(protocol).lower()
    native_type = obj.get("device", {}).get("type") if isinstance(obj, dict) and isinstance(obj.get("device"), dict) else None
    if selected_type == "ata" and native_type in ("ata", "sat", "sat,12", "sat,16"):
        selected_type = native_type
    if "-d" in request:
        index = request.index("-d")
        selected_type = request[index + 1]
        del request[index:index + 2]
    binding_keys = ("device", "serial_number", "wwn", "logical_unit_id", "model_name", "product", "vendor",
                    "firmware_version", "revision", "user_capacity", "logical_block_size", "physical_block_size",
                    "scsi_protection_type", "scsi_protection_interval_bytes_per_lb", "ata_security")
    binding = {key: copy.deepcopy(obj[key]) for key in binding_keys if isinstance(obj, dict) and key in obj}
    if isinstance(binding.get("device"), dict):
        binding["device"] = {"protocol": binding["device"].get("protocol")}
    return {"request": request, "selected_type": selected_type, "status": result.returncode,
            "complete": not (result.truncated or result.interrupted or result.timed_out),
            "diagnostics": list(dict.fromkeys(line.strip() for line in diagnostics if line.strip())),
            "failure_kind": command_failure_kind(classified), "binding_error": binding_error, "binding": binding,
            "health": copy.deepcopy(health),
            "invalid_health_fields": list(health.get("invalid", ())),
            "health_failures": absolute_health(health)[0], "active_test": running is True}


def diagnostic_health_conflicts(attempts):
    """Compare overlapping observations without inventing absent core metrics.

    Extended/core/trace queries may legitimately expose different fields. Each
    route retains its own baseline for later continuity checks; at discovery,
    only facts both actually reported are compared. Use the ordinary health
    rules, so temperature and normal endurance movement do not become faults.
    """
    snapshots = [item.get("health") for item in attempts if isinstance(item, dict)]
    if any(not isinstance(health, dict) for health in snapshots):
        return ["Diagnostic attempt lacks its decoded health observation"]
    findings = []
    for index, before in enumerate(snapshots):
        for after in snapshots[index + 1:]:
            common = {key for key in set(before) & set(after)
                      if before[key] is not None and after[key] is not None}
            left = {key: copy.deepcopy(before[key]) for key in common}
            right = {key: copy.deepcopy(after[key]) for key in common}
            common_attributes = set(before.get("attributes", {})) & set(after.get("attributes", {}))
            for target, source in ((left, before), (right, after)):
                target["attributes"] = {key: source["attributes"][key] for key in common_attributes}
                target["attribute_details"] = {key: copy.deepcopy(source.get("attribute_details", {}).get(key, {}))
                                               for key in common_attributes}
            failures, warnings = compare_health(left, right)
            existing = set(compare_health(left, left)[1])
            findings += failures + [message for message in warnings if message not in existing]
    return list(dict.fromkeys(findings))


def diagnostic_health_key(attempt):
    return (tuple(attempt.get("request", ())), attempt.get("selected_type", ""))


def diagnostic_health_continuity(before, after):
    """Apply existing health rules to the original attested query routes."""
    if not isinstance(before, list) or not before or not isinstance(after, list) or not after:
        return ["Diagnostic health observations are missing"]
    snapshots = []
    for attempts in (before, after):
        if any(not isinstance(item, dict) or not isinstance(item.get("health"), dict)
               or not isinstance(item.get("request"), list)
               or any(not isinstance(part, str) for part in item["request"])
               or not isinstance(item.get("selected_type"), str) for item in attempts):
            return ["Diagnostic health observations are malformed"]
        routes = {diagnostic_health_key(item): item["health"] for item in attempts}
        if len(routes) != len(attempts):
            return ["Diagnostic health query routes are duplicated"]
        snapshots.append(routes)
    original, current = snapshots
    if set(original) != set(current):
        return ["Diagnostic health query routes changed or disappeared"]
    findings = []
    for route, baseline in original.items():
        failures, warnings = compare_health(baseline, current[route])
        existing = set(compare_health(baseline, baseline)[1])
        findings += failures + [message for message in warnings if message not in existing]
    return list(dict.fromkeys(findings))


def diagnostic_gap_evidence(device, obj, issues, query):
    """Describe an unchanged evidence gap without claiming the missing fact.

    A scoped operator attestation can authorize host work when the independently
    observed execution conditions remain valid. Known access, integrity, media,
    path, security and activity faults never become a diagnostic waiver.
    """
    if not independent_diagnostic_target(device) or not isinstance(obj, dict) or not isinstance(query, dict):
        return {}
    if (query.get("complete") is not True or type(query.get("status")) is not int or
            query["status"] not in (0, 4)):
        return {}
    try:
        validate_smart_binding(device, obj)
    except CheckError:
        return {}
    running, _record, _summary = selftest_state(obj, device.protocol)
    if running is True or (running is None and device.selftest_supported is not False):
        return {}
    health = decode_health(obj)
    if (absolute_health(health)[0] or health.get("invalid") or
            device.security.get("issues") or device.security.get("locked") is True):
        return {}
    diagnostics = query.get("diagnostics", [])
    if (not isinstance(issues, (list, tuple)) or not isinstance(diagnostics, list) or
            any(not isinstance(text, str) for text in list(issues) + diagnostics)):
        return {}
    attempts = query.get("attempts")
    if not isinstance(attempts, list) or not 1 <= len(attempts) <= 3:
        return {}
    if diagnostic_health_conflicts(attempts):
        return {}
    bound_attempts = []
    for attempt in attempts:
        if (not isinstance(attempt, dict) or attempt.get("complete") is not True or
                type(attempt.get("status")) is not int or attempt["status"] not in (0, 4) or
                attempt.get("failure_kind") not in ("command", "capability") or
                attempt.get("invalid_health_fields") != [] or
                attempt.get("health_failures") != [] or attempt.get("active_test") is not False or
                not isinstance(attempt.get("diagnostics"), list) or
                any(not isinstance(line, str) for line in attempt["diagnostics"])):
            return {}
        # Initial Linux identity fields may be empty or a valid ATA inquiry
        # prefix. Revalidate every retained observation against the reconciled
        # final target, so no alternative can exploit those initially missing
        # fields or substitute a different native protocol/model/geometry.
        try:
            validate_smart_binding(device, attempt.get("binding"))
        except CheckError:
            return {}
        bound = copy.deepcopy(attempt)
        bound["binding_error"] = ""
        # Health is live evidence, not the exception's diagnostic cause. Its
        # complete snapshot is retained on the query and checked against this
        # same route's baseline at every execution boundary below.
        bound.pop("health", None)
        bound_attempts.append(bound)
        diagnostics = diagnostics + attempt["diagnostics"]
    diagnostics = list(dict.fromkeys(diagnostics))
    relevant = sorted(set(issues) - {"historical threshold failure", "historical error records", "self-test failure records"})
    unsafe = r"checksum|input/output|\bI/O\b|medium error|hardware error|timed? out|timeout|permission denied|not permitted|access denied|device busy|disconnect|reset|not ready|unit attention|short (?:transfer|read)|malformed|corrupt|mismatch|identity.*(?:changed|disagree)|locked|security|SCSI idle state unresolved"
    if any(re.search(unsafe, text, re.I) for text in relevant + diagnostics):
        return {}
    missing_health = health.get("passed") is None and "critical_warning" not in health
    if not (relevant or missing_health):
        return {}
    # An unexplained failed command needs explicit permission for a host read.
    command_gap = bool(relevant)
    evidence = {"issues": relevant, "diagnostics": diagnostics, "query_status": query.get("status"),
                "attempts": bound_attempts, "missing_overall_health": missing_health,
                "command_gap": command_gap,
                "idle": running is False, "selftests_explicitly_unsupported": device.selftest_supported is False}
    evidence["fingerprint"] = hashlib.sha256(json.dumps(evidence, sort_keys=True,
        separators=(",", ":"), ensure_ascii=True).encode("utf-8")).hexdigest()
    return evidence


def record_diagnostic_admission(device, obj, issues, query):
    """Replace only equivalent health restrictions with one explicit contract."""
    device.diagnostic_health = copy.deepcopy(query.get("attempts", [])) if isinstance(query, dict) else []
    conflicts = diagnostic_health_conflicts(device.diagnostic_health)
    if conflicts:
        device.reasons.append("Diagnostic queries report contradictory health observations: " + "; ".join(conflicts))
    device.diagnostic_gap = diagnostic_gap_evidence(device, obj, issues, query)
    if not device.diagnostic_gap:
        return
    equivalents = {"One or more health/identity commands failed; inspect before active qualification",
                  "Identity/health command reported a native warning; inspect the diagnostic before testing"}
    device.reasons = [reason for reason in device.reasons if reason not in equivalents and
        not (_scoped_legacy_reason(reason) and _scoped_legacy_reason(reason).code == "H-HEALTH-EVIDENCE")]
    device.admission_findings = [item for item in device.admission_findings
        if item.code not in ("H-HEALTH-EVIDENCE", DIAGNOSTIC_EXCEPTION)]
    operations = ACTIVE_OPERATIONS if device.diagnostic_gap["command_gap"] else MUTATING_OPERATIONS + ("short", "long")
    causes = device.diagnostic_gap["issues"] + device.diagnostic_gap["diagnostics"]
    if device.diagnostic_gap["missing_overall_health"]:
        causes.append("current overall health is unavailable")
    message = "Required diagnostic evidence is incomplete: " + "; ".join(dict.fromkeys(causes))
    device.admission_findings.append(AdmissionFinding(DIAGNOSTIC_EXCEPTION, "required-evidence", message,
        tuple(operations), False, True, "independently bound target and current activity; health remains unverified"))


def exception_operations(finding):
    return tuple(key for key in finding.operations if key in HOST_TEST_OPERATIONS) if finding.code == DIAGNOSTIC_EXCEPTION else finding.operations


def exception_risk(finding):
    if finding.code == DIAGNOSTIC_EXCEPTION:
        return ("Required health evidence remains unavailable. The listed host tests may erase existing data and cannot establish a full PASS. "
                "Firmware self-tests, discard and removal are not authorized by this exception. Current target, ownership and activity checks remain mandatory.")
    return ("Existing contents or member metadata may be destroyed only by the listed operations. Live consumers must still be absent; "
            "disk format, PI and security configuration remain protected.")


def _scoped_legacy_reason(reason):
    """Migrate exact legacy evidence classes; unknown hazards remain restrictive.

    This is a compatibility boundary for discovery, not severity inference from
    arbitrary words such as 'error'. New observations use AdmissionFinding.
    """
    if reason == "Rotational-media indication is unavailable or malformed":
        return AdmissionFinding("N-MEDIA", "classification", reason, (), False)
    if reason == "Malformed or unresolved rotational speed":
        return AdmissionFinding("H-MEDIA", "classification", reason, MUTATING_OPERATIONS, False)
    if reason.startswith(("NVMe self-test capability is unknown", "NVMe self-test capability could not be established")):
        return AdmissionFinding("H-SELFTEST-CAPABILITY", "capability", reason, ("short", "long"), False)
    if reason.startswith(("Current health assessment is unavailable or malformed",
                          "Required SMART evidence unresolved:", "Malformed grown-defect count",
                          "Health telemetry contains malformed or unavailable numeric fields",
                          "Malformed ATA health", "Malformed SCSI error counters:",
                          "Malformed SCSI uncorrected-error count", "Malformed NVMe health counter:",
                          "ATA health attribute lacks an exact numeric value")):
        return AdmissionFinding("H-HEALTH-EVIDENCE", "required-evidence", reason,
                                MUTATING_OPERATIONS + ("short", "long"), False)
    if reason.startswith(("Current health failure requires diagnosis", "Current SMART attribute threshold failure")):
        return AdmissionFinding("H-DEVICE-HEALTH", "device-health", reason,
                                MUTATING_OPERATIONS + ("short", "long"), False)
    if reason.startswith("SCSI idle state unresolved:"):
        return AdmissionFinding("H-IDLE", "current-activity", reason, ACTIVE_OPERATIONS, True)
    if reason.startswith("Security configuration unresolved:"):
        return AdmissionFinding("H-SECURITY-EVIDENCE", "security", reason, MUTATING_OPERATIONS, False)
    if reason.startswith("Security configuration locked:"):
        return AdmissionFinding("H-SECURITY-LOCKED", "security", reason, ACTIVE_OPERATIONS, True)
    return None


def scope_admission_findings(device):
    """Retain legacy hard hazards, while making known evidence scope explicit."""
    hard = []
    seen = {(f.code, f.message) for f in device.admission_findings}
    for reason in device.reasons:
        item = _scoped_legacy_reason(reason)
        if item is None:
            hard.append(reason)
        elif (item.code, item.message) not in seen:
            device.admission_findings.append(item)
            seen.add((item.code, item.message))
    device.reasons = list(dict.fromkeys(hard))
    return device


def admission_findings(device):
    """Pure view also supports fixtures and already constructed Device records."""
    values = list(device.admission_findings)
    for reason in device.reasons:
        values.append(_scoped_legacy_reason(reason) or AdmissionFinding(
            "H-SAFETY-" + hashlib.sha256(reason.encode("utf-8")).hexdigest()[:10],
            "safety", reason, ACTIVE_OPERATIONS, True))
    if device.mounts or device.holders or any(c.mounts or c.holders for c in device.children):
        values.append(AdmissionFinding("H-ACTIVE-USE", "ownership", "Mounted or held target/child storage", ACTIVE_OPERATIONS))
    if device.aliases:
        values.append(AdmissionFinding("H-MULTIPATH", "ownership", "Multiple access paths require external ownership coordination", ACTIVE_OPERATIONS))
    if device.storage_signatures:
        kinds = {record.get("type", "").lower() for record in device.storage_signatures}
        encrypted = bool(kinds & {"crypto_luks", "bitlocker", "bitlocker_volume", "luks"})
        if encrypted:
            values.append(AdmissionFinding("H-ENCRYPTED-LAYOUT", "preservation",
                "Existing encryption-container metadata is preserved; only nonmutating reads and diagnostics are permitted",
                MUTATING_OPERATIONS, True, False, "current signature probe"))
        member = {"btrfs", "zfs_member", "lvm1_member", "lvm2_member", "bcache", "bcachefs",
                  "ceph_bluestore", "drbd", "vdo", "vmfs", "vmfs_volume_member", "mpath_member"}
        if not encrypted and any(kind in member or kind.endswith("_raid_member") for kind in kinds):
            values.append(AdmissionFinding("H-INACTIVE-LAYOUT", "existing-layout",
                "Existing storage-member metadata may belong to retained data or an offline array; preserve it unless its destruction is explicitly authorized",
                MUTATING_OPERATIONS, False, True, "current signature probe; current-use gates remain mandatory"))
    unique = {}
    for item in values:
        unique[(item.code, item.message)] = item
    return list(unique.values())


def _exception_binding(device, config):
    """Session exception binds immutable target and material plan inputs."""
    material = {"version": VERSION, "identity": device.identity(), "policy": config.policy_digest,
                "policy_data": config.policy_data,
                "parameters": {name: getattr(config, name) for name in (
                    "profile", "brand", "platform", "target_system", "part_number", "full_write_required",
                    "sample_bytes", "scratch_bytes", "self_test", "timeout", "selftest_timeout",
                    "poll_seconds", "max_temperature", "recovery", "retries", "read_engine", "read_depth",
                    "discard", "remove", "full_read_required", "full_compare", "watch_seconds",
                    "stall_seconds", "cooldown_seconds")},
                "step_overrides": config.step_overrides, "step_parameters": config.step_parameters,
                "backends": config.command_backends, "features": config.tool_features,
                "diagnostic_gap": device.diagnostic_gap}
    return hashlib.sha256(json.dumps(material, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")).hexdigest()


def exception_candidates(device, config):
    """Offer only code-owned layout or independently bounded diagnostic waivers.

    Safe limited tests already proceed without a waiver. Missing evidence cannot
    be waived into PASS. Foreign ownership, OEM restrictions and configuration
    preservation have no generic override.
    """
    findings = admission_findings(device)
    if (not device.unique_id() or not device.diskseq or block_geometry_reason(device)
            or any(f.hard and set(ACTIVE_OPERATIONS) <= set(f.operations) for f in findings)
            or brand_flags(device, config.brand) & {"emc", "sun"}):
        return []
    return [item for item in findings if item.code in ("H-INACTIVE-LAYOUT", DIAGNOSTIC_EXCEPTION)
            and item.waivable and not item.hard and
            (item.code != DIAGNOSTIC_EXCEPTION or bool(device.diagnostic_gap) and
             independent_diagnostic_target(device) and device.selftest_active is not True and
             (device.selftest_active is False or device.selftest_supported is False) and
             not absolute_health(device.health)[0])]


def validate_exception(device, config, finding, now=None):
    """An attestation grants only its listed effect, never missing evidence."""
    if finding.hard or not finding.waivable or finding.code not in ("H-INACTIVE-LAYOUT", DIAGNOSTIC_EXCEPTION):
        return False
    now = time.time() if now is None else now
    if type(now) not in (int, float) or not math.isfinite(now):
        return False
    expected = _exception_binding(device, config)
    activation = config._exception_activation
    active = bool(isinstance(activation, dict) and activation.get("pid") == os.getpid()
        and activation.get("uid") == os.getuid() and activation.get("binding") == expected
        and activation.get("plan_digest") == config.approved_plan_digest
        and bool(config.approved_plan_digest)
        and activation.get("records_digest") == hashlib.sha256(json.dumps(
            config.exceptions, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")).hexdigest()
        and finding.code in activation.get("codes", ()))
    for record in config.exceptions:
        if not isinstance(record, dict):
            continue
        if (record.get("code") == finding.code and record.get("binding") == expected
                and record.get("target") == (device.serial or device.wwn)
                and record.get("operations") == list(exception_operations(finding))
                and record.get("acceptance_waived") is False
                and type(record.get("created")) in (int, float) and type(record.get("expires")) in (int, float)
                and math.isfinite(record["created"]) and math.isfinite(record["expires"])
                and record["created"] < record["expires"] <= record["created"] + 4 * 3600
                and (active or record["created"] <= now < record["expires"])
                and record.get("risk_acknowledged") is True
                and (finding.code != DIAGNOSTIC_EXCEPTION or not diagnostic_health_continuity(
                    record.get("diagnostic_health"), device.diagnostic_health))
                and ((record.get("confirmation_method", "typed") == "typed"
                      and record.get("confirmation") == (device.serial or device.wwn) + " " + str(record.get("reference", "")))
                     or (record.get("confirmation_method") == "yes-no"
                         and record.get("confirmation") == "yes"))):
            return True
    return False


def grant_exception(device, config, code, reference="", reason="", confirmed_risk=False, confirmation="", now=None,
                    confirmation_method="typed"):
    """Issue target-bound scope after a deliberate choice or explicit CLI attestation."""
    candidates = {item.code: item for item in exception_candidates(device, config)}
    if code not in candidates:
        raise CheckError("No eligible exception for %s; hard safety, ownership, encryption and OEM restrictions cannot be bypassed" % code)
    if confirmation_method not in ("typed", "yes-no"):
        raise CheckError("Unknown exception confirmation method")
    if confirmation_method == "yes-no":
        if confirmation != "yes":
            raise CheckError("The displayed scoped changes require an explicit yes; Enter/default is no")
        # This records the actual interaction, never a fabricated typed target
        # or company authority reference. Target and evidence bind separately.
        reference, reason = "current interactive session", safe_text(candidates[code].message)[:240]
    for label, value in (("reference", reference), ("reason", reason)):
        if not isinstance(value, str) or not value.strip() or len(value) > 240 or any(not c.isprintable() for c in value):
            raise CheckError("Exception %s must be a nonempty printable value of at most 240 characters" % label)
    reference, reason = reference.strip(), reason.strip()
    if confirmed_risk is not True:
        raise CheckError("The specific exception risk must be explicitly acknowledged; Enter/default is no")
    expected = (device.serial or device.wwn) + " " + reference
    if confirmation_method == "typed" and (not isinstance(confirmation, str) or confirmation != expected):
        raise CheckError("CLI confirmation must exactly match the verified target serial/WWN followed by the authority reference")
    now = time.time() if now is None else now
    if type(now) not in (int, float) or not math.isfinite(now) or now < 0:
        raise CheckError("Cannot establish exception lifetime")
    item = candidates[code]
    try:
        actor = pwd.getpwuid(os.getuid()).pw_name
    except (KeyError, OSError):
        actor = "uid:%s" % os.getuid()
    record = {"code": code, "binding": _exception_binding(device, config),
              "target": device.serial or device.wwn, "reference": reference, "reason": reason,
              "actor": actor, "uid": os.getuid(), "authority": "operator-attested; not externally verified",
              "created": now, "expires": now + 4 * 3600, "risk_acknowledged": True,
              "confirmation": confirmation, "confirmation_method": confirmation_method,
              "operations": list(exception_operations(item)), "acceptance_waived": False}
    if code == DIAGNOSTIC_EXCEPTION:
        record["diagnostic_health"] = copy.deepcopy(device.diagnostic_health)
    config.exceptions = [old for old in config.exceptions if isinstance(old, dict) and old.get("code") != code] + [record]
    config.approved_plan_digest = ""  # The reviewed plan must still be bound before execution.
    config._exception_activation = {}
    return dict(record)


def operation_gate_reasons(device, config, key):
    """Current selected operation must remain permitted at its effect boundary."""
    policy = derive_policy(device, config)
    if key in ("", "baseline", "inventory", "post"):
        return list(policy.reasons) if policy.profile == "inventory" and key == "" else []
    if policy.profile == "inventory":
        return list(policy.reasons) or ["Only diagnostic information is permitted"]
    rows = {row.key: row for row in operation_states(device, config, policy)}
    row = rows.get(key)
    if row is None:
        return ["Operation is not registered"]
    return [] if row.state == "ON" else [row.reason or "Operation is not selected/available"]


def diagnostic_read_reasons(device, config):
    """Permit a bounded recovery read without selecting a full-read stage.

    Recovery cannot loosen a current hardware/site restriction or change the
    approved plan. The caller must additionally establish fresh idle ownership,
    identity, temperature and the exact diagnostic byte range before execution.
    """
    policy = derive_policy(device, config)
    if policy.profile == "inventory":
        return list(policy.reasons) or ["Only diagnostic information is permitted; active reads are not authorized"]
    if "read" in policy.blocked:
        return [policy.blocked["read"]]
    if config.tool_snapshot is not None and not config.tool_snapshot.get("dd", False):
        return ["The exact-byte direct-read backend was not verified for this invocation"]
    return []


def hardware_policy(device, config):
    """Establish legal procedure family, then scope observed restrictions.

    Requirements are captured before a capability/evidence limitation reduces
    the executable plan. The family is presentation, not permission to run an
    operation: operation_states and the boundary gate are the authority.
    """
    reasons, notes, blocked, gaps = [], [], {}, []
    limitations = list(device.telemetry_limitations)
    flags = brand_flags(device, config.brand)
    if flags & {"emc", "sun"}:
        reasons.append("Workshop OEM restriction: " + ", ".join(sorted(flags & {"emc", "sun"})))
    geometry_issue = block_geometry_reason(device)
    if geometry_issue:
        reasons.append(geometry_issue)
    if device.peripheral != "disk":
        reasons.append("Endpoint is %s, not an established ordinary disk data endpoint" % device.peripheral)
    profile = device.media if config.profile == "auto" and device.media in ("hdd", "ssd") else config.profile
    if profile not in PROFILES:
        if device.media in ("unknown", ""):
            profile = "read"
            notes.append("Media technology is not established: use full read and diagnostics; no payload or metadata writes are inferred")
        else:
            profile = "inventory"
            reasons.append("Unexpected media classification %r needs investigation; it cannot select a procedure" % device.media)
    if device.readonly and profile in ("metadata", "hdd", "ssd"):
        profile = "read"
        notes.append("Device is reported read-only: retain full read and diagnostics; do not disable protection")
    if not device.unique_id():
        reasons.append("Unique physical identity is unavailable")
    if device.zoned not in ("none", ""):
        reasons.append("Zoned/unknown zone model is not qualified by this conventional-block workflow")
    if device.selftest_active is True:
        notes.append("Existing firmware self-test: wait for completion before host work; no abort or overlap")
    if profile == "hdd" and device.media != "hdd":
        raise CheckError("Internal HDD procedure contradicts measured media; no workload authorized")
    if profile == "ssd" and device.media != "ssd":
        raise CheckError("Internal SSD procedure contradicts measured media; no workload authorized")
    original = tuple(sorted(_default_operation_keys(device, config, Policy(profile))))
    if "hpe" in flags and profile == "hdd":
        notes.append("HP/HPE: the selected full zero write replaces its usual full-read default." if "zero" in original else
                     "HP/HPE: full read is the default; verified samples and metadata still write data.")
    for finding in admission_findings(device):
        if (finding.code == "H-TEMPERATURE-CRITICAL" and config.max_temperature == 0
                and thermal_only_health(device.health)):
            notes.append(finding.message + "; temperature safeguards are off, so this does not interrupt workload; final health evidence remains required")
            continue
        if validate_exception(device, config, finding):
            if finding.code == DIAGNOSTIC_EXCEPTION:
                notes.append("Authorized diagnostic exception: approved host tests may proceed; missing health evidence still prevents a full PASS")
                gaps.append(finding.message)
                for key in ("short", "long", "discard", "remove"):
                    blocked[key] = "Required health evidence remains incomplete; this operation is outside the diagnostic exception"
            else:
                notes.append("Authorized exception %s: existing non-encrypted layout may be destroyed; acceptance requirements remain unchanged" % finding.code)
            continue
        if finding.hard and set(ACTIVE_OPERATIONS) <= set(finding.operations):
            reasons.append(finding.message)
        for key in finding.operations:
            blocked[key] = (blocked[key] + "; " if key in blocked else "") + finding.code + ": " + finding.message
        if finding.category in ("required-evidence", "device-health", "security"):
            gaps.append(finding.message)
        elif finding.operations:
            notes.append(finding.message)
        elif finding.category == "classification" and device.media in ("hdd", "ssd"):
            notes.append(finding.message + "; native rotation evidence supplies the current classification")
        else:
            notes.append(finding.message)
    if config.discard and profile != "ssd":
        blocked["discard"] = "Discard is permitted only after an eligible SSD procedure"
    if reasons:
        # Missing/malformed geometry is a local evidence hold. A specialist
        # format needs an established native length or the explicit large-block
        # backend limitation, not an unrelated capacity/identity contradiction.
        native_length = exact_int(device.logical)
        format_transfer = bool(native_length and
            (not conventional_block_length(native_length) or
             geometry_issue.startswith("This logical block exceeds the host page size ")))
        return Policy("inventory", list(dict.fromkeys(reasons)), limitations, original,
                      notes=list(dict.fromkeys(notes)), blocked=blocked, acceptance_gaps=list(dict.fromkeys(gaps)),
                      transfer_required=bool(flags & {"emc", "sun"}) or format_transfer)
    return Policy(profile, [], limitations, original, notes=list(dict.fromkeys(notes)),
                  blocked=blocked, acceptance_gaps=list(dict.fromkeys(gaps)))



# Embedded routing data is deliberately separate from the fixed command executor.
# These are supplied-document routes, not a current compatibility database.
POLICY_SOURCES = {
    "project": "Project workshop policy: verified Linux/backend geometry; EMC/Sun specialist handoff; HP/HPE full read by default, zeroing optional unless required",
    "allocation": "Field Services Workshop Allocation, supplied copy, sections 4.2/5.1, pp. 10/11",
    "wiki": "Disk Testing Procedure, supplied internal wiki snapshot; several branches unfinished",
    "emc-training": "Lakrisi Training day EMC, 26 June 2025, pp. 1-2",
    "emc-matrix": "VNX/CLARiiON/Celerra compatibility matrix, 28 February 2020; current revision unverified",
    "vnx1": "EMC Disk Test for EraseIT, supplied Gen1 guide, pp. 1-8",
    "vnx2": "VNX2Gen Disk Test, supplied Gen2 example, pp. 1-4",
    "sun-solaris": "Solaris Disk Testing2, supplied Publisher procedure, rendered pp. 1-7",
    "sun-fc": "Testing SUN FC Drives, supplied FC-AL procedure, pp. 1-21",
}


def _platform(title, station, requirements, sources):
    return {"title": title, "station_hint": station, "requirements": requirements, "sources": sources}


PLATFORMS = {
    "unknown": _platform("Unresolved intended deployment", "Identify the intended system before qualification",
        ["Match physical part/carrier and intended deployment; interface and sector size are insufficient."], ["allocation"]),
    "generic-linux": _platform("Generic directly attached Linux bench", "Audited Linux host with supported direct physical-device access",
        ["The operator must establish that this Linux route fits the intended deployment.",
         "All measured identity, ownership, geometry, health and capability gates remain mandatory."], ["project", "allocation", "wiki"]),
    "dell-poweredge": _platform("Dell PowerEdge server acceptance", "Compatible PowerEdge test server",
        ["Verify part/generation and required vendor diagnostics.",
         "Resolve MD/storage-intended parts against the array policy before selecting a server."], ["wiki", "allocation"]),
    "hp-proliant": _platform("HP/HPE ProLiant acceptance", "Matching ProLiant generation and HP Insight Diagnostics",
        ["Follow the reviewed platform volume/diagnostics lifecycle.",
         "HP/HPE uses a full logical read by default. Permitted samples and optional full zeroing still require the evaluated policy, work-order checks and fresh effect approval."], ["wiki", "project"]),
    "hpe-unspecified": _platform("Unresolved HP/HPE offering", "Identify server versus storage offering and approved fixture",
        ["An HP/HPE brand alone does not identify ProLiant versus MSA or another offering."], ["allocation", "project"]),
    "ibm-system-x": _platform("IBM System x acceptance", "Compatible x3650 generation and reviewed DSA procedure",
        ["Resolve physical disk-to-controller mapping and per-disk virtual drive ownership before vendor testing."], ["wiki"]),
    "dell-equallogic": _platform("Dell EqualLogic acceptance", "Compatible EqualLogic rack and approved station procedure",
        ["ONE DISK AT A TIME on the station; per-device local locks do not enforce this array resource limit.",
         "Verify the station's actual test and result logic; the referenced script was not supplied."], ["wiki"]),
    "emc-unspecified": _platform("Unresolved Dell EMC family", "Identify the exact array family and compatible fixture",
        ["Match carrier TLA, marketing part, enclosure, platform and current OE compatibility before insertion.",
         "Do not infer test eligibility from unbound status; system disks require independent protection."], ["emc-training", "emc-matrix"]),
    "emc-vnx1": _platform("EMC VNX/CLARiiON Gen1", "Compatible Gen1 array with a reviewed service procedure",
        ["Verify current TLA/marketing part/OE/enclosure compatibility before insertion.",
         "Protect OS disks, including the documented first four VNX disks even if unbound.",
         "Correlate physical part, LUN, completed background verification and interval logs; Gen2 differs."], ["emc-training", "emc-matrix", "vnx1"]),
    "emc-vnx2": _platform("EMC VNX Gen2", "Compatible VNX2 array with a reviewed Gen2 procedure",
        ["Verify minimum OE and exact part/enclosure compatibility before insertion; the supplied matrix is historical.",
         "Protect OS disks and map physical part to temporary RAID group/LUN.",
         "Gen1 bind/cleanup commands are not assumed valid; completed verify still requires log assessment."], ["emc-training", "emc-matrix", "vnx2"]),
    "emc-vnxe": _platform("EMC VNXe acceptance", "Compatible VNXe test system",
        ["The supplied training requires VNXe acceptance; the Gen1 guide excludes VNXe."], ["emc-training", "vnx1"]),
    "emc-unity": _platform("EMC Unity acceptance", "Compatible original Unity array",
        ["Verify exact part, enclosure, drive role and minimum OE.",
         "The supplied wiki lacks a complete acceptance/cleanup sequence; obtain a reviewed procedure."], ["wiki", "emc-matrix"]),
    "emc-unity-xt": _platform("EMC Unity XT acceptance", "Compatible Unity XT array",
        ["Do not assume original Unity compatibility applies to Unity XT.",
         "Obtain current part/OE compatibility and a complete reviewed test/cleanup procedure."], ["wiki", "emc-matrix"]),
    "emc-specialist": _platform("EMC Data Domain / Isilon / other specialist storage", "Storage specialist and exact platform fixture",
        ["Confirm platform-specific compatibility/licensing and reviewed acceptance; VNX/Unity procedures are not substitutes."], ["emc-training"]),
    "ibm-san-v": _platform("IBM Storwize / SAN V", "Matching V3700/V5000/V7000 generation",
        ["Verify code level, part compatibility, quorum/member protection and reviewed certify/array lifecycle."], ["wiki", "allocation"]),
    "ibm-san-ds": _platform("IBM SAN DS", "Compatible DS3524/DS3512 and SANtricity fixture",
        ["Validate media-scan completion and interval events; configuration wiping does not prove full overwrite."], ["wiki", "allocation"]),
    "ibm-fibre": _platform("IBM Fibre DS", "Compatible DS4700/SANtricity fixture",
        ["Array/DAC-store actions need platform ownership beyond a local disk lock."], ["wiki", "allocation"]),
    "sun-solaris": _platform("Sun Solaris server disk", "Compatible Solaris/SUE server and approved handling procedure",
        ["Identify newly inserted disk, actual VTOC/EFI label and required destructive analyze/verify context.",
         "format-menu verify and analyze-menu verify have different meanings; use the reviewed procedure."], ["sun-solaris", "project"]),
    "sun-fc": _platform("Sun FC-AL disk", "Compatible Solaris FC-AL fixture; supplied example uses V490/SUE",
        ["FC transport alone does not establish this route; confirm Sun part and FC-AL topology.",
         "Preserve label/defect baseline, whole-disk verify evidence and safe unconfiguration requirements."], ["sun-fc", "project"]),
    "sun-unspecified": _platform("Unresolved Sun offering", "Identify the applicable Solaris or storage fixture",
        ["A Linux scan does not replace the documented Sun acceptance route."], ["sun-solaris", "sun-fc", "project"]),
    "netapp": _platform("NetApp acceptance", "Storage specialist and compatible NetApp fixture",
        ["The supplied wiki branch is unfinished; obtain an approved complete procedure before execution."], ["wiki", "allocation"]),
    "array-unspecified": _platform("Other or unresolved dedicated storage", "Exact intended storage system and specialist",
        ["Dedicated-storage/SAN purchases require the applicable storage system, not a generic server."], ["allocation"]),
}

POLICY_MAX_BYTES = 128 * 1024
POLICY_MATCH_FIELDS = ("vendor", "model", "serial", "firmware", "protocol", "transport", "media",
                       "brand", "platform", "part_number", "vendor_prefix", "model_prefix")


def policy_object(value, required, optional, label):
    if not isinstance(value, dict):
        raise CheckError(label + " must be an object")
    keys = set(value)
    missing, unknown = set(required) - keys, keys - set(required) - set(optional)
    if missing or unknown:
        raise CheckError("%s invalid keys: missing=%s unknown=%s" % (label, sorted(missing), sorted(unknown)))
    return value


def policy_string(value, label, maximum=2000, identifier=False):
    if not isinstance(value, str) or not value or len(value) > maximum or any(ord(c) < 32 or ord(c) == 127 for c in value):
        raise CheckError(label + " must be nonempty bounded text without control characters")
    if identifier and not re.fullmatch(r"[a-z][a-z0-9-]{0,63}", value):
        raise CheckError(label + " must be a lowercase identifier (letters, digits, hyphens; <=64 characters)")
    return value


def policy_strings(value, label, maximum=32, identifiers=False):
    if not isinstance(value, list) or not 1 <= len(value) <= maximum:
        raise CheckError(label + " must be a nonempty bounded list")
    result = [policy_string(v, label, 2000, identifiers) for v in value]
    if len(set(result)) != len(result):
        raise CheckError(label + " has duplicate entries")
    return result


def validate_policy_document(document):
    policy_object(document, ("schema_version", "policy_id", "sources", "platforms", "rules"), ("description",), "Policy")
    if type(document["schema_version"]) is not int or document["schema_version"] != 1:
        raise CheckError("Unsupported policy schema_version; expected exact integer 1")
    policy_string(document["policy_id"], "policy_id", identifier=True)
    if "description" in document:
        policy_string(document["description"], "description")
    for key, limit in (("sources", 64), ("platforms", 64), ("rules", 256)):
        if not isinstance(document[key], list) or len(document[key]) > limit:
            raise CheckError("Policy %s must be a list of at most %s entries" % (key, limit))
    sources = set(POLICY_SOURCES)
    for entry in document["sources"]:
        policy_object(entry, ("id", "title", "revision"), ("reference",), "Source")
        sid = policy_string(entry["id"], "Source id", identifier=True)
        if sid in sources:
            raise CheckError("Duplicate/reserved source id: " + sid)
        sources.add(sid)
        for name in ("title", "revision", "reference"):
            if name in entry:
                policy_string(entry[name], "Source " + name)
    def check_sources(entry, label):
        refs = policy_strings(entry["sources"], label + " sources", identifiers=True)
        if not set(refs) <= sources:
            raise CheckError(label + " cites unknown source identifiers")
    platforms = set(PLATFORMS)
    for entry in document["platforms"]:
        policy_object(entry, ("id", "title", "station_hint", "requirements", "sources"), (), "Platform")
        pid = policy_string(entry["id"], "Platform id", identifier=True)
        if not pid.startswith("site-") or pid in platforms:
            raise CheckError("New platforms need a unique site- prefix; built-in routes cannot be replaced")
        platforms.add(pid)
        for name in ("title", "station_hint"):
            policy_string(entry[name], "Platform " + name)
        policy_strings(entry["requirements"], "Platform requirements")
        check_sources(entry, "Platform")
    rules = set()
    for entry in document["rules"]:
        policy_object(entry, ("id", "match", "effect", "reason", "sources"), (), "Rule")
        rid = policy_string(entry["id"], "Rule id", identifier=True)
        if rid in rules:
            raise CheckError("Duplicate rule id: " + rid)
        rules.add(rid)
        policy_string(entry["reason"], "Rule reason")
        check_sources(entry, "Rule")
        if isinstance(entry["match"], dict) and "context" in entry["match"]:
            raise CheckError("Policy rule %s uses removed context selection. Review this rule and remove its context condition: company restrictions now apply on every run." % rid)
        policy_object(entry["match"], (), POLICY_MATCH_FIELDS, "Rule match")
        for name, values in entry["match"].items():
            policy_strings(values, "Rule match " + name)
        effect = policy_object(entry["effect"], (),
                               ("max_profile", "route_to", "require_full_write", "require_full_read", "require_self_tests", "forbid_discard", "forbid_remove"), "Rule effect")
        if not effect:
            raise CheckError("Rule effect cannot be empty")
        if "max_profile" in effect and effect["max_profile"] not in ("inventory", "read", "metadata"):
            raise CheckError("max_profile may only restrict to inventory, read or metadata")
        if "route_to" in effect and (not isinstance(effect["route_to"], str) or effect["route_to"] not in platforms or effect["route_to"] == "generic-linux"):
            raise CheckError("route_to must name a known manual route; it cannot enable generic Linux")
        for name in ("require_full_write", "require_full_read", "forbid_discard", "forbid_remove"):
            if name in effect and effect[name] is not True:
                raise CheckError(name + " is restrictive only and must be true")
        if "require_self_tests" in effect:
            kinds = effect["require_self_tests"]
            if (not isinstance(kinds, list) or not kinds or len(kinds) > 2 or
                    any(kind not in ("short", "long") for kind in kinds) or len(set(kinds)) != len(kinds)):
                raise CheckError("require_self_tests must contain unique short/long obligations")
    return document


def read_policy_file(filename):
    """Read one immutable, bounded snapshot via no-follow directory descriptors.

    Privileged runs require root-owned files and ancestors. A root-owned sticky
    temporary parent is allowed, but the contained policy directory/file must
    still be owned by the effective user/root and not group/world writable.
    """
    if not sys.platform.startswith("linux"):
        raise CheckError("Policy trust checks require Linux")
    absolute = os.path.abspath(filename)
    parts = Path(absolute).parts[1:]
    if not parts:
        raise CheckError("Policy path must name a regular file")
    allowed_owners = {0} if os.geteuid() == 0 else {0, os.geteuid()}
    def trusted(st, directory):
        if st.st_uid not in allowed_owners:
            raise CheckError("Policy path ownership is not trusted for this effective user")
        writable = st.st_mode & 0o022
        sticky_root = directory and st.st_uid == 0 and st.st_mode & stat.S_ISVTX
        if writable and not sticky_root:
            raise CheckError("Policy file/ancestor is group/world writable")
    directory = os.open("/", os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    fd = None
    try:
        trusted(os.fstat(directory), True)
        for part in parts[:-1]:
            child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=directory)
            try:
                trusted(os.fstat(child), True)
            except BaseException:
                os.close(child)
                raise
            os.close(directory)
            directory = child
        fd = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK, dir_fd=directory)
        before = os.fstat(fd)
        trusted(before, False)
        if not stat.S_ISREG(before.st_mode) or before.st_size > POLICY_MAX_BYTES:
            raise CheckError("Policy must be a regular file of at most 128KiB")
        chunks = []
        total = 0
        while total <= POLICY_MAX_BYTES:
            chunk = os.read(fd, min(16384, POLICY_MAX_BYTES + 1 - total))
            if not chunk:
                break
            chunks.append(chunk)
            total += len(chunk)
        after = os.fstat(fd)
        if total > POLICY_MAX_BYTES or (before.st_size, before.st_mtime_ns, before.st_ctime_ns) != (after.st_size, after.st_mtime_ns, after.st_ctime_ns):
            raise CheckError("Policy changed while reading or exceeded 128KiB; no device command authorized")
        raw = b"".join(chunks)
        try:
            text = raw.decode("utf-8", "strict")
        except UnicodeError as exc:
            raise CheckError("Policy must be UTF-8 JSON: " + str(exc))
        document = parse_json(CommandResult(["policy-file", absolute], 0, text))
        validate_policy_document(document)
        return document, hashlib.sha256(raw).hexdigest(), absolute
    except OSError as exc:
        raise CheckError("Cannot securely read policy file: " + str(exc))
    finally:
        if fd is not None:
            os.close(fd)
        os.close(directory)


def platform_catalog(config):
    result = dict(PLATFORMS)
    for item in config.policy_data.get("platforms", []):
        result[item["id"]] = item
    return result


def announce_policy_snapshot(config, ui):
    if config.policy_file:
        ui.say("Validated policy snapshot %s; SHA256=%s; loaded once for this plan" %
               (config.policy_data["policy_id"], config.policy_digest))
        if config.audit_output in ("debug", "full"):
            ui.raw(json.dumps(config.policy_data, indent=2, ensure_ascii=True, sort_keys=True) + "\n")


def rule_matches(rule, device, config):
    for name, values in rule["match"].items():
        attribute = name[:-7] if name.endswith("_prefix") else name
        actual = getattr(config, attribute) if attribute in ("brand", "platform", "part_number") else getattr(device, attribute)
        observations = [actual]
        if attribute in ("model", "vendor") and device.kernel_identity.get(attribute):
            observations.append(device.kernel_identity[attribute])
        if name.endswith("_prefix"):
            if not any(observed.startswith(value) for observed in observations for value in values):
                return False
        elif not any(observed in values for observed in observations):
            return False
    return True


def recorded_system_route(value, catalog):
    """Exact recorded names only; unfamiliar text never grants local testing."""
    def normalize(text):
        return " ".join(re.sub(r"[-_]", " ", text).casefold().split())
    names = {}
    def register(label, pid):
        names.setdefault(normalize(label), set()).add(pid)
    for pid, entry in catalog.items():
        register(pid, pid)
        register(entry["title"], pid)
        if entry["title"].endswith(" acceptance"):
            register(entry["title"][:-len(" acceptance")], pid)
    for label, pid in (("HP ProLiant", "hp-proliant"), ("HPE ProLiant", "hp-proliant"),
                       ("EMC VNX1", "emc-vnx1"), ("EMC VNX2", "emc-vnx2"),
                       ("Sun Solaris", "sun-solaris"), ("Sun FC-AL", "sun-fc")):
        register(label, pid)
    matches = names.get(normalize(value), set())
    return next(iter(matches)) if len(matches) == 1 else None


def routing_decision(device, config):
    catalog = platform_catalog(config)
    if config.platform not in catalog:
        raise CheckError("Unknown intended-system id %r; use --list-systems or an explicit validated policy file" % config.platform)
    reasons, manual_routes, matches, local_blocks = [], [], [], []
    transfer_required = False
    caps = []
    full_write = config.full_write_required == "yes"
    forbid_discard = forbid_remove = False
    if config.platform != "generic-linux":
        manual_routes.append(config.platform)
        reasons.append("Intended-system acceptance (%s) remains a separate requirement; authorized local Linux evidence does not establish that acceptance" % catalog[config.platform]["title"])
        if config.platform == "unknown":
            local_blocks.append("The intended deployment is unresolved; confirm the required environment before testing")
        elif config.platform not in ("dell-poweredge", "hp-proliant", "ibm-system-x"):
            local_blocks.append("The recorded dedicated storage/specialist platform requires its approved test environment: " + catalog[config.platform]["title"])
            transfer_required = True
    if config.target_system.strip():
        recorded = recorded_system_route(config.target_system, catalog)
        if recorded is None:
            manual_routes.append("unknown")
            reasons.append("The recorded target system %r has no classified acceptance route; confirm its required environment before deployment" % config.target_system)
        elif recorded != "generic-linux":
            manual_routes.append(recorded)
            reasons.append("The recorded target system requires " + catalog[recorded]["title"])
            if recorded == "unknown":
                local_blocks.append("The recorded target system is unresolved; confirm the required environment before testing")
            elif recorded not in ("dell-poweredge", "hp-proliant", "ibm-system-x"):
                local_blocks.append("The recorded dedicated storage/specialist system has no authorized local active-test route: " + catalog[recorded]["title"])
                transfer_required = True
    if config.part_match == "no" or config.system_match == "no":
        local_blocks.append("Operator reported a part or intended-system mismatch; resolve with the responsible workshop/Logistics owner")
    if config.order_reviewed == "no":
        local_blocks.append("The work order/additional instructions have not been reviewed; complete that check before testing")
    # Missing human confirmation is a pending start gate, not another procedure.
    # In particular it must not turn a destructive preview into an information
    # plan which would later change after the operator answers yes.
    flags = brand_flags(device, config.brand)
    for rule in config.policy_data.get("rules", []):
        if not rule_matches(rule, device, config):
            continue
        matches.append(rule)
        effect = rule["effect"]
        if "route_to" in effect:
            manual_routes.append(effect["route_to"])
            local_blocks.append("Policy %s requires manual route %s: %s" % (rule["id"], effect["route_to"], rule["reason"]))
            if effect["route_to"] != "unknown":
                transfer_required = True
        if "max_profile" in effect:
            caps.append(effect["max_profile"])
        full_write = full_write or effect.get("require_full_write", False)
        forbid_discard = forbid_discard or effect.get("forbid_discard", False)
        forbid_remove = forbid_remove or effect.get("forbid_remove", False)
    if "emc" in flags and not any(pid.startswith("emc-") for pid in manual_routes):
        manual_routes.append("emc-unspecified")
    if "sun" in flags and not any(pid.startswith("sun-") for pid in manual_routes):
        manual_routes.append("sun-unspecified")
    if block_geometry_reason(device):
        local_blocks.append(block_geometry_reason(device))
    if manual_routes:
        reasons.append("Manual handoff is informational only: no SSH connection, remote program or array mutation will be executed")
    return {"reasons": list(dict.fromkeys(reasons)), "local_block_reasons": list(dict.fromkeys(local_blocks)), "routes": list(dict.fromkeys(manual_routes)),
            "matches": matches, "caps": caps, "full_write": full_write,
            "forbid_discard": forbid_discard, "forbid_remove": forbid_remove,
            "transfer_required": transfer_required}


def derive_policy(device, config):
    route = routing_decision(device, config)
    local_config = dataclasses.replace(config, profile="inventory", discard=False, remove="none") if route["local_block_reasons"] else config
    policy = hardware_policy(device, local_config)
    policy.transfer_required = policy.transfer_required or route["transfer_required"]
    policy.reasons += route["local_block_reasons"]
    if route["local_block_reasons"]:
        policy.profile = "inventory"
    # Intended-system qualification is distinct from safe local test permission.
    # An explicit site route/OEM prohibition still prevents local active work.
    policy.acceptance_gaps += [reason for reason in route["reasons"] if not reason.startswith("Manual handoff")]
    policy.notes += route["reasons"]
    for cap in route["caps"]:
        allowed = {"inventory": ("inventory",), "read": ("inventory", "read"),
                   "metadata": ("inventory", "read", "metadata")}[cap]
        if policy.profile not in allowed:
            policy.profile = cap
            policy.notes.append("A mandatory site rule restricts this run to " + plan_name(cap, device))
            # A mandatory policy defines the authorized procedure, unlike a
            # missing executable or an operator skip. Explicit coverage below
            # may still require a different approved station.
            policy.required_keys = tuple(sorted(_default_operation_keys(device, config, policy)))
    required = set(policy.required_keys or _default_operation_keys(device, config, policy))
    if route["full_write"]:
        required.update(("zero", "compare"))
        if policy.profile != "hdd":
            policy.acceptance_gaps.append("The work order requires full write and comparison; the currently permitted procedure cannot provide them")
    if config.full_read_required:
        required.add("compare" if "compare" in required else "read")
    policy.required_keys = tuple(sorted(required))
    constrain_to_available_tools(policy, device, config)
    if route["forbid_discard"]:
        policy.blocked["discard"] = "Applicable site policy forbids deallocation"
    if route["forbid_remove"]:
        policy.blocked["remove"] = "Applicable site policy forbids removal"
    if policy.profile == "inventory" and not policy.reasons:
        policy.reasons.append("The applicable restrictions permit diagnostic information collection only")
    policy.reasons = list(dict.fromkeys(policy.reasons))
    policy.acceptance_gaps = list(dict.fromkeys(policy.acceptance_gaps))
    return policy


def print_routing(device, config, ui):
    route = routing_decision(device, config)
    catalog = platform_catalog(config)
    if config.platform != "generic-linux":
        ui.say("Required system: " + catalog[config.platform]["title"], role="strong")
    if config.policy_file:
        ui.say("Frozen policy=%s; schema=1; SHA256=%s; path=%s" % (config.policy_data["policy_id"], config.policy_digest, config.policy_file))
    for rule in route["matches"]:
        ui.say("Matched restrictive rule %s: %s; effect=%s; sources=%s" %
               (rule["id"], rule["reason"], json.dumps(rule["effect"], sort_keys=True), ",".join(rule["sources"])), "WARN")
    if len(route["routes"]) > 1:
        ui.say("Multiple manual routes remain: resolve the part/platform classification; no first-match override is used.", "WARN")
    for pid in route["routes"]:
        entry = catalog[pid]
        ui.say("HANDOFF %s: %s; station: %s" % (pid, entry["title"], entry["station_hint"]), "WARN")
        for instruction in entry["requirements"]:
            ui.say("Required before platform work: " + instruction, "WARN")
        for sid in entry["sources"]:
            source = POLICY_SOURCES.get(sid)
            if source is None:
                source = next((item["title"] + " | revision=" + item["revision"] for item in config.policy_data.get("sources", []) if item["id"] == sid), "unresolved reference")
            ui.say("Route source %s: %s" % (sid, source), role="secondary")
    if route["routes"]:
        ui.say("Remote work is a separate reviewed session. Establish the approved station and ownership before login, then re-audit there; this program never selects a host or invokes SSH.")


def audit_job(config, device, policy, ui):
    """One factual confirmation after the actual plan, never a policy selector."""
    if policy.profile == "inventory" or config.job_check == "yes":
        return True
    ui.section("Work-order check")
    ui.field("Order", "QO specifications and additional instructions reviewed.")
    ui.field("Part", "Drive/carrier and compatibility match the order.")
    ui.field("System", "This bench is allowed; SAN parts use their specified system.")
    ui.field("Coverage", "All QO tests included; unavailable/skipped checks remain outstanding.")
    answer = ui.question("Are all these work-order checks complete", "no", ("yes", "no"),
        quit_on_no=True,
        help_text="Confirm the order, physical part, intended system and required coverage. Yes confirms all four checks; No asks whether to quit. If unsure, choose No. Back returns to drive selection. This check does not start the procedure.")
    config.job_check = "yes" if answer == "yes" else "no"
    if config.job_check != "yes":
        ui.result("Not started", "The required work-order checks were not confirmed.",
                  "Resolve the QO/part match and intended test system with the workshop/Logistics owner, then restart.",
                  verdict="NOT STARTED — work-order checks unresolved; no test was run")
        return False
    ui.text("Work order confirmed for this procedure.", role="secondary")
    return True


def aligned_ranges(size, block_size=4 * MIB, logical=512):
    """Exact main region plus aligned remainder, with no gap or overlap."""
    if (not conventional_block_length(logical) or type(size) is not int or
            type(block_size) is not int or size <= 0 or size > 2 ** 63 - 1 or
            block_size <= 0 or size % logical or block_size % logical):
        raise CheckError("Invalid direct-I/O range geometry")
    main = size // block_size * block_size
    ranges = []
    if main:
        ranges.append((0, main, block_size))
    if size - main:
        ranges.append((main, size - main, logical))
    return ranges


def scratch_layout(device, requested):
    if block_geometry_reason(device) or type(requested) is not int or requested <= 0:
        raise CheckError("Scratch partition needs verified ordinary block geometry and a positive exact byte count")
    start = max(MIB, device.logical)
    reserve = max(2 * MIB, 34 * device.logical)  # GPT entries/header at both ends.
    size = min(requested, device.size - start - reserve)
    size = size // device.logical * device.logical
    if size < 32 * MIB:
        raise CheckError("Insufficient space for a >=32 MiB temporary ext4 test partition")
    return start, size


# Pure command construction shared by the preview and the native executor.
# These helpers never discover, open, mutate or execute anything.

@dataclass
class CommandRow:
    argv: Optional[List[str]]
    description: str
    condition: str = ""
    optional: bool = False


@dataclass
class PlanStage:
    key: str
    title: str
    mutation: bool
    rows: List[CommandRow]


PLAN_SCRATCH_TARGET = "<verified-scratch-partition>"
PLAN_KERNEL_SINCE = "<run-start-time>"
PLAN_BINDING_NOTE = (
    "Disk /dev paths below identify the audited targets. At execution, data commands use "
    "their pinned /proc/self/fd/N bindings; the scratch partition is resolved only after its "
    "exact offset/length is verified. Placeholder paths are previews, not runnable commands. "
    "Every actual argv is printed immediately before execution."
)
PLAN_GATE_NOTE = (
    "Before workload operations: recheck identity, disk instance, geometry, ownership, "
    "mounts, holders, process users, health deltas and the selected temperature limit. "
    "Stop on conflict; no automatic write retry or forced unmount. Repeated discovery/status "
    "queries are safety checks, not additional surface-test stages."
)


def smart_command(device, core=False):
    options = (["-a"] if device.protocol == "scsi" else
               ["-i", "-H", "-c", "-A", "-g", "security", "-l", "xerror,error", "-l", "xselftest,selftest"]) if core else ["-x"]
    if core and device.protocol != "ata" and "-g" in options:
        index = options.index("-g")
        del options[index:index + 2]
    argv = ["smartctl", "--json=o"] + options
    if device.smart_type:
        argv += ["-d", device.smart_type]
    return argv + [device.path]


def nvme_identify_command(device, machine=False):
    return ["nvme", "id-ctrl", device.controller, "--output-format=json" if machine else "-H"]


def diagnostic_commands(device):
    commands = []
    if device.protocol == "nvme" and device.controller:
        commands += [nvme_identify_command(device),
                     ["nvme", "id-ns", device.path, "-H"],
                     ["nvme", "smart-log", device.controller, "-n", str(device.nsid)],
                     ["nvme", "error-log", device.controller, "-e", "16"]]
        if device.selftest_supported is not False:
            commands.append(["nvme", "self-test-log", device.controller])
        commands.append(["nvme", "fw-log", device.controller])
        pci = next((part for part in reversed(Path(device.sys_path).parts)
                    if re.fullmatch(r"[0-9a-fA-F]{4}:[0-9a-fA-F]{2}:[0-9a-fA-F]{2}\.[0-7]", part)), "")
        if pci:
            commands.append(["lspci", "-vv", "-s", pci])
    elif device.protocol == "ata":
        commands.append(["hdparm", "-I", device.path])
    if device.sg or device.protocol == "scsi":
        sg = device.sg or device.path
        commands += [["sg_inq", sg], ["sg_inq", "--page=0x80", sg],
                     ["sg_inq", "--page=0x83", sg], ["sg_readcap", "--readonly", sg],
                     ["sg_logs", "--list", sg], ["sg_logs", "--all", sg]]
    return commands


def selftest_command(device, kind):
    if kind not in ("short", "long"):
        raise CheckError("Self-test command requires short or long")
    if device.protocol == "nvme":
        return ["nvme", "device-self-test", device.controller, "-n", str(device.nsid),
                "-s", "1" if kind == "short" else "2"]
    argv = ["smartctl", "-t", kind]
    if device.smart_type:
        argv += ["-d", device.smart_type]
    return argv + [device.path]


def flush_commands(device, target, whole_target=None):
    commands = [["blockdev", "--flushbufs", target]]
    if device.protocol == "nvme":
        commands.append(["nvme", "flush", device.controller, "-n", str(device.nsid)])
    elif device.protocol == "scsi" or device.sg:
        commands.append(["sg_sync", device.sg or device.path])
    elif device.protocol == "ata":
        commands.append(["hdparm", "-F", whole_target or device.path])
    else:
        raise CheckError("No verified hardware persistence barrier for this command set")
    return commands


def partition_refresh_commands(target, config=None):
    refresh = ["blockdev", "--rereadpt", target] if config and config.command_backends.get("refresh") == "blockdev" else ["partprobe", target]
    return [refresh, ["udevadm", "settle", "--timeout=20"]]


def wipe_command(target, inspect=False):
    return ["wipefs", "--json" if inspect else "--all", target]


def partition_commands(target, start, size):
    return [["parted", "--script", target, "mklabel", "gpt"],
            ["parted", "--script", target, "unit", "B", "mkpart", "primary", "ext4",
             str(start) + "B", str(start + size - 1) + "B"]]


def fio_commands(device, target, offset, size, mode, config=None):
    if mode not in ("sample", "compare", "read"):
        raise CheckError("Fio mode requires sample, compare or read")
    if (not conventional_block_length(device.logical) or type(device.size) is not int or device.size <= 0 or
            type(size) is not int or size <= 0 or size > 2 ** 63 - 1 or
            type(offset) is not int or offset < 0 or offset % device.logical or offset + size > device.size):
        raise CheckError("Fio byte range is misaligned or exceeds the approved device")
    engine, depth = "psync", 1
    if mode == "read" and config is not None and device.media == "ssd":
        available = config.tool_features.get("fio_engines", [])
        requested = config.read_engine
        if requested != "auto" and requested not in available:
            raise CheckError("Requested fio engine has not been verified available: " + requested)
        # libaio is the conservative asynchronous default. io_uring requires an
        # explicit preference because kernel security policies often disable it.
        engine = requested if requested != "auto" else "libaio" if "libaio" in available else "psync"
        depth = (config.read_depth or (16 if device.protocol == "nvme" else 8)) if engine != "psync" else 1
        if config.read_depth not in (0, 1) and engine == "psync":
            raise CheckError("psync is synchronous; choose an available async engine for queue depth above 1")
    jobs = []
    for relative, length, block in aligned_ranges(size, MIB, device.logical):
        argv = ["fio", "--name=disktest", "--filename=" + target,
                "--ioengine=" + engine, "--iodepth=" + str(depth), "--numjobs=1", "--thread=1", "--direct=1",
                "--offset=%s" % (offset + relative), "--size=%s" % length,
                "--bs=%s" % block, "--rw=" + ("write" if mode == "sample" else "read"),
                "--allow_file_create=0", "--verify_state_save=0", "--verify_dump=0",
                "--verify_fatal=1", "--exitall_on_error=1", "--eta=never", "--output-format=json"]
        if mode == "sample":
            argv += ["--verify=crc32c", "--do_verify=1", "--refill_buffers=1", "--end_fsync=1"]
        elif mode == "compare":
            argv += ["--readonly", "--verify=pattern", "--verify_pattern=0x00"]
        else:
            argv += ["--readonly", "--verify=0"]
        if config is not None and config.tool_features.get("fio_status_interval") is True:
            argv.append("--status-interval=10")
        jobs.append((argv, length))
    return jobs


def mkfs_command(target, config=None):
    program = ["mke2fs", "-t", "ext4"] if config and config.command_backends.get("mkfs") == "mke2fs" else ["mkfs.ext4"]
    return program + ["-E", "nodiscard,lazy_itable_init=1,lazy_journal_init=1", target]


def fsck_command(target):
    return ["e2fsck", "-f", "-n", target]


def read_command(target, size):
    return ["dd", "if=" + target, "of=/dev/null", "bs=4M",
            "iflag=direct,fullblock,count_bytes", "count=%s" % size, "status=progress"]


def read_commands(device, config, target, size):
    if config.command_backends.get("read") == "fio":
        return fio_commands(device, target, 0, size, "read", config)
    if type(size) is not int or size <= 0 or size > device.size or size % device.logical:
        raise CheckError("Read length is outside the approved aligned range")
    return [(read_command(target, size), size)]


def fio_coverage(data, length, mode):
    """One validator for native comparison jobs and the read-only alternative."""
    if not isinstance(data, dict) or type(length) is not int or length <= 0 or mode not in ("sample", "compare", "read"):
        raise CheckError("Invalid fio evidence root, byte range or verification mode")
    jobs = data.get("jobs")
    if not isinstance(jobs, list) or len(jobs) != 1:
        raise CheckError("Unrecognized fio JSON job result; cannot establish verification")
    job = jobs[0]
    if not isinstance(job, dict) or not isinstance(job.get("read"), dict) or not isinstance(job.get("write"), dict):
        raise CheckError("Malformed fio job/read/write objects; byte verification not established")
    read_bytes = exact_int(job["read"].get("io_bytes"))
    write_bytes = exact_int(job["write"].get("io_bytes"))
    if exact_int(job.get("error")) != 0 or read_bytes != length or write_bytes != (length if mode == "sample" else 0):
        raise CheckError("fio incomplete/error: expected read=%s write=%s, observed read=%s write=%s error=%s" %
                         (length, length if mode == "sample" else 0, read_bytes, write_bytes, job.get("error")))
    for direction in ("read", "write"):
        if any(field in job[direction] and exact_int(job[direction][field]) != 0 for field in ("short_ios", "drop_ios")):
            raise CheckError("fio reports short, dropped or malformed I/O evidence")
    return read_bytes, write_bytes


def validate_range_completion(kind, start, length, sources, scope, target):
    """Check native meaning separately from status, range arithmetic and ownership."""
    if any(not isinstance(item, CommandResult) for item in sources):
        raise CheckError("Range evidence needs retained native command results")
    for result in sources:
        validate_command_contract(result.argv)
    if kind in ("persist", "deallocate"):
        barriers = sources[-2:]
        if len(barriers) != 2 or barriers[0].argv != ["blockdev", "--flushbufs", scope["endpoint"]]:
            raise CheckError("Persistence needs the exact endpoint buffer barrier")
        expected = (["nvme", "flush", target.controller, "-n", str(target.nsid)] if target.protocol == "nvme" else
                    ["sg_sync", target.sg or target.path] if target.protocol == "scsi" or target.sg else
                    ["hdparm", "-F", scope["parent_endpoint"]])
        if barriers[1].argv != expected:
            raise CheckError("Persistence needs the current device's hardware barrier")
        if kind == "persist":
            if len(sources) != 2:
                raise CheckError("Persistence barrier evidence has an unexpected command")
            return "accepted-write-and-device-barriers"
        if len(sources) != 3:
            raise CheckError("Deallocation needs its exact command and both barriers")
        argv = sources[0].argv
        if argv != ["blkdiscard", "--verbose", "--offset", str(start), "--length", str(length), scope["endpoint"]]:
            raise CheckError("Deallocation completion has a different target or byte range")
        return "explicit-deallocation-and-device-barriers"
    if len(sources) != 1:
        raise CheckError("A host data range needs one exact workload result")
    result, endpoint = sources[0], scope["endpoint"]
    argv, name = result.argv, Path(result.argv[0]).name
    options = {item.split("=", 1)[0].lstrip("-"): item.split("=", 1)[1] for item in argv[1:] if "=" in item}
    if name == "fio":
        mode = "sample" if options.get("rw") == "write" else "compare" if options.get("verify") == "pattern" else "read"
        if (options.get("filename") != endpoint or options.get("size") != str(length) or
                options.get("offset") != str(start - scope["base_offset"]) or
                kind == "compare" and mode == "read" or kind == "write" and mode != "sample"):
            raise CheckError("fio result does not describe the claimed range or evidence kind")
        fio_coverage(parse_fio_result(result), length, mode)
        return {"sample": "fio-crc32c-write-and-readback", "compare": "fio-zero-pattern-readback", "read": "fio-exact-read"}[mode]
    if name != "dd" or kind not in ("read", "write") or start != scope["base_offset"]:
        raise CheckError("No data completion predicate for this command or range")
    if (options.get("count") != str(length) or "count_bytes" not in options.get("iflag", "").split(",") or
            kind == "read" and (options.get("if") != endpoint or options.get("of") != "/dev/null") or
            kind == "write" and (options.get("if") != "/dev/zero" or options.get("of") != endpoint)):
        raise CheckError("dd result does not describe the claimed target, effect or exact byte count")
    matches = re.findall(r"(?:^|[\r\n])(\d+) bytes[^\r\n]*copied", result.stderr + result.stdout)
    if not matches or int(matches[-1]) != length or any(int(value) > length for value in matches):
        raise CheckError("dd terminal output does not establish the claimed exact range")
    return "dd-exact-read" if kind == "read" else "dd-exact-zero-write"


def validate_stage_completion(key, sources, details, target):
    """Require each stage's specific evidence, never a generic status-zero claim."""
    if any(not isinstance(item, CommandResult) for item in sources):
        raise CheckError("Stage evidence needs retained command results")
    commands = [item.argv for item in sources]
    if key not in ("baseline", "inventory", "post", "short", "long") and any(item.returncode != 0 for item in sources):
        raise CheckError("An unsuccessful native command cannot complete this stage")
    if key in ("baseline", "post"):
        if type(details.get("health_available")) is not bool or details["health_available"] and not any(
                Path(argv[0]).name == "smartctl" and "--json=o" in argv for argv in commands):
            raise CheckError("Health assessment has no captured SMART observation")
    elif key in ("short", "long"):
        wanted = 1 if key == "short" else 2
        queries = [item for item in sources if Path(item.argv[0]).name == "smartctl" and "--json=o" in item.argv]
        starts = [item for item in sources if (Path(item.argv[0]).name == "smartctl" and "-t" in item.argv or
                  Path(item.argv[0]).name == "nvme" and "device-self-test" in item.argv)]
        if len(queries) < 2 or len(starts) != 1 or details.get("requested_kind") != key:
            raise CheckError("Firmware completion needs its baseline, requested start and fresh matching result")
        original = selftest_state(smart_response(queries[0]), target.protocol)
        latest_object = smart_response(queries[-1])
        if target.protocol == "scsi":
            sense = [item for item in sources if Path(item.argv[0]).name == "sg_requests" and
                     item.provenance.started_monotonic >= queries[-1].provenance.finished_monotonic]
            if sense:
                running, summary = scsi_sense_state(sense[-1])
                latest_object["_disktest_scsi_sense"] = {"running": running, "summary": summary}
        latest = selftest_state(latest_object, target.protocol)
        start = starts[0]
        ordered = [queries[0], start] + queries[1:]
        if any(previous.provenance.finished_monotonic > current.provenance.started_monotonic
               for previous, current in zip(ordered, ordered[1:])):
            raise CheckError("Firmware baseline, initiation and completion observations are out of sequence")
        requested = (start.argv[start.argv.index("-t") + 1] if "-t" in start.argv else
                     "short" if start.argv[start.argv.index("-s") + 1] == "1" else "long")
        if requested != key or start.returncode < 0 or start.returncode & 7:
            raise CheckError("Firmware initiation does not match the recorded completed test")
        record = latest[1]
        witnesses = [selftest_state(smart_response(item), target.protocol) for item in queries[1:-1]]
        if (latest[0] is not False or not record or not record[0] or record[1] != wanted or
                record == original[1] and not any(state[0] is True for state in witnesses)):
            raise CheckError("An old, active, wrong-kind or failed firmware entry cannot complete a new test")
        if details.get("record") != list(record):
            raise CheckError("Firmware completion summary differs from its native result")
    elif key == "prepare":
        child = details.get("child")
        creation = next((argv for argv in commands if Path(argv[0]).name == "parted" and "mkpart" in argv), None)
        if (not isinstance(child, dict) or not creation or
                type(child.get("start")) is not int or type(child.get("size")) is not int or
                child["start"] != int(creation[-2][:-1]) or child["size"] != int(creation[-1][:-1]) - child["start"] + 1 or
                not child.get("path") or not child.get("major_minor") or
                not any("mklabel" in argv for argv in commands) or not any(Path(argv[0]).name == "udevadm" for argv in commands)):
            raise CheckError("Metadata creation lacks the exact observed scratch topology")
    elif key == "filesystem":
        endpoint = details.get("endpoint")
        if (details.get("filesystem") != "ext4" or not isinstance(endpoint, str) or
                len(sources) != 4 or
                not any(Path(argv[0]).name in ("mkfs.ext4", "mke2fs") and argv[-1] == endpoint for argv in commands) or
                commands[-1] != ["e2fsck", "-f", "-n", endpoint]):
            raise CheckError("Filesystem completion needs creation, persistence and the unchanged read-only check")
        validate_range_completion("persist", 0, target.logical, sources[1:3],
            {"endpoint": endpoint, "parent_endpoint": details.get("parent_endpoint")}, target)
    elif key == "teardown":
        inspections = [item for item in sources if Path(item.argv[0]).name == "wipefs" and "--json" in item.argv]
        if (details != {"children": [], "signatures": []} or len(inspections) != 1 or
                parse_json(inspections[0]).get("signatures") != [] or
                not any(Path(argv[0]).name == "wipefs" and "--all" in argv for argv in commands) or
                not any(Path(argv[0]).name == "udevadm" for argv in commands)):
            raise CheckError("Cleanup needs empty observed topology and explicit empty signature evidence")
    elif key == "remove":
        if (details.get("instance_absent") is not True or details.get("diskseq") != target.diskseq or
                not isinstance(details.get("slot"), str) or not details["slot"]):
            raise CheckError("Detach completion needs the verified instance's absence and recorded slot")


def zero_command(target, size, device=None, config=None):
    if type(size) is not int or size <= 0 or size > 2 ** 63 - 1:
        raise CheckError("Zero-write size must be a positive exact bounded byte count")
    if device is not None and (block_geometry_reason(device) or size != device.size):
        raise CheckError("Zero-write range must equal the approved exposed geometry")
    command = ["dd", "if=/dev/zero", "of=" + target, "bs=4M",
            "iflag=fullblock,count_bytes", "count=%s" % size,
            "conv=fdatasync,nocreat", "status=progress"]
    if device is not None:
        command.append("oflag=direct")
    return command


def discard_command(target, device=None):
    if device is None:
        raise CheckError("Discard requires the approved geometry; an implicit whole-device range is not permitted")
    if block_geometry_reason(device) or device.size % 512:
        raise CheckError("Discard requires an exact Linux-exposed byte range")
    geometry = device.block_geometry
    capacity = geometry.get("discard_max_bytes")
    if capacity == 0:
        raise CheckError("Linux reports discard unsupported on this path")
    for name in ("discard_max_bytes", "discard_granularity", "discard_alignment"):
        value = geometry.get(name)
        if value is not None and (type(value) is not int or value < 0 or value > 2 ** 63 - 1):
            raise CheckError("Malformed discard capability: " + name)
    granularity = geometry.get("discard_granularity")
    alignment = geometry.get("discard_alignment")
    if granularity and (granularity % device.logical or device.size % granularity):
        raise CheckError("Whole-device discard does not fit the reported logical/granularity bounds; no outward rounding or partial deallocation is attempted")
    if alignment not in (None, 0):
        raise CheckError("Whole-device zero-offset discard cannot preserve the reported nonzero alignment; use the read test without discard")
    # blkdiscard uses byte offsets/lengths; the kernel splits requests at its
    # published limits. No force, secure, zeroout, format or native bypass.
    return ["blkdiscard", "--verbose", "--offset", "0", "--length", str(device.size), target]


def stop_command(device):
    return ["sg_start", "--readonly", "--stop", device.sg]


def kernel_interval_command(since, backend="journalctl"):
    if backend == "dmesg":
        return ["dmesg", "--since", since, "--time-format", "iso", "--color=never"]
    return ["journalctl", "--dmesg", "--since", since, "--no-pager", "-o", "short-iso"]


def detach_path(device):
    return str(Path(device.sys_path) / "device/delete")


def step_command_rows(device, config, key, policy=None):
    """Ordered preview rows; conditional/repeated/internal work stays explicit."""
    policy = policy or derive_policy(device, config)
    config = step_config(config, key)
    rows = []
    def add(argv, description, condition="", optional=False):
        rows.append(CommandRow(argv, description, condition, optional))
    def barriers(target):
        for argv in flush_commands(device, target, device.path):
            add(argv, "Flush this range and the device write cache")
    def diagnostics():
        for argv in diagnostic_commands(device):
            add(argv, "Collect native diagnostic evidence", "If the applicable utility is installed", True)
        if device.protocol == "nvme" and device.selftest_supported is False:
            add(None, "Do not request the NVMe self-test log: controller capability reports it unsupported")
    def samples(target, offset, length, mode):
        for argv, count in fio_commands(device, target, offset, length, mode, config):
            add(argv, ("Write then compare" if mode == "sample" else "Read and compare against zero")
                + " exactly %s bytes" % count)
            if mode == "sample":
                barriers(target)
    target, part = device.path, PLAN_SCRATCH_TARGET
    if key == "preflight":
        if policy.profile == "inventory":
            add(None, "Inventory only: collect available read-only evidence; no qualification lock, data pin or workload is acquired")
            return rows
        add(None, "Require confirmed work-order/intended-system checks, then verify tools, destructive authorization and audited target identity")
        if "fio" in required_tools(device, config, policy.profile):
            add(["fio", "--version"], "Verify this executable is Flexible I/O Tester")
        if policy.profile != "inventory":
            add(None, "Acquire the physical-device lock, then perform the fresh safety gate")
            add(smart_command(device), "Establish current health and autonomous-test state after the safety gate")
            add(None, "Pin the verified data node before workload commands")
    elif key in ("inventory", "baseline"):
        diagnostics()
    elif key in ("short", "long"):
        add(smart_command(device), "Read the current self-test state before deciding whether a start is permitted")
        if selftest_skip_reason(device, config):
            add(None, "Skip %s self-test: %s; retain that limitation in the conclusion" % (key, selftest_skip_reason(device, config)))
        else:
            add(selftest_command(device, key), "Start %s autonomous self-test" % key,
                "Only after idle state is established; no replacement of an active test")
            add(smart_command(device), "Poll and require a fresh matching successful result",
                "Repeated every %ss, up to %ss; identity/ownership and health rechecked each poll" %
                (config.poll_seconds, selftest_wait_seconds(device, config, key)))
    elif key == "prepare":
        for child in device.children:
            add(wipe_command(child.path), "Clear existing child signatures after the child is revalidated")
            barriers(child.path)
        add(None, "Close inherited child descriptors before replacing the parent partition table; revalidate observed children")
        start, size = scratch_layout(device, config.scratch_bytes)
        for argv in partition_commands(target, start, size):
            add(argv, "Create the approved GPT/scratch geometry; safety gate before each partition operation")
        for argv in partition_refresh_commands(target, config):
            add(argv, "Refresh partition discovery")
        add(None, "Accept exactly one scratch child at byte offset %s with length %s; bind it as %s" %
            (start, size, part))
    elif key == "front":
        _start, size = scratch_layout(device, config.scratch_bytes)
        length = min(config.sample_bytes, size) // device.logical * device.logical
        samples(part, 0, length, "sample")
    elif key == "filesystem":
        _start, size = scratch_layout(device, config.scratch_bytes)
        add(mkfs_command(part, config), "Create temporary ext4 metadata without discard")
        barriers(part)
        add(fsck_command(part), "Check the unmounted filesystem without repairs")
    elif key == "teardown":
        barriers(part)
        add(wipe_command(part), "Clear temporary child signatures before the parent table")
        barriers(part)
        add(None, "Close child descriptors, then revalidate before clearing the parent signatures")
        add(wipe_command(target), "Clear parent partition-table signatures")
        barriers(target)
        for argv in partition_refresh_commands(target, config):
            add(argv, "Refresh partition discovery; require no remaining children")
        add(wipe_command(target, True), "Require an explicit empty list of recognized parent signatures")
    elif key == "zero":
        add(zero_command(target, device.size, device, config), "Direct-write exactly %s exposed bytes as zeroes, then fdatasync; no overflow writes" % device.size)
        barriers(target)
    elif key == "compare":
        samples(target, 0, device.size, "compare")
    elif key == "tail":
        length = min(config.sample_bytes, device.size) // device.logical * device.logical
        samples(target, device.size - length, length, "sample")
    elif key == "read":
        for argv, length in read_commands(device, config, target, device.size):
            add(argv, "Read exactly %s exposed bytes" % length)
    elif key == "discard":
        add(discard_command(target, device), "Deallocate the explicit approved byte range after testing; no zeroout or native bypass")
        barriers(target)
    elif key == "post":
        add(smart_command(device), "Compare final health/error evidence with the baseline")
        diagnostics()
        add(kernel_interval_command(PLAN_KERNEL_SINCE, config.command_backends.get("kernel", "journalctl")), "Inspect kernel messages from this run",
            "Live runs only, when the selected kernel-log utility is available; unavailable evidence stays a limitation", True)
    elif key == "remove":
        barriers(target)
        if device.media == "hdd":
            add(stop_command(device), "Stop the mapped SCSI disk before approved removal")
        add(None, "Recheck disk sequence and close inherited data descriptors after completed flushes")
        add(None, "Internal operation: write exactly '1\\n' to %s, then wait for the established instance to disappear" %
            detach_path(device), "Only with a clean result, mapped local SCSI path, recorded slot and explicit hotplug confirmation")
    else:
        raise CheckError("No command preview for unknown stage: " + key)
    return rows


def command_plan(device, config, policy, steps=None):
    # Command rows share one detached base during this single synchronous projection.
    config = step_config(config, None)
    stages = [PlanStage("preflight", "Final safety and tool checks", False,
                        step_command_rows(device, config, "preflight", policy))]
    for step in steps if steps is not None else build_plan(device, config, policy):
        rows = step_command_rows(device, config, step.key, policy)
        if step.condition == "host-coverage-incomplete":
            for row in rows:
                row.condition = "Only if no complete host read, persisted full write or comparison was recorded" + (
                    "; " + row.condition if row.condition else "")
        stages.append(PlanStage(step.key, step.title, step.mutation, rows))
    return stages


def _default_operation_keys(device, config, policy):
    """Procedure evidence before preferences, unavailable tools or skipped steps."""
    if policy.profile == "inventory":
        return {"inventory", "post"}
    keys = {"baseline", "post"}
    if config.self_test in ("short", "both") and device.selftest_supported is not False:
        keys.add("short")
    if config.self_test in ("long", "both") and device.selftest_supported is not False:
        keys.add("long")
    if policy.profile in ("metadata", "hdd", "ssd"):
        keys.update(("prepare", "filesystem", "teardown"))
    if policy.profile in ("hdd", "ssd"):
        keys.add("front")
    require_write = config.full_compare or config.full_write_required == "yes" or any(
        rule["effect"].get("require_full_write") for rule in config.policy_data.get("rules", [])
        if rule_matches(rule, device, config))
    zero_default = policy.profile == "hdd" and (
        "hpe" not in brand_flags(device, config.brand) or require_write or config.step_overrides.get("zero") == "on")
    if zero_default:
        keys.add("zero")
        if require_write:
            keys.add("compare")
    else:
        keys.add("read")
        if policy.profile in ("hdd", "ssd"):
            keys.add("tail")
    if config.full_read_required and "compare" not in keys:
        keys.add("read")
    for rule in config.policy_data.get("rules", []):
        if rule_matches(rule, device, config):
            effect = rule["effect"]
            if effect.get("require_full_read") and "compare" not in keys:
                keys.add("read")
            keys.update(effect.get("require_self_tests", ()))
    if config.discard:
        keys.add("discard")
    if config.remove != "none":
        keys.add("remove")
    return keys


def plan_requirements(device, config, policy=None):
    """Required operation keys do not disappear when a test is disabled."""
    policy = policy or derive_policy(device, config)
    keys = set(policy.required_keys or _default_operation_keys(device, config, policy))
    if policy.profile != "inventory" and device.selftest_supported is not False:
        keys.add("short")
    keys.update(key for key, state in config.step_overrides.items() if state == "on")
    return frozenset(keys)


def operation_tools(device, config, key):
    barrier = "nvme" if device.protocol == "nvme" else "sg_sync" if device.sg or device.protocol == "scsi" else "hdparm"
    spec = OPERATION_BY_KEY.get("baseline" if key == "inventory" else key)
    if spec is None:
        raise CheckError("No registered tool contract for operation " + str(key))
    backends = {"selftest-tool": "nvme" if device.protocol == "nvme" else "smartctl",
                "barrier-tool": barrier, "refresh-tool": config.command_backends.get("refresh", "partprobe"),
                "filesystem-tool": config.command_backends.get("mkfs", "mkfs.ext4"),
                "read-tool": config.command_backends.get("read", "dd")}
    return {backends.get(role, role) for role in spec.tool_roles}


def operation_states(device, config, policy=None):
    """Evaluate the same registry for selection, editing, preview and execution."""
    policy = policy or derive_policy(device, config)
    if policy.profile == "inventory":
        return [Step("inventory", "Collect supported identity, capacity and diagnostics", required=True),
                Step("post", "Report restrictions and observed health; no qualification", required=True)]
    defaults = _default_operation_keys(device, config, policy)
    required = plan_requirements(device, config, policy)
    selected = {key for key in defaults if config.step_overrides.get(key, "auto") != "off"}
    selected.update(key for key, value in config.step_overrides.items() if value == "on")
    # If a full write is deliberately disabled/unavailable, retain a useful full
    # read by default. The missing write evidence remains in required above.
    zero_missing = config.tool_snapshot is not None and any(
        not config.tool_snapshot.get(tool, False) for tool in operation_tools(device, config, "zero"))
    if policy.profile == "hdd" and ("zero" not in selected or zero_missing or "zero" in policy.blocked) and config.step_overrides.get("read") != "off":
        selected.add("read")
        if config.step_overrides.get("tail") != "off":
            selected.add("tail")
    # The fallback is part of the reviewed scope, not an unapproved operation
    # invented after a command fails. Explicit requests remain unconditional.
    conditional_long = (config.self_test == "short" and "long" not in required
        and config.step_overrides.get("long", "auto") == "auto"
        and device.selftest_supported is True)
    if conditional_long:
        selected.add("long")
    selected.update(("baseline", "post"))
    if "prepare" in selected:
        selected.add("teardown")
    rows = []
    for spec in OPERATIONS:
        state, reason = ("ON", "default" if spec.key in defaults else "selected") if spec.key in selected else ("OFF", "not selected")
        if spec.effect in ("metadata", "payload", "deallocate") and policy.profile == "read":
            state, reason = "PROHIBITED", "read-only scope"
        elif spec.effect in ("payload", "deallocate") and policy.profile == "metadata":
            state, reason = "PROHIBITED", "payload/discard restriction"
        elif spec.key in ("zero", "compare") and policy.profile != "hdd":
            state, reason = "PROHIBITED", "full zero-write is outside this drive's permitted procedure"
        elif spec.key == "tail" and policy.profile not in ("hdd", "ssd"):
            state, reason = "OFF", "tail sample is outside this drive's permitted procedure"
        elif spec.key == "discard" and policy.profile != "ssd":
            state, reason = "PROHIBITED", "discard is only available for an eligible SSD"
        if spec.key in ("short", "long") and selftest_skip_reason(device, config):
            state, reason = "UNSUPPORTED", selftest_skip_reason(device, config)
        if spec.key in policy.blocked:
            state, reason = "BLOCKED", policy.blocked[spec.key]
        if state == "ON" and spec.key == "discard" and device.block_geometry.get("discard_max_bytes") == 0:
            state, reason = "UNSUPPORTED", "Linux reports no discard support on this path; no native bypass"
        if state == "ON" and spec.key in ("prepare", "filesystem"):
            try:
                scratch_layout(device, step_config(config, spec.key).scratch_bytes)
                if device.logical > min(65536, os.sysconf("SC_PAGE_SIZE")):
                    raise CheckError("ext4 backend has no validated block-size path on this host")
            except CheckError as exc:
                state, reason = "UNSUPPORTED", str(exc)
        if state == "ON" and config.tool_snapshot is not None:
            missing = sorted(tool for tool in operation_tools(device, config, spec.key) if not config.tool_snapshot.get(tool, False))
            if missing:
                state, reason = "UNSUPPORTED", "missing tools: " + ", ".join(missing)
        rows.append(Step(spec.key, spec.title, spec.effect in ("metadata", "payload", "deallocate", "detach"),
                         spec.key in required, spec.effect, spec.dependencies, state, reason, spec.handler or spec.key))
        if spec.key == "long" and conditional_long and state == "ON":
            rows[-1].condition = "host-coverage-incomplete"
            rows[-1].title = "Extended self-test if no full host pass completes"
            rows[-1].reason = "reviewed fallback; omitted after a complete host read, persisted write or comparison"
    by_key = {row.key: row for row in rows}
    prepare = by_key["prepare"]
    # Cleanup is not an optional independent operation once metadata creation
    # is in the approved plan. Do not start creation without cleanup tools.
    if prepare.state == "ON" and by_key["teardown"].state == "UNSUPPORTED":
        prepare.state, prepare.reason = "UNSUPPORTED", "required cleanup is unavailable: " + by_key["teardown"].reason
    if prepare.state == "ON":
        by_key["teardown"].state, by_key["teardown"].reason = "ON", "required cleanup after temporary metadata"
        for key in ("zero", "compare", "tail", "discard", "remove"):
            by_key[key].depends_on += ("teardown",)
    for row in rows:
        if row.state == "ON":
            missing = [key for key in row.depends_on if by_key[key].state != "ON"]
            if missing:
                row.state, row.reason = "OFF", "requires " + ", ".join(missing)
    return rows


def build_plan(device, config, policy=None):
    return [row for row in operation_states(device, config, policy) if row.state == "ON"]


def plan_fingerprint(device, config, policy=None, steps=None):
    """Approval binds facts, policy, effects, parameters, backends and exact argv."""
    policy = policy or derive_policy(device, config)
    steps = build_plan(device, config, policy) if steps is None else steps
    material = {
        "version": VERSION, "identity": device.identity(), "scope": device.lock_key(),
        "geometry": device.block_geometry, "native_capacity": device.native_capacity,
        "diagnostic_gap": device.diagnostic_gap,
        "policy": config.policy_digest, "profile": policy.profile,
        "exceptions": config.exceptions, "blocked": policy.blocked,
        "acceptance_gaps": policy.acceptance_gaps,
        "requirements": sorted(plan_requirements(device, config, policy)),
        "steps": [dataclasses.asdict(step) for step in steps],
        "parameters": {name: getattr(config, name) for name in (
            "sample_bytes", "scratch_bytes", "self_test", "timeout", "selftest_timeout", "poll_seconds",
            "max_temperature", "recovery", "retries", "read_engine", "read_depth", "discard", "remove",
            "watch_seconds", "stall_seconds", "cooldown_seconds",
            "brand", "platform", "target_system", "part_number", "full_read_required", "full_compare")},
        "overrides": config.step_overrides, "step_parameters": config.step_parameters,
        "backends": config.command_backends, "tool_features": config.tool_features,
        "commands": [[row.argv for row in stage.rows] for stage in command_plan(device, config, policy, steps)],
    }
    return hashlib.sha256(json.dumps(material, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")).hexdigest()


def approve_plan(device, config, policy=None, steps=None):
    # Expiry applies to starting a new reviewed run. A long-running, already
    # authorized operation must still be able to finish its exact tail/flush.
    # This in-memory activation is PID/UID/target/plan-bound and cleared at exit;
    # it is never a persisted exception or permission to resume after a crash.
    config._exception_activation = {}
    if config.exceptions:
        candidates = {item.code: item for item in exception_candidates(device, config)}
        for record in config.exceptions:
            code = record.get("code") if isinstance(record, dict) else None
            if code not in candidates or not validate_exception(device, config, candidates[code]):
                raise CheckError("Exception is expired, changed or no longer applicable; review and confirm it again before Start")
    config.approved_plan_digest = plan_fingerprint(device, config, policy, steps)
    if config.exceptions:
        config._exception_activation = {"pid": os.getpid(), "uid": os.getuid(),
            "binding": _exception_binding(device, config), "plan_digest": config.approved_plan_digest,
            "records_digest": hashlib.sha256(json.dumps(config.exceptions, sort_keys=True,
                separators=(",", ":"), ensure_ascii=True).encode("utf-8")).hexdigest(),
            "codes": [record["code"] for record in config.exceptions]}
    return config.approved_plan_digest


def validate_approved_plan(device, config, policy=None, steps=None):
    if config.approved_plan_digest and config.approved_plan_digest != plan_fingerprint(device, config, policy, steps):
        raise AuthorityConflict("The approved procedure changed; stop and review a new plan before any further operation")
    return True


def readable_bytes(value):
    for unit, divisor in (("TiB", 1024 ** 4), ("GiB", GIB), ("MiB", MIB), ("KiB", 1024)):
        if value >= divisor:
            return "%s %s" % (format(value / divisor, ".2f").rstrip("0").rstrip("."), unit)
    return "%s bytes" % value


def health_lines(health):
    lines = []
    if health.get("passed") is True and not health.get("critical_warning", 0):
        lines.append("Overall health: device reports passed")
    elif health.get("passed") is False or health.get("critical_warning", 0):
        lines.append("Overall health: a current warning/failure is reported")
    elif "critical_warning" in health:
        lines.append("NVMe critical warning: %s" % health["critical_warning"])
    else:
        lines.append("Overall health: unavailable; this is not a healthy-drive result")
    labels = (("temperature", "Temperature", " C"), ("media_errors", "Media errors", ""),
              ("num_err_log_entries", "Error-log entries", ""), ("percentage_used", "Endurance used", "%"),
              ("available_spare", "Available spare", "%"), ("scsi_grown_defect_list", "Grown defects", ""),
              ("endurance_used", "SCSI endurance used", "%"),
              ("scsi_pending_defects", "Pending defects", ""),
              ("scsi_non_medium_errors", "Non-medium error count", ""))
    for key, title, suffix in labels:
        if key in health:
            lines.append("%s: %s%s" % (title, health[key], suffix))
    attrs = health.get("attributes", {})
    for key, title in (("5", "Reallocated sectors"), ("197", "Pending sectors"),
                       ("198", "Offline uncorrectable"), ("199", "Interface CRC errors")):
        if key in attrs:
            label = title if ata_counter_known(health, key) else "ATA %s raw (%s)" % (key, health.get("attribute_details", {}).get(key, {}).get("name", "meaning unverified"))
            lines.append("%s: %s" % (label, attrs[key]))
    for key, value in health.items():
        if key.startswith("scsi_uncorrected_"):
            lines.append("Uncorrected %s errors: %s" % (key[len("scsi_uncorrected_"):], value))
    if health.get("scsi_grown_defect_unknown"):
        lines.append("Grown-defect count: unknown (reported list length is not a defect count)")
    return lines


def record_usage_evidence(device, code, state, detail, source="Linux discovery", endpoint="", role=""):
    """Keep the independent restrictive gate and its typed presentation witness."""
    device.reasons.append(detail)
    device.usage_evidence.append(UsageEvidence(code, state, detail, source, endpoint, role))


def target_facts(device):
    """One detached explanation for cards, plans, reports and CLI output."""
    return assess_usage(device, admission_findings(device)), summarize_layout(device)


def print_device_card(device, ui):
    ui.section("Selected drive")
    ui.field("Device", device.path, role="strong")
    ui.field("Model", device.model or "not reported", role="strong")
    ui.field("Serial", device.serial or "not reported", role="strong")
    kind = "%s / %s / %s" % (device.media.upper(), device.protocol.upper(), device.transport.upper())
    if type(device.rpm) is int and device.rpm > 0:
        kind += " | %s rpm" % device.rpm
    ui.field("Type", kind)
    ui.field("Capacity", "%s (%s bytes)" % (readable_bytes(device.size), format(device.size, ",")), role="strong")
    ui.field("Sectors", "%s logical / %s physical bytes" % (device.logical, device.physical))
    ui.field("Firmware", device.firmware or "not reported", role="secondary")
    usage, layout = target_facts(device)
    ui.field("In use", usage.summary, role="danger" if usage.state == "active" else "warning" if usage.state == "unknown" else "secondary")
    if usage.roles:
        ui.field("System use", ", ".join(usage.roles), role="danger")
    for evidence in usage.evidence:
        ui.text(evidence.detail, "  ", role="warning")
    ui.field("Layout", layout.summary, role="warning" if layout.state != "unrecognized" else "secondary")
    ui.record("Target usage/layout: " + json.dumps({"usage": dataclasses.asdict(usage), "layout": dataclasses.asdict(layout)}, sort_keys=True) + "\n", "debug")
    ui.field("Self-tests", "already active - wait for its result" if device.selftest_active is True else "unsupported" if device.selftest_supported is False else "supported" if device.selftest_supported is True else device.selftest_source or "support not yet established")
    health = health_lines(device.health)
    summary = health[0][len("Overall health: "):] if health[0].startswith("Overall health: ") else health[0]
    ui.field("Health", summary, role="warning" if device.health.get("passed") is False or device.health.get("critical_warning", 0) else None)
    if len(health) > 1:
        ui.text(" | ".join(health[1:]), "  ", role="secondary")
    for note in device.identity_notes:
        ui.text(note, role="secondary")
    for note in getattr(device, "recovered_diagnostics", []):
        ui.text(note, role="recovery")
    for note in device.telemetry_limitations:
        ui.text("Review: " + note, role="warning")
    for line in protection_lines(device.protection):
        ui.text(line)
    for line in security_lines(getattr(device, "security", {})):
        ui.text(line, role="strong")
    if device.health.get("temperature_limit_note"):
        ui.text(device.health["temperature_limit_note"])


def plan_name(profile, device=None, steps=None, required_keys=None):
    if steps is not None:
        selected = {step.key for step in steps}
        if not selected.intersection(ACTIVE_OPERATIONS):
            profile = "inventory"
        elif profile == "hdd" and "zero" not in selected:
            if required_keys is not None and "zero" not in required_keys and {"front", "tail", "read"} <= selected:
                return "HDD procedure - verified samples and full read"
            return "HDD procedure - limited coverage"
        elif profile == "ssd" and not {"front", "tail", "read"} <= selected:
            return "SSD procedure - limited coverage"
    names = {"inventory": "Diagnostic information only",
             "read": "Full read and diagnostics within the permitted scope",
             "hdd": "HDD procedure - one full zero write with persistence",
             "ssd": "SSD procedure - verified sample writes and full read",
             "metadata": "Permitted metadata and full-read checks - no payload writes"}
    return names[profile]


def stage_description(step, device, config):
    config = step_config(config, step.key)
    scratch = readable_bytes(scratch_layout(device, config.scratch_bytes)[1]) if step.key in ("prepare", "front", "filesystem") else ""
    text = {
        "inventory": "Collect supported identity, capacity and health information.",
        "baseline": "Record starting health and supported native diagnostics.",
        "short": "Run a short internal drive self-test and wait for a fresh result.",
        "prepare": "Replace the partition table with GPT; create a temporary %s partition." % scratch,
        "front": "Write and read-verify up to %s in the temporary partition." % readable_bytes(config.sample_bytes),
        "filesystem": "Create ext4 without discard; check it unmounted without repairs.",
        "teardown": "Remove temporary filesystem signatures and partition table; verify cleanup.",
        "zero": "Write zeroes across %s (%s bytes)." % (readable_bytes(device.size), format(device.size, ",")),
        "compare": "Read the entire disk and verify that every exposed byte is zero.",
        "tail": "Write and read-verify up to %s at the end of the drive." % readable_bytes(config.sample_bytes),
        "read": "Read the entire exposed disk: %s (%s bytes)." % (readable_bytes(device.size), format(device.size, ",")),
        "long": "Run an extended internal drive self-test and wait for a fresh result.",
        "discard": "Discard the exposed SSD range after testing (contents no longer retained; not secure erase).",
        "post": "Check final health and errors; report completed coverage and result.",
        "remove": "Flush and detach the confirmed local SCSI target from the operating system.",
    }.get(step.key, step.title)
    if step.key in ("short", "long") and selftest_skip_reason(device, config):
        text = "Skip the %s self-test: %s." % (step.key, selftest_skip_reason(device, config))
    return text


def print_plan(device, config, policy, steps, ui, commands=False, proposal=False):
    ui.section("Proposed procedure (not yet approved)" if proposal else "Procedure for this drive")
    ui.field("Procedure", plan_name(policy.profile, device, steps, policy.required_keys), role="strong")
    ui.field("Target", "%s | %s | serial %s" % (device.path, device.model, device.serial), role="strong")
    usage, layout = target_facts(device)
    if usage.state != "inactive":
        ui.field("Current use", usage.summary, role="warning")
    if layout.state == "detected":
        ui.field("Existing layout", layout.summary, role="warning")
    if any(step.mutation for step in steps):
        ui.text("Erases existing partitions and data on this drive.", role="danger")
    else:
        ui.text("No host data writes are planned." if any(step.key in ("read", "short", "long") for step in steps) else "Information collection only. This will not qualify the disk.", role="strong")
    ui.field("Preserve", "Sector format, PI and security/encryption configuration", role="secondary")
    for reason in list(dict.fromkeys(policy.reasons + policy.limitations + policy.notes)):
        if proposal:
            reason = reason.replace("Authorized diagnostic exception: approved host tests may proceed",
                                    "If accepted: listed host tests may proceed").replace("Authorized exception", "Proposed exception")
        ui.text("Review: " + reason, role="warning")
    for i, step in enumerate(steps, 1):
        # Keep a required marker with its visible state and numbered action at
        # every width; a trailing marker can otherwise wrap onto its own line.
        state = "Conditional" if step.condition else "Required" if step.required else "Optional"
        ui.text("%2d. %s%s: %s" % (i, "* " if step.required else "", state, step.title),
                role="strong" if step.mutation else None)
        if step.condition == "host-coverage-incomplete":
            ui.text("Only if no complete host pass was recorded; missing host checks remain required.", "    ", role="secondary")
    ui.text("* Required evidence. Listed steps are planned, not yet verified. Conditional and optional steps do not replace missing requirements.", role="secondary")
    states = operation_states(device, config, policy)
    unavailable = [row for row in states if row.state != "ON" and row.required]
    grouped = {}
    for row in unavailable:
        grouped.setdefault((row.state, row.reason), []).append(row)
    for (state, reason), rows in grouped.items():
        if len(rows) == 1:
            ui.text("Required %s: %s - %s. Completion cannot PASS without it." % (rows[0].key, state, reason), role="warning")
        else:
            ui.text("Required steps not available: " + "; ".join(row.title for row in rows) + ".", role="warning")
            ui.text(state + ": " + reason + ". Missing required evidence prevents PASS.", role="warning")
    selected_keys = {step.key for step in steps}
    if policy.profile == "hdd":
        full_size = "%s (%s bytes)" % (readable_bytes(device.size), format(device.size, ","))
        if "compare" in selected_keys:
            coverage = "Full zero write and readback comparison: " + full_size
        elif "zero" in selected_keys:
            coverage = "Full zero write: %s; %s" % (full_size,
                "additional full read selected" if "read" in selected_keys else "full readback off")
        elif "read" in selected_keys:
            coverage = "Full logical read: %s; no full write selected" % full_size
        else:
            coverage = "No full-capacity pass selected"
        ui.field("Coverage", coverage, role="strong")
        if "zero" in selected_keys and "compare" not in selected_keys:
            ui.text("Written bytes count after persistence; a write is not read verification.", role="secondary")
    elif policy.profile == "ssd":
        ui.field("Coverage", "Requires verified samples + full read; not a full-capacity write.", role="strong")
    for row in states:
        if row.key in ("short", "long") and row.state == "UNSUPPORTED":
            ui.field("Self-test", "%s unsupported: %s" % (row.key, row.reason), role="warning")
    if "teardown" in selected_keys:
        ui.field("Finish", "No recognized partition/filesystem signatures" +
            ("; verified tail sample remains" if "tail" in selected_keys and "discard" not in selected_keys else ""))
    if "discard" in selected_keys:
        ui.text("Final discard releases SSD blocks; it is not secure erase.", role="warning")
    if device.telemetry_limitations:
        ui.text("Required telemetry gaps prevent PASS; optional unsupported reports do not establish a drive fault.", role="warning")
        if config.yes and any(step.mutation for step in steps) and not config.accept_optional_smart_gap:
            ui.text("Unattended approval also requires --accept-optional-smart-gap after reviewing this limitation.", role="warning")
    if policy.profile != "inventory":
        limit, reason = temperature_limit(device, config)
        ui.field("Temperature", "off; reported values are still recorded" if limit is None and config.max_temperature == 0 else
            ("stop at %.1f C — %s" % (limit, reason)) if limit is not None else reason,
            role="secondary" if limit is None else "strong")
        if config.job_check == "yes":
            ui.text("Work order confirmed for this procedure.", role="secondary")
    if config.platform != "generic-linux" or config.target_system or config.policy_file or brand_flags(device, config.brand) & {"emc", "sun"}:
        print_routing(device, config, ui)
    for record in getattr(config, "exceptions", []):
        ui.field("Proposed exception" if proposal else "Exception", "%s | %s | required evidence remains" %
                 (record.get("code", "recorded"), record.get("reference", "recorded")), role="warning")
    if commands:
        print_command_detail(device, config, policy, steps, ui)


def print_command_detail(device, config, policy, steps, ui):
    ui.section("Command detail - review before starting")
    ui.text("This preview shows the planned device path. At execution the program pins it to a verified /proc/self/fd/N descriptor and prints the actual argv before each operation. The temporary partition is verified after creation; it is not guessed.")
    ui.text("Identity/use/health checks remain active. Automatic bounded investigation is %s. Partial changes are not rolled back." % config.recovery)
    for kind in ("short", "long"):
        if any(step.key == kind for step in steps) and not selftest_skip_reason(device, config):
            ui.text(selftest_wait_description(device, config, kind))
    if config.max_temperature == 0:
        ui.text("Reported temperatures remain in health evidence and the final summary. No temperature-triggered cooling wait or workload stop; drive-reported health warnings remain visible.")
    else:
        ui.text("Temperature is checked at operation boundaries and during self-tests. Long data I/O uses a mapped live hwmon sensor when exposed; otherwise its temperature coverage is boundary-only.")
    if policy.profile != "inventory" and device.protocol == "scsi":
        ui.text("Additional current-state guard before treating SCSI as idle; it never supplies a completed-test verdict:")
        ui.command(scsi_sense_command(device), label="Planned current-state query")
    if device.telemetry_limitations:
        ui.text("Conditional core SMART query after the recognized optional extended-query failure; no failed write is retried:")
        ui.command(smart_command(device, core=True), label="Planned conditional query")
    stages = command_plan(device, config, policy, steps)
    for stage in stages:
        ui.section(stage.title)
        for row in stage.rows:
            if row.description:
                ui.text(row.description)
            if row.condition:
                ui.text("Condition: " + row.condition, role="warning")
            if row.argv:
                ui.command(row.argv, label="Planned command")
    ui.text("Repeated identity/use/health discovery is additional read-only work. --output debug shows those commands and their machine responses too.", role="secondary")


def human_error(reason):
    replacements = {
        "Cannot inspect a visible process mount namespace": "Cannot complete the in-use check for another process. Run with sudo; if already root, check host permissions/namespaces.",
        "Current health assessment is unavailable or malformed": "Could not read a valid current health result. This is an access/tool/evidence problem until diagnosed, not a media-failure verdict.",
        "One or more health/identity commands failed; inspect before active qualification": "SMART returned an unresolved command error. Status 4 can mean an unsupported query, a command failure or a checksum problem; the native diagnostic below must establish which. It is not a disk-failure verdict by itself.",
    }
    return replacements.get(reason, reason)


def show_blocked(device, config, policy, ui, probe=None):
    ui.section("Available diagnostics and testing restrictions", role="warning")
    for reason in list(dict.fromkeys(policy.reasons)):
        ui.text("- " + human_error(reason), role="warning")
    diagnostic_shown = bool(probe and hasattr(probe.runner, "show_diagnostics") and probe.runner.show_diagnostics())
    if probe and not diagnostic_shown:
        data = getattr(probe, "last_smart", {})
        metadata = data.get("smartctl", {}) if isinstance(data, dict) else {}
        messages = metadata.get("messages", []) if isinstance(metadata, dict) else []
        if isinstance(messages, list):
            for message in messages:
                if isinstance(message, dict) and isinstance(message.get("string"), str):
                    ui.text("smartctl: " + message["string"])
    ui.text("No workload, format, write, discard or removal has started. No disk pass/fail verdict is established.", role="strong")
    if config.platform != "generic-linux" or config.target_system or brand_flags(device, config.brand) & {"emc", "sun"}:
        print_routing(device, config, ui)


def parse_exception_request(text):
    """Explicit, per-invocation authority input; never loaded from preferences."""
    if not isinstance(text, str) or len(text.encode("utf-8")) > 8192:
        raise argparse.ArgumentTypeError("Exception must be a bounded JSON object")
    try:
        value = parse_json(CommandResult(["exception-input"], 0, text))
    except CheckError as exc:
        raise argparse.ArgumentTypeError(str(exc))
    expected = {"code", "reference", "reason", "acknowledge", "confirmation"}
    if set(value) != expected or value.get("acknowledge") is not True:
        raise argparse.ArgumentTypeError("Exception requires code, reference, reason, acknowledge:true and exact confirmation")
    for name in expected - {"acknowledge"}:
        if not isinstance(value[name], str) or not value[name].strip() or len(value[name]) > 2000 or any(ord(c) < 32 or ord(c) == 127 for c in value[name]):
            raise argparse.ArgumentTypeError("Exception " + name + " must be bounded nonempty text without controls")
    return value


def exception_preview(device, config, policy=None, plan=None):
    """Build a detached proposal; only an explicit Yes may adopt its authority.

    Commands, help and settings inspection never alter the live configuration.
    The proposal uses the same admission/operation gates as actual execution.
    """
    candidates = [item for item in exception_candidates(device, config)
                  if not validate_exception(device, config, item)]
    if not candidates:
        return None
    policy = policy or derive_policy(device, config)
    plan = build_plan(device, config, policy) if plan is None else plan
    proposed = copy.deepcopy(config)
    proposed.allow_destructive = False
    for finding in candidates:
        grant_exception(device, proposed, finding.code, confirmed_risk=True,
                        confirmation="yes", confirmation_method="yes-no")
    new_policy = derive_policy(device, proposed)
    new_plan = build_plan(device, proposed, new_policy)
    old_keys, new_keys = {step.key for step in plan}, {step.key for step in new_plan}
    added = [step for step in new_plan if step.key not in old_keys]
    removed = [step for step in plan if step.key not in new_keys]
    if not added:
        return None  # Already-safe selected work does not need an exception.
    return {"config": proposed, "policy": new_policy, "plan": new_plan,
            "findings": candidates, "added": added, "removed": removed,
            "source_binding": _exception_binding(device, config),
            "source_fingerprint": plan_fingerprint(device, config, policy, plan),
            "fingerprint": plan_fingerprint(device, proposed, new_policy, new_plan)}


def exception_change_text(steps, device):
    """Summarize actual selected changes without repeating the complete plan."""
    keys, parts = {step.key for step in steps}, []
    groups = (({"prepare", "filesystem", "teardown"}, "partition/filesystem test + cleanup"),
              ({"front", "tail"}, "front/tail sample writes + comparison"))
    for members, label in groups:
        if members <= keys:
            parts.append(label)
            keys -= members
    for step in steps:
        if step.key in keys:
            labels = {"zero": "full zero write (%s)" % readable_bytes(device.size),
                      "front": "front sample write + comparison", "tail": "tail sample write + comparison",
                      "read": "full logical read", "compare": "full readback comparison"}
            parts.append(labels.get(step.key, step.title[:1].lower() + step.title[1:]))
    return "; ".join(parts)


def print_exception_review(device, preview, ui):
    ui.section("Scoped continuation", role="warning")
    for finding in preview["findings"]:
        if finding.code == DIAGNOSTIC_EXCEPTION:
            ui.field("Issue", "Required SMART evidence is missing; health cannot be verified.", role="warning")
        else:
            ui.field("Issue", "Inactive storage-member metadata may contain retained data; changes need permission.", role="warning")
    ui.field("Adds", exception_change_text(preview["added"], device), role="strong")
    if preview["removed"]:
        ui.field("Omits", exception_change_text(preview["removed"], device), role="warning")
    if any(item.code == DIAGNOSTIC_EXCEPTION for item in preview["findings"]):
        ui.field("Result", "Missing health evidence still prevents PASS. Self-tests, discard and removal stay blocked.", role="warning")
    else:
        ui.field("Result", "Required tests and all other safety checks still apply.")
    ui.field("Target", "%s | %s" % (device.path, device.serial or device.wwn), role="strong")
    if any(step.mutation for step in preview["plan"]):
        ui.field("Data", "Erases existing partitions and data on this drive.", role="danger")


def accept_exception_preview(device, config, preview, ui, answer="no"):
    """Adopt exactly the reviewed proposal after the caller receives Yes."""
    if answer != "yes":
        raise CheckError("Scoped continuation requires an explicit Yes to the displayed changes")
    proposed = preview["config"]
    if (preview["source_binding"] != _exception_binding(device, config)
            or preview["source_fingerprint"] != plan_fingerprint(device, config)
            or preview["fingerprint"] != plan_fingerprint(device, proposed)):
        raise CheckError("The scoped proposal changed; review it again before continuing")
    if preview["policy"].profile != "inventory" and config.job_check != "yes":
        raise CheckError("Work-order checks must be complete before scoped continuation")
    proposed.job_check = config.job_check
    proposed.audited = config.audited
    proposed.allow_destructive = bool(proposed.audited and any(step.mutation for step in preview["plan"]))
    if device.telemetry_limitations and preview["policy"].profile != "inventory":
        proposed.accept_optional_smart_gap = True
    # Expiry, original diagnostic health and current eligibility are rechecked
    # before this proposal becomes execution authority or a logged attestation.
    approve_plan(device, proposed, preview["policy"], preview["plan"])
    new_codes = {item.code for item in preview["findings"]}
    for record in proposed.exceptions:
        if record["code"] in new_codes:
            ui.record("Scoped exception: " + json.dumps(record, sort_keys=True) + "\n", "debug")
    return proposed


def exceptions_menu(device, config, ui):
    """Review scope without a selection menu or a second authorization prompt."""
    preview = exception_preview(device, config)
    if preview:
        print_exception_review(device, preview, ui)
    else:
        ui.text("No eligible exception changes this plan. Already-permitted reads need no override; identity, active-use, security and OEM restrictions still apply.", role="warning")
    return config


def investigate_setup(device, config, probe, ui):
    """Bounded fresh discovery under the existing leases; no repair or workload."""
    controller = recovery_controller(probe.runner, config)
    route = controller.route("setup-investigation", target_epoch=repr(device.identity()),
        reason="Recheck this setup with bounded optional observations; existing approval remains invalidated.")
    refusal = controller.available(route)
    if refusal:
        raise RecoveryDenied(refusal)
    # Selecting Investigate is the explicit decision. It does not override
    # Stop/zero/exhaustion, and Ask does not ask for the same action twice.
    route.decision = True
    controller.event(route, "accepted", mode="explicit-review-action")
    ui.section("Investigating current setup", role="recovery")
    ui.text("Rechecking identity, active use and supported diagnostics. No format, erase, unlock, reset or workload will be issued.")
    if isinstance(probe, Probe):
        with probe.recovery_observation(route):
            observed = probe.discover(device.path, verbose=True)
    else:
        with controller.context(route):
            observed = probe.discover(device.path, verbose=True)
    if observed.identity() != device.identity():
        raise IdentityConflict("Target identity or format changed during investigation; select and audit the device again")
    expect_identity(observed, config)
    config.approved_plan_digest = ""
    print_device_card(observed, ui)
    return observed


def suggested_brand(device):
    if device.vendor and device.vendor.upper() not in ("ATA", "NVME", "SCSI"):
        return device.vendor
    flags = brand_flags(device)
    if "hpe" in flags:
        return "HP/HPE"
    if "emc" in flags:
        return "EMC"
    if "sun" in flags:
        return "Sun"
    return "unknown"


def job_scope(config):
    """Facts and coverage certified by the work-order confirmation."""
    return tuple(getattr(config, name) for name in (
        "profile", "brand", "platform", "order_ref", "part_number", "order_reviewed",
        "part_match", "target_system", "system_match", "full_write_required", "policy_digest",
        "self_test", "sample_bytes", "scratch_bytes", "discard", "remove",
        "full_read_required", "full_compare", "read_engine", "read_depth")) + (
            json.dumps(config.step_overrides, sort_keys=True), json.dumps(config.step_parameters, sort_keys=True))


# Shared CLI/editor parameter metadata. Values are parsed by ordinary Python
# functions; configuration cannot provide executable expressions or commands.
PARAMETERS = {
    "sample_bytes": ("Maximum verified sample bytes", "size", None),
    "scratch_bytes": ("Temporary partition bytes", "scratch", None),
    "timeout": ("Workload deadline seconds (0 = automatic)", "seconds", None),
    "selftest_timeout": ("Self-test wait (auto or seconds)", "selftest", None),
    "poll_seconds": ("Self-test polling interval seconds", "positive", None),
    "read_engine": ("Full-read fio engine", "choice", ("auto", "psync", "libaio", "io_uring")),
    "read_depth": ("Read queue depth (0 = automatic, maximum 64)", "depth", None),
}

@dataclass(frozen=True)
class SettingSpec:
    """Code-owned typed input shared by CLI choices, preferences and editors.

    This schema describes selections, never approval or policy. Persistable
    fields are an explicit allowlist; adding a Config attribute cannot make it
    eligible for a preferences file by accident.
    """
    name: str
    label: str
    kind: str
    choices: Tuple[str, ...] = ()
    help_text: str = ""
    persistent: bool = False
    menu_label: str = ""


SETTING_SPECS = (
    SettingSpec("self_test", "Drive self-tests", "choice", ("short", "long", "both", "none"),
                "short runs a brief internal test and keeps a supported long test as a fallback if no full host pass completes; long and both always request the extended test. none disables self-tests. Unsupported tests are skipped explicitly."),
    SettingSpec("sample_bytes", "Maximum bytes per verified sample", "parameter", help_text=
                "Limits each small write/compare sample, not the full-disk read or HDD zero-write coverage. Use e.g. 1GiB."),
    SettingSpec("scratch_bytes", "Maximum temporary partition size", "parameter", help_text=
                "Contains temporary ext4 metadata and permitted samples. Existing disk layout is destroyed even for a small partition. Use e.g. 1GiB."),
    SettingSpec("read_engine", PARAMETERS["read_engine"][0], "parameter", PARAMETERS["read_engine"][2],
                "auto uses an available supported engine; psync uses depth 1. Per-step overrides are shown in the step editor.", True, "Read engine"),
    SettingSpec("read_depth", PARAMETERS["read_depth"][0], "parameter", help_text=
                "0 selects a conservative automatic depth; synchronous psync accepts only 0 or 1.", persistent=True, menu_label="Queue depth"),
    SettingSpec("timeout", PARAMETERS["timeout"][0], "parameter", help_text=
                "0 selects the automatic bound. A deadline never proves a worker exited or undoes a partial write.", menu_label="Workload deadline"),
    SettingSpec("selftest_timeout", "Self-test wait limit (auto or seconds)", "parameter", help_text=
                "auto uses the device estimate plus 50% and 30 minutes, at least 4 hours and at most 7 days. Explicit seconds are never silently extended.", menu_label="Self-test wait"),
    SettingSpec("poll_seconds", PARAMETERS["poll_seconds"][0], "parameter", help_text=
                "Interval between read-only self-test status queries; must be positive.", menu_label="Self-test polling"),
    SettingSpec("heartbeat", "Progress/status interval seconds", "positive", help_text=
                "Status reporting interval; must be positive. This does not change coverage.", persistent=True, menu_label="Status updates"),
    SettingSpec("watch_seconds", "Target observation interval seconds (1..60)", "watch", help_text=
                "Recheck target identity and current consumers during work. Accepted range: 1 through 60 seconds.", persistent=True, menu_label="Target/use checks"),
    SettingSpec("stall_seconds", "No byte progress limit seconds (0 disables)", "seconds", help_text=
                "Applies after a transfer reports bytes. Repeated messages are not progress; paused time is excluded.", persistent=True, menu_label="No-progress timeout"),
    SettingSpec("cooldown_seconds", "Total idle cooling budget seconds (0 disables waiting)", "seconds", help_text=
                "Wait only at safe boundaries while rechecking identity and health. Zero disables waiting, not the enabled threshold; never restarts a write.", persistent=True),
    SettingSpec("max_temperature", "Temperature safeguards (off, auto, or Celsius)", "temperature", help_text=
                "off records temperatures without temperature-triggered pauses or stops. auto enables 55C HDD / 70C SSD workshop limits, tightened by a lower reported trip threshold. A positive Celsius number sets your limit. These are workshop settings, not universal manufacturer ratings.", persistent=True),
    SettingSpec("recovery", "Read-only investigation after a failure", "choice", ("auto", "ask", "stop"),
                "auto uses bounded safe diagnostics and known equivalent alternatives; ask asks first; stop adds no investigation. Original evidence is retained. Ambiguous writes are never retried automatically.", True),
    SettingSpec("retries", "Additional read-only diagnostic attempts", "retries", help_text=
                "0 through 5 additional attempts for eligible transient diagnostics. This never authorizes a write retry.", persistent=True, menu_label="Diagnostic retries"),
    SettingSpec("audit_output", "Display detail", "choice", DISPLAY_LEVELS,
                "concise: summaries; normal: bounded native excerpts and results; verbose: complete human activity; debug: strict JSONL events. File log level is independent.", True),
    SettingSpec("log_level", "Log detail", "choice", LOG_LEVELS,
                "none disables activity files; concise/normal are declared summaries; verbose is complete human activity; debug is the same complete event scope as JSONL. Changes require a settled log segment.", True),
    SettingSpec("progress", "Progress display", "choice", ("auto", "plain"),
                "auto updates one row where supported and adapts to window changes; plain appends periodic lines for a permanent buffer.", True),
    SettingSpec("color", "Terminal colour", "choice", ("auto", "always", "never"),
                "auto uses colour only on a supported terminal and honours NO_COLOR. Text labels retain meaning without colour.", True),
    SettingSpec("input_mode", "Input mode", "choice", ("auto", "keyboard", "line"),
                "auto uses visible keyboard focus on a supported terminal; line uses labels followed by Enter. keyboard falls back to line input when terminal capabilities are unavailable. Colour does not control navigation.", True),
)
SETTING_BY_NAME = {spec.name: spec for spec in SETTING_SPECS}
PREFERENCE_CHOICES = {spec.name: spec.choices for spec in SETTING_SPECS
                      if spec.persistent and spec.kind == "choice"}


def setting_value(name, value):
    """Parse one selection without mutating Config or granting authority."""
    spec = SETTING_BY_NAME[name]
    if isinstance(value, bool):
        raise CheckError("A Boolean is not a numeric/choice setting")
    if spec.kind == "choice":
        if name in ("audit_output", "log_level") and isinstance(value, str):
            value = {"readable": "concise", "native": "verbose"}.get(value, value)
        if value not in spec.choices:
            raise CheckError("Choose " + ", ".join(spec.choices))
        return value
    if spec.kind == "parameter":
        return parameter_value(name, value)
    if spec.kind == "temperature":
        if type(value) not in (str, int, float):
            raise CheckError("Temperature preference must be off, auto or a positive Celsius number")
        return parse_temperature_limit(value)
    if spec.kind == "retries":
        if not re.fullmatch(r"[0-9]+", str(value)) or not 0 <= int(value) <= 5:
            raise CheckError("Diagnostic retries must be an integer from 0 through 5")
        return int(value)
    number = finite_number(value, spec.kind == "seconds")
    if spec.kind == "watch" and not 1 <= number <= 60:
        raise CheckError("Target observation interval must be from 1 through 60 seconds")
    return number


def validate_setting_canonical(name, value):
    """Validate an already parsed setting without normalizing its type or meaning.

    Input parsers may accept text such as ``auto`` or ``1GiB``. Internal config
    values must instead have their canonical types, with exact integer sizes.
    The same registered choices and numeric parsers own both boundaries.
    """
    spec = SETTING_BY_NAME[name]
    if spec.kind == "parameter":
        return validate_parameter_canonical(name, value)
    if spec.kind == "temperature":
        if value is None:
            return
        if type(value) not in (int, float):
            raise CheckError(name + " must be a finite nonnegative number or automatic")
        finite_number(value, True)
        return
    if spec.kind == "choice":
        if type(value) is not str or value not in spec.choices:
            raise CheckError(name + ": choose " + ", ".join(spec.choices))
        return
    if spec.kind == "retries":
        if type(value) is not int:
            raise CheckError(name + " must be an exact integer")
    elif type(value) not in (int, float):
        raise CheckError(name + " must be numeric seconds, not text or a Boolean")
    setting_value(name, value)


def setting_display(config, name):
    value = getattr(config, name)
    if name == "max_temperature":
        return temperature_setting(config)
    if name in ("sample_bytes", "scratch_bytes"):
        return readable_bytes(value)
    if name in ("timeout", "selftest_timeout", "read_depth") and not value:
        return "auto"
    if name in ("timeout", "selftest_timeout", "poll_seconds", "heartbeat", "watch_seconds", "stall_seconds", "cooldown_seconds"):
        return ("off" if name == "stall_seconds" else "no waiting") if not value else "%g s" % value
    return str(value)


def add_setting_argument(parser, name, flag=None, help_text=None, metavar=None):
    """Expose the same typed field without a second CLI choice/default map."""
    spec = SETTING_BY_NAME[name]
    def parse(text):
        try:
            return setting_value(name, text)
        except CheckError as exc:
            raise argparse.ArgumentTypeError(str(exc))
    options = {"dest": name, "default": getattr(Config(), name), "type": parse,
               "help": help_text or spec.help_text}
    if spec.choices:
        options["choices"] = spec.choices
    if metavar:
        options["metavar"] = metavar
    return parser.add_argument(flag or "--" + name.replace("_", "-"), **options)


def edit_setting(config, name, device, ui):
    """Validate a candidate before publishing it to the active configuration."""
    spec = SETTING_BY_NAME[name]
    default = setting_display(config, name)
    previous_scope = job_scope(config)
    previous_plan = plan_fingerprint(device, config)
    previous_value = getattr(config, name)
    if name not in ("max_temperature", "selftest_timeout"):
        default = str(getattr(config, name))
    elif name == "selftest_timeout" and config.selftest_timeout:
        default = str(config.selftest_timeout)
    def validated(text):
        value = setting_value(name, text)
        candidate = dataclasses.replace(config, **{name: value})
        validate_config(candidate, device)
        for key in candidate.step_parameters:
            validate_config(step_config(candidate, key), device)
        return value
    try:
        value = ui.question(spec.label, default, spec.choices or None,
                validator=validated, help_text=spec.help_text + " back cancels this edit.")
    except Back:
        ui.text("Setting unchanged.", role="secondary")
        return False
    setattr(config, name, value)
    if name == "audit_output":
        ui.output = config.audit_output
    elif name == "log_level" and ui.log is not None:
        ui.log.level = config.log_level
    elif name == "progress":
        ui.progress_mode = config.progress
    elif name == "color":
        ui.color_mode = config.color
    elif name == "input_mode":
        ui.input_mode = config.input_mode
    if previous_value != value:
        ui.text("Changed %s: %s → %s." % (spec.menu_label or spec.label, default, setting_display(config, name)), role="strong")
        invalidate_edited_approval(config, device, previous_scope, previous_plan, ui)
    return True


def invalidate_edited_approval(config, device, previous_scope, previous_plan, ui):
    """A setting edit may invalidate authority; it can never grant authority."""
    if plan_fingerprint(device, config) != previous_plan:
        config.allow_destructive = False
        config.approved_plan_digest = ""
    if job_scope(config) != previous_scope:
        config.job_check = "unknown"
        ui.text("Procedure changed. Review the updated plan and work-order checks before starting.", role="warning")


def settings_submenu(config, device, ui, title, names, parent_label="Options"):
    """Edit one advanced field at a time; Back returns one level."""
    focused = "0"
    while True:
        ui.section(title)
        for index, name in enumerate(names, 1):
            spec = SETTING_BY_NAME[name]
            ui.menu_item(index, spec.menu_label or spec.label, setting_display(config, name))
        ui.menu_item(0, "Back to " + parent_label)
        choice = ui.question("Advanced setting", "0", tuple(str(n) for n in range(len(names) + 1)),
            actions=(UIAction("0", "Back", "0"),) + tuple(UIAction(str(index), SETTING_BY_NAME[name].menu_label or SETTING_BY_NAME[name].label, str(index)) for index, name in enumerate(names, 1)),
            show_choices=False, back_value="0", focus=focused, help_text="Choose one field; ? at its question explains it. 0 or Back returns one level to " + parent_label + ". Enter selects the bracketed choice. No workload starts here.")
        if choice == "0":
            return
        edit_setting(config, names[int(choice) - 1], device, ui)
        focused = choice


def edit_boolean_setting(config, name, label, ui, hint="", help_text=""):
    """A local yes/no edit; back cancels this field without device reselection."""
    try:
        answer = ui.question(label, "yes" if getattr(config, name) else "no", ("yes", "no"),
            hint=hint, help_text=help_text or hint or "yes enables this setting; no disables it. back cancels this edit.")
    except Back:
        ui.text("Setting unchanged.", role="secondary")
        return False
    old = getattr(config, name)
    setattr(config, name, answer == "yes")
    if old != getattr(config, name):
        ui.text("Changed %s: %s → %s." % (label, "on" if old else "off", "on" if answer == "yes" else "off"), role="strong")
    return True


class PreferenceSelections(dict):
    """Validated values plus a visible semantic-migration obligation."""
    log_choice_required = False
    migration_notice = ''


def read_preferences_file(filename):
    """Read opt-in presentation/performance defaults; never authority or identity.

    Preferences are intentionally not site policy. Even a changed preference
    cannot persist a device, approval, skip, brand exception or destructive flag.
    """
    path = os.path.abspath(os.path.expanduser(filename))
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK)
    try:
        before = os.fstat(fd)
        if not stat.S_ISREG(before.st_mode) or before.st_size > 65536:
            raise CheckError("Preferences must be a regular UTF-8 JSON file of at most 64KiB")
        raw = b""
        while len(raw) <= 65536:
            part = os.read(fd, min(16384, 65537 - len(raw)))
            if not part:
                break
            raw += part
        after = os.fstat(fd)
        if len(raw) > 65536 or (before.st_size, before.st_mtime_ns, before.st_ctime_ns) != (after.st_size, after.st_mtime_ns, after.st_ctime_ns):
            raise CheckError("Preferences changed during reading or exceeded the size limit")
    finally:
        os.close(fd)
    try:
        document = parse_json(CommandResult(["preferences", path], 0, raw.decode("utf-8", "strict")))
    except UnicodeError as exc:
        raise CheckError("Preferences are not valid UTF-8: " + str(exc))
    if not isinstance(document, dict) or set(document) != {"schema_version", "preferences"} or type(document["schema_version"]) is not int or document["schema_version"] not in (1, 2):
        raise CheckError("Preferences require schema_version 1 (legacy) or 2 and a preferences object")
    values = document["preferences"]
    allowed = {spec.name for spec in SETTING_SPECS if spec.persistent}
    if not isinstance(values, dict) or set(values) - allowed:
        raise CheckError("Preferences may set only display/log detail, color, progress, recovery, timing, temperature safeguards, retries and read engine/depth; identity, approval and procedure skips are never persisted")
    parsed = PreferenceSelections()
    if document['schema_version'] == 1 and 'log_level' in values:
        parsed.log_choice_required = True
        parsed.migration_notice = ('Legacy preferences stored log detail separately from enablement. '
            'RC3 logging defaults on; select --log-level explicitly or choose the wizard level. '
            'Existing text debug files are never appended with JSONL.')
    for name, value in values.items():
        if document['schema_version'] == 1 and name in ('audit_output', 'log_level'):
            value = {'readable': 'concise', 'native': 'verbose'}.get(value, value)
        if name == "retries" and type(value) is not int:
            raise CheckError("Preference retries must be an integer from 0 through 5")
        parsed[name] = setting_value(name, value)
    return parsed, hashlib.sha256(raw).hexdigest(), path


def parameter_value(name, value):
    if name not in PARAMETERS:
        raise CheckError("Unknown parameter " + name)
    if isinstance(value, bool):
        raise CheckError("A Boolean is not a numeric/choice parameter")
    kind, choices = PARAMETERS[name][1:]
    if kind == "choice":
        if value not in choices:
            raise CheckError("Choose " + ", ".join(choices))
        return value
    if kind in ("size", "scratch"):
        parsed = parse_size(str(value))
        if kind == "scratch" and parsed < 32 * MIB:
            raise CheckError("Temporary ext4 partition must be at least 32MiB")
        return parsed
    if kind == "depth":
        if not re.fullmatch(r"[0-9]+", str(value)) or not 0 <= int(value) <= 64:
            raise CheckError("Queue depth must be an integer from 0 through 64")
        return int(value)
    if kind == "selftest":
        return 0.0 if type(value) in (int, float) and value == 0 else parse_selftest_timeout(value)
    return finite_number(value, kind == "seconds")


def validate_parameter_canonical(name, value):
    """Check the canonical side of a code-owned operation parameter."""
    if name not in PARAMETERS:
        raise CheckError("Unknown parameter " + name)
    kind, choices = PARAMETERS[name][1:]
    if kind == "choice":
        if type(value) is not str or value not in choices:
            raise CheckError(name + ": choose " + ", ".join(choices))
    elif kind in ("size", "scratch", "depth"):
        if type(value) is not int:
            raise CheckError(name + " must be an exact integer")
        parameter_value(name, value)
    else:
        if type(value) not in (int, float):
            raise CheckError(name + " must be numeric seconds, not text or a Boolean")
        parameter_value(name, value)


def step_config(config, key):
    """Resolve one operation into detached immutable settings and snapshots."""
    values = {}
    if key in ("prepare", "front", "filesystem", "teardown"):
        prepare = config.step_parameters.get("prepare", {})
        if "scratch_bytes" in prepare:
            values["scratch_bytes"] = prepare["scratch_bytes"]
    values.update(config.step_parameters.get(key, {}))
    if isinstance(config, EffectiveOperationSettings) and not values:
        return config
    fields = {item.name: getattr(config, item.name) for item in dataclasses.fields(Config)}
    fields.update(values)
    return EffectiveOperationSettings(**fields)


def parse_step_selection(value):
    parts = str(value).split("=", 1)
    if len(parts) != 2 or parts[0] not in OPERATION_BY_KEY or parts[1] not in ("on", "off", "auto"):
        raise argparse.ArgumentTypeError("Use STEP=on|off|auto; steps: " + ", ".join(OPERATION_BY_KEY))
    if parts[0] in ("baseline", "post", "teardown") and parts[1] == "off":
        raise argparse.ArgumentTypeError("Identity/final evidence and required cleanup cannot be disabled")
    if parts[0] == "remove" and parts[1] == "on":
        raise argparse.ArgumentTypeError("Removal requires --remove scsi plus confirmed slot/hotplug settings")
    return parts


def parse_step_parameter(value):
    match = re.fullmatch(r"([a-z]+)\.([a-z_]+)=(.+)", str(value))
    if not match or match[1] not in OPERATION_BY_KEY or match[2] not in OPERATION_BY_KEY[match[1]].parameters:
        raise argparse.ArgumentTypeError("Use STEP.PARAMETER=VALUE for a parameter shown by edit")
    try:
        return match[1], match[2], parameter_value(match[2], match[3])
    except (CheckError, argparse.ArgumentTypeError) as exc:
        raise argparse.ArgumentTypeError(str(exc))


def edit_steps(config, device, ui, parent_label="Review"):
    before = job_scope(config)
    focused = "0"
    while True:
        policy = derive_policy(device, config)
        ui.section(parent_label + " > Individual steps")
        rows = operation_states(device, config, policy)
        if policy.profile == "inventory":
            ui.text("The target currently permits diagnostic collection only. Resolve the displayed restriction; step settings cannot override it.")
            return config
        for index, row in enumerate(rows, 1):
            reason = row.reason if row.state in ("UNSUPPORTED", "PROHIBITED") or row.reason.startswith("requires") else ""
            ui.operation(index, row.state, row.title, row.required, reason)
        ui.text("* Required evidence. Turning a required test off leaves HOLD INCOMPLETE.", role="warning")
        ui.menu_item(0, "Back to " + parent_label)
        choice = ui.question("Step", "0", tuple(str(n) for n in range(len(rows) + 1)) + ("done",),
            actions=(UIAction("0", "Back", "0", ("done",)),) + tuple(UIAction(str(index), row.title, str(index)) for index, row in enumerate(rows, 1)),
            show_choices=False, back_value="0", focus=focused, help_text="Choose a numbered operation to edit its selection and parameters. 0, Back or done returns to " + parent_label + ". Enter selects the bracketed choice. Required evidence stays required when a stage is omitted.")
        if choice in ("0", "done"):
            if before != job_scope(config):
                config.job_check, config.allow_destructive, config.approved_plan_digest = "unknown", False, ""
            return config
        row = rows[int(choice) - 1]
        focused = choice
        spec = OPERATION_BY_KEY[row.key]
        if row.key == "remove":
            ui.text("Removal requires --remove scsi, --slot and --hotplug-confirmed before plan review. It cannot be enabled as an unbound step.")
            continue
        if row.state in ("PROHIBITED", "UNSUPPORTED"):
            ui.text(row.title + ": " + row.reason + ". A selection cannot bypass that boundary.", role="warning")
            continue
        locked = row.key in ("baseline", "post", "teardown")
        if locked:
            ui.text("This safety/evidence/cleanup operation follows its dependency and cannot be disabled independently.", role="strong")
        else:
            try:
                state = ui.question(row.key + " selection", config.step_overrides.get(row.key, "auto"), ("auto", "on", "off"),
                    hint="auto follows this drive's procedure. off omits the test but does not erase its required evidence. Dependencies are updated in the plan.")
            except Back:
                ui.text("Step selection unchanged.", role="secondary")
                continue
            old_state = config.step_overrides.get(row.key, "auto")
            config.step_overrides[row.key] = state
            if old_state != state:
                ui.text("Changed %s selection: %s → %s; required evidence is retained." % (row.key, old_state, state), role="strong")
            if row.key == "discard":
                config.discard = state == "on" if state != "auto" else config.discard
        if spec.parameters:
            name = ui.question("Parameter to adjust", "0", spec.parameters + ("0", "done"), back_value="0",
                actions=tuple(UIAction(name, name) for name in spec.parameters) + (UIAction("0", "Back", "0", ("done",)),))
            if name not in ("0", "done"):
                current = config.step_parameters.get(row.key, {}).get(name, getattr(config, name))
                shown = "auto" if name == "selftest_timeout" and not current else str(current)
                def validated_parameter(text):
                    value = parameter_value(name, text)
                    parameters = copy.deepcopy(config.step_parameters)
                    parameters.setdefault(row.key, {})[name] = value
                    candidate = dataclasses.replace(config, step_parameters=parameters)
                    validate_config(candidate, device)
                    validate_config(step_config(candidate, row.key), device)
                    return value
                try:
                    value = ui.question(PARAMETERS[name][0], shown, PARAMETERS[name][2], validator=validated_parameter)
                except Back:
                    ui.text("Step parameter unchanged.", role="secondary")
                    continue
                config.step_parameters.setdefault(row.key, {})[name] = value
                if value != current:
                    ui.text("Changed %s.%s: %s → %s." % (row.key, name, current, value), role="strong")
        validate_config(config, device)


@dataclass(frozen=True)
class UISetting:
    """A preference beside its evaluated effect and dependency, not authority."""
    key: str
    label: str
    preference: str
    effective: str
    reason: str = ""
    editable: bool = True


def settings_rows(config, device, ui):
    """Project the existing policy/operation states into three visible groups."""
    policy = derive_policy(device, config)
    states = {row.key: row for row in operation_states(device, config, policy)}
    selected = {key for key, row in states.items() if row.state == "ON"}
    read_settings = step_config(config, "read")
    without_read_preference = dataclasses.replace(config, full_read_required=False)
    base_required = set(derive_policy(device, without_read_preference).required_keys)
    fixed_read = device.media != "ssd" and "read" in base_required
    read_effective = ("Required by this procedure" if fixed_read else
        "read %s; compare %s" % ("on" if "read" in selected else "off", "on" if "compare" in selected else "off"))
    if device.media == "ssd":
        read_effective = "required read; engine %s; depth %s" % (read_settings.read_engine, read_settings.read_depth or "auto")
    tests = ", ".join(key + (" conditional" if states[key].condition else " selected")
                       for key in ("short", "long") if states[key].state == "ON") or "none currently available/selected"
    coverage = [
        UISetting("self_test", "Self-tests", config.self_test, tests),
        UISetting("sample_bytes", "Verified sample size", readable_bytes(config.sample_bytes),
                  readable_bytes(config.sample_bytes) + " maximum per sample", "Actual ranges are bounded by the evaluated device geometry."),
        UISetting("scratch_bytes", "Temporary partition", readable_bytes(config.scratch_bytes),
                  readable_bytes(config.scratch_bytes) + " maximum", "Existing partitions and data are still erased by metadata preparation."),
        UISetting("read", "Full-read performance" if device.media == "ssd" else "Full reads / comparison",
                  "additional read " + ("on" if config.full_read_required else "off"), read_effective,
                  "The effective procedure requires this read. It is not an optional No toggle." if fixed_read else "", not fixed_read),
    ]
    if policy.profile == "ssd":
        row = states["discard"]
        coverage.append(UISetting("discard", "Final SSD discard", "on" if config.discard else "off",
            "on" if row.state == "ON" else row.state.lower(), row.reason if row.state not in ("ON", "OFF") else "",
            row.state not in ("PROHIBITED", "BLOCKED", "UNSUPPORTED")))
    coverage.append(UISetting("steps", "Individual steps", "", "selections and parameters", "Omitting required work never removes the evidence requirement."))
    active = bool(ui.log and ui.log.active)
    return {
        "coverage": tuple(coverage),
        "behaviour": (
            UISetting("step", "Pause after stages", "on" if config.step else "off", "on" if config.step else "off"),
            UISetting("timing", "Timing / deadlines", "", "waits, polling and diagnostic limits"),
            UISetting("recovery", "Automatic investigation", config.recovery, config.recovery),
            UISetting("temperature", "Temperature safeguards", temperature_setting(config), temperature_setting(config))),
        "display": (
            UISetting("audit_output", "Display detail", config.audit_output, config.audit_output),
            UISetting("recording", "Activity log", config.log_level,
                      (config.log_level + ': ' + ui.log.path) if active else 'none; no activity file or automatic recovery companion',
                      'One independent choice: none, concise, normal, verbose or debug. Changing an active projection creates a new segment.'),
            UISetting("progress", "Progress display", config.progress, config.progress),
            UISetting("color", "Terminal colour", config.color, config.color),
            UISetting("input_mode", "Input mode", config.input_mode, config.input_mode),
            UISetting("report", "Qualification report", config.report_path or "off", config.report_path or "off; explicit retained-evidence export",
                      "An optional JSON file uses the same final assessment. It cannot recreate discarded native output or authorize a future run.")),
    }


def enable_recording(config, device, ui, runner):
    """Change the single log choice only at a settled, reviewable boundary."""
    if runner is None:
        ui.text('Logging can be configured once a target context is available; no file was created.')
        return
    if runner.active is not None or getattr(runner, 'blocked_reason', ''):
        raise CheckError('Logging cannot change while activity or custody is unresolved')
    old_log = ui.log
    try:
        selected = ui.question('Log level', config.log_level, LOG_LEVELS,
            help_text='Concise/normal are summaries; verbose/debug cover complete application events. A new segment cannot reconstruct earlier omitted history.')
        if selected == config.log_level and ((old_log is not None and old_log.active) or selected == 'none'):
            ui.text('Log choice unchanged.', role='secondary')
            return
        destination = None
        if selected != 'none':
            identity = log_operator_identity()
            proposed = default_log_destination(selected, identity, ui.events.session_id + '-%06d' % ui.events.sequence)
            destination = ui.question('New log destination', proposed,
                hint='A new exact path is required. Back preserves the existing log and settings; earlier files remain retained.')
    except Back:
        ui.text('Log choice unchanged.', role='secondary')
        return
    if old_log is not None and old_log.active:
        ui.event('journal.segment_change', {'old_path': old_log.path, 'old_level': old_log.level,
                 'new_level': selected, 'reason': 'explicit operator choice at settled boundary'})
        old_log.close()
        if not old_log.closed_cleanly:
            raise CheckError('Previous journal did not finalize; no new segment or work is permitted')
    ui.log = None
    if old_log is not None and old_log.path:
        ui.text('Previous segment saved: ' + old_log.path + '. Its earlier writes and coverage remain unchanged.')
    config.log_level, config.log_origin, config.log_explicit = selected, 'explicit settled-boundary choice', True
    config.log_path, config.log_setup_done, config.no_log = destination, False, selected == 'none'
    ui.log = EvidenceLog(level=selected)
    ui.event('journal.capture_boundary', {'meaning': 'Recording begins here; earlier discarded or filtered output is unavailable'})
    interactive = config.interactive
    config.interactive = False  # The exact level/path were just reviewed once.
    try:
        configure_logging(config, device, ui, runner)
    finally:
        config.interactive = interactive


def settings_group(config, device, ui, group, title, runner=None):
    """Snapshot indices resolve only to the rows actually displayed here."""
    parent = "Options > " + title
    focused_key = ""
    while True:
        rows = settings_rows(config, device, ui)[group]
        ui.section(parent)
        for index, row in enumerate(rows, 1):
            ui.menu_item(index, row.label, row.effective + (" [not editable]" if not row.editable else ""))
        ui.menu_item(0, "Back to Options")
        focus = next((str(index) for index, row in enumerate(rows, 1) if row.key == focused_key), "0")
        choice = ui.question("Setting", "0", tuple(str(index) for index in range(len(rows) + 1)),
            actions=(UIAction("0", "Back", "0"),) + tuple(UIAction(str(index), row.label, str(index)) for index, row in enumerate(rows, 1)),
            show_choices=False, back_value="0", focus=focus, help_text="Choose a visible row. 0 or Back returns to Options. Enter selects the bracketed choice. A disabled row explains its dependency; it cannot change required work.")
        if choice == "0":
            return
        row = rows[int(choice) - 1]
        focused_key = row.key
        if row.reason:
            ui.text(row.reason, role="strong" if not row.editable else None)
        if not row.editable:
            ui.text("No setting changed.")
            continue
        previous_scope, previous_plan = job_scope(config), plan_fingerprint(device, config)
        key = row.key
        if key in SETTING_BY_NAME:
            edit_setting(config, key, device, ui)
        elif key == "recording":
            enable_recording(config, device, ui, runner)
        elif key == "report":
            choose_report_destination(config, device, ui, runner)
        elif key == "discard":
            ui.text("Discard/TRIM tells an SSD that blocks are no longer needed. It is not a verification test or secure erase. Default off; if selected, it runs after verification under the current device and site requirements.")
            edit_boolean_setting(config, "discard", "Discard after testing", ui,
                help_text="yes sends discard/TRIM after verification and releases SSD blocks. It is not another verification test or secure erase. No leaves discard off.")
        elif key == "step":
            edit_boolean_setting(config, "step", "Pause after every completed stage", ui)
        elif key == "timing":
            settings_submenu(config, device, ui, parent + " > Timing", (
                "timeout", "selftest_timeout", "poll_seconds", "heartbeat", "watch_seconds", "stall_seconds", "retries"), parent)
        elif key == "steps":
            edit_steps(config, device, ui, parent)
        elif key == "read":
            if device.media == "ssd":
                settings_submenu(config, device, ui, parent + " > Full-read performance", ("read_engine", "read_depth"), parent)
            else:
                changed = edit_boolean_setting(config, "full_read_required", "Require an additional full logical read", ui,
                    hint="The current procedure's required work stays required. This preference can add a complete read pass.")
                if changed and derive_policy(device, config).profile == "hdd":
                    edit_boolean_setting(config, "full_compare", "Add full zero readback/comparison", ui)
        elif key == "temperature":
            changed = edit_setting(config, "max_temperature", device, ui)
            if changed and config.max_temperature != 0:
                edit_setting(config, "cooldown_seconds", device, ui)
        validate_config(config, device)
        if key not in SETTING_BY_NAME:
            invalidate_edited_approval(config, device, previous_scope, previous_plan, ui)


def settings_menu(config, device, ui, runner=None):
    """Three short groups and a visible Advanced view; no invisible indices."""
    focused = "0"
    while True:
        ui.section("Options")
        ui.menu_item(1, "Test coverage", "tests, ranges and required work")
        ui.menu_item(2, "Run behaviour", "pauses, timing and investigation")
        ui.menu_item(3, "Display and recording", "screen, input and optional evidence file")
        ui.menu_item("a", "Advanced", "individual steps and parameters")
        ui.menu_item(0, "Back to Review")
        choice = ui.question("Option group", "0", ("0", "1", "2", "3", "advanced"),
            actions=(UIAction("0", "Back", "0"), UIAction("1", "Test coverage", "1"), UIAction("2", "Run behaviour", "2"),
                     UIAction("3", "Display and recording", "3"), UIAction("advanced", "Advanced", "a")),
            show_choices=False, back_value="0", focus=focused, aliases={"a": "advanced", "coverage": "1", "behaviour": "2", "display": "3"},
            help_text="Open Test coverage, Run behaviour, or Display and recording. Advanced exposes per-step selections and parameters. 0 or Back returns to the pending Review without approving it. Enter selects the bracketed choice.")
        if choice == "0":
            return config
        focused = choice
        if choice == "advanced":
            edit_steps(config, device, ui, "Options > Advanced")
        else:
            group, title = {"1": ("coverage", "Test coverage"), "2": ("behaviour", "Run behaviour"),
                            "3": ("display", "Display and recording")}[choice]
            settings_group(config, device, ui, group, title, runner)



def target_inventory(runner, ui):
    """Compact internal snapshot, independent of external human LSBLK output.

    A row never proves eligibility. A chosen row is rediscovered and compared
    before ordinary physical-match, current-use and procedure review.
    """
    if runner.simulated:
        device = runner.device
        return [{"path": device.path, "model": device.model, "serial": device.serial,
                 "wwn": device.wwn, "size": device.size, "major_minor": device.major_minor,
                 "diskseq": device.diskseq, "transport": device.transport,
                 "use": "SYNTHETIC; no physical device access"}]
    columns = "NAME,KNAME,MAJ:MIN,TYPE,SIZE,MODEL,SERIAL,TRAN,RO,MOUNTPOINTS,WWN"
    with ui.inspection():
        result = runner.run(["lsblk", "--bytes", "--json", "--paths", "--output", columns],
                            timeout=15, display=False, announce=False)
    _raise_if_session_stopped(runner)
    if result.returncode or result.interrupted or result.timed_out or result.truncated:
        raise CheckError("Internal target list is unavailable or incomplete; use an exact path for fresh discovery")
    obj = parse_json(result)
    rows, seen = [], set()
    def walk(nodes):
        if not isinstance(nodes, list):
            raise CheckError("Internal inventory has a malformed device list")
        for node in nodes:
            if not isinstance(node, dict):
                raise CheckError("Internal inventory contains a non-object entry")
            children = node.get("children") or []
            walk(children)
            path, number = node.get("name"), node.get("maj:min")
            if node.get("type") != "disk" or number in seen:
                continue
            if (not isinstance(path, str) or not path.startswith("/dev/") or
                    not isinstance(number, str) or not re.fullmatch(r"[0-9]+:[0-9]+", number)):
                raise CheckError("Internal inventory lacks an exact block path/device number")
            size = exact_int(node.get("size"))
            if size is None and isinstance(node.get("size"), str) and node["size"].isdigit():
                size = int(node["size"])
            def mounted(item):
                values = item.get("mountpoints")
                return bool(isinstance(values, list) and any(value for value in values)) or any(mounted(child) for child in item.get("children") or [])
            use = "mounts reported; requires resolution" if mounted(node) else "no mounts reported; other use not yet audited"
            if node.get("ro") in (True, 1):
                use += "; read-only"
            seen.add(number)
            rows.append({"path": path, "major_minor": number, "size": size or 0,
                "model": str(node.get("model") or "").strip(), "serial": str(node.get("serial") or "").strip(),
                "wwn": str(node.get("wwn") or "").strip(), "transport": str(node.get("tran") or "unknown"),
                "diskseq": "", "use": use})
            if len(rows) > 256:
                raise CheckError("Internal inventory exceeds the bounded selector; use an exact path")
    walk(obj.get("blockdevices"))
    epochs = runner.local_io("Read internal selector instance identities", lambda: {
        row["major_minor"]: read_text(Path("/sys/dev/block") / row["major_minor"] / "diskseq") for row in rows})
    for row in rows:
        row["diskseq"] = epochs.get(row["major_minor"], "")
    return sorted(rows, key=lambda row: row["path"])


def select_target(config, runner, ui):
    """Return a path plus the displayed snapshot row, if an index was used."""
    try:
        rows = target_inventory(runner, ui)
    except Cancelled:
        raise
    except (CheckError, OSError, ValueError) as exc:
        _raise_if_session_stopped(runner)
        if getattr(runner, "blocked_reason", "") or ui.output_failed or ui.log_failed:
            raise
        ui.text(str(exc), role="warning")
        rows = []
    filtered = rows
    while True:
        ui.section("Select the physical drive")
        ui.text("This compact list is a snapshot. Match the physical label; the selected drive is checked again before approval.")
        shown = filtered[:12]
        for index, row in enumerate(shown, 1):
            ui.menu_item(index, row["path"] + " | " + (readable_bytes(row["size"]) if row["size"] else "capacity unknown"),
                         row["model"] + " | " + row["transport"])
            ui.text("ID: %s | %s" % (row["serial"] or row["wwn"] or "unknown", row["use"]), "      ")
        if len(filtered) > len(shown):
            ui.text("Only the first 12 matching rows are shown. Use filter TEXT or an exact path for the others.")
        if not shown:
            ui.text("No matching list entries. Direct path or stable-identifier entry remains available.")
        ui.text("Path or row number | filter TEXT | list | refresh | Help [?] | Quit [q]", role="strong")
        value = ui.question("Device", config.device, escape_value="stay",
            help_text="Enter a visible row number or an exact device/path such as sda or /dev/disk/by-id/.... filter TEXT narrows this snapshot; refresh obtains a new list. The program never infers the intended physical disk. q asks to quit.",
            validator=lambda text: text if text else (_ for _ in ()).throw(CheckError("Enter an exact device name or a visible row number; no drive is guessed")))
        lowered = value.lower()
        if lowered.startswith("filter "):
            needle = lowered[7:].strip()
            filtered = [row for row in rows if needle in " ".join(str(row.get(key, "")) for key in ("path", "model", "serial", "wwn", "transport")).lower()]
            continue
        if lowered in ("list", "all"):
            filtered = rows
            continue
        if lowered == "refresh":
            try:
                rows = filtered = target_inventory(runner, ui)
            except (CheckError, OSError, ValueError) as exc:
                _raise_if_session_stopped(runner)
                ui.text(str(exc), role="warning")
                rows = filtered = []
            continue
        if value.isdecimal():
            index = int(value)
            if not 1 <= index <= len(shown):
                ui.text("Choose a row number actually shown in this snapshot.")
                continue
            selected = copy.deepcopy(shown[index - 1])
            return selected["path"], selected
        return value, None


def check_target_selection(device, selected):
    if not selected:
        return
    for key in ("model", "serial", "wwn", "size", "major_minor", "diskseq"):
        expected = selected.get(key)
        if expected and getattr(device, key) != expected:
            raise IdentityConflict("Selected inventory row changed (%s). No work approved; refresh and select the physical drive again." % key)


def details_menu(device, config, policy, plan, ui):
    """Read-only projections; explicit investigation returns to the core path."""
    while True:
        ui.section("Details")
        rows = (("plan", "Procedure and required coverage"), ("commands", "Exact planned commands"),
                ("observations", "Collected identity and health"), ("investigate", "Request a read-only recheck"),
                ("exceptions", "Review available scoped exceptions"))
        for index, (_key, label) in enumerate(rows, 1):
            ui.menu_item(index, label)
        ui.menu_item(0, "Back to Review")
        choice = ui.question("Detail", "0", tuple(str(index) for index in range(len(rows) + 1)),
                             actions=(UIAction("0", "Back", "0"),) + tuple(UIAction(str(index), label, str(index)) for index, (_key, label) in enumerate(rows, 1)),
                             show_choices=False, back_value="0")
        if choice == "0":
            return "back"
        action = rows[int(choice) - 1][0]
        if action == "plan":
            print_plan(device, config, policy, plan, ui)
        elif action == "commands":
            print_command_detail(device, config, policy, plan, ui)
        elif action == "observations":
            ui.text("Previously collected observations; opening this view issues no device query.")
            print_device_card(device, ui)
            for key, label in (("path", "Exact path"), ("model", "Exact model"), ("serial", "Exact serial"), ("wwn", "Exact WWN")):
                value = getattr(device, key)
                if value:
                    ui.text(label + ":", role="strong")
                    ui.raw(safe_text(value) + "\n", category="display")
        else:
            return action


def expect_identity(device, config):
    for setting, observed in ((config.expect_serial, device.serial), (config.expect_id, device.unique_id()),
                              (config.expect_model, device.model), (config.expect_protocol, device.protocol),
                              (config.expect_transport, device.transport), (config.expect_media, device.media),
                              (config.expect_vendor, device.vendor), (config.expect_firmware, device.firmware)) :
        if setting and setting != observed:
            raise IdentityConflict("Audited expectation %r contradicts observed %r; no active testing authorized" % (setting, observed))
    for name, setting, observed in (("RPM", config.expect_rpm, device.rpm),
                                    ("logical sector", config.expect_logical, device.logical),
                                    ("physical sector", config.expect_physical, device.physical),
                                    ("capacity", config.expect_size, device.size)):
        if setting is not None and setting != observed:
            raise IdentityConflict("Audited %s %r contradicts observed %r" % (name, setting, observed))


def _selftest_state(obj, protocol):
    """Return running, newest result tuple, and human summary; unknown is never success."""
    if not isinstance(obj, dict):
        return None, None, "Malformed self-test object"
    def value(parent, name):
        item = parent.get(name, {}) if isinstance(parent, dict) else {}
        return exact_int(item.get("value")) if isinstance(item, dict) else None
    if protocol == "ata":
        raw = value(obj.get("ata_smart_data", {}).get("self_test", {}), "status")
        running = (raw >> 4 == 15) if raw is not None and raw <= 255 and (raw >> 4 <= 8 or raw >> 4 == 15) else None
        log = obj.get("ata_smart_self_test_log", {})
        table = log.get("standard", {}).get("table", []) or log.get("extended", {}).get("table", [])
        record = table[0] if isinstance(table, list) and table and isinstance(table[0], dict) else None
        if record is not None:
            status, kind = value(record, "status"), value(record, "type")
            valid = status is not None and status <= 255 and kind is not None
            good = status >> 4 == 0 if valid else None
            if not valid:
                return None, None, "Malformed ATA self-test record"
            return running, (good, kind, json.dumps(record, sort_keys=True)), str(record.get("status", {}).get("string", status))
        return running, None, "No parseable self-test log record"
    if protocol == "scsi":
        # REQUEST SENSE can report an active test while the newest log is still the OLD completed test.
        output = obj.get("smartctl", {}).get("output", [])
        native_running = isinstance(output, list) and any(
            re.search(r"Self-test execution status:.*\d+% of test remaining", str(line), re.I) for line in output)
        status_obj = obj.get("scsi_self_test_status", {})
        native_running = native_running or isinstance(status_obj, dict) and status_obj.get("in_progress") is True
        witness = obj.get("_disktest_scsi_sense", {})
        witness_running = witness.get("running") if isinstance(witness, dict) and type(witness.get("running")) is bool else None
        record = obj.get("scsi_self_test_0")
        if not isinstance(record, dict):
            return True if native_running else witness_running, None, "Active SCSI test" if native_running else "No previous self-test record; " + str(witness.get("summary", "current activity unknown"))
        status, kind = value(record, "result"), value(record, "code")
        if status is None or status > 15 or kind is None or 8 <= status <= 14:
            return True if native_running else None, None, "Malformed/reserved SCSI self-test state"
        active = native_running or status == 15 or record.get("self_test_in_progress") is True or witness_running is True
        running = True if active else witness_running
        return running, (status == 0, kind, json.dumps(record, sort_keys=True)), str(record.get("result", {}).get("string", status))
    if protocol == "nvme":
        log = obj.get("nvme_self_test_log", {})
        operation = value(log, "current_self_test_operation")
        running = operation != 0 if operation in (0, 1, 2, 14) else None
        table = log.get("table", [])
        record = table[0] if isinstance(table, list) and table and isinstance(table[0], dict) else None
        if record is not None:
            status, kind = value(record, "self_test_result"), value(record, "self_test_code")
            if status is None or status > 9 or kind not in (1, 2, 14):
                return None, None, "Malformed/reserved NVMe self-test result"
            return running, (status == 0, kind, json.dumps(record, sort_keys=True)), str(record.get("self_test_result", {}).get("string", status))
        return running, None, "No parseable NVMe self-test record"
    return None, None, "Unknown self-test protocol"


def selftest_state(obj, protocol):
    try:
        return _selftest_state(obj, protocol)
    except (AttributeError, TypeError, ValueError, IndexError):
        return None, None, "Malformed or unrecognized self-test telemetry"


def validate_smart_binding(device, obj):
    """Bind every standalone health response, including the final one, to this drive."""
    if not isinstance(obj, dict):
        raise CheckError("Fresh SMART response is not an object")
    command_set = obj.get("device", {})
    protocol = command_set.get("protocol") if isinstance(command_set, dict) else None
    if not isinstance(protocol, str) or protocol.strip().lower() != device.protocol:
        raise CheckError("Fresh SMART response has missing or changed command-set protocol")
    serial = obj.get("serial_number")
    wwn = smart_wwn(obj)
    serial_match = isinstance(serial, str) and bool(device.serial) and serial.strip() == device.serial
    wwn_match = bool(normalized_wwn(device.wwn)) and wwn == normalized_wwn(device.wwn)
    if not serial_match and not wwn_match:
        raise IdentityConflict("Fresh SMART identity cannot be bound to the approved serial or WWN")
    for key, expected in (("serial_number", device.serial), ("model_name", device.model),
                          ("product", device.model), ("vendor", device.vendor),
                          ("firmware_version", device.firmware), ("revision", device.firmware)):
        if key in obj and expected and (not isinstance(obj[key], str) or obj[key].strip() != expected):
            raise CheckError("Fresh SMART query reports a changed " + key)
    if wwn and device.wwn and wwn != (normalized_wwn(device.wwn) or device.wwn):
        raise CheckError("Fresh SMART query reports a changed WWN")
    capacity = obj.get("user_capacity", {})
    if not isinstance(capacity, dict):
        raise CheckError("Fresh SMART capacity is malformed")
    for label, value, expected, present in (
            ("capacity", capacity.get("bytes"), device.size, "bytes" in capacity),
            ("logical size", obj.get("logical_block_size"), device.logical, "logical_block_size" in obj),
            ("physical size", obj.get("physical_block_size"), device.physical, "physical_block_size" in obj)):
        if present and (exact_int(value) is None or value != expected):
            raise CheckError("Fresh SMART query reports changed/malformed " + label)
    for key, field_name in (("scsi_protection_type", "type"),
                            ("scsi_protection_interval_bytes_per_lb", "bytes_per_logical_block")):
        expected = device.protection.get(field_name)
        if expected is not None and (exact_int(obj.get(key)) is None or obj[key] != expected):
            raise CheckError("Fresh SMART query changed or omitted known protection information")
    compare_security(getattr(device, "security", {}), obj)


def native_selftest_result(obj):
    """Select the actual captured native test-log section; never rerun a test for display."""
    native = extract_smart_native(obj)
    if native is None:
        return ""
    lines = native.splitlines()
    start = next((i for i, line in enumerate(lines)
                  if re.search(r"(?:extended )?self.test log|self.test results", line, re.I)), None)
    if start is None:
        return ""
    end = start + 1
    while end < len(lines) and end - start < 64:
        if not lines[end].strip() and end > start + 2:
            break
        end += 1
    return "\n".join(lines[start:end]) + "\n"


def kernel_fault_line(line):
    """Recognize events, not kernel help text or ordinary counter labels."""
    if "\n" in line:
        return any(kernel_fault_line(part) for part in line.splitlines())
    if re.search(r"(?:echo\s+0\s*>\s*|disables? this message).*hung_task_timeout_secs|hung_task_timeout_secs.*(?:disables? this message|to disable)", line, re.I):
        return False
    if re.match(r"^\s*(?:No errors|Error counter log|Non-medium error count|.*(?:error|timeout) (?:count|limit|setting):\s*\d+\s*$)", line, re.I):
        return False
    return bool(re.search(r"\b(?:error|reset|timeout|timed out|failed|failure|blocked for more than)\b|DID_(?:TIME_OUT|ERROR|RESET)|Sense Key\s*:", line, re.I))


def kernel_event_scope(line, device):
    """Attribute explicit endpoints before shared topology; help text is not a fault."""
    if not kernel_fault_line(line) and "hung_task_timeout_secs" in line:
        return "boilerplate"
    def token(value):
        return bool(value and re.search(r"(?<![A-Za-z0-9_])" + re.escape(value) + r"(?![A-Za-z0-9_])", line))
    name = device.kname or Path(device.path).name
    partition = r"p[0-9]+" if device.protocol == "nvme" else r"[0-9]+"
    if name and re.search(r"(?<![A-Za-z0-9_])" + re.escape(name) + r"(?:" + partition + r")?(?![A-Za-z0-9_])", line):
        return "target"
    parts = Path(device.sys_path).parts
    if any(token(part) for part in parts if re.fullmatch(r"\d+:\d+:\d+:\d+", part)):
        return "target"
    shared = {Path(device.controller).name if device.controller else ""}
    shared.update(part for part in parts if re.fullmatch(r"(?:ata|host|nvme)\d+|[0-9a-fA-F]{4}:[0-9a-fA-F]{2}:[0-9a-fA-F]{2}\.[0-7]", part))
    # An isolated error on a named neighbour is not promoted to this target's
    # error merely because the message mentions the same HBA. Explicit
    # controller-wide resets remain shared evidence.
    other_endpoint = re.search(r"\b(?:sd[a-z]+[0-9]*|nvme[0-9]+n[0-9]+(?:p[0-9]+)?)\b", line)
    controller_wide = re.search(r"(?:controller|host|HBA).{0,30}(?:reset|failed|failure|offline)|(?:reset|resetting).{0,30}(?:controller|host|HBA)", line, re.I)
    if other_endpoint and not controller_wide:
        return "other"
    if any(token(part) for part in shared):
        return "shared"
    if other_endpoint or re.search(r"\b(?:host[0-9]+|ata[0-9]+|[0-9]+:[0-9]+:[0-9]+:[0-9]+|[0-9a-fA-F]{4}:[0-9a-fA-F]{2}:[0-9a-fA-F]{2}\.[0-7])\b", line):
        return "other"
    return "unattributed"


def kernel_records(text, boot_id="", start_us=None, structured=False):
    """Parse bounded journal evidence, preserving each multiline event atomically.

    Return events and limitations. Missing timestamps are never assigned the
    current time. Event-time identity is limited to the retained target epoch;
    live replacement detection invalidates that epoch in the executor.
    """
    records, gaps = [], []
    for line in text.splitlines():
        if not line.strip() or line.startswith("-- No entries --") or line.startswith("-- cursor:"):
            continue
        if not structured:
            records.append({"message": line, "cursor": "", "monotonic_us": None})
            continue
        try:
            row = strict_json_loads(line)
            if not isinstance(row, dict) or not isinstance(row.get("MESSAGE"), str):
                raise ValueError("message is not a text object")
            stamp = row.get("__MONOTONIC_TIMESTAMP", row.get("_MONOTONIC_TIMESTAMP"))
            if not isinstance(stamp, str) or not re.fullmatch(r"[0-9]{1,20}", stamp):
                raise ValueError("monotonic timestamp missing or malformed")
            stamp = int(stamp)
            if boot_id and row.get("_BOOT_ID") != boot_id:
                gaps.append("Kernel entry boot identity differs from this session; not attributed to the target")
                continue
            if start_us is not None and stamp < start_us:
                continue
            cursor = row.get("__CURSOR", "")
            if not isinstance(cursor, str):
                raise ValueError("journal cursor is malformed")
            records.append({"message": row["MESSAGE"], "cursor": cursor, "monotonic_us": stamp})
        except (ValueError, TypeError, CheckError, RecursionError) as exc:
            gaps.append("Kernel event could not be attributed: " + str(exc))
    return records, list(dict.fromkeys(gaps))


def health_comparison_rows(before, after, full=False):
    labels = (("passed", "Overall health"), ("temperature", "Temperature C"),
              ("critical_warning", "Critical warning"), ("media_errors", "Media errors"),
              ("num_err_log_entries", "Error-log entries"), ("percentage_used", "Wear used %"),
              ("available_spare", "Spare %"), ("scsi_grown_defect_list", "Grown defects"),
              ("scsi_grown_defect_unknown", "Grown count unknown"),
              ("scsi_grown_defect_bytes", "Grown-list bytes"),
              ("scsi_pending_defects", "Pending defects"),
              ("scsi_non_medium_errors", "Non-medium errors"),
              ("scsi_percentage_used_endurance_indicator", "SCSI wear used %"),
              ("endurance_used", "Normalized wear %"))
    rows = []
    for key, label in labels:
        if key not in before and key not in after:
            continue
        values = [before.get(key, "unavailable"), after.get(key, "unavailable")]
        if key == "passed":
            values = ["PASS" if value is True else "FAIL" if value is False else "unavailable" for value in values]
        rows.append((label, values[0], values[1]))
    for key in sorted(set(before) | set(after)):
        if key.startswith("scsi_uncorrected_"):
            rows.append(("Uncorrected " + key[len("scsi_uncorrected_"):], before.get(key, "unavailable"), after.get(key, "unavailable")))
    left, right = before.get("attributes", {}), after.get("attributes", {})
    important = {"5", "187", "188", "197", "198", "199"}
    for key in sorted(set(left) | set(right), key=lambda value: int(value)):
        if full or key in important or left.get(key) != right.get(key):
            rows.append(("ATA " + key + " raw", left.get(key, "unavailable"), right.get(key, "unavailable")))
    return rows


def verify_selected_log_backing(ui, device, simulated=False):
    """Selection can be rejected while a healthy invocation journal stays open."""
    log = getattr(ui, "log", None)
    if log is not None and log.active:
        log.validate_location(lambda fd, info: log_directory_guard(fd, info, device, simulated=simulated), selecting=True)


def checkpoint_log(ui, device=None, runner=None):
    log = getattr(ui, "log", None)
    if log is None or not log.active:
        return
    try:
        if device is not None:
            log.validate_location(lambda fd, st: log_directory_guard(fd, st, device, simulated=bool(runner and runner.simulated)))
        log.checkpoint()
    except (CheckError, OSError, ValueError) as exc:
        ui.log_failed = True
        ui.output_failed = True
        ui._fallback("AUDIT LOG FAILED: " + str(exc) + "; no later native command is permitted.\n")
        raise CheckError("Evidence log checkpoint/location failed: " + str(exc)) from exc


def validate_scratch_binding(expected, children):
    """A reviewed scratch range is an identity, not just a reusable node name."""
    if expected is None:
        return
    def binding(child):
        return (child.path, child.major_minor, child.start, child.size)
    if len(children) != 1 or binding(children[0]) != binding(expected):
        raise IdentityConflict("Scratch partition binding changed: expected the reviewed path, device number, start and length with no additional children")


def process_identity_evidence(process, descriptor=None):
    """Bounded attribution of an observed foreign opener; never authority.

    Vanished, reused or unreadable fields stay explicit. A name alone never
    identifies an owned worker and cannot authorize signalling a foreign PID.
    """
    process = Path(process)
    evidence = {"pid": int(process.name), "unreadable": [], "identity_stable": False}
    def read_fields():
        with open(process / 'stat', 'r', encoding='utf-8') as handle:
            raw = handle.read(8193)
        if len(raw) > 8192 or ')' not in raw:
            raise ValueError('Invalid process identity')
        fields = raw[raw.rfind(')') + 2:].split()
        if len(fields) < 20:
            raise ValueError('Incomplete process identity')
        return {"ppid": int(fields[1]), "pgid": int(fields[2]),
                "sid": int(fields[3]), "start_ticks": int(fields[19])}
    try:
        evidence.update(read_fields())
    except (OSError, ValueError, UnicodeError):
        evidence['unreadable'].append('process-stat')
    try:
        evidence['uid'] = process.stat().st_uid
    except OSError:
        evidence['unreadable'].append('uid')
    try:
        evidence['executable'] = safe_text(os.readlink(str(process / 'exe')))[:512]
    except OSError:
        evidence['unreadable'].append('executable')
    if descriptor is not None:
        evidence['fd'] = Path(descriptor).name
        try:
            evidence['endpoint'] = safe_text(os.readlink(str(descriptor)))[:512]
        except OSError:
            evidence['unreadable'].append('endpoint')
        try:
            with open(process / 'fdinfo' / evidence['fd'], 'r', encoding='ascii') as handle:
                raw = handle.read(8193)
            match = re.search(r'(?m)^flags:\s*([0-7]+)\s*$', raw)
            if len(raw) > 8192 or match is None:
                raise ValueError('Incomplete descriptor flags')
            evidence['fd_flags_octal'] = match.group(1)
        except (OSError, ValueError, UnicodeError):
            evidence['unreadable'].append('fd-flags')
    if 'start_ticks' in evidence:
        try:
            current = read_fields()
            evidence['identity_stable'] = current['start_ticks'] == evidence['start_ticks']
            if not evidence['identity_stable']:
                evidence['unreadable'].append('identity-changed-during-observation')
        except (OSError, ValueError, UnicodeError):
            evidence['unreadable'].append('identity-recheck')
    return evidence


def collect_target_state(device, pins=None, owned_pids=(), owned_pgid=None,
                         proc_root="/proc", sys_root="/sys", sensor_paths=(), expected_child=None):
    """One bounded worker observation; unrelated process/device churn is benign.

    Only target device numbers are compared. Namespace deduplication avoids
    rereading the usual shared mount table. A vanished foreign fd is a normal
    race; inaccessible persistent consumer evidence remains an explicit hold.
    The caller supervises this whole batch, including filesystem operations.
    """
    proc, sysfs = Path(proc_root), Path(sys_root)
    syspath = Path(device.sys_path)
    def required_text(path, stop_kind="observer-unavailable"):
        try:
            with open(path, "r", encoding="utf-8", errors="strict") as handle:
                value = handle.read(4 * MIB + 1)
            if len(value) > 4 * MIB:
                raise TargetStateStop("observer-unavailable", "Target observation exceeds its bounded input: " + str(path))
            return value.strip()
        except (OSError, UnicodeError) as exc:
            cause = stop_kind if isinstance(exc, OSError) and exc.errno in (errno.ENOENT, errno.ENODEV) else "observer-unavailable"
            raise TargetStateStop(cause, "Cannot establish current target state: %s: %s" % (path, exc), {"path": str(path), "errno": exc.errno if isinstance(exc, OSError) else None}) from exc
    if required_text(syspath / "dev", "device-unavailable") != device.major_minor:
        raise TargetStateStop("identity-changed", "Target device number changed during the operation")
    if device.diskseq and required_text(syspath / "diskseq", "device-unavailable") != device.diskseq:
        raise TargetStateStop("identity-changed", "Device disappeared or instance changed during the operation")
    for relative, expected, factor in (("size", device.size, 512),
                                       ("queue/logical_block_size", device.logical, 1),
                                       ("queue/physical_block_size", device.physical, 1)):
        raw = required_text(syspath / relative, "device-unavailable")
        if not raw.isdecimal() or int(raw) * factor != expected:
            raise TargetStateStop("geometry-changed", "Target geometry changed during the operation: " + relative, {"field": relative, "expected": expected, "observed": raw})
    for path, descriptor in (pins or {}).items():
        fd = int(str(descriptor).rsplit("/", 1)[-1])
        try:
            opened, named = os.fstat(fd), os.stat(path)
        except OSError as exc:
            raise TargetStateStop("device-unavailable", "Target descriptor or path became unavailable", {"path": path, "errno": exc.errno}) from exc
        if not stat.S_ISBLK(opened.st_mode) or not stat.S_ISBLK(named.st_mode) or named.st_rdev != opened.st_rdev:
            raise TargetStateStop("identity-changed", "Target descriptor binding changed during the operation")
    ids = {device.major_minor}
    observed_children = []
    # Observe current children: our own approved metadata operations can replace
    # old children. Mount/holder/open checks still cover newly appearing children.
    for child in syspath.iterdir():
        try:
            if (child / "partition").is_file():
                ident = required_text(child / "dev")
                if not re.fullmatch(r"\d+:\d+", ident):
                    raise TargetStateStop("observer-unavailable", "Current child device identity is malformed")
                ids.add(ident)
                if expected_child is not None:
                    start = required_text(child / "start")
                    size = required_text(child / "size")
                    if not re.fullmatch(r"[0-9]+", start) or not re.fullmatch(r"[0-9]+", size) or int(size) <= 0:
                        raise TargetStateStop("observer-unavailable", "Scratch partition geometry is unavailable or malformed")
                    # sysfs start/size are always in 512-byte units, independent
                    # of the drive's logical-sector length.
                    observed_children.append(Child(str(Path(expected_child.path).parent / child.name),
                                                   ident, int(start) * 512, int(size) * 512))
        except FileNotFoundError:
            continue
    if expected_child is not None:
        try:
            validate_scratch_binding(expected_child, observed_children)
        except CheckError as exc:
            raise TargetStateStop("identity-changed", str(exc)) from exc
        try:
            named = os.stat(expected_child.path)
        except OSError as exc:
            raise TargetStateStop("device-unavailable", "Scratch partition device node became unavailable") from exc
        number = "%s:%s" % (os.major(named.st_rdev), os.minor(named.st_rdev))
        if not stat.S_ISBLK(named.st_mode) or number != expected_child.major_minor:
            raise TargetStateStop("identity-changed", "Scratch partition device-node binding changed")
    for ident in ids:
        directory = sysfs / "dev/block" / ident / "holders"
        try:
            names = sorted(item.name for item in directory.iterdir())
            if names:
                raise TargetStateStop("target-holder", "A storage holder is using the target during the operation", {"device_number": ident, "holders": names[:64]})
        except OSError as exc:
            raise TargetStateStop("observer-unavailable", "Target holder state is unavailable: " + str(exc)) from exc
    management_ids = set()
    for endpoint in dict.fromkeys(path for path in (device.sg, device.controller) if path and path != device.path):
        try:
            info = os.stat(endpoint)
        except OSError as exc:
            raise TargetStateStop("device-unavailable", "Target management endpoint became unavailable: %s: %s" % (endpoint, exc)) from exc
        if not stat.S_ISCHR(info.st_mode):
            raise TargetStateStop("identity-changed", "Target management endpoint is no longer a character device: " + endpoint)
        management_ids.add("%s:%s" % (os.major(info.st_rdev), os.minor(info.st_rdev)))
    skipped_pids = set(owned_pids) | {os.getpid()}
    seen_namespaces = set()
    processes = 0
    for process in proc.iterdir():
        if not process.name.isdecimal():
            continue
        processes += 1
        if processes > 65536:
            raise TargetStateStop("observer-unavailable", "Consumer inventory exceeds the bounded process limit")
        try:
            namespace = (process / "ns/mnt").stat()
            nsid = (namespace.st_dev, namespace.st_ino)
            if nsid not in seen_namespaces:
                # Read directly here so disappearance of the process is benign.
                with open(process / "mountinfo", "r", encoding="utf-8") as handle:
                    mounts = handle.read(4 * MIB + 1)
                if len(mounts) > 4 * MIB:
                    raise TargetStateStop("observer-unavailable", "Mount namespace inventory exceeds its bounded input")
                for line in mounts.splitlines():
                    fields = line.split()
                    separator = fields.index("-") if "-" in fields else -1
                    if (len(fields) < 10 or separator < 6 or len(fields) != separator + 4
                            or not fields[0].isdecimal() or not fields[1].isdecimal()
                            or not re.fullmatch(r"\d+:\d+", fields[2])
                            or not fields[3].startswith("/") or not fields[4].startswith("/")):
                        raise TargetStateStop("observer-unavailable", "Mount namespace evidence is malformed")
                    if fields[2] in ids:
                        raise TargetStateStop("target-mounted", "Target or child was mounted during the operation", {"device_number": fields[2], "mountpoint": safe_text(fields[4])[:512], "namespace_observer_pid": int(process.name)})
                seen_namespaces.add(nsid)
            pid = int(process.name)
            if pid in skipped_pids or owned_pgid is not None and os.getpgid(pid) == owned_pgid:
                continue
            for count, entry in enumerate((process / "fd").iterdir(), 1):
                if count > 65536:
                    raise TargetStateStop("observer-unavailable", "Consumer descriptor inventory exceeds its bounded input")
                try:
                    info = entry.stat()
                except (FileNotFoundError, ProcessLookupError):
                    continue
                if stat.S_ISBLK(info.st_mode) or stat.S_ISCHR(info.st_mode):
                    ident = "%s:%s" % (os.major(info.st_rdev), os.minor(info.st_rdev))
                    if (stat.S_ISBLK(info.st_mode) and ident in ids or
                            stat.S_ISCHR(info.st_mode) and ident in management_ids):
                        raise TargetStateStop("consumer-conflict", "Another process opened the target during the operation: PID %s" % pid, process_identity_evidence(process, entry))
        except (FileNotFoundError, ProcessLookupError):
            continue
        except (OSError, UnicodeError) as exc:
            raise TargetStateStop("observer-unavailable", "Cannot establish current consumer ownership: " + str(exc)) from exc
    swaps = required_text(proc / "swaps")
    if not swaps or swaps.splitlines()[0].split() != ["Filename", "Type", "Size", "Used", "Priority"]:
        raise TargetStateStop("observer-unavailable", "Current swap evidence is malformed")
    for line in swaps.splitlines()[1:]:
        fields = line.split()
        if not fields:
            continue
        if (len(fields) != 5 or fields[1] not in ("file", "partition")
                or not fields[2].isdecimal() or not fields[3].isdecimal()
                or not re.fullmatch(r"-?\d+", fields[4]) or not fields[0].startswith("/")):
            raise TargetStateStop("observer-unavailable", "Current swap record is malformed")
        name = re.sub(r"\\([0-7]{3})", lambda match: chr(int(match.group(1), 8)), fields[0])
        try:
            info = os.stat(name)
        except OSError as exc:
            raise TargetStateStop("observer-unavailable", "Cannot resolve active swap during target observation: " + str(exc)) from exc
        ident = info.st_rdev if stat.S_ISBLK(info.st_mode) else info.st_dev
        if "%s:%s" % (os.major(ident), os.minor(ident)) in ids:
            raise TargetStateStop("target-swap", "Target or child now backs active swap", {"endpoint": safe_text(name)[:512]})
    temperatures = []
    for path in sensor_paths:
        raw = required_text(path)
        if not re.fullmatch(r"-?\d+", raw):
            raise TargetStateStop("observer-unavailable", "Selected live temperature sensor is malformed")
        value = int(raw) / 1000.0
        if not -80 <= value <= 200:
            raise TargetStateStop("observer-unavailable", "Selected live temperature sensor is outside an auditable range")
        temperatures.append(value)
    return {"device_numbers": sorted(ids), "namespaces_checked": len(seen_namespaces),
            "processes_observed": processes, "temperatures": temperatures}


def completed_host_coverage(outcome, capacity):
    """Only completed exact-capacity host evidence makes the fallback redundant."""
    ledger = getattr(outcome, "_evidence_ledger", None)
    if isinstance(ledger, EvidenceLedger) and ledger.outcome is outcome:
        return ledger.capacity == capacity and ledger.completed_host_pass()
    if type(capacity) is not int or capacity <= 0:
        return False
    completed = {key for key in outcome.completed if ":" not in key}
    def exact(value):
        return type(value) is int and value == capacity
    return bool(("zero" in completed and exact(outcome.full_written_bytes) and exact(outcome.persisted_bytes))
        or ("read" in completed and exact(outcome.read_bytes))
        or ("compare" in completed and exact(outcome.full_compared_bytes)))


def operation_evidence_projection(device, config, policy, outcome):
    """Expose independent facts from the existing plan/gates and evidence model."""
    defaults = _default_operation_keys(device, config, policy)
    required = plan_requirements(device, config, policy)
    stages = {item["step"]: item for item in outcome.completion_records if item.get("kind") == "stage"}
    results = {item["key"]: item["status"] for item in outcome.stage_results}
    rows = []
    for row in operation_states(device, config, policy):
        tools = operation_tools(device, config, row.key)
        completion = stages.get(row.key)
        rows.append({"operation": row.key, "effect": row.effect,
            "capability": {"tools": {name: config.tool_snapshot.get(name, False) if config.tool_snapshot is not None else None
                                     for name in sorted(tools)},
                           "firmware_supported": device.selftest_supported if row.key in ("short", "long") else None,
                           "unavailable_reason": row.reason if row.state == "UNSUPPORTED" else ""},
            "applicability": {"procedure": policy.profile, "default_in_procedure": row.key in defaults,
                              "condition": row.condition},
            "permission": {"state": "blocked" if row.state in ("PROHIBITED", "BLOCKED") else "subject-to-current-state-gates",
                           "reason": row.reason if row.state in ("PROHIBITED", "BLOCKED") else ""},
            "selection": {"preference": config.step_overrides.get(row.key, "auto"),
                          "evaluated_state": row.state, "selected": row.state == "ON", "reason": row.reason},
            "required": row.key in required,
            "completion": {"state": "limited" if completion and completion["limited"] else "completed" if completion else
                                    "not-needed" if results.get(row.key) == "NOT NEEDED" else "not-established",
                           "record_id": completion["id"] if completion else ""}})
    return rows


def result_guidance(device, config, policy, outcome, command_result=None):
    """Explain an existing assessment; this never changes eligibility or coverage."""
    assessment = outcome_assessment(outcome)
    disposition = assessment.disposition
    open_findings = [item for item in outcome.findings
                     if item.get("state") not in EvidenceLedger.CLOSED_STATES]
    findings = admission_findings(device)
    details = list(dict.fromkeys(outcome.failures + [item["summary"] for item in open_findings]
                                + outcome.warnings + outcome.limitations + policy.reasons
                                + [item.message for item in findings]))
    concrete = [item for item in details if item != "Native command failed"
                and not item.startswith("Command failed with status ")]
    primary = [item for item in outcome.failures if item in concrete]
    missing = [OPERATION_BY_KEY[key].title if key in OPERATION_BY_KEY else key
               for key in outcome.required_missing]
    missing_tools = sorted({tool for key in outcome.required_missing if key in OPERATION_BY_KEY
                            for tool in operation_tools(device, config, key)
                            if config.tool_snapshot is not None and not config.tool_snapshot.get(tool, False)})
    unavailable = [step.title + ": " + step.reason for step in operation_states(device, config, policy)
                   if step.key in outcome.required_missing and step.state != "ON" and step.reason]
    reason = (primary or concrete or details or unavailable or
              ["Still required: " + "; ".join(missing) if missing else
               "The recorded evidence does not establish a completed qualification."])[0]
    if not primary and command_result is not None and command_result.returncode:
        recorded_failure = "Command failed with status %s: %s" % (
            command_result.returncode, shlex.join(command_result.argv))
        # A secondary investigation notice cannot hide the failed operation.
        # Use native text only when it belongs to that recorded command, or
        # when no more specific observation exists.
        if recorded_failure in outcome.failures or not concrete:
            native = command_result.stderr or (command_result.stdout if not command_result.stdout.lstrip().startswith("{") else "")
            excerpt, _ = diagnostic_excerpt(native.splitlines(), limit=1, line_limit=240)
            name = Path(command_result.argv[0]).name if command_result.argv else "native command"
            reason = excerpt[0] if excerpt else "%s failed with status %s" % (name, command_result.returncode)
    if disposition == "pass":
        return ("PASS — Required tests completed", "Every required check in this procedure completed successfully.",
                "Use the recorded work order to complete any deployment or company acceptance checks.")
    if disposition == "fail-drive":
        return ("FAIL — Drive failed required checks", reason,
                "Keep this drive out of service. Give the recorded media/health failures to the workshop owner for the failure disposition.")
    if disposition == "hold-thermal":
        return ("Testing incomplete: temperature needs attention", reason,
                "Check cooling and the drive's reported temperature on this bench. Obtain a fresh clear health report before restarting the missing checks.")
    if disposition == "hold-connection":
        return ("Testing incomplete: connection needs attention", reason,
                "Check this drive's cable, power and controller using a known-good isolated connection. Repeat the affected checks; a path error alone does not identify failed media.")
    if disposition == "transfer-diagnostics":
        routes = routing_decision(device, config)["routes"]
        catalog = platform_catalog(config)
        stations = list(dict.fromkeys(catalog.get(identifier, catalog["unknown"])["station_hint"]
                                      for identifier in routes))
        reason = "; ".join(policy.reasons[:2]) or reason
        destination = "; ".join(stations) if stations else (
            "Use a test system with a validated native %s-byte logical-sector backend" % device.logical)
        return ("Testing needs a compatible system", reason,
                destination + ". Match the physical part and intended system before testing; preserve the current sector format and protection information.")
    codes = {item.code for item in findings}
    if disposition == "stopped-unsafe":
        action = "Check the selected drive's model, serial, device path and current users, then review a fresh plan."
    elif "H-SECURITY-LOCKED" in codes:
        action = "Use the owning system's approved unlock process for this drive. Return to DiskTest only after fresh identity and security checks; DiskTest does not unlock it."
    elif "H-ACTIVE-USE" in codes:
        action = "Unmount this drive and its child volumes and stop their current users, then select it again for a fresh ownership check."
    elif "H-MULTIPATH" in codes:
        action = "Ask the storage owner to isolate this physical drive from its other access paths, then repeat discovery and ownership checks."
    elif device.transport == "usb" and policy.profile == "inventory":
        action = "Connect this physical drive through a supported direct SATA/SAS/NVMe bench path that exposes its identity, capacity and SMART, then repeat discovery. Preserve its contents until the new plan is reviewed."
    elif device.diagnostic_gap or DIAGNOSTIC_EXCEPTION in codes or "H-HEALTH-EVIDENCE" in codes:
        action = "Check smartctl access and controller passthrough on this bench, then rerun discovery to obtain the missing health evidence. "
        action += ("Completed host coverage remains recorded." if any((outcome.read_bytes, outcome.written_bytes,
                    outcome.compared_bytes, outcome.persisted_bytes)) else "No host coverage was credited.")
    elif "H-ENCRYPTED-LAYOUT" in codes:
        action = "Ask the data/work-order owner how this encrypted layout must be handled. Preserve it until that decision; the recorded read coverage does not qualify the omitted write tests."
    elif "H-INACTIVE-LAYOUT" in codes:
        action = "Confirm with the work-order owner that retained storage-member metadata may be destroyed, then review DiskTest's scoped continuation for the missing write tests."
    elif missing_tools:
        action = "Install the required missing utilities on this bench (%s), then review the missing checks again." % ", ".join(missing_tools)
    elif unavailable and device.logical > min(65536, os.sysconf("SC_PAGE_SIZE")):
        action = "Use an approved test environment whose filesystem backend supports %s-byte logical sectors, then complete the missing metadata tests. Preserve the drive's current sector format." % device.logical
    elif disposition == "interrupted":
        action = "Review the completed stages and current drive state before starting another run. Incomplete writes are not rolled back or automatically repeated."
    elif missing:
        action = "Review and complete these missing checks on the approved bench: " + "; ".join(missing) + "."
    else:
        action = "Give the recorded findings to the workshop owner for acceptance review before releasing this drive."
    title = ("Testing stopped: target safety needs attention" if disposition == "stopped-unsafe" else
             "Testing interrupted; coverage is incomplete" if disposition == "interrupted" else
             "Diagnostics collected; testing is still required" if policy.profile == "inventory" else
             "Not qualified for release")
    return title, reason, action


def readback_description(outcome, device, required_steps):
    """Describe the credited read and comparison facts without changing them."""
    if outcome.full_compared_bytes == device.size and device.size > 0:
        return "COMPLETE — independent zero comparison"
    if outcome.read_bytes == device.size and device.size > 0:
        return "full logical read complete; original byte values were not compared"
    if not any((outcome.read_bytes, outcome.written_bytes, outcome.compared_bytes, outcome.persisted_bytes)):
        return "not established; no host coverage credited"
    if device.media == "hdd" and "compare" not in required_steps and outcome.written_bytes:
        return "not selected; a zero write does not prove readback"
    return "not established"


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


def inspect_report_destination(path, device, simulated=False):
    """Read-only preflight; exclusive guarded creation remains the write authority."""
    if not isinstance(path, str) or not path.strip() or len(path) > 8192 or any(not char.isprintable() for char in path):
        raise CheckError("Report destination must be a bounded filename without control characters")
    if path.endswith(os.sep):
        raise CheckError("Report destination needs a filename")
    absolute = os.path.abspath(os.path.expanduser(path))
    parts = Path(absolute).parts
    descriptor = os.open(os.sep, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    try:
        for component in parts[1:-1]:
            child = os.open(component, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=descriptor)
            os.close(descriptor)
            descriptor = child
        parent = os.fstat(descriptor)
        if log_directory_guard(descriptor, parent, device, simulated=simulated) is False:
            raise CheckError("Report destination is not established separate from the target")
        try:
            os.stat(parts[-1], dir_fd=descriptor, follow_symlinks=False)
        except FileNotFoundError:
            pass
        else:
            raise CheckError("Report destination already exists; choose a new filename, never overwrite it")
        owner = verified_log_owner(parent)
        return {"path": absolute, "parent_identity": [parent.st_dev, parent.st_ino],
                "owner": list(owner) if owner is not None else None}
    finally:
        os.close(descriptor)


def prepare_report_destination(config, device, runner):
    if not config.report_path:
        config._report_preflight = None
        return
    if getattr(runner, "active", None) is not None:
        raise CheckError("A report destination cannot be prepared while native worker custody is unresolved")
    def inspect():
        record = inspect_report_destination(config.report_path, device, runner.simulated)
        record["source"] = report_source_identity()
        record["target_session"] = getattr(config, "_target_session_id", "")
        return record
    config._report_preflight = supervised_io("Check qualification-report destination", inspect,
        timeout=30.0, heartbeat=5.0, notice=EvidenceLog._io_notice)
    config.report_path = config._report_preflight["path"]


def choose_report_destination(config, device, ui, runner=None):
    """Choose an optional future export without creating a file or changing scope."""
    previous, preflight = config.report_path, getattr(config, "_report_preflight", None)
    try:
        if ui.question("Save a qualification report after this run", "yes" if previous else "no", ("yes", "no"),
                hint="Optional JSON assessment and retained observations. It is separate from the full native log and does not grant future approval.") != "yes":
            config.report_path, config._report_preflight = None, None
            ui.text("Qualification report off; no report file created.")
            return
        suggested = previous or suggested_log_name(config.brand or suggested_brand(device), device.model, device.serial).replace(".log.txt", ".qualification.json")
        while True:
            destination = ui.question("Report destination", suggested,
                hint="Choose a new private file outside this drive. Earlier unrecorded native output cannot be recreated. Back cancels this edit.")
            try:
                config.report_path = destination
                validate_config(config)
                if runner is not None:
                    prepare_report_destination(config, device, runner)
                else:
                    config._report_preflight = None
                ui.field("Report after run", config.report_path)
                return
            except (OSError, ValueError, CheckError) as exc:
                if isinstance(exc, Cancelled):
                    raise
                config.report_path, config._report_preflight = previous, preflight
                ui.text("Report destination not accepted: " + str(exc), role="warning")
                suggested = destination
    except Back:
        config.report_path, config._report_preflight = previous, preflight
        ui.text("Report setting unchanged; no file created.")


def qualification_report(execution, exported_source, late=False):
    """Versioned public projection of retained facts and the shared assessment.

    This function never runs a device query, evaluates a new verdict, imports a
    recovery record, or supplies authority. Native bodies are not reconstructed.
    """
    out, runner, config, device = execution.outcome, execution.runner, execution.base_config, execution.device
    assessment = outcome_assessment(out)
    names = ("read_bytes", "written_bytes", "compared_bytes", "persisted_bytes", "full_written_bytes", "full_compared_bytes")
    counts = {name: getattr(out, name) for name in names}
    if any(type(value) is not int or value < 0 for value in counts.values()):
        raise CheckError("Qualification coverage must contain exact nonnegative integer bytes")
    ranges = copy.deepcopy(out.coverage)
    for intervals in ranges.values():
        if any(not isinstance(interval, (tuple, list)) or len(interval) != 2 or
               any(type(value) is not int for value in interval) or not 0 <= interval[0] < interval[1] <= device.size
               for interval in intervals):
            raise CheckError("Qualification coverage contains an invalid exact byte interval")
    observations = copy.deepcopy(getattr(runner, "observations", []))
    tools, seen = [], set()
    for observation in observations:
        provenance = observation.get("provenance")
        if not isinstance(provenance, dict):
            continue
        tool = {name: copy.deepcopy(provenance.get(name)) for name in
                ("resolved_executable", "executable_identity", "reported_version", "version_state", "simulated")}
        key = json.dumps(tool, sort_keys=True, allow_nan=False)
        if key not in seen:
            tools.append(tool)
            seen.add(key)
    log = getattr(execution.ui, "log", None)
    recorded = bool(log is not None and getattr(log, "path", ""))
    native_unavailable = not recorded or any(item.get("raw_reference", {}).get("retention") != "debug-log-and-result" for item in observations)
    preflight = getattr(config, "_report_preflight", None) or {}
    initial_source = copy.deepcopy(preflight.get("source"))
    continuous = (initial_source.get("sha256") == exported_source.get("sha256")) if initial_source else None
    context = getattr(runner, "target_context", None)
    target = {name: copy.deepcopy(getattr(device, name)) for name in
              ("path", "model", "serial", "wwn", "firmware", "protocol", "transport", "media", "size",
               "logical", "physical", "major_minor", "diskseq", "controller", "nsid", "sg", "protection", "security")}
    target["context"] = dataclasses.asdict(context) if dataclasses.is_dataclass(context) else None
    return {
        "document_type": "disktest-qualification", "schema_version": QUALIFICATION_SCHEMA_VERSION,
        "exported_utc": EvidenceLedger.timestamp(), "simulated": bool(runner.simulated),
        "runtime": {"program": "DiskTest", "version": VERSION, "python": sys.version.split()[0],
                    "platform": sys.platform, "kernel_release": os.uname().release,
                    "source_before_execution": initial_source, "source_at_export": copy.deepcopy(exported_source),
                    "source_sha256_unchanged_since_preflight": continuous},
        "session": {"id": getattr(config, "_target_session_id", getattr(runner, "invocation_id", "")),
                    "started_utc": getattr(execution, "started_utc", ""), "finished_utc": getattr(execution, "finished_utc", ""),
                    "internal_errors": copy.deepcopy(out.internal_errors),
                    "failures": list(out.session_failures),
                    "finalization": copy.deepcopy(out.finalization_report),
                    "exit_code": outcome_exit(out)},
        "target": target, "tools": tools,
        "procedure": {"profile": execution.policy.profile, "policy_sha256": config.policy_digest,
                      "approved_plan_sha256": config.approved_plan_digest,
                      "requirements": sorted(execution.required_steps),
                      "steps": [dataclasses.asdict(step) for step in execution.plan],
                      "work_order_checked": config.job_check == "yes",
                      "work_order_reference": config.order_ref,
                      "operation_states": copy.deepcopy(getattr(out, "operation_states", []))},
        "assessment": dataclasses.asdict(assessment),
        "coverage": {"counts": counts, "intervals": ranges, "address_space": "exposed logical bytes"},
        "stages": copy.deepcopy(out.stage_results),
        "completion_records": copy.deepcopy(getattr(out, "completion_records", [])),
        "causes": {"findings": copy.deepcopy(out.findings), "failures": list(out.failures),
                   "warnings": list(out.warnings), "limitations": list(out.limitations), "optional_gaps": list(out.optional_gaps)},
        "final_health": copy.deepcopy(out.final_health),
        "changes": {"mutation_attempted": out.mutation_attempted, "partial_io_unknown": out.partial_io_unknown,
                    "final_layout": out.final_state},
        "activity": result_activity(out, runner, getattr(execution, "last_result", None)),
        "timing": {"elapsed_seconds": max(0.0, getattr(execution, "finished_monotonic", time.monotonic()) - execution.started),
                   "native_subprocess_seconds": out.command_seconds, "controlled_pause_seconds": out.paused_seconds,
                   "firmware_active_seconds": None},
        "observations": observations, "observation_events": copy.deepcopy(getattr(runner, "observation_events", [])),
        "recovery_events": copy.deepcopy(out.recovery_events),
        "retention": {"late_save": bool(late), "full_native_bodies_embedded": False,
                      "earlier_native_detail_unavailable": native_unavailable,
                      "native_log": {"path": log.path if recorded else None, "level": getattr(log, "level", None) if recorded else None,
                                     "state": "failed-or-incomplete" if recorded and (getattr(log, "failed", False) or execution.ui.log_failed) else
                                              "synchronized-and-closed" if recorded and getattr(log, "closed_cleanly", False) else
                                              "final-synchronization-pending" if recorded else "not-recorded"},
                      "note": "Only retained facts are exported. Raw references describe original captures; hashes do not recreate discarded native bodies."},
        "delivery": {"required_by_tool": False, "assessment_exit_independent_of_optional_delivery": True},
        "limitations": ["This document grants no permission or completion credit to a future run.",
                        "Logical-address coverage does not certify future reliability, inaccessible media, sanitization or end-to-end protection tags.",
                        "Software/synthetic evidence does not substitute for physical-media or human qualification."],
    }


def save_qualification_report(execution, destination, late=False):
    """Export after known worker settlement; delivery failure is separate evidence."""
    runner, ui, config = execution.runner, execution.ui, execution.base_config
    delivery = {"status": "failed", "path": str(destination), "required": False}
    if getattr(runner, "active", None) is not None:
        delivery["reason"] = "Native worker custody remains unresolved; report export has not started"
    else:
        # The snapshot is immutable for this save. Filesystem work is separately
        # supervised after device work has settled; no device query is allowed.
        def write_document():
            checked = inspect_report_destination(destination, execution.device, runner.simulated)
            previous = getattr(config, "_report_preflight", None) or {}
            if previous and (previous.get("path") != checked["path"] or
                             previous.get("parent_identity") != checked["parent_identity"] or
                             previous.get("target_session") != getattr(config, "_target_session_id", "")):
                raise CheckError("Report destination or target session changed after preflight; select a fresh destination")
            source = report_source_identity()
            document = qualification_report(execution, source, late=late)
            raw = (json.dumps(document, sort_keys=True, indent=2, ensure_ascii=True, allow_nan=False) + "\n").encode("ascii")
            writer = QualificationFile(raw)
            def guard(fd, parent):
                if [parent.st_dev, parent.st_ino] != checked["parent_identity"]:
                    raise CheckError("Report directory changed before exclusive creation")
                return log_directory_guard(fd, parent, execution.device, simulated=runner.simulated)
            try:
                writer.open(checked["path"], directory_guard=guard,
                            owner=tuple(checked["owner"]) if checked["owner"] is not None else None)
                writer.close()
                return {"status": "saved", "path": writer.path, "required": False, "bytes": len(raw),
                        "sha256": hashlib.sha256(raw).hexdigest(), "storage": writer.directory_observation,
                        "source_unchanged": document["runtime"]["source_sha256_unchanged_since_preflight"]}
            except BaseException:
                writer.failed = True
                writer.close()
                raise
        try:
            delivery = supervised_io("Save qualification report", write_document, timeout=30.0, heartbeat=5.0, notice=EvidenceLog._io_notice)
        except (CheckError, OSError, ValueError, TypeError, KeyboardInterrupt) as exc:
            delivery["reason"] = safe_text(str(exc) or "report save interrupted")
    ui.report_delivery = copy.deepcopy(delivery)
    if delivery["status"] == "saved":
        ui.field("Report saved", delivery["path"] + " | SHA256 " + delivery["sha256"])
        if delivery.get("storage", {}).get("volatile"):
            ui.text("Report storage is volatile; copy the file to persistent storage before shutdown.", role="warning")
        if delivery.get("source_unchanged") is False:
            ui.text("Runtime file bytes changed after report preflight; source continuity is unverified in this record.", role="warning")
    else:
        ui.field("Report delivery", "FAILED: " + delivery.get("reason", "unconfirmed save"), role="warning")
        ui.text("The assessed drive result is unchanged. Keep any partial file; choose a new destination to retry the optional export.", role="warning")
    return delivery


def finish_qualification_delivery(config, runner, ui):
    execution = getattr(ui, "completed_execution", None)
    if execution is None:
        if config.report_path:
            ui.field("Report delivery", "Not created: no executed procedure assessment is retained", role="warning")
        return
    if config.report_path:
        save_qualification_report(execution, config.report_path)
    try:
        usable = sys.stdin.isatty() and os.isatty(sys.stdin.fileno()) and ui.stream.isatty()
    except (AttributeError, OSError, ValueError):
        usable = False
    if (not config.interactive or not usable or getattr(runner, "active", None) is not None or
            getattr(runner, "stop_reason", "") or getattr(runner, "quit_confirmed", False) or ui.output_failed or ui.log_failed):
        return
    actions = (UIAction("done", "Done", "e"), UIAction("details", "Details", "d"), UIAction("save", "Save report", "s"))
    while True:
        try:
            action = ui.question("Completed run", "done", ("done", "details", "save"),
                actions=actions, aliases={"e": "done", "d": "details", "s": "save"}, escape_value="done", back_value="done",
                help_text="Done exits with the recorded assessment. Details replays retained facts. Save writes a new optional qualification file; it cannot recreate unrecorded native output.")
            if action == "done":
                return
            if action == "details":
                execution.summary(details=True)
                continue
            ui.field("Target", "%s | %s" % (execution.device.path, execution.device.serial or execution.device.wwn), role="strong")
            ui.text("Save retained assessment and observations. Earlier unrecorded native detail cannot be recreated; the report will disclose it.")
            suggested = suggested_log_name(config.brand or suggested_brand(execution.device), execution.device.model, execution.device.serial).replace(".log.txt", ".qualification.json")
            destination = ui.question("Report destination", suggested, hint="A new private file outside this drive is required. Back returns to the completed result.")
            previous = getattr(config, "_report_preflight", None)
            config._report_preflight = None  # This explicit late destination receives a fresh guard.
            try:
                save_qualification_report(execution, destination, late=True)
            finally:
                config._report_preflight = previous
        except Back:
            continue
        except (Cancelled, KeyboardInterrupt):
            # Native work has ended; ending this optional view cannot change
            # its existing assessment into a newly interrupted procedure.
            return


class Execution:
    def __init__(self, device, config, runner, probe, ui=None):
        self.device, self.config, self.runner, self.probe = device, config, runner, probe
        self.base_config = config
        self.ui = ui or runner.ui
        self.policy = derive_policy(device, config)
        self.plan = build_plan(device, config, self.policy)
        self.outcome = Outcome(limitations=list(dict.fromkeys(list(self.policy.limitations) + list(getattr(self.policy, "acceptance_gaps", [])))),
                               diagnostic_notes=list(getattr(device, "recovered_diagnostics", [])) + backend_notes(config) + list(getattr(self.policy, "notes", [])))
        self.evidence = EvidenceLedger(self.outcome, device.size, runner=runner)
        self.baseline = copy.deepcopy(device.health)
        query = getattr(probe, "last_smart_query", {})
        diagnostic_baseline = device.diagnostic_health or (query.get("attempts", []) if isinstance(query, dict) else [])
        for record in config.exceptions:
            if isinstance(record, dict) and record.get("code") == DIAGNOSTIC_EXCEPTION:
                diagnostic_baseline = record.get("diagnostic_health", [])
                break
        self.diagnostic_baselines = {diagnostic_health_key(attempt): copy.deepcopy(attempt["health"])
            for attempt in diagnostic_baseline
            if isinstance(attempt, dict) and isinstance(attempt.get("health"), dict)}
        self.outcome.thermal_fault = thermal_warning(device.health)
        self.baseline_obj = getattr(probe, "last_smart", {})
        self.fds = []
        self.pinned = {}
        self.partition = None
        self._topology_pending = False
        self.lock = None
        self.started = time.monotonic()
        self.started_utc = EvidenceLedger.timestamp()
        self.kernel_since = datetime.datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S")
        self.kernel_context = {}
        self.kernel_epoch = self.device.identity()
        self.kernel_seen = set()
        self.optional_unavailable = {}
        self.recovery = recovery_controller(runner, config)
        self.outcome.recovery_events = self.recovery.events
        self.active_step = None
        self._stage_sources = []
        self._stage_proof = None
        self.recovery_journal = None
        self._recovery_notice = ""
        self.finalization = FinalizationReport()
        self.required_steps = set(plan_requirements(device, config, self.policy))
        self.runner.interactive = bool(sys.stdin.isatty())
        self._previous_observer_ports = (self.runner.resume_check, self.runner.tick_check)
        self.runner.resume_check = self.resume_guard
        self.runner.tick_check = self.watch_target
        self.runner.tick_interval = min(30.0, config.watch_seconds)
        self.runner.stall_seconds = config.stall_seconds
        self.runner.target_label = "%s | %s | %s" % (device.path, device.model, device.serial)
        if hasattr(self.runner, "set_target_context"):
            self.runner.set_target_context(device)
        self.evidence.bind(runner, getattr(runner, "target_context", None))
        self._last_watch = 0.0
        self._owner_pid = os.getpid()
        self._cooling = False
        self._cooldown_used = 0.0
        self._temperature_stopped = False
        self._firmware_thermal_finding = None
        self.record_thermal_health(device.health)
        self._live_temperatures = []
        self.observe_temperatures([device.health.get("temperature")])
        self.read_backend_fallback = False
        self._hwmon_paths = []
        if config.max_temperature != 0 and not runner.simulated and device.sys_path:
            for parent in (Path(device.sys_path), Path(device.sys_path) / "device"):
                self._hwmon_paths += list(parent.glob("hwmon/hwmon*/temp1_input"))
        limit, reason = temperature_limit(device, config)
        self._temperature_ceiling = limit
        if limit is None and config.max_temperature != 0:
            self.outcome.optional_gaps.append("Temperature guard: " + reason + "; no continuous thermal protection is claimed")
        elif limit is not None and not runner.simulated and not self._hwmon_paths:
            self.outcome.optional_gaps.append("Temperature checked at operation boundaries; no mapped non-conflicting live sensor is exposed for continuous monitoring")

    def finding(self, category, summary, state="unresolved", resolution="", evidence=None):
        item = self.evidence.finding(category, summary, state, resolution, evidence,
            step=self.active_step.key if self.active_step else "setup",
            requirement=self.active_step.key if self.active_step and self.active_step.required else "")
        self.ui.record("Finding: " + json.dumps(item, sort_keys=True) + "\n", "debug")
        return item

    @property
    def recovery_remaining(self):
        return self.recovery.remaining

    @recovery_remaining.setter
    def recovery_remaining(self, value):
        self.recovery.remaining = value

    def recovery_observe(self, route, callback):
        if isinstance(self.probe, Probe):
            with self.probe.recovery_observation(route):
                return callback()
        # Synthetic fixture probes may supply already captured objects without
        # issuing commands. They still obey mode/consent/zero allowance.
        with self.recovery.context(route):
            return callback()

    def resolve_finding(self, finding, resolution, evidence=None, state="resolved"):
        """Close one observed issue with specific evidence; never erase its event."""
        if finding.get("category") in ("temperature", "firmware-temperature", "existing-operation"):
            source = getattr(self.probe, "last_smart_result", None)
            if source is None:
                raise CheckError("Current-state closure has no captured matching observation")
            evidence = dict(command_evidence(source), **(evidence or {}))
            sense = getattr(self.probe, "last_sense_result", None)
            if sense is not None and sense.provenance is not None:
                evidence["sense_observation_id"] = sense.provenance.command_id
        event = self.evidence.resolve(finding, resolution, evidence, state)
        self.ui.record("Finding closure: " + json.dumps({"id": finding["id"], **event}, sort_keys=True) + "\n", "debug")

    def open_findings(self):
        return self.evidence.open_findings()

    def record_range(self, kind, start, length, source, target=None, dependencies=()):
        endpoint = target or self.target()
        base, extent = (self.partition.start, self.partition.size) if self.partition is not None and endpoint == self.part_target() else (0, self.device.size)
        scope = {"endpoint": endpoint, "parent_endpoint": self.target(), "base_offset": base, "extent": extent}
        return self.evidence.record_range(kind, start, length, source=source,
            step=self.active_step.key if self.active_step else "direct-operation", scope=scope, dependencies=dependencies)

    def operation_proof(self, key, predicate, details=None, sources=()):
        self._stage_proof = {"key": key, "predicate": predicate, "details": copy.deepcopy(details or {}), "sources": list(sources)}

    def complete_stage(self, step, limited, started):
        proof = self._stage_proof
        if proof is None or proof["key"] != step.key:
            raise CheckError("Operation returned without its validated completion predicate: " + step.key)
        sources = self._stage_sources + proof["sources"]
        unique = []
        for source in sources:
            if not any(item is source for item in unique):
                unique.append(source)
        return self.evidence.record_stage(step.key, proof["predicate"], unique, proof["details"], limited, started)

    def smart_source(self, obj):
        result = getattr(self.probe, "last_smart_result", None)
        identifier = (obj.get("_disktest_observation") or {}).get("command_id") if isinstance(obj, dict) else None
        if result is not None and getattr(getattr(result, "provenance", None), "command_id", "") == identifier:
            self.evidence.source(result, successful=False)
            return result
        if self.policy.profile == "inventory":
            return None
        raise CheckError("Health completion has no matching retained command observation")

    def record_thermal_health(self, health, final=False, complete=True):
        """Preserve a firmware thermal event and close only on fresh clear proof.

        Numeric guard interruptions remain latched independently. A cool
        aggregate sensor cannot clear a firmware critical flag, and an omitted
        final flag is not interpreted as zero.
        """
        note = health.get("temperature_note")
        if note and note not in self.outcome.optional_gaps:
            self.outcome.optional_gaps.append(note)
        if thermal_warning(health):
            self.outcome.thermal_fault = True
            if thermal_only_health(health):
                if (self._firmware_thermal_finding is None or
                        self._firmware_thermal_finding.get("state") == "resolved"):
                    self._firmware_thermal_finding = self.finding("firmware-temperature", THERMAL_WARNING_NOTICE,
                        evidence={"critical_warning": 2, "notice": THERMAL_WARNING_NOTICE,
                                  "safeguard_enabled": self.config.max_temperature != 0})
                if THERMAL_WARNING_NOTICE not in self.outcome.warnings:
                    self.outcome.warnings.append(THERMAL_WARNING_NOTICE)
            return
        finding = self._firmware_thermal_finding
        if (final and complete and finding is not None and finding.get("state") != "resolved"
                and type(health.get("critical_warning")) is int and health["critical_warning"] == 0
                and health.get("passed") is True and not health.get("invalid")):
            self.resolve_finding(finding,
                "Fresh identity-bound final health reports critical_warning=0 and overall health passed; the earlier thermal-only event remains recorded",
                {"critical_warning": 0, "passed": True, "notice": THERMAL_WARNING_NOTICE})
            self.outcome.thermal_fault = self._temperature_stopped
        elif final and finding is not None and finding.get("state") != "resolved":
            self.outcome.thermal_fault = True

    def observe_temperatures(self, values):
        for value in values:
            if type(value) in (int, float) and math.isfinite(value):
                self.outcome.temperature_samples += 1
                previous = self.outcome.peak_temperature
                self.outcome.peak_temperature = value if previous is None else max(previous, value)

    def watch_target(self, force=False):
        """Bounded, read-only observation of this target during long workloads.

        A snapshot is not an atomic reservation against an unrelated privileged
        program. Cooperative locks plus repeated consumer checks detect conflicts;
        a changed or unreadable target ends progression without crediting coverage.
        """
        if self.runner.simulated or self.device.peripheral == "generic":
            return
        now = time.monotonic()
        if not force and self._last_watch and now - self._last_watch < self.config.watch_seconds:
            return
        owner_pid, owned_pgid = self._owner_pid, self.runner.active_pgid
        def observe():
            # Off mode keeps required identity/consumer checks independent of
            # optional hwmon reads, which can disappear or block on a driver.
            # SMART observations at normal health boundaries remain visible.
            options = {"sensor_paths": self._hwmon_paths if self.config.max_temperature != 0 else ()}
            if self.partition is not None and not self._topology_pending:
                options["expected_child"] = self.partition
            return collect_target_state(self.device, self.pinned, (owner_pid,), owned_pgid, **options)
        try:
            state = self.runner.local_io("Rechecking target identity and consumers", observe,
                                         timeout=30.0, allow_active=True)
        except (TargetStateStop, SupervisionError, Cancelled):
            raise
        except (CheckError, OSError, UnicodeError) as exc:
            raise TargetStateStop("observer-unavailable", str(exc),
                                  {"exception_type": type(exc).__name__}) from exc
        self._last_watch = time.monotonic()
        self._live_temperatures = state["temperatures"]
        self.observe_temperatures(state["temperatures"])
        limit, _ = temperature_limit(self.device, self.config)
        if limit is not None and self._temperature_ceiling is not None:
            limit = min(limit, self._temperature_ceiling)
        if not self._cooling and limit is not None and any(value >= limit for value in state["temperatures"]):
            self.outcome.thermal_fault = True
            self._temperature_stopped = True
            raise TargetStateStop("thermal-stop", "Live temperature %.1fC reached the %.1fC workshop stop threshold" %
                             (max(state["temperatures"]), limit),
                             {"temperature_celsius": max(state["temperatures"]), "limit_celsius": limit})
        self.ui.record("Target observation: " + json.dumps(state, sort_keys=True) + "\n", "debug")

    def resume_guard(self):
        """The same full target observation is mandatory before worker resume."""
        self.watch_target(force=True)

    def pin(self, path, expected_major, write=False):
        if self.runner.simulated:
            return path
        if path in self.pinned:
            return self.pinned[path]
        flags = (os.O_RDWR if write else os.O_RDONLY) | os.O_NONBLOCK | getattr(os, "O_CLOEXEC", 0)
        def open_verified():
            fd = os.open(path, flags)
            try:
                info = os.fstat(fd)
                major = "%s:%s" % (os.major(info.st_rdev), os.minor(info.st_rdev))
                if not stat.S_ISBLK(info.st_mode) or major != expected_major:
                    raise IdentityConflict("Opened target is not the verified block device")
                return {"major_minor": major}, (fd,)
            except BaseException:
                os.close(fd)
                raise
        metadata, descriptors = self.runner.local_io("Opening the verified target", open_verified,
                                                      timeout=30.0, descriptor_count=1)
        fd = descriptors[0]
        self.fds.append(fd)
        self.runner.pass_fds.append(fd)
        name = "/proc/self/fd/%s" % fd
        self.pinned[path] = name
        self.ui.say("Pinned descriptor %s -> %s (%s). Native tools reopen this descriptor path; immediate identity checks remain required." %
                    (name, path, metadata["major_minor"]))
        return name

    def target(self):
        return self.pin(self.device.path, self.device.major_minor,
                        any(step.mutation for step in self.plan))

    def part_target(self):
        if self.partition is None or self._topology_pending:
            raise CheckError("No verified test partition outside an incomplete topology transition")
        return self.pin(self.partition.path, self.partition.major_minor, True)

    def gate(self):
        if self._topology_pending:
            raise CheckError("Scratch topology transition is incomplete; no next workload is authorized")
        checkpoint_log(self.ui, self.device, self.runner)
        if self.base_config.approved_plan_digest:
            validate_approved_plan(self.device, self.base_config, self.policy, self.plan)
        if self.ui.debug:
            self.ui.say("Revalidating identity, geometry, instance, mounts, holders and process users before this operation")
        current = self.revalidate()
        validate_scratch_binding(self.partition, current.children)
        if (any(record.get("code") == DIAGNOSTIC_EXCEPTION for record in self.base_config.exceptions
                if isinstance(record, dict)) and current.diagnostic_gap != self.device.diagnostic_gap):
            raise ReviewRequired("Diagnostic evidence changed; review a new scoped exception and plan before further work")
        self.outcome.diagnostic_notes += [note for note in getattr(current, "recovered_diagnostics", [])
                                         if note not in self.outcome.diagnostic_notes]
        expect_identity(current, self.config)
        key = self.active_step.key if self.active_step else ""
        reasons = operation_gate_reasons(current, self.base_config, key)
        if reasons:
            raise ReviewRequired("Operation held: " + "; ".join(str(item) for item in reasons))
        new_gaps = [note for note in current.telemetry_limitations if note not in self.device.telemetry_limitations]
        if new_gaps and ((self.active_step is not None and self.active_step.mutation) or
                         (self.active_step is None and any(step.mutation for step in self.plan))):
            raise ReviewRequired("New required telemetry limitation needs a revised mutation plan: " + "; ".join(new_gaps))
        for note in current.telemetry_limitations:
            if note not in self.outcome.limitations:
                self.outcome.limitations.append(note)
        self.check_health_delta(current.health)
        return self.temperature_ready(current)

    def idle_wait(self, seconds, label, autonomous=False):
        """Wait with bounded pause latency; termination never becomes resumable."""
        deadline = time.monotonic() + max(0.0, seconds)
        while True:
            try:
                if CONTROL_MAILBOX.consume_pause():
                    self.runner.pause_point(label, autonomous=autonomous)
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return
                time.sleep(min(0.25, remaining))
            except KeyboardInterrupt as exc:
                if isinstance(exc, TerminationRequested):
                    self.runner.stop_reason = str(exc)
                    raise  # SIGTERM/SIGHUP or noninteractive cancellation.
                self.runner.pause_point(label, autonomous=autonomous)

    def temperature_ready(self, current):
        """Bounded cooling at an idle boundary; never restart an interrupted write.

        The cumulative wait is shared by every stage. Cooling can resolve an
        ordinary measured stop temperature, but cannot clear media findings or
        a firmware critical warning. Fresh identity and health are revalidated.
        """
        value = current.health.get("temperature")
        self.observe_temperatures([value])
        limit, _ = temperature_limit(self.device, self.config)
        trip = current.health.get("temperature_trip")
        if self.config.max_temperature is None and type(trip) in (int, float) and math.isfinite(trip) and 0 < trip < (limit or 0):
            limit = trip
        if limit is not None and self._temperature_ceiling is not None:
            limit = min(limit, self._temperature_ceiling)
        self._temperature_ceiling = limit
        self.record_thermal_health(current.health)
        if thermal_warning(current.health) and self.config.max_temperature != 0:
            self.outcome.thermal_fault = self._temperature_stopped = True
            raise ReviewRequired("Firmware temperature-critical warning needs investigation; idle cooling alone cannot clear it")
        try:
            temperature_guard(self.device, self.config, current.health)
            if limit is not None and value >= limit:
                raise CheckError("Temperature %.1fC reached the retained %.1fC stop threshold" % (value, limit))
            return current
        except CheckError:
            if limit is None or type(value) not in (int, float) or not math.isfinite(value) or value < limit:
                raise
            remaining = self.config.cooldown_seconds - self._cooldown_used
            if self.config.recovery == "stop" or remaining <= 0 or getattr(self.runner, "active", None) is not None:
                self.outcome.thermal_fault = self._temperature_stopped = True
                raise
        route = self.recovery.route("cooling", target_epoch=repr(self.device.identity()),
            reason="Wait at this idle boundary for cooling, with bounded fresh health rechecks before any workload.")
        try:
            self.recovery.authorize(route)
        except (RecoveryDenied, OperatorQuit) as exc:
            self.outcome.thermal_fault = self._temperature_stopped = True
            if isinstance(exc, OperatorQuit):
                raise
            raise ReviewRequired(str(exc)) from exc
        finding = self.finding("temperature", "Waiting at a safe boundary for the measured temperature to fall", "investigating",
                               evidence={"temperature": value, "threshold": limit, "budget_seconds": remaining})
        self.ui.say("Temperature %.1fC reached %.1fC. No workload is running. Waiting for at least 3C of margin, within the %.0fs remaining cooling budget." %
                    (value, limit, remaining), "RECOVERY")
        started, interval = time.monotonic(), max(1.0, min(15.0, self.config.poll_seconds))
        maximum_polls = max(1, int(math.ceil(remaining / interval)))
        self._cooling = True
        try:
            for _ in range(maximum_polls):
                elapsed = time.monotonic() - started
                if elapsed >= remaining:
                    break
                self.ui.progress("Cooling: %.1fC | target below %.1fC | remaining wait %.0fs; cooling ETA unavailable" %
                                 (value, limit - 3.0, max(0, remaining - elapsed)))
                if not self.runner.simulated:
                    self.idle_wait(min(interval, remaining - elapsed), "Cooling at an idle stage boundary")
                self.watch_target(force=True)
                try:
                    current = self.recovery_observe(route, self.revalidate)
                except RecoveryDenied as exc:
                    self.outcome.thermal_fault = self._temperature_stopped = True
                    raise ReviewRequired(str(exc)) from exc
                validate_scratch_binding(self.partition, current.children)
                expect_identity(current, self.config)
                key = self.active_step.key if self.active_step else ""
                reasons = operation_gate_reasons(current, self.base_config, key)
                if reasons:
                    raise ReviewRequired("Operation eligibility changed during cooling: " + "; ".join(reasons))
                self.check_health_delta(current.health)
                value = current.health.get("temperature")
                self.observe_temperatures([value])
                if type(value) not in (int, float) or not math.isfinite(value):
                    raise ReviewRequired("Temperature evidence became unavailable during cooling")
                trip = current.health.get("temperature_trip")
                if self.config.max_temperature is None and type(trip) in (int, float) and math.isfinite(trip) and 0 < trip < limit:
                    limit = trip
                    self._temperature_ceiling = limit
                if value < limit - 3.0 and all(sample < limit - 3.0 for sample in self._live_temperatures):
                    temperature_guard(self.device, self.config, current.health)
                    self.resolve_finding(finding, "Temperature fell to %.1fC; identity, consumers and current health revalidated before the step" % value,
                                         {"temperature": value, "threshold": limit, "identity": list(current.identity())})
                    self.ui.say(finding["resolution"], "RECOVERY")
                    return current
            self.outcome.thermal_fault = self._temperature_stopped = True
            raise ReviewRequired("Bounded cooling did not establish sufficient thermal margin; further workload is held")
        finally:
            self._cooldown_used += min(remaining, max(0.0, time.monotonic() - started))
            self._cooling = False
            self.ui.finish_progress()

    def revalidate(self):
        try:
            current = self.probe.revalidate(self.device)
        except CheckError:
            # Discovery may already hold contradictory snapshots. Retain the
            # actual health findings before the generic admission error, but
            # never attribute an unbound/replaced target's counters to ours.
            self.check_diagnostic_health(retain_prior_error=True)
            raise
        source = vars(self.probe).get("last_smart_result")
        if isinstance(source, CommandResult):
            self.runner.confirm_discovery_observation(source, current)
        self.check_diagnostic_health()
        return current

    def check_diagnostic_health(self, retain_prior_error=False):
        """No alternative can conceal new health evidence behind the primary.

        An eligible diagnostic exception retains every observed query route.
        Compare its fresh snapshot with that route's original observation, not
        a narrower primary response that may never have supplied the counter.
        """
        if not self.device.diagnostic_gap:
            return
        attempts = getattr(self.probe, "last_smart_query", {}).get("attempts", [])
        try:
            for attempt in attempts:
                validate_smart_binding(self.device, attempt.get("binding"))
        except (CheckError, AttributeError):
            if retain_prior_error:
                return
            raise IdentityConflict("Diagnostic health response has changed or unbound target identity")
        if {diagnostic_health_key(attempt) for attempt in attempts} != set(self.diagnostic_baselines):
            raise ReviewRequired("Diagnostic health query routes changed or disappeared; review is required")
        for attempt in attempts:
            if not isinstance(attempt, dict) or not isinstance(attempt.get("health"), dict):
                raise ReviewRequired("Diagnostic query lost its health observation; review is required")
            baseline = self.diagnostic_baselines.get(diagnostic_health_key(attempt))
            if baseline is None:
                raise ReviewRequired("Diagnostic health query route changed; review is required")
            health = attempt["health"]
            failures, warnings = compare_health(baseline, health)
            existing = set(compare_health(baseline, baseline)[1])
            if failures or any(message not in existing for message in warnings):
                self.finding("diagnostic-health", "Diagnostic query reports changed health evidence",
                    evidence={"request": attempt["request"], "selected_type": attempt["selected_type"],
                              "before": baseline, "after": health})
            self.check_health_delta(health, baseline=baseline)

    def check_health_delta(self, health, baseline=None):
        baseline = self.baseline if baseline is None else baseline
        failures, warnings = compare_health(baseline, health)
        old_crc = baseline.get("attributes", {}).get("199")
        new_crc = health.get("attributes", {}).get("199")
        if type(old_crc) is int and type(new_crc) is int and new_crc > old_crc and ata_counter_known(baseline, "199") and ata_counter_known(health, "199"):
            self.outcome.path_fault = True
        # Repeated polls retain the same finding without flooding the terminal
        # or growing an unbounded list of duplicate warnings. Native reports
        # and the independent evidence log still retain their observations.
        for bucket, messages in ((self.outcome.failures, failures), (self.outcome.warnings, warnings)):
            for message in messages:
                if message not in bucket:
                    self.ui.say("Health finding: " + message, "WARN")
                    bucket.append(message)
        self.record_thermal_health(health)
        if failures:
            self.outcome.media_failed = True
            raise CheckError("New health/error evidence requires investigation before any further workload")
        if thermal_warning(health) and self.config.max_temperature != 0:
            self.outcome.thermal_fault = self._temperature_stopped = True
            raise ReviewRequired("Active NVMe temperature-critical warning requires thermal investigation; no further workload is authorized")
        if warnings:
            # An unchanged pre-existing gap is retained evidence, not a new
            # fault. Admission separately controls which operations it permits.
            existing = set(compare_health(baseline, baseline)[1])
            if self.config.max_temperature == 0 and thermal_only_health(health):
                existing.add(THERMAL_WARNING_NOTICE)
            if any(item not in existing for item in warnings):
                raise ReviewRequired("New or uncomparable health/counter evidence requires review before progression")

    def required(self, argv, timeout=None, display=True):
        command, effect = Path(argv[0]).name, command_effect(argv)
        mutates = effect in ("metadata", "payload-write", "deallocate")
        if mutates and self.active_step is not None and not self.active_step.mutation:
            raise AuthorityConflict("Backend effects exceed the approved operation: " + self.active_step.key)
        if mutates:
            self.outcome.mutation_attempted = True
            self.outcome.final_state = "mutation attempted; previous contents may have changed; completion/cleanup not yet established"
        workload = command in ("dd", "fio") and not any(x in argv for x in ("--version", "--help", "--enghelp"))
        self.runner.pause_mode = "worker" if workload else "boundary"
        self.runner.operation_label = self.active_step.title if self.active_step else "Preflight / diagnostic command"
        if timeout is None:
            timeout = self.config.timeout or (max(600.0, min(604800.0, self.device.size / float(MIB) + 600.0)) if workload else 120.0)
        try:
            result = self.runner.run(argv, timeout=timeout, display=display)
        except BaseException as exc:
            # A callback/observer/output stop still has an actual terminal
            # result. Never leave an earlier successful command as the latest
            # evidence for the interrupted operation.
            terminal = getattr(exc, 'command_result', None)
            if terminal is not None:
                self.last_result = terminal
            raise
        self.last_result = result
        if getattr(result, "skipped", False):
            self.outcome.partial_io_unknown = True
            self.finding("operator", "Operator skipped an incomplete operation", "unresolved", evidence={"argv": argv, "status": result.returncode})
            raise SkipStep("Current operation skipped after worker quiescence; incomplete evidence retained")
        if result.interrupted or result.timed_out:
            cause = getattr(result, "stall_reason", "") or "Command stopped or deadline reached; its stage is incomplete"
            self.finding("stall" if getattr(result, "stalled", False) else "operator" if result.interrupted else "timeout", cause,
                         evidence={"argv": argv, "status": result.returncode})
            raise Cancelled(cause)
        if result.truncated:
            raise ReviewRequired("Native result exceeded the bounded capture; complete evidence was not established")
        if result.returncode != 0:
            kind = command_failure_kind(result)
            finding = self.finding(kind, "Native command failed", evidence=command_evidence(result))
            if "path-or-media" in command_failure_causes(result):
                self.outcome.path_fault = True
            error = CheckError("Command failed with status %s: %s" % (result.returncode, shlex.join(argv)))
            error.command_result, error.finding_id = result, finding["id"]
            raise error
        notices = native_warning_lines(result)
        if notices:
            raise ReviewRequired("Command reported a warning despite status zero: " + "; ".join(notices))
        self._stage_sources.append(result)
        return result

    def optional(self, argv):
        key = tuple(argv)
        if key in self.optional_unavailable:
            self.ui.record("Optional report remains unsupported for this verified invocation: " + shlex.join(argv) + "\n", "debug")
            return None
        if not self.runner.available(argv[0]):
            self.ui.say("Additional report unavailable: " + argv[0] + "; required evidence is collected separately.")
            self.outcome.optional_gaps.append("Optional diagnostic executable unavailable: " + argv[0])
            return None
        original = list(argv)
        self.runner.pause_mode = "boundary"
        result = self.runner.run(argv, timeout=45)
        finding = None
        if result.returncode:
            finding = self.finding(command_failure_kind(result), "Additional report failed; checking a compatible alternative",
                                   "investigating", evidence=command_evidence(result))
        self.outcome.path_fault = self.outcome.path_fault or bool(result.returncode and "path-or-media" in command_failure_causes(result))
        route = None
        for _attempt in range(2):
            if compatibility_rejection(result, argv, runner=self.runner):
                break
            alternative = readonly_diagnostic_fallback(argv, result)
            if alternative is None:
                break
            if route is None:
                route = self.recovery.route("optional-syntax", result, repr(self.device.identity()),
                    "Repeat the same optional read-only report using its supported syntax.", cap=2)
            candidate, reason = alternative
            try:
                replacement = self.recovery.run(route, candidate,
                    before_launch=self.gate if self.active_step is not None else None, timeout=45)
            except RecoveryDenied as exc:
                self.outcome.diagnostic_notes.append(str(exc))
                break
            argv, result = candidate, replacement
            self.ui.say("Read-only diagnostic compatibility: " + reason, "RECOVERY")
            self.outcome.diagnostic_notes.append("Retried optional diagnostic syntax: " + shlex.join(original) + "; " + reason)
            self.outcome.path_fault = self.outcome.path_fault or bool(result.returncode and "path-or-media" in command_failure_causes(result))
        if result.interrupted or result.timed_out or result.returncode < 0:
            raise Cancelled("Diagnostic command did not complete normally")
        if getattr(result, "skipped", False):
            self.outcome.optional_gaps.append("Operator skipped supplementary report: " + shlex.join(argv))
            return None
        if result.truncated:
            self.outcome.limitations.append("Optional diagnostic output truncated in memory; evidence incomplete: " + shlex.join(argv))
            self.ui.say("Optional diagnostic capture exceeded the in-memory limit; no complete diagnostic conclusion is established.", "WARN")
        if optional_diagnostic_unsupported(result):
            note = "Optional report unsupported: " + shlex.join(argv) + "; required checks and test coverage remain unchanged"
            self.optional_unavailable[key] = note
            self.outcome.optional_gaps.append(note)
            if finding:
                self.resolve_finding(finding, note, dict(command_evidence(result), remedy="unsupported-optional"), state="unsupported-optional")
            self.ui.say(note)
            return result
        if result.returncode:
            self.ui.say("Diagnostic unavailable/failed; preserved status and output above, not considered healthy", "WARN")
            kind = command_failure_kind(result)
            if finding:
                self.evidence.transition(finding, "unresolved", "Compatible report did not close the original failure", command_evidence(result))
                if kind != finding["category"]:
                    self.finding(kind, "Alternative diagnostic failed", evidence=command_evidence(result))
            self.outcome.warnings.append("Supplementary diagnostic unresolved: " + shlex.join(argv))
            if kind in ("path-or-media", "timeout", "access"):
                self.outcome.path_fault = self.outcome.path_fault or kind == "path-or-media"
                raise ReviewRequired("Diagnostic indicates a possible path/access fault; further workload is held: " + shlex.join(argv))
            self.ui.say("Independent permitted tests can continue; this unresolved report prevents an unconditional PASS.", "WARN")
            return result
        notices = native_warning_lines(result)
        if notices:
            raise ReviewRequired("Native diagnostic warning requires review before further work: " + "; ".join(notices))
        if finding:
            self.resolve_finding(finding, "Equivalent compatible read-only report completed successfully",
                                 dict(command_evidence(result), remedy="compatibility"))
            self.ui.say("Resolved: compatible report succeeded; original command/status remain in the record.", "RECOVERY")
        return result

    def present_smart(self, obj, title):
        """Present evidence already queried, without an extra device command."""
        native = extract_smart_native(obj)
        self.ui.section(title)
        if not obj:
            self.ui.text("No complete SMART response was available; health remains unverified.", role="warning")
            return
        if not obj.get("device"):
            self.ui.text("Partial SMART response: target binding and health remain unverified.", role="warning")
        actual = obj.get("_disktest_smart_argv", smart_command(self.device)) if isinstance(obj, dict) else smart_command(self.device)
        self.ui.command(actual, label="Source: captured response from this earlier query")
        observation = obj.get("_disktest_observation", {})
        if isinstance(observation, dict) and observation:
            self.ui.text("Observation %s | captured %s | %s" % (observation.get("id", "unknown"),
                observation.get("captured_end_utc") or "time not recorded",
                "complete" if observation.get("complete") else "incomplete"), role="secondary")
        if native is not None:
            self.ui.native_report(native)
        else:
            self.ui.say("The native SMART text is unavailable in this response; the structured fields below are all that can be displayed.", "WARN")
        for line in health_lines(decode_health(obj)):
            self.ui.text(line, "  ")

    def diagnostics(self):
        self.ui.say("Collecting additional native reports; missing optional reports are recorded separately from required test coverage.")
        if self.ui.output == "normal":
            self.ui.text("Deep controller/inquiry output is available with --output native. Its full command responses are retained when debug logging is enabled.")
        for argv in diagnostic_commands(self.device):
            self.optional(argv)
        if self.device.protocol == "nvme" and self.device.selftest_supported is False:
            self.ui.say("NVMe self-test log skipped: controller capability explicitly reports unsupported.")

    def checked_smart(self, final=False):
        """The fresh query after a gate is evidence too, not an unchecked retry."""
        obj, issues = self.probe.smart(self.device)
        self.check_diagnostic_health()
        permitted = runtime_smart_issues_allowed(decode_health(obj), self.config, final=final)
        gap = diagnostic_gap_evidence(self.device, obj, issues, getattr(self.probe, "last_smart_query", {}))
        same_gap = bool(gap and gap == self.device.diagnostic_gap)
        finding = next((item for item in admission_findings(self.device) if item.code == DIAGNOSTIC_EXCEPTION), None)
        authorized_gap = same_gap and finding is not None and validate_exception(self.device, self.base_config, finding)
        safe_read_gap = same_gap and not gap["command_gap"] and not any(step.mutation or step.effect == "self-test" for step in self.plan)
        continued_gap = authorized_gap or safe_read_gap
        if not obj or any(issue not in permitted for issue in issues):
            if not continued_gap:
                raise CheckError("Fresh SMART safety query failed: " + "; ".join(issues))
        if self.device.diagnostic_gap and not same_gap:
            raise ReviewRequired("Diagnostic evidence changed; the prior limited plan or exception cannot authorize changed observations")
        gaps = getattr(self.probe, "last_smart_limitations", [])
        for limitation in gaps:
            if limitation not in self.outcome.limitations:
                self.outcome.limitations.append(limitation)
        if gaps and self.active_step and self.active_step.mutation:
            reasons = operation_gate_reasons(self.device, self.base_config, self.active_step.key)
            if reasons:
                raise ReviewRequired("Required SMART evidence for this mutation is unavailable: " + "; ".join(reasons))
        if any(note in issues for note in ("historical threshold failure", "historical error records", "self-test failure records")):
            self.outcome.warnings.append("SMART history requires interpretation: " + "; ".join(issues))
        validate_smart_binding(self.device, obj)
        for note in getattr(self.probe, "last_smart_recovered", []):
            if note not in self.outcome.diagnostic_notes:
                self.outcome.diagnostic_notes.append(note)
        if not final:
            self.check_health_delta(decode_health(obj))
        return obj

    def run_selftest(self, kind):
        self.gate()
        obj = self.checked_smart()
        running, previous, summary = selftest_state(obj, self.device.protocol)
        if running:
            raise CheckError("A self-test is already active; do not overwrite or abort it")
        if selftest_skip_reason(self.device, self.config):
            why = kind + " self-test: " + selftest_skip_reason(self.device, self.config)
            self.outcome.limitations.append(why)
            self.ui.say("UNAVAILABLE: " + why, "WARN")
            self.operation_proof(kind, "fresh-firmware-result", {"unavailable": why})
            return
        if not obj or running is None:
            self.outcome.limitations.append(kind + " self-test status cannot be interpreted safely")
            self.ui.say("UNAVAILABLE: self-test status parser has no supported result; no test started", "WARN")
            self.operation_proof(kind, "fresh-firmware-result", {"unavailable": "Uninterpretable current status"})
            return
        before_source = self.smart_source(obj)
        argv = selftest_command(self.device, kind)
        wait_limit = selftest_wait_seconds(self.device, self.config, kind)
        self.ui.text(selftest_wait_description(self.device, self.config, kind))
        result = self.runner.run(argv, timeout=45)
        self.last_result = result
        if result.interrupted or result.timed_out:
            raise Cancelled("Self-test start outcome uncertain; do not start another operation")
        acceptable = result.returncode == 0 or (self.device.protocol != "nvme" and result.returncode >= 0 and not result.returncode & 7)
        if not acceptable:
            raise CheckError("Self-test start failed; unsupported cannot be inferred from every failure")
        notices = native_warning_lines(result)
        if notices:
            raise ReviewRequired("Self-test start reported a warning; autonomous test may already be active: " + "; ".join(notices))
        start = time.monotonic()
        seen_running = False
        execution_witness = False
        witness_source = None
        wanted = 1 if kind == "short" else 2
        while True:
            if time.monotonic() - start > wait_limit:
                raise Cancelled("Self-test deadline reached without proven completion; autonomous test may still be active")
            if not self.runner.simulated:
                try:
                    poll_deadline = time.monotonic() + self.config.poll_seconds
                    while time.monotonic() < poll_deadline:
                        self.ui.progress("%s self-test active; elapsed %.0fs; next status in %.0fs; device continues independently" %
                                         (kind, time.monotonic() - start, max(0, poll_deadline - time.monotonic())))
                        self.idle_wait(min(1.0, max(0, poll_deadline - time.monotonic())),
                                       "%s self-test polling" % kind, autonomous=True)
                except SkipStep:
                    # Autonomous firmware cannot be suspended by SIGSTOP.
                    # Do not start host I/O against a possibly active test.
                    raise Cancelled("Skip requested while autonomous self-test may still be active; procedure stopped safely. Inspect the firmware result before a new run")
            if self.ui.debug:
                self.ui.say("Polling %s self-test via smartctl --json=o -x (read-only status query)" % kind)
            self.watch_target()
            current, issues = self.probe.smart(self.device, announce=False)
            validate_smart_binding(self.device, current)
            if any(note not in self.device.telemetry_limitations for note in getattr(self.probe, "last_smart_limitations", [])):
                raise CheckError("Self-test polling found a new unapproved SMART telemetry limitation")
            self.check_health_delta(decode_health(current))
            temperature_guard(self.device, self.config, decode_health(current))
            running, record, summary = selftest_state(current, self.device.protocol)
            allowed = runtime_smart_issues_allowed(decode_health(current), self.config)
            if running is None or any(x not in allowed for x in issues):
                raise CheckError("Self-test polling failed; completion cannot be inferred")
            if running:
                seen_running = True
                if self.device.protocol == "ata":
                    raw = current.get("ata_smart_data", {}).get("self_test", {}).get("status", {}).get("value")
                    execution_witness = execution_witness or (exact_int(raw) is not None and raw <= 255 and raw >> 4 == 15)
                elif self.device.protocol == "nvme":
                    op = current.get("nvme_self_test_log", {}).get("current_self_test_operation", {}).get("value")
                    execution_witness = execution_witness or (exact_int(op) == wanted)
                elif self.device.protocol == "scsi":
                    entry = current.get("scsi_self_test_0", {})
                    execution_witness = execution_witness or (exact_int(entry.get("result", {}).get("value")) == 15 and exact_int(entry.get("code", {}).get("value")) == wanted)
                if execution_witness and witness_source is None:
                    witness_source = self.smart_source(current)
                percent = selftest_percent(current, self.device.protocol)
                progress = ("%s%% complete; ETA unknown" % percent) if percent is not None else "progress unavailable; ETA unknown"
                self.ui.progress("%s self-test RUNNING; elapsed %.0fs; %s" % (kind, time.monotonic() - start, progress))
                continue
            if self.device.protocol == "ata":
                execution = current.get("ata_smart_data", {}).get("self_test", {}).get("status", {}).get("value")
                if exact_int(execution) is None or execution > 255 or execution >> 4 != 0:
                    raise CheckError("ATA execution status does not report successful completion")
            fresh = bool(record and (previous is None or record[2] != previous[2] or execution_witness))
            if not record or not fresh:
                # Mere disappearance of a native SCSI progress line is not a completion witness.
                raise CheckError("Self-test is idle but no fresh result was established; %s" % summary)
            if record[1] != wanted:
                raise CheckError("Newest self-test result does not match requested short/extended test")
            if self.ui.debug or self.ui.output == "native":
                self.ui.say("Audited completion record: " + record[2])
            else:
                self.ui.say("Self-test result: " + summary)
            native_result = native_selftest_result(current)
            if native_result:
                if self.ui.show_native:
                    self.ui.native_report(native_result)
                else:
                    self.ui.record(native_result, "native")
            elif self.ui.show_native:
                self.ui.native_report("Captured self-test entry (structured native response): " + record[2] + "\n")
            if not record[0]:
                raise CheckError("Self-test completed unsuccessfully: " + summary)
            source = self.smart_source(current)
            sense_source = getattr(self.probe, "last_sense_result", None)
            self.operation_proof(kind, "fresh-firmware-result",
                {"requested_kind": kind, "record": list(record), "previous": list(previous) if previous else None,
                 "matching_execution_witness": execution_witness, "seen_running": seen_running},
                [before_source, result] + ([witness_source] if witness_source is not None else []) + [source] +
                ([sense_source] if sense_source is not None else []))
            self.ui.say("Fresh %s self-test completed successfully%s" % (kind, " after observed running state" if seen_running else ""), "PASS")
            return

    def flush(self, target=None):
        target = target or self.target()
        results = []
        for argv in flush_commands(self.device, target, self.target()):
            results.append(self.required(argv, timeout=120))
        return results

    def refresh_partitions(self):
        commands = partition_refresh_commands(self.target(), self.config)
        self.required(commands[0], timeout=30)
        self.required(commands[1], timeout=25)
        current = self.probe.discover(self.device.path, verbose=False)
        if current.identity() != self.device.identity() or current.sg != self.device.sg:
            raise IdentityConflict("Target identity changed during partition refresh")
        self.check_diagnostic_health()
        return current

    def prepare(self):
        current = self.gate()
        for child in current.children:
            target = self.pin(child.path, child.major_minor, True)
            self.gate()
            self.required(wipe_command(target), timeout=120)
            self.flush(target)
        self.close_child_pins()
        self.gate()
        start, size = scratch_layout(self.device, self.config.scratch_bytes)
        commands = partition_commands(self.target(), start, size)
        self.required(commands[0], timeout=120)
        self.gate()
        self.required(commands[1], timeout=120)
        current = self.refresh_partitions()
        children = [x for x in current.children if x.start == start and x.size == size]
        if len(children) != 1 or len(current.children) != 1:
            raise CheckError("New partition topology/start/length differs from planned range")
        self.partition = children[0]
        self.ui.say("Verified scratch partition %s: offset=%s length=%s" % (self.partition.path, start, size))
        self.outcome.final_state = "temporary GPT/partition exists; cleanup not yet verified"
        self.operation_proof("prepare", "scratch-topology-verified", {"child": dataclasses.asdict(self.partition)})

    def fio(self, target, offset, size, mode):
        # Large whole-device sizes need an exact aligned remainder. fio direct sizes must be checked.
        total_read = total_write = 0
        for argv, length in fio_commands(self.device, target, offset, size, mode, self.config):
            self.gate()
            result = self.required(argv)
            data = parse_fio_result(result)
            read_bytes, write_bytes = fio_coverage(data, length, mode)
            for line in fio_result_lines(data):
                if self.ui.show_native:
                    self.ui.native_report(line + "\n")
                else:
                    self.ui.record(line + "\n", "native")
            total_read += read_bytes
            total_write += write_bytes
            native_offset = int(next(item.split("=", 1)[1] for item in argv if item.startswith("--offset=")))
            absolute = native_offset + (self.partition.start if self.partition is not None and target == self.part_target() else 0)
            self.record_range("compare", absolute, read_bytes, result, target)
            self.record_range("read", absolute, read_bytes, result, target)
            if write_bytes:
                write = self.record_range("write", absolute, write_bytes, result, target)
                barriers = self.flush(target)
                self.record_range("persist", absolute, write_bytes, barriers, target, dependencies=(write["id"],))
        self.ui.say("Exact verification complete: read/compared=%s bytes, written=%s bytes" % (total_read, total_write), "PASS")

    def filesystem(self):
        self.gate()
        part = self.part_target()
        self.required(mkfs_command(part, self.config), timeout=300)
        self.flush(part)
        self.required(fsck_command(part), timeout=300)
        self.operation_proof("filesystem", "filesystem-checked", {"endpoint": part, "parent_endpoint": self.target(), "filesystem": "ext4"})

    def teardown(self):
        self.gate()
        part = self.part_target()
        self.flush(part)
        self.required(wipe_command(part), timeout=120)
        self.flush(part)
        self.close_child_pins()
        self.gate()
        # Only this reviewed parent-cleanup transition may remove the expected
        # scratch node. Live identity/consumer checks continue throughout; any
        # error retains the pending state and prevents another workload gate.
        self._topology_pending = True
        self.required(wipe_command(self.target()), timeout=120)
        self.flush()
        current = self.refresh_partitions()
        if current.children:
            raise CheckError("Partition children remain after requested cleanup")
        result = self.required(wipe_command(self.target(), True), timeout=30)
        signatures = parse_json(result).get("signatures")
        if not isinstance(signatures, list):
            raise CheckError("Cleanup signature response missing/malformed; absence of signatures not established")
        if signatures:
            raise CheckError("Recognized parent signatures remain after cleanup")
        self.partition = None
        self._topology_pending = False
        self.outcome.final_state = "unpartitioned; no recognized signatures (payload may remain)"
        self.operation_proof("teardown", "cleanup-observed", {"children": [], "signatures": []})

    def close_child_pins(self):
        # A child block FD can keep a partition in use during BLKRRPART.
        # Close it AFTER writeback and BEFORE replacing the parent table.
        for path, fdpath in list(self.pinned.items()):
            if path != self.device.path:
                fd = int(fdpath.rsplit("/", 1)[-1])
                self.runner.pass_fds.remove(fd)
                self.fds.remove(fd)
                os.close(fd)
                del self.pinned[path]

    def dd_read(self, target, size, count_full=True):
        completed_offset = 0
        for argv, length in read_commands(self.device, self.config, target, size):
            recovered_finding = None
            if self.read_backend_fallback and Path(argv[0]).name == "fio":
                argv = ["--ioengine=psync" if x.startswith("--ioengine=") else "--iodepth=1" if x.startswith("--iodepth=") else x for x in argv]
            self.gate()
            try:
                result = self.required(argv)
            except CheckError as exc:
                failed = getattr(exc, "command_result", None)
                if not fio_read_initialization_rejected(argv, failed, self.runner):
                    raise
                recovered_finding = next((finding for finding in self.outcome.findings
                                          if finding["id"] == getattr(exc, "finding_id", None)), None)
                if recovered_finding is None:
                    raise
                alternative = ["--ioengine=psync" if x.startswith("--ioengine=") else "--iodepth=1" if x.startswith("--iodepth=") else x for x in argv]
                route = self.recovery.route("read-engine", failed, repr(self.device.identity()),
                    "Async initialization was rejected. Retry the same read-only range with psync/depth 1; no writes are added.", cap=1)
                try:
                    result = self.recovery.dispatch(route, alternative, lambda: self.required(alternative), before_launch=self.gate)
                except RecoveryDenied as denied:
                    self.outcome.diagnostic_notes.append(str(denied))
                    raise exc
                self.ui.say("Async read initialization was rejected. Retried the same read-only range with psync/depth 1; no writes were added.", "RECOVERY")
                argv = alternative
                self.read_backend_fallback = True
            if argv[0] == "fio":
                data = parse_fio_result(result)
                fio_coverage(data, length, "read")
                for line in fio_result_lines(data):
                    if self.ui.show_native:
                        self.ui.native_report(line + "\n")
                    else:
                        self.ui.record(line + "\n", "native")
            else:
                matches = re.findall(r"(?:^|[\r\n])(\d+) bytes[^\r\n]*copied", result.stderr + result.stdout)
                if not matches or int(matches[-1]) != length:
                    raise CheckError("dd did not prove exact requested byte coverage")
            if recovered_finding is not None:
                self.resolve_finding(recovered_finding, "Equivalent synchronous read proved the exact approved range after asynchronous initialization was rejected",
                                     dict(command_evidence(result), remedy="compatibility", range_start=completed_offset, range_bytes=length))
            if count_full:
                self.record_range("read", completed_offset, length, result, target)
            completed_offset += length
        self.ui.say("Exact direct-read coverage: %s bytes" % size, "PASS")

    def zero(self):
        self.gate()
        result = self.required(zero_command(self.target(), self.device.size, self.device, self.config))
        matches = re.findall(r"(?:^|[\r\n])(\d+) bytes[^\r\n]*copied", result.stderr + result.stdout)
        if not matches or int(matches[-1]) != self.device.size:
            raise CheckError("Zero write did not prove exact full-capacity coverage")
        write = self.record_range("write", 0, self.device.size, result)
        barriers = self.flush()
        self.record_range("persist", 0, self.device.size, barriers, dependencies=(write["id"],))
        self.outcome.full_written_bytes = self.device.size
        self.outcome.final_state = "unpartitioned; full exposed range zero-written and persistence barriers completed; no full readback claimed"
        self.operation_proof("zero", "full-write-persisted")

    def post(self):
        if self.policy.profile != "inventory":
            current = self.probe.discover(self.device.path, verbose=False)
            if current.identity() != self.device.identity() or current.sg != self.device.sg:
                raise CheckError("Final diagnostics cannot be attributed to a changed target")
            self.check_diagnostic_health()
            obj = self.checked_smart(final=True)
            issues = getattr(self.probe, "last_smart_issues", [])
        else:
            obj, issues = self.probe.smart(self.device)
        final_source = self.smart_source(obj)
        if (issues or not obj) and hasattr(self.runner, "show_diagnostics"):
            self.runner.show_diagnostics()
        if not obj:
            self.outcome.limitations.append("Final health telemetry unavailable")
        if any(x in issues for x in ("invalid invocation", "device open/identity failed", "a command failed")):
            bucket = self.outcome.limitations if self.policy.profile == "inventory" else self.outcome.failures
            bucket.append("Final SMART evidence has command/identity errors: " + "; ".join(issues))
        final = decode_health(obj)
        if ("current attribute threshold failure" in issues or
                "current health failure" in issues and not thermal_only_health(final)):
            self.outcome.failures.append("Final SMART status reports current failure")
        if any(x in issues for x in ("historical threshold failure", "historical error records", "self-test failure records")):
            self.outcome.warnings.append("SMART history requires interpretation: " + "; ".join(issues))
        self.outcome.final_health = final
        self.observe_temperatures([final.get("temperature")])
        self.present_smart(obj, "Final SMART / health evidence")
        failures, warnings = compare_health(self.baseline, final)
        self.outcome.failures += failures
        self.outcome.media_failed = self.outcome.media_failed or bool(failures)
        old_crc, new_crc = self.baseline.get("attributes", {}).get("199"), final.get("attributes", {}).get("199")
        if type(old_crc) is int and type(new_crc) is int and new_crc > old_crc and ata_counter_known(self.baseline, "199") and ata_counter_known(final, "199"):
            self.outcome.path_fault = True
        self.outcome.warnings += warnings
        self.record_thermal_health(final, final=True,
            complete=bool(obj) and not any(issue not in runtime_smart_issues_allowed(final, self.config)
                                          or issue == "current health failure" for issue in issues))
        if self.ui.debug:
            self.ui.say("Health delta: " + json.dumps({"before": self.baseline, "after": final,
                                                     "failures": failures, "warnings": warnings}, sort_keys=True))
        else:
            self.ui.say("Health comparison: " + ("; ".join(failures + warnings) if failures or warnings else "no new issue found in the checked fields"))
        self.diagnostics()
        self.kernel_evidence()
        self.operation_proof("post", "health-delta-assessed", {"health_available": bool(obj), "issues": list(issues)},
                             [final_source] if final_source is not None else [])

    def capture_kernel_context(self):
        """Capture host-only journal boundaries; never clear the shared kernel log."""
        if self.runner.simulated or self.kernel_context:
            return
        try:
            def host_context():
                boot = read_text("/proc/sys/kernel/random/boot_id").strip().replace("-", "")
                if not re.fullmatch(r"[0-9a-f]{32}", boot):
                    raise CheckError("Host boot identifier unavailable")
                clock = getattr(time, "CLOCK_MONOTONIC", None)
                stamp = int(time.clock_gettime(clock) * 1000000) if clock is not None else None
                return {"boot_id": boot, "start_us": stamp, "cursor": ""}
            self.kernel_context = self.runner.local_io("Recording kernel evidence boundary", host_context, timeout=15)
            if self.config.command_backends.get("kernel", "journalctl") == "journalctl" and self.runner.available("journalctl"):
                result = self.runner.run(["journalctl", "--dmesg", "--no-pager", "--show-cursor", "-n", "0", "-o", "json"], timeout=15, display=False)
                if result.interrupted or result.timed_out:
                    raise Cancelled("Kernel boundary query interrupted; no workload started")
                if result.returncode == 0 and not result.truncated:
                    match = re.search(r"^-- cursor: (\S+)\s*$", result.stdout, re.M)
                    if match:
                        self.kernel_context["cursor"] = match[1]
            if not self.kernel_context.get("cursor"):
                self.outcome.optional_gaps.append("Kernel cursor unavailable; the bounded time-window fallback may omit events after wall-clock changes")
        except Cancelled:
            raise
        except (CheckError, OSError, ValueError, AttributeError) as exc:
            self.outcome.optional_gaps.append("Kernel interval boundary unavailable: " + str(exc))

    def kernel_evidence(self):
        backend = self.config.command_backends.get("kernel", "journalctl")
        if self.runner.simulated:
            return
        if not self.runner.available(backend):
            self.outcome.optional_gaps.append("Supplementary kernel interval evidence unavailable through " + backend)
            return
        if self.device.identity() != self.kernel_epoch:
            self.outcome.stopped_unsafe = True
            raise IdentityConflict("Target identity changed; kernel events cannot be attributed to the approved epoch")
        context = self.kernel_context
        structured = backend == "journalctl" and bool(context.get("cursor"))
        argv = (["journalctl", "--dmesg", "--boot=" + context["boot_id"],
                 "--after-cursor=" + context["cursor"], "--no-pager", "-o", "json"] if structured
                else kernel_interval_command(self.kernel_since, backend))
        result = self.optional(argv)
        if (structured and result and result.returncode != 0
                and not compatibility_rejection(result, argv, runner=self.runner)):
            original = argv
            argv = kernel_interval_command(self.kernel_since, backend)
            route = self.recovery.route("kernel-syntax", result, repr(self.device.identity()),
                "Collect the bounded kernel time interval after cursor syntax was rejected; clock-change limits remain explicit.", cap=1)
            try:
                result = self.recovery.dispatch(route, argv, lambda: self.optional(argv))
            except RecoveryDenied as exc:
                self.outcome.diagnostic_notes.append(str(exc))
                return
            self.ui.say("Journal cursor query was rejected. Using the bounded time interval; event coverage may be incomplete after clock changes.", "RECOVERY")
            structured = False
            self.outcome.optional_gaps.append("Kernel cursor query unavailable; time-window fallback used with explicitly limited interval evidence")
            if result and result.returncode == 0:
                for finding in self.outcome.findings:
                    if finding.get("evidence", {}).get("argv") == original and finding.get("state") in ("unresolved", "investigating"):
                        self.resolve_finding(finding, "Equivalent bounded kernel report collected; cursor-specific limitation remains supplementary",
                            dict(command_evidence(result), remedy="compatibility", notice="Supplementary diagnostic unresolved: " + shlex.join(original)))
        if not result or result.returncode != 0:
            return
        records, gaps = kernel_records(result.stdout, context.get("boot_id", ""), context.get("start_us"), structured)
        self.outcome.optional_gaps += gaps
        if not records:
            self.outcome.optional_gaps.append("No attributable retained kernel entries in this interval; absence is not proof no transport event occurred")
        count_other = 0
        for record in records:
            # A journal record is one event; multiline sense/CDB text keeps its
            # own endpoint context. Never join interleaved messages from drives.
            faults = [line for line in record["message"].splitlines() if kernel_fault_line(line)]
            if not faults:
                continue
            key = record["cursor"] or hashlib.sha256(record["message"].encode("utf-8", "replace")).hexdigest()
            if key in self.kernel_seen:
                continue
            self.kernel_seen.add(key)
            scope = kernel_event_scope(record["message"], self.device)
            if scope == "other":
                count_other += 1
                self.finding("kernel-context", "Kernel event identifies another device/path", "not-applicable",
                             "Preserved for audit; not attributed to the selected drive", record)
                continue
            if scope == "boilerplate":
                continue
            if scope in ("target", "shared"):
                self.outcome.path_fault = True
                message = "Target/path kernel fault requires investigation" if scope == "target" else "Shared-controller kernel fault requires investigation"
                self.finding("connection", message, "open-required", evidence=dict(record, scope=scope))
                self.ui.say(message + ": " + " | ".join(faults), "WARN")
            else:
                self.finding("kernel-attribution", "Kernel fault cannot be reliably assigned to a device/path", "open-required", evidence=record)
                self.ui.say("Unattributed kernel event: " + " | ".join(faults), "WARN")
        if count_other:
            self.outcome.diagnostic_notes.append("%s kernel fault/reset event(s) identify another device/path; retained as context, not attributed to this disk" % count_other)

    def detach(self):
        if self.config.remove != "scsi":
            raise CheckError("Automatic USB/PCI/NVMe removal is not implemented without verified shared-unit ownership; use platform removal procedure")
        if not self.config.hotplug_confirmed or not self.config.slot or self.device.protocol == "nvme" or not self.device.sg:
            raise CheckError("SCSI removal requires explicit hotplug confirmation, recorded slot and mapped generic endpoint")
        self.gate()
        self.flush()
        if self.device.media == "hdd":
            self.required(stop_command(self.device), timeout=120)
        if not self.runner.simulated and read_text(Path(self.device.sys_path) / "diskseq") != self.device.diskseq:
            raise IdentityConflict("Device instance changed before detach; no removal performed")
        # Clear inherited data descriptors only after all work and flushes completed.
        for fd in self.fds:
            self.runner.pass_fds.remove(fd)
            os.close(fd)
        self.fds = []
        self.pinned = {}
        if not self.runner.simulated:
            target = Path(detach_path(self.device))
            self.ui.say("Internal sysfs operation: write '1' to " + str(target))
            def detach_request():
                with target.open("w") as stream:
                    stream.write("1\n")
                return {"request_written": True}
            self.runner.local_io("Requesting approved local SCSI detach", detach_request, timeout=30.0)
            deadline = time.monotonic() + 15
            while Path(self.device.sys_path).exists() and time.monotonic() < deadline:
                time.sleep(0.25)
            if Path(self.device.sys_path).exists():
                raise CheckError("Detach did not remove the established device instance")
        self.ui.say("OS detach complete for recorded slot %s; physical removal is allowed only by the confirmed platform hotplug procedure" % self.config.slot, "PASS")
        self.outcome.final_state += "; OS detached"
        self.operation_proof("remove", "local-detach-observed", {"instance_absent": True, "diskseq": self.device.diskseq,
                             "slot": self.config.slot, "simulated": self.runner.simulated})

    def preflight(self):
        checkpoint_log(self.ui, self.device, self.runner)
        self.capture_kernel_context()
        profile = self.policy.profile
        if profile == "inventory":
            return
        if self.config.job_check != "yes":
            raise JobNotReady("Work-order and intended-system checks are unconfirmed. Review the displayed procedure; interactive confirmation or --job-checked is required before any test.")
        for gap in self.device.telemetry_limitations:
            if gap not in self.outcome.limitations:
                self.outcome.limitations.append(gap)
        expect_identity(self.device, self.config)
        if not self.runner.simulated and os.geteuid() != 0:
            raise CheckError("Live qualification requires root; run it deliberately with appropriate privileges")
        if any(step.mutation for step in self.plan):
            if not self.config.allow_destructive:
                raise CheckError("This procedure erases data: explicit --allow-destructive or interactive start authorization is required")
            if not self.runner.simulated and not self.config.audited and not (self.config.expect_serial or self.config.expect_id):
                raise CheckError("Argument-mode mutation requires --expect-serial or --expect-id matching this target")
        tools_needed = required_tools(self.device, self.config, profile)
        if any(step.key == "remove" for step in self.plan) and (self.config.remove != "scsi" or not self.config.hotplug_confirmed or not self.config.slot):
            raise CheckError("Only explicit confirmed local SCSI hotplug removal is automated")
        missing = sorted(t for t in tools_needed if not self.runner.available(t))
        if missing:
            raise CheckError("Required programs missing: " + ", ".join(missing) + "; no automatic installation")
        if "fio" in tools_needed:
            result = self.required(["fio", "--version"], timeout=15)
            if not re.match(r"fio-\d", result.stdout.strip()):
                raise CheckError("Executable named fio is not the expected Flexible I/O Tester")
        if not self.runner.simulated:
            lease = getattr(self.probe, "ownership", None)
            if lease is not None:
                lease.claim(self.device, stable=True)
            else:
                self.lock = Ownership(self.device.lock_key())
                self.runner.pass_fds.append(self.lock.acquire())
        self.wait_existing_selftest()
        self.gate()
        obj = self.checked_smart()
        self.baseline_obj = obj
        self._baseline_source = self.smart_source(obj)
        running, _record, _summary = selftest_state(obj, self.device.protocol)
        if running:
            raise CheckError("An autonomous self-test is already running, even though this plan may omit self-tests")
        if running is None and self.device.selftest_supported is not False:
            raise CheckError("Cannot prove autonomous self-test idle; this plan cannot start a workload")
        if self.config.step and not sys.stdin.isatty():
            raise CheckError("--step requires an interactive terminal; no unattended pause can be answered")
        self.target()

    def wait_existing_selftest(self):
        """Wait for observed firmware work, never abort somebody else's test."""
        if self.device.selftest_active is not True:
            return
        route = self.recovery.route("existing-firmware-wait", target_epoch=repr(self.device.identity()),
            reason="Wait for the previously active firmware test using bounded read-only state queries; do not abort or credit that earlier test.")
        self.recovery.authorize(route)
        deadline = time.monotonic() + selftest_wait_seconds(self.device, self.config, "long")
        self.ui.say("A firmware self-test is already running. Waiting for it to become idle before any host test; it will not be aborted or credited as our own test.", "RECOVERY")
        finding = self.finding("existing-operation", "Firmware test already active", "investigating")
        while True:
            self.watch_target()
            obj, issues = self.recovery_observe(route, lambda: self.probe.smart(self.device, announce=False))
            validate_smart_binding(self.device, obj)
            health = decode_health(obj)
            allowed = runtime_smart_issues_allowed(health, self.config)
            if any(issue not in allowed for issue in issues):
                raise ReviewRequired("Existing self-test state cannot be safely observed: " + "; ".join(issues))
            self.record_thermal_health(health)
            running, _record, summary = selftest_state(obj, self.device.protocol)
            if running is False:
                self.resolve_finding(finding, "Firmware now reports idle; full eligibility is revalidated before any workload",
                                     {"identity": list(self.device.identity()), "selftest_running": False, "state_summary": summary})
                self.device.selftest_active = False
                self.ui.say("Existing test is idle. Rechecking target and required health before continuing.", "RECOVERY")
                return
            if running is None:
                raise ReviewRequired("Existing self-test state is unknown; no host workload started")
            temperature_guard(self.device, self.config, decode_health(obj))
            if time.monotonic() >= deadline:
                raise Cancelled("Existing self-test wait reached its deadline; firmware may still be active")
            self.ui.progress("Waiting for existing firmware test: %s; ETA unavailable; remaining wait budget %.0fs" % (summary, max(0, deadline - time.monotonic())))
            if not self.runner.simulated:
                try:
                    self.idle_wait(min(self.config.poll_seconds, max(0, deadline - time.monotonic())),
                                   "Waiting for an existing firmware test", autonomous=True)
                except SkipStep:
                    raise Cancelled("Wait skipped; no overlap with the existing firmware test was permitted")

    def run_operation(self, step):
        """The code-owned registry is the only dispatch map; data cannot add code."""
        spec = OPERATION_BY_KEY.get("baseline" if step.key == "inventory" else step.key)
        if spec is None or not spec.handler:
            raise CheckError("No validated executor for operation " + step.key)
        handler = getattr(self, spec.handler, None)
        if not callable(handler):
            raise CheckError("Registered operation has no callable executor: " + step.key)
        handler(*spec.arguments)

    def baseline_evidence(self):
        self.present_smart(self.baseline_obj, "Initial SMART / health evidence")
        self.diagnostics()
        key = "inventory" if self.policy.profile == "inventory" else "baseline"
        source = getattr(self, "_baseline_source", None)
        self.operation_proof(key, "diagnostics-retained", {"health_available": bool(self.baseline_obj)},
                             [source] if source is not None else [])

    def front_sample(self):
        if self.partition is None:
            raise CheckError("Front sample requires the verified scratch partition")
        self.fio(self.part_target(), 0, min(self.config.sample_bytes, self.partition.size) // self.device.logical * self.device.logical, "sample")
        self.operation_proof("front", "sample-integrity")

    def compare_full_zero(self):
        self.fio(self.target(), 0, self.device.size, "compare")
        self.outcome.full_compared_bytes = self.device.size
        self.outcome.final_state = "unpartitioned; entire exposed logical range independently compared equal to zero"
        self.operation_proof("compare", "full-expected-data-comparison")

    def tail_sample(self):
        length = min(self.config.sample_bytes, self.device.size) // self.device.logical * self.device.logical
        self.fio(self.target(), self.device.size - length, length, "sample")
        self.outcome.final_state = "unpartitioned; verified tail sample payload remains; no sanitization claim"
        self.operation_proof("tail", "sample-integrity")

    def full_read(self):
        self.dd_read(self.target(), self.device.size)
        self.operation_proof("read", "full-host-read")

    def final_discard(self):
        self.gate()
        try:
            result = self.required(discard_command(self.target(), self.device), timeout=self.config.timeout or 600)
        except CheckError:
            result = getattr(self, "last_result", None)
            if (result is None or result.interrupted or result.timed_out or getattr(result, "skipped", False)
                    or not re.search(r"(?:operation |discard.*)not supported|does not support discard", result.stdout + result.stderr, re.I)):
                raise
            self.outcome.limitations.append("Selected final discard is unsupported or incomplete on this path; no alternate mutation was attempted")
            self.outcome.final_state = "deallocation not established; partial effects cannot be excluded; preceding test evidence retained"
            self.ui.say("Discard unavailable. Keeping the completed tests and collecting final health; this does not demonstrate a media failure.", "WARN")
            self.operation_proof("discard", "deallocation-completed", {"unavailable": "Selected deallocation unsupported or incomplete"})
            return
        barriers = self.flush()
        self.record_range("deallocate", 0, self.device.size, [result] + barriers)
        self.outcome.final_state = "unpartitioned; deallocation completed; read values unspecified; not sanitization"
        self.operation_proof("discard", "deallocation-completed")

    def approved_detach(self):
        if (self.outcome.stopped_unsafe or self.outcome.media_failed or self.outcome.thermal_fault or self.outcome.path_fault
                or self.open_notices() or self.open_findings() or self.missing_requirements(ignore_remove=True)):
            raise CheckError("Unresolved qualification prevents automatic removal; retain the target for diagnosis")
        self.detach()

    def missing_requirements(self, ignore_remove=False):
        return self.evidence.missing_requirements(self.required_steps, ignore_remove)

    def open_notices(self):
        """Retain readable history; only exact, evidenced closures cease to hold."""
        return self.evidence.open_notices()

    def conclude(self):
        assessment = self.evidence.assess(self.required_steps, self.policy.profile,
                                          transfer_required=self.policy.transfer_required)
        self.outcome.required_missing = list(assessment.required_missing)
        self.outcome.disposition = assessment.disposition
        self.outcome.assessment = assessment
        self.outcome.operation_states = operation_evidence_projection(self.device, self.base_config, self.policy, self.outcome)
        return assessment.verdict

    def continue_independent_after(self, step, error):
        """An unavailable read backend blocks its evidence, not unrelated work.

        Only an explicit pre-execution capability rejection qualifies. Timeouts,
        access/identity/path faults, possible mutations and firmware-start
        uncertainty still stop progression. This does not mark the failed step
        complete or remove its original requirement.
        """
        if (isinstance(error, Cancelled) or getattr(self.runner, "quit_confirmed", False)
                or getattr(self.runner, "stop_reason", "")):
            return False
        result = getattr(error, "command_result", None)
        if (step.mutation or step.effect not in ("observe", "read")
                or result is None or result.returncode <= 0 or result.interrupted or result.timed_out or result.truncated
                or result.skipped or compatibility_rejection(result, result.argv, runner=self.runner)
                or self.outcome.media_failed or self.outcome.path_fault
                or (self.outcome.thermal_fault and self.config.max_temperature != 0) or self.outcome.stopped_unsafe
                or self.ui.output_failed or getattr(self.runner, "active", None) is not None or getattr(self.runner, "blocked_reason", "")):
            return False
        route = self.recovery.route("independent-continuation", result, repr(self.device.identity()),
            reason=step.title + " is unavailable. Leave its requirement incomplete and continue only independent steps already approved.")
        if self.recovery.available(route):
            return False
        with self.recovery.safety():
            current = self.revalidate()
        expect_identity(current, self.config)
        if current.identity() != self.device.identity():
            self.outcome.stopped_unsafe = True
            raise IdentityConflict("Target identity changed during compatibility investigation")
        temperature_guard(self.device, self.config, current.health)
        self.check_health_delta(current.health)
        reasons = operation_gate_reasons(current, self.base_config, "")
        if reasons:
            return False
        try:
            self.recovery.authorize(route)
        except RecoveryDenied:
            return False
        self.recovery.event(route, "initial-selection", step=step.key,
            reason="Remaining independent approved operations are initial selections; no optional replacement command was launched",
            requirement_preserved=step.required)
        native, _ = diagnostic_excerpt((result.stderr or result.stdout).splitlines(), limit=1, line_limit=160)
        cause = native[0] if native else Path(result.argv[0]).name + " rejected the requested operation"
        self.finding("required-capability" if step.required else "optional-capability", step.title + " could not start: " + cause,
                     "open-required" if step.required else "unsupported-optional",
                     "Known read-only command capability rejection; target revalidated; independent permitted steps may continue",
                     {"argv": result.argv, "status": result.returncode, "error": str(error), "requirement_preserved": step.required})
        # Close the command-cause finding into the scoped missing requirement.
        for finding in self.outcome.findings[:-1]:
            if finding.get("id") == getattr(error, "finding_id", None) and finding.get("state") == "unresolved":
                self.resolve_finding(finding, "Command capability rejection classified; coverage requirement remains open",
                    dict(command_evidence(result), step=step.key, requirement_preserved=True, remedy="classified-capability"))
        self.ui.say("This read-only command is unavailable on this host. The step remains incomplete; continuing independent approved steps after target revalidation.", "RECOVERY")
        return True

    def checkpoint_session(self, status="running", stage="", message=""):
        """Save restart selections after the primary evidence is synchronized."""
        journal = self.recovery_journal
        if journal is not None and journal.enabled:
            journal.checkpoint(status=status, stage=stage, outcome=self.outcome, message=message)
        else:
            checkpoint_log(self.ui, self.device, self.runner)
        if journal is not None and not journal.enabled and journal.path and journal.failure_reason != self._recovery_notice:
            self._recovery_notice = journal.failure_reason
            self.ui.text(journal.failure_reason + "; keep the primary log and review a new procedure manually.", role="warning")

    def internal_failure(self, error, phase="execution"):
        record = dict(bounded_exception_context(error), phase=phase)
        self.outcome.internal_errors.append(record)
        first = record["chain"][0]
        message = "Internal %s failure: %s: %s" % (phase, first["type"], first["message"])
        self.outcome.failures.append(message)
        self.runner.blocked_reason = message
        self.outcome.diagnostic_notes.append(
            "An internal application defect stopped progression. No optional device investigation was started; existing evidence and worker custody are retained.")
        try:
            self.ui.record("Internal fault: " + json.dumps(record, sort_keys=True) + "\n", "debug")
        except BaseException as secondary:
            self.outcome.session_failures.append("Internal-fault projection failed: " + type(secondary).__name__)

    def finalize_action(self, name, action):
        """Attempt one eligible action exactly once and retain any secondary error."""
        try:
            action()
            result = FinalizationAction(name, "completed")
        except BaseException as exc:
            detail = bounded_exception_context(exc)
            if isinstance(exc, FinalizationError):
                detail["independent_causes"] = [bounded_exception_context(item) for item in exc.causes]
            result = FinalizationAction(name, "failed", detail)
            first = detail["chain"][0]
            self.outcome.session_failures.append("%s: %s: %s" % (name, first["type"], first["message"]))
            self.outcome.session_interrupted |= isinstance(exc, (Cancelled, KeyboardInterrupt))
        self.finalization.actions.append(result)
        self.outcome.finalization_report = [dataclasses.asdict(item) for item in self.finalization.actions]
        return result.status == "completed"

    def finalize_execution(self, procedure_finished, active_step):
        """Settle independent resources only after native worker custody is known."""
        if getattr(self.runner, "active", None) is not None:
            detail = {"reason": "Native worker custody remains unresolved; descriptors and leases remain held"}
            self.finalization.actions.append(FinalizationAction("resource release", "held", detail))
            self.outcome.session_failures.append(detail["reason"])
            self.outcome.finalization_report = [dataclasses.asdict(item) for item in self.finalization.actions]
        else:
            descriptors, self.fds = list(dict.fromkeys(self.fds)), []
            for index, fd in enumerate(descriptors):
                if fd in self.runner.pass_fds:
                    self.runner.pass_fds.remove(fd)
                self.finalize_action("close target descriptor %s" % (index + 1), lambda fd=fd: os.close(fd))
            lock, self.lock = self.lock, None
            if lock is not None and lock.fd is not None:
                if lock.fd in self.runner.pass_fds:
                    self.runner.pass_fds.remove(lock.fd)
                self.finalize_action("release operation lease", lock.close)
            if getattr(self.probe, "ownership", None) is not None:
                self.finalize_action("release discovery leases", self.probe.release)
        status = "finished" if procedure_finished else "interrupted" if self.outcome.disposition == "interrupted" else "stopped"
        self.finalize_action("final evidence checkpoint", lambda: self.checkpoint_session(
            status=status, stage=active_step.key if active_step is not None else "",
            message=self.outcome.failures[-1] if self.outcome.failures else ""))
        self.finished_monotonic = time.monotonic()
        self.finished_utc = EvidenceLedger.timestamp()
        self.finalize_action("final summary", self.summary)
        # Retire only this execution's ports. Never overwrite an independently
        # installed later owner while settling an older execution.
        if self.runner.active is None and self.runner.resume_check == self.resume_guard:
            self.runner.resume_check = self._previous_observer_ports[0]
        if self.runner.active is None and self.runner.tick_check == self.watch_target:
            self.runner.tick_check = self._previous_observer_ports[1]

    def execute(self):
        active_step = None
        stage_started = None
        procedure_finished = False
        try:
            self.recovery_journal = RecoveryJournal(getattr(self.ui, "log", None), self.runner, self.device, self.base_config)
            self.checkpoint_session()
            self.preflight()
            for index, step in enumerate(self.plan, 1):
                validate_approved_plan(self.device, self.base_config, self.policy, self.plan)
                if step.condition:
                    if step.key != "long" or step.condition != "host-coverage-incomplete":
                        raise CheckError("Unknown conditional operation; review a fresh procedure")
                    if completed_host_coverage(self.outcome, self.device.size):
                        self.outcome.stage_results.append({"key": step.key, "title": step.title,
                                                          "status": "NOT NEEDED", "elapsed": 0.0})
                        self.ui.text("Extended self-test not needed: a full host pass completed.", role="secondary")
                        self.checkpoint_session()
                        continue
                    self.ui.text("No full host pass completed. Running the reviewed extended self-test fallback; missing host checks remain incomplete.", role="warning")
                self.config = step_config(self.base_config, step.key)
                self.active_step = active_step = step
                stage_started = time.monotonic()
                self.runner.operation_label = step.title
                self.checkpoint_session(stage=step.key)
                self.ui.section("Step %s of %s - %s" % (index, len(self.plan), stage_description(step, self.device, self.config)))
                complete = {key.split(":", 1)[0] for key in self.outcome.completed}
                unavailable = [key for key in step.depends_on if key not in complete]
                if unavailable:
                    self.outcome.stage_results.append({"key": step.key, "title": step.title, "status": "NOT RUN", "elapsed": 0.0})
                    self.outcome.skipped.append(step.key)
                    self.ui.say("Not run: prerequisite incomplete: " + ", ".join(unavailable), "WARN")
                    active_step = None
                    self.checkpoint_session()
                    continue
                prior_limitations = len(self.outcome.limitations)
                self.last_result = None
                self._stage_sources = []
                self._stage_proof = None
                try:
                    self.run_operation(step)
                except SkipStep as exc:
                    self.outcome.skipped.append(step.key)
                    self.finding("operator", str(exc))
                    self.outcome.stage_results.append({"key": step.key, "title": step.title, "status": "SKIPPED", "elapsed": time.monotonic() - stage_started})
                    active_step = None
                    self.ui.say("Step skipped. Its required evidence remains missing; completed work is retained.", "WARN")
                    if step.key in ("prepare", "teardown", "filesystem"):
                        raise Cancelled("Temporary layout/cleanup was interrupted; later workload is held until its actual state is re-audited")
                    if step.mutation:
                        self.ui.say("The worker has exited. Revalidating and completing device-scoped persistence barriers before any later operation.")
                        current = self.gate()
                        if self.partition is not None and not any(c.path == self.partition.path and c.major_minor == self.partition.major_minor and c.start == self.partition.start and c.size == self.partition.size for c in current.children):
                            raise IdentityConflict("Scratch partition binding changed after skip; no later mutation is authorized")
                        self.flush(self.part_target() if step.key == "front" else self.target())
                        self.outcome.final_state += "; skipped worker settled with persistence barriers, but incomplete coverage is not credited"
                    self.checkpoint_session()
                    continue
                except (ReviewRequired, CheckError) as exc:
                    if not self.continue_independent_after(step, exc):
                        raise
                    self.outcome.stage_results.append({"key": step.key, "title": step.title, "status": "UNAVAILABLE", "elapsed": time.monotonic() - stage_started})
                    active_step = None
                    self.checkpoint_session()
                    continue
                limited = len(self.outcome.limitations) > prior_limitations
                self.complete_stage(step, limited, stage_started)
                self.outcome.stage_results.append({"key": step.key, "title": step.title,
                                                   "status": "LIMITED" if limited else "COMPLETE",
                                                   "elapsed": time.monotonic() - stage_started})
                active_step = None
                self.ui.say("Stage %s/%s %s." % (index, len(self.plan), "finished with a limitation" if limited else "complete"), "WARN" if limited else "PASS")
                self.checkpoint_session()
                self.config = self.base_config
                if self.config.step and index < len(self.plan):
                    self.boundary(step.key)
            if self.policy.profile == "inventory":
                self.outcome.limitations += self.policy.reasons
            procedure_finished = True
        except JobNotReady as exc:
            self.outcome.failures.append(str(exc))
        except (Cancelled, KeyboardInterrupt) as exc:
            # Preflight and completed-stage pauses do not transfer payload.
            # Preserve uncertainty from any actually interrupted earlier step.
            self.outcome.partial_io_unknown |= active_step is not None
            if self.outcome.mutation_attempted and self.outcome.partial_io_unknown:
                self.outcome.final_state += "; interrupted operation: partial changes possible; no rollback"
            self.outcome.verdict = "HOLD INCOMPLETE — INTERRUPTED"
            self.outcome.disposition = "interrupted"
            self.outcome.failures.append(getattr(self.runner, "stop_reason", "") or str(exc) or "Operator interruption")
            if isinstance(exc, OperatorQuit) or getattr(self.runner, "quit_confirmed", False):
                self.outcome.diagnostic_notes.append("Quit confirmed; no additional optional investigation was started. Completed evidence is retained.")
            elif (isinstance(exc, SessionStopped) or getattr(self.runner, "stop_reason", "")
                  or isinstance(exc, TerminationRequested)):
                self.outcome.diagnostic_notes.append("Session stop requested; no additional optional investigation was started. Completed evidence is retained.")
            else:
                self.investigate()
        except ReviewRequired as exc:
            self.outcome.warnings.append(str(exc))
            self.investigate()
        except SupervisionError as exc:
            self.outcome.partial_io_unknown |= active_step is not None
            self.internal_failure(exc, "supervision")
        except (CheckError, OSError) as exc:
            self.outcome.partial_io_unknown |= active_step is not None
            message = str(exc)
            terminal = getattr(exc, 'command_result', None)
            if terminal is not None:
                self.last_result = terminal
            stop_kind = getattr(exc, 'stop_kind', '')
            if stop_kind in TARGET_STOP_KINDS - {'thermal-stop'} or stop_kind == "authority-conflict":
                self.outcome.stopped_unsafe = True
            if stop_kind == 'thermal-stop':
                self.outcome.thermal_fault = True
            if self.outcome.mutation_attempted and self.outcome.partial_io_unknown:
                self.outcome.final_state += "; incomplete operation: partial changes possible; no rollback"
            self.outcome.failures.append(message)
            self.investigate()
        except Exception as exc:
            self.outcome.partial_io_unknown |= active_step is not None
            if self.outcome.mutation_attempted and self.outcome.partial_io_unknown:
                self.outcome.final_state += "; internal failure during operation: partial changes possible; no rollback"
            self.internal_failure(exc)
        finally:
            self.config = self.base_config
            self.base_config._exception_activation = {}
            if active_step is not None:
                self.outcome.stage_results.append({"key": active_step.key, "title": active_step.title,
                                                   "status": "INTERRUPTED" if "INTERRUPTED" in self.outcome.verdict else "STOPPED",
                                                   "elapsed": time.monotonic() - stage_started})
            try:
                self.outcome.verdict = self.conclude()
            except Exception as exc:
                self.internal_failure(exc, "assessment")
                # An unsuccessful assessment cannot manufacture a device PASS.
                self.outcome.verdict = "HOLD INCOMPLETE — INTERNAL ERROR"
                self.outcome.disposition = "hold-incomplete"
                self.outcome.assessment = OutcomeAssessment(self.outcome.verdict,
                    tuple(self.outcome.required_missing), (), tuple(self.outcome.failures),
                    "hold-incomplete", 3)
            self.finalize_execution(procedure_finished, active_step)
        return self.outcome

    def boundary(self, stage):
        """Pause only after the native child and the complete stage have finished."""
        while True:
            try:
                self.ui.text("Stage complete: " + stage, role="strong")
                self.ui.pause(
                    help_text="This step is complete and ownership remains held. Enter resumes the approved plan after fresh safety checks; q or Ctrl+C opens quit controls; back reviews the plan.")
                if self.policy.profile != "inventory":
                    self.gate()
                return
            except Back:
                print_plan(self.device, self.config, self.policy, self.plan, self.ui)
                self.ui.say("Already completed work cannot be undone; back reviews the existing plan only.", "WARN")

    def investigate(self):
        if self.outcome.internal_errors:
            return
        try:
            self._investigate()
        except Exception as exc:
            self.internal_failure(exc, "investigation")

    def _investigate(self):
        self.ui.say("Progression stopped. No automatic cleanup, reset, format or write retry.", "WARN")
        if hasattr(self.runner, "show_diagnostics"):
            self.runner.show_diagnostics()
        for problem in self.outcome.failures:
            self.ui.say(problem, "FAIL")
        if self.ui.output_failed or getattr(self.runner, "blocked_reason", ""):
            self.outcome.limitations.append("Further diagnostics stopped because the output/log or command supervision failed; no unrecorded commands were issued")
            return
        if self.outcome.stopped_unsafe:
            self.outcome.limitations.append("Current target/ownership is unresolved; prior evidence retained without optional investigation")
            return
        original = getattr(self, "last_result", None)
        route = self.recovery.route("investigation", original, repr(self.device.identity()),
            "Collect a bounded read-only investigation. The original failure remains; no writes, reset or cleanup retry is authorized.")
        try:
            self.recovery.authorize(route)
        except RecoveryDenied as exc:
            self.outcome.limitations.append(str(exc) + "; prior evidence and failure retained")
            return
        # One finite pass, not a retry loop. Preserve the first failure even when
        # a subsequent query succeeds. Recheck binding before each optional read.
        def recheck():
            current = self.recovery_observe(route, lambda: self.probe.discover(self.device.path, verbose=False))
            if current.identity() != self.device.identity() or current.sg != self.device.sg:
                raise IdentityConflict("Original target binding changed; replacement-device evidence is not attributed to this test")
            try:
                self.check_diagnostic_health()
            except CheckError as exc:
                self.outcome.limitations.append("Investigation diagnostic-health observation: " + str(exc))
            obj = getattr(self.probe, "last_smart", {})
            validate_smart_binding(self.device, obj)
            permitted = {"historical threshold failure", "historical error records", "self-test failure records",
                         "current health failure", "current attribute threshold failure"}
            unresolved = [issue for issue in getattr(self.probe, "last_smart_issues", []) if issue not in permitted]
            for reason in current.reasons:
                note = "Investigation observation: " + reason
                if note not in self.outcome.limitations:
                    self.outcome.limitations.append(note)
            if unresolved:
                self.outcome.limitations.append("Investigation SMART evidence remains incomplete: " + "; ".join(unresolved))
                self.present_smart(obj, "Read-only investigation evidence (incomplete; not final health)")
            else:
                self.outcome.final_health = decode_health(obj)
                self.present_smart(obj, "Read-only investigation evidence")
                failures, warnings = compare_health(self.baseline, self.outcome.final_health)
                self.outcome.failures += failures
                self.outcome.warnings += warnings
                self.outcome.media_failed = self.outcome.media_failed or bool(failures)
                self.record_thermal_health(self.outcome.final_health, final=True,
                    complete=not any(issue not in runtime_smart_issues_allowed(self.outcome.final_health, self.config)
                                     or issue == "current health failure" for issue in getattr(self.probe, "last_smart_issues", [])))
            for argv in diagnostic_commands(self.device):
                self.recovery.authorize(route)
                with self.recovery.safety():
                    current = self.probe.discover(self.device.path, verbose=False)
                if current.identity() != self.device.identity() or current.sg != self.device.sg:
                    raise IdentityConflict("Target changed during investigation; no more queries are attributed to it")
                try:
                    self.check_diagnostic_health()
                except CheckError as exc:
                    self.outcome.limitations.append("Investigation diagnostic-health observation: " + str(exc))
                try:
                    self.optional(argv)
                except ReviewRequired as exc:
                    self.outcome.warnings.append(str(exc))
                    self.ui.say(str(exc), "WARN")
            self.kernel_evidence()
            self.investigate_range()
            self.outcome.diagnostic_notes.append("One bounded read-only investigation completed; its findings do not erase the original stopped stage")
        try:
            with self.recovery.context(route):
                self.ui.say("Read-only investigation: optional native queries share the remaining recovery allowance.")
                recheck()
        except (CheckError, OSError, KeyboardInterrupt, Cancelled) as exc:
            self.outcome.limitations.append("Investigation incomplete: " + str(exc))
        if hasattr(self.runner, "show_diagnostics"):
            self.runner.show_diagnostics()
        self.ui.say("Disposition: preserve this record, inspect the recorded status/sense evidence, and re-audit before a new run. Partial destructive stages are never automatically resumed.", "WARN")

    def investigate_range(self):
        """At most two small exact read-only follow-ups; never erase the first error."""
        result = getattr(self, "last_result", None)
        if (not self.active_step or self.active_step.key not in ("read", "compare")
                or result is None or result.interrupted or result.timed_out or result.truncated or result.returncode == 0
                or self.outcome.media_failed or command_failure_kind(result) != "path-or-media"):
            return
        matches = re.findall(r"read offset=(\d+)", result.stderr)
        if not matches and Path(result.argv[0]).name == "dd":
            matches = re.findall(r"(?:^|[\r\n])(\d+) bytes[^\r\n]*copied", result.stderr + result.stdout)
        if not matches:
            self.outcome.diagnostic_notes.append("No exact failing byte range was reported; speculative rereads were omitted")
            return
        offset = int(matches[-1]) // self.device.logical * self.device.logical
        length = min(4 * MIB, self.device.size - offset)
        length = length // self.device.logical * self.device.logical
        if offset < 0 or length <= 0 or offset + length > self.device.size or not self.runner.available("dd"):
            return
        self.ui.say("Investigating the reported read error: at most two %s-byte direct rereads at byte %s; no full-disk retry." % (length, offset), "RECOVERY")
        route = self.recovery.route("diagnostic-range", result, repr(self.device.identity()),
            "Reread only the exact reported failing range, at most twice; retain the original fault and grant no qualification coverage.", cap=2)
        for attempt in range(2):
            try:
                self.recovery.authorize(route)
            except RecoveryDenied as exc:
                self.outcome.diagnostic_notes.append(str(exc))
                return
            with self.recovery.safety():
                current = self.revalidate()
            if current.identity() != self.device.identity() or current.sg != self.device.sg:
                raise IdentityConflict("Targeted reread binding changed; no further workload is authorized")
            expect_identity(current, self.base_config)
            reasons = diagnostic_read_reasons(current, self.base_config)
            if reasons:
                self.outcome.diagnostic_notes.append("Targeted reread stopped: " + "; ".join(reasons))
                return
            temperature_guard(self.device, self.config, current.health)
            self.check_health_delta(current.health)
            argv = ["dd", "if=" + self.target(), "of=/dev/null", "bs=%s" % self.device.logical,
                    "iflag=direct,fullblock,count_bytes,skip_bytes", "skip=%s" % offset, "count=%s" % length, "status=progress"]
            self.runner.pause_mode = "worker"
            self.runner.operation_label = "Bounded diagnostic reread"
            followup = self.recovery.run(route, argv, timeout=60)
            counts = re.findall(r"(?:^|[\r\n])(\d+) bytes[^\r\n]*copied", followup.stderr + followup.stdout)
            verified = followup.returncode == 0 and not followup.interrupted and not followup.timed_out and not followup.truncated and not getattr(followup, "skipped", False) and counts and int(counts[-1]) == length
            self.finding("diagnostic", "Targeted reread %s: %s" % (attempt + 1, "completed" if verified else "did not complete"),
                         "observed" if verified else "unresolved", "Original read fault remains recorded and is not cleared",
                         dict(command_evidence(followup), offset=offset, length=length, qualification_credit=False))
            if followup.interrupted or followup.timed_out or getattr(followup, "skipped", False):
                return

    def summary(self, details=False):
        out = self.outcome
        assessment = outcome_assessment(out)
        role = "success" if assessment.disposition == "pass" else "danger" if assessment.disposition in ("fail-drive", "stopped-unsafe", "failure") else "warning"
        out.paused_seconds = getattr(self.runner, "paused_seconds", 0.0)
        out.command_seconds = getattr(self.runner, "command_seconds", 0.0)
        result, reason, next_action = result_guidance(self.device, self.base_config, self.policy, out,
                                                     getattr(self, "last_result", None))
        activity = result_activity(out, self.runner, getattr(self, "last_result", None))
        missing = "; ".join(OPERATION_BY_KEY[key].title if key in OPERATION_BY_KEY else key
                            for key in assessment.required_missing) or "none in this assessed procedure"
        changes = out.final_state if out.mutation_attempted else "No host mutation attempted. " + out.final_state
        if out.partial_io_unknown:
            if "partial changes possible; no rollback" not in changes:
                changes += "; additional partial changes possible; no rollback"
            changes += "; unconfirmed bytes receive no coverage credit"
        facts = (("Procedure", plan_name(self.policy.profile, self.device, self.plan, self.required_steps)),
                 ("Activity", activity["native"]), ("Changes", changes),
                 ("Coverage", "%s unique bytes read; %s written; %s compared; %s persisted" %
                  tuple(format(value, ",") for value in (out.read_bytes, out.written_bytes, out.compared_bytes, out.persisted_bytes))),
                 ("Full readback", readback_description(out, self.device, self.required_steps)),
                 ("Still required", missing))
        if out.session_failures:
            facts += (("Session finalization", "; ".join(out.session_failures)),)
        if any(row.get("key") in ("short", "long") and row.get("status") not in ("COMPLETE", "NOT RUN", "NOT NEEDED")
               for row in out.stage_results):
            facts += (("Firmware", activity["firmware"]),)
        self.ui.result(result, reason, next_action, verdict=assessment.verdict, role=role,
                       target="%s | %s" % (self.device.path, self.device.serial or self.device.wwn or "unverified"), facts=facts)
        if self.ui.output in ("readable", "compact") and not details:
            # Keep the full existing summary in any selected log. The compact
            # screen leads with the same assessment and retains exact facts.
            with self.ui.inspection():
                self._summary_details(assessment)
            self.ui.field("Stages", "%s completed / %s planned; elapsed %.1fs" %
                          (len([key for key in out.completed if ":" not in key]), len(self.plan), getattr(self, "finished_monotonic", time.monotonic()) - self.started))
            log = getattr(self.ui, "log", None)
            self.ui.field("Evidence", "Selected log; final synchronization pending: " + log.path
                          if log is not None and log.active else "File logging off; retained structured evidence can be saved explicitly")
            self.ui.text("Details: use --output normal/native, or Details after an interactive run.", role="secondary")
            self.ui.text("Logical-address coverage does not certify future reliability, inaccessible media or sanitization.", role="secondary")
        else:
            self._summary_details(assessment)
            # Expanded evidence may scroll the initial decision away. The
            # concise view already keeps Result and Next with its short facts.
            self.ui.result_footer(result, next_action, role=role)

    def _summary_details(self, assessment):
        """Render retained facts without creating observations or changing credit."""
        out = self.outcome
        self.ui.section("Completed work")
        self.ui.field("Device", self.device.path + (" | SYNTHETIC SIMULATION" if self.runner.simulated else ""))
        self.ui.field("Identity", "%s | %s" % (self.device.model, self.device.serial or self.device.wwn or "unverified"), role="strong")
        if assessment.disposition == "transfer-diagnostics":
            route = routing_decision(self.device, self.base_config)
            catalog = platform_catalog(self.base_config)
            for identifier in route["routes"]:
                entry = catalog.get(identifier, catalog["unknown"])
                self.ui.field("Continue on", entry["station_hint"])
                for requirement in entry["requirements"]:
                    self.ui.text(requirement)
        complete = len([key for key in out.completed if ":" not in key])
        not_needed = sum(row.get("status") == "NOT NEEDED" for row in out.stage_results)
        self.ui.field("Steps", "%s complete / %s planned%s | elapsed %.1fs" % (
            complete, len(self.plan), "; %s not needed" % not_needed if not_needed else "", getattr(self, "finished_monotonic", time.monotonic()) - self.started))
        self.ui.field("Native time", "%.1fs summed subprocess wall time; %.1fs controlled pauses (including discovery). Firmware/device active time is not measured by this sum." % (out.command_seconds, out.paused_seconds))
        self.ui.field("Temperature guard", temperature_setting(self.base_config) +
                      (" — temperatures recorded; no thermal pauses/stops" if self.base_config.max_temperature == 0 else " — configured safeguards enabled"))
        if out.peak_temperature is not None:
            self.ui.field("Temperature", "peak observed %.1fC across %s readings; %.1fs cooling wait" %
                          (out.peak_temperature, out.temperature_samples, self._cooldown_used))
        self.ui.text("Verified coverage and condition", role="strong")
        self.ui.field("Full zero write", "COMPLETE — %s bytes; persistence barriers completed" % format(out.full_written_bytes, ",")
                      if out.full_written_bytes == self.device.size and self.device.size > 0 else "not completed" if "zero" in self.required_steps else "not required by this procedure")
        self.ui.field("Logical reads", "%s / %s unique bytes" % (format(out.read_bytes, ","), format(self.device.size, ",")))
        tests = [key for key in ("short", "long") if key in out.completed]
        self.ui.field("Internal tests", ", ".join(tests) + " fresh completion verified" if tests else "no fresh successful completion credited")
        if out.final_health:
            self.ui.section("Health: before → after")
            health_rows = health_comparison_rows(self.baseline, out.final_health, self.ui.detailed)
            shown = [row for index, row in enumerate(health_rows) if index < 2 or row[1] != row[2] or self.ui.detailed]
            for label, before, after in shown:
                self.ui.field(label, "%s → %s" % (before, after))
            if len(shown) < len(health_rows):
                self.ui.text("Other reported counters unchanged. Existing defects remain findings below.", role="secondary")
        else:
            self.ui.field("Final health", "not established; baseline is not a final condition report")
        self.ui.section("Stage results")
        rows = {item["key"]: item for item in out.stage_results}
        for step in self.plan:
            row = rows.get(step.key, {})
            state = row.get("status", "NOT RUN")
            text = "%-11s %-10s %6.1fs  %s" % (state, step.key, row.get("elapsed", 0.0), step.title)
            if state == "COMPLETE" and not self.ui.detailed:
                self.ui.record(text + "\n")
            else:
                self.ui.text(text, role="success" if state == "COMPLETE" else "warning"
                             if state in ("LIMITED", "SKIPPED", "INTERRUPTED", "STOPPED") else "secondary")
        if complete and not self.ui.detailed:
            self.ui.text("%s stages completed; --output native shows individual stage timings." % complete,
                         role="secondary")
        for category, items in (("Failure", out.failures), ("Review", out.warnings), ("Limitation", out.limitations)):
            for item in dict.fromkeys(items):
                self.ui.say(category + ": " + item, "WARN")
        for finding in out.findings:
            self.ui.text("%s %s [%s]: %s%s" % (finding["id"], finding["state"].upper(), finding["category"], finding["summary"],
                                              " — " + finding["resolution"] if finding["resolution"] else ""))
        for note in dict.fromkeys(out.diagnostic_notes):
            if self.ui.detailed:
                self.ui.text("Procedure note: " + note)
            else:
                self.ui.record("Procedure note: " + note + "\n")
        for gap in dict.fromkeys(out.optional_gaps):
            self.ui.text("Supplementary: " + gap)
        for line in protection_lines(self.device.protection):
            self.ui.text(line)
        if out.partial_io_unknown:
            self.ui.say("An incomplete operation may have transferred additional bytes. Those bytes are not credited; partial changes have no automatic rollback.", "WARN")
        self.ui.field("Work order", "checked by operator; technical result and company acceptance remain distinct" if self.config.job_check == "yes" else "unconfirmed; no qualification authorization")
        log = getattr(self.ui, "log", None)
        self.ui.field("Evidence", ("%s | %s | %s" % (log.path, log.level, "FAILED / incomplete" if self.ui.log_failed or log.failed else "final synchronization pending"))
                      if log is not None and log.active else "File logging off; retained structured evidence can be saved explicitly")
        journal = getattr(self, "recovery_journal", None)
        if journal is not None and journal.enabled:
            self.ui.field("Recovery", "%s | settings only; fresh procedure approval required" % journal.path)
        elif (journal is not None and journal.failure_reason
              and journal.failure_reason != "Recovery unavailable: file logging is off"):
            self.ui.field("Recovery", journal.failure_reason, role="warning")
        else:
            self.ui.field("Recovery", "Off; no saved recovery", role="secondary")
        self.ui.text("Coverage refers to exposed logical addresses. It does not certify future reliability, inaccessible media, sanitization or end-to-end protection tags.")



def execute(device, config, runner, probe, ui=None):
    execution = Execution(device, config, runner, probe, ui)
    execution.ui.completed_execution = execution
    return execution.execute()


SCENARIOS = {
    "sata-hdd": "512e ATA/SATA HDD; metadata, sample, one full zero write",
    "sas-hdd": "512-byte native SCSI/SAS HDD; native SCSI diagnostics and tests",
    "sata-ssd": "512e SATA SSD; front/tail compare samples and full read",
    "nvme-ssd": "512-byte NVMe namespace, explicit controller/NSID",
    "nvme-4kn": "4096-byte NVMe namespace with exact final-sector coverage",
    "nvme-legacy-dell": "Synthetic Intel-model/Dell-label NVMe SSD; blank vendor, explicit unsupported self-tests",
    "nvme-permission-denied": "Synthetic transcript-shaped NVMe access failure; stop before workload setup",
    "hpe-hdd": "Known HPE OEM model MM2000JEFRC; common sample/metadata checks and full read by default",
    "hpe-ssd": "Healthy HPE SSD using the common verified samples, metadata and full-read procedure",
    "missing-host-tools": "Host transfer tools absent; approved supported extended self-test still runs, without host coverage credit",
    "read-backend-unavailable": "Host read rejected before transfer; retain missing host evidence and run the already reviewed long fallback",
    "emc-520": "EMC/DGC 520-byte generic SCSI endpoint; inventory only",
    "sun-disk": "Embedded SUN OEM model marker; inventory only",
    "usb-limited": "USB bridge with unavailable passthrough; inventory only",
    "medium-error": "Medium error during full-range read/compare; stop and diagnose",
    "crc-error": "ATA interface CRC count increases; review instead of clean PASS",
    "unsupported-selftest": "Drive explicitly lacks self-tests; supported procedure tests remain available",
    "identity-change": "Target instance changes after workload; binding invalidated",
    "discard-error": "Optional SSD discard fails after read; explicit failed stage",
    "cancel": "Interrupted full read/comparison; incomplete, no automatic mutation retry",
    "sata-hdd-1k": "Synthetic Linux-exposed 1024-byte logical HDD",
    "sata-hdd-2k": "Synthetic Linux-exposed 2048-byte logical HDD",
    "sata-8k-physical": "Synthetic ATA HDD with 512-byte logical and 8192-byte physical sectors",
    "nvme-8k": "Synthetic kernel exposes 8192-byte logical NVMe; metadata backend may be unavailable",
    "sas-4kn-pi2": "Synthetic native SCSI 4096-byte data plus separate type-2 protection",
    "scsi-8k-native": "Native 8192-byte SCSI capacity without an ordinary Linux block route",
    "ata-pending": "Unchanged pending sectors are an unacceptable current condition",
    "nvme-worn": "NVMe endurance consumed; useful tests continue but deployment is held",
    "scsi-history": "Unchanged SCSI defect/error history needs acceptance review",
    "async-fallback": "Read-only async initialization rejected; equivalent synchronous read",
    "flush-error": "Full write accepted, persistence barrier fails; no durable-write pass",
    "unknown-media": "Verified synthetic target with unknown rotation/media class; useful read-only fallback",
    "encrypted-layout": "Inactive LUKS container preserved; no metadata/payload/discard, permitted full read",
    "inactive-member": "Inactive non-encrypted RAID metadata; read by default, scoped erasure exception available",
    "sed-locked": "ATA security enabled and locked; never unlock, erase or change keys",
    "missing-metadata-tools": "Partition tool absent; independent full coverage remains available, missing requirement stays open",
    "hpe-unknown-defects": "SCSI SSD optional defect-list query has unknown element count; preserve the evidence gap under common operation gates",
    "other-disk-events": "Other disk UNMAP errors and kernel help text do not become target faults",
    "hot-hdd": "Synthetic HDD at 65C; default observation-only mode completes the full zero write",
    "hot-ssd": "Synthetic SSD at 85C; default observation-only mode completes the full read",
    "nvme-temperature": "Synthetic NVMe with temperature-only critical flag; off mode completes testing but unresolved final health is held",
    "diagnostic-gap": "Synthetic SCSI health assessment unavailable; independent identity, geometry and current idle allow a full read, with scoped host-work exception available",
    "diagnostic-command-gap": "Synthetic unresolved SMART status 4 with independently bound identity and current idle; scoped host-work exception available, final health stays incomplete",
}


def simulated_device(scenario):
    if scenario not in SCENARIOS:
        raise CheckError("Unknown synthetic scenario: " + scenario)
    nvme = scenario in ("nvme-ssd", "nvme-4kn", "nvme-legacy-dell", "nvme-permission-denied", "nvme-8k", "nvme-worn", "async-fallback", "nvme-temperature")
    scsi = scenario in ("sas-hdd", "emc-520", "sun-disk", "sas-4kn-pi2", "scsi-8k-native", "scsi-history", "hpe-unknown-defects", "hpe-ssd",
                        "diagnostic-gap", "diagnostic-command-gap")
    ssd = nvme or scenario in ("sata-ssd", "discard-error", "medium-error", "cancel", "encrypted-layout", "sed-locked", "hpe-unknown-defects", "hpe-ssd", "read-backend-unavailable", "other-disk-events", "hot-ssd")
    logical = {"nvme-4kn": 4096, "sas-4kn-pi2": 4096, "emc-520": 520, "sata-hdd-1k": 1024,
               "sata-hdd-2k": 2048, "nvme-8k": 8192, "scsi-8k-native": 8192}.get(scenario, 512)
    path = "/dev/nvme7n1" if nvme else "/dev/sg77" if scenario == "emc-520" else "/dev/sdz"
    dev = Device(path=path, kname=Path(path).name, major_minor="259:77" if nvme else "8:240",
                 sys_path="/sys/devices/SYNTHETIC/0000:00:07.0/" + Path(path).name,
                 vendor="SIMVENDOR", model="SIMULATED WORKSHOP " + ("SSD" if ssd else "HDD"),
                 serial="SIM-" + scenario.upper(), wwn="sim-wwn-" + scenario,
                 firmware="SIM1", protocol="nvme" if nvme else "scsi" if scsi else "ata",
                 transport="pcie" if nvme else "sas" if scsi else "sata", media="ssd" if ssd else "hdd",
                 rpm=0 if ssd else 7200, logical=logical, physical=max(4096, logical) if not scsi else logical,
                 size=(2 * GIB // logical + 1) * logical,
                 controller="/dev/nvme7" if nvme else "", nsid=1 if nvme else 0,
                 sg="" if nvme else "/dev/sg77", diskseq="7701", selftest_supported=True,
                 usage_checked=True, signature_probe_complete=True)
    if scenario == "hpe-hdd":
        dev.vendor, dev.model = "ATA", "MM2000JEFRC"
    if scenario == "sata-8k-physical":
        dev.physical = 8192
    if scenario in ("hpe-unknown-defects", "hpe-ssd"):
        dev.vendor, dev.model = "HPE", "VO000960JWZJF"
    if scenario == "hpe-unknown-defects":
        dev.telemetry_limitations = ["Optional grown-defect list has an unknown number of elements; no zero count inferred"]
    if scenario == "unknown-media":
        dev.media, dev.rpm = "unknown", None
    if scenario == "encrypted-layout":
        dev.storage_signatures = [{"type": "crypto_LUKS", "path": dev.path, "source": "SYNTHETIC inactive container"}]
    if scenario == "inactive-member":
        dev.storage_signatures = [{"type": "linux_raid_member", "path": dev.path, "source": "SYNTHETIC inactive array member"}]
    if scenario == "sed-locked":
        dev.security = security_observation({"ata_security": {"state": 7, "enabled": True, "locked": True, "string": "ENABLED, **LOCKED** [SEC4]"}})
        dev.admission_findings = [AdmissionFinding("H-SECURITY-LOCKED", "security", "ATA security is enabled and locked; no automatic unlock or erasure", ACTIVE_OPERATIONS)]
    if scenario == "emc-520":
        dev.vendor, dev.model, dev.peripheral = "DGC", "EMC VNX SIMULATION", "generic"
        dev.reasons.append("Synthetic generic endpoint has no established ordinary block-data target")
    if scenario == "scsi-8k-native":
        dev.path, dev.kname, dev.sg, dev.peripheral = "/dev/sg77", "sg77", "/dev/sg77", "generic"
        dev.reasons.append("Native capacity is not exposed by this simulated Linux SCSI block route")
    if scenario == "sas-4kn-pi2":
        dev.protection = protection_observation({"scsi_protection_type": 2, "scsi_protection_interval_bytes_per_lb": 8})
    if scenario == "sun-disk":
        dev.vendor, dev.model = "SEAGATE", "ST330055SSUN300G"
    if scenario == "usb-limited":
        dev.transport, dev.protocol, dev.serial, dev.wwn = "usb", "unknown", "", ""
        dev.reasons.append("USB bridge does not expose authoritative identity/health passthrough")
        dev.selftest_supported = None
    if scenario == "unsupported-selftest":
        dev.selftest_supported = False
    if scenario in ("nvme-legacy-dell", "nvme-permission-denied"):
        dev.vendor, dev.model, dev.serial = "", "INTEL MOCK NVME SSD", "MOCK-DELL-NVME-0001"
        dev.size, dev.logical, dev.physical = 2000000000000, 512, 512
        dev.selftest_supported = False
        dev.selftest_source = "Synthetic identity-matched OACS=0x0006, bit 4=0"
    if scenario == "nvme-permission-denied":
        dev.usage_checked = False
        dev.usage_evidence.append(UsageEvidence("namespace-unavailable", "unknown", "Cannot inspect a visible process mount namespace", "SYNTHETIC"))
        dev.selftest_supported = None
        dev.selftest_source = "Unknown: controller access denied in this fixture"
        dev.reasons += ["Cannot inspect a visible process mount namespace",
                        "Current health assessment is unavailable or malformed",
                        "One or more health/identity commands failed; inspect before active qualification"]
    if dev.peripheral == "disk":
        dev.block_geometry = {"logical": dev.logical, "physical": dev.physical, "size": dev.size,
                              "ioctl_verified": True, "source": "SYNTHETIC Linux block geometry",
                              "discard_max_bytes": GIB if ssd else 0, "discard_granularity": dev.logical, "discard_alignment": 0}
    return dev


class SimRunner(Runner):
    """Synthetic command backend. This class never calls subprocess or opens a device."""
    simulated = True

    def __init__(self, scenario, ui=None, heartbeat=15):
        super().__init__(ui, heartbeat)
        self.simulated = True
        self.scenario = scenario
        self.device = simulated_device(scenario)
        self.history = []
        self.full_read = False
        self.payload_mutations = 0
        self.selftest_kind = 1
        self.selftest_active = False
        self.selftest_polls = 0
        self.selftest_sequence = 10
        self.signatures = False
        self.medium_failed = False
        self.bulk_written = False
        self.async_failed = False
        self.device.health = decode_health(self.telemetry(False))

    def available(self, name):
        if self.scenario == "missing-metadata-tools" and name in ("parted", "partprobe"):
            return False
        if self.scenario == "missing-host-tools" and name in ("dd", "fio"):
            return False
        return True

    def telemetry(self, advance=True):
        dev = self.device
        if self.selftest_active and advance:
            self.selftest_polls += 1
            if self.selftest_polls >= 2:
                self.selftest_active = False
                self.selftest_sequence += 1
        active = self.selftest_active
        lines = ["smartctl 7.4 [SYNTHETIC FIXTURE; NO HARDWARE QUERIED]",
                 "=== START OF INFORMATION SECTION ===", "Device Model: " + dev.model,
                 "Serial Number: " + dev.serial, "Firmware Version: " + dev.firmware,
                 "User Capacity: %s bytes" % format(dev.size, ","),
                 "Sector Sizes: %s bytes logical, %s bytes physical" % (dev.logical, dev.physical),
                 "Rotation Rate: %s" % ("Solid State Device" if dev.media == "ssd" else "%s rpm" % dev.rpm),
                 "SMART overall-health self-assessment test result: PASSED"]
        if self.scenario == "usb-limited":
            return {"smartctl": {"output": lines[:4] + ["Bridge passthrough unavailable; identity/health unverified"]},
                    "model_name": dev.model}
        if self.scenario == "nvme-permission-denied":
            message = "Read NVMe SMART/Health Information failed: NVME_IOCTL_ADMIN_CMD: Permission denied"
            return {"smartctl": {"output": lines[:8] + [message],
                                "messages": [{"string": message, "severity": "error"}]},
                    "model_name": dev.model, "serial_number": dev.serial}
        obj = {"smartctl": {"output": lines}, "device": {"protocol": dev.protocol.upper()},
               "model_name": dev.model, "serial_number": dev.serial, "firmware_version": dev.firmware,
               "smart_status": {"passed": True}, "user_capacity": {"bytes": dev.size},
               "logical_block_size": dev.logical, "physical_block_size": dev.physical,
               "rotation_rate": dev.rpm, "temperature": {"current": 32}}
        if dev.protocol == "ata":
            if self.scenario == "sed-locked":
                obj["ata_security"] = {"state": 7, "enabled": True, "locked": True, "string": "ENABLED, **LOCKED** [SEC4]"}
                lines.append("ATA Security: enabled, locked [SYNTHETIC; no unlock attempted]")
            crc = 1 if self.scenario == "crc-error" and (self.full_read or self.bulk_written) else 0
            values = [(5, "Reallocated_Sector_Ct", 0), (187, "Reported_Uncorrect", int(self.medium_failed)),
                      (197, "Current_Pending_Sector", 4 if self.scenario == "ata-pending" else int(self.medium_failed)), (198, "Offline_Uncorrectable", 0),
                      (199, "UDMA_CRC_Error_Count", crc)]
            obj["ata_smart_attributes"] = {"table": [{"id": ident, "name": name, "raw": {"value": value}}
                                                        for ident, name, value in values]}
            obj["ata_smart_data"] = {"capabilities": {"self_tests_supported": dev.selftest_supported},
                                     "self_test": {"status": {"value": 249 if active else 0, "remaining_percent": 90 if active else 0}}}
            obj["ata_smart_self_test_log"] = {"standard": {"table": [
                {"num": 1, "type": {"value": self.selftest_kind, "string": "Short offline" if self.selftest_kind == 1 else "Extended offline"},
                 "status": {"value": 0, "string": "Completed without error"},
                 "lifetime_hours": 1000 + self.selftest_sequence, "remaining_percent": 0}]}}
            lines += ["ID# ATTRIBUTE_NAME          RAW_VALUE"]
            lines += ["%3d %-23s %d" % item for item in values]
        elif dev.protocol == "scsi":
            obj["scsi_grown_defect_list"] = 3 if self.scenario == "scsi-history" else 0
            obj["scsi_error_counter_log"] = {key: {"total_uncorrected_errors": 2 if self.scenario == "scsi-history" and key == "read" else 0} for key in ("read", "write", "verify")}
            if dev.protection.get("type") is not None:
                obj.update(scsi_protection_type=dev.protection["type"], scsi_protection_interval_bytes_per_lb=dev.protection["bytes_per_logical_block"])
            obj["scsi_self_test_0"] = {"code": {"value": self.selftest_kind},
                                      "result": {"value": 0, "string": "Completed"},
                                      "power_on_time": {"hours": 1000 + self.selftest_sequence}}
            if active:
                lines.append("Self-test execution status:\t\t90% of test remaining")
            lines += ["Elements in grown defect list: %s" % obj["scsi_grown_defect_list"],
                      "Read/write/verify total uncorrected errors: %s/0/0" % obj["scsi_error_counter_log"]["read"]["total_uncorrected_errors"]]
            if self.scenario == "hpe-unknown-defects":
                obj.pop("scsi_grown_defect_list")
                obj["scsi_percentage_used_endurance_indicator"] = 1
                obj["scsi_pending_defects"] = {"count": 0}
                lines[-2] = "Grown defect list length=1 bytes [unknown number of elements]"
                lines += ["Percentage used endurance indicator: 1%", "Non-medium error count: 518"]
        else:
            obj["nvme_optional_admin_commands"] = {"self_test": dev.selftest_supported}
            obj["nvme_smart_health_information_log"] = {"critical_warning": 0, "media_errors": 0,
                                                        "num_err_log_entries": 0, "percentage_used": 120 if self.scenario == "nvme-worn" else 1,
                                                        "available_spare": 100, "available_spare_threshold": 10}
            obj["nvme_self_test_log"] = {"current_self_test_operation": {"value": self.selftest_kind if active else 0},
                                          "current_self_test_completion_percent": 10 if active else 0,
                                          "table": [{"self_test_result": {"value": 0, "string": "Completed without error"},
                                                     "self_test_code": {"value": self.selftest_kind},
                                                     "power_on_hours": 1000 + self.selftest_sequence}]}
            if dev.selftest_supported is False:
                obj.pop("nvme_self_test_log")
            lines += ["Critical Warning: 0x00", "Available Spare: 100%", "Percentage Used: %s%%" % obj["nvme_smart_health_information_log"]["percentage_used"],
                      "Media and Data Integrity Errors: 0", "Error Information Log Entries: 0"]
        lines.append("Self-test %s; newest completed result sequence %s" %
                     ("in progress" if active else "idle", self.selftest_sequence))
        if self.scenario in ("hot-hdd", "hot-ssd", "nvme-temperature"):
            obj["temperature"]["current"] = {"hot-hdd": 65, "hot-ssd": 85, "nvme-temperature": 88}[self.scenario]
            lines.append("Temperature: %s Celsius [SYNTHETIC]" % obj["temperature"]["current"])
        if self.scenario == "nvme-temperature":
            obj["smart_status"]["passed"] = False
            obj["nvme_smart_health_information_log"]["critical_warning"] = 2
            lines[:] = [line.replace("Critical Warning: 0x00", "Critical Warning: 0x02 (temperature)")
                        .replace("test result: PASSED", "test result: FAILED! (temperature critical warning)") for line in lines]
        if self.scenario == "diagnostic-gap":
            obj.pop("smart_status", None)
            lines[:] = [line for line in lines if "test result:" not in line]
            lines.append("Overall health assessment unavailable [SYNTHETIC]")
        if self.scenario == "diagnostic-command-gap":
            lines.append("Extended health log unavailable [SYNTHETIC]")
        return obj

    def _run(self, argv, timeout=0, display=True, announce=True):
        _raise_if_session_stopped(self)
        if getattr(self, "blocked_reason", "") or self.ui.output_failed:
            raise CheckError("Synthetic commands disabled after audit/supervision failure")
        requested_display = display
        display = self.display_native(argv, display)
        announce = announce or self.audit_output in ("debug", "full")
        argv = [str(x) for x in argv]
        validate_command_contract(argv)
        provenance = self.command_started(argv)
        self.dispatch_entered(argv, provenance.command_id)
        self.history.append(list(argv))
        if announce:
            self.ui.say("CMD [SYNTHETIC] " + shlex.join(argv), "STEP")
        else:
            self.ui.record(self.ui._stamp() + " CMD [SYNTHETIC] " + shlex.join(argv) + "\n", "debug")
        name = Path(argv[0]).name
        result = CommandResult(argv, 0, elapsed=0.001)
        opts = {part.split("=", 1)[0].lstrip("-"): part.split("=", 1)[1] for part in argv[1:] if "=" in part}
        if name == "smartctl" and "--json=o" in argv:
            if self.scenario in ("usb-limited", "nvme-permission-denied", "diagnostic-command-gap"):
                result.returncode = 4
            if self.scenario == "nvme-temperature":
                result.returncode = 8  # smartctl's current-health bit; no command error.
            obj = self.telemetry()
            obj.setdefault("smartctl", {})["exit_status"] = result.returncode
            result.stdout = json.dumps(obj, indent=2) + "\n"
        elif name == "sg_requests":
            # Native-shaped data-in fixture, not a private preauthorized witness.
            data = [0x70, 0, 2 if self.selftest_active else 0, 0, 0, 0, 0, 10, 0, 0, 0, 0,
                    4 if self.selftest_active else 0, 9 if self.selftest_active else 0, 0, 0, 0, 0]
            result.stdout = " 00     " + " ".join("%02x" % value for value in data[:16]) + "\n 10     00 00\n"
        elif (name == "smartctl" and "-t" in argv) or (name == "nvme" and "device-self-test" in argv):
            self.selftest_kind = (1 if argv[argv.index("-t") + 1] == "short" else 2) if name == "smartctl" else int(argv[argv.index("-s") + 1])
            self.selftest_active, self.selftest_polls = True, 0
            result.stdout = "[SYNTHETIC] Device self-test command accepted; completion requires a fresh result.\n"
        elif name == "fio" and "--version" in argv:
            result.stdout = "fio-3.38\n"
        elif name == "fio" and argv[1:] == ["--cmdhelp=thread"]:
            result.stdout = "thread: Use threads instead of processes\n  type: empty or boolean value ([0|1])\n"
        elif name == "fio":
            length = int(opts["size"])
            sample = opts.get("rw") == "write"
            if sample:
                self.payload_mutations += 1
            if self.scenario == "medium-error" and not sample:
                self.medium_failed = True
                result.returncode = 1
                result.stderr = "fio: io_u error on file %s: Input/output error: read offset=1073741824\n" % opts["filename"]
                length //= 2
            if self.scenario == "cancel" and not sample:
                result.returncode, result.interrupted = -2, True
                result.stderr = "[SYNTHETIC] SIGINT delivered during full-disk comparison; child actually exited before ownership release.\n"
                length = length // (4 * self.device.logical) * self.device.logical
            data = {"fio version": "fio-3.38", "jobs": [{"jobname": "disktest", "error": 5 if result.returncode else 0,
                    "read": {"io_bytes": length, "total_ios": length // int(opts["bs"])},
                    "write": {"io_bytes": length if sample else 0}, "synthetic": True}]}
            result.stdout = json.dumps(data, indent=2) + "\n"
            if self.scenario == "async-fallback" and not sample and opts.get("ioengine") != "psync" and not self.async_failed:
                self.async_failed = True
                result.returncode = 1
                result.stdout = ""
                result.stderr = "fio: libaio: io_setup failed: Function not implemented [SYNTHETIC]\n"
            if self.scenario == "read-backend-unavailable" and not sample:
                result.returncode, result.stdout = 1, ""
                result.stderr = "fio: unrecognized option '--direct=1' [SYNTHETIC; no transfer started]\n"
            if not sample and result.returncode == 0:
                self.full_read = True
        elif name == "dd":
            size = int(opts["count"])
            writing = opts.get("if") == "/dev/zero"
            whole = size == self.device.size and not writing
            if writing:
                self.payload_mutations += 1
            amount = size
            if self.scenario == "medium-error" and whole:
                self.medium_failed = True
                result.returncode = 1
                result.stderr = "dd: error reading '%s': Input/output error\n" % opts.get("if")
                amount = size // (2 * self.device.logical) * self.device.logical
            if self.scenario == "cancel" and whole:
                result.returncode, result.interrupted = -2, True
                result.stderr = "[SYNTHETIC] SIGINT delivered; child actually exited before ownership release.\n"
                amount = size // (4 * self.device.logical) * self.device.logical
            if self.scenario == "read-backend-unavailable" and not writing:
                result.returncode, amount = 1, 0
                result.stderr = "dd: unrecognized option 'iflag=direct' [SYNTHETIC; no transfer started]\n"
            result.stderr += "%s+%s records in\n%s+%s records out\n%d bytes (synthetic) copied, 10.000 s, 215 MB/s\n" % (
                amount // (4 * MIB), int(bool(amount % (4 * MIB))), amount // (4 * MIB), int(bool(amount % (4 * MIB))), amount)
            if whole and result.returncode == 0:
                self.full_read = True
            if writing and result.returncode == 0 and size == self.device.size:
                self.bulk_written = True
        elif name == "parted":
            self.payload_mutations += 1
            if "mklabel" in argv:
                self.device.children = []
                self.signatures = True
            if "mkpart" in argv:
                start, end = int(argv[-2][:-1]), int(argv[-1][:-1])
                path = self.device.path + ("p1" if self.device.protocol == "nvme" else "1")
                self.device.children = [Child(path, "259:78" if self.device.protocol == "nvme" else "8:241", start, end - start + 1)]
            result.stdout = "[SYNTHETIC] Partition table updated.\n"
        elif name == "wipefs" and "--all" in argv:
            self.payload_mutations += 1
            result.stdout = "%s: synthetic signatures erased\n" % argv[-1]
            if argv[-1] == self.device.path:
                self.device.children, self.signatures = [], False
        elif name == "wipefs":
            result.stdout = json.dumps({"signatures": []}) + "\n"
        elif name == "mkfs.ext4":
            self.payload_mutations += 1
            result.stdout = "mke2fs 1.47.0 [SYNTHETIC]\nCreating filesystem; discard disabled; lazy inode/journal initialization selected.\nWriting superblocks and filesystem accounting information: done\n"
        elif name == "e2fsck":
            result.stdout = "e2fsck 1.47.0 [SYNTHETIC]\nPass 1: Checking inodes, blocks, and sizes\nPass 2: Checking directory structure\nPass 3: Checking directory connectivity\nPass 4: Checking reference counts\nPass 5: Checking group summary information\nSynthetic filesystem: clean; no modifications requested.\n"
        elif name == "blkdiscard":
            if self.scenario == "discard-error":
                result.returncode = 1
                result.stderr = "blkdiscard: discard ioctl failed: Operation not supported [SYNTHETIC]\n"
            else:
                result.stdout = "%s: Discarded %s bytes from offset 0 [SYNTHETIC]\n" % (self.device.path, self.device.size)
        elif name in ("sg_sync", "hdparm", "nvme") and self.scenario == "flush-error" and self.bulk_written:
            result.returncode = 1
            result.stderr = "Device cache synchronization failed: Input/output error [SYNTHETIC]\n"
        elif name == "hdparm" and "-I" in argv:
            result.stdout = "\n%s [SYNTHETIC]:\nATA device, with non-removable media\n\tModel Number: %s\n\tSerial Number: %s\n\tLogical sector size: %s bytes\n\tPhysical sector size: %s bytes\n\tSMART feature set\n\tFLUSH_CACHE_EXT\n" % (self.device.path, self.device.model, self.device.serial, self.device.logical, self.device.physical)
        elif name == "sg_inq":
            result.stdout = "[SYNTHETIC] standard/VPD inquiry\n  Vendor identification: %s\n  Product identification: %s\n  Unit serial number: %s\n  Device identifier: %s\n" % (self.device.vendor, self.device.model, self.device.serial, self.device.wwn)
        elif name == "sg_readcap":
            result.stdout = "Read Capacity results [SYNTHETIC]:\n  Last logical block address=%s\n  Logical block length=%s bytes\n  Exposed capacity=%s bytes\n" % (self.device.size // self.device.logical - 1, self.device.logical, self.device.size)
        elif name == "sg_logs":
            result.stdout = "[SYNTHETIC] Supported log pages: read/write/verify error counters, temperature, self-test\n  Total uncorrected read errors: %d\n  Temperature: 32 C\n" % int(self.medium_failed)
        elif name in ("journalctl", "dmesg") and self.scenario == "other-disk-events":
            stamp = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
            result.stdout = (stamp + " fixture kernel: sd 3:0:0:0: [sdf] tag#1 FAILED Result: hostbyte=DID_OK driverbyte=DRIVER_OK\n" +
                             stamp + " fixture kernel: sd 3:0:0:0: [sdf] Add. Sense: Logical block address out of range\n" +
                             stamp + ' fixture kernel: "echo 0 > /proc/sys/kernel/hung_task_timeout_secs" disables this message.\n')
        elif name == "nvme":
            result.stdout = "NVMe %s [SYNTHETIC]\n  Controller: %s; NSID: %s\n  Model: %s\n  Serial: %s\n  Critical warning: 0; media errors: 0\n" % (argv[1], self.device.controller, self.device.nsid, self.device.model, self.device.serial)
        else:
            result.stdout = "[SYNTHETIC] %s completed; no hardware operation was performed.\n" % name
        machine = any(x.startswith("--json") or x == "--output-format=json" for x in argv)
        for stream, text in (("stdout", result.stdout), ("stderr", result.stderr)):
            if text:
                if display:
                    self.ui.raw(text, log=False)
        presented = self.present_native_result(result, requested_display)
        self.report_suppressed_error(result, display or presented)
        if name == "dd":
            self.ui.transfer(amount, size, 10.0, label=transfer_work_label(argv) + " [SYNTHETIC]", final=True)
            if not display and self.ui.show_native:
                self.ui.native_report(dd_completion_text(result.stderr), log=False)
        if announce:
            self.ui.say("EXIT [SYNTHETIC] status=%s elapsed=%.3fs%s" %
                        (result.returncode, result.elapsed, " interrupted" if result.interrupted else ""),
                        "INFO" if result.returncode == 0 else "WARN")
        else:
            self.ui.record(self.ui._stamp() + " EXIT [SYNTHETIC] status=%s elapsed=%.3fs\n" % (result.returncode, result.elapsed), "debug")
        return self.command_finished(result, provenance)


class SimProbe(Probe):
    """In-memory synthetic topology; live Probe is independently tested with sysfs fixtures."""
    def discover(self, reference, verbose=True):
        return super().discover(reference, verbose=verbose)

    def _discover(self, reference, verbose=True):
        if reference and reference not in (self.runner.device.path, Path(self.runner.device.path).name):
            raise CheckError("Simulation accepts only its fixture device reference: " + self.runner.device.path)
        current = copy.deepcopy(self.runner.device)
        current.kernel_identity = {key: getattr(current, key) for key in ("serial", "model", "vendor", "wwn")}
        if self.runner.scenario in ("diagnostic-gap", "diagnostic-command-gap"):
            # Exercise the actual first-enrichment route: Linux topology does
            # not establish whether a SAS-facing disk speaks ATA or SCSI.
            current.protocol, current.smart_type, current.sys_path = "unknown", "", ""
            self._enrich(current, verbose)
            scope_admission_findings(current)
        else:
            obj, issues = self.smart(current, announce=verbose)
            current.health = decode_health(obj)
            current.selftest_active = selftest_state(obj, current.protocol)[0]
            record_diagnostic_admission(current, obj, issues, self.last_smart_query)
        if verbose:
            self.ui.say("SYNTHETIC topology: %s, diskseq=%s, children=%s, no mounts/holders/process users" %
                        (current.path, current.diskseq, len(current.children)))
        return current

    def revalidate(self, expected):
        with self.ui.inspection():
            return self._revalidate(expected)

    def _revalidate(self, expected):
        if self.runner.scenario == "identity-change" and (self.runner.payload_mutations or self.runner.full_read):
            self.runner.device.diskseq = "7702"
            self.runner.device.serial = "SIM-REPLACEMENT-DO-NOT-USE"
        current = self.discover(expected.path, verbose=False)
        if current.identity() != expected.identity():
            raise IdentityConflict("Synthetic target identity/instance changed; binding invalidated before next operation")
        if current.mounts or current.holders or current.reasons:
            raise TargetStateStop("consumer-conflict", "Synthetic target has unresolved ownership/eligibility")
        return current


def finite_number(value, allow_zero=True):
    try:
        result = float(value)
    except (TypeError, ValueError, OverflowError):
        raise argparse.ArgumentTypeError("Enter a finite number of seconds/degrees")
    if not math.isfinite(result) or result < 0 or (not allow_zero and result == 0):
        raise argparse.ArgumentTypeError("Value must be finite and %s" % ("nonnegative" if allow_zero else "positive"))
    return result


def parse_selftest_timeout(value):
    return 0.0 if isinstance(value, str) and value.strip().lower() == "auto" else finite_number(value, False)


def parse_temperature_limit(value):
    text = str(value).strip().lower()
    if text == "auto":
        return None
    if text in ("off", "none"):
        return 0.0
    return finite_number(text, False)


def argument_parser():
    parser = argparse.ArgumentParser(usage="%(prog)s [wizard|inspect|plan|run|doctor|catalog] [options] [device]", description="One automatic Linux disk-testing procedure with integrated workshop rules. Python 3.8+; optional independent evidence logging.", allow_abbrev=False,
                                     epilog="No arguments starts the audited wizard. Logging is opt-in; saved recovery restores settings for a fresh run, never prior test completion. --simulate uses no hardware commands.")
    parser.add_argument("device_ref", nargs="?", help="Exact /dev reference or kernel name, e.g. sda or nvme0n1; never guessed")
    parser.add_argument("--device", default="", help="Same as positional device; do not provide both")
    parser.add_argument("--brand", default="", help="Audited physical-label/OEM brand; can strengthen restrictions, never remove measured restrictions")
    parser.add_argument("--job-checked", dest="job_check", action="store_const", const="yes", default="unknown",
                        help="Confirm reviewed QO/instructions, part/carrier match, permitted local intended-system testing, and that the displayed coverage meets the order; this does not authorize erasing data")
    parser.add_argument("--intended-system", dest="platform", default="generic-linux", help="Optional known required-system restriction (see --list-systems). The default only proposes a local procedure; --job-checked or interactive confirmation must establish that it is appropriate")
    parser.add_argument("--order-ref", default="", help="Operator-audited Quality Order reference")
    parser.add_argument("--part-number", default="", help="Physical/carrier part number checked against QO and any compatibility matrix")
    parser.add_argument("--target-system", default="", help="Optional recorded destination-system name. Required system acceptance is separate from permitted local tests. Never a remote connection target")
    for setting in ("order-reviewed", "part-match", "system-match", "full-write-required"):
        parser.add_argument("--" + setting, choices=("unknown", "yes", "no"), default="unknown", help="Operator attestation; not automatically measured or inferred")
    parser.add_argument("--policy-file", default="", help="Explicit trusted UTF-8 JSON restrictions/manual routes; no executable actions or safety bypass")
    parser.add_argument("--preferences-file", default="", help="Opt-in versioned display/performance/recovery/temperature defaults; CLI overrides them; never saves device approval or skipped tests")
    parser.add_argument("--recover", dest="recover_path", default="", metavar="PATH", help="Review a matching saved .recovery.json record and reuse settings in a newly approved run; no old write/coverage credit")
    parser.add_argument("--list-systems", action="store_true", help="Show known required test systems without touching a device; not a procedure selector")
    parser.add_argument("--check-policy", action="store_true", help="Validate the selected policy file and print its digest; no device access")
    for name in ("serial", "id", "model", "vendor", "firmware", "protocol", "transport", "media"):
        parser.add_argument("--expect-" + name, default="", help="Required exact observed %s; mismatch holds" % name)
    parser.add_argument("--expect-rpm", type=int, default=None, help="Exact measured RPM; 0 for an SSD")
    parser.add_argument("--expect-logical", type=int, default=None, help="Exact logical sector bytes")
    parser.add_argument("--expect-physical", type=int, default=None, help="Exact physical sector bytes")
    parser.add_argument("--expect-size", type=parse_size, default=None, help="Exact exposed capacity in bytes")
    parser.add_argument("--allow-destructive", action="store_true", help="Authorize the displayed procedure's metadata/payload changes after identity and work-order gates")
    parser.add_argument("--yes", action="store_true", help="Accept the printed plan; never bypasses eligibility/identity gates")
    parser.add_argument("--accept-optional-smart-gap", action="store_true", help="Compatibility acknowledgement of a reviewed telemetry limitation; never ignores identity/health/checksum errors or supplies missing evidence")
    parser.add_argument("--plan-only", action="store_true", help="Print plan and stop; discovery is read-only")
    parser.add_argument("--interactive", action="store_true", help="Review the drive, automatically derived procedure and work-order checks before starting")
    parser.add_argument("--advanced", action="store_true", help="Open optional settings during the wizard")
    add_setting_argument(parser, "self_test", help_text="Default short with a supported long fallback if no full host pass completes. Explicit long/both always includes the extended test")
    add_setting_argument(parser, "sample_bytes", help_text="Maximum front/tail sample size, default 1GiB")
    add_setting_argument(parser, "scratch_bytes", help_text="Maximum temporary partition size, default 1GiB")
    parser.add_argument("--discard", action="store_true", help="Optional final discard after an eligible SSD test, subject to device capability and site policy")
    parser.add_argument("--remove", choices=("none", "scsi"), default="none", help="Optional OS detach of mapped local SCSI target only")
    parser.add_argument("--hotplug-confirmed", action="store_true", help="Operator independently verified this exact slot supports live physical removal")
    parser.add_argument("--slot", default="", help="Physical slot/bay recorded for optional removal")
    add_setting_argument(parser, "timeout", help_text="Per-workload soft deadline seconds, 0=automatic bound; child exit is still awaited")
    add_setting_argument(parser, "selftest_timeout", metavar="auto|SECONDS",
                        help_text="Default auto: device estimate +50%% +30 min, minimum 4 h / maximum 7 days; no estimate uses 4 h. Explicit seconds are never extended. Expiry is incomplete, not media failure")
    for name in ("poll_seconds", "heartbeat", "watch_seconds", "stall_seconds", "cooldown_seconds"):
        add_setting_argument(parser, name)
    add_setting_argument(parser, "max_temperature", metavar="off|auto|C",
                        help_text="Default off: record temperatures without temperature-triggered pause/stop. auto enables 55C HDD / 70C SSD workshop limits or a lower reported trip threshold; a positive Celsius value sets your limit. Enabled safeguards use mapped hwmon during I/O, otherwise boundary checks")
    parser.add_argument("--step", action="store_true", help="Pause after each completed stage; Enter continues the approved plan, Ctrl+C opens quit controls; off by default")
    add_setting_argument(parser, "recovery", help_text="Default auto: one bounded read-only investigation after a failure; never repair, reset or write retry")
    add_setting_argument(parser, "retries", help_text="Additional transient read-only diagnostic attempts, 0..5; never blind write retries")
    parser.add_argument("--full-read-required", action="store_true", help="Require an additional full read on HDD; full compare satisfies this if selected")
    parser.add_argument("--full-compare", action="store_true", help="Add full zero readback/comparison to the ordinary HDD write; off by default")
    add_setting_argument(parser, "read_engine", help_text="SSD fio read engine; auto prefers available libaio, otherwise psync; io_uring explicit")
    add_setting_argument(parser, "read_depth", help_text="Async SSD queue depth 1..64; 0 adapts conservatively; synchronous engines use 1")
    parser.add_argument("--set-step", action="append", type=parse_step_selection, default=[], metavar="STEP=on|off|auto", help="Edit a procedure step; omitted required evidence prevents PASS")
    parser.add_argument("--step-param", action="append", type=parse_step_parameter, default=[], metavar="STEP.PARAMETER=VALUE", help="Set an operation-local typed parameter; use edit for supported names")
    parser.add_argument("--list-steps", action="store_true", help="Print operation IDs, effects and editable parameters without a device")
    doctor_group = parser.add_mutually_exclusive_group()
    doctor_group.add_argument("--doctor", action="store_true", help="Read-only host/tool report; does not access any target or install software")
    doctor_group.add_argument("--doctor-json", action="store_true", help="Machine-readable host/tool report on stdout; no target access or installation")
    add_setting_argument(parser, "color")
    add_setting_argument(parser, "audit_output", flag="--output",
                        help_text="normal (default): bounded results up to 100 columns; concise: short summary; verbose: complete human activity; debug: strict JSONL events")
    add_setting_argument(parser, "progress")
    add_setting_argument(parser, "input_mode")
    log_group = parser.add_mutually_exclusive_group()
    log_group.add_argument("--log", dest="log_path", nargs="?", const="", default=None, metavar="PATH", help="Choose a new private activity-log destination; defaults are protected account state storage (direct root: /var/log/disktest). No overwrite or append")
    log_group.add_argument("--no-log", action="store_true", help="Alias for --log-level none: no activity file or automatic recovery companion")
    add_setting_argument(parser, "log_level", help_text="none/concise/normal/verbose/debug; operational default debug in 0.9. Concise/normal are summaries; verbose/debug complete. Device-free helpers/simulations default none")
    parser.add_argument("--control-terminal", action="store_true", help="Explicit human /dev/tty control channel for interactive --output debug; stdin must be that controlling terminal")
    parser.add_argument("--report", dest="report_path", default=None, metavar="PATH",
                        help="Opt-in final qualification JSON file after an executed procedure; new private path outside the target, never overwritten. Delivery status is separate from the drive result")
    parser.add_argument("--audit-output", dest="legacy_output", choices=("full", "compact"), default=None,
                        help="Compatibility alias: compact=concise, full=debug")
    parser.add_argument("--simulate", choices=tuple(SCENARIOS), default="", help="Use a synthetic in-memory backend; no real command or device access")
    parser.add_argument("--list-scenarios", action="store_true")
    parser.add_argument("--exception", dest="exception_requests", action="append", type=parse_exception_request, default=[], metavar="JSON",
                        help="Explicit scoped exception object: code, reference, reason, acknowledge:true, confirmation:'SERIAL REFERENCE'. Never overrides hard safety or format/security restrictions.")
    parser.add_argument("--version", action="version", version="disktest " + VERSION)
    return parser


def validate_read_settings(engine, depth, context="Read settings"):
    if engine not in PARAMETERS["read_engine"][2] or type(depth) is not int or not 0 <= depth <= 64:
        raise CheckError(context + ": read engine/depth is invalid; queue depth must be 0 through 64")
    if engine == "psync" and depth not in (0, 1):
        raise CheckError(context + ": psync is synchronous and cannot use queue depth above 1")


def validate_config(config, device=None):
    for spec in SETTING_SPECS:
        try:
            validate_setting_canonical(spec.name, getattr(config, spec.name))
        except argparse.ArgumentTypeError as exc:
            raise CheckError(spec.name + ": " + str(exc)) from exc
    if (config.no_log or config.log_level == 'none') and config.log_path is not None:
        raise CheckError("An explicit log path conflicts with log level none")
    if config.report_path is not None and (not isinstance(config.report_path, str) or not config.report_path.strip()
            or len(config.report_path) > 8192 or any(not char.isprintable() for char in config.report_path)
            or config.report_path.endswith(os.sep)):
        raise CheckError("Report destination must be a bounded nonempty filename without control characters")
    if config.job_check not in ("unknown", "yes", "no"):
        raise CheckError("Work-order confirmation must be unknown, yes or no")
    if config.profile not in ("auto",) + PROFILES:
        raise CheckError("Unknown internal executor scope")
    if config.platform not in platform_catalog(config):
        raise CheckError("Unknown intended system; use --list-systems before selecting a device")
    for name in ("order_reviewed", "part_match", "system_match", "full_write_required"):
        if getattr(config, name) not in ("unknown", "yes", "no"):
            raise CheckError(name + " must be unknown, yes or no")
    for name in ("order_ref", "part_number", "target_system", "brand"):
        value = getattr(config, name)
        if not isinstance(value, str) or len(value) > 2000 or any(ord(c) < 32 or ord(c) == 127 for c in value):
            raise CheckError(name + " must be bounded text without control characters")
    if device is not None and conventional_block_length(device.logical) and config.sample_bytes < device.logical:
        raise CheckError("Sample must contain at least one whole logical sector")
    validate_read_settings(config.read_engine, config.read_depth)
    if not isinstance(config.step_overrides, dict) or not isinstance(config.step_parameters, dict):
        raise CheckError("Step selections/parameters must be mappings")
    for key, state in config.step_overrides.items():
        parse_step_selection(str(key) + "=" + str(state))
    for key, parameters in config.step_parameters.items():
        if key not in OPERATION_BY_KEY or not isinstance(parameters, dict):
            raise CheckError("Unknown operation/parameter mapping")
        for name, value in parameters.items():
            if name not in OPERATION_BY_KEY[key].parameters:
                raise CheckError("Invalid typed parameter for " + key + "." + name)
            try:
                validate_parameter_canonical(name, value)
            except argparse.ArgumentTypeError as exc:
                raise CheckError("Invalid typed parameter for " + key + "." + name + ": " + str(exc)) from exc
            if name == "sample_bytes" and device is not None and conventional_block_length(device.logical) and value < device.logical:
                raise CheckError("Step sample must contain at least one whole logical block")
        validate_read_settings(parameters.get("read_engine", config.read_engine),
                               parameters.get("read_depth", config.read_depth), "Step " + key)
    for fieldname in ("expect_rpm", "expect_logical", "expect_physical", "expect_size"):
        value = getattr(config, fieldname)
        if value is not None and exact_int(value) is None:
            raise CheckError(fieldname + " must be a nonnegative exact integer")


def audit_settings(config, device, probe, ui):
    """Confirm physical facts; measured media determines the procedure."""
    previous_scope = job_scope(config)
    previous_identity = (config.expect_id, config.expect_serial, config.expect_model)
    previously_audited = config.audited
    if ui.question("Does this model and serial match your drive", "no", ("yes", "no"),
                   hint="Check model and serial against the physical drive.",
                   help_text="Check both against the physical label. Yes confirms the displayed identity; No, Enter or back returns to device selection. No test starts here.") == "no":
        raise Back()
    for attr, setting in (("serial", "expect_serial"), ("model", "expect_model"), ("vendor", "expect_vendor"),
                          ("firmware", "expect_firmware"), ("protocol", "expect_protocol"), ("transport", "expect_transport"),
                          ("media", "expect_media"), ("rpm", "expect_rpm"), ("logical", "expect_logical"),
                          ("physical", "expect_physical"), ("size", "expect_size")):
        setattr(config, setting, getattr(device, attr))
    config.expect_id = device.unique_id()
    config.brand = ui.question("Brand/OEM on the physical label", config.brand or suggested_brand(device),
        hint="Use the carrier/label brand; Enter keeps the detected value.",
        help_text="Enter the carrier/label brand, e.g. Dell, HP/HPE, EMC or Sun. An Intel model sold by Dell can correctly have Dell here. This does not alter measured hardware identity.",
        validator=lambda x: x if x and len(x) <= 2000 and not any(ord(c) < 32 for c in x) else (_ for _ in ()).throw(CheckError("Enter a label brand or unknown")))
    config.profile = "auto"
    if job_scope(config) != previous_scope or (previously_audited and previous_identity !=
                                              (config.expect_id, config.expect_serial, config.expect_model)):
        config.job_check = "unknown"
        config.allow_destructive = False
    if getattr(config, "advanced", False):
        config = settings_menu(config, device, ui)
    config.audited, config.interactive = True, True
    expect_identity(device, config)
    validate_config(config, device)
    return config


def unused_log_name(path):
    """Suggest a name; O_EXCL at open remains the actual collision guard."""
    path = os.path.abspath(os.path.expanduser(str(path)))
    if not os.path.lexists(path):
        return path
    base = path[:-8] if path.endswith(".log.txt") else path
    for number in range(2, 10002):
        candidate = base + "_" + str(number) + ".log.txt"
        if not os.path.lexists(candidate):
            return candidate
    raise CheckError("Too many existing log names; choose an explicit new destination")


def log_operator_identity(environ=None, euid=None, pwd_lookup=None):
    """Resolve a caller from account data; malformed claimed sudo identity fails."""
    environ = os.environ if environ is None else environ
    euid = os.geteuid() if euid is None else euid
    lookup = pwd.getpwuid if pwd_lookup is None else pwd_lookup
    claims = [environ.get(name, '') for name in ('SUDO_UID', 'SUDO_GID', 'SUDO_USER')]
    if euid == 0 and any(claims):
        uid_text, gid_text, name = claims
        if (not isinstance(uid_text, str) or not isinstance(gid_text, str) or
                not re.fullmatch(r'[0-9]{1,10}', uid_text) or
                not re.fullmatch(r'[0-9]{1,10}', gid_text) or not isinstance(name, str) or not name):
            raise CheckError('Claimed sudo operator identity is malformed; correct SUDO_UID/GID/USER or use an explicit verified invocation')
        uid, gid = int(uid_text), int(gid_text)
        if not 0 < uid < 2 ** 32 - 1 or not 0 < gid < 2 ** 32 - 1:
            raise CheckError('Claimed sudo operator identity is outside the supported account range')
        try:
            account = lookup(uid)
        except (KeyError, OSError, ValueError, OverflowError) as exc:
            raise CheckError('Claimed sudo operator has no verified account') from exc
        if (account.pw_uid, account.pw_gid, account.pw_name) != (uid, gid, name):
            raise CheckError('Claimed sudo operator does not match the account database')
        route = 'verified-sudo-operator'
    else:
        try:
            account = lookup(euid)
        except (KeyError, OSError, ValueError, OverflowError) as exc:
            raise CheckError('Current account has no verified state-storage identity') from exc
        uid, gid = account.pw_uid, account.pw_gid
        route = 'direct-root' if euid == 0 else 'ordinary-user'
    home = account.pw_dir
    if not isinstance(home, str) or not os.path.isabs(home) or any(not char.isprintable() for char in home):
        raise CheckError('Verified account home is not a valid absolute path')
    return {'uid': uid, 'gid': gid, 'home': home, 'route': route}


def default_log_destination(level, identity, session_id, environ=None):
    environ = os.environ if environ is None else environ
    if identity['route'] == 'direct-root':
        directory = Path('/var/log/disktest')
    else:
        state = environ.get('XDG_STATE_HOME', '') if identity['route'] == 'ordinary-user' else ''
        if state and (not os.path.isabs(state) or any(not c.isprintable() for c in state)):
            raise CheckError('XDG_STATE_HOME must be an absolute path without control characters')
        directory = (Path(state) if state else Path(identity['home']) / '.local' / 'state') / 'disktest' / 'logs'
    extension = '.jsonl' if level == 'debug' else '.log.txt'
    return str(directory / ('session-' + str(session_id) + extension))


def prepare_default_log_directory(destination, identity, runner):
    """Create only private missing parents, under the verified intended owner.

    Each creation follows a positive backing proof on its held parent. Existing
    directories are never chowned or chmodded. A supervised child drops authority
    before creating an operator's directories; root-owned fallbacks are forbidden.
    """
    directory = str(Path(destination).parent)
    def prepare():
        if os.geteuid() == 0 and identity['uid'] != 0:
            os.setgroups([])
            os.setgid(identity['gid'])
            os.setuid(identity['uid'])
        fd = os.open('/', os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
        try:
            for component in Path(directory).parts[1:]:
                try:
                    child = os.open(component, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=fd)
                except FileNotFoundError:
                    parent = os.fstat(fd)
                    if parent.st_uid != identity['uid']:
                        raise CheckError('Missing log directory has no parent owned by the verified account')
                    log_directory_guard(fd, parent, None, simulated=runner.simulated)
                    os.mkdir(component, 0o700, dir_fd=fd)
                    child = os.open(component, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=fd)
                os.close(fd)
                fd = child
            status = os.fstat(fd)
            if status.st_uid != identity['uid'] or stat.S_IMODE(status.st_mode) & 0o077:
                raise CheckError('Default log directory must already be private and owned by the verified account; existing permissions are not changed automatically')
            return log_directory_guard(fd, status, None, simulated=runner.simulated)
        finally:
            os.close(fd)
    return runner.local_io('Prepare private log state directory', prepare)


def verify_log_operator_access(log, identity, runner):
    """Verify actual account traversal/read access rather than just file UID."""
    expected = log._file_identity
    def verify():
        if os.geteuid() == 0 and identity['uid'] != 0:
            os.setgroups([])
            os.setgid(identity['gid'])
            os.setuid(identity['uid'])
        fd = os.open('/', os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
        try:
            for component in Path(log.path).parts[1:-1]:
                child = os.open(component, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=fd)
                os.close(fd)
                fd = child
            file_fd = os.open(Path(log.path).name, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=fd)
            try:
                value = os.fstat(file_fd)
                if (value.st_dev, value.st_ino) != expected or value.st_uid != identity['uid']:
                    raise CheckError('Operator read check did not reach the created private log')
            finally:
                os.close(file_fd)
        finally:
            os.close(fd)
        return True
    return runner.local_io('Verify log access for its intended account', verify)


def configure_logging(config, device, ui, runner, diagnostic=False):
    """Establish one protected invocation journal before bulk target inventory."""
    log = ui.log
    if log is None:
        raise CheckError('Evidence logger was not initialized')
    if config.log_setup_done:
        if device is not None:
            checkpoint_log(ui, device, runner)
        return
    if config.interactive and not config.log_explicit:
        ui.text('Activity files can include device serials and local paths. Concise/normal retain summaries; verbose/debug retain complete application events. Nothing is uploaded.')
        config.log_level = ui.question('Log level', config.log_level, LOG_LEVELS,
            help_text='none creates no activity file or automatic recovery companion. Logging starts before inventory; its backing is protected from target work. Display level remains independent.')
        config.log_origin = 'interactive choice'
        config.log_explicit = True
    config.no_log = config.log_level == 'none'  # Read-only compatibility spelling; level owns behavior.
    log.level = config.log_level
    if config.log_level == 'none':
        log.discard()
        config.log_setup_done = True
        ui.text('Activity logging: none; no automatic recovery companion. Save the terminal buffer if needed.', role='secondary')
        return
    identity = log_operator_identity()
    explicit_path = bool(config.log_path)
    suggested = config.log_path or default_log_destination(config.log_level, identity,
                    ui.events.session_id + '-%06d' % ui.events.sequence)
    if suggested.startswith('~/'):
        suggested = str(Path(identity['home']) / suggested[2:])
    suggested = os.path.abspath(suggested)
    ui.text('A private activity journal is created before drive selection. These setup writes remain even if a later target is rejected.', role='secondary')
    while True:
        destination = ui.question('Log destination', suggested,
            hint='A new private file is required on proven storage. Existing files are never overwritten or appended.') if config.interactive else suggested
        if destination.startswith('~/'):
            destination = str(Path(identity['home']) / destination[2:])
        destination = os.path.abspath(destination)
        try:
            if not explicit_path and destination == suggested:
                prepare_default_log_directory(destination, identity, runner)
            def inspect_parent():
                parent = os.stat(str(Path(destination).parent), follow_symlinks=False)
                if parent.st_uid != identity['uid']:
                    raise CheckError('Log parent is not owned by the verified intended account; choose an account-owned private destination')
                return {'device': parent.st_dev, 'inode': parent.st_ino}
            parent = runner.local_io('Checking the selected log directory', inspect_parent)
            def guard(fd, opened_parent):
                if (opened_parent.st_dev, opened_parent.st_ino) != (parent['device'], parent['inode']):
                    raise CheckError('Log parent directory changed during selection')
                return log_directory_guard(fd, opened_parent, device, simulated=runner.simulated)
            log.open(destination, directory_guard=guard, owner=(identity['uid'], identity['gid']))
            verify_log_operator_access(log, identity, runner)
            config.log_path, config.log_setup_done = log.path, True
            ui.event('logging.selection', {'path': log.path, 'level': log.level, 'origin': config.log_origin,
                     'owner_uid': identity['uid'], 'owner_gid': identity['gid'], 'owner_route': identity['route'],
                     'operator_access_verified': True, 'backing': log.directory_observation})
            if device is not None:
                ui.event('target.identity', {'path': device.path, 'serial': device.serial, 'model': device.model,
                         'wwn': device.wwn, 'size': device.size})
            ui.field('Log', log.path)
            ui.field('Log level', log.level + ' (' + config.log_origin + '; independent of display)')
            if identity['route'] == 'direct-root':
                ui.text('This is a root-only private log. Use a deliberate privileged copy when sharing it.', role='secondary')
            if log.directory_observation.get('volatile'):
                ui.say('This journal is on volatile memory storage. Copy it to persistent storage before shutdown; synchronization does not provide reboot persistence.', 'WARN')
            return
        except (Cancelled, KeyboardInterrupt):
            raise
        except (CheckError, OSError, ValueError) as exc:
            if log.failed or log.active or log.prelude_truncated:
                ui.log_failed = ui.output_failed = True
                raise CheckError('Requested evidence log could not be established: ' + str(exc)) from exc
            if not config.interactive:
                raise CheckError(str(exc) + '; choose an explicit proven --log PATH, --log-level none, or correct the destination') from exc
            ui.say(str(exc), 'WARN')
            action = ui.question('Logging setup', 'change', ('change', 'none', 'cancel'),
                                 hint='Change chooses another exact path. None is an explicit opt-out. Cancel closes setup.')
            if action == 'none':
                config.log_level, config.log_origin, config.no_log = 'none', 'explicit setup opt-out', True
                log.level = 'none'
                log.discard()
                config.log_path, config.log_setup_done = None, True
                return
            if action == 'cancel':
                raise OperatorQuit('Operator cancelled protected journal setup')
            suggested, explicit_path = destination, True


def offer_session_recovery(config, device, runner, ui, explicit_path=""):
    """Offer only validated settings from a matching session; start a new ledger."""
    log = getattr(ui, "log", None)
    if not explicit_path and (config.yes or not config.interactive or log is None or not log.active):
        return config
    directory = str(Path(log.path).parent) if log is not None and log.active else os.getcwd()
    try:
        found = discover_recovery_records(directory, device, runner, explicit_path=explicit_path)
    except Cancelled:
        raise
    except (CheckError, OSError, ValueError) as exc:
        if explicit_path or getattr(runner, "blocked_reason", "") or ui.output_failed or ui.log_failed:
            raise
        ui.text("Saved runs could not be checked: " + str(exc) + ". Continue with the current settings.", role="warning")
        return config
    for warning in found.get("warnings", ()):
        ui.record("Recovery discovery: " + warning + "\n", "debug")
    if found.get("truncated"):
        ui.text("Saved-run search reached its directory limit; --recover PATH can review a specific record.", role="secondary")
    records = found.get("records", [])
    if not records:
        if explicit_path:
            raise CheckError("No matching recovery record could be read")
        return config
    selected, candidate = None, None
    for item in records:
        try:
            restored = restore_recovery_settings(config, device, item["record"])
        except (CheckError, ValueError, argparse.ArgumentTypeError) as exc:
            if explicit_path:
                raise
            ui.record("Recovery suggestion not eligible: " + str(exc) + "\n", "debug")
            continue
        selected, candidate = item, restored
        break
    if selected is None:
        ui.text("A previous run has different policy or invalid settings; review the current procedure instead.", role="secondary")
        return config
    record, age = selected["record"], max(0, int(selected["age_seconds"]))
    age_text = "%ss" % age if age < 60 else "%sm" % (age // 60) if age < 3600 else "%.1fh" % (age / 3600.0)
    stage = record["stage"] or (record["stages"][-1]["key"] if record["stages"] else "")
    stage_text = OPERATION_BY_KEY[stage].title if stage else "before the first stage"
    ui.section("Previous run found")
    ui.field("Same drive", "%s | %s" % (device.model, device.serial or device.wwn), role="strong")
    state_text = "no recorded finish" if record["status"] == "running" else record["status"]
    ui.field("Last saved", "%s ago | %s | %s" % (age_text, state_text, stage_text))
    if record["summary"]["message"]:
        ui.field("Earlier stop", record["summary"]["message"][:240])
    ui.text("Reuse its settings, then review and approve a fresh procedure. Completed stages are not carried over.")
    recovered_semantics = recovery_settings_semantics(record["program_version"])
    if recovered_semantics == "settings-085" and record["program_version"] != VERSION:
        ui.text("0.8.5 settings migration: existing values are preserved; new input mode defaults to Auto. "
                "Retries remain additional attempts (0–5); every optional recovery route now shares the "
                "current min(16, 8 × retries) allowance and Auto/Ask/Stop rules.")
    elif record["program_version"] != VERSION:
        ui.text("DiskTest " + record["program_version"] + " settings migration: selections and retry limits are preserved. "
                "Approval, coverage and recovery usage start fresh; no earlier authority is restored.")
    unclosed_mutation = record["status"] == "running" and record["stage"] in MUTATING_OPERATIONS
    if record["summary"]["mutation_attempted"] or record["summary"]["partial_io_unknown"] or unclosed_mutation:
        ui.text("Earlier changes may be partial. Starting again can overwrite the drive; no rollback or write-offset resume is available.", role="warning")
    ui.record("Recovery suggestion: " + json.dumps({"path": selected["path"], "run_id": record["run_id"],
              "updated_unix": record["updated_unix"], "settings": record["settings"]}, sort_keys=True) + "\n", "debug")
    if ui.question("Reuse these settings for a fresh run", "no", ("yes", "no"),
                   help_text="Yes restores selections only. Current identity, ownership, health, work order and Start approval still apply. No keeps this invocation's settings; neither choice executes a test.") != "yes":
        ui.text("Keeping the current settings for a new procedure.", role="secondary")
        return config
    # This physical-label check was performed in this invocation, against the
    # freshly discovered target. No attestation is imported from the record.
    expect_identity(device, config)
    candidate.audited = config.audited
    candidate.interactive = True
    runner.heartbeat, runner.audit_output = candidate.heartbeat, candidate.audit_output
    ui.output, ui.color_mode, ui.progress_mode = candidate.audit_output, candidate.color, candidate.progress
    ui.input_mode = candidate.input_mode
    if log is not None:
        log.level = candidate.log_level
    ui.text("Settings restored. Review the newly derived plan and confirm the work order before Start.", role="strong")
    return candidate


def outcome_exit(outcome):
    if outcome.session_interrupted:
        return 130
    if outcome.session_failures:
        return 2
    return outcome_assessment(outcome).exit_code


def installation_trust(path=None):
    """Advisory install-chain audit; already executing code cannot certify itself."""
    source = Path(os.path.abspath(path or __file__))
    issues = []
    for item in (source,) + tuple(source.parents):
        try:
            observed = os.lstat(str(item))
        except OSError as exc:
            issues.append(str(item) + ": " + str(exc))
            continue
        if stat.S_ISLNK(observed.st_mode):
            issues.append(str(item) + ": symbolic link; review its complete target chain")
        elif observed.st_uid != 0 or observed.st_mode & 0o022:
            issues.append(str(item) + ": must be root-owned and not group/world writable for a permanent privileged installation")
    return issues


HOST_TOOL_QUERIES = (
    ("smartctl", "Identity and health", ("--version",)),
    ("lsblk", "Identity and health", ("--version",)),
    ("blockdev", "Identity and health", ("--version",)),
    ("fuser", "Identity and health", ("-V",)),
    ("dd", "Workloads", ("--version",)),
    ("fio", "Workloads", ("--version",)),
    ("wipefs", "Temporary metadata", ("--version",)),
    ("parted", "Temporary metadata", ("--version",)),
    ("partprobe", "Temporary metadata", ("--version",)),
    ("udevadm", "Temporary metadata", ("--version",)),
    ("mkfs.ext4", "Temporary metadata", ("-V",)),
    ("mke2fs", "Temporary metadata", ("-V",)),
    ("e2fsck", "Temporary metadata", ("-V",)),
    ("sg_requests", "Protocol and final state", ("--version",)),
    ("sg_sync", "Protocol and final state", ("--version",)),
    ("sg_readcap", "Protocol and final state", ("--version",)),
    ("sg_inq", "Protocol and final state", ("--version",)),
    ("sg_logs", "Protocol and final state", ("--version",)),
    ("sg_start", "Protocol and final state", ("--version",)),
    ("hdparm", "Protocol and final state", ("-V",)),
    ("nvme", "Protocol and final state", ("version",)),
    ("blkdiscard", "Protocol and final state", ("--version",)),
    ("journalctl", "Kernel evidence", ("--version",)),
    ("dmesg", "Kernel evidence", ("--version",)),
)


def collect_host_capabilities(runner=None):
    """Collect host metadata and code-owned version queries; never select a disk.

    This report is inventory, not an operation authorization or a qualification
    result. A version banner alone does not prove all required utility features.
    """
    runner = runner or Runner(UI(color="never", stream=io.StringIO(), output="readable", progress="plain"))
    records = []
    for name, category, arguments in HOST_TOOL_QUERIES:
        record = {"name": name, "category": category, "query": [name] + list(arguments),
                  "resolved_executable": shutil.which(name, path=SAFE_PATH) or "",
                  "status": "missing", "returncode": None, "version_text": ""}
        if runner.available(name):
            try:
                with runner.ui.inspection():
                    result = runner.run(record["query"], timeout=10, display=False)
                complete = not (result.interrupted or result.timed_out or result.truncated or result.skipped)
                lines = [safe_text(line.strip()) for line in (result.stdout + "\n" + result.stderr).splitlines() if line.strip()]
                record.update(returncode=result.returncode, version_text=lines[0][:512] if lines else "",
                              status="reported" if result.returncode == 0 and complete and lines else "unverified")
                if result.provenance is not None:
                    record["provenance"] = dataclasses.asdict(result.provenance)
                    record["resolved_executable"] = result.provenance.resolved_executable
                if not complete:
                    record["reason"] = "Version query did not complete with untruncated evidence"
            except (CheckError, OSError) as exc:
                record.update(status="unverified", reason=safe_text(str(exc)))
        record["next_action"] = ("Review the distribution package providing " + name + " for dependent operations"
                                 if record["status"] == "missing" else
                                 "Inspect this utility's version output and supported flags on this host"
                                 if record["status"] == "unverified" else
                                 "Actual operation features and device eligibility are checked at use")
        records.append(record)
    route = "portable-archive" if ".pyz/" in __file__ else "package-directory"
    return {"schema_version": 1, "report_type": "host_capability_inventory", "version": VERSION,
            "observed_at_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
            "host": {"platform": sys.platform, "kernel": os.uname().release,
                     "architecture": os.uname().machine, "python": sys.version.split()[0],
                     "page_size_bytes": os.sysconf("SC_PAGE_SIZE"), "effective_uid": os.geteuid(),
                     "interpreter": os.path.realpath(sys.executable),
                     "pidfd_api_present": callable(getattr(os, "pidfd_open", None)),
                     "procfs_present": os.path.isdir("/proc/self/fd")},
            "delivery": {"engine_route": route, "engine_path": __file__, "isolated": bool(sys.flags.isolated),
                         "site_disabled": bool(sys.flags.no_site)},
            "log_backing": {"status": "unverified", "reason": "A destination and selected target are required for a separation proof"},
            "installation": {"scope": "Advisory ownership/mode check of this script and its parent directories",
                             "issues": installation_trust()},
            "tools": records, "target_accessed": False, "hardware_qualification_performed": False,
            "operation_authorization": False,
            "scope": "Executable presence and bounded version queries only; utility features and target eligibility are checked for the actual plan"}


def doctor_report(ui, machine=False):
    """Render the same read-only inventory for operators or automation."""
    if not machine:
        ui.section("DISKTEST %s - host and command capabilities" % VERSION)
        ui.text("Checking installed utilities. No target is opened and nothing is installed.")
    report = collect_host_capabilities(Runner(ui))
    if ui.output == 'debug':
        ui.event('doctor.report', report)
        return 0
    if machine:
        print(json.dumps(report, indent=2, sort_keys=True))
        return 0
    host = report["host"]
    ui.field("Host", "%s | kernel %s | %s" % (host["platform"], host["kernel"], host["architecture"]))
    ui.field("Python", host["python"] + " | " + host.get("interpreter", sys.executable))
    ui.field("Page size", str(host["page_size_bytes"]) + " bytes")
    issues = report["installation"]["issues"]
    ui.field("Install chain", "root-owned and not group/world writable" if not issues else "review required for permanent privileged use")
    for issue in issues:
        ui.text(issue)
    previous = None
    for record in report["tools"]:
        if record["category"] != previous:
            ui.subheading(record["category"])
            previous = record["category"]
        value = record["version_text"] or ("not installed" if record["status"] == "missing" else "version unverified")
        if record["status"] == "unverified":
            value += " [query status %s]" % record["returncode"]
        ui.field(record["name"], value)
        if record["status"] != "reported" and record.get("next_action"):
            ui.text(record["next_action"])
    ui.text("Missing utilities affect their dependent steps. Version presence is not hardware qualification.")
    ui.text("Permanent privileged use requires a root-owned script and parent directories. Use --doctor-json for a machine-readable inventory.")
    return 0


def new_target_runtime(config, ui):
    """A distinct target session has fresh worker, probe and observation state."""
    runner = SimRunner(config.simulate, ui, config.heartbeat) if config.simulate else Runner(ui, config.heartbeat)
    runner.interactive = bool(sys.stdin.isatty())
    runner.audit_output = config.audit_output
    probe = SimProbe(runner, ui) if config.simulate else Probe(runner, ui)
    probe.exclusive_discovery = not config.simulate
    ui.target_session_id = os.urandom(16).hex()
    ui.completed_execution = None
    ui.report_delivery = {"status": "not-requested", "path": None, "required": False}
    config._target_session_id = ui.target_session_id
    ui.record("Target session: " + ui.target_session_id + " | no qualification work approved\n", "debug")
    return runner, probe


def change_target_session(config, ui, runner, probe, execution_started=False):
    """Finalize one reviewed target before permitting another target's setup."""
    _raise_if_session_stopped(runner)
    if execution_started or getattr(runner, "active", None) is not None or getattr(runner, "blocked_reason", ""):
        raise CheckError("Change drive is unavailable while work or worker custody is unresolved")
    previous_log = ui.log
    if previous_log is not None and previous_log.active:
        ui.event('target.closed', {'reason': 'operator selected another drive',
                                 'qualification_started': False})
        checkpoint_log(ui)
    ui.text('Closing the reviewed target epoch before selecting another drive. The invocation journal remains open.')
    probe.release()
    ui.events.bind_target('', {'state': 'awaiting fresh selection'})
    if config.report_path:
        ui.text("The qualification-report destination is cleared for the new target; choose it again explicitly.")
    config.report_path = None
    config._report_preflight = None
    ui.completed_execution = None
    defaults = Config()
    target_fields = ("device", "brand", "job_check", "order_ref", "part_number", "order_reviewed", "part_match",
                     "target_system", "system_match", "full_write_required", "allow_destructive", "yes", "audited",
                     "hotplug_confirmed", "slot", "remove", "exceptions", "accept_optional_smart_gap",
                     "step_overrides", "step_parameters", "approved_plan_digest", "tool_snapshot", "tool_features")
    for name in target_fields + tuple(field.name for field in dataclasses.fields(config) if field.name.startswith("expect_")):
        setattr(config, name, copy.deepcopy(getattr(defaults, name)))
    config._exception_activation = {}
    config.profile, config.interactive = "auto", True
    ui.text("Choose the next physical drive. Identity, current use, work order and Start approval will be checked afresh.")
    return new_target_runtime(config, ui)


def _run_main(argv=None, ui=None):
    arguments = list(sys.argv[1:] if argv is None else argv)
    parser = argument_parser()
    removed = {
        "--profile": "There is one procedure. Its steps are derived from the drive; omit --profile.",
        "--context": "Company rules apply on every run. Omit --context; there is no technical/company choice.",
        "--platform": "Use --intended-system only to record a known required test system; ordinary use needs no system selector.",
        "--list-platforms": "Use --list-systems to inspect known required test environments.",
    }
    for argument in arguments:
        option = argument.split("=", 1)[0]
        if option in removed:
            parser.exit(2, "disktest: " + removed[option] + "\nNo device was accessed.\n")
    try:
        request = normalize_request(arguments)
    except RequestError as exc:
        parser.error(str(exc))
    arguments = list(request.arguments)
    args = parser.parse_args(arguments)
    if request.helper and args.device_ref:
        parser.error("Device-free helpers do not accept a target reference")
    supplied = {argument.split('=', 1)[0] for argument in arguments if argument.startswith('--')}
    explicit_log_level = args.log_level if '--log-level' in supplied else None
    if args.doctor or args.doctor_json or args.list_steps or args.list_scenarios:
        helper_ui = ui or UI()
        helper_ui.output = args.audit_output
        helper_config = Config(log_path=args.log_path, log_level=args.log_level, no_log=args.no_log,
                               audit_output=args.audit_output, log_explicit=True)
        helper_config.log_level, helper_config.log_origin = resolve_log_level(VERSION, 'doctor' if args.doctor or args.doctor_json else 'catalog',
            explicit_level=explicit_log_level, explicit_path=args.log_path, no_log=args.no_log)
        helper_config.no_log = helper_config.log_level == 'none'
        if helper_ui.log is None:
            helper_ui.log = EvidenceLog(level=helper_config.log_level)
        if helper_config.log_level == 'none':
            helper_ui.log.level = 'none'
            helper_ui.log.discard()
            helper_config.log_setup_done = True
        else:
            if args.doctor_json and helper_ui.output != 'debug':
                helper_ui.stream = sys.stderr
            configure_logging(helper_config, None, helper_ui, Runner(helper_ui))
        if args.doctor or args.doctor_json:
            return doctor_report(helper_ui, machine=args.doctor_json)
        if args.list_steps:
            for spec in OPERATIONS:
                helper_ui.text("%-12s %-11s %s | parameters: %s" % (spec.key, spec.effect, spec.title, ", ".join(spec.parameters) or "none"))
            return 0
        helper_ui.text('Synthetic fixtures only; none execute real commands or access real devices.')
        for name, meaning in SCENARIOS.items():
            helper_ui.text('%-24s %s' % (name, meaning))
        return 0
    if args.device_ref and args.device:
        parser.error("Use either the positional device or --device, not both")
    values = vars(args).copy()
    values["command"] = request.verb
    values["device"] = values.pop("device_ref") or values["device"]
    values.pop("list_scenarios")
    values.pop("doctor")
    values.pop("doctor_json")
    values.pop("list_steps")
    exception_requests = values.pop("exception_requests")
    recover_path = values.pop("recover_path")
    selections, parameters = values.pop("set_step"), values.pop("step_param")
    values["step_overrides"] = dict(selections)
    values["step_parameters"] = {}
    for key, name, value in parameters:
        values["step_parameters"].setdefault(key, {})[name] = value
    if values["step_overrides"].get("discard") == "on":
        values["discard"] = True
    list_systems = values.pop("list_systems")
    check_policy = values.pop("check_policy")
    legacy = values.pop("legacy_output")
    if legacy is not None:
        if any(x == "--output" or x.startswith("--output=") for x in arguments):
            parser.error("Use --output or the legacy --audit-output alias, not both")
        values["audit_output"] = "debug" if legacy == "full" else "concise"
    config = Config(**values)
    preferences = PreferenceSelections()
    if config.preferences_file:
        try:
            preferences, config.preferences_digest, config.preferences_file = read_preferences_file(config.preferences_file)
            supplied = {argument.split("=", 1)[0] for argument in arguments if argument.startswith("--")}
            explicit = {action.dest for action in parser._actions if supplied.intersection(action.option_strings)}
            for name, value in preferences.items():
                if name not in explicit and not (name == "audit_output" and legacy is not None):
                    setattr(config, name, value)
        except (CheckError, OSError, ValueError, argparse.ArgumentTypeError) as exc:
            (ui or UI()).result("Not started — saved preferences need attention", str(exc),
                "Correct the preferences file or omit --preferences-file, then run DiskTest again. No device command was issued.",
                verdict="PREFERENCES HOLD", role="danger")
            return 2
    config.interactive = config.interactive or request.verb == "wizard" or bool(recover_path) or config.advanced or not arguments or (not config.device and not config.simulate) or (sys.stdin.isatty() and not config.yes and not config.plan_only)
    command_scope = getattr(config, 'command', 'wizard')
    if config.simulate:
        command_scope = 'simulation'
    elif list_systems or check_policy:
        command_scope = 'catalog' if list_systems else 'validate'
    config.log_level, config.log_origin = resolve_log_level(VERSION, command_scope,
        explicit_level=explicit_log_level, explicit_path=config.log_path,
        saved_level=preferences.get('log_level'), no_log=config.no_log)
    config.log_explicit = ('--log-level' in supplied or '--no-log' in supplied or
                          '--log' in supplied or 'log_level' in preferences and not preferences.log_choice_required)
    config.no_log = config.log_level == 'none'
    if preferences.log_choice_required and not config.log_explicit and command_scope not in ('catalog', 'validate', 'doctor', 'simulation'):
        if not config.interactive:
            raise CheckError(preferences.migration_notice)
        config.log_origin = 'legacy preference requires an explicit selection'
    if recover_path:
        config.yes = False  # Explicit recovery always reaches fresh Start review.
    if ui is None:
        raise CheckError("Internal UI/log context is missing")
    ui.color_mode, ui.output, ui.progress_mode = config.color, config.audit_output, config.progress
    ui.input_mode = config.input_mode
    ui.log.level = config.log_level
    if config.audit_output == 'debug' and config.interactive:
        if not config.control_terminal or not sys.stdin.isatty():
            raise CheckError('Interactive debug JSONL requires --control-terminal and terminal stdin; otherwise use a complete noninteractive request')
        if ui.machine_stream.isatty():
            raise CheckError("Redirect debug stdout to a file or pipe before using the interactive control terminal")
        fd = os.open('/dev/tty', os.O_WRONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
        try:
            # tcgetpgrp on input requires that it is our controlling terminal.
            # /dev/tty is an alias and has a different st_rdev than its PTY slave.
            if os.tcgetpgrp(sys.stdin.fileno()) != os.getpgrp() or os.tcgetpgrp(fd) != os.getpgrp():
                raise CheckError('The explicit control channel requires foreground controlling-terminal input')
            ui.control_stream = os.fdopen(fd, 'w', encoding='utf-8', buffering=1)
        except BaseException:
            os.close(fd)
            raise
        ui.stream = ui.control_stream
    if preferences.migration_notice:
        ui.text(preferences.migration_notice, role='warning')
    original_expected = {f.name: getattr(config, f.name) for f in dataclasses.fields(config) if f.name.startswith("expect_")}
    original_brand = config.brand
    try:
        if config.policy_file:
            config.policy_data, config.policy_digest, config.policy_file = read_policy_file(config.policy_file)
        if list_systems or check_policy:
            config.interactive = False
            configure_logging(config, None, ui, Runner(ui))
        if list_systems:
            for pid, entry in platform_catalog(config).items():
                ui.say("%-20s %s | %s" % (pid, "LOCAL IF ELIGIBLE" if pid == "generic-linux" else "MANUAL / INVENTORY", entry["title"]))
            return 0
        if check_policy:
            if not config.policy_file:
                raise CheckError("--check-policy requires an explicit --policy-file")
            ui.say("POLICY VALID: %s | schema=1 | SHA256=%s" % (config.policy_data["policy_id"], config.policy_digest), "PASS")
            ui.raw(json.dumps(config.policy_data, indent=2, ensure_ascii=True, sort_keys=True) + "\n")
            ui.say("Validation establishes schema/trust only, not company approval or compatibility. No device was accessed.")
            return 0
        validate_config(config)
        if recover_path and not sys.stdin.isatty():
            raise CheckError("--recover needs an interactive terminal to review the saved settings and approve a fresh procedure")
        if config.policy_file:
            announce_policy_snapshot(config, ui)
    except (CheckError, OSError, ValueError, argparse.ArgumentTypeError) as exc:
        ui.result("Not started — configuration needs attention", str(exc),
                  "Correct the reported setting or file, then run DiskTest again. No device command was issued.",
                  verdict="CONFIGURATION HOLD", role="danger")
        return 2
    ui.section("DISKTEST %s | %s" % (VERSION, "SIMULATION - no real device access" if config.simulate else "Local Linux workshop"))
    ui.text(datetime.datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S %Z"), role="secondary")
    ui.record("Runtime: Python %s | platform %s | effective uid %s\n" % (sys.version.replace("\n", " "), sys.platform, os.geteuid()), "debug")
    if config.preferences_file:
        ui.record("Preferences SHA256=" + config.preferences_digest + "; path=" + config.preferences_file + "\n", "debug")
    ui.record("Display: %s. Progress: %s. File logging is selected separately.\n" % (config.audit_output, config.progress), "debug")
    if not config.simulate and os.geteuid() != 0:
        ui.result("Not started — administrator access required",
                  "Identity, health and in-use checks need privileged access. No disk command was run.",
                  "Use the administrator-owned system installation, then review the selected drive.",
                  verdict="NOT STARTED — administrator access required", role="warning",
                  next_command=["sudo", "/usr/local/bin/disktest"] + arguments)
        return 2
    runner, probe = new_target_runtime(config, ui)
    if config.simulate:
        ui.text("SYNTHETIC: " + SCENARIOS[config.simulate])
        config.device = config.device or runner.device.path
    execution_started = False
    try:
        configure_logging(config, None, ui, runner)
        while True:
            try:
                selected = None
                if config.interactive or not config.device:
                    config.device, selected = select_target(config, runner, ui)
                validate_config(config)
                ui.say("Checking identity, sector format, health and whether the drive is in use...")
                recovery_controller(runner, config)
                device = probe.discover(config.device, verbose=True)
                _raise_if_session_stopped(runner)
                check_target_selection(device, selected)
                verify_selected_log_backing(ui, device, simulated=runner.simulated)
                config.device = device.path
                print_device_card(device, ui)
                if (device.telemetry_limitations or device.recovered_diagnostics) and hasattr(runner, "show_diagnostics"):
                    runner.show_diagnostics()
                    source = getattr(probe, "last_smart", {}).get("_disktest_smart_argv")
                    if isinstance(source, list) and source and all(isinstance(arg, str) for arg in source):
                        ui.text("Verified core evidence from this completed read-only query:")
                        ui.command(source, label="Completed query (captured evidence)")
                expect_identity(device, config)
                if config.command == "inspect":
                    configure_logging(config, device, ui, runner, diagnostic=True)
                    usage, layout = target_facts(device)
                    ui.result("Inspection complete",
                              "Bounded identity, health, current-use and layout observations were collected. No qualification workload was started.",
                              "Review the observations with plan; an active procedure needs a fresh evaluated plan and deliberate approval.",
                              verdict="INSPECTED / NOT QUALIFIED")
                    return 0
                # Every discovered target reaches a reviewable scoped plan.
                # Actual hazards still prohibit dependent operations at their gates.
                if config.interactive:
                    config = audit_settings(config, device, probe, ui)
                validate_config(config, device)
                expect_identity(device, config)
                configure_logging(config, device, ui, runner)
                config = offer_session_recovery(config, device, runner, ui, recover_path)
                recover_path = ""
                displayed_review = None
                offered_exceptions = set()
                while True:
                    snapshot_tool_availability(config, device, runner)
                    current_candidates = {item.code: item for item in exception_candidates(device, config)}
                    if config.exceptions:
                        retained = [record for record in config.exceptions if isinstance(record, dict)
                            and record.get("code") in current_candidates and
                            validate_exception(device, config, current_candidates[record["code"]])]
                        if len(retained) != len(config.exceptions):
                            config.exceptions = retained
                            config._exception_activation = {}
                            config.approved_plan_digest = ""
                            config.allow_destructive = False
                            config.job_check = "unknown"
                            ui.text("Previous exception no longer matches this target, evidence or plan. Review and confirm a new scope if needed.", role="warning")
                    if exception_requests:
                        if not config.interactive and not (config.expect_serial or config.expect_id):
                            raise CheckError("A noninteractive exception requires an explicit --expect-serial or --expect-id")
                        for request in exception_requests:
                            record = grant_exception(device, config, request["code"], request["reference"], request["reason"],
                                                     confirmed_risk=request["acknowledge"], confirmation=request["confirmation"])
                            ui.record("Scoped exception: " + json.dumps(record, sort_keys=True) + "\n", "debug")
                        exception_requests = []
                    policy = derive_policy(device, config)
                    plan = build_plan(device, config, policy)
                    review = (plan_fingerprint(device, config, policy, plan),
                              tuple(policy.reasons + policy.limitations + policy.notes),
                              tuple(device.telemetry_limitations))
                    if review != displayed_review or config.plan_only:
                        if policy.profile == "inventory":
                            show_blocked(device, config, policy, ui, probe)
                        print_plan(device, config, policy, plan, ui, commands=config.plan_only)
                        if policy.profile != "inventory":
                            for note in backend_notes(config):
                                ui.text("Available alternative: " + note, role="secondary")
                        displayed_review = review
                    else:
                        ui.text("Plan unchanged. Type plan to display it again.", role="secondary")
                    if config.plan_only:
                        ui.say("PLAN ONLY: no test, self-test, metadata change, write, discard or removal was executed.")
                        return 0
                    preview = (exception_preview(device, config, policy, plan)
                               if not config.yes and review[0] not in offered_exceptions else None)
                    approval_policy = preview["policy"] if preview else policy
                    if approval_policy.profile != "inventory" and config.job_check != "yes":
                        if config.yes or (not sys.stdin.isatty() and not config.interactive):
                            raise JobNotReady("Work-order checks are not confirmed. Review --plan-only; use --job-checked only after checking the order, physical part, intended system and required coverage. No test started.")
                        if not audit_job(config, device, approval_policy, ui):
                            return 2
                    if config.yes:
                        break
                    if not sys.stdin.isatty() and not config.interactive:
                        raise CheckError("No interactive terminal for plan approval. Inspect --plan-only, then use --yes with all required authorization/identity options.")
                    while True:
                        shown_config = preview["config"] if preview else config
                        shown_policy = preview["policy"] if preview else policy
                        shown_plan = preview["plan"] if preview else plan
                        approval = "Collect these diagnostics" if policy.profile == "inventory" else "Start this procedure"
                        if preview:
                            approval = "Continue with these changes"
                            print_exception_review(device, preview, ui)
                        elif policy.profile != "inventory" and device.telemetry_limitations:
                            approval = "Start with this SMART limitation"
                        if not preview:
                            ui.field("Target", "%s | %s | %s" % (device.path, device.model, device.serial or device.wwn or "unverified"), role="strong")
                            if any(step.mutation for step in plan):
                                ui.text("Erases existing partitions and data on this drive.", role="danger")
                            else:
                                ui.text("This plan does not write host payload or change the drive format.", role="strong")
                        actions = ("yes", "no", "options", "details", "change", "help", "quit",
                                   "investigate", "exceptions", "commands", "edit", "settings", "plan", "back")
                        if preview:
                            actions += ("limited",)
                        visible = ("yes", "no", "options", "details", "change", "help", "quit") + (("limited",) if preview else ())
                        action = ui.question(approval, "no", actions, quit_on_no=True, escape_value="stay",
                            actions=ui.panel(approval, visible, "no", "stay").actions,
                            aliases={"o": "options", "d": "details", "c": "change", "h": "help", "q": "quit", "change drive": "change", "settings": "options"},
                            help_text="Yes starts the displayed procedure, including any scoped changes above. No asks whether to quit, with No as the initial default. y/n are accepted. "
                            "Options changes the proposal; Details shows the plan, commands and observations. Change drive finalizes this target session before a new review. "
                            "Escape stays at Review. Quit opens a protected No-default question. Expert plan/commands/settings/edit/investigate/exceptions words remain available. "
                            "Missing required evidence still prevents PASS.")
                        if action == "no":
                            ui.result("Not started — you chose to quit",
                                      "The proposed work was not approved; no qualification stage executed.",
                                      "Run DiskTest again when ready. Review the same drive and approve the intended procedure.",
                                      verdict="NOT STARTED — operator declined; no workload executed")
                            return 130
                        if action == "quit":
                            if ui.question("Quit this run?", "no", ("yes", "no"), _quit_confirmation=True,
                                hint="No returns to the pending decision; no work starts.") == "yes":
                                raise OperatorQuit("Operator confirmed quit before qualification")
                            continue
                        if action == "help":
                            ui.section("Review help")
                            ui.text("Match the Target to the physical label and check the stated changes. Yes approves this exact displayed procedure once. No opens Quit, where No returns here. Options edits the proposal; Details explains its coverage and commands. Change drive closes this target's record before a new review.")
                            ui._refresh_terminal()
                            ui.text(("Arrows/Tab focus; Enter selects. " if ui.keyboard_available else "Type a displayed short label or full word, then Enter. ") +
                                    "Escape returns one level in a nested view and stays here at root Review. Missing required evidence never becomes PASS.")
                            continue
                        if action == "change":
                            raise Back()
                        if action == "details":
                            action = details_menu(device, shown_config, shown_policy, shown_plan, ui)
                            if action == "back":
                                continue
                        if action == "commands":
                            print_command_detail(device, shown_config, shown_policy, shown_plan, ui)
                            continue
                        if action == "plan":
                            print_plan(device, shown_config, shown_policy, shown_plan, ui, proposal=bool(preview))
                            continue
                        if action == "investigate":
                            device = investigate_setup(device, config, probe, ui)
                            displayed_review = None
                            break
                        if action == "exceptions":
                            if preview:
                                print_exception_review(device, preview, ui)
                                continue
                            if exception_preview(device, config, policy, plan):
                                offered_exceptions.discard(review[0])
                                break
                            exceptions_menu(device, config, ui)
                            continue
                        if action == "limited":
                            offered_exceptions.add(review[0])
                            ui.text("Keeping the original scope. Review its Start decision below.", role="secondary")
                            break
                        if action in ("options", "settings", "edit"):
                            config = settings_menu(config, device, ui, runner) if action != "edit" else edit_steps(config, device, ui)
                            runner.heartbeat, runner.audit_output = config.heartbeat, config.audit_output
                            break
                        # One deliberate Yes is both the scoped exception and
                        # approval to start this exact proposed procedure.
                        if preview:
                            config = accept_exception_preview(device, config, preview, ui, answer=action)
                            policy, plan = preview["policy"], preview["plan"]
                        else:
                            config.allow_destructive = bool(config.audited and any(step.mutation for step in plan))
                            if device.telemetry_limitations and policy.profile != "inventory":
                                config.accept_optional_smart_gap = True
                        break
                    if action not in ("options", "settings", "edit", "investigate", "exceptions", "limited"):
                        break
                runner.heartbeat = config.heartbeat
                runner.audit_output = config.audit_output
                ui.output = config.audit_output
                if config.report_path:
                    prepare_report_destination(config, device, runner)
                approve_plan(device, config, policy, plan)
                ui.record("Approved plan SHA256: " + config.approved_plan_digest + "\n", "debug")
                execution_started = True
                outcome = execute(device, config, runner, probe, ui)
                finish_qualification_delivery(config, runner, ui)
                return outcome_exit(outcome)
            except Back:
                runner, probe = change_target_session(config, ui, runner, probe, execution_started)
                original_expected = {name: getattr(config, name) for name in original_expected}
                original_brand = config.brand
                continue
            except Cancelled:
                raise
            except (CheckError, argparse.ArgumentTypeError) as exc:
                _raise_if_session_stopped(runner)
                if config.interactive and not ui.output_failed and not ui.log.failed and not execution_started and runner.active is None and not runner.blocked_reason:
                    ui.event('target.selection_rejected', {'reference': config.device, 'reason': str(exc)})
                    ui.say(human_error(str(exc)), "FAIL")
                    action = ui.question("Select the device again", "no", ("yes", "no"), quit_on_no=True)
                    if action == "yes":
                        probe.release()
                        ui.events.bind_target('', {'state': 'selection rejected'})
                        config.job_check, config.audited, config.allow_destructive = "unknown", False, False
                        config.exceptions = []
                        config.brand = original_brand
                        for name, value in original_expected.items():
                            setattr(config, name, value)
                        runner, probe = new_target_runtime(config, ui)
                        continue
                    raise OperatorQuit("Operator confirmed quit after device selection failed: " + str(exc))
                raise
    except (Cancelled, KeyboardInterrupt) as exc:
        ui.result("Interrupted" if execution_started else "Not started — session closed",
                  str(exc) or "The session was interrupted.",
                  "Keep the recorded stage results and recheck the same drive before restarting." if execution_started else
                  "No qualification stage started. Run DiskTest again when ready.",
                  verdict="INCOMPLETE / INTERRUPTED" if execution_started else "NOT STARTED / INTERRUPTED")
        return 130
    except (CheckError, OSError, ValueError, argparse.ArgumentTypeError) as exc:
        ui.result("Testing stopped" if execution_started else "Not started — resolve this condition",
                  human_error(str(exc)),
                  "Resolve the reported condition, recheck the same drive and review a new procedure. No later workload is authorized.",
                  verdict="NOT STARTED / HOLD", role="danger")
        return 2
    finally:
        if config.report_path and not execution_started:
            ui.field("Report delivery", "Not created: no qualification procedure executed; no assessment is available for export", role="warning")
        probe.release()


def _main(argv=None):
    """Finalize the current target's log after explicit session transitions."""
    log = EvidenceLog()
    ui = UI(log=log)
    code = 2
    try:
        code = _run_main(argv, ui)
    finally:
        failed = False
        current_log = ui.log or log
        try:
            ui.finish_progress()
        except (CheckError, OSError, ValueError) as exc:
            failed = True
            ui._fallback("PROGRESS FINALIZATION FAILED: " + str(exc) + "\n")
        try:
            current_log.close()  # Always release the file, even if terminal output failed.
            if current_log is not log and not log.closed:
                log.close()
        except (CheckError, OSError, ValueError) as exc:
            failed = True
            ui._fallback("LOG FINALIZATION FAILED: " + str(exc) + "\n")
        failed = failed or current_log.failed or log.failed or ui.log_failed or ui.output_failed
        ui.log = None  # A closed log cannot accept a claim about its own sync.
        if failed:
            code = 2
            ui._fallback("Result: Evidence incomplete\nWhy: The requested log or display could not be finalized.\nNext: Keep the partial log and recorded stage results; resolve the output/storage failure before restarting.\n")
        elif current_log.closed_cleanly:
            ui.say("Log saved and synchronized: " + current_log.path)
        if ui.control_stream is not None:
            ui.control_stream.close()
    return code


def main(argv=None):
    """Queue interactive pauses outside supervised work; terminate deliberately."""
    global CONTROL_MAILBOX, CONTROL_ACTIVE
    previous_mailbox, CONTROL_MAILBOX = CONTROL_MAILBOX, ControlMailbox()
    previous_active, CONTROL_ACTIVE = CONTROL_ACTIVE, True
    previous = {sig: signal.getsignal(sig) for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)}
    def pause(signum, frame):
        # Do not unwind Python bookkeeping between completed native commands.
        # Input and native supervision temporarily install their own handlers;
        # the next safe boundary consumes this request without granting work.
        if sys.stdin.isatty():
            CONTROL_MAILBOX.request_pause()
        else:
            reason = "Interrupted without an interactive terminal"
            CONTROL_MAILBOX.request_stop(reason, signum)
            raise TerminationRequested(reason, signum)
    def terminate(signum, frame):
        # Cancellation must not be swallowed by diagnostic CheckError recovery.
        reason = signal.Signals(signum).name + " requested an orderly stop; autonomous hardware work may still be active"
        CONTROL_MAILBOX.request_stop(reason, signum)
        raise TerminationRequested(reason, signum)
    signal.signal(signal.SIGTERM, terminate)
    signal.signal(signal.SIGHUP, terminate)
    signal.signal(signal.SIGINT, pause)
    try:
        return _main(argv)
    except (Cancelled, KeyboardInterrupt) as exc:
        UI("never").result("Session interrupted", str(exc) or "The operator stopped the session.",
                           "Keep the latest stage results. Recheck the same drive before starting another procedure.",
                           verdict="INCOMPLETE / INTERRUPTED")
        return 130
    except (CheckError, OSError, ValueError) as exc:
        try:
            UI("never").result("Unable to continue", str(exc),
                               "Resolve the reported condition and review a fresh run; completed evidence remains in its log.",
                               verdict="HOLD", role="danger")
        except (CheckError, OSError, ValueError):
            pass
        return 2
    finally:
        for sig, handler in previous.items():
            signal.signal(sig, handler)
        CONTROL_MAILBOX = previous_mailbox
        CONTROL_ACTIVE = previous_active


if __name__ == "__main__":
    sys.exit(main())
