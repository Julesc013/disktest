#!/usr/bin/env python3
"""DiskTwin 0.1.0+audit.2 — standalone test build for Linux drive fixtures.

    sudo python3 disktwin_checked.py /dev/sdb
    sudo python3 disktwin_checked.py           # numbered list or manual path
    sudo python3 disktwin_checked.py /dev/sg3 -o /var/tmp
    python3 disktwin_checked.py --station      # separate host topology snapshot

Writes one private .tar.zst to the current directory or -o. Use a separate
output filesystem. The archive includes serial numbers, command arguments,
raw responses and errors. See manifest.json for failures and missing tools.
A successful capture is not a drive health verdict.

Optional Linux tools: smartmontools, sg3-utils, nvme-cli, hdparm, sdparm,
lsscsi, udev and util-linux. Compression uses zstd or libzstd.so.1. If it
fails, keep the printed raw directory. Ctrl+C packages work collected so far.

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

VERSION = "0.1.0+audit.2"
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
            rows.append((path, fields[1].replace(b"\\x20", b" ").decode(errors="replace") if len(fields) > 1 else ""))
        if rows:
            return rows
    notice("lsblk unavailable or empty. Showing sysfs names if available.")
    return [(DEV / entry.name.replace("!", "/"), "") for entry in children(SYS / "class/block")]


def select_device():
    rows = list_devices()
    shown = []
    notice("DiskTwin", VERSION, "· Linux block devices")
    for i, (path, detail) in enumerate(rows, 1):
        try:
            shown.append(identify(path))
        except (OSError, ValueError, RuntimeError):
            shown.append(None)
        notice(f"{i:3}. {path}  {detail}")
    while True:
        try:
            print("Device number or path (q to quit): ", end="", file=sys.stderr, flush=True)
            answer = input().strip()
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
            env = dict(os.environ, LC_ALL="C")
            env.pop("SG3_UTILS_OLD_OPTS", None)
            proc = subprocess.Popen(record["argv"], stdin=subprocess.DEVNULL,
                                    stdout=stdout, stderr=stderr, start_new_session=True,
                                    env=env)
            code = proc.wait(timeout=timeout or None)
            record["status"] = "ok" if code == 0 else "nonzero"
            if not code and record["argv"][0].startswith("sg_"):
                # Several releases print help for an unknown flag and return 0.
                if re.search(r"(?im)unrecognized option|^usage: sg_", read(err)):
                    record.update(status="usage", error="Utility printed help instead of data")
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
            binary = shutil.which("zstd")
            if binary:
                with subprocess.Popen([binary, "-q", "-c"], stdin=subprocess.PIPE,
                                      stdout=dest) as compressor:
                    with compressor.stdin:
                        write_tar(folder, compressor.stdin)
                    if compressor.wait():
                        raise OSError("zstd failed")
            else:
                # Minimal Linux installs often have libzstd without its CLI.
                import ctypes as c
                lib = c.CDLL("libzstd.so.1")
                lib.ZSTD_compressBound.argtypes = [c.c_size_t]
                lib.ZSTD_compress.argtypes = [c.c_void_p, c.c_size_t, c.c_void_p, c.c_size_t, c.c_int]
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
            if not os.fstat(dest.fileno()).st_size:
                raise OSError("compressor returned empty output")
            if binary:
                subprocess.run([binary, "-qt", str(target)], check=True)
            if os.geteuid() == 0 and "SUDO_UID" in os.environ:
                try:
                    os.fchown(dest.fileno(), int(os.environ["SUDO_UID"]), -1)
                except (OSError, ValueError, OverflowError) as exc:
                    notice("Archive saved with original ownership:", exc)
        except BaseException:
            target.unlink()
            raise
    try:
        shutil.rmtree(folder)
    except OSError as exc:
        notice("Archive saved. Could not remove all staging files:", exc)
    return target


def capture(path, output, timeout):
    original = identify(path) if path else None
    node, base, key = original or (None, None, None)
    device_name = re.sub(r"[^a-zA-Z0-9.-]+", "_", node.name)[:48] if node else "station"
    prefix = datetime.now().strftime("%Y%m%d-%H%M%S_") + device_name
    output.mkdir(parents=True, exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix=prefix + "_", dir=str(output.resolve())))
    notice("Recording in", folder)
    log = dict(disktwin=VERSION, started=timestamp(), kernel=os.uname().release,
               python=sys.version, requested=str(path) if path else None,
               device=str(node) if node else None, sysfs=str(base) if base else None,
               identity=key, timeout=timeout, probes=[], errors=[])
    tools = set()
    peers = {}

    def available(target):
        if target not in peers:
            return True
        try:
            return identify(target) == peers[target]
        except (OSError, RuntimeError, ValueError):
            return False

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
        peer = next((arg for arg in argv if arg in peers), None)
        tool = argv[0]
        record = dict(argv=list(map(str, argv)), started=timestamp(),
                      stdout=label + ".out", stderr=label + ".err")
        log["probes"].append(record)
        if not available(peer):
            record.update(status="skipped", error=f"Associated device changed or missing: {peer}")
            return folder / record["stdout"]
        result = execute(folder, record, timeout)
        if not available(peer):
            record["identity_uncertain"] = True
        if record["status"] == "timeout":
            notice("Timed out:", label)
        try:
            check()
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
    for probe in log["probes"]:
        for stream in ("stdout", "stderr"):
            try:
                probe[stream + "_bytes"] = (folder / probe[stream]).stat().st_size
            except OSError:
                probe[stream + "_bytes"] = None
    if node:
        name = "_".join(filter(None, (log.get("model"), log.get("serial") or log.get("wwid"))))
        if name:
            safe = re.sub(r"[^a-zA-Z0-9.-]+", "_", name).strip("_")[:120]
            try:
                folder = folder.rename(folder.with_name(folder.name + "_" + safe))
            except OSError as exc:
                log["errors"].append(f"Kept original capture name: {exc}")
    for error in log["errors"]:
        notice(error)
    if node:
        warnings = log["warnings"] = []
        try:
            info = json.loads(read(folder / "smart/json.out"))
        except (ValueError, RecursionError):
            info = {}
        if not isinstance(info, dict) or not any(info.get(k) for k in (
                "model_name", "scsi_product", "serial_number", "user_capacity", "smart_status")):
            warnings.append("No usable SMART identity in JSON. Check the text reports and raw responses.")
        if not (log.get("serial") or log.get("wwid")):
            warnings.append("No serial or WWID in the manifest. Confirm the identity before disconnecting.")
        if any(p["status"] in ("timeout", "usage") or p.get("identity_uncertain") for p in log["probes"]):
            warnings.append("A query timed out, showed help or lost its device. Inspect manifest.json.")
        for warning in warnings:
            notice("CHECK:", warning)
    (folder / "manifest.json").write_text(json.dumps(log, indent=2) + "\n")
    n = sum(p["status"] == "ok" for p in log["probes"])
    notice(f"{n}/{len(log['probes'])} commands returned zero. Packing all results.")
    if node and not any(p.get("stdout_bytes") for p in log["probes"]
                        if p["stdout"].startswith(("smart/", "scsi/", "ata/", "nvme/"))):
        notice("No protocol output. Check permissions and installed tools before returning the drive.")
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
ID_ATA_SATA_SIGNAL_RATE_GEN3 ID_ATA_WRITE_CACHE ID_ATA_WRITE_CACHE_ENABLED
ID_ATA_READ_LOOKAHEAD ID_ATA_READ_LOOKAHEAD_ENABLED ID_DRIVE_FLASH_SSD""".split()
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
        elif entry == disk or entry.parent.name == "block":
            child = path
    block = child if (base != disk or log["character"]) else node
    if block and re.fullmatch(r"nvme\d+", device.name):
        # Use the namespace's actual controller, never guess from the number.
        ctrl = DEV / device.name
        try:
            identity = identify(ctrl)
            if identity[1] == device:
                peers[ctrl] = identity
        except (OSError, ValueError, RuntimeError):
            pass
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
        columns = (GEOMETRY + ",KNAME,PATH,HCTL,VENDOR,MODEL,REV,TRAN,ROTA,RM,"
                   "MIN-IO,OPT-IO,ALIGNMENT,DISC-GRAN,DISC-MAX,ZONED,SUBSYSTEMS")
        options = []
        if "--properties-by" in read(run("linux/lsblk-help", "lsblk", "--help")):
            options = ["--properties-by", "udev,none"]
            columns += ",SERIAL,WWN"
        run("linux/topology", "lsblk", *options, "-abJdo", columns, block)
        run("linux/blockdev", "blockdev", "--report", block)
        run("linux/geometry", "blockdev", "-v", "--getsize64", "--getss", "--getpbsz",
            "--getsz", "--getro", "--getiomin", "--getioopt", "--getalignoff",
            "--getmaxsect", "--getbsz", "--getra", "--getdiscardzeroes", block)
    props = run("linux/udev", "udevadm", "info", "--query=property",
                "--property=" + ",".join(PROPERTIES), "--name", block or node)
    values = dict(line.split("=", 1) for line in read(props).splitlines() if "=" in line)
    log["serial"] = log["serial"] or values.get("ID_SCSI_SERIAL") or values.get("ID_SERIAL_SHORT", "")
    log["model"] = log["model"] or values.get("ID_MODEL", "")
    if re.fullmatch(r"\d+:\d+:\d+:\d+", device.name):
        log["hctl"] = device.name
        run("linux/scsi", "lsscsi", "-gt", device.name)
        run("linux/protection", "lsscsi", "-g", "--protection", "--protmode", device.name)
    return block, generic, values


def ata(target, sg, options, report, run):
    notice("Recording ATA identification, transactions and available logs")
    run("ata/transactions", "smartctl", *options, "-r", "ataioctl,2", "-x", "-a", target)
    run("ata/identify", "smartctl", *options, "--identify=wb", target)
    run("ata/words", "hdparm", "--Istdout", target)
    run("ata/details", "hdparm", "-I", target)
    run("ata/identify-raw", "sg_sat_identify", "--readonly", "--raw", sg)
    directory = run("ata/directory", "smartctl", *options, "-l", "directory", target)
    # smartctl's decoded reports only show recent entries. Save every sector
    # of the advertised standard logs too. Host/vendor storage, internal
    # firmware dumps and NCQ error recovery state are not health histories.
    rows = re.findall(r"(?mi)^\s*(0x[0-9a-f]{2})\s+(GPL,SL|GPL|SL)\s+(R/O|R/W)\s+\d+",
                      read(directory) + "\n" + report)
    done = set()
    for addr, methods, access in rows:
        page = int(addr, 16)
        if page >= 0x80 or page in (0x10, 0x24, 0x25) or (access != "R/O" and page != 9):
            continue
        for method in methods.split(","):
            name = "gplog" if method == "GPL" else "smartlog"
            if (name, page) not in done:
                done.add((name, page))
                run(f"ata/{name}-{page:02x}", "smartctl", *options,
                    "-l", f"{name},{addr},0-max", target)


def directory_bytes(path, subpage):
    try:
        with path.open("rb") as source:
            header = source.read(4)
            if len(header) == 4 and header[1] == subpage:
                return source.read(int.from_bytes(header[2:], "big"))
    except OSError:
        pass
    return b""


def scsi(sg, target, run):
    notice("Recording SCSI inquiry, capacity, mode pages and log pages")
    inquiry = run("scsi/inquiry-raw", "sg_inq", "--only", "--raw", sg)
    if sg != target and (not inquiry.exists() or not inquiry.stat().st_size):
        # A generic node can exist but reject SG_IO. Keep its error too.
        sg = target
        run("scsi/inquiry-raw-block", "sg_inq", "--only", "--raw", sg)
    for label, query in (
        ("inquiry", "sg_inq --long"),
        ("capacity", "sg_readcap --readonly"),
        ("capacity-10", "sg_readcap --readonly --raw"),
        ("capacity-16", "sg_readcap --readonly --16 --raw"),
        ("capacity-long", "sg_readcap --readonly --16"),
        ("vpd", "sg_vpd --all --long"),
        ("modes", "sg_modes --page=63,255 -HHH"),
        ("modes-basic", "sg_modes --all --raw"),
        ("modes-six", "sg_modes --six --all --raw"),
        ("settings", "sdparm --readonly --all --long"),
        ("opcodes", "sg_opcodes"),
        ("opcodes-raw", "sg_opcodes --raw"),
    ):
        run("scsi/" + label, *query.split(), sg)
    for control in range(4):
        run(f"scsi/modes-{control}", "sg_modes", "--page=63,255", f"--control={control}", "--raw", sg)

    # Ask for pages individually. One unsupported page must not hide later ones.
    vpd = run("scsi/vpd-00", "sg_vpd", "--page=0", "--raw", sg)
    pages = set(directory_bytes(vpd, 0))
    if not pages:
        run("scsi/vpd-raw", "sg_vpd", "--all", "--raw", sg)
    for page in sorted(pages - {0}):
        run(f"scsi/vpd-{page:02x}", "sg_vpd", f"--page=0x{page:02x}", "--raw", sg)
    plain = run("scsi/log-00-00", "sg_logs", "--readonly", "--page=0", "--raw", sg)
    subs = run("scsi/log-00-ff", "sg_logs", "--readonly", "--page=0,0xff", "--raw", sg)
    pairs = directory_bytes(subs, 255)
    logs = {(p, 0) for p in directory_bytes(plain, 0)}
    logs.update(zip(pairs[::2], pairs[1::2]))
    if not logs:
        run("scsi/logs-hex", "sg_logs", "--readonly", "-lll", "-HHH", sg)
    # A blind all-pages retry can include application client data. Decode
    # only the pages we asked for, from the saved data, without another I/O.
    for page, sub in sorted(logs):
        if 0 < page <= 0x3f and page != 0x0f:  # skip application client data
            label = f"scsi/log-{page:02x}-{sub:02x}"
            option = f"--page=0x{page:x},0x{sub:x}"
            # sg3_utils 1.48 can return just a parameter for a single -r.
            raw = run(label, "sg_logs", "--readonly", option, "--raw", "--raw", sg)
            if raw.exists() and raw.stat().st_size:
                data = raw.read_bytes()
                if (len(data) < 4 or data[0] & 63 != page or data[1] != sub
                        or len(data) != 4 + int.from_bytes(data[2:4], "big")):
                    notice("Incomplete log response, retrying in hex:", label)
                    run(label + "-hex", "sg_logs", "--readonly", option, "-HHH", sg)
                else:
                    run(label + "-decoded", "sg_logs", "--raw", "--in=" + str(raw))


def nvme(target, base, run, peers):
    notice("Recording NVMe controller, namespace and health data")

    def query(name, *options, suffix=""):
        label = "nvme/" + name + suffix
        device = target
        if name in ("supported-log-pages", "sanitize-log", "effects-log"):
            device = next((p for p in peers if re.fullmatch(r"nvme\d+", p.name)), target)
        if name != "list-ns":  # nvme-cli 2.3 and 2.13 reject binary lists
            run(label + "-raw", "nvme", name, device, *options, "-o", "binary")
        text = read(run(label, "nvme", name, device, *options, "-o", "json"))
        try:
            obj = json.loads(text)
            return obj if isinstance(obj, dict) else {}
        except (ValueError, RecursionError):
            return {}

    # ELPE is zero based. Record volatile error history before optional probes.
    ctrl = query("id-ctrl")
    elpe = ctrl.get("elpe")
    count = ["-e", str(elpe + 1)] if type(elpe) is int and 0 <= elpe <= 255 else []
    query("error-log", *count)
    query("smart-log")
    disk = base.parent if (base / "partition").exists() else base
    if re.fullmatch(r"nvme\d+", target.name):
        active = query("list-ns")
        ids = {read(p / "nsid") for p in children(disk) if p.name.startswith("nvme")}
        listed = active.get("nsid_list")
        for item in listed if isinstance(listed, list) else []:
            ids.add(str(item.get("nsid") if isinstance(item, dict) else item))
        namespaces = sorted(s for s in ids if re.fullmatch(r"[0-9]{1,10}", s) and 0 < int(s) < 0xffffffff)
    else:
        # Namespace device numbering need not equal the on-device NSID.
        info = read(run("nvme/get-ns-id", "nvme", "get-ns-id", target))
        match = re.search(r'(?:namespace-id|"nsid")\s*:\s*(\d+)', info, re.I)
        namespaces = [read(disk / "nsid") or (match[1] if match else "")]
    groups = set()
    command_sets = set()
    for ns in namespaces:
        args = ["-n", ns] if re.fullmatch(r"[0-9]{1,10}", ns) else []
        suffix = "-" + ns if args else ""
        details = query("id-ns", *args, suffix=suffix)
        descriptors = query("ns-descs", *args, suffix=suffix).get("ns-descs")
        for item in descriptors if isinstance(descriptors, list) else []:
            csi = str(item.get("csi")) if isinstance(item, dict) else ""
            if re.fullmatch(r"[0-9]{1,3}", csi) and int(csi) <= 255:
                command_sets.add(int(csi))
        if args:
            run("nvme/feature-05" + suffix, "nvme", "get-feature", target,
                "-f", "5", *args, "-H")
        if args and (not isinstance(ctrl.get("lpa"), int) or ctrl["lpa"] & 1):
            query("smart-log", *args, suffix=suffix)
        group = details.get("endgid")
        if type(group) is int and 0 < group <= 65535:
            groups.add(group)
    for group in sorted(groups):
        query("endurance-log", "-g", str(group), suffix=f"-{group}")
    query("fw-log")
    if type(ctrl.get("oacs")) is not int or ctrl["oacs"] & 16:
        query("self-test-log")
    if type(ctrl.get("ver")) is not int or ctrl["ver"] >= 0x20000:
        query("supported-log-pages")
    for csi in sorted(command_sets or {0}):
        query("effects-log", f"--csi={csi}", suffix=("-" + str(csi)) if csi else "")
    if ctrl.get("sanicap"):
        query("sanitize-log", "--rae")
    for feature in (1, 2, 4, 6, 7, 8, 11, 12):
        if feature == 12 and ctrl.get("apsta") == 0:
            continue
        run(f"nvme/feature-{feature:02x}", "nvme", "get-feature", target, "-f", str(feature), "-H")


def collect(node, base, folder, log, run, peers):
    log["character"] = stat.S_ISCHR(node.stat().st_mode)
    log.update(model="", serial="", wwid="")
    try:
        block, generic, props = linux(node, base, folder, log, run, peers)
    except InterruptedError:
        raise
    except (OSError, RuntimeError, ValueError) as exc:
        log["errors"].append(f"Linux metadata: {exc}")
        block, generic, props = None, None, {}
    target = block or node
    sg = generic or (node if log["character"] else target)
    is_nvme = target.name.startswith("nvme")
    if is_nvme:
        nvme(target, base, run, peers)
    notice("Recording SMART reports for", target)
    extended = run("smart/extended", "smartctl", "-x", target)
    basic = run("smart/basic", "smartctl", "-a", target)
    report = read(extended) + "\n" + read(basic)
    for field, pattern in (("serial", "Serial Number"), ("model", "Device Model|Model Number|Product")):
        match = re.search(rf"(?im)^(?:{pattern}):[ \t]*(.+)$", report)
        if match and not log[field]:
            log[field] = match[1].strip()
    if is_nvme:
        run("smart/json", "smartctl", "-x", "--json=ov", target)
        run("nvme/transactions", "smartctl", "-r", "nvmeioctl,2", "-x", target)
        return
    if sg != target:
        report += "\n" + read(run("smart/generic", "smartctl", "-x", sg))
    vendor = read(folder / "linux/sysfs/device/vendor")
    is_scsi = bool(log.get("hctl") or generic or re.match(r"(sd[a-z]+|sg\d+)$", sg.name))
    is_ata = (vendor == "ATA" or props.get("ID_ATA") == "1" or target.name.startswith("hd")
              or re.search(r"(?im)^(?:Device Model|ATA Version is|SATA Version is|ATA Standard is):", report))
    options = []
    if is_scsi and not is_ata and ("Unknown USB bridge" in report or props.get("ID_BUS") == "usb"):
        sat = read(run("smart/sat", "smartctl", "-d", "sat", "-x", target))
        if "Device Model:" in sat or "ATA Version is:" in sat:
            report += "\n" + sat
            is_ata = True
            options = ["-d", "sat"]
        elif "Unknown USB bridge" in report:
            options = ["-d", "scsi"]
            run("smart/scsi", "smartctl", *options, "-x", target)
    run("smart/json", "smartctl", *options, "-x", "--json=ov", target)
    if is_ata:
        ata(target, sg, options, report, run)
    if is_scsi:
        run("scsi/transactions", "smartctl", "-d", "scsi", "-r", "scsiioctl,4", "-x", sg)
        scsi(sg, target, run)
    if re.search(r"\b(?:seagate|ST\d{3,})", vendor + " " + log["model"] + " " + report, re.I):
        run("smart/farm", "smartctl", *options, "-l", "farm", target)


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
