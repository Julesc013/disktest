"""Pure decoded health observations and human labels shared by assessment and transcripts.

This leaf owns no target, operation, acceptance or process state. Native data
and its exact provenance remain with the caller. Missing telemetry stays unknown.
"""
import copy
import math
import re

from . import command_output
from . import value_parsing


def decode_health(data):
    out = {"passed": None, "attributes": {}, "attribute_details": {}, "invalid": []}
    def mapping(value, label):
        if not isinstance(value, dict):
            out["invalid"].append("Malformed telemetry object: " + label)
            return {}
        return value
    def number(value, label):
        number = value_parsing.exact_int(value)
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
    native = command_output.extract_smart_native(data) or ""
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
