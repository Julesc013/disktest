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
            records.append({"message": row["MESSAGE"], "cursor": cursor, "monotonic_us": stamp, "boot_id": row.get("_BOOT_ID", "")})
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
