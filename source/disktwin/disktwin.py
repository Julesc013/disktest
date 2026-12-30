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
            re.escape(str(DEV)) + r"/(sg\d+|bsg/\d+:\d+:\d+:\d+|nvme\d+)", str(node)):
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
    peers = {}

    def check(target=None):
        if target in peers:
            try:
                if identify(target) != peers[target]:
                    raise InterruptedError("Identity changed")
            except (OSError, RuntimeError, ValueError) as exc:
                raise InterruptedError(f"Lost associated device {target}: {exc}") from exc
        if path:
            try:
                if identify(path) == original:
                    return
                reason = "device identity changed"
            except (OSError, ValueError, RuntimeError) as exc:
                reason = str(exc)
            raise InterruptedError(f"Lost {path}: {reason}")

    def run(label, *argv):
        check(argv[-1])
        tool = argv[0]
        record = dict(argv=list(map(str, argv)), started=timestamp(),
                      stdout=label + ".out", stderr=label + ".err")
        log["probes"].append(record)
        result = execute(folder, record, timeout)
        if record["status"] == "timeout":
            notice("Timed out:", label)
        try:
            check(argv[-1])
        except InterruptedError:
            record["identity_uncertain"] = True
            raise
        if tool not in tools and not label.startswith("versions/"):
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
            collect(node, base, folder, log, run, peers)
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
    if node:
        name = "_".join(filter(None, (log.get("model"), log.get("serial") or log.get("wwid"))))
        if name:
            safe = re.sub(r"[^a-zA-Z0-9.-]+", "_", name).strip("_")[:120]
            folder = folder.rename(folder.with_name(folder.name + "_" + safe))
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


BLOCK_ATTRS = """dev size diskseq capability alignment_offset discard_alignment
ext_range hidden inflight partition range removable ro start stat wwid uuid
nsid nuse nguid eui metadata_bytes pi_type queue_depth""".split()
DEVICE_ATTRS = """vendor model rev firmware_rev serial wwid type state timeout
device_blocked queue_depth queue_type scsi_level sas_address sas_device_handle
enclosure_identifier id iocounterbits ioerr_cnt iodone_cnt iorequest_cnt
eh_timeout inquiry vpd_pg0 vpd_pg80 vpd_pg83 vpd_pg89 vpd_pgb0 vpd_pgb1 vpd_pgb2
protection_type protection_mode transport address cntlid subsysnqn
numa_node kato sqsize reset_count dctype cntrltype
current_link_speed current_link_width max_link_speed max_link_width
manufacturer product idVendor idProduct bcdDevice speed""".split()
PROPERTIES = """DEVNAME DEVTYPE DEVPATH MAJOR MINOR DISKSEQ ID_BUS ID_TYPE
ID_MODEL ID_MODEL_ENC ID_VENDOR ID_VENDOR_ENC ID_REVISION ID_SERIAL ID_SERIAL_SHORT
ID_WWN ID_WWN_WITH_EXTENSION ID_SCSI_SERIAL ID_PATH ID_PATH_TAG ID_ATA ID_SCSI
ID_USB_DRIVER ID_USB_MODEL ID_USB_VENDOR ID_USB_SERIAL ID_NVME_SUBSYSTEM_NQN
ID_ATA_ROTATION_RATE_RPM ID_ATA_FEATURE_SET_SMART ID_ATA_FEATURE_SET_SMART_ENABLED
ID_ATA_SATA ID_ATA_SATA_SIGNAL_RATE_GEN1 ID_ATA_SATA_SIGNAL_RATE_GEN2
ID_ATA_SATA_SIGNAL_RATE_GEN3 ID_ATA_WRITE_CACHE ID_DRIVE_FLASH_SSD""".split()
GEOMETRY = "NAME,MAJ:MIN,TYPE,SIZE,RO,LOG-SEC,PHY-SEC"


def snapshot(src, fields, dest, log):
    # Only known metadata attributes. Never walk arbitrary sysfs symlinks.
    for name in set(fields):
        entry = src / name
        try:
            if entry.is_symlink() or not entry.is_file():
                continue
            data = entry.read_bytes()
        except OSError as exc:
            log["errors"].append(f"{entry}: {exc}")
            continue
        dest.mkdir(parents=True, exist_ok=True)
        (dest / name).write_bytes(data)


def linux(node, base, folder, log, run, peers):
    disk = base.parent if (base / "partition").exists() else base
    device = (disk / "device").resolve()
    generic = child = None
    # Follow only links belonging to this exact SCSI address or partition.
    for entry in [disk, *children(device / "scsi_generic"), *children(device / "block")]:
        path = DEV / entry.name.replace("!", "/")
        try:
            identity = identify(path)
            if identity[1] != entry.resolve() or path == node:
                continue
        except (OSError, RuntimeError, ValueError):
            continue
        peers[path] = identity
        if re.fullmatch(r"sg\d+", path.name):
            generic = path
        elif stat.S_ISBLK(path.stat().st_mode):
            child = path
    block = child if (base != disk or log["character"]) else node
    log["interfaces"] = {str(p): str(i[1]) for p, i in peers.items()}
    log["aliases"] = [str(p) for group in ("by-id", "by-path")
                      for p in children(DEV / "disk" / group)
                      if Path(os.path.realpath(p)) in (node, *peers)]
    root = folder / "linux/sysfs"
    if base != disk:
        snapshot(base, BLOCK_ATTRS, root / "partition", log)
    kdisk = peers[block][1] if block in peers else disk
    snapshot(kdisk, BLOCK_ATTRS + DEVICE_ATTRS, root / "disk", log)
    for name in ("queue", "integrity", "queue/iosched"):
        src = kdisk / name
        snapshot(src, [p.name for p in children(src)], root / name, log)
    log["links"] = {}
    for name in ("holders", "slaves"):
        log["links"][name] = [p.name for p in children(kdisk / name)]
    for name in ("driver", "subsystem", "device"):
        log["links"][name] = os.path.realpath(device / name) if (device / name).exists() else None
    snapshot(device, DEVICE_ATTRS, root / "device", log)
    for parent in device.parents:
        if (parent / "subsystem").is_symlink():
            sub = (parent / "subsystem").resolve().name
            if sub in ("pci", "usb", "nvme", "sas_device", "sas_phy", "fc_remote_ports"):
                snapshot(parent, DEVICE_ATTRS, root / "parents" / parent.name, log)
    for attr in ("model", "serial", "wwid"):
        log[attr] = read(kdisk / attr) or read(device / attr)
    if block:
        run("linux/lsblk", "lsblk", "-abdo", GEOMETRY, block)
        run("linux/topology", "lsblk", "--properties-by", "udev,none", "-abJdo",
            GEOMETRY + ",KNAME,PATH,HCTL,VENDOR,MODEL,REV,SERIAL,WWN,TRAN,ROTA,RM,"
            "MIN-IO,OPT-IO,ALIGNMENT,DISC-GRAN,DISC-MAX,ZONED,SUBSYSTEMS", block)
        run("linux/blockdev", "blockdev", "--report", block)
        run("linux/geometry", "blockdev", "-v", "--getsize64", "--getss", "--getpbsz",
            "--getsz", "--getro", "--getiomin", "--getioopt", "--getalignoff",
            "--getmaxsect", "--getbsz", "--getra", "--getdiscardzeroes", block)
    props = run("linux/udev", "udevadm", "info", "--query=property",
                "--property=" + ",".join(PROPERTIES), "--name", block or node)
    values = dict(line.split("=", 1) for line in read(props).splitlines() if "=" in line)
    log["serial"] = log["serial"] or values.get("ID_SERIAL_SHORT", "")
    log["model"] = log["model"] or values.get("ID_MODEL", "")
    if re.fullmatch(r"\d+:\d+:\d+:\d+", device.name):
        log["hctl"] = device.name
        run("linux/scsi", "lsscsi", "-gt", device.name)
        run("linux/protection", "lsscsi", "-g", "--protection", "--protmode", device.name)
    return block, generic, values


def collect(node, base, folder, log, run, peers):
    log["character"] = stat.S_ISCHR(node.stat().st_mode)
    block, generic, props = linux(node, base, folder, log, run, peers)
    target = block or node
    run("smart/extended", "smartctl", "-x", target)
    run("smart/basic", "smartctl", "-a", target)


def station(folder, log, run):
    run("linux/devices", "lsblk", "-abpo", GEOMETRY)
    run("linux/scsi", "lsscsi", "-gt")
    run("linux/controllers", "lspci", "-nnk")
    run("linux/drivers", "lsmod")
    for tool in ("smartctl", "sg_inq", "sg_logs", "sg_modes", "nvme", "hdparm", "sdparm", "zstd"):
        flag = {"nvme": "version", "hdparm": "-V"}.get(tool, "--version")
        run("versions/" + tool, tool, flag)
    log["os"] = read(Path("/etc/os-release"))
    log["terminal"] = os.environ.get("TERM")
    log["mounts"] = []
    for line in read(Path("/proc/self/mountinfo")).splitlines():
        pre, sep, post = line.partition(" - ")
        fields = pre.split()
        if sep and len(fields) >= 6 and post.split():
            # Omit sources, credentials, options and customer path names.
            log["mounts"].append(dict(id=fields[0], parent=fields[1], device=fields[2],
                                      type=post.split()[0], root=fields[4] == "/",
                                      readonly="ro" in fields[5].split(",")))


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
