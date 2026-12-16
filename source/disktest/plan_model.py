"""Derived policy, required steps, command previews and approval digest."""
import dataclasses
import hashlib
import json
import os

from . import admission
from . import command_builders, surface_work
from . import constants
from . import disk_health
from . import incidents
from . import models
from . import operation_catalog
from . import policy_rules
from . import runtime_errors
from . import text_formatting
from . import settings as settings_module
from . import usage as usage_module
from . import value_parsing
from . import version as version_module


def required_tools(device, config, profile, steps=None):
    if profile == "inventory":
        return set()
    # The independent ioctl and /proc consumer backends are internal fallbacks.
    # Signature discovery is needed for mutations, not for an ordinary read.
    needed = {"lsblk", "smartctl"}
    if steps is None:
        policy = derive_policy(device, config)
        effective = config if policy.profile == profile else dataclasses.replace(config, profile=profile)
        policy = policy if effective is config else derive_policy(device, effective)
        steps = build_plan(device, effective, policy)
    for step in steps:
        needed.update(operation_tools(device, config, step.key))
    return needed


def constrain_to_available_tools(policy, device, config):
    """Missing tools remove dependent effects; original obligations survive."""
    if policy.profile == "inventory" or config.tool_snapshot is None:
        return
    safety_tools = {"lsblk", "smartctl"}
    missing = sorted(name for name in safety_tools
                     if not config.tool_snapshot.get(name, False))
    if missing:
        for key in operation_catalog.ACTIVE_OPERATIONS:
            policy.blocked[key] = "Required current identity/health tools unavailable: " + ", ".join(missing)
    if not config.tool_snapshot.get("wipefs", False):
        for key in operation_catalog.MUTATING_OPERATIONS:
            policy.blocked[key] = "Current signatures cannot be audited without wipefs; preserve existing layout and continue available reads"


def operation_gate_reasons(device, config, key):
    """Current selected operation must remain permitted at its effect boundary."""
    policy = derive_policy(device, config)
    if key in ("", "baseline", "post"):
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


def hardware_policy(device, config, preservation_read=False):
    """Establish legal procedure family, then scope observed restrictions.

    Requirements are captured before a capability/evidence limitation reduces
    the executable plan. The family is presentation, not permission to run an
    operation: operation_states and the boundary gate are the authority.
    """
    reasons, notes, blocked, gaps = [], [], {}, []
    intended_system_gaps = []
    limitations = list(device.telemetry_limitations)
    flags = policy_rules.effective_brand_flags(device, config)
    reviewed = policy_rules.reviewed_generic_part(device, config)
    if reviewed is not None:
        notes.append("Reviewed generic part equivalence %s (%s); measured identity is unchanged. All ordinary work-order, target, site and effect gates still apply." %
                     (reviewed["id"], reviewed["reference"]))
    specialist_preservation = preservation_read or bool(flags & {"emc", "sun", "3par"})
    preservation_read = specialist_preservation or config.preserve_data
    allowed = operation_catalog.PRESERVATION_OPERATIONS if preservation_read else ()
    geometry_issue = disk_health.block_geometry_reason(device)
    if geometry_issue:
        reasons.append(geometry_issue)
    if device.peripheral != "disk":
        reasons.append("Endpoint is %s, not an established ordinary disk data endpoint" % device.peripheral)
    profile = device.media if config.profile == "auto" and device.media in ("hdd", "ssd") else config.profile
    if profile not in constants.PROFILES:
        if device.media in ("unknown", ""):
            profile = "read"
            notes.append("Media technology is not established: use full read and diagnostics; no payload or metadata writes are inferred")
        else:
            profile = "inventory"
            reasons.append("Unexpected media classification %r needs investigation; it cannot select a procedure" % device.media)
    if device.readonly and profile in ("metadata", "hdd", "ssd"):
        profile = "read"
        notes.append("Device is reported read-only: retain full read and diagnostics; do not disable protection")
    original_generic = set()
    if preservation_read:
        if config.preserve_data and not specialist_preservation:
            # A voluntarily narrowed run does not certify the omitted ordinary
            # procedure. Keep its requirements independently visible.
            original_generic = _default_operation_keys(device, config, models.Policy(profile))
        if profile != "inventory":
            profile = "read"
        if specialist_preservation:
            notes.append("Specialist preservation: diagnostics and a qualified full logical read only; no host writes, firmware-test starts, discard or detach. Current format and protection configuration are retained.")
            gap = "Specialist intended-system acceptance remains required; local read coverage does not establish that acceptance"
            gaps.append(gap)
            intended_system_gaps.append(gap)
        else:
            notes.append("Preserve data selected: diagnostics and qualified full logical read only; no host writes, firmware-test starts, discard or detach. Unperformed ordinary requirements remain missing.")
    if not device.unique_id():
        reasons.append("Unique physical identity is unavailable")
    if device.zoned not in ("none", ""):
        reasons.append("Zoned/unknown zone model is not qualified by this conventional-block workflow")
    if device.selftest_active is True:
        notes.append("Existing firmware self-test: wait for completion before host work; no abort or overlap")
    if profile == "hdd" and device.media != "hdd":
        raise runtime_errors.CheckError("Internal HDD procedure contradicts measured media; no workload authorized")
    if profile == "ssd" and device.media != "ssd":
        raise runtime_errors.CheckError("Internal SSD procedure contradicts measured media; no workload authorized")
    original = tuple(sorted(set(_default_operation_keys(device, config, models.Policy(profile, allowed_operations=allowed))) | original_generic))
    if "hpe" in flags and not flags & {"emc", "sun", "3par"} and profile == "hdd":
        notes.append("Ordinary HP/HPE HDDs use full read by default; selected or required full zeroing remains available through the ordinary effect and approval checks.")
    for finding in admission.admission_findings(device):
        if (finding.code == "H-TEMPERATURE-CRITICAL" and config.max_temperature == 0
                and disk_health.thermal_only_health(device.health)):
            notes.append(finding.message + "; temperature safeguards are off, so this does not interrupt workload; final health evidence remains required")
            continue
        if admission.validate_exception(device, config, finding):
            if finding.code == operation_catalog.DIAGNOSTIC_EXCEPTION:
                notes.append("Authorized diagnostic exception: approved host tests may proceed; missing health evidence still prevents a full PASS")
                gaps.append(finding.message)
                for key in ("short", "long", "discard", "remove"):
                    blocked[key] = "Required health evidence remains incomplete; this operation is outside the diagnostic exception"
            else:
                notes.append("Authorized exception %s: existing non-encrypted layout may be destroyed; acceptance requirements remain unchanged" % finding.code)
            continue
        if finding.hard and set(operation_catalog.ACTIVE_OPERATIONS) <= set(finding.operations):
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
    if allowed:
        for spec in operation_catalog.OPERATIONS:
            if spec.key not in allowed:
                reason = ("Specialist preservation" if specialist_preservation else "Selected data preservation") + " permits diagnostics and full read only; this operation is not performed"
                blocked[spec.key] = (blocked[spec.key] + "; " if spec.key in blocked else "") + reason
    if reasons:
        # Missing/malformed geometry is a local evidence hold. A specialist
        # format needs an established native length or the explicit large-block
        # backend limitation, not an unrelated capacity/identity contradiction.
        native_length = value_parsing.exact_int(device.logical)
        format_transfer = bool(native_length and
            (not disk_health.conventional_block_length(native_length) or
             geometry_issue.startswith(("This logical block exceeds the host page size ", "This logical block exceeds the bounded "))))
        return models.Policy("inventory", list(dict.fromkeys(reasons)), limitations, original,
                      notes=list(dict.fromkeys(notes)), blocked=blocked, acceptance_gaps=list(dict.fromkeys(gaps)),
                      transfer_required=specialist_preservation or format_transfer or any(
                          finding.code == "H-SECURITY-LOCKED" for finding in admission.admission_findings(device)),
                      allowed_operations=allowed,
                      intended_system_gaps=tuple(intended_system_gaps))
    return models.Policy(profile, [], limitations, original, notes=list(dict.fromkeys(notes)),
                  blocked=blocked, acceptance_gaps=list(dict.fromkeys(gaps)),
                  transfer_required=specialist_preservation, allowed_operations=allowed,
                  intended_system_gaps=tuple(intended_system_gaps))


def derive_policy(device, config):
    route = policy_rules.routing_decision(device, config)
    local_config = dataclasses.replace(config, profile="inventory", discard=False, remove="none") if route["local_block_reasons"] else config
    policy = hardware_policy(device, local_config, preservation_read=route["preservation_read"])
    policy.transfer_required = policy.transfer_required or route["transfer_required"]
    policy.reasons += route["local_block_reasons"]
    if route["local_block_reasons"]:
        policy.profile = "inventory"
    # Intended-system qualification is distinct from safe local test permission.
    # An explicit site route still prevents local active work. Only separately
    # sourced destination obligations can be deferred after complete local work.
    policy.intended_system_gaps += route["intended_system_gaps"]
    policy.acceptance_gaps += list(route["intended_system_gaps"])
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
    policy.intended_system_gaps = tuple(dict.fromkeys(policy.intended_system_gaps))
    return policy


def step_command_rows(device, config, key, policy=None, steps=None):
    """Ordered preview rows; conditional/repeated/internal work stays explicit."""
    policy = policy or derive_policy(device, config)
    config = settings_module.step_config(config, key)
    rows = []
    def add(argv, description, condition="", optional=False):
        rows.append(command_builders.CommandRow(argv, description, condition, optional))
    def barriers(target):
        for argv in command_builders.flush_commands(device, target, device.path):
            add(argv, "Flush this range and the device write cache")
    def diagnostics():
        for argv in command_builders.diagnostic_commands(device):
            add(argv, "Collect native diagnostic evidence", "If the applicable utility is installed", True)
        if device.protocol == "nvme" and device.selftest_supported is False:
            add(None, "Do not request the NVMe self-test log: controller capability reports it unsupported")
    def samples(target, offset, length, mode):
        for argv, count in command_builders.fio_commands(device, target, offset, length, mode, config):
            add(argv, ("Write then compare" if mode == "sample" else "Read and compare against zero")
                + " exactly %s bytes" % count)
            if mode == "sample":
                barriers(target)
    target, part = device.path, command_builders.PLAN_SCRATCH_TARGET
    if key == "preflight":
        if policy.profile == "inventory":
            add(None, "Inventory only: collect available read-only evidence; no qualification lock, data pin or workload is acquired")
            return rows
        add(None, "Require confirmed work-order/intended-system checks, then verify tools, destructive authorization and audited target identity")
        if "fio" in required_tools(device, config, policy.profile, steps):
            add(["fio", "--version"], "Verify this executable is Flexible I/O Tester")
        if policy.profile != "inventory":
            add(None, "Acquire the physical-device lock, then perform the fresh safety gate")
            add(command_builders.smart_command(device), "Establish current health and autonomous-test state after the safety gate")
            add(None, "Pin the verified data node before workload commands")
    elif key == "baseline":
        diagnostics()
    elif key in ("short", "long"):
        add(command_builders.smart_command(device), "Read the current self-test state before deciding whether a start is permitted")
        if disk_health.selftest_skip_reason(device, config):
            add(None, "Skip %s self-test: %s; retain that limitation in the conclusion" % (key, disk_health.selftest_skip_reason(device, config)))
        else:
            add(command_builders.selftest_command(device, key), "Start %s autonomous self-test" % key,
                "Only after idle state is established; no replacement of an active test")
            add(command_builders.smart_command(device), "Poll and require a fresh matching successful result",
                "Repeated every %ss, up to %ss; identity/ownership and health rechecked each poll" %
                (config.poll_seconds, disk_health.selftest_wait_seconds(device, config, key)))
    elif key == "prepare":
        for child in device.children:
            add(command_builders.wipe_command(child.path), "Clear existing child signatures after the child is revalidated")
            barriers(child.path)
        add(None, "Close inherited child descriptors before replacing the parent partition table; revalidate observed children")
        start, size = command_builders.scratch_layout(device, config.scratch_bytes)
        for argv in command_builders.partition_commands(target, start, size):
            add(argv, "Create the approved GPT/scratch geometry; safety gate before each partition operation")
        add(command_builders.partition_refresh_command(target, config), "Notify the kernel of the reviewed partition change")
        view = command_builders.scratch_view_command(device.path)
        add(view, "Observe the exact parent and planned scratch child")
        add(view, "Confirm the same child after revalidating target identity, use and health")
        add(None, "Accept exactly one scratch child at byte offset %s with length %s; bind it as %s" %
            (start, size, part))
    elif key == "front":
        _start, size = command_builders.scratch_layout(device, config.scratch_bytes)
        length = min(config.sample_bytes, size) // device.logical * device.logical
        samples(part, 0, length, "sample")
    elif key == "filesystem":
        _start, size = command_builders.scratch_layout(device, config.scratch_bytes)
        add(command_builders.mkfs_command(part, config), "Create temporary ext4 metadata without discard")
        barriers(part)
        add(command_builders.fsck_command(part), "Check the unmounted filesystem without repairs")
    elif key == "teardown":
        barriers(part)
        add(command_builders.wipe_command(part), "Clear temporary child signatures before the parent table")
        barriers(part)
        add(None, "Close child descriptors, then revalidate before clearing the parent signatures")
        add(command_builders.wipe_command(target), "Clear parent partition-table signatures")
        barriers(target)
        add(None, "Observe the current bound parent before considering a notification")
        add(command_builders.partition_refresh_command(target, config),
            "Notify the parent; no global settle", "Only if the exact reviewed child remains after fresh observations")
        view = command_builders.cleanup_view_command(device.path)
        add(view, "Require a current empty, identity/geometry-matched parent view")
        add(command_builders.wipe_command(target, True), "Require an explicit empty list of recognized parent signatures")
        add(view, "Recheck the parent after signature inspection before accepting cleanup")
    elif key in ("zero", "compare", "read"):
        checkpoints = surface_work.ranges(device.size, device.logical, config.surface_area, 1, config.sample_bytes)
        shown = checkpoints if len(checkpoints) <= 2 else (checkpoints[0], checkpoints[-1])
        if config.surface_area == "distributed" and key == "read":
            add(None, "Distributed read only. Aim for 45 minutes using verified sample throughput. At most 64 windows of 16 GiB each and one quarter of capacity on ordinary drives. Sample commands below illustrate the fallback when no rate is available.")
        if config.surface_area != "full":
            add(None, "%s logical windows in cycle 1. First and last shown. Distributed interior offsets rotate." % len(checkpoints))
        elif len(checkpoints) > 2:
            add(None, "%s sequential checkpoints of %s bytes (last may be shorter); first and last exact commands below. Each interior offset advances by the checkpoint length; actual commands are printed." %
                (len(checkpoints), checkpoints[0][1]))
        for offset, length in shown:
            if key == "zero":
                add(command_builders.zero_range_command(device, target, offset, length),
                    "Direct-write exactly %s exposed bytes as zeroes, then fdatasync; no overflow writes" % length)
                barriers(target)
            elif key == "compare":
                samples(target, offset, length, "compare")
            else:
                for argv, count in command_builders.read_commands(device, config, target, length, offset):
                    add(argv, "Read exactly %s exposed bytes" % count)
        if len(checkpoints) > 1:
            add(None, "Each completed checkpoint has independent exact coverage; zero checkpoints require device barriers. Bounded recovery can repeat only an approved aligned range with overlap.")
    elif key == "tail":
        length = min(config.sample_bytes, device.size) // device.logical * device.logical
        samples(target, device.size - length, length, "sample")
    elif key == "discard":
        add(command_builders.discard_command(target, device), "Deallocate the explicit approved byte range after testing; no zeroout or native bypass")
        barriers(target)
    elif key == "post":
        if steps and any(row.key == "remove" for row in steps):
            barriers(target)
        add(command_builders.smart_command(device), "Compare final health/error evidence with the baseline")
        diagnostics()
        add(command_builders.kernel_interval_command(command_builders.PLAN_KERNEL_SINCE, config.command_backends.get("kernel", "journalctl")), "Inspect kernel messages from this run",
            "Live runs only, when the selected kernel-log utility is available; unavailable evidence stays a limitation", True)
    elif key == "remove":
        if steps is None:
            barriers(target)
        if device.media == "hdd":
            add(command_builders.stop_command(device), "Stop the mapped SCSI disk before approved removal")
        add(None, "Recheck disk sequence and close inherited data descriptors after completed flushes")
        add(None, "Internal operation: write exactly '1\\n' to %s, then wait for the established instance to disappear" %
            command_builders.detach_path(device), "Only with a clean result, mapped local SCSI path, recorded slot and explicit hotplug confirmation")
    else:
        raise runtime_errors.CheckError("No command preview for unknown stage: " + key)
    return rows


def local_remedy_envelope(device, config, policy, steps):
    """Review the bounded additional effect, not just the main read stage.

    The envelope describes eligibility, not permission to pick a byte range.
    Execution must independently reproduce an exact current medium request.
    """
    keys = {step.key for step in steps}
    active = settings_module.step_config(config, "read")
    required = {"prepare", "front", "filesystem", "teardown", "tail", "read"}
    physical = device.physical
    if (policy.profile not in ("hdd", "ssd") or policy.allowed_operations or policy.reasons
            or policy.transfer_required or policy.acceptance_gaps or config.preserve_data
            or config.fault_rounds < incidents.MIN_CORRECTION_ROUNDS
            or active.recovery != "auto" or any(limit <= 0 for limit in (
                config.fault_write_rounds, config.fault_regions,
                config.fault_incident_seconds, config.fault_total_seconds))
            or not required <= keys or "zero" in keys or "compare" in keys
            or device.readonly or device.protocol not in ("ata", "scsi")
            or disk_health.block_geometry_reason(device) or device.telemetry_limitations
            or type(physical) is not int or not 512 <= physical <= 65536 or physical % device.logical
            or device.size < physical
            or not config.tool_snapshot or device.block_geometry.get("ioctl_verified") is not True or
            device.block_geometry.get("physical") != physical or device.block_geometry.get("alignment_offset") != 0):
        return None
    tools = {"dd", "fio", "blockdev", "journalctl",
             "sg_sync" if device.sg or device.protocol == "scsi" else "hdparm"}
    if not all(config.tool_snapshot.get(tool) for tool in tools):
        return None
    if config.command_backends.get("kernel", "journalctl") != "journalctl":
        return None
    return {"stage": "read", "effect": "one exact physical-sized exposed logical block, zero pattern",
            "scope": "whole reviewed expendable parent, after verified scratch cleanup",
            "physical_bytes": physical, "capacity": device.size, "logical_bytes": device.logical,
            "pattern": "zero", "write_attempts_per_incident": 1,
            "round_budget": config.fault_rounds, "write_budget": config.fault_write_rounds,
            "incident_seconds": config.fault_incident_seconds, "regions": config.fault_regions,
            "total_seconds": config.fault_total_seconds, "stable_exact_reads": 3,
            "required_tools": sorted(tools), "required_evidence": "current owned medium request + repeated same-block read failure + fresh health, custody and persistent job-state"}


def local_remedy_disclosure(envelope):
    """Use the material review envelope for human disclosure, not execution permission."""
    physical, capacity, regions = (envelope[key] for key in ("physical_bytes", "capacity", "regions"))
    eligible = capacity - capacity % physical
    domain = "Reviewed " + text_formatting.exact_parent_range(0, capacity) + "."
    if eligible != capacity:
        domain += " Eligible aligned full-block subset: %s; final %d bytes excluded." % (
            text_formatting.exact_parent_range(0, eligible), capacity - eligible)
    else:
        domain += " Only complete aligned blocks inside this domain are eligible."
    domain += " The exact block is unknown until diagnosis."
    # Each region is charged by the shared run budget; the correction path
    # allows one attempt per incident, less than the generic write-round cap.
    # This is a conservative ceiling over attempts, not completed/unique bytes.
    ceiling = "At most %d investigated regions and %d bytes of attempted local writes per run; one %d-byte aligned logical block attempt per incident, not a full-drive zeroing procedure." % (
        regions, regions * physical, physical)
    return domain, ceiling


def command_plan(device, config, policy, steps=None):
    # Command rows share one detached base during this single synchronous projection.
    config = settings_module.step_config(config, None)
    steps = steps if steps is not None else build_plan(device, config, policy)
    stages = [command_builders.PlanStage("preflight", "Final safety and tool checks", False,
                        step_command_rows(device, config, "preflight", policy, steps))]
    envelope = local_remedy_envelope(device, config, policy, steps)
    for step in steps:
        rows = step_command_rows(device, config, step.key, policy, steps)
        if step.key == "read" and envelope:
            domain, ceiling = local_remedy_disclosure(envelope)
            rows.append(command_builders.CommandRow(None, "Conditional local zero write, both persistence barriers, read-only zero-pattern comparison and three distinct exact reads. " + domain + " " + ceiling, "Only after current attributed medium read error, same-block reproduction, unchanged health, verified cleanup, fresh reviewed authority and required durable history"))
        if step.condition == "settled-shortening":
            for row in rows:
                row.condition = "Only after deliberate shortening or sampling, including a clean finish before any zero write. All earlier writes must be settled and persisted."
        if step.condition == "host-coverage-incomplete":
            for row in rows:
                row.condition = "Only if no complete host read, persisted full write or comparison was recorded and the operator did not Skip the surface step" + (
                    "; " + row.condition if row.condition else "")
        stages.append(command_builders.PlanStage(step.key, step.title, step.mutation, rows))
    return stages


def requested_self_tests(config):
    """Requested results survive capability loss and independent step omission."""
    if config.self_test == "both":
        return {"short", "long"}
    if config.self_test == "long":
        return {"long"}
    if config.self_test == "short" and config.self_test_origin != "default":
        return {"short"}
    return set()


def _default_operation_keys(device, config, policy):
    """Procedure evidence before preferences, unavailable tools or skipped steps."""
    if policy.profile == "inventory":
        return {"baseline", "post"}
    if policy.allowed_operations:
        # The preservation cap supplies the applicable defaults. Explicit
        # obligations remain visible even when the cap prohibits their execution.
        keys = set(policy.allowed_operations) | requested_self_tests(config)
        if config.full_compare or config.full_write_required == "yes":
            keys.update(("zero", "compare"))
        for rule in config.policy_data.get("rules", []):
            if policy_rules.rule_matches(rule, device, config):
                effect = rule["effect"]
                if effect.get("require_full_write"):
                    keys.update(("zero", "compare"))
                keys.update(effect.get("require_self_tests", ()))
        if config.discard:
            keys.add("discard")
        if config.remove != "none":
            keys.add("remove")
        return keys
    keys = {"baseline", "post"} | requested_self_tests(config)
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
        if policy_rules.rule_matches(rule, device, config))
    zero_default = policy.profile == "hdd" and (
        "hpe" not in disk_health.brand_flags(device, config.brand) or require_write or config.step_overrides.get("zero") == "on")
    if policy.profile == "hdd" and config.surface_action in ("write", "write-compare"):
        zero_default = True
    if config.surface_action in ("read", "skip", "smart-long") and not require_write:
        zero_default = False
    if zero_default:
        keys.add("zero")
        if require_write or config.surface_action in ("compare", "write-compare"):
            keys.add("compare")
    else:
        keys.add("read")
        if policy.profile in ("hdd", "ssd"):
            keys.add("tail")
    if config.full_read_required and "compare" not in keys:
        keys.add("read")
    for rule in config.policy_data.get("rules", []):
        if policy_rules.rule_matches(rule, device, config):
            effect = rule["effect"]
            if effect.get("require_full_read") and "compare" not in keys:
                keys.add("read")
            keys.update(effect.get("require_self_tests", ()))
    if config.discard:
        keys.add("discard")
    if config.remove != "none":
        keys.add("remove")
    return keys


def fast_allowed(device, config, policy):
    """Only the default host traversal on a generic sampled procedure is flexible."""
    if (policy.profile not in ("hdd", "ssd") or policy.allowed_operations or policy.transfer_required
            or policy.reasons or policy.acceptance_gaps or config.surface_minimum != "fast"
            or config.full_read_required or config.full_compare or config.full_write_required == "yes"
            or config.preserve_data or config.discard or any(config.step_overrides.get(k, "auto") != "auto"
                                                            for k in surface_work.STAGES)):
        return False
    return not any((rule["effect"].get("require_full_read") or rule["effect"].get("require_full_write"))
                   and policy_rules.rule_matches(rule, device, config) for rule in config.policy_data.get("rules", []))


def surface_request(device, config, policy, plan):
    """The immutable request and the controlling minimum share one derivation."""
    keys = {row.key for row in plan}
    eligible = (fast_allowed(device, config, policy) and "compare" not in keys
                and {"prepare", "front", "teardown", "filesystem", "tail"} <= keys)
    return dict({key: getattr(config, key) for key in surface_work.FIELDS},
                effective_minimum="fast" if eligible else "full")


def plan_requirements(device, config, policy=None):
    """Required operation keys do not disappear when a test is disabled."""
    policy = policy or derive_policy(device, config)
    keys = set(policy.required_keys or _default_operation_keys(device, config, policy))
    keys.update(requested_self_tests(config))
    if policy.allowed_operations:
        if config.full_compare:
            keys.update(("zero", "compare"))
        for rule in config.policy_data.get("rules", []):
            if policy_rules.rule_matches(rule, device, config):
                keys.update(rule["effect"].get("require_self_tests", ()))
        if config.discard:
            keys.add("discard")
        if config.remove != "none":
            keys.add("remove")
    if (policy.profile != "inventory" and device.selftest_supported is not False
            and (not policy.allowed_operations or "short" in policy.allowed_operations)):
        keys.add("short")
    keys.update(key for key, state in config.step_overrides.items() if state == "on")
    return frozenset(keys)


def operation_tools(device, config, key):
    barrier = "nvme" if device.protocol == "nvme" else "sg_sync" if device.sg or device.protocol == "scsi" else "hdparm"
    spec = operation_catalog.OPERATION_BY_KEY.get(key)
    if spec is None:
        raise runtime_errors.CheckError("No registered tool contract for operation " + str(key))
    backends = {"selftest-tool": "nvme" if device.protocol == "nvme" else "smartctl",
                "barrier-tool": barrier, "refresh-tool": config.command_backends.get("refresh", "partprobe"),
                "filesystem-tool": config.command_backends.get("mkfs", "mkfs.ext4"),
                "read-tool": (command_builders.read_choice(device, settings_module.step_config(config, "read")).tool
                              if key == "read" else config.command_backends.get("read", "dd"))}
    return {backends.get(role, role) for role in spec.tool_roles}


def operation_states(device, config, policy=None):
    """Evaluate the same registry for selection, editing, preview and execution."""
    policy = policy or derive_policy(device, config)
    return _operation_states(device, config, policy, plan_requirements(device, config, policy))


def _operation_states(device, config, policy, required):
    """Build rows from the requirement set owned by this compilation."""
    if policy.profile == "inventory":
        return [models.Step("baseline", "Collect supported identity, capacity and diagnostics", required=True),
                models.Step("post", "Report restrictions and observed health; no qualification", required=True,
                            after=("baseline",))]
    defaults = _default_operation_keys(device, config, policy)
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
    if config.surface_action in surface_work.NO_HOST:
        selected.difference_update(surface_work.STAGES)
        if config.surface_action == "smart-long":
            selected.add("long")
    # A partial zero write has no complete pattern obligation here. Review
    # the sample now, but dispatch only after a deliberate settled shortening.
    conditional_tail = ("zero" in selected and not selected.intersection(("read", "compare", "tail"))
                        and config.step_overrides.get("tail", "auto") == "auto"
                        and fast_allowed(device, config, policy))
    if conditional_tail:
        selected.add("tail")
    # The fallback is part of the reviewed scope, not an unapproved operation
    # invented after a command fails. Explicit requests remain unconditional.
    conditional_long = (config.surface_action not in surface_work.NO_HOST and config.self_test == "short" and "long" not in required
        and config.step_overrides.get("long", "auto") == "auto"
        and device.selftest_supported is True
        and (not policy.allowed_operations or "long" in policy.allowed_operations))
    if conditional_long:
        selected.add("long")
    selected.update(("baseline", "post"))
    if "prepare" in selected:
        selected.add("teardown")
    rows = []
    for spec in operation_catalog.OPERATIONS:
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
        if spec.key in ("short", "long") and disk_health.selftest_skip_reason(device, config):
            state, reason = "UNSUPPORTED", disk_health.selftest_skip_reason(device, config)
        if spec.key in policy.blocked:
            state, reason = "BLOCKED", policy.blocked[spec.key]
        if state == "ON" and spec.key == "discard" and device.block_geometry.get("discard_max_bytes") == 0:
            state, reason = "UNSUPPORTED", "Linux reports no discard support on this path; no native bypass"
        if state == "ON" and spec.key == "read":
            choice = command_builders.read_choice(device, settings_module.step_config(config, "read"))
            if choice.unavailable:
                state, reason = "UNSUPPORTED", choice.unavailable
        if state == "ON" and spec.key in ("prepare", "filesystem"):
            try:
                command_builders.scratch_layout(device, settings_module.step_config(config, spec.key).scratch_bytes)
                if (device.logical & (device.logical - 1) or
                        device.logical > min(65536, os.sysconf("SC_PAGE_SIZE"))):
                    raise runtime_errors.CheckError("ext4 backend has no validated block-size path for this logical geometry; independent surface tests remain eligible")
            except runtime_errors.CheckError as exc:
                state, reason = "UNSUPPORTED", str(exc)
        if state == "ON" and config.tool_snapshot is not None:
            missing = sorted(tool for tool in operation_tools(device, config, spec.key) if not config.tool_snapshot.get(tool, False))
            if missing:
                state, reason = "UNSUPPORTED", "missing tools: " + ", ".join(missing)
        if policy.allowed_operations and spec.key not in policy.allowed_operations:
            state = "BLOCKED"
            reason = policy.blocked.get(spec.key, "Operation is outside the derived preservation scope")
        rows.append(models.Step(spec.key, spec.title, spec.effect in ("metadata", "payload", "deallocate", "detach"),
                         spec.key in required, spec.effect, spec.dependencies, state, reason, spec.handler or spec.key))
        if spec.key in surface_work.STAGES and state == "ON" and (
                config.surface_area != "full" or config.surface_cycles != 1 or config.surface_seconds):
            rows[-1].title = "%s • %s • %s" % ({"read": "Logical read", "zero": "Zero write with persistence",
                "compare": "Compare against zero"}[spec.key], config.surface_area, surface_work.budget(config))
        if spec.key == "zero" and "compare" in selected and state == "ON":
            rows[-1].title = "One full zero write with persistence"
        if spec.key == "tail" and conditional_tail and state == "ON":
            rows[-1].condition = "settled-shortening"
            rows[-1].title = "If zeroing finishes early, even before launch • write and verify a tail sample"
            rows[-1].reason = "No extra tail write after a complete zero pass"
        if spec.key == "long" and config.surface_action == "smart-long":
            rows[-1].title = "SMART Long • extended firmware self-test"
        if spec.key == "long" and conditional_long and state == "ON":
            rows[-1].condition = "host-coverage-incomplete"
            rows[-1].title = "Extended self-test if no full host pass completes"
            rows[-1].reason = "reviewed fallback; omitted after complete host work or deliberate surface Skip"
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
    for row in rows:
        if row.state == "ON":
            row.after = tuple(key for key in operation_catalog.SETTLE_AFTER[row.key] if by_key[key].state == "ON")
    return rows


def build_plan(device, config, policy=None):
    return [row for row in operation_states(device, config, policy) if row.state == "ON"]


@dataclasses.dataclass(frozen=True)
class ApprovedProcedure:
    """Detached decision rows. Every consumer gets its own mutable display copy."""

    digest: str
    rows: tuple
    requirements: frozenset
    surface_checkpoints: tuple

    def operations(self):
        return [models.Step(*row) for row in self.rows]

    def selected(self):
        return [row for row in self.operations() if row.state == "ON"]


def approved_procedure(config):
    procedure = getattr(config, "_approved_procedure", None)
    if procedure is not None and procedure.digest == config.approved_plan_digest:
        return procedure
    return None


def reviewed_rows(device, config, policy):
    procedure = approved_procedure(config)
    return procedure.operations() if procedure else operation_states(device, config, policy)


def classification_binding(device):
    """Physical classification inputs absent from the serial/geometry identity."""
    return (device.vendor, device.transport, device.rpm, device.media, device.protocol, device.firmware,
            device.kernel_identity.get("vendor", ""), device.kernel_identity.get("model", ""))


def plan_fingerprint(device, config, policy=None, steps=None):
    """Approval binds facts, policy, effects, parameters, backends and exact argv."""
    policy = policy or derive_policy(device, config)
    required = plan_requirements(device, config, policy)
    if steps is None:
        steps = [row for row in _operation_states(device, config, policy, required) if row.state == "ON"]
    return _plan_material_digest(device, config, policy, steps, required, _surface_checkpoints(device, steps))


def _surface_checkpoints(device, steps):
    if any(step.key in ("read", "zero", "compare") for step in steps):
        return tuple(command_builders.checkpoint_ranges(device.size, device.logical))
    return ()


def _plan_material_digest(device, config, policy, steps, required, checkpoints):
    """Bind one compilation; external validation always rebuilds current material."""
    material = {
        "classification": classification_binding(device),
        "version": version_module.VERSION, "identity": device.identity(), "scope": device.lock_key(),
        "geometry": device.block_geometry, "native_capacity": device.native_capacity,
        "ata_model_binding": device.ata_model_binding,
        "reviewed_layout": usage_module.layout_binding(device) if any(step.mutation for step in steps) else None,
        "diagnostic_gap": device.diagnostic_gap,
        "policy": config.policy_digest, "profile": policy.profile,
        "classification_review": config._classification_review,
        "exceptions": config.exceptions, "blocked": policy.blocked,
        "allowed_operations": policy.allowed_operations, "transfer_required": policy.transfer_required,
        "acceptance_gaps": policy.acceptance_gaps, "intended_system_gaps": policy.intended_system_gaps,
        "requirements": sorted(required),
        "steps": [dataclasses.asdict(step) for step in steps],
        "local_remedy_envelope": local_remedy_envelope(device, config, policy, steps),
        "parameters": models.material_parameters(config),
        "read_restrictions": incidents.read_restrictions(config),
        "overrides": config.step_overrides, "step_parameters": config.step_parameters,
        "backends": config.command_backends, "tool_features": config.tool_features,
        "commands": [[row.argv for row in stage.rows] for stage in command_plan(device, config, policy, steps)],
        "surface_checkpoints": checkpoints,
    }
    return hashlib.sha256(json.dumps(material, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")).hexdigest()


def validate_surface_selection(config, selected):
    """Check the same action and effect contract for preview and approval."""
    keys = {row.key for row in selected}
    necessary = {"read": {"read"}, "write": {"zero"}, "compare": {"zero", "compare"},
                 "write-compare": {"zero", "compare"}}
    if not necessary.get(config.surface_action, set()) <= keys:
        raise runtime_errors.CheckError("Selected surface action %s is unavailable. Check drive restrictions and required steps. Comparison needs an approved zero write." % config.surface_action)
    if "compare" in keys and config.surface_area != "full":
        raise runtime_errors.CheckError("Zero comparison requires complete current persisted zero coverage. Choose full area.")
    if "zero" in keys and any(row.key == "tail" and not row.condition for row in selected):
        raise runtime_errors.CheckError("A tail write would replace the reviewed zero pattern. Set the tail step to Auto.")


def approve_plan(device, config, policy=None, steps=None):
    # Expiry applies to starting a new reviewed run. A long-running, already
    # authorized operation must still be able to finish its exact tail/flush.
    # This in-memory activation is PID/UID/target/plan-bound and cleared at exit;
    # it is never a persisted exception or permission to resume after a crash.
    config._exception_activation = {}
    if config.exceptions:
        candidates = {item.code: item for item in admission.exception_candidates(device, config)}
        for record in config.exceptions:
            code = record.get("code") if isinstance(record, dict) else None
            if code not in candidates or not admission.validate_exception(device, config, candidates[code]):
                raise runtime_errors.CheckError("Exception is expired, changed or no longer applicable; review and confirm it again before Start")
    policy = policy or derive_policy(device, config)
    required = plan_requirements(device, config, policy)
    rows = _operation_states(device, config, policy, required)
    selected = [row for row in rows if row.state == "ON"]
    validate_surface_selection(config, selected)
    if steps is not None and list(steps) != selected:
        raise runtime_errors.AuthorityConflict("The displayed procedure differs from current eligible operations")
    checkpoints = _surface_checkpoints(device, selected)
    config.approved_plan_digest = _plan_material_digest(device, config, policy, selected, required, checkpoints)
    config._approved_procedure = ApprovedProcedure(config.approved_plan_digest,
        tuple(dataclasses.astuple(row) for row in rows), required, checkpoints)
    if config.exceptions:
        config._exception_activation = {"pid": os.getpid(), "uid": os.getuid(),
            "binding": admission._exception_binding(device, config), "plan_digest": config.approved_plan_digest,
            "records_digest": hashlib.sha256(json.dumps(config.exceptions, sort_keys=True,
                separators=(",", ":"), ensure_ascii=True).encode("utf-8")).hexdigest(),
            "codes": [record["code"] for record in config.exceptions]}
    return config.approved_plan_digest


def validate_approved_plan(device, config, policy=None, steps=None):
    if config.approved_plan_digest and config.approved_plan_digest != plan_fingerprint(device, config, policy, steps):
        raise runtime_errors.AuthorityConflict("The approved procedure changed; stop and review a new plan before any further operation")
    return True


def plan_name(profile, device=None, steps=None, required_keys=None):
    if steps is not None:
        selected = {step.key for step in steps}
        if not selected.intersection(operation_catalog.ACTIVE_OPERATIONS):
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
