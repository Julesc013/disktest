#!/usr/bin/env python3
"""DiskTwin 0.1.0 — capture Linux drive metadata for offline fixtures.

    sudo python3 disktwin.py /dev/sdb
    sudo python3 disktwin.py                  # numbered lsblk list or manual path
    sudo python3 disktwin.py /dev/sg3 -o /var/tmp
    python3 disktwin.py --station             # separate host topology snapshot

Use an independent output filesystem. Archives contain hardware identifiers.
No user sectors are requested. Information queries can wake a drive or affect
controller counters. No self-tests, repairs, settings changes or health grading.
"""

import argparse
import json
import os
import re
import shutil
import signal
import stat
import subprocess
import sys
import tarfile
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

VERSION = "0.1.0"
SYS = Path("/sys")
DEV = Path("/dev")


def notice(*args):
    print(*args, file=sys.stderr, flush=True)


def read(path):
    try:
        return path.read_text(errors="replace").strip()
    except OSError:
        return ""


def children(path):
    try:
        return sorted(path.iterdir())
    except OSError:
        return []


def identify(path):
    """Use the device number, so persistent links and mapper names also work."""
    node = path.resolve(strict=True)
    st = node.stat()
    if stat.S_ISBLK(st.st_mode):
        kind = "block"
    elif stat.S_ISCHR(st.st_mode) and re.fullmatch(
            r"/dev/(sg\d+|bsg/\d+:\d+:\d+:\d+|nvme\d+)", str(node)):
        kind = "char"
    else:
        raise ValueError(f"{path} is not a block device, SCSI generic or NVMe controller")
    number = f"{os.major(st.st_rdev)}:{os.minor(st.st_rdev)}"
    link = SYS / "dev" / kind / number
    base = link.resolve()
    disk = base.parent if (base / "partition").exists() else base
    return node, base, (number, st.st_ino, read(disk / "diskseq"))


def list_devices():
    # No filesystem columns. Use raw mode to escape spaces inside device names.
    for columns, options in [
        ("PATH,TYPE,SIZE,TRAN,MODEL,SERIAL", ["--properties-by", "udev,none"]),
        ("NAME,TYPE,SIZE", []),
    ]:
        try:
            result = subprocess.run(["lsblk", "-anrpo", columns, *options],
                                    capture_output=True, timeout=10)
        except (OSError, subprocess.TimeoutExpired):
            break
        rows = []
        for line in result.stdout.splitlines():
            fields = line.split(maxsplit=1)
            if not fields:
                continue
            name = re.sub(rb"\\x([0-9a-fA-F]{2})",
                          lambda m: bytes([int(m[1], 16)]), fields[0])
            path = Path(os.fsdecode(name))
            if not path.is_absolute():
                path = DEV / path
            rows.append((path, fields[1].decode(errors="replace") if len(fields) > 1 else ""))
        if rows:
            return rows
    notice("lsblk unavailable or empty. Showing sysfs names if available.")
    return [(DEV / entry.name.replace("!", "/"), "") for entry in children(SYS / "class/block")]


def select_device():
    rows = list_devices()
    shown = []
    for i, (path, detail) in enumerate(rows, 1):
        try:
            shown.append(identify(path))
        except (OSError, ValueError, RuntimeError):
            shown.append(None)
        notice(f"{i:3}. {path}  {detail}")
    while True:
        try:
            answer = input("Device number or path (q to quit): ").strip()
        except EOFError:
            return None
        if answer.lower() in ("q", "quit"):
            return None
        try:
            if answer.isdecimal():
                i = int(answer) - 1
                if not 0 <= i < len(rows):
                    raise ValueError("No such number. Enter a listed number or a device path.")
                path = rows[i][0]
                if identify(path) != shown[i]:
                    raise ValueError("Device changed since listing. Enter its current path.")
            elif answer:
                path = Path(answer) if "/" in answer else DEV / answer
                identify(path)
            else:
                continue
            return path
        except (OSError, ValueError, RuntimeError) as exc:
            notice(exc)


def timestamp():
    return datetime.now(timezone.utc).isoformat()


def execute(folder, record, timeout):
    """Keep both byte streams, including partial output on error or interruption."""
    out = folder / record["stdout"]
    err = folder / record["stderr"]
    out.parent.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    proc = None
    try:
        with out.open("wb") as stdout, err.open("wb") as stderr:
            proc = subprocess.Popen(record["argv"], stdin=subprocess.DEVNULL,
                                    stdout=stdout, stderr=stderr, start_new_session=True,
                                    env=dict(os.environ, LC_ALL="C"))
            code = proc.wait(timeout=timeout or None)
            record["status"] = "ok" if code == 0 else "nonzero"
    except (subprocess.TimeoutExpired, KeyboardInterrupt) as exc:
        record["status"] = "timeout" if isinstance(exc, subprocess.TimeoutExpired) else "interrupted"
        if proc is not None:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
                proc.wait(timeout=1)
            except (OSError, subprocess.TimeoutExpired):
                record["unsettled"] = proc.poll() is None
        if isinstance(exc, KeyboardInterrupt):
            raise
    except OSError as exc:
        record.update(status="missing" if isinstance(exc, FileNotFoundError) else "error",
                      error=str(exc))
    finally:
        record.update(returncode=proc.returncode if proc else None,
                      seconds=round(time.monotonic() - started, 6))
    return out


def write_tar(folder, stream):
    with tarfile.open(mode="w|", fileobj=stream, bufsize=1024 * 1024) as tar:
        tar.add(folder, arcname=folder.name)


def archive(folder):
    """Keep the working directory until compression and all writes succeed."""
    target = folder.with_name(folder.name + ".tar.zst")
    with target.open("xb") as dest:
        try:
            if shutil.which("zstd"):
                with subprocess.Popen(["zstd", "-q", "-c"], stdin=subprocess.PIPE,
                                      stdout=dest) as compressor:
                    with compressor.stdin:
                        write_tar(folder, compressor.stdin)
                    if compressor.wait():
                        raise OSError("zstd failed")
            else:
                # Minimal Linux installs often have libzstd without its CLI.
                import ctypes as c
                lib = c.CDLL("libzstd.so.1")
                lib.ZSTD_compressBound.restype = lib.ZSTD_compress.restype = c.c_size_t

                class Frames:
                    def write(self, data):
                        buf = c.create_string_buffer(lib.ZSTD_compressBound(len(data)))
                        size = lib.ZSTD_compress(buf, len(buf), data, len(data), 3)
                        if size > len(buf):
                            raise OSError("libzstd compression failed")
                        dest.write(buf.raw[:size])

                write_tar(folder, Frames())
            dest.flush()
            os.fsync(dest.fileno())
            if shutil.which("zstd"):
                subprocess.run(["zstd", "-qt", str(target)], check=True)
            if os.geteuid() == 0 and "SUDO_UID" in os.environ:
                os.fchown(dest.fileno(), int(os.environ["SUDO_UID"]), -1)
        except BaseException:
            target.unlink()
            raise
    shutil.rmtree(folder)
    return target


def capture(path, output, timeout):
    original = identify(path) if path else None
    node, base, key = original or (None, None, None)
    prefix = datetime.now().strftime("%Y%m%d-%H%M%S_") + (node.name if node else "station")
    output.mkdir(parents=True, exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix=prefix + "_", dir=str(output.resolve())))
    notice("Recording in", folder)
    log = dict(disktwin=VERSION, started=timestamp(), kernel=os.uname().release,
               python=sys.version, requested=str(path) if path else None,
               device=str(node) if node else None, sysfs=str(base) if base else None,
               identity=key, timeout=timeout, probes=[], errors=[])
    tools = set()

    def check():
        if path:
            try:
                if identify(path) == original:
                    return
                reason = "device identity changed"
            except (OSError, ValueError, RuntimeError) as exc:
                reason = str(exc)
            raise InterruptedError(f"Lost {path}: {reason}")

    def run(label, *argv):
        check()
        tool = argv[0]
        record = dict(argv=list(map(str, argv)), started=timestamp(),
                      stdout=label + ".out", stderr=label + ".err")
        log["probes"].append(record)
        result = execute(folder, record, timeout)
        if record["status"] == "timeout":
            notice("Timed out:", label)
        try:
            check()
        except InterruptedError:
            record["identity_uncertain"] = True
            raise
        if tool not in tools:
            tools.add(tool)
            if record["status"] == "missing":
                notice("Unavailable:", tool)
            else:
                flag = {"nvme": "version", "hdparm": "-V"}.get(tool, "--version")
                run("versions/" + tool, tool, flag)
        return result

    code = 0
    try:
        if node:
            collect(node, base, folder, log, run)
        else:
            station(folder, log, run)
        check()
    except KeyboardInterrupt:
        log["errors"].append("Interrupted by user")
        code = 130
    except Exception as exc:
        log["errors"].append(f"{type(exc).__name__}: {exc}")
        code = 1
    log.update(finished=timestamp(), interrupted=bool(code))
    for error in log["errors"]:
        notice(error)
    (folder / "manifest.json").write_text(json.dumps(log, indent=2) + "\n")
    n = sum(p["status"] == "ok" for p in log["probes"])
    notice(f"{n}/{len(log['probes'])} commands returned zero. Packing all results.")
    try:
        print(archive(folder))
    except (OSError, subprocess.SubprocessError, tarfile.TarError, ImportError) as exc:
        notice("Archive failed:", exc, "\nRaw capture retained in", folder)
        return 1
    return code


def collect(node, base, folder, log, run):
    run("linux/lsblk", "lsblk", "-abdno", "NAME,MAJ:MIN,TYPE,SIZE,RO,LOG-SEC,PHY-SEC", node)
    run("smart/extended", "smartctl", "-x", node)
    run("smart/basic", "smartctl", "-a", node)


def station(folder, log, run):
    run("linux/devices", "lsblk", "-abpo", "NAME,MAJ:MIN,TYPE,SIZE,RO,LOG-SEC,PHY-SEC")
    run("linux/scsi", "lsscsi", "-gt")


def main():
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    cli.add_argument("device", nargs="?", type=Path, help="device path (omit to choose)")
    cli.add_argument("--station", action="store_true", help="capture host topology only")
    cli.add_argument("-o", "--output", type=Path, default=Path.cwd(), help="output directory")
    cli.add_argument("--timeout", type=int, default=60, help="seconds per command (default 60, 0 disables)")
    cli.add_argument("--version", action="version", version="DiskTwin " + VERSION)
    args = cli.parse_args()
    if args.timeout < 0 or (args.station and args.device):
        cli.error("use a nonnegative timeout and either a device or --station")
    os.umask(0o077)
    try:
        path = args.device
        if not args.station and path is None:
            path = select_device()
            if path is None:
                return 0
        return capture(path, args.output, args.timeout)
    except KeyboardInterrupt:
        return 130
    except (OSError, ValueError, RuntimeError) as exc:
        notice("DiskTwin:", exc)
        return 1


if __name__ == "__main__":
    sys.exit(main())
