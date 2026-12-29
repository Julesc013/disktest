"""Independent projection of the private evidence used to verify an explicit report."""
from dataclasses import dataclass
from hashlib import sha256

from .console import safe_text
from .evidence import PrefixWitness
from .procedure import DATA_WRITES, FIRMWARE
from .records import LINUX_BUILD, LINUX_SAT_BUILD, Intent, Preview, Resolution, Review


@dataclass(frozen=True)
class _JointCheckpoint:
    """Joint witness retained separately before the issuer was lost.

    Never derive this from the recovered files or the report. The surviving
    observer can verify a bounded snapshot, not the fate of a device command.
    """
    journal: PrefixWitness
    native_bytes: int
    native_digest: str


class DiagnosticCheckpoint(_JointCheckpoint):
    """The separately acknowledged firmware command and its native phases."""


class WriteCheckpoint(_JointCheckpoint):
    """The last acknowledged data intent, settlement or persistence review."""


def _check_checkpoint(state, proof):
    history = state.history
    if (not state.verified or state.problem or not history.preview or history.preview.ata_revision
            or not history.preview.native_digest or history.conflict):
        raise ValueError("expected an intact direct SAS checkpoint")
    review = history.review
    if type(proof) is WriteCheckpoint:
        last = history.last
        if not last or last.method not in DATA_WRITES or history.preview.scratch:
            raise ValueError("no direct data write at this boundary")
        if review is not None:
            write = review.method == last.method and review.ticket == last.ticket
            barrier = review.method == "flush" and review.ticket > last.ticket
            if review.decision.grade == "PASS" or not (write or barrier):
                raise ValueError("expected an open data review")
        return
    if history.unresolved:
        raise ValueError("expected an intact direct SAS diagnostic checkpoint")
    if review is None:
        if not history.last or history.last.method not in FIRMWARE:
            raise ValueError("no diagnostic intent at this boundary")
        return
    before = review.method == "baseline" and review.next_action.method in FIRMWARE
    after = (review.method in FIRMWARE and history.last and review.method == history.last.method
             and review.ticket == history.last.ticket)
    if review.decision.grade == "PASS" or not review.native_digest or not (before or after):
        raise ValueError("expected an open diagnostic order")


def verified_review(records, s):
    """Match the displayed outcome to the last durable state before any export."""
    from .evidence import replay
    state = replay(records, s.journal_witness, collect=False)
    if not state.verified or state.problem:
        raise RuntimeError("unverified private review")
    history, ticket = state.history, s.effect_ticket
    if ticket is not None:
        expected = tuple(n*s.plan.target.logical for n in (ticket.action.span or s.surface.whole))
        disputed = (history.write_conflict is not None and s.last_resolution is not None
                    and s.last_resolution[0].ticket is ticket and s.last_resolution[1] == history.last
                    and s.effect_conflict == s.possible == ticket.action.span)
        if (not history.unresolved or history.outstanding
                or (history.conflict and not (disputed or history.layout_conflict and s.effect_conflict))
                or history.last is None or history.last.ticket != ticket.sequence
                or history.last.method != ticket.action.method or history.last.span != expected
                or history.last.session != s.session_id or s.decision().grade == "PASS"
                or s.decision().failures != history.confirmed_failures):
            raise RuntimeError("missing unresolved operation evidence")
    elif not history.review or history.review.decision != s.decision():
        raise RuntimeError("inconsistent private review")
    if s.lost:
        reason = "Drive identity or exclusive use unconfirmed"
    elif history.write_conflict is not None:
        reason = "Conflicting write receipts"
    elif ticket is not None:
        reason = "Operation outcome unconfirmed"
    elif "native-warning" in s.concerns:
        reason = "Health readings cannot be compared"
    else:
        return None, None
    return reason, history.last if ticket is not None else None


def exposure_lines(row):
    if row.stability_seconds is None:
        return
    writes = "zero" in row.required or "pattern" in row.required
    planned = row.principal_bytes//(1+int("readback" in row.required)) if writes else 0
    limit = "not specified" if row.principal_write_limit is None else "%d bytes" % row.principal_write_limit
    yield "Principal write  %d bytes  Limit  %s" % (planned, limit)
    yield "Recovery observation  %d seconds" % row.stability_seconds


def workload(row):
    if row.sample_alternative:
        yield "Verified sample may support the drive grade if %s is left incomplete" % row.sample_alternative
    yield "Discard  " + ("required" if "discard" in row.required else "off")
    step = row.long_step
    yield "Long step  %s  Principal transfer  %d bytes" % (step, row.principal_bytes)
    if row.rule_ids:
        yield "Site rules  " + ", ".join(row.rule_ids)
    yield "Required  " + ", ".join(row.required)
    if row.tail_sample:
        yield "Samples  first and last logical blocks"
    yield "Sample limit  %d bytes  Retry limit  %d bytes" % (row.sample_limit, row.retry_limit)
    yield from exposure_lines(row)


def lines(row, sequence, *, header=True):
    """Frozen report fields. The report verifier compares these bytes exactly."""
    if type(row) is Preview:
        if header:
            yield "Quality Order  %s" % row.reference
            yield "Drive  %s  %s  %s" % (row.identity, row.maker, row.media)
            if row.model is not None:
                yield "Model  %s  Serial  %s" % (row.model, row.serial)
            yield "Session  %s  %s" % (row.session, row.build)
            if row.interpreter is not None:
                yield "Interpreter  "+row.interpreter
            yield "Initial layout  %s  Health  %s" % (row.layout, row.health)
            if row.ata_revision:
                yield "SATA  Firmware %s  Device Statistics" % row.ata_revision
            elif row.verify_counter is not None:
                yield "Device VERIFY counter  "+row.counter_label
        yield "Geometry  %d blocks of %d bytes  PI type %d" % (row.blocks, row.logical, row.pi)
        yield from workload(row)
        if row.scratch is not None:
            yield "Scratch metadata  %d bytes for creation and removal" % row.scratch.limit
            child = "Reserved child  %d:%d" % row.scratch.child
            if row.scratch.child_instance is None:
                yield child
            else:
                yield child + "  instance %d" % row.scratch.child_instance
                yield "Child identity SHA-256  " + row.scratch.child_digest
            if row.scratch.ext4:
                yield "Temporary ext4  bytes [%d, %d)" % row.scratch.extent
                yield "Filesystem allowance  %d bytes for creation and removal" % row.scratch.child_limit
            for region in row.scratch.regions:
                yield "Metadata bytes  [%d, %d)" % region
        label = "Planned content" if row.sample_alternative else "Final content"
        yield "%s  %s  Layout  blank" % (label, row.end_content)
        if row.layout == "labelled" and row.verify_counter is not None:
            yield "Existing layout  Replace partitions and refresh this disk's kernel map"
        yield "Policy  %s  Approval required" % row.policy
    elif type(row) is Review:
        if row.method in ("approve", "reapprove", "approve-return"):
            yield "Approved  revision %d" % row.revision
            if row.work is not None:
                yield from workload(row.work)
                label = "Planned content" if row.work.sample_alternative else "Final content"
                yield "%s  %s  Layout  blank" % (label, row.work.end_content)
                yield "Content generation  %d  Attachment  %d" % (row.work.generation, row.work.attachment)
                yield "Policy  %s" % row.work.policy
        else:
            extent = " [%d, %d)" % row.span if row.span else ""
            label = row.method
            yield "%s%s  %s" % (label, extent, row.result)
        if row.method != "exit":
            if row.skipped:
                yield "Skipped methods  " + ", ".join(row.skipped)
            if row.stop:
                yield "Closeout request  " + row.stop
        if row.wear_warning:
            yield "SSD wear warning  %d%% used  Warning at %d%%  Reject at %d%%" % (
                row.health.used_percent(), *row.wear_warning)
        if row.read_hole:
            label = "Mismatch and digest range" if row.result == "mismatch" else "Read interruption"
            yield "%s  [%d, %d)  Confirmed before interruption  %d blocks" % (
                label, row.read_hole[0], row.read_hole[1], row.read_hole[0]-row.span[0])
        if row.method != "exit" and (row.next_action.method == "review" or row.decision.grade):
            yield "Result  " + (row.decision.grade or "No grade")
            yield "Why  " + row.decision.explanation()
            yield row.decision.procedure_status()
        name = row.next_action.method
        yield "Next  %s  %s" % (name, row.next_action.reason)
        yield "Ticket  %d  Elapsed  %ds  Route  %s" % (row.ticket, row.clock, row.next_action.route)
        if row.health is not None:
            yield "Health  %s" % row.health
            if row.health.advisory:
                yield "Health advisory  " + str(row.health.advisory)
            if row.health.source:
                yield "Health source  " + row.health.source
                yield "Acquisition SHA-256  " + str(row.health.observation)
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
        label = row.method
        yield "Intent  #%d %s  bytes [%d, %d)  %s" % (row.ticket, label, *row.span, row.route)
    else:
        yield "Effect  #%d %s  %s" % (row.intent.ticket, row.effect, row.span)
        if row.effect == "interrupted":
            yield "Uncredited write  bytes [%d, %d)" % (row.failed_from, row.span[1])
        if type(row) is Resolution:
            yield "Resolution witness  " + row.witness
            if row.claim is not None:
                extent = "  bytes [%d, %d)" % row.span if row.span else ""
                yield "Conflicting write claim  " + row.claim + extent
            if row.checked_child:
                yield "Temporary ext4  fresh read-only check confirmed"
        elif row.pending_metadata is not None:
            yield "Unconfirmed scratch write  bytes [%d, %d)" % row.pending_metadata
        elif row.write_progress is not None:
            returned, admitted = row.write_progress
            if row.intent.span[0] < returned:
                yield "Full write returns  bytes [%d, %d)  Persistence unconfirmed" % (row.intent.span[0], returned)
            if returned < admitted:
                yield "Unconfirmed request  bytes [%d, %d)" % (returned, admitted)
            if admitted < row.intent.span[1]:
                yield "Not submitted  bytes [%d, %d)" % (admitted, row.intent.span[1])
        if type(row) is not Resolution and row.front_read_prefix is not None:
            yield "Primary pre-write read recovered  %s  Full range rechecked" % (
                "Interrupted" if row.front_read_prefix == 0 else "First read %d bytes" % row.front_read_prefix)
        if type(row) is not Resolution and row.child is not None:
            child = row.child
            state = "checked" if child.checked else "synced" if child.synced else "unconfirmed"
            yield "Filesystem write  bytes [%d, %d)  %s" % (*child.span, state)
            if child.deferred:
                yield "Temporary ext4  read-only check interrupted"
            yield "Temporary ext4 UUID  " + child.uuid
            yield "Created image SHA-256  " + child.digest
    yield "Evidence frame %d  %s" % (sequence, type(row).__name__)


def export(snapshot, stream):
    """Export only a bounded, verified capture. Never include the unconfirmed suffix."""
    if not snapshot.verified or not snapshot.synced or type(snapshot.synced[0]) is not Preview:
        raise ValueError("need a witnessed transcript with its initial preview")
    for seq, row in enumerate(snapshot.synced, 1):
        for line in lines(row, seq, header=seq == 1):
            stream.write(safe_text(line, True) + "\n")
    if snapshot.history.outstanding or snapshot.history.unresolved:
        stream.write("Outstanding effect requires reconciliation\n")
    stream.flush()


_REPORT = "DiskTest 0.9 RC17   OFFLINE   Private session report"


def _project(directory, witness, staged, native=None, *, legacy=False):
    from .sas_record import verify_record
    from .evidence import _scan, replay

    checkpoint = witness if type(witness) in (DiagnosticCheckpoint, WriteCheckpoint) else None
    firmware = type(checkpoint) is DiagnosticCheckpoint
    observation = None
    if checkpoint is not None:
        if native is not None or legacy or type(checkpoint.journal) is not PrefixWitness:
            raise ValueError("expected a separate diagnostic checkpoint")
        witness = checkpoint.journal
    checked = replay(directory, witness, collect=False)
    if not checked.verified or not checked.history.preview:
        raise ValueError("need a witnessed session with intake evidence")
    if checkpoint is not None:
        _check_checkpoint(checked, checkpoint)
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
        nonlocal seq, observation
        if bodies:
            if firmware and seq+1 == witness.sequence and not checked.history.review:
                observation = bodies[0](row, unreviewed=True)
            else:
                bodies[0](row)
        native_digest = getattr(row,"native_digest",None)
        if native_digest is not None and (not bodies or bodies[1].hexdigest() != native_digest):
            raise ValueError("native evidence differs from its journal checkpoint")
        if type(row) is Review and row.method in reads and row.span and (row.result == "ok" or row.read_hole):
            first, end = row.span
            if end > checked.history.preview.blocks:
                raise ValueError("read extent outside approved geometry")
            confirmed = row.read_hole[0] if row.read_hole else end
            reads[row.method] += (confirmed-first)*checked.history.preview.logical
        seq += 1
        if seq == 1 and type(row) is not Preview:
            raise ValueError("missing initial order")
        for line in lines(row, seq, header=seq == 1):
            if not line.startswith(("Result  ", "Why  ")):
                emit(line)
        if type(row) is Review and row.decision.missing:
            emit("Open at frame %d  %s" % (seq, ", ".join(row.decision.missing)))
        if type(row) is Review and row.decision.failures:
            emit("Findings at frame %d  %s" % (seq, ", ".join(row.decision.failures)))

    protocol = "SAT" if checked.history.preview.ata_revision else "SAS"
    build = checked.history.preview.build
    physical = build in (LINUX_BUILD, LINUX_SAT_BUILD)
    if physical:
        emit(build+"   Private session report v2")
        emit("Direct Linux "+protocol+" order. Results apply to the identified attachment and recorded scope.")
    else:
        emit(_REPORT if legacy else _REPORT+" v2")
        emit("Fictional target and injected provider evidence. No hardware qualification.")
    emit("Acknowledged frames  %d  Journal bytes  %d" % (witness.sequence, witness.end))
    emit("Journal SHA-256  " + witness.digest)
    if firmware:
        emit("Interrupted diagnostic. Historical plan only. No authority to resume or repeat commands.")
    elif checkpoint is not None:
        emit("Interrupted write. Historical plan only. No authority to resume or repeat commands.")
    with verify_record(directory, native, checkpoint=checkpoint) as bodies:
        if physical and not bodies:
            raise ValueError("physical order requires its native evidence")
        snapshot = _scan(directory, witness, False, render)
    if bodies:
        emit("Native "+protocol+" SHA-256  " + bodies[1].hexdigest())
    if not snapshot.verified or seq != witness.sequence or snapshot.history != checked.history:
        raise ValueError("evidence changed during projection")
    history = snapshot.history
    if checkpoint is not None:
        # The rendering scan stops at the last acknowledged frame. A longer
        # or torn source is not the exact snapshot witnessed by the observer.
        _check_checkpoint(_scan(directory, witness, False, exact=True), checkpoint)
        emit("Native bytes  %d" % checkpoint.native_bytes)
    if firmware:
        if history.review:
            observation = "reviewed " + history.review.method
        emit("Diagnostic observation  " + observation)
        if history.outstanding:
            issued = "Submission unknown" if observation in ("none", "before") else "Acceptance recorded"
            emit(issued + ". Settlement unconfirmed. Do not repeat the command.")
        elif not history.review:
            emit("Diagnostic settled. No assessment was acknowledged for this response.")
    elif checkpoint is not None:
        if history.outstanding or history.unresolved:
            emit("Write settlement unconfirmed. Do not repeat the command.")
        elif not history.review:
            emit("Write settlement recorded. No review was acknowledged.")
        if history.review and history.review.method == "flush" and history.review.result == "ok":
            emit("Persistence review recorded for this flush only.")
        else:
            emit("Persistence unconfirmed for this write.")
        if history.preview.layout == "labelled":
            emit("Partition removal unconfirmed. The current kernel map is unknown.")
    emit("")
    emit("Current assessment at frame %d" % seq)
    label = "Initial sweep" if legacy else "Initial writes"
    emit("Written principal  %d bytes  %s  %d bytes" % (
        history.principal_bytes, label, history.initial_write_bytes))
    if history.interrupted_bytes:
        emit("Additional uncredited write exposure  %d bytes" % history.interrupted_bytes)
    if history.interrupted_retry_bytes:
        emit("Uncredited corrective write  %d bytes" % history.interrupted_retry_bytes)
    if not legacy:
        emit("Successful reads  %d bytes  Successful readback  %d bytes" % (
            reads["read"], reads["readback"]))
        if history.retry_bytes and reads["readback"]:
            emit("Readback totals include repeat transfers. Only matching blocks count towards Verify.")
    emit("Charged samples  %d bytes  Charged retries  %d bytes" % (
        history.sample_bytes, history.retry_bytes))
    emit("Observed scratch metadata  %d bytes" % history.metadata_bytes)
    if history.preview and history.preview.scratch and history.preview.scratch.ext4:
        emit("Observed filesystem writes  %d bytes" % history.child_bytes)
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
    elif checkpoint is not None:
        emit("Review outstanding  #%d  %s" % (history.last.ticket, history.last.method))
        if history.confirmed_failures:
            emit("Previously confirmed failures  " + ", ".join(history.confirmed_failures))
    else:
        emit("No settled review in this prefix")
    result = decision.grade if decision else None
    if history.confirmed_failures and (history.outstanding or history.unresolved or checkpoint is not None):
        result = "FAIL"
    emit("Result  " + (result or "No grade"))
    staged.write("Report SHA-256  " + checksum.hexdigest() + "\n")
    return "Linux "+protocol if physical else "offline"


class DestinationError(OSError):
    """Only the selected output failed. The source was already verified."""


def _deliver(operation, *args):
    try:
        return operation(*args)
    except (OSError,ValueError) as exc:
        raise DestinationError("report destination unavailable") from exc


def export_prefix(directory, witness, stream, *, native=None):
    """Project a PrefixWitness or an independently retained joint checkpoint."""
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
                count = _deliver(stream.write,block)
                if type(count) is not int or not 0 < count <= len(block):
                    raise DestinationError("short report write")
                block = block[count:]
        _deliver(stream.flush)


def verify_saved_report(directory, source, *, incomplete=False, checkpoint=None):
    """Compare a separately retained binary input stream with the requested journal state.

    This checks consistency. It cannot establish the authenticity of two
    jointly replaced copies, resume work or recreate an execution privilege.
    An interrupted diagnostic also requires its separate, original checkpoint.
    """
    import re
    from .evidence import _scan
    header = [source.readline(256) for _ in range(4)]
    extent = re.fullmatch(rb"Acknowledged frames  ([1-9][0-9]{0,15})  Journal bytes  ([1-9][0-9]{0,15})\n", header[2])
    digest = re.fullmatch(rb"Journal SHA-256  ([a-f0-9]{64})\n", header[3])
    if not extent or not digest:
        raise ValueError("missing independent report witness")
    witness = PrefixWitness(int(extent[1]), int(extent[2]), digest[1].decode("ascii"))

    def check_state():
        state = _scan(directory, witness, False, exact=True)
        from .procedure import HEALTH, MUTATIONS
        if checkpoint is not None:
            if not incomplete or type(checkpoint) not in (DiagnosticCheckpoint, WriteCheckpoint) or checkpoint.journal != witness:
                raise ValueError("expected the independent witness for this interrupted diagnostic")
            _check_checkpoint(state, checkpoint)
            return
        if (not state.verified or state.problem or state.history.outstanding
                or (state.history.conflict and not (incomplete and (
                    state.history.layout_conflict or state.history.write_conflict is not None)))):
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
    proof = checkpoint if checkpoint is not None else witness
    origin = _project(directory, proof, comparison, legacy=header[0] == (_REPORT+"\n").encode())
    comparison.flush()
    check_state()
    return origin
