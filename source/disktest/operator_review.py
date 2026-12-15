"""Device and plan review, settings editing and target selection."""
import argparse
import copy
import dataclasses
import json
import re
from dataclasses import dataclass
from pathlib import Path

from . import admission
from . import command_builders
from . import command_output
from . import control_state
from . import disk_health
from . import destinations
from . import health_observation
from . import dispatch
from . import journal_setup
from . import linux_discovery
from . import models
from . import operation_catalog
from . import plan_model, surface_work
from . import policy_rules
from . import recovery_control
from . import reporting
from . import runtime_errors
from . import security as security_module
from . import settings as settings_module
from . import terminal_ui
from . import text_formatting
from . import transcript
from . import value_parsing


def announce_policy_snapshot(config, ui):
    if config.policy_file:
        ui.say("Validated policy snapshot %s; SHA256=%s; loaded once for this plan" %
               (config.policy_data["policy_id"], config.policy_digest))
        ui.record("Policy snapshot: " + json.dumps(config.policy_data, ensure_ascii=True, sort_keys=True) + "\n", "debug")


def print_routing(device, config, ui):
    route = policy_rules.routing_decision(device, config)
    catalog = policy_rules.platform_catalog(config)
    if config.platform != "generic-linux":
        ui.say("Required system: " + catalog[config.platform]["title"], role="strong")
    if config.policy_file:
        ui.say("Frozen policy=%s; schema=1; SHA256=%s; path=%s" % (config.policy_data["policy_id"], config.policy_digest, config.policy_file))
    for rule in route["matches"]:
        ui.say("Matched restrictive rule %s: %s; effect=%s; sources=%s" %
               (rule["id"], rule["reason"], "; ".join(transcript.labelled_rows(rule["effect"])), ",".join(rule["sources"])), "WARN")
    if len(route["routes"]) > 1:
        ui.say("Multiple manual routes remain: resolve the part/platform classification; no first-match override is used.", "WARN")
    for pid in route["routes"]:
        entry = catalog[pid]
        ui.say("HANDOFF %s: %s; station: %s" % (pid, entry["title"], entry["station_hint"]), "WARN")
        for instruction in entry["requirements"]:
            ui.say("Required before platform work: " + instruction, "WARN")
        for sid in entry["sources"]:
            source = policy_rules.POLICY_SOURCES.get(sid)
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
        help_text="Confirm the order, physical part, intended system and required coverage. Yes confirms all four checks; No asks whether to quit. If unsure, choose No. Back returns to the preceding input. This check does not start the procedure.")
    config.job_check = "yes" if answer == "yes" else "no"
    if config.job_check != "yes":
        ui.result("STOP — Not started", "The required work-order checks were not confirmed.",
                  "Resolve the QO/part match and intended test system with the workshop/Logistics owner, then restart.",
                  verdict="NOT STARTED — work-order checks unresolved; no test was run")
        return False
    ui.text("Work order confirmed for this procedure.", role="secondary")
    return True


def print_device_card(device, ui):
    ui.section("Selected drive")
    ui.field("Device", device.path, role="strong")
    ui.field("Model", device.model or "not reported", role="strong")
    ui.field("Serial", device.serial or "not reported", role="strong")
    kind = "%s / %s / %s" % (device.media.upper(), device.protocol.upper(), device.transport.upper())
    if type(device.rpm) is int and device.rpm > 0:
        kind += " | %s rpm" % device.rpm
    ui.field("Type", kind)
    ui.field("Capacity", "%s (%s bytes)" % (text_formatting.readable_bytes(device.size), format(device.size, ",")), role="strong")
    ui.field("Sectors", "%s logical / %s physical bytes" % (device.logical, device.physical))
    if device.block_geometry and (device.block_geometry.get("size") == 0 or
            device.block_geometry.get("logical") != device.logical):
        ui.field("Linux block exposure", "%s B; %s B logical" %
                 (device.block_geometry.get("size", "unknown"), device.block_geometry.get("logical", "unknown")), role="warning")
        ui.text("Reported native geometry is separate from the Linux block endpoint. No ordinary I/O range is inferred from a zero or contradictory exposure.", role="warning")
    ui.field("Firmware", device.firmware or "not reported", role="secondary", minimum="verbose")
    usage, layout = admission.target_facts(device)
    ui.field("In use", usage.summary, role="danger" if usage.state == "active" else "warning" if usage.state == "unknown" else "secondary")
    if usage.roles:
        ui.field("System use", ", ".join(usage.roles), role="danger")
    for evidence in usage.evidence:
        ui.text(evidence.detail, "  ", role="warning")
    ui.field("Layout", layout.summary, role="warning" if layout.state != "unrecognized" else "secondary")
    ui.record("Target usage/layout: " + json.dumps({"usage": dataclasses.asdict(usage), "layout": dataclasses.asdict(layout)}, sort_keys=True) + "\n", "debug")
    ui.field("Self-tests", "already active - wait for its result" if device.selftest_active is True else "unsupported" if device.selftest_supported is False else "supported" if device.selftest_supported is True else device.selftest_source or "support not yet established")
    health = health_observation.health_lines(device.health)
    summary = health[0][len("Overall health: "):] if health[0].startswith("Overall health: ") else health[0]
    ui.field("Health", summary, role="warning" if device.health.get("passed") is False or device.health.get("critical_warning", 0) else None)
    if len(health) > 1:
        ui.text(" | ".join(health[1:]), "  ", role="secondary", minimum="concise")
    for note in device.identity_notes:
        ui.text(note, role="secondary", minimum="concise")
    for note in getattr(device, "recovered_diagnostics", []):
        ui.text(note, role="recovery", minimum="verbose")
    for note in device.telemetry_limitations:
        ui.text("Review: " + note, role="warning")
    for line in disk_health.protection_lines(device.protection):
        ui.text(line)
    for line in security_module.security_lines(getattr(device, "security", {})):
        ui.text(line, role="strong")
    if device.health.get("temperature_limit_note"):
        ui.text(device.health["temperature_limit_note"])


def print_layout_warning(device, ui, mutating):
    """Disclose the actual observed target layout, independently of eligibility."""
    usage, layout = admission.target_facts(device)
    ui.event("target.layout_review", {"path": device.path, "identity": device.unique_id(),
             "layout": dataclasses.asdict(layout), "usage_state": usage.state,
             "planned_mutation": bool(mutating)}, "debug")
    if layout.partitions:
        ui.field("Detected partitions", str(len(layout.partitions)), role="warning")
        for path in layout.partitions[:12]:
            ui.text(path, "  ", role="warning")
        if len(layout.partitions) > 12:
            ui.text("Additional detected partitions: %d (recorded in layout evidence)." %
                    (len(layout.partitions) - 12), role="warning")
        if mutating:
            ui.text("The reviewed changes will destroy the detected partition layout and any retained data, including unmounted partitions on this target.", role="danger")
    if layout.signatures and mutating:
        ui.text("Recognized existing storage signatures are present; the planned metadata/payload changes may destroy their contents.", role="danger")
    if layout.state == "unknown" or not layout.probe_complete:
        ui.text("Existing contents are not established. Incomplete signature evidence is not an empty disk and cannot waive a preservation hold.", role="warning")
    elif layout.state == "unrecognized":
        ui.text("No recognized partition or signature is not proof that the drive is empty.", role="secondary")


def print_evidence_destinations(config, ui, qualifying):
    """Describe effective selections, never open, inspect or authorize backing storage."""
    # Keep ordinary reviews compact. Show all separate roles at Normal for a
    # custom selection; otherwise the details are available through Verbose.
    custom = any(getattr(config, name) for name in destinations.DIRECTORIES)
    expanded = bool(custom or config.log_path or config.report_path)
    minimum = "concise" if expanded else "verbose"
    if not expanded:
        ui.field("Recording", "Activity %s; private Debug required; %s; report off" % (
            "off" if config.log_level == "none" else config.log_level,
            "job state required" if qualifying else "job state for qualifying runs"))
    ui.section("Recording destinations", minimum=minimum)
    try:
        identity = journal_setup.log_operator_identity()
    except runtime_errors.CheckError:
        identity = None

    def proposed(name):
        if identity is None:
            return "operator identity unresolved"
        try:
            # The simulator retains its historical operator-file default.
            if name == "operator_log_dir" and not config.operator_log_dir and config.simulate:
                return str(journal_setup.operator_state_directory(identity))
            return str(destinations.resolve_directory(name, config, identity, simulated=bool(config.simulate)))
        except (runtime_errors.CheckError, OSError, ValueError):
            return "directory unresolved"

    activity = ui.log
    debug = ui.internal_log
    activity_preference = proposed("operator_log_dir")
    if activity and activity.active:
        activity_summary = "active: " + activity.path
        if config.operator_log_dir:
            activity_summary += "; future default: " + activity_preference
    elif config.log_level == "none":
        activity_summary = "off; suggested directory: " + activity_preference
    elif config.log_path:
        activity_summary = "selected file: " + config.log_path
    else:
        activity_summary = "opens at Start; suggested directory: " + activity_preference
    ui.field("Activity", activity_summary, minimum=minimum)
    debug_summary = ("active: " + debug.path if debug and debug.active else
                     "required; directory: " + proposed("internal_debug_dir"))
    ui.field("Private Debug", debug_summary, minimum=minimum)
    ui.field("Recovery state", ("required for this job; " if qualifying else "for qualifying jobs; ") +
             "directory: " + proposed("recovery_state_dir"), minimum=minimum)
    ui.field("Report", "selected file: " + config.report_path if config.report_path else
             "off; suggested directory: " + proposed("qualification_report_dir"), minimum=minimum)
    ui.text("New destinations require verification at opening; preferences never authorize target writes.",
            role="secondary", minimum=minimum)


def _print_coverage(device, config, policy, steps, ui):
    """Show the planned scope in both the summary and the standalone operation view."""
    selected_keys = {row.key for row in steps}
    if config.surface_action in surface_work.NO_HOST or config.surface_area != "full":
        target = plan_model.surface_request(device, config, policy, steps)
        ui.field("Coverage", "Shortened surface work. " + ("FAST requires all remaining evidence." if
                 target["effective_minimum"] == "fast" else
                 "Full evidence remains required. A partial traversal cannot pass."), role="warning")
    elif policy.profile == "hdd":
        full_size = "%s (%s bytes)" % (text_formatting.readable_bytes(device.size), format(device.size, ","))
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


def print_plan(device, config, policy, steps, ui, commands=False, proposal=False):
    ui.section("Proposed procedure (not yet approved)" if proposal else "Procedure for this drive")
    heading = plan_model.plan_name(policy.profile, device, steps, policy.required_keys)
    if (config.surface_area != "full" or config.surface_cycles != 1 or config.surface_seconds
            or config.surface_action in surface_work.NO_HOST) and policy.profile in ("ssd", "hdd"):
        heading = policy.profile.upper() + " procedure • " + surface_work.describe(config, {step.key for step in steps})
    ui.field("Procedure", heading, role="strong")
    ui.field("Target", "%s | %s | serial %s" % (device.path, device.model, device.serial), role="strong", minimum="verbose")
    usage, layout = admission.target_facts(device)
    if usage.state != "inactive":
        ui.field("Current use", usage.summary, role="warning")
    if layout.state == "detected":
        ui.field("Existing layout", layout.summary, role="warning")
    print_layout_warning(device, ui, any(step.mutation for step in steps))
    if any(step.mutation for step in steps):
        ui.text("Erases existing partitions and data on this drive.", role="danger")
    else:
        ui.text("No host data writes are planned." if any(step.key in ("read", "short", "long") for step in steps) else "Information collection only. This will not qualify the disk.", role="strong")
    ui.field("Preserve", "Sector format, PI and security/encryption configuration", role="secondary")
    if config.self_test_origin != "default":
        ui.field("Self-test choice", settings_module.self_test_selection(config))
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
                role="strong" if step.mutation else None, minimum="concise" if not ui.control_required else "concise")
        if step.condition == "host-coverage-incomplete":
            ui.text("Only if the full host pass is incomplete. A deliberate finish skips this fallback.", "    ", role="secondary", minimum="concise")
    ui.text("* Required evidence; missing required checks prevent PASS.", role="secondary", minimum="concise")
    states = plan_model.operation_states(device, config, policy)
    unavailable = [row for row in states if row.state != "ON" and row.required]
    grouped = {}
    for row in unavailable:
        if row.key == "read" and config.surface_action in surface_work.NO_HOST and plan_model.fast_allowed(device, config, policy):
            continue
        grouped.setdefault((row.state, row.reason), []).append(row)
    for (state, reason), rows in grouped.items():
        if len(rows) == 1:
            ui.text("Required %s: %s - %s. Completion cannot PASS without it." % (rows[0].key, state, reason), role="warning")
        else:
            ui.text("Required steps not available: " + "; ".join(row.title for row in rows) + ".", role="warning")
            ui.text(state + ": " + reason + ". Missing required evidence prevents PASS.", role="warning")
    selected_keys = {step.key for step in steps}
    envelope = plan_model.local_remedy_envelope(device, config, policy, steps)
    if envelope:
        domain, ceiling = plan_model.local_remedy_disclosure(envelope)
        ui.field("Conditional recovery", "A zero overwrite of an independently attributed medium-read block may destroy existing contents; not a full overwrite.", role="danger")
        ui.field("Conditional write domain", domain, role="danger")
        ui.field("Additional write ceiling", ceiling, role="danger")
        ui.text("Only after repeated exact failure, fresh authority and health, verified cleanup and durable job history. Both barriers, zero-pattern comparison and three exact reads are required.", role="secondary")
    if selected_keys.intersection(surface_work.STAGES) or config.surface_action in surface_work.NO_HOST:
        target = plan_model.surface_request(device, config, policy, steps)
        ui.field("Extended surface", surface_work.describe(config, selected_keys))
        ui.field("Minimum coverage", target["effective_minimum"].upper() + " subject to the remaining checks")
    if config.surface_action == "smart-long":
        row = next((row for row in states if row.key == "long"), None)
        if not row or row.state != "ON":
            ui.field("SMART Long unavailable", row.reason if row else "Outside the permitted procedure", role="warning")
            ui.text("Other permitted checks continue. Choose Read for host coverage.", role="secondary")
        elif device.selftest_supported is None:
            ui.text("Firmware support is unconfirmed. DiskTest will check before starting SMART Long.", role="warning")
    _print_coverage(device, config, policy, steps, ui)
    for row in states:
        if row.key in ("short", "long") and row.state == "UNSUPPORTED":
            ui.field("Self-test", "%s unsupported: %s" % (row.key, row.reason), role="warning")
    if "zero" in selected_keys:
        intervals = surface_work.ranges(device.size, device.logical, config.surface_area, 1, config.sample_bytes)
        per_cycle = sum(length for _, length in intervals)
        count = 1 if "compare" in selected_keys else config.surface_cycles
        target = ("%s bytes across %d planned write cycles" % (format(count * per_cycle, ","), count)
                  if count else "%s bytes per cycle, time limited" % format(per_cycle, ","))
        ui.field("Zero write workload", target + " • additional sample writes, metadata and recovery may apply",
                 role="danger")
    if "teardown" in selected_keys:
        conditional = any(row.condition == "settled-shortening" for row in steps)
        suffix = (" • tail sample write after sampling or early finish, even before the first zero write" if conditional else
                  " • verified tail sample remains" if "tail" in selected_keys and "discard" not in selected_keys else "")
        ui.field("Finish", "No recognized partition/filesystem signatures" + suffix)
    if "discard" in selected_keys:
        ui.text("Final discard releases SSD blocks; it is not secure erase.", role="warning")
    if device.telemetry_limitations:
        ui.text("Required telemetry gaps prevent PASS; optional unsupported reports do not establish a drive fault.", role="warning")
        if config.yes and any(step.mutation for step in steps) and not config.accept_optional_smart_gap:
            ui.text("Unattended approval also requires --accept-optional-smart-gap after reviewing this limitation.", role="warning")
    if policy.profile != "inventory":
        if config.step:
            ui.text("Stage pauses are on. This run needs an operator after each completed stage.", role="warning")
        if config.recovery == "ask":
            ui.text("Ask recovery may wait for an operator. Select Auto for unattended recovery.", role="warning")
        elif config.recovery == "stop":
            ui.text("Stop recovery is selected. Optional recovery and ownership waits are disabled.", role="warning")
        if config.recovery != "stop" and any(step.key in ("read", "zero", "compare", "front", "tail") for step in steps):
            from . import incidents
            restrictions = incidents.read_restrictions(config)
            limits = ", ".join(name.replace("fault_", "").replace("_", " ") + "=" + str(getattr(config, name))
                               for name in restrictions)
            ui.field("Read investigation", "Supervised requests. " +
                     ("Limits apply to " + limits if limits else "No default queue or region cutoff."),
                     role="secondary", minimum="normal")
            if "fault_rounds" not in restrictions:
                ui.field("Read subdivisions", "A failed probe can add two smaller read-only checks. "
                         "Only one nested range can be split, down to one logical block.", minimum="normal")
            ui.field("Local correction attempts per incident", str(envelope["write_attempts_per_incident"] if envelope else 0),
                     role="strong" if envelope else "secondary")
            ui.field("Fault investigation", "Correction settings only. %d rounds, %d local write rounds configured, "
                     "%d regions, %d s/region / %d s total. The attempt limit above controls." %
                     (config.fault_rounds, min(config.fault_rounds, config.fault_write_rounds), config.fault_regions,
                      config.fault_incident_seconds, config.fault_total_seconds), role="secondary",
                     minimum="normal" if envelope else "verbose")
        limit, reason = disk_health.temperature_limit(device, config)
        ui.field("Temperature", "off; reported values are still recorded" if limit is None and config.max_temperature == 0 else
            ("stop at %.1f C — %s" % (limit, reason)) if limit is not None else reason,
            role="secondary" if limit is None else "strong")
        if config.job_check == "yes":
            ui.text("Work order confirmed for this procedure.", role="secondary")
    if config.platform != "generic-linux" or config.target_system or config.policy_file or disk_health.brand_flags(device, config.brand) & {"emc", "sun", "3par"}:
        print_routing(device, config, ui)
    for record in getattr(config, "exceptions", []):
        ui.field("Proposed exception" if proposal else "Exception", "%s | %s | required evidence remains" %
                 (record.get("code", "recorded"), record.get("reference", "recorded")), role="warning")
    print_evidence_destinations(config, ui, policy.profile != "inventory")
    if commands:
        print_command_detail(device, config, policy, steps, ui)


def print_operation_details(device, config, policy, ui):
    """Project all evaluated operations, without inferring evidence or authority."""
    ui.section("Operation scope and dependencies")
    ui.text("Selected preferences are not completed coverage. OFF, BLOCKED, UNSUPPORTED and PROHIBITED required work leaves an acceptance gap.", role="secondary")
    states = plan_model.operation_states(device, config, policy)
    _print_coverage(device, config, policy, [row for row in states if row.state == "ON"], ui)
    for index, row in enumerate(states, 1):
        selected = config.step_overrides.get(row.key, "auto")
        disposition = "required" if row.required else "optional"
        if row.condition:
            disposition += "; conditional"
        scope = "%s | selection %s | %s | effect %s" % (row.key, selected, disposition, row.effect)
        dependencies = "; depends on " + ", ".join(row.depends_on) if row.depends_on else ""
        reason = "; " + row.reason if row.reason else ""
        ui.operation(index, row.state, row.title, row.required, scope + dependencies + reason)


def print_command_detail(device, config, policy, steps, ui):
    ui.section("Command detail - review before starting")
    ui.text("This preview shows the planned device path. At execution the program pins it to a verified /proc/self/fd/N descriptor and prints the actual argv before each operation. The temporary partition is verified after creation; it is not guessed.")
    ui.text("Identity/use/health checks remain active. Automatic bounded investigation is %s. Partial changes are not rolled back." % config.recovery)
    for kind in ("short", "long"):
        if any(step.key == kind for step in steps) and not disk_health.selftest_skip_reason(device, config):
            ui.text(disk_health.selftest_wait_description(device, config, kind))
    if config.max_temperature == 0:
        ui.text("Reported temperatures remain in health evidence and the final summary. No temperature-triggered cooling wait or workload stop; drive-reported health warnings remain visible.")
    else:
        ui.text("Temperature is checked at operation boundaries and during self-tests. Long data I/O uses a mapped live hwmon sensor when exposed; otherwise its temperature coverage is boundary-only.")
    if policy.profile != "inventory" and device.protocol == "scsi":
        ui.text("Additional current-state guard before treating SCSI as idle; it never supplies a completed-test verdict:")
        ui.command(disk_health.scsi_sense_command(device), label="Planned current-state query")
    if device.telemetry_limitations:
        ui.text("Conditional core SMART query after the recognized optional extended-query failure; no failed write is retried:")
        ui.command(command_builders.smart_command(device, core=True), label="Planned conditional query")
    stages = plan_model.command_plan(device, config, policy, steps)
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
    if config.platform != "generic-linux" or config.target_system or disk_health.brand_flags(device, config.brand) & {"emc", "sun", "3par"}:
        print_routing(device, config, ui)


def exception_preview(device, config, policy=None, plan=None):
    """Build a detached proposal; only an explicit Yes may adopt its authority.

    Commands, help and settings inspection never alter the live configuration.
    The proposal uses the same admission/operation gates as actual execution.
    """
    candidates = [item for item in admission.exception_candidates(device, config)
                  if not admission.validate_exception(device, config, item)]
    if not candidates:
        return None
    policy = policy or plan_model.derive_policy(device, config)
    plan = plan_model.build_plan(device, config, policy) if plan is None else plan
    proposed = copy.deepcopy(config)
    proposed.allow_destructive = False
    for finding in candidates:
        admission.grant_exception(device, proposed, finding.code, confirmed_risk=True,
                        confirmation="yes", confirmation_method="yes-no")
    new_policy = plan_model.derive_policy(device, proposed)
    new_plan = plan_model.build_plan(device, proposed, new_policy)
    old_keys, new_keys = {step.key for step in plan}, {step.key for step in new_plan}
    added = [step for step in new_plan if step.key not in old_keys]
    removed = [step for step in plan if step.key not in new_keys]
    if not added:
        return None  # Already-safe selected work does not need an exception.
    return {"config": proposed, "policy": new_policy, "plan": new_plan,
            "findings": candidates, "added": added, "removed": removed,
            "source_binding": admission._exception_binding(device, config),
            "source_fingerprint": plan_model.plan_fingerprint(device, config, policy, plan),
            "fingerprint": plan_model.plan_fingerprint(device, proposed, new_policy, new_plan)}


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
            labels = {"zero": "full zero write (%s)" % text_formatting.readable_bytes(device.size),
                      "front": "front sample write + comparison", "tail": "tail sample write + comparison",
                      "read": "full logical read", "compare": "full readback comparison"}
            parts.append(labels.get(step.key, step.title[:1].lower() + step.title[1:]))
    return "; ".join(parts)


def print_exception_review(device, preview, ui):
    ui.section("Scoped continuation", role="warning")
    for finding in preview["findings"]:
        if finding.code == operation_catalog.DIAGNOSTIC_EXCEPTION:
            ui.field("Issue", "Required SMART evidence is missing; health cannot be verified.", role="warning")
        else:
            ui.field("Issue", "Inactive storage-member metadata may contain retained data; changes need permission.", role="warning")
    ui.field("Adds", exception_change_text(preview["added"], device), role="strong")
    if preview["removed"]:
        ui.field("Omits", exception_change_text(preview["removed"], device), role="warning")
    if any(item.code == operation_catalog.DIAGNOSTIC_EXCEPTION for item in preview["findings"]):
        ui.field("Result", "Missing health evidence still prevents PASS. Self-tests, discard and removal stay blocked.", role="warning")
    else:
        ui.field("Result", "Required tests and all other safety checks still apply.")
    ui.field("Target", "%s | %s" % (device.path, device.serial or device.wwn), role="strong")
    if any(step.mutation for step in preview["plan"]):
        ui.field("Data", "Erases existing partitions and data on this drive.", role="danger")


def accept_exception_preview(device, config, preview, ui, answer="no"):
    """Adopt exactly the reviewed proposal after the caller receives Yes."""
    if answer != "yes":
        raise runtime_errors.CheckError("Scoped continuation requires an explicit Yes to the displayed changes")
    proposed = preview["config"]
    if (preview["source_binding"] != admission._exception_binding(device, config)
            or preview["source_fingerprint"] != plan_model.plan_fingerprint(device, config)
            or preview["fingerprint"] != plan_model.plan_fingerprint(device, proposed)):
        raise runtime_errors.CheckError("The scoped proposal changed; review it again before continuing")
    if preview["policy"].profile != "inventory" and config.job_check != "yes":
        raise runtime_errors.CheckError("Work-order checks must be complete before scoped continuation")
    proposed.job_check = config.job_check
    proposed.audited = config.audited
    proposed.allow_destructive = bool(proposed.audited and any(step.mutation for step in preview["plan"]))
    if device.telemetry_limitations and preview["policy"].profile != "inventory":
        proposed.accept_optional_smart_gap = True
    # Expiry, original diagnostic health and current eligibility are rechecked
    # before this proposal becomes execution authority or a logged attestation.
    plan_model.approve_plan(device, proposed, preview["policy"], preview["plan"])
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
        policy = plan_model.derive_policy(device, config)
        ui.field("Current scope (not approved)", "; ".join(step.title for step in plan_model.build_plan(device, config, policy)))
    return config


def investigate_setup(device, config, probe, ui):
    """Bounded fresh discovery under the existing leases; no repair or workload."""
    controller = recovery_control.recovery_controller(probe.runner, config)
    route = controller.route("setup-investigation", target_epoch=repr(device.identity()),
        reason="Recheck this setup with bounded optional observations; existing approval remains invalidated.")
    controller.require_eligible(route)
    # Selecting Investigate is the explicit decision. It does not override
    # Stop/zero/exhaustion, and Ask does not ask for the same action twice.
    route.decision = True
    controller.event(route, "accepted", mode="explicit-review-action")
    ui.section("Investigating current setup", role="recovery")
    ui.text("Rechecking identity, active use and supported diagnostics. No format, erase, unlock, reset or workload will be issued.")
    if isinstance(probe, linux_discovery.Probe):
        with probe.recovery_observation(route):
            observed = probe.discover(device.path, verbose=True)
    else:
        with controller.context(route):
            observed = probe.discover(device.path, verbose=True)
    if observed.identity() != device.identity():
        raise runtime_errors.IdentityConflict("Target identity or format changed during investigation; select and audit the device again")
    admission.expect_identity(observed, config)
    config.approved_plan_digest = ""
    print_device_card(observed, ui)
    return observed


def edit_setting(config, name, device, ui):
    """Validate a candidate before publishing it to the active configuration."""
    spec = settings_module.SETTING_BY_NAME[name]
    if name == "internal_debug_dir" and ui.internal_log and (ui.internal_log.active or ui.internal_log.path):
        ui.text("Private Debug is established for this invocation. To change its directory, use --internal-debug-dir or the saved preferences before the next invocation.", role="warning")
        return False
    default = settings_module.setting_display(config, name)
    previous_scope = settings_module.job_scope(config)
    previous_plan = plan_model.plan_fingerprint(device, config)
    previous_value = getattr(config, name)
    previous_self_test_origin = config.self_test_origin
    prior_display = default or ("built-in default" if spec.kind == "directory" else "")
    built_in = settings_module.setting_display(models.Config(), name)
    if spec.kind == "directory":
        built_in = "built-in default"
    ui.field("Selected / default", "%s / %s (%s)" % (prior_display,
        built_in, settings_module.selection_origin(config, name)))
    if name == "inventory_argv":
        ui.field("Current literal arguments", default)
        default = "keep"
    elif spec.kind == "directory":
        default = default or "default"
    elif name not in ("max_temperature", "selftest_timeout"):
        default = str(getattr(config, name))
    elif name == "selftest_timeout" and config.selftest_timeout:
        default = str(config.selftest_timeout)
    def validated(text):
        if spec.kind == "directory" and str(text).lower() == "default":
            text = ""
        value = previous_value if name == "inventory_argv" and str(text).lower() == "keep" else settings_module.setting_value(name, text)
        candidate = dataclasses.replace(config, **{name: value})
        if name == "self_test":
            candidate.self_test_origin = "editor"
        settings_module.validate_config(candidate, device)
        for key in candidate.step_parameters:
            settings_module.validate_config(settings_module.step_config(candidate, key), device)
        return value
    choices = spec.choices
    explanation = spec.help_text + " back cancels this edit."
    if name == "inventory_argv":
        explanation += " Keep retains the current literal array; [] clears it."
    if spec.kind == "directory":
        explanation += " Type default to restore the built-in directory. Enter retains the selected value. No directory is created here."
    if name == "audit_output":
        choices = tuple(value for value in choices if ui.output_change_allowed(value))
        explanation += " Changing between human output and debug JSONL requires a new invocation with an explicit control channel for interactive debug."
    try:
        value = ui.question(spec.label, default, choices or None,
                validator=validated, help_text=explanation)
    except runtime_errors.Back:
        ui.text("Setting unchanged.", role="secondary")
        return False
    if name == "audit_output" and not ui.output_change_allowed(value):
        ui.text("Setting unchanged. Choose --output debug or a human display level at the next invocation.", role="warning")
        return False
    setattr(config, name, value)
    settings_module.record_origin(config, name, "editor")
    if name == "self_test":
        config.self_test_origin = "editor"
    elif name in ("inventory_mode", "inventory_argv", "inventory_timeout"):
        config.inventory_origin = "interactive selection"
    elif name == "audit_output":
        ui.output = config.audit_output
    elif name == "log_level" and ui.log is not None:
        ui.log.level = config.log_level
    elif name == "progress":
        ui.progress_mode = config.progress
    elif name == "color":
        ui.color_mode = config.color
    elif name == "input_mode":
        ui.input_mode = config.input_mode
    if previous_value != value or name == "self_test" and previous_self_test_origin != config.self_test_origin:
        if name == "self_test":
            ui.text("Self-test choice: " + settings_module.self_test_selection(config) + ". Requested results remain required even if unavailable or turned off.", role="strong")
        else:
            display = settings_module.setting_display(config, name)
            ui.text("Changed %s: %s → %s." % (spec.menu_label or spec.label,
                    prior_display if name == "inventory_argv" or spec.kind == "directory" else default,
                    display or ("built-in default" if spec.kind == "directory" else "")), role="strong")
            if name == "operator_log_dir" and (config.log_path or ui.log and ui.log.active):
                ui.text("Current activity-file destination is unchanged; this sets a future default only.", role="secondary")
            if name == "qualification_report_dir" and config.report_path:
                ui.text("Selected report file is unchanged; this sets a future suggestion only.", role="secondary")
        invalidate_edited_approval(config, device, previous_scope, previous_plan, ui)
    ui.event("settings.selection", {**settings_module.selection_metadata(config, name),
             "operation_authorization": False}, "debug")
    return True


def invalidate_edited_approval(config, device, previous_scope, previous_plan, ui):
    """A setting edit may invalidate authority; it can never grant authority."""
    if plan_model.plan_fingerprint(device, config) != previous_plan:
        config.allow_destructive = False
        config.approved_plan_digest = ""
    if settings_module.job_scope(config) != previous_scope:
        config.job_check = "unknown"
        ui.text("Procedure changed. Review the updated plan and work-order checks before starting.", role="warning")


def surface_action_choice(config, device, ui, *, retry=False, read_only=False):
    """One short action list for initial review and a later amendment."""
    policy = plan_model.derive_policy(device, config)
    actions = []
    def add(key, title, shortcut):
        actions.append(terminal_ui.UIAction(key, title, shortcut))
    if not read_only:
        add("auto", "Auto", "a")
    add("read", "Read", "r")
    if policy.profile == "hdd" and not policy.allowed_operations and "zero" not in policy.blocked and not read_only:
        add("write", "Zero write", "w")
        add("write-compare", "Write + verify", "v")
    why = disk_health.selftest_skip_reason(device, config)
    if config.step_overrides.get("long") == "off":
        why = "Extended self-test disabled in individual steps"
    if why or "long" in policy.blocked or policy.allowed_operations and "long" not in policy.allowed_operations:
        ui.field("SMART Long unavailable", why or policy.blocked.get("long", "Outside the permitted procedure"),
                 role="warning")
    else:
        add("smart-long", "SMART Long" if device.selftest_supported else "SMART Long (check support)", "l")
    if not read_only:
        add("skip", "Skip", "s")
    keys = tuple(item.key for item in actions)
    default = "read" if retry or config.surface_action not in keys else config.surface_action
    return ui.question("Extended surface", default, keys, actions=tuple(actions),
        aliases={item.mnemonic: item.key for item in actions},
        help_text="Write erases data. Verify overwrites with zeroes and compares them. SMART Long runs inside the drive and provides no host byte coverage. Skip leaves other checks in place.")


def surface_options(config, device, ui, parent):
    previous_scope, previous_plan = settings_module.job_scope(config), plan_model.plan_fingerprint(device, config)
    try:
        action = surface_action_choice(config, device, ui)
    except runtime_errors.Back:
        return
    changes = {"surface_action": action}
    if action in surface_work.NO_HOST:
        changes.update(surface_area="full", surface_cycles=1, surface_seconds=0)
    if action != "auto":
        conflict = [key for key in surface_work.STAGES if config.step_overrides.get(key, "auto") != "auto"]
        if action == "smart-long" and config.step_overrides.get("long") == "off":
            conflict.append("long")
        if conflict:
            ui.text("Reset the individual step overrides before changing this action. " + ", ".join(sorted(conflict)),
                    role="warning")
            return
    candidate = dataclasses.replace(config, **changes)
    settings_module.validate_config(candidate, device)
    for key, value in changes.items():
        setattr(config, key, value)
        settings_module.record_origin(config, key, "editor")
        ui.event("settings.selection", {**settings_module.selection_metadata(config, key),
                 "operation_authorization": False}, "debug")
    invalidate_edited_approval(config, device, previous_scope, previous_plan, ui)
    if action in surface_work.NO_HOST:
        ui.text("No host traversal. Full work-order requirements still apply.", role="secondary")
        return
    settings_submenu(config, device, ui, parent + " > Surface options", surface_work.FIELDS[1:], parent)


def settings_submenu(config, device, ui, title, names, parent_label="Options"):
    """Edit one advanced field at a time; Back returns one level."""
    focused = "0"
    while True:
        ui.section(title)
        for index, name in enumerate(names, 1):
            spec = settings_module.SETTING_BY_NAME[name]
            display = settings_module.setting_display(config, name)
            if spec.kind == "directory":
                display = display or "built-in default"
                if name == "internal_debug_dir" and ui.internal_log and (ui.internal_log.active or ui.internal_log.path):
                    display += " [next invocation only]"
            ui.menu_item(index, spec.menu_label or spec.label, display)
        ui.menu_item(0, "Back to " + parent_label)
        choice = ui.question("Advanced setting", "0", tuple(str(n) for n in range(len(names) + 1)),
            actions=(terminal_ui.UIAction("0", "Back", "0"),) + tuple(terminal_ui.UIAction(str(index), settings_module.SETTING_BY_NAME[name].menu_label or settings_module.SETTING_BY_NAME[name].label, str(index)) for index, name in enumerate(names, 1)),
            show_choices=False, back_value="0", focus=focused, help_text="Choose one field; ? at its question explains it. 0 or Back returns one level to " + parent_label + ". Enter selects the bracketed choice. No workload starts here.")
        if choice == "0":
            return
        edit_setting(config, names[int(choice) - 1], device, ui)
        focused = choice


def edit_boolean_setting(config, name, label, ui, hint="", help_text=""):
    """A local yes/no edit; back cancels this field without device reselection."""
    ui.field("Selected / default", "%s / %s (%s)" % ("on" if getattr(config, name) else "off",
        "on" if getattr(models.Config(), name) else "off", settings_module.selection_origin(config, name)))
    try:
        answer = ui.question(label, "yes" if getattr(config, name) else "no", ("yes", "no"),
            hint=hint, help_text=help_text or hint or "yes enables this setting; no disables it. back cancels this edit.")
    except runtime_errors.Back:
        ui.text("Setting unchanged.", role="secondary")
        return False
    old = getattr(config, name)
    setattr(config, name, answer == "yes")
    settings_module.record_origin(config, name, "editor")
    if old != getattr(config, name):
        ui.text("Changed %s: %s → %s." % (label, "on" if old else "off", "on" if answer == "yes" else "off"), role="strong")
    ui.event("settings.selection", {**settings_module.selection_metadata(config, name),
             "operation_authorization": False}, "debug")
    return True


def classification_review_available(device, config):
    return bool(config._classification_review or policy_rules.generic_part_candidates(device, config))


def edit_classification(device, config, ui):
    """Reclassify a documented exact part, never grant permission to write.

    Keep all observed identity and policy restrictions. The new plan requires
    a fresh work-order review and Start approval; changing targets or scope
    invalidates this ephemeral classification attribution.
    """
    ui.section("Reviewed device classification")
    if config._classification_review:
        ui.text("Remove the current reviewed generic equivalence. Original specialist routing will apply again.", role="warning")
        if ui.question("Remove reviewed generic classification", "no", ("yes", "no")) != "yes":
            return False
        config._classification_review = {}
    else:
        candidates = policy_rules.generic_part_candidates(device, config)
        if len(candidates) != 1:
            ui.text("No exact documented generic equivalence is available. Keep specialist preservation; consult the responsible site policy owner.", role="warning")
            return False
        record = candidates[0]
        reviewed = policy_rules.generic_part_review(device, config, record)
        proposal = dataclasses.replace(config, _classification_review=reviewed, allow_destructive=False,
                                       approved_plan_digest="", job_check="unknown", exceptions=[], _exception_activation={})
        proposed_policy = plan_model.derive_policy(device, proposal)
        proposed_plan = plan_model.build_plan(device, proposal, proposed_policy)
        proposed_fingerprint = plan_model.plan_fingerprint(device, proposal, proposed_policy, proposed_plan)
        ui.field("Measured identity", "%s | %s | %s | %s" %
                 (device.vendor, device.model, device.serial or device.wwn, device.firmware), role="strong")
        ui.field("Recorded part / work order", "%s / %s" % (config.part_number, config.order_ref))
        ui.field("Independent site review", record["id"] + " / " + record["reference"])
        ui.field("Reason", record["reason"])
        for source in config.policy_data.get("sources", ()):
            if source["id"] in record["sources"]:
                ui.field("Source", "%s (%s): %s" % (source["title"], source["revision"], source["reference"]))
        ui.text("This only corrects how the exact documented part is classified. Geometry, protection, security, active use, ownership, site requirements and fresh work-order and Start approval remain binding. A later ordinary plan may include writes.", role="danger")
        print_plan(device, proposal, proposed_policy, proposed_plan, ui, proposal=True)
        # Keep the reason for preservation adjacent to the decision, even
        # when the proposed procedure is taller than the terminal.
        ui.field("Current specialist indicators", ", ".join(sorted(disk_health.brand_flags(device, config.brand))),
                 role="warning")
        try:
            if ui.question("Review this exact part as generic", "no", ("yes", "no")) != "yes":
                return False
            confirmation = (device.serial or device.wwn) + " " + record["reference"]
            ui.field("Exact confirmation", confirmation, role="strong")
            if ui.question("Type the serial and site review reference", "") != confirmation:
                ui.text("Confirmation did not match. Original specialist classification retained.", role="warning")
                return False
        except runtime_errors.Back:
            return False
        current = policy_rules.generic_part_candidates(device, config)
        if (len(current) != 1 or policy_rules.generic_part_review(device, config, current[0]) != reviewed or
                plan_model.plan_fingerprint(device, dataclasses.replace(config, _classification_review=reviewed,
                    allow_destructive=False, approved_plan_digest="", job_check="unknown",
                    exceptions=[], _exception_activation={})) != proposed_fingerprint):
            raise runtime_errors.CheckError("Classification evidence or proposed effects changed; review it again")
        config._classification_review = reviewed
    config.approved_plan_digest = ""
    config.allow_destructive = False
    config.job_check = "unknown"
    config._exception_activation = {}
    config.exceptions = []
    ui.event("classification.review", {"review": config._classification_review,
        "original_indicators": sorted(disk_health.brand_flags(device, config.brand)),
        "identity": device.unique_id(), "part": config.part_number, "authority_granted": False}, "debug")
    ui.text("Classification review changed. Review the regenerated procedure and work order; no work has been approved.", role="warning")
    return True


def edit_preservation(device, config, ui):
    """Review a complete restrictive selection, never grant write authority."""
    candidate = dataclasses.replace(config, preserve_data=not config.preserve_data,
                                    allow_destructive=False, approved_plan_digest="", job_check="unknown",
                                    exceptions=[], _exception_activation={})
    proposed = plan_model.derive_policy(device, candidate)
    plan = plan_model.build_plan(device, candidate, proposed)
    ui.section("Data preservation selection")
    ui.text("No approval or earlier completed evidence is carried into the changed plan.")
    print_plan(device, candidate, proposed, plan, ui, proposal=True)
    label = "Adopt the data preservation plan" if candidate.preserve_data else "Remove the voluntary preservation restriction"
    try:
        if ui.question(label, "no", ("yes", "no"),
                       help_text="Yes changes the proposal only; Start and all independent safety and work-order checks remain separate. No keeps the existing plan.") != "yes":
            return False
    except runtime_errors.Back:
        return False
    previous_scope = settings_module.job_scope(config)
    previous_plan = plan_model.plan_fingerprint(device, config)
    config.preserve_data = candidate.preserve_data
    settings_module.record_origin(config, "preserve_data", "editor")
    config.exceptions = []
    config._exception_activation = {}
    invalidate_edited_approval(config, device, previous_scope, previous_plan, ui)
    ui.event("plan.preservation_selection", {"selected": config.preserve_data,
             "target": device.path, "permitted_operations": list(proposed.allowed_operations),
             "approval_granted": False}, "debug")
    return True


def edit_steps(config, device, ui, parent_label="Review"):
    before = settings_module.job_scope(config)
    focused = "0"
    while True:
        policy = plan_model.derive_policy(device, config)
        ui.section(parent_label + " > Individual steps")
        rows = plan_model.operation_states(device, config, policy)
        if policy.profile == "inventory":
            ui.text("The target currently permits diagnostic collection only. Resolve the displayed restriction; step settings cannot override it.")
            return config
        for index, row in enumerate(rows, 1):
            reason = row.reason if row.state in ("BLOCKED", "UNSUPPORTED", "PROHIBITED") or row.reason.startswith("requires") else ""
            selection = config.step_overrides.get(row.key, "auto")
            ui.operation(index, row.state, "%s [%s: %s]" % (row.title, row.key, selection), row.required, reason)
        ui.text("* Required evidence. Turning a required test off leaves DISKTEST ERROR — INCOMPLETE.", role="warning")
        ui.menu_item(0, "Back to " + parent_label)
        choice = ui.question("Step", "0", tuple(str(n) for n in range(len(rows) + 1)) + ("done",),
            actions=(terminal_ui.UIAction("0", "Back", "0", ("done",)),) + tuple(terminal_ui.UIAction(str(index), row.title, str(index)) for index, row in enumerate(rows, 1)),
            show_choices=False, back_value="0", focus=focused, help_text="Choose a numbered operation to edit its selection and parameters. 0, Back or done returns to " + parent_label + ". Enter selects the bracketed choice. Required evidence stays required when a stage is omitted.")
        if choice in ("0", "done"):
            if before != settings_module.job_scope(config):
                config.job_check, config.allow_destructive, config.approved_plan_digest = "unknown", False, ""
            return config
        row = rows[int(choice) - 1]
        focused = choice
        spec = operation_catalog.OPERATION_BY_KEY[row.key]
        if row.key == "remove":
            ui.text("Removal requires --remove scsi, --slot and --hotplug-confirmed before plan review. It cannot be enabled as an unbound step.")
            continue
        if row.state in ("PROHIBITED", "UNSUPPORTED"):
            ui.text(row.title + ": " + row.reason + ". A selection cannot bypass that boundary.", role="warning")
            continue
        if row.state == "BLOCKED":
            # A derived hold constrains actual execution, not the right to
            # express an omitted or retained preference for future review.
            # In particular, choosing off never clears an independent global
            # or site requirement for this operation.
            ui.text(row.title + ": " + row.reason + ". This changes a preference only. A selection cannot bypass that boundary.", role="warning")
        locked = row.key in ("baseline", "post", "teardown")
        if locked:
            ui.text("This safety/evidence/cleanup operation follows its dependency and cannot be disabled independently.", role="strong")
        else:
            ui.field("Selection source", settings_module.selection_origin(config, "step." + row.key))
            try:
                state = ui.question(row.key + " selection", config.step_overrides.get(row.key, "auto"), ("auto", "on", "off"),
                    hint="auto follows this drive's procedure. off omits the test but does not erase its required evidence. Dependencies are updated in the plan.")
            except runtime_errors.Back:
                ui.text("Step selection unchanged.", role="secondary")
                continue
            old_state = config.step_overrides.get(row.key, "auto")
            config.step_overrides[row.key] = state
            settings_module.record_origin(config, "step." + row.key, "editor")
            if old_state != state:
                ui.text("Changed %s selection: %s → %s; required evidence is retained." % (row.key, old_state, state), role="strong")
            if row.key == "discard":
                config.discard = state == "on" if state != "auto" else config.discard
                if state != "auto":
                    settings_module.record_origin(config, "discard", "editor")
            ui.event("settings.step_selection", {"operation": row.key, "selected": state,
                "origin": settings_module.selection_origin(config, "step." + row.key),
                "operation_authorization": False}, "debug")
        if spec.parameters:
            name = ui.question("Parameter to adjust", "0", spec.parameters + ("0", "done"), back_value="0",
                actions=tuple(terminal_ui.UIAction(name, name) for name in spec.parameters) + (terminal_ui.UIAction("0", "Back", "0", ("done",)),))
            if name not in ("0", "done"):
                current = config.step_parameters.get(row.key, {}).get(name, getattr(config, name))
                shown = "auto" if name == "selftest_timeout" and not current else str(current)
                ui.field("Selected / global", "%s / %s (%s)" % (shown, settings_module.setting_display(config, name),
                    settings_module.selection_origin(config, "step." + row.key + "." + name)))
                def validated_parameter(text):
                    value = settings_module.parameter_value(name, text)
                    parameters = copy.deepcopy(config.step_parameters)
                    parameters.setdefault(row.key, {})[name] = value
                    candidate = dataclasses.replace(config, step_parameters=parameters)
                    settings_module.validate_config(candidate, device)
                    settings_module.validate_config(settings_module.step_config(candidate, row.key), device)
                    return value
                try:
                    value = ui.question(settings_module.PARAMETERS[name][0], shown, settings_module.PARAMETERS[name][2], validator=validated_parameter)
                except runtime_errors.Back:
                    ui.text("Step parameter unchanged.", role="secondary")
                    continue
                config.step_parameters.setdefault(row.key, {})[name] = value
                settings_module.record_origin(config, "step." + row.key + "." + name, "editor")
                ui.event("settings.step_parameter", {"operation": row.key, "parameter": name, "selected": value,
                    "origin": settings_module.selection_origin(config, "step." + row.key + "." + name),
                    "operation_authorization": False}, "debug")
                if value != current:
                    ui.text("Changed %s.%s: %s → %s." % (row.key, name, current, value), role="strong")
        settings_module.validate_config(config, device)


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
    policy = plan_model.derive_policy(device, config)
    states = {row.key: row for row in plan_model.operation_states(device, config, policy)}
    if policy.profile == "inventory":
        # Inventory plans have only inventory/post, not the ordinary operation
        # registry. Diagnostic-only users may still choose independent display
        # and recovery settings; there is no ordinary coverage toggle here.
        coverage = [UISetting("steps", "Tests and coverage", "", "diagnostics only",
            "Current target restrictions allow supported independent observations only. Ordinary test settings cannot remove this restriction.", False)]
    else:
        selected = {key for key, row in states.items() if row.state == "ON"}
        read_settings = settings_module.step_config(config, "read")
        without_read_preference = dataclasses.replace(config, full_read_required=False)
        base_required = set(plan_model.derive_policy(device, without_read_preference).required_keys)
        fixed_read = device.media != "ssd" and "read" in base_required
        read_effective = ("Required by this procedure" if fixed_read else
            "read %s; compare %s" % ("on" if "read" in selected else "off", "on" if "compare" in selected else "off"))
        if device.media == "ssd":
            choice = command_builders.read_choice(device, read_settings)
            read_effective = "required read; " + (choice.unavailable or "%s%s; depth %s; %s" % (
                choice.tool, ("/" + choice.engine) if choice.engine else "", choice.depth, read_settings.read_engine_policy))
            if states["read"].state != "ON":
                read_effective = "read %s; %s" % (states["read"].state.lower(), states["read"].reason)
            elif choice.reason:
                read_effective += "; " + choice.reason
        elif fixed_read or "read" in selected or states["read"].required:
            choice = command_builders.read_choice(device, read_settings)
            read_effective += "; " + (choice.unavailable or choice.tool + ("/" + choice.engine if choice.engine else ""))
            if states["read"].state != "ON":
                read_effective += "; " + states["read"].state.lower() + ": " + states["read"].reason
            elif choice.reason:
                read_effective += "; " + choice.reason
        tests = ", ".join(key + (" conditional" if states[key].condition else " selected")
                           for key in ("short", "long") if states[key].state == "ON") or "none currently available/selected"
        unavailable_tests = [key + " required; " + states[key].state.lower()
                             for key in ("short", "long") if states[key].required and states[key].state != "ON"]
        if unavailable_tests:
            tests += "; " + ", ".join(unavailable_tests)
        tests += " | " + settings_module.self_test_selection(config)
        sample_available = not all(states[key].state in ("PROHIBITED", "BLOCKED") for key in ("front", "tail"))
        scratch_available = states["prepare"].state not in ("PROHIBITED", "BLOCKED")
        # The actual scope can be restricted while a code-owned, separately
        # reviewed exception is eligible. Material preference edits must be
        # possible before that fresh approval, but never describe the current
        # held operation as permitted. Hard/specialist preservation has no
        # generic exception and stays non-editable in this group.
        exception_scope = {operation for finding in admission.exception_candidates(device, config)
                           for operation in admission.exception_operations(finding)}
        sample_reviewable = bool(exception_scope.intersection(("front", "tail")))
        scratch_reviewable = "prepare" in exception_scope
        preference_note = " This is a preference for a possible scoped exception; fresh review and approval are required."
        coverage = [
            UISetting("self_test", "Self-tests", config.self_test, tests),
            UISetting("sample_bytes", "Verified sample size", text_formatting.readable_bytes(config.sample_bytes),
                      text_formatting.readable_bytes(config.sample_bytes) + " maximum per sample" if sample_available else "not permitted",
                      "Actual ranges are bounded by the evaluated device geometry." if sample_available else "No sample write is permitted in the current scope." + (preference_note if sample_reviewable else ""), sample_available or sample_reviewable),
            UISetting("scratch_bytes", "Temporary partition", text_formatting.readable_bytes(config.scratch_bytes),
                      text_formatting.readable_bytes(config.scratch_bytes) + " maximum" if scratch_available else "not permitted",
                      "Existing partitions and data are still erased by metadata preparation." if scratch_available else states["prepare"].reason + (preference_note if scratch_reviewable else ""), scratch_available or scratch_reviewable),
            UISetting("read", "Full-read performance" if device.media == "ssd" else "Full reads / comparison",
                      "additional read " + ("on" if config.full_read_required else "off"), read_effective,
                      "The effective procedure requires this read. It is not an optional No toggle." if fixed_read else "", not fixed_read),
        ]
        if device.media == "ssd":
            row = states["discard"]
            # Even with discard currently OFF, show whether selecting it would
            # be unavailable/prohibited. A detached preview cannot add authority.
            # Keep an already explicit operation override when evaluating present
            # scope; evaluate a separate hypothetical ON only for eligibility.
            preview = row
            if row.state == "OFF":
                overrides = dict(config.step_overrides, discard="on")
                candidate = dataclasses.replace(config, discard=True, step_overrides=overrides)
                preview = next(item for item in plan_model.operation_states(device, candidate) if item.key == "discard")
            unavailable = preview.state in ("PROHIBITED", "BLOCKED", "UNSUPPORTED")
            consequence = ("; " + (preview.state.lower() + ": " if preview.state != row.state else "")
                           + preview.reason if preview.state != "ON" else "")
            coverage.append(UISetting("discard", "Final SSD discard", "on" if config.discard else "off",
                row.state.lower() + consequence,
                "Default off; when selected, discard evidence is required after front/tail samples, full read and cleanup. Not secure erase." + consequence,
                not unavailable))
        coverage.append(UISetting("steps", "Individual steps", "", "selections and parameters", "Omitting required work never removes the evidence requirement."))
        coverage.append(UISetting("preservation", "Preserve data", "on" if config.preserve_data else "off",
            "diagnostics and read only" if policy.allowed_operations else "ordinary applicable procedure",
            "A preservation selection does not remove the original required work or override a specialist restriction."))
    if policy.profile != "inventory":
        coverage.append(UISetting("surface", "Extended surface", config.surface_action,
            surface_work.describe(config, selected), "Choose action, area, cycle or time budget and minimum. Write erases data."))
    active = bool(ui.log and ui.log.active)
    return {
        "coverage": tuple(coverage),
        "behaviour": (
            UISetting("step", "Pause after stages", "on" if config.step else "off", "on" if config.step else "off"),
            UISetting("timing", "Timing / deadlines", "", "waits, polling and diagnostic limits"),
            UISetting("recovery", "Automatic investigation", config.recovery, config.recovery),
            UISetting("temperature", "Temperature safeguards", disk_health.temperature_setting(config), disk_health.temperature_setting(config))),
        "display": (
            UISetting("audit_output", "Display detail", config.audit_output, config.audit_output),
            UISetting("recording", "Activity log", config.log_level,
                      (config.log_level + ': ' + ui.log.path) if active else
                      (config.log_level + ' (opens at Start)' if config.log_level != "none" and getattr(config, "_defer_recording", False)
                       else 'none; internal Debug stays on'),
                      'Operator file level is independent. Changing an active projection creates a new segment; internal Debug remains on.'),
            UISetting("progress", "Progress display", config.progress, config.progress),
            UISetting("color", "Terminal colour", config.color, config.color),
            UISetting("input_mode", "Input mode", config.input_mode, config.input_mode),
            UISetting("report", "Qualification report", config.report_path or "off", config.report_path or "off; explicit retained-evidence export",
                      "An optional JSON file uses the same final assessment. It cannot recreate discarded native output or authorize a future run."),
            UISetting("inventory", "Startup inventory", config.inventory_mode,
                      "%s; %g s per route (%s)" % (config.inventory_mode, config.inventory_timeout, config.inventory_origin),
                      "Changes apply to a later invocation or drive selection; advisory listing does not authorize a target."),
            UISetting("log_history", "Activity-file history", config.log_history, config.log_history,
                      'Append retains all sampled states; display retains the settled logical terminal buffer. Both are append-only files.'),
            UISetting("directories", "Evidence destinations", "", "four independent paths",
                      "Directory preferences do not enable recording, move existing files or grant permission to write. Save preferences separately for future invocations.")),
    }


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
            actions=(terminal_ui.UIAction("0", "Back", "0"),) + tuple(terminal_ui.UIAction(str(index), row.label, str(index)) for index, row in enumerate(rows, 1)),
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
        previous_scope, previous_plan = settings_module.job_scope(config), plan_model.plan_fingerprint(device, config)
        key = row.key
        if key in settings_module.SETTING_BY_NAME:
            edit_setting(config, key, device, ui)
        elif key == "recording":
            journal_setup.enable_recording(config, device, ui, runner)
        elif key == "log_history":
            journal_setup.enable_recording(config, device, ui, runner, select_history=True)
        elif key == "report":
            reporting.choose_report_destination(config, device, ui, runner)
        elif key == "directories":
            settings_submenu(config, device, ui, parent + " > Evidence destinations", destinations.DIRECTORIES, parent)
        elif key == "inventory":
            settings_submenu(config, device, ui, parent + " > Startup inventory",
                             ("inventory_mode", "inventory_timeout", "inventory_argv"), parent)
        elif key == "discard":
            ui.text("Discard/TRIM tells an SSD that blocks are no longer needed. It is not a verification test or secure erase. Default off; if selected, it runs after verification under the current device and site requirements.")
            edit_boolean_setting(config, "discard", "Discard after testing", ui,
                help_text="yes sends discard/TRIM after verification and releases SSD blocks. It is not another verification test or secure erase. No leaves discard off.")
        elif key == "step":
            edit_boolean_setting(config, "step", "Pause after every completed stage", ui)
        elif key == "preservation":
            edit_preservation(device, config, ui)
        elif key == "timing":
            settings_submenu(config, device, ui, parent + " > Timing", (
                "timeout", "selftest_timeout", "poll_seconds", "heartbeat", "watch_seconds", "stall_seconds", "retries",
                "fault_rounds", "fault_write_rounds", "fault_incident_seconds", "fault_regions", "fault_total_seconds"), parent)
        elif key == "surface":
            surface_options(config, device, ui, parent)
        elif key == "steps":
            edit_steps(config, device, ui, parent)
        elif key == "read":
            if device.media == "ssd":
                settings_submenu(config, device, ui, parent + " > Full-read performance", ("read_engine", "read_depth", "read_engine_policy"), parent)
            else:
                changed = edit_boolean_setting(config, "full_read_required", "Require an additional full logical read", ui,
                    hint="The current procedure's required work stays required. This preference can add a complete read pass.")
                if changed and plan_model.derive_policy(device, config).profile == "hdd":
                    edit_boolean_setting(config, "full_compare", "Add full zero readback/comparison", ui)
        elif key == "temperature":
            changed = edit_setting(config, "max_temperature", device, ui)
            if changed and config.max_temperature != 0:
                edit_setting(config, "cooldown_seconds", device, ui)
        settings_module.validate_config(config, device)
        if key not in settings_module.SETTING_BY_NAME:
            invalidate_edited_approval(config, device, previous_scope, previous_plan, ui)


def settings_menu(config, device, ui, runner=None):
    """Three short groups and a visible Advanced view; no invisible indices."""
    focused = "0"
    while True:
        ui.section("Options")
        ui.menu_item(1, "Test coverage", "tests, ranges and required work")
        ui.menu_item(2, "Run behaviour", "pauses, timing and investigation")
        ui.menu_item(3, "Display and recording", "screen, input and evidence destinations")
        ui.menu_item("a", "Advanced", "individual steps and parameters")
        ui.menu_item(0, "Back to Review")
        choice = ui.question("Option group", "0", ("0", "1", "2", "3", "advanced"),
            actions=(terminal_ui.UIAction("0", "Back", "0"), terminal_ui.UIAction("1", "Test coverage", "1"), terminal_ui.UIAction("2", "Run behaviour", "2"),
                     terminal_ui.UIAction("3", "Display and recording", "3"), terminal_ui.UIAction("advanced", "Advanced", "a")),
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
    from . import startup_inventory
    return startup_inventory.selector_inventory(runner, ui)


def select_target(config, runner, ui):
    """Return a path plus the displayed snapshot row, if an index was used."""
    generation = 0

    def collect_rows():
        nonlocal generation
        generation += 1
        status = "observed"
        try:
            result = target_inventory(runner, ui)
        except (runtime_errors.Cancelled, runtime_errors.SupervisionError, runtime_errors.TargetStateStop,
                runtime_errors.AuthorityConflict):
            raise
        except (runtime_errors.CheckError, OSError, ValueError) as exc:
            from . import startup_inventory
            startup_inventory.check_session(runner, ui)
            ui.text(str(exc), role="warning")
            result, status = [], "unavailable"
        candidates = [row for row in result if row.get("eligible", True)]
        ui.event("selector.snapshot", {"generation": generation, "status": status, "rows": len(result),
                "eligible_rows": len(candidates), "authorization": False}, "debug")
        if len(candidates) != len(result):
            ui.text("%d candidate(s); %d mounted, protected, or uncertain entries excluded. Exact path checks remain available." %
                    (len(candidates), len(result) - len(candidates)), role="secondary")
        return candidates

    rows = collect_rows()
    filtered = rows
    page = 0
    page_size = 12
    while True:
        ui.section("Select the physical drive")
        ui.text("Match the physical label. The selected drive is checked again before approval.", role="secondary")
        pages = max(1, (len(filtered) + page_size - 1) // page_size)
        page = min(page, pages - 1)
        start = page * page_size
        shown = filtered[start:start + page_size]
        if pages > 1:
            ui.field("Page", "%d/%d | rows %d–%d of %d matches" %
                     (page + 1, pages, start + 1, start + len(shown), len(filtered)))
        for index, row in enumerate(shown, start + 1):
            ui.menu_item(index, row["path"] + " | " + (text_formatting.readable_bytes(row["size"]) if row["size"] else "capacity unknown"),
                         row["model"] + " | " + row["transport"] + " | " + (row["serial"] or row["wwn"] or "unknown"))
        if pages > 1:
            ui.text("Use next/prev to change page; only numbered rows on this page are selectable.")
        if not shown:
            ui.text("No matching list entries. Direct path or stable-identifier entry remains available.")
        ui.text("Number or path · ? help · Esc back", role="secondary")
        value = ui.question("Device", config.device,
            help_text="Enter a visible row number or an exact device/path such as sda or /dev/disk/by-id/.... filter TEXT narrows this snapshot; next/prev pages the matches; refresh obtains a new list. The program never infers the intended physical disk. q asks to quit.",
            validator=lambda text: text if text else (_ for _ in ()).throw(runtime_errors.CheckError("Enter an exact device name or a visible row number; no drive is guessed")))
        lowered = value.lower()
        if lowered.startswith("filter "):
            needle = lowered[7:].strip()
            filtered = [row for row in rows if needle in " ".join(str(row.get(key, "")) for key in ("path", "model", "serial", "wwn", "transport")).lower()]
            page = 0
            continue
        if lowered in ("next", "prev", "previous"):
            page = min(pages - 1, page + 1) if lowered == "next" else max(0, page - 1)
            continue
        if lowered in ("list", "all"):
            filtered = rows
            page = 0
            continue
        if lowered == "refresh":
            page = 0
            rows = filtered = collect_rows()
            continue
        if value.isdecimal():
            index = int(value) if len(value) <= 9 else 0
            if not start < index <= start + len(shown):
                ui.text("Choose a row number actually shown in this snapshot.")
                continue
            selected = copy.deepcopy(shown[index - start - 1])
            ui.event("selector.choice", {"generation": generation, "source": "displayed-row",
                "row": index, "path": selected["path"], "authorization": False,
                "requires_fresh_discovery": True}, "debug")
            return selected["path"], selected
        ui.event("selector.choice", {"generation": generation, "source": "direct-reference",
            "path": value, "authorization": False, "requires_fresh_discovery": True}, "debug")
        return value, None


def check_target_selection(device, selected):
    if not selected:
        return
    for key in ("model", "serial", "wwn", "size", "major_minor", "diskseq", "logical", "physical", "controller", "nsid"):
        expected = selected.get(key)
        if not expected:
            continue
        matches = (disk_health.identity_model_matches(device, expected, selected.get("serial", ""), selected.get("wwn", ""))
                   if key == "model" else getattr(device, key) == expected)
        if not matches:
            raise runtime_errors.IdentityConflict("Selected inventory row changed (%s). No work approved; refresh and select the physical drive again." % key)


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
                             actions=(terminal_ui.UIAction("0", "Back", "0"),) + tuple(terminal_ui.UIAction(str(index), label, str(index)) for index, (_key, label) in enumerate(rows, 1)),
                             show_choices=False, back_value="0")
        if choice == "0":
            return "back"
        action = rows[int(choice) - 1][0]
        if action == "plan":
            print_plan(device, config, policy, plan, ui)
            print_operation_details(device, config, policy, ui)
        elif action == "commands":
            print_command_detail(device, config, policy, plan, ui)
        elif action == "observations":
            ui.text("Previously collected observations; opening this view issues no device query.")
            print_device_card(device, ui)
            for key, label in (("path", "Exact path"), ("model", "Exact model"), ("serial", "Exact serial"), ("wwn", "Exact WWN")):
                value = getattr(device, key)
                if value:
                    ui.text(label + ":", role="strong")
                    ui.raw(text_formatting.safe_text(value) + "\n", category="display")
        else:
            return action


def audit_settings(config, device, probe, ui, *, collect_order=False, start_at="identity"):
    """A reversible sequence of editable inputs, without saved approval."""
    previous_scope = settings_module.job_scope(config)
    previous_identity = (config.expect_id, config.expect_serial, config.expect_model)
    previously_audited = config.audited
    step = start_at
    while True:
        if step == "identity":
            if ui.question("Does this model and serial match your drive", "no", ("yes", "no"),
                           hint="Check model and serial against the physical drive.",
                           help_text="Yes confirms the displayed physical identity. No or Back returns to Drive. No work starts.") != "yes":
                raise runtime_errors.Back()
            for attr, setting in (("serial", "expect_serial"), ("model", "expect_model"), ("vendor", "expect_vendor"),
                                  ("firmware", "expect_firmware"), ("protocol", "expect_protocol"), ("transport", "expect_transport"),
                                  ("media", "expect_media"), ("rpm", "expect_rpm"), ("logical", "expect_logical"),
                                  ("physical", "expect_physical"), ("size", "expect_size")):
                setattr(config, setting, getattr(device, attr))
            config.expect_id = device.unique_id()
            step = "brand"
        if step == "brand":
            try:
                config.brand = ui.question("Brand/OEM on the physical label", config.brand or disk_health.suggested_brand(device),
                    hint="Use the carrier/label brand; Enter keeps the detected value.",
                    help_text="Enter the carrier/label brand, e.g. Dell, HP/HPE, EMC or Sun. An Intel model sold by Dell can correctly have Dell here. This does not alter measured hardware identity.",
                    validator=lambda x: x if x and len(x) <= 2000 and not any(ord(c) < 32 for c in x) else (_ for _ in ()).throw(runtime_errors.CheckError("Enter a label brand or unknown")))
            except runtime_errors.Back:
                step = "identity"
                continue
            step = "order"
        if step == "order":
            if collect_order and config.log_level != "none":
                try:
                    journal_setup.collect_order_reference(config, device, ui, ask=True,
                        revisit=start_at == "order" or getattr(config, "_order_ref_prompted", False))
                except runtime_errors.Back:
                    step = "brand"
                    continue
            break
    if not config._retry_parent:
        config.profile = "auto"
    if settings_module.job_scope(config) != previous_scope or (previously_audited and previous_identity !=
                                              (config.expect_id, config.expect_serial, config.expect_model)):
        config.job_check = "unknown"
        config.allow_destructive = False
    if getattr(config, "advanced", False):
        config = settings_menu(config, device, ui)
    config.audited, config.interactive = True, True
    admission.expect_identity(device, config)
    settings_module.validate_config(config, device)
    return config
