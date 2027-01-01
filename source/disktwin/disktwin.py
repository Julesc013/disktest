#!/usr/bin/env python3
"""DiskTwin — capture Linux drive metadata for offline fixtures.

    sudo python3 disktwin.py /dev/sdb /dev/sdc /dev/nvme0n1
    sudo python3 disktwin.py                 # numbered list or manual path
    sudo python3 disktwin.py /dev/sg3 -o /var/tmp
    python3 disktwin.py --station            # separate host topology snapshot
    python3 disktwin.py --verify capture.tar.zst
    python3 disktwin.py setup --help          # optional independent installation
    python3 disktwin.py doctor                # software and helper availability
    python3 disktwin.py verify                # verify the installed application

Writes a private .tar.zst per target and a batch JSON index. Use a separate
output filesystem with space for staging, a tar and the compressed capture. The archive includes serial numbers, command arguments,
raw responses and errors. See manifest.json for failures and missing tools.
A successful capture is not a drive health verdict.

Optional Linux tools: smartmontools, sg3-utils, nvme-cli, hdparm, sdparm,
lsscsi, udev and util-linux. Compression uses zstd or libzstd.so.1. If it
fails, keep the printed raw directory. Ctrl+C preserves partial evidence.
Each timeout gets one retry after recovery if the same target is still safe.
Budget 1–15 minutes for a typical batch. Recovery may take longer.

No user sectors are requested. Information queries can wake a drive or affect
counters, acknowledge events or exchange diagnostic payloads. Use
--linux-only on fragile hardware to avoid protocol
probes including READ CAPACITY(16). No self-tests, repairs or settings changes.
For a RAID member use the correct controller path and a known member index.
Diagnostic logs can include private vendor data. Keep archives off the target.
"""

import argparse
import contextlib
import threading
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED
import hashlib
import json
import os
import re
import shutil
import signal
import shlex
import fcntl
import stat
import subprocess
import sys
import tarfile
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

VERSION = "0.5.0"
SYS = Path("/sys")
DEV = Path("/dev")


def clean(value):
    """Represent controls and undecodable names without altering the actual arguments."""
    return "".join(c if c.isprintable() else ascii(c)[1:-1] for c in str(value))


PRINT_LOCK = threading.Lock()
SYSTEM_PATH = "/usr/sbin:/usr/bin:/sbin:/bin"


def write_line(stream, line, end="\n"):
    if stream is None:
        return
    try:
        print(line, file=stream, flush=True, end=end)
    except (OSError, ValueError):
        # A closed reader must not abort collection or lose the batch index.
        if stream is sys.__stdout__ or stream is sys.__stderr__:
            with contextlib.suppress(OSError, ValueError):
                with open(os.devnull, "w") as sink:
                    os.dup2(sink.fileno(), stream.fileno())


class Display:
    """Only the last line is ephemeral. All event writes share PRINT_LOCK."""
    def __init__(self):
        self.schedule = None
        self.colour = False
        self.total = self.done = 0

    def start(self, schedule, total, plain):
        with contextlib.suppress(OSError, ValueError, AttributeError):
            if not plain and sys.stderr.isatty() and os.environ.get("TERM") != "dumb":
                self.schedule = schedule
                self.colour = not os.environ.get("NO_COLOR")
                self.total, self.done = total, 0

    def clear(self):
        if self.schedule:
            write_line(sys.stderr, "\r\x1b[2K", "")

    def finish(self):
        with PRINT_LOCK:
            self.clear()
            self.schedule = None
            self.colour = False

    def paint(self, text, colour):
        return f"\x1b[{colour}m{text}\x1b[0m" if self.colour and colour else text

    def footer(self, width, now):
        s = self.schedule
        seconds = int(now - s.started)
        clock = f"{seconds//60:02d}:{seconds%60:02d}"
        title = f"Batch {self.done}/{self.total}"
        ratio = self.done / self.total
        active = s.active.copy()
        current = min(active, key=lambda lane: active[lane][1], default=None)
        groups = s.groups.copy()
        target = current.target if current else next((k for k,v in groups.items() if v[0]), "")
        group, count, total = groups.get(target, ("", 0, 0))
        detail = "collecting"
        if current:
            label, start = active[current]
            detail = f"{target} {label} {int(now-start)}s"
        elif s.stuck:
            detail = "route suspended"
        elif any(deadline > now for deadline in s.hold.copy().values()):
            detail = "recovery pause"
        elif total:
            detail = f"{target} {group} {count}/{total}"
        else:
            detail = "spacing / inventory / packing"
        if self.total == 1 and total:
            title, ratio = f"{group} {count}/{total}", count/total
        elif self.total == 1 and not self.done:
            title, ratio = "Active", 0
        if s.cancel.is_set():
            detail = "stopping"
        detail = clean(detail).encode("ascii", "replace").decode()
        if len(detail) > width - len(title) - len(clock) - 12:
            detail = detail[:max(0, width - len(title) - len(clock) - 12)]
        right = (detail + "  " if detail else "") + clock
        length = width - len(title) - len(right) - 4
        if length < 3:
            return (title + " " + clock)[:width]
        filled = int(length * ratio)
        pulse = "|/-\\"[seconds % 4] if filled < length else ""
        bar = "=" * filled + pulse + "." * (length - filled - len(pulse))
        return f"{title} [{self.paint(bar, 36)}] {right}"

    def draw(self):
        if self.schedule:
            with contextlib.suppress(OSError, AttributeError, ValueError):
                width = max(0, os.get_terminal_size(sys.stderr.fileno()).columns-1)
                if width:
                    write_line(sys.stderr, self.footer(width, time.monotonic()), "")

    def line(self, stream, text):
        self.clear()
        write_line(stream, text)
        self.draw()


DISPLAY = Display()


def output_line(path):
    with PRINT_LOCK:
        DISPLAY.line(sys.stdout, str(path))


def notice(*args):
    with PRINT_LOCK:
        DISPLAY.line(sys.stderr, " ".join(map(clean, args)))


def event(target, *args):
    label = clean(args[0])
    colour = {"RUN": 36, "OK": 32, "VERIFIED": 32, "RETRY": 33, "REVIEW": 33,
              "SKIP": 33, "NONZERO": 33, "TIMEOUT": 31, "ERROR": 31}.get(label)
    with PRINT_LOCK:
        tag = f"[{clean(target)}]"
        rest = " ".join(map(clean, args[1:]))
        title = label.ljust(8) if colour else label
        DISPLAY.line(sys.stderr, f"{datetime.now():%H:%M:%S} {tag:>12} {DISPLAY.paint(title, colour)} {rest}".rstrip())


def resolve_tool(name):
    if os.path.isabs(name):
        return name if os.access(name, os.X_OK) and os.path.isfile(name) else None
    paths = [] if os.geteuid() == 0 else [
        p for p in os.environ.get("PATH", "").split(os.pathsep) if os.path.isabs(p)]
    paths.extend(SYSTEM_PATH.split(os.pathsep))
    return shutil.which(name, path=os.pathsep.join(dict.fromkeys(paths)))


class Tools:
    """One executable lookup per logical tool and batch, including negative results."""
    def __init__(self):
        self.paths = {}
        self.lock = threading.Lock()

    def get(self, name):
        with self.lock:
            if name not in self.paths:
                self.paths[name] = resolve_tool(name)
            return self.paths[name]


def report_tools(schedule, names):
    found = {k: schedule.tools.get(k) for k in sorted(names)}
    notice("Helpers", " · ".join(f"{k}={v or 'MISSING'}" for k, v in found.items()))
    gaps = {"nvme": "NVMe Identify and native logs", "smartctl": "SMART reports",
            "blockdev": "block geometry cross-check", "sg_logs": "SCSI log pages",
            "sg_vpd": "SCSI VPD pages", "sg_readcap": "SCSI capacity"}
    for name in sorted(gaps.keys() & names):
        if not found[name]:
            notice("Unavailable", gaps[name], "·", name, "not executable or not found. Continuing.")
    if not found.get("zstd"):
        try:
            import ctypes
            ctypes.CDLL("libzstd.so.1")
            notice("Compression via libzstd.so.1")
        except (ImportError, OSError):
            notice("No Zstandard backend. Only private staging can be retained.")
    return found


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
    base = link.resolve(strict=True)
    disk = base.parent if (base / "partition").exists() else base
    generation = read(disk / "diskseq")
    if kind == "char":
        # A generic character node can survive replacement of its paired disk.
        device = (base / "device").resolve()
        paired = children(device / "block") if not node.name.startswith("nvme") else [
            p for p in children(base) if re.fullmatch(r"nvme\d+(?:c\d+)?n\d+", p.name)]
        generation = tuple((p.name, read(p / "dev"), read(p / "diskseq")) for p in paired)
        if not generation:
            generation = (read(device / "wwid"), read(base / "serial"), base.stat().st_ino)
    return node, base, (number, st.st_ino, generation, disk.stat().st_ino)


def list_devices(schedule=None):
    """Keep lsblk order. Do not request filesystem or partition content."""
    schedule = schedule or Schedule()
    host = schedule.lane("selector")
    with tempfile.TemporaryDirectory(prefix="disktwin-menu-") as work:
        for columns, options in [
            ("PATH,TYPE,SIZE,TRAN,MODEL,SERIAL", ["--properties-by", "udev,none"]),
            ("NAME,TYPE,SIZE", []),
        ]:
            record = host.call(Path(work), columns.split(",")[0],
                               ["lsblk", "-anrpo", columns, *options], [])
            if record["status"] == "missing":
                break
            if not usable(record):
                continue
            rows = []
            for line in (Path(work) / record["stdout"]).read_bytes().splitlines():
                fields = line.split(maxsplit=1)
                if not fields:
                    continue
                name = re.sub(rb"\\x([0-9a-fA-F]{2})", lambda m: bytes([int(m[1], 16)]), fields[0])
                if b"\0" in name:
                    continue
                path = Path(os.fsdecode(name))
                detail = fields[1].replace(b"\\x20", b" ").decode(errors="replace") if len(fields) > 1 else ""
                rows.append((path if path.is_absolute() else DEV / path, detail))
            if rows:
                return rows
    notice("lsblk unavailable or empty. Showing sysfs names if available.")
    return [(DEV / entry.name.replace("!", "/"), "") for entry in children(SYS / "class/block")]


def choices(answer, rows, shown):
    selected = []
    if answer.startswith("="):
        path = Path(answer[1:])
        return [(path, identify(path))]
    for part in answer.split(","):
        value = part.strip()
        match = re.fullmatch(r"([0-9]+)(?:-([0-9]+))?", value)
        if match:
            start = int(match[1])
            end = int(match[2] or start)
            if not 1 <= start <= end <= len(rows):
                raise ValueError("Select numbers in the displayed range.")
            for index in range(start - 1, end):
                path = rows[index][0]
                current = identify(path)
                if current != shown[index]:
                    raise ValueError(f"{path} changed since listing. Check its current path.")
                selected.append((path, current))
        elif value:
            path = Path(value) if "/" in value else DEV / value
            selected.append((path, identify(path)))
        else:
            raise ValueError("Empty selection.")
    return selected


def row_class(path, detail):
    kind = detail.split(maxsplit=1)[0] if detail else ""
    base = SYS / "class/block" / path.name.replace("/", "!")
    if kind == "mpath" or read(base / "dm/uuid").startswith("mpath-"):
        return "multipath"
    if kind == "part" or (base / "partition").is_file():
        return "partition"
    if kind == "loop" or re.fullmatch(r"loop\d+", path.name):
        return "loop"
    if (kind in {"rom", "lvm", "crypt", "md", "dm", "linear", "zram"} or kind.startswith("raid")
            or re.fullmatch(r"(?:z?ram|sr|md)\d+", path.name)):
        return "virtual/other"
    if re.fullmatch(r"dm-\d+", path.name) and not read(base / "dm/uuid").startswith("mpath-"):
        return "virtual/other"
    return ""


def system_disks():
    roots = set()
    numbers = {x.split()[2] for x in read(Path("/proc/self/mountinfo")).splitlines()
               if len(x.split()) >= 6 and x.split()[4] in ("/", "/boot", "/boot/efi")}
    for n in numbers:
        try:
            roots.update(backing(SYS / "dev/block" / n))
        except (ValueError, RuntimeError, OSError):
            continue
    return roots


def select_devices(schedule):
    expanded = False
    while True:
        # H changes one snapshot. Only R takes new identities and rebinds numbers.
        snapshot = []
        roots = system_disks()
        for path, detail in list_devices(schedule):
            try:
                identity = identify(path)
            except (OSError, ValueError, RuntimeError):
                identity = None
            if identity is None:
                detail += " [unavailable]"
            elif isinstance(identity, tuple) and disk_of(identity[1]) in roots:
                detail += " [SYSTEM]"
            snapshot.append((path, detail, identity, row_class(path, detail)))
        while True:
            view = [d for d in snapshot if expanded or not d[3]]
            hidden = len(snapshot) - len(view)
            rows = [(p, info) for p, info, _, _ in view]
            shown = [identity for _, _, identity, _ in view]
            notice("DiskTwin", VERSION, "·", "All block devices" if expanded else "Whole disks",
                   "·", len(rows), "shown ·", hidden, "hidden")
            if hidden:
                counts = {kind: sum(d[3] == kind for d in snapshot)
                          for kind in ("loop", "partition", "virtual/other")}
                notice("Hidden ·", " · ".join(f"{k} {n}" for k, n in counts.items() if n))
            width = shutil.get_terminal_size((120, 24)).columns
            for i, (path, detail) in enumerate(rows, 1):
                prefix = f"{i:3}. {clean(path)}  "
                info = clean(detail)
                room = max(12, width - len(prefix) - 1)
                if len(info) > room:
                    info = info[:room-11] + "…" + info[-10:]
                notice(prefix + info)
            try:
                print("Numbers, ranges or paths · H " + ("hide extras" if expanded else "show hidden")
                      + " · R refresh · Q quit > ", end="", file=sys.stderr, flush=True)
                answer = input().strip()
                if answer.lower() in ("q", "quit"):
                    return []
                if answer.lower() == "h":
                    expanded = not expanded
                elif answer.lower() == "r":
                    break
                elif answer:
                    return choices(answer, rows, shown)
            except EOFError:
                return []
            except (OSError, ValueError, RuntimeError) as exc:
                notice(exc)


def timestamp():
    return datetime.now(timezone.utc).isoformat()


def describe_reply(folder, record):
    """Annotate the transcript without dumping binary data or altering the saved streams."""
    def sample(key):
        try:
            with (folder / record[key]).open("rb") as f:
                return f.read(2048).decode("utf-8", "replace").strip()
        except OSError:
            return ""

    stderr = sample("stderr") if record.get("stderr_bytes") else ""
    if record["label"].endswith("-decoded") and record.get("status") == "ok":
        if "unable to decode" in (sample("stdout") + stderr).lower():
            record["quality"] = "hex-only"
    if record.get("status") == "nonzero" and record.get("stdout_bytes"):
        record["quality"] = "output retained"
    message = record.get("error") or (stderr.splitlines()[0][:240] if stderr else "")
    return " · ".join(x for x in (record.get("quality"), message) if x)


def execute(folder, record, timeout, cancel=None):
    """One process group, two byte streams. Never wait indefinitely during cleanup."""
    out = folder / record["stdout"]
    err = folder / record["stderr"]
    out.parent.mkdir(parents=True, exist_ok=True)
    proc = None
    start = time.monotonic()
    record.update(started=timestamp(), monotonic=start)
    try:
        with out.open("xb") as stdout, err.open("xb") as stderr:
            env = dict(os.environ, LC_ALL="C")
            env.pop("SG3_UTILS_OLD_OPTS", None)
            proc = subprocess.Popen(record["argv"], stdin=subprocess.DEVNULL, env=env,
                                    stdout=stdout, stderr=stderr, start_new_session=True)
            while True:
                if cancel and cancel.is_set():
                    raise InterruptedError("Cancelled")
                remaining = timeout - (time.monotonic() - start) if timeout else 1
                if remaining <= 0:
                    raise subprocess.TimeoutExpired(proc.args, timeout)
                try:
                    code = proc.wait(timeout=min(remaining, .25))
                    break
                except subprocess.TimeoutExpired:
                    continue
            record["status"] = "ok" if code == 0 else "nonzero"
            tool = Path(record["argv"][0]).name
            if tool.startswith("sg_") and code in (2, 12, 13):
                record.update(not_ready=True, error="SCSI device or target port not ready")
            if tool.startswith("sg_") and code == 33:
                record.update(status="timeout", error="sg3_utils device timeout")
            if not code and tool.startswith("sg_") and re.search(
                    r"(?im)unrecognized option|^usage: sg_", read(err)):
                record.update(status="usage", error="Utility printed help instead of data")
    except subprocess.TimeoutExpired:
        record.update(status="timeout", error="Command deadline exceeded")
    except (KeyboardInterrupt, InterruptedError):
        record["status"] = "interrupted"
        raise
    except OSError as exc:
        # A staging error must never masquerade as a missing program.
        if isinstance(exc, FileExistsError) or not out.is_file() or not err.is_file():
            raise
        record.update(status="missing" if isinstance(exc, FileNotFoundError) else "error", error=str(exc))
    finally:
        if proc is not None:
            try:
                # Also reap or isolate descendants which inherited a staging descriptor.
                if proc.returncode is None:
                    os.killpg(proc.pid, signal.SIGKILL)
                    proc.wait(timeout=1)
                os.killpg(proc.pid, 0)
                record["unsettled"] = True
            except ProcessLookupError:
                pass
            except (OSError, subprocess.TimeoutExpired):
                record["unsettled"] = True
            if proc.poll() is None:
                record["unsettled"] = True
        record.update(returncode=proc.returncode if proc else None,
                      seconds=time.monotonic() - start)
    return out


class Schedule:
    """Folder writers are independent. Only active commands reserve a helper slot."""
    def __init__(self, timeout=60, gap=1, jobs=8):
        self.timeout = timeout
        self.tools = Tools()
        self.gap = gap
        self.slots = threading.BoundedSemaphore(jobs)
        self.packing = threading.BoundedSemaphore(2)
        self.routes = {}
        self.active = {}
        self.groups = {}
        self.reported_missing = set()
        self.hold = {}
        self.cooldown = {}
        self.stuck = set()
        self.cancel = threading.Event()
        self.started = time.monotonic()

    def progress(self, name, group="", completed=0, total=0):
        self.groups[name] = (group, completed, total)

    def lane(self, route, physical=None):
        return Lane(self, route, physical)


class Lane:
    """One serial chain per target. A route may be shared by many chains."""
    def __init__(self, schedule, route, physical):
        self.physical = physical
        self.target = route
        self.s = schedule
        self.route = route
        self.ready = 0
        self.gate = schedule.routes.setdefault(route, threading.Lock())

    def call(self, folder, label, argv, records, check=None, local=False, attempts=2):
        s = self.s
        argv = list(map(str, argv))
        tool = argv[0]
        executable = s.tools.get(tool)
        if not executable:
            with s.tools.lock:
                first = tool not in s.reported_missing
                s.reported_missing.add(tool)
            if first:
                event(self.target, "SKIP", label, "· unavailable", tool, "· further skips in manifest")
            record = dict(label=label, tool=tool, argv=argv, route=self.route, attempt=0,
                          status="missing", error="Executable unavailable", selected=False,
                          seconds=0, queued_seconds=0, cooldown_seconds=0, returncode=None)
            records.append(record)
            return record
        argv[0] = executable
        cancel = None if local else s.cancel
        offline = local or self.route == "host" or label.endswith("-decoded")
        gate = contextlib.nullcontext() if offline else self.gate
        local_due = 0

        def due_at():
            if offline:
                return local_due
            return max(self.ready, s.hold.get(self.route, 0), s.cooldown.get(self.physical, 0))

        for attempt in range(1, attempts + 1):
            queued = time.monotonic()
            cooldown = 0.0
            if not offline and self.route in s.stuck:
                raise InterruptedError("Unsettled route " + self.route)
            while True:
                due = due_at()
                wait = max(0, due - time.monotonic())
                cooldown += wait
                if cancel is None:
                    time.sleep(wait)
                elif cancel.wait(wait):
                    raise InterruptedError("Cancelled")
                with gate:
                    if not offline and self.route in s.stuck:
                        raise InterruptedError("Unsettled route " + self.route)
                    if time.monotonic() < due_at():
                        continue
                    with s.slots:
                        if cancel and cancel.is_set():
                            raise InterruptedError("Cancelled")
                        if check:
                            check()
                        record = dict(label=label, attempt=attempt, argv=argv, tool=tool, offline=offline,
                                      route="archive" if local else self.route,
                                      queued_seconds=max(0, time.monotonic() - queued - cooldown), cooldown_seconds=cooldown,
                                      stdout=label + ".out", stderr=label + ".err")
                        records.append(record)
                        s.active[self] = (label, time.monotonic())
                        event(self.target, "RUN", label, "· attempt", attempt, "·", shlex.join(argv))
                        try:
                            execute(folder, record, s.timeout, cancel)
                        finally:
                            now = time.monotonic()
                            s.active.pop(self, None)
                            if offline:
                                local_due = now + 3 if record.get("status") == "timeout" else 0
                            else:
                                pause = record.get("not_ready") or record.get("status") == "timeout"
                                self.ready = now + (max(s.gap, 3) if pause else s.gap)
                                if record.get("unsettled"):
                                    s.stuck.add(self.route)
                                if pause:
                                    s.hold[self.route] = self.ready
                                if self.physical is not None:
                                    s.cooldown[self.physical] = self.ready

                            for key in ("stdout", "stderr"):
                                p = folder / record[key]
                                if p.is_file():
                                    record[key + "_bytes"] = p.stat().st_size
                            event(self.target, record.get("status", "error").upper(), label,
                                  "· exit", record.get("returncode"), "·",
                                  f"{record.get('seconds', 0):.3f}s ·",
                                  record.get("stdout_bytes", 0), "B out /", record.get("stderr_bytes", 0),
                                  "B err", describe_reply(folder, record))
                        if record.get("unsettled"):
                            raise InterruptedError("Unsettled helper. Preserving staging for " + label)
                        if check:
                            try:
                                check()
                            except (OSError, RuntimeError, ValueError, PeerLost):
                                record["identity_uncertain"] = True
                                raise
                    break
            if record["status"] != "timeout" or attempt == attempts:
                record["selected"] = usable(record)
                return record
            event(self.target, "RETRY", label, "· timeout on", self.route, "· one retry after recovery")
            record["selected"] = False
            for key in ("stdout", "stderr"):
                name = "attempts/1/" + record[key]
                (folder / name).parent.mkdir(parents=True, exist_ok=True)
                (folder / record[key]).rename(folder / name)
                record[key] = name


def digest(path):
    with path.open("rb") as stream:
        return hash_stream(stream)


def hash_stream(stream):
    h = hashlib.sha256()
    for chunk in iter(lambda: stream.read(1024 * 1024), b""):
        h.update(chunk)
    return h.hexdigest()


def unique_keys(pairs):
    result = {}
    for k, v in pairs:
        if k in result:
            raise ValueError("Duplicate JSON field: " + k)
        result[k] = v
    return result


def json_object(path):
    try:
        value = json.loads(read(path), object_pairs_hook=unique_keys)
        return value if isinstance(value, dict) else {}
    except (ValueError, RecursionError):
        return {}


def positive(value):
    if type(value) is int:
        return value if value > 0 else None
    if isinstance(value, str) and re.fullmatch(r"[0-9]{1,32}", value):
        return int(value) or None
    return None


def usable(record):
    """A SMART error or health bit can coexist with valid identification fields."""
    if not record or record.get("identity_uncertain") or record.get("unsettled"):
        return False
    code = record.get("returncode")
    return record["status"] == "ok" or (
        record["status"] == "nonzero" and Path((record.get("argv") or [""])[0]).name == "smartctl"
        and type(code) is int and 0 < code < 256 and not code & 3)


FACT_FILES = frozenset({
    "linux/sysfs/queue/physical_block_size", "linux/sysfs/disk/nsid", "linux/sysfs/device/rev",
    "linux/sysfs/device/firmware_rev", "linux/sysfs/partition/start", "linux/sysfs/partition/size",
    "scsi/inquiry-raw.out", "scsi/inquiry-raw-block.out", "nvme/id-ctrl-raw.out", "nvme/smart-log-raw.out",
    *("scsi/log-" + p + ".out" for p in
      ("11-00", "0d-00", "06-00", "02-00", "03-00", "05-00", "15-01", "15-00", "10-00", "2f-00"))
})


def log_parameters(data, page, sub):
    """Reject truncated, wrong-page, duplicate and misframed LOG SENSE parameters."""
    if (len(data) < 4 or data[0] & 63 != page or data[1] != sub
            or sub and not data[0] & 64 or int.from_bytes(data[2:4], "big") != len(data)-4):
        return {}
    items = {}
    pos = 4
    while pos < len(data):
        if len(data)-pos < 4:
            return {}
        key = int.from_bytes(data[pos:pos+2], "big")
        size = data[pos+3]
        pos += 4
        if key in items or size > len(data)-pos:
            return {}
        items[key] = data[pos:pos+size]
        pos += size
    return items


def observations(get, good):
    """Same extraction for new captures and older read-only archives."""
    def field(name):
        return (get("linux/sysfs/" + name) or b"").decode(errors="replace").strip()

    def raw(name):
        return (get(name) or b"") if name in good else b""

    sas, sources = {}, {}
    facts = dict(schema=1, linux_nsid=positive(field("disk/nsid")),
                 physical_sector_bytes=positive(field("queue/physical_block_size")),
                 firmware=field("device/firmware_rev") or field("device/rev") or None,
                 sas=sas, sources=sources)
    if field("partition/start"):
        facts["partition"] = {"start_512": field("partition/start"), "size_512": field("partition/size")}
    for page, sub, key, metric in (
            (0x11, 0, 1, "endurance_used_pct"), (0x0d, 0, 0, "temperature_c"),
            (6, 0, 0, "non_medium_errors"), (2, 0, 6, "uncorrected_write"),
            (3, 0, 6, "uncorrected_read"), (5, 0, 6, "uncorrected_verify"),
            (0x15, 1, 0, "pending_defects"), (0x15, 0, 0, "power_on_minutes"),
            (0x2f, 0, 0, "informational_asc_ascq"), (0x10, 0, 1, "self_test_results")):
        name = f"scsi/log-{page:02x}-{sub:02x}.out"
        params = log_parameters(raw(name), page, sub)
        value = params.get(key, b"")
        if page == 0x10:
            result = [v[0] & 15 for k, v in sorted(params.items()) if 1 <= k <= 20 and len(v) == 16 and any(v)]
            if not result:
                continue
        elif page == 0x2f and len(value) >= 2:
            result = value[:2].hex()
        elif page == 0x15 and len(value) >= 4:
            result = int.from_bytes(value[:4], "big")
        elif page == 0x11 and len(value) == 4:
            result = value[3]
        elif page == 0x0d and len(value) == 2 and value[1] != 255:
            result = value[1]
        elif page in (2, 3, 5, 6) and 1 <= len(value) <= 8:
            result = int.from_bytes(value, "big")
        else:
            continue
        sas[metric] = result
        sources[metric] = name

    ctrl = raw("nvme/id-ctrl-raw.out")
    smart = raw("nvme/smart-log-raw.out")
    facts["nvme_identify_controller"] = len(ctrl) == 4096 and any(ctrl)
    if len(smart) == 512 and any(smart):
        facts["nvme_controller_health"] = dict(critical_warning=smart[0], temperature_kelvin=int.from_bytes(
            smart[1:3], "little") or None, spare_pct=smart[3], used_pct=smart[5],
            power_on_hours=int.from_bytes(smart[128:144], "little"),
            media_errors=int.from_bytes(smart[160:176], "little"))
        sources["nvme_controller_health"] = "nvme/smart-log-raw.out"
    inquiry = raw("scsi/inquiry-raw.out") or raw("scsi/inquiry-raw-block.out")
    facts["scsi_inquiry"] = len(inquiry) >= 36 and len(inquiry) >= 5 + inquiry[4]
    return facts


def readiness(fixture, facts):
    state = fixture.get("coverage") or {}
    ok = (state.get("identity") == "observed" and state.get("geometry") == "observed"
          and fixture.get("geometry") and not fixture.get("interrupted"))
    health = fixture.get("smart_passed")
    return dict(inventory="ready" if ok else "review",
                sas_metrics=len(facts["sas"]), nvme_controller=facts["nvme_identify_controller"],
                nvme_namespaces=sorted(fixture.get("namespaces", {})),
                nvme_health="nvme_controller_health" in facts,
                overall_smart="unknown" if health is None else "passed" if health else "failed")


def consistency(log, fixture):
    for obj in (log, fixture):
        if obj.get("smart_passed") is not None and type(obj["smart_passed"]) is not bool:
            raise ValueError("Expected a Boolean SMART status or null")
    for key in ("coverage", "smart_passed", "wwid", "requested"):
        if key in log and key in fixture and fixture[key] != log[key]:
            raise ValueError("Fixture disagrees with manifest: " + key)
    geometry = fixture.get("geometry")
    coverage = fixture.get("coverage", {})
    if not isinstance(coverage, dict):
        raise ValueError("Invalid coverage")
    if geometry is None:
        if coverage.get("geometry") == "observed":
            raise ValueError("Missing observed geometry")
        return
    if not isinstance(geometry, dict):
        raise ValueError("Invalid geometry")
    size, sector = geometry.get("size_bytes"), geometry.get("logical_sector_bytes")
    if (type(size) is not int or type(sector) is not int or size <= 0 or sector <= 0 or size % sector
            or coverage.get("geometry") in ("conflict", "unresolved", "missing")
            or log.get("identity_conflict") or log.get("namespace_conflict")):
        raise ValueError("Invalid or conflicting fixture geometry")
    for other in fixture.get("observations", []):
        if (not isinstance(other, dict) or other.get("size_bytes") != size
                or other.get("logical_sector_bytes") != sector):
            raise ValueError("Geometry disagrees with an observation")


def fact_file(name):
    return (name in FACT_FILES or re.fullmatch(r"scsi/(?:log-..-..|vpd-..)[.]out", name) or name in {
        "linux/sysfs/disk/size", "linux/sysfs/queue/logical_block_size",
        "smart/json.out", "smart/basic-json.out", "scsi/capacity-10.out",
        "scsi/capacity-16.out", "scsi/vpd-80.out"} or
        re.fullmatch(r"nvme/id-ns(?:-[0-9]+)?-raw[.]out", name))


def smart_reports(get, log):
    reports, verdicts = [], set()
    conflict = False
    adverse = False
    for row in log["probes"]:
        if not usable(row):
            continue
        name = row.get("stdout")
        code = row.get("returncode", 0)
        if Path((row.get("argv") or [""])[0]).name == "smartctl" and type(code) is int:
            adverse |= bool(code & 8)
        if name not in ("smart/json.out", "smart/basic-json.out"):
            continue
        try:
            page = json.loads(get(name) or b"", object_pairs_hook=unique_keys)
        except (ValueError, RecursionError) as exc:
            log["warnings"].append(f"{name} unusable JSON: {exc}")
            conflict |= "Duplicate JSON field" in str(exc)
            continue
        if not isinstance(page, dict):
            continue
        reported = page.get("smartctl", {})
        if not isinstance(reported, dict) or ("exit_status" in reported and
                (type(reported["exit_status"]) is not int or reported["exit_status"] != code)):
            conflict = True
            continue
        reports.append(page)
        status = page.get("smart_status")
        value = status.get("passed") if isinstance(status, dict) else None
        if isinstance(value, bool):
            verdicts.add(value)
    if len(verdicts) > 1 or (True in verdicts and adverse) or conflict:
        log["health_conflict"] = True
        log["warnings"].append("SMART observations disagree. Retained original replies.")
    serials = {s.strip() for page in reports for s in [page.get("serial_number")] if isinstance(s, str) and s.strip()}
    if len(serials) > 1:
        log["identity_conflict"] = True
        log["warnings"].append("SMART reports identify different drives.")
        return {}, None
    combined = {}
    for page in reports:
        for key in ("serial_number", "model_name", "scsi_model_name"):
            if isinstance(page.get(key), str) and page[key].strip():
                combined[key] = page[key]
    # Capacity and block size must come from the same reply.
    geometry = set()
    for page in reports:
        cap = page.get("user_capacity")
        if isinstance(cap, dict):
            pair = positive(cap.get("bytes")), positive(page.get("logical_block_size"))
            if all(pair):
                geometry.add(pair)
    if len(geometry) == 1:
        size, sector = geometry.pop()
        combined.update(user_capacity={"bytes": size}, logical_block_size=sector)
    elif geometry:
        log["invalid_geometry"] = True
        log["warnings"].append("SMART reports disagree on geometry.")
    return combined, (None if log.get("health_conflict") else next(iter(verdicts), None))


def derive_fixture(get, log):
    """Rebuild the same facts from staging files or retained, verified archive bytes."""
    good = {p["stdout"] for p in log["probes"] if p["status"] == "ok"
            and not p.get("identity_uncertain")}
    warnings = log["warnings"]
    smart, passed = smart_reports(get, log)
    candidate = smart.get("serial_number")
    if isinstance(candidate, str) and candidate.strip() and log.get("serial") and log["serial"] != candidate.strip():
        log["smart_serial"] = candidate.strip()
        log["identity_conflict"] = True
        warnings.append("Conflicting serials. SMART fields excluded from replay.")
        smart = {}
    log["smart_passed"] = passed
    for field, names in (("serial", ("serial_number",)), ("model", ("model_name", "scsi_model_name"))):
        for name in names:
            value = smart.get(name)
            if isinstance(value, str) and value.strip():
                value = value.strip()
                log[field] = value
                break

    def raw(label):
        if label + ".out" in good:
            return get(label + ".out") or b""
        return b""

    geometry_sources = []
    namespaces = {}
    controller_scope = bool(re.fullmatch(r"nvme[0-9]+", Path(log["device"]).name))

    def number(name):
        return positive((get("linux/sysfs/" + name) or b"").decode(errors="replace").strip())

    def add(source, size, sector):
        if controller_scope:
            return
        if size and sector and size % sector:
            warnings.append(f"{source} size is not an integral number of logical sectors. Withheld.")
            log["invalid_geometry"] = True
        elif size and sector:
            geometry_sources.append(dict(source=source, size_bytes=size, logical_sector_bytes=sector))

    if "raid_endpoint" not in log:
        identify_ctrl = raw("nvme/id-ctrl-raw")
        if len(identify_ctrl) == 4096:
            for field, data in (("serial", identify_ctrl[4:24]), ("model", identify_ctrl[24:64])):
                value = data.strip(b" \0").decode("ascii", "replace")
                if field == "serial" and value and log.get(field) and value != log[field]:
                    log["nvme_serial"] = value
                    log["identity_conflict"] = True
                    warnings.append("NVMe Identify serial disagrees with selected identity.")
                if not log.get(field):
                    log[field] = value
        for n, width in ((16, 8), (10, 4)):
            data = raw("scsi/capacity-" + str(n))
            if len(data) != (32 if n == 16 else 8):
                continue
            last = int.from_bytes(data[:width], "big")
            sector = int.from_bytes(data[width:width + 4], "big")
            if last != (1 << (8 * width)) - 1:
                add(f"read-capacity-{n}", (last + 1) * sector, sector)
        serial = raw("scsi/vpd-80")
        if len(serial) >= 4 and serial[1] == 128 and int.from_bytes(serial[2:4], "big") == len(serial)-4:
            log["vpd_serial"] = serial[4:].decode(errors="replace").strip(" \t\r\n\0")
            log["serial"] = log.get("serial") or log["vpd_serial"]
        for file in sorted(good):
            match = re.fullmatch(r"nvme/id-ns(?:-(\d+))?-raw.out", file)
            if not match:
                continue
            data = get(file) or b""
            ns = match[1] or "selected"
            if match[1] and (not positive(ns) or positive(ns) >= 0xffffffff or ns.startswith("0")):
                warnings.append("Invalid NVMe namespace identifier")
                log["namespace_conflict"] = True
                continue
            if len(data) != 4096:
                warnings.append("Incomplete NVMe namespace " + ns)
                continue
            index = (data[26] & 15) | ((data[26] >> 1) & 48)
            offset = 128 + index * 4
            shift = data[offset + 2]
            blocks = int.from_bytes(data[:8], "little")
            if index > data[25] or not 9 <= shift <= 31 or not blocks:
                warnings.append("Invalid active format or size for namespace " + ns)
                continue
            namespaces[ns] = dict(size_bytes=blocks << shift, logical_sector_bytes=1 << shift,
                                  metadata_bytes=int.from_bytes(data[offset:offset+2], "little"),
                                  metadata_extended=bool(data[26] & 16), protection_type=data[29] & 7,
                                  lba_format=index)
        if not controller_scope and namespaces:
            kernel = number("disk/nsid")
            if len(namespaces) != 1 or (kernel and str(kernel) not in namespaces and "selected" not in namespaces):
                log["namespace_conflict"] = True
                warnings.append("Saved namespace identity disagrees with Linux.")
            else:
                ns = next(iter(namespaces.values()))
                add("nvme-identify", ns["size_bytes"], ns["logical_sector_bytes"])
        size = number("disk/size")
        add("linux", 512 * size if size else None, number("queue/logical_block_size"))
    cap = smart.get("user_capacity")
    if isinstance(cap, dict) and not (log["character"] and namespaces):
        add("smartctl", positive(cap.get("bytes")), positive(smart.get("logical_block_size")))
    conflict = bool(log.get("invalid_geometry")) or len({(o["size_bytes"], o["logical_sector_bytes"]) for o in geometry_sources}) > 1
    if conflict:
        warnings.append("Conflicting capacities or sector sizes. Review fixture.json before replay.")
    if not geometry_sources and not namespaces:
        warnings.append("No reliable capacity and sector size pair was returned.")
    if log.get("vpd_serial") and log.get("serial") != log["vpd_serial"]:
        warnings.append("VPD and selected serial differ. Confirm the physical drive.")
        log["identity_conflict"] = True
    unresolved = bool(log.get("identity_conflict") or log.get("namespace_conflict")
                      or ("whole_device" in log and not log["whole_device"]))
    if unresolved:
        log["smart_passed"] = None
    log["coverage"] = dict(
        identity="conflict" if unresolved else "observed" if log.get("serial") or log.get("wwid") else "missing",
        geometry="conflict" if conflict else "unresolved" if unresolved else "observed" if geometry_sources else
                 "per-namespace" if namespaces else "missing",
        health="conflict" if log.get("health_conflict") else "observed" if log["smart_passed"] is not None else "unavailable")
    fixture = dict(schema=1, media="zero-filled", media_included=False,
                   model=log.get("model"), serial=log.get("serial"), wwid=log.get("wwid"),
                   coverage=log["coverage"], smart_passed=log["smart_passed"],
                   geometry=geometry_sources[0] if geometry_sources and not (conflict or unresolved) else None,
                   observations=geometry_sources, namespaces=namespaces,
                   requested=log["requested"], endpoint=log.get("whole_device", log["device"]),
                   scope="controller" if controller_scope else "member" if "raid_endpoint" in log else "disk",
                   missing_namespaces=sorted(set(log.get("namespace_ids", [])) - namespaces.keys()),
                   smart_type=log["smart_type"], interrupted=log["interrupted"],
                   raid_endpoint=log.get("raid_endpoint"))
    facts = observations(get, good) if "raid_endpoint" not in log else observations({}.get, set())
    fixture["pages"] = page_coverage(get, log["probes"])
    fixture["evidence"] = facts
    log["readiness"] = fixture["readiness"] = readiness(fixture, facts)
    return fixture


def make_fixture(folder, log):
    def saved(name):
        path = folder / name
        return path.read_bytes() if path.is_file() else None

    log["observed_identity"] = {k: log.get(k) for k in ("serial", "model", "wwid")}
    fixture = derive_fixture(saved, log)
    (folder / "fixture.json").write_text(json.dumps(fixture, indent=2) + "\n", encoding="utf-8")
    return fixture


def libzstd(source, dest, compress):
    """Streaming fallback for Linux systems with libzstd but no CLI."""
    import ctypes as c
    lib = c.CDLL("libzstd.so.1")
    size, ptr = c.c_size_t, c.c_void_p

    class Buffer(c.Structure):
        _fields_ = [("data", ptr), ("size", size), ("pos", size)]

    def function(name, result, *args):
        fn = getattr(lib, "ZSTD_" + name)
        fn.argtypes, fn.restype = args, result
        return fn

    failed = function("isError", c.c_uint, size)
    block = 1024 * 1024
    out = c.create_string_buffer(function("compressBound", size, size)(block))
    with source.open("rb") as src, dest.open("xb") as dst:
        if compress:
            encode = function("compress", size, ptr, size, ptr, size, c.c_int)
            for data in iter(lambda: src.read(block), b""):
                n = encode(out, len(out), data, len(data), 3)
                if failed(n):
                    raise ValueError("Zstandard compression failed")
                dst.write(out.raw[:n])
            return
        decode = function("decompressStream", size, ptr, ptr, ptr)
        release = function("freeDStream", size, ptr)
        stream = function("createDStream", ptr)()
        if not stream:
            raise MemoryError("Cannot initialise Zstandard")
        try:
            pending = function("initDStream", size, ptr)(stream)
            if failed(pending):
                raise ValueError("Cannot initialise Zstandard")
            for data in iter(lambda: src.read(block), b""):
                chunk = c.create_string_buffer(data)
                inp = Buffer(c.addressof(chunk), len(data), 0)
                while inp.pos < inp.size:
                    buf = Buffer(c.addressof(out), len(out), 0)
                    before = inp.pos
                    pending = decode(stream, c.byref(buf), c.byref(inp))
                    if failed(pending) or (before == inp.pos and not buf.pos):
                        raise ValueError("Invalid compressed stream")
                    dst.write(out.raw[:buf.pos])
            if pending:
                raise ValueError("Truncated compressed stream")
        finally:
            release(stream)


def convert(source, work, compress, lane, records):
    label = "compress" if compress else "verify"
    binary = lane.s.tools.get("zstd")
    dest = work / (label + ".out")
    if binary:
        cmd = [binary, "-qc" if compress else "-qdc", "--", str(source.resolve())]
        r = lane.call(work, label, cmd, records, local=True)
        if r["status"] != "ok":
            raise OSError(f"{label} failed ({r['status']}): {read(work / r['stderr'])}")
    else:
        start = time.monotonic()
        event(lane.target, "RUN", label, "· libzstd")
        libzstd(source, dest, compress)
        record = dict(label=label, attempt=1, route="archive", tool="libzstd", offline=True,
                      seconds=time.monotonic()-start, stdout_bytes=dest.stat().st_size, status="ok")
        event(lane.target, "OK", label, f"· {record['seconds']:.3f}s ·", record["stdout_bytes"], "B")
        records.append(record)
    return dest


def verify(path, timeout=60, as_json=False):
    """Read explicit inputs and sibling archives only, without executing archived commands."""
    if not path.is_file():
        raise ValueError("Supply a regular .tar.zst archive or batch JSON")
    batch = path.suffix.lower() == ".json"
    rows = [{}]
    if batch:
        index = json_object(path)
        rows = index.get("targets")
        if (not isinstance(rows, list) or not rows
                or not re.fullmatch(r"0\.[2345]\.\d+", str(index.get("disktwin", "")))):
            raise ValueError("Unrecognised DiskTwin batch")
    results, aliases = [], []
    seen, captures = set(), set()
    current = batch and index["disktwin"].startswith("0.5.")
    primaries = {}
    failed = False
    for number, row in enumerate(rows, 1):
        if not isinstance(row, dict):
            results.append(dict(integrity="error", error="Invalid batch row", row=number))
            failed = True
            notice("Invalid batch row", number)
            continue
        if "alias_of" in row:
            continue
        info = {"requested": row.get("requested")}
        if batch and isinstance(row.get("requested"), str):
            primaries.setdefault(row["requested"], []).append((row, info))
        try:
            archive = path
            if batch:
                if index["disktwin"].startswith(("0.4.", "0.5.")):
                    if not row.get("archive"):
                        raise ValueError(row.get("error") or "No published archive")
                    ident = row.get("capture_id")
                    if (not isinstance(ident, str) or not ident or ident in captures
                            or row.get("basename") != ident + ".tar.zst"
                            or not row.get("sha256") or not row.get("archive_bytes")):
                        raise ValueError("Missing or duplicate archive binding")
                    captures.add(ident)
                name = row.get("basename") or Path(row.get("archive", "")).name
                if not name or name != Path(name).name or not name.endswith(".tar.zst") or name in seen:
                    raise ValueError("Missing, duplicate or unsafe archive reference")
                seen.add(name)
                archive = path.parent / name
                if archive.is_symlink() or not archive.is_file():
                    raise ValueError("Missing or linked sibling " + name)
                if "sha256" in row:
                    if archive.stat().st_size != row["archive_bytes"] or digest(archive) != row["sha256"]:
                        raise ValueError("Batch archive size or digest mismatch")
                else:
                    notice("Legacy index without archive digest", name)
            info["archive"] = str(archive)
            with tempfile.TemporaryDirectory(prefix="disktwin-verify-") as work:
                plain = convert(archive, Path(work), False, Schedule(timeout).lane("verify"), [])
                code = validate(plain, summary=info)
            if batch:
                if current:
                    for field in ("requested", "device", "serial", "model", "coverage", "readiness",
                                  "smart_passed", "attempts", "skipped", "nonzero", "retries", "code"):
                        if (field not in row or type(row[field]) is not type(info.get(field))
                                or info.get(field) != row[field]):
                            raise ValueError("Invalid batch field " + field)
                    if row.get("integrity") != "verified":
                        raise ValueError("Archive present but publication uncertain")
                if info["disktwin"] != index["disktwin"]:
                    raise ValueError("Batch and archive versions disagree")
                if row.get("smart_passed") is not None and type(row["smart_passed"]) is not bool:
                    raise ValueError("Invalid batch SMART status")
                for key in ("device", "model", "serial", "requested", "coverage", "capture_id",
                            "smart_passed", "readiness"):
                    if (key in row or key == "device") and row.get(key) != info.get(key):
                        raise ValueError("Index mismatch for " + key)
            info["integrity"] = "verified"
            failed |= bool(code)
        except (OSError, ValueError, KeyError, TypeError, AttributeError, EOFError, tarfile.TarError,
                OverflowError, RecursionError, RuntimeError) as exc:
            if not batch and not as_json:
                raise ValueError(str(exc)) from exc
            info.update(integrity="error", error=str(exc))
            notice("Cannot verify", row.get("requested", path), exc)
            failed = True
        results.append(info)
    for alias in (row for row in rows if isinstance(row, dict) and "alias_of" in row):
        source = alias["alias_of"]
        matches = primaries.get(source, []) if isinstance(source, str) else []
        valid = False
        if len(matches) == 1:
            primary, info = matches[0]
            valid = (alias.get("integrity") == "alias" and not alias.get("archive") and
                     isinstance(alias.get("requested"), str) and info.get("integrity") == "verified" and
                     type(alias.get("code")) is int and alias["code"] == primary.get("code") and
                     alias.get("target_integrity", None if current else "verified") == "verified" and
                     (not current or alias.get("target_capture_id") == info.get("capture_id")))
        if not valid:
            notice("Unresolved batch alias", alias.get("requested"))
            failed = True
        aliases.append(dict(requested=alias.get("requested"), alias_of=source,
                            integrity="alias" if valid else "error"))
    if not results:
        raise ValueError("Empty archive selection")
    if as_json:
        print(json.dumps({"schema": 1, "archives": results, "aliases": aliases}, sort_keys=True))
    return int(failed)


def capture_failed(log):
    """The writer and reader must agree on failures even if the bytes are intact."""
    state = log.get("coverage", {})
    last = {p["label"]: p["status"] for p in log["probes"] if p.get("attempt") != 0}
    return bool(log.get("interrupted") or log.get("identity_conflict") or log.get("namespace_conflict")
                or "conflict" in state.values() or "timeout" in last.values())


def validate_attempts(log, journal):
    skipped = log.get("skipped", [])
    if ([p for p in journal or [] if p.get("attempt")] != log["probes"] or
            [p for p in journal or [] if not p.get("attempt")] != skipped):
        raise ValueError("Journal disagrees with manifest")
    previous = {}
    for row in journal or []:
        label, n, status = row["label"], row["attempt"], row["status"]
        rc = row.get("returncode")
        if (not isinstance(label, str) or not label or type(n) is not int or n not in (0, 1, 2)
                or not isinstance(row.get("argv"), list) or not row["argv"]
                or any(not isinstance(arg, str) for arg in row["argv"])):
            raise ValueError("Invalid attempt")
        if n == 0:
            if status not in ("missing", "skipped") or rc is not None:
                raise ValueError("Invalid skipped request")
            # An optional peer can disappear after the first timed-out attempt.
            # Keep the timeout as the last real result. Never probe a replacement.
            prior = previous.get(label)
            if prior and (status != "skipped" or prior.get("status") != "timeout"
                          or prior.get("attempt") != 1 or not prior["stdout"].startswith("attempts/1/")
                          or Path(prior["argv"][0]).name != Path(row["argv"][0]).name
                          or prior["argv"][1:] != row["argv"][1:]):
                raise ValueError("Skip does not match the outstanding request")
            previous[label] = row
            continue
        if (status not in ("ok", "nonzero", "missing", "error", "timeout", "interrupted", "usage")
                or status in ("ok", "nonzero") and (type(rc) is not int or (rc == 0) != (status == "ok"))):
            raise ValueError("Invalid command result")
        prior = previous.get(label)
        if n == 1 and prior or n == 2 and (not prior or prior["attempt"] != 1 or
                prior["status"] != "timeout" or prior["argv"] != row["argv"]):
            raise ValueError("Invalid attempt sequence")
        if prior and prior["stdout"] != "attempts/1/" + label + ".out":
            raise ValueError("First attempt was not preserved")
        previous[label] = row
        for stream, ext in (("stdout", ".out"), ("stderr", ".err")):
            name = label + ext
            if row[stream] != name and not (n == 1 and status == "timeout" and row[stream] == "attempts/1/" + name):
                raise ValueError("Stream and command label disagree")

    if not log["interrupted"] and any(p.get("attempt") and p["stdout"].startswith("attempts/1/")
                                      for p in previous.values()):
        raise ValueError("Missing second attempt")


def validate(plain, expected=None, summary=None):
    evidence = {}
    journal = None
    seen, sizes = {}, {}
    log = fixture = root = None
    with tarfile.open(plain, mode="r:") as tar:
        for item in tar:
            head, _, name = item.name.partition("/")
            if root is None:
                root = head
            if (not head or head != root or ".." in Path(item.name).parts
                    or item.name != str(Path(item.name))):
                raise ValueError("Invalid archive layout")
            if item.isdir():
                continue
            if not item.isfile() or not name or name in seen:
                raise ValueError("Invalid or duplicate archive member")
            with tar.extractfile(item) as src:
                if name == "manifest.json":
                    if log is not None:
                        raise ValueError("Duplicate manifest")
                    data = src.read()
                    if expected is not None and data != expected:
                        raise ValueError("Archive manifest differs from sealed input")
                    log = json.loads(data, object_pairs_hook=unique_keys)
                else:
                    sizes[name] = item.size
                    if name == "fixture.json":
                        data = src.read()
                        fixture = json.loads(data, object_pairs_hook=unique_keys)
                        seen[name] = hashlib.sha256(data).hexdigest()
                    elif fact_file(name):
                        evidence[name] = src.read()
                        seen[name] = hashlib.sha256(evidence[name]).hexdigest()
                    elif name == "attempts.jsonl":
                        h = hashlib.sha256()
                        journal = []
                        for line in src:
                            h.update(line)
                            journal.append(json.loads(line, object_pairs_hook=unique_keys))
                        seen[name] = h.hexdigest()
                    else:
                        seen[name] = hash_stream(src)
        tar.fileobj.seek(tar.offset)
        if plain.stat().st_size < tar.offset + 1024 or any(
                chunk.strip(b"\0") for chunk in iter(lambda: tar.fileobj.read(1048576), b"")):
            raise ValueError("Invalid tar trailer")
    if not isinstance(log, dict) or not seen or seen != log.get("files"):
        raise ValueError("Missing or mismatched file hashes. Supply a supported DiskTwin archive.")
    version = str(log.get("disktwin", ""))
    if not ((re.fullmatch(r"0\.2\.\d+", version) and log.get("schema") in (None, 1)) or
            (re.fullmatch(r"0\.[345]\.\d+", version) and log.get("schema") == 2)):
        raise ValueError("Unsupported DiskTwin manifest schema")
    current = version.startswith("0.5.")
    if current and (log.get("capture_id") != root or "device" not in log or
                    log.get("kind") != ("device" if log.get("device") else "station") or
                    (not log["device"] and fixture is not None)):
        raise ValueError("Capture root or record kind mismatch")
    probes = log.get("probes")
    if not isinstance(probes, list) or (not probes and not log.get("interrupted") and not log.get("skipped")):
        raise ValueError("Missing probe records")
    streams = set()
    for record in probes:
        if not isinstance(record, dict) or not record.get("status"):
            raise ValueError("Invalid probe record")
        for key in ("stdout", "stderr"):
            name = record.get(key)
            length = record.get(key + "_bytes")
            if not isinstance(name, str) or not name or name in streams or name == "fixture.json":
                raise ValueError("Invalid or reused stream name")
            streams.add(name)
            if name not in sizes and record["status"] == "skipped" and length is None:
                continue
            if type(length) is not int or name not in sizes or sizes[name] != length:
                raise ValueError("Inconsistent probe output record")
    if current:
        validate_attempts(log, journal)
        code = log.get("code")
        if (type(code) is not int or code not in (0, 1, 130) or
                type(log.get("interrupted")) is not bool or (code == 130 and not log["interrupted"])
                or bool(code) != capture_failed(log)):
            raise ValueError("Invalid capture outcome")
    elif version.startswith("0.4.") and not log.get("interrupted"):
        if (not journal or [p for p in journal if p.get("attempt")] != probes or
                [p for p in journal if not p.get("attempt")] != log.get("skipped", [])):
            raise ValueError("Journal disagrees with manifest")
    if summary is not None:
        summary.update({k: log.get(k) for k in ("device", "model", "serial", "requested", "coverage",
                                               "capture_id", "interrupted", "warnings", "exclusions", "smart_passed")})
        summary.update(disktwin=version, payloads=len(seen), attempts=len(probes),
                       skipped=len(log.get("skipped", [])), retries=sum(r.get("attempt")==2 for r in probes),
                       nonzero=sum(r["status"]=="nonzero" for r in probes),
                       code=log.get("code", int(bool(log.get("interrupted")))))
    if log.get("device"):
        if (not isinstance(fixture, dict) or fixture.get("schema") != 1
                or fixture.get("media_included") is not False or fixture.get("media") != "zero-filled"
                or fixture.get("endpoint") != log.get("whole_device", log["device"])
                or any(fixture.get(k) != log.get(k) for k in ("serial", "model", "interrupted"))):
            raise ValueError("Missing or inconsistent fixture.json")
        consistency(log, fixture)
        if current:
            source = dict(log, warnings=[])
            for key in ("invalid_geometry", "health_conflict", "identity_conflict"):
                source.pop(key, None)
            initial = log["observed_identity"]
            if not isinstance(initial, dict) or set(initial) != {"serial", "model", "wwid"}:
                raise ValueError("Invalid identity observation")
            source.update(initial)
            derived = derive_fixture(evidence.get, source)
            if (derived != fixture or log.get("coverage") != derived["coverage"] or
                    log.get("smart_passed") is not derived["smart_passed"]):
                raise ValueError("Fixture disagrees with original geometry, identity or SMART evidence")
        good = {p["stdout"] for p in probes if p["status"] == "ok" and not p.get("identity_uncertain")}
        facts = observations(evidence.get, good) if not log.get("raid_endpoint") else observations({}.get, set())
        ready = readiness(fixture, facts)
        if version.startswith(("0.4.", "0.5.")) and (fixture.get("evidence") != facts
                or log.get("readiness") != ready or fixture.get("readiness") != ready):
            raise ValueError("Evidence disagrees with saved responses")
        if summary is not None:
            summary.update(readiness=ready, evidence=facts, geometry=fixture.get("geometry"),
                           pages=fixture.get("pages"), missing_namespaces=fixture.get("missing_namespaces"))
        if expected is None:
            notice("Evidence", ready)
            if facts["sas"]:
                notice("SAS", facts["sas"])
            notice("Device", log["device"], log.get("model"), log.get("serial") or log.get("wwid"))
            notice("Geometry", fixture.get("geometry"), "Coverage", fixture.get("coverage"))
    if expected is None:
        notice("Verified", len(seen), "payload files and", len(probes), "probe records.")
        for note in log.get("errors", []) + log.get("warnings", []):
            notice("Review:", note)
    return log["code"] if current else int(bool(log.get("interrupted")))


class DurabilityError(OSError):
    """The file is visible, but syncing the parent directory failed."""


def publish(temp, target):
    """Flush and publish without ever replacing an existing path."""
    with temp.open("rb") as f:
        if os.geteuid() == 0 and "SUDO_UID" in os.environ:
            try:
                os.fchown(f.fileno(), int(os.environ["SUDO_UID"]), -1)
            except (OSError, ValueError, OverflowError) as exc:
                notice("Keeping original file ownership:", exc)
        os.fsync(f.fileno())
    # Prefer atomic no-replace rename on filesystems without hard links (e.g. exFAT).
    import ctypes
    rename = getattr(ctypes.CDLL(None, use_errno=True), "renameat2", None)
    if rename is None or rename(-100, os.fsencode(temp), -100, os.fsencode(target), 1) != 0:
        os.link(temp, target)
    try:
        fd = os.open(target.parent, os.O_DIRECTORY | os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
    except OSError as exc:
        raise DurabilityError(f"{target} visible, directory sync unconfirmed: {exc}") from exc


def archive(folder, lane=None, records=None):
    """Compare both the tar stream and its contents before removing staging."""
    lane = lane or Schedule().lane("archive")
    records = [] if records is None else records
    target = folder.with_name(folder.name + ".tar.zst")
    expected = (folder / "manifest.json").read_bytes()
    with lane.s.packing, tempfile.TemporaryDirectory(dir=folder.parent, prefix=".pack-") as name:
        work = Path(name)
        raw = work / "input.tar"
        with tarfile.open(raw, "w", dereference=False) as tar:
            tar.add(folder, arcname=folder.name)
        sealed = digest(raw)
        candidate = convert(raw, work, True, lane, records)
        raw.unlink()
        plain = convert(candidate, work, False, lane, records)
        if digest(plain) != sealed:
            raise ValueError("Compressed content does not match the staged archive")
        validate(plain, expected)
        publish(candidate, target)
    try:
        shutil.rmtree(folder)
    except OSError as exc:
        notice("Archive saved. Could not remove all staging files:", exc)
    return target


def disk_of(base):
    if (base / "partition").exists():
        return base.parent
    if re.fullmatch(r"sg\d+|\d+:\d+:\d+:\d+", base.name):
        pair = children(base / "device/block")
        if len(pair) == 1:
            return pair[0].resolve()
    return base


def physical_key(disk):
    # Multipath endpoints with a standard logical-unit designator share a claim.
    wwid = read(disk / "wwid") or read(disk / "device/wwid")
    if re.fullmatch(r"(?i)(?:naa\.|eui\.|uuid\.)[a-f0-9-]{16,}", wwid) and not re.fullmatch(
            r"[0-]+", wwid.split(".", 1)[1]):
        return wwid.lower()
    if re.fullmatch(r"sg\d+|\d+:\d+:\d+:\d+", disk.name):
        return str((disk / "device").resolve())
    return str(disk)


def nvme_group(disk):
    """Match controller and virtual multipath namespace views of one subsystem."""
    for part in (disk, *disk.parents):
        if re.fullmatch(r"nvme\d+|nvme-subsys\d+", part.name):
            keys = {str(part)}
            nqn = read(part / "subsysnqn")
            if nqn:
                keys.add("nqn:" + nqn)
            if part.name.startswith("nvme-subsys"):
                keys.update(str(p.resolve(strict=True)) for p in children(part) if re.fullmatch(r"nvme\d+", p.name))
            return keys
    return set()


def controller_clock(disk):
    group = nvme_group(disk)
    return next((x for x in group if x.startswith("nqn:")), min(group, default=None))


def controller(disk):
    # Use the innermost PCI function. Unknown paths share a conservative queue.
    group = controller_clock(disk)
    if group:
        return group
    ids = re.findall(r"/([0-9a-f]{4}:[0-9a-f]{2}:[0-9a-f]{2}\.[0-7])(?=/|$)", str(disk) + "/")
    return ids[-1] if ids else "unknown"


def owners(path):
    """Identify backing devices or a positively identified memory/network filesystem."""
    dev = path.stat().st_dev
    number = f"{os.major(dev)}:{os.minor(dev)}"
    mount = SYS / "dev/block" / number
    if mount.exists():
        return [mount.resolve(strict=True)]
    for line in read(Path("/proc/self/mountinfo")).splitlines():
        before, _, after = line.partition(" - ")
        fields, info = before.split(), after.split()
        if len(fields) < 5 or fields[2] != number or len(info) < 2:
            continue
        if info[0] in ("tmpfs", "ramfs", "rootfs", "nfs", "nfs4", "cifs", "9p", "virtiofs"):
            return []
        if info[0] == "btrfs":
            devices = [read(q / "dev") for fs in children(SYS / "fs/btrfs")
                       for q in children(fs / "devices")]
            if devices and all(n and (SYS / "dev/block" / n).exists() for n in devices):
                return [(SYS / "dev/block" / n).resolve(strict=True) for n in devices]
        if info[0] in ("fuseblk", "fuse.exfat") and info[1].startswith("/dev/"):
            return [identify(Path(info[1]))[1]]
    raise ValueError(f"Cannot resolve backing storage for {path}. Use -o on separate station storage.")


def backing(base, seen=None):
    seen = set() if seen is None else seen
    base = disk_of(base.resolve(strict=True))
    if base in seen:
        return seen
    seen.add(base)
    slaves = base / "slaves"
    if slaves.is_dir():
        for entry in slaves.iterdir():
            backing(entry, seen)
    if (base / "loop").is_dir():
        source = Path(read(base / "loop/backing_file"))
        if not source.is_absolute():
            raise ValueError("Unresolved loop backing file")
        for entry in owners(source):
            backing(entry, seen)
    return seen


def check_destination(base, output):
    parent = output.resolve()
    while not parent.exists() and parent != parent.parent:
        parent = parent.parent
    destinations = {disk for d in owners(parent) for disk in backing(d)}
    if not destinations:
        return
    origin = backing(base)
    for disk in list(origin):
        for peer in children(disk / "device/block"):
            backing(peer, origin)
    groups = {key for d in origin for key in nvme_group(d)}
    if any(groups & nvme_group(d) for d in destinations):
        raise ValueError("Output shares the selected NVMe subsystem.")
    if origin & destinations or set(map(physical_key, origin)) & set(map(physical_key, destinations)):
        raise ValueError("Output is on a selected drive. Use -o on separate station storage.")


TRANSPORT_CLASSES = ("scsi_host", "sas_device", "sas_end_device", "sas_phy", "sas_port",
                     "fc_host", "fc_remote_ports", "fc_transport", "ata_link", "ata_port")


class PeerLost(Exception):
    """Only the optional alternate interface disappeared."""


class Batch:
    """Share host discovery only. A cached result is always copied into each archive."""
    def __init__(self, work, schedule):
        self.work = work
        self.schedule = schedule
        self.host = schedule.lane("host")
        self.pool = ThreadPoolExecutor(1)
        self.futures = {}
        self.lock = threading.Lock()
        self.aliases = [(p, Path(os.path.realpath(p))) for group in ("by-id", "by-path")
                        for p in children(DEV / "disk" / group)]
        self.transport = [(cls, entry, Path(os.path.realpath(entry / "device")))
                          for cls in TRANSPORT_CLASSES for entry in children(SYS / "class" / cls)]

    def shared(self, label, argv):
        def collect_once():
            records = []
            self.host.call(self.work, label, argv, records)
            return records

        with self.lock:
            if label not in self.futures:
                self.futures[label] = self.pool.submit(collect_once)
            return self.futures[label]

    def copy(self, future, folder, probes):
        for entry in future.result():
            for key in ("stdout", "stderr"):
                if key not in entry:
                    continue
                path = folder / entry[key]
                path.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(self.work / entry[key], path)
            probes.append(dict(entry, shared=True))


def capture(path, output, timeout, *, linux_only=False, smart_type=None, diagnostics=False,
            selected=None, batch=None, result=None, route="device"):
    """Capture one target. A batch supplies its immutable selection and shared host queue."""
    original = identify(path) if path else None
    node, base, key = original or (None, None, None)
    if selected and selected != original:
        raise ValueError("Device changed after selection. Select it again.")
    if node:
        check_destination(base, output)
    output.mkdir(parents=True, exist_ok=True)
    if batch is None:
        with tempfile.TemporaryDirectory(dir=output) as work:
            batch = Batch(Path(work), Schedule(timeout))
            with batch.pool:
                return capture(path, output, timeout, linux_only=linux_only, smart_type=smart_type,
                               diagnostics=diagnostics, selected=original, batch=batch, result=result, route=route)

    name = re.sub(r"[^a-zA-Z0-9.-]+", "_", node.name)[:48] if node else "station"
    prefix = datetime.now().strftime("%Y%m%d-%H%M%S_") + name + "_"
    folder = Path(tempfile.mkdtemp(prefix=prefix, dir=output.resolve()))
    event(name, "START", path or "station", "· staging", folder)
    receipt = result if result is not None else {}
    receipt.update(staging=str(folder), packaging=[], route=route)
    lane = batch.schedule.lane(route, controller_clock(disk_of(base)) if base else None)
    lane.target = name
    log = dict(disktwin=VERSION, schema=2, kind="device" if node else "station", capture_id=folder.name, started=timestamp(), kernel=os.uname().release,
               python=sys.version, requested=str(path) if path else None, route=route,
               device=str(node) if node else None, sysfs=str(base) if base else None,
               identity=key, timeout=timeout, gap=batch.schedule.gap, probes=[], errors=[], warnings=[],
               linux_only=linux_only, smart_type=smart_type, diagnostics=diagnostics, exclusions=[])
    peers, versions, last = {}, {}, {}
    records = log["probes"]

    def check(peer=None):
        try:
            if path and identify(path) != original:
                raise ValueError("device identity changed")
        except (OSError, RuntimeError, ValueError) as exc:
            raise InterruptedError(f"Lost {path}: {exc}") from exc
        if peer:
            try:
                if identify(peer) != peers[peer]:
                    raise ValueError("associated device changed")
            except (OSError, RuntimeError, ValueError) as exc:
                raise PeerLost(f"Lost {peer}: {exc}") from exc
        if lane.route in batch.schedule.hold and base:
            for part in (base, *base.parents):
                if re.fullmatch(r"host\d+", part.name):
                    state = read(SYS / "class/scsi_host" / part.name / "state")
                    if state and state != "running":
                        batch.schedule.stuck.add(route)
                        raise InterruptedError(f"Host still recovering ({state})")

    def run(label, *argv, alternate=False):
        if label in last:
            return last[label][1]
        tool = argv[0]
        peer = next((arg for arg in argv if arg in peers), None)
        before = len(records)
        try:
            if label == "linux/lsblk-help" or label.startswith("versions/"):
                batch.copy(batch.shared(label, argv), folder, records)
                record = records[-1]
                event(name, "SHARED", label, record["status"])
            else:
                try:
                    record = lane.call(folder, label, argv, records, lambda: check(peer),
                                       attempts=1 if alternate else 2)
                except PeerLost as exc:
                    log["warnings"].append(f"{label}: {exc}")
                    # Never issue an alternate command to the replacement endpoint.
                    if len(records) == before or records[-1]["stdout"].startswith("attempts/"):
                        records.append(dict(label=label, attempt=0, status="skipped", error=str(exc),
                                            argv=list(map(str, argv)), selected=False, queued_seconds=0,
                                            stdout=label + ".out", stderr=label + ".err"))
                    record = records[-1]
                if record["status"] != "missing" and tool not in versions and not os.path.isabs(tool):
                    flag = {"nvme": "version", "hdparm": "-V"}.get(tool, "--version")
                    versions[tool] = batch.shared("versions/" + tool, [tool, flag])
            if record["status"] == "timeout":
                event(name, "EXHAUSTED", label, "timeout budget used. Continuing independent probes.")
            # Preserve raw failed streams without feeding them into later requests.
            value = folder / (record["stdout"] if usable(record) else ".unselected")
            last[label] = ("uncertain" if record.get("identity_uncertain") else record["status"], value)
            return value
        finally:
            with (folder / "attempts.jsonl").open("a", encoding="utf-8") as journal:
                for row in records[before:]:
                    journal.write(json.dumps(row) + "\n")

    run.status = lambda label: last.get(label, (None,))[0]
    run.can_alternate = lambda label: sum(p["label"] == label for p in records) == 1
    run.progress = lambda *a: batch.schedule.progress(name, *a)
    run.batch = batch
    code = 0
    try:
        if node:
            collect(node, base, folder, log, run, peers)
        else:
            station(folder, log, run)
        for tool in versions:
            if "versions/" + tool not in last:
                run("versions/" + tool, tool, "--version")
        check()
    except (KeyboardInterrupt, Exception) as exc:
        log["errors"].append(f"{type(exc).__name__}: {exc}")
        code = 130 if isinstance(exc, KeyboardInterrupt) or batch.schedule.cancel.is_set() else 1
    log.update(finished=timestamp(), interrupted=bool(code))
    if any(r.get("unsettled") for r in records):
        receipt["error"] = "A helper may still be writing. Staging retained unsealed."
        notice(receipt["error"], folder)
        return code or 1
    if node:
        fixture = make_fixture(folder, log)
        if not linux_only and log["smart_passed"] is None:
            log["warnings"].append("No confirmed SMART health status. Review raw reports.")
        if log["coverage"]["identity"] != "observed":
            log["warnings"].append("Identity missing or conflicting. Confirm before replay.")
        receipt.update(coverage=log["coverage"], smart_passed=log["smart_passed"],
                       serial=log.get("serial"), model=log.get("model"))
    failed = [p for p in records if p.get("status") != "ok"]
    exhausted = [p["label"] for p in failed if p["status"] == "timeout" and p["attempt"] == 2]
    if exhausted:
        log["warnings"].append("Timed out twice: " + ", ".join(exhausted))
    missing = sorted({p["argv"][0] for p in failed if p["status"] == "missing"})
    if missing:
        log["warnings"].append("Missing tools: " + ", ".join(missing))
    if capture_failed(log):
        code = code or 1
    for msg in log["warnings"] + log["errors"]:
        event(name, "REVIEW", msg)
    for msg in log["exclusions"]:
        event(name, "EXCLUDE", msg)
    if node:
        event(name, "SUMMARY", log["readiness"])
        if fixture:
            event(name, "IDENTITY", log.get("model"), log.get("serial") or log.get("wwid") or "unknown",
                  "· geometry", fixture.get("geometry"), "· coverage", log["coverage"])
            for family, item in fixture["pages"].items():
                event(name, "PAGES", family, f"{item['valid']}/{item['expected']} framed",
                      "· gaps", item["gaps"] or "none")
            if fixture["missing_namespaces"]:
                event(name, "REVIEW", "Missing namespace replies", fixture["missing_namespaces"])
            facts = fixture["evidence"]
            if facts["sas"]:
                event(name, "SAS", facts["sas"])
            if facts.get("nvme_controller_health"):
                event(name, "NVME", facts["nvme_controller_health"])
    log["code"] = code
    log["skipped"] = [p for p in records if p.get("attempt") == 0]
    log["probes"] = [p for p in records if p.get("attempt") != 0]
    log["helpers"] = {p["tool"]: p["argv"][0] if p["attempt"] else None
                      for p in records if "tool" in p}
    log["files"] = {str(p.relative_to(folder)): digest(p) for p in sorted(folder.rglob("*"))
                    if p.is_file() and not p.is_symlink()}
    (folder / "manifest.json").write_text(json.dumps(log, indent=2) + "\n", encoding="utf-8")
    receipt.update(attempts=len(log["probes"]), skipped=len(log["skipped"]), retries=sum(p["attempt"] == 2 for p in records),
                   nonzero=sum(p["status"] == "nonzero" for p in failed), warnings=log["warnings"], errors=log["errors"],
                   slowest=max(records, key=lambda p: p.get("seconds", 0), default={}).get("label"),
                   slowest_seconds=max((r.get("seconds", 0) for r in records), default=0),
                   exclusions=log["exclusions"],
                   cooldown_seconds=sum(r.get("cooldown_seconds", 0) for r in records if not r.get("shared")),
                   execution_seconds=sum(r.get("seconds", 0) for r in records if not r.get("shared")),
                   waiting_seconds=sum(r["queued_seconds"] for r in records if not r.get("shared")))
    if node:
        check_destination(base, output)
    try:
        target = archive(folder, lane, receipt["packaging"])
    except DurabilityError:
        target = folder.with_name(folder.name + ".tar.zst")
        receipt.update(archive=str(target), basename=target.name, capture_id=folder.name,
                       integrity="sync uncertain", archive_bytes=target.stat().st_size,
                       sha256=digest(target), readiness=log.get("readiness"))
        raise
    receipt.pop("staging")
    receipt.update(archive=str(target), integrity="verified", basename=target.name, capture_id=folder.name,
                   archive_bytes=target.stat().st_size, sha256=digest(target), readiness=log.get("readiness"))
    event(name, "VERIFIED", receipt["attempts"], "attempts,", receipt["skipped"], "skipped,",
          receipt["nonzero"], "nonzero ·", receipt["archive_bytes"], "B ·", target,
          "· SHA-256", receipt["sha256"])
    if result is None:
        output_line(target)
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
manufacturer product idVendor idProduct bcdDevice speed busnum devpath
physical_slot pci_bus link_power_management_policy negotiated_linkrate
minimum_linkrate maximum_linkrate phy_identifier device_type enclosure_identifier
bay_identifier port_identifier port_name node_name port_state port_type port_id
fabric_name supported_speeds supported_classes target_id proc_name unique_id
can_queue sg_tablesize cmd_per_lun active_mode supported_modes
device_id subsystem_vendor subsystem_device class revision""".split()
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
    for name in sorted(set(fields)):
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
    if base != disk:
        log["whole_device"] = str(block) if block else None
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
    log["aliases"] = [str(p) for p, target in run.batch.aliases
                      if target in (node, *peers) and Path(os.path.realpath(p)) == target]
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
    for part in children(kdisk):
        if (part / "partition").is_file():
            snapshot(part, BLOCK_ATTRS, root / "partitions" / part.name, log)
    # Restrict class traversal to the selected transport path. Never read
    # arbitrary debug attributes, raw configuration space or arbitrary links.
    for component in children(device):
        if component.name.startswith("enclosure_device:"):
            snapshot(component, ("slot", "status", "type", "id", "fault", "locate"),
                     root / "enclosure" / component.name, log)
    for cls, entry, parent in run.batch.transport:
        if parent == device or parent in device.parents:
            if Path(os.path.realpath(entry / "device")) == parent:
                snapshot(entry, DEVICE_ATTRS, root / cls / entry.name, log)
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
        getters = ("getsize64 getss getpbsz getsz getro getiomin getioopt getalignoff "
                   "getmaxsect getbsz getra getdiscardzeroes").split()
        run("linux/geometry", "blockdev", "-v", *("--" + x for x in getters), block)
        if run.status("linux/geometry") == "nonzero":
            for getter in getters:
                run("linux/" + getter, "blockdev", "--" + getter, block)
        if (not log["linux_only"] and not log["smart_type"]
                and SYS / "devices/virtual/block" not in kdisk.parents
                and read(kdisk / "queue/zoned") in ("host-aware", "host-managed")):
            run("linux/zones", "blkzone", "report", block)
            run("linux/zone-capacity", "blkzone", "capacity", block)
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


def ata(target, sg, options, report, run, member=False):
    event(target, "Recording ATA identification, transactions and available logs")
    run("ata/transactions", "smartctl", *options, "-r", "ataioctl,2", "-x", "-a", target)
    run("ata/identify", "smartctl", *options, "--identify=wb", target)
    if not member and not options:
        run("ata/words", "hdparm", "--Istdout", target)
        run("ata/details", "hdparm", "-I", target)
        run("ata/identify-raw", "sg_sat_identify", "--readonly", "--raw", sg)
    directory = run("ata/directory", "smartctl", *options, "-l", "directory", target)
    # smartctl's decoded reports only show recent entries. Save every sector
    # of the advertised standard logs too. Host/vendor storage, internal
    # firmware dumps and NCQ error recovery state are not health histories.
    rows = re.findall(r"(?mi)^[ \t]*0x([0-9a-f]{2})(?:[ \t]*-[ \t]*(?:0x)?([0-9a-f]{2}))?"
                      r"[ \t]+((?:GPL|SL)(?:,[ \t]*(?:GPL|SL))?)[ \t]+(R/O|R/W)[ \t]+(\d{1,5})\b",
                      read(directory) + "\n" + report)
    done = set()
    for first, last, methods, access, count in rows:
        for page in range(int(first, 16), int(last or first, 16) + 1):
            if (not int(count) or page >= 0x80 or page in (0x10, 0x24, 0x25)
                    or (access.upper() != "R/O" and page != 9)):
                continue
            for method in methods.split(","):
                name = "gplog" if method.strip().upper() == "GPL" else "smartlog"
                if (name, page) in done:
                    continue
                done.add((name, page))
                label = f"ata/{name}-{page:02x}"
                run(label, "smartctl", *options, "-l", f"{name},0x{page:02x},0-max", target)
                if name == "gplog" and page in (3, 7, 12):
                    key, entries = {3: ("xerror", 4), 7: ("xselftest", 19), 12: ("defects", 32)}[page]
                    total = entries * int(count) - (1 if page == 12 else 0)
                    run("ata/" + key, "smartctl", *options, "-l", f"{key},{total}", target)


def framed(data, page, sub=None):
    if not data or len(data) < 4 or len(data) != 4 + int.from_bytes(data[2:4], "big"):
        return False
    if sub is None:
        return data[1] == page
    return data[0] & 63 == page and data[1] == sub and (not sub or bool(data[0] & 64))


def directory(data, subpage, logs):
    if framed(data, 0, subpage if logs else None) and not (subpage == 255 and len(data) % 2):
        return data[4:]
    return b""


def directory_bytes(path, subpage, *, logs=False):
    try:
        return directory(path.read_bytes(), subpage, logs)
    except OSError:
        return b""


def page_coverage(get, probes):
    """Count only eligible pages in usable directories. Never guess support."""
    status = {p["stdout"]: p["status"] for p in probes if p.get("stdout") and not p.get("identity_uncertain")}

    def ok(name):
        return get(name) if status.get(name) == "ok" else None

    vpd = directory(ok("scsi/vpd-00.out"), 0, False)
    main = directory(ok("scsi/log-00-00.out"), 0, True)
    pairs = directory(ok("scsi/log-00-ff.out"), 255, True)
    result = {}
    logs = {(p, 0) for p in main} | set(zip(pairs[::2], pairs[1::2]))
    for family, items in (("vpd", {(p, None) for p in vpd if 0 < p < 0xc0}),
                          ("log", {(p, sub) for p, sub in logs if 0 < p < 0x30 and p != 15})):
        if not items:
            continue
        gaps = {}
        for page, sub in sorted(items):
            key = f"{page:02x}" + ("" if sub is None else f"-{sub:02x}")
            name = f"scsi/{family}-{key}.out"
            if not framed(ok(name), page, sub):
                gaps[key] = "malformed" if status.get(name) == "ok" else status.get(name, "unavailable")
        result[family] = dict(expected=len(items), valid=len(items)-len(gaps), gaps=gaps)
    return result


def group_items(run, name, items):
    tick = getattr(run, "progress", lambda *args: None)
    try:
        for i, item in enumerate(items):
            tick(name, i, len(items))
            yield item
    finally:
        tick()


def read_page(run, label, sg, page, sub, log):
    vpd = sub is None
    args = ("sg_vpd", f"--page=0x{page:02x}") if vpd else (
        "sg_logs", "--readonly", f"--page=0x{page:x},0x{sub:x}")
    # sg3_utils 1.48 can return just a parameter for a single -r on LOG SENSE.
    raw = run(label, *args, *(["--raw"] if vpd else ["--raw", "--raw"]), sg)
    if run.status(label) != "ok":
        return
    if not raw.is_file() or not framed(raw.read_bytes(), page, sub):
        log["warnings"].append("Incomplete binary reply for " + label)
        if getattr(run, "can_alternate", lambda _: False)(label):
            run(label + "-hex", *args, "-HHH", sg, alternate=True)
        return
    if vpd:
        run(label + "-decoded", *args, "--long", "--raw", "--inhex=" + str(raw))
    else:
        run(label + "-decoded", "sg_logs", "--raw", "--in=" + str(raw))


def scsi(sg, target, run, log):
    event(target, "Recording SCSI inquiry, capacity, mode pages and log pages")
    inquiry = run("scsi/inquiry-raw", "sg_inq", "--only", "--raw", sg)
    if (sg != target and run.status("scsi/inquiry-raw") in ("ok", "nonzero", "error")
            and (not inquiry.exists() or not inquiry.stat().st_size)
            and getattr(run, "can_alternate", lambda _: False)("scsi/inquiry-raw")):
        # A generic node can exist but reject SG_IO. Keep its error too.
        sg = target
        run("scsi/inquiry-raw-block", "sg_inq", "--only", "--raw", sg, alternate=True)
    for label, query in (
        ("inquiry", "sg_inq --long"),
        ("capacity", "sg_readcap --readonly"),
        ("capacity-10", "sg_readcap --readonly --raw"),
        ("capacity-16", "sg_readcap --readonly --16 --raw"),
        ("capacity-long", "sg_readcap --readonly --16"),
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
    pages = set(directory_bytes(vpd, 0)) if run.status("scsi/vpd-00") == "ok" else set()
    if not pages:
        log["exclusions"].append("No usable VPD directory. Avoiding a blind all-pages read.")
    for page in sorted(p for p in pages if p >= 0xc0):
        log["exclusions"].append(f"Vendor VPD {page:#x} has no verified format.")
    for page in group_items(run, "VPD", sorted(p for p in pages if 0 < p < 0xc0)):
        read_page(run, f"scsi/vpd-{page:02x}", sg, page, None, log)
    plain = run("scsi/log-00-00", "sg_logs", "--readonly", "--page=0", "--raw", sg)
    subs = run("scsi/log-00-ff", "sg_logs", "--readonly", "--page=0,0xff", "--raw", sg)
    pairs = directory_bytes(subs, 255, logs=True) if run.status("scsi/log-00-ff") == "ok" else b""
    main = directory_bytes(plain, 0, logs=True) if run.status("scsi/log-00-00") == "ok" else b""
    logs = {(p, 0) for p in main}
    logs.update(zip(pairs[::2], pairs[1::2]))
    if not logs:
        log["exclusions"].append("No usable log directory. Page coverage unknown.")
    for page, sub in sorted(logs):
        if page == 0x0f or page >= 0x30:
            log["exclusions"].append(f"Private or vendor log {page:#x},{sub:#x}")
    eligible = sorted((p, sub) for p, sub in logs if 0 < p < 0x30 and p != 15)
    for page, sub in group_items(run, "logs", eligible):
        read_page(run, f"scsi/log-{page:02x}-{sub:02x}", sg, page, sub, log)


def diagnostic_logs(device, ctrl, run, log):
    """Read existing NVMe records only. Never generate telemetry or change PEL context."""
    lpa = ctrl.get("lpa")
    if type(lpa) is not int:
        return
    for lid, bit, name in ((7, 8, "host-telemetry"), (8, 8, "controller-telemetry"),
                           (13, 16, "persistent-events")):
        if not lpa & bit:
            continue

        def fetch(label, offset=0, length=512):
            key = "nvme/" + name + "-" + label
            path = run(key, "nvme", "get-log", device, f"--log-id={lid}",
                       f"--log-len={length}", f"--lpo={offset}", "--lsp=0", "--rae", "--raw-binary")
            if run.status(key) == "ok" and path.exists() and path.stat().st_size == length:
                return path
            return None

        first = fetch("header")
        if not first:
            if log["diagnostics"]:
                log["warnings"].append(name + " header unavailable. No new log or context requested.")
            continue
        header = first.read_bytes()
        if header[0] != lid:
            log["warnings"].append("Unexpected log identifier for " + name)
            continue
        if not log["diagnostics"] or (lid == 8 and header[382] != 1):
            log.setdefault("exclusions", []).append(name + " body disabled or unavailable.")
            continue
        if lid == 13:
            length = int.from_bytes(header[8:16], "little")
            maximum = (positive(ctrl.get("pels")) or 0) * 65536
            if not 512 <= length <= maximum or length % 4 or int.from_bytes(header[18:20], "little") != 512:
                log["warnings"].append("Inconsistent persistent event log size. Kept header only.")
                continue
        else:
            last = [int.from_bytes(header[i:i+2], "little") for i in (8, 10, 12)]
            if lpa & 64:
                last.append(int.from_bytes(header[16:20], "little"))
            present = [n for n in last if n]
            if present != sorted(present) or 0xffffffff in last or (len(last) == 4 and last[3] and not any(last[:3])):
                log["warnings"].append(f"Inconsistent {name} data area boundaries. Kept header only.")
                continue
            length = (1 + max(last)) * 512
        if length <= 512:
            continue
        if not lpa & 4:
            log["warnings"].append("No extended log offsets advertised for " + name)
            continue
        # Explicit diagnostics can take much longer than the default metadata pass.
        if 3 * length > shutil.disk_usage(first.parent).free:
            log["warnings"].append(f"{name} has {length} bytes. Insufficient space for staging and verification.")
            continue
        for offset in group_items(run, name, range(512, length, 1024 * 1024)):
            if not fetch(f"{offset:012x}", offset, min(1024 * 1024, length - offset)):
                log["warnings"].append(f"Incomplete {name} at offset {offset}")
                break
        else:
            final = fetch("recheck")
            if not final or final.read_bytes() != header:
                log["warnings"].append(name + " changed or could not be confirmed after collection.")


def nvme(target, base, run, peers, log):
    event(target, "Recording NVMe controller, namespace and health data")
    controller = next((p for p in peers if re.fullmatch(r"nvme\d+", p.name)), target)
    raw = {}

    def query(name, *options, suffix=""):
        label = "nvme/" + name + suffix
        device = target
        if name in ("supported-log-pages", "sanitize-log", "effects-log", "list-ctrl",
                    "id-uuid", "id-nvmset", "fid-support-effects-log", "mi-cmd-support-effects-log"):
            device = controller
        # Retain asynchronous events on native binary log reads. Named JSON
        # commands have their own event behaviour on some utility versions.
        if name in ("smart-log", "fw-log") or (name == "error-log" and options):
            lid, length = {"smart-log": (2, 512), "fw-log": (3, 512),
                           "error-log": (1, 64 * int(options[1]) if name == "error-log" else 0)}[name]
            nsid = options[1] if name == "smart-log" and options else "0xffffffff"
            raw[name] = run(label + "-raw", "nvme", "get-log", device, f"--log-id={lid}",
                            f"--log-len={length}", "-n", nsid, "--rae", "--raw-binary")
        elif name != "list-ns":  # nvme-cli 2.3 and 2.13 reject binary lists
            raw[name] = run(label + "-raw", "nvme", name, device, *options, "-o", "binary")
        result = json_object(run(label, "nvme", name, device, *options, "-o", "json"))
        if name != "list-ns" and run.status(label+"-raw") == "ok":
            size = {"id-ctrl": 4096, "id-ns": 4096, "smart-log": 512,
                    "fw-log": 512, "supported-log-pages": 1024}.get(name)
            if size and (not raw[name].is_file() or raw[name].stat().st_size != size):
                log["warnings"].append(f"Incomplete {label} binary reply, expected {size} bytes.")
        return result

    def namespace_ids(allocated=False):
        ids = set()
        cursor = 0
        while True:
            options = ["--all"] if allocated else []
            suffix = "-allocated" if allocated else ""
            if cursor:
                options += ["-n", str(cursor)]
                suffix += f"-after-{cursor}"
            listed = query("list-ns", *options, suffix=suffix).get("nsid_list")
            if not isinstance(listed, list):
                break
            for item in listed:
                ns = positive(item.get("nsid") if isinstance(item, dict) else item)
                if ns and cursor < ns < 0xffffffff:
                    ids.add(ns)
            if len(listed) != 1024 or max(ids, default=0) <= cursor:
                break
            cursor = max(ids)
        return ids

    # ELPE is zero based. Record volatile error history before optional probes.
    ctrl = query("id-ctrl")
    def field(name):
        value = ctrl.get(name)
        return value if type(value) is int and value > 0 else 0

    def feature(fid, *args, suffix=""):
        label = f"nvme/feature-{fid:02x}" + suffix
        cmd = ("nvme", "get-feature", target, "-f", str(fid), *args, "-H")
        run(label, *cmd)
        if field("oncs") & 16 and run.status(label) == "ok":
            for sel, name in ((3, "supported"), (1, "default"), (2, "saved")):
                run(label + "-" + name, *cmd, f"--sel={sel}")

    elpe = ctrl.get("elpe")
    count = ["-e", str(elpe + 1)] if type(elpe) is int and 0 <= elpe <= 255 else []
    query("error-log", *count)
    query("smart-log")
    disk = base.parent if (base / "partition").exists() else base
    if re.fullmatch(r"nvme\d+", target.name):
        ids = namespace_ids()
        ids.update(positive(read(p / "nsid")) for p in children(disk) if p.name.startswith("nvme"))
        namespaces = [str(n) for n in sorted(n for n in ids if n and n < 0xffffffff)]
        if field("oacs") & 8 and field("ver") >= 0x10200:
            for ns in sorted(namespace_ids(True) - ids):
                # Identify allocated but inactive namespaces. Never attach them.
                query("id-ns", "-n", str(ns), "--force", suffix=f"-inactive-{ns}")
    else:
        # Namespace device numbering need not equal the on-device NSID.
        info = read(run("nvme/get-ns-id", "nvme", "get-ns-id", target))
        match = re.search(r'(?:namespace-id|"nsid")\s*:\s*(\d+)', info, re.I)
        kernel = positive(read(disk / "nsid"))
        reported = positive(match[1]) if match else None
        nsid = kernel or reported
        if ((kernel and reported and kernel != reported) or not nsid or nsid >= 0xffffffff):
            log["namespace_conflict"] = True
            log["warnings"].append(f"Unresolved namespace ID (Linux {kernel}, tool {reported}). "
                                   "Skipping namespace-specific reads.")
            return
        namespaces = [str(nsid)] if nsid else []
    log["namespace_ids"] = namespaces
    groups = set()
    command_sets = set()
    bad_csi = False
    for ns in group_items(run, "NSID", namespaces):
        args = ["-n", ns] if re.fullmatch(r"[0-9]{1,10}", ns) else []
        suffix = "-" + ns if args else ""
        details = query("id-ns", *args, suffix=suffix)
        descriptors = query("ns-descs", *args, suffix=suffix).get("ns-descs")
        for item in descriptors if isinstance(descriptors, list) else []:
            csi = str(item.get("csi")) if isinstance(item, dict) else ""
            if not isinstance(item, dict) or "csi" not in item:
                continue
            if re.fullmatch(r"0[xX][0-9a-fA-F]{1,2}|[0-9]{1,3}", csi):
                value = int(csi, 16 if csi.lower().startswith("0x") else 10)
                if value <= 255:
                    command_sets.add(value)
                    continue
            bad_csi = True
            log["warnings"].append("Unrecognised command set for namespace " + ns)
        if args:
            feature(5, *args, suffix=suffix)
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
    if field("cmic") & 2:
        query("list-ctrl")
    if field("ctratt") & 512:
        query("id-uuid")
    if field("ctratt") & 4:
        query("id-nvmset")
    if type(ctrl.get("ver")) is not int or field("ver") >= 0x20000 or field("lpa") & 32:
        query("supported-log-pages")
        directory = raw["supported-log-pages"]
        if run.status("nvme/supported-log-pages-raw") == "ok" and directory.stat().st_size == 1024:
            pages = directory.read_bytes()
            for lid, name in ((18, "fid-support-effects-log"), (19, "mi-cmd-support-effects-log")):
                if pages[lid * 4] & 1:
                    query(name)
            if pages[0xc0 * 4] & 1:
                log.setdefault("exclusions", []).append("NVMe vendor C0 lacks a verified device-specific format.")
    for csi in sorted(command_sets or (set() if bad_csi else {0})):
        query("effects-log", f"--csi={csi}", suffix=("-" + str(csi)) if csi else "")
    if ctrl.get("sanicap"):
        query("sanitize-log", "--rae")
    diagnostic_logs(controller, ctrl, run, log)
    features = [1, 2, 4, 6, 7, 8, 9, 10, 11]
    for fid, enabled in ((12, field("apsta") & 1), (14, field("oncs") & 64),
                         (15, field("kas")), (16, field("hctma") & 1), (17, field("ctratt") & 2)):
        if enabled:
            features.append(fid)
    for fid in features:
        feature(fid)


def collect(node, base, folder, log, run, peers):
    log["character"] = stat.S_ISCHR(node.stat().st_mode)
    log.update(model="", serial="", wwid="")
    try:
        event(node, "Recording Linux identity, geometry and transport")
        block, generic, props = linux(node, base, folder, log, run, peers)
    except InterruptedError:
        raise
    except (OSError, RuntimeError, ValueError) as exc:
        log["errors"].append(f"Linux metadata: {exc}")
        block, generic, props = None, None, {}
    if str(disk_of(base)).startswith(str(SYS / "devices/virtual/block") + "/"):
        log["exclusions"].append("Virtual block device. No automatic pass-through.")
        return
    if log["linux_only"]:
        log["exclusions"].append("Protocol queries disabled by --linux-only.")
        return
    if (base / "partition").is_file():
        log["whole_device"] = str(block) if block else None
        if not block:
            log["exclusions"].append("Parent unavailable. No protocol commands sent to a partition.")
            return
    target = block or node
    sg = generic or (node if log["character"] else target)
    is_nvme = target.name.startswith("nvme")
    mode = log["smart_type"]
    member = bool(mode and mode.startswith(("megaraid,", "cciss,")))
    options = ["-d", mode] if mode else []
    if not member and not is_nvme:
        pdt = read(disk_of(base) / "device/type")
        if (pdt or log["character"]) and pdt not in ("0", "14", "20"):
            log["exclusions"].append(f"Unconfirmed direct-access device (SCSI type {pdt or 'unknown'}).")
            return
    if member:
        log["raid_endpoint"] = {k: log[k] for k in ("serial", "model", "wwid")}
        log.update(model="", serial="", wwid="")
        target = sg = node
    usb = props.get("ID_BUS") == "usb" or any(re.fullmatch(r"usb\d+", p.name) for p in base.parents)
    if usb and not mode:
        # Ask smartmontools for its matched backend. Never try SAT lengths blindly.
        detected = read(run("smart/detect", "smartctl", "-d", "test", target))
        opened = re.findall(r"(?im)device of type '([^']+)'[^\r\n]*\bopened\s*$", detected)
        if len(set(opened)) == 1 and opened[0].lower() in ("sat", "sat,12", "sat,16"):
            mode = opened[0].lower()
            options = ["-d", mode]
        else:
            log["exclusions"].append("Unqualified USB bridge. Only standard inquiry and Linux metadata. "
                                     "Use --smart-type only with a confirmed backend.")
            run("scsi/inquiry-raw", "sg_inq", "--only", "--raw", sg)
            return
    if is_nvme:
        try:
            nvme(target, base, run, peers, log)
        except InterruptedError:
            raise
        except (ValueError, TypeError, OSError, OverflowError, RecursionError) as exc:
            log["errors"].append(f"NVMe metadata: {exc}")
    if log.get("namespace_conflict"):
        return
    event(target, "Recording SMART reports")
    extended = run("smart/extended", "smartctl", *options, "-x", target)
    basic = run("smart/basic", "smartctl", *options, "-a", target)
    # Preserve the exact primary DiskTest request separately from extended JSON.
    run("smart/basic-json", "smartctl", "-a", "-j", *options, target)
    report = read(extended) + "\n" + read(basic)
    for field, pattern in (("serial", "Serial Number"), ("model", "Device Model|Model Number|Product")):
        match = re.search(rf"(?im)^(?:{pattern}):[ \t]*(.+)$", report)
        if match and not log[field]:
            log[field] = match[1].strip()
    if is_nvme:
        run("smart/json", "smartctl", "-x", "--json=ov", target)
        run("nvme/transactions", "smartctl", "-r", "nvmeioctl,2", "-x", target)
        return
    if sg != target and not mode and not usb:
        report += "\n" + read(run("smart/generic", "smartctl", "-x", sg))
    vendor = read(folder / "linux/sysfs/device/vendor") if not member else ""
    is_scsi = bool(log.get("hctl") or generic or re.match(r"(sd[a-z]+|sg\d+)$", sg.name))
    is_ata = ((not member and (vendor == "ATA" or props.get("ID_ATA") == "1" or target.name.startswith("hd")))
              or re.search(r"(?im)^(?:Device Model|ATA Version is|SATA Version is|ATA Standard is):", report))
    if mode == "scsi":
        is_ata = False
    elif mode and mode.startswith("sat"):
        is_ata = True
    log["smart_backend"] = options[-1] if options else "auto"
    run("smart/json", "smartctl", *options, "-x", "--json=ov", target)
    if is_ata:
        ata(target, sg, options, report, run, member)
    if member and not is_ata:
        run("scsi/transactions", "smartctl", *options, "-r", "scsiioctl,4", "-x", node)
    elif is_scsi and not member and (not usb or mode == "scsi"):
        run("scsi/transactions", "smartctl", "-d", "scsi", "-r", "scsiioctl,4", "-x", sg)
        scsi(sg, target, run, log)
    if re.search(r"\b(?:seagate|ST\d{3,})", vendor + " " + log["model"] + " " + report, re.I):
        run("versions/smartctl", "smartctl", "--version")
        version = re.search(r"smartctl (\d+)\.(\d+)", read(folder / "versions/smartctl.out"))
        if not version or (int(version[1]), int(version[2])) >= (7, 4):
            run("smart/farm", "smartctl", *options, "-l", "farm", target)
        else:
            log["warnings"].append("Seagate FARM needs smartctl 7.4 or newer.")


def station(folder, log, run):
    run("linux/devices", "lsblk", "-abpo", GEOMETRY)
    run("linux/scsi", "lsscsi", "-gt")
    run("linux/controllers", "lspci", "-nnk")
    run("linux/drivers", "lsmod")
    for tool in ("smartctl", "sg_inq", "sg_logs", "sg_modes", "sg_opcodes", "sg_sat_identify",
                 "sg_readcap", "sg_vpd", "nvme", "hdparm", "sdparm", "zstd", "blkzone",
                 "blockdev", "udevadm"):
        flag = {"nvme": "version", "hdparm": "-V"}.get(tool, "--version")
        run("versions/" + tool, tool, flag)
    log["os"] = read(Path("/etc/os-release"))
    for cls in ("scsi_host", "sas_device", "sas_phy", "sas_port", "sas_end_device",
                "fc_host", "fc_remote_ports", "ata_link", "ata_port", "nvme", "nvme-subsystem"):
        for entry in children(SYS / "class" / cls):
            snapshot(entry, DEVICE_ATTRS, folder / "linux/sysfs" / cls / entry.name, log)
    log["terminal"] = os.environ.get("TERM")
    log["mounts"] = []
    for line in read(Path("/proc/self/mountinfo")).splitlines():
        pre, sep, post = line.partition(" - ")
        fields = pre.split()
        if sep and len(fields) >= 6 and post.split():
            # Omit sources, credentials, options and customer path names.
            role = fields[4] if fields[4] in ("/", "/boot", "/boot/efi", "/home", "/usr", "/var",
                                               "/run", "/run/rpc_pipefs", "/sys", "/proc", "/dev") else None
            log["mounts"].append(dict(id=fields[0], parent=fields[1], device=fields[2],
                                      type=post.split()[0], root=fields[4] == "/", role=role,
                                      readonly="ro" in fields[5].split(",")))


def backend(value):
    if value in ("sat", "sat,12", "sat,16", "scsi"):
        return value
    match = re.fullmatch(r"(megaraid|cciss),(0|[1-9]\d{0,2})", value, re.ASCII)
    if match and int(match[2]) <= (127 if match[1] == "megaraid" else 15):
        return value
    raise argparse.ArgumentTypeError("use sat, sat,12, sat,16, scsi, megaraid,0..127 or cciss,0..15")


def claim(stack, name):
    """Use the same kernel lock across invocations, independent of output directory."""
    directory = Path("/dev/shm") if Path("/dev/shm").is_dir() else Path("/run")
    path = directory / ("disktwin-" + hashlib.sha256(os.fsencode(name)).hexdigest() + ".lock")
    try:
        fd = os.open(path, os.O_RDONLY | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
        stack.callback(os.close, fd)
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise ValueError(f"Invalid lock file {path}")
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError as exc:
        raise ValueError(f"Cannot reserve {name} for this batch: {exc}") from exc


def write_index(batch, output, rows):
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    path = output / f"DiskTwin-{stamp}-{batch.work.name[-8:]}.json"
    doc = dict(disktwin=VERSION, finished=timestamp(), seconds=time.monotonic() - batch.schedule.started,
               targets=rows)
    temp = batch.work / "index.json"
    temp.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    try:
        publish(temp, path)
    except DurabilityError:
        raise
    except OSError:
        # The temporary work directory is removed at exit. Retain a fallback
        # copy under a distinct name for manual recovery if possible.
        fallback = path.with_suffix(".unpublished")
        with fallback.open("xb") as stream:
            stream.write(temp.read_bytes())
        notice("Index publication failed. Recoverable copy", fallback)
        raise
    event("batch", "INDEX", path)


def run_batch(args, selections, schedule):
    output = args.output.resolve()
    rows, jobs, seen = [], [], {}
    keys = {}
    for path, selected in selections:
        result = dict(requested=str(path) if path else None, integrity="unsealed", code=1)
        rows.append(result)
        try:
            selected = selected or (identify(path) if path else None)
            if selected:
                node, base, _ = selected
                disk = disk_of(base)
                if disk != base and (base / "partition").is_file():
                    notice(path, "is a partition. Capturing whole parent", disk.name)
                key = physical_key(disk)
                route = controller(disk)
                if args.smart_type and node.name.startswith("nvme"):
                    raise ValueError("--smart-type applies to ATA, SCSI and RAID targets")
                if key in seen:
                    result.update(alias_of=seen[key], integrity="alias", code=0)
                    notice(path, "shares a target with", seen[key])
                    continue
                seen[key] = str(path)
                keys[path] = key
                result.update(device=str(node), route=route)
                notice(path, "·", key, "· controller", route)
            else:
                route = "station"
            jobs.append((path, selected, result, route))
        except (OSError, ValueError, RuntimeError) as exc:
            result["error"] = str(exc)
            notice(path, exc)
    if not jobs:
        return 1
    # A shared output failure blocks all writes. Reject a changed selection
    # only after checking the destination against both known generations.
    admitted = []
    for path, selected, result, route in jobs:
        if selected:
            check_destination(selected[1], output)
            try:
                current = identify(path)
            except (ValueError, OSError, RuntimeError) as exc:
                result["error"] = str(exc)
                notice(path, exc)
                continue
            if current != selected:
                check_destination(current[1], output)
                result["error"] = "Device changed before output preflight"
                notice(path, result["error"])
                continue
        admitted.append((path, selected, result, route))
    with contextlib.ExitStack() as stack:
        blocked = {}
        locks = {path: (keys[path], "route-" + route) if selected else ()
                 for path, selected, _, route in admitted}
        for key in sorted({k for pair in locks.values() for k in pair}):
            try:
                claim(stack, key)
            except (ValueError, OSError) as exc:
                blocked[key] = str(exc)
        jobs = []
        for path, selected, result, route in admitted:
            errors = [blocked[k] for k in locks[path] if k in blocked]
            if errors:
                result["error"] = " · ".join(errors)
                notice(path, result["error"])
            else:
                jobs.append((path, selected, result, route))
        if not jobs:
            notice("No eligible targets. No output written.")
            return 1
        output.mkdir(parents=True, exist_ok=True)
        work = stack.enter_context(tempfile.TemporaryDirectory(prefix=".disktwin-", dir=output))
        names = {"lsblk", "zstd"}
        if not args.station:
            names.update(("udevadm", "blockdev"))
            if not args.linux_only:
                names.add("smartctl")
                if any(d[1][0].name.startswith("nvme") for d in jobs):
                    names.add("nvme")
                if any(not d[1][0].name.startswith("nvme") for d in jobs):
                    names.update(("sg_readcap", "sg_vpd", "sg_logs", "sg_modes", "sg_inq",
                                  "lsscsi", "sdparm", "hdparm", "sg_sat_identify", "sg_opcodes"))
        notice("DiskTwin", VERSION, "·", len(jobs), "targets · output", output,
               "· gap", args.gap, "s · timeout", args.timeout, "s")
        report_tools(schedule, names)
        batch = Batch(Path(work), schedule)
        stack.enter_context(batch.pool)
        workers = stack.enter_context(ThreadPoolExecutor(max_workers=min(20, len(jobs))))

        def worker(path, selected, result, route):
            started = time.monotonic()
            try:
                result["code"] = capture(path, output, args.timeout, selected=selected, batch=batch,
                                         linux_only=args.linux_only, smart_type=args.smart_type,
                                         diagnostics=args.diagnostics, result=result, route=route)
            except Exception as exc:
                result["error"] = f"{type(exc).__name__}: {exc}"
                notice(path, result["error"], "Staging", result.get("staging", "not created"))
            result["seconds"] = time.monotonic() - started
            event(path or "station", "FINISH", result["integrity"], f"· {result['seconds']:.1f}s",
                  "· code", result["code"])
            return result

        DISPLAY.start(schedule, len(jobs), getattr(args, "plain", False))
        stack.callback(DISPLAY.finish)
        pending = {workers.submit(worker, *job) for job in jobs}
        while pending:
            try:
                done, pending = wait(pending, timeout=1 if DISPLAY.schedule else 15,
                                     return_when=FIRST_COMPLETED)
                if DISPLAY.schedule:
                    with PRINT_LOCK:
                        DISPLAY.done = len(jobs) - len(pending)
                        DISPLAY.clear()
                        DISPLAY.draw()
                for future in done:
                    result = future.result()
                    if result.get("archive"):
                        output_line(result["archive"])
                if pending and not DISPLAY.schedule:
                    elapsed = time.monotonic() - schedule.started
                    running = sorted(schedule.active.copy().values(), key=lambda item: item[1])
                    oldest = (f"· {running[0][0]} active {time.monotonic() - running[0][1]:.0f}s"
                              if running else "· inventory, recovery, spacing or archive work")
                    notice(f"{len(pending)} remaining · {elapsed:.0f}s", oldest,
                           "· over 15 min, preserving coverage" if elapsed >= 900 else "")
            except KeyboardInterrupt:
                schedule.cancel.set()
                notice("Stopping probes. Keeping completed evidence.")
        DISPLAY.finish()
        if not args.station:
            for alias in (r for r in rows if r.get("alias_of")):
                actual = next(r for r in rows if "alias_of" not in r and r["requested"] == alias["alias_of"])
                alias.update(code=actual["code"], target_integrity=actual["integrity"],
                             target_capture_id=actual.get("capture_id"))
            write_index(batch, output, rows)
        notice(f"Batch finished in {time.monotonic() - schedule.started:.1f}s")
        for row in rows:
            notice(row["requested"] or "station", row["integrity"], row.get("coverage", ""),
                   "retries", row.get("retries", 0), "skips", row.get("skipped", 0),
                   "errors", row.get("error", row.get("errors", [])), row.get("readiness", ""))
    if schedule.cancel.is_set():
        return 130
    return int(any(r["code"] for r in rows))


MAINTENANCE = ("setup", "install", "update", "upgrade", "status", "versions", "verify",
               "compare", "doctor", "repair", "rollback", "recover", "cleanup", "uninstall")


def assemble(app, setup):
    """Produce a readable single script without duplicating the maintenance implementation."""
    import textwrap
    a, b = ("    # " + x + " DISKTWIN DELIVERY" for x in ("BEGIN", "END"))
    if app.count(a) != 1 or app.count(b) != 1 or app.index(a) >= app.index(b):
        raise ValueError("Invalid source build markers")
    return (app[:app.index(a)] + textwrap.indent(setup.rstrip(), "    ") +
            "\n    return maintain(*params)\n" + app[app.index(b)+len(b):])


def maintenance(args):
    from pathlib import Path
    params = (args, Path(__file__).resolve(), VERSION, MAINTENANCE, assemble, resolve_tool)
    # BEGIN DISKTWIN DELIVERY
    import importlib.util
    source = Path(__file__).resolve().with_name("setup.py")
    if not source.is_file():
        notice("Maintenance needs the official portable file or the complete DiskTwin source.")
        return 2
    spec = importlib.util.spec_from_file_location("disktwin_setup", source)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.maintain(*params)
    # END DISKTWIN DELIVERY

def main():
    if len(sys.argv) > 1 and sys.argv[1] in MAINTENANCE:
        return maintenance(sys.argv[1:])
    cli = argparse.ArgumentParser(description=__doc__.replace("DiskTwin —", "DiskTwin " + VERSION + " —"), formatter_class=argparse.RawDescriptionHelpFormatter,
                                  allow_abbrev=False)
    cli.add_argument("device", nargs="*", type=Path, help="device paths (omit to choose)")
    cli.add_argument("--plain", action="store_true", help="append-only transcript without colour or live footer")
    cli.add_argument("--station", action="store_true", help="capture host topology only")
    cli.add_argument("--verify", type=Path, metavar="ARCHIVE", help="offline check of an archive or batch JSON")
    cli.add_argument("--json", action="store_true", help="print machine-readable verification results")
    cli.add_argument("--linux-only", action="store_true", help="omit SMART and device protocol commands")
    cli.add_argument("--diagnostics", action="store_true",
                     help="include available NVMe telemetry and persistent event bodies (may be sensitive)")
    cli.add_argument("--smart-type", type=backend, help="sat, sat,12, sat,16, scsi, megaraid,N or cciss,N")
    cli.add_argument("-o", "--output", type=Path, default=Path.cwd(), help="separate station output directory")
    cli.add_argument("--timeout", type=int, default=60, help="seconds per attempt (default 60, 0 disables)")
    cli.add_argument("--gap", type=float, default=1, help="seconds between live commands per drive (default 1)")
    cli.add_argument("--jobs", type=int, default=8, help="maximum concurrent helpers (1-20, default 8)")
    cli.add_argument("--version", action="version", version="DiskTwin " + VERSION)
    args = cli.parse_args()
    if not 0 <= args.gap <= threading.TIMEOUT_MAX or not 1 <= args.jobs <= 20:
        cli.error("use a finite nonnegative gap and 1 to 20 jobs")
    if not 0 <= args.timeout <= threading.TIMEOUT_MAX or sum(map(bool, (args.station, args.device, args.verify))) > 1:
        cli.error("use a nonnegative timeout and one of device paths, --verify or --station")
    if (args.station or args.verify) and (args.linux_only or args.smart_type or args.diagnostics):
        cli.error("device options require a device capture")
    if args.linux_only and (args.smart_type or args.diagnostics):
        cli.error("--linux-only omits SMART and diagnostic logs")
    if args.json and not args.verify:
        cli.error("--json requires --verify for offline evidence checks")
    os.umask(0o077)
    try:
        if args.verify:
            return verify(args.verify, args.timeout, args.json)
        schedule = Schedule(args.timeout, args.gap, args.jobs)
        if args.station:
            choices = [(None, None)]
        elif args.device:
            choices = [(p, None) for p in args.device]
        else:
            choices = select_devices(schedule)
            if not choices:
                return 0
            schedule.started = time.monotonic()
        return run_batch(args, choices, schedule)
    except KeyboardInterrupt:
        return 130
    except (OSError, ValueError, RuntimeError, tarfile.TarError, EOFError, TypeError, OverflowError, AttributeError, KeyError, RecursionError) as exc:
        notice("DiskTwin:", exc)
        if args.json:
            print(json.dumps({"schema": 1, "archives": [], "error": str(exc)}))
        return 1


if __name__ == "__main__":
    sys.exit(main())
