#!/usr/bin/env python3
"""Disktest: terminal-only Linux drive qualification, Python 3.8+.

No shell evaluation, automatic privilege escalation, persistent test logs, firmware
changes, sector conversion, sanitize, controller resets or speculative repairs.
Simulation is a separate backend using the same policy/planner/workflow.
"""
import argparse
import dataclasses
import copy
import codecs
import datetime
import errno
import fcntl
import hashlib
import json
import math
import os
import re
import selectors
import shlex
import shutil
import signal
import stat
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

VERSION = "0.2.0"
MIB = 1024 ** 2
GIB = 1024 ** 3
PROFILES = ("inventory", "read", "metadata", "hdd", "ssd")
KNOWN_HP_MODELS = ("MM2000JEFRC", "LK0200GEYMR")
SAFE_PATH = "/usr/sbin:/usr/bin:/sbin:/bin"


class CheckError(Exception):
    """A failed safety gate or operation, never permission to continue writes."""


class Cancelled(CheckError):
    pass


class ReviewRequired(CheckError):
    """Stop progression for unresolved evidence, without calling it a media defect."""
    pass


class Back(Exception):
    pass


@dataclass
class Child:
    path: str
    major_minor: str
    start: int
    size: int
    mounts: List[str] = field(default_factory=list)
    holders: List[str] = field(default_factory=list)


@dataclass
class Device:
    path: str
    kname: str = ""
    major_minor: str = ""
    sys_path: str = ""
    vendor: str = ""
    model: str = ""
    serial: str = ""
    wwn: str = ""
    firmware: str = ""
    protocol: str = "unknown"
    transport: str = "unknown"
    media: str = "unknown"
    rpm: Optional[int] = None
    logical: int = 0
    physical: int = 0
    size: int = 0
    controller: str = ""
    nsid: int = 0
    sg: str = ""
    peripheral: str = "disk"
    readonly: bool = False
    zoned: str = "none"
    diskseq: str = ""
    children: List[Child] = field(default_factory=list)
    mounts: List[str] = field(default_factory=list)
    holders: List[str] = field(default_factory=list)
    aliases: List[str] = field(default_factory=list)
    reasons: List[str] = field(default_factory=list)
    health: Dict[str, Any] = field(default_factory=dict)
    smart_type: str = ""
    selftest_supported: Optional[bool] = None

    def identity(self):
        return (self.serial, self.model, self.wwn, self.size, self.logical,
                self.physical, self.major_minor, self.diskseq, self.controller, self.nsid)

    def unique_id(self):
        return self.wwn or (self.serial + "|" + self.model if self.serial and self.model else "")

    def lock_key(self):
        if self.protocol == "nvme":
            return "nvme-physical:" + self.serial + "|" + self.model
        return "physical:" + self.unique_id()


@dataclass
class Config:
    device: str = ""
    profile: str = "read"
    brand: str = ""
    context: str = "technical"
    platform: str = "unknown"
    order_ref: str = ""
    part_number: str = ""
    order_reviewed: str = "unknown"
    part_match: str = "unknown"
    target_system: str = ""
    system_match: str = "unknown"
    full_write_required: str = "unknown"
    policy_file: str = ""
    policy_data: Dict[str, Any] = field(default_factory=dict, repr=False)
    policy_digest: str = ""
    expect_serial: str = ""
    expect_id: str = ""
    expect_model: str = ""
    expect_protocol: str = ""
    expect_transport: str = ""
    expect_media: str = ""
    expect_vendor: str = ""
    expect_firmware: str = ""
    expect_rpm: Optional[int] = None
    expect_logical: Optional[int] = None
    expect_physical: Optional[int] = None
    expect_size: Optional[int] = None
    allow_destructive: bool = False
    yes: bool = False
    plan_only: bool = False
    simulate: str = ""
    self_test: str = "short"
    discard: bool = False
    remove: str = "none"
    sample_bytes: int = GIB
    scratch_bytes: int = GIB
    timeout: float = 0.0
    selftest_timeout: float = 14400.0
    poll_seconds: float = 30.0
    heartbeat: float = 15.0
    max_temperature: Optional[float] = None
    color: str = "auto"
    interactive: bool = False
    audited: bool = False
    hotplug_confirmed: bool = False
    slot: str = ""
    recovery: str = "ask"
    step: bool = False
    audit_output: str = "full"


@dataclass
class CommandResult:
    argv: List[str]
    returncode: int
    stdout: str = ""
    stderr: str = ""
    elapsed: float = 0.0
    interrupted: bool = False
    timed_out: bool = False
    truncated: bool = False


@dataclass
class Policy:
    profile: str
    reasons: List[str] = field(default_factory=list)
    limitations: List[str] = field(default_factory=list)


@dataclass
class Step:
    key: str
    title: str
    mutation: bool = False


@dataclass
class Outcome:
    verdict: str = "INCOMPLETE"
    failures: List[str] = field(default_factory=list)
    limitations: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    completed: List[str] = field(default_factory=list)
    read_bytes: int = 0
    written_bytes: int = 0
    compared_bytes: int = 0
    final_state: str = "unchanged / not established"
    mutation_attempted: bool = False
    partial_io_unknown: bool = False


def safe_text(value):
    """Render identifiers without allowing device strings to control a terminal."""
    return "".join(c if c.isprintable() else "\\x%02x" % ord(c) for c in str(value))


def safe_output(text):
    """Keep line structure while exposing terminal-control bytes as visible escapes."""
    def escaped(char):
        value = ord(char)
        if char in "\n\t" or char.isprintable():
            return char
        return ("\\x%02x" if value <= 255 else "\\u%04x" if value <= 65535 else "\\U%08x") % value
    return "".join(escaped(char) for char in str(text))


def size_text(n):
    return "%s B (%.3f GiB)" % (format(int(n), ","), int(n) / GIB)


def parse_size(value):
    m = re.fullmatch(r"\s*(\d+)\s*(B|KiB|MiB|GiB|TiB)?\s*", str(value), re.I)
    if not m:
        raise argparse.ArgumentTypeError("Use integer bytes or KiB/MiB/GiB/TiB; no fractional sizes")
    n = int(m.group(1)) * {None: 1, "b": 1, "kib": 1024, "mib": MIB,
                          "gib": GIB, "tib": 1024 ** 4}[(m.group(2) or "b").lower()]
    if n <= 0 or n > 2 ** 63 - 1:
        raise argparse.ArgumentTypeError("Size must be between 1 and 2^63-1 bytes")
    return n


def progress_text(done, total, elapsed=None):
    """Presentation-only average-rate ETA; byte totals remain exact integers."""
    bounded = max(0, min(done, total))
    fraction = bounded / total if total else 0.0
    filled = int(fraction * 24)
    bar = "[" + "#" * filled + "-" * (24 - filled) + "]"
    eta = "unknown"
    if elapsed is not None and elapsed > 0 and done > 0:
        seconds = max(0, int((total - bounded) * elapsed / done))
        eta = "~%02d:%02d:%02d at observed average rate" % (seconds // 3600, seconds // 60 % 60, seconds % 60)
    return "%s %6.2f%% (%s/%s); ETA %s" % (bar, 100 * fraction, done, total, eta)


def selftest_percent(obj, protocol):
    try:
        if protocol == "ata":
            remaining = obj.get("ata_smart_data", {}).get("self_test", {}).get("status", {}).get("remaining_percent")
            if exact_int(remaining) is not None and remaining <= 100:
                return 100 - remaining
        elif protocol == "nvme":
            complete = obj.get("nvme_self_test_log", {}).get("current_self_test_completion_percent")
            if exact_int(complete) is not None and complete <= 100:
                return complete
        elif protocol == "scsi":
            for line in obj.get("smartctl", {}).get("output", []):
                match = re.search(r"Self-test execution status:.*?(\d+)% of test remaining", str(line))
                if match and int(match.group(1)) <= 100:
                    return 100 - int(match.group(1))
    except (AttributeError, TypeError, ValueError):
        pass
    return None


class UI:
    def __init__(self, color="auto", stream=None):
        self.stream = stream or sys.stdout
        self.output_failed = False
        self.color = color == "always" or (color == "auto" and self.stream.isatty()
                                            and "NO_COLOR" not in os.environ)

    def say(self, text, level="INFO"):
        stamp = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
        colors = {"INFO": "36", "PASS": "32", "WARN": "33", "FAIL": "31", "STEP": "35"}
        label = level
        if self.color:
            label = "\033[%sm%s\033[0m" % (colors.get(level, "36"), level)
        self._emit("[%s] %-5s %s\n" % (stamp, label, safe_text(text)))

    def _fallback(self, text):
        # If the selected terminal is gone, an independent stderr may still work.
        # This is best effort only; a closed terminal cannot preserve a full audit.
        try:
            sys.stderr.write(safe_output(text))
            sys.stderr.flush()
        except (OSError, ValueError):
            pass

    def _emit(self, text):
        if self.output_failed:
            self._fallback(text)
            return
        try:
            self.stream.write(text)
            self.stream.flush()
        except (OSError, ValueError) as exc:
            self.output_failed = True
            self._fallback("AUDIT OUTPUT FAILED: stop requested; no subsequent native command is permitted.\n")
            raise CheckError("Terminal audit output failed: " + str(exc)) from exc

    def raw(self, text):
        self._emit(safe_output(text))

    def question(self, label, default="", choices=None, hint="", validator=None):
        while True:
            if hint:
                self.say(hint)
            suffix = " [%s]" % safe_text(default) if default != "" else ""
            if choices:
                suffix += " {%s}" % "/".join(choices)
            try:
                answer = input(label + suffix + ": ").strip()
            except EOFError:
                raise Cancelled("Input ended; nothing further is authorized")
            except KeyboardInterrupt as exc:
                raise Cancelled(str(exc) or "Operator interrupted input; nothing further is authorized")
            if answer.lower() in ("back", "b"):
                raise Back()
            if answer.lower() in ("quit", "q", "exit"):
                raise Cancelled("Operator stopped configuration")
            if answer.lower() in ("help", "?"):
                self.say("Enter accepts the bracketed observed/default value. back restarts review; quit stops.")
                continue
            answer = answer or str(default)
            if choices and answer.lower() not in choices:
                self.say("Choose one of: " + ", ".join(choices), "WARN")
                continue
            if validator:
                try:
                    return validator(answer)
                except Cancelled:
                    raise
                except (ValueError, CheckError, argparse.ArgumentTypeError) as exc:
                    self.say(str(exc), "WARN")
                    continue
            return answer.lower() if choices else answer


class Runner:
    """Stream native output; bounded in-memory capture; inherited lock/device FDs.

    A cancellation never returns while the actual managed process is still alive.
    Deadlines request SIGINT then SIGTERM; an uninterruptible task remains owned.
    """
    simulated = False

    def __init__(self, ui=None, heartbeat=15.0):
        self.ui = ui or UI()
        self.heartbeat = heartbeat
        self.pass_fds = []
        self.history = []
        self.capture_limit = 16 * MIB
        self.active = None
        self.audit_output = "compact"

    def available(self, name):
        return shutil.which(name, path=SAFE_PATH) is not None

    def run(self, argv, timeout=0.0, display=True, announce=True):
        if getattr(self, "blocked_reason", "") or getattr(self.ui, "output_failed", False):
            raise CheckError("Native commands disabled after audit/supervision failure; start a newly audited invocation")
        display = display or self.audit_output == "full"
        announce = announce or self.audit_output == "full"
        argv = [str(x) for x in argv]
        if not argv or not self.available(argv[0]):
            raise CheckError("Required executable unavailable: " + (argv[0] if argv else "<empty>"))
        executable = shutil.which(argv[0], path=SAFE_PATH)
        real_argv = [executable] + argv[1:]
        self.history.append(list(argv))
        if announce:
            self.ui.say("$ " + shlex.join(argv))
        started = time.monotonic()
        env = dict(os.environ, PATH=SAFE_PATH, LC_ALL="C", LANG="C", PAGER="cat",
                   SYSTEMD_PAGER="cat", TERM=os.environ.get("TERM", "dumb"))
        proc = None
        sel = None
        captured = {"stdout": bytearray(), "stderr": bytearray()}
        decoders = {name: codecs.getincrementaldecoder("utf-8")("backslashreplace")
                    for name in captured}
        last_output = started
        last_heartbeat = started
        progress_tail = ""
        last_progress = started
        progress_total = None
        if Path(argv[0]).name == "dd" and any(part.startswith("iflag=") and "count_bytes" in part for part in argv):
            count_arg = next((part[6:] for part in argv if part.startswith("count=")), "")
            if count_arg.isdecimal():
                progress_total = int(count_arg)
        interrupted = False
        timed_out = False
        stopping = None
        sent_term = False
        stop_announced = False
        truncated = False
        old_handler = signal.getsignal(signal.SIGINT)
        old_term = signal.getsignal(signal.SIGTERM)

        def signal_child(signum):
            if proc is not None:
                try:
                    os.killpg(proc.pid, signum)
                except OSError:
                    # A failed signal request is not evidence that the child exited.
                    # Continue supervising/waiting rather than dropping ownership.
                    pass

        def stop_request(signum, _frame):
            # Never perform terminal I/O in a signal handler: it may be the failure.
            nonlocal interrupted, stopping
            interrupted = True
            if stopping is None:
                stopping = time.monotonic()
                signal_child(signal.SIGINT)

        def finish_after_failure():
            """Discard/drain output and reap without allocating another OS handle.

            The original failure may be EMFILE during selector creation. Cleanup
            therefore uses nonblocking pipe reads and wait, with no new selector.
            An uninterruptible command remains owned until its actual exit.
            """
            stop_started = time.monotonic()
            signal_child(signal.SIGINT)
            pipes = []
            for pipe in (proc.stdout, proc.stderr):
                if pipe is not None and not pipe.closed:
                    try:
                        os.set_blocking(pipe.fileno(), False)
                        pipes.append(pipe)
                    except (OSError, ValueError):
                        pipe.close()
            term_sent = False
            while proc.poll() is None or pipes:
                if time.monotonic() - stop_started >= 10 and not term_sent:
                    term_sent = True
                    signal_child(signal.SIGTERM)
                had_data = False
                for pipe in list(pipes):
                    try:
                        data = os.read(pipe.fileno(), 65536)
                    except BlockingIOError:
                        continue
                    except (OSError, ValueError):
                        data = b""
                    if data:
                        had_data = True
                    else:
                        pipe.close()
                        pipes.remove(pipe)
                if not had_data and (proc.poll() is None or pipes):
                    time.sleep(0.05)
            proc.wait()

        # Install before spawning: an unsupported threaded caller must never create
        # a child and then abandon it because signal.signal refuses the thread.
        signal.signal(signal.SIGINT, stop_request)
        try:
            signal.signal(signal.SIGTERM, stop_request)
            if interrupted:
                raise Cancelled("Stopped before command launch")
            proc = subprocess.Popen(real_argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                    stderr=subprocess.PIPE, env=env, shell=False,
                                    start_new_session=True, pass_fds=tuple(self.pass_fds))
            self.active = proc
            if interrupted:
                signal_child(signal.SIGINT)
            sel = selectors.DefaultSelector()
            sel.register(proc.stdout, selectors.EVENT_READ, "stdout")
            sel.register(proc.stderr, selectors.EVENT_READ, "stderr")
            while sel.get_map() or proc.poll() is None:
                now = time.monotonic()
                if timeout and now - started >= timeout and stopping is None:
                    timed_out = True
                    stopping = now
                    signal_child(signal.SIGINT)
                    self.ui.say("Command deadline exceeded; requesting stop, not claiming quiescence.", "WARN")
                if interrupted and not stop_announced:
                    stop_announced = True
                    self.ui.say("Stop requested; waiting for this command to actually finish. Ownership retained.", "WARN")
                if stopping is not None and now - stopping > 10 and not sent_term:
                    sent_term = True
                    signal_child(signal.SIGTERM)
                events = sel.select(0.25)
                for key, _mask in events:
                    data = os.read(key.fileobj.fileno(), 65536)
                    if not data:
                        tail = decoders[key.data].decode(b"", final=True)
                        if display and tail:
                            self.ui.raw(tail)
                        sel.unregister(key.fileobj)
                        key.fileobj.close()
                        continue
                    last_output = now
                    target = captured[key.data]
                    target.extend(data)
                    if len(target) > self.capture_limit:
                        del target[:-self.capture_limit]
                        truncated = True
                    decoded = decoders[key.data].decode(data, final=False)
                    if display:
                        self.ui.raw(decoded)
                    if progress_total is not None and key.data == "stderr":
                        progress_tail = (progress_tail + decoded)[-8192:]
                        measurements = re.findall(r"(?:^|[\r\n])(\d+) bytes[^\r\n]*copied,\s*([0-9.]+)\s*s", progress_tail)
                        if measurements:
                            transferred, native_seconds = int(measurements[-1][0]), float(measurements[-1][1])
                            if now - last_progress >= self.heartbeat or transferred >= progress_total:
                                self.ui.raw("\n")
                                self.ui.say("Transfer " + progress_text(transferred, progress_total, native_seconds))
                                last_progress = now
                                progress_tail = ""
                if self.heartbeat > 0 and now - last_output >= self.heartbeat and now - last_heartbeat >= self.heartbeat:
                    self.ui.say("%s still active; elapsed %.0fs; %s" %
                                (argv[0], now - started,
                                 "stop pending, lock retained" if stopping else "waiting for native result"))
                    last_heartbeat = now
            code = proc.wait()
        except BaseException as exc:
            self.blocked_reason = "Command supervision failed: " + str(exc)
            if proc is not None:
                # Do not call the potentially broken UI while stopping/draining.
                try:
                    sys.stderr.write("DISKTEST: command supervision failed; requesting stop and retaining ownership until the child exits.\n")
                    sys.stderr.flush()
                except (OSError, ValueError):
                    pass
                finish_after_failure()
            if isinstance(exc, (KeyboardInterrupt, SystemExit, Cancelled)):
                raise
            raise CheckError(self.blocked_reason) from exc
        finally:
            signal.signal(signal.SIGINT, old_handler)
            signal.signal(signal.SIGTERM, old_term)
            if sel is not None:
                sel.close()
            if proc is not None:
                for pipe in (proc.stdout, proc.stderr):
                    if pipe is not None and not pipe.closed:
                        pipe.close()
            self.active = None
        elapsed = time.monotonic() - started
        result = CommandResult(argv, code, captured["stdout"].decode("utf-8", "backslashreplace"),
                               captured["stderr"].decode("utf-8", "backslashreplace"), elapsed,
                               interrupted, timed_out, truncated)
        if announce:
            self.ui.say("Command ended: status=%s, elapsed=%.2fs%s" %
                        (code, elapsed, ", cancelled/deadline" if interrupted or timed_out else ""),
                        "INFO" if code == 0 and not interrupted and not timed_out else "WARN")
        return result


class Ownership:
    """Control files only. Never unlink a lock or explicitly unlock inherited FDs."""
    # Keep the legacy namespace: old and renamed releases must contend for one lock.
    def __init__(self, key, directory="/run/drivecheck", require_root=True):
        self.key, self.directory, self.require_root = key, directory, require_root
        self.fd = None

    def acquire(self):
        if not self.key:
            raise CheckError("No trustworthy physical identity for ownership")
        if self.require_root and os.geteuid() != 0:
            raise CheckError("Live qualification requires root; no automatic elevation")
        directory = Path(self.directory)
        try:
            directory.mkdir(mode=0o700, parents=False)
        except FileExistsError:
            pass
        st = directory.lstat()
        expected_uid = 0 if self.require_root else os.geteuid()
        if not stat.S_ISDIR(st.st_mode) or st.st_uid != expected_uid or st.st_mode & 0o022:
            raise CheckError("Unsafe ownership directory: " + self.directory)
        name = hashlib.sha256(self.key.encode()).hexdigest() + ".lock"
        flags = os.O_CREAT | os.O_RDWR | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
        fd = os.open(str(directory / name), flags, 0o600)
        fst = os.fstat(fd)
        if not stat.S_ISREG(fst.st_mode) or fst.st_uid != expected_uid or fst.st_nlink != 1:
            os.close(fd)
            raise CheckError("Unsafe ownership file")
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            os.close(fd)
            raise CheckError("Another job already owns this physical device/controller")
        self.fd = fd
        return fd

    def close(self):
        if self.fd is not None:
            os.close(self.fd)
            self.fd = None

    def __enter__(self):
        self.acquire()
        return self

    def __exit__(self, *args):
        self.close()


def read_text(path, default=""):
    try:
        return Path(path).read_text().strip()
    except (OSError, UnicodeError):
        return default


def int_value(value, default=0):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def exact_int(value):
    """Accept a JSON integer without float/bool/string coercion."""
    return value if type(value) is int and value >= 0 else None


def strict_json_loads(text):
    """Reject ambiguous duplicate fields and non-JSON or overflowed numbers."""
    def unique_object(pairs):
        obj = {}
        for key, value in pairs:
            if key in obj:
                raise ValueError("Duplicate JSON object key: " + key)
            obj[key] = value
        return obj
    def forbidden_constant(value):
        raise ValueError("Nonfinite JSON constant: " + value)
    def finite_float(value):
        number = float(value)
        if not math.isfinite(number):
            raise ValueError("Nonfinite JSON number: " + value)
        return number
    return json.loads(text, object_pairs_hook=unique_object, parse_constant=forbidden_constant,
                      parse_float=finite_float)


def parse_json(result):
    if result.truncated:
        raise CheckError("Machine response exceeded in-memory limit; cannot audit it reliably")
    try:
        obj = strict_json_loads(result.stdout)
    except (ValueError, TypeError, RecursionError) as exc:
        raise CheckError("Missing/malformed JSON from " + (result.argv[0] if result.argv else "<unknown>")) from exc
    if not isinstance(obj, dict):
        raise CheckError("Expected a JSON object from " + (result.argv[0] if result.argv else "<unknown>"))
    return obj


def smart_exit_bits(code):
    names = ("invalid invocation", "device open/identity failed", "a command failed",
             "current health failure", "current attribute threshold failure",
             "historical threshold failure", "historical error records", "self-test failure records")
    return [name for bit, name in enumerate(names) if code & (1 << bit)] if code >= 0 else ["process terminated"]


def decode_health(data):
    out = {"passed": None, "attributes": {}, "invalid": []}
    def mapping(value, label):
        if not isinstance(value, dict):
            out["invalid"].append("Malformed telemetry object: " + label)
            return {}
        return value
    def number(value, label):
        number = exact_int(value)
        if number is None:
            out["invalid"].append("Invalid/missing numeric telemetry: " + label)
        return number
    data = mapping(data, "root")
    status = mapping(data.get("smart_status", {}), "smart_status")
    if "passed" in status:
        if type(status["passed"]) is bool:
            out["passed"] = status["passed"]
        else:
            out["invalid"].append("Malformed overall health result")
    attributes = mapping(data.get("ata_smart_attributes", {}), "ata_smart_attributes")
    table = attributes.get("table", [])
    if not isinstance(table, list):
        out["invalid"].append("Malformed ATA attribute table")
        table = []
    for entry in table:
        item = mapping(entry, "ATA attribute entry")
        ident = number(item.get("id"), "ATA attribute ID")
        raw = mapping(item.get("raw", {}), "ATA raw attribute")
        value = number(raw.get("value"), "ATA attribute " + str(ident))
        if ident is not None and value is not None:
            out["attributes"][str(ident)] = value
    if "scsi_grown_defect_list" in data:
        value = number(data["scsi_grown_defect_list"], "scsi_grown_defect_list")
        if value is not None:
            out["scsi_grown_defect_list"] = value
    for kind, entry in mapping(data.get("scsi_error_counter_log", {}), "scsi_error_counter_log").items():
        item = mapping(entry, "SCSI error counter " + kind)
        value = number(item.get("total_uncorrected_errors"), "SCSI uncorrected " + kind)
        if value is not None:
            out["scsi_uncorrected_" + kind] = value
    nv = mapping(data.get("nvme_smart_health_information_log", {}), "nvme_smart_health_information_log")
    for name in ("critical_warning", "media_errors", "num_err_log_entries", "percentage_used", "available_spare"):
        if name in nv:
            value = number(nv[name], name)
            if value is not None:
                out[name] = value
    if "temperature" in data:
        temp = mapping(data["temperature"], "temperature").get("current")
        if type(temp) not in (int, float) or not math.isfinite(temp):
            out["invalid"].append("Malformed current temperature")
        else:
            out["temperature"] = temp
    return out


def compare_health(before, after):
    failures, warnings = [], []
    warnings += before.get("invalid", []) + after.get("invalid", [])
    if after.get("passed") is None and "critical_warning" not in after:
        warnings.append("Current overall health was not established")
    if after.get("passed") is False or after.get("critical_warning", 0):
        failures.append("Device reports current health/critical warning")
    for key in set(before) | set(after):
        if key.startswith("scsi_uncorrected_") or key == "media_errors":
            if key not in before or key not in after:
                warnings.append("Counter lacks a comparable before/after value: " + key)
            elif after[key] > before[key]:
                failures.append("New %s: %s -> %s" % (key, before.get(key, 0), after[key]))
            elif after[key] < before[key]:
                warnings.append("Counter decreased/reset; historical continuity uncertain: " + key)
    a, b = before.get("attributes", {}), after.get("attributes", {})
    for key in ("5", "187", "197", "198", "199"):
        if key in a and key not in b:
            warnings.append("ATA counter unavailable after test: " + key)
        elif key in b and key not in a:
            warnings.append("ATA counter has no baseline: " + key)
        elif key in b and b[key] > a[key]:
            msg = "ATA attribute %s increased: %s -> %s" % (key, a.get(key, 0), b[key])
            (warnings if key == "199" else failures).append(msg)
        elif key in b and b[key] < a[key] and key in ("5", "187", "199"):
            # Pending/offline-uncorrectable attributes (197/198) may legitimately
            # change after rewriting/reassessment; do not call their fall a reset.
            warnings.append("ATA cumulative counter decreased/reset; historical continuity uncertain: " + key)
    for key, message, bucket in (("scsi_grown_defect_list", "Grown-defect count increased during test", failures),
                                 ("num_err_log_entries", "NVMe error-log count increased; inspect recorded command status before attributing cause", warnings)):
        if key in before or key in after:
            if key not in before or key not in after:
                warnings.append("Counter lacks a comparable before/after value: " + key)
            elif after[key] > before[key]:
                bucket.append(message)
            elif after[key] < before[key]:
                warnings.append("Counter decreased/reset; historical continuity uncertain: " + key)
    return failures, warnings


class Probe:
    def __init__(self, runner, ui=None):
        self.runner = runner
        self.ui = ui or runner.ui
        self.last_smart = {}
        self.last_smart_issues = []

    def smart(self, device, announce=True):
        self.last_smart = {}
        self.last_smart_issues = []
        args = ["smartctl", "--json=o", "-x"]
        if device.smart_type:
            args += ["-d", device.smart_type]
        args += [device.path]
        if not self.runner.available("smartctl"):
            self.last_smart_issues = ["smartctl unavailable; health telemetry not established"]
            return {}, self.last_smart_issues
        result = self.runner.run(args, timeout=45, display=False, announce=True)
        if result.interrupted or result.timed_out or result.returncode < 0:
            self.ui.raw(result.stdout + result.stderr)
            raise Cancelled("SMART query interrupted, killed or deadline exceeded; stale or partial output is not valid evidence")
        try:
            obj = parse_json(result)
        except CheckError:
            self.ui.raw(result.stdout + result.stderr)
            self.last_smart_issues = ["smartctl response unavailable or not machine-readable"]
            return {}, self.last_smart_issues
        metadata = obj.get("smartctl", {})
        if (not isinstance(metadata, dict) or not isinstance(metadata.get("output", []), list)
                or any(not isinstance(line, str) for line in metadata.get("output", []))):
            self.ui.raw(result.stdout + result.stderr)
            self.last_smart_issues = ["smartctl metadata/output malformed; result cannot establish health"]
            return {}, self.last_smart_issues
        if announce and getattr(self.runner, "audit_output", "compact") != "full":
            output = metadata.get("output", [])
            if output:
                self.ui.raw("\n".join(str(x) for x in output) + "\n")
            else:
                self.ui.raw(result.stdout)
            if result.stderr:
                self.ui.raw(result.stderr)
        self.last_smart = obj
        issues = smart_exit_bits(result.returncode)
        self.last_smart_issues = issues
        if issues and announce:
            self.ui.say("SMART status decoded: " + "; ".join(issues), "WARN")
        return obj, issues

    def discover(self, reference, verbose=True):
        if not isinstance(reference, str) or not reference:
            raise CheckError("A nonempty exact device reference is required")
        path = reference if reference.startswith("/") else "/dev/" + reference
        if not path.startswith("/dev/") or "\x00" in path:
            raise CheckError("Target must be an exact /dev device reference")
        path = os.path.realpath(path)
        if not path.startswith("/dev/"):
            raise CheckError("Device reference resolves outside /dev")
        try:
            st = os.stat(path)
        except OSError as exc:
            raise CheckError("Cannot inspect exact target %s: %s; names are never guessed" % (path, exc))
        generic_class = Path("/sys/class/scsi_generic", Path(path).name)
        bsg_class = Path("/sys/class/bsg", Path(path).name)
        if stat.S_ISCHR(st.st_mode) and (generic_class.exists() or bsg_class.exists()):
            dev = Device(path, Path(path).name, "%s:%s" % (os.major(st.st_rdev), os.minor(st.st_rdev)),
                         peripheral="generic", sg=path, protocol="scsi")
            classpath = generic_class if generic_class.exists() else bsg_class
            if read_text(classpath / "dev") != dev.major_minor:
                raise CheckError("Generic endpoint does not match its sysfs device number")
            syspath = classpath / "device"
            dev.sys_path = os.path.realpath(str(syspath))
            dev.vendor = read_text(syspath / "vendor")
            dev.model = read_text(syspath / "model")
            dev.firmware = read_text(syspath / "rev")
            dev.reasons.append("Generic endpoint has no proven ordinary block-data target")
            self._enrich(dev, verbose)
            return dev
        if not stat.S_ISBLK(st.st_mode):
            raise CheckError("Target is not a block device or mapped SCSI generic endpoint")
        columns = "NAME,KNAME,MAJ:MIN,TYPE,SIZE,MODEL,SERIAL,VENDOR,REV,TRAN,ROTA,RO,LOG-SEC,PHY-SEC,MOUNTPOINTS,WWN,PKNAME,FSTYPE"
        result = self.runner.run(["lsblk", "--bytes", "--json", "--paths", "--output", columns],
                                 timeout=30, display=verbose, announce=True)
        if result.returncode or result.interrupted or result.timed_out:
            self.ui.raw(result.stdout + result.stderr)
            raise CheckError("lsblk inventory failed; update tool compatibility before testing")
        obj = parse_json(result)
        nodes = []
        def walk(items):
            if not isinstance(items, list):
                raise CheckError("Block inventory has a malformed device list")
            for item in items:
                if not isinstance(item, dict):
                    raise CheckError("Block inventory contains a non-object device")
                nodes.append(item)
                walk(item.get("children") or [])
        walk(obj.get("blockdevices", []))
        major_minor = "%s:%s" % (os.major(st.st_rdev), os.minor(st.st_rdev))
        matches = [x for x in nodes if x.get("maj:min") == major_minor]
        if not matches:
            raise CheckError("Target absent from block inventory")
        item = matches[0]
        def exact_nonnegative(value):
            if isinstance(value, bool):
                return None
            if isinstance(value, int) and value >= 0:
                return value
            if isinstance(value, str) and value.isdecimal():
                return int(value)
            return None
        kname = Path(item.get("kname") or path).name
        sys_path = os.path.realpath("/sys/dev/block/" + major_minor)
        syspath = Path(sys_path)
        rota = item.get("rota")
        dev = Device(path, kname, major_minor, sys_path,
                     str(item.get("vendor") or "").strip(), str(item.get("model") or "").strip(),
                     str(item.get("serial") or "").strip(), str(item.get("wwn") or "").strip(),
                     str(item.get("rev") or "").strip(), transport=str(item.get("tran") or "unknown"),
                     media="hdd" if rota is True or rota == 1 else "ssd" if rota is False or rota == 0 else "unknown",
                     logical=int_value(item.get("log-sec")), physical=int_value(item.get("phy-sec")),
                     size=int_value(item.get("size")), readonly=bool(item.get("ro")),
                     zoned=read_text(syspath / "queue/zoned", "unknown"), diskseq=read_text(syspath / "diskseq"))
        if read_text(syspath / "dev") != major_minor or syspath.name != kname:
            dev.reasons.append("Kernel inventory and sysfs target mapping disagree")
        if not dev.diskseq or not dev.diskseq.isdecimal():
            dev.reasons.append("Kernel disk sequence number unavailable; replacement cannot be audited")
        if not isinstance(rota, (bool, int)) or rota not in (True, False, 0, 1):
            dev.reasons.append("Rotational-media indication is unavailable or malformed")
        if not isinstance(item.get("ro"), (bool, int)) or item.get("ro") not in (True, False, 0, 1):
            dev.reasons.append("Read-only state is unavailable or malformed")
        for column, sysfile, factor in (("size", "size", 512), ("log-sec", "queue/logical_block_size", 1),
                                         ("phy-sec", "queue/physical_block_size", 1)):
            observed = exact_nonnegative(item.get(column))
            kernel = exact_nonnegative(read_text(syspath / sysfile))
            if observed is None or observed <= 0 or kernel is None or kernel * factor != observed:
                dev.reasons.append("Exact %s geometry is missing, invalid or contradicts sysfs" % column)
        if item.get("type") != "disk":
            dev.reasons.append("Target type %s is not a direct whole disk" % item.get("type"))
        if not isinstance(item.get("mountpoints"), list):
            dev.reasons.append("Target mountpoint inventory is unavailable or malformed")
        dev.mounts = [str(x) for x in (item.get("mountpoints") or []) if x]
        try:
            dev.holders = [x.name for x in (syspath / "holders").iterdir()]
        except OSError:
            dev.reasons.append("Cannot establish holder state")
        signature_paths = [path]
        for c in item.get("children") or []:
            cpath = str(c.get("name") or "")
            cmajor = str(c.get("maj:min") or "")
            csyspath = Path(os.path.realpath("/sys/dev/block/" + cmajor))
            cmounts = [str(x) for x in (c.get("mountpoints") or []) if x]
            if not isinstance(c.get("mountpoints"), list):
                dev.reasons.append("Child mountpoint inventory is unavailable or malformed")
            try:
                cstat = os.stat(cpath)
                child_mm = "%s:%s" % (os.major(cstat.st_rdev), os.minor(cstat.st_rdev))
                if not stat.S_ISBLK(cstat.st_mode) or child_mm != cmajor:
                    dev.reasons.append("Child device node does not match inventory: " + cpath)
                elif c.get("type") == "part" and csyspath.parent == syspath and cpath.startswith("/dev/"):
                    signature_paths.append(cpath)
            except OSError:
                dev.reasons.append("Cannot inspect child device node: " + cpath)
            if c.get("type") == "part" and csyspath.parent != syspath:
                dev.reasons.append("Child partition does not belong to verified target: " + cpath)
            child_start = exact_nonnegative(read_text(csyspath / "start"))
            child_size = exact_nonnegative(c.get("size"))
            if child_start is None or child_size is None or child_size <= 0:
                dev.reasons.append("Child geometry is missing or malformed: " + cpath)
            elif child_start * 512 + child_size > dev.size:
                dev.reasons.append("Child geometry extends beyond target: " + cpath)
            try:
                holders = [x.name for x in (csyspath / "holders").iterdir()]
            except OSError:
                holders = ["unreadable-holder-state"]
            dev.children.append(Child(cpath, cmajor, int_value(read_text(csyspath / "start")) * 512,
                                      int_value(c.get("size")), cmounts, holders))
            if c.get("type") != "part" or c.get("children"):
                dev.reasons.append("Stacked/active child storage requires separate deactivation")
        # lsblk may be stale. Require its partition set to match immediate sysfs children.
        kernel_partitions = set()
        try:
            for entry in syspath.iterdir():
                try:
                    (entry / "partition").stat()
                except (FileNotFoundError, NotADirectoryError):
                    continue
                except OSError:
                    dev.reasons.append("Cannot audit a possible sysfs partition")
                    continue
                identifier = read_text(entry / "dev")
                if not re.fullmatch(r"\d+:\d+", identifier):
                    dev.reasons.append("Sysfs partition device number is missing/malformed")
                else:
                    kernel_partitions.add(identifier)
            listed_partitions = {str(child.get("maj:min")) for child in item.get("children") or [] if child.get("type") == "part"}
            if kernel_partitions != listed_partitions:
                dev.reasons.append("Sysfs and lsblk partition sets disagree; hidden/stale child topology")
        except OSError:
            dev.reasons.append("Cannot enumerate exact sysfs partition topology")
        for part in syspath.parts:
            if re.fullmatch(r"nvme\d+", part):
                dev.controller = "/dev/" + part
        if dev.controller:
            dev.protocol, dev.smart_type = "nvme", "nvme"
            dev.nsid = int_value(read_text(syspath / "nsid", read_text(syspath / "device/nsid")))
            if not dev.nsid:
                dev.reasons.append("NVMe namespace ID could not be established")
        else:
            generic = syspath / "device/scsi_generic"
            try:
                names = list(generic.iterdir())
                if len(names) == 1:
                    dev.sg = "/dev/" + names[0].name
            except OSError:
                pass
            pdt = read_text(syspath / "device/type", "0")
            if pdt != "0":
                dev.peripheral = "scsi-type-" + pdt
        # Cheap topology and ownership inputs are re-read on every gate.
        swaps = read_text("/proc/swaps", "UNREADABLE")
        if swaps == "UNREADABLE":
            dev.reasons.append("Cannot inspect swap state")
        targets = {path} | {os.path.realpath(c.path) for c in dev.children}
        target_ids = {major_minor} | {c.major_minor for c in dev.children}
        for line in swaps.splitlines()[1:]:
            fields = line.split()
            if not fields:
                continue
            swap_path = re.sub(r"\\([0-7]{3})", lambda match: chr(int(match.group(1), 8)), fields[0])
            if os.path.realpath(swap_path) in targets:
                dev.reasons.append("Target or child is active swap")
                continue
            try:
                swap_stat = os.stat(swap_path)
                number = swap_stat.st_rdev if stat.S_ISBLK(swap_stat.st_mode) else swap_stat.st_dev
                if "%s:%s" % (os.major(number), os.minor(number)) in target_ids:
                    dev.reasons.append("An active swap file/device is backed by this target")
            except OSError:
                dev.reasons.append("Cannot resolve an active swap backing device; ownership is uncertain")
        if Path("/sys/module/zfs").exists():
            dev.reasons.append("ZFS module loaded; automatic qualification held pending offline dedicated bench")
        # Mountpoints alone miss other mount namespaces and multi-device filesystems.
        # Inspect every visible namespace, deduplicating the usual single namespace.
        namespace_seen = set()
        try:
            processes = list(Path("/proc").iterdir())
        except OSError:
            processes = []
            dev.reasons.append("Cannot enumerate process mount namespaces")
        for process in processes:
            if not process.name.isdecimal():
                continue
            try:
                ns = (process / "ns/mnt").stat()
                nsid = (ns.st_dev, ns.st_ino)
                if nsid in namespace_seen:
                    continue
                mountinfo = (process / "mountinfo").read_text()
                namespace_seen.add(nsid)
            except FileNotFoundError:
                continue  # Process exited during this read-only survey.
            except (OSError, UnicodeError):
                dev.reasons.append("Cannot inspect a visible process mount namespace")
                continue
            for line in mountinfo.splitlines():
                fields = line.split()
                if len(fields) < 6 or "-" not in fields:
                    dev.reasons.append("A mount namespace returned malformed mount information")
                elif fields[2] in target_ids:
                    dev.reasons.append("Target or child is mounted in process namespace " + process.name)
        btrfs = Path("/sys/fs/btrfs")
        if btrfs.exists():
            try:
                for filesystem in btrfs.iterdir():
                    members = filesystem / "devices"
                    if not members.exists():
                        continue
                    for member in members.iterdir():
                        member_id = read_text(member / "dev")
                        if not member_id:
                            dev.reasons.append("Cannot resolve an active Btrfs member")
                        elif member_id in target_ids:
                            dev.reasons.append("Target or child is a mounted Btrfs filesystem member")
            except OSError:
                dev.reasons.append("Cannot audit mounted Btrfs member state")
        # Probe current signatures without blkid's cache or evidence files.  Even an
        # inactive pool/member signature is held: clearing it is a separate task.
        member_types = {"btrfs", "zfs_member", "lvm1_member", "lvm2_member", "bcache",
                        "bcachefs", "ceph_bluestore", "drbd", "vdo", "vmfs", "vmfs_volume_member",
                        "mpath_member", "crypto_luks"}
        if not self.runner.available("wipefs"):
            dev.reasons.append("wipefs unavailable; current storage membership cannot be audited")
        else:
            for candidate in signature_paths:
                signature = self.runner.run(["wipefs", "--no-act", "--json", candidate], timeout=30,
                                            display=verbose, announce=True)
                if signature.returncode or signature.interrupted or signature.timed_out:
                    dev.reasons.append("Current signature probe failed: " + candidate)
                    continue
                try:
                    records = parse_json(signature).get("signatures")
                    if not isinstance(records, list):
                        raise CheckError("Signature result lacks a list")
                    for record in records:
                        if not isinstance(record, dict) or not isinstance(record.get("type"), str):
                            raise CheckError("Malformed signature record")
                        kind = record["type"].lower()
                        if kind in member_types or kind.endswith("_raid_member"):
                            dev.reasons.append("Storage membership signature %s on %s requires separate disposition" %
                                               (kind, candidate))
                except CheckError:
                    dev.reasons.append("Current signatures are not machine-auditable: " + candidate)
        for candidate in [item] + (item.get("children") or []):
            cached = str(candidate.get("fstype") or "").lower()
            if cached in member_types or cached.endswith("_raid_member"):
                dev.reasons.append("Inventory reports storage membership %s; offline disposition required" % cached)
        if dev.transport in ("fc", "iscsi", "fcoe") or "virtual" in sys_path or "multipath" in sys_path:
            dev.reasons.append("Shared/virtual/fabric topology requires a dedicated external ownership procedure")
        self._enrich(dev, verbose)
        for other in nodes:
            if other.get("type") != "disk" or other.get("maj:min") == major_minor:
                continue
            same = bool(dev.wwn and str(other.get("wwn") or "").strip() == dev.wwn)
            same = same or bool(dev.serial and dev.model and str(other.get("serial") or "").strip() == dev.serial
                                and str(other.get("model") or "").strip() == dev.model)
            if dev.controller:
                other_mm = str(other.get("maj:min") or "")
                other_sys = Path(os.path.realpath("/sys/dev/block/" + other_mm))
                same_controller = Path(dev.controller).name in other_sys.parts
                if same or same_controller:
                    dev.reasons.append("Multiple namespaces/paths share the NVMe drive/controller; whole-controller ownership is unresolved")
            elif same:
                dev.aliases.append(str(other.get("name")))
        dev.reasons = list(dict.fromkeys(dev.reasons))
        if verbose:
            self.ui.say("Inventory: " + json.dumps(dataclasses.asdict(dev), ensure_ascii=True, sort_keys=True))
        return dev

    def _enrich(self, dev, verbose):
        obj, issues = self.smart(dev, announce=verbose)
        for key in ("device", "smart_status", "user_capacity", "ata_smart_data", "ata_smart_attributes",
                    "nvme_smart_health_information_log", "scsi_error_counter_log"):
            if key in obj and not isinstance(obj[key], dict):
                dev.reasons.append("Malformed telemetry object: " + key)
                return
        dtype = obj.get("device", {}).get("type", "")
        protocol = str(obj.get("device", {}).get("protocol", "")).lower()
        if protocol == "ata":
            dev.protocol = "ata"
            dev.smart_type = dtype if dtype in ("ata", "sat", "sat,12", "sat,16") else ""
        elif protocol == "scsi":
            dev.protocol, dev.smart_type = "scsi", "scsi"
        elif protocol == "nvme":
            dev.protocol = "nvme" if dev.controller else "nvme-bridge"
            dev.smart_type = dtype
        for attribute, observed in (("serial", obj.get("serial_number")),
                                    ("model", obj.get("model_name") or obj.get("product")),
                                    ("vendor", obj.get("vendor"))):
            if observed is None or observed == "":
                continue
            if not isinstance(observed, str):
                dev.reasons.append("Malformed device identity: " + attribute)
                continue
            observed = observed.strip()
            previous = getattr(dev, attribute)
            # Whitespace differences in fixed-width inquiry fields are harmless;
            # identity disagreements are not overrides of the kernel observation.
            if previous and " ".join(previous.split()) != " ".join(observed.split()):
                dev.reasons.append("Kernel and device %s disagree: %s / %s" %
                                   (attribute, previous, observed))
            setattr(dev, attribute, observed)
        dev.firmware = str(obj.get("firmware_version") or obj.get("revision") or dev.firmware)
        # SCSI logical-unit identity and ATA WWN are useful where udev omitted it.
        if not dev.wwn:
            unit_id = obj.get("logical_unit_id")
            if isinstance(unit_id, str) and unit_id.strip():
                dev.wwn = unit_id.strip()
            else:
                ata_wwn = obj.get("wwn")
                if isinstance(ata_wwn, dict):
                    numbers = [ata_wwn.get(k) for k in ("naa", "oui", "id")]
                    if all(isinstance(n, int) and not isinstance(n, bool) and n >= 0 for n in numbers):
                        naa, oui, unique = numbers
                        if naa < 16 and oui < 2 ** 24 and unique < 2 ** 36 and any(numbers):
                            dev.wwn = "0x%01x%06x%09x" % (naa, oui, unique)
        def exact_int(value):
            if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
                return value
            return None
        for attr, key in (("logical", "logical_block_size"), ("physical", "physical_block_size")):
            value = exact_int(obj.get(key))
            if key in obj and (value is None or value <= 0):
                dev.reasons.append("Malformed device geometry: " + key)
            elif value and getattr(dev, attr) and value != getattr(dev, attr):
                dev.reasons.append("Contradictory %s block sizes: kernel=%s telemetry=%s" % (attr, getattr(dev, attr), value))
            elif value:
                setattr(dev, attr, value)
        capacity = obj.get("user_capacity", {})
        reported = exact_int(capacity.get("bytes"))
        if "bytes" in capacity and (reported is None or reported <= 0):
            dev.reasons.append("Malformed device capacity")
        if reported and dev.size and reported != dev.size:
            dev.reasons.append("Kernel and device capacity disagree")
        if not dev.size and reported:
            dev.size = reported
        if "rotation_rate" in obj:
            rpm = exact_int(obj["rotation_rate"])
            if rpm is None or rpm == 1:
                dev.reasons.append("Malformed or unresolved rotational speed")
            else:
                actual_media = "ssd" if rpm == 0 else "hdd"
                if dev.media != "unknown" and dev.media != actual_media:
                    dev.reasons.append("Kernel and device rotational-media indications disagree")
                dev.rpm, dev.media = rpm, actual_media
        pdt = obj.get("device_type", {})
        if isinstance(pdt, dict) and "scsi_value" in pdt:
            if exact_int(pdt["scsi_value"]) is None:
                dev.reasons.append("Malformed SCSI peripheral device type")
            elif pdt["scsi_value"] != 0:
                dev.peripheral = "scsi-type-" + str(pdt["scsi_value"])
        # SMART success is a required observation, not the absence of a failure bit.
        passed = obj.get("smart_status", {}).get("passed")
        if passed is not True and passed is not False:
            dev.reasons.append("Current health assessment is unavailable or malformed")
        attribute_table = obj.get("ata_smart_attributes", {}).get("table", [])
        if not isinstance(attribute_table, list):
            dev.reasons.append("Malformed ATA health-attribute table")
            return
        for entry in attribute_table:
            if not isinstance(entry, dict) or not isinstance(entry.get("raw"), dict):
                dev.reasons.append("Malformed ATA health attribute")
                return
            if exact_int(entry.get("id")) is None or exact_int(entry["raw"].get("value")) is None:
                dev.reasons.append("ATA health attribute lacks an exact numeric value")
                return
        for kind, counters in obj.get("scsi_error_counter_log", {}).items():
            if not isinstance(counters, dict):
                dev.reasons.append("Malformed SCSI error counters: " + str(kind))
                return
            if "total_uncorrected_errors" in counters and exact_int(counters["total_uncorrected_errors"]) is None:
                dev.reasons.append("Malformed SCSI uncorrected-error count")
                return
        for name in ("critical_warning", "media_errors", "num_err_log_entries", "percentage_used", "available_spare"):
            nv = obj.get("nvme_smart_health_information_log", {})
            if name in nv and exact_int(nv[name]) is None:
                dev.reasons.append("Malformed NVMe health counter: " + name)
                return
        if "scsi_grown_defect_list" in obj and exact_int(obj["scsi_grown_defect_list"]) is None:
            dev.reasons.append("Malformed grown-defect count")
            return
        dev.health = decode_health(obj)
        if dev.health.get("invalid"):
            dev.reasons.append("Health telemetry contains malformed or unavailable numeric fields")
        if not obj:
            dev.reasons.append("Identity/health passthrough unavailable")
        if obj.get("smart_status", {}).get("passed") is False or dev.health.get("critical_warning", 0):
            dev.reasons.append("Current health failure requires diagnosis before qualification")
        if dev.protocol == "ata":
            capabilities = obj.get("ata_smart_data", {}).get("capabilities", {})
            if isinstance(capabilities, dict):
                supported = capabilities.get("self_tests_supported")
                dev.selftest_supported = supported if isinstance(supported, bool) else None
        elif dev.protocol == "nvme":
            capabilities = obj.get("nvme_optional_admin_commands", {})
            if isinstance(capabilities, dict):
                supported = capabilities.get("self_test")
                dev.selftest_supported = supported if isinstance(supported, bool) else None
        if dev.protocol not in ("ata", "scsi", "nvme"):
            dev.reasons.append("Command set is not established as native ATA/SCSI/NVMe")
        if issues and any(x in issues for x in ("invalid invocation", "device open/identity failed", "a command failed")):
            dev.reasons.append("One or more health/identity commands failed; inspect before active qualification")

    def revalidate(self, expected):
        current = self.discover(expected.path, verbose=False)
        if current.identity() != expected.identity():
            raise CheckError("Target identity, geometry, instance or controller changed; binding invalidated")
        for attribute in ("vendor", "firmware", "protocol", "transport", "media", "rpm", "readonly", "zoned", "peripheral", "sg"):
            if getattr(current, attribute) != getattr(expected, attribute):
                raise CheckError("Target %s changed; the approved procedure is no longer valid" % attribute)
        running, _record, _status = selftest_state(self.last_smart, current.protocol)
        if running is True:
            raise CheckError("An autonomous self-test is active; no overlapping workload or removal is authorized")
        if running is None and current.selftest_supported is not False:
            raise CheckError("Autonomous self-test activity cannot be established; no overlapping workload is authorized")
        busy = current.mounts + current.holders + current.reasons
        busy += ["multipath alias " + x for x in current.aliases]
        for child in current.children:
            busy += child.mounts + child.holders
        if busy:
            raise CheckError("Target is not exclusively eligible: " + "; ".join(busy))
        if not self.runner.available("fuser"):
            raise CheckError("fuser unavailable: process-user gate cannot be completed")
        paths = [current.path] + [c.path for c in current.children]
        result = self.runner.run(["fuser"] + paths, timeout=15, display=False, announce=True)
        if result.returncode not in (0, 1) or result.interrupted or result.timed_out or result.truncated:
            raise CheckError("Process-user check failed")
        if result.returncode == 1 and result.stderr.strip():
            raise CheckError("Process-user check reported diagnostic errors")
        users = {int(x) for x in re.findall(r"\b\d+\b", result.stdout)}
        if result.returncode == 0 and not users:
            raise CheckError("Process-user check found use without an auditable PID")
        if users - {os.getpid()}:
            raise CheckError("Other processes hold target: " + ", ".join(str(x) for x in sorted(users - {os.getpid()})))
        if not self.runner.simulated:
            # A momentary kernel exclusive claim catches uses such as detached mounts.
            # Do not retain it: native tools may need their own O_EXCL open.
            try:
                exclusive = os.open(current.path, os.O_RDONLY | os.O_EXCL | os.O_NONBLOCK | getattr(os, "O_CLOEXEC", 0))
                try:
                    opened = os.fstat(exclusive)
                    actual = "%s:%s" % (os.major(opened.st_rdev), os.minor(opened.st_rdev))
                    if not stat.S_ISBLK(opened.st_mode) or actual != current.major_minor:
                        raise CheckError("Exclusive-open target binding changed")
                finally:
                    os.close(exclusive)
            except OSError as exc:
                raise CheckError("Kernel exclusive-use probe failed: %s" % exc)
        return current


def brand_flags(device, declared=""):
    text = " ".join((device.vendor, device.model, declared)).upper()
    tokens = set(re.findall(r"[A-Z0-9]+", text))
    flags = set()
    if tokens & {"EMC", "DGC", "CLARIION", "SYMMETRIX"}:
        flags.add("emc")
    if "SUN" in tokens or re.search(r"SUN\d+(?:\.\d+)?[GMT]?", device.model.upper()):
        flags.add("sun")
    if tokens & {"HP", "HPE", "HEWLETT"} or any(model in text for model in KNOWN_HP_MODELS):
        flags.add("hpe")
    return flags


def hardware_policy(device, config):
    reasons = []
    limitations = []
    flags = brand_flags(device, config.brand)
    if flags & {"emc", "sun"}:
        reasons.append("Workshop OEM restriction: " + ", ".join(sorted(flags & {"emc", "sun"})))
    if device.logical not in (512, 4096):
        reasons.append("Logical format %s B is outside this program's 512/4096 qualification path" % device.logical)
    if device.peripheral != "disk":
        reasons.append("Endpoint is %s, not an established ordinary disk data endpoint" % device.peripheral)
    if device.readonly and config.profile in ("metadata", "hdd", "ssd"):
        reasons.append("Device is reported read-only; no attempt to disable protection")
    if device.size <= 0 or not device.logical or device.size % device.logical:
        reasons.append("Missing, invalid or contradictory capacity/alignment")
    if not device.unique_id():
        reasons.append("Unique physical identity is unavailable")
    if device.zoned not in ("none", ""):
        reasons.append("Zoned/unknown zone model is not qualified by this conventional-block workflow")
    reasons += device.reasons
    reasons += ["Multiple access paths require external ownership coordination"] if device.aliases else []
    if device.mounts or device.holders or any(c.mounts or c.holders for c in device.children):
        reasons.append("Mounted or held target/child storage")
    if reasons:
        return Policy("inventory", list(dict.fromkeys(reasons)), limitations)
    profile = config.profile
    if "hpe" in flags and profile in ("hdd", "ssd"):
        profile = "metadata"
        limitations.append("HP/HPE metadata-only restriction overrides the requested payload-writing profile")
    if profile == "hdd" and device.media != "hdd":
        raise CheckError("HDD write profile conflicts with observed media type; choose a matching profile")
    if profile == "ssd" and device.media != "ssd":
        raise CheckError("SSD sample profile conflicts with observed media type; choose a matching profile")
    if config.discard and (profile != "ssd" or "hpe" in flags):
        raise CheckError("Discard is permitted only for an eligible explicitly selected SSD sample profile")
    if config.remove != "none" and profile == "inventory":
        raise CheckError("Inventory-only mode cannot authorize removal")
    return Policy(profile, [], limitations)



# Embedded routing data is deliberately separate from the fixed command executor.
# These are supplied-document routes, not a current compatibility database.
POLICY_SOURCES = {
    "project": "Project safety policy: 512/4096 only; EMC/Sun inventory; HPE no payload writes",
    "allocation": "Field Services Workshop Allocation, supplied copy, sections 4.2/5.1, pp. 10/11",
    "wiki": "Disk Testing Procedure, supplied internal wiki snapshot; several branches unfinished",
    "emc-training": "Lakrisi Training day EMC, 26 June 2025, pp. 1-2",
    "emc-matrix": "VNX/CLARiiON/Celerra compatibility matrix, 28 February 2020; current revision unverified",
    "vnx1": "EMC Disk Test for EraseIT, supplied Gen1 guide, pp. 1-8",
    "vnx2": "VNX2Gen Disk Test, supplied Gen2 example, pp. 1-4",
    "sun-solaris": "Solaris Disk Testing2, supplied Publisher procedure, rendered pp. 1-7",
    "sun-fc": "Testing SUN FC Drives, supplied FC-AL procedure, pp. 1-21",
}


def _platform(title, station, requirements, sources):
    return {"title": title, "station_hint": station, "requirements": requirements, "sources": sources}


PLATFORMS = {
    "unknown": _platform("Unresolved intended deployment", "Identify the intended system before qualification",
        ["Match physical part/carrier and intended deployment; interface and sector size are insufficient."], ["allocation"]),
    "generic-linux": _platform("Generic directly attached Linux bench", "Audited Linux host with supported direct physical-device access",
        ["The operator must establish that this Linux route fits the intended deployment.",
         "All measured identity, ownership, geometry, health and capability gates remain mandatory."], ["project", "allocation", "wiki"]),
    "dell-poweredge": _platform("Dell PowerEdge server acceptance", "Compatible PowerEdge test server",
        ["Verify part/generation and required vendor diagnostics.",
         "Resolve MD/storage-intended parts against the array policy before selecting a server."], ["wiki", "allocation"]),
    "hp-proliant": _platform("HP/HPE ProLiant acceptance", "Matching ProLiant generation and HP Insight Diagnostics",
        ["Follow the reviewed platform volume/diagnostics lifecycle.",
         "The project no-payload-write restriction is not bypassed by selecting this route."], ["wiki", "project"]),
    "hpe-unspecified": _platform("Unresolved HP/HPE offering", "Identify server versus storage offering and approved fixture",
        ["An HP/HPE brand alone does not identify ProLiant versus MSA or another offering."], ["allocation", "project"]),
    "ibm-system-x": _platform("IBM System x acceptance", "Compatible x3650 generation and reviewed DSA procedure",
        ["Resolve physical disk-to-controller mapping and per-disk virtual drive ownership before vendor testing."], ["wiki"]),
    "dell-equallogic": _platform("Dell EqualLogic acceptance", "Compatible EqualLogic rack and approved station procedure",
        ["ONE DISK AT A TIME on the station; per-device local locks do not enforce this array resource limit.",
         "Verify the station's actual test and result logic; the referenced script was not supplied."], ["wiki"]),
    "emc-unspecified": _platform("Unresolved Dell EMC family", "Identify the exact array family and compatible fixture",
        ["Match carrier TLA, marketing part, enclosure, platform and current OE compatibility before insertion.",
         "Do not infer test eligibility from unbound status; system disks require independent protection."], ["emc-training", "emc-matrix"]),
    "emc-vnx1": _platform("EMC VNX/CLARiiON Gen1", "Compatible Gen1 array with a reviewed service procedure",
        ["Verify current TLA/marketing part/OE/enclosure compatibility before insertion.",
         "Protect OS disks, including the documented first four VNX disks even if unbound.",
         "Correlate physical part, LUN, completed background verification and interval logs; Gen2 differs."], ["emc-training", "emc-matrix", "vnx1"]),
    "emc-vnx2": _platform("EMC VNX Gen2", "Compatible VNX2 array with a reviewed Gen2 procedure",
        ["Verify minimum OE and exact part/enclosure compatibility before insertion; the supplied matrix is historical.",
         "Protect OS disks and map physical part to temporary RAID group/LUN.",
         "Gen1 bind/cleanup commands are not assumed valid; completed verify still requires log assessment."], ["emc-training", "emc-matrix", "vnx2"]),
    "emc-vnxe": _platform("EMC VNXe acceptance", "Compatible VNXe test system",
        ["The supplied training requires VNXe acceptance; the Gen1 guide excludes VNXe."], ["emc-training", "vnx1"]),
    "emc-unity": _platform("EMC Unity acceptance", "Compatible original Unity array",
        ["Verify exact part, enclosure, drive role and minimum OE.",
         "The supplied wiki lacks a complete acceptance/cleanup sequence; obtain a reviewed procedure."], ["wiki", "emc-matrix"]),
    "emc-unity-xt": _platform("EMC Unity XT acceptance", "Compatible Unity XT array",
        ["Do not assume original Unity compatibility applies to Unity XT.",
         "Obtain current part/OE compatibility and a complete reviewed test/cleanup procedure."], ["wiki", "emc-matrix"]),
    "emc-specialist": _platform("EMC Data Domain / Isilon / other specialist storage", "Storage specialist and exact platform fixture",
        ["Confirm platform-specific compatibility/licensing and reviewed acceptance; VNX/Unity procedures are not substitutes."], ["emc-training"]),
    "ibm-san-v": _platform("IBM Storwize / SAN V", "Matching V3700/V5000/V7000 generation",
        ["Verify code level, part compatibility, quorum/member protection and reviewed certify/array lifecycle."], ["wiki", "allocation"]),
    "ibm-san-ds": _platform("IBM SAN DS", "Compatible DS3524/DS3512 and SANtricity fixture",
        ["Validate media-scan completion and interval events; configuration wiping does not prove full overwrite."], ["wiki", "allocation"]),
    "ibm-fibre": _platform("IBM Fibre DS", "Compatible DS4700/SANtricity fixture",
        ["Array/DAC-store actions need platform ownership beyond a local disk lock."], ["wiki", "allocation"]),
    "sun-solaris": _platform("Sun Solaris server disk", "Compatible Solaris/SUE server and approved handling procedure",
        ["Identify newly inserted disk, actual VTOC/EFI label and required destructive analyze/verify context.",
         "format-menu verify and analyze-menu verify have different meanings; use the reviewed procedure."], ["sun-solaris", "project"]),
    "sun-fc": _platform("Sun FC-AL disk", "Compatible Solaris FC-AL fixture; supplied example uses V490/SUE",
        ["FC transport alone does not establish this route; confirm Sun part and FC-AL topology.",
         "Preserve label/defect baseline, whole-disk verify evidence and safe unconfiguration requirements."], ["sun-fc", "project"]),
    "sun-unspecified": _platform("Unresolved Sun offering", "Identify the applicable Solaris or storage fixture",
        ["A Linux scan does not replace the documented Sun acceptance route."], ["sun-solaris", "sun-fc", "project"]),
    "netapp": _platform("NetApp acceptance", "Storage specialist and compatible NetApp fixture",
        ["The supplied wiki branch is unfinished; obtain an approved complete procedure before execution."], ["wiki", "allocation"]),
    "array-unspecified": _platform("Other or unresolved dedicated storage", "Exact intended storage system and specialist",
        ["Dedicated-storage/SAN purchases require the applicable storage system, not a generic server."], ["allocation"]),
}

POLICY_MAX_BYTES = 128 * 1024
POLICY_MATCH_FIELDS = ("vendor", "model", "serial", "firmware", "protocol", "transport", "media",
                       "brand", "platform", "part_number", "context", "vendor_prefix", "model_prefix")


def policy_object(value, required, optional, label):
    if not isinstance(value, dict):
        raise CheckError(label + " must be an object")
    keys = set(value)
    missing, unknown = set(required) - keys, keys - set(required) - set(optional)
    if missing or unknown:
        raise CheckError("%s invalid keys: missing=%s unknown=%s" % (label, sorted(missing), sorted(unknown)))
    return value


def policy_string(value, label, maximum=2000, identifier=False):
    if not isinstance(value, str) or not value or len(value) > maximum or any(ord(c) < 32 or ord(c) == 127 for c in value):
        raise CheckError(label + " must be nonempty bounded text without control characters")
    if identifier and not re.fullmatch(r"[a-z][a-z0-9-]{0,63}", value):
        raise CheckError(label + " must be a lowercase identifier (letters, digits, hyphens; <=64 characters)")
    return value


def policy_strings(value, label, maximum=32, identifiers=False):
    if not isinstance(value, list) or not 1 <= len(value) <= maximum:
        raise CheckError(label + " must be a nonempty bounded list")
    result = [policy_string(v, label, 2000, identifiers) for v in value]
    if len(set(result)) != len(result):
        raise CheckError(label + " has duplicate entries")
    return result


def validate_policy_document(document):
    policy_object(document, ("schema_version", "policy_id", "sources", "platforms", "rules"), ("description",), "Policy")
    if type(document["schema_version"]) is not int or document["schema_version"] != 1:
        raise CheckError("Unsupported policy schema_version; expected exact integer 1")
    policy_string(document["policy_id"], "policy_id", identifier=True)
    if "description" in document:
        policy_string(document["description"], "description")
    for key, limit in (("sources", 64), ("platforms", 64), ("rules", 256)):
        if not isinstance(document[key], list) or len(document[key]) > limit:
            raise CheckError("Policy %s must be a list of at most %s entries" % (key, limit))
    sources = set(POLICY_SOURCES)
    for entry in document["sources"]:
        policy_object(entry, ("id", "title", "revision"), ("reference",), "Source")
        sid = policy_string(entry["id"], "Source id", identifier=True)
        if sid in sources:
            raise CheckError("Duplicate/reserved source id: " + sid)
        sources.add(sid)
        for name in ("title", "revision", "reference"):
            if name in entry:
                policy_string(entry[name], "Source " + name)
    def check_sources(entry, label):
        refs = policy_strings(entry["sources"], label + " sources", identifiers=True)
        if not set(refs) <= sources:
            raise CheckError(label + " cites unknown source identifiers")
    platforms = set(PLATFORMS)
    for entry in document["platforms"]:
        policy_object(entry, ("id", "title", "station_hint", "requirements", "sources"), (), "Platform")
        pid = policy_string(entry["id"], "Platform id", identifier=True)
        if not pid.startswith("site-") or pid in platforms:
            raise CheckError("New platforms need a unique site- prefix; built-in routes cannot be replaced")
        platforms.add(pid)
        for name in ("title", "station_hint"):
            policy_string(entry[name], "Platform " + name)
        policy_strings(entry["requirements"], "Platform requirements")
        check_sources(entry, "Platform")
    rules = set()
    for entry in document["rules"]:
        policy_object(entry, ("id", "match", "effect", "reason", "sources"), (), "Rule")
        rid = policy_string(entry["id"], "Rule id", identifier=True)
        if rid in rules:
            raise CheckError("Duplicate rule id: " + rid)
        rules.add(rid)
        policy_string(entry["reason"], "Rule reason")
        check_sources(entry, "Rule")
        policy_object(entry["match"], (), POLICY_MATCH_FIELDS, "Rule match")
        for name, values in entry["match"].items():
            policy_strings(values, "Rule match " + name)
        effect = policy_object(entry["effect"], (),
                               ("max_profile", "route_to", "require_full_write", "forbid_discard", "forbid_remove"), "Rule effect")
        if not effect:
            raise CheckError("Rule effect cannot be empty")
        if "max_profile" in effect and effect["max_profile"] not in ("inventory", "read", "metadata"):
            raise CheckError("max_profile may only restrict to inventory, read or metadata")
        if "route_to" in effect and (not isinstance(effect["route_to"], str) or effect["route_to"] not in platforms or effect["route_to"] == "generic-linux"):
            raise CheckError("route_to must name a known manual route; it cannot enable generic Linux")
        for name in ("require_full_write", "forbid_discard", "forbid_remove"):
            if name in effect and effect[name] is not True:
                raise CheckError(name + " is restrictive only and must be true")
    return document


def read_policy_file(filename):
    """Read one immutable, bounded snapshot via no-follow directory descriptors.

    Privileged runs require root-owned files and ancestors. A root-owned sticky
    temporary parent is allowed, but the contained policy directory/file must
    still be owned by the effective user/root and not group/world writable.
    """
    if not sys.platform.startswith("linux"):
        raise CheckError("Policy trust checks require Linux")
    absolute = os.path.abspath(filename)
    parts = Path(absolute).parts[1:]
    if not parts:
        raise CheckError("Policy path must name a regular file")
    allowed_owners = {0} if os.geteuid() == 0 else {0, os.geteuid()}
    def trusted(st, directory):
        if st.st_uid not in allowed_owners:
            raise CheckError("Policy path ownership is not trusted for this effective user")
        writable = st.st_mode & 0o022
        sticky_root = directory and st.st_uid == 0 and st.st_mode & stat.S_ISVTX
        if writable and not sticky_root:
            raise CheckError("Policy file/ancestor is group/world writable")
    directory = os.open("/", os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    fd = None
    try:
        trusted(os.fstat(directory), True)
        for part in parts[:-1]:
            child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=directory)
            try:
                trusted(os.fstat(child), True)
            except BaseException:
                os.close(child)
                raise
            os.close(directory)
            directory = child
        fd = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK, dir_fd=directory)
        before = os.fstat(fd)
        trusted(before, False)
        if not stat.S_ISREG(before.st_mode) or before.st_size > POLICY_MAX_BYTES:
            raise CheckError("Policy must be a regular file of at most 128KiB")
        chunks = []
        total = 0
        while total <= POLICY_MAX_BYTES:
            chunk = os.read(fd, min(16384, POLICY_MAX_BYTES + 1 - total))
            if not chunk:
                break
            chunks.append(chunk)
            total += len(chunk)
        after = os.fstat(fd)
        if total > POLICY_MAX_BYTES or (before.st_size, before.st_mtime_ns, before.st_ctime_ns) != (after.st_size, after.st_mtime_ns, after.st_ctime_ns):
            raise CheckError("Policy changed while reading or exceeded 128KiB; no device command authorized")
        raw = b"".join(chunks)
        try:
            text = raw.decode("utf-8", "strict")
        except UnicodeError as exc:
            raise CheckError("Policy must be UTF-8 JSON: " + str(exc))
        document = parse_json(CommandResult(["policy-file", absolute], 0, text))
        validate_policy_document(document)
        return document, hashlib.sha256(raw).hexdigest(), absolute
    except OSError as exc:
        raise CheckError("Cannot securely read policy file: " + str(exc))
    finally:
        if fd is not None:
            os.close(fd)
        os.close(directory)


def platform_catalog(config):
    result = dict(PLATFORMS)
    for item in config.policy_data.get("platforms", []):
        result[item["id"]] = item
    return result


def announce_policy_snapshot(config, ui):
    if config.policy_file:
        ui.say("Validated policy snapshot %s; SHA256=%s; loaded once for this plan" %
               (config.policy_data["policy_id"], config.policy_digest))
        if config.audit_output == "full":
            ui.raw(json.dumps(config.policy_data, indent=2, ensure_ascii=True, sort_keys=True) + "\n")


def rule_matches(rule, device, config):
    for name, values in rule["match"].items():
        attribute = name[:-7] if name.endswith("_prefix") else name
        actual = getattr(config, attribute) if attribute in ("brand", "platform", "part_number", "context") else getattr(device, attribute)
        if name.endswith("_prefix"):
            if not any(actual.startswith(value) for value in values):
                return False
        elif actual not in values:
            return False
    return True


def routing_decision(device, config):
    catalog = platform_catalog(config)
    if config.platform not in catalog:
        raise CheckError("Unknown platform id %r; use --list-platforms or an explicit validated policy file" % config.platform)
    reasons, manual_routes, matches = [], [], []
    caps = []
    full_write = config.full_write_required == "yes"
    forbid_discard = forbid_remove = False
    if config.platform != "generic-linux":
        manual_routes.append(config.platform)
        reasons.append("Intended platform %s requires classification/manual handoff; this executor qualifies only generic-linux" % config.platform)
    if config.part_match == "no" or config.system_match == "no":
        reasons.append("Operator reported a part or intended-system mismatch; resolve with the responsible workshop/Logistics owner")
    if config.context == "company":
        def recorded(value):
            return bool(value.strip()) and value.strip().lower() not in ("unknown", "unavailable", "none", "n/a")
        required = ((recorded(config.order_ref), "QO reference"), (recorded(config.part_number), "physical/carrier part number"),
                    (config.order_reviewed == "yes", "QO specifications and additional instructions reviewed"),
                    (config.part_match == "yes", "part-to-order/matrix match"),
                    (recorded(config.target_system), "intended target system"),
                    (config.system_match == "yes", "test system appropriate to intended deployment"),
                    (config.full_write_required in ("yes", "no"), "oldest/rarest or order-specific full write/read requirement resolved"))
        reasons += ["Company prerequisite not attested: " + label for ready, label in required if not ready]
        if "hpe" in brand_flags(device, config.brand) and config.platform == "generic-linux":
            manual_routes.append("hpe-unspecified")
            reasons.append("Company HP/HPE acceptance needs the exact offering/platform route, not a generic metadata result")
    flags = brand_flags(device, config.brand)
    if "emc" in flags and config.platform == "generic-linux":
        manual_routes.append("emc-unspecified")
    if "sun" in flags and config.platform == "generic-linux":
        manual_routes.append("sun-unspecified")
    for rule in config.policy_data.get("rules", []):
        if not rule_matches(rule, device, config):
            continue
        matches.append(rule)
        effect = rule["effect"]
        if "route_to" in effect:
            manual_routes.append(effect["route_to"])
            reasons.append("Policy %s requires manual route %s: %s" % (rule["id"], effect["route_to"], rule["reason"]))
        if "max_profile" in effect:
            caps.append(effect["max_profile"])
        full_write = full_write or effect.get("require_full_write", False)
        forbid_discard = forbid_discard or effect.get("forbid_discard", False)
        forbid_remove = forbid_remove or effect.get("forbid_remove", False)
    if device.logical not in (512, 4096):
        reasons.append("Unsupported logical length: collect native identity/capacity/health and use a reviewed specialist route; never convert automatically")
    if manual_routes:
        reasons.append("Manual handoff is informational only: no SSH connection, remote program or array mutation will be executed")
    return {"reasons": list(dict.fromkeys(reasons)), "routes": list(dict.fromkeys(manual_routes)),
            "matches": matches, "caps": caps, "full_write": full_write,
            "forbid_discard": forbid_discard, "forbid_remove": forbid_remove}


def derive_policy(device, config):
    route = routing_decision(device, config)
    # A blocked/manual route must still collect inventory even when the requested
    # workload would otherwise be incompatible with the endpoint's media class.
    local_config = dataclasses.replace(config, profile="inventory", discard=False, remove="none") if route["reasons"] else config
    policy = hardware_policy(device, local_config)
    policy.reasons += route["reasons"]
    if route["reasons"]:
        policy.profile = "inventory"
    for cap in route["caps"]:
        # Restrictions remove actions. They never promote read->metadata and
        # never transform an HDD payload test into an SSD payload test.
        allowed = {"inventory": ("inventory",), "read": ("inventory", "read"),
                   "metadata": ("inventory", "read", "metadata")}[cap]
        if policy.profile not in allowed:
            policy.profile = cap
            policy.limitations.append("Selected policy restricts the effective profile to " + cap)
    if config.discard and policy.profile not in ("ssd", "inventory"):
        policy.reasons.append("The restricted profile no longer permits requested discard; revise settings before any qualification")
        policy.profile = "inventory"
    if route["forbid_discard"] and config.discard:
        policy.reasons.append("Policy forbids the requested discard; revise settings before any qualification")
        policy.profile = "inventory"
    if route["forbid_remove"] and config.remove != "none":
        policy.reasons.append("Policy forbids the requested removal; revise settings before any qualification")
        policy.profile = "inventory"
    if route["full_write"] and policy.profile != "hdd":
        policy.reasons.append("Full exposed-range write AND comparison are required; the selected/permitted profile cannot satisfy this requirement. No automatic promotion or bypass.")
        policy.profile = "inventory"
    if policy.profile == "inventory" and config.profile != "inventory" and not policy.reasons:
        policy.reasons.append("Restrictive policy permits inventory only")
    policy.reasons = list(dict.fromkeys(policy.reasons))
    return policy


def print_routing(device, config, ui):
    route = routing_decision(device, config)
    catalog = platform_catalog(config)
    ui.say("Scope=%s; intended platform=%s (%s)" % (config.context, config.platform, catalog[config.platform]["title"]))
    ui.say("Company acceptance: NOT DETERMINED by this program. Company work still requires applicable manual review and a D365 record.")
    if config.context == "company":
        ui.say("Operator attestations, not measured proof: QO=%s; part=%s; instructions reviewed=%s; part/matrix match=%s; target system=%s; system match=%s; full-write requirement=%s" %
               (config.order_ref or "unavailable", config.part_number or "unavailable", config.order_reviewed,
                config.part_match, config.target_system or "unavailable", config.system_match, config.full_write_required))
    if config.policy_file:
        ui.say("Frozen policy=%s; schema=1; SHA256=%s; path=%s" % (config.policy_data["policy_id"], config.policy_digest, config.policy_file))
    else:
        ui.say("Routing uses embedded policy only; no implicit external configuration was loaded.")
    for rule in route["matches"]:
        ui.say("Matched restrictive rule %s: %s; effect=%s; sources=%s" %
               (rule["id"], rule["reason"], json.dumps(rule["effect"], sort_keys=True), ",".join(rule["sources"])), "WARN")
    if len(route["routes"]) > 1:
        ui.say("Multiple manual routes remain: resolve the part/platform classification; no first-match override is used.", "WARN")
    for pid in route["routes"]:
        entry = catalog[pid]
        ui.say("HANDOFF %s: %s; station: %s" % (pid, entry["title"], entry["station_hint"]), "WARN")
        for instruction in entry["requirements"]:
            ui.say("Required before platform work: " + instruction, "WARN")
        for sid in entry["sources"]:
            source = POLICY_SOURCES.get(sid)
            if source is None:
                source = next((item["title"] + " | revision=" + item["revision"] for item in config.policy_data.get("sources", []) if item["id"] == sid), "unresolved reference")
            ui.say("Route source %s: %s" % (sid, source))
    if route["routes"]:
        ui.say("Remote work is a separate reviewed session. Establish the approved station and ownership before login, then re-audit there; this program never selects a host or invokes SSH.")


def audit_context(config, device, ui):
    config.context = ui.question("Result context", config.context, ("technical", "company"),
                                 hint="technical is a scoped Linux result; company adds QO/intended-system attestations and still needs manual acceptance.")
    ids = tuple(platform_catalog(config))
    ui.say("Intended platform choices: " + ", ".join(ids))
    config.platform = ui.question("Intended deployment/platform", config.platform, ids,
        hint="This is not detected from SATA/SAS/NVMe. unknown is inventory only; generic-linux must be justified by intended deployment. Other routes are manual handoff.")
    if config.context == "company":
        config.order_ref = ui.question("Quality Order reference", config.order_ref or "unknown")
        config.part_number = ui.question("Physical/carrier part number", config.part_number or "unknown")
        config.order_reviewed = ui.question("QO specifications and all additional instructions reviewed", config.order_reviewed, ("unknown", "yes", "no"))
        config.part_match = ui.question("Physical part matches order and required part/matrix relationships", config.part_match, ("unknown", "yes", "no"))
        config.target_system = ui.question("Intended target system/platform record", config.target_system or "unknown")
        config.system_match = ui.question("This test system satisfies the intended deployment requirement", config.system_match, ("unknown", "yes", "no"))
    config.full_write_required = ui.question("Order/age/rarity requires every exposed sector writable and readable", config.full_write_required, ("unknown", "yes", "no"),
        hint="yes requires the existing HDD full-write/compare profile. It cannot promote an SSD sample or HPE metadata route into full write permission.")
    for attr in ("order_ref", "part_number", "target_system"):
        if getattr(config, attr).strip().lower() == "unknown":
            setattr(config, attr, "")
    return config


def aligned_ranges(size, block_size=4 * MIB, logical=512):
    """Exact main region plus aligned remainder, with no gap or overlap."""
    if logical not in (512, 4096) or size <= 0 or size % logical or block_size % logical:
        raise CheckError("Invalid direct-I/O range geometry")
    main = size // block_size * block_size
    ranges = []
    if main:
        ranges.append((0, main, block_size))
    if size - main:
        ranges.append((main, size - main, logical))
    return ranges


def scratch_layout(device, requested):
    start = MIB
    reserve = 2 * MIB  # GPT ends and deliberately generous alignment margin.
    size = min(requested, device.size - start - reserve)
    size = size // device.logical * device.logical
    if size < 32 * MIB:
        raise CheckError("Insufficient space for a >=32 MiB temporary ext4 test partition")
    return start, size


def build_plan(device, config, policy=None):
    policy = policy or derive_policy(device, config)
    if policy.profile == "inventory":
        return [Step("inventory", "Collect supported identity, capacity and diagnostic information only"),
                Step("post", "Report inventory restrictions and observed health; no qualification")]
    steps = [Step("baseline", "Capture supported native baseline diagnostics")]
    if config.self_test in ("short", "both"):
        steps.append(Step("short", "Start short self-test and verify a fresh completion result"))
    if policy.profile in ("metadata", "hdd", "ssd"):
        scratch_layout(device, config.scratch_bytes)
        steps.append(Step("prepare", "Audit/clear old signatures; create GPT and bounded scratch partition", True))
        if policy.profile in ("hdd", "ssd"):
            steps.append(Step("front", "Write and compare one bounded scratch-partition sample", True))
        steps += [Step("filesystem", "Create ext4 with nodiscard; check unmounted using e2fsck -fn", True),
                  Step("teardown", "Flush partition; clear its signatures, then partition table", True)]
    if policy.profile == "hdd":
        steps.append(Step("zero", "Write exactly the exposed capacity with zeroes", True))
        steps.append(Step("compare", "Read and compare every exposed byte with zeroes"))
    else:
        if policy.profile == "ssd":
            steps.append(Step("tail", "Write and compare one bounded tail sample through the last LBA", True))
        steps.append(Step("read", "Direct-read the complete exposed logical address range"))
    if config.self_test in ("long", "both"):
        steps.append(Step("long", "Start extended self-test and verify a fresh completion result"))
    if config.discard:
        steps.append(Step("discard", "Optional final full-target discard AFTER verification/read", True))
    steps.append(Step("post", "Repeat diagnostics; compare health and exact byte coverage"))
    if config.remove != "none":
        steps.append(Step("remove", "Quiesce, flush and detach the approved local SCSI target", True))
    return steps


def print_plan(device, config, policy, steps, ui):
    ui.say("DISKTEST %s — %s" % (VERSION, "SIMULATION; NO HARDWARE COMMANDS" if config.simulate else "LIVE DEVICE PLAN"), "STEP")
    ui.say("Target %s | model %s | serial %s | ID %s" % (device.path, device.model, device.serial, device.unique_id()))
    ui.say("%s / %s / %s | logical=%s physical=%s | %s" %
           (device.protocol, device.transport, device.media, device.logical, device.physical, size_text(device.size)))
    print_routing(device, config, ui)
    ui.say("Requested profile=%s; effective profile=%s; self-test=%s; discard=%s; remove=%s" %
           (config.profile, policy.profile, config.self_test, config.discard, config.remove))
    for msg in policy.reasons + policy.limitations:
        ui.say(msg, "WARN")
    if policy.profile in ("hdd", "ssd", "metadata"):
        ui.say("DESTRUCTIVE: existing partition information/files will be lost. Metadata-only is not data-preserving.", "WARN")
    ui.say("512 and 4096 logical bytes supported. EMC/DGC and Sun restrictions are inventory-only; HP/HPE payload writes forbidden.")
    ui.say("Output stays on this terminal. /run/drivecheck holds control locks only, never test evidence or resume logs.")
    ui.say("Audit output=%s: %s" % (config.audit_output, "every native stdout/stderr body, including machine JSON" if config.audit_output == "full" else "every exact command; repeated safety bodies suppressed; smartctl.output rendered from the same JSON query"))
    ui.say("No concurrent hotplug, external raw writers, shared initiators or automatic pool activation may target this device.")
    ui.say("Locks coordinate this program locally; controller/power/error-recovery effects can still affect neighbouring drives.")
    ui.say("No persistent resume checkpoint. A process death requires a new identity audit and new plan.")
    ui.say("Command deadline=%ss (0=none); self-test deadline=%ss; polling=%ss; silent heartbeat=%ss; stage pauses=%s" %
           (config.timeout, config.selftest_timeout, config.poll_seconds, config.heartbeat, config.step))
    ui.say("fio emits machine-safe final JSON with elapsed heartbeats during work; dd emits native transfer progress. ETA is unknown until measurable progress exists.")
    for number, step in enumerate(steps, 1):
        ui.say("%02d %-10s %s%s" % (number, step.key, "[MUTATION] " if step.mutation else "", step.title))
    if policy.profile in ("metadata", "hdd", "ssd"):
        start, size = scratch_layout(device, config.scratch_bytes)
        ui.say("Scratch range: start=%s bytes, length=%s bytes; sample cap=%s bytes" % (start, size, config.sample_bytes))
    if policy.profile == "ssd":
        ui.say("SSD writes are samples only; full logical reading does not prove every physical NAND page or advertised storage cell.")
    if config.max_temperature is not None:
        ui.say("Temperature limit %.1fC is checked before operations and during self-test polls; it is not continuous protection during a long dd/fio operation." % config.max_temperature, "WARN")
    if config.remove != "none":
        ui.say("Physical slot=%s; hotplug confirmation=%s" % (config.slot, config.hotplug_confirmed), "WARN")


def expect_identity(device, config):
    for setting, observed in ((config.expect_serial, device.serial), (config.expect_id, device.unique_id()),
                              (config.expect_model, device.model), (config.expect_protocol, device.protocol),
                              (config.expect_transport, device.transport), (config.expect_media, device.media),
                              (config.expect_vendor, device.vendor), (config.expect_firmware, device.firmware)) :
        if setting and setting != observed:
            raise CheckError("Audited expectation %r contradicts observed %r; no active testing authorized" % (setting, observed))
    for name, setting, observed in (("RPM", config.expect_rpm, device.rpm),
                                    ("logical sector", config.expect_logical, device.logical),
                                    ("physical sector", config.expect_physical, device.physical),
                                    ("capacity", config.expect_size, device.size)):
        if setting is not None and setting != observed:
            raise CheckError("Audited %s %r contradicts observed %r" % (name, setting, observed))


def _selftest_state(obj, protocol):
    """Return running, newest result tuple, and human summary; unknown is never success."""
    if not isinstance(obj, dict):
        return None, None, "Malformed self-test object"
    def value(parent, name):
        item = parent.get(name, {}) if isinstance(parent, dict) else {}
        return exact_int(item.get("value")) if isinstance(item, dict) else None
    if protocol == "ata":
        raw = value(obj.get("ata_smart_data", {}).get("self_test", {}), "status")
        running = (raw >> 4 == 15) if raw is not None and raw <= 255 and (raw >> 4 <= 8 or raw >> 4 == 15) else None
        log = obj.get("ata_smart_self_test_log", {})
        table = log.get("standard", {}).get("table", []) or log.get("extended", {}).get("table", [])
        record = table[0] if isinstance(table, list) and table and isinstance(table[0], dict) else None
        if record is not None:
            status, kind = value(record, "status"), value(record, "type")
            valid = status is not None and status <= 255 and kind is not None
            good = status >> 4 == 0 if valid else None
            if not valid:
                return None, None, "Malformed ATA self-test record"
            return running, (good, kind, json.dumps(record, sort_keys=True)), str(record.get("status", {}).get("string", status))
        return running, None, "No parseable self-test log record"
    if protocol == "scsi":
        # REQUEST SENSE can report an active test while the newest log is still the OLD completed test.
        output = obj.get("smartctl", {}).get("output", [])
        native_running = isinstance(output, list) and any(
            re.search(r"Self-test execution status:.*\d+% of test remaining", str(line), re.I) for line in output)
        record = obj.get("scsi_self_test_0")
        if not isinstance(record, dict):
            return True if native_running else None, None, "Active SCSI test" if native_running else "No parseable SCSI self-test record"
        status, kind = value(record, "result"), value(record, "code")
        if status is None or status > 15 or kind is None or 8 <= status <= 14:
            return True if native_running else None, None, "Malformed/reserved SCSI self-test state"
        running = native_running or status == 15 or record.get("self_test_in_progress") is True
        return running, (status == 0, kind, json.dumps(record, sort_keys=True)), str(record.get("result", {}).get("string", status))
    if protocol == "nvme":
        log = obj.get("nvme_self_test_log", {})
        operation = value(log, "current_self_test_operation")
        running = operation != 0 if operation in (0, 1, 2, 14) else None
        table = log.get("table", [])
        record = table[0] if isinstance(table, list) and table and isinstance(table[0], dict) else None
        if record is not None:
            status, kind = value(record, "self_test_result"), value(record, "self_test_code")
            if status is None or status > 9 or kind not in (1, 2, 14):
                return None, None, "Malformed/reserved NVMe self-test result"
            return running, (status == 0, kind, json.dumps(record, sort_keys=True)), str(record.get("self_test_result", {}).get("string", status))
        return running, None, "No parseable NVMe self-test record"
    return None, None, "Unknown self-test protocol"


def selftest_state(obj, protocol):
    try:
        return _selftest_state(obj, protocol)
    except (AttributeError, TypeError, ValueError, IndexError):
        return None, None, "Malformed or unrecognized self-test telemetry"


class Execution:
    def __init__(self, device, config, runner, probe, ui=None):
        self.device, self.config, self.runner, self.probe = device, config, runner, probe
        self.ui = ui or runner.ui
        self.policy = derive_policy(device, config)
        self.plan = build_plan(device, config, self.policy)
        self.outcome = Outcome(limitations=list(self.policy.limitations))
        self.baseline = device.health
        self.fds = []
        self.pinned = {}
        self.partition = None
        self.lock = None
        self.started = time.monotonic()
        self.kernel_since = datetime.datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S")

    def pin(self, path, expected_major, write=False):
        if self.runner.simulated:
            return path
        if path in self.pinned:
            return self.pinned[path]
        flags = (os.O_RDWR if write else os.O_RDONLY) | os.O_NONBLOCK | getattr(os, "O_CLOEXEC", 0)
        fd = os.open(path, flags)
        st = os.fstat(fd)
        major = "%s:%s" % (os.major(st.st_rdev), os.minor(st.st_rdev))
        if not stat.S_ISBLK(st.st_mode) or major != expected_major:
            os.close(fd)
            raise CheckError("Opened target is not the verified block device")
        self.fds.append(fd)
        self.runner.pass_fds.append(fd)
        name = "/proc/self/fd/%s" % fd
        self.pinned[path] = name
        self.ui.say("Pinned descriptor %s -> %s (%s). Native tools reopen this descriptor path; immediate identity checks remain required." % (name, path, major))
        return name

    def target(self):
        return self.pin(self.device.path, self.device.major_minor,
                        self.policy.profile in ("metadata", "hdd", "ssd"))

    def part_target(self):
        if self.partition is None:
            raise CheckError("No verified test partition")
        return self.pin(self.partition.path, self.partition.major_minor, True)

    def gate(self):
        self.ui.say("Revalidating identity, geometry, instance, mounts, holders and process users before this operation")
        current = self.probe.revalidate(self.device)
        expect_identity(current, self.config)
        policy = derive_policy(current, self.config)
        if policy.profile != self.policy.profile:
            raise CheckError("Eligibility or permitted write profile changed")
        self.check_health_delta(current.health)
        if self.config.max_temperature is not None:
            temp = current.health.get("temperature")
            if temp is None:
                raise CheckError("Temperature limit selected but current temperature is unavailable")
            if float(temp) >= self.config.max_temperature:
                raise CheckError("Temperature %.1fC reached selected %.1fC stop threshold" % (float(temp), self.config.max_temperature))
        return current

    def check_health_delta(self, health):
        failures, warnings = compare_health(self.baseline, health)
        if failures or warnings:
            self.ui.say("Safety-gate health delta: " + json.dumps({"failures": failures, "warnings": warnings}, sort_keys=True), "WARN")
        self.outcome.failures += failures
        self.outcome.warnings += warnings
        if failures:
            raise CheckError("New health/error evidence requires investigation before any further workload")
        if warnings:
            raise ReviewRequired("Unresolved health/counter evidence requires review before progression")

    def required(self, argv, timeout=None, display=True):
        command = Path(argv[0]).name
        mutates = command in ("parted", "mkfs.ext4", "blkdiscard") or (command == "wipefs" and "--all" in argv) or (
            command == "dd" and any(part.startswith("of=") and part != "of=/dev/null" for part in argv)) or (
            command == "fio" and "--rw=write" in argv)
        if mutates:
            self.outcome.mutation_attempted = True
            self.outcome.final_state = "mutation attempted; previous contents may have changed; completion/cleanup not yet established"
        result = self.runner.run(argv, timeout=self.config.timeout if timeout is None else timeout, display=display)
        if result.interrupted or result.timed_out:
            raise Cancelled("Command stopped or deadline reached; its stage is incomplete")
        if result.returncode != 0:
            raise CheckError("Command failed with status %s: %s" % (result.returncode, shlex.join(argv)))
        return result

    def optional(self, argv):
        if not self.runner.available(argv[0]):
            self.ui.say("UNAVAILABLE: " + argv[0], "WARN")
            self.outcome.limitations.append("Optional diagnostic executable unavailable: " + argv[0])
            return None
        result = self.runner.run(argv, timeout=45)
        if result.interrupted or result.timed_out:
            raise Cancelled("Diagnostic command did not complete normally")
        if result.returncode:
            self.ui.say("Diagnostic unavailable/failed; preserved status and output above, not considered healthy", "WARN")
            self.outcome.limitations.append("Diagnostic did not complete successfully: " + shlex.join(argv))
        return result

    def diagnostics(self):
        self.ui.say("Supported native diagnostics; unimplemented optional commands remain explicit limitations")
        dev = self.device
        if dev.protocol == "nvme" and dev.controller:
            for argv in (["nvme", "id-ctrl", dev.controller, "-H"],
                         ["nvme", "id-ns", dev.path, "-H"],
                         ["nvme", "smart-log", dev.controller, "-n", str(dev.nsid)],
                         ["nvme", "error-log", dev.controller, "-e", "16"],
                         ["nvme", "self-test-log", dev.controller], ["nvme", "fw-log", dev.controller]):
                self.optional(argv)
            if dev.sys_path:
                pci = next((part for part in reversed(Path(dev.sys_path).parts)
                            if re.fullmatch(r"[0-9a-fA-F]{4}:[0-9a-fA-F]{2}:[0-9a-fA-F]{2}\.[0-7]", part)), "")
                if pci:
                    self.optional(["lspci", "-vv", "-s", pci])
        elif dev.protocol == "ata":
            self.optional(["hdparm", "-I", dev.path])
        if dev.sg or dev.protocol == "scsi":
            sg = dev.sg or dev.path
            for argv in (["sg_inq", sg], ["sg_inq", "--page=0x80", sg],
                         ["sg_inq", "--page=0x83", sg], ["sg_readcap", "--readonly", sg],
                         ["sg_logs", "--list", sg], ["sg_logs", "--all", sg]):
                self.optional(argv)

    def run_selftest(self, kind):
        self.gate()
        obj, _issues = self.probe.smart(self.device)
        running, previous, summary = selftest_state(obj, self.device.protocol)
        if running:
            raise CheckError("A self-test is already active; do not overwrite or abort it")
        if self.device.selftest_supported is False:
            self.outcome.limitations.append(kind + " self-test explicitly unsupported")
            self.ui.say("UNSUPPORTED: " + kind + " self-test", "WARN")
            return
        if not obj or running is None:
            self.outcome.limitations.append(kind + " self-test status cannot be interpreted safely")
            self.ui.say("UNAVAILABLE: self-test status parser has no supported result; no test started", "WARN")
            return
        if self.device.protocol == "nvme":
            argv = ["nvme", "device-self-test", self.device.controller, "-n", str(self.device.nsid),
                    "-s", "1" if kind == "short" else "2"]
        else:
            argv = ["smartctl", "-t", kind]
            if self.device.smart_type:
                argv += ["-d", self.device.smart_type]
            argv += [self.device.path]
        result = self.runner.run(argv, timeout=45)
        if result.interrupted or result.timed_out:
            raise Cancelled("Self-test start outcome uncertain; do not start another operation")
        acceptable = result.returncode == 0 or (self.device.protocol != "nvme" and result.returncode >= 0 and not result.returncode & 7)
        if not acceptable:
            raise CheckError("Self-test start failed; unsupported cannot be inferred from every failure")
        start = time.monotonic()
        seen_running = False
        execution_witness = False
        wanted = 1 if kind == "short" else 2
        while True:
            if time.monotonic() - start > self.config.selftest_timeout:
                raise Cancelled("Self-test deadline reached without proven completion; autonomous test may still be active")
            if not self.runner.simulated:
                try:
                    time.sleep(self.config.poll_seconds)
                except KeyboardInterrupt:
                    raise Cancelled("Self-test polling stopped; autonomous test may remain active; inspect before restarting/removal")
            self.ui.say("Polling %s self-test via smartctl --json=o -x (read-only status query; native final result follows)" % kind)
            polled_device = self.probe.discover(self.device.path, verbose=False)
            if polled_device.identity() != self.device.identity() or polled_device.sg != self.device.sg:
                raise CheckError("Self-test target identity/instance changed during polling")
            if polled_device.reasons or polled_device.mounts or polled_device.holders or polled_device.aliases:
                raise CheckError("Self-test polling found a new eligibility/telemetry conflict: " + "; ".join(polled_device.reasons))
            self.check_health_delta(polled_device.health)
            if self.config.max_temperature is not None:
                temperature = polled_device.health.get("temperature")
                if temperature is None or temperature >= self.config.max_temperature:
                    raise CheckError("Self-test polling temperature unavailable or at selected stop limit; autonomous test may remain active")
            current = getattr(self.probe, "last_smart", {})
            if current:
                issues = getattr(self.probe, "last_smart_issues", [])
            else:
                current, issues = self.probe.smart(self.device, announce=False)
            running, record, summary = selftest_state(current, self.device.protocol)
            if running is None or any(x in issues for x in ("invalid invocation", "device open/identity failed", "a command failed")):
                raise CheckError("Self-test polling failed; completion cannot be inferred")
            if running:
                seen_running = True
                if self.device.protocol == "ata":
                    raw = current.get("ata_smart_data", {}).get("self_test", {}).get("status", {}).get("value")
                    execution_witness = execution_witness or (exact_int(raw) is not None and raw <= 255 and raw >> 4 == 15)
                elif self.device.protocol == "nvme":
                    op = current.get("nvme_self_test_log", {}).get("current_self_test_operation", {}).get("value")
                    execution_witness = execution_witness or (exact_int(op) == wanted)
                elif self.device.protocol == "scsi":
                    entry = current.get("scsi_self_test_0", {})
                    execution_witness = execution_witness or (exact_int(entry.get("result", {}).get("value")) == 15 and exact_int(entry.get("code", {}).get("value")) == wanted)
                percent = selftest_percent(current, self.device.protocol)
                progress = progress_text(percent, 100) if percent is not None else "progress unavailable; ETA unknown"
                self.ui.say("%s self-test RUNNING; elapsed %.0fs; %s" % (kind, time.monotonic() - start, progress))
                continue
            if self.device.protocol == "ata":
                execution = current.get("ata_smart_data", {}).get("self_test", {}).get("status", {}).get("value")
                if exact_int(execution) is None or execution > 255 or execution >> 4 != 0:
                    raise CheckError("ATA execution status does not report successful completion")
            fresh = bool(record and (previous is None or record[2] != previous[2] or execution_witness))
            if not record or not fresh:
                # Mere disappearance of a native SCSI progress line is not a completion witness.
                raise CheckError("Self-test is idle but no fresh result was established; %s" % summary)
            if record[1] != wanted:
                raise CheckError("Newest self-test result does not match requested short/extended test")
            self.ui.say("Audited completion record: " + record[2])
            if not record[0]:
                raise CheckError("Self-test completed unsuccessfully: " + summary)
            self.ui.say("Fresh %s self-test completed successfully%s" % (kind, " after observed running state" if seen_running else ""), "PASS")
            return

    def flush(self, target=None):
        target = target or self.target()
        self.required(["blockdev", "--flushbufs", target], timeout=120)
        dev = self.device
        if dev.protocol == "nvme":
            self.required(["nvme", "flush", dev.controller, "-n", str(dev.nsid)], timeout=120)
        elif dev.protocol == "scsi" or dev.sg:
            self.required(["sg_sync", dev.sg or dev.path], timeout=120)
        elif dev.protocol == "ata":
            self.required(["hdparm", "-F", self.target()], timeout=120)
        else:
            raise CheckError("No verified hardware persistence barrier for this command set")

    def refresh_partitions(self):
        self.required(["partprobe", self.target()], timeout=30)
        self.required(["udevadm", "settle", "--timeout=20"], timeout=25)
        return self.probe.discover(self.device.path, verbose=False)

    def prepare(self):
        current = self.gate()
        for child in current.children:
            target = self.pin(child.path, child.major_minor, True)
            self.gate()
            self.required(["wipefs", "--all", target], timeout=120)
            self.flush(target)
        self.close_child_pins()
        self.gate()
        self.required(["parted", "--script", self.target(), "mklabel", "gpt"], timeout=120)
        start, size = scratch_layout(self.device, self.config.scratch_bytes)
        self.gate()
        self.required(["parted", "--script", self.target(), "unit", "B", "mkpart", "primary", "ext4",
                       str(start) + "B", str(start + size - 1) + "B"], timeout=120)
        current = self.refresh_partitions()
        children = [x for x in current.children if x.start == start and x.size == size]
        if len(children) != 1 or len(current.children) != 1:
            raise CheckError("New partition topology/start/length differs from planned range")
        self.partition = children[0]
        self.ui.say("Verified scratch partition %s: offset=%s length=%s" % (self.partition.path, start, size))
        self.outcome.final_state = "temporary GPT/partition exists; cleanup not yet verified"

    def fio(self, target, offset, size, mode):
        # Large whole-device sizes need an exact aligned remainder. fio direct sizes must be checked.
        direction = "write" if mode == "sample" else "read"
        total_read = total_write = 0
        for relative, length, block in aligned_ranges(size, MIB, self.device.logical):
            self.gate()
            argv = ["fio", "--name=disktest", "--filename=" + target,
                    "--ioengine=psync", "--iodepth=1", "--numjobs=1", "--direct=1",
                    "--offset=%s" % (offset + relative), "--size=%s" % length,
                    "--bs=%s" % block, "--rw=" + direction,
                    "--allow_file_create=0", "--verify_state_save=0", "--verify_dump=0",
                    "--verify_fatal=1", "--exitall_on_error=1", "--eta=never",
                    "--output-format=json"]
            if mode == "sample":
                argv += ["--verify=crc32c", "--do_verify=1", "--refill_buffers=1", "--end_fsync=1"]
            else:
                argv += ["--readonly", "--verify=pattern", "--verify_pattern=0x00"]
            result = self.required(argv)
            data = parse_json(result)
            jobs = data.get("jobs")
            if not isinstance(jobs, list) or len(jobs) != 1:
                raise CheckError("Unrecognized fio JSON job result; cannot establish verification")
            job = jobs[0]
            if not isinstance(job, dict) or not isinstance(job.get("read"), dict) or not isinstance(job.get("write"), dict):
                raise CheckError("Malformed fio job/read/write objects; byte verification not established")
            read_bytes = exact_int(job["read"].get("io_bytes"))
            write_bytes = exact_int(job["write"].get("io_bytes"))
            if exact_int(job.get("error")) != 0 or read_bytes != length or write_bytes != (length if mode == "sample" else 0):
                raise CheckError("fio incomplete/error: expected read=%s write=%s, observed read=%s write=%s error=%s" %
                                 (length, length if mode == "sample" else 0, read_bytes, write_bytes, job.get("error")))
            total_read += read_bytes
            total_write += write_bytes
        self.outcome.compared_bytes += total_read
        self.outcome.written_bytes += total_write
        if mode == "compare":
            self.outcome.read_bytes += total_read
        self.ui.say("Exact verification complete: read/compared=%s bytes, written=%s bytes" % (total_read, total_write), "PASS")

    def filesystem(self):
        self.gate()
        part = self.part_target()
        self.required(["mkfs.ext4", "-E", "nodiscard,lazy_itable_init=1,lazy_journal_init=1", part], timeout=300)
        self.flush(part)
        self.required(["e2fsck", "-f", "-n", part], timeout=300)
        self.dd_read(part, self.partition.size, count_full=False)

    def teardown(self):
        self.gate()
        part = self.part_target()
        self.flush(part)
        self.required(["wipefs", "--all", part], timeout=120)
        self.flush(part)
        self.close_child_pins()
        self.gate()
        self.required(["wipefs", "--all", self.target()], timeout=120)
        self.flush()
        current = self.refresh_partitions()
        if current.children:
            raise CheckError("Partition children remain after requested cleanup")
        result = self.required(["wipefs", "--json", self.target()], timeout=30)
        signatures = parse_json(result).get("signatures")
        if not isinstance(signatures, list):
            raise CheckError("Cleanup signature response missing/malformed; absence of signatures not established")
        if signatures:
            raise CheckError("Recognized parent signatures remain after cleanup")
        self.partition = None
        self.outcome.final_state = "unpartitioned; no recognized signatures (payload may remain)"

    def close_child_pins(self):
        # A child block FD can keep a partition in use during BLKRRPART.
        # Close it AFTER writeback and BEFORE replacing the parent table.
        for path, fdpath in list(self.pinned.items()):
            if path != self.device.path:
                fd = int(fdpath.rsplit("/", 1)[-1])
                self.runner.pass_fds.remove(fd)
                self.fds.remove(fd)
                os.close(fd)
                del self.pinned[path]

    def dd_read(self, target, size, count_full=True):
        self.gate()
        result = self.required(["dd", "if=" + target, "of=/dev/null", "bs=4M",
                                "iflag=direct,fullblock,count_bytes", "count=%s" % size, "status=progress"])
        matches = re.findall(r"(?:^|[\r\n])(\d+) bytes[^\r\n]*copied", result.stderr + result.stdout)
        if not matches or int(matches[-1]) != size:
            raise CheckError("dd did not prove exact requested byte coverage")
        if count_full:
            self.outcome.read_bytes += size
        self.ui.say("Exact direct-read coverage: %s bytes" % size, "PASS")

    def zero(self):
        self.gate()
        result = self.required(["dd", "if=/dev/zero", "of=" + self.target(), "bs=4M",
                                "iflag=fullblock,count_bytes", "count=%s" % self.device.size,
                                "conv=fdatasync,nocreat", "status=progress"])
        matches = re.findall(r"(?:^|[\r\n])(\d+) bytes[^\r\n]*copied", result.stderr + result.stdout)
        if not matches or int(matches[-1]) != self.device.size:
            raise CheckError("Zero write did not prove exact full-capacity coverage")
        self.outcome.written_bytes += self.device.size
        self.flush()
        self.outcome.final_state = "zero write complete; full comparison still required"

    def post(self):
        if self.policy.profile != "inventory":
            self.gate()
        obj, issues = self.probe.smart(self.device)
        if not obj:
            self.outcome.limitations.append("Final health telemetry unavailable")
        if any(x in issues for x in ("invalid invocation", "device open/identity failed", "a command failed")):
            bucket = self.outcome.limitations if self.policy.profile == "inventory" else self.outcome.failures
            bucket.append("Final SMART evidence has command/identity errors: " + "; ".join(issues))
        if any(x in issues for x in ("current health failure", "current attribute threshold failure")):
            self.outcome.failures.append("Final SMART status reports current failure")
        if any(x in issues for x in ("historical threshold failure", "historical error records", "self-test failure records")):
            self.outcome.warnings.append("SMART history requires interpretation: " + "; ".join(issues))
        final = decode_health(obj)
        failures, warnings = compare_health(self.baseline, final)
        self.outcome.failures += failures
        self.outcome.warnings += warnings
        self.ui.say("Health delta: " + json.dumps({"before": self.baseline, "after": final,
                                                 "failures": failures, "warnings": warnings}, sort_keys=True))
        self.diagnostics()
        if not self.runner.simulated and self.runner.available("journalctl"):
            result = self.optional(["journalctl", "--dmesg", "--since", self.kernel_since, "--no-pager", "-o", "short-iso"])
            if result and result.returncode == 0:
                if not result.stdout.strip() or "-- No entries --" in result.stdout:
                    self.outcome.limitations.append("Kernel interval query returned no entries; absence of retained evidence is not proof of no transport events")
                tokens = {self.device.kname, Path(self.device.controller).name if self.device.controller else ""}
                tokens.update(part for part in Path(self.device.sys_path).parts if re.fullmatch(r"(?:ata|host|nvme)\d+|\d+:\d+:\d+:\d+|[0-9a-fA-F]{4}:[0-9a-fA-F]{2}:[0-9a-fA-F]{2}\.[0-7]", part))
                fault_lines = [line for line in result.stdout.splitlines() if re.search(r"error|reset|timeout|timed out|failed", line, re.I)]
                relevant = [line for line in fault_lines if any(token and token in line for token in tokens)]
                if relevant:
                    self.outcome.warnings.append("Target/path kernel fault/reset events require attribution; see full interval above")
                if len(fault_lines) > len(relevant):
                    self.outcome.warnings.append("Other kernel fault/reset events occurred in the same interval; relationship to this job is unresolved, not assigned as drive failure")
        elif not self.runner.simulated:
            self.outcome.limitations.append("Kernel interval evidence unavailable through journalctl")

    def detach(self):
        if self.config.remove != "scsi":
            raise CheckError("Automatic USB/PCI/NVMe removal is not implemented without verified shared-unit ownership; use platform removal procedure")
        if not self.config.hotplug_confirmed or not self.config.slot or self.device.protocol == "nvme" or not self.device.sg:
            raise CheckError("SCSI removal requires explicit hotplug confirmation, recorded slot and mapped generic endpoint")
        self.gate()
        self.flush()
        if self.device.media == "hdd":
            self.required(["sg_start", "--readonly", "--stop", self.device.sg], timeout=120)
        if not self.runner.simulated and read_text(Path(self.device.sys_path) / "diskseq") != self.device.diskseq:
            raise CheckError("Device instance changed before detach; no removal performed")
        # Clear inherited data descriptors only after all work and flushes completed.
        for fd in self.fds:
            self.runner.pass_fds.remove(fd)
            os.close(fd)
        self.fds = []
        self.pinned = {}
        if not self.runner.simulated:
            target = Path(self.device.sys_path) / "device/delete"
            self.ui.say("Internal sysfs operation: write '1' to " + str(target))
            with target.open("w") as stream:
                stream.write("1\n")
            deadline = time.monotonic() + 15
            while Path(self.device.sys_path).exists() and time.monotonic() < deadline:
                time.sleep(0.25)
            if Path(self.device.sys_path).exists():
                raise CheckError("Detach did not remove the established device instance")
        self.ui.say("OS detach complete for recorded slot %s; physical removal is allowed only by the confirmed platform hotplug procedure" % self.config.slot, "PASS")
        self.outcome.final_state += "; OS detached"

    def preflight(self):
        profile = self.policy.profile
        if profile == "inventory":
            return
        expect_identity(self.device, self.config)
        if not self.runner.simulated and os.geteuid() != 0:
            raise CheckError("Live qualification requires root; run it deliberately with appropriate privileges")
        if profile in ("metadata", "hdd", "ssd"):
            if not self.config.allow_destructive:
                raise CheckError("Destructive profile requires explicit --allow-destructive or interactive authorization")
            if not self.runner.simulated and not self.config.audited and not (self.config.expect_serial or self.config.expect_id):
                raise CheckError("Argument-mode mutation requires --expect-serial or --expect-id matching this target")
        tools_needed = {"dd", "smartctl", "blockdev", "fuser", "lsblk"}
        if profile in ("metadata", "hdd", "ssd"):
            tools_needed |= {"parted", "partprobe", "udevadm", "wipefs", "mkfs.ext4", "e2fsck"}
        if profile in ("hdd", "ssd"):
            tools_needed.add("fio")
        if self.config.discard:
            tools_needed.add("blkdiscard")
        if profile in ("metadata", "hdd", "ssd") or self.config.remove != "none":
            tools_needed.add("nvme" if self.device.protocol == "nvme" else "sg_sync" if self.device.sg or self.device.protocol == "scsi" else "hdparm")
        if self.device.protocol == "nvme" and self.config.self_test != "none":
            tools_needed.add("nvme")
        if self.config.remove != "none":
            tools_needed.add("sg_start")
            if self.config.remove != "scsi" or not self.config.hotplug_confirmed or not self.config.slot:
                raise CheckError("Only explicit confirmed local SCSI hotplug removal is automated")
        missing = sorted(t for t in tools_needed if not self.runner.available(t))
        if missing:
            raise CheckError("Required programs missing: " + ", ".join(missing) + "; no automatic installation")
        if "fio" in tools_needed:
            result = self.required(["fio", "--version"], timeout=15)
            if not re.match(r"fio-\d", result.stdout.strip()):
                raise CheckError("Executable named fio is not the expected Flexible I/O Tester")
        if not self.runner.simulated:
            self.lock = Ownership(self.device.lock_key())
            self.runner.pass_fds.append(self.lock.acquire())
        self.gate()
        obj, _issues = self.probe.smart(self.device)
        running, _record, _summary = selftest_state(obj, self.device.protocol)
        if running:
            raise CheckError("An autonomous self-test is already running, even though this plan may omit self-tests")
        if running is None and self.device.selftest_supported is not False:
            raise CheckError("Cannot prove autonomous self-test idle; this plan cannot start a workload")
        if self.config.step and not sys.stdin.isatty():
            raise CheckError("--step requires an interactive terminal; no unattended pause can be answered")
        self.target()

    def execute(self):
        try:
            self.preflight()
            for index, step in enumerate(self.plan, 1):
                self.ui.say("STEP %02d/%02d %s — %s" % (index, len(self.plan), step.key, step.title), "STEP")
                prior_limitations = len(self.outcome.limitations)
                if step.key in ("inventory", "baseline"):
                    self.diagnostics()
                elif step.key in ("short", "long"):
                    self.run_selftest(step.key)
                elif step.key == "prepare":
                    self.prepare()
                elif step.key == "front":
                    self.fio(self.part_target(), 0, min(self.config.sample_bytes, self.partition.size) // self.device.logical * self.device.logical, "sample")
                elif step.key == "filesystem":
                    self.filesystem()
                elif step.key == "teardown":
                    self.teardown()
                elif step.key == "zero":
                    self.zero()
                elif step.key == "compare":
                    self.fio(self.target(), 0, self.device.size, "compare")
                    self.outcome.final_state = "unpartitioned; entire exposed logical range compared equal to zero"
                elif step.key == "tail":
                    length = min(self.config.sample_bytes, self.device.size) // self.device.logical * self.device.logical
                    self.fio(self.target(), self.device.size - length, length, "sample")
                    self.outcome.final_state = "unpartitioned; front/tail samples compared; tail payload remains; full read still required"
                elif step.key == "read":
                    self.dd_read(self.target(), self.device.size)
                    if self.policy.profile == "ssd":
                        self.outcome.final_state = "unpartitioned; front/tail samples compared and full logical range read; tail payload remains"
                elif step.key == "discard":
                    self.gate()
                    self.required(["blkdiscard", "--verbose", self.target()], timeout=self.config.timeout or 600)
                    self.flush()
                    self.outcome.final_state = "unpartitioned; discard command completed; not a sanitization claim"
                elif step.key == "post":
                    self.post()
                    if self.outcome.failures and self.policy.profile != "inventory":
                        raise CheckError("Post-test media/health failure; automatic progression stopped")
                elif step.key == "remove":
                    if self.outcome.failures or self.outcome.warnings or self.outcome.limitations:
                        raise CheckError("Unresolved result prevents automatic removal; retain device for investigation")
                    self.detach()
                limited = len(self.outcome.limitations) > prior_limitations
                self.outcome.completed.append(step.key + (":limited" if limited else ""))
                self.ui.say("STEP %s %s; completed-stage progress %s/%s (%d%%)" %
                            (step.key, "PROCESSED WITH LIMITATION" if limited else "COMPLETE",
                             index, len(self.plan), 100 * index // len(self.plan)), "WARN" if limited else "PASS")
                if self.config.step and index < len(self.plan):
                    self.boundary(step.key)
            if self.policy.profile == "inventory":
                self.outcome.verdict = "INVENTORY ONLY — NOT QUALIFIED"
                self.outcome.limitations += self.policy.reasons
            elif self.outcome.failures:
                self.outcome.verdict = "FAIL / HOLD"
            elif self.outcome.warnings or self.outcome.limitations:
                self.outcome.verdict = "LIMITED / REVIEW REQUIRED"
            elif self.outcome.read_bytes != self.device.size:
                self.outcome.verdict = "INCOMPLETE"
                self.outcome.failures.append("Complete exact logical read coverage not established")
            else:
                self.outcome.verdict = "PASS — " + self.policy.profile.upper() + " PROFILE"
        except (Cancelled, KeyboardInterrupt) as exc:
            self.outcome.partial_io_unknown = True
            if self.outcome.mutation_attempted:
                self.outcome.final_state += "; interrupted run: additional partial changes possible; no rollback"
            self.outcome.verdict = "INCOMPLETE / INTERRUPTED"
            self.outcome.failures.append(str(exc) or "Operator interruption")
            self.investigate()
        except ReviewRequired as exc:
            self.outcome.verdict = "LIMITED / REVIEW REQUIRED" if self.outcome.read_bytes == self.device.size else "HOLD / REVIEW REQUIRED"
            self.outcome.warnings.append(str(exc))
            self.investigate()
        except (CheckError, OSError, ValueError) as exc:
            self.outcome.partial_io_unknown = True
            if self.outcome.mutation_attempted:
                self.outcome.final_state += "; failed run: additional partial changes possible; no rollback"
            self.outcome.verdict = "FAIL / HOLD"
            self.outcome.failures.append(str(exc))
            self.investigate()
        finally:
            for fd in list(self.fds):
                if fd in self.runner.pass_fds:
                    self.runner.pass_fds.remove(fd)
                os.close(fd)
            self.fds = []
            if self.lock is not None and self.lock.fd is not None:
                if self.lock.fd in self.runner.pass_fds:
                    self.runner.pass_fds.remove(self.lock.fd)
                self.lock.close()  # Close only. Children retain inherited locks if parent dies.
            self.summary()
        return self.outcome

    def boundary(self, stage):
        """Pause only after the native child and the complete stage have finished."""
        while True:
            try:
                answer = self.ui.question("After %s: continue, wait or stop" % stage, "continue", ("continue", "wait", "stop"))
                if answer == "stop":
                    raise Cancelled("Operator stopped at completed stage boundary " + stage)
                if answer == "wait":
                    self.ui.say("Waiting at a safe stage boundary; ownership remains held. Press Enter when ready.")
                    self.ui.question("Ready to resume", "continue", ("continue", "stop"),
                                     validator=lambda text: text if text == "continue" else (_ for _ in ()).throw(Cancelled("Stopped while waiting")))
                if self.policy.profile != "inventory":
                    self.gate()
                return
            except Back:
                print_plan(self.device, self.config, self.policy, self.plan, self.ui)
                self.ui.say("Already completed work cannot be undone; back reviews the existing plan only.", "WARN")

    def investigate(self):
        self.ui.say("Progression stopped. No automatic cleanup, reset, format or write retry.", "WARN")
        for problem in self.outcome.failures:
            self.ui.say(problem, "FAIL")
        # Read-only, bounded evidence capture; never speculate about harmless hardware faults.
        def recheck():
            current = self.probe.discover(self.device.path, verbose=False)
            if current.identity() != self.device.identity() or current.sg != self.device.sg:
                raise CheckError("Original target binding changed; replacement-device evidence is not attributed to this test")
            self.probe.smart(self.device)
            if self.device.sg:
                self.optional(["sg_logs", "--all", self.device.sg])
        try:
            recheck()
            if self.config.recovery == "ask" and sys.stdin.isatty():
                self.ui.say("Recovery can repeat read-only evidence once. Previous failure remains; writes are never retried here.", "WARN")
                try:
                    action = self.ui.question("Recovery action", "stop", ("stop", "recheck"))
                except Back:
                    action = "stop"
                if action == "recheck":
                    recheck()
                    self.outcome.limitations.append("Read-only recovery recheck completed; original failure requires a new audited run")
        except (CheckError, OSError, KeyboardInterrupt) as exc:
            self.outcome.limitations.append("Investigation incomplete: " + str(exc))
        self.ui.say("Disposition: preserve this record, inspect the recorded status/sense evidence, and re-audit before a new run. Partial destructive stages are never automatically resumed.", "WARN")

    def summary(self):
        self.ui.say("FINAL CONCLUSION — " + self.outcome.verdict, "PASS" if self.outcome.verdict.startswith("PASS") else "WARN")
        self.ui.say("%s | %s | serial=%s | effective profile=%s%s" %
                    (self.device.path, self.device.model, self.device.serial, self.policy.profile,
                     " | SYNTHETIC SIMULATION" if self.runner.simulated else ""))
        self.ui.say("Confirmed completed bytes ONLY: full-range read=%s / %s; payload written=%s; compared=%s; elapsed=%.2fs" %
                    (self.outcome.read_bytes, self.device.size, self.outcome.written_bytes,
                     self.outcome.compared_bytes, time.monotonic() - self.started))
        self.ui.say("Completed stages: " + (", ".join(self.outcome.completed) or "none"))
        self.ui.say("Final state: " + self.outcome.final_state)
        if self.outcome.partial_io_unknown:
            self.ui.say("Incomplete stages may have transferred additional partial bytes not included in confirmed totals. Metadata writes are not counted as payload bytes.", "WARN")
        for category, items in (("Failure", self.outcome.failures), ("Warning", self.outcome.warnings),
                                ("Limitation", self.outcome.limitations)):
            for item in dict.fromkeys(items):
                self.ui.say(category + ": " + item, "WARN")
        self.ui.say("Company acceptance: NOT DETERMINED. Context=%s; platform=%s; QO=%s. Complete the applicable manual acceptance/D365 process." %
                    (self.config.context, self.config.platform, self.config.order_ref or "not recorded"))
        self.ui.say("No log/report/checkpoint files written. Save the terminal buffer manually. A result applies only to the declared profile and observed run.")


def execute(device, config, runner, probe, ui=None):
    return Execution(device, config, runner, probe, ui).execute()


SCENARIOS = {
    "sata-hdd": "512e ATA/SATA HDD; metadata, sample, whole-zero and compare",
    "sas-hdd": "512-byte native SCSI/SAS HDD; native SCSI diagnostics and tests",
    "sata-ssd": "512e SATA SSD; front/tail compare samples and full read",
    "nvme-ssd": "512-byte NVMe namespace, explicit controller/NSID",
    "nvme-4kn": "4096-byte NVMe namespace with exact final-sector coverage",
    "hpe-hdd": "Known HPE OEM model MM2000JEFRC; metadata-only override",
    "emc-520": "EMC/DGC 520-byte generic SCSI endpoint; inventory only",
    "sun-disk": "Embedded SUN OEM model marker; inventory only",
    "usb-limited": "USB bridge with unavailable passthrough; inventory only",
    "medium-error": "Medium error during full-range read/compare; stop and diagnose",
    "crc-error": "ATA interface CRC count increases; review instead of clean PASS",
    "unsupported-selftest": "Drive explicitly lacks self-tests; limited result",
    "identity-change": "Target instance changes after workload; binding invalidated",
    "discard-error": "Optional SSD discard fails after read; explicit failed stage",
    "cancel": "Interrupted full read; incomplete, no automatic mutation retry",
}


def simulated_device(scenario):
    if scenario not in SCENARIOS:
        raise CheckError("Unknown synthetic scenario: " + scenario)
    nvme = scenario in ("nvme-ssd", "nvme-4kn")
    scsi = scenario in ("sas-hdd", "emc-520", "sun-disk")
    ssd = nvme or scenario in ("sata-ssd", "discard-error")
    logical = 4096 if scenario == "nvme-4kn" else 520 if scenario == "emc-520" else 512
    path = "/dev/nvme7n1" if nvme else "/dev/sg77" if scenario == "emc-520" else "/dev/sdz"
    dev = Device(path=path, kname=Path(path).name, major_minor="259:77" if nvme else "8:240",
                 sys_path="/sys/devices/SYNTHETIC/0000:00:07.0/" + Path(path).name,
                 vendor="SIMVENDOR", model="SIMULATED WORKSHOP " + ("SSD" if ssd else "HDD"),
                 serial="SIM-" + scenario.upper(), wwn="sim-wwn-" + scenario,
                 firmware="SIM1", protocol="nvme" if nvme else "scsi" if scsi else "ata",
                 transport="pcie" if nvme else "sas" if scsi else "sata", media="ssd" if ssd else "hdd",
                 rpm=0 if ssd else 7200, logical=logical, physical=4096 if not scsi else logical,
                 size=(2 * GIB // logical + 1) * logical,
                 controller="/dev/nvme7" if nvme else "", nsid=1 if nvme else 0,
                 sg="" if nvme else "/dev/sg77", diskseq="7701", selftest_supported=True)
    if scenario == "hpe-hdd":
        dev.vendor, dev.model = "ATA", "MM2000JEFRC"
    if scenario == "emc-520":
        dev.vendor, dev.model, dev.peripheral = "DGC", "EMC VNX SIMULATION", "generic"
        dev.reasons.append("Synthetic generic endpoint has no established ordinary block-data target")
    if scenario == "sun-disk":
        dev.vendor, dev.model = "SEAGATE", "ST330055SSUN300G"
    if scenario == "usb-limited":
        dev.transport, dev.protocol, dev.serial, dev.wwn = "usb", "unknown", "", ""
        dev.reasons.append("USB bridge does not expose authoritative identity/health passthrough")
        dev.selftest_supported = None
    if scenario == "unsupported-selftest":
        dev.selftest_supported = False
    return dev


class SimRunner(Runner):
    """Synthetic command backend. This class never calls subprocess or opens a device."""
    simulated = True

    def __init__(self, scenario, ui=None, heartbeat=15):
        super().__init__(ui, heartbeat)
        self.simulated = True
        self.scenario = scenario
        self.device = simulated_device(scenario)
        self.history = []
        self.full_read = False
        self.payload_mutations = 0
        self.selftest_kind = 1
        self.selftest_active = False
        self.selftest_polls = 0
        self.selftest_sequence = 10
        self.signatures = False
        self.medium_failed = False
        self.device.health = decode_health(self.telemetry(False))

    def available(self, name):
        return True

    def telemetry(self, advance=True):
        dev = self.device
        if self.selftest_active and advance:
            self.selftest_polls += 1
            if self.selftest_polls >= 2:
                self.selftest_active = False
                self.selftest_sequence += 1
        active = self.selftest_active
        lines = ["smartctl 7.4 [SYNTHETIC FIXTURE; NO HARDWARE QUERIED]",
                 "=== START OF INFORMATION SECTION ===", "Device Model: " + dev.model,
                 "Serial Number: " + dev.serial, "Firmware Version: " + dev.firmware,
                 "User Capacity: %s bytes" % format(dev.size, ","),
                 "Sector Sizes: %s bytes logical, %s bytes physical" % (dev.logical, dev.physical),
                 "Rotation Rate: %s" % ("Solid State Device" if dev.media == "ssd" else "%s rpm" % dev.rpm),
                 "SMART overall-health self-assessment test result: PASSED"]
        if self.scenario == "usb-limited":
            return {"smartctl": {"output": lines[:4] + ["Bridge passthrough unavailable; identity/health unverified"]},
                    "model_name": dev.model}
        obj = {"smartctl": {"output": lines}, "device": {"protocol": dev.protocol.upper()},
               "model_name": dev.model, "serial_number": dev.serial, "firmware_version": dev.firmware,
               "smart_status": {"passed": True}, "user_capacity": {"bytes": dev.size},
               "logical_block_size": dev.logical, "physical_block_size": dev.physical,
               "rotation_rate": dev.rpm, "temperature": {"current": 32}}
        if dev.protocol == "ata":
            crc = 1 if self.scenario == "crc-error" and self.full_read else 0
            values = [(5, "Reallocated_Sector_Ct", 0), (187, "Reported_Uncorrect", int(self.medium_failed)),
                      (197, "Current_Pending_Sector", int(self.medium_failed)), (198, "Offline_Uncorrectable", 0),
                      (199, "UDMA_CRC_Error_Count", crc)]
            obj["ata_smart_attributes"] = {"table": [{"id": ident, "name": name, "raw": {"value": value}}
                                                        for ident, name, value in values]}
            obj["ata_smart_data"] = {"capabilities": {"self_tests_supported": dev.selftest_supported},
                                     "self_test": {"status": {"value": 249 if active else 0, "remaining_percent": 90 if active else 0}}}
            obj["ata_smart_self_test_log"] = {"standard": {"table": [
                {"num": 1, "type": {"value": self.selftest_kind, "string": "Short offline" if self.selftest_kind == 1 else "Extended offline"},
                 "status": {"value": 0, "string": "Completed without error"},
                 "lifetime_hours": 1000 + self.selftest_sequence, "remaining_percent": 0}]}}
            lines += ["ID# ATTRIBUTE_NAME          RAW_VALUE"]
            lines += ["%3d %-23s %d" % item for item in values]
        elif dev.protocol == "scsi":
            obj["scsi_grown_defect_list"] = 0
            obj["scsi_error_counter_log"] = {key: {"total_uncorrected_errors": 0} for key in ("read", "write", "verify")}
            obj["scsi_self_test_0"] = {"code": {"value": self.selftest_kind},
                                      "result": {"value": 0, "string": "Completed"},
                                      "power_on_time": {"hours": 1000 + self.selftest_sequence}}
            if active:
                lines.append("Self-test execution status:\t\t90% of test remaining")
            lines += ["Elements in grown defect list: 0", "Read/write/verify total uncorrected errors: 0/0/0"]
        else:
            obj["nvme_optional_admin_commands"] = {"self_test": True}
            obj["nvme_smart_health_information_log"] = {"critical_warning": 0, "media_errors": 0,
                                                        "num_err_log_entries": 0, "percentage_used": 1,
                                                        "available_spare": 100}
            obj["nvme_self_test_log"] = {"current_self_test_operation": {"value": self.selftest_kind if active else 0},
                                          "current_self_test_completion_percent": 10 if active else 0,
                                          "table": [{"self_test_result": {"value": 0, "string": "Completed without error"},
                                                     "self_test_code": {"value": self.selftest_kind},
                                                     "power_on_hours": 1000 + self.selftest_sequence}]}
            lines += ["Critical Warning: 0x00", "Available Spare: 100%", "Percentage Used: 1%",
                      "Media and Data Integrity Errors: 0", "Error Information Log Entries: 0"]
        lines.append("Self-test %s; newest completed result sequence %s" %
                     ("in progress" if active else "idle", self.selftest_sequence))
        return obj

    def run(self, argv, timeout=0, display=True, announce=True):
        display = display or self.audit_output == "full"
        announce = announce or self.audit_output == "full"
        argv = [str(x) for x in argv]
        self.history.append(list(argv))
        if announce:
            self.ui.say("CMD [SYNTHETIC] " + shlex.join(argv), "STEP")
        name = Path(argv[0]).name
        result = CommandResult(argv, 0, elapsed=0.001)
        opts = {part.split("=", 1)[0].lstrip("-"): part.split("=", 1)[1] for part in argv[1:] if "=" in part}
        if name == "smartctl" and "--json=o" in argv:
            result.stdout = json.dumps(self.telemetry(), indent=2) + "\n"
            if self.scenario == "usb-limited":
                result.returncode = 4
        elif (name == "smartctl" and "-t" in argv) or (name == "nvme" and "device-self-test" in argv):
            self.selftest_kind = (1 if argv[argv.index("-t") + 1] == "short" else 2) if name == "smartctl" else int(argv[argv.index("-s") + 1])
            self.selftest_active, self.selftest_polls = True, 0
            result.stdout = "[SYNTHETIC] Device self-test command accepted; completion requires a fresh result.\n"
        elif name == "fio" and "--version" in argv:
            result.stdout = "fio-3.38\n"
        elif name == "fio":
            length = int(opts["size"])
            sample = opts.get("rw") == "write"
            if sample:
                self.payload_mutations += 1
            if self.scenario == "medium-error" and not sample:
                self.medium_failed = True
                result.returncode = 1
                result.stderr = "fio: io_u error on file %s: Input/output error: read offset=1073741824\n" % opts["filename"]
                length //= 2
            data = {"fio version": "fio-3.38", "jobs": [{"jobname": "disktest", "error": 5 if result.returncode else 0,
                    "read": {"io_bytes": length, "total_ios": length // int(opts["bs"])},
                    "write": {"io_bytes": length if sample else 0}, "synthetic": True}]}
            result.stdout = json.dumps(data, indent=2) + "\n"
            if not sample and result.returncode == 0:
                self.full_read = True
        elif name == "dd":
            size = int(opts["count"])
            writing = opts.get("if") == "/dev/zero"
            whole = size == self.device.size and not writing
            if writing:
                self.payload_mutations += 1
            amount = size
            if self.scenario == "medium-error" and whole:
                self.medium_failed = True
                result.returncode = 1
                result.stderr = "dd: error reading '%s': Input/output error\n" % opts.get("if")
                amount = size // (2 * self.device.logical) * self.device.logical
            if self.scenario == "cancel" and whole:
                result.returncode, result.interrupted = -2, True
                result.stderr = "[SYNTHETIC] SIGINT delivered; child actually exited before ownership release.\n"
                amount = size // (4 * self.device.logical) * self.device.logical
            result.stderr += "%s+%s records in\n%s+%s records out\n%d bytes (synthetic) copied, 10.000 s, 215 MB/s\n" % (
                amount // (4 * MIB), int(bool(amount % (4 * MIB))), amount // (4 * MIB), int(bool(amount % (4 * MIB))), amount)
            if whole and result.returncode == 0:
                self.full_read = True
        elif name == "parted":
            self.payload_mutations += 1
            if "mklabel" in argv:
                self.device.children = []
                self.signatures = True
            if "mkpart" in argv:
                start, end = int(argv[-2][:-1]), int(argv[-1][:-1])
                path = self.device.path + ("p1" if self.device.protocol == "nvme" else "1")
                self.device.children = [Child(path, "259:78" if self.device.protocol == "nvme" else "8:241", start, end - start + 1)]
            result.stdout = "[SYNTHETIC] Partition table updated.\n"
        elif name == "wipefs" and "--all" in argv:
            self.payload_mutations += 1
            result.stdout = "%s: synthetic signatures erased\n" % argv[-1]
            if argv[-1] == self.device.path:
                self.device.children, self.signatures = [], False
        elif name == "wipefs":
            result.stdout = json.dumps({"signatures": []}) + "\n"
        elif name == "mkfs.ext4":
            self.payload_mutations += 1
            result.stdout = "mke2fs 1.47.0 [SYNTHETIC]\nCreating filesystem; discard disabled; lazy inode/journal initialization selected.\nWriting superblocks and filesystem accounting information: done\n"
        elif name == "e2fsck":
            result.stdout = "e2fsck 1.47.0 [SYNTHETIC]\nPass 1: Checking inodes, blocks, and sizes\nPass 2: Checking directory structure\nPass 3: Checking directory connectivity\nPass 4: Checking reference counts\nPass 5: Checking group summary information\nSynthetic filesystem: clean; no modifications requested.\n"
        elif name == "blkdiscard":
            if self.scenario == "discard-error":
                result.returncode = 1
                result.stderr = "blkdiscard: discard ioctl failed: Operation not supported [SYNTHETIC]\n"
            else:
                result.stdout = "%s: Discarded %s bytes from offset 0 [SYNTHETIC]\n" % (self.device.path, self.device.size)
        elif name == "hdparm" and "-I" in argv:
            result.stdout = "\n%s [SYNTHETIC]:\nATA device, with non-removable media\n\tModel Number: %s\n\tSerial Number: %s\n\tLogical sector size: %s bytes\n\tPhysical sector size: %s bytes\n\tSMART feature set\n\tFLUSH_CACHE_EXT\n" % (self.device.path, self.device.model, self.device.serial, self.device.logical, self.device.physical)
        elif name == "sg_inq":
            result.stdout = "[SYNTHETIC] standard/VPD inquiry\n  Vendor identification: %s\n  Product identification: %s\n  Unit serial number: %s\n  Device identifier: %s\n" % (self.device.vendor, self.device.model, self.device.serial, self.device.wwn)
        elif name == "sg_readcap":
            result.stdout = "Read Capacity results [SYNTHETIC]:\n  Last logical block address=%s\n  Logical block length=%s bytes\n  Exposed capacity=%s bytes\n" % (self.device.size // self.device.logical - 1, self.device.logical, self.device.size)
        elif name == "sg_logs":
            result.stdout = "[SYNTHETIC] Supported log pages: read/write/verify error counters, temperature, self-test\n  Total uncorrected read errors: %d\n  Temperature: 32 C\n" % int(self.medium_failed)
        elif name == "nvme":
            result.stdout = "NVMe %s [SYNTHETIC]\n  Controller: %s; NSID: %s\n  Model: %s\n  Serial: %s\n  Critical warning: 0; media errors: 0\n" % (argv[1], self.device.controller, self.device.nsid, self.device.model, self.device.serial)
        else:
            result.stdout = "[SYNTHETIC] %s completed; no hardware operation was performed.\n" % name
        if display:
            self.ui.raw(result.stdout)
            self.ui.raw(result.stderr)
            if name == "dd":
                self.ui.say("Transfer [SYNTHETIC] " + progress_text(amount, size, 10.0))
        if announce:
            self.ui.say("EXIT [SYNTHETIC] status=%s elapsed=%.3fs%s" %
                        (result.returncode, result.elapsed, " interrupted" if result.interrupted else ""),
                        "INFO" if result.returncode == 0 else "WARN")
        return result


class SimProbe(Probe):
    """In-memory synthetic topology; live Probe is independently tested with sysfs fixtures."""
    def discover(self, reference, verbose=True):
        if reference and reference not in (self.runner.device.path, Path(self.runner.device.path).name):
            raise CheckError("Simulation accepts only its fixture device reference: " + self.runner.device.path)
        current = copy.deepcopy(self.runner.device)
        obj, _issues = self.smart(current, announce=verbose)
        current.health = decode_health(obj)
        if verbose:
            self.ui.say("SYNTHETIC topology: %s, diskseq=%s, children=%s, no mounts/holders/process users" %
                        (current.path, current.diskseq, len(current.children)))
        return current

    def revalidate(self, expected):
        if self.runner.scenario == "identity-change" and (self.runner.payload_mutations or self.runner.full_read):
            self.runner.device.diskseq = "7702"
            self.runner.device.serial = "SIM-REPLACEMENT-DO-NOT-USE"
        current = self.discover(expected.path, verbose=False)
        if current.identity() != expected.identity():
            raise CheckError("Synthetic target identity/instance changed; binding invalidated before next operation")
        if current.mounts or current.holders or current.reasons:
            raise CheckError("Synthetic target has unresolved ownership/eligibility")
        return current


def finite_number(value, allow_zero=True):
    try:
        result = float(value)
    except (TypeError, ValueError):
        raise argparse.ArgumentTypeError("Enter a finite number of seconds/degrees")
    if not math.isfinite(result) or result < 0 or (not allow_zero and result == 0):
        raise argparse.ArgumentTypeError("Value must be finite and %s" % ("nonnegative" if allow_zero else "positive"))
    return result


def argument_parser():
    parser = argparse.ArgumentParser(description="Terminal-only, fail-closed Linux drive qualification. Python 3.8+; no shell evaluation.",
                                     epilog="No arguments starts the audited wizard. No automatic logs/checkpoints are written. --simulate uses no hardware commands.")
    parser.add_argument("device_ref", nargs="?", help="Exact /dev reference or kernel name, e.g. sda or nvme0n1; never guessed")
    parser.add_argument("--device", default="", help="Same as positional device; do not provide both")
    parser.add_argument("--profile", choices=PROFILES, default="read")
    parser.add_argument("--brand", default="", help="Audited physical-label/OEM brand; can strengthen restrictions, never remove measured restrictions")
    parser.add_argument("--context", choices=("technical", "company"), default="technical", help="Technical profile evidence or company QO routing; neither auto-accepts a part")
    parser.add_argument("--platform", default="unknown", help="Intended deployment, not transport; generic-linux enables the eligible Linux route, others inventory/handoff. See --list-platforms")
    parser.add_argument("--order-ref", default="", help="Operator-audited Quality Order reference")
    parser.add_argument("--part-number", default="", help="Physical/carrier part number checked against QO and any compatibility matrix")
    parser.add_argument("--target-system", default="", help="Intended system/platform record; never an automatic remote connection target")
    for setting in ("order-reviewed", "part-match", "system-match", "full-write-required"):
        parser.add_argument("--" + setting, choices=("unknown", "yes", "no"), default="unknown", help="Operator attestation; not automatically measured or inferred")
    parser.add_argument("--policy-file", default="", help="Explicit trusted UTF-8 JSON restrictions/manual routes; no executable actions or safety bypass")
    parser.add_argument("--list-platforms", action="store_true", help="Show embedded and explicitly configured routes without touching a device")
    parser.add_argument("--check-policy", action="store_true", help="Validate the selected policy file and print its digest; no device access")
    for name in ("serial", "id", "model", "vendor", "firmware", "protocol", "transport", "media"):
        parser.add_argument("--expect-" + name, default="", help="Required exact observed %s; mismatch holds" % name)
    parser.add_argument("--expect-rpm", type=int, default=None, help="Exact measured RPM; 0 for an SSD")
    parser.add_argument("--expect-logical", type=int, default=None, help="Exact logical sector bytes")
    parser.add_argument("--expect-physical", type=int, default=None, help="Exact physical sector bytes")
    parser.add_argument("--expect-size", type=parse_size, default=None, help="Exact exposed capacity in bytes")
    parser.add_argument("--allow-destructive", action="store_true", help="Authorize selected metadata/payload changes after identity gates")
    parser.add_argument("--yes", action="store_true", help="Accept the printed plan; never bypasses eligibility/identity gates")
    parser.add_argument("--plan-only", action="store_true", help="Print plan and stop; discovery is read-only")
    parser.add_argument("--interactive", action="store_true", help="Run the full device-first audited wizard")
    parser.add_argument("--self-test", choices=("none", "short", "long", "both"), default="short")
    parser.add_argument("--sample-bytes", type=parse_size, default=GIB, help="Maximum front/tail sample size, default 1GiB")
    parser.add_argument("--scratch-bytes", type=parse_size, default=GIB, help="Maximum temporary partition size, default 1GiB")
    parser.add_argument("--discard", action="store_true", help="Explicit optional final discard, eligible SSD profile only; never HP/HPE")
    parser.add_argument("--remove", choices=("none", "scsi"), default="none", help="Optional OS detach of mapped local SCSI target only")
    parser.add_argument("--hotplug-confirmed", action="store_true", help="Operator independently verified this exact slot supports live physical removal")
    parser.add_argument("--slot", default="", help="Physical slot/bay recorded for optional removal")
    parser.add_argument("--timeout", type=finite_number, default=0.0, help="Per-workload soft deadline seconds, 0=no deadline; child exit is still awaited")
    parser.add_argument("--selftest-timeout", type=lambda x: finite_number(x, False), default=14400.0,
                        help="Autonomous test polling deadline seconds, default 14400; expiry is incomplete, not proof of media failure")
    parser.add_argument("--poll-seconds", type=lambda x: finite_number(x, False), default=30.0)
    parser.add_argument("--heartbeat", type=lambda x: finite_number(x, False), default=15.0)
    parser.add_argument("--max-temperature", type=lambda x: finite_number(x, False), default=None,
                        help="Temperature gate before operations and at self-test polls, not continuous protection; Celsius, no invented universal limit")
    parser.add_argument("--step", action="store_true", help="Interactive pause after each completed stage: continue/wait/stop")
    parser.add_argument("--recovery", choices=("ask", "stop"), default="ask", help="After failure: optional bounded read-only recheck, never a write retry")
    parser.add_argument("--color", choices=("auto", "always", "never"), default="auto")
    parser.add_argument("--audit-output", choices=("full", "compact"), default="full",
                        help="full streams all native/JSON evidence; compact suppresses repeated gate bodies and renders smartctl native output from JSON")
    parser.add_argument("--simulate", choices=tuple(SCENARIOS), default="", help="Use a synthetic in-memory backend; no real command or device access")
    parser.add_argument("--list-scenarios", action="store_true")
    parser.add_argument("--version", action="version", version="disktest " + VERSION)
    return parser


def validate_config(config, device=None):
    if config.context not in ("technical", "company"):
        raise CheckError("Unknown result context")
    if config.platform not in platform_catalog(config):
        raise CheckError("Unknown platform; use --list-platforms before selecting a device")
    for name in ("order_reviewed", "part_match", "system_match", "full_write_required"):
        if getattr(config, name) not in ("unknown", "yes", "no"):
            raise CheckError(name + " must be unknown, yes or no")
    for name in ("order_ref", "part_number", "target_system", "brand"):
        value = getattr(config, name)
        if not isinstance(value, str) or len(value) > 2000 or any(ord(c) < 32 or ord(c) == 127 for c in value):
            raise CheckError(name + " must be bounded text without control characters")
    for name in ("timeout", "selftest_timeout", "poll_seconds", "heartbeat"):
        finite_number(getattr(config, name), name == "timeout")
    if config.max_temperature is not None:
        finite_number(config.max_temperature, False)
    for name in ("sample_bytes", "scratch_bytes"):
        value = getattr(config, name)
        if type(value) is not int or value <= 0 or value > 2 ** 63 - 1:
            raise CheckError(name + " must be an exact positive integer <=2^63-1")
    if config.scratch_bytes < 32 * MIB:
        raise CheckError("Scratch partition must be at least 32MiB")
    if device is not None and device.logical in (512, 4096) and config.sample_bytes < device.logical:
        raise CheckError("Sample must contain at least one whole logical sector")
    for fieldname in ("expect_rpm", "expect_logical", "expect_physical", "expect_size"):
        value = getattr(config, fieldname)
        if value is not None and exact_int(value) is None:
            raise CheckError(fieldname + " must be a nonnegative exact integer")


def audit_settings(config, device, probe, ui):
    """One shared question function, with observations kept separate from expectations."""
    ui.say("Audit each observed field. Enter accepts the bracketed value; back restarts configuration; quit stops.")
    ui.say("A changed value is checked against fresh hardware. Physical-label brand can add restrictions, but cannot rewrite protocol/identity/geometry.")
    fields = (("Serial number", "serial", "expect_serial"), ("Model", "model", "expect_model"),
              ("Vendor", "vendor", "expect_vendor"), ("Firmware", "firmware", "expect_firmware"),
              ("Command protocol", "protocol", "expect_protocol"), ("Transport", "transport", "expect_transport"),
              ("Media type", "media", "expect_media"), ("Rotation RPM (0=SSD)", "rpm", "expect_rpm"),
              ("Logical sector bytes", "logical", "expect_logical"), ("Physical sector bytes", "physical", "expect_physical"),
              ("Capacity bytes", "size", "expect_size"))
    for label, attribute, setting in fields:
        observed = getattr(device, attribute)
        shown = "unavailable" if observed is None or observed == "" else str(observed)
        def validate(text, attr=attribute, measured=observed, default=shown):
            if text == default:
                return measured
            fresh = probe.discover(device.path, verbose=True)
            actual = getattr(fresh, attr)
            if fresh.identity() != device.identity():
                ui.say("Hardware identity/geometry changed while auditing. Restart the complete device audit.", "WARN")
                raise Back()
            if text != str(actual):
                raise CheckError("Conflict: entered %r, measured %r. Enter accepts the measurement; back selects/re-audits the target. An expectation cannot overwrite hardware." % (text, actual))
            return actual
        setattr(config, setting, ui.question(label, shown, validator=validate))
    ident = device.unique_id()
    def validate_id(text):
        if text != (ident or "unavailable"):
            raise CheckError("Unique ID mismatch. Back re-audits the device; this is not an identity override.")
        return ident
    config.expect_id = ui.question("Unique physical ID", ident or "unavailable", validator=validate_id)
    config.brand = ui.question("Physical-label/OEM brand", config.brand or device.vendor or "unknown",
                               hint="Check the physical label and known OEM offering. The embedded model rules cover documented examples, not every OEM offering.")
    config = audit_context(config, device, ui)
    config.profile = ui.question("Qualification profile", config.profile, PROFILES,
                                 hint="read preserves logical contents; metadata/hdd/ssd destroy existing layout/data. HP/HPE metadata-only rules still apply.")
    config.self_test = ui.question("Self-tests", config.self_test, ("none", "short", "long", "both"))
    config.sample_bytes = ui.question("Sample byte limit", str(config.sample_bytes), validator=parse_size)
    config.scratch_bytes = ui.question("Temporary partition byte limit", str(config.scratch_bytes), validator=parse_size)
    config.timeout = ui.question("Workload deadline seconds (0=none)", str(config.timeout), validator=finite_number)
    config.selftest_timeout = ui.question("Self-test deadline seconds", str(config.selftest_timeout), validator=lambda x: finite_number(x, False),
                                          hint="Choose enough time for the reported vendor test duration. The default 14400s is not a universal expected completion time.")
    config.poll_seconds = ui.question("Self-test polling seconds", str(config.poll_seconds), validator=lambda x: finite_number(x, False))
    config.heartbeat = ui.question("Silent-command heartbeat seconds", str(config.heartbeat), validator=lambda x: finite_number(x, False))
    temp = ui.question("Temperature stop limit Celsius or none", str(config.max_temperature) if config.max_temperature is not None else "none",
                       validator=lambda x: None if x.lower() == "none" else finite_number(x, False))
    config.max_temperature = temp
    config.discard = ui.question("Explicit final SSD discard", "yes" if config.discard else "no", ("yes", "no")) == "yes"
    config.remove = ui.question("Optional OS removal", config.remove, ("none", "scsi"))
    if config.remove == "scsi":
        config.slot = ui.question("Verified physical slot/bay", config.slot,
                                  validator=lambda x: x if x else (_ for _ in ()).throw(CheckError("A recorded physical slot is required")))
        config.hotplug_confirmed = ui.question("Platform explicitly supports live removal of this exact slot", "yes" if config.hotplug_confirmed else "no", ("yes", "no")) == "yes"
    config.step = ui.question("Pause after every completed stage", "yes" if config.step else "no", ("yes", "no")) == "yes"
    config.recovery = ui.question("Failure recovery interaction", config.recovery, ("ask", "stop"))
    config.audit_output = ui.question("Native evidence output", config.audit_output, ("full", "compact"))
    config.color = ui.question("Terminal color", config.color, ("auto", "always", "never"))
    ui.color = config.color == "always" or (config.color == "auto" and ui.stream.isatty() and "NO_COLOR" not in os.environ)
    policy = derive_policy(device, config)
    if policy.profile in ("metadata", "hdd", "ssd"):
        config.allow_destructive = ui.question("Authorize destruction of existing layout/data on this audited target", "no", ("yes", "no")) == "yes"
    config.audited = True
    config.interactive = True
    expect_identity(device, config)
    validate_config(config, device)
    return config


def outcome_exit(outcome):
    if outcome.verdict.startswith("PASS"):
        return 0
    if outcome.verdict.startswith("INVENTORY"):
        return 4
    if outcome.verdict.startswith("LIMITED"):
        return 3
    if "INTERRUPTED" in outcome.verdict or outcome.verdict.startswith("INCOMPLETE"):
        return 130
    return 2


def _main(argv=None):
    arguments = list(sys.argv[1:] if argv is None else argv)
    parser = argument_parser()
    args = parser.parse_args(arguments)
    if args.list_scenarios:
        print("Synthetic fixtures only; none execute real commands or access real devices.")
        for name, meaning in SCENARIOS.items():
            print("%-24s %s" % (name, meaning))
        return 0
    if args.device_ref and args.device:
        parser.error("Use either the positional device or --device, not both")
    values = vars(args).copy()
    values["device"] = values.pop("device_ref") or values["device"]
    values.pop("list_scenarios")
    list_platforms = values.pop("list_platforms")
    check_policy = values.pop("check_policy")
    config = Config(**values)
    config.interactive = config.interactive or not arguments
    ui = UI(config.color)
    try:
        if config.policy_file:
            config.policy_data, config.policy_digest, config.policy_file = read_policy_file(config.policy_file)
        if list_platforms:
            for pid, entry in platform_catalog(config).items():
                ui.say("%-20s %s | %s" % (pid, "LOCAL IF ELIGIBLE" if pid == "generic-linux" else "MANUAL / INVENTORY", entry["title"]))
            return 0
        if check_policy:
            if not config.policy_file:
                raise CheckError("--check-policy requires an explicit --policy-file")
            ui.say("POLICY VALID: %s | schema=1 | SHA256=%s" % (config.policy_data["policy_id"], config.policy_digest), "PASS")
            ui.raw(json.dumps(config.policy_data, indent=2, ensure_ascii=True, sort_keys=True) + "\n")
            ui.say("Validation establishes schema/trust only, not company approval or compatibility. No device was accessed.")
            return 0
        validate_config(config)
        announce_policy_snapshot(config, ui)
    except (CheckError, OSError, ValueError, argparse.ArgumentTypeError) as exc:
        ui.say("FINAL CONCLUSION — CONFIGURATION HOLD: " + str(exc), "FAIL")
        ui.say("Policy and context validation failed before any device command.")
        return 2
    runner = SimRunner(config.simulate, ui, config.heartbeat) if config.simulate else Runner(ui, config.heartbeat)
    probe = SimProbe(runner, ui) if config.simulate else Probe(runner, ui)
    runner.audit_output = config.audit_output
    ui.say("DISKTEST %s — %s" % (VERSION, "SYNTHETIC SIMULATION — no real command execution/device I/O" if config.simulate else "LIVE Linux device procedure"), "STEP")
    if config.simulate:
        ui.say(SCENARIOS[config.simulate])
        config.device = config.device or runner.device.path
        if not any(a == "--platform" or a.startswith("--platform=") for a in arguments):
            config.platform = "generic-linux"
            ui.say("SYNTHETIC FIXTURE declares generic-linux deployment; live runs default to unknown. Use --platform unknown to exercise unresolved classification.")
    try:
        while True:
            try:
                if config.interactive or not config.device:
                    config.device = ui.question("Exact device reference (for example sda or nvme0n1)", config.device,
                                                validator=lambda text: text if text else (_ for _ in ()).throw(CheckError("Device is required; namespace names are never guessed")))
                if config.interactive:
                    chosen = ui.question("Optional restrictive policy file or none", config.policy_file or "none",
                                         hint="Only an explicitly selected trusted JSON file is read. It cannot authorize writes or remote execution.")
                    if chosen.lower() == "none":
                        config.policy_file, config.policy_data, config.policy_digest = "", {}, ""
                    elif chosen != config.policy_file:
                        config.policy_data, config.policy_digest, config.policy_file = read_policy_file(chosen)
                        announce_policy_snapshot(config, ui)
                    if config.platform not in platform_catalog(config):
                        ui.say("Previous platform is absent from the selected policy; classification returns to unknown.", "WARN")
                        config.platform = "unknown"
                validate_config(config)
                device = probe.discover(config.device, verbose=True)
                config.device = device.path
                if config.interactive:
                    config = audit_settings(config, device, probe, ui)
                validate_config(config, device)
                expect_identity(device, config)
                policy = derive_policy(device, config)
                plan = build_plan(device, config, policy)
                print_plan(device, config, policy, plan, ui)
                if config.plan_only:
                    ui.say("PLAN ONLY: no test, self-test, metadata change, write, discard or removal was executed.")
                    return 0
                if not config.yes:
                    if not sys.stdin.isatty() and not config.interactive:
                        raise CheckError("No interactive terminal for plan approval. Inspect --plan-only, then use --yes with all required authorization/identity options.")
                    action = ui.question("Execute this exact plan? yes/no/back", "no", ("yes", "no", "back"))
                    if action == "no":
                        ui.say("Declined. No qualification stage executed.")
                        return 130
                runner.heartbeat = config.heartbeat
                runner.audit_output = config.audit_output
                return outcome_exit(execute(device, config, runner, probe, ui))
            except Back:
                ui.say("Returning to device/settings audit. Previously observed hardware values are re-probed.", "WARN")
                config.interactive, config.yes, config.audited = True, False, False
                continue
            except Cancelled:
                raise
            except (CheckError, argparse.ArgumentTypeError) as exc:
                if config.interactive:
                    ui.say(str(exc), "FAIL")
                    action = ui.question("Configuration conflict: retry audit or stop", "stop", ("retry", "stop"))
                    if action == "retry":
                        continue
                raise
    except (Cancelled, KeyboardInterrupt) as exc:
        ui.say("FINAL CONCLUSION — INCOMPLETE / INTERRUPTED: " + (str(exc) or "Operator interruption"), "WARN")
        return 130
    except (CheckError, OSError, ValueError, argparse.ArgumentTypeError) as exc:
        ui.say("FINAL CONCLUSION — NOT STARTED / HOLD: " + str(exc), "FAIL")
        ui.say("No later workload is authorized. Any discovery evidence above is not a drive qualification result.")
        return 2


def main(argv=None):
    """Handle SIGTERM even during wizard input, polling sleep and stage waits."""
    previous = signal.getsignal(signal.SIGTERM)
    def terminate(signum, frame):
        # Cancellation must not be swallowed by diagnostic CheckError recovery.
        raise KeyboardInterrupt("SIGTERM requested an orderly stop; autonomous hardware work may still be active")
    signal.signal(signal.SIGTERM, terminate)
    try:
        return _main(argv)
    except (Cancelled, KeyboardInterrupt) as exc:
        UI("never").say("FINAL CONCLUSION — INCOMPLETE / INTERRUPTED: " + (str(exc) or "Operator interruption"), "WARN")
        return 130
    except (CheckError, OSError, ValueError) as exc:
        try:
            UI("never").say("FINAL CONCLUSION — HOLD: " + str(exc), "FAIL")
        except (CheckError, OSError, ValueError):
            pass
        return 2
    finally:
        signal.signal(signal.SIGTERM, previous)


if __name__ == "__main__":
    sys.exit(main())
