"""Pure decoded health observations and human labels shared by assessment and transcripts.

This leaf owns no target, operation, acceptance or process state. Native data
and its exact provenance remain with the caller. Missing telemetry stays unknown.
"""
import copy
import math
import re

from . import command_output
from . import value_parsing


# SBC background scan result log (0x15). Smartmontools 7.4 produces
# scsi_background_scan.result_<parameter code>. State 5 is recovered by
# in-place rewrite, not an outstanding write request; unknown/reserved
# states remain unresolved. No LBA is counted as a unique bad sector.
BMS_REASSIGNMENT = {
    0: "Reserved [0x0]", 1: "Require Write or Reassign Blocks command",
    2: "Successfully reassigned", 3: "Reserved [0x3]",
    4: "Reassignment by disk failed", 5: "Recovered via rewrite in-place",
    6: "Reassigned by app, has valid data", 7: "Reassigned by app, has no valid data",
    8: "Unsuccessfully reassigned by app",
}
BMS_RECOVERED_STATES = frozenset((2, 5, 6))
BMS_SCAN_STATUS = ("no scans active", "scan is active", "pre-scan is active",
                   "halted due to fatal error", "halted due to a vendor specific pattern of error",
                   "halted due to medium formatted without P-List", "halted - vendor specific cause",
                   "halted due to temperature out of range", "waiting until BMS interval timer expires")


def _background_scan(data, native, out):
    """Decode the actual 7.4 machine schema or its anchored native table.

    Keep parameter/address/time/sense/state together. An absent page does not
    mean an empty log; malformed or inconsistent records never imply success.
    """
    structured = data.get("scsi_background_scan")
    has_native = bool(re.search(r"^\s*Background scan results log\s*$", native, re.M))
    if "scsi_background_scan" not in data and not has_native:
        return
    records, text_records = {}, {}
    text_status = None
    table_seen = False
    def invalid(message):
        out["invalid"].append("SCSI background scan: " + message)
    try:
        if "scsi_background_scan" in data and not isinstance(structured, dict):
            raise ValueError("malformed log object")
        capacity = data.get("user_capacity", {})
        size = capacity.get("bytes") if isinstance(capacity, dict) else None
        logical = data.get("logical_block_size")
        limit = size // logical if type(size) is int and type(logical) is int and logical > 0 and size > 0 and size % logical == 0 else None

        def background_record(param, minutes, lba, key, asc, ascq, state):
            values = (param, minutes, lba, key, asc, ascq, state)
            ceilings = (65535, 2**32-1, 2**64-1, 15, 255, 255, 15)
            if (any(type(value) is not int or not 0 <= value <= ceiling for value, ceiling in zip(values, ceilings))
                    or param == 0 or limit is None or lba >= limit):
                raise ValueError("invalid parameter, lifetime, sense, reassignment or LBA outside known geometry")
            return dict(parameter=param, minutes=minutes, lba=lba, sense_key=key,
                        asc=asc, ascq=ascq, reassign_status=state)

        if isinstance(structured, dict):
            for name, item in structured.items():
                if name == "status":
                    status = item.get("value") if isinstance(item, dict) else None
                    if type(status) is not int or not 0 <= status <= 255:
                        invalid("malformed scan status")
                    else:
                        out["scsi_background_status"] = status
                    continue
                match = re.fullmatch(r"result_([1-9]\d{0,4})", name)
                if match is None or not isinstance(item, dict):
                    raise ValueError("unknown/malformed result record")
                param = int(match[1])
                if item.get("parameter_code") != param or type(item.get("parameter_code")) is not int:
                    raise ValueError("parameter code and record name disagree")
                row = background_record(param, item.get("accumulated_power_on", {}).get("minutes"),
                             item.get("lba"), item.get("sense_key", {}).get("value"),
                             item.get("asc"), item.get("ascq"), item.get("reassign_status", {}).get("value"))
                records[param] = row

        # Source-known native heading and table grammar, e.g. on older
        # releases without the JSON result fields. No arbitrary text match.
        in_bms = False
        in_table = False
        for line in native.splitlines():
            if line.strip() == "Background scan results log":
                in_bms = True
                in_table = False
                continue
            if in_bms and line.strip().startswith("Status:"):
                description = line.strip()[len("Status:"):].strip()
                if description in BMS_SCAN_STATUS:
                    text_status = BMS_SCAN_STATUS.index(description)
                else:
                    match_status = re.fullmatch(r"unknown \[0x([0-9a-fA-F]{1,2})\] background scan status value", description)
                    if match_status:
                        text_status = int(match_status[1], 16)
                    else:
                        invalid("unknown/incomplete native scan status")
            if in_bms and re.fullmatch(r"\s*#\s+when\s+lba\(hex\)\s+\[sk,asc,ascq\]\s+reassign_status\s*", line):
                in_table = table_seen = True
                continue
            if not in_table:
                continue
            match = re.fullmatch(r"\s*(\d{1,5})\s+(\d{1,8}):(\d{2})\s+([0-9a-fA-F]{16})\s+\[([0-9a-fA-F]),([0-9a-fA-F]{1,2}),([0-9a-fA-F]{1,2})\]\s+(.*?)\s*", line)
            if not match:
                if re.match(r"^\s*\d+\s+", line):
                    invalid("incomplete native result row")
                elif line.strip():
                    in_bms = in_table = False
                continue
            state_text = match[8]
            state = next((code for code, label in BMS_REASSIGNMENT.items() if label == state_text), None)
            if state is None:
                reserved = re.fullmatch(r"Reassign status: reserved \[0x([0-9a-fA-F])\]", state_text)
                if reserved:
                    state = int(reserved[1], 16)
            param, hours, rem = map(int, match.group(1, 2, 3))
            if rem >= 60 or param in text_records:
                raise ValueError("invalid native lifetime or duplicate parameter")
            text_records[param] = background_record(param, hours*60+rem, int(match[4], 16),
                                         int(match[5], 16), int(match[6], 16), int(match[7], 16), state)
        if re.search(r"^\s*>>>> log truncated,", native, re.M):
            invalid("reported log truncated")
        if table_seen and not text_records:
            invalid("native history table has no complete records")
        if table_seen and isinstance(structured, dict) and text_records != records:
            invalid("native and machine records disagree")
        if text_status is not None:
            if "scsi_background_status" in out and out["scsi_background_status"] != text_status:
                invalid("native and machine scan status disagree")
            else:
                out["scsi_background_status"] = text_status
        if not isinstance(structured, dict):
            records = text_records
        if not records and "scsi_background_status" not in out:
            invalid("log has neither complete status nor records")
        if len(records) > 2048:
            raise ValueError("result count exceeds the supported log bound")
    except (AttributeError, TypeError, ValueError) as exc:
        invalid(str(exc))
    out["scsi_background_records"] = [records[key] for key in sorted(records)]


SAS_PHY_COUNTERS = ("invalid_dword_count", "running_disparity_error_count",
                    "loss_of_dword_synchronization_count", "phy_reset_problem_count")


def _sas_phy_health(data, out):
    """Keep known SAS link counters bound to their reported port/PHY."""
    ports = {key: value for key, value in data.items() if re.fullmatch(r"scsi_sas_port_\d+", key)}
    if not ports:
        return
    counters = {}
    try:
        if len(ports) > 256:
            raise ValueError("too many target ports")
        for port in ports.values():
            ident, count = port["relative_target_port_id"], port["number_of_phys"]
            if type(ident) is not int or not 0 <= ident <= 65535 or type(count) is not int or not 0 <= count <= 255:
                raise ValueError("invalid target port identity/PHY count")
            phys = [item for key, item in port.items() if re.fullmatch(r"phy_\d+", key)]
            if len(phys) != count:
                raise ValueError("incomplete port PHY list")
            for phy in phys:
                identifier = phy["identifier"]
                values = [phy[key] for key in SAS_PHY_COUNTERS]
                if (type(identifier) is not int or not 0 <= identifier <= 255
                        or any(type(value) is not int or not 0 <= value <= 2**32-1 for value in values)):
                    raise ValueError("invalid link-counter value/PHY identity")
                key = "%d:%d" % (ident, identifier)
                if key in counters:
                    raise ValueError("duplicate target port/PHY")
                counters[key] = dict(zip(SAS_PHY_COUNTERS, values))
        if not counters:
            raise ValueError("no complete SAS PHY counters")
    except (AttributeError, TypeError, KeyError, ValueError) as exc:
        out["invalid"].append("SCSI SAS transport evidence: " + str(exc))
        return
    out["scsi_sas_phy_counters"] = counters


def _sata_phy_health(data, out):
    """Retain optional SATA PHY event values with their widths and reset state."""
    if "sata_phy_event_counters" not in data:
        return
    counters = {}
    try:
        log = data["sata_phy_event_counters"]
        table = log["table"]
        if log.get("reset") is not False or not isinstance(table, list) or len(table) > 512:
            raise ValueError("reset or incomplete SATA PHY event log")
        for row in table:
            ident, size, value, overflow, name = (row["id"], row["size"], row["value"], row["overflow"], row["name"])
            if (type(ident) is not int or not 0 <= ident <= 65535 or type(size) is not int or not 1 <= size <= 8 or
                    type(value) is not int or not 0 <= value < 2**(size * 8) or overflow is not False or
                    not isinstance(name, str) or not name or str(ident) in counters):
                raise ValueError("malformed, duplicate or overflowed SATA PHY counter")
            counters[str(ident)] = {"name": name, "size": size, "value": value}
    except (AttributeError, KeyError, TypeError, ValueError) as exc:
        out["invalid"].append("SATA PHY telemetry: " + str(exc))
        return
    out["ata_sata_phy_counters"] = counters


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
    _background_scan(data, native, out)
    _sas_phy_health(data, out)
    _sata_phy_health(data, out)
    if data.get("_disktest_grown_defect_unavailable") is True:
        out["scsi_grown_defect_unknown"] = True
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
            if value > 2**32-1:
                out["invalid"].append("SCSI pending-defect count exceeds its field width")
            else:
                out["scsi_pending_defects"] = value
        if "table" in entry:
            table = entry["table"]
            size = data.get("user_capacity", {}).get("bytes") if isinstance(data.get("user_capacity"), dict) else None
            logical = data.get("logical_block_size")
            max_lba = size // logical if type(size) is int and type(logical) is int and logical > 0 and size > 0 and size % logical == 0 else 0
            if not isinstance(table, list) or len(table) > 4096:
                out["invalid"].append("Malformed SCSI pending-defect table")
            else:
                addresses = []
                for index, row in enumerate(table):
                    if row is None:  # smartmontools parameter-indexed array; index zero is count
                        continue
                    if (not isinstance(row, dict) or type(row.get("lba")) is not int
                            or not 0 <= row["lba"] < max_lba or type(row.get("accum_power_on_hours")) is not int
                            or not 0 <= row["accum_power_on_hours"] <= 2**32-1):
                        out["invalid"].append("Invalid SCSI pending-defect entry")
                        continue
                    addresses.append({"parameter": index, "lba": row["lba"],
                                      "hours": row["accum_power_on_hours"]})
                if value is not None and len(addresses) > value:
                    out["invalid"].append("SCSI pending-defect count contradicts table")
                out["scsi_pending_records"] = addresses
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
    if nv:
        out["nvme_smart_scope"] = "controller-wide"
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
    if data.get("_disktest_scsi_selective") is True and "scsi_grown_defect_list" not in out and not out.get("scsi_grown_defect_unknown"):
        out["scsi_grown_defect_not_requested"] = True
    if "_disktest_scsi_metrics" in data:
        supplemental = mapping(data["_disktest_scsi_metrics"], "SCSI selected log metrics")
        limits = {"temperature": (-80, 200), "temperature_trip": (1, 254),
                  "scsi_uncorrected_verify": (0, 2**64-1), "scsi_non_medium_errors": (0, 2**64-1)}
        for key, value in supplemental.items():
            if key not in limits or type(value) is not int or not limits[key][0] <= value <= limits[key][1]:
                out["invalid"].append("Malformed selected SCSI log metric: " + key)
            elif key in out and out[key] != value:
                out["invalid"].append("Contradictory selected SCSI log metric: " + key)
            else:
                out[key] = value
    return out


def scsi_supported_pages(result):
    """Decode the bounded native LOG SENSE page-0 listing, never infer support."""
    if (result.returncode or result.interrupted or result.timed_out or result.truncated
            or result.stderr.strip() or command_output.native_warning_lines(result)):
        raise ValueError("Supported SCSI log-page observation failed")
    lines = result.stdout.splitlines()
    headers = [i for i, line in enumerate(lines)
               if re.fullmatch(r"\s*Supported log pages log page\s+\[0x0+\]:?\s*", line)]
    if len(headers) != 1:
        raise ValueError("Supported SCSI log-page list framing is absent or ambiguous")
    pages = []
    for line in lines[headers[0] + 1:]:
        if not line.strip():
            continue
        match = re.fullmatch(r"\s*0x([0-9a-fA-F]{2})(?:\s+[^\r\n]*)?", line)
        if not match:
            raise ValueError("Malformed or unexpected supported SCSI log-page row")
        page = int(match[1], 16)
        if page > 0x3f or page in pages:
            raise ValueError("Reserved or duplicate SCSI log page")
        pages.append(page)
    if 0 not in pages:
        raise ValueError("SCSI page listing does not include page zero")
    return tuple(sorted(pages))


def scsi_selected_log_metrics(page, result):
    """Only code-owned read-only page shapes can supplement missing SMART roles."""
    if (result.returncode or result.interrupted or result.timed_out or result.truncated
            or result.stderr.strip() or command_output.native_warning_lines(result)):
        raise ValueError("Selected SCSI log page failed")
    specs = {
        0x05: ("Verify error counter", (("Total uncorrected errors", "scsi_uncorrected_verify", 0, 2**64-1, ""),)),
        0x06: ("Non-medium error", (("Non-medium error count", "scsi_non_medium_errors", 0, 2**64-1, ""),)),
        0x0d: ("Temperature", (("Current temperature", "temperature", 0, 200, " C"),
                                ("Reference temperature", "temperature_trip", 1, 254, " C"))),
    }
    title, fields = specs[page]
    headers = re.findall(r"(?m)^\s*(.*?) log page\s+\[0x([0-9a-fA-F]+)\]\s*$", result.stdout)
    if len(headers) != 1 or headers[0][0] != title or int(headers[0][1], 16) != page:
        raise ValueError("Selected SCSI log-page identity is missing or mismatched")
    metrics = {}
    for label, key, low, high, suffix in fields:
        values = re.findall(r"(?m)^\s*" + re.escape(label) + r"\s*=\s*(\d+)" + re.escape(suffix) + r"\s*$", result.stdout)
        # A reference threshold may explicitly be unavailable. Current
        # temperature and every requested counter must actually be present.
        if key == "temperature_trip" and not values:
            continue
        if len(values) != 1 or not low <= int(values[0]) <= high:
            raise ValueError("Selected SCSI log page lacks a unique valid " + label)
        metrics[key] = int(values[0])
    return metrics


def ata_counter_known(health, key):
    """Recognize conventional smartmontools counter names, not just numeric IDs."""
    if "attribute_details" not in health:
        return True  # Legacy compact observations explicitly supply conventional counters.
    name = str(health.get("attribute_details", {}).get(key, {}).get("name", "")).lower()
    terms = {"5": "realloc", "187": "uncorrect", "188": "command_timeout", "197": "pending", "198": "uncorrect", "199": "crc"}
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
    if health.get("nvme_smart_scope") == "controller-wide":
        lines.append("NVMe SMART counters describe the controller; namespace attribution requires separate command evidence")
    attrs = health.get("attributes", {})
    for key, title in (("5", "Reallocated sectors"), ("197", "Pending sectors"),
                       ("198", "Offline uncorrectable"), ("199", "Interface CRC errors")):
        if key in attrs:
            label = title if ata_counter_known(health, key) else "ATA %s raw (%s)" % (key, health.get("attribute_details", {}).get(key, {}).get("name", "meaning unverified"))
            lines.append("%s: %s" % (label, attrs[key]))
    for key, value in health.items():
        if key.startswith("scsi_uncorrected_"):
            lines.append("Uncorrected %s errors: %s" % (key[len("scsi_uncorrected_"):], value))
    if "scsi_background_records" in health:
        rows = health["scsi_background_records"]
        recovered = sum(row["reassign_status"] in BMS_RECOVERED_STATES for row in rows)
        lines.append("Background scan history: %d result record(s); %d recovered/reassigned, %d unresolved or unknown (not unique current defects)" %
                     (len(rows), recovered, len(rows) - recovered))
    if "ata_sata_phy_counters" in health:
        counters = health["ata_sata_phy_counters"]
        lines.append("SATA PHY event counters: %d observed; %d nonzero (historical counters)" %
                     (len(counters), sum(row["value"] != 0 for row in counters.values())))
    if "scsi_sas_phy_counters" in health:
        count = sum(value != 0 for phy in health["scsi_sas_phy_counters"].values() for value in phy.values())
        lines.append("SAS PHY link counters: %d observed PHY(s); %d nonzero counters" %
                     (len(health["scsi_sas_phy_counters"]), count))
    if health.get("scsi_grown_defect_not_requested"):
        lines.append("Grown-defect count: not requested by the selective SCSI route; count unknown")
    if health.get("scsi_grown_defect_unknown"):
        lines.append("Grown-defect count: unknown" + (" (reported list length is not a defect count)" if "scsi_grown_defect_bytes" in health else " (diagnostic unavailability)"))
    return lines
