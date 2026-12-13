#!/usr/bin/env python3
"""Native command integration on newly created disposable REGULAR FILES only.

This does not call Probe or Execution, enumerate hardware, create loop devices,
mount filesystems, or establish physical-drive reliability/qualification.
"""
import argparse
import hashlib
import importlib.util
import json
import os
import platform
import shlex
import shutil
import stat
import sys
import subprocess
import tempfile
import time
import traceback
from datetime import datetime, timezone
from pathlib import Path

BASE = Path(__file__).resolve().parent
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--tool-root", type=Path, help="Optional locally extracted Debian package tree; otherwise use installed native tools")
parser.add_argument("--output-dir", type=Path, default=BASE, help="Transcript/result destination; default: this test directory")
options = parser.parse_args()
ROOT = options.tool_root.resolve() if options.tool_root else None
OUTPUT = options.output_dir.resolve()
OUTPUT.mkdir(parents=True, exist_ok=True)
PROJECT = BASE.parent.parent
sys.path.insert(0, str(PROJECT))
sys.path.insert(0, str(PROJECT / "source"))
sys.path.insert(0, str(PROJECT / "tools"))
from source_metadata import runtime_binding
RUNTIME_BINDING = runtime_binding(PROJECT)




from disktest import command_builders
from disktest import constants
from disktest import models
from disktest import runtime_errors
SOURCE_DIGEST = hashlib.sha256((PROJECT / "disktest.py").read_bytes()).hexdigest()
HARNESS_DIGEST = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
STARTED_UTC = datetime.now(timezone.utc).isoformat(timespec="seconds")
TOOLS = {name: shutil.which(name) or name for name in ("mkfs.ext4", "mke2fs", "e2fsck", "fio", "dd", "wipefs", "blkdiscard")}
ENV = dict(os.environ)
if ROOT:
    TOOLS.update({name: str(ROOT / "usr/sbin" / name) for name in ("mkfs.ext4", "mke2fs", "e2fsck")})
    TOOLS["fio"] = str(ROOT / "usr/bin/fio")
    ENV["LD_LIBRARY_PATH"] = ":".join(str(ROOT / "usr/lib/x86_64-linux-gnu" / suffix) for suffix in ("", "ceph"))
    ENV["MKE2FS_CONFIG"] = str(ROOT / "etc/mke2fs.conf")
ENV["LC_ALL"] = "C"
ENV["TZ"] = "UTC"
EVENTS = []
CHECKS = []
UNAVAILABLE = []
ACTIVE_DIRECTORY = None


def executable_provenance():
    result = {}
    for name, executable in TOOLS.items():
        path = Path(shutil.which(executable) or executable)
        try:
            result[name] = {"path": str(path.resolve()), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
        except OSError as exc:
            result[name] = {"path": str(path), "unavailable": str(exc)}
    return result


def own_file(value):
    """A runtime builder regression must never redirect native tests to a disk."""
    path = Path(value)
    if ACTIVE_DIRECTORY is None or path.parent != ACTIVE_DIRECTORY or path.resolve().parent != ACTIVE_DIRECTORY:
        raise AssertionError("Native harness refuses a path outside its disposable directory: " + str(path))
    if path.is_symlink() or path.exists() and not stat.S_ISREG(path.lstat().st_mode):
        raise AssertionError("Native harness refuses a non-regular target: " + str(path))


def safe_contract(argv):
    command = argv[0]
    if len(argv) == 2 and argv[1] in ("--version", "-V") and command in TOOLS:
        return
    consumed = set()
    if command == "dd":
        for prefix, benign in (("if=", "/dev/zero"), ("of=", "/dev/null")):
            matches = [arg for arg in argv[1:] if arg.startswith(prefix)]
            if len(matches) != 1:
                raise AssertionError("Native dd test requires one explicit input and output")
            path = matches[0][len(prefix):]
            if path != benign:
                own_file(path)
            consumed.add(matches[0])
    elif command == "fio":
        matches = [arg for arg in argv[1:] if arg.startswith("--filename=")]
        if len(matches) != 1:
            raise AssertionError("Native fio test requires one explicit disposable filename")
        own_file(matches[0].split("=", 1)[1])
        consumed.add(matches[0])
        for arg in argv[1:]:
            if arg.split("=", 1)[0] in ("--directory", "--filename_format", "--output", "--aux-path",
                                        "--read_iolog", "--write_iolog", "--exec_prerun", "--exec_postrun"):
                raise AssertionError("Native fio test refuses additional file/process effects: " + arg)
    elif command in ("mkfs.ext4", "mke2fs", "e2fsck", "wipefs", "blkdiscard"):
        own_file(argv[-1])
        consumed.add(argv[-1])
    else:
        raise AssertionError("Unreviewed native test command: " + command)
    for arg in argv[1:]:
        if "/" in arg and arg not in consumed:
            raise AssertionError("Unexpected filesystem path in native test command: " + arg)


def run(argv, expect_success=True, purpose=None):
    original = list(argv)
    safe_contract(original)
    argv = [TOOLS.get(argv[0], argv[0])] + argv[1:]
    started = datetime.now(timezone.utc).isoformat(timespec="seconds")
    tick = time.monotonic()
    result = subprocess.run(argv, input="", stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            text=True, env=ENV, timeout=45)
    EVENTS.append({"command_builder_argv": original, "executed_argv": argv,
                   "started_utc": started, "elapsed_seconds": round(time.monotonic() - tick, 6),
                   "expected_success": expect_success,
                   "purpose": purpose or ("must-succeed" if expect_success else "intentional-negative"),
                   "returncode": result.returncode, "stdout": result.stdout,
                   "stderr": result.stderr})
    if expect_success and result.returncode:
        raise AssertionError("Native command failed: {}\n{}\n{}".format(shlex.join(argv), result.stdout, result.stderr))
    return result


def check(name, condition):
    if not condition:
        raise AssertionError(name)
    CHECKS.append(name)
    print("PASS " + name, flush=True)


def assert_regular(path):
    if not stat.S_ISREG(path.lstat().st_mode):
        raise AssertionError("Test destination is not a newly created regular file")


def native_fio(device, target, offset, length, mode):
    counts = [0, 0]
    for argv, expected in command_builders.fio_commands(device, str(target), offset, length, mode):
        result = run(argv)
        observed = command_builders.fio_coverage(json.loads(result.stdout), expected, mode)
        counts[0] += observed[0]
        counts[1] += observed[1]
    return counts


def main():
    global ACTIVE_DIRECTORY
    print("Native command integration: disposable regular files only")
    for argv in (["fio", "--version"], ["mke2fs", "-V"], ["e2fsck", "-V"], ["dd", "--version"],
                 ["wipefs", "--version"], ["blkdiscard", "--version"]):
        result = run(argv)
        if argv[0] == "fio" and not result.stdout.startswith("fio-"):
            raise AssertionError("The fio executable is not the expected Flexible I/O Tester")
        print((result.stdout or result.stderr).splitlines()[0], flush=True)
    with tempfile.TemporaryDirectory(prefix="disktest-native-", dir=str(OUTPUT)) as temporary:
        directory = Path(temporary)
        ACTIVE_DIRECTORY = directory.resolve()
        for label, unsafe in (
            ("unowned device path", ["dd", "if=/dev/zero", "of=/dev/NOT-A-TEST-DEVICE"]),
            ("unreviewed native command", ["unreviewed-command", str(directory / "test.img")]),
            ("additional fio subprocess effect", ["fio", "--filename=" + str(directory / "test.img"), "--exec_prerun=true"]),
        ):
            try:
                safe_contract(unsafe)
            except AssertionError:
                rejected = True
            else:
                rejected = False
            check("harness refuses " + label + " before subprocess execution", rejected)
        for sector in (512, 1024, 2048, 4096, 8192):
            target = directory / ("logical-{}.img".format(sector))
            offset = constants.MIB
            length = 2 * constants.MIB + sector
            total = offset + length + constants.MIB
            target.write_bytes(b"\xa5" * total)
            assert_regular(target)
            device = models.Device(path=str(target), logical=sector, physical=sector, size=total)
            # This regular-file fixture models an independently verified block
            # endpoint. It cannot obtain block-device ioctls and makes no
            # physical geometry claim. Check the real production refusal
            # before supplying the modelled evidence required by RC7.
            if sector > os.sysconf("SC_PAGE_SIZE"):
                try:
                    command_builders.validate_extent(device, 0, total)
                except runtime_errors.CheckError:
                    rejected = True
                else:
                    rejected = False
                check("{}-byte alignment: unverified large logical geometry is refused".format(sector), rejected)
            device.block_geometry = {"logical": sector, "size": total + sector, "ioctl_verified": True}
            try:
                command_builders.validate_extent(device, 0, total)
            except runtime_errors.CheckError:
                rejected = True
            else:
                rejected = False
            check("{}-byte alignment: contradictory geometry is refused".format(sector), rejected)
            device.block_geometry = {"logical": sector, "size": total, "ioctl_verified": True}
            counts = native_fio(device, target, offset, length, "sample")
            check("{}-byte alignment: sample writes and CRC32C-reads exact requested bytes".format(sector),
                  counts == [length, length])
            payload = target.read_bytes()
            check("{}-byte alignment: sample preserves bytes outside requested range".format(sector),
                  payload[:offset] == b"\xa5" * offset and payload[offset + length:] == b"\xa5" * constants.MIB)
            before = hashlib.sha256(payload).hexdigest()
            config = models.Config(command_backends={"read": "fio"})
            read_total = 0
            for argv, expected in command_builders.read_commands(device, config, str(target), total):
                result = run(argv)
                read_total += command_builders.fio_coverage(json.loads(result.stdout), expected, "read")[0]
            check("{}-byte alignment: fio read fallback accounts for whole file including tail".format(sector), read_total == total)
            check("{}-byte alignment: fio read fallback leaves content unchanged".format(sector),
                  hashlib.sha256(target.read_bytes()).hexdigest() == before)
            direct_read = run(command_builders.read_command(str(target), total))
            check("{}-byte alignment: GNU dd direct read reports exact requested bytes".format(sector),
                  str(total) + " bytes" in direct_read.stderr)
            zero = run(command_builders.zero_command(str(target), total))
            check("{}-byte alignment: GNU dd zero fill reports exact bytes and all bytes are zero".format(sector),
                  str(total) + " bytes" in zero.stderr and target.read_bytes() == b"\0" * total)
            counts = native_fio(device, target, 0, total, "compare")
            check("{}-byte alignment: fio compares all zero bytes without writing".format(sector), counts == [total, 0])
            with target.open("r+b") as handle:
                handle.seek(sector)
                handle.write(b"\x01")
            argv, expected = command_builders.fio_commands(device, str(target), 0, total, "compare")[0]
            failed = run(argv, expect_success=False)
            try:
                command_builders.fio_coverage(json.loads(failed.stdout), expected, "compare")
            except (ValueError, runtime_errors.CheckError):
                rejected = True
            else:
                rejected = False
            check("{}-byte alignment: one-byte corruption stops fio and cannot produce accepted coverage".format(sector),
                  failed.returncode != 0 and rejected and "bad pattern" in (failed.stdout + failed.stderr))
        absent = directory / "must-not-be-created.img"
        argv, _ = command_builders.fio_commands(models.Device(path=str(absent), logical=512, physical=512, size=constants.MIB), str(absent), 0, constants.MIB, "sample")[0]
        result = run(argv, expect_success=False)
        check("fio refuses to create a missing destination", result.returncode != 0 and not absent.exists())
        result = run(command_builders.zero_command(str(absent), constants.MIB), expect_success=False)
        check("GNU dd refuses to create a missing zero-write destination", result.returncode != 0 and not absent.exists())
        # Real asynchronous read engines on a disposable file. Engine setup
        # can be rejected by the host sandbox, independently of fio compilation.
        async_target = directory / "async-read.img"
        async_target.write_bytes(b"\x5a" * (16 * constants.MIB + 8192))
        async_before = hashlib.sha256(async_target.read_bytes()).hexdigest()
        async_device = models.Device(path=str(async_target), logical=8192, physical=8192,
                                   size=async_target.stat().st_size, media="ssd", transport="pcie", protocol="nvme")
        for engine in ("libaio", "io_uring"):
            cfg = models.Config(command_backends={"read": "fio"}, read_engine=engine, read_depth=16,
                              tool_features={"fio_engines": ["psync", "libaio", "io_uring"]})
            total_read = 0
            unavailable = False
            for argv, expected in command_builders.fio_commands(async_device, str(async_target), 0, async_device.size, "read", cfg):
                result = run(argv, expect_success=False, purpose="read-engine-availability")
                if result.returncode:
                    message = result.stdout + result.stderr
                    if engine == "io_uring" and ("Operation not permitted" in message or "Function not implemented" in message):
                        UNAVAILABLE.append({"engine": engine, "reason": "Host rejected engine setup; no coverage counted", "returncode": result.returncode})
                        print("UNAVAILABLE io_uring: host rejected setup; no coverage counted", flush=True)
                        unavailable = True
                        break
                    raise AssertionError("Unexpected native async read failure: " + message)
                total_read += command_builders.fio_coverage(json.loads(result.stdout), expected, "read")[0]
            if not unavailable:
                check(engine + " direct read completes exact 8K-aligned capacity including tail", total_read == async_device.size)
            check(engine + " read engine leaves every byte unchanged", hashlib.sha256(async_target.read_bytes()).hexdigest() == async_before)
        for backend in ("mkfs.ext4", "mke2fs"):
            image = directory / (backend + ".img")
            with image.open("wb") as handle:
                handle.truncate(32 * constants.MIB)
            assert_regular(image)
            config = models.Config(command_backends={"mkfs": backend})
            run(command_builders.mkfs_command(str(image), config))
            before_check = hashlib.sha256(image.read_bytes()).hexdigest()
            result = run(command_builders.fsck_command(str(image)))
            check(backend + " creates an ext4 image accepted by actual e2fsck -f -n", result.returncode == 0)
            check(backend + " e2fsck -f -n preserves every byte", hashlib.sha256(image.read_bytes()).hexdigest() == before_check)
            before_wipe = run(command_builders.wipe_command(str(image), inspect=True))
            signatures = json.loads(before_wipe.stdout).get("signatures", [])
            check(backend + " actual wipefs JSON detects ext4 signature", any(row.get("type") == "ext4" for row in signatures))
            old_size = image.stat().st_size
            run(command_builders.wipe_command(str(image)))
            after_wipe = run(command_builders.wipe_command(str(image), inspect=True))
            check(backend + " actual wipefs removes every reported signature", json.loads(after_wipe.stdout).get("signatures") == [])
            check(backend + " wipefs preserves the disposable image capacity", image.stat().st_size == old_size)
        # The production operation is block-only. This negative test proves the
        # exact argv does not bypass native block checks or alter a regular file.
        discard_before = hashlib.sha256(async_target.read_bytes()).hexdigest()
        discard_device = models.Device(path=str(async_target), logical=512, physical=512, size=async_device.size)
        discarded = run(command_builders.discard_command(str(async_target), discard_device), expect_success=False)
        check("native blkdiscard rejects the disposable regular file", discarded.returncode != 0)
        check("rejected blkdiscard leaves every byte unchanged", hashlib.sha256(async_target.read_bytes()).hexdigest() == discard_before)
    ACTIVE_DIRECTORY = None
    print("{} native integration checks passed; disposable test files removed".format(len(CHECKS)), flush=True)


if __name__ == "__main__":
    status = "failed"
    initial_tools = executable_provenance()
    failure = None
    try:
        main()
        status = "passed"
    except BaseException as exc:
        failure = {"type": type(exc).__name__, "message": str(exc), "traceback": traceback.format_exc()}
        raise
    finally:
        unchanged = (hashlib.sha256((PROJECT / "disktest.py").read_bytes()).hexdigest() == SOURCE_DIGEST
                     and RUNTIME_BINDING == runtime_binding(PROJECT))
        harness_unchanged = hashlib.sha256(Path(__file__).read_bytes()).hexdigest() == HARNESS_DIGEST
        final_tools = executable_provenance()
        tools_unchanged = initial_tools == final_tools
        if not unchanged or not harness_unchanged or not tools_unchanged:
            status = "invalid-source-changed"
        (OUTPUT / "native_regular_file_results.json").write_text(json.dumps({
            "schema": 2, **RUNTIME_BINDING,
            "scope": "Native command builders and byte-accounting only; disposable regular files, no physical device testing",
            "status": status, "checks": CHECKS, "commands": EVENTS, "unavailable": UNAVAILABLE,
            "failure": failure,
            "source_sha256": SOURCE_DIGEST, "harness_sha256": HARNESS_DIGEST,
            "source_unchanged": unchanged, "harness_unchanged": harness_unchanged,
            "python_version": platform.python_version(), "interpreter": sys.executable,
            "started_utc": STARTED_UTC, "finished_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "native_executables": initial_tools, "native_executables_unchanged": tools_unchanged,
            "native_environment": {key: ENV[key] for key in ("LC_ALL", "TZ", "LD_LIBRARY_PATH", "MKE2FS_CONFIG") if key in ENV}
        }, indent=2) + "\n")
        with (OUTPUT / "native_regular_file_terminal.txt").open("w") as handle:
            handle.write("NATIVE COMMAND INTEGRATION — DISPOSABLE REGULAR FILES ONLY\n")
            handle.write("No physical disk, loop device, mount, or storage qualification was performed.\n")
            handle.write("Disktest source SHA256: " + SOURCE_DIGEST + "\n\n")
            for event in EVENTS:
                handle.write("[{}] $ {}\n".format(event["started_utc"], shlex.join(event["executed_argv"])))
                if event["purpose"] == "intentional-negative":
                    handle.write("This is an intentional negative test; failure is expected.\n")
                elif event["purpose"] == "read-engine-availability":
                    handle.write("Read-engine availability check: success requires exact coverage; documented host setup rejection is recorded as unavailable.\n")
                if event["stdout"]:
                    handle.write("--- stdout ---\n" + event["stdout"] + "\n")
                if event["stderr"]:
                    handle.write("--- stderr ---\n" + event["stderr"] + "\n")
                handle.write("Exit {} after {:.6f}s\n\n".format(event["returncode"], event["elapsed_seconds"]))
            for name in CHECKS:
                handle.write("PASS " + name + "\n")
            for item in UNAVAILABLE:
                handle.write("UNAVAILABLE {}: {} (exit {})\n".format(item["engine"], item["reason"], item["returncode"]))
            handle.write("Overall: {}; {} checks completed\n".format(status.upper(), len(CHECKS)))
        if status == "invalid-source-changed" and failure is None:
            raise SystemExit("Source, harness or native executable changed during validation; this receipt cannot qualify a release")
