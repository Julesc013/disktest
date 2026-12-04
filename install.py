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
import os
from pathlib import Path, PurePosixPath
import shlex
import shutil
import stat
import sys
import tempfile
import time
import uuid
import zipfile


SCHEMA = 1
PRODUCTS = ("disktest", "lsblk-auto")
COMPANION_SHA256 = "7f82119bb3205ba2aec1347e3e357f8c99d2eae5e7a885449b75d1fc0a32c367"
COMPANION_RUNTIME_SHA256 = "7353784acbc85ce30788566a76e894ba18839371aa3825c3ba74110a260803ad"
MAX_FILE = 64 * 1024 * 1024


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


def read_file(path, missing=False):
    path = Path(path)
    try:
        descriptor = os.open(str(path), os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    except FileNotFoundError:
        if missing:
            return None
        raise InstallError("Required file is missing: " + str(path))
    try:
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode) or before.st_size > MAX_FILE:
            raise InstallError("Expected a bounded regular file: " + str(path))
        with os.fdopen(descriptor, "rb", closefd=False) as stream:
            data = stream.read(MAX_FILE + 1)
        after = os.fstat(descriptor)
        if (len(data) > MAX_FILE or (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns) !=
                (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns)):
            raise InstallError("File changed while being read: " + str(path))
        return data
    finally:
        os.close(descriptor)


def file_hash(path):
    data = read_file(path, missing=True)
    return None if data is None else digest(data)


def atomic_write(path, data, mode=0o644):
    path = checked_path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=".disktools-", dir=str(path.parent))
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
            os.fchmod(stream.fileno(), mode)
        os.replace(temporary, str(path))
        directory = os.open(str(path.parent), os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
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

    @property
    def after(self):
        return None if self.data is None else digest(self.data)

    def preview(self):
        return {"path": str(self.path), "action": "remove" if self.data is None else
                "create" if self.before is None else "keep" if self.before == self.after else "replace",
                "product": self.product, "purpose": self.purpose,
                "before_sha256": self.before, "after_sha256": self.after,
                "bytes": 0 if self.data is None else len(self.data), "mode": oct(self.mode)}


class Transaction:
    """Recoverable multi-file changes; each replacement is individually atomic."""
    def __init__(self, prefix):
        self.prefix = checked_path(prefix)
        self.control = self.prefix / "share/disktools"
        self.lock = None

    def __enter__(self):
        checked_path(self.control)
        self.control.mkdir(parents=True, exist_ok=True)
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

    def apply(self, actions, product_names, fault=None):
        if self.lock is None:
            raise InstallError("Installation changes require the prefix lock")
        active = self.control / "active.json"
        if active.exists():
            raise InstallError("An interrupted installation needs --recover before new changes")
        actions = [action for action in actions if action.before != action.after]
        if not actions:
            return {"status": "unchanged", "products": product_names}
        for action in actions:
            checked_path(action.path)
            if file_hash(action.path) != action.before:
                raise InstallError("Destination changed after preview: " + str(action.path))
        transaction_id = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime()) + "-" + uuid.uuid4().hex[:12]
        directory = self.control / "transactions" / transaction_id
        directory.mkdir(parents=True, mode=0o700)
        journal = {"schema": SCHEMA, "id": transaction_id, "status": "prepared",
                   "products": list(product_names), "prefix": str(self.prefix), "entries": []}
        for index, action in enumerate(actions):
            before = read_file(action.path, missing=True)
            old_mode = stat.S_IMODE(action.path.stat().st_mode) if before is not None else None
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
                if file_hash(action.path) != action.before:
                    raise InstallError("Concurrent destination edit: " + str(action.path))
                if action.data is None:
                    action.path.unlink()
                else:
                    staged = read_file(directory / (str(index) + ".after"))
                    if digest(staged) != action.after:
                        raise InstallError("Staged bytes changed")
                    atomic_write(action.path, staged, action.mode)
                if fault is not None:
                    fault(index, action)
                journal["last_applied"] = index
                self.save(directory, journal)
            journal["status"] = "committed"
            self.save(directory, journal)
            active.unlink()
            return {"status": "committed", "transaction": transaction_id, "products": product_names}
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
            path = checked_path(Path(entry["path"]))
            current = file_hash(path)
            before, after = entry["before_sha256"], entry["after_sha256"]
            if current == before:
                continue
            if current != after:
                conflicts.append(str(path))
                continue
            if before is None:
                path.unlink()
            else:
                data = read_file(directory / (str(entry["index"]) + ".before"))
                if digest(data) != before:
                    conflicts.append(str(path) + " (backup changed)")
                    continue
                atomic_write(path, data, entry["old_mode"])
        journal["status"] = "rollback-pending" if conflicts else "rolled-back"
        journal["conflicts"] = conflicts
        self.save(directory, journal)
        if not conflicts:
            if active.exists():
                active.unlink()
        return {"status": journal["status"], "conflicts": conflicts, "transaction": journal["id"]}

    def recover(self, transaction_id=None, rollback=False):
        if self.lock is None:
            raise InstallError("Recovery requires the prefix lock")
        if transaction_id is None:
            active = json.loads(read_file(self.control / "active.json"))
            transaction_id = active.get("id")
        if (not isinstance(transaction_id, str) or not transaction_id or
                any(c not in "0123456789TZ-abcdef" for c in transaction_id)):
            raise InstallError("Invalid transaction identifier")
        directory = self.control / "transactions" / transaction_id
        journal = json.loads(read_file(directory / "journal.json"))
        if (journal.get("schema") != SCHEMA or journal.get("prefix") != str(self.prefix) or
                journal.get("id") != transaction_id):
            raise InstallError("Transaction belongs to another prefix or schema")
        active = self.control / "active.json"
        existing = read_file(active, missing=True)
        if existing is not None and json.loads(existing).get("id") != transaction_id:
            raise InstallError("Another transaction needs recovery first")
        if journal["status"] == "committed" and not rollback:
            conflicts = [entry["path"] for entry in journal["entries"]
                         if file_hash(checked_path(entry["path"])) != entry["after_sha256"]]
            if conflicts:
                return {"status": "committed-with-edits", "transaction": transaction_id,
                        "conflicts": conflicts}
            if active.exists():
                active.unlink()
            return {"status": "committed", "transaction": transaction_id, "conflicts": []}
        if journal["status"] == "rolled-back":
            if active.exists():
                active.unlink()
            return {"status": "rolled-back", "transaction": transaction_id, "conflicts": []}
        return self.restore(directory, journal)
