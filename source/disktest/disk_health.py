"""Native identity, geometry, health and protocol observations."""
import copy
import dataclasses
import fcntl
import json
import math
import os
from pathlib import Path
import re
import stat
import struct
import sys
from typing import Optional, Tuple

from . import admission_codes
from . import command_output
from . import constants
from . import health_observation
from . import runtime_errors
from . import security as security_module
from . import value_parsing


def nvme_selftest_capability(identify, device):
    """Return explicit Device Self-test support from identity-matched OACS bit 4.

    Reference: libnvme src/nvme/types.h, nvme_id_ctrl_oacs,
    NVME_CTRL_OACS_DSTS_SHIFT=4. Missing/invalid data is never unsupported.
    """
    if not isinstance(identify, dict):
        raise runtime_errors.CheckError("NVMe Identify Controller response is not an object")
    for key, observed in (("sn", device.serial), ("mn", device.model)):
        value = identify.get(key)
        if not isinstance(value, str) or not value.strip() or not observed:
            raise runtime_errors.CheckError("NVMe capability requires a reported and previously audited " + key)
        if " ".join(value.split()) != " ".join(observed.split()):
            raise runtime_errors.IdentityConflict("NVMe Identify Controller %s conflicts with the audited target" % key)
    if "fr" in identify:
        revision = identify["fr"]
        if not isinstance(revision, str) or not revision.strip():
            raise runtime_errors.CheckError("Malformed NVMe Identify Controller firmware revision")
        if device.firmware and revision.strip() != device.firmware.strip():
            raise runtime_errors.IdentityConflict("NVMe Identify Controller firmware conflicts with the audited target")
    oacs = value_parsing.exact_int(identify.get("oacs"))
    if oacs is None or oacs > 0xffff:
        raise runtime_errors.CheckError("NVMe OACS must be an exact unsigned 16-bit JSON integer")
    return bool(oacs & (1 << 4))


def selftest_percent(obj, protocol):
    try:
        if protocol == "ata":
            remaining = obj.get("ata_smart_data", {}).get("self_test", {}).get("status", {}).get("remaining_percent")
            if value_parsing.exact_int(remaining) is not None and remaining <= 100:
                return 100 - remaining
        elif protocol == "nvme":
            complete = obj.get("nvme_self_test_log", {}).get("current_self_test_completion_percent")
            if value_parsing.exact_int(complete) is not None and complete <= 100:
                return complete
        elif protocol == "scsi":
            for line in obj.get("smartctl", {}).get("output", []):
                match = re.search(r"Self-test execution status:.*?(\d+)% of test remaining", str(line))
                if match and int(match.group(1)) <= 100:
                    return 100 - int(match.group(1))
    except (AttributeError, TypeError, ValueError):
        pass
    return None


def firmware_start_health(result):
    """Keep self-test initiation separate from concurrent smartctl health evidence."""
    if not result.argv or Path(result.argv[0]).name != "smartctl":
        return []
    findings = smart_exit_bits(result.returncode & 0x18) if result.returncode >= 0 else []
    for line in (result.stdout + "\n" + result.stderr).splitlines():
        if re.match(r"^\s*SMART (?:overall-health self-assessment test result|Health Status)"
                    r"\s*:\s*(?:FAIL(?:ED|ING)?|BAD|NOT OK)\b", line, re.I):
            if "current health failure" not in findings:
                findings.append("current health failure")
    return findings


def smart_exit_bits(code):
    names = ("invalid invocation", "device open/identity failed", "a command failed",
             "current health failure", "current attribute threshold failure",
             "historical threshold failure", "historical error records", "self-test failure records")
    return [name for bit, name in enumerate(names) if code & (1 << bit)] if code >= 0 else ["process terminated"]


@dataclasses.dataclass(frozen=True)
class ScsiActivityObservation:
    running: Optional[bool]
    summary: str
    source: Tuple[str, ...] = ()
    format: str = "unknown"
    current: Optional[bool] = None
    complete: bool = False
    key: Optional[int] = None
    asc: Optional[int] = None
    ascq: Optional[int] = None
    sksv: bool = False
    progress_value: Optional[int] = None
    # The self-test running projection is distinct from other exclusive work
    # and from readiness. REQUEST SENSE NO SENSE alone does not establish TUR.
    operation: str = "unknown"
    exclusive: Optional[bool] = None
    ready: Optional[bool] = None
    descriptor_types: Tuple[int, ...] = ()
    source_observation_id: str = ""


def scsi_activity_observation(result):
    """Decode current fixed/descriptor sense, not a readiness or test result."""
    source = tuple(result.argv)
    identifier = getattr(getattr(result, "provenance", None), "command_id", "")
    unknown = ScsiActivityObservation(None, "REQUEST SENSE did not establish a complete, clean current state",
                                      source, source_observation_id=identifier)
    # Standalone byte decodes have no actor. A captured command must have
    # settled, even when its output contains a complete NO SENSE response.
    standalone = result.provenance is None and result.actor_state == "unobserved"
    if (result.skipped or result.stalled or result.stop_kind or result.cleanup_causes
            or not standalone and result.actor_state != "terminated"):
        return dataclasses.replace(unknown, summary="REQUEST SENSE lacks a clean settled command result")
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
    if len(data) < 8:
        return unknown
    code = data[0] & 0x7f
    if code in (0x71, 0x73):
        return ScsiActivityObservation(None, "REQUEST SENSE returned deferred rather than current sense",
                                       source, "fixed" if code == 0x71 else "descriptor", False,
                                       source_observation_id=identifier)
    if code not in (0x70, 0x72):
        return unknown
    extent = 8 + data[7]
    if extent > len(data) or any(data[extent:]):
        return unknown
    sksv, progress, detail, descriptors = False, None, "", []
    if code == 0x70:
        if extent < 14 or data[2] & 0xf0:
            return unknown
        key, asc, ascq = data[2] & 15, data[12], data[13]
        sksv = extent >= 16 and bool(data[15] & 0x80)
        if sksv and extent < 18:
            # The valid field spans bytes 15–17. Padding outside the
            # declared length cannot provide its missing low bytes.
            return dataclasses.replace(unknown, format="fixed", current=True, sksv=True,
                summary="REQUEST SENSE marks an incomplete sense-key-specific field as valid")
        if sksv and key in (0, 2):
            progress = int.from_bytes(data[16:18], "big")
        if sksv:
            detail = "; SKSV set" + ("; progress field=%d/65536" % progress if progress is not None else "")
    else:
        if data[0] != 0x72 or data[1] & 0xf0 or data[4] or data[5] or data[6]:
            return unknown
        key, asc, ascq = data[1] & 15, data[2], data[3]
        pos = 8
        while pos < extent:
            if pos + 2 > extent or pos + 2 + data[pos + 1] > extent:
                return unknown
            kind, length = data[pos], data[pos + 1]
            if kind in (0x02, 0x0a) and kind in descriptors:
                return unknown
            descriptors.append(kind)
            # SPC sense-key-specific and progress indication descriptors each
            # have six additional bytes. Incomplete/reserved evidence is not idle.
            if kind in (0x02, 0x0a):
                if length != 6:
                    return unknown
                if kind == 0x02:
                    sksv = bool(data[pos + 4] & 0x80)
                    if sksv and key in (0, 2):
                        progress = int.from_bytes(data[pos + 5:pos + 7], "big")
                else:
                    progress = int.from_bytes(data[pos + 6:pos + 8], "big")
            pos += 2 + length
        if descriptors:
            detail = "; descriptor types=" + ",".join("%02x" % kind for kind in descriptors)
            if sksv:
                detail += "; SKSV set"
            if progress is not None:
                detail += "; progress field=%d/65536" % progress
    values = dict(source=source, format="fixed" if code == 0x70 else "descriptor",
                  current=True, complete=True, key=key, asc=asc, ascq=ascq,
                  sksv=sksv, progress_value=progress, ready=False if key == 2 else None,
                  descriptor_types=tuple(descriptors), source_observation_id=identifier)
    # T10 ASC/ASCQ assignments explicitly distinguish these not-ready reasons.
    # Other exclusive operations cannot be treated as a firmware self-test.
    exclusive = {0x04: "format", 0x07: "other-exclusive", 0x09: "self-test", 0x1b: "sanitize"}
    if key == 2 and asc == 4 and ascq in exclusive:
        operation = exclusive[ascq]
        return ScsiActivityObservation(True if operation == "self-test" else None,
            "REQUEST SENSE reports %s in progress (not ready; ASC/ASCQ 04/%02x)" % (operation, ascq) + detail,
            operation=operation, exclusive=True, **values)
    # T10 ASC/ASCQ 5E/01 describes a timer-activated idle power
    # condition. Like 00/00 it asserts neither readiness nor test success.
    if (key, asc, ascq) == (0, 0x5e, 1) and not sksv and progress is None and not descriptors:
        return ScsiActivityObservation(False, "REQUEST SENSE reports idle power by timer (5E/01); no completion result inferred",
                                       operation="idle-power", exclusive=False, **values)
    if (key, asc, ascq) == (0, 0, 0) and not sksv and progress is None and not descriptors:
        return ScsiActivityObservation(False, "REQUEST SENSE reports NO SENSE, ASC/ASCQ 00/00; no completion result inferred",
                                       operation="none-observed", exclusive=False, **values)
    return ScsiActivityObservation(None, "REQUEST SENSE requires review: key=%02x ASC/ASCQ=%02x/%02x" % (key, asc, ascq) + detail, **values)


def scsi_sense_state(result):
    """Established tuple API for evidence readers; typed observation owns parsing."""
    observed = scsi_activity_observation(result)
    return observed.running, observed.summary


def scsi_zero_pair(first, second):
    """A reason to ask a separate question. Neither response establishes idle."""
    return (first.format == "fixed" and second.format == "descriptor"
            and second.descriptor_types in ((2,), (2, 3), (2, 3, 128))
            and all(row.current and row.complete and row.sksv and row.progress_value == 0
                    and (row.key, row.asc, row.ascq) == (0, 0, 0)
                    and row.running is None and row.exclusive is not True for row in (first, second)))


def scsi_results_command(path):
    return ["sg_logs", "--readonly", "--page=0x10", "-HHH", path]


def scsi_correlated_activity(obj, fixed, descriptor, page, path):
    """SPC self-test results page 10h plus two current REQUEST SENSE forms.

    Decode a complete 20-parameter page. Require the current entry to
    corroborate the SMART result, test type and power-on hour. A new active
    entry wins. Never infer readiness, health or a fresh test completion.
    """
    first, second = map(scsi_activity_observation, (fixed, descriptor))
    if not scsi_zero_pair(first, second):
        return first

    def disputed(reason):
        return dataclasses.replace(first, summary="Self-test results page 10h " + reason, source=tuple(page.argv),
            source_observation_id=getattr(page.provenance, "command_id", ""))

    if (fixed.argv != ["sg_requests", "--hex", "--maxlen=252", path] or
            descriptor.argv != ["sg_requests", "--hex", "--maxlen=252", "--desc", path] or
            page.argv != scsi_results_command(path) or page.actor_state != "terminated" or
            page.returncode != 0 or page.interrupted or page.timed_out or page.skipped or page.truncated or
            page.cleanup_causes or page.stop_kind or page.stderr.strip() or len(page.stdout) > 4096):
        return disputed("did not settle with clean evidence from the bound request")
    sources = (fixed, descriptor, page)
    if any(not item.provenance for item in sources) or any(
            earlier.provenance.finished_monotonic > later.provenance.started_monotonic
            for earlier, later in zip(sources, sources[1:])):
        return disputed("does not follow the two settled sense observations")
    tokens = page.stdout.split()
    if len(tokens) != 404 or any(not re.fullmatch("[0-9a-fA-F]{2}", word) for word in tokens):
        return disputed("has incomplete or malformed parameter data")
    data = bytes.fromhex("".join(tokens))
    if data[:4] != bytes.fromhex("10 00 01 90"):
        return disputed("has incomplete or malformed parameter data")
    for index in range(20):
        offset = 4 + index * 20
        if (int.from_bytes(data[offset:offset+2], "big") != index + 1 or data[offset+3] != 16
                or data[offset+4] & 0x10 or index and data[offset+4] & 15 >= 8):
            return disputed("has incomplete or malformed parameter data")
    result, kind = data[8] & 15, data[8] >> 5
    entry = obj.get("scsi_self_test_0")
    if result == 15:
        running = True
    elif (result == 0 and kind in (1, 2) and scsi_idle_probe_needed(obj) and isinstance(entry, dict)
          and isinstance(entry.get("code"), dict) and entry["code"].get("value") == kind
          and isinstance(entry.get("result"), dict) and entry["result"].get("value") == 0
          and isinstance(entry.get("power_on_time"), dict)
          and value_parsing.exact_int(entry["power_on_time"].get("hours")) == int.from_bytes(data[10:12], "big")
          and isinstance(entry.get("failed_segment"), dict)
          and value_parsing.exact_int(entry["failed_segment"].get("value")) == data[9]):
        running = False
    else:
        return disputed("does not corroborate the current SMART self-test entry")
    message = ("Self-test in progress on page 10h" if running else
               "No active self-test reported by current sense and the corroborated page 10h entry")
    return dataclasses.replace(first, running=running, summary=message, exclusive=running,
        operation="self-test" if running else "none-observed", source=tuple(page.argv),
        source_observation_id=page.provenance.command_id)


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


def scsi_sense_command(device, descriptor=False):
    return ["sg_requests", "--hex", "--maxlen=252"] + (["--desc"] if descriptor else []) + [device.path]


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
    lines = command_output.smart_diagnostic_lines(obj, result)
    cause = re.compile(r"(?:Read SCT Status|Write SCT Data Table|Read SCT Data Table|Write SCT \(Get\) Error Recovery Control Command) failed: scsi error (?:unsupported scsi opcode|unsupported field in scsi command)$")
    erc = "SCT Error Recovery Control command not supported"
    sct = obj.get("ata_sct_capabilities")
    # smartmontools 7.4 ataprint.cpp sets FAILSMART (bit 2) for exactly
    # this unsupported optional getter. Require both its native message
    # and the structured capability fact; do not waive other status bits.
    metadata = obj.get("smartctl", {})
    erc_known = (isinstance(sct, dict) and sct.get("error_recovery_control_supported") is False and
                 type(sct.get("value")) is int and 0 <= sct["value"] <= 65535 and not sct["value"] & 0x08 and
                 isinstance(metadata, dict) and isinstance(metadata.get("output"), list) and
                 erc in metadata["output"] and not result.stderr.strip())
    if erc_known:
        health = health_observation.decode_health(obj)
        # A mixed, nonzero ICRC observation must remain visible even if its
        # native text row is absent. The narrow getter cannot reclassify it.
        icrc = health.get("ata_sata_phy_counters", {}).get("1", {}).get("value")
        if health.get("invalid") or type(icrc) is int and icrc > 0:
            erc_known = False
    primary = [line for line in lines if cause.fullmatch(line) or line == "SCT Data Table command not supported"
               or line == erc and erc_known]
    companions = {"Read SCT Temperature History failed", "SCT (Get) Error Recovery Control command failed"}
    if not primary or any(line not in primary and line not in companions for line in lines):
        return ""
    if any(line.strip() and line.strip() not in primary and line.strip() not in companions for line in result.stderr.splitlines()):
        return ""
    return "; ".join(primary)


def scsi_optional_diagnostics(obj, result):
    """Finite source-known optional SCSI diagnostic roles.

    Only the declared unsupported page or READ DEFECT DATA failure is a
    candidate for a narrower query. This never establishes required health.
    """
    if (result.returncode not in (0, 4) or result.interrupted or result.timed_out or result.truncated or
            obj.get("device", {}).get("protocol") != "SCSI"):
        return {}
    lines = command_output.smart_diagnostic_lines(obj, result)
    unsupported = r"(?:unsupported scsi opcode|unsupported field in scsi command)"
    page = re.compile(r"(?:scsiPrintBackgroundResults|scsiPrintGStatsPerf|scsiPrintSasPhy)(?::| Log Sense) Failed \[" + unsupported + r"\]", re.I)
    defect = re.compile(r"Read defect list \((?:10|12)\) Failed: (?:Defect list not found|unsupported scsi opcode|unsupported field in scsi command)", re.I)
    out = {}
    for line in lines:
        if result.returncode == 4 and (page.fullmatch(line) or line == "Device does not support General statistics and performance logging"):
            out[line] = "optional-page"
        elif defect.fullmatch(line):
            out[line] = "grown-defect"
        else:
            return {}
    if any(line.strip() and line.strip() not in out for line in result.stderr.splitlines()):
        return {}
    return out


def scsi_optional_smart_cause(obj, result):
    """An unsupported supplementary page is not a required health failure."""
    roles = scsi_optional_diagnostics(obj, result)
    return "; ".join(roles) if "optional-page" in roles.values() else ""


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
    diagnostics = command_output.smart_diagnostic_lines(obj, result)
    primary = [line for line in diagnostics if any(re.fullmatch(pattern, line, re.I) for pattern in patterns.get(protocol, ()))]
    companions = {"Wt Cache Reorder: Unknown (SCT Feature Control command failed)",
                  "SCT Write Cache Control: Unknown (SCT Feature Control command failed)"}
    if not primary or any(line not in primary and line not in companions for line in diagnostics):
        return ""
    if any(line.strip() and line.strip() not in primary and line.strip() not in companions for line in result.stderr.splitlines()):
        return ""
    return "; ".join(primary)


def smart_response(result):
    obj = command_output.parse_json(result)
    device = obj.get("device", {})
    if (not isinstance(device, dict) or any(key in device and not isinstance(device[key], str)
                                           for key in ("protocol", "type", "name"))):
        raise runtime_errors.CheckError("smartctl device identity/protocol metadata is malformed")
    metadata = obj.get("smartctl", {})
    if (not isinstance(metadata, dict) or not isinstance(metadata.get("output", []), list)
            or any(not isinstance(line, str) for line in metadata.get("output", []))):
        raise runtime_errors.CheckError("smartctl metadata/output malformed; result cannot establish health")
    messages = metadata.get("messages", [])
    if not isinstance(messages, list) or any(not isinstance(item, dict) or not isinstance(item.get("string"), str) for item in messages):
        raise runtime_errors.CheckError("smartctl diagnostic messages are malformed")
    if "exit_status" in metadata and (type(metadata["exit_status"]) is not int or metadata["exit_status"] != result.returncode):
        raise runtime_errors.CheckError("smartctl process and JSON exit status disagree")
    # Internal witnesses must only be made by this program, never trusted from JSON.
    for key in list(obj):
        if key.startswith("_disktest_"):
            obj.pop(key)
    # smartctl 7.x's SCSI schema prefixes these facts. Preserve its raw fields
    # while presenting the established canonical names to every identity gate.
    for source, target in (("scsi_vendor", "vendor"), ("scsi_product", "product"),
                           ("scsi_revision", "revision")):
        if source in obj:
            if not isinstance(obj[source], str) or not obj[source].strip():
                raise runtime_errors.CheckError("Malformed SCSI identity field: " + source)
            if target in obj and obj[target] != obj[source]:
                raise runtime_errors.CheckError("Contradictory SCSI identity aliases: %s / %s" % (source, target))
            obj[target] = obj[source]
    return obj


SCSI_NON_MEDIUM_REVIEW = "SCSI non-medium errors increased on the same SMART route"


def scsi_non_medium_increase(before, after):
    old, new = before.get("scsi_non_medium_errors"), after.get("scsi_non_medium_errors")
    if type(old) is int and type(new) is int and 0 <= old < new:
        return old, new
    return None


def scsi_non_medium_warning(old, new):
    return "SCSI non-medium errors increased: %s -> %s; investigate command/path evidence, not assumed media failure" % (old, new)


def scsi_core_evidence_error(original, current, continuing=False, *, observe_non_medium_increase=False):
    """Validate -a's actual evidence; missing fields never become zero counters."""
    def need(condition, reason):
        if not condition:
            raise runtime_errors.CheckError(reason)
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
                value = value_parsing.exact_int(current.get(key))
                need(value is not None and value == value_parsing.exact_int(original.get(key)),
                     "core geometry/media evidence changed or is missing: " + key)
                need(key != "logical_block_size" or value > 0, "core logical block size is invalid")
        for sample in (original, current):
            size = sample.get("user_capacity", {}).get("bytes")
            need(value_parsing.exact_int(size) is not None and size > 0, "core capacity is missing or invalid")
            capacity_error = native_capacity_error(sample)
            need(not capacity_error, capacity_error)
            need(sample.get("smart_support", {}).get("available") is True and
                 sample["smart_support"].get("enabled") is True, "SMART availability/enabled state is not proven")
            need(sample.get("smart_status", {}).get("passed") is True, "current healthy SMART status is not established")
        need(current["user_capacity"]["bytes"] == original["user_capacity"]["bytes"], "core capacity changed")
        before, after = health_observation.decode_health(original), health_observation.decode_health(current)
        need(not before.get("invalid") and not after.get("invalid"), "core or original health fields are malformed")
        for kind in ("read", "write"):
            need("scsi_uncorrected_" + kind in after, "core SCSI error counter is missing: " + kind)
        failures, warnings = compare_health(before, after)
        existing_reviews = set(absolute_health(before)[1])
        if continuing and observe_non_medium_increase:
            increase = scsi_non_medium_increase(before, after)
            if increase:
                existing_reviews.add(scsi_non_medium_warning(*increase))
        new_warnings = [message for message in warnings if message not in existing_reviews]
        need(not failures and not new_warnings, "health changed between queries: " + "; ".join(failures + new_warnings))
        old_records = {key: value for key, value in original.items() if re.fullmatch(r"scsi_self_test_\d+", key)}
        records = {key: value for key, value in current.items() if re.fullmatch(r"scsi_self_test_\d+", key)}
        need(bool(records) or scsi_empty_selftest_log(current), "core self-test history is unavailable")
        need(len(records) >= len(old_records), "core query lost self-test history")
        for key, record in records.items():
            need(isinstance(record, dict), "core self-test record is malformed")
            status = value_parsing.exact_int(record.get("result", {}).get("value"))
            kind = value_parsing.exact_int(record.get("code", {}).get("value"))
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
    except (runtime_errors.CheckError, AttributeError, KeyError, TypeError, ValueError) as exc:
        return str(exc) or "core SCSI evidence is malformed"


def core_smart_evidence_error(original, current):
    """Verify the narrower query retained all evidence needed by this ATA run."""
    def need(condition, reason):
        if not condition:
            raise runtime_errors.CheckError(reason)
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
            need(value_parsing.exact_int(current.get(key)) is not None and value_parsing.exact_int(original.get(key)) is not None and current[key] > 0 and current[key] == original.get(key), "core geometry changed or is missing: " + key)
        size = current.get("user_capacity", {}).get("bytes")
        old_size = original.get("user_capacity", {}).get("bytes")
        need(value_parsing.exact_int(size) is not None and value_parsing.exact_int(old_size) is not None and size > 0 and size == old_size, "core capacity changed or is missing")
        for sample in (original, current):
            capacity_error = native_capacity_error(sample)
            need(not capacity_error, capacity_error)
        need(current.get("smart_support", {}).get("available") is True and current["smart_support"].get("enabled") is True, "SMART availability/enabled state is not proven")
        need(current.get("smart_status", {}).get("passed") is True and original.get("smart_status", {}).get("passed") is True, "current healthy SMART status is not established")
        security_module.compare_security(security_module.security_observation(original), current)
        table = current.get("ata_smart_attributes", {}).get("table")
        need(isinstance(table, list) and bool(table), "core ATA attributes are missing")
        before, after = health_observation.decode_health(original), health_observation.decode_health(current)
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
                count = value_parsing.exact_int(entry.get("count"))
                need(count is not None and value_parsing.exact_int(entry.get("revision")) is not None, "core log lacks explicit count/revision: " + key)
                need(count == 0 or isinstance(entry.get("table"), list) and bool(entry["table"]), "core nonempty log has no records: " + key)
                if key == "ata_smart_error_log":
                    need(count == 0, "core error history needs separate review")
            old_log = original.get(key, {})
            need(isinstance(old_log, dict), "original log malformed: " + key)
            old_counts = [value_parsing.exact_int(old_log[name].get("count")) for name in variants
                          if name in old_log and isinstance(old_log[name], dict)]
            need(all(count is not None for count in old_counts), "original log count is malformed: " + key)
            need(not old_counts or max(old_counts) <= max(entry["count"] for entry in entries), "core query lost earlier history: " + key)
        return ""
    except (runtime_errors.CheckError, AttributeError, KeyError, TypeError, ValueError) as exc:
        return str(exc) or "core SMART evidence is malformed"




class TemperatureAdvisory(str):
    """Display text produced only for an observed temperature condition."""


THERMAL_WARNING_NOTICE = TemperatureAdvisory("NVMe firmware reports a temperature warning (critical warning 0x02)")


def bench_temperature(health, media):
    """Return an advisory and its basis. No threshold here grants effect permission."""
    value = health.get("temperature")
    limit = health.get("temperature_trip")
    origin = "reported trip"
    if type(limit) not in (int, float) or not math.isfinite(limit) or not 0 < limit < 255:
        limit = {"hdd": 55, "ssd": 70}.get(media)
        origin = "workshop display threshold"
    valid = type(value) in (int, float) and math.isfinite(value)
    if thermal_only_health(health):
        return THERMAL_WARNING_NOTICE, None, "firmware"
    if valid and limit is not None and value >= limit:
        message = "Temperature %.1f C reached the %.1f C %s" % (value, limit, origin)
        return TemperatureAdvisory(message), limit, origin
    return None, limit, origin



def thermal_warning(health):
    value = health.get("critical_warning", 0)
    return type(value) is int and 0 <= value <= 255 and bool(value & 2)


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
        if type(health.get("scsi_non_medium_errors")) is int:
            allowed.add(SCSI_NON_MEDIUM_REVIEW)
    elif config.max_temperature == 0 and thermal_only_health(health):
        allowed.add("current health failure")
    return allowed


def isolated_ata_sector_rejection(health):
    """Require a named current media counter and exclude every other cause."""
    if (health.get("passed") is not True or health.get("invalid")
            or not health.get("attribute_details") or health.get("critical_warning")):
        return False
    attributes = health.get("attributes", {})
    affected = [key for key in ("197", "198") if type(attributes.get(key)) is int
                and attributes[key] > 0 and health_observation.ata_counter_known(health, key)]
    if not affected:
        return False
    # The common classifier must still find no other failures or review
    # conditions when just these established counters are accounted for.
    other = dict(health, attributes={**attributes, **dict.fromkeys(affected, 0)})
    failures, warnings = compare_health(other, other)
    return not failures and not warnings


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
            if health_observation.ata_counter_known(health, key):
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
            label = label if health_observation.ata_counter_known(health, key) else "vendor-specific attribute %s (%s)" % (key, details.get(key, {}).get("name", "unreported meaning"))
            reviews.append("Existing ATA %s=%s; site acceptance/history must be resolved, an unchanged value is not a clean bill of health" % (label, value))
    spare, threshold = health.get("available_spare"), health.get("available_spare_threshold")
    if type(spare) is int and type(threshold) is int and spare < threshold:
        failures.append("NVMe available spare %s%% is below the reported threshold %s%%" % (spare, threshold))
    if health.get("scsi_grown_defect_unknown"):
        reviews.append("Grown-defect element count is unavailable: the reported %s-byte list has an unknown format; bytes are not defects" % health["scsi_grown_defect_bytes"]
                       if "scsi_grown_defect_bytes" in health else "Grown-defect element count is unavailable; no zero count inferred")
    records = health.get("scsi_background_records", ())
    unresolved = [row for row in records if row["reassign_status"] not in health_observation.BMS_RECOVERED_STATES]
    if unresolved:
        reviews.append("SCSI background scan: %d unresolved or unknown historical result record(s); review reported addresses and acceptance criteria, not assumed current defects" % len(unresolved))
    if health.get("scsi_background_status") in (3, 4, 5, 6, 7) or (
            "scsi_background_status" in health and health["scsi_background_status"] > 8):
        reviews.append("SCSI background scan reports a halted or unknown scan status; investigate the reported status")
    if health.get("ata_sata_phy_counters", {}).get("1", {}).get("value", 0) > 0:
        reviews.append("Existing SATA PHY ICRC error history; inspect connection evidence, not assumed current media failure")
    if any(value > 0 for phy in (health.get("scsi_sas_phy_counters") or {}).values() for value in phy.values()):
        reviews.append("Existing SAS PHY link error history; inspect the observed port counters and connection acceptance criteria")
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
            if value_parsing.exact_int(before.get(key)) is None or value_parsing.exact_int(after.get(key)) is None:
                warnings.append("Health field lacks a comparable before/after value: " + key)
    for key in set(before) | set(after):
        if key.startswith("scsi_uncorrected_") or key == "media_errors":
            if key not in before or key not in after:
                warnings.append("Counter lacks a comparable before/after value: " + key)
            elif after[key] > before[key]:
                failures.append("New %s: %s -> %s" % (key, before.get(key, 0), after[key]))
            elif after[key] < before[key]:
                warnings.append("Counter decreased/reset; historical continuity uncertain: " + key)
    if "ata_sata_phy_counters" in before and "ata_sata_phy_counters" in after:
        old_phy, new_phy = before["ata_sata_phy_counters"], after["ata_sata_phy_counters"]
        if set(old_phy) != set(new_phy):
            warnings.append("SATA PHY counter inventory changed; optional link evidence is not comparable")
        for key in sorted(set(old_phy) & set(new_phy)):
            old, new = old_phy[key], new_phy[key]
            if (old["name"], old["size"]) != (new["name"], new["size"]):
                warnings.append("SATA PHY event counter identity/width changed: " + key)
            elif old["value"] != new["value"]:
                warnings.append("SATA PHY event counter %s changed: %s -> %s; inspect path/reset evidence" %
                                (key, old["value"], new["value"]))
    a, b = before.get("attributes", {}), after.get("attributes", {})
    for key in ("5", "187", "188", "197", "198", "199"):
        if key in a and key in b and a[key] != b[key] and (not health_observation.ata_counter_known(before, key) or not health_observation.ata_counter_known(after, key)):
            warnings.append("Vendor-specific ATA attribute %s changed: %s -> %s; its raw meaning is not a verified sector/path counter" % (key, a[key], b[key]))
            continue
        if key in a and key not in b:
            warnings.append("ATA counter unavailable after test: " + key)
        elif key in b and key not in a:
            warnings.append("ATA counter has no baseline: " + key)
        elif key in b and b[key] > a[key]:
            msg = "ATA attribute %s increased: %s -> %s" % (key, a.get(key, 0), b[key])
            (warnings if key in ("188", "199") else failures).append(msg)
        elif key in b and b[key] < a[key] and key in ("5", "187", "188", "199"):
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
    if "scsi_background_status" in before and (
            "scsi_background_status" not in after or
            before["scsi_background_status"] not in (0, 1, 2, 8) and before["scsi_background_status"] != after["scsi_background_status"]):
        warnings.append("SCSI background scan status changed from an unresolved state or was lost")
    if "scsi_background_records" in before or "scsi_background_records" in after:
        if "scsi_background_records" not in after or "scsi_background_records" not in before:
            warnings.append("SCSI background scan history lacks a comparable before/after observation")
        else:
            old = {row["parameter"]: row for row in before["scsi_background_records"]}
            new = {row["parameter"]: row for row in after["scsi_background_records"]}
            if any(new.get(parameter) != row for parameter, row in old.items()):
                warnings.append("SCSI background scan records changed or disappeared; earlier history remains unresolved")
            if any(old.get(parameter) != row for parameter, row in new.items()):
                warnings.append("New or changed SCSI background scan result records: review media history")
    if "scsi_pending_records" in before or "scsi_pending_records" in after:
        if before.get("scsi_pending_records") != after.get("scsi_pending_records"):
            warnings.append("SCSI pending-defect table changed or disappeared; review original addresses")
    if "scsi_pending_defects" in before or "scsi_pending_defects" in after:
        if "scsi_pending_defects" not in before or "scsi_pending_defects" not in after:
            warnings.append("SCSI pending-defect count lacks a comparable before/after observation")
    old_phy, new_phy = before.get("scsi_sas_phy_counters"), after.get("scsi_sas_phy_counters")
    if old_phy is not None and new_phy is not None:
        if set(old_phy) != set(new_phy):
            warnings.append("SAS PHY counter scope changed or disappeared")
        for phy in set(old_phy) & set(new_phy):
            for name in health_observation.SAS_PHY_COUNTERS:
                if new_phy[phy][name] != old_phy[phy][name]:
                    warnings.append("SAS PHY %s %s changed: %s -> %s; investigate link history" %
                                    (phy, name, old_phy[phy][name], new_phy[phy][name]))
    elif old_phy is not None and any(value > 0 for phy in old_phy.values() for value in phy.values()):
        warnings.append("Previously observed nonzero SAS PHY error history is unavailable")
    for key in ("scsi_non_medium_errors", "endurance_used", "scsi_percentage_used_endurance_indicator", "percentage_used"):
        if key not in before and key not in after:
            continue
        if key not in before or key not in after:
            warnings.append("Counter lacks a comparable before/after value: " + key)
        elif after[key] < before[key]:
            warnings.append("Counter decreased/reset; historical continuity uncertain: " + key)
        elif key == "scsi_non_medium_errors" and after[key] > before[key]:
            warnings.append(scsi_non_medium_warning(before[key], after[key]))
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
            raise runtime_errors.CheckError("Malformed device WWN logical_unit_id")
        found.append(normalized_wwn(unit))
    value = obj.get("wwn")
    if not absent_wwn(value) and value != {}:
        if not isinstance(value, dict):
            raise runtime_errors.CheckError("Malformed device WWN structure")
        numbers = [value.get(key) for key in ("naa", "oui", "id")]
        if all(type(number) is int and number >= 0 for number in numbers):
            naa, oui, unique = numbers
            if naa < 16 and oui < 2 ** 24 and unique < 2 ** 36:
                if any(numbers):
                    found.append("0x%01x%06x%09x" % (naa, oui, unique))
            else:
                raise runtime_errors.CheckError("Malformed device WWN numeric range")
        else:
            raise runtime_errors.CheckError("Malformed device WWN numeric fields")
    if len(set(found)) > 1:
        raise runtime_errors.CheckError("Device reports contradictory WWN identities")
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


def identity_model_matches(device, expected, serial="", unique_id=""):
    """Resolve only the independently reconciled ATA inquiry representation.

    A truncated model alone cannot establish the selected or expected target.
    The caller still checks every supplied identity and instance fact. This
    relation never normalizes the stable lock identity or grants authority.
    """
    if expected == device.model:
        return True
    proof = device.ata_model_binding
    kernel = device.kernel_identity
    if (not isinstance(proof, dict) or not isinstance(kernel, dict) or
            proof.get("kernel_model") != expected or kernel.get("model") != expected or
            proof.get("native_model") != device.model or
            not ata_inquiry_model(expected, device.model, device.protocol)):
        return False
    serial_bound = bool(proof.get("serial") and proof["serial"] == device.serial == kernel.get("serial"))
    wwn_bound = bool(proof.get("wwn") and proof["wwn"] == normalized_wwn(device.wwn) == normalized_wwn(kernel.get("wwn")))
    # The selected row or explicit audited expectation supplies corroboration,
    # independently of the model representation relation established by SMART.
    corroborated = bool(serial and serial == device.serial or
                        unique_id and (unique_id == device.unique_id() or
                                       normalized_wwn(unique_id) == normalized_wwn(device.wwn) != ""))
    return (serial_bound or wwn_bound) and corroborated


def independent_block_geometry(path, expected_major_minor):
    """Read-only Linux ioctl fallback, called inside a supervised local worker.

    These generic Linux BLK ioctls return data-block bytes, physical-block bytes
    and capacity bytes. No format/security/control command is issued.
    """
    if sys.platform != "linux" or os.uname().machine not in (
            "x86_64", "i386", "i486", "i586", "i686", "aarch64", "armv7l", "armv8l", "riscv64"):
        raise runtime_errors.CheckError("This architecture's ioctl encoding is not validated; use blockdev")
    fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | getattr(os, "O_CLOEXEC", 0))
    try:
        observed = os.fstat(fd)
        number = "%s:%s" % (os.major(observed.st_rdev), os.minor(observed.st_rdev))
        if not stat.S_ISBLK(observed.st_mode) or number != expected_major_minor:
            raise runtime_errors.CheckError("Geometry ioctl opened a different device")
        logical = struct.unpack("=I", fcntl.ioctl(fd, 0x1268, bytes(4)))[0]  # BLKSSZGET
        physical = struct.unpack("=I", fcntl.ioctl(fd, 0x127b, bytes(4)))[0]  # BLKPBSZGET
        # BLKGETSIZE64 is _IOR(0x12,114,size_t); payload is always u64.
        request = 0x80001272 | (struct.calcsize("P") << 16)
        size = struct.unpack("=Q", fcntl.ioctl(fd, request, bytes(8)))[0]
        if logical <= 0 or physical <= 0 or size <= 0 or size % logical:
            raise runtime_errors.CheckError("Independent block ioctl geometry is invalid")
        return {"logical": logical, "physical": physical, "size": size}
    finally:
        os.close(fd)


def reconcile_native_identity(dev, obj):
    """Reconcile supplied kernel/native identities without further device I/O."""
    dev.ata_model_binding = {}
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
    valid_reported_wwn = True
    try:
        reported_wwn = smart_wwn(obj)
    except runtime_errors.CheckError as exc:
        dev.reasons.append(str(exc))
        reported_wwn = ""
        valid_reported_wwn = False
    kernel_wwn = "" if absent_wwn(dev.wwn) else normalized_wwn(dev.wwn) or dev.wwn
    if reported_wwn and kernel_wwn and reported_wwn != kernel_wwn:
        dev.reasons.append("Kernel and device WWN disagree: %s / %s" % (dev.wwn, reported_wwn))
    reported_serial = obj.get("serial_number")
    serial_agrees = bool(isinstance(reported_serial, str) and dev.serial
                         and dev.serial == reported_serial.strip())
    wwn_agrees = bool(normalized_wwn(kernel_wwn) and reported_wwn == kernel_wwn)
    serial_conflict = reported_serial not in (None, "") and (
        not isinstance(reported_serial, str) or bool(dev.serial and not serial_agrees))
    wwn_conflict = bool(reported_wwn and kernel_wwn and not wwn_agrees) or not valid_reported_wwn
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
            if attribute == "model" and (serial_agrees or wwn_agrees) and not (serial_conflict or wwn_conflict) and ata_inquiry_model(previous, observed, dev.protocol):
                dev.ata_model_binding = {"kernel_model": previous, "native_model": observed,
                    "serial": reported_serial.strip() if serial_agrees else "",
                    "wwn": reported_wwn if wwn_agrees else ""}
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


def native_capacity_error(obj):
    """Validate a reported native block count against its own data geometry.

    Missing optional counts remain unreported. Present counts require exact
    positive native bytes and logical length; host geometry or PI metadata must
    not fill in their meaning. The product uses the same signed-64-bit byte
    bound as the workload backends and never establishes Linux block access.
    """
    capacity = obj.get("user_capacity", {})
    if not isinstance(capacity, dict):
        return "Malformed native capacity object"
    if "blocks" not in capacity:
        return ""
    blocks = value_parsing.exact_int(capacity["blocks"])
    logical = value_parsing.exact_int(obj.get("logical_block_size"))
    size = value_parsing.exact_int(capacity.get("bytes"))
    limit = 2 ** 63 - 1
    if blocks is None or not 0 < blocks <= limit:
        return "Native capacity block count is not a positive exact bounded integer"
    if logical is None or not 0 < logical <= limit:
        return "Native capacity block count lacks a positive exact logical block size"
    if size is None or not 0 < size <= limit:
        return "Native capacity block count lacks a positive exact bounded byte capacity"
    if blocks > limit // logical:
        return "Native capacity block count and logical size exceed the supported byte range"
    if blocks * logical != size:
        return "Native capacity block count and logical size disagree with reported bytes"
    return ""


def native_nvme_namespace_error(device, obj):
    """Validate source-known namespace identity separately from controller health.

    smartmontools 7.4 emits nvme_namespaces[0] for the selected NSID. Its
    SMART log query uses broadcast NSID, so none of those counters alone
    identifies which namespace supplied an error.
    """
    if device.protocol != "nvme" or "nvme_namespaces" not in obj:
        return ""
    entries = obj["nvme_namespaces"]
    if (not isinstance(entries, list) or len(entries) != 1 or not isinstance(entries[0], dict) or
            type(entries[0].get("id")) is not int or not device.nsid or entries[0]["id"] != device.nsid):
        return "Native NVMe namespace identification disagrees with the selected Linux NSID"
    entry = entries[0]
    if "formatted_lba_size" in entry and (type(entry["formatted_lba_size"]) is not int or
            entry["formatted_lba_size"] <= 0 or device.logical and entry["formatted_lba_size"] != device.logical):
        return "Native NVMe namespace formatted LBA size disagrees with selected geometry"
    if "size" in entry:
        size = entry["size"]
        if (not isinstance(size, dict) or type(size.get("bytes")) is not int or size["bytes"] <= 0 or
                device.size and size["bytes"] != device.size):
            return "Native NVMe namespace size disagrees with selected geometry"
    return ""


def reconcile_native_geometry(dev, obj):
    """Retain exact native geometry/media observations and contradictions."""
    capacity_error = native_capacity_error(obj)
    if capacity_error:
        dev.reasons.append(capacity_error)
    namespace_error = native_nvme_namespace_error(dev, obj)
    if namespace_error:
        dev.reasons.append(namespace_error)
    for attr, key in (("logical", "logical_block_size"), ("physical", "physical_block_size")):
        value = value_parsing.exact_int(obj.get(key))
        if key in obj and (value is None or value <= 0):
            dev.reasons.append("Malformed device geometry: " + key)
        elif value and getattr(dev, attr) and value != getattr(dev, attr):
            dev.reasons.append("Contradictory %s block sizes: kernel=%s telemetry=%s" % (attr, getattr(dev, attr), value))
        elif value:
            setattr(dev, attr, value)
    capacity = obj.get("user_capacity", {})
    reported = value_parsing.exact_int(capacity.get("bytes"))
    dev.native_capacity = {"logical": value_parsing.exact_int(obj.get("logical_block_size")), "size": reported,
                           "source": "SMART native capacity; does not establish Linux block access"}
    if "bytes" in capacity and (reported is None or reported <= 0):
        dev.reasons.append("Malformed device capacity")
    if reported and dev.size and reported != dev.size:
        dev.reasons.append("Kernel and device capacity disagree")
    if not dev.size and reported:
        dev.size = reported
    if "rotation_rate" in obj:
        rpm = value_parsing.exact_int(obj["rotation_rate"])
        if rpm is None or rpm == 1:
            admission_codes.add(dev, "H-MEDIA", "Malformed or unresolved rotational speed")
        else:
            actual_media = "ssd" if rpm == 0 else "hdd"
            if dev.media != "unknown" and dev.media != actual_media:
                dev.reasons.append("Kernel and device rotational-media indications disagree")
            dev.rpm, dev.media = rpm, actual_media
    pdt = obj.get("device_type", {})
    if isinstance(pdt, dict) and "scsi_value" in pdt:
        if value_parsing.exact_int(pdt["scsi_value"]) is None:
            dev.reasons.append("Malformed SCSI peripheral device type")
        elif pdt["scsi_value"] != 0:
            dev.peripheral = "scsi-type-" + str(pdt["scsi_value"])


def brand_flags(device, declared=""):
    text = " ".join((device.vendor, device.model, declared,
                     device.kernel_identity.get("vendor", ""), device.kernel_identity.get("model", ""))).upper()
    tokens = set(re.findall(r"[A-Z0-9]+", text))
    flags = set()
    if tokens & {"EMC", "DGC", "CLARIION", "SYMMETRIX"}:
        flags.add("emc")
    if "SUN" in tokens or re.search(r"SUN\d+(?:\.\d+)?[GMT]?", device.model.upper()):
        flags.add("sun")
    if tokens & {"HP", "HPE", "HEWLETT"} or any(model in text for model in constants.KNOWN_HP_MODELS):
        flags.add("hpe")
    # 3PARdata is an observed SCSI vendor spelling. Match complete tokens so
    # an unrelated part/model substring cannot create a specialist route.
    if tokens & {"3PAR", "3PARDATA"}:
        flags.add("3par")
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
        return value_parsing.finite_number(config.selftest_timeout, False)
    estimate = device.selftest_estimates.get(kind)
    if type(estimate) is not int or estimate <= 0:
        return 14400.0
    if estimate > 604800:
        raise runtime_errors.CheckError("Device self-test estimate exceeds the automatic 7-day wait limit. Review it and set --selftest-timeout SECONDS explicitly before testing.")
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
        raise runtime_errors.TargetStateStop("observer-unavailable", "Temperature guard was active but current temperature is unavailable")
    if value >= limit:
        raise runtime_errors.TargetStateStop("thermal-stop", "Temperature %.1fC reached the %.1fC stop threshold" % (value, limit),
                              {"temperature_celsius": value, "limit_celsius": limit})


def temperature_setting(config):
    """One explicit representation for the editor, plan and conclusion."""
    if config.max_temperature is None:
        return "auto"
    if config.max_temperature == 0:
        return "off"
    return "%g" % config.max_temperature


def temperature_policy(device, config):
    return temperature_setting(config), temperature_limit(device, config)[0]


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
    """Ordinary data-block eligibility; actual endpoint/backend support is separate."""
    return type(value) is int and 512 <= value <= 2 ** 63 - 1 and value % 512 == 0


def block_geometry_reason(device):
    if not conventional_block_length(device.logical):
        return "Logical data length %s B is not supported by these ordinary Linux I/O backends; collect native capacity/protection evidence without converting format" % device.logical
    if type(device.size) is not int or device.size <= 0 or device.size > 2 ** 63 - 1 or device.size % device.logical:
        return "Missing, invalid or contradictory capacity/alignment"
    observed = device.block_geometry
    if observed and (observed.get("logical") != device.logical or observed.get("size") != device.size):
        return "Native capacity/format is not exposed consistently by the Linux block endpoint"
    if device.logical > 16 * 1024 * 1024:
        return "This logical block exceeds the bounded 16 MiB host transfer buffer; use a qualified compatible backend"
    if device.logical & (device.logical - 1) and observed.get("ioctl_verified") is not True:
        return "Non-power-of-two logical length needs independently verified Linux block geometry"
    if device.logical > os.sysconf("SC_PAGE_SIZE") and observed.get("ioctl_verified") is not True:
        return "This logical block exceeds the host page size and has no independently verified Linux block geometry; collect native diagnostics for a specialist route"
    return ""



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


def _selftest_state(obj, protocol):
    """Return running, newest result tuple, and human summary; unknown is never success."""
    if not isinstance(obj, dict):
        return None, None, "Malformed self-test object"
    def value(parent, name):
        item = parent.get(name, {}) if isinstance(parent, dict) else {}
        return value_parsing.exact_int(item.get("value")) if isinstance(item, dict) else None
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


def scsi_ordered_history(obj):
    """Return the native newest-first SCSI ring, or None for malformed history.

    Historical reserved test kinds may be retained; they cannot be credited as
    a new requested short/long test. An absent log is not an empty log.
    """
    if not isinstance(obj, dict):
        return None
    rows = {}
    for key, record in obj.items():
        match = re.fullmatch(r"scsi_self_test_(\d+)", str(key))
        if match:
            suffix = match.group(1)
            if len(suffix) > 2 or str(int(suffix)) != suffix or int(suffix) >= 20:
                return None
            rows[int(suffix)] = record
    if not rows:
        return [] if scsi_empty_selftest_log(obj) else None
    if len(rows) > 20 or sorted(rows) != list(range(len(rows))):
        return None
    ordered = [rows[index] for index in range(len(rows))]
    for record in ordered:
        if not isinstance(record, dict):
            return None
        code, result = record.get("code"), record.get("result")
        if not isinstance(code, dict) or not isinstance(result, dict):
            return None
        kind, status = value_parsing.exact_int(code.get("value")), value_parsing.exact_int(result.get("value"))
        if kind is None or kind not in range(8) or status not in tuple(range(8)) + (15,):
            return None
    return ordered


def matching_selftest_execution(obj, protocol, wanted):
    """A matching native execution record, not just a generic busy indication."""
    try:
        if protocol == "ata":
            raw = value_parsing.exact_int(obj["ata_smart_data"]["self_test"]["status"]["value"])
            return raw is not None and 0 <= raw <= 255 and raw >> 4 == 15
        if protocol == "nvme":
            return value_parsing.exact_int(obj["nvme_self_test_log"]["current_self_test_operation"]["value"]) == wanted
        entry = obj["scsi_self_test_0"]
        return (value_parsing.exact_int(entry["result"]["value"]) == 15 and
                value_parsing.exact_int(entry["code"]["value"]) == wanted)
    except (KeyError, TypeError, AttributeError):
        return False


def selftest_freshness(before, after, protocol, matching_execution=False):
    """Shared new-result predicate used by polling and independent credit.

    Callers separately prove accepted initiation, same target, current idle,
    requested kind and success. SCSI exposes a twenty-entry ordered ring. A
    newly inserted row may equal the old top at the same power-on hour. A
    completely unchanged full ring cannot prove insertion by itself.
    """
    previous = selftest_state(before, protocol)[1]
    current = selftest_state(after, protocol)[1]
    if not current:
        return ""
    if protocol != "scsi":
        return ("new-record" if previous is None or current[2] != previous[2] else
                "execution-transition" if matching_execution else "")
    old, new = scsi_ordered_history(before), scsi_ordered_history(after)
    if old is None or new is None or not new:
        return ""
    if old != new and new[1:] == old[:len(new) - 1] and (
            len(new) == len(old) + 1 or len(new) == len(old) == 20):
        return "ordered-history-insertion"
    # Some supported implementations expose just one entry, not a full ring.
    # Preserve their changed-record route, but never allow a multi-entry log
    # to lose/replace history or unchanged history to imply a fresh success.
    if len(old) == len(new) == 1 and old != new:
        return "changed-single-record"
    return ""


def validate_smart_binding(device, obj, *, reviewed=False):
    """Bind every standalone health response, including the final one, to this drive."""
    if not isinstance(obj, dict):
        raise runtime_errors.CheckError("Fresh SMART response is not an object")
    command_set = obj.get("device", {})
    protocol = command_set.get("protocol") if isinstance(command_set, dict) else None
    if not isinstance(protocol, str) or protocol.strip().lower() != device.protocol:
        raise runtime_errors.CheckError("Fresh SMART response has missing or changed command-set protocol")
    serial = obj.get("serial_number")
    wwn = smart_wwn(obj)
    serial_match = isinstance(serial, str) and bool(device.serial) and serial.strip() == device.serial
    wwn_match = bool(normalized_wwn(device.wwn)) and wwn == normalized_wwn(device.wwn)
    if not serial_match and not wwn_match:
        raise runtime_errors.IdentityConflict("Fresh SMART identity cannot be bound to the approved serial or WWN")
    for key, expected in (("serial_number", device.serial), ("model_name", device.model),
                          ("product", device.model), ("vendor", device.vendor),
                          ("firmware_version", device.firmware), ("revision", device.firmware)):
        if key in obj and expected and (not isinstance(obj[key], str) or obj[key].strip() != expected):
            # Discovery has not yet promoted the ATA inquiry representation.
            # The same predicate and independent serial/WWN check apply here;
            # a later full-model binding never accepts a shortened response.
            inquiry = (key in ("model_name", "product") and isinstance(obj[key], str) and
                       device.kernel_identity.get("model") == expected and
                       ata_inquiry_model(expected, obj[key].strip(), device.protocol) and
                       (serial_match or wwn_match))
            if not inquiry:
                raise runtime_errors.CheckError("Fresh SMART query reports a changed " + key)
    if wwn and device.wwn and wwn != (normalized_wwn(device.wwn) or device.wwn):
        raise runtime_errors.CheckError("Fresh SMART query reports a changed WWN")
    if reviewed and not device.vendor and obj.get("vendor"):
        # Discovery may learn an identity. An approved operation may not
        # silently adopt it, including when the initial vendor was blank.
        raise runtime_errors.IdentityConflict("Fresh SMART vendor requires a new classification review")
    if "rotation_rate" in obj:
        rpm = value_parsing.exact_int(obj["rotation_rate"])
        if device.rpm is not None and rpm != device.rpm:
            raise runtime_errors.IdentityConflict("Fresh SMART query reports a changed rotational speed")
        if reviewed and device.media in ("hdd", "ssd") and (
                rpm in (None, 1) or (rpm == 0) != (device.media == "ssd")):
            raise runtime_errors.IdentityConflict("Fresh SMART rotation contradicts the reviewed media type")
    namespace_error = native_nvme_namespace_error(device, obj)
    if namespace_error:
        raise runtime_errors.CheckError(namespace_error)
    capacity = obj.get("user_capacity", {})
    if not isinstance(capacity, dict):
        raise runtime_errors.CheckError("Fresh SMART capacity is malformed")
    capacity_error = native_capacity_error(obj)
    if capacity_error:
        raise runtime_errors.CheckError("Fresh SMART capacity observation invalid: " + capacity_error)
    for label, value, expected, present in (
            ("capacity", capacity.get("bytes"), device.size, "bytes" in capacity),
            ("logical size", obj.get("logical_block_size"), device.logical, "logical_block_size" in obj),
            ("physical size", obj.get("physical_block_size"), device.physical, "physical_block_size" in obj)):
        if present and (value_parsing.exact_int(value) is None or value != expected):
            raise runtime_errors.CheckError("Fresh SMART query reports changed/malformed " + label)
    for key, field_name in (("scsi_protection_type", "type"),
                            ("scsi_protection_interval_bytes_per_lb", "bytes_per_logical_block")):
        expected = device.protection.get(field_name)
        if expected is not None and (value_parsing.exact_int(obj.get(key)) is None or obj[key] != expected):
            raise runtime_errors.CheckError("Fresh SMART query changed or omitted known protection information")
    security_module.compare_security(getattr(device, "security", {}), obj)


def native_selftest_result(obj):
    """Select the actual captured native test-log section; never rerun a test for display."""
    native = command_output.extract_smart_native(obj)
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
            values = ["reported OK" if value is True else "reported failure" if value is False else "unavailable" for value in values]
        rows.append((label, values[0], values[1]))
    if "scsi_background_records" in before or "scsi_background_records" in after:
        def background_counts(health):
            rows = health.get("scsi_background_records")
            if rows is None:
                return "unavailable"
            unresolved = sum(row["reassign_status"] not in health_observation.BMS_RECOVERED_STATES for row in rows)
            return "%d records; %d unresolved" % (len(rows), unresolved)
        rows.append(("SCSI background history", background_counts(before), background_counts(after)))
    for key in sorted(set(before) | set(after)):
        if key.startswith("scsi_uncorrected_"):
            rows.append(("Uncorrected " + key[len("scsi_uncorrected_"):], before.get(key, "unavailable"), after.get(key, "unavailable")))
    left, right = before.get("attributes", {}), after.get("attributes", {})
    important = {"5", "187", "188", "197", "198", "199"}
    for key in sorted(set(left) | set(right), key=lambda value: int(value)):
        if full or key in important or left.get(key) != right.get(key):
            rows.append(("ATA " + key + " raw", left.get(key, "unavailable"), right.get(key, "unavailable")))
    return rows
