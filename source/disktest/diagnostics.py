"""Optional private diagnostics. Never a source of decisions or permissions."""
from contextlib import contextmanager, ExitStack
import fcntl
from hashlib import sha256
import json
import os
import re
import secrets
import sys
import time
from zlib import crc32

from . import archive
from .console import safe_text
from .echo import CommandStats
from .evidence import _check_file, _open_directory
from .preferences import private
from .evidence import observer
from .version import VERSION

SCHEMA = 1
SYNC_BYTES = 1024 * 1024
SYNC_SECONDS = 30
RECOVERY_BATCH = 2
_RAW = re.compile(r"session-([0-9a-f]{32})\.debug\.jsonl")


def _warning(message):
    try:
        print("Diagnostic warning  " + safe_text(message, True), file=sys.stderr, flush=True)
    except (OSError, ValueError, AttributeError):
        pass


def _line(values):
    body = json.dumps(values, ensure_ascii=True, separators=(",", ":"), allow_nan=False).encode("ascii")
    return b'{"crc32":"%08x","data":%s}\n' % (crc32(body), body)


def _blocks(raw, identity):
    """Verify the source too. Keep a torn last append losslessly as an explicit event."""
    raw.seek(0)
    number = 0
    interrupted = False
    digest = sha256()
    closed = False
    pending = bytearray()
    while True:
        line = raw.readline()
        if not line:
            break
        if closed:
            raise ValueError("unexpected diagnostic suffix")
        if not line.endswith(b"\n"):
            if not number:
                raise ValueError("incomplete diagnostic header")
            interrupted = True
            line = _line(dict(seq=number+1, event="interrupted", partial_hex=line.hex()))
        else:
            data = json.loads(line)["data"]
            if data["seq"] != number+1 or _line(data) != line:
                raise ValueError("damaged diagnostic record")
            if not number and (data["event"] != "open" or data["schema"] != SCHEMA or data["id"] != identity):
                raise ValueError("unexpected diagnostic header")
            closed = data["event"] == "close"
            if closed and data["prefix_sha256"] != digest.hexdigest():
                raise ValueError("diagnostic sequence changed")
        number += 1
        digest.update(line)
        pending.extend(line)
        while len(pending) >= archive.FRAME:
            yield bytes(pending[:archive.FRAME])
            del pending[:archive.FRAME]
    if number and not closed and not interrupted:
        pending.extend(_line(dict(seq=number+1, event="interrupted", partial_hex="")))
    while len(pending) >= archive.FRAME:
        yield bytes(pending[:archive.FRAME])
        del pending[:archive.FRAME]
    if pending:
        yield bytes(pending)


def _publish(root, folder, name, raw, witness=None):
    identity = _RAW.fullmatch(name).group(1)
    try:
        os.fdatasync(raw.fileno())
        def chunks(source):
            if witness is None:
                yield from _blocks(source, identity)
            else:
                # The live writer witnessed every accepted byte including Close.
                # Recovery alone needs to parse individual records for a torn tail.
                yield from iter(lambda: source.read(archive.FRAME), b"")

        with os.fdopen(os.dup(raw.fileno()), "rb") as buffered:
            buffered.seek(0)
            return archive.seal(root, name, buffered, chunks, witness=witness)
    except Exception as exc:
        _warning("Archive incomplete. Check %s (%s)" % (folder/name, exc))
        return None


def _recover(root, folder, own):
    # Do not touch a live writer, device, link, arbitrary JSON file or approval.
    remaining = RECOVERY_BATCH
    with os.scandir(root) as rows:
        for entry in rows:
            match = _RAW.fullmatch(entry.name)
            if entry.name == own or not match:
                continue
            try:
                info = entry.stat(follow_symlinks=False)
                _check_file(info)
                if not info.st_size:
                    continue
                fd = os.open(entry.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=root)
                with os.fdopen(fd, "rb") as raw:
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    if not os.path.samestat(info, os.fstat(fd)):
                        continue
                    try:
                        header = json.loads(raw.readline())["data"]
                        if header.get("id") != match.group(1) or header.get("event") != "open":
                            continue
                    except (KeyError, TypeError, ValueError, AttributeError):
                        continue
                    if _publish(root, folder, entry.name, raw):
                        remaining -= 1
                    if not remaining:
                        break
            except (FileNotFoundError, BlockingIOError, PermissionError):
                continue


class Trace:
    def __init__(self):
        # Allocate before touching storage. A disabled or unavailable trace
        # must not change filenames or turn an earlier order into this one.
        self.identity = secrets.token_hex(16)
        self._claimed = False
        self.raw = self.directory_fd = None
        self.commands = CommandStats()
        self.activity_key = None
        self.repeated = self.ordinal = 0
        self.number = self.lost = self.size = self.unsynced = 0
        self.started = self.last_sync = time.monotonic()
        self.digest = sha256()
        self.code = None
        self.failed = False
        self.path = None

    def claim_id(self):
        """Use the run name once. Reacquisition always gets a fresh session."""
        if self._claimed:
            return secrets.token_hex(16)
        self._claimed = True
        return self.identity

    def activity(self, witness, reply, *, station=None):
        # Reference only consecutive identical observations, including duration
        # and station evidence. Never elide a new or conflicting response.
        ordinal = witness["ordinal"]
        key = ({k:v for k,v in witness.items() if k != "ordinal"}, reply, station)
        if (witness["idle"] is True and self.activity_key == key and ordinal == self.ordinal+1):
            self.ordinal = ordinal
            self.repeated += 1
            return
        fields = {} if station is None else {"station":station}
        self.event("activity", witness=witness, reply=reply, **fields)
        self.activity_key, self.ordinal = key, ordinal

    def event(self, event, **values):
        if self.repeated:
            self._append("activity-repeat", source=self.number, additional=self.repeated,
                         last_ordinal=self.ordinal)
        self.activity_key, self.repeated = None, 0
        self._append(event, **values)

    def _append(self, event, **values):
        if self.raw is None or self.failed:
            self.lost += 1
            return
        try:
            now = time.monotonic()
            if event == "close":
                values["prefix_sha256"] = self.digest.hexdigest()
            line = _line(dict(seq=self.number+1, event=event, time_ns=time.time_ns(),
                              elapsed_ms=int((now-self.started)*1000), **values))
            if self.raw.write(line) != len(line):
                raise OSError("incomplete diagnostic append")
            self.digest.update(line)
            self.number += 1
            self.size += len(line)
            self.unsynced += len(line)
            if self.number == 1 or self.unsynced >= SYNC_BYTES or now-self.last_sync >= SYNC_SECONDS:
                os.fdatasync(self.raw.fileno())
                self.last_sync = now
                self.unsynced = 0
        except Exception as exc:
            self.lost += 1
            self.failed = True
            _warning("Write incomplete in %s (%s)" % (self.path, exc))

    def committed(self, frame, payload):
        # Mirror the exact encoded fields, including optional fields, only once.
        # Never grant a failed side channel control of mandatory evidence.
        if not self.failed:
            try:
                item = json.loads(payload)
                self.event(item["kind"], frame=frame, value=item["value"])
            except Exception as exc:
                self.failed = True
                self.lost += 1
                _warning("Diagnostic event unavailable (%s)" % exc)


@contextmanager
def recording(defaults, mode, **settings):
    trace = Trace()
    with ExitStack() as cleanup:
        try:
            folder = private(defaults.directory("debug"))
            root = _open_directory(folder)
            cleanup.callback(os.close, root)
            identity = trace.identity
            name = "session-%s.debug.jsonl" % identity
            trace.path = folder/name
            fd = os.open(name, os.O_RDWR | os.O_APPEND | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                         0o600, dir_fd=root)
            raw = cleanup.enter_context(os.fdopen(fd, "a+b", buffering=0))
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            _check_file(os.fstat(fd))
            trace.raw, trace.directory_fd = raw, root
            trace.event("open", schema=SCHEMA, id=identity, build=VERSION, mode=mode, settings=settings)
            os.fsync(root)
        except Exception as exc:
            trace.failed = True
            _warning("Cannot start private log (%s)" % exc)
        token = observer.set(trace)
        try:
            yield trace
        except BaseException as exc:
            trace.event("exception", kind=type(exc).__name__, reason=str(exc))
            raise
        finally:
            observer.reset(token)
            trace.directory_fd = None
            if trace.raw is not None:
                trace.event("close", code=trace.code, dropped=trace.lost)
                if not trace.failed:
                    target = _publish(root, folder, name, raw, (trace.size, trace.digest.digest()))
                    if target:
                        trace.path = folder/target
                try:
                    _recover(root, folder, name)
                except Exception as exc:
                    _warning("Previous log recovery deferred (%s)" % exc)
