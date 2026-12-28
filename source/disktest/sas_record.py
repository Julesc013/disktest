"""Bounded optional SAS response file bound to a witnessed offline report."""
from contextlib import contextmanager, ExitStack
from dataclasses import asdict
from hashlib import sha256
import json
import os
from pathlib import Path
import re

from .geometry import ALLOCATION_BYTES, MAX_OFFSET
from .evidence import observer, _allocate, _open_directory, _check_file, _identity
from .procedure import FIRMWARE, HEALTH
from .records import Intent, Preview, Review, Settlement
from .sas_capture import encode_reply
from .sas_wire import COMMANDS, MAX_INQUIRY, SHORT_INQUIRY

_NAME = "sas.jsonl"
# Each capture brackets observations with two identity replies encoded as hex.
_PAGE_GROWTH = 2*2*(MAX_INQUIRY-SHORT_INQUIRY)
_LINE = (64 << 10) + _PAGE_GROWTH + 2*(64+65*512)
_LIMIT = 8 << 20
# Two identity checks, a 4 KiB log, bounded sense bytes, SG metadata
# and the independent station observation, encoded as one JSON line.
_POLL = 20 << 10
# Keep one empty withdrawal row (scope, ticket and phase, no reply payload)
# available even when the next allocation fails after diagnostic acceptance.
_WITHDRAWAL = 1 << 10


def batch(schema, session, ticket, replies, sample, result=None, *, phase=None, quiet=None, event=None):
    """One wire representation for diagnostics and the independent retained evidence."""
    health = result.health if result is not None else None
    row = dict(schema=schema, phase=phase, quiescent=quiet, session=session,
               ticket=ticket.sequence if ticket else 0,
               method=ticket.action.method if ticket else "intake",
               reading=sample.fingerprint if sample else None,
               interval=[sample.started, sample.ended] if sample else None,
               acquisition=health.observation if health else None,
               replies=[encode_reply(r) for r in replies])
    if getattr(sample, "history_error", None) is not None:
        row["history_error"] = dict(command=COMMANDS["diagnostics"][0].hex(), errno=sample.history_error)
    if sample is not None and sample.spare is not None:
        sample.spare.check(sample.drive, session, row["ticket"], sample.started, sample.ended)
        row["spare"] = asdict(sample.spare)
    if phase == "path" or event is not None:
        row["event"] = event
    trace = observer.get()
    if trace is not None:
        trace.commands.observe(replies)
        # Retain the complete OCP data area only in the administrator's journal.
        diagnostic = row
        if row.get("spare",{}).get("ocp") is not None:
            diagnostic = dict(row,spare=dict(row["spare"],ocp=None))
        trace.event("sas", batch=diagnostic)
    return row


class Recorder:
    def __init__(self, directory, root, fd, session, *, direct=False, limit=_LIMIT, firmware=False):
        self.withdrawal = _WITHDRAWAL if firmware else 0
        self.limit = limit
        self.schema = 3 if direct else 2
        self.directory, self.root = Path(directory).absolute(), root
        self.fd, self.session = fd, session
        self.folder = _identity(os.fstat(root))
        self.file = _identity(os.fstat(fd))
        self.stamp = os.fstat(fd).st_ctime_ns
        self.digest, self.size = sha256(), 0
        self.check()

    def check(self):
        root = _open_directory(self.directory)
        try:
            named = os.stat(_NAME, dir_fd=root, follow_symlinks=False)
            opened = os.fstat(self.fd)
            _check_file(named)
            _check_file(opened)
            if (_identity(os.fstat(root)) != self.folder or _identity(os.fstat(self.root)) != self.folder
                    or _identity(named) != self.file or _identity(opened) != self.file
                    or (self.schema == 3 and opened.st_blocks*ALLOCATION_BYTES < self.limit)
                    or self.stamp != opened.st_ctime_ns
                    or named.st_size != self.size or opened.st_size != self.size):
                raise PermissionError("private SAS response file changed")
        finally:
            os.close(root)

    def verify(self):
        """Recheck every retained native byte against the live acquisition digest."""
        self.check()
        digest = sha256()
        for start in range(0, self.size, _LINE):
            data = os.pread(self.fd, min(_LINE, self.size-start), start)
            digest.update(data)
        self.check()
        if digest.digest() != self.digest.digest():
            raise PermissionError("retained SAS response changed")

    def _extend(self, needed):
        # The poll estimate buys the initial extent, never an attempt count.
        if needed > MAX_OFFSET:
            raise OSError("SAS evidence exceeds the Linux file offset range")
        size = min(MAX_OFFSET, max(needed, self.limit + _LIMIT))
        self.check()
        try:
            _allocate(self.fd, size)
            self.limit = size
        finally:
            # Even ENOSPC can change ctime through partial allocation. Keep
            # only the old allowance on failure. Recheck every acknowledged
            # byte, identity and extent before using the withdrawal reserve.
            try:
                self.stamp = os.fstat(self.fd).st_ctime_ns
                self.verify()
            except BaseException:
                self.stamp = None
                raise

    def record(self, ticket, replies, sample, result=None, *, phase=None, quiet=None, event=None):
        self.check()
        row = batch(self.schema, self.session, ticket, replies, sample, result,
                    phase=phase, quiet=quiet, event=event)
        line = json.dumps(row, separators=(",", ":"), sort_keys=True).encode("ascii")+b"\n"
        bound = _POLL + _PAGE_GROWTH if self.schema == 3 and phase in ("active","pending","terminal") else _LINE
        if len(line) > bound:
            raise ValueError("unexpected SAS response size")
        if self.schema == 3:
            needed = self.size + len(line) + (0 if phase == "lost" else self.withdrawal)
            if needed > self.limit:
                self._extend(needed)
        elif self.size+len(line) > _LIMIT:
            raise ValueError("simulation evidence allowance exhausted")
        if os.write(self.fd, line) != len(line):
            raise OSError("incomplete SAS record")
        os.fsync(self.fd)
        if self.schema == 3 and os.pread(self.fd,len(line),self.size) != line:
            raise PermissionError("native evidence append differs from the acquired bytes")
        self.digest.update(line)
        self.size += len(line)
        self.stamp = os.fstat(self.fd).st_ctime_ns
        self.check()


def native_reservation(polls):
    if type(polls) is not int or not 0 <= polls <= (MAX_OFFSET-_LIMIT)//_POLL:
        raise PermissionError("need a bounded native poll reservation")
    return _LIMIT + polls*_POLL


@contextmanager
def new_record(directory, session, *, reserve=False, polls=0):
    limit = native_reservation(polls)
    if polls and not reserve:
        raise PermissionError("need a bounded native poll reservation")
    with ExitStack() as cleanup:
        root = _open_directory(directory)
        cleanup.callback(os.close, root)
        fd = os.open(_NAME, os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=root)
        cleanup.callback(os.close, fd)
        _check_file(os.fstat(fd))
        if reserve:
            _allocate(fd, limit)
        os.fsync(root)
        yield Recorder(directory, root, fd, session, direct=reserve, limit=limit, firmware=bool(polls))


@contextmanager
def verify_record(directory, expected=None, *, checkpoint=None):
    """Pair each retained acquisition with its review while the journal streams."""
    with ExitStack() as cleanup:
        root = _open_directory(directory)
        cleanup.callback(os.close, root)
        try:
            named = os.stat(_NAME, dir_fd=root, follow_symlinks=False)
        except FileNotFoundError:
            if expected is not None or checkpoint is not None:
                raise ValueError("missing requested SAS evidence")
            yield None
            return
        _check_file(named)
        if not 0 < named.st_size <= MAX_OFFSET:
            raise ValueError("invalid SAS evidence extent")
        if checkpoint is not None and (type(checkpoint.native_bytes) is not int
                                       or checkpoint.native_bytes != named.st_size):
            raise ValueError("native extent differs from the independent checkpoint")
        fd = os.open(_NAME, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=root)
        stream = cleanup.enter_context(os.fdopen(fd, "rb"))
        identity = _identity(named)
        _check_file(os.fstat(fd))
        if _identity(os.fstat(fd)) != identity:
            raise PermissionError("SAS evidence replaced during open")
        digest = sha256()

        schema = None

        def withdrawn(row):
            return (schema == 3 and row.result == "lost" and row.health is None
                    and "custody" in row.decision.missing and row.decision.grade != "PASS"
                    and row.native_digest == digest.hexdigest())

        spare_pool = None
        def take(row, method, sequence, acquisition):
            nonlocal schema, spare_pool
            data = stream.readline(_LINE+1)
            if len(data) > _LINE or not data.endswith(b"\n"):
                raise ValueError("missing complete SAS record")
            try:
                record = json.loads(data)
            except (RecursionError, UnicodeError) as exc:
                raise ValueError("invalid SAS record") from exc
            # JSON booleans and floats can compare equal to integer IDs.
            # Require the wire type on every line, including the intake.
            if (type(record) is not dict or type(record.get("schema")) is not int
                    or type(record.get("ticket")) is not int):
                raise ValueError("invalid SAS schema or ticket")
            if schema is None:
                schema = record.get("schema")
            if (schema not in (1, 2, 3)
                    or (schema != 3 and named.st_size > _LIMIT)
                    or record.get("schema") != schema or record.get("session") != row.session
                    or record.get("ticket") != sequence
                    or (method != "custody" and record.get("method") != method)):
                raise ValueError("SAS record and journal disagree")
            spare = record.get("spare")
            if isinstance(spare,dict) and spare.get("ocp") is not None:
                from .sas_spare import replay
                try:
                    revisions = {bytes.fromhex(reply[1])[32:36].decode("ascii").strip()
                                 for reply in record["replies"] if reply[0] == "12000000ff00"}
                except (IndexError, KeyError, TypeError, ValueError) as exc:
                    raise ValueError("invalid SAS SSD inquiry record") from exc
                if (len(revisions) != 1 or spare.get("session") != row.session
                        or type(spare.get("ticket")) is not int or spare["ticket"] != sequence):
                    raise ValueError("unbound SAS SSD spare record")
                current = replay(spare["ocp"],spare.get("evidence"),spare.get("percentage"),revisions.pop())
                if (type(row) in (Preview,Review) and row.health is not None
                        and row.health.spare != current.percentage):
                    raise ValueError("SAS SSD spare share disagrees with journal")
                if spare_pool is not None and not current.follows(spare_pool):
                    raise ValueError("stale SAS SSD spare observation")
                spare_pool = current
            digest.update(data)
            observed = record.get("acquisition")
            if observed != acquisition:
                # A direct health batch can reach disk just before loss of
                # custody or of the review acknowledgement. The withdrawal
                # must attest this exact stream without crediting the reading.
                source = record.get("method")
                if (method != "custody" or not withdrawn(row)
                        or type(source) is not str or source not in HEALTH or record.get("phase") is not None
                        or type(observed) is not str or not re.fullmatch("[0-9a-f]{64}", observed)):
                    raise ValueError("SAS acquisition and journal disagree")
            return record.get("phase")

        def diagnostic(row, *, lost=False, withdrawal=None, partial=False):
            def read():
                return take(row, row.method, row.ticket, None)
            # Only a separately witnessed open intent can end between phases.
            # An absent acceptance row cannot establish absence of submission.
            if partial and not stream.peek(1):
                return "none"
            phase = read()
            if phase == "lost" and lost:
                return
            if phase != "before":
                raise ValueError("missing earlier diagnostic history")
            if partial and not stream.peek(1):
                return phase
            phase = read()
            if schema == 3:
                if phase == "lost" and lost:
                    return
                if phase != "accepted":
                    raise ValueError("missing confirmed diagnostic submission")
                if partial and not stream.peek(1):
                    return phase
                phase = read()
            active = False
            while phase in ("active", "pending"):
                active |= phase == "active"
                if partial and not stream.peek(1):
                    return phase
                phase = read()
            if lost and schema == 3 and active and phase == "terminal":
                # The terminal log is a device observation. Only a matching
                # unresolved settlement can attest later withdrawal. Older
                # unbound recordings need an explicit subsequent loss row.
                if withdrawal is not None and withdrawal == digest.hexdigest():
                    return
                phase = read()
            expected = "lost" if lost else "terminal"
            if phase != expected or (not lost and not active):
                raise ValueError("diagnostic history disagrees with settlement")
            return phase

        intake = settlement = None

        def consume(row, *, unreviewed=False):
            nonlocal intake, settlement
            if unreviewed:
                if checkpoint is None or schema != 3:
                    raise ValueError("missing independent direct diagnostic checkpoint")
                if type(row) is Intent and row.method in FIRMWARE:
                    return diagnostic(row, partial=True)
                if type(row) is Settlement and row.effect == "complete" and row.intent.method in FIRMWARE:
                    diagnostic(row.intent)
                    return "settled without review"
                raise ValueError("expected an open diagnostic or a completed settlement")
            previous = settlement
            settlement = row if type(row) is Settlement and row.intent.method in FIRMWARE else None
            if type(row) is Preview:
                identity = row.session, row.identity, row.health, row.logical, row.blocks
                if intake is None:
                    take(row, "intake", 0, None)
                    intake = identity
                elif identity != intake:
                    raise ValueError("revised preview differs from the received drive")
            elif type(row) is Review and row.method == "approve" and spare_pool is not None:
                # Approval echoes intake. There is no new native line here.
                if not intake or row.health is None or row.health.spare != intake[2].spare:
                    raise ValueError("SAS SSD spare share differs from approval")
            elif (type(row) is Review and row.method == "custody" and schema == 3
                  and previous and previous.effect == "complete"):
                # A replacement store can retain the terminal receipt but
                # cannot inherit the original owner's diagnostic credit.
                intent = previous.intent
                if row.session != intent.session or row.ticket != intent.ticket:
                    raise ValueError("diagnostic withdrawal differs from its settlement")
                diagnostic(intent)
                if not withdrawn(row):
                    raise ValueError("unconfirmed diagnostic history on withdrawal")
            elif type(row) is Review and row.method == "custody" and not stream.peek(1):
                # Losing a byte worker or the final lease is not another
                # acquisition. The independent report still binds the file.
                return
            elif type(row) is Review and row.method in HEALTH | {"custody"}:
                take(row, row.method, row.ticket, row.health.observation if row.health else None)
            elif type(row) is Review and schema in (2,3):
                if schema == 3 and row.method == "path":
                    if take(row, row.method, row.ticket, None) != "path":
                        raise ValueError("missing path evidence")
                elif row.method == "activity":
                    if take(row, row.method, row.ticket, None) != "activity":
                        raise ValueError("missing activity observation")
                elif row.method in FIRMWARE:
                    if row.result in ("cancelled", "busy"):
                        if (not previous or previous.effect != "absent"
                                or previous.intent.method != row.method or previous.intent.ticket != row.ticket
                                or (row.result == "cancelled" and take(row,row.method,row.ticket,None) != "before")
                                or row.native_digest != digest.hexdigest()):
                            raise ValueError("unproven diagnostic cancellation")
                    else:
                        diagnostic(row)
            elif (schema in (2,3) and type(row) is Settlement and row.intent.method in FIRMWARE
                  and row.effect == "unknown"):
                diagnostic(row.intent, lost=True, withdrawal=row.native_digest)

        yield consume, digest
        final = os.stat(_NAME, dir_fd=root, follow_symlinks=False)
        _check_file(final)
        if checkpoint is not None and (schema != 3 or type(checkpoint.native_digest) is not str
                                       or digest.hexdigest() != checkpoint.native_digest):
            raise ValueError("native observations differ from the independent checkpoint")
        if (stream.read(1) or _identity(final) != identity or final.st_size != named.st_size
                or final.st_ctime_ns != named.st_ctime_ns or (expected is not None and (
                    _identity(os.fstat(expected.fd)) != identity or expected.size != final.st_size
                    or digest.digest() != expected.digest.digest()))):
            raise ValueError("SAS record differs from the received observations")
