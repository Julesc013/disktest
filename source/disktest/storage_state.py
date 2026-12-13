"""Fresh target-consumer and kernel event observations."""
import dataclasses
import errno
import math
import os
import re
import stat
import time
from pathlib import Path

from . import constants
from . import models
from . import runtime_errors
from . import text_formatting
from . import value_parsing


def kernel_fault_line(line):
    """Recognize events, not kernel help text or ordinary counter labels."""
    if "\n" in line:
        return any(kernel_fault_line(part) for part in line.splitlines())
    if re.search(r"(?:echo\s+0\s*>\s*|disables? this message).*hung_task_timeout_secs|hung_task_timeout_secs.*(?:disables? this message|to disable)", line, re.I):
        return False
    if re.match(r"^\s*(?:No errors|Error counter log|Non-medium error count|.*(?:error|timeout) (?:count|limit|setting):\s*\d+\s*$)", line, re.I):
        return False
    return bool(re.search(r"\b(?:error|reset|timeout|timed out|failed|failure|blocked for more than)\b|DID_(?:TIME_OUT|ERROR|RESET)|Sense Key\s*:|Add\. Sense:\s*Defect list not found", line, re.I))


def kernel_event_scope(line, device):
    """Attribute explicit endpoints before shared topology; help text is not a fault."""
    if not kernel_fault_line(line) and "hung_task_timeout_secs" in line:
        return "boilerplate"
    def token(value):
        return bool(value and re.search(r"(?<![A-Za-z0-9_])" + re.escape(value) + r"(?![A-Za-z0-9_])", line))
    name = device.kname or Path(device.path).name
    partition = r"p[0-9]+" if device.protocol == "nvme" else r"[0-9]+"
    if name and re.search(r"(?<![A-Za-z0-9_])" + re.escape(name) + r"(?:" + partition + r")?(?![A-Za-z0-9_])", line):
        return "target"
    parts = Path(device.sys_path).parts
    if any(token(part) for part in parts if re.fullmatch(r"\d+:\d+:\d+:\d+", part)):
        return "target"
    shared = {Path(device.controller).name if device.controller else ""}
    shared.update(part for part in parts if re.fullmatch(r"(?:ata|host|nvme)\d+|[0-9a-fA-F]{4}:[0-9a-fA-F]{2}:[0-9a-fA-F]{2}\.[0-7]", part))
    # An isolated error on a named neighbour is not promoted to this target's
    # error merely because the message mentions the same HBA. Explicit
    # controller-wide resets remain shared evidence.
    other_endpoint = re.search(r"\b(?:sd[a-z]+[0-9]*|nvme[0-9]+n[0-9]+(?:p[0-9]+)?)\b", line)
    controller_wide = re.search(r"(?:controller|host|HBA).{0,30}(?:reset|failed|failure|offline)|(?:reset|resetting).{0,30}(?:controller|host|HBA)", line, re.I)
    if other_endpoint and not controller_wide:
        return "other"
    if any(token(part) for part in shared):
        return "shared"
    if other_endpoint or re.search(r"\b(?:host[0-9]+|ata[0-9]+|[0-9]+:[0-9]+:[0-9]+:[0-9]+|[0-9a-fA-F]{4}:[0-9a-fA-F]{2}:[0-9a-fA-F]{2}\.[0-7])\b", line):
        return "other"
    return "unattributed"


def kernel_records(text, boot_id="", start_us=None, structured=False):
    """Parse bounded journal evidence, preserving each multiline event atomically.

    Return events and limitations. Missing timestamps are never assigned the
    current time. Event-time identity is limited to the retained target epoch;
    live replacement detection invalidates that epoch in the executor.
    """
    records, gaps = [], []
    cursors = {}
    for line in text.splitlines():
        if not line.strip() or line.startswith("-- No entries --") or line.startswith("-- cursor:"):
            continue
        if not structured:
            records.append({"message": line, "cursor": "", "monotonic_us": None})
            continue
        try:
            row = value_parsing.strict_json_loads(line)
            if not isinstance(row, dict) or not isinstance(row.get("MESSAGE"), str):
                raise ValueError("message is not a text object")
            stamp = row.get("__MONOTONIC_TIMESTAMP", row.get("_MONOTONIC_TIMESTAMP"))
            if not isinstance(stamp, str) or not re.fullmatch(r"[0-9]{1,20}", stamp):
                raise ValueError("monotonic timestamp missing or malformed")
            stamp = int(stamp)
            if boot_id and row.get("_BOOT_ID") != boot_id:
                gaps.append("Kernel entry boot identity differs from this session; not attributed to the target")
                continue
            if start_us is not None and stamp < start_us:
                continue
            cursor = row.get("__CURSOR", "")
            if not isinstance(cursor, str):
                raise ValueError("journal cursor is malformed")
            record = {"message": row["MESSAGE"], "cursor": cursor, "monotonic_us": stamp,
                      "boot_id": row.get("_BOOT_ID", "")}
            for source, key in (("_SOURCE_MONOTONIC_TIMESTAMP", "source_monotonic_us"),
                                ("_SOURCE_BOOTTIME_TIMESTAMP", "source_boottime_us"),
                                ("_SOURCE_REALTIME_TIMESTAMP", "source_realtime_us"),
                                ("__REALTIME_TIMESTAMP", "realtime_us")):
                raw = row.get(source)
                if raw is not None:
                    if not isinstance(raw, str) or not re.fullmatch(r"[0-9]{1,20}", raw):
                        record["clock_fields_invalid"] = True
                        gaps.append("Kernel source clock field is malformed: " + source)
                    else:
                        record[key] = int(raw)
            if not cursor:
                record["cursor_conflict"] = True
                gaps.append("Structured kernel evidence has no journal cursor")
            elif cursor in cursors:
                if record == cursors[cursor]:
                    continue  # One repeated byte-identical record is not new evidence.
                record["cursor_conflict"] = True
                gaps.append("One kernel cursor refers to conflicting journal records")
            else:
                cursors[cursor] = record
            records.append(record)
        except (ValueError, TypeError, runtime_errors.CheckError, RecursionError) as exc:
            gaps.append("Kernel event could not be attributed: " + str(exc))
    return records, list(dict.fromkeys(gaps))


@dataclasses.dataclass(frozen=True)
class KernelDiagnosticPair:
    first: int
    last: int
    endpoint: str
    tag: int
    attribution: str
    command_id: str = ""


def scsi_diagnostic_pairs(records, device, command_observations, boot_id):
    """Retain a bounded exact same-tag recovered/defect-list pair.

    Only adjacent, timestamped records on the bound endpoint and boot may
    associate. A reused tag, missing interval, unrelated command or additional
    native sense text cannot be converted into a benign optional failure.
    Even a correlated candidate is an open finding, not a health exemption.
    """
    if device.protocol != "scsi" or not isinstance(boot_id, str) or not re.fullmatch(r"[0-9a-f]{32}", boot_id):
        return ()
    endpoint = next((part for part in reversed(Path(device.sys_path).parts)
                     if re.fullmatch(r"\d+:\d+:\d+:\d+", part)), None)
    name = device.kname or Path(device.path).name
    if not endpoint or not name:
        return ()
    prefix = r"sd " + re.escape(endpoint) + r": \[" + re.escape(name) + r"\] tag#(\d+) "
    first = re.compile(prefix + r"Sense Key\s*:\s*Recovered Error\s*\[current\]")
    last = re.compile(prefix + r"Add\. Sense:\s*Defect list not found")
    intervals = []
    for item in command_observations:
        if not isinstance(item, dict) or item.get("kind") == "synthetic":
            continue
        provenance = item.get("provenance") or {}
        context = item.get("target_context") or {}
        argv = item.get("argv", ())
        if (not isinstance(argv, (tuple, list)) or not argv or Path(argv[0]).name != "smartctl"
                or argv[-1] != device.path or not any(option in argv for option in ("-x", "-a", "-A", "--xall", "--all", "--attributes"))
                or any(option in argv for option in ("-t", "--test"))
                or context.get("binding") != "observed-device" or context.get("path") != device.path
                or context.get("diskseq") != device.diskseq or context.get("major_minor") != device.major_minor
                or tuple(context.get("identity", ())) != tuple(device.identity())
                or item.get("complete") is not True or item.get("actor_state") != "terminated"):
            continue
        start, end = provenance.get("started_monotonic"), provenance.get("finished_monotonic")
        identifier = item.get("command_id")
        if (type(start) in (int, float) and type(end) in (int, float) and math.isfinite(start)
                and math.isfinite(end) and start <= end and isinstance(identifier, str) and identifier):
            intervals.append((start * 1000000, end * 1000000, identifier))
    out = []
    for index, record in enumerate(records):
        rows = record["message"].splitlines()
        if len(rows) not in (1, 2):
            continue
        a = first.fullmatch(rows[0].strip())
        if a is None:
            continue
        fin = index if len(rows) == 2 else index + 1
        if fin >= len(records):
            continue
        other = records[fin]
        detail = rows[1].strip() if len(rows) == 2 else other["message"].strip()
        b = last.fullmatch(detail)
        x, y = record.get("monotonic_us"), other.get("monotonic_us")
        if (b is None or a[1] != b[1] or record.get("boot_id") != boot_id or other.get("boot_id") != boot_id
                or type(x) is not int or type(y) is not int or not 0 <= y - x <= 250000):
            continue
        # Capture-time association is not a verified CDB trace. Keep this
        # candidate open even when exactly one owned attribute query overlaps.
        matched = [identifier for start, end, identifier in intervals if start <= x <= y <= end]
        identifier = matched[0] if len(matched) == 1 else ""
        out.append(KernelDiagnosticPair(index, fin, endpoint, int(a[1]),
            "attribute-query-interval" if identifier else "command-unresolved", identifier))
    return tuple(out)



@dataclasses.dataclass(frozen=True)
class KernelMediaIncident:
    indices: tuple
    endpoint: str
    tag: int
    direction: str
    request_start: object
    request_bytes: object
    reported_byte: object
    attribution: str
    command_id: str
    causes: tuple


def _cdb_extent(text, device):
    """Decode exactly the recorded read/write CDB, in the device's LBA units."""
    match = re.fullmatch(r"CDB:\s*(Read|Write)\((10|16)\)\s+([0-9a-fA-F ]+)", text.strip())
    if match is None:
        return "", None, None
    direction = match[1].lower()
    try:
        data = bytes.fromhex(match[3])
        if len(data) != int(match[2]) or data[0] != {
                ("read", 10): 0x28, ("write", 10): 0x2a,
                ("read", 16): 0x88, ("write", 16): 0x8a}[direction, len(data)]:
            return direction, None, None
        lba, count = ((int.from_bytes(data[2:6], "big"), int.from_bytes(data[7:9], "big"))
                      if len(data) == 10 else
                      (int.from_bytes(data[2:10], "big"), int.from_bytes(data[10:14], "big")))
        if type(device.logical) is not int or device.logical <= 0 or type(device.size) is not int:
            return direction, None, None
        start, length = lba * device.logical, count * device.logical
        if length <= 0 or start + length > min(device.size, 2 ** 63 - 1):
            return direction, None, None
        return direction, start, length
    except (ValueError, KeyError, IndexError):
        return direction, None, None


def _clock_conflict(records, start=None, end=None):
    # A source clock may differ from reception in an unestablished domain.
    # Never translate it by a guessed offset. Both monotonic values must
    # independently fit the same candidate interval to make that association.
    for record in records:
        if record.get("clock_fields_invalid") or record.get("cursor_conflict"):
            return True
        source = record.get("source_monotonic_us")
        if source is not None:
            if start is None or end is None:
                if source != record["monotonic_us"]:
                    return True
            elif not start <= source <= end:
                return True
        # BOOTTIME and MONOTONIC may differ across suspend. Without an
        # independently measured conversion it cannot establish identity.
        if "source_boottime_us" in record and record["source_boottime_us"] != record["monotonic_us"]:
            return True
    return False


def scsi_media_incidents(records, device, command_observations, boot_id, target_epoch=None, parent_endpoint=None):
    """Group target medium-error request evidence before keyword filtering.

    All returned groups are observations, not physical defect attribution or
    write authority. A tag is only a request-local correlation key. The
    untagged block error position is joined only to one bounded matching CDB
    with the same endpoint, direction, boot and nearby reception timestamps.
    """
    from . import surface_recovery
    endpoint = next((part for part in reversed(Path(device.sys_path).parts)
                     if re.fullmatch(r"\d+:\d+:\d+:\d+", part)), "")
    name = device.kname or Path(device.path).name
    if not endpoint or not name or not isinstance(boot_id, str) or not re.fullmatch(r"[0-9a-f]{32}", boot_id):
        return ()
    prefix = re.compile(r"sd " + re.escape(endpoint) + r": \[" + re.escape(name) + r"\] tag#(\d+) (.+)")
    block = re.compile(r"(?:critical )?medium error, dev " + re.escape(name) +
                       r", sector (\d+) op 0x[0-9a-fA-F]+:\((READ|WRITE)\)(?: .*)?", re.I)
    groups, active, untagged = [], {}, []
    for index, record in enumerate(records):
        stamp = record.get("monotonic_us")
        if record.get("boot_id") != boot_id or type(stamp) is not int:
            continue
        lines = record["message"].splitlines()
        rows = [prefix.fullmatch(line.strip()) for line in lines]
        if len(lines) == 1:
            candidate = block.fullmatch(lines[0].strip())
            if candidate is not None:
                untagged.append((index, stamp, int(candidate[1]) * 512, candidate[2].lower()))
                continue
        if not rows or any(row is None for row in rows) or len({row[1] for row in rows}) != 1:
            continue
        details = [row[2] for row in rows]
        # Never absorb unrelated native messages into a diagnosis.
        if any(not re.match(r"(?:FAILED Result:|Sense Key\s*:|Add\. Sense:|CDB:)", detail) for detail in details):
            continue
        tag = int(rows[0][1])
        group = active.get(tag)
        if (group is None or not 0 <= stamp - group["last"] <= 250000
                or any(detail.startswith("FAILED Result:") for detail in details)):
            group = dict(tag=tag, indices=[], details=[], first=stamp, last=stamp,
                         direction="", start=None, length=None, reported=None, invalid_cdb=False)
            active[tag] = group
            groups.append(group)
        group["indices"].append(index)
        group["details"].extend(details)
        group["last"] = stamp
        for detail in details:
            if detail.startswith("CDB:"):
                direction, start, length = _cdb_extent(detail, device)
                if group["direction"] or group["invalid_cdb"]:
                    # Repeated/conflicting CDB under one tag has no unique
                    # identity without an independently closed request.
                    group["invalid_cdb"] = True
                    group["start"], group["length"] = None, None
                else:
                    group.update(direction=direction, start=start, length=length)
                    group["invalid_cdb"] = start is None
    media = [group for group in groups if any(
        re.fullmatch(r"Sense Key\s*:\s*Medium Error\s*\[current\]", detail, re.I)
        or re.fullmatch(r"Add\. Sense:\s*Unrecovered (?:read|write) error(?:.*)", detail, re.I)
        for detail in group["details"])]
    # Untagged sectors are in Linux's fixed 512-byte units. They cannot confer
    # an exact physical location even when uniquely consistent with a CDB.
    for index, stamp, reported, direction in untagged:
        matches = [group for group in groups if group["start"] is not None
                   and group["direction"] == direction
                   and group["start"] <= reported < group["start"] + group["length"]
                   and 0 <= stamp - group["last"] <= 250000]
        if (len(matches) == 1 and matches[0] in media
                and matches[0]["reported"] is None):
            group = matches[0]
            group["reported"] = reported
            group["indices"].append(index)
            group["last"] = stamp
    intervals = []
    for item in command_observations:
        if not isinstance(item, dict) or item.get("kind") == "synthetic":
            continue
        context, provenance = item.get("target_context") or {}, item.get("provenance") or {}
        if (context.get("binding") != "observed-device" or context.get("path") != device.path
                or context.get("diskseq") != device.diskseq or context.get("major_minor") != device.major_minor
                or tuple(context.get("identity") or ()) != tuple(device.identity())
                or target_epoch is None or context.get("epoch") != target_epoch
                or item.get("complete") is not True or item.get("actor_state") != "terminated"
                or type(item.get("status")) is not int or item["status"] == 0
                or item.get("cleanup_causes")):
            continue
        argv = item.get("argv")
        if not isinstance(argv, (list, tuple)) or not argv:
            continue
        extent = surface_recovery.checked_extent(argv, device.logical)
        # Parent endpoint must be the live path or Execution's independently
        # bound descriptor. A child scope needs an independently verified map.
        if extent is None or extent.endpoint not in (device.path, parent_endpoint):
            continue
        start, end = provenance.get("started_monotonic"), provenance.get("finished_monotonic")
        identifier = item.get("command_id")
        if (type(start) in (int, float) and type(end) in (int, float)
                and math.isfinite(start) and math.isfinite(end) and start <= end
                and isinstance(identifier, str) and identifier):
            intervals.append((start * 1000000, end * 1000000, identifier, extent))
    result = []
    for group in media:
        relevant = [records[index] for index in group["indices"]]
        candidates = []
        if group["start"] is not None:
            for start, end, identifier, extent in intervals:
                direction = "write" if extent.mode in ("zero", "sample") else "read"
                if (direction == group["direction"]
                        and extent.offset <= group["start"] < group["start"] + group["length"] <= extent.offset + extent.length
                        and start <= group["first"] <= group["last"] <= end):
                    candidates.append((start, end, identifier))
        clock = (_clock_conflict(relevant, candidates[0][0], candidates[0][1]) if len(candidates) == 1
                 else _clock_conflict(relevant))
        identifier = (candidates[0][2] if len(candidates) == 1 and not clock
                      and all("source_monotonic_us" in record for record in relevant) else "")
        causes = ["media"]
        # A simultaneous host/driver problem cannot be hidden by medium sense.
        for detail in group["details"]:
            if ((detail.startswith("FAILED Result:") and (
                    re.search(r"\bhostbyte=(?!DID_OK\b)\S+", detail) or
                    re.search(r"\bdriverbyte=(?!DRIVER_OK\b|DRIVER_SENSE\b)\S+", detail)))
                    or re.search(r"\b(?:reset|timeout|timed out|aborted command)\b", detail, re.I)):
                causes.append("connection")
                break
        result.append(KernelMediaIncident(tuple(group["indices"]), endpoint, group["tag"], group["direction"],
            group["start"], group["length"], group["reported"],
            "clock-unresolved" if clock else "command-interval-candidate" if identifier else "command-unresolved",
            identifier, tuple(causes)))
    return tuple(result)


def validate_scratch_binding(expected, children):
    """A reviewed scratch range is an identity, not just a reusable node name."""
    if expected is None:
        return
    def binding(child):
        return (child.path, child.major_minor, child.start, child.size)
    if len(children) != 1 or binding(children[0]) != binding(expected):
        raise runtime_errors.IdentityConflict("Scratch partition binding changed: expected the reviewed path, device number, start and length with no additional children")


def process_identity_evidence(process, descriptor=None):
    """Bounded attribution of an observed foreign opener; never authority.

    Vanished, reused or unreadable fields stay explicit. A name alone never
    identifies an owned worker and cannot authorize signalling a foreign PID.
    """
    process = Path(process)
    evidence = {"pid": int(process.name), "unreadable": [], "identity_stable": False}
    def read_fields():
        with open(process / 'stat', 'r', encoding='utf-8') as handle:
            raw = handle.read(8193)
        if len(raw) > 8192 or ')' not in raw:
            raise ValueError('Invalid process identity')
        fields = raw[raw.rfind(')') + 2:].split()
        if len(fields) < 20:
            raise ValueError('Incomplete process identity')
        return {"ppid": int(fields[1]), "pgid": int(fields[2]),
                "sid": int(fields[3]), "start_ticks": int(fields[19])}
    try:
        evidence.update(read_fields())
    except (OSError, ValueError, UnicodeError):
        evidence['unreadable'].append('process-stat')
    try:
        evidence['uid'] = process.stat().st_uid
    except OSError:
        evidence['unreadable'].append('uid')
    try:
        evidence['executable'] = text_formatting.safe_text(os.readlink(str(process / 'exe')))[:512]
    except OSError:
        evidence['unreadable'].append('executable')
    def descriptor_flags():
        with open(process / 'fdinfo' / evidence['fd'], 'r', encoding='ascii') as handle:
            raw = handle.read(8193)
        match = re.search(r'(?m)^flags:[ \t]*([0-7]{1,16})[ \t]*$', raw)
        if len(raw) > 8192 or match is None:
            raise ValueError('Incomplete descriptor flags')
        return match.group(1)

    if descriptor is not None:
        evidence['fd'] = Path(descriptor).name
        try:
            evidence['endpoint'] = text_formatting.safe_text(os.readlink(str(descriptor)))[:512]
        except OSError:
            evidence['unreadable'].append('endpoint')
        try:
            evidence['fd_flags_octal'] = descriptor_flags()
        except (OSError, ValueError, UnicodeError):
            evidence['unreadable'].append('fd-flags')
    if 'start_ticks' in evidence:
        try:
            current = read_fields()
            evidence['identity_stable'] = current['start_ticks'] == evidence['start_ticks']
            if not evidence['identity_stable']:
                evidence['unreadable'].append('identity-changed-during-observation')
        except (OSError, ValueError, UnicodeError):
            evidence['unreadable'].append('identity-recheck')
    if descriptor is not None:
        try:
            info = Path(descriptor).stat()
            evidence['rechecked_device_number'] = "%s:%s" % (os.major(info.st_rdev), os.minor(info.st_rdev))
            evidence['rechecked_block'] = stat.S_ISBLK(info.st_mode)
            evidence['descriptor_stable'] = (descriptor_flags() == evidence.get('fd_flags_octal')
                and text_formatting.safe_text(os.readlink(str(descriptor)))[:512] == evidence.get('endpoint'))
        except (FileNotFoundError, ProcessLookupError):
            evidence['unreadable'].append('descriptor-recheck')
            try:
                Path(descriptor).stat()
            except (FileNotFoundError, ProcessLookupError):
                evidence["descriptor_gone"] = True
            except OSError:
                pass
        except (OSError, ValueError, UnicodeError):
            evidence['unreadable'].append('descriptor-recheck')
        if evidence.get("identity_stable"):
            try:
                evidence["identity_stable"] = read_fields()["start_ticks"] == evidence["start_ticks"]
            except (OSError, ValueError, UnicodeError):
                evidence["identity_stable"] = False
    return evidence


def waitable_reader(evidence, device_number):
    """A reader is a wait candidate only on the exact whole block endpoint.

    A read-only FD can still issue ioctls. No pathname, daemon, PID, UID or
    access mode authorizes concurrent work or a retry of an uncertain write.
    """
    flags = evidence.get("fd_flags_octal", "")
    if not (isinstance(flags, str) and re.fullmatch(r"[0-7]{1,16}", flags)):
        return False
    mode = int(flags, 8)
    return (mode & os.O_ACCMODE == os.O_RDONLY
            and not mode & getattr(os, "O_PATH", 0)
            and evidence.get("identity_stable") is True
            and evidence.get("descriptor_stable") is True
            and not evidence.get("unreadable")
            and evidence.get("rechecked_block") is True
            and evidence.get("rechecked_device_number") == device_number)


class ReaderWaitBudget:
    """Bounded wait at an idle or confirmed suspended worker boundary.

    Two fresh complete clear samples, separated by an interval, are required.
    The cumulative budget resets only after accepted contiguous surface progress.
    Repeated or unproved bytes cannot reset it.
    Hard stops escape immediately. No native command is dispatched here.
    """
    def __init__(self, per_event=30.0, total=600.0, interval=0.25):
        self.per_event, self.total, self.interval = per_event, total, interval
        self.used = 0.0
        self.total_wait = 0.0

    def credit_progress(self):
        self.used = 0.0

    def resolve(self, initial, observe, notice, check, settled=True):
        if initial.stop_details.get("settled_boundary_only") and not settled:
            raise initial
        started = time.monotonic()
        allowance = min(self.per_event, max(0.0, self.total - self.used))
        deadline = started + allowance
        clear = 0
        try:
            if allowance > 0:
                notice("waiting", initial, allowance)
            # Bound even on a faulty clock. Observation itself is supervised.
            for _ in range(max(0, math.ceil(allowance / self.interval)) + 1):
                check()
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    break
                time.sleep(min(self.interval, remaining))
                check()
                if time.monotonic() >= deadline:
                    break
                try:
                    state = observe()
                except runtime_errors.ReaderContention as candidate:
                    if candidate.stop_details.get("settled_boundary_only") and not settled:
                        raise
                    clear = 0
                    continue
                if time.monotonic() > deadline:
                    break
                clear += 1
                if clear == 2:
                    check()
                    notice("cleared", initial, time.monotonic() - started)
                    return state
            notice("expired", initial, time.monotonic() - started)
            raise runtime_errors.TargetStateStop("consumer-conflict",
                "Target readers did not clear within the bounded ownership wait; no further workload authorized",
                initial.stop_details)
        finally:
            elapsed = max(0.0, time.monotonic() - started)
            self.used += elapsed
            self.total_wait += elapsed


def collect_target_state(device, pins=None, owned_pids=(), owned_pgid=None,
                         proc_root="/proc", sys_root="/sys", sensor_paths=(), expected_child=None):
    """One bounded worker observation; unrelated process/device churn is benign.

    Only target device numbers are compared. Namespace deduplication avoids
    rereading the usual shared mount table. A vanished foreign fd is a normal
    race; inaccessible persistent consumer evidence remains an explicit hold.
    The caller supervises this whole batch, including filesystem operations.
    """
    proc, sysfs = Path(proc_root), Path(sys_root)
    syspath = Path(device.sys_path)
    def required_text(path, stop_kind="observer-unavailable"):
        try:
            with open(path, "r", encoding="utf-8", errors="strict") as handle:
                value = handle.read(4 * constants.MIB + 1)
            if len(value) > 4 * constants.MIB:
                raise runtime_errors.TargetStateStop("observer-unavailable", "Target observation exceeds its bounded input: " + str(path))
            return value.strip()
        except (OSError, UnicodeError) as exc:
            cause = stop_kind if isinstance(exc, OSError) and exc.errno in (errno.ENOENT, errno.ENODEV) else "observer-unavailable"
            raise runtime_errors.TargetStateStop(cause, "Cannot establish current target state: %s: %s" % (path, exc), {"path": str(path), "errno": exc.errno if isinstance(exc, OSError) else None}) from exc
    if required_text(syspath / "dev", "device-unavailable") != device.major_minor:
        raise runtime_errors.TargetStateStop("identity-changed", "Target device number changed during the operation")
    if device.diskseq and required_text(syspath / "diskseq", "device-unavailable") != device.diskseq:
        raise runtime_errors.TargetStateStop("identity-changed", "Device disappeared or instance changed during the operation")
    for relative, expected, factor in (("size", device.size, 512),
                                       ("queue/logical_block_size", device.logical, 1),
                                       ("queue/physical_block_size", device.physical, 1)):
        raw = required_text(syspath / relative, "device-unavailable")
        if not raw.isdecimal() or int(raw) * factor != expected:
            raise runtime_errors.TargetStateStop("geometry-changed", "Target geometry changed during the operation: " + relative, {"field": relative, "expected": expected, "observed": raw})
    for path, descriptor in (pins or {}).items():
        fd = int(str(descriptor).rsplit("/", 1)[-1])
        try:
            opened, named = os.fstat(fd), os.stat(path)
        except OSError as exc:
            raise runtime_errors.TargetStateStop("device-unavailable", "Target descriptor or path became unavailable", {"path": path, "errno": exc.errno}) from exc
        if not stat.S_ISBLK(opened.st_mode) or not stat.S_ISBLK(named.st_mode) or named.st_rdev != opened.st_rdev:
            raise runtime_errors.TargetStateStop("identity-changed", "Target descriptor binding changed during the operation")
    ids = {device.major_minor}
    observed_children = []
    # Observe current children: our own approved metadata operations can replace
    # old children. Mount/holder/open checks still cover newly appearing children.
    for child in syspath.iterdir():
        try:
            if (child / "partition").is_file():
                ident = required_text(child / "dev")
                if not re.fullmatch(r"\d+:\d+", ident):
                    raise runtime_errors.TargetStateStop("observer-unavailable", "Current child device identity is malformed")
                ids.add(ident)
                if expected_child is not None:
                    start = required_text(child / "start")
                    size = required_text(child / "size")
                    if not re.fullmatch(r"[0-9]+", start) or not re.fullmatch(r"[0-9]+", size) or int(size) <= 0:
                        raise runtime_errors.TargetStateStop("observer-unavailable", "Scratch partition geometry is unavailable or malformed")
                    # sysfs start/size are always in 512-byte units, independent
                    # of the drive's logical-sector length.
                    observed_children.append(models.Child(str(Path(expected_child.path).parent / child.name),
                                                   ident, int(start) * 512, int(size) * 512))
        except FileNotFoundError:
            continue
    if expected_child is not None:
        try:
            validate_scratch_binding(expected_child, observed_children)
        except runtime_errors.CheckError as exc:
            raise runtime_errors.TargetStateStop("identity-changed", str(exc)) from exc
        try:
            named = os.stat(expected_child.path)
        except OSError as exc:
            raise runtime_errors.TargetStateStop("device-unavailable", "Scratch partition device node became unavailable") from exc
        number = "%s:%s" % (os.major(named.st_rdev), os.minor(named.st_rdev))
        if not stat.S_ISBLK(named.st_mode) or number != expected_child.major_minor:
            raise runtime_errors.TargetStateStop("identity-changed", "Scratch partition device-node binding changed")
    for ident in ids:
        directory = sysfs / "dev/block" / ident / "holders"
        try:
            names = sorted(item.name for item in directory.iterdir())
            if names:
                raise runtime_errors.TargetStateStop("target-holder", "A storage holder is using the target during the operation", {"device_number": ident, "holders": names[:64]})
        except OSError as exc:
            raise runtime_errors.TargetStateStop("observer-unavailable", "Target holder state is unavailable: " + str(exc)) from exc
    management_ids = set()
    for endpoint in dict.fromkeys(path for path in (device.sg, device.controller) if path and path != device.path):
        try:
            info = os.stat(endpoint)
        except OSError as exc:
            raise runtime_errors.TargetStateStop("device-unavailable", "Target management endpoint became unavailable: %s: %s" % (endpoint, exc)) from exc
        if not stat.S_ISCHR(info.st_mode):
            raise runtime_errors.TargetStateStop("identity-changed", "Target management endpoint is no longer a character device: " + endpoint)
        management_ids.add("%s:%s" % (os.major(info.st_rdev), os.minor(info.st_rdev)))
    skipped_pids = set(owned_pids) | {os.getpid()}
    seen_namespaces = set()
    consumers = []
    processes = 0
    for process in proc.iterdir():
        if not process.name.isdecimal():
            continue
        processes += 1
        if processes > 65536:
            raise runtime_errors.TargetStateStop("observer-unavailable", "Consumer inventory exceeds the bounded process limit")
        try:
            namespace = (process / "ns/mnt").stat()
            nsid = (namespace.st_dev, namespace.st_ino)
            if nsid not in seen_namespaces:
                # Read directly here so disappearance of the process is benign.
                with open(process / "mountinfo", "r", encoding="utf-8") as handle:
                    mounts = handle.read(4 * constants.MIB + 1)
                if len(mounts) > 4 * constants.MIB:
                    raise runtime_errors.TargetStateStop("observer-unavailable", "Mount namespace inventory exceeds its bounded input")
                for line in mounts.splitlines():
                    fields = line.split()
                    separator = fields.index("-") if "-" in fields else -1
                    if (len(fields) < 10 or separator < 6 or len(fields) != separator + 4
                            or not fields[0].isdecimal() or not fields[1].isdecimal()
                            or not re.fullmatch(r"\d+:\d+", fields[2])
                            or not fields[3].startswith("/") or not fields[4].startswith("/")):
                        raise runtime_errors.TargetStateStop("observer-unavailable", "Mount namespace evidence is malformed")
                    if fields[2] in ids:
                        raise runtime_errors.TargetStateStop("target-mounted", "Target or child was mounted during the operation", {"device_number": fields[2], "mountpoint": text_formatting.safe_text(fields[4])[:512], "namespace_observer_pid": int(process.name)})
                seen_namespaces.add(nsid)
            pid = int(process.name)
            if pid in skipped_pids or owned_pgid is not None and os.getpgid(pid) == owned_pgid:
                continue
            for count, entry in enumerate((process / "fd").iterdir(), 1):
                if count > 65536:
                    raise runtime_errors.TargetStateStop("observer-unavailable", "Consumer descriptor inventory exceeds its bounded input")
                try:
                    info = entry.stat()
                except (FileNotFoundError, ProcessLookupError):
                    continue
                if stat.S_ISBLK(info.st_mode) or stat.S_ISCHR(info.st_mode):
                    ident = "%s:%s" % (os.major(info.st_rdev), os.minor(info.st_rdev))
                    if (stat.S_ISBLK(info.st_mode) and ident in ids or
                            stat.S_ISCHR(info.st_mode) and ident in management_ids):
                        if len(consumers) >= 64:
                            raise runtime_errors.TargetStateStop("observer-unavailable", "Target consumer inventory exceeds the bounded descriptor limit")
                        record = process_identity_evidence(process, entry)
                        record.update(device_number=ident,
                                      whole_block=stat.S_ISBLK(info.st_mode) and ident == device.major_minor)
                        record["waitable_reader"] = record["whole_block"] and waitable_reader(record, ident)
                        flags = record.get("fd_flags_octal", "")
                        # When an opener actually vanished during collection,
                        # an idle boundary can re-observe from scratch. Never
                        # use this weaker evidence to resume a live worker.
                        mode = int(flags, 8) if flags else None
                        record["boundary_only"] = bool(record["whole_block"] and record.get("descriptor_gone")
                            and (mode is None or mode & os.O_ACCMODE == os.O_RDONLY and not mode & getattr(os, "O_PATH", 0)))
                        consumers.append(record)
        except (FileNotFoundError, ProcessLookupError):
            continue
        except (OSError, UnicodeError) as exc:
            raise runtime_errors.TargetStateStop("observer-unavailable", "Cannot establish current consumer ownership: " + str(exc)) from exc
    swaps = required_text(proc / "swaps")
    if not swaps or swaps.splitlines()[0].split() != ["Filename", "Type", "Size", "Used", "Priority"]:
        raise runtime_errors.TargetStateStop("observer-unavailable", "Current swap evidence is malformed")
    for line in swaps.splitlines()[1:]:
        fields = line.split()
        if not fields:
            continue
        if (len(fields) != 5 or fields[1] not in ("file", "partition")
                or not fields[2].isdecimal() or not fields[3].isdecimal()
                or not re.fullmatch(r"-?\d+", fields[4]) or not fields[0].startswith("/")):
            raise runtime_errors.TargetStateStop("observer-unavailable", "Current swap record is malformed")
        name = re.sub(r"\\([0-7]{3})", lambda match: chr(int(match.group(1), 8)), fields[0])
        try:
            info = os.stat(name)
        except OSError as exc:
            raise runtime_errors.TargetStateStop("observer-unavailable", "Cannot resolve active swap during target observation: " + str(exc)) from exc
        ident = info.st_rdev if stat.S_ISBLK(info.st_mode) else info.st_dev
        if "%s:%s" % (os.major(ident), os.minor(ident)) in ids:
            raise runtime_errors.TargetStateStop("target-swap", "Target or child now backs active swap", {"endpoint": text_formatting.safe_text(name)[:512]})
    temperatures = []
    for path in sensor_paths:
        raw = required_text(path)
        if not re.fullmatch(r"-?\d+", raw):
            raise runtime_errors.TargetStateStop("observer-unavailable", "Selected live temperature sensor is malformed")
        value = int(raw) / 1000.0
        if not -80 <= value <= 200:
            raise runtime_errors.TargetStateStop("observer-unavailable", "Selected live temperature sensor is outside an auditable range")
        temperatures.append(value)
    if consumers:
        hard = next((row for row in consumers if not (row["waitable_reader"] or row["boundary_only"])), None)
        first = hard if hard is not None else consumers[0]
        details = dict(first, consumers=consumers, temperatures=temperatures,
                       settled_boundary_only=any(row["boundary_only"] for row in consumers))
        message = "Another process opened the target during the operation: PID %s" % first["pid"]
        if hard is not None:
            raise runtime_errors.TargetStateStop("consumer-conflict", message, details)
        raise runtime_errors.ReaderContention(message, details)
    return {"device_numbers": sorted(ids), "namespaces_checked": len(seen_namespaces),
            "processes_observed": processes, "temperatures": temperatures}
