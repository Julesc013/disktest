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

SCHEMA = 5
_READABLE_SCHEMAS = (1, 2, 3, 4, SCHEMA)
SYNC_BYTES = 1024 * 1024
SYNC_SECONDS = 30
RECOVERY_BATCH = 2
# Bound unsent timing differences. Retain the original until the content changes.
ACTIVITY_BATCH = 256
_RAW = re.compile(r"session-([0-9a-f]{32})\.debug\.jsonl")


def _warning(message):
    # print(file=None) would send private paths into the requested stdout.
    from .terminal import write_message
    write_message(sys.stderr, "Diagnostic warning  " + safe_text(message, True) + "\n")


def _line(values):
    body = json.dumps(values, ensure_ascii=True, separators=(",", ":"), allow_nan=False).encode("ascii")
    return b'{"crc32":"%08x","data":%s}\n' % (crc32(body), body)


def _version(header):
    schema = header.get("schema")
    if type(schema) is not int or schema not in _READABLE_SCHEMAS:
        raise ValueError("unknown diagnostic schema")
    return schema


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
            if not number:
                if data["event"] != "open" or data["id"] != identity:
                    raise ValueError("unexpected diagnostic header")
                schema = _version(data)
            elif data["event"] == "activity-repeat" and "durations_ms" in data and schema == 1:
                raise ValueError("dense timings require diagnostic schema 2")
            elif data["event"] == "sas-confirm" and schema < 5:
                raise ValueError("closing observations require diagnostic schema 5")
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
                        # An automatic scan can share a directory with a newer
                        # installation. Leave even its encoder stage untouched.
                        schema = header.get("schema")
                        if type(schema) is int and schema > SCHEMA:
                            continue
                    except (KeyError, TypeError, ValueError, AttributeError):
                        continue
                    if _publish(root, folder, entry.name, raw):
                        remaining -= 1
                    if not remaining:
                        break
            except (FileNotFoundError, BlockingIOError, PermissionError):
                continue


def expand_activity(events):
    """Yield original activity triples from decoded, integrity-checked data rows."""
    for kind, data in _observations(events):
        if kind == "activity":
            yield data


def expand_sas(events):
    """Yield all SAS batches, including each closing response in command order."""
    for kind, data in _observations(events):
        if kind == "sas":
            yield data


def _observations(events):
    from .sas_capture import expand_recheck, retime, timing_width
    source = None
    pending = False
    schema = SCHEMA
    for row in events:
        if row["event"] == "open":
            schema = _version(row)
        if row["event"] == "activity":
            source = row
            last = row["witness"]["ordinal"]
            pending = True
            yield "activity", [row["witness"],row["reply"],row.get("station")]
            continue
        if row["event"] == "sas-confirm":
            if (schema < 5 or not source or not pending
                    or type(row.get("source")) is not int or row["source"] != source["seq"]
                    or type(row.get("ordinal")) is not int or row["ordinal"] != last):
                raise ValueError("invalid closing SAS observation")
            pending = False
            yield "sas", expand_recheck(source["witness"], source["reply"], source.get("station"),
                                         row.get("batch"), row.get("durations_ms"))
            continue
        if row["event"] == "activity-repeat":
            if (not source or source["witness"]["idle"] is not True
                    or any(type(row.get(k)) is not int for k in ("source","additional","last_ordinal"))
                    or source["seq"] != row["source"] or row["additional"] < 1
                    or last+row["additional"] != row["last_ordinal"]):
                raise ValueError("invalid idle reference")
            pending = True
            changes = row.get("timings_ms",[])
            width = timing_width(source["reply"],source.get("station"))
            if (changes or "durations_ms" in row) and (
                    not width or (width==5 and schema<3) or (width>5 and schema<4)):
                raise ValueError("timings do not match the recorded command group")
            columns = width+1
            if "durations_ms" in row:
                values = row["durations_ms"]
                if (schema == 1 or "timings_ms" in row or type(values) is not list
                        or len(values)!=width*row["additional"]):
                    raise ValueError("invalid dense timing group")
                for index in range(0,len(values),width):
                    witness = dict(source["witness"],ordinal=last+1+index//width)
                    yield "activity", retime(witness,source["reply"],source.get("station"),values[index:index+width])
                last = row["last_ordinal"]
                continue
            if type(changes) is not list or any(type(c) is not list or len(c)!=columns
                                                or type(c[0]) is not int for c in changes):
                raise ValueError("malformed station timing")
            updates = iter(changes)
            change = next(updates,None)
            for ordinal in range(last+1,row["last_ordinal"]+1):
                batch = [dict(source["witness"],ordinal=ordinal),source["reply"],source.get("station")]
                if change is not None and change[0] == ordinal:
                    batch = retime(*batch,change[1:])
                    change = next(updates,None)
                yield "activity", batch
            if change is not None:
                raise ValueError("unmatched station timing")
            last = row["last_ordinal"]
        else:
            source = None
            if row["event"] == "sas":
                yield "sas", row["batch"]


class Trace:
    def __init__(self):
        # Allocate before touching storage. A disabled or unavailable trace
        # must not change filenames or turn an earlier order into this one.
        self.identity = secrets.token_hex(16)
        self._claimed = False
        self.raw = self.directory_fd = None
        self.commands = CommandStats()
        self.activity_key = self.base_times = self.source = None
        self.closing = None
        self.timings = []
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
        from .sas_capture import idle_signature
        ordinal = witness["ordinal"]
        key, times = idle_signature(witness,reply,station)
        closing = (witness,reply,station) if times and len(times) in (8,10) else None
        if witness["idle"] is True and self.activity_key == key and ordinal == self.ordinal+1:
            self.closing = closing
            self.ordinal = ordinal
            self.repeated += 1
            if times != self.base_times:
                self.timings.append((ordinal,*times))
            if self.repeated >= ACTIVITY_BATCH or time.monotonic()-self.last_sync >= SYNC_SECONDS:
                self._flush_activity()
            return
        fields = {} if station is None else {"station":station}
        self.event("activity", witness=witness, reply=reply, **fields)
        self.closing = closing
        self.activity_key, self.ordinal, self.base_times = key, ordinal, times
        self.source = self.number

    def _flush_activity(self):
        if self.repeated:
            data = {}
            if self.timings:
                # Compare integer counts. A complete timing vector needs
                # neither a per-poll ordinal nor a separate list per call.
                width = len(self.base_times)
                if self.repeated*width < len(self.timings)*(width+1):
                    values = list(self.base_times)*self.repeated
                    for ordinal,*times in self.timings:
                        index = (ordinal-self.ordinal+self.repeated-1)*width
                        values[index:index+width] = times
                    data["durations_ms"] = values
                else:
                    data["timings_ms"] = self.timings
            self._append("activity-repeat", source=self.source, additional=self.repeated,
                         last_ordinal=self.ordinal, **data)
            self.timings, self.repeated = [], 0

    def event(self, event, **values):
        self._flush_activity()
        closing, self.closing = self.closing, None
        if closing and event == "sas" and set(values) == {"batch"}:
            from .sas_capture import compact_recheck
            compact = compact_recheck(*closing, values["batch"])
            if compact is not None:
                batch, times = compact
                self._append("sas-confirm", source=self.source, ordinal=self.ordinal,
                             batch=batch, durations_ms=times)
                return
        self.activity_key = self.base_times = self.source = None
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
def recording(defaults, mode, *, _trace=None, **settings):
    trace = Trace() if _trace is None else _trace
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
                expected = os.fstat(raw.fileno())
                if not trace.failed:
                    result = _publish(root, folder, name, raw, (trace.size, trace.digest.digest()))
                    if result:
                        target,expected = result
                        trace.path = folder/target
                try:
                    if not os.path.samestat(os.fstat(root),folder.lstat()):
                        raise OSError("diagnostic directory changed")
                    current = archive._same(root,trace.path.name,expected)
                    if archive._snapshot(current) != archive._snapshot(expected):
                        raise OSError("diagnostic content changed")
                except (OSError,ValueError) as exc:
                    trace.failed,trace.path = True,None
                    _warning("Diagnostic location unavailable (%s)" % exc)
                try:
                    _recover(root, folder, name)
                except Exception as exc:
                    _warning("Previous log recovery deferred (%s)" % exc)
