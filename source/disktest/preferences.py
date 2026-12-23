"""Versioned operator preferences in a private per-user configuration directory."""
from contextlib import contextmanager
from dataclasses import asdict, dataclass, replace
import fcntl
import json
import os
import secrets
from pathlib import Path
from typing import Optional

from .evidence import _check_file, _open_directory
from .locations import DIRECTORIES, account_home, locations
from .operator_io import LEVELS
from .model import LONG_STEPS, ORDER_PREFIX, valid_text
from .policy import _unique


_NAME = "preferences.json"
_ORIGINAL = frozenset(("display", "recording", "prefix", "long_step"))
_PATHS = tuple(role + "_directory" for role in DIRECTORIES)
_WITH_PATHS = _ORIGINAL.union(_PATHS)
ENTRY_CHOICES = {
    "order_format": ("text", "qo"),
    "order_empty": ("blank", "required", "prefill"),
    "brand_prefill": ("inventory", "blank"),
    "brand_empty": ("inventory", "required", "blank"),
}
_FIELDS = _WITH_PATHS.union(ENTRY_CHOICES)
_SCHEMA = 3
_LIMIT = 64 * 1024
_ARCHIVED = "preferences.rc13.json"
_COMPATIBLE = {"audit_output": "display", "log_level": "recording",
               "operator_log_dir": "log_directory", "internal_debug_dir": "debug_directory",
               "qualification_report_dir": "report_directory", "recovery_state_dir": "state_directory"}


@dataclass(frozen=True)
class Preferences:
    version: int = 0
    display: str = "normal"
    recording: str = "none"
    prefix: str = ORDER_PREFIX
    long_step: str = "auto"
    log_directory: Optional[str] = None
    debug_directory: Optional[str] = None
    report_directory: Optional[str] = None
    state_directory: Optional[str] = None

    order_format: str = "text"
    order_empty: str = "blank"
    brand_prefill: str = "inventory"
    brand_empty: str = "inventory"

    def __post_init__(self):
        if (type(self.version) is not int or self.version < 0
                or self.display not in LEVELS or self.recording not in LEVELS
                or not valid_text(self.prefix, empty=True)
                or any(getattr(self, k) not in options for k, options in ENTRY_CHOICES.items())
                or self.long_step not in LONG_STEPS):
            raise ValueError("invalid preference")
        for name in _PATHS:
            value = getattr(self, name)
            if value is not None and (type(value) is not str or not value.isprintable()
                    or not Path(value).is_absolute() or ".." in Path(value).parts):
                raise ValueError(name+" needs an absolute path")

    def directory(self, role):
        if role not in DIRECTORIES:
            raise ValueError("unknown output")
        override = getattr(self, role+"_directory")
        if override:
            return Path(override)
        return getattr(locations(), role)


def location():
    return locations().config


def private(directory):
    path = Path(directory)
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.close(_open_directory(path))
    return path


def current():
    root = location()
    try:
        (root/_NAME).lstat()
    except FileNotFoundError:
        return Preferences()
    return load(root)


def selected_path(value):
    if value == "~" or value.startswith("~/"):
        return str(account_home() / value[2:].lstrip("/"))
    return value


@contextmanager
def _locked(directory, mode):
    root = _open_directory(directory)
    try:
        flags = os.O_RDWR | os.O_CREAT if mode == fcntl.LOCK_EX else os.O_RDONLY
        try:
            fd = os.open("preferences.lock", flags | os.O_NOFOLLOW | os.O_NONBLOCK,
                         0o600, dir_fd=root)
        except FileNotFoundError:
            if mode != fcntl.LOCK_SH:
                raise
            # A read-only lookup before the first edit can observe either
            # complete file across atomic replacement, without creating a lock.
            yield root
            return
        try:
            _check_file(os.fstat(fd))
            fcntl.flock(fd, mode)
            yield root
        finally:
            os.close(fd)
    finally:
        os.close(root)


def _read(root, *, preserve=False):
    try:
        fd = os.open(_NAME, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=root)
    except FileNotFoundError:
        return Preferences()
    with os.fdopen(fd, "rb") as stream:
        _check_file(os.fstat(fd))
        raw = stream.read(_LIMIT+1)
    if len(raw) > _LIMIT:
        raise ValueError("preferences exceed the supported size")
    row = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique)
    # RC13 adopted data shared this filename. Ignore procedure and approval
    # settings entirely. Keep its exact bytes before the first explicit edit.
    if (type(row) is dict and set(row) == {"schema_version", "preferences"}
            and type(row["schema_version"]) is int and row["schema_version"] == 4
            and type(row["preferences"]) is dict):
        legacy = row["preferences"]
        row = dict(schema=_SCHEMA, **asdict(Preferences()))
        for old, new in _COMPATIBLE.items():
            if old in legacy:
                value = legacy[old]
                if new in _PATHS:
                    if type(value) is not str:
                        raise ValueError("invalid archived directory")
                    value = selected_path(value) if value else None
                row[new] = value
        if preserve:
            _preserve(root, raw)
    schema = row.get("schema") if type(row) is dict else None
    if type(schema) is not int or schema not in (1, 2, _SCHEMA):
        raise ValueError("unrecognised preference schema")
    expected = {1: _ORIGINAL, 2: _WITH_PATHS, _SCHEMA: _FIELDS}[schema]
    if set(row) != expected | {"schema", "version"}:
        raise ValueError("unknown or missing preference")
    del row["schema"]
    # Old Debug was a human level. Decode it only on disk, never as a CLI
    # choice, and keep the technical and elected directories independent.
    for key in ("display", "recording"):
        if row[key] == "debug":
            row[key] = "verbose"
    return Preferences(**row)


def _preserve(root, raw):
    flags = os.O_NOFOLLOW | os.O_NONBLOCK
    try:
        fd = os.open(_ARCHIVED, flags | os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=root)
    except FileExistsError:
        with os.fdopen(os.open(_ARCHIVED, flags | os.O_RDONLY, dir_fd=root), "rb") as other:
            _check_file(os.fstat(other.fileno()))
            if other.read(_LIMIT+1) != raw:
                raise ValueError("a different RC13 profile backup already exists")
    else:
        with os.fdopen(fd, "wb") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(fd)
        os.fsync(root)


def load(directory):
    with _locked(directory, fcntl.LOCK_SH) as root:
        return _read(root)


def save(directory, observed, **changes):
    if type(observed) is not Preferences or not changes or not set(changes) <= _FIELDS:
        raise ValueError("only operator defaults may be saved")
    proposed = replace(observed, version=observed.version+1, **changes)
    data = json.dumps(dict(schema=_SCHEMA, **asdict(proposed)), sort_keys=True).encode() + b"\n"
    if len(data) > _LIMIT:
        raise ValueError("preferences exceed the supported size")
    with _locked(directory, fcntl.LOCK_EX) as root:
        if _read(root, preserve=True) != observed:
            raise ValueError("preferences changed since review")
        name = ".pending-" + secrets.token_hex(12)
        fd = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=root)
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(name, _NAME, src_dir_fd=root, dst_dir_fd=root)
        except BaseException:
            try:
                os.unlink(name, dir_fd=root)
            except FileNotFoundError:
                pass
            raise
        os.fsync(root)
    return proposed
