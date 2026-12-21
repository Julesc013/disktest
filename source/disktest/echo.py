"""Permanent operator events. Only the terminal adapter adds colour or wrapping."""
from typing import NamedTuple

from .console import method_name
from .controls import Command
from .records import Preview, Review

LEVELS = ("none", "concise", "normal", "verbose", "debug")
_SUCCESS = ("ok", "passed", "blank")
_APPROVAL = ("approve", "reapprove", "approve-return")
_LABEL = 20
_CONTROLS = frozenset(item.value for item in Command)


class Line(NamedTuple):
    role: str
    text: str
    key: str = ""

    def plain(self):
        return self.key + self.text


def field(name, value, role="field"):
    return Line(role, str(value), name.rjust(_LABEL)+"  ")


def heading(title):
    yield Line("space", "")
    yield Line("heading", "  " + title)


def health_text(health):
    body = "Media errors %d   Non-medium %d" % (health.media_errors, health.non_medium)
    used = health.used_percent()
    if used is not None:
        body += "   Wear %d%%" % used
    if health.spare is not None:
        body += "   Spare %s" % health.spare
    return body


def exposure_lines(row):
    if row.stability_seconds is None:
        return
    writes = "zero" in row.required or "pattern" in row.required
    planned = row.principal_bytes//(1+int("readback" in row.required)) if writes else 0
    limit = "not specified" if row.principal_write_limit is None else "%d bytes" % row.principal_write_limit
    yield "Principal write  %d bytes  Limit  %s" % (planned, limit)
    yield "Recovery observation  %d seconds" % row.stability_seconds


def workload(row, human):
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


def _plan(row, detail):
    for line in workload(row, True):
        label, split, value = line.partition("  ")
        if not split:
            yield field("Grade rule", line, "note")
        elif label == "Long step":
            step, _, transfer = value.partition("  Principal transfer  ")
            yield field(label, step, "strong")
            yield field("Principal transfer", transfer)
        else:
            yield field(label, value)
    if isinstance(row, Preview) and row.scratch is not None:
        yield field("Scratch", "%d metadata bytes for creation and removal" % row.scratch.limit)
        yield field("Reserved child", "%d:%d" % row.scratch.child)
        for region in row.scratch.regions:
            yield field("Metadata bytes", "[%d, %d)" % region)
    label = "Planned content" if row.sample_alternative else "Final content"
    yield field(label, "%s  Layout  blank" % row.end_content)
    yield field("Policy", row.policy, "note")


def _preview(row, detail, header):
    if header:
        yield Line("heading", "  01   Order and drive")
        yield field("Quality Order", row.order+"  "+row.brand, "strong")
        if row.model is not None:
            yield field("Model", "%s  Serial  %s" % (row.model, row.serial))
        yield field("Drive", "%s  %s  %s" % (row.identity, row.maker, row.media.upper()))
        yield field("Geometry", "%d blocks of %d bytes  PI type %d" % (row.blocks, row.logical, row.pi))
        yield field("Initial layout", row.layout)
        yield field("Health", health_text(row.health))
        if row.health.advisory:
            yield field("Advisory", row.health.advisory, "warning")
        yield field("Session", row.session, "note")
        if detail >= 3:
            yield field("Build", row.build, "note")
    yield from heading("02   Test plan" if header else "02   Revised plan")
    yield from _plan(row, detail)
    yield field("Approval required", "Review all writes, including samples and recovery.", "warning")


def _details(row, detail):
    if detail >= 3:
        yield field("Ticket", "%d  Elapsed  %ds  Route  %s" % (row.ticket, row.clock, row.next_action.route), "note")
        if row.health is not None and detail >= 4 and row.health.source:
            yield field("Health source", row.health.source)
            yield field("Acquisition SHA-256", row.health.observation, "note")
    if detail >= 4:
        yield field("Approval digest", "%s  Revision  %d" % (row.approval, row.revision), "note")
        if row.counter:
            link = row.counter
            yield field("Counter", "%s  %s  Capture %d  [%d, %d] s" % (
                link.raw_id, link.domain, link.sequence, link.started, link.ended))
            yield field("Changes", "Remapped %d  Pending %d  Uncorrected %d" % (
                link.remapped, link.pending, link.uncorrected))
        if row.content:
            data = row.content
            yield field("Observed SHA-256", "%s  %s" % (data.actual, data.reader), "note")
            if data.expected is not None:
                yield field("Expected SHA-256", "%s  %s" % (data.expected, data.verifier), "note")
                yield field("Path checked", "%s  Target fault  %s" % (data.path_checked, data.target_fault))


def _review(row, detail, group, condition_changed, at_review):
    decision, following = row.decision, row.next_action
    name = following.method
    if row.method in _APPROVAL:
        yield from heading("03   Execution")
        yield Line("success", "  Approved  revision %d" % row.revision)
        if row.work is not None:
            yield from _plan(row.work, detail)
            yield field("Generation", "%d  Attachment  %d" % (row.work.generation, row.work.attachment))
    elif row.method != "exit" or detail >= 3:
        success = row.result in _SUCCESS
        label = method_name(row.method)
        extent = " [%d, %d)" % row.span if row.span else ""
        if detail > 1 or not success or row.method not in ("monitor", "path"):
            role = "step" if success else ("error" if decision.failures else "warning")
            prefix = "  %04d   " % row.ticket
            if row.method in _CONTROLS:
                prefix, role = "  CTRL   ", "choice" if success else role
            if group:
                ticket, start = group
                prefix = "  %04d-%04d   " % (ticket, row.ticket)
                extent = " [%d, %d)" % (start, row.span[1])
            yield Line(role, "%s%s  %s" % (label, extent, row.result), prefix)
    if row.health is not None:
        if detail >= 2 and row.method not in _APPROVAL:
            yield field("Health", health_text(row.health))
        if row.health.advisory:
            yield field("Advisory", row.health.advisory, "warning")
    if row.wear_warning:
        yield Line("warning", "  SSD wear warning  %d%% used  Warning at %d%%  Reject at %d%%" % (
            row.health.used_percent(), *row.wear_warning))
    if row.read_hole:
        yield field("Read interruption", "[%d, %d)  Confirmed before interruption  %d blocks" % (
            row.read_hole[0], row.read_hole[1], row.read_hole[0]-row.span[0]), "warning")
    yield from _details(row, detail)
    role = {"PASS": "success", "FAIL": "error"}.get(decision.grade, "warning")
    if at_review:
        yield from heading("04   Assessment")
        yield Line(role, "Result".rjust(_LABEL)+"  " + (decision.grade or "No grade"))
        yield field("Why", decision.explanation())
        yield field("Procedure", "complete" if decision.complete else "incomplete", "field" if decision.complete else "warning")
    elif condition_changed and decision.grade and name != "review":
        reason = ", ".join(decision.failures) or decision.explanation()
        yield field("Drive condition", "%s  %s" % (decision.grade, reason), role)
    if detail >= 3 or name == "wait" or (not decision.complete and (at_review or condition_changed)):
        yield field("Next", "%s  %s" % (method_name(name), following.reason), "note")


class Echo:
    """One level per sink. Only fold contiguous successful blocks in concise output."""
    def __init__(self, level):
        self.detail = LEVELS.index(level)
        self.header = True
        self.pending = None
        self.condition = None
        self.assessment = None

    def rows(self, row, sequence):
        if not self.detail:
            return
        if isinstance(row, Preview):
            yield from _preview(row, self.detail, self.header)
            self.header = False
        elif isinstance(row, Review):
            routine = (self.detail == 1 and row.span and row.result == "ok" and
                       row.method in ("read", "readback", "pattern", "zero") and
                       not (row.wear_warning or row.read_hole or row.health or row.decision.grade
                            or row.decision.failures))
            group = None
            if self.pending:
                method, start, end, first, last = self.pending
                self.pending = None
                if routine and method == row.method and end == row.span[0] and row.ticket == last+1:
                    group = first, start
                else:
                    yield Line("step", "  %04d-%04d   %s [%d, %d)  ok" % (
                        first, last, method_name(method), start, end))
            if routine and row.next_action.method == row.method:
                first, start = group or (row.ticket, row.span[0])
                self.pending = (row.method, start, row.span[1], first, row.ticket)
                return
            condition = (row.decision.grade, row.decision.failures)
            changed = bool(row.decision.grade) and condition != self.condition
            # A proven failure can precede mandatory closeout by many tickets.
            # Retain the first finding and every effect, then summarise at review.
            assessment = row.decision if row.next_action.method == "review" else None
            at_review = assessment is not None and assessment != self.assessment
            self.condition, self.assessment = condition, assessment
            yield from _review(row, self.detail, group, changed, at_review)
        if self.detail >= 4:
            yield Line("note", "  Evidence frame %d  %s" % (sequence, type(row).__name__))
