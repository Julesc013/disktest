"""Typed device, configuration, command and policy records."""
import copy
import dataclasses
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from . import constants
from . import dispatch
from . import events
from . import version
from . import security as security_module
from . import usage as usage_module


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
    ata_model_binding: Dict[str, str] = field(default_factory=dict)
    telemetry_limitations: List[str] = field(default_factory=list)
    selftest_estimates: Dict[str, int] = field(default_factory=dict)
    selftest_active: Optional[bool] = None
    recovered_diagnostics: List[str] = field(default_factory=list)
    protection: Dict[str, Any] = field(default_factory=dict)
    block_geometry: Dict[str, Any] = field(default_factory=dict)
    native_capacity: Dict[str, Any] = field(default_factory=dict)
    admission_findings: List[AdmissionFinding] = field(default_factory=list)
    storage_signatures: List[Dict[str, str]] = field(default_factory=list)
    usage_evidence: List[usage_module.UsageEvidence] = field(default_factory=list)
    usage_checked: bool = False
    signature_probe_complete: bool = False
    security: Dict[str, Any] = field(default_factory=dict)
    diagnostic_gap: Dict[str, Any] = field(default_factory=dict)
    diagnostic_health: List[Dict[str, Any]] = field(default_factory=list)
    scsi_log_pages: List[int] = field(default_factory=list)

    def identity(self):
        return (self.serial, self.model, self.wwn, self.size, self.logical,
                self.physical, self.major_minor, self.diskseq, self.controller, self.nsid,
                self.protection.get("type"), self.protection.get("bytes_per_logical_block"),
                tuple(sorted(self.protection.get("kernel", {}).items())),
                security_module.security_fingerprint(self.security))

    def unique_id(self):
        return self.wwn or (self.serial + "|" + self.model if self.serial and self.model else "")

    def lock_key(self):
        if self.protocol == "nvme":
            return "nvme-physical:" + self.serial + "|" + self.model
        return "physical:" + self.unique_id()


# These disjoint owners declare fields, not independently constructible
# instances. Dataclass inheritance collects their field/default metadata into
# the concrete composed context. Do not generate unused constructors, reprs and
# comparisons four more times on every fresh interpreter startup.
@dataclass(init=False, repr=False, eq=False)
class ProcedureSelections:
    """Current operator selections, independent of observed tools and approval."""
    # Executor scope is derived automatically for every public invocation.
    profile: str = "auto"
    brand: str = ""
    platform: str = "generic-linux"
    self_test: str = "short"
    # Unlike descriptive origins, this affects the required evidence.
    self_test_origin: str = "default"
    discard: bool = False
    remove: str = "none"
    sample_bytes: int = constants.GIB
    scratch_bytes: int = constants.GIB
    timeout: float = 0.0
    selftest_timeout: float = 0.0
    poll_seconds: float = 30.0
    heartbeat: float = 15.0
    max_temperature: Optional[float] = 0.0
    recovery: str = "auto"
    step: bool = False
    step_overrides: Dict[str, str] = field(default_factory=dict)
    step_parameters: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    full_read_required: bool = False
    full_compare: bool = False
    surface_action: str = "auto"
    surface_area: str = "full"
    surface_cycles: int = 1
    surface_seconds: int = 0
    surface_minimum: str = "fast"
    preserve_data: bool = False
    retries: int = 2
    fault_rounds: int = 10
    fault_write_rounds: int = 3
    fault_incident_seconds: int = 900
    fault_regions: int = 32
    fault_total_seconds: int = 7200
    read_engine: str = "auto"
    read_engine_policy: str = "preferred"
    read_depth: int = 0
    watch_seconds: float = 15.0
    stall_seconds: float = 300.0
    cooldown_seconds: float = 900.0


@dataclass(init=False, repr=False, eq=False)
class TargetExpectations:
    """Requested target and independent identity constraints, never observations."""
    device: str = ""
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


@dataclass(init=False, repr=False, eq=False)
class ObservedCapabilityContext:
    """Observed utility availability/features and evaluated command backends.

    These values are not operator preferences or permission to perform a step.
    None and missing fields stay distinct from an observed unsupported tool.
    """
    tool_snapshot: Optional[Dict[str, bool]] = field(default=None, repr=False)
    command_backends: Dict[str, str] = field(default_factory=dict, repr=False)
    tool_features: Dict[str, Any] = field(default_factory=dict, repr=False)


@dataclass(init=False, repr=False, eq=False)
class ReviewedScopeContext:
    """Current work-order/site inputs, review and invocation authority bindings.

    Independent validators, not this container or a saved preference, establish
    whether any reviewed authority is valid for the current target and effects.
    """
    job_check: str = "unknown"
    order_ref: str = ""
    part_number: str = ""
    order_reviewed: str = "unknown"
    part_match: str = "unknown"
    target_system: str = ""
    system_match: str = "unknown"
    full_write_required: str = "unknown"
    policy_data: Dict[str, Any] = field(default_factory=dict, repr=False)
    policy_digest: str = ""
    allow_destructive: bool = False
    yes: bool = False
    audited: bool = False
    hotplug_confirmed: bool = False
    slot: str = ""
    accept_optional_smart_gap: bool = False
    approved_plan_digest: str = ""
    exceptions: List[Dict[str, Any]] = field(default_factory=list, repr=False)
    _exception_activation: Dict[str, Any] = field(default_factory=dict, repr=False)
    _classification_review: Dict[str, Any] = field(default_factory=dict, repr=False)
    _target_session_id: str = field(default="", repr=False)


@dataclass
class ProcedureContext(ProcedureSelections, TargetExpectations,
                       ObservedCapabilityContext, ReviewedScopeContext):
    """Explicit compatibility view of four disjoint procedure-context owners.

    Only this context reaches command previews and immutable operation
    snapshots; invocation presentation, origins and resources stay outside.
    """


@dataclass
class Config(ProcedureContext):
    """Mutable invocation selections; never copied wholesale for an operation."""
    command: str = "wizard"
    policy_file: str = ""
    plan_only: bool = False
    simulate: str = ""
    color: str = "auto"
    input_mode: str = "auto"
    interactive: bool = False
    inventory_mode: str = "auto"
    inventory_timeout: float = 5.0
    inventory_argv: Tuple[str, ...] = ()
    inventory_origin: str = "release default"
    audit_output: str = "normal"
    progress: str = "auto"
    log_path: Optional[str] = None
    operator_log_dir: str = ""
    internal_debug_dir: str = ""
    recovery_state_dir: str = ""
    qualification_report_dir: str = ""
    log_level: str = field(default_factory=lambda: events.default_log_level(version.VERSION))
    log_history: str = 'append'
    log_setup_done: bool = False
    log_origin: str = "release default"
    log_explicit: bool = False
    _order_ref_prompted: bool = field(default=False, repr=False)
    control_terminal: bool = False
    report_path: Optional[str] = None
    advanced: bool = False
    preferences_file: str = ""
    no_preferences: bool = False
    preferences_digest: str = ""
    _report_preflight: Optional[Dict[str, Any]] = field(default=None, repr=False)
    # Descriptive provenance for the current selection only. Copy on write;
    # never persisted as authority or copied to an operation snapshot.
    _prior_firmware_failure: str = field(default="", repr=False)
    _retry_parent: str = field(default="", repr=False)
    _approved_procedure: Any = field(default=None, init=False, repr=False, compare=False)
    _selection_origins: Dict[str, str] = field(default_factory=dict, repr=False)


# Both approval contracts must bind this same set of material parameters.
# A session exception additionally binds the requested scope and work-order
# write requirement. Presentation, log delivery and live resources are not
# material parameters; independent plan/exception evidence is still bound by
# their respective owners.
MATERIAL_PARAMETER_FIELDS = (
    "sample_bytes", "scratch_bytes", "self_test", "self_test_origin", "timeout", "selftest_timeout",
    "poll_seconds", "max_temperature", "recovery", "retries", "read_engine", "read_engine_policy",
    "fault_rounds", "fault_write_rounds", "fault_incident_seconds", "fault_regions", "fault_total_seconds",
    "read_depth", "discard", "remove", "watch_seconds", "stall_seconds",
    "cooldown_seconds", "brand", "platform", "target_system", "part_number",
    "full_read_required", "full_compare", "preserve_data",
    "surface_action", "surface_area", "surface_cycles", "surface_seconds", "surface_minimum",
)
EXCEPTION_CONTEXT_FIELDS = ("profile", "full_write_required")


def material_parameters(config, exception=False):
    names = MATERIAL_PARAMETER_FIELDS + (EXCEPTION_CONTEXT_FIELDS if exception else ())
    return {name: getattr(config, name) for name in names}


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
class EffectiveOperationSettings(ProcedureContext):
    """Detached immutable procedure view for one evaluated operation.

    Only explicit procedure/snapshot fields are copied. Invocation-only settings,
    live resources and dynamic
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
    dispatch_receipt: Optional[dispatch.DispatchReceipt] = None
    _diagnostic_id: str = field(default="", repr=False, compare=False)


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
    # A derived code-owned cap, never a saved preference or an override grant.
    # Empty means no additional cap; every other admission gate still applies.
    allowed_operations: Tuple[str, ...] = ()
    # Only code-owned destination acceptance, never health/evidence limitations.
    intended_system_gaps: Tuple[str, ...] = ()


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
    after: Tuple[str, ...] = ()
