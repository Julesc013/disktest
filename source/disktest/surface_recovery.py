"""Exact surface ranges and bounded replay of settled native data commands."""
from dataclasses import dataclass
import errno
import re
import signal

from . import command_contracts
from . import command_output
from . import constants
from . import runtime_errors


READ_OVERLAP = constants.GIB
WRITE_OVERLAP = 64 * constants.MIB
DIAGNOSTIC_BYTES = 4 * constants.MIB


@dataclass(frozen=True)
class SurfaceExtent:
    mode: str
    endpoint: str
    offset: int
    length: int
    block: int


def extent(argv, logical):
    """Recognize only the ordinary direct data commands owned by the planner."""
    command_contracts.validate_command_contract(argv)
    opts = dict(part.lstrip("-").split("=", 1) for part in argv[1:] if "=" in part)
    if argv[0] == "dd":
        block = 4 * constants.MIB if opts.get("bs") == "4M" else int(opts.get("bs", "0"))
        length = int(opts["count"])
        if (opts.get("of") == "/dev/null" and opts.get("if") != "/dev/zero"
                and {"direct", "fullblock", "count_bytes"} <= set(opts.get("iflag", "").split(","))):
            mode, endpoint, offset = "read", opts["if"], int(opts.get("skip", "0"))
        elif (opts.get("if") == "/dev/zero" and opts.get("of") != "/dev/null"
                and {"fdatasync", "nocreat"} <= set(opts.get("conv", "").split(","))
                and "direct" in opts.get("oflag", "").split(",")
                and "count_bytes" in opts.get("iflag", "").split(",")):
            mode, endpoint, offset = "zero", opts["of"], int(opts.get("seek", "0"))
        else:
            raise runtime_errors.CheckError("Not a reviewed direct read or zero-write extent")
    elif argv[0] == "fio" and opts.get("direct") == "1" and opts.get("thread") == "1":
        block, length, offset = (int(opts[name]) for name in ("bs", "size", "offset"))
        endpoint = opts["filename"]
        if opts.get("rw") == "read" and "--readonly" in argv and opts.get("verify") == "0":
            mode = "read"
        elif (opts.get("rw") == "read" and "--readonly" in argv
                and opts.get("verify") == "pattern" and opts.get("verify_pattern") == "0x00"):
            mode = "compare"
        elif (opts.get("rw") == "write" and opts.get("verify") == "crc32c"
                and opts.get("do_verify") == "1" and opts.get("end_fsync") == "1"):
            mode = "sample"
        else:
            raise runtime_errors.CheckError("Not a reviewed fio data extent")
    else:
        raise runtime_errors.CheckError("Not a reviewed surface command")
    if (type(logical) is not int or logical <= 0 or block <= 0 or length <= 0
            or offset < 0 or offset % logical or length % logical or block % logical
            or offset + length > 2 ** 63 - 1):
        raise runtime_errors.CheckError("Surface command has invalid aligned bounds")
    return SurfaceExtent(mode, endpoint, offset, length, block)


def checked_extent(argv, logical):
    try:
        return extent(argv, logical)
    except (runtime_errors.CheckError, ValueError, KeyError, TypeError, AttributeError):
        return None


def _dd_interruption(result, scope):
    """Permit only GNU transfer statistics and a single matching transient errno."""
    if result.stdout.strip():
        return False
    diagnostic = False
    action = "reading" if scope.mode == "read" else "writing"
    for text in result.stderr.splitlines():
        line = text.strip()
        if not line or re.fullmatch(r"[0-9]+\+[0-9]+ records (?:in|out)", line):
            continue
        if re.fullmatch(r"[0-9]{1,19} bytes?(?: \([^()]*\))? copied(?:,.*)?", line):
            continue
        if (diagnostic or result.returncode <= 0 or not re.fullmatch(
                r"dd: error " + action + r" ['‘]?" + re.escape(scope.endpoint)
                + r"['’]?: (?:Interrupted system call|Resource temporarily unavailable)", line)):
            return False
        diagnostic = True
    return diagnostic or result.returncode < 0 or result.timed_out


def retryable(result, logical, runner=None):
    """Only a pure settled local interruption is automatically replayable.

    EIO, a mixed native cause, explicit operator stop, unknown custody, or
    truncated evidence cannot become a clean retry merely by later succeeding.
    """
    if (result is None or result.actor_state != "terminated" or result.cleanup_causes
            or result.truncated or result.skipped or result.returncode == 0
            or result.stop_kind not in ("", "timeout")
            or checked_extent(result.argv, logical) is None):
        return False
    if runner is not None and (runner.active is not None or runner.blocked_reason
            or runner.stop_reason or runner.quit_confirmed or runner.ui.audit_failed
            or runner.ui.output_failed or runner.ui.log_failed):
        return False
    if result.argv[0] == "dd" and not _dd_interruption(result, extent(result.argv, logical)):
        return False
    if result.argv[0] == "fio":
        # An empty capture or an interrupted job is compatible with a
        # supervisor stop. Never retry a second cause or an unreadable report.
        if result.stderr.strip() or pattern_discrepancy(result):
            return False
        if result.stdout.strip():
            try:
                report = command_output.fio_terminal_report(result)
                number, read, written = command_output.fio_job_counts(report)
            except (runtime_errors.CheckError, KeyError, AttributeError, TypeError, ValueError, RecursionError):
                return False
            scope = extent(result.argv, logical)
            if (number not in (0, errno.EINTR) or read > scope.length or written > scope.length
                    or written and scope.mode != "sample"):
                return False
    causes = set(command_contracts.command_failure_causes(result))
    if result.timed_out:
        # The supervisor may mark its own deadline stop interrupted as well.
        return not causes - {"timeout", "operator"}
    if result.interrupted:
        return False
    if not causes - {"command"} and result.returncode in (-signal.SIGINT, -signal.SIGTERM, -signal.SIGKILL):
        return True
    # GNU dd can report EINTR/EAGAIN as a terminal failure. Accept only its
    # single exact diagnostic, never a simultaneous device/path or other cause.
    if result.argv[0] == "dd" and result.returncode > 0 and not causes - {"command", "access"}:
        lines = [line for line in result.stderr.splitlines() if line.startswith("dd:")]
        return len(lines) == 1 and bool(re.fullmatch(
            r"dd: error (?:reading|writing) .+: (?:Interrupted system call|Resource temporarily unavailable)", lines[0]))
    return False


def resize(argv, scope, start, length):
    if start == scope.offset and length == scope.length:
        return list(argv)
    if argv[0] == "fio":
        return ["--offset=%s" % start if value.startswith("--offset=") else
                "--size=%s" % length if value.startswith("--size=") else value
                for value in argv]
    offset_key = "seek" if scope.mode == "zero" else "skip"
    values = [value for value in argv if not value.startswith(offset_key + "=")]
    flags_key = "oflag" if scope.mode == "zero" else "iflag"
    flag = offset_key + "_bytes"
    for i, value in enumerate(values):
        if value.startswith("count="):
            values[i] = "count=%s" % length
        elif value.startswith(flags_key + "="):
            flags = [item for item in value.split("=", 1)[1].split(",") if item != flag]
            if start:
                flags.append(flag)
            values[i] = flags_key + "=" + ",".join(flags)
        elif scope.mode == "zero" and value.startswith("conv=") and "notrunc" not in value.split("=", 1)[1].split(","):
            values[i] = value + ",notrunc"
    if start:
        values.append("%s=%s" % (offset_key, start))
    return values


def resume_command(argv, logical, verified_prefix):
    scope = extent(argv, logical)
    # A local sample may be on a partition or at the end of a disk. Repeating
    # its exact CRC write/readback job is allowed; widening it is not.
    if scope.mode == "sample":
        return list(argv)
    if type(verified_prefix) is not int or verified_prefix != scope.offset:
        raise runtime_errors.CheckError("Surface retry needs the contiguous accepted prefix of its own stage")
    overlap = WRITE_OVERLAP if scope.mode == "zero" else READ_OVERLAP
    alignment = scope.block if argv[0] == "fio" else logical
    amount = min(scope.offset, overlap // alignment * alignment)
    amount = amount // alignment * alignment
    return resize(argv, scope, scope.offset - amount, scope.length + amount)


def allowed_resume(original, replacement, target):
    """Independent check of the immutable original command and exact replay."""
    scope = extent(original, target.logical)
    if scope.offset + scope.length > target.size:
        return False
    if list(replacement) not in (list(original), resume_command(original, target.logical, scope.offset)):
        return False
    other = extent(replacement, target.logical)
    return (scope.mode == other.mode and scope.endpoint == other.endpoint
            and other.offset <= scope.offset and other.offset + other.length == scope.offset + scope.length
            and other.offset + other.length <= target.size)


def fault_window(result, logical):
    """Return a bounded candidate within the actual failed request.

    fio's explicit byte offset identifies a request address, not a physical
    platter/NAND coordinate. dd's terminal count only identifies a candidate
    near its last reported transfer boundary.
    """
    scope = checked_extent(result.argv, logical)
    if scope is None:
        return None
    if result.argv[0] == "fio":
        if scope.mode in ("read", "compare") and result.returncode and not fio_read_fault(result, scope):
            return None
        values = re.findall(r"(?:read|write) offset=(\d+)", result.stderr)
        if len(set(values)) != 1 or len(values[-1]) > 19:
            return None
        offset = int(values[-1])
        origin = "reported request byte offset"
    else:
        count = command_output.dd_transfer_count(result, scope.length)
        if count is None or count >= scope.length:
            return None
        offset = scope.offset + count
        origin = "candidate near last reported transfer boundary"
    if not scope.offset <= offset < scope.offset + scope.length:
        return None
    start = offset // logical * logical
    length = min(max(logical, DIAGNOSTIC_BYTES // logical * logical), scope.offset + scope.length - start)
    return start, length, origin


def health_windows(before, after, device):
    """Fresh, address-bearing native error records; never infer an LBA from a counter."""
    if not isinstance(before, dict) or not isinstance(after, dict):
        return []
    logical, size = device.logical, device.size
    if type(logical) is not int or logical <= 0 or type(size) is not int or size <= 0:
        return []

    def obj(value, key):
        item = value.get(key)
        return item if isinstance(item, dict) else {}

    def rows(value):
        table = value.get("table")
        return [row for row in table if isinstance(row, dict)] if isinstance(table, list) else []

    addresses = []
    if device.protocol == "ata":
        # smartctl prints an LBA in the decoded description only for an
        # address-bearing error. Raw completion registers alone are ambiguous.
        for variant in ("extended", "summary"):
            earlier = obj(obj(before, "ata_smart_error_log"), variant)
            later = obj(obj(after, "ata_smart_error_log"), variant)
            low, high = earlier.get("count"), later.get("count")
            if type(low) is not int or type(high) is not int or not 0 <= low < high:
                continue
            for row in rows(later):
                number, desc = row.get("error_number"), row.get("error_description")
                if type(number) is not int or not low < number <= high or not isinstance(desc, str):
                    continue
                match = re.search(r"\bat LBA = 0x([0-9a-fA-F]+) = ([0-9]+)\b", desc)
                if match and int(match[1], 16) == int(match[2]):
                    addresses.append((int(match[2]), "fresh ATA error-log LBA %s" % number))
    elif device.protocol == "nvme":
        low = obj(before, "nvme_smart_health_information_log").get("num_err_log_entries")
        high = obj(after, "nvme_smart_health_information_log").get("num_err_log_entries")
        if type(low) is int and type(high) is int and 0 <= low < high:
            for row in rows(obj(after, "nvme_error_information_log")):
                number, nsid = row.get("error_count"), row.get("nsid")
                status = obj(row, "status_field")
                lba = obj(row, "lba").get("value")
                if (type(number) is int and low < number <= high and type(nsid) is int
                        and nsid == device.nsid and nsid > 0
                        and type(status.get("status_code_type")) is int and status["status_code_type"] == 2
                        and type(lba) is int):
                    addresses.append((lba, "fresh NVMe namespace media/integrity error-log LBA %s" % number))
    windows, seen = [], set()
    for lba, source in addresses:
        if 0 <= lba < size // logical and lba not in seen:
            seen.add(lba)
            start = lba * logical
            count = min(max(logical, DIAGNOSTIC_BYTES // logical * logical), size - start)
            windows.append((start, count, source))
        if len(windows) == 2:
            break
    return windows


def pattern_discrepancy(result):
    return command_output.fio_integrity_error(result)


def fio_read_fault(result, scope):
    """A terminal generic errno cannot override contradictory request evidence."""
    try:
        report = command_output.fio_terminal_report(result)
        number, read, written = command_output.fio_job_counts(report)
    except (runtime_errors.CheckError, KeyError, AttributeError, TypeError, ValueError, RecursionError):
        return False
    if number not in (errno.EIO, errno.ENODATA) or written or read > scope.length:
        return False
    # Some engines only provide the structured job. If they also name
    # requests, bind every reported endpoint, direction and range.
    message = "Input/output error" if number == errno.EIO else "No data available"
    for line in result.stderr.splitlines():
        if "io_u error on file" not in line:
            continue
        match = re.fullmatch(r"fio: io_u error on file " + re.escape(scope.endpoint) + ": " + message +
                             r": read offset=([0-9]{1,19})(?:, buflen=([0-9]{1,19}))?", line.strip())
        if not match:
            return False
        offset, count = int(match[1]), int(match[2] or 1)
        if not scope.offset <= offset < offset + count <= scope.offset + scope.length:
            return False
    return True


def incident_read_eligible(result, logical, runner=None):
    """Only a settled direct data read/short transfer; explicit path faults hold."""
    if (result is None or result.actor_state != "terminated" or result.cleanup_causes
            or result.truncated or result.interrupted or result.timed_out or result.skipped
            or result.stop_kind or result.returncode < 0):
        return False
    scope = checked_extent(result.argv, logical)
    if scope is None or scope.mode not in ("read", "compare"):
        return False
    if scope.mode == "compare" and pattern_discrepancy(result):
        return False
    if runner is not None and (runner.active is not None or runner.blocked_reason
            or runner.stop_reason or runner.quit_confirmed or runner.ui.audit_failed
            or runner.ui.output_failed or runner.ui.log_failed):
        return False
    if result.returncode == 0:
        return command_output.valid_short_read(result, scope.length)
    text = command_contracts.command_failure_text(result)
    # Match the independent closure contract before investing in a sequence
    # of exact rereads. Unbound diagnostics, mixed causes, or a textual fio
    # excerpt without its complete terminal native report cannot start this
    # recovery route. Separate read-only investigation remains independent.
    if (set(command_contracts.command_failure_causes(result)) != {"path-or-media"} or
            re.search(r"\b(?:medium error|unrecovered (?:read|write)|reset|no such device|remote i/o|transport|timeout|timed out)\b", text, re.I)):
        return False
    if result.argv[0] == "dd":
        diagnostics = [line.strip() for line in result.stderr.splitlines() if line.startswith("dd:")]
        return len(diagnostics) == 1 and bool(re.fullmatch(
            r"dd: error reading ['‘]?" + re.escape(scope.endpoint) + r"['’]?: (?:Input/output error|No data available)", diagnostics[0]))
    return result.argv[0] == "fio" and fio_read_fault(result, scope)


def incident_subread(original, logical, start, length):
    """A same-mode exact subrange of the retained initial native request."""
    import math
    scope = extent(original, logical)
    if (scope.mode not in ("read", "compare") or type(start) is not int or type(length) is not int
            or start % logical or length <= 0 or length % logical
            or start < scope.offset or start + length > scope.offset + scope.length):
        raise runtime_errors.CheckError("Incident read exceeds its original exact read scope")
    argv = resize(original, scope, start, length)
    if argv[0] == "fio":
        block = math.gcd(scope.block, math.gcd(length, start if start else scope.block))
        argv = ["--bs=%s" % block if p.startswith("--bs=") else p for p in argv]
    candidate = extent(argv, logical)
    if (candidate.endpoint, candidate.mode, candidate.offset, candidate.length) != (
            scope.endpoint, scope.mode, start, length):
        raise runtime_errors.CheckError("Incident read builder changed the requested extent")
    return argv
