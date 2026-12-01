#!/usr/bin/env python3
"""Disktest: Linux drive qualification with optional evidence logging, Python 3.8+.

No shell evaluation, automatic privilege escalation, firmware
changes, sector conversion, sanitize, controller resets or speculative repairs.
Simulation is a separate backend using the same policy/planner/workflow.
"""
import argparse
import dataclasses
import copy
import codecs
import contextlib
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
import textwrap
import pwd
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

VERSION = "0.5.1"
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


class JobNotReady(CheckError):
    """An operator-only work-order prerequisite has not been confirmed."""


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
    selftest_source: str = ""
    kernel_identity: Dict[str, str] = field(default_factory=dict)
    identity_notes: List[str] = field(default_factory=list)
    telemetry_limitations: List[str] = field(default_factory=list)
    selftest_estimates: Dict[str, int] = field(default_factory=dict)
    selftest_active: Optional[bool] = None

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
    # Executor scope is derived automatically for every public invocation.
    # Explicit narrower scopes remain internal for policy/engine regression tests.
    profile: str = "auto"
    brand: str = ""
    job_check: str = "unknown"
    platform: str = "generic-linux"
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
    self_test: str = "both"
    discard: bool = False
    remove: str = "none"
    sample_bytes: int = GIB
    scratch_bytes: int = GIB
    timeout: float = 0.0
    selftest_timeout: float = 0.0  # auto: device estimate plus margin, bounded
    poll_seconds: float = 30.0
    heartbeat: float = 15.0
    max_temperature: Optional[float] = None
    color: str = "auto"
    interactive: bool = False
    audited: bool = False
    hotplug_confirmed: bool = False
    slot: str = ""
    recovery: str = "auto"
    step: bool = False
    audit_output: str = "normal"
    progress: str = "auto"
    log_path: Optional[str] = None
    no_log: bool = False
    log_level: str = "debug"
    log_setup_done: bool = False
    tool_snapshot: Optional[Dict[str, bool]] = field(default=None, repr=False)
    advanced: bool = False
    accept_optional_smart_gap: bool = False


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
    stage_results: List[Dict[str, Any]] = field(default_factory=list)
    final_health: Dict[str, Any] = field(default_factory=dict)
    diagnostic_notes: List[str] = field(default_factory=list)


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


# Optional evidence logging. This fragment uses the program's existing stdlib
# imports, CheckError, and safe_output; no third-party package is required.

LOG_LEVELS = ("readable", "normal", "native", "debug")
LOG_CATEGORIES = ("display", "native", "debug", "progress")


def suggested_log_name(brand, model, serial):
    """Portable identity-derived filename; its components never become paths."""
    import unicodedata

    def component(value, fallback, limit):
        original = str(value or "")
        plain = unicodedata.normalize("NFKD", original).encode("ascii", "ignore").decode("ascii")
        clean = re.sub(r"[^A-Za-z0-9_-]+", "_", plain)
        clean = re.sub(r"_+", "_", clean).strip("_-") or fallback
        if len(clean) > limit:
            clean = clean[:limit - 9].rstrip("_-") + "_" + hashlib.sha256(original.encode("utf-8", "surrogatepass")).hexdigest()[:8]
        return clean

    return "_".join((component(brand, "UNKNOWN-BRAND", 32),
                     component(model, "UNKNOWN-MODEL", 80),
                     component(serial, "UNKNOWN-SERIAL", 64))) + ".log.txt"


class EvidenceLog:
    """Opt-in, exclusive, plain-text evidence with an independent detail level.

    Before open(), a bounded in-memory prelude retains all categories. It does
    not touch a filesystem. A declined log is discarded. If the prelude exceeds
    either bound, open() refuses to claim a complete beginning for this attempt.

    The caller must validate the held parent directory against the current disk
    using directory_guard(fd, stat), both at open and after target changes.
    Guards may raise CheckError or return False. A successful guard may return
    None. The log is not a tamper-proof or crash-proof audit system.
    """
    def __init__(self, level="debug", max_buffer_bytes=4 * 1024 * 1024,
                 max_buffer_records=4096):
        if type(max_buffer_bytes) is not int or max_buffer_bytes <= 0:
            raise CheckError("Log prelude byte limit must be a positive integer")
        if type(max_buffer_records) is not int or max_buffer_records <= 0:
            raise CheckError("Log prelude record limit must be a positive integer")
        self.fd = None
        self.directory_fd = None
        self.path = ""
        self.filename = ""
        self.failed = False
        self.failure_reason = ""
        self.closed = False
        self.closed_cleanly = False
        self.discarded = False
        self.prelude_truncated = False
        self.max_buffer_bytes = max_buffer_bytes
        self.max_buffer_records = max_buffer_records
        self.buffered_bytes = 0
        self._prelude = []
        self.bytes_written = 0
        self._file_identity = None
        self._owner = None
        self._level = "debug"
        self.level = level

    @property
    def active(self):
        return self.fd is not None and not self.closed

    @property
    def buffered_records(self):
        return len(self._prelude)

    @property
    def level(self):
        return self._level

    @level.setter
    def level(self, value):
        if value not in LOG_LEVELS:
            raise CheckError("Unknown log detail; choose readable, normal, native or debug")
        previous = self._level
        self._level = value
        if self.active and previous != value:
            self.write("\n[%s] LOG DETAIL: %s -> %s\n" % (self._stamp(), previous, value))

    @staticmethod
    def _stamp():
        return datetime.datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S %Z")

    def _accept(self, category):
        return category in ("display", "progress") or self.level == "debug" or (
            category == "native" and self.level in ("normal", "native"))

    def _fail(self, reason, cause=None):
        self.failed = True
        self.failure_reason = "Evidence log failed: " + str(reason)
        error = CheckError(self.failure_reason + "; stop further workload. The existing file may contain only a partial record.")
        if cause is None:
            raise error
        raise error from cause

    def _verify_file(self):
        """Detect lost/replaced/modified destinations before extending evidence."""
        if self.failed:
            raise CheckError(self.failure_reason + "; logging remains blocked")
        if not self.active:
            raise CheckError("Evidence log is not open")
        try:
            if os.readlink("/proc/self/fd/" + str(self.directory_fd)) != str(Path(self.path).parent):
                raise CheckError("the log parent directory was moved or detached from its selected path")
            current = os.fstat(self.fd)
            entry = os.stat(self.filename, dir_fd=self.directory_fd, follow_symlinks=False)
            identity = (current.st_dev, current.st_ino)
            if not stat.S_ISREG(current.st_mode) or not stat.S_ISREG(entry.st_mode):
                raise CheckError("the destination is no longer a regular file")
            if identity != self._file_identity or (entry.st_dev, entry.st_ino) != identity:
                raise CheckError("the named log file was replaced or moved")
            if current.st_nlink != 1 or current.st_size != self.bytes_written:
                raise CheckError("the log was unlinked, linked elsewhere or its size changed externally")
            if (current.st_uid, current.st_gid) != self._owner or stat.S_IMODE(current.st_mode) != 0o600:
                raise CheckError("log ownership or private permissions changed")
        except (OSError, ValueError, CheckError) as exc:
            self._fail(str(exc), exc)

    def _write_bytes(self, data):
        self._verify_file()
        view = memoryview(data)
        offset = 0
        try:
            while offset < len(view):
                try:
                    count = os.write(self.fd, view[offset:])
                except InterruptedError:
                    continue
                if not isinstance(count, int) or count <= 0:
                    raise OSError(errno.EIO, "log write made no progress")
                self.bytes_written += count
                offset += count
        except (OSError, ValueError) as exc:
            self._fail(str(exc), exc)

    def write(self, text, category="display"):
        """Preserve chunk/newline structure; controls are visible escapes."""
        if category not in LOG_CATEGORIES:
            raise CheckError("Unknown evidence-log category: " + str(category))
        if self.discarded:
            return
        if self.failed:
            raise CheckError(self.failure_reason + "; logging remains blocked")
        if self.closed:
            raise CheckError("Evidence log was already closed; later evidence cannot be recorded")
        if self.active and not self._accept(category):
            return
        data = safe_output(text).encode("utf-8")
        if not data:
            return
        if self.active:
            self._write_bytes(data)
            return
        if self.prelude_truncated:
            return
        if self.buffered_bytes + len(data) > self.max_buffer_bytes or len(self._prelude) >= self.max_buffer_records:
            self.prelude_truncated = True
            self._prelude.clear()
            self.buffered_bytes = 0
            return
        self._prelude.append((category, data))
        self.buffered_bytes += len(data)

    def open(self, path, directory_guard, owner=None):
        """Create one new private file after validating its opened directory.

        Existing files, symlink components and final symlinks are never followed
        or overwritten. owner, if supplied, is a caller-verified (uid, gid) pair;
        this class does not trust SUDO_* or infer another user's identity.
        """
        if self.active or self.closed or self.discarded or self.failed:
            raise CheckError("This evidence-log session cannot open another destination")
        if self.prelude_truncated:
            raise CheckError("Initial evidence exceeded the bounded pre-log buffer. A complete log cannot be created for this attempt; no log file was created.")
        if not callable(directory_guard):
            raise CheckError("A target-filesystem safety check is required before creating a log")
        if owner is not None and (not isinstance(owner, tuple) or len(owner) != 2 or
                                  any(type(n) is not int or not 0 <= n <= 2 ** 32 - 2 for n in owner)):
            raise CheckError("Log owner must be an explicitly verified nonnegative (uid, gid) pair")
        try:
            value = os.fspath(path)
        except TypeError as exc:
            raise CheckError("Log destination must be a filesystem path") from exc
        if not isinstance(value, str) or not value.strip() or any(not c.isprintable() for c in value):
            raise CheckError("Log destination must be a nonempty path without control characters")
        if value.endswith(os.sep):
            raise CheckError("Log destination must include a filename")
        absolute = os.path.abspath(value)
        parts = Path(absolute).parts
        if len(parts) < 2 or parts[-1] in (".", ".."):
            raise CheckError("Log destination must include a filename")
        if not hasattr(os, "O_NOFOLLOW") or not hasattr(os, "O_DIRECTORY"):
            raise CheckError("Safe log creation requires no-follow directory descriptors")
        directory = None
        descriptor = None
        created = False
        try:
            directory = os.open(os.sep, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
            for component in parts[1:-1]:
                child = os.open(component, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
                                dir_fd=directory)
                os.close(directory)
                directory = child
            if directory_guard(directory, os.fstat(directory)) is False:
                raise CheckError("Log directory is not confirmed separate from the tested disk")
            descriptor = os.open(parts[-1], os.O_WRONLY | os.O_CREAT | os.O_EXCL |
                                 os.O_NOFOLLOW | os.O_CLOEXEC, 0o600, dir_fd=directory)
            created = True
            file_stat = os.fstat(descriptor)
            if not stat.S_ISREG(file_stat.st_mode) or file_stat.st_nlink != 1:
                raise CheckError("New log destination is not a private regular file")
            os.fchmod(descriptor, 0o600)
            if owner is not None:
                os.fchown(descriptor, owner[0], owner[1])
            file_stat = os.fstat(descriptor)
            expected_owner = owner or (file_stat.st_uid, file_stat.st_gid)
            if (file_stat.st_uid, file_stat.st_gid) != expected_owner:
                raise CheckError("New log ownership was not established")
        except BaseException as exc:
            if descriptor is not None:
                os.close(descriptor)
            if directory is not None:
                os.close(directory)
            if created:
                self.failed = True
                self.failure_reason = "Requested log creation failed after creating the new file: " + str(exc)
            if isinstance(exc, (KeyboardInterrupt, SystemExit, Cancelled)):
                raise
            if not isinstance(exc, (OSError, ValueError, OverflowError, CheckError)):
                raise
            suffix = " A new empty file may remain; it will never be overwritten automatically." if created else " No log file was created."
            raise CheckError("Cannot create evidence log %s: %s.%s" % (safe_output(absolute), exc, suffix)) from exc
        self.fd, self.directory_fd = descriptor, directory
        self.path, self.filename = absolute, parts[-1]
        self._file_identity = (file_stat.st_dev, file_stat.st_ino)
        self._owner = expected_owner
        prelude = self._prelude
        self._prelude = []
        self.buffered_bytes = 0
        self.write("DISKTEST EVIDENCE LOG\nCreated: %s\nDetail: %s\n" % (self._stamp(), self.level))
        self.write("Plain UTF-8; terminal controls are escaped. Buffered setup records follow in their original order.\n\n")
        for category, data in prelude:
            if self._accept(category):
                self._write_bytes(data)
        self.write("\n[%s] LOG OPENED: %s\n" % (self._stamp(), self.path))
        self.checkpoint()
        try:
            os.fsync(self.directory_fd)  # Persist the newly created directory entry too.
        except (OSError, ValueError) as exc:
            self._fail("cannot synchronize the new log directory entry: " + str(exc), exc)
        return self.path

    def validate_location(self, directory_guard):
        """Revalidate for the current target, especially after Back/reselection."""
        if not self.active:
            return
        self._verify_file()
        try:
            if not callable(directory_guard) or directory_guard(self.directory_fd, os.fstat(self.directory_fd)) is False:
                raise CheckError("Log directory is not confirmed separate from the current tested disk")
        except (OSError, ValueError, CheckError) as exc:
            self._fail(str(exc), exc)

    def checkpoint(self):
        """Synchronize evidence at stage boundaries rather than each chunk."""
        if not self.active:
            return
        self._verify_file()
        try:
            os.fsync(self.fd)
        except (OSError, ValueError) as exc:
            self._fail(str(exc), exc)

    def discard(self):
        if self.active:
            raise CheckError("An active requested evidence log cannot be silently disabled")
        self._prelude.clear()
        self.buffered_bytes = 0
        self.discarded = True

    def close(self):
        if self.closed:
            return self.closed_cleanly
        try:
            if self.active and not self.failed:
                self.write("\n[%s] LOG CLOSED. Qualification outcome and limitations are reported above.\n" % self._stamp())
                self.checkpoint()
                self.closed_cleanly = True
        finally:
            if self.fd is not None:
                os.close(self.fd)
                self.fd = None
            if self.directory_fd is not None:
                os.close(self.directory_fd)
                self.directory_fd = None
            self._prelude.clear()
            self.buffered_bytes = 0
            self.closed = True
        return self.closed_cleanly


# Linux log-destination verification. Reads procfs/sysfs only; never opens a
# block device. The caller supplies the already-held parent directory FD.


def _log_read_kernel(path, limit=65536):
    try:
        with open(str(path), "r", encoding="utf-8", errors="surrogateescape") as stream:
            value = stream.read(limit + 1)
    except (OSError, ValueError) as exc:
        raise CheckError("Cannot establish log backing from %s: %s" % (path, exc))
    if len(value) > limit:
        raise CheckError("Log backing evidence exceeds its bounded input limit: %s" % path)
    return value


def _log_optional_kernel(path):
    try:
        os.stat(str(path))
    except FileNotFoundError:
        return None
    except OSError as exc:
        raise CheckError("Cannot inspect log backing evidence %s: %s" % (path, exc))
    return _log_read_kernel(path, 4096).strip()


def _log_entries(path, limit=4096):
    try:
        result = []
        with os.scandir(str(path)) as entries:
            for entry in entries:
                if len(result) >= limit:
                    raise CheckError("Log backing topology exceeds its inspection limit: %s" % path)
                result.append(entry.name)
        return sorted(result)
    except OSError as exc:
        raise CheckError("Cannot enumerate log backing topology %s: %s" % (path, exc))


def _log_unescape_mount(value):
    """Decode exactly the four escapes emitted for proc mount path fields."""
    escapes = {"040": " ", "011": "\t", "012": "\n", "134": "\\"}
    if re.search(r"\\(?!040|011|012|134)", value):
        raise CheckError("Unrecognized escape in log mount evidence")
    return re.sub(r"\\(040|011|012|134)", lambda match: escapes[match.group(1)], value)


def _log_mount_records(text):
    records = {}
    for line in text.splitlines():
        fields = line.split()
        try:
            separator = fields.index("-")
        except ValueError:
            raise CheckError("Malformed mountinfo while checking log destination")
        if (separator < 6 or len(fields) != separator + 4
                or not re.fullmatch(r"[0-9]+", fields[0])
                or not re.fullmatch(r"[0-9]+", fields[1])
                or not re.fullmatch(r"[0-9]+:[0-9]+", fields[2])):
            raise CheckError("Malformed mountinfo while checking log destination")
        mount_id = int(fields[0])
        root, point = (_log_unescape_mount(fields[index]) for index in (3, 4))
        if (mount_id <= 0 or mount_id in records or not root.startswith("/")
                or not point.startswith("/") or "\0" in root + point
                or os.path.normpath(point) != point):
            raise CheckError("Ambiguous mountinfo while checking log destination")
        records[mount_id] = {
            "mount_id": mount_id, "major_minor": fields[2], "root": root,
            "mountpoint": point, "fstype": fields[separator + 1],
            "options": fields[5].split(",") + fields[separator + 3].split(","),
        }
    return records


def _log_fd_mount(parent_fd, parent_stat, proc_root):
    base = Path(proc_root) / "self"
    info = _log_read_kernel(base / "fdinfo" / str(parent_fd))
    ids = re.findall(r"^mnt_id:\s*([0-9]+)\s*$", info, re.MULTILINE)
    if len(ids) != 1:
        raise CheckError("Held log directory has no unique kernel mount ID")
    mount_id = int(ids[0])
    records = _log_mount_records(_log_read_kernel(base / "mountinfo", 16 * 1024 * 1024))
    if mount_id not in records:
        raise CheckError("Held log directory mount is absent or changed; select another destination")
    record = records[mount_id]
    major_minor = "%s:%s" % (os.major(parent_stat.st_dev), os.minor(parent_stat.st_dev))
    if record["major_minor"] != major_minor:
        raise CheckError("Held log directory and mount backing disagree")
    try:
        actual = os.readlink(str(base / "fd" / str(parent_fd)))
    except OSError as exc:
        raise CheckError("Cannot resolve the held log directory: %s" % exc)
    if (not actual.startswith("/") or actual.endswith(" (deleted)")
            or os.path.normpath(actual) != actual
            or os.path.commonpath((actual, record["mountpoint"])) != record["mountpoint"]):
        raise CheckError("Held log directory path cannot be matched to its mount")
    if "ro" in record["options"]:
        raise CheckError("Log destination filesystem is read-only")
    return record


def _log_block_node(major_minor, sys_root):
    if not isinstance(major_minor, str) or not re.fullmatch(r"[0-9]{1,10}:[0-9]{1,10}", major_minor):
        raise CheckError("No valid kernel block identity for log backing comparison")
    root = Path(sys_root).resolve()
    try:
        node = (root / "dev" / "block" / major_minor).resolve(strict=True)
        node.relative_to(root / "devices")
        subsystem = (node / "subsystem").resolve(strict=True).name
    except (OSError, RuntimeError, ValueError) as exc:
        raise CheckError("Unresolved block backing %s: %s" % (major_minor, exc))
    if subsystem != "block" or _log_read_kernel(node / "dev", 4096).strip() != major_minor:
        raise CheckError("Kernel block identity changed while checking log destination")
    return node


def _log_block_backing(major_minor, sys_root="/sys"):
    """Physical identities exposed by Linux, including partitions and dm/md.

    Unknown virtual leaves (loop, network block, etc.) are not independent disks.
    WWIDs catch visible aliases; NVMe namespaces share a controller identity.
    Hardware-hidden sharing cannot be proved from Linux and remains a boundary.
    """
    root = Path(sys_root).resolve()
    cache, visiting = {}, set()

    def walk(number):
        if number in cache:
            return cache[number]
        if number in visiting or len(visiting) >= 64 or len(cache) >= 4096:
            raise CheckError("Cyclic or excessive log backing dependencies")
        visiting.add(number)
        node = _log_block_node(number, root)
        partition = _log_optional_kernel(node / "partition")
        if partition is not None:
            if not re.fullmatch(r"[1-9][0-9]*", partition):
                raise CheckError("Invalid partition identity in log backing topology")
            parent_number = None
            for ancestor in node.parents:
                if ancestor == root / "devices" or ancestor == root:
                    break
                subsystem = ancestor / "subsystem"
                if (subsystem.is_symlink() and subsystem.resolve().name == "block"
                        and (ancestor / "dev").is_file()):
                    parent_number = _log_read_kernel(ancestor / "dev", 4096).strip()
                    if _log_block_node(parent_number, root) != ancestor:
                        raise CheckError("Partition parent changed during log safety check")
                    break
            if not parent_number:
                raise CheckError("Partition has no proven whole-disk parent for log safety")
            result = walk(parent_number)
        else:
            slave_names = _log_entries(node / "slaves")
            virtual = (root / "devices" / "virtual") in node.parents
            if virtual and not re.fullmatch(r"(?:dm-[0-9]+|md[0-9]+)", node.name):
                raise CheckError("Unresolved virtual block backing for log destination: " + node.name)
            if slave_names:
                result = set()
                for name in slave_names:
                    child = (node / "slaves" / name).resolve(strict=True)
                    child_number = _log_read_kernel(child / "dev", 4096).strip()
                    if child != _log_block_node(child_number, root):
                        raise CheckError("Block slave changed during log safety check")
                    result.update(walk(child_number))
            else:
                if virtual:
                    raise CheckError("Virtual block device has no proven physical slaves: " + node.name)
                result = {"block:" + number, "path:" + str(node)}
                for attribute in (node / "wwid", node / "device" / "wwid"):
                    wwid = _log_optional_kernel(attribute)
                    if wwid:
                        result.add("wwid:" + wwid.lower())
                if re.fullmatch(r"nvme[0-9]+(?:c[0-9]+)?n[0-9]+", node.name):
                    controllers = []
                    for ancestor in node.parents:
                        if ancestor == root / "devices" or ancestor == root:
                            break
                        subsystem = ancestor / "subsystem"
                        if (re.fullmatch(r"nvme[0-9]+", ancestor.name)
                                and subsystem.is_symlink() and subsystem.resolve().name == "nvme"):
                            controllers.append(ancestor)
                    if len(controllers) != 1:
                        raise CheckError("NVMe physical-controller backing cannot be established for log safety")
                    result.add("nvme-controller:" + str(controllers[0]))
        visiting.remove(number)
        cache[number] = set(result)
        return cache[number]

    try:
        return walk(major_minor)
    except (OSError, RuntimeError, ValueError) as exc:
        raise CheckError("Cannot complete log block backing inspection: %s" % exc)


def _log_target_backing(device, sys_root):
    generic = (getattr(device, "peripheral", "disk") == "generic"
               or bool(getattr(device, "sg", "")) and device.sg == device.path)
    if not generic:
        node = _log_block_node(getattr(device, "major_minor", ""), sys_root)
        if getattr(device, "sys_path", "") and node != Path(device.sys_path).resolve():
            raise CheckError("Selected disk identity changed before log creation")
        return _log_block_backing(device.major_minor, sys_root)
    root = Path(sys_root).resolve()
    number = getattr(device, "major_minor", "")
    if not re.fullmatch(r"[0-9]{1,10}:[0-9]{1,10}", number):
        raise CheckError("Generic disk has no valid character-device mapping for log safety")
    try:
        endpoint = (root / "dev" / "char" / number).resolve(strict=True)
        endpoint.relative_to(root / "devices")
        if _log_read_kernel(endpoint / "dev", 4096).strip() != number:
            raise CheckError("Generic disk identity changed before log creation")
        scsi = (endpoint / "device").resolve(strict=True)
        scsi.relative_to(root / "devices")
        if not getattr(device, "sys_path", "") or scsi != Path(device.sys_path).resolve():
            raise CheckError("Generic disk SCSI mapping changed before log creation")
        children = _log_entries(scsi / "block")
        if not children:
            raise CheckError("Generic disk has no exposed block endpoint; disk-backed log independence is unproved")
        result = set()
        for name in children:
            node = (scsi / "block" / name).resolve(strict=True)
            child_number = _log_read_kernel(node / "dev", 4096).strip()
            if node != _log_block_node(child_number, root):
                raise CheckError("Generic-to-block mapping changed before log creation")
            result.update(_log_block_backing(child_number, root))
        return result
    except (OSError, RuntimeError, ValueError) as exc:
        raise CheckError("Generic disk backing cannot be proved for this log destination: %s" % exc)


def _log_ext_journal_backing(filesystem_number, sys_root, proc_root):
    """Conservatively include every visible JBD2 journal, including externals.

    ext4 mountinfo omits the external-journal device. A named internal journal
    can be mapped through its '-<inode>' suffix; an external journal uses only
    the device name. Unknown/ambiguous entries are a hold, never ignored.
    """
    root = Path(sys_root).resolve()
    filesystem_node = _log_block_node(filesystem_number, root)
    task = _log_optional_kernel(root / "fs" / "ext4" / filesystem_node.name / "journal_task")
    if task == "<none>":
        return set()
    if task is not None and not re.fullmatch(r"[1-9][0-9]*", task):
        raise CheckError("Log filesystem journal status is not established")
    journals = _log_entries(Path(proc_root) / "fs" / "jbd2")
    if not journals:
        raise CheckError("No visible JBD2 journal evidence for the log filesystem")
    blocks = {}
    for number in _log_entries(root / "dev" / "block"):
        node = _log_block_node(number, root)
        blocks.setdefault(node.name, []).append(number)
    backing = set()
    for journal in journals:
        candidates = []
        for name, numbers in blocks.items():
            if journal == name or (journal.startswith(name + "-")
                                   and journal[len(name) + 1:].isdigit()):
                candidates.extend(numbers)
        if len(candidates) != 1:
            raise CheckError("JBD2 journal backing is unresolved or ambiguous: " + journal)
        backing.update(_log_block_backing(candidates[0], root))
    return backing


def log_directory_guard(parent_fd, parent_stat, device, simulated=False,
                        sys_root="/sys", proc_root="/proc"):
    """Reject a log destination that can write to the selected physical disk.

    Call before file creation and again before preflight/target reselection.
    The held FD and its mount ID establish the actual filesystem, including bind
    mounts. Unresolved backing is a hold. Simulations only bypass real topology.
    Results describe the checked mount; tmpfs/ramfs logs are volatile.
    """
    try:
        actual = os.fstat(parent_fd)
    except OSError as exc:
        raise CheckError("Cannot inspect held log directory: %s" % exc)
    if (not stat.S_ISDIR(actual.st_mode) or not stat.S_ISDIR(parent_stat.st_mode)
            or (actual.st_dev, actual.st_ino) != (parent_stat.st_dev, parent_stat.st_ino)):
        raise CheckError("Held log destination is not the verified directory")
    if simulated:
        return {"fstype": "simulation", "volatile": False, "backing": ()}
    record = _log_fd_mount(parent_fd, actual, proc_root)
    fs = record["fstype"]
    if os.major(actual.st_dev) == 0:
        if fs not in ("tmpfs", "ramfs"):
            raise CheckError("Log filesystem %s has unresolved backing; use an independent local disk or tmpfs" % fs)
        return {"fstype": fs, "volatile": True, "backing": (), "mount_id": record["mount_id"]}
    if fs not in ("ext2", "ext3", "ext4", "xfs", "vfat", "msdos", "exfat", "ntfs3"):
        raise CheckError("Log filesystem %s is not supported by the backing safety check" % fs)
    external_keys = {"logdev", "rtdev", "journal_dev", "journal_path"}
    if any(option.split("=", 1)[0] in external_keys for option in record["options"]):
        raise CheckError("Log filesystem declares an external journal/log/realtime device; select another destination")
    target = _log_target_backing(device, sys_root)
    backing = _log_block_backing(record["major_minor"], sys_root)
    if fs in ("ext3", "ext4"):
        backing.update(_log_ext_journal_backing(record["major_minor"], sys_root, proc_root))
    if not target or not backing:
        raise CheckError("Physical independence of log destination and test disk was not established")
    if target.intersection(backing):
        raise CheckError("Log destination shares physical backing with the selected test disk; choose another disk")
    # Re-read mount association after topology inspection. An unmount/overmount
    # must not turn a previous successful lookup into permission to create.
    again = _log_fd_mount(parent_fd, os.fstat(parent_fd), proc_root)
    if again != record:
        raise CheckError("Log mount changed during its safety check")
    return {"fstype": fs, "volatile": False, "backing": tuple(sorted(backing)),
            "mount_id": record["mount_id"]}


def verified_log_owner(parent_stat, environ=None, euid=None, pwd_lookup=None):
    """Return a strictly verified sudo caller owner; otherwise retain EUID owner.

    This does not grant permission or validate a directory path. EvidenceLog
    applies the result only to its newly and exclusively created regular file.
    """
    if euid is None:
        euid = os.geteuid()
    if euid != 0:
        return None
    environ = os.environ if environ is None else environ
    uid_text, gid_text, user = (environ.get(key, "") for key in ("SUDO_UID", "SUDO_GID", "SUDO_USER"))
    if (not isinstance(uid_text, str) or not isinstance(gid_text, str)
            or not re.fullmatch(r"[0-9]{1,10}", uid_text)
            or not re.fullmatch(r"[0-9]{1,10}", gid_text)
            or not isinstance(user, str) or not user):
        return None
    uid, gid = int(uid_text), int(gid_text)
    if not (0 < uid < 2 ** 32 - 1 and 0 < gid < 2 ** 32 - 1) or parent_stat.st_uid != uid:
        return None
    if pwd_lookup is None:
        import pwd
        pwd_lookup = pwd.getpwuid
    try:
        account = pwd_lookup(uid)
    except (KeyError, OSError, OverflowError, ValueError):
        return None
    if account.pw_uid != uid or account.pw_gid != gid or account.pw_name != user:
        return None
    return uid, gid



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


def nvme_selftest_capability(identify, device):
    """Return explicit Device Self-test support from identity-matched OACS bit 4.

    Reference: libnvme src/nvme/types.h, nvme_id_ctrl_oacs,
    NVME_CTRL_OACS_DSTS_SHIFT=4. Missing/invalid data is never unsupported.
    """
    if not isinstance(identify, dict):
        raise CheckError("NVMe Identify Controller response is not an object")
    for key, observed in (("sn", device.serial), ("mn", device.model)):
        value = identify.get(key)
        if not isinstance(value, str) or not value.strip() or not observed:
            raise CheckError("NVMe capability requires a reported and previously audited " + key)
        if " ".join(value.split()) != " ".join(observed.split()):
            raise CheckError("NVMe Identify Controller %s conflicts with the audited target" % key)
    if "fr" in identify:
        revision = identify["fr"]
        if not isinstance(revision, str) or not revision.strip():
            raise CheckError("Malformed NVMe Identify Controller firmware revision")
        if device.firmware and revision.strip() != device.firmware.strip():
            raise CheckError("NVMe Identify Controller firmware conflicts with the audited target")
    oacs = exact_int(identify.get("oacs"))
    if oacs is None or oacs > 0xffff:
        raise CheckError("NVMe OACS must be an exact unsigned 16-bit JSON integer")
    return bool(oacs & (1 << 4))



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


def display_cells(value):
    """Conservative terminal cells, without a third-party width dependency."""
    count = 0
    for char in str(value):
        if unicodedata.combining(char):
            continue
        count += 2 if unicodedata.east_asian_width(char) in ("W", "F") else 1
    return count


def clip_cells(value, width):
    result, used = [], 0
    for char in str(value):
        cells = 0 if unicodedata.combining(char) else 2 if unicodedata.east_asian_width(char) in ("W", "F") else 1
        if used + cells > max(0, width):
            break
        result.append(char)
        used += cells
    return "".join(result)


def wrap_cells(value, width, initial_indent="", subsequent_indent=""):
    """Wrap prose by cells; keep every character, including long identifiers."""
    width = max(1, width)
    result, line = [], initial_indent
    prefix = initial_indent
    for word in str(value).split():
        separator = " " if display_cells(line) > display_cells(prefix) else ""
        if display_cells(line + separator + word) <= width:
            line += separator + word
            continue
        if line != prefix:
            result.append(line)
            prefix = subsequent_indent
            line = prefix
        while display_cells(prefix + word) > width:
            room = max(1, width - display_cells(prefix))
            part = clip_cells(word, room)
            if not part:
                part = word[0]
            result.append(prefix + part)
            word = word[len(part):]
            prefix = subsequent_indent
            line = prefix
        line += word
    if line != prefix or not result:
        result.append(line)
    return result


def compact_transfer(done, total, elapsed, width, label="Transfer"):
    def amount(value):
        for unit, divisor in (("TiB", 1024 ** 4), ("GiB", 1024 ** 3), ("MiB", 1024 ** 2), ("KiB", 1024)):
            if value >= divisor:
                return ("%.2f" % (value / divisor)).rstrip("0").rstrip(".") + unit
        return str(value) + "B"
    def duration(seconds):
        seconds = max(0, int(seconds))
        if seconds >= 3600:
            return "%dh%02dm" % (seconds // 3600, seconds // 60 % 60)
        return "%dm%02ds" % (seconds // 60, seconds % 60)
    bounded = max(0, min(done, total))
    fraction = bounded / total if total else 0.0
    valid_time = isinstance(elapsed, (int, float)) and math.isfinite(elapsed) and elapsed > 0
    eta = "?" if not valid_time or done <= 0 else "~" + duration((total - bounded) * elapsed / done)
    percent = "%5.1f%%" % (fraction * 100)
    sizes = amount(done) + "/" + amount(total)
    rate = amount(int(done / elapsed)) + "/s" if valid_time and done > 0 else "rate ?"
    bar_size = 16 if width >= 100 else 10
    filled = int(fraction * bar_size)
    bar = "[" + "#" * filled + "-" * (bar_size - filled) + "]"
    candidates = (
        "%s %s %s %s %s ETA %s | %s elapsed" % (label, bar, percent, sizes, rate, eta, duration(elapsed) if valid_time else "?"),
        "%s %s %s %s %s ETA %s" % (label, bar, percent, sizes, rate, eta),
        "%s %s %s %s ETA %s" % (label, percent, sizes, rate, eta),
        "%s %s ETA %s" % (percent, sizes, eta),
        "%s ETA %s" % (percent, eta),
    )
    return next((item for item in candidates if display_cells(item) <= width), clip_cells(candidates[-1], width))


class UI:
    """Readable evidence with one optional live row and an independent plain log."""
    def __init__(self, color="auto", stream=None, output="normal", progress="auto", log=None):
        self.stream = stream if stream is not None else sys.stdout
        self.output_failed = False
        self.log_failed = False
        self.log = log
        self.output = output
        self.quiet_depth = 0
        self.color_mode = color
        self.progress_mode = progress
        self.width = 80
        self.height = 24
        self.color = False
        self.live = False
        self._line_open = False
        self._progress_active = False
        self._progress_width = None
        self._progress_last = ""
        self._progress_log_last = ""
        self._progress_last_shown = None
        self._progress_last_logged = None
        self._last_transfer_at = None
        self._refresh_terminal()

    @property
    def debug(self):
        return self.output in ("debug", "full")

    @property
    def show_native(self):
        return self.output in ("normal", "native", "debug", "full")

    def _refresh_terminal(self):
        try:
            tty = bool(self.stream.isatty())
        except (AttributeError, OSError, ValueError):
            tty = False
        try:
            size = os.get_terminal_size(self.stream.fileno()) if tty else shutil.get_terminal_size((80, 24))
        except (AttributeError, OSError, ValueError):
            size = shutil.get_terminal_size((80, 24))
        self.width = max(1, min(120, size.columns))
        self.height = max(1, size.lines)
        term = os.environ.get("TERM", "").lower()
        known_ansi = term.startswith(("xterm", "screen", "tmux", "rxvt", "linux", "ansi", "vt100", "vt102", "vt220", "cygwin", "foot", "alacritty", "wezterm", "kitty", "st-"))
        auto_color = tty and known_ansi and not term.startswith(("vt100", "vt102", "vt220")) and "NO_COLOR" not in os.environ
        self.color = self.color_mode == "always" or (self.color_mode == "auto" and auto_color)
        self.live = tty and known_ansi and self.progress_mode != "plain" and self.width >= 32 and self.height >= 3

    def _terminal_text(self, text):
        encoding = getattr(self.stream, "encoding", None) or "utf-8"
        try:
            return str(text).encode(encoding, "backslashreplace").decode(encoding)
        except LookupError:
            return str(text).encode("ascii", "backslashreplace").decode("ascii")

    def _style(self, value, code):
        return "\033[" + code + "m" + value + "\033[0m" if self.color else value

    @contextlib.contextmanager
    def inspection(self):
        self.quiet_depth += 1
        try:
            yield
        finally:
            self.quiet_depth -= 1

    def _fallback(self, text):
        try:
            stream = sys.stderr
            encoding = getattr(stream, "encoding", None) or "utf-8"
            clean = safe_output(text).encode(encoding, "backslashreplace").decode(encoding)
            stream.write(clean)
            stream.flush()
        except (AttributeError, OSError, ValueError, LookupError):
            pass

    def _emit(self, text):
        if self.output_failed:
            self._fallback(text)
            return
        try:
            text = self._terminal_text(text)
            self.stream.write(text)
            self.stream.flush()
            if text:
                self._line_open = not text.endswith("\n")
        except (OSError, ValueError) as exc:
            self.output_failed = True
            self._progress_active = False
            self._fallback("AUDIT OUTPUT FAILED: stopping the active command; no later command is permitted.\n")
            raise CheckError("Terminal audit output failed: " + str(exc)) from exc

    def record(self, text, category="display"):
        """Log before filtering/wrapping; terminal controls never reach the file."""
        if self.log is None or self.log_failed:
            return
        if self.quiet_depth and category in ("display", "native"):
            category = "debug"
        try:
            self.log.write(safe_output(text), category=category)
        except (CheckError, OSError, ValueError) as exc:
            self.log_failed = True
            self.output_failed = True
            self._progress_active = False
            self._fallback("AUDIT LOG FAILED: stopping the active command; no later command is permitted.\n")
            raise CheckError("Evidence log failed: " + str(exc)) from exc

    def log_native(self, text, machine=False, stream="stdout"):
        # Exact command/stream boundaries are supplied by Runner. Do not inject
        # prefixes into split UTF-8/native chunks, which would alter their lines.
        self.record(text, "debug" if machine or self.quiet_depth else "native")

    def finish_progress(self, log=True):
        if log and self._progress_last and self._progress_last != self._progress_log_last:
            self.record(self._stamp() + " progress " + self._progress_last + "\n", "progress")
            self._progress_log_last = self._progress_last
        if self._progress_active:
            self._emit("\n")
        self._progress_active = False
        self._progress_width = None
        self._progress_last = ""
        self._progress_last_shown = None
        self._progress_last_logged = None
        self._progress_log_last = ""
        self._last_transfer_at = None

    def _begin_output(self):
        self.finish_progress()
        self._refresh_terminal()
        if self._line_open:
            self._emit("\n")

    def _stamp(self):
        return "[" + datetime.datetime.now().astimezone().strftime("%H:%M:%S") + "]"

    def text(self, text="", indent=""):
        clean_lines = [safe_text(line) for line in str(text).splitlines()] or [""]
        visible = not self.quiet_depth or self.debug
        if visible:
            self._begin_output()
        self.record("\n".join(indent + line for line in clean_lines) + "\n")
        if not visible:
            return
        for clean in clean_lines:
            clean = self._terminal_text(clean)
            list_prefix = re.match(r"\s*\d+\.\s+", clean)
            continuation = indent + (" " * len(list_prefix.group(0)) if list_prefix else "")
            if display_cells(continuation) >= self.width - 2:
                continuation = ""
            initial = indent if display_cells(indent) < self.width - 1 else ""
            self._emit("\n".join(wrap_cells(clean, self.width, initial, continuation)) + "\n")

    def section(self, title):
        clean = safe_text(title)
        visible = not self.quiet_depth or self.debug
        if visible:
            self._begin_output()
        self.record("\n" + clean + "\n" + "-" * min(80, max(12, display_cells(clean))) + "\n")
        if not visible:
            return
        clean = self._terminal_text(clean)
        lines = wrap_cells(clean, self.width)
        self._emit("\n" + self._style("\n".join(lines), "1;36") + "\n")
        self._emit(self._style("-" * min(self.width, max(12, display_cells(clean))), "36") + "\n")

    def field(self, name, value):
        label, text = safe_text(name) + ":", safe_text(value)
        visible = not self.quiet_depth or self.debug
        if visible:
            self._begin_output()
        self.record("  " + label + " " + text + "\n")
        if not visible:
            return
        label, text = self._terminal_text(label), self._terminal_text(text)
        prefix = "  " + label.ljust(14) + " "
        if self.width < 48 or display_cells(prefix) >= self.width // 2:
            for line in wrap_cells(label, self.width, "  " if self.width > 4 else "", ""):
                self._emit(self._style(line, "1;36") + "\n")
            self._emit("\n".join(wrap_cells(text, self.width, "    " if self.width > 8 else "", "    " if self.width > 8 else "")) + "\n")
        else:
            lines = wrap_cells(text, self.width, prefix, " " * display_cells(prefix))
            first = lines[0]
            self._emit(self._style(first[:len(prefix)], "1;36") + first[len(prefix):] + "\n")
            if len(lines) > 1:
                self._emit("\n".join(lines[1:]) + "\n")

    def say(self, text, level="INFO"):
        clean = safe_text(text)
        label = {"INFO": "", "PASS": "OK", "WARN": "NOTE", "FAIL": "STOP", "STEP": "STEP"}.get(level, level)
        prefix = self._stamp() + " " + ((label + "  ") if label else "")
        visible = not self.quiet_depth or self.debug
        if visible:
            self._begin_output()
        self.record(prefix + clean + "\n")
        if not visible:
            return
        clean = self._terminal_text(clean)
        colors = {"PASS": "1;32", "WARN": "1;33", "FAIL": "1;31", "STEP": "1;36"}
        rendered_prefix = self._style(prefix, colors.get(level, "2"))
        if clean.startswith("$ ") or clean.startswith("CMD "):
            self._emit(rendered_prefix + self._style(clean, "36") + "\n")
            return
        if display_cells(prefix) >= self.width - 8:
            self._emit(self._style("\n".join(wrap_cells(prefix.rstrip(), self.width)), colors.get(level, "2")) + "\n")
            self._emit("\n".join(wrap_cells(clean, self.width)) + "\n")
            return
        lines = wrap_cells(clean, self.width, prefix, " " * display_cells(prefix))
        self._emit(rendered_prefix + lines[0][len(prefix):] + "\n")
        if len(lines) > 1:
            self._emit("\n".join(lines[1:]) + "\n")

    def raw(self, text, log=True, category="native"):
        clean = safe_output(text)
        if not clean:
            return
        visible = not self.quiet_depth or self.debug
        if visible:
            self.finish_progress()
        if log:
            self.record(clean, category)
        if not visible:
            return
        self._emit(clean)

    def progress(self, value, force=False, final=False, category="progress", log_text=None):
        now = time.monotonic()
        clean = safe_text(value)
        recorded = safe_text(log_text if log_text is not None else value)
        self._progress_last = recorded
        if final or self._progress_last_logged is None or now - self._progress_last_logged >= 15:
            self.record(self._stamp() + " progress " + recorded + "\n", category)
            self._progress_last_logged = now
            self._progress_log_last = recorded
        if self.quiet_depth and not self.debug:
            return
        self._refresh_terminal()
        if self._progress_active and (not self.live or self._progress_width != self.width):
            # A resize may have reflowed the old row. Never erase earlier rows
            # speculatively; start a new bounded row at the current cursor.
            self._emit("\n")
            self._progress_active = False
            self._progress_last_shown = None
        interval = 1.0 if self.live else 15.0
        if not (force or final or self._progress_last_shown is None or now - self._progress_last_shown >= interval):
            return
        if self.live:
            if not self._progress_active and self._line_open:
                self._emit("\n")
            row = clip_cells(self._terminal_text(clean), self.width - 1)
            self._emit("\r\033[K" + self._style(row, "36"))
            self._progress_active = True
            self._progress_width = self.width
        else:
            if self._line_open:
                self._emit("\n")
            self._emit("\n".join(wrap_cells(self._stamp() + " " + self._terminal_text(clean), self.width)) + "\n")
        self._progress_last_shown = now
        if final:
            self.finish_progress(log=False)

    def transfer(self, done, total, elapsed=None, label="Transfer", force=False, final=False):
        self._refresh_terminal()
        if type(done) is not int or type(total) is not int or done < 0 or total <= 0:
            self.progress(label + ": transfer progress unavailable", force=force, final=final)
            return
        row = compact_transfer(done, total, elapsed, max(1, self.width - 1), safe_text(label))
        valid_time = isinstance(elapsed, (int, float)) and math.isfinite(elapsed) and elapsed >= 0
        record = "%s: completed=%s bytes; total=%s bytes; elapsed=%s seconds; %s" % (
            label, done, total, "%.3f" % elapsed if valid_time else "unknown", row)
        self.progress(row, force=force, final=final, log_text=record)
        if not final:
            self._last_transfer_at = time.monotonic()

    def heartbeat(self, value, force=False):
        if not force and self._last_transfer_at is not None and time.monotonic() - self._last_transfer_at < 15:
            return
        self.progress(value, force=force)

    def question(self, label, default="", choices=None, hint="", validator=None, help_text=""):
        self._begin_output()
        if hint:
            self.text(hint)
        while True:
            self._refresh_terminal()
            suffix = " [%s]" % safe_text(default) if default != "" else ""
            if choices:
                suffix += " (%s)" % "/".join(choices)
            plain_prompt = safe_text(label) + suffix + ": "
            prompt = self._terminal_text(plain_prompt)
            if display_cells(prompt) > self.width:
                self.text(label)
                if display_cells(suffix.lstrip() + ": ") > self.width:
                    self.text(suffix.lstrip())
                    prompt = "> "
                else:
                    prompt = suffix.lstrip() + ": "
            try:
                answer = input(self._style(prompt, "1;36")).strip()
            except EOFError:
                self.record(plain_prompt + "<end of input>\n")
                raise Cancelled("Input ended; no further work was approved")
            except KeyboardInterrupt as exc:
                self.record(plain_prompt + "<interrupted>\n")
                raise Cancelled(str(exc) or "Operator stopped")
            self.record(plain_prompt + safe_text(answer) + "\n")
            lowered = answer.lower()
            if lowered in ("back", "b"):
                raise Back()
            if lowered in ("quit", "q", "exit", "stop") and (not choices or lowered not in choices):
                raise Cancelled("Operator stopped")
            if choices and "commands" in choices and lowered not in choices and any(word in lowered for word in ("command", "what steps", "show the plan")):
                return "commands"
            if lowered in ("help", "?") or (choices and lowered not in choices and answer and ("?" in answer or any(word in lowered for word in ("what ", "don't know", "dont know", "no idea", "do not know", "understand", "meaning")))):
                if choices and "commands" in choices and "command" in lowered:
                    return "commands"
                self.text(help_text or hint or "Enter accepts the value in brackets. Choose an option shown; back changes the device, quit stops.")
                continue
            answer = answer or str(default)
            if choices:
                alias = {"y": "yes", "n": "no"}.get(answer.lower())
                if alias in choices:
                    answer = alias
            if choices and answer.lower() not in choices:
                self.text("No selection made. Choose %s; ? explains this question." % ", ".join(choices))
                continue
            if validator:
                try:
                    return validator(answer)
                except Cancelled:
                    raise
                except (ValueError, CheckError, argparse.ArgumentTypeError) as exc:
                    self.text(str(exc))
                    continue
            return answer.lower() if choices else answer


def native_warning_lines(result):
    """Recognize explicit tool warnings; do not infer faults from counter headings."""
    pattern = re.compile(r"^\s*(?:[A-Za-z0-9_.-]+:\s+)?(?:warning|error|fatal):\s*\S", re.I)
    return [line for line in (result.stdout + "\n" + result.stderr).splitlines() if pattern.search(line)]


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
    return safe_output("\n".join(lines) + "\n")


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
    error = exact_int(job.get("error"))
    lines = ["fio job: %s; reported error code: %s" %
             (safe_text(name) if isinstance(name, str) and name else "not supplied",
              str(error) if error is not None else "unavailable")]
    for direction in ("read", "write"):
        stats = job.get(direction)
        if not isinstance(stats, dict):
            lines.append("  %s: result fields unavailable" % direction)
            continue
        count = exact_int(stats.get("io_bytes"))
        detail = ["%s bytes" % format(count, ",") if count is not None else "byte count unavailable"]
        bandwidth = exact_int(stats.get("bw_bytes"))
        if bandwidth is not None:
            detail.append("%s bytes/s" % format(bandwidth, ","))
        runtime = exact_int(stats.get("runtime"))
        if runtime is not None:
            detail.append("runtime %s ms" % format(runtime, ","))
        ios = exact_int(stats.get("total_ios"))
        if ios is not None:
            detail.append("%s completed I/Os" % format(ios, ","))
        for key, label in (("short_ios", "short I/Os"), ("drop_ios", "dropped I/Os")):
            value = exact_int(stats.get(key))
            if value:
                detail.append("%s %s REPORTED" % (format(value, ","), label))
        lines.append("  %s: %s" % (direction, "; ".join(detail)))
    lines.append("  Verification verdict uses the checked error code and exact planned read/write byte counts.")
    return lines


def readonly_diagnostic_fallback(argv, result):
    """Offer one evidence-triggered compatibility alternative, never execute it.

    Only optional NVMe Identify and selected log reads are eligible.  Callers
    bound the total attempts, retain every command/result, and reapply ordinary
    warning checks.  This helper is not for mandatory identity/health parsing,
    self-test starts, flushes, recovery writes, format/reset, or arbitrary flags.
    """
    if (not isinstance(argv, (list, tuple)) or len(argv) < 3 or
            any(not isinstance(arg, str) for arg in argv) or argv[0] != "nvme" or
            result.interrupted or result.timed_out or result.truncated or
            type(result.returncode) is not int or result.returncode < 0):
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
        self.audit_output = "normal"
        self.pending_diagnostics = []

    def available(self, name):
        return shutil.which(name, path=SAFE_PATH) is not None

    def display_native(self, argv, requested=True):
        mode = self.audit_output
        if mode in ("debug", "full"):
            return True
        machine = any(str(x).startswith("--json") or str(x) == "--output-format=json" for x in argv)
        if machine:
            return False
        if Path(str(argv[0])).name == "dd" and "status=progress" in argv:
            return False  # Parse its live measurements; retain the native footer.
        if mode == "native":
            return requested
        if mode != "normal" or not requested:
            return False
        # Full SMART reports are rendered from the already captured --json=o
        # body at evidence boundaries. Deep controller registers/logs stay in
        # native/debug output and the independent log, not every normal screen.
        command = Path(str(argv[0])).name
        return command not in ("nvme", "lspci", "sg_logs", "sg_vpd", "sg_inq", "hdparm", "journalctl")

    def remember_diagnostic(self, result, reason=""):
        """Keep bounded failure context while a routine probe is quiet."""
        lines = result.stderr.splitlines()
        if result.stdout:
            if result.stdout.lstrip().startswith("{"):
                try:
                    data = json.loads(result.stdout)
                    metadata = data.get("smartctl", {}) if isinstance(data, dict) else {}
                    messages = metadata.get("messages", []) if isinstance(metadata, dict) else []
                    lines += [message["string"] for message in messages if isinstance(message, dict) and isinstance(message.get("string"), str)] if isinstance(messages, list) else []
                    lines += smart_diagnostic_lines(data, result)
                    lines = list(dict.fromkeys(lines))
                    if not lines:
                        native = extract_smart_native(data)
                        lines = native.splitlines() if native else []
                except (ValueError, TypeError, RecursionError):
                    pass
                if not lines:
                    lines = ["Machine response did not establish a usable result; --output debug shows the raw body."]
            else:
                lines += result.stdout.splitlines()
        entry = (tuple(result.argv), result.returncode, reason, tuple(line[:1000] for line in lines[-12:]), len(lines) > 12)
        if entry not in self.pending_diagnostics:
            self.pending_diagnostics.append(entry)
            self.pending_diagnostics = self.pending_diagnostics[-16:]

    def show_diagnostics(self):
        pending, self.pending_diagnostics = self.pending_diagnostics, []
        for argv, status, reason, lines, shortened in pending:
            self.ui.say("$ " + shlex.join(argv))
            self.ui.text("Diagnostic status %s%s" % (status, ": " + reason if reason else ""))
            if argv and Path(argv[0]).name == "smartctl" and status:
                self.ui.text("SMART status: " + "; ".join(smart_exit_bits(status)))
            for line in lines:
                self.ui.text(line, "  ")
            if shortened:
                self.ui.text("Showing the last 12 diagnostic lines; --output native/debug expands native evidence.")
        return bool(pending)

    def report_suppressed_error(self, result, displayed):
        if not result.returncode:
            notices = native_warning_lines(result)
            if notices and not displayed:
                if self.ui.quiet_depth and not self.ui.debug:
                    self.remember_diagnostic(result, "Native warning requires review")
                else:
                    for line in notices:
                        self.ui.say(line, "WARN")
            return
        if Path(result.argv[0]).name == "fuser" and result.returncode == 1 and not result.stderr.strip():
            return  # fuser's no-user result is an expected safety-gate outcome.
        if self.ui.quiet_depth and not self.ui.debug:
            self.remember_diagnostic(result)
        elif not displayed:
            self.remember_diagnostic(result)
            self.show_diagnostics()

    def run(self, argv, timeout=0.0, display=True, announce=True):
        if getattr(self, "blocked_reason", "") or getattr(self.ui, "output_failed", False):
            raise CheckError("Native commands disabled after audit/supervision failure; start a newly audited invocation")
        display = self.display_native(argv, display)
        announce = announce or self.audit_output in ("debug", "full")
        argv = [str(x) for x in argv]
        machine = any(x.startswith("--json") or x == "--output-format=json" for x in argv)
        native_progress = bool(argv and Path(argv[0]).name == "dd" and "status=progress" in argv)
        if not argv or not self.available(argv[0]):
            raise CheckError("Required executable unavailable: " + (argv[0] if argv else "<empty>"))
        executable = shutil.which(argv[0], path=SAFE_PATH)
        real_argv = [executable] + argv[1:]
        self.history.append(list(argv))
        if announce:
            self.ui.say("$ " + shlex.join(argv))
        else:
            self.ui.record(self.ui._stamp() + " $ " + shlex.join(argv) + "\n", "debug")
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
        progress_measurement = None
        last_stream = None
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

        def output_chunk(text, stream):
            nonlocal last_stream
            if not text:
                return
            if last_stream != stream:
                self.ui.log_native("\n--- " + stream + " ---\n", machine=machine or native_progress)
                last_stream = stream
            self.ui.log_native(text, machine=machine or native_progress, stream=stream)
            if display:
                self.ui.raw(text, log=False)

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
                        output_chunk(tail, key.data)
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
                    output_chunk(decoded, key.data)
                    if progress_total is not None and key.data == "stderr":
                        progress_tail = (progress_tail + decoded)[-8192:]
                        measurements = re.findall(r"(?:^|[\r\n])(\d+) bytes[^\r\n]*copied,\s*([0-9.]+)\s*s", progress_tail)
                        if measurements:
                            transferred, native_seconds = int(measurements[-1][0]), float(measurements[-1][1])
                            if not math.isfinite(native_seconds) or native_seconds <= 0:
                                continue
                            progress_measurement = (transferred, native_seconds)
                            if now - last_progress >= 1 or transferred >= progress_total:
                                self.ui.transfer(transferred, progress_total, native_seconds)
                                last_progress = now
                                progress_tail = ""
                if self.heartbeat > 0 and (not display or now - last_output >= self.heartbeat) and now - last_progress >= self.heartbeat and now - last_heartbeat >= self.heartbeat:
                    self.ui.heartbeat("%s still active; elapsed %.0fs; %s" %
                                (Path(argv[0]).name, now - started,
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
        if progress_measurement is not None:
            self.ui.transfer(progress_measurement[0], progress_total, progress_measurement[1], final=True)
        else:
            self.ui.finish_progress()
        if native_progress and not display:
            # The final native records/byte line is useful permanent evidence;
            # one-second carriage-return updates are already retained in debug.
            footer = [line for line in result.stderr.replace("\r", "\n").splitlines()
                      if re.search(r"records (?:in|out)$|^\d+ bytes.*copied,", line)]
            footer = "\n".join(footer[-3:]) + ("\n" if footer else "")
            if footer:
                self.ui.record(footer, "native")
                if self.ui.show_native:
                    self.ui.raw(footer, log=False)
        self.report_suppressed_error(result, display)
        if announce:
            self.ui.say("Command ended: status=%s, elapsed=%.2fs%s" %
                        (code, elapsed, ", cancelled/deadline" if interrupted or timed_out else ""),
                        "INFO" if code == 0 and not interrupted and not timed_out else "WARN")
        else:
            self.ui.record(self.ui._stamp() + " Command ended: status=%s, elapsed=%.2fs%s\n" %
                           (code, elapsed, ", cancelled/deadline" if interrupted or timed_out else ""), "debug")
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


def scsi_sense_state(result):
    """Decode one successful sg_requests --hex --maxlen=252 response.

    Primary: https://github.com/doug-gilbert/sg3_utils/blob/master/doc/sg_requests.8
    and lib/sg_lib.c (sg_scsi_normalize_sense / dStrHexFp) in the same repository.
    A clean sense response establishes idle only, never a completed test.
    """
    unknown = (None, "REQUEST SENSE did not establish a complete, clean current state")
    if (type(result.returncode) is not int or result.returncode != 0 or
            result.interrupted or result.timed_out or result.truncated or
            not isinstance(result.stdout, str) or not isinstance(result.stderr, str) or
            result.stderr.strip() or len(result.stdout) > 4096):
        return unknown
    data, previous = bytearray(), 16
    for line in result.stdout.splitlines():
        if not line.strip():
            continue
        match = re.fullmatch(r"[ ]*([0-9a-fA-F]{2,4})[ ]{2,}(.+?) *", line)
        if not match or int(match[1], 16) != len(data) or previous != 16:
            return unknown
        columns = re.split(r" {3,}", match[2], maxsplit=1)
        tokens = columns[0].split()
        if not 1 <= len(tokens) <= 16 or any(not re.fullmatch(r"[0-9a-fA-F]{2}", t) for t in tokens):
            return unknown
        row = bytes(int(t, 16) for t in tokens)
        if len(columns) == 2:
            ascii_text = columns[1].rstrip(" ")
            if ascii_text.startswith("|") and ascii_text.endswith("|"):
                ascii_text = ascii_text[1:-1]
            expected = "".join(chr(b) if 32 <= b <= 126 else "." for b in row).rstrip(" ")
            if ascii_text != expected:
                return unknown
        data.extend(row)
        previous = len(row)
        if len(data) > 252:
            return unknown
    if len(data) < 8 or (data[0] & 0x7f) not in (0x70, 0x72):
        return unknown
    extent = 8 + data[7]
    if extent > len(data) or any(data[extent:]):
        return unknown
    if (data[0] & 0x7f) == 0x70:
        if extent < 14 or data[2] & 0xf0:
            return unknown
        key, asc, ascq = data[2] & 15, data[12], data[13]
        progress = extent >= 18 and bool(data[15] & 0x80)
    else:
        if data[0] != 0x72 or data[1] & 0xf0 or data[4] or data[5] or data[6]:
            return unknown  # SDAT_OVFL: potentially omitted evidence
        key, asc, ascq = data[1] & 15, data[2], data[3]
        progress, pos = False, 8
        while pos < extent:
            if pos + 2 > extent or pos + 2 + data[pos + 1] > extent:
                return unknown
            progress = progress or data[pos] in (0x02, 0x0a)
            pos += 2 + data[pos + 1]
    if (asc, ascq) == (0x04, 0x09):
        return True, "REQUEST SENSE reports a self-test in progress (ASC/ASCQ 04/09)"
    if (key, asc, ascq) == (0, 0, 0) and not progress:
        return False, "REQUEST SENSE reports NO SENSE, ASC/ASCQ 00/00; no completion result inferred"
    return None, "REQUEST SENSE requires review: key=%02x ASC/ASCQ=%02x/%02x" % (key, asc, ascq)


def scsi_empty_selftest_log(obj):
    """Qualify a successful empty SCSI history for a separate idle probe.

    https://github.com/smartmontools/smartmontools/blob/main/src/scsiprint.cpp
    prints this exact empty-history marker.
    Its in_progress=false default does NOT prove REQUEST SENSE succeeded.
    """
    if not isinstance(obj, dict) or any(re.fullmatch(r"scsi_self_test_\d+", str(k)) for k in obj):
        return False
    meta, device, health = obj.get("smartctl"), obj.get("device"), obj.get("smart_status")
    if not all(isinstance(x, dict) for x in (meta, device, health)):
        return False
    if (type(meta.get("exit_status")) is not int or meta["exit_status"] != 0 or
            device.get("protocol") != "SCSI" or health.get("passed") is not True):
        return False
    lines, messages = meta.get("output"), meta.get("messages", [])
    if (not isinstance(lines, list) or not all(isinstance(x, str) for x in lines) or
            not isinstance(messages, list) or messages):
        return False
    status = obj.get("scsi_self_test_status", {})
    if not isinstance(status, dict) or (status and
            (set(status) != {"in_progress"} or status["in_progress"] is not False)):
        return False
    if any(re.search(r"Self-test execution status:|\b(?:failed|warning|fatal)\b|^\s*Error:", x, re.I) for x in lines):
        return False
    return sum(x.strip() == "No Self-tests have been logged" for x in lines) == 1


def scsi_idle_probe_needed(obj):
    """An old completed test is not proof that another test is idle now."""
    try:
        status = obj.get("smartctl", {}).get("exit_status")
        state = obj.get("scsi_self_test_status", {})
        if (obj.get("device", {}).get("protocol") != "SCSI" or type(status) is not int
                or status < 0 or status > 255 or status & 31 or obj.get("smart_status", {}).get("passed") is not True
                or not isinstance(state, dict) or "in_progress" in state and type(state["in_progress"]) is not bool):
            return False
        running, record, _summary = selftest_state(obj, "scsi")
        return running is not True and (record is not None or scsi_empty_selftest_log(obj))
    except (AttributeError, TypeError):
        return False


def scsi_sense_command(device):
    return ["sg_requests", "--hex", "--maxlen=252", device.path]


def smart_diagnostic_lines(obj, result):
    """Find native diagnostics inside JSON without interpreting counter headings."""
    metadata = obj.get("smartctl", {}) if isinstance(obj, dict) else {}
    if not isinstance(metadata, dict):
        return []
    body = metadata.get("output", [])
    lines = [line for line in body if isinstance(line, str)] if isinstance(body, list) else []
    messages = metadata.get("messages", [])
    if isinstance(messages, list):
        lines += [item["string"] for item in messages if isinstance(item, dict) and isinstance(item.get("string"), str)]
    lines += result.stderr.splitlines()
    signal = re.compile(r"\bfailed\b|\bfailure\b|\bchecksum\b|\bunsupported\b|\bnot supported\b|\bI/O\b|input/output|permission denied|operation not permitted|no such device|timed? out|timeout|device.{0,20}busy|^\s*(?:warning|error|fatal)[:!]", re.I)
    return list(dict.fromkeys(line.strip() for line in lines if signal.search(line)))


def optional_smart_cause(obj, result):
    """Only source-known optional SCT unsupported responses can be reviewed.

    Status 4 also covers checksum and mandatory command errors. Neither a
    healthy summary nor operator approval alone can classify those as benign.
    See smartmontools ataprint.cpp/atacmds.cpp and the smartctl exit-status docs.
    """
    if result.returncode != 4 or result.interrupted or result.timed_out or result.truncated:
        return ""
    if not isinstance(obj.get("device"), dict) or str(obj["device"].get("protocol", "")).lower() != "ata":
        return ""
    lines = smart_diagnostic_lines(obj, result)
    cause = re.compile(r"(?:Read SCT Status|Write SCT Data Table|Read SCT Data Table|Write SCT \(Get\) Error Recovery Control Command) failed: scsi error (?:unsupported scsi opcode|unsupported field in scsi command)$")
    primary = [line for line in lines if cause.fullmatch(line) or line == "SCT Data Table command not supported"]
    companions = {"Read SCT Temperature History failed", "SCT (Get) Error Recovery Control command failed"}
    if not primary or any(line not in primary and line not in companions for line in lines):
        return ""
    if any(line.strip() and line.strip() not in primary and line.strip() not in companions for line in result.stderr.splitlines()):
        return ""
    return "; ".join(primary)


def smart_response(result):
    obj = parse_json(result)
    metadata = obj.get("smartctl", {})
    if (not isinstance(metadata, dict) or not isinstance(metadata.get("output", []), list)
            or any(not isinstance(line, str) for line in metadata.get("output", []))):
        raise CheckError("smartctl metadata/output malformed; result cannot establish health")
    messages = metadata.get("messages", [])
    if not isinstance(messages, list) or any(not isinstance(item, dict) or not isinstance(item.get("string"), str) for item in messages):
        raise CheckError("smartctl diagnostic messages are malformed")
    if "exit_status" in metadata and (type(metadata["exit_status"]) is not int or metadata["exit_status"] != result.returncode):
        raise CheckError("smartctl process and JSON exit status disagree")
    # Internal witnesses must only be made by this program, never trusted from JSON.
    obj.pop("_disktest_scsi_sense", None)
    obj.pop("_disktest_smart_argv", None)
    return obj


def core_smart_evidence_error(original, current):
    """Verify the narrower query retained all evidence needed by this ATA run."""
    def need(condition, reason):
        if not condition:
            raise CheckError(reason)
    try:
        need(current.get("device", {}).get("protocol", "").lower() == "ata", "core response is not ATA")
        for key in ("model_name", "serial_number", "firmware_version"):
            value = current.get(key)
            need(isinstance(value, str) and bool(value.strip()) and value == original.get(key), "core identity changed or is missing: " + key)
        for key in ("vendor", "product", "rotation_rate"):
            need(key not in original and key not in current or
                 key in original and key in current and type(original[key]) is type(current[key]) and original[key] == current[key],
                 "core identity/media evidence changed or disappeared: " + key)
        need(smart_wwn(current) == smart_wwn(original), "core WWN changed or disappeared")
        for key in ("logical_block_size", "physical_block_size"):
            need(exact_int(current.get(key)) is not None and exact_int(original.get(key)) is not None and current[key] > 0 and current[key] == original.get(key), "core geometry changed or is missing: " + key)
        size = current.get("user_capacity", {}).get("bytes")
        old_size = original.get("user_capacity", {}).get("bytes")
        need(exact_int(size) is not None and exact_int(old_size) is not None and size > 0 and size == old_size, "core capacity changed or is missing")
        need(current.get("smart_support", {}).get("available") is True and current["smart_support"].get("enabled") is True, "SMART availability/enabled state is not proven")
        need(current.get("smart_status", {}).get("passed") is True and original.get("smart_status", {}).get("passed") is True, "current healthy SMART status is not established")
        table = current.get("ata_smart_attributes", {}).get("table")
        need(isinstance(table, list) and bool(table), "core ATA attributes are missing")
        before, after = decode_health(original), decode_health(current)
        need(not before.get("invalid") and not after.get("invalid"), "core or original health fields are malformed")
        need(set(before.get("attributes", {})) <= set(after.get("attributes", {})), "core query lost ATA counters")
        failures, warnings = compare_health(before, after)
        need(not failures and not warnings, "health changed between extended and core queries: " + "; ".join(failures + warnings))
        supported = current.get("ata_smart_data", {}).get("capabilities", {}).get("self_tests_supported")
        need(type(supported) is bool, "core self-test capability is unknown")
        need(original.get("ata_smart_data", {}).get("capabilities", {}).get("self_tests_supported") is supported,
             "self-test capability changed between queries")
        running, record, _summary = selftest_state(current, "ata")
        need(running is not None and selftest_state(original, "ata")[0] is not None, "core or original self-test activity is unknown")
        for sample in (original, current):
            active, latest, _description = selftest_state(sample, "ata")
            need(active is True or latest is None or latest[0] is True, "latest self-test failure requires separate review")
        for key, variants in (("ata_smart_error_log", ("extended", "summary")),
                              ("ata_smart_self_test_log", ("extended", "standard"))):
            log = current.get(key, {})
            need(isinstance(log, dict), "core log malformed: " + key)
            entries = [log[name] for name in variants if name in log]
            need(bool(entries), "core log missing: " + key)
            for entry in entries:
                need(isinstance(entry, dict), "core log entry malformed: " + key)
                count = exact_int(entry.get("count"))
                need(count is not None and exact_int(entry.get("revision")) is not None, "core log lacks explicit count/revision: " + key)
                need(count == 0 or isinstance(entry.get("table"), list) and bool(entry["table"]), "core nonempty log has no records: " + key)
                if key == "ata_smart_error_log":
                    need(count == 0, "core error history needs separate review")
            old_log = original.get(key, {})
            need(isinstance(old_log, dict), "original log malformed: " + key)
            old_counts = [exact_int(old_log[name].get("count")) for name in variants
                          if name in old_log and isinstance(old_log[name], dict)]
            need(all(count is not None for count in old_counts), "original log count is malformed: " + key)
            need(not old_counts or max(old_counts) <= max(entry["count"] for entry in entries), "core query lost earlier history: " + key)
        return ""
    except (CheckError, AttributeError, KeyError, TypeError, ValueError) as exc:
        return str(exc) or "core SMART evidence is malformed"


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
            if str(ident) in out["attributes"]:
                out["invalid"].append("Duplicate ATA health attribute ID: " + str(ident))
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


def normalized_wwn(value):
    """Normalize only complete 64/128-bit hex IDs, never guessed substrings."""
    if not isinstance(value, str):
        return ""
    text = value.strip()
    if re.fullmatch(r"(?:0[xX])?(?:[0-9a-fA-F]{16}|[0-9a-fA-F]{32})", text):
        digits = text[2:] if text[:2].lower() == "0x" else text
        if int(digits, 16):
            return "0x" + digits.lower()
    return ""


def absent_wwn(value):
    return value is None or value == "" or (isinstance(value, str) and
            (not value.strip() or re.fullmatch(r"(?:0[xX])?(?:0{16}|0{32})", value.strip()) is not None))


def smart_wwn(obj):
    """Read the reported unit ID without inventing a missing identity."""
    found = []
    unit = obj.get("logical_unit_id")
    if not absent_wwn(unit):
        if not normalized_wwn(unit):
            raise CheckError("Malformed device WWN logical_unit_id")
        found.append(normalized_wwn(unit))
    value = obj.get("wwn")
    if not absent_wwn(value) and value != {}:
        if not isinstance(value, dict):
            raise CheckError("Malformed device WWN structure")
        numbers = [value.get(key) for key in ("naa", "oui", "id")]
        if all(type(number) is int and number >= 0 for number in numbers):
            naa, oui, unique = numbers
            if naa < 16 and oui < 2 ** 24 and unique < 2 ** 36:
                if any(numbers):
                    found.append("0x%01x%06x%09x" % (naa, oui, unique))
            else:
                raise CheckError("Malformed device WWN numeric range")
        else:
            raise CheckError("Malformed device WWN numeric fields")
    if len(set(found)) > 1:
        raise CheckError("Device reports contradictory WWN identities")
    return found[0] if found else ""


def ata_inquiry_model(kernel_model, full_model, protocol):
    """A representation relation, not proof of physical identity.

    Linux's SCSI inquiry model is 16 bytes; ATA IDENTIFY has 40 bytes.
    A separate serial/WWN agreement is required by the caller. Do not accept
    arbitrary prefixes, case changes, non-ASCII bytes or a different protocol.
    """
    return (protocol == "ata" and isinstance(kernel_model, str) and isinstance(full_model, str)
            and len(kernel_model) == 16 and 16 < len(full_model) <= 40
            and all(32 <= ord(char) < 127 for char in full_model)
            and kernel_model == full_model[:16])


class Probe:
    def __init__(self, runner, ui=None):
        self.runner = runner
        self.ui = ui or runner.ui
        self.last_smart = {}
        self.last_smart_issues = []
        self.last_smart_limitations = []

    def smart(self, device, announce=True):
        if not self.ui.debug:
            with self.ui.inspection():
                return self._smart(device, announce=announce)
        return self._smart(device, announce=announce)

    def _smart(self, device, announce=True):
        self.last_smart = {}
        self.last_smart_issues = []
        self.last_smart_limitations = []
        args = smart_command(device)
        if not self.runner.available("smartctl"):
            self.last_smart_issues = ["smartctl unavailable; health telemetry not established"]
            return {}, self.last_smart_issues
        result = self.runner.run(args, timeout=45, display=False, announce=True)
        if result.returncode and self.ui.quiet_depth and not self.ui.debug and hasattr(self.runner, "remember_diagnostic"):
            self.runner.remember_diagnostic(result)
        if result.interrupted or result.timed_out or result.returncode < 0:
            self.ui.raw(result.stdout + result.stderr)
            raise Cancelled("SMART query interrupted, killed or deadline exceeded; stale or partial output is not valid evidence")
        try:
            obj = smart_response(result)
        except CheckError as exc:
            self.ui.raw(result.stdout + result.stderr)
            if hasattr(self.runner, "remember_diagnostic"):
                self.runner.remember_diagnostic(result, str(exc))
            self.last_smart_issues = ["smartctl response unavailable or not machine-readable: " + str(exc)]
            return {}, self.last_smart_issues
        issues = smart_exit_bits(result.returncode)
        native = extract_smart_native(obj) or ""
        if native_warning_lines(CommandResult(args, result.returncode, native, result.stderr)):
            issues.append("native warning requires review")
        cause = optional_smart_cause(obj, result)
        if cause:
            # One read-only alternative, on the same node and with the same
            # explicitly selected device type. Never retry failed test/writes.
            core_args = smart_command(device, core=True)
            alternative = self.runner.run(core_args, timeout=45, display=False, announce=True)
            if alternative.interrupted or alternative.timed_out or alternative.returncode < 0:
                raise Cancelled("Core SMART query did not complete; no testing can be approved")
            try:
                core = smart_response(alternative)
                if alternative.returncode != 0 or alternative.stderr.strip() or smart_diagnostic_lines(core, alternative):
                    raise CheckError("Core SMART query reported an error or unresolved diagnostic")
                problem = core_smart_evidence_error(obj, core)
                if problem:
                    raise CheckError(problem)
            except CheckError as exc:
                if hasattr(self.runner, "remember_diagnostic"):
                    self.runner.remember_diagnostic(alternative, "Core SMART evidence could not resolve the hold: " + str(exc))
                issues.append("core SMART fallback did not establish complete required evidence: " + str(exc))
            else:
                note = "Optional extended SMART report unavailable: %s. A separate core query verified matching identity, geometry, current health, attributes and error/self-test logs. This telemetry gap requires approval and remains in the final result." % cause
                self.last_smart_limitations = [note]
                obj = core
                args = core_args
                issues = ["optional SMART telemetry gap; required core evidence verified"]
        history_issues = {"historical threshold failure", "historical error records", "self-test failure records"}
        if not (set(issues) - history_issues) and scsi_idle_probe_needed(obj):
            if self.runner.available("sg_requests"):
                sense = self.runner.run(scsi_sense_command(device), timeout=30,
                                        display=False, announce=True)
                if sense.interrupted or sense.timed_out or sense.returncode < 0:
                    raise Cancelled("SCSI idle-state query did not complete; no test can start")
                state, explanation = scsi_sense_state(sense)
                if state is None:
                    issues.append("SCSI idle state unresolved: " + explanation)
                    if hasattr(self.runner, "remember_diagnostic"):
                        self.runner.remember_diagnostic(sense, explanation)
                else:
                    obj["_disktest_scsi_sense"] = {"running": state, "summary": explanation}
            else:
                issues.append("SCSI idle state unresolved: sg_requests from sg3-utils is needed for a fresh current-state check; an empty log or an old completed record cannot prove idle")
        obj["_disktest_smart_argv"] = list(args)
        self.last_smart = obj
        self.last_smart_issues = issues
        if issues and announce:
            self.ui.say("SMART status decoded: " + "; ".join(issues), "WARN")
        return obj, issues

    def discover(self, reference, verbose=True):
        with self.ui.inspection():
            return self._discover(reference, verbose=verbose)

    def _discover(self, reference, verbose=True):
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
            other_wwn = str(other.get("wwn") or "").strip()
            same = bool(dev.wwn and (normalized_wwn(other_wwn) or other_wwn) == (normalized_wwn(dev.wwn) or dev.wwn))
            other_model = str(other.get("model") or "").strip()
            same_model = (other_model == dev.model or
                          ata_inquiry_model(other_model, dev.model, dev.protocol))
            same = same or bool(dev.serial and dev.model and str(other.get("serial") or "").strip() == dev.serial
                                and same_model)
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

    def nvme_selftest_support(self, device, announce=True):
        """Read native OACS when SMART JSON omitted the structured capability."""
        device.selftest_supported = None
        if not device.controller or not self.runner.available("nvme"):
            device.selftest_source = "Unknown: native NVMe controller mapping or nvme utility unavailable"
            device.reasons.append("NVMe self-test capability is unknown; unsupported cannot be assumed")
            return
        result = self.runner.run(nvme_identify_command(device, machine=True), timeout=45,
                                 display=False, announce=True)
        if result.interrupted or result.timed_out or result.returncode < 0:
            raise Cancelled("NVMe capability query did not finish; partial output is not valid evidence")
        try:
            if result.returncode != 0:
                raise CheckError("Native NVMe Identify Controller failed with status %s" % result.returncode)
            if native_warning_lines(result):
                raise CheckError("Native NVMe Identify Controller reported a warning: " + "; ".join(native_warning_lines(result)))
            identify = parse_json(result)
            device.selftest_supported = nvme_selftest_capability(identify, device)
            device.selftest_source = "Native Identify Controller OACS=0x%04x, bit 4=%s" % (
                identify["oacs"], 1 if device.selftest_supported else 0)
            if announce:
                self.ui.say("NVMe device self-test: %s (%s)" %
                            ("supported" if device.selftest_supported else "not supported", device.selftest_source))
        except CheckError as exc:
            device.selftest_source = "Unknown: " + str(exc)
            device.reasons.append("NVMe self-test capability could not be established: " + str(exc))
            if announce:
                self.ui.say(device.selftest_source, "WARN")

    def _enrich(self, dev, verbose):
        dev.kernel_identity = {key: getattr(dev, key) for key in ("serial", "model", "vendor", "wwn")}
        obj, issues = self.smart(dev, announce=verbose)
        dev.telemetry_limitations = list(self.last_smart_limitations)
        dev.selftest_estimates = reported_selftest_seconds(obj)
        dev.reasons += [issue for issue in issues if issue.startswith("SCSI idle state unresolved:")]
        if "native warning requires review" in issues:
            dev.reasons.append("Identity/health command reported a native warning; inspect the diagnostic before testing")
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
        try:
            reported_wwn = smart_wwn(obj)
        except CheckError as exc:
            dev.reasons.append(str(exc))
            reported_wwn = ""
        kernel_wwn = "" if absent_wwn(dev.wwn) else normalized_wwn(dev.wwn) or dev.wwn
        if reported_wwn and kernel_wwn and reported_wwn != kernel_wwn:
            dev.reasons.append("Kernel and device WWN disagree: %s / %s" % (dev.wwn, reported_wwn))
        reported_serial = obj.get("serial_number")
        serial_agrees = bool(isinstance(reported_serial, str) and dev.serial
                             and dev.serial == reported_serial.strip())
        wwn_agrees = bool(normalized_wwn(kernel_wwn) and reported_wwn == kernel_wwn)
        # Compare normalized IDs, but retain valid source spelling in the bound
        # identity/lock key so existing participating versions share the anchor.
        unit_id = obj.get("logical_unit_id")
        dev.wwn = dev.wwn if kernel_wwn else (unit_id.strip() if normalized_wwn(unit_id) else reported_wwn)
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
                if attribute == "model" and (serial_agrees or wwn_agrees) and ata_inquiry_model(previous, observed, dev.protocol):
                    dev.identity_notes.append("Model display reconciled: Linux reports the 16-character prefix %s; ATA reports %s. The %s also matches. Confirm the full model and serial below." %
                                              (previous, observed, "serial" if serial_agrees else "WWN"))
                else:
                    dev.reasons.append("Kernel and device %s disagree: %s / %s" %
                                       (attribute, previous, observed))
            setattr(dev, attribute, observed)
        dev.firmware = str(obj.get("firmware_version") or obj.get("revision") or dev.firmware)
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
        if "current attribute threshold failure" in issues:
            dev.reasons.append("Current SMART attribute threshold failure requires diagnosis before qualification")
        if dev.protocol == "ata":
            capabilities = obj.get("ata_smart_data", {}).get("capabilities", {})
            if isinstance(capabilities, dict):
                supported = capabilities.get("self_tests_supported")
                dev.selftest_supported = supported if isinstance(supported, bool) else None
        elif dev.protocol == "nvme":
            capabilities = obj.get("nvme_optional_admin_commands", {})
            supported = capabilities.get("self_test") if isinstance(capabilities, dict) else None
            if type(supported) is bool:
                dev.selftest_supported = supported
                dev.selftest_source = "SMART structured NVMe optional-admin self_test capability"
            else:
                self.nvme_selftest_support(dev, announce=verbose)
        elif dev.protocol == "scsi" and isinstance(obj.get("_disktest_scsi_sense"), dict):
            witness = obj["_disktest_scsi_sense"]
            dev.selftest_source = ("Empty SCSI self-test history; " if "scsi_self_test_0" not in obj else "Current SCSI state; ") + witness["summary"]
        dev.selftest_active = selftest_state(obj, dev.protocol)[0]
        if dev.protocol not in ("ata", "scsi", "nvme"):
            dev.reasons.append("Command set is not established as native ATA/SCSI/NVMe")
        if issues and any(x in issues for x in ("invalid invocation", "device open/identity failed", "a command failed")):
            dev.reasons.append("One or more health/identity commands failed; inspect before active qualification")

    def revalidate(self, expected):
        with self.ui.inspection():
            return self._revalidate(expected)

    def _revalidate(self, expected):
        current = self.discover(expected.path, verbose=False)
        if current.identity() != expected.identity():
            raise CheckError("Target identity, geometry, instance or controller changed; binding invalidated")
        if any(note not in expected.telemetry_limitations for note in current.telemetry_limitations):
            raise CheckError("A new SMART telemetry limitation appeared after approval; review a new plan before testing")
        for attribute in ("vendor", "firmware", "protocol", "transport", "media", "rpm", "readonly", "zoned", "peripheral", "sg", "selftest_supported"):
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
    text = " ".join((device.vendor, device.model, declared,
                     device.kernel_identity.get("vendor", ""), device.kernel_identity.get("model", ""))).upper()
    tokens = set(re.findall(r"[A-Z0-9]+", text))
    flags = set()
    if tokens & {"EMC", "DGC", "CLARIION", "SYMMETRIX"}:
        flags.add("emc")
    if "SUN" in tokens or re.search(r"SUN\d+(?:\.\d+)?[GMT]?", device.model.upper()):
        flags.add("sun")
    if tokens & {"HP", "HPE", "HEWLETT"} or any(model in text for model in KNOWN_HP_MODELS):
        flags.add("hpe")
    return flags


def selftest_skip_reason(device, config):
    if device.selftest_supported is False:
        return "explicitly unsupported by this device"
    if device.protocol == "nvme" and config.tool_snapshot is not None and not config.tool_snapshot.get("nvme", False):
        return "nvme-cli is unavailable; no internal test will be started"
    return ""


def reported_selftest_seconds(obj):
    """Planning estimates only; malformed/unknown values grant no completion."""
    found = {}
    try:
        minutes = obj.get("ata_smart_data", {}).get("self_test", {}).get("polling_minutes", {})
        for kind, key in (("short", "short"), ("long", "extended")):
            value = minutes.get(key)
            if type(value) is int and 0 < value <= 65535:
                found[kind] = value * 60
        value = obj.get("scsi_extended_self_test_seconds")
        if type(value) is int and 0 < value <= 2 ** 32 - 1:
            found["long"] = value
    except (AttributeError, TypeError):
        pass
    return found


def selftest_wait_seconds(device, config, kind):
    if config.selftest_timeout:
        return finite_number(config.selftest_timeout, False)
    estimate = device.selftest_estimates.get(kind)
    if type(estimate) is not int or estimate <= 0:
        return 14400.0
    if estimate > 604800:
        raise CheckError("Device self-test estimate exceeds the automatic 7-day wait limit. Review it and set --selftest-timeout SECONDS explicitly before testing.")
    return float(max(14400, min(604800, (estimate * 3 + 1) // 2 + 1800)))


def selftest_wait_description(device, config, kind):
    wait = selftest_wait_seconds(device, config, kind)
    estimate = device.selftest_estimates.get(kind)
    def duration(value):
        return "%.1f hours" % (value / 3600) if value >= 3600 else "%.1f minutes" % (value / 60) if value >= 60 else "%.0f seconds" % value
    text = "%s self-test wait: %s, at most %.0f seconds (%s)" % (kind, "auto" if not config.selftest_timeout else "operator-selected", wait, duration(wait))
    text += "; device estimate %.0f seconds (%s)" % (estimate, duration(estimate)) if estimate else "; no usable device estimate"
    if estimate and estimate > wait:
        text += ". WARNING: this selected wait is shorter than the device estimate; expiry leaves the result incomplete"
    return text + "."


def required_tools(device, config, profile):
    if profile == "inventory":
        return set()
    needed = {"dd", "smartctl", "blockdev", "fuser", "lsblk", "wipefs"}
    if device.protocol == "scsi":
        needed.add("sg_requests")
    if profile in ("metadata", "hdd", "ssd"):
        needed |= {"parted", "partprobe", "udevadm", "mkfs.ext4", "e2fsck"}
    if profile in ("hdd", "ssd"):
        needed.add("fio")
    if config.discard:
        needed.add("blkdiscard")
    if profile in ("metadata", "hdd", "ssd") or config.remove != "none":
        needed.add("nvme" if device.protocol == "nvme" else "sg_sync" if device.sg or device.protocol == "scsi" else "hdparm")
    if device.protocol == "nvme" and config.self_test != "none" and not selftest_skip_reason(device, config):
        needed.add("nvme")
    if config.remove != "none":
        needed.add("sg_start")
    return needed


def snapshot_tool_availability(config, device, runner):
    names = required_tools(device, config, "hdd") | required_tools(device, config, "read")
    names |= {argv[0] for argv in diagnostic_commands(device)}
    names |= {"nvme", "journalctl"}
    config.tool_snapshot = {name: bool(runner.available(name)) for name in sorted(names)}


def constrain_to_available_tools(policy, device, config):
    """Only reduce an unapproved plan; missing safety evidence never becomes permission."""
    if policy.profile == "inventory" or config.tool_snapshot is None:
        return
    missing = sorted(name for name in required_tools(device, config, policy.profile)
                     if not config.tool_snapshot.get(name, False))
    if not missing:
        return
    if config.remove != "none":
        remove_tools = {"sg_start", "sg_sync"}
        absent = sorted(remove_tools.intersection(missing))
        if absent:
            policy.profile = "inventory"
            policy.reasons.append("The requested removal cannot be completed with missing tools: " + ", ".join(absent) + ". Remove that request and review a new plan; it is never silently dropped.")
            return
    read_missing = sorted(name for name in required_tools(device, dataclasses.replace(config, discard=False, remove="none"), "read")
                          if not config.tool_snapshot.get(name, False))
    if read_missing:
        policy.profile = "inventory"
        policy.reasons.append("Required safety/read tools are unavailable: " + ", ".join(read_missing) + "; collect supported diagnostics only")
    elif policy.profile in ("metadata", "hdd", "ssd"):
        policy.profile = "read"
        policy.limitations.append("Write/format verification tools are unavailable: " + ", ".join(missing) + ". The displayed plan retains supported read checks; omitted write coverage cannot pass full qualification.")


def hardware_policy(device, config):
    reasons = []
    limitations = list(device.telemetry_limitations)
    flags = brand_flags(device, config.brand)
    if flags & {"emc", "sun"}:
        reasons.append("Workshop OEM restriction: " + ", ".join(sorted(flags & {"emc", "sun"})))
    if device.logical not in (512, 4096):
        reasons.append("Logical format %s B is outside this program's 512/4096 qualification path" % device.logical)
    if device.peripheral != "disk":
        reasons.append("Endpoint is %s, not an established ordinary disk data endpoint" % device.peripheral)
    profile = device.media if config.profile == "auto" and device.media in ("hdd", "ssd") else config.profile
    if profile not in PROFILES:
        reasons.append("HDD/SSD type is not established; collect diagnostics without guessing a write procedure")
        profile = "inventory"
    if device.readonly and profile in ("metadata", "hdd", "ssd"):
        reasons.append("Device is reported read-only; no attempt to disable protection")
    if device.size <= 0 or not device.logical or device.size % device.logical:
        reasons.append("Missing, invalid or contradictory capacity/alignment")
    if not device.unique_id():
        reasons.append("Unique physical identity is unavailable")
    if device.zoned not in ("none", ""):
        reasons.append("Zoned/unknown zone model is not qualified by this conventional-block workflow")
    if device.selftest_active is True:
        reasons.append("A self-test is already active; wait for its result before starting another workload")
    reasons += device.reasons
    reasons += ["Multiple access paths require external ownership coordination"] if device.aliases else []
    if device.mounts or device.holders or any(c.mounts or c.holders for c in device.children):
        reasons.append("Mounted or held target/child storage")
    if reasons:
        return Policy("inventory", list(dict.fromkeys(reasons)), limitations)
    if "hpe" in flags and profile in ("hdd", "ssd"):
        profile = "metadata"
        limitations.append("HP/HPE restriction: temporary metadata and full read only; payload writes and discard are prohibited")
    if profile == "hdd" and device.media != "hdd":
        raise CheckError("Internal HDD procedure contradicts measured media; no workload authorized")
    if profile == "ssd" and device.media != "ssd":
        raise CheckError("Internal SSD procedure contradicts measured media; no workload authorized")
    if config.discard and (profile != "ssd" or "hpe" in flags):
        raise CheckError("Discard is permitted only after the eligible SSD procedure; HP/HPE discard remains prohibited")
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
                       "brand", "platform", "part_number", "vendor_prefix", "model_prefix")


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
        if isinstance(entry["match"], dict) and "context" in entry["match"]:
            raise CheckError("Policy rule %s uses removed context selection. Review this rule and remove its context condition: company restrictions now apply on every run." % rid)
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
        if config.audit_output in ("debug", "full"):
            ui.raw(json.dumps(config.policy_data, indent=2, ensure_ascii=True, sort_keys=True) + "\n")


def rule_matches(rule, device, config):
    for name, values in rule["match"].items():
        attribute = name[:-7] if name.endswith("_prefix") else name
        actual = getattr(config, attribute) if attribute in ("brand", "platform", "part_number") else getattr(device, attribute)
        observations = [actual]
        if attribute in ("model", "vendor") and device.kernel_identity.get(attribute):
            observations.append(device.kernel_identity[attribute])
        if name.endswith("_prefix"):
            if not any(observed.startswith(value) for observed in observations for value in values):
                return False
        elif not any(observed in values for observed in observations):
            return False
    return True


def recorded_system_route(value, catalog):
    """Exact recorded names only; unfamiliar text never grants local testing."""
    def normalize(text):
        return " ".join(re.sub(r"[-_]", " ", text).casefold().split())
    names = {}
    def register(label, pid):
        names.setdefault(normalize(label), set()).add(pid)
    for pid, entry in catalog.items():
        register(pid, pid)
        register(entry["title"], pid)
        if entry["title"].endswith(" acceptance"):
            register(entry["title"][:-len(" acceptance")], pid)
    for label, pid in (("HP ProLiant", "hp-proliant"), ("HPE ProLiant", "hp-proliant"),
                       ("EMC VNX1", "emc-vnx1"), ("EMC VNX2", "emc-vnx2"),
                       ("Sun Solaris", "sun-solaris"), ("Sun FC-AL", "sun-fc")):
        register(label, pid)
    matches = names.get(normalize(value), set())
    return next(iter(matches)) if len(matches) == 1 else None


def routing_decision(device, config):
    catalog = platform_catalog(config)
    if config.platform not in catalog:
        raise CheckError("Unknown intended-system id %r; use --list-systems or an explicit validated policy file" % config.platform)
    reasons, manual_routes, matches = [], [], []
    caps = []
    full_write = config.full_write_required == "yes"
    forbid_discard = forbid_remove = False
    if config.platform != "generic-linux":
        manual_routes.append(config.platform)
        reasons.append("The recorded intended system (%s) requires its own test environment; this Linux executor collects information for that handoff" % catalog[config.platform]["title"])
    if config.target_system.strip():
        recorded = recorded_system_route(config.target_system, catalog)
        if recorded is None:
            manual_routes.append("unknown")
            reasons.append("The recorded target system %r is not classified. Resolve its required environment with --intended-system; it cannot silently authorize this Linux procedure." % config.target_system)
        elif recorded != "generic-linux":
            manual_routes.append(recorded)
            reasons.append("The recorded target system requires " + catalog[recorded]["title"])
    if config.part_match == "no" or config.system_match == "no":
        reasons.append("Operator reported a part or intended-system mismatch; resolve with the responsible workshop/Logistics owner")
    if config.order_reviewed == "no":
        reasons.append("The work order/additional instructions have not been reviewed; complete that check before testing")
    # Missing human confirmation is a pending start gate, not another procedure.
    # In particular it must not turn a destructive preview into an information
    # plan which would later change after the operator answers yes.
    flags = brand_flags(device, config.brand)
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
    if "emc" in flags and not any(pid.startswith("emc-") for pid in manual_routes):
        manual_routes.append("emc-unspecified")
    if "sun" in flags and not any(pid.startswith("sun-") for pid in manual_routes):
        manual_routes.append("sun-unspecified")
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
            policy.limitations.append("A mandatory site rule restricts this run to " + plan_name(cap, device))
    constrain_to_available_tools(policy, device, config)
    if config.discard and policy.profile not in ("ssd", "inventory"):
        policy.reasons.append("The applicable restrictions prohibit the requested discard; turn it off before testing")
        policy.profile = "inventory"
    if route["forbid_discard"] and config.discard:
        policy.reasons.append("Policy forbids the requested discard; revise settings before any qualification")
        policy.profile = "inventory"
    if route["forbid_remove"] and config.remove != "none":
        policy.reasons.append("Policy forbids the requested removal; revise settings before any qualification")
        policy.profile = "inventory"
    if route["full_write"] and policy.profile != "hdd":
        policy.reasons.append("The order requires a full exposed-range write AND comparison. The permitted steps cannot provide that coverage; use the required approved procedure/system.")
        policy.profile = "inventory"
    if policy.profile == "inventory" and not policy.reasons:
        policy.reasons.append("The applicable restrictions permit diagnostic information collection only")
    policy.reasons = list(dict.fromkeys(policy.reasons))
    return policy


def print_routing(device, config, ui):
    route = routing_decision(device, config)
    catalog = platform_catalog(config)
    if config.platform != "generic-linux":
        ui.say("Required system: " + catalog[config.platform]["title"])
    if config.policy_file:
        ui.say("Frozen policy=%s; schema=1; SHA256=%s; path=%s" % (config.policy_data["policy_id"], config.policy_digest, config.policy_file))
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


def audit_job(config, device, policy, ui):
    """One factual confirmation after the actual plan, never a policy selector."""
    if policy.profile == "inventory" or config.job_check == "yes":
        return True
    ui.section("Work-order check")
    ui.text("Confirm these facts against the work order and physical drive:")
    ui.text("1. The QO specifications and additional instructions have been reviewed.")
    ui.text("2. The drive part/carrier matches those specifications and required compatibility checks.")
    ui.text("3. This Linux bench is an allowed test environment for this part's intended system. Dedicated storage/SAN parts need their specified storage system.")
    ui.text("4. The procedure just shown covers the tests this order requires, including any additional full-write or vendor test requirement.")
    answer = ui.question("Are all these work-order checks complete", "unsure", ("yes", "no", "unsure"),
        help_text="These are physical/work-order facts that software cannot measure. yes confirms all four statements; no or unsure stops before any test. back returns to the drive review. This confirmation does not start or authorize erasing the disk.")
    config.job_check = "yes" if answer == "yes" else "no" if answer == "no" else "unknown"
    if config.job_check != "yes":
        ui.text("The work-order check is unresolved. Check the QO/part match and intended test system; resolve discrepancies with the workshop/Logistics owner, then start again.")
        ui.text("FINAL CONCLUSION - NOT STARTED. No test, formatting, payload write, discard or removal was run.")
        return False
    ui.text("Work-order checks: confirmed by the operator for the procedure above.")
    return True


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


def smart_command(device, core=False):
    argv = ["smartctl", "--json=o"] + (["-i", "-H", "-c", "-A", "-l", "xerror,error", "-l", "xselftest,selftest"] if core else ["-x"])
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
                     ["sg_inq", "--page=0x83", sg], ["sg_readcap", "--readonly", sg],
                     ["sg_logs", "--list", sg], ["sg_logs", "--all", sg]]
    return commands


def selftest_command(device, kind):
    if kind not in ("short", "long"):
        raise CheckError("Self-test command requires short or long")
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
        raise CheckError("No verified hardware persistence barrier for this command set")
    return commands


def partition_refresh_commands(target):
    return [["partprobe", target], ["udevadm", "settle", "--timeout=20"]]


def wipe_command(target, inspect=False):
    return ["wipefs", "--json" if inspect else "--all", target]


def partition_commands(target, start, size):
    return [["parted", "--script", target, "mklabel", "gpt"],
            ["parted", "--script", target, "unit", "B", "mkpart", "primary", "ext4",
             str(start) + "B", str(start + size - 1) + "B"]]


def fio_commands(device, target, offset, size, mode):
    if mode not in ("sample", "compare"):
        raise CheckError("Fio mode requires sample or compare")
    jobs = []
    for relative, length, block in aligned_ranges(size, MIB, device.logical):
        argv = ["fio", "--name=disktest", "--filename=" + target,
                "--ioengine=psync", "--iodepth=1", "--numjobs=1", "--direct=1",
                "--offset=%s" % (offset + relative), "--size=%s" % length,
                "--bs=%s" % block, "--rw=" + ("write" if mode == "sample" else "read"),
                "--allow_file_create=0", "--verify_state_save=0", "--verify_dump=0",
                "--verify_fatal=1", "--exitall_on_error=1", "--eta=never", "--output-format=json"]
        if mode == "sample":
            argv += ["--verify=crc32c", "--do_verify=1", "--refill_buffers=1", "--end_fsync=1"]
        else:
            argv += ["--readonly", "--verify=pattern", "--verify_pattern=0x00"]
        jobs.append((argv, length))
    return jobs


def mkfs_command(target):
    return ["mkfs.ext4", "-E", "nodiscard,lazy_itable_init=1,lazy_journal_init=1", target]


def fsck_command(target):
    return ["e2fsck", "-f", "-n", target]


def read_command(target, size):
    return ["dd", "if=" + target, "of=/dev/null", "bs=4M",
            "iflag=direct,fullblock,count_bytes", "count=%s" % size, "status=progress"]


def zero_command(target, size):
    return ["dd", "if=/dev/zero", "of=" + target, "bs=4M",
            "iflag=fullblock,count_bytes", "count=%s" % size,
            "conv=fdatasync,nocreat", "status=progress"]


def discard_command(target):
    return ["blkdiscard", "--verbose", target]


def stop_command(device):
    return ["sg_start", "--readonly", "--stop", device.sg]


def kernel_interval_command(since):
    return ["journalctl", "--dmesg", "--since", since, "--no-pager", "-o", "short-iso"]


def detach_path(device):
    return str(Path(device.sys_path) / "device/delete")


def step_command_rows(device, config, key, policy=None):
    """Ordered preview rows; conditional/repeated/internal work stays explicit."""
    policy = policy or derive_policy(device, config)
    rows = []
    def add(argv, description, condition="", optional=False):
        rows.append(CommandRow(argv, description, condition, optional))
    def barriers(target):
        for argv in flush_commands(device, target, device.path):
            add(argv, "Flush this range and the device write cache")
    def diagnostics():
        for argv in diagnostic_commands(device):
            add(argv, "Collect native diagnostic evidence", "If the applicable utility is installed", True)
        if device.protocol == "nvme" and device.selftest_supported is False:
            add(None, "Do not request the NVMe self-test log: controller capability reports it unsupported")
    def samples(target, offset, length, mode):
        for argv, count in fio_commands(device, target, offset, length, mode):
            add(argv, ("Write then compare" if mode == "sample" else "Read and compare against zero")
                + " exactly %s bytes" % count)
    target, part = device.path, PLAN_SCRATCH_TARGET
    if key == "preflight":
        if policy.profile == "inventory":
            add(None, "Inventory only: collect available read-only evidence; no qualification lock, data pin or workload is acquired")
            return rows
        add(None, "Require confirmed work-order/intended-system checks, then verify tools, destructive authorization and audited target identity")
        if policy.profile in ("hdd", "ssd"):
            add(["fio", "--version"], "Verify this executable is Flexible I/O Tester")
        if policy.profile != "inventory":
            add(None, "Acquire the physical-device lock, then perform the fresh safety gate")
            add(smart_command(device), "Establish current health and autonomous-test state after the safety gate")
            add(None, "Pin the verified data node before workload commands")
    elif key in ("inventory", "baseline"):
        diagnostics()
    elif key in ("short", "long"):
        add(smart_command(device), "Read the current self-test state before deciding whether a start is permitted")
        if selftest_skip_reason(device, config):
            add(None, "Skip %s self-test: %s; retain that limitation in the conclusion" % (key, selftest_skip_reason(device, config)))
        else:
            add(selftest_command(device, key), "Start %s autonomous self-test" % key,
                "Only after idle state is established; no replacement of an active test")
            add(smart_command(device), "Poll and require a fresh matching successful result",
                "Repeated every %ss, up to %ss; identity/ownership and health rechecked each poll" %
                (config.poll_seconds, selftest_wait_seconds(device, config, key)))
    elif key == "prepare":
        for child in device.children:
            add(wipe_command(child.path), "Clear existing child signatures after the child is revalidated")
            barriers(child.path)
        add(None, "Close inherited child descriptors before replacing the parent partition table; revalidate observed children")
        start, size = scratch_layout(device, config.scratch_bytes)
        for argv in partition_commands(target, start, size):
            add(argv, "Create the approved GPT/scratch geometry; safety gate before each partition operation")
        for argv in partition_refresh_commands(target):
            add(argv, "Refresh partition discovery")
        add(None, "Accept exactly one scratch child at byte offset %s with length %s; bind it as %s" %
            (start, size, part))
    elif key == "front":
        _start, size = scratch_layout(device, config.scratch_bytes)
        length = min(config.sample_bytes, size) // device.logical * device.logical
        samples(part, 0, length, "sample")
    elif key == "filesystem":
        _start, size = scratch_layout(device, config.scratch_bytes)
        add(mkfs_command(part), "Create temporary ext4 metadata without discard")
        barriers(part)
        add(fsck_command(part), "Check the unmounted filesystem without repairs")
        add(read_command(part, size), "Read exactly the temporary partition length")
    elif key == "teardown":
        barriers(part)
        add(wipe_command(part), "Clear temporary child signatures before the parent table")
        barriers(part)
        add(None, "Close child descriptors, then revalidate before clearing the parent signatures")
        add(wipe_command(target), "Clear parent partition-table signatures")
        barriers(target)
        for argv in partition_refresh_commands(target):
            add(argv, "Refresh partition discovery; require no remaining children")
        add(wipe_command(target, True), "Require an explicit empty list of recognized parent signatures")
    elif key == "zero":
        add(zero_command(target, device.size), "Write exactly %s exposed bytes as zeroes; no overflow writes" % device.size)
        barriers(target)
    elif key == "compare":
        samples(target, 0, device.size, "compare")
    elif key == "tail":
        length = min(config.sample_bytes, device.size) // device.logical * device.logical
        samples(target, device.size - length, length, "sample")
    elif key == "read":
        add(read_command(target, device.size), "Read exactly %s exposed bytes" % device.size)
    elif key == "discard":
        add(discard_command(target), "Perform only the explicitly authorized final discard after verification/read")
        barriers(target)
    elif key == "post":
        add(smart_command(device), "Compare final health/error evidence with the baseline")
        diagnostics()
        add(kernel_interval_command(PLAN_KERNEL_SINCE), "Inspect kernel messages from this run",
            "Live runs only, when journalctl is installed; unavailable evidence stays a limitation", True)
    elif key == "remove":
        barriers(target)
        if device.media == "hdd":
            add(stop_command(device), "Stop the mapped SCSI disk before approved removal")
        add(None, "Recheck disk sequence and close inherited data descriptors after completed flushes")
        add(None, "Internal operation: write exactly '1\\n' to %s, then wait for the established instance to disappear" %
            detach_path(device), "Only with a clean result, mapped local SCSI path, recorded slot and explicit hotplug confirmation")
    else:
        raise CheckError("No command preview for unknown stage: " + key)
    return rows


def command_plan(device, config, policy, steps=None):
    stages = [PlanStage("preflight", "Final safety and tool checks", False,
                        step_command_rows(device, config, "preflight", policy))]
    for step in steps if steps is not None else build_plan(device, config, policy):
        stages.append(PlanStage(step.key, step.title, step.mutation,
                                step_command_rows(device, config, step.key, policy)))
    return stages


def build_plan(device, config, policy=None):
    policy = policy or derive_policy(device, config)
    if policy.profile == "inventory":
        return [Step("inventory", "Collect supported identity, capacity and diagnostic information only"),
                Step("post", "Report inventory restrictions and observed health; no qualification")]
    steps = [Step("baseline", "Capture supported native baseline diagnostics")]
    if config.self_test in ("short", "both"):
        steps.append(Step("short", "Skip unavailable short self-test" if selftest_skip_reason(device, config) else "Start short self-test and verify a fresh completion result"))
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
        steps.append(Step("long", "Skip unavailable extended self-test" if selftest_skip_reason(device, config) else "Start extended self-test and verify a fresh completion result"))
    if config.discard:
        steps.append(Step("discard", "Optional final full-target discard AFTER verification/read", True))
    steps.append(Step("post", "Repeat diagnostics; compare health and exact byte coverage"))
    if config.remove != "none":
        steps.append(Step("remove", "Quiesce, flush and detach the approved local SCSI target", True))
    return steps


def readable_bytes(value):
    for unit, divisor in (("TiB", 1024 ** 4), ("GiB", GIB), ("MiB", MIB), ("KiB", 1024)):
        if value >= divisor:
            return "%s %s" % (format(value / divisor, ".2f").rstrip("0").rstrip("."), unit)
    return "%s bytes" % value


def health_lines(health):
    lines = []
    if health.get("passed") is True and not health.get("critical_warning", 0):
        lines.append("Overall health: device reports passed")
    elif health.get("passed") is False or health.get("critical_warning", 0):
        lines.append("Overall health: a current warning/failure is reported")
    elif "critical_warning" in health:
        lines.append("NVMe critical warning: %s" % health["critical_warning"])
    else:
        lines.append("Overall health: unavailable; this is not a healthy-drive result")
    labels = (("temperature", "Temperature", " C"), ("media_errors", "Media errors", ""),
              ("num_err_log_entries", "Error-log entries", ""), ("percentage_used", "Endurance used", "%"),
              ("available_spare", "Available spare", "%"), ("scsi_grown_defect_list", "Grown defects", ""))
    for key, title, suffix in labels:
        if key in health:
            lines.append("%s: %s%s" % (title, health[key], suffix))
    attrs = health.get("attributes", {})
    for key, title in (("5", "Reallocated sectors"), ("197", "Pending sectors"),
                       ("198", "Offline uncorrectable"), ("199", "Interface CRC errors")):
        if key in attrs:
            lines.append("%s: %s" % (title, attrs[key]))
    for key, value in health.items():
        if key.startswith("scsi_uncorrected_"):
            lines.append("Uncorrected %s errors: %s" % (key[len("scsi_uncorrected_"):], value))
    return lines


def print_device_card(device, ui):
    ui.section("Selected drive")
    ui.field("Device", device.path)
    ui.field("Model", device.model or "not reported")
    ui.field("Serial", device.serial or "not reported")
    ui.field("Type", "%s / %s / %s" % (device.media.upper(), device.protocol.upper(), device.transport.upper()))
    ui.field("Capacity", "%s (%s bytes)" % (readable_bytes(device.size), format(device.size, ",")))
    ui.field("Sectors", "%s logical / %s physical bytes" % (device.logical, device.physical))
    ui.field("Firmware", device.firmware or "not reported")
    ui.field("In use", "YES - test blocked" if device.mounts or device.holders or any(c.mounts or c.holders for c in device.children) else "No mount/holder found; further checks run before testing")
    ui.field("Self-tests", "already active - wait for its result" if device.selftest_active is True else "unsupported" if device.selftest_supported is False else "supported" if device.selftest_supported is True else device.selftest_source or "support not yet established")
    for line in health_lines(device.health):
        ui.text(line, "  ")
    for note in device.identity_notes:
        ui.text(note)
    for note in device.telemetry_limitations:
        ui.text("Review: " + note)


def plan_name(profile, device=None):
    names = {"inventory": "Diagnostic collection - testing is blocked",
             "read": "Permitted read checks - writing is prohibited",
             "hdd": "HDD procedure - full zero write and read verification",
             "ssd": "SSD procedure - verified sample writes and full read",
             "metadata": "Permitted metadata and full-read checks - no payload writes"}
    if profile == "metadata" and device and "hpe" in brand_flags(device):
        return "HP/HPE test - metadata and full read"
    return names[profile]


def stage_description(step, device, config):
    scratch = readable_bytes(scratch_layout(device, config.scratch_bytes)[1]) if step.key in ("prepare", "front", "filesystem") else ""
    text = {
        "inventory": "Collect supported identity, capacity and health information.",
        "baseline": "Record starting health and supported native diagnostics.",
        "short": "Run a short internal drive self-test and wait for a fresh result.",
        "prepare": "Replace the partition table with GPT; create a temporary %s partition." % scratch,
        "front": "Write and read-verify up to %s in the temporary partition." % readable_bytes(config.sample_bytes),
        "filesystem": "Create ext4 without discard, check it without repairs, then read the temporary partition.",
        "teardown": "Remove temporary filesystem signatures and partition table; verify cleanup.",
        "zero": "Write zeroes across exactly %s (%s bytes)." % (readable_bytes(device.size), format(device.size, ",")),
        "compare": "Read the entire disk and verify that every exposed byte is zero.",
        "tail": "Write and read-verify up to %s at the end of the SSD." % readable_bytes(config.sample_bytes),
        "read": "Read the entire exposed disk: %s (%s bytes)." % (readable_bytes(device.size), format(device.size, ",")),
        "long": "Run an extended internal drive self-test and wait for a fresh result.",
        "discard": "Discard the exposed SSD range after testing (contents no longer retained; not secure erase).",
        "post": "Check final health and errors; report completed coverage and result.",
        "remove": "Flush and detach the confirmed local SCSI target from the operating system.",
    }.get(step.key, step.title)
    if step.key in ("short", "long") and selftest_skip_reason(device, config):
        text = "Skip the %s self-test: %s." % (step.key, selftest_skip_reason(device, config))
    return text


def print_plan(device, config, policy, steps, ui, commands=False):
    ui.section("Procedure for this drive")
    ui.field("Procedure", plan_name(policy.profile, device))
    ui.field("Target", "%s | %s | serial %s" % (device.path, device.model, device.serial))
    if policy.profile in ("metadata", "hdd", "ssd"):
        ui.text("ERASES existing partitions and data on this drive.")
        if policy.profile == "metadata" and "hpe" in brand_flags(device, config.brand):
            ui.text("The HP/HPE no-payload rule still permits destructive temporary formatting; this does not preserve existing data.")
    else:
        ui.text("No host data writes are planned." if policy.profile == "read" else "Information collection only. This will not qualify the disk.")
    ui.text("Steps are derived from this drive and the integrated workshop rules.")
    for reason in list(dict.fromkeys(policy.reasons + policy.limitations)):
        ui.text("Reason: " + reason)
    for i, step in enumerate(steps, 1):
        ui.text("%2d. %s" % (i, stage_description(step, device, config)))
    if policy.profile == "ssd":
        ui.text("SSD coverage: verified sample writes plus a full read. This is not a full-capacity write test.")
    if policy.profile in ("metadata", "hdd", "ssd"):
        ui.text("Finish: no recognized partition/filesystem signatures. %s" %
                ("SSD tail sample data remains unless discard was selected." if policy.profile == "ssd" and not config.discard else "Payload state is stated in the final result."))
    ui.text("Self-tests: %s. Final discard: %s. Removal: %s." %
            (config.self_test, "ON" if config.discard else "off", config.remove))
    if policy.profile != "inventory" and not selftest_skip_reason(device, config):
        for kind in ("short", "long"):
            if config.self_test in (kind, "both"):
                ui.text(selftest_wait_description(device, config, kind))
    if device.telemetry_limitations:
        ui.text("The optional SMART gap does not relax identity, health, self-test, use or OEM checks. Completing this plan produces LIMITED / REVIEW REQUIRED, not an unqualified pass.")
        if config.yes and not config.accept_optional_smart_gap:
            ui.text("Unattended approval also requires --accept-optional-smart-gap after you review this limitation.")
    ui.text("Identity, use and health checks repeat before operations. Errors stop further writes; partial writes are not rolled back.")
    if policy.profile != "inventory":
        ui.text("Work order: %s." % ("operator-confirmed for this procedure" if config.job_check == "yes" else "confirmation required before any test"))
    if config.platform != "generic-linux" or config.target_system or config.policy_file or brand_flags(device, config.brand) & {"emc", "sun"}:
        print_routing(device, config, ui)
    if commands:
        print_command_detail(device, config, policy, steps, ui)
    elif not config.yes:
        ui.text("At the Start prompt, type commands for exact command lines, or settings to change test options.")


def print_command_detail(device, config, policy, steps, ui):
    ui.section("Command detail - review before starting")
    ui.text("This preview shows the planned device path. At execution the program pins it to a verified /proc/self/fd/N descriptor and prints the actual argv before each operation. The temporary partition is verified after creation; it is not guessed.")
    if policy.profile != "inventory" and device.protocol == "scsi":
        ui.text("Additional current-state guard before treating SCSI as idle; it never supplies a completed-test verdict:")
        ui.raw("  $ " + shlex.join(scsi_sense_command(device)) + "\n")
    if device.telemetry_limitations:
        ui.text("Conditional core SMART query after the recognized optional extended-query failure; no failed write is retried:")
        ui.raw("  $ " + shlex.join(smart_command(device, core=True)) + "\n")
    stages = command_plan(device, config, policy, steps)
    for stage in stages:
        ui.section(stage.title)
        for row in stage.rows:
            if row.description:
                ui.text(row.description)
            if row.condition:
                ui.text("Condition: " + row.condition)
            if row.argv:
                ui.raw("  $ " + shlex.join(row.argv) + "\n")
    ui.text("Repeated identity/use/health discovery is additional read-only work. --output debug shows those commands and their machine responses too.")


def human_error(reason):
    replacements = {
        "Cannot inspect a visible process mount namespace": "Cannot complete the in-use check for another process. Run with sudo; if already root, check host permissions/namespaces.",
        "Current health assessment is unavailable or malformed": "Could not read a valid current health result. This is an access/tool/evidence problem until diagnosed, not a media-failure verdict.",
        "One or more health/identity commands failed; inspect before active qualification": "SMART returned an unresolved command error. Status 4 can mean an unsupported query, a command failure or a checksum problem; the native diagnostic below must establish which. It is not a disk-failure verdict by itself.",
    }
    return replacements.get(reason, reason)


def show_blocked(device, config, policy, ui, probe=None):
    ui.section("TESTING BLOCKED - reason")
    for reason in list(dict.fromkeys(policy.reasons)):
        ui.text("- " + human_error(reason))
    diagnostic_shown = bool(probe and hasattr(probe.runner, "show_diagnostics") and probe.runner.show_diagnostics())
    if probe and not diagnostic_shown:
        data = getattr(probe, "last_smart", {})
        metadata = data.get("smartctl", {}) if isinstance(data, dict) else {}
        messages = metadata.get("messages", []) if isinstance(metadata, dict) else []
        if isinstance(messages, list):
            for message in messages:
                if isinstance(message, dict) and isinstance(message.get("string"), str):
                    ui.text("smartctl: " + message["string"])
    ui.text("No workload, format, write, discard or removal has started. No disk pass/fail verdict is established.")
    if config.platform != "generic-linux" or config.target_system or brand_flags(device, config.brand) & {"emc", "sun"}:
        print_routing(device, config, ui)


def suggested_brand(device):
    if device.vendor and device.vendor.upper() not in ("ATA", "NVME", "SCSI"):
        return device.vendor
    flags = brand_flags(device)
    if "hpe" in flags:
        return "HP/HPE"
    if "emc" in flags:
        return "EMC"
    if "sun" in flags:
        return "Sun"
    return "unknown"


def job_scope(config):
    """Facts and coverage certified by the work-order confirmation."""
    return tuple(getattr(config, name) for name in (
        "profile", "brand", "platform", "order_ref", "part_number", "order_reviewed",
        "part_match", "target_system", "system_match", "full_write_required", "policy_digest",
        "self_test", "sample_bytes", "scratch_bytes", "discard", "remove"))


def settings_menu(config, device, ui):
    previous_scope = job_scope(config)
    while True:
        ui.section("Optional test settings")
        ui.text("1 Self-tests: %s\n2 Sample size: %s\n3 Temporary partition size: %s\n4 Final SSD discard: %s\n5 Pause after stages: %s\n6 Timing and temperature\n7 Display detail: %s\n8 Return to plan\n9 Log detail: %s\n10 Progress: %s\n11 Investigation after a failure: %s" %
                (config.self_test, readable_bytes(config.sample_bytes), readable_bytes(config.scratch_bytes),
                 "on" if config.discard else "off", "on" if config.step else "off", config.audit_output,
                 config.log_level, config.progress, config.recovery))
        choice = ui.question("Setting", "8", tuple(str(n) for n in range(1, 12)))
        if choice == "8":
            if job_scope(config) != previous_scope:
                config.job_check = "unknown"
                config.allow_destructive = False
                ui.text("The procedure changed. Review its updated steps and confirm the work-order check again before starting.")
            return config
        if choice == "1":
            config.self_test = ui.question("Drive self-tests", config.self_test, ("short", "long", "both", "none"),
                help_text="short runs a brief internal test before workload; long runs an extended test afterward; both runs both. Unsupported tests are skipped explicitly.")
        elif choice == "2":
            def sample_size(text):
                value = parse_size(text)
                if device.logical in (512, 4096) and value < device.logical:
                    raise CheckError("A sample must contain at least one whole logical sector (%s bytes)." % device.logical)
                return value
            config.sample_bytes = ui.question("Maximum bytes per verified sample", str(config.sample_bytes), validator=sample_size,
                hint="This limits each small write/compare sample; it does not change the full-disk read or HDD zero-write coverage. Use e.g. 1GiB.")
        elif choice == "3":
            def scratch_size(text):
                value = parse_size(text)
                if value < 32 * MIB:
                    raise CheckError("The temporary ext4 partition must be at least 32MiB. Existing value retained until valid input.")
                return value
            config.scratch_bytes = ui.question("Maximum temporary partition size", str(config.scratch_bytes), validator=scratch_size,
                hint="The partition contains temporary ext4 metadata and permitted samples. Existing disk layout is destroyed even for a small partition. Use e.g. 1GiB.")
        elif choice == "4":
            if derive_policy(device, config).profile != "ssd":
                ui.text("Final discard is unavailable for this drive under the applicable restrictions. HP/HPE discard remains prohibited. No setting changed.")
                continue
            ui.text("Discard/TRIM tells an SSD that blocks are no longer needed. It is not a verification test or secure erase. Default off; if selected, it runs after verification. HP/HPE payload/discard restrictions remain.")
            config.discard = ui.question("Discard after testing", "yes" if config.discard else "no", ("yes", "no"),
                help_text="yes sends discard/TRIM after verification and releases the SSD blocks; previous contents are not retained. It is not another verification test or secure erase. Choose no to leave discard off.") == "yes"
        elif choice == "5":
            config.step = ui.question("Pause after every completed stage", "yes" if config.step else "no", ("yes", "no")) == "yes"
        elif choice == "6":
            config.timeout = ui.question("Workload timeout seconds (0 waits without a deadline)", str(config.timeout), validator=finite_number)
            config.selftest_timeout = ui.question("Self-test wait limit (auto or seconds)", "auto" if not config.selftest_timeout else str(config.selftest_timeout), validator=parse_selftest_timeout,
                hint="auto uses the device estimate plus 50% and 30 minutes, at least 4 hours and at most 7 days. An explicit number is never silently extended.")
            config.poll_seconds = ui.question("Self-test polling interval seconds", str(config.poll_seconds), validator=lambda x: finite_number(x, False))
            config.heartbeat = ui.question("Progress/status interval seconds", str(config.heartbeat), validator=lambda x: finite_number(x, False))
            config.max_temperature = ui.question("Temperature stop limit Celsius, or none", str(config.max_temperature) if config.max_temperature is not None else "none",
                validator=lambda x: None if x.lower() == "none" else finite_number(x, False),
                hint="Checked before operations and during self-test polling, not continuous thermal protection during a long data command.")
        elif choice == "7":
            config.audit_output = ui.question("Display detail", config.audit_output, ("readable", "normal", "native", "debug"),
                hint="readable: summaries; normal: key native SMART reports and test results; native: all human diagnostic output; debug: raw JSON and repeated probes. Log detail is independent.")
            ui.output = config.audit_output
        elif choice == "9":
            config.log_level = ui.question("Log detail", config.log_level, ("readable", "normal", "debug"),
                hint="readable keeps decisions and progress; normal also keeps human native output; debug retains machine responses and repeated probes too. Default debug. This changes detail only; it does not enable file logging.")
            if ui.log is not None:
                ui.log.level = config.log_level
        elif choice == "10":
            config.progress = ui.question("Progress display", config.progress, ("auto", "plain"),
                hint="auto updates one line where supported and adapts to window changes; plain appends periodic lines for a simple permanent buffer.")
            ui.progress_mode = config.progress
        elif choice == "11":
            config.recovery = ui.question("Read-only investigation after a failure", config.recovery, ("auto", "ask", "stop"),
                hint="auto collects one bounded set of additional health and diagnostic queries; ask asks first; stop issues no extra investigation queries. None retries writes or clears an earlier failure.")
        validate_config(config, device)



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
        status_obj = obj.get("scsi_self_test_status", {})
        native_running = native_running or isinstance(status_obj, dict) and status_obj.get("in_progress") is True
        witness = obj.get("_disktest_scsi_sense", {})
        witness_running = witness.get("running") if isinstance(witness, dict) and type(witness.get("running")) is bool else None
        record = obj.get("scsi_self_test_0")
        if not isinstance(record, dict):
            return True if native_running else witness_running, None, "Active SCSI test" if native_running else "No previous self-test record; " + str(witness.get("summary", "current activity unknown"))
        status, kind = value(record, "result"), value(record, "code")
        if status is None or status > 15 or kind is None or 8 <= status <= 14:
            return True if native_running else None, None, "Malformed/reserved SCSI self-test state"
        active = native_running or status == 15 or record.get("self_test_in_progress") is True or witness_running is True
        running = True if active else witness_running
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


def checkpoint_log(ui, device=None, runner=None):
    log = getattr(ui, "log", None)
    if log is None or not log.active:
        return
    try:
        if device is not None:
            log.validate_location(lambda fd, st: log_directory_guard(fd, st, device, simulated=bool(runner and runner.simulated)))
        log.checkpoint()
    except (CheckError, OSError, ValueError) as exc:
        ui.log_failed = True
        ui.output_failed = True
        ui._fallback("AUDIT LOG FAILED: " + str(exc) + "; no later native command is permitted.\n")
        raise CheckError("Evidence log checkpoint/location failed: " + str(exc)) from exc


class Execution:
    def __init__(self, device, config, runner, probe, ui=None):
        self.device, self.config, self.runner, self.probe = device, config, runner, probe
        self.ui = ui or runner.ui
        self.policy = derive_policy(device, config)
        self.plan = build_plan(device, config, self.policy)
        self.outcome = Outcome(limitations=list(self.policy.limitations))
        self.baseline = device.health
        self.baseline_obj = getattr(probe, "last_smart", {})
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
        checkpoint_log(self.ui, self.device, self.runner)
        if self.ui.debug:
            self.ui.say("Revalidating identity, geometry, instance, mounts, holders and process users before this operation")
        current = self.probe.revalidate(self.device)
        expect_identity(current, self.config)
        if current.telemetry_limitations and (not self.config.accept_optional_smart_gap or
                any(note not in self.device.telemetry_limitations for note in current.telemetry_limitations)):
            raise CheckError("A new or unapproved SMART telemetry limitation requires a fresh procedure review")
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
            for message in failures + warnings:
                self.ui.say("Health change: " + message, "WARN")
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
        notices = native_warning_lines(result)
        if notices:
            raise ReviewRequired("Command reported a warning despite status zero: " + "; ".join(notices))
        return result

    def optional(self, argv):
        if not self.runner.available(argv[0]):
            self.ui.say("UNAVAILABLE: " + argv[0], "WARN")
            self.outcome.limitations.append("Optional diagnostic executable unavailable: " + argv[0])
            return None
        original = list(argv)
        result = self.runner.run(argv, timeout=45)
        for _attempt in range(2):
            alternative = readonly_diagnostic_fallback(argv, result)
            if alternative is None:
                break
            argv, reason = alternative
            self.ui.say("Read-only diagnostic compatibility: " + reason)
            self.outcome.diagnostic_notes.append("Retried optional diagnostic syntax: " + shlex.join(original) + "; " + reason)
            result = self.runner.run(argv, timeout=45)
        if result.interrupted or result.timed_out or result.returncode < 0:
            raise Cancelled("Diagnostic command did not complete normally")
        if result.truncated:
            self.outcome.limitations.append("Optional diagnostic output truncated in memory; evidence incomplete: " + shlex.join(argv))
            self.ui.say("Optional diagnostic capture exceeded the in-memory limit; no complete diagnostic conclusion is established.", "WARN")
        if result.returncode:
            self.ui.say("Diagnostic unavailable/failed; preserved status and output above, not considered healthy", "WARN")
            self.outcome.limitations.append("Diagnostic did not complete successfully: " + shlex.join(argv))
        notices = native_warning_lines(result)
        if notices:
            raise ReviewRequired("Native diagnostic warning requires review before further work: " + "; ".join(notices))
        return result

    def present_smart(self, obj, title):
        """Present evidence already queried, without an extra device command."""
        native = extract_smart_native(obj)
        self.ui.section(title)
        actual = obj.get("_disktest_smart_argv", smart_command(self.device)) if isinstance(obj, dict) else smart_command(self.device)
        self.ui.text("Source: " + shlex.join(actual) + " (captured response)")
        if native is not None:
            self.ui.record(native, "native")
            if self.ui.show_native:
                self.ui.raw(native, log=False)
        else:
            self.ui.say("The native SMART text is unavailable in this response; the structured fields below are all that can be displayed.", "WARN")
        for line in health_lines(decode_health(obj)):
            self.ui.text(line, "  ")

    def diagnostics(self):
        self.ui.say("Collecting supported diagnostics; missing/failed queries remain explicit limitations.")
        if self.ui.output == "normal":
            self.ui.text("Deep controller/inquiry output is available with --output native. Its full command responses are retained when debug logging is enabled.")
        for argv in diagnostic_commands(self.device):
            self.optional(argv)
        if self.device.protocol == "nvme" and self.device.selftest_supported is False:
            self.ui.say("NVMe self-test log skipped: controller capability explicitly reports unsupported.")

    def checked_smart(self):
        """The fresh query after a gate is evidence too, not an unchecked retry."""
        obj, issues = self.probe.smart(self.device)
        fatal = {"invalid invocation", "device open/identity failed", "a command failed",
                 "current health failure", "current attribute threshold failure", "native warning requires review"}
        if not obj or fatal.intersection(issues):
            raise CheckError("Fresh SMART safety query failed: " + "; ".join(issues))
        gaps = getattr(self.probe, "last_smart_limitations", [])
        if gaps and (not self.config.accept_optional_smart_gap or any(note not in self.device.telemetry_limitations for note in gaps)):
            raise CheckError("A SMART telemetry limitation has not been approved for this drive and procedure")
        if any(note in issues for note in ("historical threshold failure", "historical error records", "self-test failure records")):
            self.outcome.warnings.append("SMART history requires interpretation: " + "; ".join(issues))
        for field, expected in (("serial_number", self.device.serial), ("model_name", self.device.model)):
            if field in obj and (not isinstance(obj[field], str) or obj[field].strip() != expected):
                raise CheckError("Fresh SMART query reports a changed " + field)
        reported = smart_wwn(obj)
        if reported and self.device.wwn and reported != (normalized_wwn(self.device.wwn) or self.device.wwn):
            raise CheckError("Fresh SMART query reports a changed WWN")
        self.check_health_delta(decode_health(obj))
        return obj

    def run_selftest(self, kind):
        self.gate()
        obj = self.checked_smart()
        running, previous, summary = selftest_state(obj, self.device.protocol)
        if running:
            raise CheckError("A self-test is already active; do not overwrite or abort it")
        if selftest_skip_reason(self.device, self.config):
            why = kind + " self-test: " + selftest_skip_reason(self.device, self.config)
            self.outcome.limitations.append(why)
            self.ui.say("UNAVAILABLE: " + why, "WARN")
            return
        if not obj or running is None:
            self.outcome.limitations.append(kind + " self-test status cannot be interpreted safely")
            self.ui.say("UNAVAILABLE: self-test status parser has no supported result; no test started", "WARN")
            return
        argv = selftest_command(self.device, kind)
        wait_limit = selftest_wait_seconds(self.device, self.config, kind)
        self.ui.text(selftest_wait_description(self.device, self.config, kind))
        result = self.runner.run(argv, timeout=45)
        if result.interrupted or result.timed_out:
            raise Cancelled("Self-test start outcome uncertain; do not start another operation")
        acceptable = result.returncode == 0 or (self.device.protocol != "nvme" and result.returncode >= 0 and not result.returncode & 7)
        if not acceptable:
            raise CheckError("Self-test start failed; unsupported cannot be inferred from every failure")
        notices = native_warning_lines(result)
        if notices:
            raise ReviewRequired("Self-test start reported a warning; autonomous test may already be active: " + "; ".join(notices))
        start = time.monotonic()
        seen_running = False
        execution_witness = False
        wanted = 1 if kind == "short" else 2
        while True:
            if time.monotonic() - start > wait_limit:
                raise Cancelled("Self-test deadline reached without proven completion; autonomous test may still be active")
            if not self.runner.simulated:
                try:
                    time.sleep(self.config.poll_seconds)
                except KeyboardInterrupt:
                    raise Cancelled("Self-test polling stopped; autonomous test may remain active; inspect before restarting/removal")
            if self.ui.debug:
                self.ui.say("Polling %s self-test via smartctl --json=o -x (read-only status query)" % kind)
            polled_device = self.probe.discover(self.device.path, verbose=False)
            if polled_device.identity() != self.device.identity() or polled_device.sg != self.device.sg:
                raise CheckError("Self-test target identity/instance changed during polling")
            if polled_device.reasons or polled_device.mounts or polled_device.holders or polled_device.aliases:
                raise CheckError("Self-test polling found a new eligibility/telemetry conflict: " + "; ".join(polled_device.reasons))
            if any(note not in self.device.telemetry_limitations for note in polled_device.telemetry_limitations):
                raise CheckError("Self-test polling found a new unapproved SMART telemetry limitation")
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
                progress = ("%s%% complete; ETA unknown" % percent) if percent is not None else "progress unavailable; ETA unknown"
                self.ui.progress("%s self-test RUNNING; elapsed %.0fs; %s" % (kind, time.monotonic() - start, progress))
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
            if self.ui.debug or self.ui.output == "native":
                self.ui.say("Audited completion record: " + record[2])
            else:
                self.ui.say("Self-test result: " + summary)
            if not record[0]:
                raise CheckError("Self-test completed unsuccessfully: " + summary)
            self.ui.say("Fresh %s self-test completed successfully%s" % (kind, " after observed running state" if seen_running else ""), "PASS")
            return

    def flush(self, target=None):
        target = target or self.target()
        for argv in flush_commands(self.device, target, self.target()):
            self.required(argv, timeout=120)

    def refresh_partitions(self):
        commands = partition_refresh_commands(self.target())
        self.required(commands[0], timeout=30)
        self.required(commands[1], timeout=25)
        return self.probe.discover(self.device.path, verbose=False)

    def prepare(self):
        current = self.gate()
        for child in current.children:
            target = self.pin(child.path, child.major_minor, True)
            self.gate()
            self.required(wipe_command(target), timeout=120)
            self.flush(target)
        self.close_child_pins()
        self.gate()
        start, size = scratch_layout(self.device, self.config.scratch_bytes)
        commands = partition_commands(self.target(), start, size)
        self.required(commands[0], timeout=120)
        self.gate()
        self.required(commands[1], timeout=120)
        current = self.refresh_partitions()
        children = [x for x in current.children if x.start == start and x.size == size]
        if len(children) != 1 or len(current.children) != 1:
            raise CheckError("New partition topology/start/length differs from planned range")
        self.partition = children[0]
        self.ui.say("Verified scratch partition %s: offset=%s length=%s" % (self.partition.path, start, size))
        self.outcome.final_state = "temporary GPT/partition exists; cleanup not yet verified"

    def fio(self, target, offset, size, mode):
        # Large whole-device sizes need an exact aligned remainder. fio direct sizes must be checked.
        total_read = total_write = 0
        for argv, length in fio_commands(self.device, target, offset, size, mode):
            self.gate()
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
            for line in fio_result_lines(data):
                if self.ui.show_native:
                    self.ui.raw(line + "\n")
                else:
                    self.ui.record(line + "\n", "native")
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
        self.required(mkfs_command(part), timeout=300)
        self.flush(part)
        self.required(fsck_command(part), timeout=300)
        self.dd_read(part, self.partition.size, count_full=False)

    def teardown(self):
        self.gate()
        part = self.part_target()
        self.flush(part)
        self.required(wipe_command(part), timeout=120)
        self.flush(part)
        self.close_child_pins()
        self.gate()
        self.required(wipe_command(self.target()), timeout=120)
        self.flush()
        current = self.refresh_partitions()
        if current.children:
            raise CheckError("Partition children remain after requested cleanup")
        result = self.required(wipe_command(self.target(), True), timeout=30)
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
        result = self.required(read_command(target, size))
        matches = re.findall(r"(?:^|[\r\n])(\d+) bytes[^\r\n]*copied", result.stderr + result.stdout)
        if not matches or int(matches[-1]) != size:
            raise CheckError("dd did not prove exact requested byte coverage")
        if count_full:
            self.outcome.read_bytes += size
        self.ui.say("Exact direct-read coverage: %s bytes" % size, "PASS")

    def zero(self):
        self.gate()
        result = self.required(zero_command(self.target(), self.device.size))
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
        if (issues or not obj) and hasattr(self.runner, "show_diagnostics"):
            self.runner.show_diagnostics()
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
        self.outcome.final_health = final
        self.present_smart(obj, "Final SMART / health evidence")
        failures, warnings = compare_health(self.baseline, final)
        self.outcome.failures += failures
        self.outcome.warnings += warnings
        if self.ui.debug:
            self.ui.say("Health delta: " + json.dumps({"before": self.baseline, "after": final,
                                                     "failures": failures, "warnings": warnings}, sort_keys=True))
        else:
            self.ui.say("Health comparison: " + ("; ".join(failures + warnings) if failures or warnings else "no new issue found in the checked fields"))
        self.diagnostics()
        self.kernel_evidence()

    def kernel_evidence(self):
        if not self.runner.simulated and self.runner.available("journalctl"):
            result = self.optional(kernel_interval_command(self.kernel_since))
            if result and result.returncode == 0:
                if not result.stdout.strip() or "-- No entries --" in result.stdout:
                    self.outcome.limitations.append("Kernel interval query returned no entries; absence of retained evidence is not proof of no transport events")
                tokens = {self.device.kname, Path(self.device.controller).name if self.device.controller else ""}
                tokens.update(part for part in Path(self.device.sys_path).parts if re.fullmatch(r"(?:ata|host|nvme)\d+|\d+:\d+:\d+:\d+|[0-9a-fA-F]{4}:[0-9a-fA-F]{2}:[0-9a-fA-F]{2}\.[0-7]", part))
                fault_lines = [line for line in result.stdout.splitlines() if re.search(r"error|reset|timeout|timed out|failed", line, re.I)]
                relevant = [line for line in fault_lines if any(token and token in line for token in tokens)]
                if relevant:
                    self.outcome.warnings.append("Target/path kernel fault/reset events require attribution; relevant entries shown below")
                    for line in relevant:
                        self.ui.text(line)
                if len(fault_lines) > len(relevant):
                    for line in fault_lines:
                        if line not in relevant:
                            self.ui.text("Other kernel event: " + line)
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
            self.required(stop_command(self.device), timeout=120)
        if not self.runner.simulated and read_text(Path(self.device.sys_path) / "diskseq") != self.device.diskseq:
            raise CheckError("Device instance changed before detach; no removal performed")
        # Clear inherited data descriptors only after all work and flushes completed.
        for fd in self.fds:
            self.runner.pass_fds.remove(fd)
            os.close(fd)
        self.fds = []
        self.pinned = {}
        if not self.runner.simulated:
            target = Path(detach_path(self.device))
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
        checkpoint_log(self.ui, self.device, self.runner)
        profile = self.policy.profile
        if profile == "inventory":
            return
        if self.config.job_check != "yes":
            raise JobNotReady("Work-order and intended-system checks are unconfirmed. Review the displayed procedure; interactive confirmation or --job-checked is required before any test.")
        if self.device.telemetry_limitations and not self.config.accept_optional_smart_gap:
            raise JobNotReady("The optional SMART telemetry gap needs your approval of the printed limitation. Use the interactive Start prompt or --accept-optional-smart-gap after review; no test started.")
        expect_identity(self.device, self.config)
        if not self.runner.simulated and os.geteuid() != 0:
            raise CheckError("Live qualification requires root; run it deliberately with appropriate privileges")
        if profile in ("metadata", "hdd", "ssd"):
            if not self.config.allow_destructive:
                raise CheckError("This procedure erases data: explicit --allow-destructive or interactive start authorization is required")
            if not self.runner.simulated and not self.config.audited and not (self.config.expect_serial or self.config.expect_id):
                raise CheckError("Argument-mode mutation requires --expect-serial or --expect-id matching this target")
        tools_needed = required_tools(self.device, self.config, profile)
        if self.config.remove != "none" and (self.config.remove != "scsi" or not self.config.hotplug_confirmed or not self.config.slot):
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
        obj = self.checked_smart()
        self.baseline_obj = obj
        running, _record, _summary = selftest_state(obj, self.device.protocol)
        if running:
            raise CheckError("An autonomous self-test is already running, even though this plan may omit self-tests")
        if running is None and self.device.selftest_supported is not False:
            raise CheckError("Cannot prove autonomous self-test idle; this plan cannot start a workload")
        if self.config.step and not sys.stdin.isatty():
            raise CheckError("--step requires an interactive terminal; no unattended pause can be answered")
        self.target()

    def execute(self):
        active_step = None
        stage_started = None
        try:
            self.preflight()
            for index, step in enumerate(self.plan, 1):
                active_step, stage_started = step, time.monotonic()
                checkpoint_log(self.ui, self.device, self.runner)
                self.ui.section("Step %s of %s - %s" % (index, len(self.plan), stage_description(step, self.device, self.config)))
                prior_limitations = len(self.outcome.limitations)
                if step.key in ("inventory", "baseline"):
                    self.present_smart(self.baseline_obj, "Initial SMART / health evidence")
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
                    self.required(discard_command(self.target()), timeout=self.config.timeout or 600)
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
                self.outcome.stage_results.append({"key": step.key, "title": stage_description(step, self.device, self.config),
                                                   "status": "LIMITED" if limited else "COMPLETE",
                                                   "elapsed": time.monotonic() - stage_started})
                active_step = None
                self.ui.say("Stage %s/%s %s." % (index, len(self.plan), "finished with a limitation" if limited else "complete"), "WARN" if limited else "PASS")
                checkpoint_log(self.ui, self.device, self.runner)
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
                self.outcome.verdict = "PASS — PROCEDURE COMPLETED"
        except JobNotReady as exc:
            self.outcome.verdict = "NOT STARTED / HOLD"
            self.outcome.failures.append(str(exc))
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
            if active_step is not None:
                self.outcome.stage_results.append({"key": active_step.key, "title": stage_description(active_step, self.device, self.config),
                                                   "status": "INTERRUPTED" if "INTERRUPTED" in self.outcome.verdict else "STOPPED",
                                                   "elapsed": time.monotonic() - stage_started})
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
        if hasattr(self.runner, "show_diagnostics"):
            self.runner.show_diagnostics()
        for problem in self.outcome.failures:
            self.ui.say(problem, "FAIL")
        if self.ui.output_failed or getattr(self.runner, "blocked_reason", ""):
            self.outcome.limitations.append("Further diagnostics stopped because the output/log or command supervision failed; no unrecorded commands were issued")
            return
        if self.config.recovery == "stop":
            self.outcome.limitations.append("Additional investigation disabled by --recovery stop; prior evidence and failure retained")
            return
        # One finite pass, not a retry loop. Preserve the first failure even when
        # a subsequent query succeeds. Recheck binding before each optional read.
        def recheck():
            current = self.probe.discover(self.device.path, verbose=False)
            if current.identity() != self.device.identity() or current.sg != self.device.sg:
                raise CheckError("Original target binding changed; replacement-device evidence is not attributed to this test")
            obj = getattr(self.probe, "last_smart", {})
            self.outcome.final_health = decode_health(obj)
            self.present_smart(obj, "Read-only investigation evidence")
            failures, warnings = compare_health(self.baseline, self.outcome.final_health)
            self.outcome.failures += failures
            self.outcome.warnings += warnings
            for argv in diagnostic_commands(self.device):
                current = self.probe.discover(self.device.path, verbose=False)
                if current.identity() != self.device.identity() or current.sg != self.device.sg:
                    raise CheckError("Target changed during investigation; no more queries are attributed to it")
                try:
                    self.optional(argv)
                except ReviewRequired as exc:
                    self.outcome.warnings.append(str(exc))
                    self.ui.say(str(exc), "WARN")
            self.kernel_evidence()
            self.outcome.diagnostic_notes.append("One bounded read-only investigation completed; its findings do not erase the original stopped stage")
        try:
            if self.config.recovery == "ask" and sys.stdin.isatty():
                self.ui.say("One read-only investigation is available. Previous failure remains; writes are never retried here.", "WARN")
                try:
                    action = self.ui.question("Recovery action", "stop", ("stop", "recheck"))
                except Back:
                    action = "stop"
                if action == "recheck":
                    recheck()
            elif self.config.recovery == "auto":
                self.ui.say("Automatic investigation: one bounded set of read-only health and protocol queries.")
                recheck()
            else:
                self.outcome.limitations.append("Read-only investigation needs an interactive choice with --recovery ask; no extra queries issued")
        except (CheckError, OSError, KeyboardInterrupt, Cancelled) as exc:
            self.outcome.limitations.append("Investigation incomplete: " + str(exc))
        if hasattr(self.runner, "show_diagnostics"):
            self.runner.show_diagnostics()
        self.ui.say("Disposition: preserve this record, inspect the recorded status/sense evidence, and re-audit before a new run. Partial destructive stages are never automatically resumed.", "WARN")

    def summary(self):
        self.ui.section("Test result")
        self.ui.say("FINAL CONCLUSION — " + self.outcome.verdict, "PASS" if self.outcome.verdict.startswith("PASS") else "WARN")
        self.ui.field("Device", self.device.path + (" | SYNTHETIC SIMULATION" if self.runner.simulated else ""))
        self.ui.field("Model", self.device.model)
        self.ui.field("Serial", self.device.serial)
        self.ui.field("Procedure", plan_name(self.policy.profile, self.device))
        self.ui.field("Self-tests", {"both": "Short and long requested; see stage results below", "short": "Short requested; long not selected", "long": "Long requested; short not selected", "none": "None selected; internal-test coverage is not established"}[self.config.self_test])
        complete_read = self.outcome.read_bytes == self.device.size and self.device.size > 0
        self.ui.field("Full read", "COMPLETE — " + size_text(self.outcome.read_bytes) if complete_read else
                      "%s of %s bytes confirmed" % (format(self.outcome.read_bytes, ","), format(self.device.size, ",")))
        self.ui.field("Payload written", size_text(self.outcome.written_bytes))
        self.ui.field("Compared", size_text(self.outcome.compared_bytes))
        self.ui.field("Elapsed", "%.2f seconds" % (time.monotonic() - self.started))
        # Exact compact counters are retained as stable audit text as well as
        # the readable fields above; metadata writes are outside payload totals.
        self.ui.say("Confirmed completed bytes ONLY: full-range read=%s / %s; payload written=%s; compared=%s; elapsed=%.2fs" %
                    (self.outcome.read_bytes, self.device.size, self.outcome.written_bytes,
                     self.outcome.compared_bytes, time.monotonic() - self.started))
        self.ui.section("Stages and coverage")
        by_key = {item["key"]: item for item in self.outcome.stage_results}
        for number, step in enumerate(self.plan, 1):
            row = by_key.get(step.key)
            title = "" if self.ui.output in ("readable", "compact") else stage_description(step, self.device, self.config)
            self.ui.text("%2d. %-11s %s%s" % (number, row["status"] if row else "NOT RUN", title,
                                                " (%.2fs)" % row["elapsed"] if row else ""))
        self.ui.field("Final state", self.outcome.final_state)
        if self.outcome.final_health and self.ui.output not in ("readable", "compact"):
            self.ui.section("Health: before → after")
            labels = (("passed", "Overall health"), ("temperature", "Temperature C"), ("critical_warning", "Critical warning"),
                      ("media_errors", "Media errors"), ("num_err_log_entries", "Error log entries"),
                      ("percentage_used", "Wear used %"), ("available_spare", "Spare %"), ("scsi_grown_defect_list", "Grown defects"))
            for key, label in labels:
                if key in self.baseline or key in self.outcome.final_health:
                    self.ui.field(label, "%s → %s" % (self.baseline.get(key, "unavailable"), self.outcome.final_health.get(key, "unavailable")))
            for key in sorted(set(self.baseline.get("attributes", {})) | set(self.outcome.final_health.get("attributes", {}))):
                self.ui.field("ATA attr " + key, "%s → %s" % (self.baseline.get("attributes", {}).get(key, "unavailable"), self.outcome.final_health.get("attributes", {}).get(key, "unavailable")))
        if self.outcome.partial_io_unknown:
            self.ui.say("Incomplete stages may have transferred additional partial bytes not included in confirmed totals. Metadata writes are not counted as payload bytes.", "WARN")
        for category, items in (("Failure", self.outcome.failures), ("Warning", self.outcome.warnings),
                                ("Limitation", self.outcome.limitations)):
            for item in dict.fromkeys(items):
                self.ui.say(category + ": " + item, "WARN")
        for note in dict.fromkeys(self.outcome.diagnostic_notes):
            self.ui.text("Diagnostic note: " + note)
        if complete_read and not self.outcome.failures and not self.outcome.warnings and self.outcome.limitations:
            self.ui.text("The reported host coverage completed. Missing or unsupported checks limit qualification; they do not, by themselves, demonstrate a media fault.")
        if not self.outcome.verdict.startswith("PASS"):
            unsupported_only = bool(complete_read and self.outcome.limitations and not self.outcome.failures and not self.outcome.warnings and
                                    all("self-test" in item and "explicitly unsupported" in item for item in self.outcome.limitations))
            self.ui.field("Next action", "Confirm whether the work order accepts the completed host checks without internal self-tests. Repeating this run will not add an unsupported capability; use an approved alternative test environment if that coverage is required." if unsupported_only else
                          "Review the specific limitations/failures above against the work order. Resolve access/tool/path issues and re-audit before further testing; a later healthy snapshot does not cancel an incomplete or failed stage.")
        if self.policy.profile != "inventory":
            self.ui.say("Work-order checks: %s. Final company disposition and required records remain the operator's responsibility." %
                        ("confirmed by operator" if self.config.job_check == "yes" else "unconfirmed"))
        log = getattr(self.ui, "log", None)
        self.ui.field("Evidence", ("Log: %s | detail %s%s" % (log.path, log.level, " | FAILED — incomplete evidence" if self.ui.log_failed or log.failed else " | final sync pending"))
                      if log is not None and log.active else "File logging off. Save the terminal buffer if required.")
        self.ui.text("This conclusion applies only to the reported steps and confirmed coverage. A log is evidence, not a resume checkpoint.")


def execute(device, config, runner, probe, ui=None):
    return Execution(device, config, runner, probe, ui).execute()


SCENARIOS = {
    "sata-hdd": "512e ATA/SATA HDD; metadata, sample, whole-zero and compare",
    "sas-hdd": "512-byte native SCSI/SAS HDD; native SCSI diagnostics and tests",
    "sata-ssd": "512e SATA SSD; front/tail compare samples and full read",
    "nvme-ssd": "512-byte NVMe namespace, explicit controller/NSID",
    "nvme-4kn": "4096-byte NVMe namespace with exact final-sector coverage",
    "nvme-legacy-dell": "Synthetic Intel-model/Dell-label NVMe SSD; blank vendor, explicit unsupported self-tests",
    "nvme-permission-denied": "Synthetic transcript-shaped NVMe access failure; stop before workload setup",
    "hpe-hdd": "Known HPE OEM model MM2000JEFRC; metadata-only override",
    "emc-520": "EMC/DGC 520-byte generic SCSI endpoint; inventory only",
    "sun-disk": "Embedded SUN OEM model marker; inventory only",
    "usb-limited": "USB bridge with unavailable passthrough; inventory only",
    "medium-error": "Medium error during full-range read/compare; stop and diagnose",
    "crc-error": "ATA interface CRC count increases; review instead of clean PASS",
    "unsupported-selftest": "Drive explicitly lacks self-tests; limited result",
    "identity-change": "Target instance changes after workload; binding invalidated",
    "discard-error": "Optional SSD discard fails after read; explicit failed stage",
    "cancel": "Interrupted full read/comparison; incomplete, no automatic mutation retry",
}


def simulated_device(scenario):
    if scenario not in SCENARIOS:
        raise CheckError("Unknown synthetic scenario: " + scenario)
    nvme = scenario in ("nvme-ssd", "nvme-4kn", "nvme-legacy-dell", "nvme-permission-denied")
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
    if scenario in ("nvme-legacy-dell", "nvme-permission-denied"):
        dev.vendor, dev.model, dev.serial = "", "INTEL MOCK NVME SSD", "MOCK-DELL-NVME-0001"
        dev.size, dev.logical, dev.physical = 2000000000000, 512, 512
        dev.selftest_supported = False
        dev.selftest_source = "Synthetic identity-matched OACS=0x0006, bit 4=0"
    if scenario == "nvme-permission-denied":
        dev.selftest_supported = None
        dev.selftest_source = "Unknown: controller access denied in this fixture"
        dev.reasons += ["Cannot inspect a visible process mount namespace",
                        "Current health assessment is unavailable or malformed",
                        "One or more health/identity commands failed; inspect before active qualification"]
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
        if self.scenario == "nvme-permission-denied":
            message = "Read NVMe SMART/Health Information failed: NVME_IOCTL_ADMIN_CMD: Permission denied"
            return {"smartctl": {"output": lines[:8] + [message],
                                "messages": [{"string": message, "severity": "error"}]},
                    "model_name": dev.model, "serial_number": dev.serial}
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
            obj["nvme_optional_admin_commands"] = {"self_test": dev.selftest_supported}
            obj["nvme_smart_health_information_log"] = {"critical_warning": 0, "media_errors": 0,
                                                        "num_err_log_entries": 0, "percentage_used": 1,
                                                        "available_spare": 100}
            obj["nvme_self_test_log"] = {"current_self_test_operation": {"value": self.selftest_kind if active else 0},
                                          "current_self_test_completion_percent": 10 if active else 0,
                                          "table": [{"self_test_result": {"value": 0, "string": "Completed without error"},
                                                     "self_test_code": {"value": self.selftest_kind},
                                                     "power_on_hours": 1000 + self.selftest_sequence}]}
            if dev.selftest_supported is False:
                obj.pop("nvme_self_test_log")
            lines += ["Critical Warning: 0x00", "Available Spare: 100%", "Percentage Used: 1%",
                      "Media and Data Integrity Errors: 0", "Error Information Log Entries: 0"]
        lines.append("Self-test %s; newest completed result sequence %s" %
                     ("in progress" if active else "idle", self.selftest_sequence))
        return obj

    def run(self, argv, timeout=0, display=True, announce=True):
        if getattr(self, "blocked_reason", "") or self.ui.output_failed:
            raise CheckError("Synthetic commands disabled after audit/supervision failure")
        display = self.display_native(argv, display)
        announce = announce or self.audit_output in ("debug", "full")
        argv = [str(x) for x in argv]
        self.history.append(list(argv))
        if announce:
            self.ui.say("CMD [SYNTHETIC] " + shlex.join(argv), "STEP")
        else:
            self.ui.record(self.ui._stamp() + " CMD [SYNTHETIC] " + shlex.join(argv) + "\n", "debug")
        name = Path(argv[0]).name
        result = CommandResult(argv, 0, elapsed=0.001)
        opts = {part.split("=", 1)[0].lstrip("-"): part.split("=", 1)[1] for part in argv[1:] if "=" in part}
        if name == "smartctl" and "--json=o" in argv:
            if self.scenario in ("usb-limited", "nvme-permission-denied"):
                result.returncode = 4
            obj = self.telemetry()
            obj.setdefault("smartctl", {})["exit_status"] = result.returncode
            result.stdout = json.dumps(obj, indent=2) + "\n"
        elif name == "sg_requests":
            # Native-shaped data-in fixture, not a private preauthorized witness.
            data = [0x70, 0, 2 if self.selftest_active else 0, 0, 0, 0, 0, 10, 0, 0, 0, 0,
                    4 if self.selftest_active else 0, 9 if self.selftest_active else 0, 0, 0, 0, 0]
            result.stdout = " 00     " + " ".join("%02x" % value for value in data[:16]) + "\n 10     00 00\n"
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
            if self.scenario == "cancel" and not sample:
                result.returncode, result.interrupted = -2, True
                result.stderr = "[SYNTHETIC] SIGINT delivered during full-disk comparison; child actually exited before ownership release.\n"
                length = length // (4 * self.device.logical) * self.device.logical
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
        machine = any(x.startswith("--json") or x == "--output-format=json" for x in argv)
        for stream, text in (("stdout", result.stdout), ("stderr", result.stderr)):
            if text:
                self.ui.log_native("\n--- " + stream + " [SYNTHETIC] ---\n", machine=machine)
                self.ui.log_native(text, machine=machine, stream=stream)
                if display:
                    self.ui.raw(text, log=False)
        self.report_suppressed_error(result, display)
        if name == "dd":
            self.ui.transfer(amount, size, 10.0, label="Transfer [SYNTHETIC]", final=True)
            if not display and self.ui.show_native:
                self.ui.raw(result.stderr, log=False)
        if announce:
            self.ui.say("EXIT [SYNTHETIC] status=%s elapsed=%.3fs%s" %
                        (result.returncode, result.elapsed, " interrupted" if result.interrupted else ""),
                        "INFO" if result.returncode == 0 else "WARN")
        else:
            self.ui.record(self.ui._stamp() + " EXIT [SYNTHETIC] status=%s elapsed=%.3fs\n" % (result.returncode, result.elapsed), "debug")
        return result


class SimProbe(Probe):
    """In-memory synthetic topology; live Probe is independently tested with sysfs fixtures."""
    def discover(self, reference, verbose=True):
        with self.ui.inspection():
            return self._discover(reference, verbose=verbose)

    def _discover(self, reference, verbose=True):
        if reference and reference not in (self.runner.device.path, Path(self.runner.device.path).name):
            raise CheckError("Simulation accepts only its fixture device reference: " + self.runner.device.path)
        current = copy.deepcopy(self.runner.device)
        obj, _issues = self.smart(current, announce=verbose)
        current.health = decode_health(obj)
        current.selftest_active = selftest_state(obj, current.protocol)[0]
        if verbose:
            self.ui.say("SYNTHETIC topology: %s, diskseq=%s, children=%s, no mounts/holders/process users" %
                        (current.path, current.diskseq, len(current.children)))
        return current

    def revalidate(self, expected):
        with self.ui.inspection():
            return self._revalidate(expected)

    def _revalidate(self, expected):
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


def parse_selftest_timeout(value):
    return 0.0 if isinstance(value, str) and value.strip().lower() == "auto" else finite_number(value, False)


def argument_parser():
    parser = argparse.ArgumentParser(description="One automatic Linux disk-testing procedure with integrated workshop rules. Python 3.8+; optional independent evidence logging.", allow_abbrev=False,
                                     epilog="No arguments starts the audited wizard. Logging is opt-in; logs are not resume checkpoints. --simulate uses no hardware commands.")
    parser.add_argument("device_ref", nargs="?", help="Exact /dev reference or kernel name, e.g. sda or nvme0n1; never guessed")
    parser.add_argument("--device", default="", help="Same as positional device; do not provide both")
    parser.add_argument("--brand", default="", help="Audited physical-label/OEM brand; can strengthen restrictions, never remove measured restrictions")
    parser.add_argument("--job-checked", dest="job_check", action="store_const", const="yes", default="unknown",
                        help="Confirm reviewed QO/instructions, part/carrier match, permitted local intended-system testing, and that the displayed coverage meets the order; this does not authorize erasing data")
    parser.add_argument("--intended-system", dest="platform", default="generic-linux", help="Optional known required-system restriction (see --list-systems). The default only proposes a local procedure; --job-checked or interactive confirmation must establish that it is appropriate")
    parser.add_argument("--order-ref", default="", help="Operator-audited Quality Order reference")
    parser.add_argument("--part-number", default="", help="Physical/carrier part number checked against QO and any compatibility matrix")
    parser.add_argument("--target-system", default="", help="Optional recorded intended-system name. Exact catalog names/IDs add restrictions; unclassified text holds local testing. Never a remote connection target")
    for setting in ("order-reviewed", "part-match", "system-match", "full-write-required"):
        parser.add_argument("--" + setting, choices=("unknown", "yes", "no"), default="unknown", help="Operator attestation; not automatically measured or inferred")
    parser.add_argument("--policy-file", default="", help="Explicit trusted UTF-8 JSON restrictions/manual routes; no executable actions or safety bypass")
    parser.add_argument("--list-systems", action="store_true", help="Show known required test systems without touching a device; not a procedure selector")
    parser.add_argument("--check-policy", action="store_true", help="Validate the selected policy file and print its digest; no device access")
    for name in ("serial", "id", "model", "vendor", "firmware", "protocol", "transport", "media"):
        parser.add_argument("--expect-" + name, default="", help="Required exact observed %s; mismatch holds" % name)
    parser.add_argument("--expect-rpm", type=int, default=None, help="Exact measured RPM; 0 for an SSD")
    parser.add_argument("--expect-logical", type=int, default=None, help="Exact logical sector bytes")
    parser.add_argument("--expect-physical", type=int, default=None, help="Exact physical sector bytes")
    parser.add_argument("--expect-size", type=parse_size, default=None, help="Exact exposed capacity in bytes")
    parser.add_argument("--allow-destructive", action="store_true", help="Authorize the displayed procedure's metadata/payload changes after identity and work-order gates")
    parser.add_argument("--yes", action="store_true", help="Accept the printed plan; never bypasses eligibility/identity gates")
    parser.add_argument("--accept-optional-smart-gap", action="store_true", help="Approve only a source-recognized optional SMART incompatibility after independent core evidence succeeds; never ignores identity/health/checksum errors; final result remains limited")
    parser.add_argument("--plan-only", action="store_true", help="Print plan and stop; discovery is read-only")
    parser.add_argument("--interactive", action="store_true", help="Review the drive, automatically derived procedure and work-order checks before starting")
    parser.add_argument("--advanced", action="store_true", help="Open optional settings during the wizard")
    parser.add_argument("--self-test", choices=("none", "short", "long", "both"), default="both", help="Default both: supported short test before workload and long test after; unavailable tests limit qualification")
    parser.add_argument("--sample-bytes", type=parse_size, default=GIB, help="Maximum front/tail sample size, default 1GiB")
    parser.add_argument("--scratch-bytes", type=parse_size, default=GIB, help="Maximum temporary partition size, default 1GiB")
    parser.add_argument("--discard", action="store_true", help="Optional final discard after an eligible SSD test; never HP/HPE")
    parser.add_argument("--remove", choices=("none", "scsi"), default="none", help="Optional OS detach of mapped local SCSI target only")
    parser.add_argument("--hotplug-confirmed", action="store_true", help="Operator independently verified this exact slot supports live physical removal")
    parser.add_argument("--slot", default="", help="Physical slot/bay recorded for optional removal")
    parser.add_argument("--timeout", type=finite_number, default=0.0, help="Per-workload soft deadline seconds, 0=no deadline; child exit is still awaited")
    parser.add_argument("--selftest-timeout", type=parse_selftest_timeout, default=0.0, metavar="auto|SECONDS",
                        help="Default auto: device estimate +50%% +30 min, minimum 4 h / maximum 7 days; no estimate uses 4 h. Explicit seconds are never extended. Expiry is incomplete, not media failure")
    parser.add_argument("--poll-seconds", type=lambda x: finite_number(x, False), default=30.0)
    parser.add_argument("--heartbeat", type=lambda x: finite_number(x, False), default=15.0)
    parser.add_argument("--max-temperature", type=lambda x: finite_number(x, False), default=None,
                        help="Temperature gate before operations and at self-test polls, not continuous protection; Celsius, no invented universal limit")
    parser.add_argument("--step", action="store_true", help="Interactive pause after each completed stage: continue/wait/stop")
    parser.add_argument("--recovery", choices=("auto", "ask", "stop"), default="auto", help="Default auto: one bounded read-only investigation after a failure; never repair, reset or write retry")
    parser.add_argument("--color", choices=("auto", "always", "never"), default="auto")
    parser.add_argument("--output", dest="audit_output", choices=("readable", "normal", "native", "debug"), default="normal",
                        help="normal (default): native SMART at key stages and test results; readable: summaries; native: all human diagnostics; debug: raw JSON/repeated probes")
    parser.add_argument("--progress", choices=("auto", "plain"), default="auto", help="auto updates one row on capable terminals; plain appends periodic progress lines")
    log_group = parser.add_mutually_exclusive_group()
    log_group.add_argument("--log", dest="log_path", nargs="?", const="", default=None, metavar="PATH", help="Enable a new evidence log; optional path, otherwise BRAND_MODEL_SERIAL.log.txt")
    log_group.add_argument("--no-log", action="store_true", help="Disable file logging without asking in the wizard")
    parser.add_argument("--log-level", choices=LOG_LEVELS, default="debug", help="Independent log detail, default debug (highest); normal and native are equivalent human-output log levels")
    parser.add_argument("--audit-output", dest="legacy_output", choices=("full", "compact"), default=None,
                        help="Compatibility alias: compact=readable, full=debug")
    parser.add_argument("--simulate", choices=tuple(SCENARIOS), default="", help="Use a synthetic in-memory backend; no real command or device access")
    parser.add_argument("--list-scenarios", action="store_true")
    parser.add_argument("--version", action="version", version="disktest " + VERSION)
    return parser


def validate_config(config, device=None):
    if config.audit_output not in ("readable", "normal", "native", "debug", "full", "compact"):
        raise CheckError("Unknown display detail")
    if config.progress not in ("auto", "plain") or config.log_level not in LOG_LEVELS or config.recovery not in ("auto", "ask", "stop"):
        raise CheckError("Unknown progress, log or investigation setting")
    if config.no_log and config.log_path is not None:
        raise CheckError("Choose --log or --no-log, never both")
    if config.job_check not in ("unknown", "yes", "no"):
        raise CheckError("Work-order confirmation must be unknown, yes or no")
    if config.profile not in ("auto",) + PROFILES:
        raise CheckError("Unknown internal executor scope")
    if config.platform not in platform_catalog(config):
        raise CheckError("Unknown intended system; use --list-systems before selecting a device")
    for name in ("order_reviewed", "part_match", "system_match", "full_write_required"):
        if getattr(config, name) not in ("unknown", "yes", "no"):
            raise CheckError(name + " must be unknown, yes or no")
    for name in ("order_ref", "part_number", "target_system", "brand"):
        value = getattr(config, name)
        if not isinstance(value, str) or len(value) > 2000 or any(ord(c) < 32 or ord(c) == 127 for c in value):
            raise CheckError(name + " must be bounded text without control characters")
    for name in ("timeout", "selftest_timeout", "poll_seconds", "heartbeat"):
        finite_number(getattr(config, name), name in ("timeout", "selftest_timeout"))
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
    """Confirm physical facts; measured media determines the procedure."""
    previous_scope = job_scope(config)
    previous_identity = (config.expect_id, config.expect_serial, config.expect_model)
    previously_audited = config.audited
    if ui.question("Does this model and serial match your drive", "yes", ("yes", "no"),
                   hint="Check the serial against the physical drive. Choose no/back to select a different device.") == "no":
        raise Back()
    for attr, setting in (("serial", "expect_serial"), ("model", "expect_model"), ("vendor", "expect_vendor"),
                          ("firmware", "expect_firmware"), ("protocol", "expect_protocol"), ("transport", "expect_transport"),
                          ("media", "expect_media"), ("rpm", "expect_rpm"), ("logical", "expect_logical"),
                          ("physical", "expect_physical"), ("size", "expect_size")):
        setattr(config, setting, getattr(device, attr))
    config.expect_id = device.unique_id()
    config.brand = ui.question("Brand/OEM on the physical label", config.brand or suggested_brand(device),
        hint="Enter the carrier/label brand, e.g. Dell, HP/HPE, EMC or Sun. An Intel model sold by Dell can correctly have Dell here. This does not alter measured hardware identity.",
        validator=lambda x: x if x and len(x) <= 2000 and not any(ord(c) < 32 for c in x) else (_ for _ in ()).throw(CheckError("Enter a label brand or unknown")))
    config.profile = "auto"
    if job_scope(config) != previous_scope or (previously_audited and previous_identity !=
                                              (config.expect_id, config.expect_serial, config.expect_model)):
        config.job_check = "unknown"
        config.allow_destructive = False
    if getattr(config, "advanced", False):
        config = settings_menu(config, device, ui)
    config.audited, config.interactive = True, True
    expect_identity(device, config)
    validate_config(config, device)
    return config


def unused_log_name(path):
    """Suggest a name; O_EXCL at open remains the actual collision guard."""
    path = os.path.abspath(os.path.expanduser(str(path)))
    if not os.path.lexists(path):
        return path
    base = path[:-8] if path.endswith(".log.txt") else path
    for number in range(2, 10002):
        candidate = base + "_" + str(number) + ".log.txt"
        if not os.path.lexists(candidate):
            return candidate
    raise CheckError("Too many existing log names; choose an explicit new destination")


def configure_logging(config, device, ui, runner):
    log = getattr(ui, "log", None)
    if log is None:
        raise CheckError("Evidence logger was not initialized")
    if config.log_setup_done:
        checkpoint_log(ui, device, runner)
        return
    log.level = config.log_level
    enabled = config.log_path is not None and not config.no_log
    if config.interactive and not config.no_log and config.log_path is None:
        enabled = ui.question("Save a log file", "no", ("yes", "no"),
                              hint="Optional. The screen stays at %s detail; an enabled log defaults to debug detail, including commands and machine evidence." % config.audit_output) == "yes"
    if not enabled:
        log.discard()
        config.log_setup_done = True
        ui.text("File logging off. The terminal buffer remains available to save.")
        return
    default_name = suggested_log_name(config.brand or suggested_brand(device), device.model, device.serial)
    suggested = config.log_path or unused_log_name(default_name)
    explicit_path = bool(config.log_path)
    while True:
        destination = ui.question("Log destination", suggested,
                                  hint="A new private UTF-8 file is required; existing files are never overwritten. Choose storage outside the disk being tested.") if config.interactive else suggested
        destination = os.path.abspath(os.path.expanduser(destination))
        try:
            parent = os.stat(str(Path(destination).parent), follow_symlinks=False)
            owner = verified_log_owner(parent)
            checked_mount = {}
            def guard(fd, opened_parent):
                if (opened_parent.st_dev, opened_parent.st_ino) != (parent.st_dev, parent.st_ino):
                    raise CheckError("Log parent directory changed during selection")
                checked_mount.update(log_directory_guard(fd, opened_parent, device, simulated=runner.simulated))
                return True
            log.open(destination, directory_guard=guard, owner=owner)
            config.log_path, config.log_setup_done = log.path, True
            ui.field("Log", log.path)
            ui.field("Log detail", log.level + " (independent of the display)")
            if checked_mount.get("volatile"):
                ui.say("The log is on %s memory storage. Copy it to persistent storage before shutdown; this file is not durable across reboot." % checked_mount["fstype"], "WARN")
            return
        except (Cancelled, KeyboardInterrupt):
            raise
        except (CheckError, OSError, ValueError) as exc:
            if log.failed or log.active or log.prelude_truncated:
                ui.log_failed = ui.output_failed = True
                raise CheckError("Requested evidence log could not be established: " + str(exc)) from exc
            if not config.interactive:
                # A raced automatically suggested name can be tried again;
                # an explicitly requested path is never silently changed.
                if not explicit_path and os.path.lexists(destination):
                    suggested = unused_log_name(default_name)
                    explicit_path = True  # one collision recovery, never a loop
                    continue
                raise CheckError(str(exc)) from exc
            ui.say(str(exc), "WARN")
            suggested = unused_log_name(destination) if os.path.lexists(destination) else destination
            ui.text("Enter another destination, or type back to choose the device again. No test has started.")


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


def _run_main(argv=None, ui=None):
    arguments = list(sys.argv[1:] if argv is None else argv)
    parser = argument_parser()
    removed = {
        "--profile": "There is one procedure. Its steps are derived from the drive; omit --profile.",
        "--context": "Company rules apply on every run. Omit --context; there is no technical/company choice.",
        "--platform": "Use --intended-system only to record a known required test system; ordinary use needs no system selector.",
        "--list-platforms": "Use --list-systems to inspect known required test environments.",
    }
    for argument in arguments:
        option = argument.split("=", 1)[0]
        if option in removed:
            parser.exit(2, "disktest: " + removed[option] + "\nNo device was accessed.\n")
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
    list_systems = values.pop("list_systems")
    check_policy = values.pop("check_policy")
    legacy = values.pop("legacy_output")
    if legacy is not None:
        if any(x == "--output" or x.startswith("--output=") for x in arguments):
            parser.error("Use --output or the legacy --audit-output alias, not both")
        values["audit_output"] = "debug" if legacy == "full" else "readable"
    config = Config(**values)
    config.interactive = config.interactive or config.advanced or not arguments or (not config.device and not config.simulate) or (sys.stdin.isatty() and not config.yes and not config.plan_only)
    if ui is None:
        raise CheckError("Internal UI/log context is missing")
    ui.color_mode, ui.output, ui.progress_mode = config.color, config.audit_output, config.progress
    ui.log.level = config.log_level
    original_expected = {f.name: getattr(config, f.name) for f in dataclasses.fields(config) if f.name.startswith("expect_")}
    original_brand = config.brand
    try:
        if config.policy_file:
            config.policy_data, config.policy_digest, config.policy_file = read_policy_file(config.policy_file)
        if list_systems:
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
        if config.policy_file:
            announce_policy_snapshot(config, ui)
    except (CheckError, OSError, ValueError, argparse.ArgumentTypeError) as exc:
        ui.say("FINAL CONCLUSION - CONFIGURATION HOLD: " + str(exc), "FAIL")
        ui.say("Configuration validation failed before any device command.")
        return 2
    ui.section("DISKTEST %s | %s" % (VERSION, "SIMULATION - no real device access" if config.simulate else "Local Linux workshop"))
    ui.text(datetime.datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S %Z"))
    ui.text("Display: %s. Progress: %s. File logging is optional and selected separately." % (config.audit_output, config.progress))
    if not config.simulate and os.geteuid() != 0:
        ui.section("NOT READY - administrator access is required")
        ui.text("This invocation is not running as root. Disk identity, health and in-use checks require privileged access. No disk command was run.")
        ui.text("Start again with:")
        ui.raw("  " + shlex.join(["sudo", "python3", str(Path(__file__).resolve())] + arguments) + "\n")
        ui.text("FINAL CONCLUSION - NOT STARTED. This is an access issue, not evidence of a faulty disk.")
        return 2
    runner = SimRunner(config.simulate, ui, config.heartbeat) if config.simulate else Runner(ui, config.heartbeat)
    probe = SimProbe(runner, ui) if config.simulate else Probe(runner, ui)
    runner.audit_output = config.audit_output
    if config.simulate:
        ui.text("SYNTHETIC: " + SCENARIOS[config.simulate])
        config.device = config.device or runner.device.path
    try:
        while True:
            try:
                if config.interactive or not config.device:
                    config.device = ui.question("Device (for example sda or nvme0n1)", config.device,
                        validator=lambda text: text if text else (_ for _ in ()).throw(CheckError("Enter an exact device name; the program never guesses a namespace")))
                validate_config(config)
                ui.say("Checking identity, sector format, health and whether the drive is in use...")
                device = probe.discover(config.device, verbose=True)
                config.device = device.path
                print_device_card(device, ui)
                if device.telemetry_limitations and hasattr(runner, "show_diagnostics"):
                    runner.show_diagnostics()
                    source = getattr(probe, "last_smart", {}).get("_disktest_smart_argv")
                    if isinstance(source, list) and source and all(isinstance(arg, str) for arg in source):
                        ui.text("Verified core evidence from this completed read-only query:")
                        ui.raw("  $ " + shlex.join(source) + "\n")
                expect_identity(device, config)
                # An access/ownership/evidence failure is useful immediately; do
                # not ask dozens of unrelated setup questions before revealing it.
                if config.interactive and (device.reasons or device.selftest_active is True):
                    if config.log_path is not None:
                        configure_logging(config, device, ui, runner)
                    else:
                        ui.log.discard()
                        config.log_setup_done = True
                    initial_policy = derive_policy(device, dataclasses.replace(config, profile="inventory", discard=False, remove="none"))
                    show_blocked(device, config, initial_policy, ui, probe)
                    ui.text("Resolve the specific conflict above, then start again. An unresolved identity or diagnostic result is a hold, not a completed disk test or a media-failure verdict.")
                    ui.text("FINAL CONCLUSION - NOT STARTED / HOLD")
                    return 2
                if config.interactive:
                    config = audit_settings(config, device, probe, ui)
                validate_config(config, device)
                expect_identity(device, config)
                configure_logging(config, device, ui, runner)
                while True:
                    snapshot_tool_availability(config, device, runner)
                    policy = derive_policy(device, config)
                    plan = build_plan(device, config, policy)
                    if policy.profile == "inventory":
                        show_blocked(device, config, policy, ui, probe)
                    print_plan(device, config, policy, plan, ui, commands=config.plan_only)
                    if config.plan_only:
                        ui.say("PLAN ONLY: no test, self-test, metadata change, write, discard or removal was executed.")
                        return 0
                    if policy.profile != "inventory" and config.job_check != "yes":
                        if config.yes or (not sys.stdin.isatty() and not config.interactive):
                            raise JobNotReady("Work-order checks are not confirmed. Review --plan-only; use --job-checked only after checking the order, physical part, intended system and required coverage. No test started.")
                        if not audit_job(config, device, policy, ui):
                            return 2
                    if config.yes:
                        break
                    if not sys.stdin.isatty() and not config.interactive:
                        raise CheckError("No interactive terminal for plan approval. Inspect --plan-only, then use --yes with all required authorization/identity options.")
                    while True:
                        approval = "Collect the diagnostic information above" if policy.profile == "inventory" else "Start this procedure"
                        if policy.profile != "inventory" and device.telemetry_limitations:
                            approval = "Start this procedure with the stated SMART limitation"
                        action = ui.question(approval, "no", ("yes", "no", "commands", "settings", "back"),
                            help_text="yes starts only the plan above; no exits; commands shows the exact planned commands; settings changes optional tests/output; " +
                            ("back ends this logged invocation so a different device can get its own safely located log. " if ui.log.active else "back selects the device again. ") +
                            "Existing data is erased only for the stated destructive plan.")
                        if action == "no":
                            ui.text("Declined. No qualification stage executed.")
                            return 130
                        if action == "commands":
                            print_command_detail(device, config, policy, plan, ui)
                            continue
                        if action == "settings":
                            config = settings_menu(config, device, ui)
                            runner.heartbeat, runner.audit_output = config.heartbeat, config.audit_output
                            break
                        # A deliberate yes to the displayed destructive plan is
                        # the interactive authorization; --yes alone is not.
                        if config.audited and policy.profile in ("metadata", "hdd", "ssd"):
                            config.allow_destructive = True
                        if device.telemetry_limitations and policy.profile != "inventory":
                            config.accept_optional_smart_gap = True
                        break
                    if action != "settings":
                        break
                runner.heartbeat = config.heartbeat
                runner.audit_output = config.audit_output
                ui.output = config.audit_output
                return outcome_exit(execute(device, config, runner, probe, ui))
            except Back:
                if ui.log.active:
                    ui.text("Device reselection requested. This log belongs to the drive already reviewed, so this invocation ends here. Start disktest again to select another device and its log destination; no commands will be issued for a new target in this log.")
                    ui.say("FINAL CONCLUSION — NOT STARTED / DEVICE RESELECTION", "WARN")
                    return 130
                ui.text("Back to device selection. The selected drive will be checked again.")
                config.interactive, config.yes, config.audited = True, False, False
                config.allow_destructive = False
                config.accept_optional_smart_gap = False
                config.job_check = "unknown"
                config.profile = "auto"
                config.brand = original_brand
                for name, value in original_expected.items():
                    setattr(config, name, value)
                continue
            except Cancelled:
                raise
            except (CheckError, argparse.ArgumentTypeError) as exc:
                if config.interactive and not ui.output_failed and not ui.log.failed and not ui.log.active:
                    ui.say(human_error(str(exc)), "FAIL")
                    action = ui.question("Select the device again or stop", "stop", ("retry", "stop"))
                    if action == "retry":
                        config.job_check, config.audited, config.allow_destructive = "unknown", False, False
                        config.brand = original_brand
                        for name, value in original_expected.items():
                            setattr(config, name, value)
                        continue
                raise
    except (Cancelled, KeyboardInterrupt) as exc:
        ui.say("FINAL CONCLUSION - INCOMPLETE / INTERRUPTED: " + (str(exc) or "Operator interruption"), "WARN")
        return 130
    except (CheckError, OSError, ValueError, argparse.ArgumentTypeError) as exc:
        ui.say("FINAL CONCLUSION - NOT STARTED / HOLD: " + human_error(str(exc)), "FAIL")
        ui.say("No later workload is authorized. Discovery evidence is not a drive qualification result.")
        return 2


def _main(argv=None):
    """One log lifetime for setup, Back/reselection, execution and conclusion."""
    log = EvidenceLog()
    ui = UI(log=log)
    code = 2
    try:
        code = _run_main(argv, ui)
    finally:
        failed = False
        try:
            ui.finish_progress()
        except (CheckError, OSError, ValueError) as exc:
            failed = True
            ui._fallback("PROGRESS FINALIZATION FAILED: " + str(exc) + "\n")
        try:
            log.close()  # Always release the file, even if terminal output failed.
        except (CheckError, OSError, ValueError) as exc:
            failed = True
            ui._fallback("LOG FINALIZATION FAILED: " + str(exc) + "\n")
        failed = failed or log.failed or ui.log_failed or ui.output_failed
        ui.log = None  # A closed log cannot accept a claim about its own sync.
        if failed:
            code = 2
            ui._fallback("FINAL CONCLUSION — HOLD / AUDIT FAILURE. The requested record or display could not be completed; retain any partial log and the earlier stage results.\n")
        elif log.closed_cleanly:
            ui.say("Log saved and synchronized: " + log.path)
    return code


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
