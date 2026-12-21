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
from .operator_io import LEVELS
from .model import LONG_STEPS
from .policy import _unique


_NAME = "preferences.json"
_ORIGINAL = frozenset(("display", "recording", "prefix", "long_step"))
DIRECTORIES = ("log", "debug", "report", "state")
_PATHS = tuple(role + "_directory" for role in DIRECTORIES)
_FIELDS = _ORIGINAL.union(_PATHS)
_SCHEMA = 2
_LIMIT = 16 * 1024


@dataclass(frozen=True)
class Preferences:
    version: int = 0
    display: str = "normal"
    recording: str = "none"
    prefix: str = "QO"
    long_step: str = "auto"
    log_directory: Optional[str] = None
    debug_directory: Optional[str] = None
    report_directory: Optional[str] = None
    state_directory: Optional[str] = None

    def __post_init__(self):
        if (type(self.version) is not int or self.version < 0
                or self.display not in LEVELS or self.recording not in LEVELS
                or self.prefix not in ("", "Q", "QO")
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
        if role == "state":
            return _base("XDG_STATE_HOME", ".local/state")/"disktest"
        return Path.home()/"DiskTest"/{"report":"reports","debug":"debug","log":"logs"}[role]


def _base(key, fallback):
    configured = Path(os.environ.get(key,""))
    return configured if configured.is_absolute() else Path.home()/fallback


def location():
    return _base("XDG_CONFIG_HOME",".config")/"disktest"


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


def configure(args):
    """Save only operator defaults. A settings action never starts an order."""
    import argparse
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("--save-defaults", action="store_true", required=True)
    parser.add_argument("--display", choices=LEVELS)
    parser.add_argument("--record", dest="recording", choices=LEVELS)
    parser.add_argument("--prefix", choices=("", "Q", "QO"))
    parser.add_argument("--long-step", choices=LONG_STEPS)
    for name in DIRECTORIES:
        parser.add_argument("--"+name+"-directory")
    values = vars(parser.parse_args(args))
    del values["save_defaults"]
    edits = {k: v for k,v in values.items() if v is not None}
    try:
        root = private(location())
        return save(root, load(root), **edits)
    except (OSError, ValueError) as exc:
        parser.error("Settings unchanged. " + str(exc))


@contextmanager
def _locked(directory, mode):
    root = _open_directory(directory)
    try:
        fd = os.open("preferences.lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK,
                     0o600, dir_fd=root)
        try:
            _check_file(os.fstat(fd))
            fcntl.flock(fd, mode)
            yield root
        finally:
            os.close(fd)
    finally:
        os.close(root)


def _read(root):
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
    schema = row.get("schema") if type(row) is dict else None
    if type(schema) is not int or schema not in (1, _SCHEMA):
        raise ValueError("unrecognised preference schema")
    expected = _ORIGINAL if schema == 1 else _FIELDS
    if set(row) != expected | {"schema", "version"}:
        raise ValueError("unknown or missing preference")
    del row["schema"]
    # Old Debug was a human level. Decode it only on disk, never as a CLI
    # choice, and keep the technical and elected directories independent.
    for key in ("display", "recording"):
        if row[key] == "debug":
            row[key] = "verbose"
    return Preferences(**row)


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
        if _read(root) != observed:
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
