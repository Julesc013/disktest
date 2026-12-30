#!/usr/bin/env python3
"""Preview or install independent DiskTest and Adaptive LSBLK products.

Local packages are the default. No startup updater, implicit elevation or
unselected product changes are performed. Use --apply after reviewing actions.
"""
import argparse
import ast
import contextlib
from dataclasses import dataclass
import fcntl
import hashlib
import json
import io
import math
import os
import re
from pathlib import Path, PurePosixPath
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import uuid
import urllib.error
import urllib.request
import zipfile


SCHEMA = 1
PRODUCTS = ("disktest", "lsblk-auto")
STORAGE_SCOPES = ("user", "system", "portable", "custom")
COMPANION_SHA256 = "7f82119bb3205ba2aec1347e3e357f8c99d2eae5e7a885449b75d1fc0a32c367"
COMPANION_RUNTIME_SHA256 = "7353784acbc85ce30788566a76e894ba18839371aa3825c3ba74110a260803ad"
MAX_FILE = 64 * 1024 * 1024
# Source ZIPs include verified current documentation and captures; ordinary
# file reads, individual members, companion bytes and ownership records retain
# their independent lower limits. The explicitly selected complete stored ZIP
# shares the 128 MiB aggregate ceiling; keep independent expansion/member bounds.
MAX_SOURCE_ARCHIVE = 128 * 1024 * 1024
MAX_EXPANDED_ARCHIVE = 128 * 1024 * 1024
MAX_ARCHIVE_MEMBERS = 4096
MAX_RECORD = 8 * 1024 * 1024


class InstallError(Exception):
    pass


def digest(data):
    return hashlib.sha256(data).hexdigest()


def checked_path(path):
    path = Path(os.path.abspath(str(path)))
    for parent in (path,) + tuple(path.parents):
        try:
            info = parent.lstat()
        except FileNotFoundError:
            continue
        if stat.S_ISLNK(info.st_mode):
            raise InstallError("Symlink destination requires an explicit real path: " + str(parent))
        if os.geteuid() == 0 and (info.st_uid != 0 or info.st_mode & 0o022 and
                not (parent != path and stat.S_ISDIR(info.st_mode) and info.st_mode & stat.S_ISVTX)):
            raise InstallError("System installation path is not administrator-controlled: " + str(parent))
    return path


def read_file_snapshot(path, missing=False, *, limit=None):
    """Read bounded bytes and mode from one unchanged regular file descriptor."""
    path = Path(path)
    bound = MAX_FILE if limit is None else limit
    if type(bound) is not int or not 0 < bound <= MAX_SOURCE_ARCHIVE:
        raise InstallError("Unsupported bounded file-read scope")

    def signature(info):
        return (info.st_dev, info.st_ino, info.st_mode, info.st_size,
                info.st_mtime_ns, info.st_ctime_ns)

    try:
        path_info = path.lstat()
        if not stat.S_ISREG(path_info.st_mode) or path_info.st_size > bound:
            raise InstallError("Expected a bounded regular file: " + str(path))
        # Check the opened object, not only a separate path stat. A FIFO at an
        # unexpected path must not block a read-only inspection before fstat.
        descriptor = os.open(str(path), os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))
    except FileNotFoundError:
        if missing:
            return None, None
        raise InstallError("Required file is missing: " + str(path))
    try:
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode) or before.st_size > bound:
            raise InstallError("Expected a bounded regular file: " + str(path))
        if signature(before) != signature(path_info):
            raise InstallError("File changed before being read: " + str(path))
        with os.fdopen(descriptor, "rb", closefd=False) as stream:
            data = stream.read(bound + 1)
        after = os.fstat(descriptor)
        if (len(data) > bound or signature(before) != signature(after) or
                signature(after) != signature(path.lstat())):
            raise InstallError("File changed while being read: " + str(path))
        return data, stat.S_IMODE(after.st_mode)
    finally:
        os.close(descriptor)


def read_file(path, missing=False, *, limit=None):
    return read_file_snapshot(path, missing=missing, limit=limit)[0]


def load_record(raw):
    """Reject ambiguous JSON ownership and transaction records."""
    if len(raw) > MAX_RECORD:
        raise InstallError("Installation record exceeds the bounded record size")

    def unique_object(pairs):
        value = {}
        for key, item in pairs:
            if key in value:
                raise InstallError("Duplicate key in installation record: " + key)
            value[key] = item
        return value

    def reject_constant(value):
        raise InstallError("Non-finite value in installation record: " + value)

    def finite_float(value):
        number = float(value)
        if not math.isfinite(number):
            reject_constant(value)
        return number

    try:
        value = json.loads(raw, object_pairs_hook=unique_object, parse_constant=reject_constant,
                           parse_float=finite_float)
    except RecursionError as exc:
        raise InstallError("Installation record exceeds supported nesting depth") from exc
    pending, count = [(iter((value,)), 0)], 0
    while pending:
        children, depth = pending[-1]
        try:
            item = next(children)
        except StopIteration:
            pending.pop()
            continue
        count += 1
        if depth > 32 or count > 131072:
            raise InstallError("Installation record exceeds the bounded record structure")
        if isinstance(item, dict):
            pending.append((iter(item.values()), depth + 1))
        elif isinstance(item, list):
            pending.append((iter(item), depth + 1))
    return value


def file_hash(path):
    data = read_file(path, missing=True)
    return None if data is None else digest(data)


def file_mode(path):
    try:
        info = Path(path).lstat()
    except FileNotFoundError:
        return None
    if not stat.S_ISREG(info.st_mode):
        raise InstallError("Expected a regular destination file: " + str(path))
    return stat.S_IMODE(info.st_mode)


def sync_directory(path):
    descriptor = os.open(str(path), os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def durable_mkdirs(path, mode=0o755):
    path = checked_path(path)
    if path.is_dir():
        return
    if path.exists():
        raise InstallError("Expected installation directory: " + str(path))
    durable_mkdirs(path.parent)
    try:
        path.mkdir(mode=mode)
    except FileExistsError:
        if not checked_path(path).is_dir():
            raise
    sync_directory(path.parent)


def durable_unlink(path):
    path = checked_path(path)
    path.unlink()
    sync_directory(path.parent)


def atomic_write(path, data, mode=0o644):
    path = checked_path(path)
    durable_mkdirs(path.parent)
    descriptor, temporary = tempfile.mkstemp(prefix=".disktools-", dir=str(path.parent))
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fchmod(stream.fileno(), mode)
            os.fsync(stream.fileno())
        os.replace(temporary, str(path))
        sync_directory(path.parent)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def json_bytes(value):
    return (json.dumps(value, indent=2, sort_keys=True) + "\n").encode("utf-8")


@dataclass
class Action:
    path: Path
    data: object
    mode: int
    before: object
    product: str
    purpose: str

    def __post_init__(self):
        self.before_mode = file_mode(self.path) if self.before is not None else None

    @property
    def after(self):
        return None if self.data is None else digest(self.data)

    @property
    def changed(self):
        return self.before != self.after or self.data is not None and self.before_mode != self.mode

    def preview(self):
        return {"path": str(self.path), "action": "remove" if self.data is None else
                "create" if self.before is None else "keep" if not self.changed else "replace",
                "product": self.product, "purpose": self.purpose,
                "before_sha256": self.before, "after_sha256": self.after,
                "before_mode": None if self.before_mode is None else oct(self.before_mode),
                "bytes": 0 if self.data is None else len(self.data), "mode": oct(self.mode)}


class Transaction:
    """Recoverable multi-file changes; each replacement is individually atomic."""
    def __init__(self, prefix):
        self.prefix = checked_path(prefix)
        self.control = self.prefix / "share/disktools"
        self.lock = None

    def __enter__(self):
        checked_path(self.control)
        durable_mkdirs(self.control)
        path = self.control / "install.lock"
        self.lock = os.open(str(path), os.O_CREAT | os.O_RDWR | getattr(os, "O_NOFOLLOW", 0), 0o600)
        info = os.fstat(self.lock)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_uid != os.geteuid():
            os.close(self.lock)
            self.lock = None
            raise InstallError("Unsafe installation lock")
        try:
            fcntl.flock(self.lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            os.close(self.lock)
            self.lock = None
            raise InstallError("Another installer is active for this prefix") from error
        return self

    def __exit__(self, *_):
        if self.lock is not None:
            os.close(self.lock)
            self.lock = None

    def save(self, directory, journal):
        atomic_write(directory / "journal.json", json_bytes(journal), 0o600)

    def apply(self, actions, product_names, fault=None, verify=None):
        if self.lock is None:
            raise InstallError("Installation changes require the prefix lock")
        active = self.control / "active.json"
        if active.exists():
            raise InstallError("An interrupted installation needs recover --apply before new changes")
        for action in actions:
            checked_path(action.path)
            if file_hash(action.path) != action.before or file_mode(action.path) != action.before_mode:
                raise InstallError("Destination changed after preview: " + str(action.path))
        actions = [action for action in actions if action.changed]
        if not actions:
            return {"status": "unchanged", "products": product_names,
                    "verification": verify() if verify else None}
        # Reserve room for staged before/after images plus the live replacement.
        # Actual writes may still fail; the retained transaction remains needed.
        needed = sum((action.path.stat().st_size if action.before is not None else 0) +
                     2 * (len(action.data) if action.data is not None else 0) for action in actions)
        if shutil.disk_usage(self.control).free < needed:
            raise InstallError("Insufficient space for staged installation and rollback bytes")
        transaction_id = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime()) + "-" + uuid.uuid4().hex[:12]
        directory = self.control / "transactions" / transaction_id
        durable_mkdirs(directory, mode=0o700)
        journal = {"schema": SCHEMA, "id": transaction_id, "status": "prepared",
                   "products": list(product_names), "prefix": str(self.prefix), "entries": []}
        for index, action in enumerate(actions):
            before = read_file(action.path, missing=True)
            observed = None if before is None else digest(before)
            if observed != action.before or file_mode(action.path) != action.before_mode:
                raise InstallError("Destination changed during preparation: " + str(action.path))
            old_mode = action.before_mode
            if before is not None:
                atomic_write(directory / (str(index) + ".before"), before, 0o600)
            if action.data is not None:
                atomic_write(directory / (str(index) + ".after"), action.data, action.mode)
            journal["entries"].append(dict(action.preview(), old_mode=old_mode, index=index))
        self.save(directory, journal)
        atomic_write(active, json_bytes({"schema": SCHEMA, "id": transaction_id}), 0o600)
        try:
            journal["status"] = "applying"
            self.save(directory, journal)
            for index, action in enumerate(actions):
                checked_path(action.path)
                if file_hash(action.path) != action.before or file_mode(action.path) != action.before_mode:
                    raise InstallError("Concurrent destination edit: " + str(action.path))
                if action.data is None:
                    durable_unlink(action.path)
                else:
                    staged = read_file(directory / (str(index) + ".after"))
                    if digest(staged) != action.after:
                        raise InstallError("Staged bytes changed")
                    atomic_write(action.path, staged, action.mode)
                if fault is not None:
                    fault(index, action)
                journal["last_applied"] = index
                self.save(directory, journal)
            if verify:
                journal["status"] = "verifying"
                self.save(directory, journal)
                journal["verification"] = verify()
            journal["status"] = "committed"
            self.save(directory, journal)
            durable_unlink(active)
            return {"status": "committed", "transaction": transaction_id, "products": product_names,
                    "verification": journal.get("verification")}
        except BaseException:
            journal["status"] = "rollback-pending"
            self.save(directory, journal)
            self.restore(directory, journal)
            raise

    def restore(self, directory, journal):
        active = self.control / "active.json"
        existing = read_file(active, missing=True)
        if existing is not None and json.loads(existing).get("id") != journal["id"]:
            raise InstallError("Another transaction needs recovery first")
        journal["status"] = "rollback-pending"
        self.save(directory, journal)
        atomic_write(active, json_bytes({"schema": SCHEMA, "id": journal["id"]}), 0o600)
        conflicts = []
        for entry in reversed(journal["entries"]):
            try:
                path = checked_path(Path(entry["path"]))
                current, current_mode = file_hash(path), file_mode(path)
            except (InstallError, OSError) as error:
                conflicts.append(entry["path"] + " (destination unavailable: " + str(error) + ")")
                continue
            before, after = entry["before_sha256"], entry["after_sha256"]
            after_mode = None if after is None else int(entry["mode"], 8)
            if current == before and current_mode == entry["old_mode"]:
                continue
            if current != after or current_mode != after_mode:
                conflicts.append(str(path))
                continue
            if before is None:
                durable_unlink(path)
            else:
                try:
                    data = read_file(directory / (str(entry["index"]) + ".before"))
                except (InstallError, OSError):
                    conflicts.append(str(path) + " (backup unavailable)")
                    continue
                if digest(data) != before:
                    conflicts.append(str(path) + " (backup changed)")
                    continue
                atomic_write(path, data, entry["old_mode"])
        journal["status"] = "rollback-pending" if conflicts else "rolled-back"
        journal["conflicts"] = conflicts
        self.save(directory, journal)
        if not conflicts:
            if active.exists():
                durable_unlink(active)
        return {"status": journal["status"], "conflicts": conflicts, "transaction": journal["id"]}

    def recovery_record(self, transaction_id=None, *, empty_ok=False):
        """Resolve a named or pending transaction without acquiring or changing it."""
        active = self.control / "active.json"
        existing = read_file(checked_path(active), missing=True)
        active_id = None
        if existing is not None:
            record = load_record(existing)
            if (not isinstance(record, dict) or type(record.get("schema")) is not int or
                    record["schema"] != SCHEMA or not isinstance(record.get("id"), str)):
                raise InstallError("Invalid active transaction record")
            active_id = record["id"]
        if transaction_id is None:
            transaction_id = active_id
            if transaction_id is None:
                if empty_ok:
                    return None, None
                raise InstallError("No interrupted transaction observed; identify a previous transaction for rollback")
        if (not isinstance(transaction_id, str) or not transaction_id or
                any(c not in "0123456789TZ-abcdef" for c in transaction_id)):
            raise InstallError("Invalid transaction identifier")
        if active_id is not None and active_id != transaction_id:
            raise InstallError("Another transaction needs recovery first")
        directory = checked_path(self.control / "transactions" / transaction_id)
        journal = load_record(read_file(checked_path(directory / "journal.json")))
        if (not isinstance(journal, dict) or type(journal.get("schema")) is not int or
                journal["schema"] != SCHEMA or journal.get("prefix") != str(self.prefix) or
                journal.get("id") != transaction_id):
            raise InstallError("Transaction belongs to another prefix or schema")
        if (journal.get("status") not in ("prepared", "applying", "verifying", "rollback-pending", "committed", "rolled-back") or
                not isinstance(journal.get("entries"), list) or not isinstance(journal.get("products"), list)):
            raise InstallError("Invalid transaction journal state")
        return directory, journal

    def preview_recovery(self, transaction_id=None, rollback=False):
        """Read the actual record; preview cannot authorize or carry out restoration."""
        _, journal = self.recovery_record(transaction_id, empty_ok=not rollback)
        result = {"action": "rollback" if rollback else "recover", "prefix": str(self.prefix),
                  "status": "preview", "writes_performed": False,
                  "observation_scope": "Unlocked snapshot; the record and destinations are rechecked on --apply"}
        if journal is None:
            result.update(transaction=None, journal_status="none-observed",
                          next="No interrupted transaction observed; no --apply is needed")
        else:
            result.update(transaction=journal["id"], journal_status=journal["status"],
                          products=journal["products"], entry_count=len(journal["entries"]),
                          recorded_conflicts=journal.get("conflicts", []),
                          next="Review the named transaction, then use --apply to perform this recovery operation")
        return result

    def recover(self, transaction_id=None, rollback=False):
        if self.lock is None:
            raise InstallError("Recovery requires the prefix lock")
        directory, journal = self.recovery_record(transaction_id, empty_ok=not rollback)
        if journal is None:
            return {"status": "unchanged", "transaction": None, "conflicts": []}
        transaction_id = journal["id"]
        active = self.control / "active.json"
        if journal["status"] == "committed" and not rollback:
            conflicts = [entry["path"] for entry in journal["entries"]
                         if file_hash(checked_path(entry["path"])) != entry["after_sha256"] or
                         file_mode(entry["path"]) != (None if entry["after_sha256"] is None else int(entry["mode"], 8))]
            if conflicts:
                return {"status": "committed-with-edits", "transaction": transaction_id,
                        "conflicts": conflicts}
            if active.exists():
                durable_unlink(active)
            return {"status": "committed", "transaction": transaction_id, "conflicts": []}
        if journal["status"] == "rolled-back":
            if active.exists():
                durable_unlink(active)
            return {"status": "rolled-back", "transaction": transaction_id, "conflicts": []}
        return self.restore(directory, journal)

    def purge_history(self, transaction_id, products, *, apply=False, confirmation=None):
        """Explicit purge of a fully rolled-back, verified installation journal."""
        if not transaction_id:
            raise InstallError("Purge requires an explicit --transaction identifier")
        if read_file(checked_path(self.control / "active.json"), missing=True) is not None:
            raise InstallError("Resolve the active installation transaction before purging history")
        directory, journal = self.recovery_record(transaction_id)
        if journal["status"] != "rolled-back":
            raise InstallError("Only fully rolled-back installation history is eligible for purge; committed rollback records are retained")
        if (any(product not in PRODUCTS for product in journal["products"]) or
                sorted(journal["products"]) != sorted(products) or journal.get("conflicts")):
            raise InstallError("Purge product selection or transaction state differs from the recorded complete rollback")
        if len(journal["entries"]) > 8192:
            raise InstallError("Purge exceeds the bounded installation transaction size")
        journal_bytes, journal_mode = read_file_snapshot(directory / "journal.json", limit=MAX_RECORD)
        if load_record(journal_bytes) != journal or journal_mode != 0o600:
            raise InstallError("Installation transaction changed during purge planning")
        images = {"journal.json": (digest(journal_bytes), journal_mode)}
        for index, entry in enumerate(journal["entries"]):
            if not isinstance(entry, dict) or type(entry.get("index")) is not int or entry["index"] != index:
                raise InstallError("Installation transaction image inventory is unavailable")
            for image, field in (("before", "before_sha256"), ("after", "after_sha256")):
                expected = entry.get(field)
                if expected is None:
                    continue
                if not isinstance(expected, str) or not re.fullmatch(r"[a-f0-9]{64}", expected):
                    raise InstallError("Invalid recorded installation image hash")
                mode = 0o600 if image == "before" else int(entry["mode"], 8)
                images[str(index) + "." + image] = (expected, mode)

        def verify(path, name):
            data, mode = read_file_snapshot(checked_path(path / name))
            if (digest(data), mode) != images[name]:
                raise InstallError("Recorded history image changed; preserved: " + str(path / name))
            return len(data)

        with os.scandir(directory) as children:
            for count, child in enumerate(children):
                if count >= len(images) or child.name not in images or not child.is_file(follow_symlinks=False):
                    raise InstallError("Unrecorded material in installation history; preserved: " + child.path)
        rows = [{"path": str(directory / name), "sha256": images[name][0], "bytes": verify(directory, name)}
                for name in sorted(images)]
        result = {"action": "purge", "status": "preview", "transaction": transaction_id, "products": products,
                  "paths": rows, "writes_performed": False, "irreversible": True,
                  "scope": "Only selected completely rolled-back installation history images; no installed files, preferences or runtime evidence"}
        if not apply:
            return result
        if self.lock is None or confirmation != transaction_id:
            raise InstallError("Purge needs the installation lock and exact --confirm-purge transaction identifier")
        pending = directory.with_name("purge-pending-" + transaction_id + "-" + uuid.uuid4().hex[:12])
        checked_path(pending)
        try:
            # Withdraw the fully rolled-back journal from the recoverable
            # namespace; an interrupted purge remains visibly separate.
            os.rename(directory, pending)
            sync_directory(directory.parent)
            for name in sorted(images, key=lambda name: (name == "journal.json", name)):
                verify(pending, name)
                durable_unlink(pending / name)
            pending.rmdir()
            sync_directory(directory.parent)
        except (OSError, InstallError) as error:
            raise InstallError("History purge incomplete; inspect " + str(pending) + "; " + str(error)) from error
        result.update(status="purged", writes_performed=True)
        return result


STATION_FILES = frozenset(("run.py", "install.py", "tools/disktest_launcher.py", "tools/inventory_custody.py"))


def _station_file(name):
    return name in STATION_FILES or name.startswith("source/disktest/")


# A source checkout has no generated manifest. Include modules used only after
# a target is selected, and resources loaded only by a particular workload.
# The source inventory test compares this list with the authored package.
WORKSHOP_FILES = frozenset("""
__init__.py agenda.py archive.py assessment.py binding.py bootstrap.py collect.py console.py
controls.py coverage.py device_access.py diagnostic_checkpoint.py diagnostics.py direct_io.py
discovery.py disposable.py echo.py engine.py evidence.py execution.py ext4.py file_provider.py
geometry.py hardware.json health_provider.py inflight.py intake.py inventory.py layout.py
linux_owner.py linux_station.py linux_view.py locations.py menu.py model.py operator_files.py
operator_io.py picker.py policy.py preferences.py procedure.py progress.py records.py report.py
sas_activity.py sas_capture.py sas_link.py sas_logs.py sas_order.py sas_record.py sas_sense.py
sas_spare.py sas_wire.py sat.py sat_capture.py scheduling.py scratch.py session.py settings.py
simulation/__init__.py simulation/defaults.py simulation/direct_fixture.py simulation/drives.json
simulation/host_fixture.py simulation/rehearse.py simulation/sas_trial.py simulation/trial.json
site.py supervision.py surface.py terminal.py topology.py version.py workflow.py workshop.json
workshop.py
""".split())


def _check_source(source, version, entry, files):
    # Only a complete legacy layout may take the older route. Missing
    # workshop modules are never a reason to turn off their own checks.
    legacy = (re.fullmatch(r"0[.]9[.]0-rc[.]1[0-3]", version) and
              all(files.get("source/disktest/" + name) for name in
                  ("inventory_custody.py", "cli_schema.py", "admission.py")))
    if "source/disktest/version.py" in files and not legacy:
        for name in sorted(WORKSHOP_FILES):
            if not files.get("source/disktest/" + name):
                raise InstallError("Missing or empty DiskTest application file: " + name)
        if not files.get("tools/inventory_custody.py"):
            raise InstallError("The inventory custody module is missing")
        if not (source / "install.py").is_file():
            raise InstallError("Missing DiskTest installer: install.py")
    # Check the actual bytes entering the installation. A manifest cannot
    # choose what files to read or name another path outside the selection.
    metadata = ("RELEASE_MANIFEST.json", "SHA256SUMS")
    if (any((source / key).exists() or (source / key).is_symlink() for key in metadata)
            or source.name.startswith("DiskTest-") and source.name.endswith("-python")):
        for key in metadata:
            files[key] = read_file(checked_path(source / key), limit=MAX_RECORD)
        _package_records(files, version, entry, station=True)


def _snapshot_prefix(names):
    """Only a complete repository layout can exclude history from extraction."""
    roots = {name.split("/", 1)[0] for name in names}
    if len(roots) != 1:
        return None
    root = roots.pop()
    prefix = root + "/"
    if (root.startswith("disktest-") and not root.endswith("-python")
            and prefix+"pyproject.toml" in names and prefix+"SHA256SUMS" not in names
            and prefix+"RELEASE_MANIFEST.json" not in names):
        return prefix
    return None


def safe_members(raw, *, local_source=False):
    """Inspect every member before returning bytes; never extract paths blindly."""
    result = {}
    seen = set()
    total = 0
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        prefix = _snapshot_prefix(archive.namelist()) if local_source else None
        for item in archive.infolist():
            name = item.filename
            path = PurePosixPath(name)
            mode = (item.external_attr >> 16) & 0xffff
            if (not name or "\\" in name or "\0" in name or path.is_absolute() or
                    ".." in path.parts or str(path) != name.rstrip("/") or
                    stat.S_ISLNK(mode) or name in seen or item.flag_bits & 1):
                raise InstallError("Unsafe or duplicate archive member: " + name)
            seen.add(name)
            if len(seen) > MAX_ARCHIVE_MEMBERS:
                raise InstallError("Archive exceeds supported member count")
            if item.is_dir():
                continue
            if stat.S_IFMT(mode) not in (0, stat.S_IFREG):
                raise InstallError("Archive member is not a regular file: " + name)
            if prefix:
                relative = name[len(prefix):]
                if not name.startswith(prefix):
                    raise InstallError("Expected a single source tree")
                if relative != "pyproject.toml" and not _station_file(relative):
                    continue
            total += item.file_size
            if item.file_size > MAX_FILE or total > MAX_EXPANDED_ARCHIVE or len(result) >= MAX_ARCHIVE_MEMBERS:
                raise InstallError("Archive exceeds supported bounds")
            result[name] = archive.read(item)
    return result


def companion_files(path):
    raw = read_file(path)
    if digest(raw) != COMPANION_SHA256:
        raise InstallError("Companion archive differs from the frozen 2.0 distribution")
    members = safe_members(raw)
    if len(members) != 30 or digest(members.get("lsblk-auto.py", b"")) != COMPANION_RUNTIME_SHA256:
        raise InstallError("Companion member identity is inconsistent")
    return raw, members


def runtime_version(data):
    try:
        tree = ast.parse(data.decode("utf-8"))
        versions = [node.value.value for node in tree.body if isinstance(node, ast.Assign)
                    and any(isinstance(target, ast.Name) and target.id == "VERSION" for target in node.targets)
                    and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str)]
    except (UnicodeError, SyntaxError) as error:
        raise InstallError("Cannot inspect the selected DiskTest runtime") from error
    if len(versions) != 1 or any(c not in "0123456789.abcr-" for c in versions[0]) or not versions[0]:
        raise InstallError("Selected runtime has no unambiguous supported version")
    return versions[0]


def launcher_config_schema(data):
    """The selected launcher owns its config schema, not today's installer."""
    try:
        tree = ast.parse(data.decode("utf-8"))
        schemas = [node.value.value for node in tree.body if isinstance(node, ast.Assign)
                   and any(isinstance(target, ast.Name) and target.id == "SCHEMA" for target in node.targets)
                   and isinstance(node.value, ast.Constant) and type(node.value.value) is int]
    except (UnicodeError, SyntaxError) as error:
        raise InstallError("Cannot inspect selected launcher configuration schema") from error
    if len(schemas) != 1 or schemas[0] not in (1, 2):
        raise InstallError("Selected launcher does not declare a supported configuration schema")
    return schemas[0]


def interpreter_path(value):
    try:
        path = Path(shutil.which(value) or value).resolve(strict=True)
    except OSError as error:
        raise InstallError("Selected Python interpreter is unavailable; choose an installed Python 3.8+ interpreter with --interpreter") from error
    if not path.is_file() or not os.access(str(path), os.X_OK):
        raise InstallError("Selected Python interpreter is unavailable; choose an executable Python 3.8+ interpreter with --interpreter")
    checked_path(path)
    try:
        result = subprocess.run([str(path), "-I", "-S", "-c", "import json,sys; print(json.dumps(list(sys.version_info[:2])))"],
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=5, check=True)
        version = json.loads(result.stdout)
    except (subprocess.SubprocessError, ValueError, OSError) as error:
        raise InstallError("Selected interpreter did not verify as isolated Python") from error
    if not isinstance(version, list) or len(version) != 2 or version < [3, 8]:
        raise InstallError("Python 3.8 or newer is required")
    return str(path)


def executable_wrapper(relative_script, interpreter, launch_config=None, inventory=False):
    head = """#!/bin/sh
# Managed entry point. Prefix-relative paths permit relocation on this host.
case "$0" in /*) disktools_entry=$0 ;; *) disktools_entry=$PWD/$0 ;; esac
disktools_bin=$(CDPATH= cd -- "${disktools_entry%/*}" && pwd -P) || exit 125
"""
    command = "exec " + shlex.quote(interpreter) + " -I -S \"$disktools_bin/../" + relative_script + "\""
    if launch_config is not None:
        command += " --config \"$disktools_bin/../" + launch_config + "\""
        if inventory:
            command += " --inventory"
        command += " --"
    return (head + command + ' "$@"\n').encode("utf-8")


def managed_markers(product):
    return ("# >>> disktools:" + product + ":v1 >>>\n",
            "# <<< disktools:" + product + ":v1 <<<\n")


def replace_block(data, product, content, expected=None):
    start, end = (value.encode("utf-8") for value in managed_markers(product))
    if data.count(start) > 1 or data.count(end) > 1 or data.count(start) != data.count(end):
        raise InstallError("Ambiguous managed shell block for " + product)
    if start in data:
        left, right = data.index(start), data.index(end) + len(end)
        if right < left:
            raise InstallError("Invalid managed shell block order")
        block = data[left:right]
        if expected is None or digest(block) != expected:
            raise InstallError("Shell block is unowned or locally changed: " + product)
        return data[:left] + (content or b"") + data[right:]
    if expected is not None:
        raise InstallError("Previously managed shell block is missing: " + product)
    if content is None:
        return data
    return data + (b"" if not data or data.endswith(b"\n") else b"\n") + content


class Planner:
    """Hash-owned independent products; planning itself writes no files."""
    def __init__(self, prefix):
        self.prefix = checked_path(prefix)
        self.actions = []
        self.manifests = {}
        self.external = []
        self._startup = {}

    def manifest_path(self, product):
        return self.prefix / "share/disktools" / (product + ".json")

    def load(self, product):
        if product in self.manifests:
            return self.manifests[product]
        raw = read_file(checked_path(self.manifest_path(product)), missing=True)
        value = {"schema": SCHEMA, "product": product, "files": {}, "shell_blocks": []} if raw is None else load_record(raw)
        if (not isinstance(value, dict) or type(value.get("schema")) is not int or value.get("schema") != SCHEMA or value.get("product") != product or
                not isinstance(value.get("files"), dict) or not isinstance(value.get("shell_blocks"), list)):
            raise InstallError("Unsupported ownership manifest for " + product)
        for name, record in value["files"].items():
            path = PurePosixPath(name)
            allowed = ("bin/disktest", "bin/disktest-inventory", "bin/disktest-manage") if product == "disktest" else ("bin/lsblk-auto",)
            if (path.is_absolute() or ".." in path.parts or str(path) != name or
                    not (name in allowed or name.startswith("share/" + product + "/")) or
                    not isinstance(record, dict) or not isinstance(record.get("sha256"), str) or
                    re.fullmatch(r"[0-9a-f]{64}", record["sha256"]) is None or
                    type(record.get("mode")) is not int or not 0 <= record["mode"] <= 0o7777):
                raise InstallError("Invalid product-owned path in manifest")
        preserved = value.get("preserved_versions", {})
        if (not isinstance(preserved, dict) or len(preserved) > 8192 or
                set(preserved).intersection(owned_version_directories(value, product))):
            raise InstallError("Invalid preserved version inventory")
        for directory, changes in preserved.items():
            if (not re.fullmatch("share/" + product + "/versions/[0-9A-Za-z][0-9A-Za-z._-]*", directory)
                    or not isinstance(changes, list) or not changes or
                    any(not isinstance(name, str) or not name.startswith(directory + "/")
                        or ".." in PurePosixPath(name).parts for name in changes)):
                raise InstallError("Invalid preserved version record")
        self.manifests[product] = value
        return value

    def status(self, product):
        """Observe recorded ownership, bytes and permissions without taking a lock.

        This is a snapshot of the managed installation, not an authorization,
        provider execution, privileged trust assertion or recovery operation.
        """
        manifest_path = self.manifest_path(product)
        entries = ("disktest", "disktest-inventory") if product == "disktest" else ("lsblk-auto",)
        result = {"product": product, "manifest": str(manifest_path),
                  "entrypoints": [{"path": str(self.prefix / "bin" / name),
                                   "path_resolution": shutil.which(name)} for name in entries],
                  "files": [], "shell_blocks": [], "state": "not-installed", "versions": []}
        try:
            if file_mode(checked_path(manifest_path)) is None:
                result.update(observe_versions(self.prefix, product, None))
                if any(os.path.lexists(item["path"]) for item in result["entrypoints"]) or (
                    product == "disktest" and os.path.lexists(self.prefix / "bin/disktest-manage")):
                    result["state"] = "unmanaged-entrypoints"
                return result
            value = self.load(product)
            if not isinstance(value.get("version"), str) or not value["version"] or not value["files"]:
                raise InstallError("Managed status has no installed version or owned files")
            if product == "disktest" and "bin/disktest-manage" in value["files"]:
                result["entrypoints"].append({"path": str(self.prefix / "bin/disktest-manage"), "path_resolution": shutil.which("disktest-manage")})
            if any("bin/" + name not in value["files"] for name in entries):
                raise InstallError("Managed status has an unrecorded product entrypoint")
            result.update({name: value.get(name) for name in ("version", "interpreter", "active_version_directory",
                "configuration_sources", "provider", "core_inventory", "inventory", "inventory_policy", "launcher_schema", "storage_scope")})
            if product == "disktest" and result["core_inventory"] is None:
                result["core_inventory"] = "auto (legacy manifest: core choice not recorded)"
            if product == "disktest":
                result["core_inventory_supported"] = (result["launcher_schema"] == 2
                    if result["launcher_schema"] in (1, 2) else None)
            if len(value["files"]) > 8192 or len(value["shell_blocks"]) > 64:
                raise InstallError("Managed status exceeds the bounded observation size")
            result.update(observe_versions(self.prefix, product, value))
            for name, expected in sorted(value["files"].items()):
                row = {"path": str(self.prefix / name), "expected_sha256": expected["sha256"],
                       "expected_mode": oct(expected["mode"])}
                try:
                    path = checked_path(self.prefix / name)
                    actual_bytes, actual_mode = read_file_snapshot(path, missing=True)
                    actual_hash = None if actual_bytes is None else digest(actual_bytes)
                    row.update(observed_sha256=actual_hash, observed_mode=None if actual_mode is None else oct(actual_mode))
                    row["state"] = ("missing" if actual_hash is None else "changed-bytes" if actual_hash != expected["sha256"]
                                    else "changed-mode" if actual_mode != expected["mode"] else "record-matches")
                except (OSError, InstallError) as exc:
                    row.update(state="unavailable", reason=str(exc))
                result["files"].append(row)
            for block in value["shell_blocks"]:
                if (not isinstance(block, dict) or not isinstance(block.get("path"), str) or
                        not Path(block["path"]).is_absolute() or block.get("shell") not in ("bash", "zsh") or
                        not isinstance(block.get("sha256"), str) or re.fullmatch(r"[0-9a-f]{64}", block["sha256"]) is None):
                    raise InstallError("Invalid recorded shell activation")
                row = {"path": block["path"], "shell": block["shell"]}
                try:
                    raw = read_file(checked_path(block["path"]), missing=True) or b""
                    replace_block(raw, product, None, block["sha256"])
                    row["state"] = "record-matches"
                except (InstallError, OSError) as exc:
                    row.update(state="changed-or-unavailable", reason=str(exc))
                result["shell_blocks"].append(row)
            result["state"] = ("record-matches" if all(row["state"] == "record-matches" for row in
                                                       result["files"] + result["shell_blocks"]) else "drift-or-unavailable")
        except (InstallError, OSError, ValueError, TypeError) as exc:
            result.update(state="manifest-unavailable", reason=str(exc))
        return result

    def verify_owned(self, product, repair=False, replace_modified=False, *, preserve=None, target=None):
        drift = set()
        for name, record in self.load(product)["files"].items():
            parts = PurePosixPath(name).parts
            old = "/".join(parts[:4])
            separate = (preserve is not None and len(parts) >= 5 and
                        parts[:3] == ("share", product, "versions") and old != target)
            try:
                path = checked_path(self.prefix / name)
                observed, mode = read_file_snapshot(path, missing=True)
                actual = None if observed is None else digest(observed)
            except (InstallError, OSError):
                if not separate:
                    raise
                actual, mode = None, None
            if separate and (actual != record["sha256"] or mode != record["mode"]):
                preserve.setdefault(old, []).append(name)
                continue
            if repair and (actual is None or (actual == record["sha256"] and mode != record["mode"]) or
                           (replace_modified and actual != record["sha256"])):
                drift.add(name)
                continue
            if actual != record["sha256"]:
                raise InstallError("Owned file is missing or locally modified; preserved: " + str(path))
            if mode != record["mode"]:
                raise InstallError("Owned file permissions changed; preserved: " + str(path))
        return drift

    def add(self, product, name, data, mode, purpose, files, repair=False, replace_modified=False):
        path = checked_path(self.prefix / name)
        before = file_hash(path)
        previous = self.load(product)["files"].get(name)
        if repair and (previous is None or digest(data) != previous["sha256"] or mode != previous["mode"]):
            raise InstallError("Repair requires the exact originally recorded file bytes and mode: " + str(path))
        if before is not None and previous is None:
            raise InstallError("Existing file is externally owned; choose another prefix: " + str(path))
        if previous is not None and before != previous["sha256"] and not (repair and (before is None or replace_modified)):
            raise InstallError("Locally changed managed file is preserved: " + str(path))
        if repair and before is not None and before != previous["sha256"]:
            purpose = "repair recorded changed bytes; preserve transaction before-image"
        self.actions.append(Action(path, data, mode, before, product, purpose))
        files[name] = dict(previous) if repair else {"sha256": digest(data), "mode": mode, "purpose": purpose}

    def finish_manifest(self, product, version, files, blocks, details):
        value = dict(schema=SCHEMA, product=product, version=version, files=files,
                     shell_blocks=blocks, **details)
        path = checked_path(self.manifest_path(product))
        self.actions.append(Action(path, json_bytes(value), 0o600, file_hash(path), product, "ownership manifest"))

    def install_disktest(self, source, interpreter, provider=None, inventory=None, shell_files=(), core_inventory=None,
                         repair=False, replace_modified=False, storage_scope=None):
        product = "disktest"
        source = Path(source)
        if os.geteuid() == 0:
            checked_path(source)
        launcher_path = source / "tools/disktest_launcher.py"
        if not launcher_path.is_file():
            launcher_path = source / "launcher.py"  # Existing managed version.
        entries = [name for name in ("run.py", "disktest.py") if (source / name).is_file()]
        if len(entries) != 1:
            raise InstallError("Expected one DiskTest source entry")
        entry = entries[0]
        if os.geteuid() == 0:
            checked_path(source / entry)
            checked_path(launcher_path)
        runtime = read_file(source / entry)
        launcher = read_file(launcher_path)
        # Stage the installer belonging to the selected source. An older
        # running manager must not silently create a new-version manager
        # containing the old release's installer. Small legacy loose-source
        # deliveries without an installer retain the verified running one.
        installer_path = source / "install.py"
        if not installer_path.is_file():
            installer_path = Path(__file__)
        installer = read_file(checked_path(installer_path))
        modules = {}
        # Older managed versions keep the layout their own launcher expects.
        roots = (source / "source/disktest", source / "disktest_core")
        if (source / "source").is_symlink() or any(path.is_symlink() for path in roots):
            raise InstallError("Linked application package is not supported")
        if all(path.exists() for path in roots):
            raise InstallError("Conflicting application packages")
        package = roots[1] if roots[1].exists() else roots[0]
        if (package / "procedure.py").is_file() and not (package / "engine.py").exists():
            raise InstallError("This DiskTest package runs directly with python3 -IBS run.py or its PYZ. "
                               "This installer manages older releases and Adaptive LSBLK.")
        if (package / "engine.py").is_file():
            if package.is_symlink() or not all((package / name).is_file() for name in
                    ("__init__.py", "version.py", "bootstrap.py", "engine.py")):
                raise InstallError("Incomplete ordinary application package")
            for path in sorted(package.rglob("*")):
                if "__pycache__" in path.parts or path.suffix in (".pyc", ".pyo"):
                    continue
                if path.is_symlink():
                    raise InstallError("Linked application module/resource is not supported")
                if path.is_file():
                    if len(modules) >= 512:
                        raise InstallError("Application package exceeds the supported member bound")
                    if os.geteuid() == 0:
                        checked_path(path)
                    modules[path.relative_to(source).as_posix()] = read_file(path)
        version = runtime_version(modules.get((package / "version.py").relative_to(source).as_posix(), runtime))
        launcher_schema = launcher_config_schema(launcher)
        # New packages carry the common custody module in the application package.
        # A standalone source delivery may explicitly supply the same
        # sidecar; retain its exact bytes with this version, not another
        # installed version's implementation.
        sidecar = source / "tools/inventory_custody.py"
        if not sidecar.is_file():
            sidecar = source / "inventory_custody.py"  # Already managed version.
        custody_sidecar = (read_file(checked_path(sidecar))
                           if (package / "inventory_custody.py").relative_to(source).as_posix() not in modules and sidecar.is_file() else b"")
        selected_files = {entry: runtime, "tools/disktest_launcher.py": launcher, **modules}
        if installer_path == source / "install.py":
            selected_files["install.py"] = installer
        if custody_sidecar:
            selected_files["tools/inventory_custody.py"] = custody_sidecar
        _check_source(source, version, entry, selected_files)
        selected = None
        previous = self.load(product)
        # The old legacy-listing boolean did not distinguish default-off
        # from an explicit opt-out. Never infer core preferences from it.
        if core_inventory is None:
            core_inventory = "none" if inventory is False else previous.get("core_inventory", "auto")
        if core_inventory not in ("auto", "none"):
            raise InstallError("Invalid startup advisory inventory preference")
        if inventory is None:
            inventory = (previous.get("inventory", False)
                         if previous.get("inventory_policy") == "explicit-only" else False)
        if core_inventory == "none":
            inventory = False
        if provider is None and (previous.get("provider") or {}).get("ownership") == "external":
            provider = previous["provider"]["argv"][0]
        if provider == "":
            pass
        elif provider is not None:
            provider = Path(provider).expanduser().absolute()
            if not provider.is_file() or not os.access(str(provider), os.X_OK):
                raise InstallError("Explicit external inventory provider is unavailable")
            selected = {"argv": [str(provider)], "ownership": "external"}
            self.external.append({"product": product, "kind": "inventory provider", "path": str(provider),
                                  "observed_sha256": file_hash(provider), "ownership": "external"})
        launch_config = {"schema": launcher_schema, "engine": entry, "interpreter": interpreter,
                         "inventory": bool(inventory), "inventory_seconds": 10.0, "provider": selected}
        if launcher_schema == 2:
            launch_config["core_inventory"] = core_inventory
        config = json_bytes(launch_config)
        module_hashes = {name: digest(data) for name, data in sorted(modules.items())}
        # A managed copy must remain relocatable. Keep only the scope in the
        # version identity. Mutable preferences and logs are never owned files.
        marker = b""
        if "source/disktest/locations.py" in modules:
            storage_scope = storage_scope or previous.get("storage_scope") or "custom"
            if storage_scope not in STORAGE_SCOPES:
                raise InstallError("Unknown recorded DiskTest storage scope")
            marker = (storage_scope + "\n").encode("ascii")
        identity = digest(runtime + launcher + installer + config + custody_sidecar + json_bytes(module_hashes) + marker)[:16]
        base = "share/disktest/versions/" + version + "-" + identity
        if repair and base != previous.get("active_version_directory"):
            raise InstallError("Repair source or launcher selections differ from the recorded active version; choose its exact verified source")
        # A distinct release never writes into an old version. Disown the
        # whole changed tree together, including any surviving original files.
        # Keep its old records in the transaction before-image for rollback.
        preserved = dict(previous.get("preserved_versions", {}))
        if base in preserved:
            raise InstallError("Destination was locally modified and preserved. Choose a separate prefix.")
        drift = self.verify_owned(product, repair, replace_modified,
                                  preserve=None if repair else preserved, target=base)
        files = {name: record for name, record in previous["files"].items()
                 if "/".join(PurePosixPath(name).parts[:4]) not in preserved}
        for name, data, mode in ((entry, runtime, 0o644), ("launcher.py", launcher, 0o644),
                                 ("launcher.json", config, 0o644), ("install.py", installer, 0o644)):
            self.add(product, base + "/" + name, data, mode, "staged complete version", files, repair, replace_modified)
        if marker:
            self.add(product, base + "/storage-scope", marker, 0o644,
                     "install-relative storage policy", files, repair, replace_modified)
        for name, data in sorted(modules.items()):
            self.add(product, base + "/" + name, data, 0o644, "staged application module/resource", files, repair, replace_modified)
        if custody_sidecar:
            self.add(product, base + "/inventory_custody.py", custody_sidecar, 0o644,
                     "staged standalone inventory custody", files, repair, replace_modified)
        blocks = self.plan_shell(product, shell_files, base, interpreter, inventory=bool(inventory))
        for entry, listing in (("disktest", False), ("disktest-inventory", True)):
            self.add(product, "bin/" + entry, executable_wrapper(base + "/launcher.py", interpreter,
                     base + "/launcher.json", listing), 0o755, "activate complete version", files, repair, replace_modified)
        self.add(product, "bin/disktest-manage", management_wrapper(base + "/install.py", interpreter),
                 0o755, "managed installation control", files, repair, replace_modified)
        if repair and any(self.prefix / name not in {action.path for action in self.actions} for name in drift):
            raise InstallError("Repair cannot reconstruct a missing/permission-changed retained version from the active source; preserved")
        self.finish_manifest(product, version, files, blocks,
                             {"active_version_directory": base, "interpreter": interpreter,
                              **({"preserved_versions": preserved} if preserved else {}),
                              "provider": selected, "configuration_sources": [base + "/launcher.json"],
                              "runtime_sha256": digest(runtime), "runtime_module_hashes": module_hashes,
                              "inventory": bool(inventory), "inventory_policy": "explicit-only",
                              "launcher_schema": launcher_schema, "core_inventory": core_inventory,
                              "storage_scope": storage_scope if marker else None})

    def install_companion(self, package, interpreter, shell_files=()):
        product = "lsblk-auto"
        self.verify_owned(product)
        archive, members = companion_files(package)
        base = "share/lsblk-auto/versions/2.0.0-" + COMPANION_SHA256[:16]
        files = dict(self.load(product)["files"])
        for name, data in sorted(members.items()):
            self.add(product, base + "/original/" + name, data, 0o644, "unchanged original member", files)
        self.add(product, base + "/lsblk-auto-2.0.zip", archive, 0o644, "unchanged original archive", files)
        # Installer support is outside the frozen original member directory.
        support = "share/lsblk-auto/support/" + digest(read_file(Path(__file__)))[:16] + "/install.py"
        self.add(product, support, read_file(Path(__file__)), 0o644, "independent installer support", files)
        blocks = self.plan_shell(product, shell_files, base, interpreter)
        self.add(product, "bin/lsblk-auto", executable_wrapper(base + "/original/lsblk-auto.py", interpreter),
                 0o755, "activate unchanged renderer", files)
        self.finish_manifest(product, "2.0.0", files, blocks,
                             {"runtime_version": "2.0", "archive_sha256": COMPANION_SHA256,
                              "active_version_directory": base, "interpreter": interpreter,
                              "configuration_sources": ["explicit arguments", "LSBLK_AUTO_CONFIG", "original XDG/default rules"],
                              "runtime_sha256": COMPANION_RUNTIME_SHA256})

    def plan_shell(self, product, shell_files, base, interpreter, inventory=True):
        old = {item["path"]: item for item in self.load(product)["shell_blocks"]}
        blocks = []
        selected = {str(checked_path(path)): shell for shell, path in shell_files}
        for name in sorted(set(old) | set(selected)):
            path = checked_path(name)
            raw = self._startup.get(name, read_file(path, missing=True) or b"")
            expected = old.get(name, {}).get("sha256")
            content = shell_block(product, self.prefix, base, interpreter, inventory) if name in selected else None
            updated = replace_block(raw, product, content, expected)
            self._startup[name] = updated
            # Coalesce edits when both selected products share one startup file.
            prior = next((action for action in self.actions if action.path == path), None)
            if prior is not None:
                prior.data = updated
                prior.product = "disktest,lsblk-auto"
            else:
                mode = stat.S_IMODE(path.stat().st_mode) if path.exists() else 0o600
                self.actions.append(Action(path, updated, mode, file_hash(path), product, "explicit shell activation"))
            if content is not None:
                blocks.append({"path": name, "shell": selected[name], "sha256": digest(content)})
        return blocks

    def uninstall(self, product):
        value = self.load(product)
        if not self.manifest_path(product).exists():
            if self.status(product)["state"] != "not-installed":
                raise InstallError("No managed ownership for existing " + product + " entrypoints")
            return
        self.verify_owned(product)
        self.plan_shell(product, (), "", "")
        # Deactivate first; then remove only exact files owned by this product.
        for name in sorted(value["files"], key=lambda name: (not name.startswith("bin/"), name)):
            record = value["files"][name]
            self.actions.append(Action(checked_path(self.prefix / name), None, record["mode"],
                                       record["sha256"], product, "remove unchanged owned file"))
        path = self.manifest_path(product)
        self.actions.append(Action(path, None, 0o600, file_hash(path), product, "remove ownership manifest"))


def management_wrapper(relative_script, interpreter):
    return ("""#!/bin/sh
case "$0" in /*) entry=$0 ;; *) entry=$PWD/$0 ;; esac
bindir=$(CDPATH= cd -- "${entry%/*}" && pwd -P) || exit 125
exec """ + shlex.quote(interpreter) + ' -I -S -B "$bindir/../' + relative_script +
            '" --prefix "$bindir/.." "$@"\n').encode("utf-8")


def visible_version_users(prefix, names):
    """Conservative process observation for removal, with limits disclosed."""
    directories = [str(prefix / name) for name in names]
    users = []
    if not directories:
        return users
    try:
        with os.scandir("/proc") as entries:
            for count, entry in enumerate(entries):
                if count > 65536:
                    users.append("process inventory reached bound")
                    break
                if not entry.name.isdecimal() or int(entry.name) == os.getpid():
                    continue
                try:
                    base = Path(entry.path)
                    if os.geteuid() != 0 and base.stat().st_uid != os.geteuid():
                        continue
                    with (base / "cmdline").open("rb") as stream:
                        raw = stream.read(1024 * 1024 + 1)
                    if len(raw) > 1024 * 1024:
                        users.append("unresolved process " + entry.name)
                        continue
                    # Managed wrappers deliberately retain prefix-relative
                    # absolute operands such as bin/../share in their argv.
                    # Compare normalized absolute argument paths, not arbitrary
                    # text substrings or untrusted executable resolution.
                    references = [os.path.normpath(os.fsdecode(value)) for value in raw.split(b"\0")
                                  if value.startswith(b"/")]
                    if any(path == directory or path.startswith(directory + os.sep)
                           for directory in directories for path in references):
                        users.append("active managed process " + entry.name)
                except FileNotFoundError:
                    continue
                except ProcessLookupError:
                    continue
                except (OSError, ValueError):
                    users.append("unresolved process " + entry.name)
    except OSError:
        users.append("process inventory unavailable")
    return users


def owned_version_directories(manifest, product):
    return {"/".join(PurePosixPath(name).parts[:4]) for name in manifest.get("files", {})
            if len(PurePosixPath(name).parts) >= 5 and
            PurePosixPath(name).parts[:3] == ("share", product, "versions")}


def transaction_version_directories(prefix, journal):
    """Observe version references in recorded installation actions."""
    names = set()
    for entry in journal.get("entries", []):
        try:
            relative = Path(entry["path"]).relative_to(prefix)
        except (KeyError, TypeError, ValueError):
            continue
        parts = relative.parts
        if len(parts) >= 5 and parts[0] == "share" and parts[1] in PRODUCTS and parts[2] == "versions":
            names.add("/".join(parts[:4]))
    return names


def observe_versions(prefix, product, manifest):
    """Inspect bounded direct version children without adopting unknown material."""
    directory = checked_path(prefix / "share" / product / "versions")
    recorded = owned_version_directories(manifest or {}, product)
    active = (manifest or {}).get("active_version_directory")
    rows = {name: {"directory": str(prefix / name), "state": "active" if name == active else "retained",
                   "present": False} for name in recorded}
    for name, changes in (manifest or {}).get("preserved_versions", {}).items():
        rows[name] = {"directory": str(prefix / name), "state": "modified-preserved",
                      "changed_files": changes, "present": False}
    reason = None
    try:
        with os.scandir(directory) as children:
            for count, child in enumerate(children):
                if count >= 8192:
                    raise InstallError("Version directory observation reached its bound")
                name = str(Path(child.path).relative_to(prefix))
                row = rows.setdefault(name, {"directory": child.path, "state": "unrecorded"})
                row["present"] = True
                row["directory_observed"] = child.is_dir(follow_symlinks=False)
    except FileNotFoundError:
        pass
    except (OSError, InstallError, ValueError) as error:
        reason = str(error)
    return {"versions": [rows[key] for key in sorted(rows)], "version_observation_gap": reason,
            "managed_process_observation": visible_version_users(prefix, recorded),
            "process_observation_scope": "Visible command-line references only; absence is not proof of exclusive use"}


def cleanup_plan(planner, product):
    manifest = planner.load(product)
    if not manifest["files"]:
        return []
    planner.verify_owned(product)
    active = manifest.get("active_version_directory")
    groups = {}
    for name in manifest["files"]:
        parts = PurePosixPath(name).parts
        if len(parts) >= 5 and parts[:3] == ("share", product, "versions"):
            groups.setdefault("/".join(parts[:4]), []).append(name)
    if active not in groups:
        raise InstallError("Cannot establish active version for cleanup")
    previous = [name for name in groups if name != active]
    previous.sort(key=lambda name: checked_path(planner.prefix / (name + "/launcher.json")).stat().st_mtime_ns
                  if (planner.prefix / name / "launcher.json").is_file() else 0, reverse=True)
    # Keep the active version and most recently staged prior version. A cleanup
    # transaction retains before-images; its own rollback restores removed bytes.
    removing = previous[1:]
    if visible_version_users(planner.prefix, removing):
        raise InstallError("Some obsolete versions may still be in use; cleanup deferred")
    files = dict(manifest["files"])
    for base in removing:
        for name in groups[base]:
            record = files.pop(name)
            planner.actions.append(Action(checked_path(planner.prefix / name), None,
                                           record["mode"], record["sha256"], product, "cleanup obsolete owned version"))
    if removing:
        updated = dict(manifest, files=files)
        path = planner.manifest_path(product)
        planner.actions.append(Action(path, json_bytes(updated), 0o600, file_hash(path), product, "ownership manifest"))
    return removing


def verify_installed(prefix, selections):
    """Observe the selected active command before marking a transaction committed."""
    checks = []
    planner = Planner(prefix)
    for selected in selections:
        product, expected = selected["product"], selected["selected_version"]
        observed = planner.status(product)
        if expected is None:
            if observed["state"] != "not-installed":
                raise InstallError("Removal verification failed for " + product)
            checks.append({"product": product, "active_version": None})
            continue
        if observed["state"] != "record-matches" or observed.get("version") != expected:
            raise InstallError("Installed ownership/version verification failed for " + product)
        if product == "disktest":
            entry = checked_path(prefix / "bin/disktest")
            interpreter_path(observed.get("interpreter"))
            # An isolated invocation checks the actual entry, not a PATH alias.
            with tempfile.TemporaryDirectory(prefix="disktest-install-verify-") as directory:
                environment = {"PATH": os.defpath, "HOME": directory, "LC_ALL": "C.UTF-8",
                               "XDG_STATE_HOME": str(Path(directory) / "state"),
                               "PYTHONDONTWRITEBYTECODE": "1", "TERM": "dumb"}
                result = subprocess.run([str(entry), "--version"], cwd=directory, env=environment,
                    stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30)
                if result.returncode or result.stdout.strip() != "disktest " + expected:
                    # A failed launcher can report its only useful diagnosis on stderr.
                    lines = (result.stderr.strip() or result.stdout.strip()).splitlines()
                    detail = lines[-1][-160:] if lines else "no output"
                    if not detail.isprintable():
                        detail = ascii(detail)
                    raise InstallError("Actual installed entry did not report " + expected +
                        " (exit %s): " % result.returncode + detail)
            checks.append({"product": product, "active_version": expected,
                           "entry": str(entry), "path_resolution": shutil.which("disktest"),
                           "version_verified": True})
        else:
            checks.append({"product": product, "active_version": expected})
    return checks


def shell_block(product, prefix, base, interpreter, inventory=True):
    """Emit literal reviewed shell syntax; no data becomes evaluated shell code."""
    start, end = managed_markers(product)
    command = "disktest" if product == "disktest" else "lsblk"
    entry = shlex.quote(str(prefix / "bin" / ("disktest" if product == "disktest" else "lsblk-auto")))
    if product == "lsblk-auto" or not inventory:
        body = "      command " + entry + ' "$@"\n'
    else:
        launch = shlex.quote(str(prefix / base / "launcher.py"))
        config = shlex.quote(str(prefix / base / "launcher.json"))
        python = shlex.quote(interpreter)
        body = """      (
        if [ "$#" -ne 0 ] || [ ! -t 0 ] || [ ! -t 1 ] || [ "${EUID:-$(id -u)}" -eq 0 ]; then
          exec @ENTRY@ "$@"
        fi
        trap 'exit 130' INT
        trap 'exit 143' TERM
        trap 'exit 129' HUP
        # An unavailable capability is recoverable before creating a provider.
        # Cancellation of the preflight cannot become permission to continue.
        if @PYTHON@ -I -S @LAUNCH@ --check-inventory-custody >/dev/null 2>&1; then
          :
        else
          disktools_preflight=$?
          [ "$disktools_preflight" -eq 125 ] || exit "$disktools_preflight"
          exec @ENTRY@ "$@"
        fi
        # Isolated shell state preserves the deliberately selected current lsblk.
        # The child is gated until the executable owns its process ancestry.
        umask 077
        disktools_gate_dir=$(mktemp -d "${TMPDIR:-/tmp}/disktools-inventory.XXXXXXXX") || exit 125
        disktools_gate=$disktools_gate_dir/ready
        mkfifo "$disktools_gate" || { rmdir "$disktools_gate_dir"; exit 125; }
        # A read/write descriptor avoids an unbounded FIFO-open wait if exec
        # or supervisor initialization fails before opening the writer.
        exec 9<> "$disktools_gate" || { rm -f -- "$disktools_gate"; rmdir "$disktools_gate_dir"; exit 125; }
        disktools_child=
        trap 'if [ -n "$disktools_child" ]; then wait "$disktools_child" 2>/dev/null; fi; rm -f -- "$disktools_gate"; rmdir -- "$disktools_gate_dir" 2>/dev/null' EXIT
        (
          trap 'rm -f -- "$disktools_gate"; rmdir -- "$disktools_gate_dir" 2>/dev/null' EXIT
          IFS= read -r -t 5 disktools_token <&9 || exit 125
          exec 9>&-
          [ "$disktools_token" = go ] || exit 125
          export DISKTEST_LAUNCH_DEPTH=1
          if [ -n "${BASH_VERSION-}" ]; then shopt -s expand_aliases; fi
          # Fixed literal only: no pathname, argument or user data is evaluated.
          eval 'lsblk' < /dev/null
        ) &
        disktools_child=$!
        exec 9>&-
        exec @PYTHON@ -I -S @LAUNCH@ --config @CONFIG@ --adopt-provider "$disktools_child" --gate "$disktools_gate" --
      )
"""
        replacements = {"ENTRY": entry, "PYTHON": python, "LAUNCH": launch, "CONFIG": config}
        body = re.sub(r"@(ENTRY|PYTHON|LAUNCH|CONFIG)@", lambda match: replacements[match.group(1)], body)
    return (start + "# Existing unmanaged aliases/functions retain precedence. Reloads replace only this managed function.\n" +
            "if ! alias " + command + " >/dev/null 2>&1; then\n" +
            '  case "$(typeset -f ' + command + ' 2>/dev/null)" in\n' +
            '    ""|*"local __disktools_managed_09="*)\n' +
            "    function " + command + " {\n" +
            "      local __disktools_managed_09=" + product + "\n" + body +
            "    }\n    ;;\n  esac\nfi\n" + end).encode("utf-8")


def release_asset(product, tag, expected_sha256=None, allow_prerelease=False, opener=None, *, portable=None, local=None):
    """Acquire one exact product asset; never consult repository-wide latest."""
    opener = opener or urllib.request.urlopen
    if product == "disktest":
        if not re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+(?:-[0-9A-Za-z.-]+)?", tag):
            raise InstallError("DiskTest download requires an exact vMAJOR.MINOR.PATCH tag")
        asset_name = "DiskTest-" + tag[1:] + "-python.zip"
    elif product == "lsblk-auto" and tag == "adaptive-lsblk-v2.0.0":
        asset_name = "lsblk-auto-2.0.zip"
        expected_sha256 = expected_sha256 or COMPANION_SHA256
    else:
        raise InstallError("Unsupported product tag")
    if expected_sha256 is not None and not re.fullmatch(r"[0-9a-f]{64}", expected_sha256):
        raise InstallError("Expected a 64-character SHA-256 for the selected archive")
    def fetch(url, limit):
        request = urllib.request.Request(url, headers={"User-Agent": "DiskTools-explicit-installer/1",
                                                       "Accept": "application/vnd.github+json"})
        with opener(request, timeout=30) as response:
            data = response.read(limit + 1)
        if len(data) > limit:
            raise InstallError("Download exceeds supported bounds")
        return data
    base = "https://api.github.com/repos/Julesc013/disktest/releases/tags/"
    release = load_record(fetch(base + tag, 1024 * 1024))
    if (not isinstance(release, dict) or release.get("tag_name") != tag or release.get("draft") is not False or
            type(release.get("prerelease")) is not bool or release["prerelease"] and not allow_prerelease or
            not isinstance(release.get("assets"), list)):
        raise InstallError("Selected release is mismatched, draft or unapproved prerelease")

    def asset(name, pin=None):
        matches = [a for a in release["assets"] if isinstance(a, dict) and a.get("name") == name]
        url = "https://github.com/Julesc013/disktest/releases/download/" + tag + "/" + name
        if len(matches) != 1 or matches[0].get("browser_download_url") != url:
            raise InstallError("Exact product asset is missing or ambiguous")
        row = matches[0]
        size, reported = row.get("size"), row.get("digest")
        if type(size) is not int or not 0 < size <= MAX_SOURCE_ARCHIVE or row.get("state", "uploaded") != "uploaded":
            raise InstallError("Published asset is incomplete or too large")
        if pin is None:
            if row.get("state") != "uploaded" or not isinstance(reported, str) or not re.fullmatch("sha256:[a-f0-9]{64}", reported):
                raise InstallError("GitHub did not supply a usable digest for " + name + ". Supply --expected-sha256 or retry.")
            pin = reported[7:]
        if reported is not None and reported != "sha256:" + pin:
            raise InstallError("Published asset differs from the selected identity")
        return url, pin, size

    if portable is not None:
        _, expected, size = asset("DiskTest-" + tag[1:] + ".pyz")
        if len(portable) != size or digest(portable) != expected:
            raise InstallError("Portable application differs from the published release")
        if local is not None:
            return portable
    url, expected, size = asset(asset_name, expected_sha256)
    raw = fetch(url, size) if local is None else local
    if digest(raw) != expected or len(raw) != size:
        raise InstallError("Downloaded asset differs from the selected identity")
    return raw


def _disk_tree(members):
    roots = {PurePosixPath(name).parts[0] for name in members}
    if len(roots) != 1:
        raise InstallError("DiskTest package must contain one product root")
    top = roots.pop()
    prefix = top + "/"
    files = {name[len(prefix):]: data for name, data in members.items() if name.startswith(prefix)}
    return top, files


def _installation_files(files):
    required = STATION_FILES
    if "source/disktest/inventory_custody.py" in files:
        required = required - {"tools/inventory_custody.py"}
    if not required.issubset(files) or "source/disktest/version.py" not in files:
        raise InstallError("Incomplete source archive. Select the full DiskTest Python ZIP or an exact release tag.")
    return {k: v for k, v in files.items() if _station_file(k)}


def _declared_release(data):
    # Untrusted metadata may select only a literal public release, never code.
    header = b'"""Authoritative DiskTest application version."""\n'
    if data.startswith(header):
        data = data[len(header):]
    match = re.fullmatch(rb'VERSION = "([0-9]+[.][0-9]+[.][0-9]+(?:-rc[.][0-9]+)?)"\n?',data[:96])
    if not match or len(data) > 96:
        raise InstallError("Missing release version. Select the official DiskTest Python ZIP or a version tag.")
    return match.group(1).decode("ascii")


def stage_disktest(path, destination, pin, *, check_release=False):
    """Read the selected file once. Only explicitly selected inputs enter the planner."""
    raw = read_file(path, limit=MAX_SOURCE_ARCHIVE)
    if pin is not None and digest(raw) != pin:
        raise InstallError("Local archive differs from expected SHA-256")
    members = safe_members(raw, local_source=True)
    if "__main__.py" in members and "disktest/version.py" in members:
        version = _declared_release(members["disktest/version.py"])
        if any(name.startswith("station/") for name in members):
            if check_release:
                release_asset("disktest", "v"+version, allow_prerelease=True, portable=raw, local=raw)
            files = {"run.py": members["__main__.py"]}
            for name, data in members.items():
                if name in ("__main__.py", "disktest/_build.json"):
                    continue
                if name.startswith("disktest/"):
                    files["source/" + name] = data
                elif name in {"station/" + key for key in
                              ("install.py", "tools/disktest_launcher.py", "tools/inventory_custody.py",
                               "RELEASE_MANIFEST.json", "SHA256SUMS")}:
                    files[name[8:]] = data
                else:
                    raise InstallError("Unexpected portable member: " + name)
            if not (STATION_FILES | {"RELEASE_MANIFEST.json", "SHA256SUMS"}).issubset(files):
                raise InstallError("Incomplete portable installer")
            _package_records(files, version, "run.py", station=True)
            target = destination / "portable"
            for name, data in files.items():
                atomic_write(target / name, data, 0o644)
            return target
        # Legacy portable archives did not include setup. Authenticate those
        # against the published release before acquiring the matching ZIP.
        uploaded = release_asset("disktest", "v"+version, allow_prerelease=True, portable=raw)
        return unpack_disktest(uploaded, destination, version)
    top, files = _disk_tree(members)
    packaged = bool({"RELEASE_MANIFEST.json", "SHA256SUMS"}.intersection(files)) or top.endswith("-python")
    if not packaged and (not top.startswith("disktest-") or "pyproject.toml" not in files):
        raise InstallError("Select a DiskTest source ZIP, Python ZIP, portable PYZ or exact version tag")
    version = None
    if check_release:
        version_data = files.get("source/disktest/version.py")
        if not version_data:
            raise InstallError("This older archive requires an independently selected --expected-sha256")
        version = _declared_release(version_data)
        if packaged:
            release_asset("disktest", "v"+version, allow_prerelease=True, local=raw)
        else:
            uploaded = release_asset("disktest", "v"+version, allow_prerelease=True)
            selected = _installation_files(files)
            top, files = _package_tree(uploaded)
            if selected != _installation_files(files):
                raise InstallError("Source installation files differ from the published release")
    if packaged or check_release:
        return _unpack_package(top, files, destination, version)
    target = destination / "source"
    for name, data in _installation_files(files).items():
        atomic_write(target/name, data, 0o644)
    return target


def _package_tree(raw):
    if len(raw) > MAX_SOURCE_ARCHIVE:
        raise InstallError("DiskTest source archive exceeds its bounded acquisition size")
    return _disk_tree(safe_members(raw))


def unpack_disktest(raw, destination, expected_version=None):
    return _unpack_package(*_package_tree(raw), destination, expected_version)


def _package_records(files, version, entry, *, station=False):
    manifest = load_record(files["RELEASE_MANIFEST.json"])
    if (not isinstance(manifest, dict) or type(manifest.get("schema")) is not int or manifest["schema"] != 1
            or manifest.get("version") != version or not isinstance(manifest.get("files"), list)
            or any(not isinstance(item, dict) or not isinstance(item.get("path"), str) for item in manifest["files"])):
        raise InstallError("Invalid release manifest member inventory")
    records = {item["path"]: item for item in manifest["files"]}
    expected = {name for name in records if not station or _station_file(name)
                or name == "disktest.py" or name.startswith("disktest_core/")}
    if len(records) != len(manifest["files"]) or set(files) != expected | {"RELEASE_MANIFEST.json", "SHA256SUMS"}:
        raise InstallError("Package members do not exactly match its manifest")
    hashes = {"RELEASE_MANIFEST.json": digest(files["RELEASE_MANIFEST.json"])}
    for name, record in records.items():
        checksum = record.get("sha256")
        if (name in ("RELEASE_MANIFEST.json", "SHA256SUMS") or not isinstance(checksum, str)
                or not re.fullmatch("[0-9a-f]{64}", checksum) or type(record.get("bytes")) is not int
                or record.get("mode") not in ("100644", "100755")
                or name in expected and (checksum != digest(files[name]) or record["bytes"] != len(files[name]))):
            raise InstallError("Package member identity differs: " + name)
        hashes[name] = checksum
    if entry not in files or manifest.get("runtime_sha256") != digest(files[entry]):
        raise InstallError("Runtime hash differs from release identity")
    sums = "".join(hashes[name] + "  " + name + "\n" for name in sorted(hashes)).encode("utf-8")
    if files["SHA256SUMS"] != sums:
        raise InstallError("Package checksum manifest differs")
    return records


def _unpack_package(top, files, destination, expected_version):
    if "RELEASE_MANIFEST.json" not in files or "SHA256SUMS" not in files:
        raise InstallError("Incomplete release ZIP. Download the full DiskTest Python ZIP again.")
    entries = {"run.py", "disktest.py"}.intersection(files)
    if len(entries) != 1 or "install.py" not in files:
        raise InstallError("Unsupported DiskTest release manifest")
    entry = entries.pop()
    version = runtime_version(files.get("source/disktest/version.py", files.get("disktest_core/version.py", files[entry])))
    if (top != "DiskTest-" + version + "-python" or
            expected_version is not None and version != expected_version):
        raise InstallError("Package and selected runtime versions disagree")
    records = _package_records(files, version, entry)
    target = Path(destination) / top
    for name, data in files.items():
        atomic_write(target / name, data, int(records.get(name, {}).get("mode", "100644"), 8) & 0o777)
    return target


def requested_shells(value, product, planner, bashrc, zshrc):
    if value is None:
        return [(item["shell"], Path(item["path"])) for item in planner.load(product)["shell_blocks"]]
    result = []
    if value in ("bash", "both"):
        result.append(("bash", Path(bashrc).expanduser()))
    if value in ("zsh", "both"):
        result.append(("zsh", Path(zshrc).expanduser()))
    return result


def observe_status(prefix, scope, products):
    planner = Planner(prefix)
    active_path = prefix / "share/disktools/active.json"
    pending = {"path": str(active_path), "state": "none-observed"}
    try:
        raw = read_file(checked_path(active_path), missing=True)
        if raw is not None:
            record = load_record(raw)
            if (not isinstance(record, dict) or type(record.get("schema")) is not int or record.get("schema") != SCHEMA or
                    not isinstance(record.get("id"), str) or
                    re.fullmatch(r"[0-9]{8}T[0-9]{6}Z-[a-f0-9]{12}", record["id"]) is None):
                raise InstallError("Invalid active transaction record")
            pending.update(state="active-record-observed", transaction=record["id"])
    except (OSError, InstallError, ValueError, TypeError) as exc:
        pending.update(state="unavailable", reason=str(exc))
    # Inspect history names independently from recoverable journals. No
    # implicit recovery or deletion follows an incomplete explicit purge.
    pending_purges = []
    history_gap = None
    try:
        with os.scandir(checked_path(prefix / "share/disktools/transactions")) as entries:
            for count, entry in enumerate(entries):
                if count >= 8192:
                    raise InstallError("Retained history observation reached its bound")
                if entry.name.startswith("purge-pending-"):
                    pending_purges.append(entry.path)
    except FileNotFoundError:
        pass
    except (OSError, InstallError) as error:
        history_gap = str(error)
    observations = [planner.status(product) for product in products]
    attention = (pending["state"] != "none-observed" or pending_purges or history_gap or any(row["state"] not in ("record-matches", "not-installed")
                                                           for row in observations))
    return {"schema": SCHEMA, "action": "status", "status": "attention" if attention else "observed",
            "prefix": str(prefix), "scope": scope, "products": observations, "active_transaction": pending,
            "pending_history_purges": sorted(pending_purges), "history_observation_gap": history_gap,
            "writes_performed": False, "executables_launched": False, "physical_target_accessed": False,
            "observation_scope": "Read-only unlocked snapshot of recorded installation; not a trust, custody or mutation decision"}


def choose_setup_scope(products, prefixes=None):
    """Discover standard locations without writes, locks or execution.

    A returned scope selects a preview only. The existing planner and
    transaction engine still own every source, ownership and APPLY check.
    """
    prefixes = prefixes or {"user": Path.home() / ".local", "system": Path("/usr/local")}
    observations = {}
    print("Discovering standard managed installation locations (read-only)")
    for scope, prefix in prefixes.items():
        print("%s: %s" % (scope, json.dumps(str(prefix))))
        try:
            observed = observe_status(checked_path(prefix), scope, products)
        except (OSError, InstallError, ValueError, TypeError) as error:
            print("  Observation unavailable: " + json.dumps(str(error)))
            continue
        observations[scope] = observed
        print("  Installation status: " + observed["status"])
        for row in observed["products"]:
            print("  %s: %s; recorded version %s" % (row["product"], row["state"],
                                                      json.dumps(row.get("version"))))
            for entry in row["entrypoints"]:
                resolved = entry.get("path_resolution")
                different = resolved and os.path.abspath(resolved) != os.path.abspath(entry["path"])
                print("    launcher %s; PATH %s%s" %
                      (json.dumps(entry["path"]), json.dumps(resolved),
                       " (different PATH candidate; may be shadowed)" if different else ""))
    print("PATH lookup is not a shell alias, function or command-cache observation.")
    print("Other portable/custom locations require an explicit --prefix.")
    eligible_defaults = (len(observations) == len(prefixes) and
                         all(row["status"] == "observed" for row in observations.values()))
    managed = [scope for scope, observed in observations.items()
               if any(row["state"] == "record-matches" for row in observed["products"])]
    default = None
    if eligible_defaults and os.geteuid() != 0:
        if not managed:
            default = "user"
        elif managed == ["user"]:
            default = "user"
        # A system maintenance choice requires explicit elevated invocation.
    if len(managed) > 1:
        print("Multiple managed copies detected; choose which installation to maintain.")
    if os.geteuid() != 0:
        print("System changes require a separately and explicitly elevated invocation.")
    try:
        answer = input("Select installation scope (user/system/cancel) [%s]: " %
                       (default or "cancel")).strip().lower()
    except (EOFError, KeyboardInterrupt):
        return None
    answer = answer or default
    if answer == "cancel" or answer is None:
        return None
    if answer not in prefixes:
        print("Unknown scope; no plan applied.")
        return None
    return answer


def main(argv=None, *, default_source=None, system_setup=None):
    example = "0.9.0-rc.23"  # Help is available before any source is selected.
    parser = argparse.ArgumentParser(
        usage="%(prog)s [action] [TAG_OR_PATH] [options]",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        description=f"""Install or maintain DiskTest and Adaptive LSBLK on Linux.

First install from the verified, extracted folder
  python3 -I -S install.py setup --scope user

From a managed installation, use the same actions with disktest
  disktest status
  disktest setup v{example}
  disktest update ./DiskTest-{example}.pyz
  disktest upgrade ./DiskTest-{example}-python.zip --apply

Review the preview. Type APPLY to confirm or Enter to cancel.
Use status to see what is installed, or doctor --smoke to check it.
For workshop use, follow the system guide in docs/INSTALLATION.md.""",
        epilog="For a movable installation use setup --scope portable --prefix PATH.")
    parser.add_argument("action", nargs="?", default="setup" if argv is None and len(sys.argv) == 1 and sys.stdin.isatty() else "install",
                        choices=("setup", "update", "install", "upgrade", "reinstall", "repair", "reset", "status", "doctor", "cleanup", "uninstall", "remove", "recover", "rollback", "purge"))
    parser.add_argument("selection", nargs="?", metavar="TAG_OR_PATH",
                        help="Exact release tag, Python ZIP, repository ZIP, portable PYZ or source directory")
    parser.add_argument("--product", choices=PRODUCTS + ("both",), default="disktest")
    parser.add_argument("--scope", choices=STORAGE_SCOPES,
                        help="Interactive setup discovers standard copies; noninteractive ordinary accounts default to user")
    parser.add_argument("--prefix", action="append", help="Explicit destination; custom Scripts directories are supported")
    parser.add_argument("--source", action="append", help="Local source, ZIP or portable PYZ. Untrusted system archives are matched online.")
    parser.add_argument("--lsblk-package", type=Path, help="Original unchanged lsblk-auto-2.0.zip")
    parser.add_argument("--interpreter", help="Explicit available Python 3.8+ interpreter (otherwise current Python, or recorded Python for repair/reinstall/reset)")
    providers = parser.add_mutually_exclusive_group()
    providers.add_argument("--provider", help="Reference an externally owned executable; never replace it")
    providers.add_argument("--native-inventory", action="store_true", help="Use native fallback instead of a configured provider")
    inventory_mode = parser.add_mutually_exclusive_group()
    inventory_mode.add_argument("--no-inventory", action="store_true", default=None,
                                help="Disable automatic startup advisory inventory; explicit action remains available")
    inventory_mode.add_argument("--inventory-mode", choices=("auto", "none"),
                                help="Set or reset startup advisory default; omitted preserves a recorded choice")
    for product in PRODUCTS:
        parser.add_argument("--" + product + "-shell", choices=("none", "bash", "zsh", "both"), help="Explicit activation; omitted preserves prior product activation")
    parser.add_argument("--bashrc", default=str(Path.home() / ".bashrc"), help="Explicit Bash profile/startup file to edit")
    parser.add_argument("--zshrc", default=str(Path(os.environ.get("ZDOTDIR") or Path.home()) / ".zshrc"), help="Explicit Zsh profile/startup file; respects ZDOTDIR")
    parser.add_argument("--download-tag", action="append", help="Exact product tag. Check the published digest automatically")
    parser.add_argument("--expected-sha256", action="append", help="Optional additional SHA-256 pin for the selected file")
    parser.add_argument("--allow-prerelease", action="store_true", help="Permit an explicitly selected prerelease tag")
    parser.add_argument("--transaction", help="Recorded identifier for explicit rollback")
    parser.add_argument("--confirm-purge", help="Exact selected rolled-back transaction ID; required together with --apply for purge")
    parser.add_argument("--non-interactive", action="store_true", help="Never ask questions. Use --apply to commit.")
    consent = parser.add_mutually_exclusive_group()
    consent.add_argument("--dry-run", action="store_true", help="Preview only, without prompting")
    consent.add_argument("--apply", action="store_true", help="Apply the displayed changes; default is a read-only preview")
    parser.add_argument("--allow-downgrade", action="store_true", help="Explicitly permit selecting an older version in install, upgrade or setup")
    parser.add_argument("--replace-modified", action="store_true",
                        help="Repair only: deliberately replace modified originally recorded files, retaining exact transaction before-images")
    parser.add_argument("--details", action="store_true", help="Show the full file/action list")
    parser.add_argument("--smoke", action="store_true", help="Doctor: also execute the verified installed version command")
    parser.add_argument("--json", action="store_true", help="Emit the preview/result as JSON")
    args = parser.parse_intermixed_args(argv)
    if args.action == "update":
        args.action = "setup"
    interactive = not (args.non_interactive or args.dry_run or args.apply or args.json) and sys.stdin.isatty()
    try:
        def single(values, option):
            if values is None:
                return None
            if len(values) != 1 or not values[0].strip():
                raise InstallError("Provide one nonempty value for " + option)
            return values[0]
        # Older management wrappers supply their prefix before the caller's
        # options. Accept a repeated identical location, never a redirection.
        destinations = {os.path.abspath(value) for value in args.prefix or () if value.strip()}
        if args.prefix and (len(destinations) != 1 or any(not value.strip() for value in args.prefix)):
            raise InstallError("Choose one installation destination with --prefix")
        args.prefix = Path(args.prefix[0]) if args.prefix else None
        source_arg = single(args.source, "--source")
        args.source = Path(source_arg) if source_arg else None
        args.download_tag = single(args.download_tag, "--download-tag")
        args.expected_sha256 = single(args.expected_sha256, "--expected-sha256")
        if args.selection is not None:
            if not args.selection.strip():
                raise InstallError("Empty installation source. Specify a version or a path.")
            if args.source is not None or args.download_tag or args.product != "disktest":
                raise InstallError("Choose one DiskTest tag or path")
            if re.fullmatch(r"v?[0-9]+[.][0-9]+[.][0-9]+(?:-rc[.][0-9]+)?", args.selection):
                args.download_tag = "v" + args.selection.lstrip("v")
                args.allow_prerelease = "-rc." in args.selection
            else:
                args.source = Path(args.selection)
        if args.source is not None and args.download_tag:
            raise InstallError("Choose one local source or one release tag")
        # Old callers supply --source even during removal. Removal must never open it.
        if (args.selection is not None or args.download_tag or args.expected_sha256 is not None) and args.action not in (
                "setup", "install", "upgrade", "reinstall", "repair", "reset"):
            raise InstallError(args.action + " uses the recorded installation. Omit the source selection.")
        if args.expected_sha256 is not None and not re.fullmatch(r"[a-f0-9]{64}", args.expected_sha256):
            raise InstallError("Expected a 64-character SHA-256 for the selected archive")
        if args.action == "remove":
            args.action = "uninstall"
        if args.confirm_purge and args.action != "purge":
            raise InstallError("--confirm-purge is reserved for explicit history purge")
        if args.replace_modified and args.action != "repair":
            raise InstallError("--replace-modified is reserved for explicit same-version repair")
        if args.smoke and args.action != "doctor":
            raise InstallError("--smoke applies only to doctor")
        explicit_scope = args.scope
        if args.scope is None:
            if args.prefix is not None:
                args.scope = "custom"
            elif args.action == "setup" and interactive:
                selected = list(PRODUCTS) if args.product == "both" else [args.product]
                args.scope = choose_setup_scope(selected)
                if args.scope == "system" and system_setup is not None and os.geteuid() != 0:
                    return system_setup("setup")
                if args.scope is None:
                    print("Installation cancelled; no changes made.")
                    return 0
            elif os.geteuid() == 0:
                raise InstallError("Root installation requires explicit --scope system/user/portable or --prefix")
            else:
                args.scope = "user"
        if args.scope == "custom" and args.prefix is None:
            raise InstallError("Custom installation requires --prefix")
        prefix = args.prefix or ({"user": Path.home() / ".local", "system": Path("/usr/local"),
                                  "portable": Path.cwd() / "disktools"}.get(args.scope))
        prefix = checked_path(prefix)
        if (explicit_scope is None and args.prefix is not None and args.product != "lsblk-auto"
                and args.action in ("install", "upgrade", "repair", "reinstall", "setup", "reset")):
            # disktest-manage re-enters through --prefix. That does not mean
            # the operator requested a different storage layout.
            args.scope = Planner(prefix).load("disktest").get("storage_scope") or args.scope
        if args.scope == "system" and os.geteuid() != 0 and args.action not in ("status", "doctor"):
            raise InstallError("System installation requires an explicitly elevated invocation. "
                               "For the downloaded release choose 6 in its menu or use run.py setup --scope system.")
        products = list(PRODUCTS) if args.product == "both" else [args.product]
        if args.action in ("status", "doctor"):
            if (args.apply or args.transaction or args.download_tag or args.provider or args.native_inventory or
                    args.no_inventory or args.inventory_mode or args.disktest_shell or args.lsblk_auto_shell):
                raise InstallError("Status is read-only and does not accept install/recovery selections")
            result = observe_status(prefix, args.scope, products)
            if explicit_scope is None and products == ["disktest"]:
                recorded_scope = result["products"][0].get("storage_scope")
                if recorded_scope in STORAGE_SCOPES:
                    result["scope"] = recorded_scope
            if args.action == "doctor":
                result["action"] = "doctor"
                result["checks"] = []
                for row in result["products"]:
                    if row["state"] == "record-matches":
                        recorded = row.get("interpreter")
                        try:
                            interpreter_path(recorded)
                            result["checks"].append({"product": row["product"], "interpreter": recorded, "status": "available"})
                        except (InstallError, OSError, ValueError) as error:
                            result["status"] = "attention"
                            result["checks"].append({"product": row["product"], "status": "attention", "reason": str(error)})
                        for entry in row["entrypoints"]:
                            resolved = entry.get("path_resolution")
                            if not resolved or Path(resolved).resolve() != Path(entry["path"]).resolve():
                                result["checks"].append({"entry": entry["path"], "PATH": resolved, "status": "shadowed or not on PATH"})
                result["native_tools"] = {name: shutil.which(name, path=os.defpath + ":/usr/sbin:/sbin") for name in
                    ("lsblk", "smartctl", "fio", "dd", "blockdev", "sg_sync", "wipefs", "parted", "mkfs.ext4", "e2fsck")}
                if args.smoke:
                    if result["status"] != "observed" or not all(row["state"] == "record-matches" for row in result["products"]):
                        raise InstallError("Doctor smoke needs a complete verified installation and no pending transaction")
                    result["verification"] = verify_installed(prefix, [{"product": row["product"],
                        "selected_version": row["version"]} for row in result["products"]])
                    result["executables_launched"] = True
            if args.json:
                print(json.dumps(result, indent=2, sort_keys=True))
            else:
                print("DiskTest " + args.action + " — " + str(prefix))
                print("Scope: " + result["scope"])
                for row in result["products"]:
                    print("%s: %s (recorded version %s)" % (row["product"], row["state"], json.dumps(row.get("version"))))
                    if row.get("reason"):
                        print("  Reason: " + json.dumps(row["reason"]))
                    for field, label in (("active_version_directory", "Active version directory"),
                                         ("interpreter", "Recorded interpreter"), ("core_inventory", "Core advisory default")):
                        if row.get(field) is not None:
                            print("  %s: %s" % (label, json.dumps(row[field])))
                    if row.get("core_inventory_supported") is False:
                        print("  Core advisory choice is saved for a later core; selected launcher supports legacy inventory only.")
                    if row.get("provider") is not None:
                        print("  Recorded provider: " + json.dumps(row["provider"], sort_keys=True))
                    elif row["product"] == "disktest" and row["state"] == "record-matches":
                        print("  Recorded provider: native inventory (no external/managed reference)")
                    for item in row["entrypoints"]:
                        print("  Entry: %s | PATH: %s" % (json.dumps(item["path"]), json.dumps(item["path_resolution"])))
                        resolved = item.get("path_resolution")
                        if not resolved or Path(resolved).resolve() != Path(item["path"]).resolve():
                            print("    Use the explicit entry path or check command precedence in the invoking shell.")
                    for version in row.get("versions", []):
                        print("  Version: %s%s | %s" % (version["state"], " (missing)" if not version["present"] else "", json.dumps(version["directory"])))
                    if row.get("version_observation_gap"):
                        print("  Version inspection incomplete: " + json.dumps(row["version_observation_gap"]))
                    for message in row.get("managed_process_observation", []):
                        print("  Process: " + json.dumps(message))
                    for block in row["shell_blocks"]:
                        print("  Shell: %s | %s | %s" % (block["shell"], block["state"], json.dumps(block["path"])))
                    for item in row["files"] + row["shell_blocks"]:
                        if item["state"] != "record-matches":
                            print("  %s: %s" % (item["state"], json.dumps(item["path"])))
                if args.action == "doctor":
                    for row in result["checks"]:
                        print("  " + row["status"] + ": " + str(row.get("reason") or row.get("entry") or row.get("interpreter")))
                    missing = [name for name, value in result["native_tools"].items() if not value]
                    print("Native tools missing: " + (", ".join(missing) or "none in this inventory"))
                    print("Shell aliases/functions outside this process require an operator check. No drive commands executed.")
                pending = result["active_transaction"]
                print("Transaction: " + pending["state"] + (" " + json.dumps(pending["transaction"]) if "transaction" in pending else ""))
                for path in result["pending_history_purges"]:
                    print("Incomplete explicit history purge; inspect: " + json.dumps(path))
                if result["history_observation_gap"]:
                    print("History observation incomplete: " + json.dumps(result["history_observation_gap"]))
                print("No changes. Use --json for recorded configuration, paths and file observations.")
            return 2 if result["status"] == "attention" else 0
        if args.action == "purge":
            if args.download_tag or args.provider or args.native_inventory or args.no_inventory or args.inventory_mode or args.disktest_shell or args.lsblk_auto_shell:
                raise InstallError("Purge uses selected rolled-back history only; omit installation selections")
            if args.apply:
                if not args.transaction or args.confirm_purge != args.transaction:
                    raise InstallError("Purge needs an exact --transaction and matching --confirm-purge with --apply")
                with Transaction(prefix) as transaction:
                    result = transaction.purge_history(args.transaction, products, apply=True, confirmation=args.confirm_purge)
            else:
                result = Transaction(prefix).purge_history(args.transaction, products)
            if args.json:
                print(json.dumps(result, indent=2, sort_keys=True))
            else:
                print("Installation history purge: " + result["status"])
                print("Transaction: " + result["transaction"])
                print("Verified history images: %d (%d bytes)" % (len(result["paths"]), sum(row["bytes"] for row in result["paths"])))
                print(result["scope"])
                if not args.apply:
                    print("Irreversible apply requires the matching --confirm-purge ID and --apply. No history removed.")
            return 0
        # A managed command supplies its prefix. Report the recorded layout
        # without letting a missing or damaged record prevent recovery, or
        # using the display value to choose a destination or grant permission.
        reported_scope = args.scope
        if (args.action in ("recover", "rollback", "uninstall") and explicit_scope is None
                and products == ["disktest"]):
            try:
                recorded = Planner(prefix).load("disktest").get("storage_scope")
                if recorded in STORAGE_SCOPES:
                    reported_scope = recorded
            except (InstallError, OSError, ValueError, TypeError):
                pass
        if args.action in ("recover", "rollback"):
            if args.action == "rollback" and not args.transaction:
                raise InstallError("Rollback requires an explicit --transaction identifier")
            if not args.apply:
                result = Transaction(prefix).preview_recovery(args.transaction, rollback=args.action == "rollback")
            else:
                with Transaction(prefix) as transaction:
                    _directory, journal = transaction.recovery_record(args.transaction, empty_ok=args.action != "rollback")
                    if journal and visible_version_users(prefix, transaction_version_directories(prefix, journal)):
                        raise InstallError("Managed runtime may still be in use; finish work before transaction recovery")
                    result = transaction.recover(args.transaction, rollback=args.action == "rollback")
            result["scope"] = reported_scope
            if args.apply and result.get("status") in ("rolled-back", "committed", "unchanged"):
                observed = observe_status(prefix, args.scope, products)
                if observed["status"] != "observed":
                    result["status"] = "verification-attention"
                else:
                    try:
                        result["verification"] = verify_installed(prefix, [{"product": row["product"],
                            "selected_version": row.get("version")} for row in observed["products"]])
                        result["verified"] = True
                    except (InstallError, OSError, subprocess.SubprocessError) as error:
                        result.update(status="verification-attention", reason=str(error), verified=False)
            print(json.dumps(result, indent=2))
            return 0 if result.get("status") not in ("rollback-pending", "committed-with-edits", "verification-attention") else 2
        if args.download_tag and len(products) != 1:
            raise InstallError("Acquire each exact product release separately")
        maintaining = args.action in ("repair", "reinstall", "reset")
        installing = args.action in ("install", "upgrade", "setup") or maintaining
        if maintaining and products != ["disktest"]:
            raise InstallError("Repair/reinstall/reset select the independently managed DiskTest product only")
        if args.action in ("repair", "reset") and (args.provider or args.native_inventory or args.no_inventory or
                                                  args.inventory_mode or args.disktest_shell or args.lsblk_auto_shell):
            raise InstallError("Repair/reset uses recorded activation and its own explicit settings scope; omit other launcher selections")
        if not installing and args.download_tag:
            raise InstallError("Removal/cleanup uses recorded ownership only; omit --download-tag")
        administrator = installing and os.geteuid() == 0
        if administrator:
            checked_path(Path(__file__))
        with tempfile.TemporaryDirectory(prefix="disktools-source-") as temporary:
            source, package = args.source or default_source or Path(__file__).resolve().parent, args.lsblk_package
            if args.download_tag:
                raw = release_asset(args.product, args.download_tag, args.expected_sha256, args.allow_prerelease)
                if args.product == "disktest":
                    source = unpack_disktest(raw, Path(temporary), args.download_tag[1:])
                else:
                    package = Path(temporary) / "lsblk-auto-2.0.zip"
                    package.write_bytes(raw)
            elif installing and source.is_file():
                check_release = False
                if administrator and args.expected_sha256 is None:
                    try:
                        checked_path(source)
                    except InstallError:
                        check_release = True
                source = stage_disktest(source, Path(temporary), args.expected_sha256, check_release=check_release)
            elif installing:
                if not source.is_dir():
                    raise InstallError("DiskTest source not found: " + str(source) + ". Select a version, directory or archive.")
                if administrator:
                    checked_path(source)
                if args.expected_sha256:
                    raise InstallError("An archive SHA-256 cannot establish the identity of a loose source directory")
            planner = Planner(prefix)
            # Removing recorded bytes and shell blocks does not depend on the
            # interpreter that was selected when the product was installed.
            interpreter = (interpreter_path(args.interpreter or
                (planner.load("disktest").get("interpreter") if maintaining else None) or sys.executable)
                if installing else None)
            selected_products = []
            # Installing both explicitly creates the independent companion first.
            for product in reversed(products):
                previous_version = planner.load(product).get("version")
                if args.action == "cleanup":
                    cleanup_plan(planner, product)
                    selected_products.append({"product": product, "recorded_version": previous_version, "selected_version": previous_version})
                    continue
                if args.action == "uninstall":
                    manifest = planner.load(product)
                    active_dirs = owned_version_directories(manifest, product)
                    if visible_version_users(prefix, active_dirs):
                        raise InstallError("Managed runtime may still be in use; finish work before removal")
                    planner.uninstall(product)
                    selected_products.append({"product": product, "recorded_version": previous_version, "selected_version": None})
                    continue
                if args.action == "upgrade" and not previous_version:
                    raise InstallError("No managed version to upgrade; use setup or install")
                if maintaining and not previous_version:
                    raise InstallError("No managed DiskTest version; use setup or install")
                if maintaining and visible_version_users(prefix, owned_version_directories(planner.load(product), product)):
                    raise InstallError("Managed runtime may still be in use; finish work before " + args.action)
                shells = requested_shells(getattr(args, product.replace("-", "_") + "_shell"), product,
                                          planner, args.bashrc, args.zshrc)
                if product == "lsblk-auto":
                    planner.install_companion(package or source / "releases/alsblk/2.0.0/lsblk-auto-2.0.zip", interpreter, shells)
                else:
                    resetting = args.action == "reset"
                    planner.install_disktest(source, interpreter, "" if args.native_inventory or resetting else args.provider,
                                             False if args.no_inventory or resetting else None, shells,
                                             "auto" if resetting else args.inventory_mode, repair=args.action == "repair",
                                             replace_modified=args.replace_modified, storage_scope=args.scope)
                planned = next(action for action in planner.actions if action.path == planner.manifest_path(product))
                manifest = load_record(planned.data)
                selected_version = manifest["version"]
                if maintaining and selected_version != previous_version:
                    raise InstallError(args.action.capitalize() + " requires the recorded version " + previous_version +
                                       "; use upgrade or select the exact matching release")
                if args.action in ("setup", "upgrade", "install") and previous_version and not args.allow_downgrade:
                    def order(value):
                        numbers, _, rc = value.partition("-rc.")
                        return tuple(map(int, numbers.split("."))) + (int(rc) if rc else 10**9,)
                    if order(selected_version) < order(previous_version):
                        raise InstallError("Selected release is older; review and specify --allow-downgrade")
                selected_products.append({"product": product, "recorded_version": previous_version,
                                          "selected_version": selected_version})
                if manifest.get("preserved_versions"):
                    selected_products[-1]["preserved_versions"] = manifest["preserved_versions"]
                if manifest.get("storage_scope"):
                    selected_products[-1]["storage_scope"] = manifest["storage_scope"]
            result = {"schema": SCHEMA, "status": "preview", "action": args.action, "prefix": str(prefix),
                      "scope": reported_scope, "products": products, "interpreter": interpreter,
                      "selected_products": selected_products,
                      "external_references": planner.external,
                      "actions": [action.preview() for action in planner.actions],
                      "plan_sha256": digest(json_bytes([action.preview() for action in planner.actions])),
                      "applied": False, "writes_performed": False, "verified": False,
                      "transaction_semantics": "Staged and recoverable; replacements are individually atomic"}
            if not args.json:
                print("DiskTest %s %s — %s" % (args.action, "apply" if args.apply else "preview", prefix))
                print("Scope: " + reported_scope)
                print("Python: " + (interpreter or "not required to remove recorded files"))
                if args.replace_modified:
                    print("Explicit repair may replace changed bytes at exact originally recorded paths. Local before-images remain in the transaction.")
                for selection in selected_products:
                    print("Product: %s | recorded version: %s | selected version: %s" % (selection["product"],
                          selection["recorded_version"] or "none", selection["selected_version"] or "remove recorded product"))
                    for directory, changes in selection.get("preserved_versions", {}).items():
                        print("Preserve modified version " + json.dumps(directory) + " (excluded from cleanup)")
                        for change in changes:
                            print("  Changed or unavailable " + json.dumps(change))
                    if selection.get("storage_scope"):
                        print("DiskTest storage scope: " + selection["storage_scope"] +
                              " (preferences and output files retained)")
                for reference in planner.external:
                    print("Keep external reference: " + reference["path"])
                counts = {}
                for action in result["actions"]:
                    counts[action["action"]] = counts.get(action["action"], 0) + 1
                    if args.details:
                        print("  %-7s %-13s %s" % (action["action"], action["product"], action["path"]))
                print("Files: " + (", ".join("%s %d" % pair for pair in sorted(counts.items())) or "unchanged"))
                print("User data and external products retained. --details shows each action.")
            if args.action == "setup" and interactive:
                try:
                    args.apply = input("Type APPLY to commit this plan [cancel]: ").strip() == "APPLY"
                except (EOFError, KeyboardInterrupt):
                    args.apply = False
            if args.apply:
                with Transaction(prefix) as transaction:
                    # Recheck after the user's preview/consent and after the
                    # installer lock. This is limited visible process evidence,
                    # not a claim that unrelated processes cannot start later.
                    if maintaining or args.action == "uninstall":
                        names = set().union(*(owned_version_directories(Planner(prefix).load(product), product)
                                              for product in products))
                    elif args.action == "cleanup":
                        names = transaction_version_directories(prefix, {"entries": [action.preview() for action in planner.actions
                                                                                       if action.data is None]})
                    else:
                        names = set()
                    if visible_version_users(prefix, names):
                        raise InstallError("Managed runtime may still be in use; finish work before applying maintenance")
                    result.update(transaction.apply(planner.actions, products,
                        verify=lambda: verify_installed(prefix, selected_products)))
                result.update(applied=True, writes_performed=result["status"] == "committed", verified=True)
            result["active_version"] = (selected_products[0]["selected_version"] if result["verified"]
                                        else selected_products[0]["recorded_version"]) if len(selected_products) == 1 else None
            if args.json:
                print(json.dumps(result, indent=2, sort_keys=True))
            else:
                print("Status: " + result["status"])
                print("Active version: " + str(result["active_version"] or "none"))
                if result["verified"]:
                    print("Managed files and selected active version verified.")
                    if "disktest" in products and args.action not in ("uninstall", "cleanup"):
                        print("Check installation: " + shlex.quote(str(prefix / "bin/disktest")) + " --version")
                        entry = shlex.quote(str(prefix / "bin/disktest"))
                        current = any(row.get("storage_scope") for row in selected_products)
                        if any(row.get("storage_scope") == "system" for row in selected_products):
                            print("Physical drive selection on a dedicated station: sudo " + entry)
                            print("If prompted, type setup to review local adapters. Even Read can overwrite data.")
                        elif current:
                            print("For a temporary physical station use " + entry +
                                  " --workshop (online verification and administrator approval required).")
                        else:
                            print("Check the selected release guide for physical station requirements.")
                        print("Fictional rehearsal only: " + entry + " --demo")
                        manager = entry if current else shlex.quote(str(prefix / "bin/disktest-manage"))
                        print("Manage installation: " + manager + " status")
                        if any(row.get("storage_scope") for row in selected_products):
                            print("Review saved settings: " + shlex.quote(str(prefix / "bin/disktest")) + " --settings")
                        if args.scope == "portable":
                            print("To move it, finish all work and move the whole folder. Use the new bin path afterwards.")
                if result.get("transaction"):
                    print("Recovery/rollback transaction: " + result["transaction"])
                if not args.apply:
                    print("Preview only — no installation changes. Add --apply to perform these actions.")
        return 0
    except (InstallError, OSError, ValueError, KeyError, zipfile.BadZipFile, urllib.error.URLError, subprocess.SubprocessError) as error:
        print("DiskTools installer: " + str(error), file=sys.stderr)
        if isinstance(error, PermissionError):
            print("Choose a writable owned user/custom/portable prefix, or review the explicit administrator-owned system scope. "
                  "Check status and pending recovery before retrying; no automatic elevation was attempted.", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
