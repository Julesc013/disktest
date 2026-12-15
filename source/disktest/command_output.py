"""Native result parsing, stream capture and diagnostic excerpts."""
import codecs
import io
import re
from pathlib import Path

from . import constants
from . import runtime_errors
from . import text_formatting
from . import value_parsing


def diagnostic_context_line(line):
    """Exclude explicit identity/history/example/zero-counter context from faults."""
    return bool(re.match(r"^\s*(?:Device Model|Model(?: Number| Family)?|Product|Vendor|Serial(?: Number)?|WWN|Example|Usage|Historical(?: error)?|History)\s*:", line, re.I)
                # This SCSI SMART field is a lifetime cumulative counter. Its
                # change is assessed by compare_health; the word 'medium'
                # inside 'Non-medium' is not a current native read failure.
                or re.fullmatch(r"\s*Non-medium error count\s*:\s*\d+\s*", line, re.I)
                or re.fullmatch(r"\s*[A-Za-z /_-]*(?:error|failure)(?:s| count| counter)*\s*[:=]\s*0\s*", line, re.I)
                or re.fullmatch(r"\s*No (?:medium|media|I/O|transport|connection) errors?(?: (?:reported|observed|recorded|detected))?[.!]?\s*", line, re.I))


def native_warning_lines(result):
    """Recognize explicit tool warnings; do not infer faults from counter headings."""
    pattern = re.compile(r"^\s*(?:[A-Za-z0-9_.-]+:\s+)?(?:warning|error|fatal):\s*\S", re.I)
    return [line for line in (result.stdout + "\n" + result.stderr).splitlines() if pattern.search(line)]


def diagnostic_excerpt(lines, limit=16, line_limit=1000):
    """Select presentation context, never classify a command as safe or healthy.

    Error text is often near the beginning or middle of an extended report.
    Keep matching lines with adjacent context instead of an unrelated tail.
    Full native bytes remain in the command result and the optional debug log.
    """
    lines = [str(line) for line in lines]
    pattern = re.compile(r"(?:\b(?:failed|failure|unsupported|denied|checksum|malformed|"
                         r"unavailable|invalid|mismatch)\b|\b(?:cannot|unable to|not supported|does not support|"
                         r"not available|not found|too short|timed? out|unknown option|scsi error|"
                         r"input/output error|I/O error)\b|"
                         r"\b(?:warning|error|fatal):)", re.I)
    matches = [i for i, line in enumerate(lines) if pattern.search(line)]
    if matches:
        critical = re.compile(r"\b(?:fatal|checksum|mismatch|denied|input/output error|I/O error)\b", re.I)
        priority = sorted(matches, key=lambda index: (not bool(critical.search(lines[index])), index))
        chosen = set(priority[:limit])
        for index in matches:
            for neighbor in (index - 1, index + 1):
                if len(chosen) < limit and 0 <= neighbor < len(lines) and lines[neighbor].strip():
                    chosen.add(neighbor)
        selected = [lines[i] for i in sorted(chosen)]
    elif len(lines) > limit:
        selected = (lines[:1] if limit == 1 else lines[:limit // 2]
                    + ["... middle of response omitted ..."] + lines[-max(1, limit - limit // 2 - 1):])
    else:
        selected = lines
    shortened = len(selected) < len(lines) or any(len(line) > line_limit for line in selected)
    def shorten(line):
        if len(line) <= line_limit:
            return line
        match = pattern.search(line)
        start = max(0, match.start() - line_limit // 3) if match else 0
        return ("... " if start else "") + line[start:start + line_limit] + " [line shortened]"
    return tuple(shorten(line) for line in selected), shortened



def presentation_diagnostics(lines, limit=6):
    """Select bounded material observations for human modes, not a fault verdict."""
    matched = [line for line in lines if not diagnostic_context_line(line) and re.search(
        r'\b(?:warning|error|fatal):|\b(?:failed|failure|unsupported|denied|checksum|malformed|'
        r'unavailable|invalid|mismatch|cannot|unable to|not supported|does not support|not available|'
        r'not found|too short|timed? out|unknown option|scsi error|input/output error|I/O error)\b',
        line, re.I)]
    return diagnostic_excerpt(tuple(dict.fromkeys(matched)), limit=limit, line_limit=160)


def progress_log_chunk(text, after_cr=False):
    """Normalize native CR refreshes across chunks into human line history."""
    value = str(text)
    if not value:
        return value, after_cr
    ends_cr = value.endswith("\r")
    if after_cr and value.startswith("\n"):
        value = value[1:]
    return value.replace("\r\n", "\n").replace("\r", "\n"), ends_cr


def dd_transfer_count(result, length):
    """Use only monotonically advancing GNU dd statistics from stderr."""
    # Every owned transfer uses an explicit output path. Never join streams
    # to construct a statistic that the worker did not emit.
    if result.stdout.strip() or (result.returncode == 0 and
            any(re.match(r"\s*dd:\s*\S", line, re.I) for line in result.stderr.splitlines())):
        return None
    previous = None
    for line in result.stderr.splitlines():
        if not re.match(r"[0-9]+ bytes?\b", line):
            continue
        # Limit decimal input before int() on every supported interpreter.
        row = re.fullmatch(r"([0-9]{1,19}) bytes?(?: \([^()]*\))? copied(?:,.*)?", line.strip())
        if not row:
            return None
        count = int(row[1])
        if count > length or (previous is not None and count < previous):
            return None
        previous = count
    return previous


def valid_short_read(result, length):
    """Status zero with positive evidence of a short transfer, including EOF."""
    if result.returncode != 0 or native_warning_lines(result):
        return False
    if result.argv[0] == "dd":
        count = dd_transfer_count(result, length)
        return count is not None and count < length
    if result.argv[0] != "fio":
        return False
    try:
        error, read, written = fio_job_counts(parse_fio_result(result))
        return error == 0 and written == 0 and read < length
    except (runtime_errors.CheckError, KeyError, AttributeError, TypeError, ValueError, RecursionError):
        return False


def dd_completion_text(text):
    """Select native final record/byte lines without inventing completion."""
    lines = str(text).replace("\r", "\n").splitlines()
    selected = {}
    for index, line in enumerate(lines):
        match = re.search(r"records (in|out)$", line)
        if match:
            selected[match.group(1)] = index
        elif re.match(r"^\d+ bytes.*copied,", line):
            selected["bytes"] = index
    return "".join(lines[index] + "\n" for index in sorted(selected.values()))


def extract_smart_native(obj):
    """Return the already captured smartctl --json=o body, never query a device.

    This is presentation, not health evidence validation.  The caller must still
    apply Probe.smart/health gates to the original result.  None means the native
    body is absent or malformed; it does not mean healthy, empty, or unsupported.
    """
    if not isinstance(obj, dict) or not isinstance(obj.get("smartctl"), dict):
        return None
    lines = obj["smartctl"].get("output")
    if (not isinstance(lines, list) or not lines or
            any(not isinstance(line, str) for line in lines) or
            not any(line.strip() for line in lines)):
        return None
    return text_formatting.safe_output("\n".join(lines) + "\n")


def fio_result_lines(obj):
    """Render useful fio JSON fields without establishing verification success.

    Exact byte/error checks belong to Execution.fio.  Missing, malformed, or
    nonfinite optional presentation fields are explicitly unavailable or omitted;
    no absent field is silently converted to a successful zero.
    """
    unavailable = ["fio result details unavailable: unrecognized job result; no verification conclusion from this display."]
    if not isinstance(obj, dict):
        return unavailable
    jobs = obj.get("jobs")
    if not isinstance(jobs, list) or len(jobs) != 1 or not isinstance(jobs[0], dict):
        return unavailable
    job = jobs[0]
    name = job.get("jobname")
    error = value_parsing.exact_int(job.get("error"))
    lines = ["fio job: %s; reported error code: %s" %
             (text_formatting.safe_text(name) if isinstance(name, str) and name else "not supplied",
              str(error) if error is not None else "unavailable")]
    for direction in ("read", "write"):
        stats = job.get(direction)
        if not isinstance(stats, dict):
            lines.append("  %s: result fields unavailable" % direction)
            continue
        count = value_parsing.exact_int(stats.get("io_bytes"))
        detail = ["%s bytes" % format(count, ",") if count is not None else "byte count unavailable"]
        bandwidth = value_parsing.exact_int(stats.get("bw_bytes"))
        if bandwidth is not None:
            detail.append("%s bytes/s" % format(bandwidth, ","))
        runtime = value_parsing.exact_int(stats.get("runtime"))
        if runtime is not None:
            detail.append("runtime %s ms" % format(runtime, ","))
        ios = value_parsing.exact_int(stats.get("total_ios"))
        if ios is not None:
            detail.append("%s completed I/Os" % format(ios, ","))
        for key, label in (("short_ios", "short I/Os"), ("drop_ios", "dropped I/Os")):
            value = value_parsing.exact_int(stats.get(key))
            if value:
                detail.append("%s %s REPORTED" % (format(value, ","), label))
        lines.append("  %s: %s" % (direction, "; ".join(detail)))
    lines.append("  Verification verdict uses the checked error code and exact planned read/write byte counts.")
    return lines


def adverse_fio_snapshot(data):
    """An earlier native error survives omission of periodic counters."""
    for job in data["jobs"]:
        if not isinstance(job, dict):
            return True
        for section, fields in ((job, ("error", "total_err", "first_error")),
                                (job.get("read", {}), ("short_ios", "drop_ios")),
                                (job.get("write", {}), ("short_ios", "drop_ios")),
                                (job.get("trim", {}), ("short_ios", "drop_ios"))):
            if not isinstance(section, dict) or any(
                    value_parsing.exact_int(section.get(field, 0)) != 0 for field in fields):
                return True
    return False


class FioJSONStream:
    """Bounded, linear framing for fio's concatenated JSON snapshots.

    Framing visits each supplied character once and decodes only complete
    objects. Strict semantic parsing remains independent of framing; progress
    never establishes completed work. UTF-8 bytes, nesting and incomplete EOF
    are bounded separately. A sticky failure cannot be healed by a later frame.
    """
    def __init__(self, limit=2 * constants.MIB):
        self.limit = max(1, limit)
        self._text = io.StringIO()
        self._bytes = 0
        self._depth = 0
        self._quoted = False
        self._escaped = False
        self.last_text = ''
        self.last_data = None
        self.frames = 0
        self.error = ''
        self.framing_character_visits = 0
        self.on_frame = None  # Optional presentation observer; no execution credit.

    @property
    def buffer(self):
        """A diagnostic snapshot; the streaming loop never copies its prefix."""
        return self._text.getvalue()

    def feed(self, text):
        if self.error:
            return
        if not isinstance(text, str):
            raise TypeError('fio stream fragments must be decoded text')
        start = 0 if self._depth else None
        for index, char in enumerate(text):
            self.framing_character_visits += 1
            if not self._depth:
                if char.isspace():
                    continue
                if char != '{':
                    self.error = 'Unexpected non-JSON text in fio result stream'
                    break
                start = index
            scalar = ord(char)
            if 0xD800 <= scalar <= 0xDFFF:
                self.error = 'Invalid Unicode scalar in fio JSON document'
                break
            self._bytes += 1 if scalar < 128 else 2 if scalar < 2048 else 3 if scalar < 65536 else 4
            if self._bytes > self.limit:
                self.error = 'fio JSON document exceeds the bounded capture limit'
                break
            if self._quoted:
                if self._escaped:
                    self._escaped = False
                elif char == '\\':
                    self._escaped = True
                elif char == '"':
                    self._quoted = False
            elif char == '"':
                self._quoted = True
            elif char in '[{':
                self._depth += 1
                if self._depth > constants.MAX_JSON_NESTING:
                    self.error = 'Invalid fio JSON document: maximum nesting depth exceeded'
                    break
            elif char in ']}':
                self._depth -= 1
                if not self._depth:
                    self._text.write(text[start:index + 1])
                    frame = self._text.getvalue()
                    try:
                        obj = value_parsing.strict_json_loads(frame)
                    except (ValueError, TypeError, RecursionError):
                        self.error = 'Ambiguous or malformed fio JSON document'
                        break
                    if not isinstance(obj, dict) or not isinstance(obj.get('jobs'), list):
                        self.error = 'fio JSON document has no job results'
                        break
                    # A single terminal error is still needed for typed
                    # diagnosis. Only refuse to replace it with a later frame.
                    if self.last_data is not None and adverse_fio_snapshot(self.last_data):
                        self.error = "Earlier fio status reported an error, short or dropped operation"
                        break
                    self.last_text, self.last_data = frame, obj
                    self.frames += 1
                    if self.on_frame is not None:
                        self.on_frame(obj)
                    self._text = io.StringIO()
                    self._bytes = 0
                    start = None
        if not self.error and start is not None:
            self._text.write(text[start:])
        elif self.error:
            # Already retained fragments are bounded. The failing fragment is
            # deliberately not copied; terminal validation reports the failure.
            self._text = io.StringIO(self._text.getvalue()[:self.limit])

    def finish(self):
        if self.error:
            raise runtime_errors.CheckError(self.error)
        if self._depth or self.last_data is None or not self.last_data.get('jobs'):
            raise runtime_errors.CheckError('Missing or incomplete terminal fio JSON result')
        return self.last_data


class CommandOutputCapture:
    """Bounded byte capture and incremental decoding, independent of process I/O.

    Draining a pipe and retaining evidence are separate responsibilities. This
    object never runs a command, grants coverage or treats a progress frame as
    completion. The supervisor owns those decisions.
    """
    def __init__(self, limit, fio_json=False):
        if type(limit) is not int or limit <= 0:
            raise runtime_errors.CheckError("Command capture limit must be a positive byte count")
        self.limit = limit
        self.buffers = {name: bytearray() for name in ("stdout", "stderr")}
        self.decoders = {name: codecs.getincrementaldecoder("utf-8")("backslashreplace")
                         for name in self.buffers}
        self.closed = set()
        self.truncated = False
        self.fio_raw_omitted = False
        self.fio = FioJSONStream(min(limit, 2 * constants.MIB)) if fio_json else None

    def feed(self, stream, data):
        if stream not in self.buffers or stream in self.closed:
            raise runtime_errors.CheckError("Output arrived for an unknown or closed command stream")
        if not isinstance(data, bytes):
            raise runtime_errors.CheckError("Command output capture requires bytes")
        target = self.buffers[stream]
        target.extend(data)
        limit = min(self.limit, 2 * constants.MIB) if self.fio and stream == "stdout" else self.limit
        if len(target) > limit:
            del target[:-limit]
            if self.fio and stream == "stdout":
                self.fio_raw_omitted = True
            else:
                self.truncated = True
        text = self.decoders[stream].decode(data, final=False)
        if self.fio and stream == "stdout":
            self.fio.feed(text)
        return text

    def close(self, stream):
        if stream not in self.buffers or stream in self.closed:
            raise runtime_errors.CheckError("Command stream was closed more than once or is unknown")
        self.closed.add(stream)
        text = self.decoders[stream].decode(b"", final=True)
        if self.fio and stream == "stdout":
            self.fio.feed(text)
        return text

    def materialize(self):
        stdout = self.buffers["stdout"].decode("utf-8", "backslashreplace")
        stderr = self.buffers["stderr"].decode("utf-8", "backslashreplace")
        truncated, frames_omitted = self.truncated, 0
        if self.fio:
            try:
                self.fio.finish()
                stdout = self.fio.last_text + "\n"
                frames_omitted = max(0, self.fio.frames - 1)
            except runtime_errors.CheckError:
                truncated = truncated or self.fio_raw_omitted
        return stdout, stderr, truncated, frames_omitted


def _single_fio_job(data):
    jobs = data.get("jobs") if isinstance(data, dict) else None
    if not isinstance(jobs, list) or len(jobs) != 1 or not isinstance(jobs[0], dict):
        raise runtime_errors.CheckError("Expected one terminal fio job")
    return jobs[0]


def validate_fio_job(data, argv):
    """All explicitly reported options must belong to the one submitted job."""
    job = _single_fio_job(data)
    submitted = dict(arg[2:].split("=", 1) for arg in argv[1:] if arg.startswith("--") and "=" in arg)
    if "jobname" in job and (not isinstance(job["jobname"], str) or job["jobname"] != submitted.get("name")):
        raise runtime_errors.CheckError("Reported fio job name differs from the owned command")
    for options in (data.get("global options", {}), job.get("job options", {})):
        if not isinstance(options, dict):
            raise runtime_errors.CheckError("Malformed fio options")
        for field, value in options.items():
            if type(value) not in (str, int) or submitted.get(field) != str(value):
                raise runtime_errors.CheckError("Reported fio job differs from the owned command")


def fio_terminal_report(result):
    """Bind a terminal success or error document to the actual request."""
    parser = FioJSONStream()
    parser.feed(result.stdout)
    data = parser.finish()
    validate_fio_job(data, result.argv)
    return data


def fio_job_counts(data, *, initialization=False):
    """Decode counters consistently for exact, short, failed and unstarted transfers."""
    job = _single_fio_job(data)
    error = value_parsing.exact_int(job.get("error"))
    if error is None or any(value_parsing.exact_int(job.get(key, 0)) != 0 for key in ("total_err", "first_error")):
        raise runtime_errors.CheckError("Invalid fio job status or additional I/O errors")
    counts = {}
    for direction in ("read", "write", "trim"):
        if direction == "trim" and direction not in job:
            continue
        counters = job.get(direction)
        if not isinstance(counters, dict):
            raise runtime_errors.CheckError("Malformed fio " + direction + " counters")
        amount = value_parsing.exact_int(counters.get("io_bytes"))
        if amount is None or any(value_parsing.exact_int(counters.get(field, 0)) != 0
                                 for field in ("short_ios", "drop_ios")):
            raise runtime_errors.CheckError("fio reports short, dropped or malformed I/O evidence")
        # fio reports whole KiB, so a 512-byte transfer legitimately has zero KiB.
        if "io_kbytes" in counters and value_parsing.exact_int(counters["io_kbytes"]) != amount // 1024:
            raise runtime_errors.CheckError("Inconsistent fio byte and KiB counts")
        if "total_ios" in counters:
            ios = value_parsing.exact_int(counters["total_ios"])
            # A failed read can issue I/O without returning data. A rejected
            # engine initialization, unused write or trim direction cannot.
            failed_read = direction == "read" and error and not initialization
            if ios is None or (amount and not ios) or (ios and not amount and not failed_read):
                raise runtime_errors.CheckError("Inconsistent fio operation and byte counts")
        counts[direction] = amount
    if counts.get("trim"):
        raise runtime_errors.CheckError("Unexpected fio trim operation")
    return error, counts["read"], counts["write"]


def fio_integrity_error(result):
    """A concurrent native verification error cannot be superseded by counters."""
    return bool(re.search(r"(?:verify|verification) (?:failed|failure|error)|"
                          r"(?:pattern|data|checksum|crc) mismatch|unexpected pattern|"
                          r"bad (?:magic|header)|miscompare|data integrity",
                          result.stderr + "\n" + result.stdout, re.I))


def parse_fio_result(result):
    """Require supervised completion before accepting the last native object.

    Call fio_coverage afterwards for exact bytes, job status and read-only proof.
    Early/periodic objects are never promoted after interruption or a nonzero exit.
    """
    if (result.returncode != 0 or result.interrupted or result.timed_out or
            getattr(result, 'skipped', False) or result.truncated):
        raise runtime_errors.CheckError('fio did not establish an uninterrupted complete command result')
    if fio_integrity_error(result):
        raise runtime_errors.CheckError("fio reported an integrity failure despite status zero")
    if ("io_u error on file" in result.stderr or native_warning_lines(result)
            or re.search(r"(?i)\berr(?:or)?\s*=\s*(?!0\b)\S|input/output error|\bI/O error", result.stderr)):
        raise runtime_errors.CheckError("fio reported a request error despite status zero")
    return fio_terminal_report(result)


def fio_progress_total(argv):
    """Presentation-only byte total for a single explicit finite fio job."""
    values = {}
    for arg in argv[1:]:
        if arg.startswith('--') and '=' in arg:
            key, value = arg[2:].split('=', 1)
            values[key] = value
    if not values.get('size', '').isdecimal() or values.get('numjobs', '1') != '1':
        return None
    total = int(values['size'])
    if total <= 0 or values.get('rw') not in ('read', 'write'):
        return None
    if (values.get('rw') == 'write' and values.get('do_verify', '1') == '1' and
            values.get('verify', '0') not in ('0', 'none')):
        total *= 2
    return total


def transfer_work_label(argv):
    """Name a command's reported work, never its accepted evidence credit."""
    if argv and Path(argv[0]).name == "fio":
        values = dict(part[2:].split("=", 1) for part in argv[1:] if part.startswith("--") and "=" in part)
        if (values.get("rw") == "write" and values.get("do_verify", "1") == "1"
                and values.get("verify", "0") not in ("0", "none")):
            return "Sample write + read"
        return "Host read" if values.get("rw") == "read" else "Host write"
    if argv and Path(argv[0]).name == "dd":
        return "Host write" if "if=/dev/zero" in argv else "Host read"
    return "Transfer"


def parse_json(result):
    if result.truncated:
        raise runtime_errors.CheckError("Machine response exceeded in-memory limit; cannot audit it reliably")
    try:
        obj = value_parsing.strict_json_loads(result.stdout)
    except (ValueError, TypeError, RecursionError) as exc:
        raise runtime_errors.CheckError("Missing/malformed JSON from " + (result.argv[0] if result.argv else "<unknown>")) from exc
    if not isinstance(obj, dict):
        raise runtime_errors.CheckError("Expected a JSON object from " + (result.argv[0] if result.argv else "<unknown>"))
    return obj


def journal_cursor(text):
    """Recognize only a cursor-only journalctl control result, not JSON data."""
    if not isinstance(text, str) or len(text) > 8192:
        return None
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if lines and lines[0] == "-- No entries --":
        lines = lines[1:]
    if len(lines) != 1:
        return None
    match = re.fullmatch(r"-- cursor: ([!-~]+)", lines[0])
    return match[1] if match else None


def ata_zero_counter_context(obj, line):
    """A corroborated ATA native counter row is data, not a command fault.

    Only the source-known timeout attribute and SATA ICRC event row are
    recognized. Do not apply these exceptions to stderr/structured messages,
    unknown table wording, nonzero/reset/overflow values or mismatching JSON.
    """
    try:
        if str(obj.get("device", {}).get("protocol", "")).lower() != "ata":
            return False
        # -x uses the brief flags column; the narrower -A route may
        # print the ordinary TYPE/UPDATED columns instead.
        match = (re.fullmatch(r"\s*188\s+Command_Timeout\s+[-A-Z]{6}\s+(\d{3})\s+(\d{3})\s+(\d{3})\s+-\s+0\s*", line)
                 or re.fullmatch(r"\s*188\s+Command_Timeout\s+0x[0-9a-fA-F]{4}\s+(\d{3})\s+(\d{3})\s+(\d{3})\s+(?:Old_age|Pre-fail)\s+(?:Always|Offline)\s+-\s+0\s*", line))
        if match:
            table = obj["ata_smart_attributes"]["table"]
            rows = [entry for entry in table if entry.get("id") == 188]
            if len(rows) != 1:
                return False
            row = rows[0]
            normalized, worst, threshold = map(int, match.groups())
            return (type(row.get("id")) is int and row.get("name") == "Command_Timeout" and
                    all(type(row.get(key)) is int and row[key] == expected for key, expected in
                        (("value", normalized), ("worst", worst), ("thresh", threshold))) and
                    row.get("when_failed") == "" and (threshold == 0 or normalized > threshold) and
                    type(row["raw"].get("value")) is int and row["raw"]["value"] == 0)
        match = re.fullmatch(r"\s*0x0001\s+(\d+)\s+0\s+Command failed due to ICRC error\s*", line)
        if match:
            log = obj["sata_phy_event_counters"]
            rows = [entry for entry in log["table"] if entry.get("id") == 1]
            if len(rows) != 1:
                return False
            row = rows[0]
            size = int(match[1])
            return (type(row.get("id")) is int and type(row.get("size")) is int and row["size"] == size and 1 <= size <= 8 and
                    row.get("name") == "Command failed due to ICRC error" and
                    type(row.get("value")) is int and row["value"] == 0 and
                    row.get("overflow") is False and log.get("reset") is False)
        return False
    except (AttributeError, KeyError, TypeError, ValueError):
        return False


def current_smart_conflict(obj, result, diagnostics):
    """A clean exit cannot overrule an explicit, current diagnostic failure."""
    if result.returncode != 0:
        return False
    meta = obj.get("smartctl", {})
    messages = meta.get("messages") if isinstance(meta, dict) else None
    if isinstance(messages, list) and any(isinstance(m, dict) and str(m.get("severity", "")).lower()
                                          in ("error", "fatal") for m in messages):
        return True
    # Restrict free text to the current health heading or a failed command.
    # Device names, historical log entries and counter captions are data.
    io_fault = r"\b(?:input/output error|I/O error|transport error|connection reset|no such device)\b"
    if re.search(io_fault, result.stderr, re.I):
        return True
    failed = re.compile(r"^(?:SMART (?:overall-health self-assessment test result|Health Status):\s*(?:FAIL(?:ED|ING|URE)?|BAD)\b"
                        r"|(?:Read|Get|Fetch|Request) (?:SMART|SCSI|NVMe)\b.*?\bfailed\b"
                        r"|(?:smartctl:\s*)?" + io_fault + ")", re.I)
    native = meta.get("output", []) if isinstance(meta, dict) else []
    return (any(failed.match(line.strip()) for line in diagnostics) or isinstance(native, list)
            and any(isinstance(line, str) and failed.match(line.strip()) for line in native))


def smart_diagnostic_lines(obj, result):
    """Classify native diagnostic roles without discarding raw observations.

    In SCSI information output, the exact temperature-warning configuration
    field describes firmware support/settings (smartmontools scsiprint.cpp).
    It is not a command failure. That exception never applies to messages or
    stderr, nor does it mask a different native warning about temperature.
    """
    metadata = obj.get("smartctl", {}) if isinstance(obj, dict) else {}
    if not isinstance(metadata, dict):
        return []
    device = obj.get("device", {}) if isinstance(obj, dict) else {}
    scsi = isinstance(device, dict) and device.get("protocol") == "SCSI"
    body = metadata.get("output", [])
    native = [line for line in body if isinstance(line, str)] if isinstance(body, list) else []
    signal = re.compile(r"\bfailed\b|\bfailure\b|\bchecksum\b|\bunsupported\b|\bnot supported\b|\bdoes not support\b|\bI/O\b|input/output|transport error|connection reset|medium error|unrecovered read|permission denied|operation not permitted|no such device|timed? out|timeout|device.{0,20}busy|page mismatch|too short|log truncated|^\s*(?:warning|error|fatal)[:!]", re.I)
    lines = []
    background_table = False
    for line in native:
        if scsi and re.fullmatch(r"\s*#\s+when\s+lba\(hex\)\s+\[sk,asc,ascq\]\s+reassign_status\s*", line):
            background_table = True
            continue
        if background_table:
            if re.fullmatch(r"\s*\d{1,5}\s+\d{1,8}:\d{2}\s+[0-9a-fA-F]{16}\s+\[[0-9a-fA-F],[0-9a-fA-F]{1,2},[0-9a-fA-F]{1,2}\]\s+(?:Reserved \[0x[03]\]|Require Write or Reassign Blocks command|Successfully reassigned|Reassignment by disk failed|Recovered via rewrite in-place|Reassigned by app, has (?:valid|no valid) data|Unsuccessfully reassigned by app|Reassign status: reserved \[0x[0-9a-fA-F]\])\s*", line):
                # The separate health decoder assesses historical result rows.
                continue
            if line.strip():
                background_table = False
        if (re.match(r"^\s*#\s*\d+\s+(?:Extended|Short|Conveyance|Selective|Vendor|Offline|Background)\b", line, re.I)
                or re.match(r"^\s*(?:No Errors Logged|SMART .*Log (?:Version|Structure)|Error counter log:)", line, re.I)
                or diagnostic_context_line(line)):
            continue
        if (scsi and re.fullmatch(r"\s*Temperature Warning:\s*Disabled or Not Supported\s*", line)
                or ata_zero_counter_context(obj, line)):
            continue
        if signal.search(line):
            lines.append(line.strip())
    messages = metadata.get("messages", [])
    if isinstance(messages, list):
        for item in messages:
            if not isinstance(item, dict) or not isinstance(item.get("string"), str):
                continue
            line = item["string"].strip()
            if signal.search(line) or str(item.get("severity", "")).lower() in ("warning", "error", "fatal"):
                lines.append(line)
    lines.extend(line.strip() for line in result.stderr.splitlines() if signal.search(line))
    return list(dict.fromkeys(lines))
