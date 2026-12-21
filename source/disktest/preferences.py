"""Versioned operator preferences in an owned private test directory."""
from contextlib import contextmanager
from dataclasses import asdict, dataclass, replace
import fcntl
import json
import os
import secrets

from .evidence import _check_file, _open_directory
from .operator_io import LEVELS
from .policy import _unique


_NAME = "preferences.json"
_FIELDS = frozenset(("display", "recording", "prefix", "long_step"))


@dataclass(frozen=True)
class Preferences:
    version: int = 0
    display: str = "normal"
    recording: str = "none"
    prefix: str = "QO"
    long_step: str = "auto"

    def __post_init__(self):
        if (type(self.version) is not int or self.version < 0
                or self.display not in LEVELS or self.recording not in LEVELS
                or self.prefix not in ("", "Q", "QO")
                or self.long_step not in ("auto", "read", "write", "verify", "smart")):
            raise ValueError("invalid preference")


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
        raw = stream.read(4097)
    if len(raw) > 4096:
        raise ValueError("preferences exceed the supported size")
    row = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique)
    if (type(row) is not dict or set(row) != _FIELDS | {"schema", "version"}
            or type(row["schema"]) is not int or row.pop("schema") != 1):
        raise ValueError("unrecognised preference schema")
    return Preferences(**row)


def load(directory):
    with _locked(directory, fcntl.LOCK_SH) as root:
        return _read(root)


def save(directory, observed, **changes):
    if type(observed) is not Preferences or not changes or not set(changes) <= _FIELDS:
        raise ValueError("only operator defaults may be saved")
    proposed = replace(observed, version=observed.version+1, **changes)
    data = json.dumps(dict(schema=1, **asdict(proposed)), sort_keys=True).encode() + b"\n"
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
