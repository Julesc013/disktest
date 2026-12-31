"""One generic SMART request, followed by relevant read-only queries for gaps."""
import json
from pathlib import Path
import re
from dataclasses import replace

from .model import Health, Unsafe

WEAR_WARN = 50
WEAR_LIMIT = 100
TIMEOUT = 25
ATA = {5: "reallocated", 197: "pending", 198: "offline_uncorrectable"}
NVME = ("critical_warning", "media_errors", "percentage_used", "available_spare",
        "available_spare_threshold")
NVME_ALIASES = {"percentage_used": "percent_used", "available_spare": "avail_spare",
                "available_spare_threshold": "spare_thresh"}
SCSI = ("grown_defects", "read_uncorrected", "write_uncorrected")


def number(value):
    if type(value) is int and value >= 0:
        return value
    if isinstance(value, str) and re.fullmatch(r"[0-9]{1,39}", value):
        return int(value)
    return None


def mapping(item):
    return item if isinstance(item, dict) else {}


def ata_wear(page):
    """ACS device statistics, page 7 offset 8. Vendor SMART ids vary by model."""
    pages = mapping(page.get("ata_device_statistics")).get("pages")
    for group in pages if isinstance(pages, list) else ():
        if number(mapping(group).get("number")) != 7:
            continue
        rows = group.get("table")
        for row in rows if isinstance(rows, list) else ():
            flags = mapping(mapping(row).get("flags"))
            if (flags.get("valid") is True and flags.get("normalized") is False
                    and number(row.get("offset")) == 8):
                value = number(row.get("value"))
                if value is not None and value <= 255:
                    yield value


def contribute(fields, disputed, key, value):
    """Ambiguous observations have no numeric value, regardless of arrival order."""
    if value is None or key in disputed:
        return
    if key in fields and fields[key] != value:
        del fields[key]
        disputed.add(key)
    else:
        fields[key] = value


def parse_page(device, reply, phase, sequence, effect_epoch, log=None):
    duplicate_keys = set()

    def unique(pairs):
        # A normal dict silently chooses the last value on the wire.
        result, ambiguous = {}, set()
        for key, value in pairs:
            if key in ambiguous:
                continue
            # Nested dict equality in Python equates false, 0 and 0.0.
            if key in result and json.dumps(result[key], sort_keys=True) != json.dumps(value, sort_keys=True):
                ambiguous.add(key)
                del result[key]
            else:
                result[key] = value
        duplicate_keys.update(ambiguous)
        return result

    try:
        page = mapping(json.loads(reply.out, object_pairs_hook=unique))
    except (ValueError, RecursionError):
        page = {}
        duplicate_keys.clear()
    tool = Path(reply.argv[0]).name
    smart = tool == "smartctl"
    if log is not None and smart:
        messages = mapping(page.get("smartctl")).get("messages")
        for item in messages if isinstance(messages, list) else ():
            text = mapping(item).get("string")
            if isinstance(text, str) and item.get("severity") in ("warning", "error"):
                log.say("    " + text[:300], "warn")
    valid = (not reply.timed_out and not reply.helper_error and 0 <= reply.code <= 255
             and (reply.code not in (125, 127) or bool(page)))
    if (not valid or (not smart and reply.code) or
            (smart and (reply.code & 3 or page.get("smartctl", {}) is None))):
        page = {}
        duplicate_keys.clear()
    fields, adverse, conflicts, disputed = {}, [], [], set()
    if duplicate_keys:
        conflicts.append("Conflicting JSON fields — " + ", ".join(sorted(duplicate_keys)[:10])[:240])
        disputed.update(duplicate_keys.intersection(NVME))
        disputed.update(field for field, alias in NVME_ALIASES.items() if alias in duplicate_keys)
    if smart and valid and (reply.code & 3) and reply.code & 24:
        conflicts.append("SMART reported faults together with an access error")
    report = mapping(page.get("smart_status"))
    status = report.get("passed")
    summary = number(mapping(report.get("nvme")).get("value"))
    detail = number(mapping(page.get("nvme_smart_health_information_log")).get("critical_warning"))
    # smartctl derives its overall NVMe FAIL from any warning bit, including
    # temperature alone. Only discount that conclusion with matching detail.
    thermal_only = summary == detail == 2
    if summary is not None and detail is not None and summary != detail:
        conflicts.append("Conflicting NVMe critical warning pages")
    if type(status) is bool:
        fields["passed"] = status
    if not thermal_only and (status is False or (smart and valid and not reply.code & 3 and reply.code & 8)):
        adverse.append("Device reports failing SMART health")
    if smart and valid and not reply.code & 3 and reply.code & 16:
        adverse.append("SMART prefailure threshold reached")
    value = page.get("serial_number")
    serial = (value.strip() or None) if isinstance(value, str) else None
    if "serial_number" in duplicate_keys or (serial and device.serial and serial != device.serial.strip()):
        # Bridges can report another identity. Never assume a matching observation.
        return Health(device.dev_id, phase, sequence, effect_epoch, {}, None,
                      ("health identity mismatch",), ())
    proto = str(mapping(page.get("device")).get("protocol", "")).upper()
    nvme = page if tool == "nvme" else mapping(page.get("nvme_smart_health_information_log"))
    scsi = mapping(page.get("scsi_error_counter_log"))
    required = ["passed", "media error counters"]
    if nvme or proto == "NVME":
        required = list(NVME)
        for key in NVME:
            for name in (key, NVME_ALIASES.get(key)):
                value = number(nvme.get(name))
                if value is not None and (key == "media_errors" or
                                          value <= (100 if key.startswith("available_spare") else 255)):
                    contribute(fields, disputed, key, value)
    elif proto in ("SCSI", "SAS") or any(k in page for k in (
            "scsi_error_counter_log", "scsi_grown_defect_list", "scsi_pending_defects",
            "scsi_percentage_used_endurance_indicator")):
        proto = proto or "SCSI"
        required = ["passed", *SCSI]
        for op in ("read", "write", "verify"):
            fields[op + "_uncorrected"] = number(mapping(scsi.get(op)).get("total_uncorrected_errors"))
        fields["pending"] = number(mapping(page.get("scsi_pending_defects")).get("count"))
        fields["grown_defects"] = number(page.get("scsi_grown_defect_list"))
        used = number(page.get("scsi_percentage_used_endurance_indicator"))
        if used is not None and used <= 255:
            fields["percentage_used"] = used
    elif proto == "ATA" or any(k in page for k in (
            "ata_smart_attributes", "ata_device_statistics", "ata_pending_defects_log")):
        required = ["passed", *ATA.values()]
        rows = mapping(page.get("ata_smart_attributes")).get("table")
        contribute(fields, disputed, "pending", number(mapping(page.get("ata_pending_defects_log")).get("count")))
        for value in ata_wear(page):
            contribute(fields, disputed, "percentage_used", value)
        for attr in rows if isinstance(rows, list) else []:
            ident = number(mapping(attr).get("id"))
            if ident in ATA:
                contribute(fields, disputed, ATA[ident], number(mapping(attr.get("raw")).get("value")))
    elif tool == "sg_logs" and not reply.code and valid:
        required = ["passed", *SCSI]
        op = "read" if "--page=3" in reply.argv else "write"
        for line in reply.out.splitlines():
            match = re.fullmatch(r"Total uncorrected errors\s*=\s*([0-9]+)", line.strip(), re.I)
            if match:
                contribute(fields, disputed, op + "_uncorrected", number(match[1]))
    elif tool == "mmc" and not reply.code and valid:
        required = ["pre_eol", "life_a", "life_b"]
        for field, label, limit in (("pre_eol", "PRE_EOL_INFO", 3),
                                    ("life_a", "DEVICE_LIFE_TIME_EST_TYP_A", 11),
                                    ("life_b", "DEVICE_LIFE_TIME_EST_TYP_B", 11)):
            field_value = re.compile(r"\[(?:EXT_CSD_)?" + label + r"\]\s*:\s*0x([0-9a-fA-F]{2})\s*$")
            for line in reply.out.splitlines():
                match = field_value.search(line)
                if match and 1 <= int(match[1], 16) <= limit:
                    contribute(fields, disputed, field, int(match[1], 16))
    fields = {key: value for key, value in fields.items() if value is not None}
    if fields and (nvme or proto == "NVME"):
        fields["controller_scope"] = True
    if device.medium == "SSD" and "percentage_used" not in required and tool != "mmc":
        required.append("percentage_used")
    optional = () if "power_on_time" in page else ("power-on time",)
    attachment = (device.transport or "").upper()
    if attachment in ("", "SCSI"):
        reported = mapping(page.get("scsi_transport_protocol")).get("name")
        if isinstance(reported, str) and reported.startswith("SAS"):
            attachment = "SAS"
        elif any(p.startswith(("end_device-", "sas_host")) for p in Path(device.controller or "").parts):
            attachment = "SAS"
        else:
            attachment = None  # Generic SCSI alone identifies no physical link.
    return Health(device.dev_id, phase, sequence, effect_epoch, fields,
                  reply.code if smart and valid else None, tuple(k for k in required if k not in fields),
                  tuple(adverse), optional, tuple(conflicts), serial, proto or None, frozenset(disputed),
                  attachment, tuple(required))


def evaluate(snapshot):
    """Apply thresholds once, to all the consistent fields from one checkpoint."""
    fields = snapshot.fields
    adverse = list(snapshot.adverse_evidence)
    if fields.get("percentage_used", 0) >= WEAR_LIMIT:
        adverse.append("Endurance limit reached (percent used)")
    warning = fields.get("critical_warning", 0)
    if warning & 0x0D:
        adverse.append("NVMe spare, reliability or read-only warning")
    if warning & 0x30:
        adverse.append("NVMe volatile backup or persistent memory failure")
    if warning & 0xC0:
        snapshot = replace(snapshot, conflicts=snapshot.conflicts + ("Unknown NVMe warning bits",))
    if ("available_spare" in fields and "available_spare_threshold" in fields
            and fields["available_spare"] < fields["available_spare_threshold"]):
        adverse.append("Available spare below threshold")
    if fields.get("pre_eol") == 3 or any(fields.get(k) == 11 for k in ("life_a", "life_b")):
        adverse.append("eMMC lifetime limit reached")
    conflicts = tuple("Conflicting " + key for key in sorted(snapshot.disputed))
    return replace(snapshot, adverse_evidence=tuple(adverse), conflicts=snapshot.conflicts + conflicts)


def parse_health(device, reply, phase, sequence, effect_epoch, log=None):
    return evaluate(parse_page(device, reply, phase, sequence, effect_epoch, log))


def combine(first, part):
    if first is None:
        return part
    disputed = set(first.disputed | part.disputed)
    fields = {key: val for key, val in first.fields.items() if key not in disputed}
    for key, value in part.fields.items():
        contribute(fields, disputed, key, value)
    # Recompute the obligations after combining. A page that reports a
    # previously absent counter also identifies which other counters matter.
    pages = (first, part)
    profiles = [p.required for p in pages if p.required and "media error counters" not in p.required]
    required = set().union(*(profiles or [p.required or p.gaps for p in pages]))
    conflicts = set(first.conflicts + part.conflicts)
    protocols = {p.protocol for p in pages if p.protocol}
    if len(protocols) > 1:
        conflicts.add("Conflicting health protocols")
    statuses = [p.status_bits for p in pages if p.status_bits is not None]
    return replace(first, fields=fields, gaps=tuple(sorted(required - fields.keys())),
                   required=tuple(sorted(required)), disputed=frozenset(disputed),
                   optional=tuple(sorted(set(first.optional) & set(part.optional))),
                   protocol=min(protocols, default=None), attachment=first.attachment or part.attachment,
                   unit_serial=first.unit_serial or part.unit_serial,
                   status_bits=(statuses[0] | statuses[-1]) if statuses else None,
                   adverse_evidence=tuple(sorted(set(first.adverse_evidence + part.adverse_evidence))),
                   conflicts=tuple(sorted(conflicts)))


def extra_queries(device, first):
    path = str(device.path)

    if device.transport == "nvme" or device.path.name.startswith("nvme"):
        yield ("nvme", "smart-log", "-o", "json", path)
    elif device.transport == "mmc" or device.path.name.startswith("mmcblk"):
        yield ("mmc", "extcsd", "read", path)
    elif first.protocol == "ATA" or "reallocated" in first.gaps or "reallocated" in first.fields:
        if "pending" in first.gaps or "percentage_used" in first.gaps:
            yield ("smartctl", "-i", "-j", "-l", "defects", "-l", "devstat,7", path)
    elif device.path.name.startswith("sd") or first.protocol in ("SCSI", "SAS"):
        if first.protocol in ("SCSI", "SAS"):
            logs = []
            if "pending" not in first.fields:
                logs.extend(("-l", "defects", "-l", "background"))
            if "percentage_used" in first.gaps:
                logs.extend(("-l", "ssd"))
            if logs:
                yield ("smartctl", "-i", "-j", *logs, path)
            if not {"read_uncorrected", "write_uncorrected"}.intersection(first.gaps):
                return
        if device.transport == "usb":
            yield ("smartctl", "-a", "-j", "-d", "sat", path)
        for page in ("3", "2"):
            yield ("sg_logs", "--page=" + page, path)


def confirm_unit(plan, commands):
    """Re-read the unit, particularly when Linux identifies only a bridge."""
    expected = plan.initial_health.unit_serial
    if not expected:
        return
    device = plan.device
    options = [()]
    if device.transport == "usb":
        options.append(("-d", "sat"))
    for extra in options:
        reply = commands.run(("smartctl", "-i", "-j", *extra, str(device.path)), timeout=TIMEOUT)
        current = parse_health(device, reply, "confirmation", 0, 0, commands.log)
        if current.unit_serial == expected:
            commands.log.say(f"  Confirmed   Drive unit serial {expected}", "ok")
            return
        if current.unit_serial or "health identity mismatch" in current.gaps:
            raise Unsafe("Drive unit serial changed. No mounts released. Inspect again.")
    raise Unsafe("Cannot re-read the approved unit serial. No mounts released. Inspect again.")


def observe(device, phase, effect_epoch, commands):
    log = commands.log
    log.say("  Collect " + phase + " device health", "action")
    best = None
    status_bits = None
    unit = None
    queries = [("smartctl", "-a", "-j", str(device.path))]
    for index, argv in enumerate(queries):
        if index and ((not best.gaps and "defects" not in argv) or commands.end and phase != "final"):
            break
        reply = commands.run(argv, timeout=TIMEOUT)
        part = parse_page(device, reply, phase, effect_epoch, effect_epoch, log)
        if part.status_bits is not None and not part.status_bits & 3:
            status_bits = (status_bits or 0) | part.status_bits
        if index == 0:
            queries.extend(extra_queries(device, part))
        if part.unit_serial:
            if unit and unit != part.unit_serial:
                part = replace(part, fields={}, gaps=("health identity mismatch",))
            elif not unit and not device.serial:
                log.say(f"    Reported unit serial         {part.unit_serial}")
            unit = part.unit_serial
        if "health identity mismatch" in part.gaps:
            log.say("  Device and health identities disagree", "warn")
            return part
        if not (part.fields or part.adverse_evidence or part.conflicts or part.disputed):
            log.say("    No additional health values" if best and best.fields else
                    "    No usable health values", "warn")
            if best is None:
                best = part
            continue
        best = combine(best, part)
    best = evaluate(replace(best, unit_serial=unit, status_bits=status_bits))
    if best.protocol in ("SCSI", "SAS") and "pending" not in best.fields:
        best = replace(best, optional=best.optional + ("pending defects",))
    for key, value in best.fields.items():
        log.say(f"    {key.replace('_', ' '):<28} {value}")
    for item in best.adverse_evidence + best.conflicts:
        log.say("  " + item, "error")
    if status_bits and status_bits & 224:
        log.say("  SMART reports historical threshold, log or self-test findings", "warn")
    if best.fields.get("percentage_used", 0) >= WEAR_WARN:
        log.say("  Warning — elevated endurance usage", "warn")
    if best.gaps:
        log.say("  Missing   " + ", ".join(best.gaps), "warn")
    return best
