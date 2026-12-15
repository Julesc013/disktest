"""Independent release contract for the Linux 3.12 regular-file lane.

Use the reviewed workloads, never the number of successes claimed by the
producer. This checks internal consistency, not authenticity of the runner.
"""
import json
from pathlib import Path
import re

MIB = 1024 * 1024
SECTORS = (512, 1024, 2048, 4096, 8192)
FILESYSTEMS = ("mkfs.ext4", "mke2fs")
VERSIONS = ("fio", "mke2fs", "e2fsck", "dd", "wipefs", "blkdiscard")


def check_names(uring):
    for label in ("unowned device path", "unreviewed native command", "additional fio subprocess effect"):
        yield "harness refuses " + label + " before subprocess execution"
    for sector in SECTORS:
        prefix = "%d-byte alignment: " % sector
        if sector > 4096:  # Reviewed hosted x86-64 lane.
            yield prefix + "unverified large logical geometry is refused"
        for label in ("contradictory geometry is refused",
                      "sample writes and CRC32C-reads exact requested bytes",
                      "sample preserves bytes outside requested range",
                      "fio read fallback accounts for whole file including tail",
                      "fio read fallback leaves content unchanged",
                      "GNU dd direct read reports exact requested bytes",
                      "GNU dd zero fill reports exact bytes and all bytes are zero",
                      "fio compares all zero bytes without writing",
                      "one-byte corruption stops fio and cannot produce accepted coverage"):
            yield prefix + label
    yield "fio refuses to create a missing destination"
    yield "GNU dd refuses to create a missing zero-write destination"
    for engine in ("libaio", "io_uring"):
        if engine == "libaio" or uring:
            yield engine + " direct read completes exact 8K-aligned capacity including tail"
        yield engine + " read engine leaves every byte unchanged"
    for backend in FILESYSTEMS:
        for label in ("creates an ext4 image accepted by actual e2fsck -f -n",
                      "e2fsck -f -n preserves every byte", "actual wipefs JSON detects ext4 signature",
                      "actual wipefs removes every reported signature", "wipefs preserves the disposable image capacity"):
            yield backend + " " + label
    yield "native blkdiscard rejects the disposable regular file"
    yield "rejected blkdiscard leaves every byte unchanged"


def verify(report, require):
    """Consume each launch once in order, with independent status and byte expectations."""
    tools = report.get("native_executables")
    require(report.get("schema") == 2 and isinstance(tools, dict) and set(tools) == set(VERSIONS) | set(FILESYSTEMS),
            "Wrong native receipt schema or tool inventory")
    for item in tools.values():
        require(isinstance(item, dict) and isinstance(item.get("path"), str) and Path(item["path"]).is_absolute()
                and re.fullmatch("[0-9a-f]{64}", str(item.get("sha256", ""))), "Missing native executable provenance")
    commands = report.get("commands")
    require(isinstance(commands, list) and len(commands) in (67, 68), "Incomplete or extra native commands")
    launches = iter(enumerate(commands, 1))

    def launch(name, arguments, purpose="must-succeed"):
        index, row = next(launches, (0, None))
        error = "Native command %d has missing or contradictory evidence for %s" % (index, name)
        require(isinstance(row, dict) and row.get("purpose") == purpose and
                row.get("expected_success") is (purpose == "must-succeed") and
                type(row.get("returncode")) is int and
                isinstance(row.get("stdout"), str) and isinstance(row.get("stderr"), str), error)
        built, ran = row.get("command_builder_argv"), row.get("executed_argv")
        require(built == [name] + arguments and isinstance(ran, list) and ran and ran[1:] == arguments and
                isinstance(ran[0], str) and Path(ran[0]).is_absolute() and Path(ran[0]).name == name, error)
        if purpose != "read-engine-availability":
            require(row["returncode"] == 0 if purpose == "must-succeed" else row["returncode"] > 0, error)
        return row

    for name in VERSIONS:
        row = launch(name, ["-V" if name in ("mke2fs", "e2fsck") else "--version"])
        require((row["stdout"] or row["stderr"]).strip().startswith(name + ("-" if name == "fio" else " ")),
                "Missing native version for " + name)
    # The absolute runner path varies. Every image must share this one disposable directory.
    first = commands[6].get("command_builder_argv") if isinstance(commands[6], dict) else None
    require(isinstance(first, list) and len(first) > 2 and isinstance(first[2], str) and first[2].startswith("--filename=/"),
            "Missing native scratch directory")
    directory = Path(first[2].split("=", 1)[1]).parent
    require(directory.name.startswith("disktest-native-") and ".." not in directory.parts, "Unexpected native target root")
    unavailable = []

    def fio(path, mode, offset, size, engine="psync", negative=None):
        async_read = engine != "psync"
        sample = mode == "sample"
        options = ["--name=disktest", "--filename=" + path, "--ioengine=" + engine,
                   "--iodepth=" + ("16" if async_read else "1"), "--numjobs=1", "--thread=1", "--direct=1",
                   "--offset=%d" % offset, "--size=%d" % size, "--bs=%d" % min(size, MIB),
                   "--rw=" + ("write" if sample else "read"), "--allow_file_create=0", "--verify_state_save=0",
                   "--verify_dump=0", "--verify_fatal=1", "--exitall_on_error=1", "--eta=never", "--output-format=json"]
        options += {"sample": ["--verify=crc32c", "--do_verify=1", "--refill_buffers=1", "--end_fsync=1"],
                    "read": ["--readonly", "--verify=0"],
                    "compare": ["--readonly", "--verify=pattern", "--verify_pattern=0x00"]}[mode]
        row = launch("fio", options, "read-engine-availability" if async_read else
                     "intentional-negative" if negative else "must-succeed")
        output = row["stdout"] + row["stderr"]
        if negative:
            require(negative in output, "Missing fio refusal or corruption evidence")
        elif row["returncode"]:
            require(engine == "io_uring" and row["returncode"] > 0 and
                    any(reason in output for reason in ("Operation not permitted", "Function not implemented")),
                    "Missing required native engine coverage")
            unavailable.append(dict(engine=engine, reason="Host rejected engine setup; no coverage counted",
                                    returncode=row["returncode"]))
        else:
            try:
                jobs = json.loads(row["stdout"])["jobs"]
                counts = [jobs[0][key]["io_bytes"] for key in ("read", "write")]
                error = jobs[0]["error"]
            except (ValueError, KeyError, IndexError, TypeError, RecursionError):
                require(False, "Missing fio job counters")
            require(len(jobs) == 1 and type(error) is int and error == 0 and all(type(n) is int for n in counts)
                    and counts == [size, size if sample else 0], "Native fio result contradicts expected extent")

    def dd(path, size, write=False, missing=False):
        args = (["if=/dev/zero", "of=" + path, "bs=4M", "iflag=fullblock,count_bytes", "count=%d" % size,
                 "conv=fdatasync,nocreat"] if write else ["if=" + path, "of=/dev/null", "bs=4M",
                 "iflag=direct,fullblock,count_bytes", "count=%d" % size])
        row = launch("dd", args + ["status=progress"], "intentional-negative" if missing else "must-succeed")
        require("No such file" in row["stderr"] if missing else re.search(r"(?m)^%d bytes " % size, row["stderr"]),
                "Missing dd refusal or exact byte count")

    for sector in SECTORS:
        path = str(directory / ("logical-%d.img" % sector))
        fio(path, "sample", MIB, 2*MIB)
        fio(path, "sample", 3*MIB, sector)
        fio(path, "read", 0, 4*MIB)
        fio(path, "read", 4*MIB, sector)
        dd(path, 4*MIB + sector)
        dd(path, 4*MIB + sector, write=True)
        fio(path, "compare", 0, 4*MIB)
        fio(path, "compare", 4*MIB, sector)
        fio(path, "compare", 0, 4*MIB, negative="bad pattern")
    missing = str(directory / "must-not-be-created.img")
    fio(missing, "sample", 0, MIB, negative="allow_file_create=0")
    dd(missing, MIB, write=True, missing=True)
    target = str(directory / "async-read.img")
    for engine in ("libaio", "io_uring"):
        fio(target, "read", 0, 16*MIB, engine)
        if not unavailable:
            fio(target, "read", 16*MIB, 8192, engine)
    require(report.get("unavailable") == unavailable, "Native engine unavailability contradicts the recorded launches")
    require(report.get("checks") == list(check_names(not unavailable)), "Native checks are missing, repeated or out of order")
    for backend in FILESYSTEMS:
        path = str(directory / (backend + ".img"))
        flags = ["-t", "ext4"] if backend == "mke2fs" else []
        launch(backend, flags + ["-E", "nodiscard,lazy_itable_init=1,lazy_journal_init=1", path])
        launch("e2fsck", ["-f", "-n", path])
        before = launch("wipefs", ["--json", path])
        launch("wipefs", ["--all", path])
        after = launch("wipefs", ["--json", path])
        try:
            present = json.loads(before["stdout"])["signatures"]
            absent = json.loads(after["stdout"])["signatures"]
        except (ValueError, KeyError, TypeError, RecursionError):
            require(False, "Missing native signature evidence")
        require(isinstance(present, list) and any(isinstance(s, dict) and s.get("type") == "ext4" for s in present)
                and absent == [], "Native signature evidence contradicts creation or cleanup")
    row = launch("blkdiscard", ["--verbose", "--offset", "0", "--length", str(16*MIB+8192), target], "intentional-negative")
    require("not a block device" in row["stderr"].lower(), "Missing block-only refusal")
    require(next(launches, None) is None, "Unaccounted native command")
