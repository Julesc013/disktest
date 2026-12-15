"""Native command contracts, effects and bounded diagnostic alternatives."""
import dataclasses
import errno
import json
import re
from pathlib import Path

from . import command_output
from . import runtime_errors
from . import value_parsing


def validate_command_contract(argv):
    """Reject storage operations outside the built-in preservation contract.

    This is an execution-boundary check, independent of plan approval. It is
    intentionally a closed grammar for utilities that can change device
    configuration. It does not replace target binding, leases or range checks.
    Unknown shell/interpreter commands are never constructed by the workflow;
    Runner also serves disposable process-supervision tests outside that flow.
    """
    if (not isinstance(argv, (list, tuple)) or not argv or
            any(not isinstance(value, str) or not value or "\x00" in value for value in argv)):
        raise runtime_errors.CheckError("Command contract requires a nonempty argument vector")
    name, args = Path(argv[0]).name, list(argv[1:])
    def reject(detail):
        raise runtime_errors.AuthorityConflict("Preservation contract rejects %s: %s" % (name, detail))
    # A pure documentation query has no device operand. A version flag mixed
    # with mutating flags is deliberately not an escape from validation.
    if (args in (["--version"], ["--help"], ["-V"]) or name == "fio" and args in (["--enghelp"], ["--cmdhelp=thread"])
            or name == "nvme" and args == ["version"]):
        return
    if name == "zpool" and args == ["status", "-P", "-L"]:
        return  # Active-membership observation only; never -c scripts/import/clear.
    never = {"sg_format", "sg_sanitize", "sg_raw", "sg_write_same", "sg_write_x",
             "sg_write_long", "sg_write_buffer", "sg_reset", "sg_unmap",
             "sg_opcodes", "sg_senddiag", "sg_modes", "sg_wr_mode", "sg_sat_set_features",
             "sg_sat_phy_event", "sedutil-cli", "sedutil", "nvme-format", "hdparm-security",
             "cryptsetup", "cryptsetup-reencrypt", "blkzone", "badblocks", "shred",
             "sgdisk", "gdisk", "fdisk", "sfdisk", "zpool", "mdadm", "dmsetup", "sync"}
    if (name in never or name.startswith("sg_") and name not in
            ("sg_inq", "sg_readcap", "sg_logs", "sg_requests", "sg_sync", "sg_start")
            or name.startswith("mkfs.") and name != "mkfs.ext4"):
        reject("format/security/controller configuration or unvalidated mutation is not a Disktest operation")
    if name == "hdparm":
        if len(args) != 2 or args[0] not in ("-I", "-F") or args[1].startswith("-"):
            reject("only IDENTIFY (-I) and device cache flush (-F) are permitted")
    elif name == "smartctl":
        singles = {"-x", "--xall", "-a", "--all", "-i", "--info", "-H", "--health",
                   "-c", "--capabilities", "-A", "--attributes", "-j", "--json"}
        values = {"-d": None, "--device": None,
                  "-g": {"all", "security"}, "--get": {"all", "security"},
                  "-r": {"ioctl,2", "scsiioctl,2", "ataioctl,2"}, "--report": {"ioctl,2", "scsiioctl,2", "ataioctl,2"},
                  "-t": {"short", "long"}, "--test": {"short", "long"},
                  "-l": {"error", "selftest", "xerror,error", "xselftest,selftest", "background", "defects", "ssd", "sasphy", "selective"},
                  "--log": {"error", "selftest", "xerror,error", "xselftest,selftest", "background", "defects", "ssd", "sasphy", "selective"}}
        index, targets = 0, 0
        while index < len(args):
            value = args[index]
            if not value.startswith("-"):
                targets += 1
                if index != len(args) - 1:
                    reject("device must be the final argument")
            elif value in singles or re.fullmatch(r"--json=[cgiosuv]*", value):
                pass
            else:
                option, sep, operand = value.partition("=")
                if option not in values:
                    reject("unreviewed option " + option)
                if not sep:
                    index += 1
                    if index >= len(args):
                        reject("missing option argument")
                    operand = args[index]
                allowed = values[option]
                if allowed is None:
                    if operand not in ("ata", "scsi", "nvme", "sat", "sat,12", "sat,16", "auto"):
                        reject("unverified passthrough route")
                elif operand not in allowed:
                    reject("unreviewed option argument")
            index += 1
        if targets != 1:
            reject("one explicit target is required")
    elif name == "nvme":
        legacy = {("id", "ctrl"): "id-ctrl", ("id", "ns"): "id-ns",
                  ("log", "smart"): "smart-log", ("log", "error"): "error-log",
                  ("log", "fw"): "fw-log", ("log", "self-test"): "self-test-log"}
        if tuple(args[:2]) in legacy:
            args = [legacy[tuple(args[:2])]] + args[2:]
        allowed = {"id-ctrl", "id-ns", "smart-log", "error-log", "self-test-log", "fw-log", "flush", "device-self-test"}
        if len(args) < 2 or args[0] not in allowed or args[1].startswith("-"):
            reject("only bounded Identify/log/flush/self-test commands are permitted")
        verb, opts = args[0], args[2:]
        if verb in ("id-ctrl", "id-ns"):
            valid = opts in ([], ["-H"], ["--human-readable"], ["--output-format=json"])
        elif verb in ("smart-log", "flush"):
            valid = len(opts) == 2 and opts[0] == "-n" and opts[1].isascii() and opts[1].isdecimal() and 1 <= int(opts[1]) <= 2 ** 32 - 1
            valid = valid or verb == "smart-log" and not opts
        elif verb == "device-self-test":
            valid = (len(opts) == 4 and opts[0] == "-n" and opts[1].isascii() and opts[1].isdecimal()
                     and 1 <= int(opts[1]) <= 2 ** 32 - 1 and opts[2] == "-s" and opts[3] in ("1", "2"))
        elif verb == "error-log":
            valid = opts in ([], ["-e", "16"])
        else:
            valid = not opts
        if not valid:
            reject("unreviewed option, namespace or self-test action")
    elif name in ("sg_inq", "sg_readcap", "sg_logs", "sg_requests", "sg_sync", "sg_start"):
        allowed = {"sg_inq": ([], ["--page=0x80"], ["--page=0x83"]),
                   "sg_readcap": ([], ["--readonly"], ["--long", "--readonly"], ["--readonly", "--long"]),
                   "sg_logs": (["--list"], ["--all"], ["--readonly", "--list"],
                               ["--readonly", "--page=0x05"], ["--readonly", "--page=0x06"],
                               ["--readonly", "--page=0x0d"], ["--readonly", "--page=0x10", "-HHH"]),
                   "sg_requests": (["--hex", "--maxlen=252"], ["--hex", "--maxlen=252", "--desc"]),
                   "sg_sync": ([],), "sg_start": (["--readonly", "--stop"],)}
        if not args or args[-1].startswith("-") or args[:-1] not in allowed[name]:
            reject("only the declared diagnostic/flush/local-stop form is permitted")
    elif name in ("mkfs.ext4", "mke2fs"):
        prefix = ["-t", "ext4"] if name == "mke2fs" else []
        expected = prefix + ["-E", "nodiscard,lazy_itable_init=1,lazy_journal_init=1"]
        if len(args) != len(expected) + 1 or args[:-1] != expected or args[-1].startswith("-"):
            reject("only reviewed scratch ext4 metadata with discard disabled is permitted")
    elif name == "e2fsck":
        if len(args) != 3 or args[:2] != ["-f", "-n"] or args[-1].startswith("-"):
            reject("only a non-modifying filesystem check is permitted")
    elif name == "blockdev":
        if not args or args[-1].startswith("-") or args[:-1] not in (["--getss", "--getpbsz", "--getsize64"], ["--flushbufs"], ["--rereadpt"]):
            reject("only geometry, target flush and partition reread are permitted")
    elif name == "blkdiscard":
        if (len(args) != 6 or args[:3] != ["--verbose", "--offset", "0"] or args[3] != "--length"
                or not args[4].isascii() or not args[4].isdecimal() or not 0 < int(args[4]) <= 2 ** 63 - 1 or args[5].startswith("-")):
            reject("only an exact bounded ordinary discard is permitted; force/secure/zeroout are forbidden")
    elif name == "wipefs":
        if not args or args[-1].startswith("-") or args[:-1] not in (["--json"], ["--no-act", "--json"], ["--all"]):
            reject("only signature inspection or reviewed metadata cleanup is permitted")
    elif name == "parted":
        valid = len(args) == 4 and args[0] == "--script" and args[2:] == ["mklabel", "gpt"]
        valid = valid or (len(args) == 9 and args[0] == "--script" and args[2:7] == ["unit", "B", "mkpart", "primary", "ext4"]
                          and all(re.fullmatch(r"[0-9]+B", value) for value in args[7:]))
        if not valid or args[1].startswith("-"):
            reject("only reviewed temporary GPT and exact scratch partition commands are permitted")
    elif name == "fio":
        # Engine modules, helper programs, external iologs and extra output files
        # can bypass operation effects. They are never accepted as fallbacks.
        keys = {"name", "filename", "ioengine", "iodepth", "numjobs", "direct", "offset", "size", "bs", "rw", "allow_file_create",
                "verify_state_save", "verify_dump", "verify_fatal", "exitall_on_error", "eta", "output-format", "verify", "do_verify",
                "refill_buffers", "end_fsync", "verify_pattern", "status-interval", "readonly", "rate", "thread"}
        opts = {}
        for value in args:
            if not value.startswith("--"):
                reject("job files and positional arguments are not permitted")
            key, _, data = value[2:].partition("=")
            if key not in keys or key in opts:
                reject("unknown or duplicate workload option")
            opts[key] = data
        if opts.get("ioengine", "psync") not in ("psync", "libaio", "io_uring") or opts.get("rw") not in ("read", "write"):
            reject("unreviewed workload engine or operation")
        if opts.get("numjobs", "1") != "1" or opts.get("direct", "0") not in ("0", "1"):
            reject("unreviewed workload concurrency or direct-I/O setting")
        if opts.get("thread") != "1":
            reject("workloads require explicit thread=1; forked job sessions are not a qualified process model")
        if opts.get("rw") == "read" and ("readonly" not in opts or opts["readonly"]):
            reject("read workloads must carry fio's readonly guard")
        if "readonly" in opts and opts["readonly"]:
            reject("readonly is a flag, not a configurable Boolean")
        # The built-in jobs suppress auxiliary files even when logging is off.
        # Reject altered values at the execution boundary as well as in builders.
        for key, expected in (("allow_file_create", "0"), ("verify_state_save", "0"),
                              ("verify_dump", "0"), ("verify_fatal", "1"),
                              ("exitall_on_error", "1")):
            if key in opts and opts[key] != expected:
                reject("unreviewed value for fio safety option " + key)
        for key in ("offset", "size", "iodepth", "numjobs"):
            if key in opts and (not opts[key].isascii() or not opts[key].isdecimal() or int(opts[key]) > 2 ** 63 - 1):
                reject("workload bounds must be exact nonnegative integers")
        if not 1 <= int(opts.get("iodepth", "1")) <= 64 or int(opts.get("size", "0")) <= 0:
            reject("workload size/depth exceeds the supported contract")
        if opts.get("rw") == "write" and (opts.get("allow_file_create") != "0" or opts.get("end_fsync") != "1"):
            reject("write workloads require existing-file and persistence guards")
        if "filename" not in opts or not opts["filename"] or ":" in opts["filename"]:
            reject("one explicit target is required")
    elif name == "dmesg":
        if not (args == ["--version"] or len(args) == 5 and args[0] == "--since" and args[2:] == ["--time-format", "iso", "--color=never"]):
            reject("only the bounded read-only kernel interval query is permitted")
    elif name == "dd":
        opts = {}
        for value in args:
            key, sep, data = value.partition("=")
            if not sep or key in opts or key not in {"if", "of", "bs", "count", "iflag", "oflag", "conv", "status", "skip", "seek"}:
                reject("unreviewed or duplicate dd argument")
            opts[key] = data
        if not {"if", "of", "count"} <= set(opts) or not opts["count"].isascii() or not opts["count"].isdecimal() or not 0 < int(opts["count"]) <= 2 ** 63 - 1:
            reject("one bounded input and output are required")
        for option, allowed in (("iflag", {"direct", "fullblock", "count_bytes", "skip_bytes"}),
                                ("oflag", {"direct", "seek_bytes"}), ("conv", {"fdatasync", "nocreat", "notrunc"})):
            if option in opts and (not opts[option] or not set(opts[option].split(",")) <= allowed):
                reject("unreviewed I/O flags, error masking or write effects")
        for key, flag, group in (("skip", "skip_bytes", "iflag"), ("seek", "seek_bytes", "oflag")):
            enabled = flag in opts.get(group, "").split(",")
            if key in opts:
                value = opts[key]
                if (not value.isascii() or not value.isdecimal() or
                        int(value) + int(opts["count"]) > 2 ** 63 - 1 or not enabled):
                    reject("byte offset must be exact, bounded and use the corresponding byte flag")
            elif enabled:
                reject("offset byte flag requires an explicit offset")
        if "seek" in opts and (opts["of"] == "/dev/null" or opts["if"] != "/dev/zero" or
                "notrunc" not in opts.get("conv", "").split(",") or "direct" not in opts.get("oflag", "").split(",")):
            reject("offset writes require the bounded direct deterministic zero writer")
        if "skip" in opts and (opts["of"] != "/dev/null" or opts["if"] == "/dev/zero"):
            reject("offset reads must preserve the target")
        if "status" in opts and opts["status"] not in ("progress", "none"):
            reject("unreviewed progress mode")
        if opts["of"] != "/dev/null" and (opts["if"] != "/dev/zero" or not {"fdatasync", "nocreat"} <= set(opts.get("conv", "").split(","))):
            reject("payload writes must use the bounded zero writer with persistence and no-create guards")


def firmware_test_kind(argv):
    """Recognize every admitted start spelling, never a passive self-test log."""
    name = Path(argv[0]).name
    if name == "nvme" and len(argv) > 1 and argv[1] == "device-self-test":
        return {"1": "short", "2": "long"}.get(argv[-1], "unknown")
    if name == "smartctl":
        for index, token in enumerate(argv[1:], 1):
            option, equals, value = token.partition("=")
            if option in ("-t", "--test"):
                if not equals and index + 1 < len(argv):
                    value = argv[index + 1]
                return value if value in ("short", "long") else "unknown"
    return ""


def accepted_test_start(status, protocol):
    """Only initiation has this smartctl bit mask. Completion needs fresh evidence."""
    return (type(status) is int and 0 <= status <= 255 and
            (status == 0 or protocol in ("ata", "scsi") and not status & 7))


def command_effect(argv):
    """Defense in depth for argv generated by a declared operation backend."""
    validate_command_contract(argv)
    name = Path(argv[0]).name
    if name in ("parted", "sfdisk", "mkfs.ext4", "mke2fs") or name == "wipefs" and "--all" in argv:
        return "metadata"
    if name in ("blkdiscard", "sg_unmap") or name == "nvme" and "dsm" in argv:
        return "deallocate"
    if name == "dd" and any(x.startswith("of=") and x != "of=/dev/null" for x in argv):
        return "payload-write"
    if name == "fio" and any(x in ("--rw=write", "--rw=randwrite", "--rw=readwrite", "--rw=randrw", "--do_verify=1") for x in argv):
        return "payload-write"
    return "observe"


def command_transcript_policy(argv, display=False, announce=False):
    """Operator visibility from known command intent; no execution authority.

    Always show an attempted state-changing/firmware action, a principal
    workload and persistence barrier. Selected disk report success is shown
    on settlement; optional failed probes and routine polls are technical
    details unless a material fault is observed. Do not use this result in
    admission, retry policy, completion or health assessment.
    """
    if not argv:
        return 'hidden', ''
    name, args = Path(argv[0]).name, list(argv[1:])
    if (args in (['--version'], ['--help'], ['-V'], ['--enghelp'], ['--cmdhelp=thread'])
            or name == 'nvme' and args == ['version']):
        return 'hidden', ''
    try:
        effect = command_effect(argv)
    except runtime_errors.CheckError:
        # Advisory providers and test fixtures have their own boundaries.
        # A presentation hint must not grant or deny native command authority.
        effect = 'unclassified'
    effects = {'metadata': 'changes on-disk metadata',
               'payload-write': 'writes target payload',
               'deallocate': 'deallocates target blocks'}
    if effect in effects:
        return 'live', effects[effect]
    if firmware_test_kind(argv):
        return 'live', 'starts autonomous drive firmware test'
    if name in ('sg_start',):
        return 'live', 'changes device operating state'
    if (name == 'sg_sync' or name == 'hdparm' and '-F' in args or
            name == 'nvme' and args[:1] == ['flush'] or
            name == 'blockdev' and '--flushbufs' in args):
        return 'live', 'persistence barrier'
    if name == 'partprobe' or name == 'blockdev' and '--rereadpt' in args:
        return 'live', 'refreshes kernel partition state'
    if name in ('dd', 'fio', 'e2fsck'):
        return 'live', ''
    if name == 'smartctl':
        return ('report' if announce else 'hidden'), ''
    # The selected-drive and final assessment already describe the identity
    # and health. Repeated supplementary inquiry/capability/log-page reports
    # add little to the operator timeline; faults still promote themselves.
    # Native capacity/PI and post-cleanup signatures are distinct evidence.
    if name in ('sg_readcap', 'wipefs'):
        return ('report' if display and announce else 'hidden'), ''
    return 'hidden', ''


def command_failure_text(result):
    """Use recognized diagnostic structure instead of scanning quoted identifiers."""
    lines = result.stdout.splitlines()
    if result.stdout.lstrip().startswith("{"):
        try:
            data = json.loads(result.stdout)
            if isinstance(data, dict) and isinstance(data.get("smartctl"), dict):
                lines = command_output.smart_diagnostic_lines(data, result)
            elif isinstance(data, dict) and isinstance(data.get("jobs"), list):
                lines = []  # fio counts/error fields are validated separately; job names are data.
        except (ValueError, TypeError, RecursionError):
            pass
    lines += result.stderr.splitlines()
    return "\n".join(line for line in lines if not command_output.diagnostic_context_line(line)).lower()


def surface_errno_causes(result):
    """Typed errno observations from a failed bounded data command.

    ENODATA can be Linux block MEDIUM status, but neither the errno nor
    the string identifies damaged media. Request/target correlation is a
    separate evidence boundary.
    """
    if not result.argv:
        return ()
    name = Path(result.argv[0]).name
    if name not in ("dd", "fio") or type(result.returncode) is not int:
        return ()
    try:
        validate_command_contract(result.argv)
    except runtime_errors.CheckError:
        return ()
    if any(arg in ("--help", "--version", "--enghelp", "--cmdhelp=thread") for arg in result.argv):
        return ()
    if name == "dd":
        if result.returncode == 0:
            return ()
        opts = dict(arg.split("=", 1) for arg in result.argv[1:])
        endpoint = opts.get("if") if opts.get("of") == "/dev/null" else opts.get("of")
        operation = "reading" if opts.get("of") == "/dev/null" else "writing"
        if endpoint and any(re.fullmatch(r"dd: error " + operation + r" (?:['‘]?" +
                    re.escape(endpoint) + r"['’]?): No data available", line.strip())
                    for line in result.stderr.splitlines()):
            return ("path-or-media",)
        return ()
    try:
        # Classify an error-bearing terminal document without using the
        # success-only parser. An incomplete result never grants completion.
        parser = command_output.FioJSONStream()
        parser.feed(result.stdout)
        jobs = parser.finish().get("jobs")
        if not isinstance(jobs, list) or len(jobs) != 1 or not isinstance(jobs[0], dict):
            return ()
        number = value_parsing.exact_int(jobs[0].get("error"))
    except (runtime_errors.CheckError, ValueError, TypeError, AttributeError):
        return ()
    if number in {errno.EIO, errno.ENODATA, errno.ENODEV, errno.ENXIO, errno.EREMOTEIO, errno.ETIMEDOUT}:
        return ("path-or-media",)
    if number in (errno.EACCES, errno.EPERM, errno.EBUSY):
        return ("access",)
    return ()


def command_failure_causes(result):
    """Retain every material command cause; transport EIO is not media proof.

    Ordering chooses the primary display cause only. It never gives a weaker
    compatibility or access message permission to erase a simultaneous fault.
    Callers interpreting successful structured health/history use their native
    parsers; this function classifies a failed attempt, not a drive's health.
    """
    text = command_failure_text(result)
    causes = []
    stop_kind = getattr(result, "stop_kind", "")
    if isinstance(stop_kind, str) and stop_kind:
        causes.append(stop_kind)
    if result.timed_out:
        causes.append("timeout")
    if getattr(result, "skipped", False) or result.interrupted and not result.timed_out and not result.stalled:
        causes.append("operator")
    if result.truncated:
        causes.append("evidence")
    errno_causes = surface_errno_causes(result)
    if "path-or-media" in errno_causes or re.search(r"input/output error|i/o error|remote i/o|transport error|connection reset|no such device|timed? ?out|medium error|unrecovered read", text):
        causes.append("path-or-media")
    if "access" in errno_causes or re.search(r"permission denied|operation not permitted|device or resource busy|resource temporarily unavailable", text):
        causes.append("access")
    if re.search(r"unrecognized option|unknown option|invalid option|illegal option|unsupported option|not supported|not implemented|invalid argument|(?:unknown|unrecognized|invalid) (?:sub)?command|\bdeprecated\b", text):
        causes.append("capability")
    return tuple(dict.fromkeys(causes)) or ("command",)


def persistence_barrier_retryable(result):
    """Only a settled, pure temporary BLKFLSBUF rejection can be repeated.

    A second flush submits no replacement payload. Ambiguous synchronization,
    transport/medium errors, incomplete capture and mixed messages are held.
    """
    return bool(result is not None and result.actor_state == "terminated"
        and result.returncode > 0 and not (result.interrupted or result.timed_out or result.truncated
            or result.skipped or result.stop_kind or result.cleanup_causes)
        and len(result.argv) == 3 and result.argv[:2] == ["blockdev", "--flushbufs"]
        and not result.stdout.strip()
        and re.fullmatch(r"blockdev: ioctl error on BLKFLSBUF: (?:Device or resource busy|Resource temporarily unavailable)",
                         result.stderr.strip())
        and set(command_failure_causes(result)) == {"access"})


def verification_step(argv):
    if argv and argv[:-1] == ["e2fsck", "-f", "-n"]:
        return "filesystem"
    if argv and argv[:-1] == ["wipefs", "--json"]:
        return "teardown"
    return None


def settled_empty_deadline(result):
    """A supervisor deadline alone, without a user request or diagnostic payload."""
    return bool(result is not None and result.actor_state == "terminated"
                and result.returncode in (-9, -15) and result.stop_kind == "timeout" and result.timed_out
                and not (result.stalled or result.stall_reason or result.skipped or result.pause_requested
                         or result.progress_frames_omitted or result.cleanup_causes or result.truncated
                         or result.stdout.strip() or result.stop_details)
                and set(command_failure_causes(result)) == {"timeout"})


def empty_health_route(result):
    """A settled, silent observation can be missing despite a successful exit."""
    if (result is None or result.argv[:2] != ["smartctl", "--json=o"] or result.stderr.strip()
            or result.pause_requested or result.progress_frames_omitted or firmware_test_kind(result.argv)):
        return ""
    if settled_empty_deadline(result):
        return "smart-deadline"
    if (result.actor_state == "terminated" and result.returncode == 0 and not result.stdout.strip()
            and not (result.timed_out or result.interrupted or result.truncated or result.skipped
                     or result.stalled or result.stall_reason or result.stop_kind or result.stop_details
                     or result.cleanup_causes)):
        return "smart-empty"
    return ""


def exact_repeat_allowed(kind, result):
    """A deadline with partial diagnostic output might conceal another fault."""
    if kind == "persistence-repeat":
        return persistence_barrier_retryable(result)
    if kind != "verification-repeat" or not settled_empty_deadline(result):
        return False
    step = verification_step(result.argv)
    if not step or not result.argv[-1] or result.argv[-1].startswith("-"):
        return False
    # e2fsck normally writes its version to stderr before inspecting the medium.
    return not result.stderr.strip() or (step == "filesystem" and bool(re.fullmatch(
        r"e2fsck [0-9]+(?:\.[0-9]+){1,3} \([0-9]{1,2}-[A-Za-z]{3}-[0-9]{4}\)", result.stderr.strip())))


def command_failure_kind(result):
    """Backward-compatible primary category; decisions use all causes."""
    return command_failure_causes(result)[0]


def command_evidence(result):
    """A detached record of the exact failed/successful attempt, including raw evidence."""
    provenance = getattr(result, "provenance", None)
    return {"argv": list(result.argv), "status": result.returncode,
            "stdout": result.stdout, "stderr": result.stderr,
            "causes": list(command_failure_causes(result)) if result.returncode else [],
            "complete": not (result.truncated or result.interrupted or result.timed_out),
            "stop_kind": getattr(result, "stop_kind", ""),
            "actor_state": getattr(result, "actor_state", "unobserved"),
            "provenance": dataclasses.asdict(provenance) if provenance is not None else None}


def compatibility_rejection(result, argv=None, allowed_causes=("capability",), runner=None):
    """One fail-closed admission guard for code-owned compatibility alternatives.

    Returning an empty string establishes eligibility only. The caller still
    owns target revalidation, the exact alternative, mode/budget and completion.
    """
    if result is None:
        return "No terminal evidence for the failed attempt"
    if argv is not None and list(result.argv) != list(argv):
        return "The terminal evidence belongs to another command"
    if (type(result.returncode) is not int or result.returncode < 0 or
            result.interrupted or result.timed_out or result.truncated or
            getattr(result, "skipped", False) or getattr(result, "stop_kind", "") or
            getattr(result, "actor_state", "unobserved") in ("pending", "active", "unknown")):
        return "The attempt has incomplete evidence, a stop or unresolved actor activity"
    if runner is not None:
        state = vars(runner)
        if state.get("active") is not None or state.get("blocked_reason"):
            return "Native activity or supervision is unresolved"
        ui = state.get("ui")
        if ui is not None and (getattr(ui, "output_failed", False) or getattr(ui, "log_failed", False)):
            return "Evidence output is unavailable"
    if set(command_failure_causes(result)) - set(allowed_causes):
        return "The original attempt contains a cause outside this compatibility remedy"
    return ""


# The actual fio io_uring initialization rejection can precede its one
# terminal JSON document on stdout. This is deliberately not a general
# "find the first brace" parser: unrelated diagnostics remain disqualifying.
_FIO_INIT_PREFIX = re.compile(
    r"fio: pid=[0-9]{1,12}, err=([0-9]{1,3})/file:engines/io_uring\.c:[0-9]{1,8}, "
    r"func=io_queue_init, error=(Operation not permitted|Function not implemented|Operation not supported)",
    re.I)
_FIO_INIT_ERRORS = {"operation not permitted": errno.EPERM,
                    "function not implemented": errno.ENOSYS,
                    "operation not supported": errno.EOPNOTSUPP}


def _fio_initialization_document(stdout, argv):
    """Return (one complete strict document, recognized prefix errno or None)."""
    text = stdout.strip()
    prefix_errno = None
    if not text.startswith("{"):
        diagnostic, newline, text = text.partition("\n")
        match = _FIO_INIT_PREFIX.fullmatch(diagnostic.rstrip("\r"))
        if (not newline or match is None or "--ioengine=io_uring" not in argv
                or int(match.group(1)) != _FIO_INIT_ERRORS[match.group(2).lower()]):
            raise ValueError("Unrecognized or contradictory fio pre-document diagnostic")
        prefix_errno = int(match.group(1))
    # Duplicate keys, nonfinite numbers, trailing output and incomplete JSON
    # never establish exact zero-transfer evidence.
    return value_parsing.strict_json_loads(text), prefix_errno


def fio_read_initialization_rejected(argv, result, runner=None):
    """Prove a pure, pre-transfer async-read rejection before selecting psync."""
    if (not argv or Path(argv[0]).name != "fio" or "--rw=read" not in argv or
            [arg for arg in argv if arg.startswith("--rw=")] != ["--rw=read"] or
            len([arg for arg in argv if arg.startswith("--ioengine=")]) != 1 or
            not any(option in argv for option in ("--ioengine=libaio", "--ioengine=io_uring")) or
            result is None or not result.returncode or
            compatibility_rejection(result, argv, ("capability", "access"), runner)):
        return False
    # A live execution must establish the result of actual actor settlement,
    # not merely avoid one of the recognized unresolved states.
    if (runner is not None and getattr(result, "actor_state", "") != "terminated"
            or getattr(result, "stalled", False) or getattr(result, "cleanup_causes", ())):
        return False
    if "--do_verify=1" in argv or any(arg.startswith("--verify=") and arg != "--verify=0" for arg in argv):
        return False
    # An access cause is allowed only for this known engine-initialization
    # contract. A generic permission denial remains a non-recoverable fault.
    message = result.stderr + "\n" + result.stdout
    signature = re.search(r"(?:io_uring|libaio)[^\r\n]*(?:not supported|not implemented|operation not permitted)|"
                          r"io_setup[^\r\n]*(?:not supported|not implemented)|"
                          r"(?:io_uring|libaio)[^\r\n]*io_queue_init[^\r\n]*operation not permitted", message, re.I)
    if not signature or getattr(result, "progress_frames_omitted", 0):
        return False
    if "access" in command_failure_causes(result):
        for line in message.splitlines():
            if (re.search(r"permission denied|operation not permitted|device or resource busy|resource temporarily unavailable", line, re.I)
                    and not re.search(r"(?:io_uring|libaio).*operation not permitted", line, re.I)):
                return False
    if not result.stdout.strip():
        # Only an explicit initialization-site diagnostic has a pre-transfer
        # meaning without counters. Generic engine/access text, any unrelated
        # line, or evidence of progress requires a complete structured result.
        stderr = result.stderr.strip()
        synthetic = bool(runner is not None and getattr(runner, "simulated", False))
        if synthetic:
            stderr = re.sub(r" \[SYNTHETIC\]$", "", stderr)
        if "--ioengine=libaio" in argv:
            return bool(re.fullmatch(r"fio: libaio: io_setup failed: (?:Function not implemented|Operation not supported|Operation not permitted)", stderr, re.I))
        match = _FIO_INIT_PREFIX.fullmatch(stderr)
        return bool(match and int(match.group(1)) == _FIO_INIT_ERRORS[match.group(2).lower()])
    try:
        data, prefix_errno = _fio_initialization_document(result.stdout, argv)
        command_output.validate_fio_job(data, argv)
        error, read, written = command_output.fio_job_counts(data, initialization=True)
        if read or written or error not in _FIO_INIT_ERRORS.values():
            return False
        if prefix_errno is not None and (error != prefix_errno or
                getattr(result, "actor_state", "") != "terminated"):
            return False
        # Bind any structured initialization diagnostic in stderr to the
        # actual engine and the final job errno as well.
        for line in result.stderr.splitlines():
            match = _FIO_INIT_PREFIX.fullmatch(line)
            if match is not None and ("--ioengine=io_uring" not in argv
                    or int(match.group(1)) != _FIO_INIT_ERRORS[match.group(2).lower()]
                    or error != int(match.group(1))):
                return False
        return True
    except (runtime_errors.CheckError, TypeError, ValueError, RecursionError):
        return False


def readonly_diagnostic_fallback(argv, result):
    """Offer one evidence-triggered compatibility alternative, never execute it.

    Only optional NVMe Identify and selected log reads are eligible.  Callers
    bound the total attempts, retain every command/result, and reapply ordinary
    warning checks.  This helper is not for mandatory identity/health parsing,
    self-test starts, flushes, recovery writes, format/reset, or arbitrary flags.
    """
    if (not isinstance(argv, (list, tuple)) or len(argv) < 3 or
            any(not isinstance(arg, str) for arg in argv) or argv[0] != "nvme" or
            compatibility_rejection(result, argv)):
        return None
    legacy = {
        "id-ctrl": ("id", "ctrl"), "id-ns": ("id", "ns"),
        "smart-log": ("log", "smart"), "error-log": ("log", "error"),
        "fw-log": ("log", "fw"), "self-test-log": ("log", "self-test"),
    }
    if argv[1] in legacy:
        name, tail, old_form = argv[1], list(argv[2:]), True
    elif len(argv) >= 4 and tuple(argv[1:3]) in legacy.values():
        name = next(key for key, value in legacy.items() if value == tuple(argv[1:3]))
        tail, old_form = list(argv[3:]), False
    else:
        return None
    # Restrict the entire argument shape, including namespace/log entry bounds.
    # Never strip an arbitrary rejected option such as readonly, timeout or JSON.
    if not tail or not re.fullmatch(r"/dev/nvme[0-9]+(?:n[0-9]+)?", tail[0]):
        return None
    options = tail[1:]
    if name in ("id-ctrl", "id-ns"):
        valid = options in ([], ["-H"], ["--human-readable"])
    elif name == "smart-log":
        valid = (not options or len(options) == 2 and options[0] == "-n" and
                 re.fullmatch(r"[1-9][0-9]{0,9}", options[1]) is not None and
                 int(options[1]) <= 4294967295)
    elif name == "error-log":
        valid = options in ([], ["-e", "16"])
    else:
        valid = not options
    if not valid:
        return None
    output = result.stdout + "\n" + result.stderr
    if re.search(r"permission denied|operation not permitted|input/output error|i/o error|"
                 r"nvme status|invalid[_ ](?:field|opcode)|ioctl|critical|media error|"
                 r"device or resource busy|no such device|timed? ?out|timeout|"
                 r"not a (?:block|character) device", output, re.I):
        return None
    display_flag = next((flag for flag in ("-H", "--human-readable") if flag in options), None)
    flag_pattern = (r"(?:-H|['\"`]H['\"`])" if display_flag == "-H" else
                    re.escape(display_flag) if display_flag else r"(?!)")
    # Mixed compatibility text plus an unrelated explicit warning/error never
    # qualifies.  In particular a later successful retry must not launder an
    # original controller fault.  Every attempted result remains auditable.
    notices = [line for line in output.splitlines()
               if re.search(r"\b(?:warning|error|fatal)\s*:", line, re.I)]
    for line in notices:
        flag_notice = (display_flag and re.search(flag_pattern, line) and
                       re.search(r"(?:unknown|unrecognized|invalid|illegal) option|\bdeprecated\b", line, re.I))
        name_notice = (old_form and name in line and
                       (re.search(r"(?:unknown|unrecognized|invalid) (?:sub)?command|(?:sub)?command.*not (?:found|recognized)", line, re.I) or
                        re.search(r"\bdeprecated\b", line, re.I) and " ".join(legacy[name]) in line))
        if not (flag_notice or name_notice):
            return None
    if display_flag:
        # Diagnostic text must name this exact display flag, not any option.
        for line in output.splitlines():
            if (re.search(flag_pattern, line) and
                    (result.returncode != 0 and re.search(r"(?:unknown|unrecognized|invalid|illegal) option", line, re.I) or
                     re.search(r"\bdeprecated\b", line, re.I))):
                replacement = list(argv)
                replacement.remove(display_flag)
                return replacement, "This tool rejected/deprecated its display-only flag; repeat the same read-only query without that formatting option."
    if old_form:
        for line in output.splitlines():
            if (name in line and
                    (result.returncode != 0 and re.search(r"(?:unknown|unrecognized|invalid) (?:sub)?command|(?:sub)?command.*not (?:found|recognized)", line, re.I) or
                     re.search(r"\bdeprecated\b", line, re.I) and " ".join(legacy[name]) in line)):
                return (["nvme"] + list(legacy[name]) + tail,
                        "This tool reports the legacy query name unavailable/deprecated; repeat its documented read-only Identify/log equivalent.")
    return None


NATIVE_PROCESS_MODELS = frozenset((
    "smartctl", "lsblk", "blockdev", "fuser", "dd", "fio", "wipefs", "parted",
    "partprobe", "udevadm", "mkfs.ext4", "mke2fs", "e2fsck", "sg_requests",
    "sg_sync", "sg_readcap", "sg_inq", "sg_logs", "sg_start", "hdparm", "nvme",
    "blkdiscard", "journalctl", "dmesg", "zpool"))


def command_process_model(argv):
    """Admit only the finite code-owned native utility/process configurations.

    Commands are still checked by their preservation grammar and tool identity.
    These utilities run in the launched session; fio workloads explicitly use
    one thread job rather than a new-session forked job. No arbitrary shell,
    interpreter, job file, helper program or external engine is a production
    backend. This is not a universal descendant/daemon containment mechanism.
    """
    name = Path(argv[0]).name
    if name not in NATIVE_PROCESS_MODELS:
        raise runtime_errors.CheckError("No qualified native process model for backend: " + name)
    return "threaded-session" if name == "fio" and "--thread=1" in argv else "same-session"


def optional_diagnostic_unsupported(result):
    """Recognize an unavailable extra report, never a generic command or I/O failure."""
    if result.returncode <= 0 or compatibility_rejection(result, result.argv, ("capability", "command")):
        return False
    if not result.argv or Path(result.argv[0]).name not in ("sg_logs", "sg_inq", "sg_readcap", "nvme", "hdparm"):
        return False
    text = result.stdout + "\n" + result.stderr
    if re.search(r"checksum|input/output|\bI/O\b|medium error|hardware error|timed? out|timeout|permission denied|not permitted|device busy|disconnect|reset|aborted|not ready|unit attention|short (?:transfer|read)|malformed|corrupt|unexpected|missing sense", text, re.I):
        return False
    supported_error = r"(?:invalid|unsupported) (?:command operation code|operation code|opcode)|(?:unsupported|not supported) (?:log |page|field|command)|(?:command|log page|log|page|feature) (?:is )?not supported|unrecognized (?:option|argument)|unknown option|invalid option"
    if not re.search(supported_error, text, re.I):
        return False
    for line in text.splitlines():
        if re.search(r"\b(?:error|warning|failed|failure|sense key)\b", line, re.I):
            if not re.search(supported_error, line, re.I) and not re.fullmatch(r"\s*Sense key:\s*Illegal Request\s*", line, re.I):
                # A numeric counter heading is data, not another diagnostic.
                if not re.fullmatch(r"\s*[A-Za-z -]*(?:error|failure)(?: count| counter|s)\s*[:=]\s*0\s*", line, re.I):
                    return False
    return True


HOST_TOOL_QUERIES = (
    ("smartctl", "Identity and health", ("--version",)),
    ("lsblk", "Identity and health", ("--version",)),
    ("blockdev", "Identity and health", ("--version",)),
    ("fuser", "Identity and health", ("-V",)),
    ("dd", "Workloads", ("--version",)),
    ("fio", "Workloads", ("--version",)),
    ("wipefs", "Temporary metadata", ("--version",)),
    ("parted", "Temporary metadata", ("--version",)),
    ("partprobe", "Temporary metadata", ("--version",)),
    ("udevadm", "Temporary metadata", ("--version",)),
    ("mkfs.ext4", "Temporary metadata", ("-V",)),
    ("mke2fs", "Temporary metadata", ("-V",)),
    ("e2fsck", "Temporary metadata", ("-V",)),
    ("sg_requests", "Protocol and final state", ("--version",)),
    ("sg_sync", "Protocol and final state", ("--version",)),
    ("sg_readcap", "Protocol and final state", ("--version",)),
    ("sg_inq", "Protocol and final state", ("--version",)),
    ("sg_logs", "Protocol and final state", ("--version",)),
    ("sg_start", "Protocol and final state", ("--version",)),
    ("hdparm", "Protocol and final state", ("-V",)),
    ("nvme", "Protocol and final state", ("version",)),
    ("blkdiscard", "Protocol and final state", ("--version",)),
    ("journalctl", "Kernel evidence", ("--version",)),
    ("dmesg", "Kernel evidence", ("--version",)),
)
