"""W14-05. Experimental append-only evidence on a private Linux test folder.

A returned witness records a successful file sync. Recovery needs a witness
retained independently. A valid frame can remain visible after a failed sync.
Replay reports observations and has no ability to authorise an effect.
"""
from contextlib import ExitStack, contextmanager
from dataclasses import asdict, dataclass
import errno
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import struct
from threading import Lock
from typing import Optional, Tuple, Union
import zlib

from .records import Intent, Resolution, Settlement


EVIDENCE_NAME = "rc14-evidence.dtf"
_MAGIC = b"DTJ1"
_FRAME = struct.Struct(">4sQII")
_MAX_PAYLOAD = 1024
_MAX_RECORD = _FRAME.size + _MAX_PAYLOAD
_MAX_BYTES = 1024 * 1024


class JournalUncertain(OSError):
    """A write or synchronisation could not establish a durable prefix."""


class JournalFull(OSError):
    """The configured prototype capacity would be exceeded."""


_Record = Union[Intent, Resolution, Settlement]


@dataclass(frozen=True)
class PrefixWitness:
    sequence: int
    end: int
    digest: str


@dataclass(frozen=True)
class Replay:
    observed: Tuple[_Record, ...]
    synced: Tuple[_Record, ...]
    verified: bool
    problem: Optional[Tuple[str, int]]


def _interval(span):
    return (type(span) is tuple and len(span) == 2 and all(type(v) is int for v in span)
            and 0 <= span[0] < span[1] <= 2**63 - 1)


def _token(value, length):
    return type(value) is str and 0 < len(value) <= length and bool(re.fullmatch(r"[A-Za-z0-9_.:-]+", value))


def _positive(value):
    return type(value) is int and 0 < value <= 2**63 - 1


def _check_intent(intent):
    if (type(intent) is not Intent or not _token(intent.session, 80)
            or type(intent.approval) is not str or not re.fullmatch(r"[0-9a-f]{64}", intent.approval)
            or not _token(intent.target, 128) or not _token(intent.method, 40)
            or not _positive(intent.generation) or not _positive(intent.ticket)
            or not _interval(intent.span)):
        raise ValueError("Invalid intent binding or extent")


@dataclass(frozen=True)
class _History:
    last: Optional[Intent] = None
    outstanding: bool = False
    unresolved: bool = False
    resolved: bool = False
    conflict: bool = False

    def accept(self, record):
        if self.conflict:
            raise ValueError("conflicting evidence requires adjudication")
        if type(record) is Intent:
            _check_intent(record)
            if self.outstanding or self.unresolved:
                raise ValueError("An earlier effect is open or unresolved")
            if self.last:
                if (record.session != self.last.session or record.target != self.last.target
                        or record.ticket <= self.last.ticket):
                    raise ValueError("Wrong session or target, or non-advancing ticket")
                if record.generation != self.last.generation and record.approval == self.last.approval:
                    raise ValueError("Changed generation needs a different approval")
            return _History(record, outstanding=True)
        if type(record) not in (Settlement, Resolution):
            raise ValueError("Unknown record type")
        _check_intent(record.intent)
        if record.intent != self.last or type(record.effect) is not str:
            raise ValueError("Settlement has no matching durable intent")
        if type(record) is Resolution:
            if not _token(record.witness, 64):
                raise ValueError("missing resolution evidence")
            if record.effect == "conflict" and self.resolved and record.span is None:
                return _History(self.last, unresolved=True, conflict=True)
            if not self.unresolved or record.effect == "unknown":
                raise ValueError("resolution requires an uncertain settlement")
        elif not self.outstanding:
            raise ValueError("no unsettled intent")
        if record.effect in ("absent", "unknown"):
            valid = record.span is None
        elif record.effect in ("complete", "partial") and _interval(record.span):
            lo, hi = record.intent.span
            first, end = record.span
            valid = (first == lo and end == hi) if record.effect == "complete" else (
                lo <= first < end <= hi and record.span != record.intent.span)
        else:
            valid = False
        if not valid:
            raise ValueError("Invalid effect extent or status")
        return _History(self.last, unresolved=record.effect == "unknown",
                        resolved=type(record) is Resolution)


def _body(record):
    if type(record) is Intent:
        value = {"kind": "intent", "value": asdict(record)}
    elif type(record) is Resolution:
        value = {"kind": "resolution", "value": asdict(record)}
    else:
        value = {"kind": "settlement", "value": asdict(record)}
    return json.dumps(value, ensure_ascii=True, separators=(",", ":"), sort_keys=True).encode("ascii")


def _unique(pairs):
    fields = {}
    for key, value in pairs:
        if key in fields:
            raise ValueError("Duplicate evidence field")
        fields[key] = value
    return fields


def _read_intent(value):
    return Intent(**dict(value, span=tuple(value["span"])))


def _record(payload):
    obj = json.loads(payload.decode("ascii"), object_pairs_hook=_unique)
    if type(obj) is not dict or set(obj) != {"kind", "value"}:
        raise ValueError("Invalid record envelope")
    value = obj["value"]
    if obj["kind"] == "intent":
        return _read_intent(value)
    if obj["kind"] in ("settlement", "resolution"):
        cls = Resolution if obj["kind"] == "resolution" else Settlement
        span = None if value["span"] is None else tuple(value["span"])
        return cls(**dict(value, intent=_read_intent(value["intent"]), span=span))
    raise ValueError("Unrecognised evidence record")


def _frame(sequence, record):
    body = _body(record)
    if len(body) > _MAX_PAYLOAD:
        raise ValueError("Evidence record exceeds payload limit")
    head = struct.pack(">4sQI", _MAGIC, sequence, len(body))
    return head + struct.pack(">I", zlib.crc32(head + body)) + body


def _identity(st):
    return st.st_dev, st.st_ino


def _private(st, kind, mode):
    return kind(st.st_mode) and stat.S_IMODE(st.st_mode) == mode and st.st_uid == os.geteuid()


def _check_file(st):
    if not _private(st, stat.S_ISREG, 0o600) or st.st_nlink != 1:
        raise PermissionError("Expected one private regular evidence file")


def _open_directory(directory):
    fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        if not _private(os.fstat(fd), stat.S_ISDIR, 0o700):
            raise PermissionError("Expected a private test evidence directory")
        return fd
    except BaseException:
        os.close(fd)
        raise


class _Journal:
    def __init__(self, directory, directory_fd, file_fd, limit):
        self._directory = directory
        self._folder_id = _identity(os.fstat(directory_fd))
        self._dir_fd = directory_fd
        self._file_fd = file_fd
        self._file_id = _identity(os.fstat(file_fd))
        self._limit = limit
        self._poisoned = False
        self._lock = Lock()
        self._hash = hashlib.sha256()
        self._tail = PrefixWitness(0, 0, self._hash.hexdigest())
        self._history = _History()

    def _check(self, length):
        folder = self._directory.lstat()
        named = os.stat(EVIDENCE_NAME, dir_fd=self._dir_fd, follow_symlinks=False)
        opened = os.fstat(self._file_fd)
        _check_file(opened)
        if (not _private(folder, stat.S_ISDIR, 0o700) or _identity(folder) != self._folder_id
                or _identity(named) != self._file_id or _identity(opened) != self._file_id
                or opened.st_size != length):
            raise PermissionError("Test journal path, binding or length changed")

    def check_ready(self):
        with self._lock:
            if self._poisoned or self._tail.sequence:
                raise PermissionError("need a new private journal")
            self._check(0)

    def _append(self, record, reserve):
        with self._lock:
            if self._poisoned:
                raise JournalUncertain("Test journal is unavailable after a storage failure or close")
            next_history = self._history.accept(record)
            sequence = self._tail.sequence + 1
            frame = _frame(sequence, record)
            end = self._tail.end + len(frame)
            if end + reserve > self._limit:
                raise JournalFull("Insufficient capacity to commit this record and any required settlement")
            self._poisoned = True
            try:
                remainder = memoryview(frame)
                while remainder:
                    self._check(end - len(remainder))
                    written = os.write(self._file_fd, remainder)
                    if not 0 < written <= len(remainder):
                        raise OSError(errno.EIO, "No valid journal write progress")
                    remainder = remainder[written:]
                self._check(end)
                os.fsync(self._file_fd)
                self._check(end)
            except OSError as exc:
                raise JournalUncertain("Cannot confirm journal record %d" % sequence) from exc
            self._hash.update(frame)
            self._tail = PrefixWitness(sequence, end, self._hash.hexdigest())
            self._history = next_history
            self._poisoned = False
            return self._tail

    def restore_prefix(self, records, witness):
        """Rebuild a verified prefix in a new store for the still-live owner."""
        empty = PrefixWitness(0, 0, hashlib.sha256().hexdigest())
        expected = empty if witness is None else witness
        if (self._poisoned or self._tail != empty or type(records) is not tuple
                or type(expected) is not PrefixWitness or len(records) != expected.sequence
                or not 0 <= expected.end <= self._limit):
            raise ValueError("need a new store and the exact prior synced prefix")
        self._check(0)
        history, checksum, end = _History(), hashlib.sha256(), 0
        for sequence, record in enumerate(records, 1):
            history = history.accept(record)
            frame = _frame(sequence, record)
            checksum.update(frame)
            end += len(frame)
            if end > expected.end:
                raise ValueError("prefix exceeds the last synced extent")
        if PrefixWitness(len(records), end, checksum.hexdigest()) != expected:
            raise ValueError("prefix differs from its independent witness")
        for record in records:
            if type(record) is Intent:
                self.intent(record)
            elif type(record) is Resolution:
                self.resolution(record)
            else:
                self.settlement(record)
        if self._tail != expected:
            self._poisoned = True
            raise JournalUncertain("restored prefix changed during copying")
        return self._tail

    def intent(self, record):
        if type(record) is not Intent:
            raise ValueError("Expected a typed intent")
        # Never spend the space required to explain a possible outcome.
        return self._append(record, reserve=2 * _MAX_RECORD)

    def resolution(self, record):
        if type(record) is not Resolution:
            raise ValueError("Expected a typed resolution")
        return self._append(record, reserve=0)

    def settlement(self, record):
        if type(record) is not Settlement:
            raise ValueError("Expected a typed settlement")
        return self._append(record, reserve=0)


@contextmanager
def new_journal(directory, *, limit=_MAX_BYTES):
    """Create a journal in an owned, private test directory using exclusive creation."""
    if type(limit) is not int or not 2 * _MAX_RECORD <= limit <= _MAX_BYTES:
        raise ValueError("Invalid test journal capacity")
    directory = Path(directory).absolute()
    with ExitStack() as cleanup:
        root_fd = _open_directory(directory)
        cleanup.callback(os.close, root_fd)
        fd = os.open(EVIDENCE_NAME, os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                     0o600, dir_fd=root_fd)
        cleanup.callback(os.close, fd)
        journal = _Journal(directory, root_fd, fd, limit)
        journal._check(0)
        os.fsync(fd)
        os.fsync(root_fd)
        journal._check(0)
        try:
            yield journal
        finally:
            with journal._lock:
                journal._poisoned = True


def _read_frames(stream, witness):
    digest = hashlib.sha256()
    boundary = PrefixWitness(0, 0, digest.hexdigest())
    verified = witness == boundary
    records = []
    history = _History()
    offset = 0
    problem = None
    while True:
        header = stream.read(_FRAME.size)
        if not header:
            break
        if len(header) != _FRAME.size:
            problem = ("torn-header", offset)
            break
        magic, sequence, size, checksum = _FRAME.unpack(header)
        if magic != _MAGIC or sequence != len(records) + 1 or not 0 < size <= _MAX_PAYLOAD:
            problem = ("invalid-header", offset)
            break
        if offset + _FRAME.size + size > _MAX_BYTES:
            problem = ("capacity", offset)
            break
        body = stream.read(size)
        if len(body) != size:
            problem = ("torn-payload", offset)
            break
        if zlib.crc32(header[:-4] + body) != checksum:
            problem = ("checksum", offset)
            break
        try:
            record = _record(body)
            history = history.accept(record)
        except (ValueError, KeyError, TypeError, RecursionError):
            problem = ("invalid-record", offset)
            break
        offset += _FRAME.size + size
        records.append(record)
        digest.update(header)
        digest.update(body)
        if witness and sequence == witness.sequence:
            verified = witness == PrefixWitness(sequence, offset, digest.hexdigest())
    return Replay(tuple(records), tuple(records[:witness.sequence]) if verified else (), verified, problem)


def replay(directory, witness=None):
    """Read only. A missing or mismatched witness yields zero synced records."""
    if witness is not None and (
            type(witness) is not PrefixWitness or type(witness.sequence) is not int
            or type(witness.end) is not int or min(witness.sequence, witness.end) < 0
            or type(witness.digest) is not str or not re.fullmatch(r"[0-9a-f]{64}", witness.digest)):
        raise ValueError("Invalid prefix witness")
    with ExitStack() as cleanup:
        root_fd = _open_directory(directory)
        cleanup.callback(os.close, root_fd)
        named = os.stat(EVIDENCE_NAME, dir_fd=root_fd, follow_symlinks=False)
        _check_file(named)
        fd = os.open(EVIDENCE_NAME, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=root_fd)
        cleanup.callback(os.close, fd)
        opened = os.fstat(fd)
        _check_file(opened)
        if _identity(opened) != _identity(named):
            raise PermissionError("Test evidence identity changed during open")
        stream = cleanup.enter_context(os.fdopen(fd, "rb", closefd=False))
        return _read_frames(stream, witness)
