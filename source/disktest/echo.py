"""One ordered stream of permanent operator rows. Sinks only select detail."""
from collections import Counter
from dataclasses import replace
from typing import NamedTuple

from .console import method_name, sample_summary
from .controls import Command
from .procedure import FIRMWARE
from .progress import amount, duration, field_prefix
from .records import Preview, Review
from .report import exposure_lines

LEVELS = ("none", "concise", "normal", "verbose")
OFF, CONCISE, NORMAL, VERBOSE = range(len(LEVELS))
OUTCOME_WIDTH = 8
_APPROVAL = ("approve", "reapprove", "approve-return")
_CONTROLS = frozenset(c.value for c in Command)
_SWEEP = frozenset(("zero", "pattern", "read", "readback"))
_OBSERVATIONS = frozenset(("verify", "post", "health", "monitor", "path"))
_NAMES = {
    "baseline": "Baseline health", "post": "Final health", "health": "Health",
    "write": "Write sample", "compare": "Check sample", "flush": "Persist writes",
    "pattern": "Write pattern", "zero": "Write zeros", "read": "Read surface",
    "readback": "Compare surface", "path": "Check path", "wear": "Endurance",
    "monitor": "Monitor", "label": "Create layout", "clear": "Clear layout",
    "activity": "Check activity", "verify": "Check final layout",
}
_OUTCOMES = {"ok": "OK", "passed": "PASS", "blank": "blank"}


# Group at the observation boundary. Even a long firmware poll occupies one
# set of counters in the human view. The trace retains every individual reply.
_SCSI = {0x03:"REQUEST SENSE", 0x12:"INQUIRY", 0x9e:"READ CAPACITY", 0x4d:"LOG SENSE", 0x5a:"MODE SENSE", 0x1d:"SEND DIAGNOSTIC"}


class CommandStats:
    def __init__(self):
        self.names = Counter()
        self.size = self.duration = self.errors = 0

    def observe(self, replies):
        for reply in replies:
            self.size += len(reply.payload)
            self.duration += reply.duration_ms
            opcode = reply.command[0] if reply.command else None
            if opcode == 0x85:
                from .sat_capture import describe
                name, problem = describe(reply)
            else:
                name = _SCSI.get(opcode, "SCSI")
                problem = any((reply.status, reply.masked_status, reply.msg_status, reply.host_status,
                               reply.driver_status, reply.info, reply.sb_len_wr, reply.sense))
            self.names[name] += 1
            self.errors += int(problem)

    def merge(self, other):
        self.names.update(other.names)
        self.size += other.size
        self.duration += other.duration
        self.errors += other.errors
        other.clear()

    def clear(self):
        self.names.clear()
        self.size = self.duration = self.errors = 0

    def take(self):
        if not self.names:
            return ()
        description = "   ".join("%s x%d" % item for item in self.names.items())
        count = sum(self.names.values())
        result = "%d %s   %d B   %d ms" % (count, "reply" if count == 1 else "replies",
                                           self.size, self.duration)
        if self.errors:
            result += "   %d with status or sense" % self.errors
        role = "warning" if self.errors else "note"
        self.clear()
        return (field("SCSI commands", description, "note", VERBOSE),
                field("SCSI result", result, role, VERBOSE))


class Line(NamedTuple):
    role: str
    text: str
    key: str = ""
    detail: int = CONCISE

    def plain(self):
        return self.key + self.text


def field(name, value, role="field", detail=CONCISE):
    return Line(role, str(value), field_prefix(name), detail)


def heading(title):
    yield Line("space", "")
    yield Line("heading", "  " + title)


def name_of(method):
    label = method_name(method)
    return _NAMES.get(method, label if "SMART" in label else label.replace("-", " ").capitalize())


def health_text(health):
    def count(value):
        return str(value) if type(value) is int and value >= 0 else "unknown"

    fields = ["Media errors " + count(health.media_errors), "Non-medium " + count(health.non_medium)]
    used = health.used_percent()
    if used is not None:
        fields.append("Wear %d%%" % used)
    if health.spare is not None:
        fields.append("Spare %s" % health.spare)
    return "   ".join(fields)


def _workload(step, required):
    if step == "auto":
        return "Auto / " + ("Verify" if "pattern" in required else
                            "Write zeros to the entire drive" if "zero" in required else "Read the entire drive")
    return "Extended SMART" if step == "smart" else step.title()


def plan_rows(row):
    yield field("Long step", _workload(row.long_step, row.required), "strong")
    if row.rule_ids:
        yield field("Site rules", ", ".join(row.rule_ids))
    if "readback" in row.required:
        yield field("Bytes to test", amount(row.principal_bytes//2))
        yield field("Write and read back", amount(row.principal_bytes))
    else:
        yield field("Bytes to test", amount(row.principal_bytes))
    yield from heading("What can be overwritten")
    yield field("Samples", "First and last blocks" if row.tail_sample else "First block")
    yield field("Sample limit", "%d B   Retry limit %d B" % (row.sample_limit, row.retry_limit))
    for line in exposure_lines(row):
        key, _, value = line.partition("  ")
        yield field(key, value)
    yield field("Discard", "required" if "discard" in row.required else "off")
    if row.sample_alternative:
        yield field("Grade alternative", "Sample + health   Incomplete " + row.sample_alternative, "warning")
    if isinstance(row, Preview) and row.scratch is not None:
        yield field("Scratch metadata", "%d bytes   Child %d:%d" % (row.scratch.limit, *row.scratch.child))
        for region in row.scratch.regions:
            yield field("Metadata bytes", "[%d, %d)" % region, "note", NORMAL)
    yield field("Final content" if not row.sample_alternative else "Planned content",
                "%s   Layout blank" % row.end_content)
    methods = set(row.required)
    for label, group in (("Health checks", ("baseline", "short-self-test", "health", "wear")),
                         ("Layout checks", ("label", "activity", "clear")),
                         ("Sample checks", ("write", "flush", "compare")),
                         ("Surface checks", ("read", "pattern", "zero", "readback", "extended-self-test")),
                         ("Finish checks", ("discard", "verify", "post"))):
        selected = [name_of(m) for m in group if m in methods]
        if selected:
            diagnostic = any(name in FIRMWARE and name in methods for name in group)
            yield field(label, " / ".join(selected), detail=CONCISE if diagnostic else NORMAL)
            methods.difference_update(group)
    if methods:
        yield field("Additional checks", " / ".join(map(name_of, sorted(methods))), detail=NORMAL)
    yield field("Policy", row.policy, "note", VERBOSE)


def _preview(row, initial, commands, draft):
    if initial:
        yield Line("heading", "  Order and drive")
        yield field("Quality Order", row.reference, "strong")
        if row.model is not None:
            yield field("Model", "%s  Serial  %s" % (row.model, row.serial), "strong")
        yield field("Drive", "%s   %s   %s" % (row.identity, row.maker, row.media.upper()))
        yield field("Capacity", amount(row.logical*row.blocks))
        yield field("Geometry", "%d blocks of %d bytes  PI type %d" % (row.blocks, row.logical, row.pi))
        yield field("Initial layout", row.layout)
        if row.ata_revision:
            yield field("SATA", "Firmware %s   Device Statistics" % row.ata_revision)
        elif row.verify_counter is not None:
            yield field("VERIFY counter", row.counter_label)
        yield from commands.take()
        yield field("Health", health_text(row.health), "warning" if row.health.media_errors else "field")
        if row.health.advisory:
            yield field("Advisory", row.health.advisory, "warning")
        yield field("Session", row.session, "note", VERBOSE if draft is not None else CONCISE)
        yield field("Build", row.build, "note", VERBOSE)
    if draft is None:
        yield from heading("Test plan" if initial else "Revised plan")
        yield from _plan(row)
    else:
        draft[:] = _plan(row)


def _plan(row):
    yield from plan_rows(row)
    if row.layout == "labelled" and row.verify_counter is not None:
        yield field("Existing layout", "Erase partitions and refresh this disk's kernel map", "warning")
    exposure = ("Overwrites the entire drive" if {"zero","pattern"} & set(row.required)
                else "Overwrites sample blocks, including in Read and Extended SMART")
    yield field("Approval required", "Destructive   "+exposure, "warning")


def _health_change(session, post):
    if session.baseline is None:
        return "No baseline for comparison"
    before, after = health_text(session.baseline), health_text(post.health)
    changes = [] if before == after else [before+" -> "+after]
    # Native remapped and pending counts can change independently of the
    # media error total. Compare only the linked initial and final series.
    original, last = session.trend.original, post.counter
    if original is not None or last is not None:
        if not original or not last or original.domain != last.domain:
            changes.append("Native counter comparison unavailable")
        else:
            for key in ("remapped", "pending"):
                old, new = getattr(original, key), getattr(last, key)
                if old != new:
                    changes.append("%s %d -> %d" % (key.title(), old, new))
    return "   ".join(changes) or "No change in reported counters"


def _summary(session, post):
    plan = session.plan
    target, coverage = plan.target, session.surface.coverage
    yield field("Target", target.serial or target.identity, "strong")
    yield field("Approved work", _workload(plan.order.long_step, plan.procedure.required))
    yield field("Samples verified", sample_summary(session))
    if plan.surface is None:
        yield field("Confirmed bytes", "No surface pass requested")
    else:
        # Never fold a functional sample or an extra attempt into long-pass proof.
        counts = {key: coverage.count(key)*target.logical
                  for key in ("read", "written", "persisted", "compared")}
        yield field("Confirmed bytes", "Long pass only   " + "   ".join(
            "%s %d" % item for item in counts.items()))
        required = ["read"] if plan.surface == "read" else ["written", "persisted"]
        if session.surface.needs_comparison:
            required.append("compared")
        size = target.blocks*target.logical
        left = ["%s %d bytes" % (k, size-counts[k]) for k in required if counts[k] < size]
        if left:
            yield field("Long pass left", "   ".join(left), "warning")
    if post and session._current_post() and post.ticket == session.proofs["post"]:
        yield field("Health change", _health_change(session, post))
    else:
        yield field("Final health", "Unconfirmed", "warning")


def _assessment(decision, session=None, post=None):
    yield from heading("Assessment")
    role = {"PASS": "success", "FAIL": "error"}.get(decision.grade, "warning")
    result = decision.grade or "No grade"
    if decision.sample_for:
        result += "   Sample + health only"
    yield field("Result", result, role)
    if session is not None:
        yield from _summary(session, post)
    yield field("Procedure", decision.work_status, "warning" if decision.missing else "field")
    if not decision.grade:
        yield field("Next", "Check outstanding work and private evidence before retrying", "warning")
    if decision.failures:
        yield field("Failures", ", ".join(decision.failures), "error")
    if decision.missing:
        yield field("Outstanding", ", ".join(decision.missing), "warning")
    if decision.sample_for:
        yield field("Pass basis", "Sample + health   Incomplete " + decision.sample_for, "warning")


def _step(row, span, logical, *, unchanged=False):
    success = row.result in _OUTCOMES
    detail = CONCISE
    role = "step" if success else ("error" if row.decision.failures else "warning")
    if success:
        if row.method in _CONTROLS:
            role = "choice"
        elif row.method in ("monitor", "path"):
            detail = VERBOSE
        elif row.method in ("write", "flush"):
            detail = NORMAL
    status = _OUTCOMES.get(row.result, row.result)
    if row.result == "cancelled-write":
        status = "Stopped before submission"
    elif row.result == "cancelled-read":
        status = "Stopped before next read"
    if span:
        bounds = "[%d, %d)" % span
        status = status.ljust(OUTCOME_WIDTH-1) + " LBA " + bounds
        if success and logical:
            status += "   %d B" % ((span[1]-span[0])*logical)
    if unchanged and success:
        status += "   Counters unchanged"
    yield field(name_of(row.method), status, role, detail)
    if row.read_hole:
        label = "Mismatch" if row.result == "mismatch" else "Read interruption"
        yield field(label, "LBA [%d, %d)   Confirmed %d blocks" % (
            *row.read_hole, row.read_hole[0]-row.span[0]), "warning")
    if row.health is not None:
        if not unchanged:
            yield field("Health", health_text(row.health), detail=NORMAL)
        if not unchanged and row.health.source:
            yield field("Health source", row.health.source, "note", VERBOSE)
        if row.health.advisory:
            yield field("Advisory", row.health.advisory, "warning")
    if row.counter:
        link = row.counter
        yield field("Counters", "Remapped %d   Pending %d   Uncorrected %d" % (
            link.remapped, link.pending, link.uncorrected), "note", VERBOSE)
    if row.next_action.method == "wait":
        yield field("Wait", row.next_action.reason, "note")
    if row.content and (not success or row.content.target_fault):
        yield field("Observed SHA-256", row.content.actual, "note", VERBOSE)
        if row.content.expected is not None:
            yield field("Expected SHA-256", row.content.expected, "note", VERBOSE)


class Echo:
    """Group contiguous sweeps and repeated observations at the human boundary."""
    def __init__(self):
        self.initial = True
        self.post = None
        self.window = CommandStats()
        self.logical = self.last_health = None
        self.pending = self.condition = self.last_review = self.warning = None
        self.first_poll = self.custody_wait = None

    def _observations(self):
        first, self.first_poll = self.first_poll, None
        if first and first.ticket != self.last_review.ticket:
            count = self.last_review.ticket - first.ticket
            elapsed = duration(self.last_review.clock - first.clock)
            yield field("Repeated", "%s   +%d   %s" % (name_of(first.method), count, elapsed), "note")

    def flush(self):
        yield from self._observations()
        if self.pending:
            start, last = self.pending
            self.pending = None
            yield from self.window.take()
            yield from _step(last, (start, last.span[1]), self.logical)

    def finish(self, decision=None, clock=None, *, session=None):
        """An outstanding intent can supersede the last settled review."""
        yield from self.flush()
        row, self.last_review = self.last_review, None
        if decision is None:
            if row is None:
                return
            decision, clock = row.decision, row.clock
        yield from _assessment(decision, session, self.post)
        yield field("Elapsed", duration(clock), "note", NORMAL)

    def rows(self, row, commands=None, *, draft=None):
        if commands is None:
            commands = CommandStats()
        if isinstance(row, Preview):
            yield from self.flush()
            self.logical = row.logical
            self.last_health = row.health
            yield from _preview(row, self.initial, commands, draft)
            self.initial = False
            return
        if not isinstance(row, Review):
            return
        if row.method == "post" and row.health and row.result == "ok":
            self.post = row
        # A pause and an End can restate one loss. Preserve the underlying
        # reviews and any new reason, command, evidence, ticket or decision.
        last = self.last_review
        if row.method == "custody" and last and not commands.names:
            if row == replace(last, clock=row.clock, next_action=row.next_action):
                self.last_review = row
                if row.next_action.method == "wait" and row.next_action.reason != self.custody_wait:
                    self.custody_wait = row.next_action.reason
                    yield field("Wait", self.custody_wait, "note")
                return
        self.custody_wait = row.next_action.reason if row.next_action.method == "wait" else None
        # Ignore only the advancing clock, consecutive ticket and wake time.
        # Never merge a command batch, an effect, a change of scope or a gap.
        poll = row.method in _OBSERVATIONS and not commands.names
        if poll and self.first_poll:
            last = self.last_review
            action = replace(last.next_action, wake=row.next_action.wake)
            if row == replace(last, ticket=last.ticket+1, clock=row.clock, next_action=action):
                self.last_review = row
                return
        yield from self._observations()
        self.last_review = row
        decision = row.decision
        condition = decision.grade, decision.failures
        changed = condition != self.condition
        self.condition = condition
        sweep = (not commands.errors and row.method in _SWEEP and row.span and row.result == "ok"
                 and not (row.wear_warning or row.read_hole or row.health or row.counter or row.work
                          or (row.content and row.content.target_fault) or (changed and any(condition))))
        if self.pending:
            start, last = self.pending
            if not (sweep and row.method == last.method and row.span[0] == last.span[1]
                    and row.ticket == last.ticket+1 and row.revision == last.revision
                    and row.session == last.session and row.approval == last.approval):
                yield from self.flush()
        if poll:
            self.first_poll = row
        if sweep:
            self.window.merge(commands)
        else:
            yield from commands.take()
        if sweep:
            self.pending = (self.pending[0] if self.pending else row.span[0], row)
            if row.next_action.method == row.method:
                return
            yield from self.flush()
        elif row.method in _APPROVAL:
            yield from heading("Execution")
            yield field("Order", "Approved  revision %d" % row.revision, "success")
            yield field("Approval SHA-256", row.approval, "note", VERBOSE)
            if row.work:
                yield from plan_rows(row.work)
        elif row.method != "exit":
            same = (row.health is not None and self.last_health is not None
                    and health_text(self.last_health) == health_text(row.health)
                    and not row.counter and not row.health.advisory)
            yield from _step(row, row.span, self.logical, unchanged=same)
            if row.health is not None:
                self.last_health = row.health
        if row.wear_warning:
            warning = (row.health.used_percent(), *row.wear_warning)
            if warning != self.warning:
                yield field("SSD wear warning", "%d%% used  Warning at %d%%  Reject at %d%%" % warning, "warning")
            self.warning = warning
        elif row.health and row.health.used_percent() is not None:
            self.warning = None
        if row.next_action.method != "review" and changed and decision.grade:
            why = ", ".join(decision.failures) or decision.explanation()
            yield field("Drive condition", decision.grade+"   "+why,
                        "error" if decision.failures else "success")
