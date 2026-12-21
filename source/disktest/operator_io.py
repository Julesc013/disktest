"""Optional operator text sinks. Private evidence is owned by the session."""
from contextlib import contextmanager
from hashlib import sha256
import os
from pathlib import Path
import re

from .console import method_name, safe_text, screen_lines
from .evidence import _open_directory
from .records import Intent, Preview, Resolution, Review

LEVELS = ("none", "concise", "normal", "verbose", "debug")


def edit_order(keys, prefix="QO"):
    if type(keys) is not str or type(prefix) is not str or not keys or len(keys) > 64:
        raise ValueError("enter a Quality Order")
    value = prefix
    if keys[:2].upper() == "QO":
        value = ""
    for char in keys:
        if char in ("\b", "\x7f"):
            value = value[:-1]
        elif char.isascii() and char.isalnum():
            value += char.upper()
        else:
            raise ValueError("unexpected character in Quality Order")
    if not re.fullmatch("QO[0-9]{6}", value):
        raise ValueError("expected QO and six digits")
    return value


def _component(value):
    if type(value) is not str or not value:
        raise ValueError("missing filename field")
    safe = re.sub("[^A-Za-z0-9_-]+", "-", value).strip("-_") or "unknown"
    if len(safe) > 48 or safe != value:
        safe = safe[:36] + "-" + sha256(value.encode()).hexdigest()[:10]
    return safe


@contextmanager
def activity_file(directory, order, brand, model, serial, session, *, report=False):
    """Exclusive output beneath a private caller-approved off-target folder."""
    stem = "_".join((edit_order(order), _component(brand), _component(model), _component(serial)))
    suffix = "-" + _component(session)[:12]
    root = Path(directory).absolute()
    folder = _open_directory(root)
    try:
        index = 0
        while True:
            extra = "" if not index else suffix + ("-%d" % index if index > 1 else "")
            name = stem + extra + (".report.txt" if report else ".log.txt")
            try:
                fd = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                             0o600, dir_fd=folder)
                break
            except FileExistsError:
                index += 1
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
            yield root / name, stream
    finally:
        os.close(folder)


def exposure_lines(row):
    if row.stability_seconds is None:
        return
    writes = "zero" in row.required or "pattern" in row.required
    planned = row.principal_bytes//(1+int("readback" in row.required)) if writes else 0
    limit = "not specified" if row.principal_write_limit is None else "%d bytes" % row.principal_write_limit
    yield "Principal write  %d bytes  Limit  %s" % (planned, limit)
    yield "Recovery observation  %d seconds" % row.stability_seconds


def _workload(row, human):
    if row.sample_alternative:
        yield "Verified sample may support the drive grade if %s is left incomplete" % row.sample_alternative
    yield "Discard  " + ("required" if "discard" in row.required else "off")
    step = row.long_step
    if human:
        if step == "auto":
            if "zero" in row.required:
                step = "Auto selected Write for this HDD"
            elif "read" in row.required:
                step = "Auto selected Read for this SSD"
            else:
                raise ValueError("missing Auto workload")
        else:
            step = "Extended SMART" if step == "smart" else step.title()
    yield "Long step  %s  Principal transfer  %d bytes" % (step, row.principal_bytes)
    yield "Required  " + ", ".join(method_name(m) if human else m for m in row.required)
    if row.tail_sample:
        yield "Samples  first and last logical blocks"
    yield "Sample limit  %d bytes  Retry limit  %d bytes" % (row.sample_limit, row.retry_limit)
    yield from exposure_lines(row)


def lines(row, level, sequence, *, header=True, human=False):
    """Render the same typed event for screen, file and private export."""
    detail = LEVELS.index(level)
    if not detail:
        return
    if type(row) is Preview:
        if header:
            yield "Quality Order  %s  %s" % (row.order, row.brand)
            yield "Drive  %s  %s  %s" % (row.identity, row.maker, row.media)
            if row.model is not None:
                yield "Model  %s  Serial  %s" % (row.model, row.serial)
            yield "Session  %s  %s" % (row.session, row.build)
            yield "Initial layout  %s  Health  %s" % (row.layout, row.health)
        yield "Geometry  %d blocks of %d bytes  PI type %d" % (row.blocks, row.logical, row.pi)
        yield from _workload(row, human)
        if row.scratch is not None:
            yield "Scratch metadata  %d bytes for creation and removal" % row.scratch.limit
            yield "Reserved child  %d:%d" % row.scratch.child
            for region in row.scratch.regions:
                yield "Metadata bytes  [%d, %d)" % region
        label = "Planned content" if row.sample_alternative else "Final content"
        yield "%s  %s  Layout  blank" % (label, row.end_content)
        yield "Policy  %s  Approval required" % row.policy
    elif type(row) is Review:
        if row.method in ("approve", "reapprove", "approve-return"):
            yield "Approved  revision %d" % row.revision
            if row.work is not None:
                yield from _workload(row.work, human)
                label = "Planned content" if row.work.sample_alternative else "Final content"
                yield "%s  %s  Layout  blank" % (label, row.work.end_content)
                yield "Content generation  %d  Attachment  %d" % (row.work.generation, row.work.attachment)
                yield "Policy  %s" % row.work.policy
        elif detail >= 2 or row.method not in ("monitor", "path"):
            extent = " [%d, %d)" % row.span if row.span else ""
            label = method_name(row.method) if human else row.method
            yield "%s%s  %s" % (label, extent, row.result)
        if row.wear_warning:
            yield "SSD wear warning  %d%% used  Warning at %d%%  Reject at %d%%" % (
                row.health.used_percent(), *row.wear_warning)
        if row.read_hole:
            yield "Read interruption  [%d, %d)  Confirmed before interruption  %d blocks" % (
                row.read_hole[0], row.read_hole[1], row.read_hole[0]-row.span[0])
        if row.method != "exit" and (row.next_action.method == "review" or row.decision.grade):
            yield "Result  " + (row.decision.grade or "No grade")
            yield "Why  " + row.decision.explanation()
            yield row.decision.procedure_status()
        if detail >= 2 or row.decision.grade or row.next_action.method == "wait":
            name = row.next_action.method
            yield "Next  %s  %s" % (method_name(name) if human else name, row.next_action.reason)
        if detail >= 3:
            yield "Ticket  %d  Elapsed  %ds  Route  %s" % (row.ticket, row.clock, row.next_action.route)
            if row.health is not None:
                yield "Health  %s" % row.health
                if row.health.advisory:
                    yield "Health advisory  " + str(row.health.advisory)
                if detail >= 4 and row.health.source:
                    yield "Health source  " + row.health.source
                    yield "Acquisition SHA-256  " + str(row.health.observation)
        if detail >= 4:
            yield "Approval digest  %s  Revision  %d" % (row.approval, row.revision)
            if row.counter:
                link = row.counter
                yield "Counter  %s  %s  Capture %d  [%d, %d] s" % (
                    link.raw_id, link.domain, link.sequence, link.started, link.ended)
                yield "Remapped %d  Pending %d  Uncorrected %d" % (link.remapped, link.pending, link.uncorrected)
            if row.content:
                data = row.content
                yield "Observed SHA-256  %s  %s" % (data.actual, data.reader)
                if data.expected is not None:
                    yield "Expected SHA-256  %s  %s" % (data.expected, data.verifier)
                    yield "Path checked  %s  Target fault  %s" % (data.path_checked, data.target_fault)
    elif type(row) is Intent:
        label = method_name(row.method) if human else row.method
        yield "Intent  #%d %s  bytes [%d, %d)  %s" % (row.ticket, label, *row.span, row.route)
    else:
        yield "Effect  #%d %s  %s" % (row.intent.ticket, row.effect, row.span)
        if type(row) is Resolution:
            yield "Resolution witness  " + row.witness
    if detail >= 4:
        yield "Evidence frame %d  %s" % (sequence, type(row).__name__)


class Output:
    def __init__(self, display, screen, level, recording, *, trace=None):
        self.trace = trace
        if display not in LEVELS or level not in LEVELS:
            raise ValueError("unknown view level")
        self.level = level
        self.sinks = (("screen", display, screen), ("recording", level, recording))
        self.lost = set()
        self.header = True

    def emit(self, row, sequence):
        if self.trace is not None:
            self.trace.observe(row, sequence)
        for name, level, stream in self.sinks:
            if level == "none" or name in self.lost:
                continue
            try:
                if stream is None:
                    raise ValueError("unavailable output")
                for line in lines(row, level, sequence, header=self.header, human=True):
                    parts = screen_lines(stream, line) if name == "screen" else (safe_text(line, True),)
                    for part in parts:
                        if stream.write(part + "\n") != len(part)+1:
                            raise OSError("incomplete operator output")
                stream.flush()
            except (OSError, ValueError, UnicodeError):
                self.lost.add(name)
                if self.trace is not None:
                    self.trace.event("output-lost", sink=name, frame=sequence)
                if name == "recording" and "screen" not in self.lost:
                    screen = self.sinks[0][2]
                    if screen is not None and self.sinks[0][1] != "none":
                        try:
                            for line in screen_lines(screen, "Recording incomplete. Check the private evidence."):
                                if screen.write(line+"\n") != len(line)+1:
                                    raise OSError("short warning")
                            screen.flush()
                        except (OSError, ValueError, UnicodeError):
                            self.lost.add("screen")
        if type(row) is Preview:
            self.header = False


def export(snapshot, stream):
    """Export only a bounded, verified capture. Never include the unconfirmed suffix."""
    if not snapshot.verified or not snapshot.synced or type(snapshot.synced[0]) is not Preview:
        raise ValueError("need a witnessed transcript with its initial preview")
    for seq, row in enumerate(snapshot.synced, 1):
        for line in lines(row, "debug", seq, header=seq == 1):
            stream.write(safe_text(line, True) + "\n")
    if snapshot.history.outstanding or snapshot.history.unresolved:
        stream.write("Outstanding effect requires reconciliation\n")
    stream.flush()


_REPORT = "DiskTest 0.9 RC14   OFFLINE   Private session report"


def _project(directory, witness, staged, native=None, *, legacy=False):
    from .sas_record import verify_record
    from .evidence import _scan, replay

    checked = replay(directory, witness, collect=False)
    if not checked.verified or not checked.history.preview:
        raise ValueError("need a witnessed session with intake evidence")
    checksum = sha256()
    # Cumulative completed requests, not unique coverage. A short or
    # uncertain read cannot charge its entire requested range.
    reads = {"read": 0, "readback": 0}
    seq = 0

    def emit(line):
        text = safe_text(line, True) + "\n"
        checksum.update(text.encode("utf-8"))
        staged.write(text)

    def render(row):
        nonlocal seq
        if bodies:
            bodies[0](row)
        if type(row) is Review and row.method in reads and row.span and (row.result == "ok" or row.read_hole):
            first, end = row.span
            if end > checked.history.preview.blocks:
                raise ValueError("read extent outside approved geometry")
            confirmed = row.read_hole[0] if row.read_hole else end
            reads[row.method] += (confirmed-first)*checked.history.preview.logical
        seq += 1
        if seq == 1 and type(row) is not Preview:
            raise ValueError("missing initial order")
        for line in lines(row, "debug", seq, header=seq == 1):
            if not line.startswith(("Result  ", "Why  ")):
                emit(line)
        if type(row) is Review and row.decision.missing:
            emit("Open at frame %d  %s" % (seq, ", ".join(row.decision.missing)))
        if type(row) is Review and row.decision.failures:
            emit("Findings at frame %d  %s" % (seq, ", ".join(row.decision.failures)))

    emit(_REPORT if legacy else _REPORT+" v2")
    emit("Fictional target and injected provider evidence. No hardware qualification.")
    emit("Acknowledged frames  %d  Journal bytes  %d" % (witness.sequence, witness.end))
    emit("Journal SHA-256  " + witness.digest)
    with verify_record(directory, native) as bodies:
        snapshot = _scan(directory, witness, False, render)
    if bodies:
        emit("Native SAS SHA-256  " + bodies[1].hexdigest())
    if not snapshot.verified or seq != witness.sequence or snapshot.history != checked.history:
        raise ValueError("evidence changed during projection")
    history = snapshot.history
    emit("")
    emit("Current assessment at frame %d" % seq)
    label = "Initial sweep" if legacy else "Initial writes"
    emit("Written principal  %d bytes  %s  %d bytes" % (
        history.principal_bytes, label, history.initial_write_bytes))
    if not legacy:
        emit("Successful reads  %d bytes  Successful readback  %d bytes" % (
            reads["read"], reads["readback"]))
    emit("Charged samples  %d bytes  Charged retries  %d bytes" % (
        history.sample_bytes, history.retry_bytes))
    emit("Observed scratch metadata  %d bytes" % history.metadata_bytes)
    decision = history.review.decision if history.review else None
    if history.outstanding or history.unresolved:
        emit("Outstanding effect  #%d  %s  bytes [%d, %d)" % (
            history.last.ticket, history.last.method, *history.last.span))
        if history.conflict:
            emit("Conflicting settlement evidence")
        if history.confirmed_failures:
            emit("Previously confirmed failures  " + ", ".join(history.confirmed_failures))
    elif decision:
        emit(decision.procedure_status())
        if decision.sample_for:
            emit(decision.explanation())
        if decision.missing:
            emit("Still required  " + ", ".join(decision.missing))
        if decision.failures:
            emit("Confirmed failures  " + ", ".join(decision.failures))
    else:
        emit("No settled review in this prefix")
    result = decision.grade if decision else None
    if history.confirmed_failures and (history.outstanding or history.unresolved):
        result = "FAIL"
    emit("Result  " + (result or "No grade"))
    staged.write("Report SHA-256  " + checksum.hexdigest() + "\n")


def export_prefix(directory, witness, stream, *, native=None):
    """Stage a read-only text projection. Never print an unverified partial scan."""
    from tempfile import TemporaryFile
    # Keep staging off the target and out of memory for segmented sessions.
    with TemporaryFile(mode="w+", dir=directory, encoding="utf-8", newline="\n") as staged:
        _project(directory, witness, staged, native)
        staged.seek(0)
        while True:
            block = staged.read(16384)
            if not block:
                break
            while block:
                count = stream.write(block)
                if type(count) is not int or not 0 < count <= len(block):
                    raise OSError("short report write")
                block = block[count:]
        stream.flush()


def verify_saved_report(directory, source, *, incomplete=False):
    """Compare a separately retained binary input stream with the requested journal state.

    This checks consistency. It cannot establish the authenticity of two
    jointly replaced copies, resume work or recreate an execution privilege.
    """
    import re
    from .evidence import PrefixWitness, _scan
    header = [source.readline(256) for _ in range(4)]
    extent = re.fullmatch(rb"Acknowledged frames  ([1-9][0-9]{0,15})  Journal bytes  ([1-9][0-9]{0,15})\n", header[2])
    digest = re.fullmatch(rb"Journal SHA-256  ([a-f0-9]{64})\n", header[3])
    if not extent or not digest:
        raise ValueError("missing independent report witness")
    witness = PrefixWitness(int(extent[1]), int(extent[2]), digest[1].decode("ascii"))

    def check_state():
        state = _scan(directory, witness, False, exact=True)
        from .procedure import FIRMWARE, HEALTH, MUTATIONS
        if not state.verified or state.problem or state.history.outstanding or state.history.conflict:
            raise ValueError("invalid or unacknowledged journal")
        if (incomplete and state.history.unresolved and state.history.last is not None
                and state.history.last.method in FIRMWARE | MUTATIONS and state.history.review is None):
            return
        if not state.history.review or state.history.unresolved:
            raise ValueError("journal does not match a settled prefix")
        last = state.history.review
        if incomplete:
            custody = (last.method == "custody" and last.result == "lost" and "custody" in last.decision.missing)
            counters = (last.method in HEALTH and last.result == "unknown"
                        and "native-warning" in last.decision.missing)
            if last.decision.grade == "PASS" or not (custody or counters):
                raise ValueError("expected custody loss or incomparable measurements without a pass")
        elif last.method != "exit":
            raise ValueError("journal does not match one closed session")

    class Compare:
        prefix = b"".join(header)

        def write(self, text):
            data = text.encode("utf-8")
            prior = self.prefix[:len(data)]
            self.prefix = self.prefix[len(prior):]
            if prior + source.read(len(data)-len(prior)) != data:
                raise ValueError("saved report differs from verified evidence")
            return len(text)

        def flush(self):
            if self.prefix or source.read(1):
                raise ValueError("unexpected report suffix")

    check_state()
    # Compare incrementally. The only consumer is private and publishes
    # nothing until both checks finish. Verification needs no writable file.
    comparison = Compare()
    _project(directory, witness, comparison, legacy=header[0] == (_REPORT+"\n").encode())
    comparison.flush()
    check_state()
