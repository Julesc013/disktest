"""Scoped admission findings, target facts and exceptions."""
import copy
import dataclasses
import hashlib
import json
import math
import os
import pwd
import re
import time

from . import command_contracts
from . import command_output
from . import disk_health
from . import models
from . import operation_catalog
from . import runtime_errors
from . import text_formatting
from . import usage as usage_module
from . import version as version_module


def independent_diagnostic_target(device):
    """An observed Linux identity/instance and geometry, independent of health."""
    identity = device.kernel_identity
    serial = identity.get("serial") if isinstance(identity, dict) else None
    wwn = disk_health.normalized_wwn(identity.get("wwn")) if isinstance(identity, dict) else ""
    anchor = bool(serial and serial == device.serial or wwn and wwn == disk_health.normalized_wwn(device.wwn))
    geometry = device.block_geometry
    return bool(anchor and device.unique_id() and device.diskseq and device.major_minor
                and device.peripheral == "disk" and device.protocol in ("ata", "scsi", "nvme")
                and not disk_health.block_geometry_reason(device) and isinstance(geometry, dict)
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
                raise runtime_errors.CheckError("Fresh SMART response has an unknown command-set protocol")
            disk_health.validate_smart_binding(target, obj)
            binding_error = ""
        except runtime_errors.CheckError as exc:
            binding_error = str(exc)
        health = disk_health.decode_health(obj)
        running = disk_health.selftest_state(obj, target.protocol)[0]
    native = command_output.extract_smart_native(obj) if isinstance(obj, dict) else None
    lines = (native if native is not None else result.stdout).splitlines()
    # A reported numeric counter is an observation, not a newly emitted fault.
    lines = [line for line in lines if not re.fullmatch(r"\s*Non-medium error count\s*:\s*[0-9]+\s*", line, re.I)]
    classified = dataclasses.replace(result, stdout="\n".join(lines))
    diagnostics = command_output.smart_diagnostic_lines(obj, result) + result.stderr.splitlines()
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
            "failure_kind": command_contracts.command_failure_kind(classified), "binding_error": binding_error, "binding": binding,
            "health": copy.deepcopy(health),
            "invalid_health_fields": list(health.get("invalid", ())),
            "health_failures": disk_health.absolute_health(health)[0], "active_test": running is True}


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
            failures, warnings = disk_health.compare_health(left, right)
            existing = set(disk_health.compare_health(left, left)[1])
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
        failures, warnings = disk_health.compare_health(baseline, current[route])
        existing = set(disk_health.compare_health(baseline, baseline)[1])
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
        disk_health.validate_smart_binding(device, obj)
    except runtime_errors.CheckError:
        return {}
    running, _record, _summary = disk_health.selftest_state(obj, device.protocol)
    if running is True or (running is None and device.selftest_supported is not False):
        return {}
    health = disk_health.decode_health(obj)
    if (disk_health.absolute_health(health)[0] or health.get("invalid") or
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
            disk_health.validate_smart_binding(device, attempt.get("binding"))
        except runtime_errors.CheckError:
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
        if item.code not in ("H-HEALTH-EVIDENCE", operation_catalog.DIAGNOSTIC_EXCEPTION)]
    operations = operation_catalog.ACTIVE_OPERATIONS if device.diagnostic_gap["command_gap"] else operation_catalog.MUTATING_OPERATIONS + ("short", "long")
    causes = device.diagnostic_gap["issues"] + device.diagnostic_gap["diagnostics"]
    if device.diagnostic_gap["missing_overall_health"]:
        causes.append("current overall health is unavailable")
    message = "Required diagnostic evidence is incomplete: " + "; ".join(dict.fromkeys(causes))
    device.admission_findings.append(models.AdmissionFinding(operation_catalog.DIAGNOSTIC_EXCEPTION, "required-evidence", message,
        tuple(operations), False, True, "independently bound target and current activity; health remains unverified"))


def exception_operations(finding):
    return tuple(key for key in finding.operations if key in operation_catalog.HOST_TEST_OPERATIONS) if finding.code == operation_catalog.DIAGNOSTIC_EXCEPTION else finding.operations


def exception_risk(finding):
    if finding.code == operation_catalog.DIAGNOSTIC_EXCEPTION:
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
        return models.AdmissionFinding("N-MEDIA", "classification", reason, (), False)
    if reason == "Malformed or unresolved rotational speed":
        return models.AdmissionFinding("H-MEDIA", "classification", reason, operation_catalog.MUTATING_OPERATIONS, False)
    if reason.startswith(("NVMe self-test capability is unknown", "NVMe self-test capability could not be established")):
        return models.AdmissionFinding("H-SELFTEST-CAPABILITY", "capability", reason, ("short", "long"), False)
    if reason.startswith(("Current health assessment is unavailable or malformed",
                          "Required SMART evidence unresolved:", "Malformed grown-defect count",
                          "Health telemetry contains malformed or unavailable numeric fields",
                          "Malformed ATA health", "Malformed SCSI error counters:",
                          "Malformed SCSI uncorrected-error count", "Malformed NVMe health counter:",
                          "ATA health attribute lacks an exact numeric value")):
        return models.AdmissionFinding("H-HEALTH-EVIDENCE", "required-evidence", reason,
                                operation_catalog.MUTATING_OPERATIONS + ("short", "long"), False)
    if reason.startswith(("Current health failure requires diagnosis", "Current SMART attribute threshold failure")):
        return models.AdmissionFinding("H-DEVICE-HEALTH", "device-health", reason,
                                operation_catalog.MUTATING_OPERATIONS + ("short", "long"), False)
    if reason.startswith("SCSI idle state unresolved:"):
        return models.AdmissionFinding("H-IDLE", "current-activity", reason, operation_catalog.ACTIVE_OPERATIONS, True)
    if reason.startswith("Security configuration unresolved:"):
        return models.AdmissionFinding("H-SECURITY-EVIDENCE", "security", reason, operation_catalog.MUTATING_OPERATIONS, False)
    if reason.startswith("Security configuration locked:"):
        return models.AdmissionFinding("H-SECURITY-LOCKED", "security", reason, operation_catalog.ACTIVE_OPERATIONS, True)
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
        values.append(_scoped_legacy_reason(reason) or models.AdmissionFinding(
            "H-SAFETY-" + hashlib.sha256(reason.encode("utf-8")).hexdigest()[:10],
            "safety", reason, operation_catalog.ACTIVE_OPERATIONS, True))
    if device.mounts or device.holders or any(c.mounts or c.holders for c in device.children):
        values.append(models.AdmissionFinding("H-ACTIVE-USE", "ownership", "Mounted or held target/child storage", operation_catalog.ACTIVE_OPERATIONS))
    if device.aliases:
        values.append(models.AdmissionFinding("H-MULTIPATH", "ownership", "Multiple access paths require external ownership coordination", operation_catalog.ACTIVE_OPERATIONS))
    if device.storage_signatures:
        kinds = {record.get("type", "").lower() for record in device.storage_signatures}
        encrypted = bool(kinds & {"crypto_luks", "bitlocker", "bitlocker_volume", "luks"})
        if encrypted:
            values.append(models.AdmissionFinding("H-ENCRYPTED-LAYOUT", "preservation",
                "Existing encryption-container metadata is preserved; only nonmutating reads and diagnostics are permitted",
                operation_catalog.MUTATING_OPERATIONS, True, False, "current signature probe"))
        member = {"btrfs", "zfs_member", "lvm1_member", "lvm2_member", "bcache", "bcachefs",
                  "ceph_bluestore", "drbd", "vdo", "vmfs", "vmfs_volume_member", "mpath_member"}
        if not encrypted and any(kind in member or kind.endswith("_raid_member") for kind in kinds):
            values.append(models.AdmissionFinding("H-INACTIVE-LAYOUT", "existing-layout",
                "Existing storage-member metadata may belong to retained data or an offline array; preserve it unless its destruction is explicitly authorized",
                operation_catalog.MUTATING_OPERATIONS, False, True, "current signature probe; current-use gates remain mandatory"))
    unique = {}
    for item in values:
        unique[(item.code, item.message)] = item
    return list(unique.values())


def _exception_binding(device, config):
    """Session exception binds immutable target and material plan inputs."""
    material = {"version": version_module.VERSION, "identity": device.identity(), "policy": config.policy_digest,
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
    if (not device.unique_id() or not device.diskseq or disk_health.block_geometry_reason(device)
            or any(f.hard and set(operation_catalog.ACTIVE_OPERATIONS) <= set(f.operations) for f in findings)
            or disk_health.brand_flags(device, config.brand) & {"emc", "sun"}):
        return []
    return [item for item in findings if item.code in ("H-INACTIVE-LAYOUT", operation_catalog.DIAGNOSTIC_EXCEPTION)
            and item.waivable and not item.hard and
            (item.code != operation_catalog.DIAGNOSTIC_EXCEPTION or bool(device.diagnostic_gap) and
             independent_diagnostic_target(device) and device.selftest_active is not True and
             (device.selftest_active is False or device.selftest_supported is False) and
             not disk_health.absolute_health(device.health)[0])]


def validate_exception(device, config, finding, now=None):
    """An attestation grants only its listed effect, never missing evidence."""
    if finding.hard or not finding.waivable or finding.code not in ("H-INACTIVE-LAYOUT", operation_catalog.DIAGNOSTIC_EXCEPTION):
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
                and (finding.code != operation_catalog.DIAGNOSTIC_EXCEPTION or not diagnostic_health_continuity(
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
        raise runtime_errors.CheckError("No eligible exception for %s; hard safety, ownership, encryption and OEM restrictions cannot be bypassed" % code)
    if confirmation_method not in ("typed", "yes-no"):
        raise runtime_errors.CheckError("Unknown exception confirmation method")
    if confirmation_method == "yes-no":
        if confirmation != "yes":
            raise runtime_errors.CheckError("The displayed scoped changes require an explicit yes; Enter/default is no")
        # This records the actual interaction, never a fabricated typed target
        # or company authority reference. Target and evidence bind separately.
        reference, reason = "current interactive session", text_formatting.safe_text(candidates[code].message)[:240]
    for label, value in (("reference", reference), ("reason", reason)):
        if not isinstance(value, str) or not value.strip() or len(value) > 240 or any(not c.isprintable() for c in value):
            raise runtime_errors.CheckError("Exception %s must be a nonempty printable value of at most 240 characters" % label)
    reference, reason = reference.strip(), reason.strip()
    if confirmed_risk is not True:
        raise runtime_errors.CheckError("The specific exception risk must be explicitly acknowledged; Enter/default is no")
    expected = (device.serial or device.wwn) + " " + reference
    if confirmation_method == "typed" and (not isinstance(confirmation, str) or confirmation != expected):
        raise runtime_errors.CheckError("CLI confirmation must exactly match the verified target serial/WWN followed by the authority reference")
    now = time.time() if now is None else now
    if type(now) not in (int, float) or not math.isfinite(now) or now < 0:
        raise runtime_errors.CheckError("Cannot establish exception lifetime")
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
    if code == operation_catalog.DIAGNOSTIC_EXCEPTION:
        record["diagnostic_health"] = copy.deepcopy(device.diagnostic_health)
    config.exceptions = [old for old in config.exceptions if isinstance(old, dict) and old.get("code") != code] + [record]
    config.approved_plan_digest = ""  # The reviewed plan must still be bound before execution.
    config._exception_activation = {}
    return dict(record)


def record_usage_evidence(device, code, state, detail, source="Linux discovery", endpoint="", role=""):
    """Keep the independent restrictive gate and its typed presentation witness."""
    device.reasons.append(detail)
    device.usage_evidence.append(usage_module.UsageEvidence(code, state, detail, source, endpoint, role))


def target_facts(device):
    """One detached explanation for cards, plans, reports and CLI output."""
    return usage_module.assess_usage(device, admission_findings(device)), usage_module.summarize_layout(device)


def expect_identity(device, config):
    for setting, observed in ((config.expect_serial, device.serial), (config.expect_id, device.unique_id()),
                              (config.expect_model, device.model), (config.expect_protocol, device.protocol),
                              (config.expect_transport, device.transport), (config.expect_media, device.media),
                              (config.expect_vendor, device.vendor), (config.expect_firmware, device.firmware)) :
        if setting and setting != observed:
            raise runtime_errors.IdentityConflict("Audited expectation %r contradicts observed %r; no active testing authorized" % (setting, observed))
    for name, setting, observed in (("RPM", config.expect_rpm, device.rpm),
                                    ("logical sector", config.expect_logical, device.logical),
                                    ("physical sector", config.expect_physical, device.physical),
                                    ("capacity", config.expect_size, device.size)):
        if setting is not None and setting != observed:
            raise runtime_errors.IdentityConflict("Audited %s %r contradicts observed %r" % (name, setting, observed))
