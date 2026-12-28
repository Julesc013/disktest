"""Read-only drive condition and attribution of observed media faults."""
from dataclasses import dataclass
from itertools import chain
from typing import Optional, Tuple

from .coverage import Coverage
from .procedure import FIRMWARE
from .model import SelfTestOutcome, Span, Target


@dataclass(frozen=True)
class Capture:
    """Native observation identifier bound to an attachment and approved revision.

    raw_id identifies the acquisition, not the representation of that acquisition.
    started and ended are seconds in the session's monotonic clock domain.
    """
    target: Target
    session: str
    sequence: int
    raw_id: str
    started: int
    ended: int


@dataclass(frozen=True)
class SurfaceEvidence:
    """Settled, scoped receipt. A dispatch, progress count or shell exit is insufficient.

    persisted-repair proves an authorised write and its barrier for this span and
    generation. independent-match proves the expected bytes from a separate
    read. medium-fault is a normalised, independently attributable native result.
    clean-read supplies actually completed coverage. unresolved-io and
    possible-write suspend recovery while effect or cause remains uncertain.
    """
    capture: Capture
    operation: str
    span: Optional[Span]
    generation: str


@dataclass(frozen=True)
class CounterSample:
    """Documented comparable counters from one device and one acquisition.

    domain binds protocol, checked field meanings and units, scope and reset
    epoch. The remapped field must count individual logical blocks for this
    single-block rule. The native decoder owns those determinations.
    """
    capture: Capture
    domain: str
    remapped: Optional[int]
    pending: Optional[int]
    uncorrected: Optional[int]


@dataclass(frozen=True)
class RemapIncident:
    before: CounterSample
    initial: SurfaceEvidence


@dataclass(frozen=True)
class RecoveryRule:
    delays: Tuple[int, ...] = (1800, 7200)
    require_full_read: bool = True

    def __post_init__(self):
        if (type(self.delays) is not tuple or not self.delays
                or any(type(s) is not int or s <= 0 for s in self.delays)
                or tuple(sorted(set(self.delays))) != self.delays
                or type(self.require_full_read) is not bool):
            raise ValueError("stable, ascending, positive delay boundaries required")


@dataclass(frozen=True)
class RecoveryAssessment:
    disposition: str
    reason: str
    evidence: Tuple[int, ...]
    missing: Tuple[str, ...] = ()


def _clock(value):
    return type(value) is int and value >= 0


def _span(value, blocks):
    return (type(value) is tuple and len(value) == 2
            and all(_clock(x) for x in value) and 0 <= value[0] < value[1] <= blocks)


def _text(value):
    return type(value) is str and bool(value.strip())


def _capture_valid(capture, original):
    return (type(capture) is Capture and type(original) is Capture
            and type(original.target) is Target and original.target.matches(capture.target)
            and _text(capture.session) and capture.session == original.session
            and _clock(capture.sequence) and _text(capture.raw_id)
            and _clock(capture.started) and _clock(capture.ended)
            and capture.started <= capture.ended)


def _counts_valid(sample, domain):
    return (sample.domain == domain and _text(sample.domain)
            and all(_clock(value) for value in (sample.remapped, sample.pending, sample.uncorrected)))


def assess_remap(incident, observations, *, rule=RecoveryRule()):
    """Adjudicate a bounded single-block incident without granting permissions.

    Provide observations in settled sequence, including late failures and all
    possible later mutations of covered bytes. Caller owns native attribution,
    exclusive actor settlement, write allowances and fresh end-state checks.
    The outcome only answers whether this incident remains a qualification
    obligation or supplies a supported rejection rule.
    """
    baseline, initial = incident.before, incident.initial
    original = baseline.capture
    if (not _capture_valid(original, original) or not _clock(original.target.blocks)
            or original.target.blocks == 0 or not _counts_valid(baseline, baseline.domain)):
        return RecoveryAssessment("unresolved", "missing-comparable-baseline", (),
                                  ("documented baseline counters",))
    blocks = original.target.blocks
    local = initial.span
    if (initial.operation != "medium-fault" or not _span(local, blocks) or local[1] - local[0] != 1):
        return RecoveryAssessment("unresolved", "missing-local-attribution", (original.sequence,),
                                  ("attributable single logical block",))
    prior, ids, raw_ids = original, [original.sequence], {original.raw_id}
    coverage = Coverage(blocks)
    repair = reference = trend_anchor = last_check = None
    latest_counts = baseline
    compared = False
    delayed_checks = 0
    intervening = False
    pending_after_reference = False

    def deferred(reason, *needed):
        return RecoveryAssessment("unresolved", reason, tuple(ids), needed)

    def reject(reason):
        return RecoveryAssessment("rejected", reason, tuple(ids))

    for item in chain((initial,), observations):
        if type(item) not in (CounterSample, SurfaceEvidence):
            return deferred("unclassified-observation", "typed receipt")
        seen = item.capture
        if (not _capture_valid(seen, original) or seen.sequence <= prior.sequence
                or seen.started < prior.ended or seen.raw_id in raw_ids):
            return deferred("unattributable-observation", "fresh distinct receipt on approved attachment")
        prior = seen
        ids.append(seen.sequence)
        raw_ids.add(seen.raw_id)

        if item is initial:
            continue
        if type(item) is CounterSample:
            if not _counts_valid(item, baseline.domain):
                return deferred("incomparable-counters", "valid same-domain counters")
            if item.remapped < latest_counts.remapped or item.uncorrected < latest_counts.uncorrected:
                return deferred("counter-regression", "explanation of counter change")
            latest_counts = item
            if trend_anchor and (item.remapped > trend_anchor.remapped
                                 or item.uncorrected > trend_anchor.uncorrected):
                return reject("post-repair-media-growth")
            if trend_anchor and item.pending:
                pending_after_reference = True
            if compared and item.pending == 0 and item.remapped == baseline.remapped + 1:
                if reference is None:
                    reference = item
                    if trend_anchor is None:
                        trend_anchor = item
            continue

        if not _span(item.span, blocks):
            return deferred("unbounded-observation", "exact observed range")
        operation = item.operation
        if operation == "medium-fault":
            if item.span != local:
                return deferred("new-medium-fault", "localisation and adjudication of the new receipt")
            if compared or trend_anchor:
                return reject("recurrent-medium-fault")
            # A repeat before a verified repair is still the original incident.
            repair = None
            coverage = Coverage(blocks)
            continue
        if operation == "unresolved-io":
            return deferred("unresolved-io", "attributable cause or independently certified recovery")
        if operation in ("persisted-repair", "possible-write"):
            if item.span != local or not _text(item.generation):
                return deferred("unreconciled-effect", "reconciliation and fresh scope")
            repair = item if operation == "persisted-repair" else None
            coverage = Coverage(blocks)
            compared = intervening = False
            delayed_checks = 0
            reference = last_check = None
            continue
        if operation not in ("independent-match", "clean-read"):
            return deferred("unclassified-observation", "typed receipt")
        if repair is None or item.generation != repair.generation:
            continue
        if operation == "clean-read":
            coverage.record("read", *item.span)
            if compared and (item.span[0] < local[0] or item.span[1] > local[1]):
                intervening = True
            continue
        if item.span != local:
            continue
        if not compared:
            compared = True
            last_check = seen
        elif reference and intervening and delayed_checks < len(rule.delays):
            offset = rule.delays[delayed_checks]
            previous_offset = rule.delays[delayed_checks-1] if delayed_checks else 0
            due = max(repair.capture.ended + offset, last_check.ended + offset - previous_offset)
            if seen.started >= due:
                last_check = seen
                delayed_checks += 1

    missing = []
    if pending_after_reference:
        missing.append("new pending interval requires independent adjudication")
    if repair is None:
        missing.append("settled authorised repair")
    if not compared:
        missing.append("separate local comparison")
    if reference is None:
        missing.append("comparable single remap and cleared pending defects")
    if not intervening or delayed_checks < len(rule.delays):
        missing.append("independent work and distinct delayed comparisons")
    if rule.require_full_read and not coverage.covers("read", 0, blocks):
        missing.append("whole clean read after final repair")
    if (reference is latest_counts or latest_counts.capture is not prior or latest_counts.pending != 0):
        missing.append("comparable closing health after other evidence")
    if missing:
        return deferred("insufficient-recovery", *missing)
    return RecoveryAssessment("recovered", "stable-single-remap", tuple(ids))


def repeated_failure(before, after, target, scope, now):
    """Two distinct, already attributed native faults on the same current LBA."""
    if type(before) is not SurfaceEvidence or type(after) is not SurfaceEvidence:
        return False
    a, b = before.capture, after.capture
    return (type(a) is Capture and _capture_valid(a, a) and _capture_valid(b, a)
            and a.session == scope and target.matches(a.target)
            and a.sequence < b.sequence and a.raw_id != b.raw_id
            and a.ended <= b.started and b.ended <= now
            and before.operation == after.operation == "medium-fault"
            and _span(before.span, target.blocks) and _span(after.span, target.blocks)
            and before.span == after.span and before.span[1] == before.span[0] + 1
            and _text(before.generation) and before.generation == after.generation)


# Eligibility is explicit. Preserve the original coverage gaps verbatim.
_SAMPLE_GAPS = {"read": ("surface",), "zero": ("surface", "persistence")}


def evaluate(missing, rejections, *, alternative=None):
    """Grade only established findings. Unresolved evidence remains explicit."""
    from .model import Decision
    gaps = tuple(dict.fromkeys(missing))
    reasons = tuple(rejections)
    if reasons:
        return Decision("FAIL", gaps, reasons)
    if alternative and _SAMPLE_GAPS.get(alternative) == gaps:
        return Decision("PASS", gaps, (), alternative)
    return Decision(None if gaps else "PASS", gaps, ())


def _missing(session):
    yield from session.concerns
    for key, (_, _, result) in session.incidents.items():
        if result.disposition == "unresolved":
            yield "remap " + key
    if session.effect_conflict:
        yield "contradictory effect"
    if session.journal_failed:
        yield "durable evidence"
    if not session.approved or session.reopening:
        yield "approval"
    held = session.active or session.effect_ticket
    reserved = held.action.span if held and held.action.method == "write" else None
    if session.surface.budget_short(reserved):
        yield "sample write budget"
    if session.active:
        yield "worker"
    if session.lost:
        yield "custody"
    if session.possible:
        yield "uncertain effect"
    if not session.baseline:
        yield "baseline"
    if session.unresolved_path:
        yield "path"
    if "label" in session.plan.procedure.required and not {"label", "clear"} <= session.proofs.keys():
        yield "scratch layout"
    if "label" in session.plan.procedure.required and "health" not in session.proofs:
        yield "setup health"
    if ("comparison" in session.concerns and any(
            span not in session.surface.confirmed_samples for span in session.plan.procedure.samples)):
        yield "functional sample"
    yield from session.surface.missing()
    for method in session.plan.procedure.required:
        # The session records a matching terminal medium failure in
        # failures, never as a passing proof. It is no longer missing.
        if method in FIRMWARE and method not in session.proofs:
            diagnostic = session.diagnostics.get(method)
            if diagnostic is None or diagnostic.outcome is not SelfTestOutcome.MEDIA_FAILURE:
                yield method
    if "wear" in session.plan.procedure.required and "wear" not in session.proofs:
        yield "wear"
    if "discard" in session.plan.procedure.required and "discard" not in session.proofs:
        yield "discard"
    if "verify" not in session.proofs:
        yield "end layout"
    if not session._current_post():
        yield "final health"


def condition(session):
    alternate = session.plan.sample_alternative
    if (not alternate or (alternate not in session.skipped and session.stop is None)
            or not session.surface.confirmed_samples or session.surface.deferred
            or any(session.surface.pending_persistence())):
        alternate = None
    return evaluate(_missing(session), session.failures, alternative=alternate)


class CounterTrend:
    """Link one native observation stream to the separate incident assessor.

    A change is dischargeable only when its *actual* baseline and first changed
    sample occur in the adjudicated series. Repeated equal scalar values alone
    carry no such link. Retain the original baseline across a successful trial.
    """
    def __init__(self):
        self.original = self.last = self.change = self.recovered = None
        self.seen = set()

    def accepts(self, sample, media, target, session, launched, now):
        if type(sample) is not CounterSample or type(sample.capture) is not Capture:
            return False
        capture = sample.capture
        prior = self.last
        return (target.matches(capture.target) and capture.session == session
                and _capture_valid(capture, capture)
                and _counts_valid(sample, self.original.domain if self.original else sample.domain)
                and _clock(media) and sample.uncorrected == media
                and launched <= capture.started <= capture.ended <= now
                and capture.raw_id not in self.seen
                and (prior is None or (prior.capture.sequence < capture.sequence
                                       and prior.capture.ended <= capture.started)))

    def observe(self, sample):
        previous = self.last
        self.seen.add(sample.capture.raw_id)
        if self.original is None:
            self.original = sample
        self.last = sample
        if sample.pending:
            yield "pending-defects"
        if previous and sample.remapped < previous.remapped:
            yield "counter-regression"
        anchor = self.recovered or self.original
        if sample.remapped > anchor.remapped or sample.uncorrected > anchor.uncorrected:
            if self.change is None:
                self.change = sample
            yield "media-growth"

    def discharge(self, incident, series):
        # Called only for a completed, independently assessed extended trial.
        # Do not explain multiple errors, an unrelated sample or a second
        # incident using this one-block recovery.
        if (self.original is None or not self.change or self.recovered
                or self.original != incident.before or self.change not in series
                or self.last not in series or self.original.pending
                or self.change.remapped != self.original.remapped + 1
                or not 0 <= self.change.uncorrected - self.original.uncorrected <= 1
                or self.change.uncorrected != series[-1].uncorrected):
            return False
        self.last = self.recovered = series[-1]
        self.seen.update(item.capture.raw_id for item in series)
        return True


class ComparisonTrial:
    """Bounded chain for one exact write, its barrier and two independent reads."""
    def __init__(self):
        self.write = None
        self.barrier = None
        self.first = None

    def written(self, ticket, content):
        self.write = ticket, content

    def persisted(self, ticket):
        if self.write and self.write[0].action.span == ticket.action.span:
            self.barrier = ticket

    def sampled(self, ticket, content):
        """Match one sample to its writer and a later barrier on the same span."""
        if not self.write or not self.barrier or content.target_fault:
            return False
        written, data = self.write
        return (written.action.method == "write" and ticket.action.method == "compare"
                and written.action.span == self.barrier.action.span == ticket.action.span
                and written.sequence < self.barrier.sequence < ticket.sequence
                and data.actual == content.expected)

    def rechecked(self, ticket, content, disputed):
        """Both the new write and the later read must match the original exact reference."""
        if not self.write or not disputed or disputed.count != 1:
            return False
        written, data = self.write
        first = disputed.first
        if ticket.action.method == "compare":
            eligible = self.sampled(ticket, content) and first.hole is None
        else:
            eligible = (written.retry and written.action.method in ("pattern", "zero")
                        and written.action.span == first.hole == ticket.action.span)
        return (eligible and disputed.first_ticket < written.sequence < ticket.sequence
                and data.actual == first.content.expected == content.expected == content.actual
                and not first.content.target_fault and not content.target_fault)

    def compare(self, ticket, content, disputed):
        if (self.barrier is None or self.barrier.action.span != ticket.action.span
                or ticket.sequence <= self.barrier.sequence):
            return None
        if self.first is None:
            if not disputed and content.expected != content.actual:
                self.first = ticket, content
            return None
        original, first = self.first
        if (not disputed or original.sequence != disputed.first_ticket
                or disputed.first_ticket != disputed.latest_ticket or disputed.count != 1
                or original.action.method != ticket.action.method
                or ticket.sequence <= original.sequence or not content.path_checked
                or content.reader == first.reader or content.verifier == first.verifier):
            return None
        written = self.write[1].actual
        if written != content.expected or first.actual != content.actual:
            return None
        if (first.expected != written and content.actual == written and not content.target_fault
                and not first.target_fault):
            return "checker-disproved"
        if first.expected == written and written != content.actual and content.target_fault:
            return "confirmed-content-loss"
        return None
