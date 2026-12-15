"""Versioned saved settings and recovery records for fresh runs."""
import argparse
import copy
import dataclasses
import errno
import hashlib
import json
import math
import os
import re
import stat
import time
from pathlib import Path

from . import disk_health
from . import log_backing
from . import models
from . import operation_catalog
from . import plan_model, surface_work
from . import runtime_errors
from . import security as security_module
from . import settings as settings_module
from . import text_formatting
from . import value_parsing
from . import version as version_module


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


# Frozen run-selection schema, independent of the live preference registry.
# Startup-only settings have already taken effect before a recovery review
# and are deliberately not serialized or reapplied by a saved run.
RECOVERY_RC_SETTINGS = RECOVERY_085_SETTINGS | frozenset(("input_mode",))


RECOVERY_VERSION_SEMANTICS = {
    "0.8.5": "settings-085",
    "0.9.0-rc.1": "settings-rc1-rc2",
    "0.9.0-rc.2": "settings-rc1-rc2",
    "0.9.0-rc.3": "settings-rc3",
    "0.9.0-rc.4": "settings-rc3",
    "0.9.0-rc.5": "settings-rc3",
    "0.9.0-rc.6": "settings-rc3",
    "0.9.0-rc.7": "settings-rc3",
    "0.9.0-rc.8": "settings-rc3",
    "0.9.0-rc.9": "settings-rc3",
    "0.9.0-rc.10": "settings-rc3",
    "0.9.0-rc.11": "settings-rc3",
    "0.9.0-rc.12": "settings-rc3",
    "0.9.0": "settings-rc3",
    "1.0.0": "settings-rc3",
}


# Explicit reviewed reader/source pairs. Unknown versions are not assumed
# compatible merely because a release string has the same prefix or shape.
RECOVERY_COMPATIBILITY = {
    "0.8.5": frozenset(("0.8.5",)),
    "0.9.0-rc.1": frozenset(("0.8.5", "0.9.0-rc.1")),
    "0.9.0-rc.2": frozenset(("0.8.5", "0.9.0-rc.1", "0.9.0-rc.2")),
    "0.9.0-rc.3": frozenset(("0.8.5", "0.9.0-rc.1", "0.9.0-rc.2", "0.9.0-rc.3")),
    "0.9.0-rc.4": frozenset(("0.8.5", "0.9.0-rc.1", "0.9.0-rc.2", "0.9.0-rc.3", "0.9.0-rc.4")),
    "0.9.0-rc.5": frozenset(("0.8.5", "0.9.0-rc.1", "0.9.0-rc.2", "0.9.0-rc.3", "0.9.0-rc.4", "0.9.0-rc.5")),
    "0.9.0-rc.6": frozenset(("0.8.5", "0.9.0-rc.1", "0.9.0-rc.2", "0.9.0-rc.3", "0.9.0-rc.4", "0.9.0-rc.5", "0.9.0-rc.6")),
    # The unpublished RC8 working name was folded into final RC7 with the same settings schema.
    "0.9.0-rc.7": frozenset(("0.8.5", "0.9.0-rc.1", "0.9.0-rc.2", "0.9.0-rc.3", "0.9.0-rc.4", "0.9.0-rc.5", "0.9.0-rc.6", "0.9.0-rc.7", "0.9.0-rc.8")),
    "0.9.0-rc.8": frozenset(("0.8.5", "0.9.0-rc.1", "0.9.0-rc.2", "0.9.0-rc.3", "0.9.0-rc.4", "0.9.0-rc.5", "0.9.0-rc.6", "0.9.0-rc.7", "0.9.0-rc.8")),
    "0.9.0-rc.9": frozenset(("0.8.5", "0.9.0-rc.1", "0.9.0-rc.2", "0.9.0-rc.3", "0.9.0-rc.4", "0.9.0-rc.5", "0.9.0-rc.6", "0.9.0-rc.7", "0.9.0-rc.8", "0.9.0-rc.9")),
    "0.9.0-rc.10": frozenset(("0.8.5", "0.9.0-rc.1", "0.9.0-rc.2", "0.9.0-rc.3", "0.9.0-rc.4", "0.9.0-rc.5", "0.9.0-rc.6", "0.9.0-rc.7", "0.9.0-rc.8", "0.9.0-rc.9", "0.9.0-rc.10")),
    "0.9.0-rc.11": frozenset(("0.8.5", "0.9.0-rc.1", "0.9.0-rc.2", "0.9.0-rc.3", "0.9.0-rc.4", "0.9.0-rc.5", "0.9.0-rc.6", "0.9.0-rc.7", "0.9.0-rc.8", "0.9.0-rc.9", "0.9.0-rc.10", "0.9.0-rc.11")),
    "0.9.0-rc.12": frozenset(("0.8.5", "0.9.0-rc.1", "0.9.0-rc.2", "0.9.0-rc.3", "0.9.0-rc.4", "0.9.0-rc.5", "0.9.0-rc.6", "0.9.0-rc.7", "0.9.0-rc.8", "0.9.0-rc.9", "0.9.0-rc.10", "0.9.0-rc.11", "0.9.0-rc.12")),
    "0.9.0": frozenset(("0.8.5", "0.9.0-rc.1", "0.9.0-rc.2", "0.9.0-rc.3", "0.9.0-rc.4", "0.9.0-rc.5", "0.9.0-rc.6", "0.9.0-rc.7", "0.9.0-rc.8", "0.9.0-rc.9", "0.9.0-rc.10", "0.9.0-rc.11", "0.9.0-rc.12", "0.9.0")),
    "1.0.0": frozenset(("0.8.5", "0.9.0-rc.1", "0.9.0-rc.2", "0.9.0-rc.3", "0.9.0-rc.4", "0.9.0-rc.5", "0.9.0-rc.6", "0.9.0-rc.7", "0.9.0-rc.8", "0.9.0-rc.9", "0.9.0-rc.10", "0.9.0-rc.11", "0.9.0-rc.12", "0.9.0", "1.0.0")),
}


# Preservation and strict-backend selections share one reviewed producer set
# for both serialization and parsing. A new release still needs explicit review.
RECOVERY_SELECTION_EXTENSION_VERSIONS = frozenset(("0.9.0-rc.5", "0.9.0-rc.6", "0.9.0-rc.7", "0.9.0-rc.8", "0.9.0-rc.9", "0.9.0-rc.10", "0.9.0-rc.11", "0.9.0-rc.12", "0.9.0", "1.0.0"))
FAULT_LIMIT_VERSIONS = frozenset(("0.9.0-rc.10", "0.9.0-rc.11", "0.9.0-rc.12", "0.9.0", "1.0.0"))
FAULT_LIMIT_FIELDS = ("fault_rounds", "fault_write_rounds", "fault_incident_seconds", "fault_regions", "fault_total_seconds")
REPEAT_POLICY_VERSIONS = frozenset(("0.9.0-rc.7", "0.9.0-rc.8", "0.9.0-rc.9", "0.9.0-rc.10", "0.9.0-rc.11", "0.9.0-rc.12", "0.9.0", "1.0.0"))


def recovery_settings_semantics(program_version, reader_version=None):
    reader_version = version_module.VERSION if reader_version is None else reader_version
    if program_version not in RECOVERY_COMPATIBILITY.get(reader_version, ()):
        raise runtime_errors.CheckError("Recovery settings from DiskTest %s are not supported by %s; keep the old evidence and select settings afresh" %
                         (text_formatting.safe_text(str(program_version)), reader_version))
    return RECOVERY_VERSION_SEMANTICS[program_version]


def recovery_identity(device):
    """Stable drive/namespace facts; a new path or diskseq is freshly audited."""
    if (not device.unique_id() or not device.model or
            any(type(value) is not int or value <= 0 for value in
                (device.size, device.logical, device.physical))):
        raise runtime_errors.CheckError("Recovery needs a unique observed drive and complete geometry")
    facts = {name: getattr(device, name) for name in
             ("serial", "model", "wwn", "firmware", "protocol", "media", "nsid",
              "size", "logical", "physical")}
    facts["protection"] = {name: device.protection.get(name) for name in
                           ("type", "bytes_per_logical_block", "kernel")}
    facts["security"] = security_module.security_fingerprint(device.security)
    # JSON normalization makes tuples identical before and after file storage.
    return json.loads(json.dumps(facts, sort_keys=True, allow_nan=False))


SURFACE_SETTINGS_VERSIONS = frozenset(("0.9.0-rc.11", "0.9.0-rc.12", "0.9.0", "1.0.0"))


def recovery_settings(config):
    """Allowlisted selections only; paths, policy and attestations stay fresh."""
    values = {name: getattr(config, name) for name in RECOVERY_RC_SETTINGS}
    values["max_temperature"] = disk_health.temperature_setting(config)
    values.update({name: getattr(config, name) for name in RECOVERY_BOOLEAN_SETTINGS})
    result = {"values": values, "step_overrides": copy.deepcopy(config.step_overrides),
              "step_parameters": copy.deepcopy(config.step_parameters), "log_semantics_revision": 2}
    if version_module.VERSION in REPEAT_POLICY_VERSIONS:
        result["recovery_semantics_revision"] = 2
    extensions = {}
    if config.preserve_data:
        extensions["preserve_data"] = True
    if config.read_engine_policy == "strict":
        extensions["read_engine_policy"] = "strict"
    if version_module.VERSION in FAULT_LIMIT_VERSIONS:
        defaults = models.Config()
        selected_limits = {name: getattr(config, name) for name in FAULT_LIMIT_FIELDS}
        if any(value != getattr(defaults, name) or name in config._selection_origins
               for name, value in selected_limits.items()):
            result["fault_limits"] = selected_limits
    if version_module.VERSION in SURFACE_SETTINGS_VERSIONS:
        defaults = models.Config()
        if any(getattr(config, key) != getattr(defaults, key) for key in surface_work.FIELDS):
            result["surface"] = {key: getattr(config, key) for key in surface_work.FIELDS}
    if extensions and version_module.VERSION in RECOVERY_SELECTION_EXTENSION_VERSIONS:
        result["selection_extensions"] = extensions
    return result


def _validated_recovery_settings(settings, program_version=None):
    program_version = version_module.VERSION if program_version is None else program_version
    semantics = recovery_settings_semantics(program_version)
    required = {"values", "step_overrides", "step_parameters"}
    if not isinstance(settings, dict) or not required <= set(settings) or set(settings) - required - {"log_semantics_revision", "selection_extensions", "recovery_semantics_revision", "fault_limits", "surface"}:
        raise runtime_errors.CheckError("Recovery settings have an unsupported shape")
    extension = settings.get("selection_extensions", {})
    if "selection_extensions" in settings and (program_version not in RECOVERY_SELECTION_EXTENSION_VERSIONS
            or not isinstance(extension, dict) or not extension or set(extension) - {"preserve_data", "read_engine_policy"}
            or ("preserve_data" in extension and extension["preserve_data"] is not True)
            or ("read_engine_policy" in extension and extension["read_engine_policy"] != "strict")):
        raise runtime_errors.CheckError("Recovery selection extension is unsupported or malformed")
    log_revision = settings.get('log_semantics_revision', 1)
    if type(log_revision) is not int or log_revision not in (1, 2):
        raise runtime_errors.CheckError('Recovery logging semantics revision is unsupported')
    repeat_revision = settings.get('recovery_semantics_revision', 1)
    if type(repeat_revision) is not int or repeat_revision not in (1, 2):
        raise runtime_errors.CheckError('Recovery repeat policy revision is unsupported')
    values, overrides, parameters = (settings[name] for name in
                                     ("values", "step_overrides", "step_parameters"))
    legacy = semantics == "settings-085" and program_version != version_module.VERSION
    allowed = (RECOVERY_085_SETTINGS if legacy else RECOVERY_RC_SETTINGS) | frozenset(RECOVERY_BOOLEAN_SETTINGS)
    if not isinstance(values, dict) or set(values) != allowed:
        raise runtime_errors.CheckError("Recovery contains missing, unknown or authority settings")
    parsed = {}
    for name, value in values.items():
        if log_revision == 1 and name in ('audit_output', 'log_level') and isinstance(value, str):
            value = {'readable': 'concise', 'native': 'verbose', 'compact': 'concise', 'full': 'debug'}.get(value, value)
        if name in RECOVERY_BOOLEAN_SETTINGS:
            if type(value) is not bool:
                raise runtime_errors.CheckError("Recovery Boolean setting is malformed: " + name)
            parsed[name] = value
        else:
            parsed[name] = settings_module.setting_value(name, value)
    if legacy and "input_mode" in settings_module.SETTING_BY_NAME:
        parsed["input_mode"] = "auto"
    if (version_module.VERSION in REPEAT_POLICY_VERSIONS and
            (repeat_revision == 1 or program_version not in REPEAT_POLICY_VERSIONS) and parsed['retries'] == 0):
        parsed['recovery'] = 'stop'
    parsed.update(extension)
    if "surface" in settings:
        target = settings["surface"]
        if (program_version not in SURFACE_SETTINGS_VERSIONS or not isinstance(target, dict)
                or set(target) != set(surface_work.FIELDS)):
            raise runtime_errors.CheckError("Unsupported or incomplete surface settings")
        for key, value in target.items():
            settings_module.validate_setting_canonical(key, value)
        parsed.update(target)
    if "fault_limits" in settings:
        limits = settings["fault_limits"]
        if (program_version not in FAULT_LIMIT_VERSIONS or not isinstance(limits, dict)
                or set(limits) != set(FAULT_LIMIT_FIELDS) or any(type(v) is not int for v in limits.values())):
            raise runtime_errors.CheckError("Recovery fault-limit selection is malformed or unsupported")
        parsed.update({name: settings_module.setting_value(name, value) for name, value in limits.items()})
    if not isinstance(overrides, dict) or not isinstance(parameters, dict):
        raise runtime_errors.CheckError("Recovery step selections must be mappings")
    selected, local = {}, {}
    for key, value in overrides.items():
        if not isinstance(key, str) or not isinstance(value, str):
            raise runtime_errors.CheckError("Recovery step selection is malformed")
        name, choice = settings_module.parse_step_selection(key + "=" + value)
        selected[name] = choice
    for key, fields in parameters.items():
        if key not in operation_catalog.OPERATION_BY_KEY or not isinstance(fields, dict):
            raise runtime_errors.CheckError("Recovery has an unknown operation")
        local[key] = {}
        for name, value in fields.items():
            if name not in operation_catalog.OPERATION_BY_KEY[key].parameters:
                raise runtime_errors.CheckError("Recovery has an unsupported operation parameter")
            local[key][name] = settings_module.parameter_value(name, value)
    candidate = dataclasses.replace(models.Config(), **parsed, step_overrides=selected,
                                    step_parameters=local)
    settings_module.validate_config(candidate)
    for key in local:
        settings_module.validate_config(settings_module.step_config(candidate, key))
    return parsed, selected, local


def _validate_recovery_payload(record, device, now=None):
    fields = {"schema_version", "document_type", "program_version", "run_id",
              "started_unix", "updated_unix", "identity", "settings", "policy_digest",
              "status", "stage", "stages", "plan_keys", "summary", "log"}
    if not isinstance(record, dict) or set(record) != fields:
        raise runtime_errors.CheckError("Recovery record has missing or unknown fields")
    if (type(record["schema_version"]) is not int or record["schema_version"] != 1
            or record["document_type"] != "disktest-settings-recovery"):
        raise runtime_errors.CheckError("Unsupported recovery record format")
    if (not isinstance(record["program_version"], str) or
            not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+(?:-[0-9A-Za-z.-]+)?", record["program_version"])
            or not isinstance(record["run_id"], str) or not re.fullmatch(r"[0-9a-f]{32}", record["run_id"])):
        raise runtime_errors.CheckError("Recovery record version or session identity is malformed")
    current = time.time() if now is None else now
    times = (record["started_unix"], record["updated_unix"], current)
    if (any(type(value) not in (int, float) or not math.isfinite(value) or value < 0 for value in times)
            or not record["started_unix"] <= record["updated_unix"] <= current):
        raise runtime_errors.CheckError("Recovery record timestamps are invalid or in the future")
    if (not isinstance(record["identity"], dict) or
            json.dumps(record["identity"], sort_keys=True, allow_nan=False) !=
            json.dumps(recovery_identity(device), sort_keys=True, allow_nan=False)):
        raise runtime_errors.IdentityConflict("Recovery record belongs to different drive, geometry, protection or security observations")
    if not isinstance(record["status"], str) or record["status"] not in ("running", "interrupted", "stopped", "finished"):
        raise runtime_errors.CheckError("Recovery run status is malformed")
    if not isinstance(record["stage"], str) or record["stage"] and record["stage"] not in operation_catalog.OPERATION_BY_KEY:
        raise runtime_errors.CheckError("Recovery active stage is unknown")
    plan = record["plan_keys"]
    if (not isinstance(plan, list) or len(plan) > len(operation_catalog.OPERATIONS)
            or any(not isinstance(key, str) or key not in operation_catalog.OPERATION_BY_KEY for key in plan)
            or len(set(plan)) != len(plan) or record["stage"] and record["stage"] not in plan):
        raise runtime_errors.CheckError("Recovery recorded plan is malformed")
    stages = record["stages"]
    if not isinstance(stages, list) or len(stages) > len(operation_catalog.OPERATIONS):
        raise runtime_errors.CheckError("Recovery stage history exceeds its bound")
    seen = set()
    statuses = ("COMPLETE", "LIMITED", "SKIPPED", "UNAVAILABLE", "NOT RUN", "NOT NEEDED", "STOPPED", "INTERRUPTED")
    if record["program_version"] in SURFACE_SETTINGS_VERSIONS:
        statuses += ("SAMPLED", "SHORTENED")
    for row in stages:
        if (not isinstance(row, dict) or set(row) != {"key", "status", "elapsed"}
                or not isinstance(row["key"], str) or row["key"] not in plan or row["key"] in seen
                or row["status"] not in statuses
                or row["status"] in ("SAMPLED", "SHORTENED") and row["key"] not in surface_work.STAGES
                or type(row["elapsed"]) not in (int, float) or not math.isfinite(row["elapsed"])
                or not 0 <= row["elapsed"] <= 366 * 24 * 3600):
            raise runtime_errors.CheckError("Recovery stage history is malformed")
        seen.add(row["key"])
    summary = record["summary"]
    if (not isinstance(summary, dict) or set(summary) != {"verdict", "message", "partial_io_unknown", "mutation_attempted"}
            or any(type(summary[name]) is not bool for name in ("partial_io_unknown", "mutation_attempted"))
            or any(not isinstance(summary[name], str) or len(summary[name]) > 1024
                   or any(not char.isprintable() for char in summary[name]) for name in ("verdict", "message"))):
        raise runtime_errors.CheckError("Recovery summary is malformed")
    log = record["log"]
    if (not isinstance(log, dict) or set(log) != {"name", "bytes_synced"}
            or not isinstance(log["name"], str) or not log["name"] or log["name"] in (".", "..")
            or "/" in log["name"] or "\\" in log["name"] or len(log["name"]) > 255
            or any(not char.isprintable() for char in log["name"])
            or type(log["bytes_synced"]) is not int or not 0 <= log["bytes_synced"] <= 2 ** 63 - 1):
        raise runtime_errors.CheckError("Recovery log reference is malformed")
    if (not isinstance(record["policy_digest"], str) or
            record["policy_digest"] and not re.fullmatch(r"[0-9a-f]{64}", record["policy_digest"])):
        raise runtime_errors.CheckError("Recovery policy observation is malformed")
    _validated_recovery_settings(record["settings"], record["program_version"])
    return copy.deepcopy(record)


def parse_recovery_record(raw, device, now=None):
    """Bounded strict data parsing; the checksum detects corruption, not authority."""
    if not isinstance(raw, bytes) or not raw or len(raw) > RECOVERY_MAX_BYTES:
        raise runtime_errors.CheckError("Recovery record must be nonempty JSON of at most 64KiB")
    try:
        envelope = value_parsing.strict_json_loads(raw.decode("utf-8", "strict"))
        if not isinstance(envelope, dict) or set(envelope) != {"record", "sha256"}:
            raise runtime_errors.CheckError("Recovery envelope is malformed")
        canonical = json.dumps(envelope["record"], sort_keys=True, separators=(",", ":"),
                               ensure_ascii=True, allow_nan=False).encode("ascii")
        if envelope["sha256"] != hashlib.sha256(canonical).hexdigest():
            raise runtime_errors.CheckError("Recovery record checksum does not match")
        return _validate_recovery_payload(envelope["record"], device, now)
    except (UnicodeError, ValueError, TypeError, RecursionError, argparse.ArgumentTypeError) as exc:
        raise runtime_errors.CheckError("Cannot read recovery record: " + str(exc)) from exc


def restore_recovery_settings(config, device, record):
    """Restore selections transactionally; a new run starts with no old authority."""
    record = _validate_recovery_payload(record, device)
    if record["policy_digest"] != config.policy_digest:
        raise runtime_errors.CheckError("Recovery policy differs from the currently loaded policy; select settings afresh")
    values, overrides, parameters = _validated_recovery_settings(record["settings"], record["program_version"])
    adopted = set(values)
    # The invocation display transport is already selected before recovery.
    # Old target settings may not turn its live control stream into JSONL.
    values['audit_output'] = config.audit_output
    adopted.discard('audit_output')
    # The established invocation sink is an explicit current choice. Restoring
    # old target settings cannot silently change its projection or enablement.
    if config.log_setup_done:
        values['log_level'] = config.log_level
        adopted.discard('log_level')
    # Restore only into holes. Current selections include explicit defaults
    # and zeroes. An old local override cannot bypass a fresh global choice.
    current = {name for name, origin in config._selection_origins.items()
               if origin in ("invocation", "editor", "preferences")}
    if config.self_test_origin in ("invocation", "editor"):
        current.add("self_test")
    restrictions = {"full_read_required", "full_compare", "preserve_data", "read_engine_policy"}
    if "surface_action" in current and config.surface_action == "smart-long" and overrides.get("long") == "off":
        overrides.pop("long")
    replaces_firmware = ("step.long" in current and config.step_overrides.get("long") == "off"
                         and values.get("surface_action") == "smart-long")
    if (replaces_firmware or current.intersection(surface_work.FIELDS)
            or any("step." + k in current for k in surface_work.STAGES)):
        for stage in surface_work.STAGES:
            overrides.pop(stage, None)
        # One current choice selects the new workload as a whole. Do not
        # splice a previously destructive action into a fresh area or budget.
        for name in surface_work.FIELDS:
            values.pop(name, None)
            adopted.discard(name)
    if config.surface_minimum == "full":
        values["surface_minimum"] = "full"
        adopted.discard("surface_minimum")
    for name in current.intersection(values) - restrictions:
        values[name] = getattr(config, name)
        adopted.discard(name)
    for key in set(overrides) | set(config.step_overrides):
        if "step." + key in current:
            overrides.pop(key, None)
            if key in config.step_overrides:
                overrides[key] = config.step_overrides[key]
    for key in set(parameters) | set(config.step_parameters):
        local = parameters.setdefault(key, {})
        fresh = config.step_parameters.get(key, {})
        for name in set(local) | set(fresh):
            field = "step." + key + "." + name
            if field in current or name in current:
                local.pop(name, None)
            if field in current and name in fresh:
                local[name] = fresh[name]
        if not local:
            del parameters[key]
    # New invocation requirements cannot be weakened by an earlier selection.
    for name in ("full_read_required", "full_compare"):
        if getattr(config, name):
            adopted.discard(name)
        values[name] = bool(values[name] or getattr(config, name))
    if config.preserve_data:
        adopted.discard("preserve_data")
    if config.read_engine_policy == "strict":
        adopted.discard("read_engine_policy")
    values["preserve_data"] = bool(values.get("preserve_data", False) or config.preserve_data)
    values["read_engine_policy"] = ("strict" if config.read_engine_policy == "strict" or
                                    values.get("read_engine_policy") == "strict" else "preferred")
    # Reusing a saved value is a new current selection. Older records do not
    # establish whether their short value was a default or an explicit request.
    step_fields = {"step." + key for key in overrides}
    step_fields.update("step." + key + "." + name for key, fields in parameters.items() for name in fields)
    candidate = dataclasses.replace(config, **values, self_test_origin=(
        config.self_test_origin if "self_test" in current else "restored"), step_overrides=overrides,
        step_parameters=parameters, yes=False, audited=False, job_check="unknown",
        allow_destructive=False, approved_plan_digest="", exceptions=[],
        _exception_activation={}, accept_optional_smart_gap=False, remove="none",
        hotplug_confirmed=False, slot="", order_reviewed="unknown", part_match="unknown",
        system_match="unknown", command_backends={}, tool_features={}, tool_snapshot=None,
        _classification_review={}, _selection_origins={name: origin for name, origin in config._selection_origins.items()
                                                      if not name.startswith("step.") or name in current & step_fields})
    for name in sorted(adopted):
        settings_module.record_origin(candidate, name, "restored")
    if 'log_level' in adopted:
        candidate.log_origin = "restored selection; earlier origin unavailable"
    for key in overrides:
        if "step." + key not in current:
            settings_module.record_origin(candidate, "step." + key, "restored")
    for key, fields in parameters.items():
        for name in fields:
            field = "step." + key + "." + name
            if field not in current:
                settings_module.record_origin(candidate, field, "restored")
    settings_module.validate_config(candidate, device)
    for key in candidate.step_parameters:
        settings_module.validate_config(settings_module.step_config(candidate, key), device)
    return candidate


def _recovery_open_directory(directory, device, simulated):
    """Hold every path component without following links, then check backing."""
    path = os.path.abspath(os.path.expanduser(os.fspath(directory)))
    if not isinstance(path, str) or any(not char.isprintable() for char in path):
        raise runtime_errors.CheckError("Recovery directory must be a path without controls")
    descriptor = os.open(os.sep, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    try:
        for component in Path(path).parts[1:]:
            child = os.open(component, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW |
                            os.O_CLOEXEC, dir_fd=descriptor)
            os.close(descriptor)
            descriptor = child
        status = os.fstat(descriptor)
        if log_backing.log_directory_guard(descriptor, status, device, simulated=simulated) is False:
            raise runtime_errors.CheckError("Recovery directory is not separate from the target")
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
            raise runtime_errors.CheckError("Recovery file must be an owned private regular file, one link, at most 64KiB")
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
            raise runtime_errors.CheckError("Recovery file changed while being read")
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
        raise runtime_errors.CheckError("Cannot establish recovery record age")
    if explicit_path:
        path = os.path.abspath(os.path.expanduser(os.fspath(explicit_path)))
        directory, explicit_name = str(Path(path).parent), Path(path).name
    else:
        explicit_name = ""

    def inspect():
        descriptor = None
        try:
            descriptor, path, parent = _recovery_open_directory(directory, device, runner.simulated)
            owner = log_backing.verified_log_owner(parent)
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
                except runtime_errors.Cancelled:
                    raise
                except runtime_errors.IdentityConflict:
                    if explicit_name:
                        raise
                    continue
                except (runtime_errors.CheckError, OSError, ValueError, TypeError, argparse.ArgumentTypeError) as exc:
                    if explicit_name:
                        raise
                    if len(result["warnings"]) < 8:
                        result["warnings"].append(text_formatting.safe_text(name + ": " + str(exc))[:240])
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
        except runtime_errors.Cancelled:
            raise
        except (runtime_errors.CheckError, OSError, ValueError, TypeError, argparse.ArgumentTypeError) as exc:
            return {"error": text_formatting.safe_text(str(exc))[:1024]}
        finally:
            if descriptor is not None:
                os.close(descriptor)
    # A supervisor exception propagates; it is not downgraded to an optional
    # journal error while an owned worker or existing output failure is active.
    if getattr(runner, "blocked_reason", "") or runner.ui.output_failed or runner.ui.log_failed:
        raise runtime_errors.CheckError("Recovery discovery cannot bypass failed command/output supervision")
    result = runner.local_io("Checking recorded runs", inspect, timeout=30.0)
    if result.get("error"):
        raise runtime_errors.CheckError("Recovery information unavailable: " + result["error"])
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
                self._plan_keys = [step.key for step in plan_model.build_plan(device, config)]
                from . import journal_setup
                self._filename = journal_setup.artifact_name(config, device, RECOVERY_SUFFIX, log)
                # A previous sidecar for the same explicit log stem is never
                # overwritten. Each new job owns its own record.
                self._filename = Path(journal_setup.unused_log_name(Path(log.path).parent / self._filename)).name
                self.path = os.path.join(str(Path(log.path).parent), self._filename)
            except (runtime_errors.CheckError, ValueError, TypeError, argparse.ArgumentTypeError) as exc:
                self.enabled = False
                self.failure_reason = "Recovery unavailable: " + text_formatting.safe_text(str(exc))

    def checkpoint(self, status="running", stage="", outcome=None, message="", now=None):
        """Sync the primary log first; an auxiliary write failure disables only this journal.

        Errors raised by the existing log or I/O supervisor are not swallowed.
        Expected auxiliary filesystem errors are returned by its supervised
        worker as data, after the worker has exited.
        """
        if (getattr(self.runner, "blocked_reason", "") or self.runner.ui.output_failed
                or self.runner.ui.log_failed or self.log is not None and self.log.failed):
            raise runtime_errors.CheckError("Recovery checkpoint cannot bypass failed command/output supervision")
        if not self.enabled:
            return False
        if self.runner.ui.log is not self.log or not self.log.active:
            raise runtime_errors.CheckError("Recovery journal lost its active evidence log")
        log_backing.checkpoint_log(self.runner.ui, self.device, self.runner)
        current = time.time() if now is None else now
        stages = [{"key": row["key"], "status": row["status"], "elapsed": row["elapsed"]}
                  for row in getattr(outcome, "stage_results", ())]
        record = {"schema_version": 1, "document_type": "disktest-settings-recovery",
            "program_version": version_module.VERSION, "run_id": self._run_id,
            "started_unix": self._started, "updated_unix": current,
            "identity": self._identity, "settings": self._settings,
            "policy_digest": self._policy_digest, "status": status, "stage": stage,
            "stages": stages, "plan_keys": self._plan_keys,
            "summary": {"verdict": text_formatting.safe_text(getattr(outcome, "verdict", ""))[:1024],
                        "message": text_formatting.safe_text(message)[:1024],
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
                raise runtime_errors.CheckError("Recovery record exceeded 64KiB")
        except (runtime_errors.CheckError, ValueError, TypeError, argparse.ArgumentTypeError) as exc:
            self.enabled = False
            self.failure_reason = "Recovery unavailable: " + text_formatting.safe_text(str(exc))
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
                    raise runtime_errors.CheckError("Recovery destination was replaced, linked or changed")
            try:
                parent = os.fstat(directory)
                if os.readlink("/proc/self/fd/" + str(directory)) != str(Path(self.log.path).parent):
                    raise runtime_errors.CheckError("Recovery directory was moved from its selected location")
                if log_backing.log_directory_guard(directory, parent, self.device, simulated=self.runner.simulated) is False:
                    raise runtime_errors.CheckError("Recovery destination is not separate from the target")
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
                    raise runtime_errors.CheckError("Recovery temporary file changed before publication")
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
                    raise runtime_errors.CheckError("Recovery snapshot publication could not be verified")
                os.fsync(directory)
                return {"ok": True, "identity": list(created_identity)}
            except runtime_errors.Cancelled:
                raise
            except (runtime_errors.CheckError, OSError, ValueError) as exc:
                return {"ok": False, "error": text_formatting.safe_text(str(exc))[:1024]}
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
