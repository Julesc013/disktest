"""Pure builders for code-owned native commands and ranges."""
import re
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional

from . import command_contracts
from . import constants
from . import disk_health
from . import runtime_errors
from . import value_parsing


def aligned_ranges(size, block_size=4 * constants.MIB, logical=512):
    """Exact main region plus aligned remainder, with no gap or overlap."""
    if (not disk_health.conventional_block_length(logical) or type(size) is not int or
            type(block_size) is not int or size <= 0 or size > 2 ** 63 - 1 or
            block_size <= 0 or size % logical or block_size % logical):
        raise runtime_errors.CheckError("Invalid direct-I/O range geometry")
    main = size // block_size * block_size
    ranges = []
    if main:
        ranges.append((0, main, block_size))
    if size - main:
        ranges.append((main, size - main, logical))
    return ranges


def transfer_block(preferred, logical):
    """Choose a whole number of logical blocks within the bounded native buffer."""
    if (not disk_health.conventional_block_length(logical) or logical > 16 * constants.MIB or
            type(preferred) is not int or preferred <= 0):
        raise runtime_errors.CheckError("Invalid logical transfer block")
    return max(logical, preferred // logical * logical)


def checkpoint_ranges(size, logical):
    """Bound checkpoint count even for very large reported capacities."""
    if (not disk_health.conventional_block_length(logical) or type(size) is not int or
            not 0 < size <= 2 ** 63 - 1 or size % logical):
        raise runtime_errors.CheckError("Invalid checkpoint geometry")
    blocks = size // logical
    # At most 1024 extents. On ordinary drives, 16 GiB per checkpoint.
    interval = max(16 * constants.GIB // logical, (blocks + 1023) // 1024, 1) * logical
    return [(start, min(interval, size - start)) for start in range(0, size, interval)]


def scratch_layout(device, requested):
    if disk_health.block_geometry_reason(device) or type(requested) is not int or requested <= 0:
        raise runtime_errors.CheckError("Scratch partition needs verified ordinary block geometry and a positive exact byte count")
    start = ((max(constants.MIB, device.logical) + device.logical - 1) // device.logical) * device.logical
    reserve = max(2 * constants.MIB, 34 * device.logical)  # GPT entries/header at both ends.
    size = min(requested, device.size - start - reserve)
    size = size // device.logical * device.logical
    if size < 32 * constants.MIB:
        raise runtime_errors.CheckError("Insufficient space for a >=32 MiB temporary ext4 test partition")
    return start, size


# Pure command construction shared by the preview and the native executor.
# These helpers never discover, open, mutate or execute anything.

@dataclass
class CommandRow:
    argv: Optional[List[str]]
    description: str
    condition: str = ""
    optional: bool = False


@dataclass
class PlanStage:
    key: str
    title: str
    mutation: bool
    rows: List[CommandRow]


PLAN_SCRATCH_TARGET = "<verified-scratch-partition>"


PLAN_KERNEL_SINCE = "<run-start-time>"


PLAN_BINDING_NOTE = (
    "Disk /dev paths below identify the audited targets. At execution, data commands use "
    "their pinned /proc/self/fd/N bindings; the scratch partition is resolved only after its "
    "exact offset/length is verified. Placeholder paths are previews, not runnable commands. "
    "Every actual argv is printed immediately before execution."
)


PLAN_GATE_NOTE = (
    "Before workload operations: recheck identity, disk instance, geometry, ownership, "
    "mounts, holders, process users, health deltas and the selected temperature limit. "
    "Stop on conflict; no automatic write retry or forced unmount. Repeated discovery/status "
    "queries are safety checks, not additional surface-test stages."
)


SCSI_HEALTH_OPTIONS = ("-i", "-H", "-l", "error", "-l", "selftest")


def recovery_health_query(argv, protocol, endpoints):
    """Match read-only profiles only. The caller still validates native health."""
    if (len(argv) < 4 or Path(argv[0]).name != "smartctl" or argv[1] != "--json=o"
            or not argv[-1] or argv[-1] not in endpoints):
        return False
    try:
        command_contracts.validate_command_contract(argv)
    except runtime_errors.CheckError:
        return False
    options = tuple(argv[2:-1])
    if options[-2:-1] == ("-d",):
        if protocol == "scsi" and options[-1] not in ("scsi", "auto"):
            return False
        options = options[:-2]
    if options in (("-x",), ("-a",), ("--all",), ("--xall",)):
        return True
    if protocol != "scsi" or options[:len(SCSI_HEALTH_OPTIONS)] != SCSI_HEALTH_OPTIONS:
        return False
    return options[len(SCSI_HEALTH_OPTIONS):] in (
        (), ("-l", "background"), ("-l", "sasphy"), ("-l", "background", "-l", "sasphy"))


def smart_command(device, core=False, *, minimal=False, background=False, sasphy=False):
    """Declared read-only SMART profiles; retain supported material log pages.

    In smartmontools 7.4, -a/-x both enable vendor attributes/READ DEFECT
    DATA. The SCSI selective route excludes -A; -H includes available
    solid-state media statistics, and -l error includes pending-defect data.
    Background and SAS port logs are selected from the earlier observed
    capability, not guessed from the vendor.
    """
    if not core and device.protocol == "scsi" and device.scsi_log_pages:
        core, minimal = True, True
        background = 0x15 in device.scsi_log_pages
        sasphy = 0x18 in device.scsi_log_pages
    if (minimal or background or sasphy) and device.protocol != "scsi":
        raise runtime_errors.CheckError("Selective SMART log profile requires SCSI")
    if minimal:
        if not core:
            raise runtime_errors.CheckError("Minimal SMART profile is a core diagnostic route")
        options = list(SCSI_HEALTH_OPTIONS)
    else:
        options = (["-a"] if device.protocol == "scsi" else
                   ["-i", "-H", "-c", "-A", "-g", "security", "-l", "xerror,error", "-l", "xselftest,selftest"]) if core else ["-x"]
    if core and device.protocol != "ata" and "-g" in options:
        index = options.index("-g")
        del options[index:index + 2]
    if background:
        options += ["-l", "background"]
    if sasphy:
        options += ["-l", "sasphy"]
    argv = ["smartctl", "--json=o"] + options
    if device.smart_type:
        argv += ["-d", device.smart_type]
    return argv + [device.path]


def nvme_identify_command(device, machine=False):
    return ["nvme", "id-ctrl", device.controller, "--output-format=json" if machine else "-H"]


def diagnostic_commands(device):
    commands = []
    if device.protocol == "nvme" and device.controller:
        commands += [nvme_identify_command(device),
                     ["nvme", "id-ns", device.path, "-H"],
                     ["nvme", "smart-log", device.controller, "-n", str(device.nsid)],
                     ["nvme", "error-log", device.controller, "-e", "16"]]
        if device.selftest_supported is not False:
            commands.append(["nvme", "self-test-log", device.controller])
        commands.append(["nvme", "fw-log", device.controller])
        pci = next((part for part in reversed(Path(device.sys_path).parts)
                    if re.fullmatch(r"[0-9a-fA-F]{4}:[0-9a-fA-F]{2}:[0-9a-fA-F]{2}\.[0-7]", part)), "")
        if pci:
            commands.append(["lspci", "-vv", "-s", pci])
    elif device.protocol == "ata":
        commands.append(["hdparm", "-I", device.path])
    if device.sg or device.protocol == "scsi":
        sg = device.sg or device.path
        commands += [["sg_inq", sg], ["sg_inq", "--page=0x80", sg],
                     ["sg_inq", "--page=0x83", sg], ["sg_readcap", "--long", "--readonly", sg],
                     ["sg_logs", "--list", sg]]
        if not device.scsi_log_pages:
            commands.append(["sg_logs", "--all", sg])
    return commands


def selftest_command(device, kind):
    if kind not in ("short", "long"):
        raise runtime_errors.CheckError("Self-test command requires short or long")
    if device.protocol == "nvme":
        return ["nvme", "device-self-test", device.controller, "-n", str(device.nsid),
                "-s", "1" if kind == "short" else "2"]
    argv = ["smartctl", "-t", kind]
    if device.smart_type:
        argv += ["-d", device.smart_type]
    return argv + [device.path]


def flush_commands(device, target, whole_target=None):
    commands = [["blockdev", "--flushbufs", target]]
    if device.protocol == "nvme":
        commands.append(["nvme", "flush", device.controller, "-n", str(device.nsid)])
    elif device.protocol == "scsi" or device.sg:
        commands.append(["sg_sync", device.sg or device.path])
    elif device.protocol == "ata":
        commands.append(["hdparm", "-F", whole_target or device.path])
    else:
        raise runtime_errors.CheckError("No verified hardware persistence barrier for this command set")
    return commands


def partition_refresh_commands(target, config=None):
    refresh = ["blockdev", "--rereadpt", target] if config and config.command_backends.get("refresh") == "blockdev" else ["partprobe", target]
    return [refresh, ["udevadm", "settle", "--timeout=20"]]


def wipe_command(target, inspect=False):
    return ["wipefs", "--json" if inspect else "--all", target]


def partition_commands(target, start, size):
    return [["parted", "--script", target, "mklabel", "gpt"],
            ["parted", "--script", target, "unit", "B", "mkpart", "primary", "ext4",
             str(start) + "B", str(start + size - 1) + "B"]]


def fio_commands(device, target, offset, size, mode, config=None, read_choice=None):
    if mode not in ("sample", "compare", "read"):
        raise runtime_errors.CheckError("Fio mode requires sample, compare or read")
    if (not disk_health.conventional_block_length(device.logical) or type(device.size) is not int or device.size <= 0 or
            type(size) is not int or size <= 0 or size > 2 ** 63 - 1 or
            type(offset) is not int or offset < 0 or offset % device.logical or offset + size > device.size):
        raise runtime_errors.CheckError("Fio byte range is misaligned or exceeds the approved device")
    engine, depth = "psync", 1
    if mode == "read" and read_choice is not None:
        engine, depth = read_choice.engine, read_choice.depth
    elif mode == "read" and config is not None and device.media == "ssd":
        available = config.tool_features.get("fio_engines", [])
        requested = config.read_engine
        if requested != "auto" and requested not in available:
            raise runtime_errors.CheckError("Requested fio engine has not been verified available: " + requested)
        # libaio is the conservative asynchronous default. io_uring requires an
        # explicit preference because kernel security policies often disable it.
        engine = requested if requested != "auto" else "libaio" if "libaio" in available else "psync"
        depth = (config.read_depth or (16 if device.protocol == "nvme" else 8)) if engine != "psync" else 1
        if config.read_depth not in (0, 1) and engine == "psync":
            raise runtime_errors.CheckError("psync is synchronous; choose an available async engine for queue depth above 1")
    jobs = []
    for relative, length, block in aligned_ranges(size, transfer_block(constants.MIB, device.logical), device.logical):
        argv = ["fio", "--name=disktest", "--filename=" + target,
                "--ioengine=" + engine, "--iodepth=" + str(depth), "--numjobs=1", "--thread=1", "--direct=1",
                "--offset=%s" % (offset + relative), "--size=%s" % length,
                "--bs=%s" % block, "--rw=" + ("write" if mode == "sample" else "read"),
                "--allow_file_create=0", "--verify_state_save=0", "--verify_dump=0",
                "--verify_fatal=1", "--exitall_on_error=1", "--eta=never", "--output-format=json"]
        if mode == "sample":
            argv += ["--verify=crc32c", "--do_verify=1", "--refill_buffers=1", "--end_fsync=1"]
        elif mode == "compare":
            argv += ["--readonly", "--verify=pattern", "--verify_pattern=0x00"]
        else:
            argv += ["--readonly", "--verify=0"]
        if config is not None and config.tool_features.get("fio_status_interval") is True:
            argv.append("--status-interval=10")
        jobs.append((argv, length))
    return jobs


def mkfs_command(target, config=None):
    program = ["mke2fs", "-t", "ext4"] if config and config.command_backends.get("mkfs") == "mke2fs" else ["mkfs.ext4"]
    return program + ["-E", "nodiscard,lazy_itable_init=1,lazy_journal_init=1", target]


def fsck_command(target):
    return ["e2fsck", "-f", "-n", target]


def read_command(target, size):
    return ["dd", "if=" + target, "of=/dev/null", "bs=4M",
            "iflag=direct,fullblock,count_bytes", "count=%s" % size, "status=progress"]


def validate_extent(device, offset, size):
    if (disk_health.block_geometry_reason(device) or type(offset) is not int or type(size) is not int or
            offset < 0 or size <= 0 or offset % device.logical or size % device.logical or offset + size > device.size):
        raise runtime_errors.CheckError("Surface extent is outside the verified aligned device range")


def read_range_command(device, target, offset, size):
    validate_extent(device, offset, size)
    argv = read_command(target, size)
    block = transfer_block(4 * constants.MIB, device.logical)
    if block != 4 * constants.MIB:
        argv[3] = "bs=%s" % block
    if offset:
        argv[4] += ",skip_bytes"
        argv.append("skip=%s" % offset)
    return argv


@dataclass(frozen=True)
class ReadChoice:
    tool: str
    engine: str = ""
    depth: int = 1
    unavailable: str = ""
    reason: str = ""


def read_choice(device, config):
    """Resolve the full-read selection once, for plan and dispatch.

    Advertising an engine only establishes a candidate, not runtime success.
    With no observed tool snapshot, retain the internal preview/test route;
    production dispatch always has its own capability and authority gates.
    """
    selected = config.command_backends.get("read", "dd")
    requested = config.read_engine
    strict = config.read_engine_policy == "strict"
    advertised = set(config.tool_features.get("fio_engines", ()))
    observed = config.tool_snapshot
    if observed is None:
        if selected != "fio":
            if strict and requested != "auto":
                return ReadChoice("fio", unavailable="Requested strict fio engine has no verified tool snapshot: " + requested)
            return ReadChoice("dd")
        if device.media != "ssd" and requested == "auto":
            return ReadChoice("fio", "psync")
        if requested != "auto" and requested not in advertised:
            return ReadChoice("fio", unavailable="Requested fio engine has not been verified available: " + requested)
        engine = requested if requested != "auto" else "libaio" if "libaio" in advertised else "psync"
    else:
        fio_available = bool(observed.get("fio"))
        dd_available = bool(observed.get("dd"))
        if requested != "auto":
            if fio_available and requested in advertised:
                engine = requested
            elif strict:
                return ReadChoice("fio", unavailable="Strict fio engine unavailable: " + requested)
            elif fio_available and "psync" in advertised:
                return ReadChoice("fio", "psync", 1, reason="Preferred %s unavailable; approved synchronous fio alternative" % requested)
            elif dd_available:
                return ReadChoice("dd", reason="Preferred %s unavailable; approved exact direct dd alternative" % requested)
            else:
                return ReadChoice("fio", unavailable="Preferred fio engine and qualified alternatives unavailable: " + requested)
        elif selected == "fio" and fio_available:
            engine = "libaio" if device.media == "ssd" and "libaio" in advertised else "psync"
            if engine not in advertised:
                if dd_available:
                    return ReadChoice("dd", reason="No qualified automatic fio engine; approved direct dd alternative")
                return ReadChoice("fio", unavailable="No qualified automatic fio engine advertised")
        elif dd_available:
            return ReadChoice("dd")
        else:
            return ReadChoice(selected, unavailable="No qualified direct-read backend available")
    depth = (config.read_depth or (16 if device.protocol == "nvme" else 8)) if engine != "psync" else 1
    if engine == "psync" and config.read_depth not in (0, 1):
        return ReadChoice("fio", unavailable="psync is synchronous; choose an available async engine for queue depth above 1")
    return ReadChoice("fio", engine, depth)


def read_commands(device, config, target, size, offset=0):
    choice = read_choice(device, config)
    if choice.unavailable:
        raise runtime_errors.CheckError(choice.unavailable)
    validate_extent(device, offset, size)
    if choice.tool == "fio":
        return fio_commands(device, target, offset, size, "read", config, choice)
    return [(read_range_command(device, target, offset, size), size)]


def fio_coverage(data, length, mode):
    """One validator for native comparison jobs and the read-only alternative."""
    if not isinstance(data, dict) or type(length) is not int or length <= 0 or mode not in ("sample", "compare", "read"):
        raise runtime_errors.CheckError("Invalid fio evidence root, byte range or verification mode")
    jobs = data.get("jobs")
    if not isinstance(jobs, list) or len(jobs) != 1:
        raise runtime_errors.CheckError("Unrecognized fio JSON job result; cannot establish verification")
    job = jobs[0]
    if not isinstance(job, dict) or not isinstance(job.get("read"), dict) or not isinstance(job.get("write"), dict):
        raise runtime_errors.CheckError("Malformed fio job/read/write objects; byte verification not established")
    read_bytes = value_parsing.exact_int(job["read"].get("io_bytes"))
    write_bytes = value_parsing.exact_int(job["write"].get("io_bytes"))
    if value_parsing.exact_int(job.get("error")) != 0 or read_bytes != length or write_bytes != (length if mode == "sample" else 0):
        raise runtime_errors.CheckError("fio incomplete/error: expected read=%s write=%s, observed read=%s write=%s error=%s" %
                         (length, length if mode == "sample" else 0, read_bytes, write_bytes, job.get("error")))
    for direction in ("read", "write"):
        if any(field in job[direction] and value_parsing.exact_int(job[direction][field]) != 0 for field in ("short_ios", "drop_ios")):
            raise runtime_errors.CheckError("fio reports short, dropped or malformed I/O evidence")
    return read_bytes, write_bytes


def zero_command(target, size, device=None, config=None):
    if type(size) is not int or size <= 0 or size > 2 ** 63 - 1:
        raise runtime_errors.CheckError("Zero-write size must be a positive exact bounded byte count")
    if device is not None and (disk_health.block_geometry_reason(device) or size != device.size):
        raise runtime_errors.CheckError("Zero-write range must equal the approved exposed geometry")
    command = ["dd", "if=/dev/zero", "of=" + target, "bs=4M",
            "iflag=fullblock,count_bytes", "count=%s" % size,
            "conv=fdatasync,nocreat", "status=progress"]
    if device is not None:
        block = transfer_block(4 * constants.MIB, device.logical)
        if block != 4 * constants.MIB:
            command[3] = "bs=%s" % block
        command.append("oflag=direct")
    return command


def zero_range_command(device, target, offset, size):
    validate_extent(device, offset, size)
    if offset == 0 and size == device.size:
        return zero_command(target, size, device)
    argv = zero_command(target, size)
    block = transfer_block(4 * constants.MIB, device.logical)
    if block != 4 * constants.MIB:
        argv[3] = "bs=%s" % block
    # Preserve bytes outside this exact extent, even in disposable file tests.
    argv[6] += ",notrunc"
    argv.append("oflag=direct" + (",seek_bytes" if offset else ""))
    if offset:
        argv.append("seek=%s" % offset)
    return argv


def discard_command(target, device=None):
    if device is None:
        raise runtime_errors.CheckError("Discard requires the approved geometry; an implicit whole-device range is not permitted")
    if disk_health.block_geometry_reason(device) or device.size % 512:
        raise runtime_errors.CheckError("Discard requires an exact Linux-exposed byte range")
    geometry = device.block_geometry
    capacity = geometry.get("discard_max_bytes")
    if capacity == 0:
        raise runtime_errors.CheckError("Linux reports discard unsupported on this path")
    for name in ("discard_max_bytes", "discard_granularity", "discard_alignment"):
        value = geometry.get(name)
        if value is not None and (type(value) is not int or value < 0 or value > 2 ** 63 - 1):
            raise runtime_errors.CheckError("Malformed discard capability: " + name)
    granularity = geometry.get("discard_granularity")
    alignment = geometry.get("discard_alignment")
    if granularity and (granularity % device.logical or device.size % granularity):
        raise runtime_errors.CheckError("Whole-device discard does not fit the reported logical/granularity bounds; no outward rounding or partial deallocation is attempted")
    if alignment not in (None, 0):
        raise runtime_errors.CheckError("Whole-device zero-offset discard cannot preserve the reported nonzero alignment; use the read test without discard")
    # blkdiscard uses byte offsets/lengths; the kernel splits requests at its
    # published limits. No force, secure, zeroout, format or native bypass.
    return ["blkdiscard", "--verbose", "--offset", "0", "--length", str(device.size), target]


def stop_command(device):
    return ["sg_start", "--readonly", "--stop", device.sg]


def kernel_interval_command(since, backend="journalctl"):
    if backend == "dmesg":
        return ["dmesg", "--since", since, "--time-format", "iso", "--color=never"]
    return ["journalctl", "--dmesg", "--since", since, "--no-pager", "-o", "short-iso"]


def detach_path(device):
    return str(Path(device.sys_path) / "device/delete")
