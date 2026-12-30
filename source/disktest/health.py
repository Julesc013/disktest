"""One generic SMART request, followed by relevant read-only queries for gaps."""
import json
import re
from dataclasses import replace

from .model import Health

WEAR_WARN = 50
WEAR_LIMIT = 100
TIMEOUT = 25
ATA = {5: "reallocated", 197: "pending", 198: "offline_uncorrectable"}
NVME = ("critical_warning", "media_errors", "percentage_used", "available_spare",
        "available_spare_threshold")
SCSI = ("grown_defects", "read_uncorrected", "write_uncorrected")


def number(value):
    if type(value) is int and value >= 0:
        return value
    if isinstance(value, str) and re.fullmatch(r"\d{1,39}", value):
        return int(value)
    return None


def mapping(item):
    return item if isinstance(item, dict) else {}


def parse_health(device, reply, phase, sequence, effect_epoch):
    try:
        page = mapping(json.loads(reply.out))
    except (ValueError, RecursionError):
        page = {}
    smart = reply.argv[0] == "smartctl"
    valid = (not reply.timed_out and not reply.helper_error and 0 <= reply.code <= 255
             and (reply.code not in (125, 127) or bool(page)))
    if (not valid or (not smart and reply.code) or
            (smart and (reply.code & 3 or page.get("smartctl", {}) is None))):
        page = {}
    fields, adverse, conflicts = {}, [], []
    if smart and valid and reply.code != 127 and (reply.code & 3) and reply.code & 24:
        conflicts.append("SMART reported faults together with an access error")
    status = mapping(page.get("smart_status")).get("passed")
    if type(status) is bool:
        fields["passed"] = status
    if status is False or (smart and valid and reply.code != 127 and not reply.code & 3 and reply.code & 8):
        adverse.append("Device reports failing SMART health")
    if smart and valid and not reply.code & 3 and reply.code & 16:
        adverse.append("SMART prefailure threshold reached")
    value = page.get("serial_number")
    serial = (value.strip() or None) if isinstance(value, str) else None
    if serial and device.serial and serial != device.serial.strip():
        # Bridges can report another identity. Never assume a matching observation.
        return Health(device.dev_id, phase, sequence, effect_epoch, {}, None,
                      ("health identity mismatch",), ())
    proto = str(mapping(page.get("device")).get("protocol", "")).upper()
    nvme = page if reply.argv[0] == "nvme" else mapping(page.get("nvme_smart_health_information_log"))
    scsi = mapping(page.get("scsi_error_counter_log"))
    required = ["passed", "media error counters"]
    if nvme or proto == "NVME":
        required = list(NVME)
        for key in NVME:
            fields[key] = number(nvme.get(key, nvme.get({"percentage_used": "percent_used",
                                 "available_spare": "avail_spare",
                                 "available_spare_threshold": "spare_thresh"}.get(key))))
    elif scsi or proto in ("SCSI", "SAS") or "scsi_grown_defect_list" in page:
        required = ["passed", *SCSI]
        for op in ("read", "write"):
            fields[op + "_uncorrected"] = number(mapping(scsi.get(op)).get("total_uncorrected_errors"))
        fields["grown_defects"] = number(page.get("scsi_grown_defect_list"))
        fields["percentage_used"] = number(page.get("scsi_percentage_used_endurance_indicator"))
    elif "ata_smart_attributes" in page or proto == "ATA":
        required = ["passed", *ATA.values()]
        rows = mapping(page.get("ata_smart_attributes")).get("table")
        for attr in rows if isinstance(rows, list) else []:
            ident = number(mapping(attr).get("id"))
            if ident in ATA:
                value = number(mapping(attr.get("raw")).get("value"))
                if ATA[ident] in fields and fields[ATA[ident]] != value:
                    conflicts.append("Conflicting " + ATA[ident])
                fields[ATA[ident]] = value
    elif reply.argv[0] == "sg_logs" and not reply.code and valid:
        required = ["passed", *SCSI]
        match = re.search(r"Total uncorrected errors\s*=\s*(\d+)", reply.out, re.I)
        if match:
            op = "read" if "--page=3" in reply.argv else "write"
            fields[op + "_uncorrected"] = number(match[1])
    elif reply.argv[0] == "mmc" and not reply.code and valid:
        required = ["pre_eol", "life_a", "life_b"]
        for field, name in zip(required, ("PRE_EOL_INFO", "DEVICE_LIFE_TIME_EST_TYP_A",
                                          "DEVICE_LIFE_TIME_EST_TYP_B")):
            match = re.search(name + r".*?0x([0-9a-fA-F]+)", reply.out)
            if match:
                fields[field] = int(match[1], 16) or None
    fields = {key: value for key, value in fields.items() if value is not None}
    if fields and (nvme or proto == "NVME"):
        fields["controller_scope"] = True
    if fields.get("percentage_used", 0) >= WEAR_LIMIT:
        adverse.append("Endurance limit reached (percent used)")
    if fields.get("critical_warning", 0) & 0x0D:
        adverse.append("NVMe spare, reliability or read-only warning")
    if fields.get("available_spare", 100) < fields.get("available_spare_threshold", 0):
        adverse.append("Available spare below threshold")
    if fields.get("pre_eol") == 3 or any(fields.get(k) == 11 for k in ("life_a", "life_b")):
        adverse.append("eMMC lifetime limit reached")
    if device.medium == "SSD" and "percentage_used" not in required and reply.argv[0] != "mmc":
        required.append("percentage_used")
    optional = () if "power_on_time" in page else ("power-on time",)
    return Health(device.dev_id, phase, sequence, effect_epoch, fields,
                  reply.code if smart else None, tuple(k for k in required if k not in fields),
                  tuple(adverse), optional, tuple(conflicts), serial)


def queries(device):
    path = str(device.path)
    yield ("smartctl", "-a", "-j", path)
    if device.transport == "nvme" or device.path.name.startswith("nvme"):
        yield ("nvme", "smart-log", "-o", "json", path)
    elif device.transport == "mmc" or device.path.name.startswith("mmcblk"):
        yield ("mmc", "extcsd", "read", path)
    elif device.path.name.startswith("sd"):
        if device.transport == "usb":
            yield ("smartctl", "-a", "-j", "-d", "sat", path)
        for page in ("3", "2"):
            yield ("sg_logs", "--page=" + page, path)


def observe(device, phase, effect_epoch, commands):
    log = commands.log
    log.say("  Collect " + phase + " device health", "action")
    best = None
    unit = None
    for index, argv in enumerate(queries(device)):
        if index and (not best.gaps or commands.end and phase != "final"):
            break
        reply = commands.run(argv, timeout=TIMEOUT)
        part = parse_health(device, reply, phase, effect_epoch, effect_epoch)
        if part.unit_serial:
            if unit and unit != part.unit_serial:
                part = replace(part, fields={}, gaps=("health identity mismatch",))
            elif not unit and not device.serial:
                log.say(f"    Reported unit serial         {part.unit_serial}")
            unit = part.unit_serial
        if "health identity mismatch" in part.gaps:
            log.say("  Device and health identities disagree", "warn")
            return part
        if not part.fields and not part.adverse_evidence and not part.conflicts:
            log.say("    No usable health values", "warn")
            if best is None:
                best = part
            continue
        if best is None or not best.fields:
            previous = best.adverse_evidence if best else ()
            prior = best.conflicts if best else ()
            best = replace(part, adverse_evidence=previous + part.adverse_evidence,
                           conflicts=prior + part.conflicts)
        else:
            conflicts = tuple("Conflicting " + k for k in part.fields.keys() & best.fields.keys()
                              if part.fields[k] != best.fields[k])
            fields = {**part.fields, **best.fields}
            best = replace(best, fields=fields, gaps=tuple(k for k in best.gaps if k not in fields),
                           adverse_evidence=best.adverse_evidence + part.adverse_evidence,
                           conflicts=best.conflicts + part.conflicts + conflicts)
    best = replace(best, unit_serial=unit)
    for key, value in best.fields.items():
        log.say(f"    {key.replace('_', ' '):<28} {value}")
    for item in best.adverse_evidence + best.conflicts:
        log.say("  " + item, "error")
    if best.fields.get("percentage_used", 0) >= WEAR_WARN:
        log.say("  Warning — elevated endurance usage", "warn")
    if best.gaps:
        log.say("  Missing   " + ", ".join(best.gaps), "warn")
    log.record("health", phase=phase, fields=dict(best.fields), gaps=best.gaps,
               adverse=best.adverse_evidence, effect_epoch=effect_epoch)
    return best
