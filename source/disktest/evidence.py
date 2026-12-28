"""W14-05. Experimental append-only evidence on a private Linux test folder.

A returned witness records a successful file sync. Recovery needs a witness
retained independently. A valid frame can remain visible after a failed sync.
Replay reports observations and has no ability to authorise an effect.
"""
from contextlib import ExitStack, contextmanager
from contextvars import ContextVar
from dataclasses import asdict, dataclass, replace
import ctypes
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

from .geometry import ALLOCATION_BYTES, MAX_OFFSET, SECTOR_BYTES, block_unit, valid_extent
from .assessment import evaluate
from .model import Action, Content, Decision, Health, LONG_STEPS, valid_text
from .procedure import FIRMWARE, METHODS, SKIPPABLE
from .site import valid_ids
from .records import (LINUX_BUILD, LINUX_SAT_BUILD, OFFLINE_BUILD, ChildWrite, CounterLink, Intent, Preview, Resolution, Review,
                      RevisedWork, ScratchScope, Settlement,
                      identity_digest, metadata_sizes, partial_prefix, principal_change)


# Scoped to the foreground order. Observation grants no access to the journal.
observer = ContextVar("diagnostic_observer", default=None)

EVIDENCE_NAME = "rc14-evidence.dtf"
_MAGIC = b"DTJ1"
_FRAME = struct.Struct(">4sQII")
# Charge previews at their actual size before approval. Model, serial and
# escaped printable characters can exceed the compact effect frame size.
_MAX_PREVIEW = 8 << 10
_MAX_PAYLOAD = 1024
_MAX_RECORD = _FRAME.size + _MAX_PAYLOAD
_MAX_BYTES = 1024 * 1024
MAX_SEGMENTS = 256


def _slots(limit, used=0):
    # An intent needs room for its complete settlement in the same segment.
    return max(0, (limit-used)//_MAX_RECORD - 3)


def reservation_bytes(records):
    """Price the clean order in bytes, including one preview and settlement slack."""
    if type(records) is not int or records < 1:
        raise ValueError("invalid record requirement")
    size = _FRAME.size + _MAX_PREVIEW + (records + 3)*_MAX_RECORD
    if size > MAX_OFFSET:
        raise PermissionError("journal exceeds the Linux file offset range")
    return size


def _name(index):
    return EVIDENCE_NAME if not index else "%s.%04d" % (EVIDENCE_NAME, index)


class JournalUncertain(OSError):
    """A write or synchronisation could not establish a durable prefix."""


class JournalFull(OSError):
    """The configured prototype capacity would be exceeded."""


_Record = Union[Intent, Preview, Resolution, Review, Settlement]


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
    history: Optional["_History"] = None


def _interval(span):
    return (type(span) is tuple and len(span) == 2 and all(type(v) is int for v in span)
            and 0 <= span[0] < span[1] <= 2**63 - 1)


_INTERPRETER = re.compile(
    r"[a-z][a-z0-9_]{0,23} [0-9]{1,3}(?:\.[0-9]{1,3}){2}(?:(?:a|b|rc)[0-9]{1,3})?\+?"
)


def _token(value, length):
    return type(value) is str and 0 < len(value) <= length and bool(re.fullmatch(r"[A-Za-z0-9_.:-]+", value))


def _positive(value):
    return type(value) is int and 0 < value <= 2**63 - 1


def _valid_limits(row, unit):
    if not valid_ids(row.rule_ids):
        return False
    alternative = row.sample_alternative
    if alternative is not None and (alternative not in ("zero", "read")
            or alternative not in row.required or "compare" not in row.required
            or "discard" in row.required or "readback" in row.required):
        return False
    limit, delay = row.principal_write_limit, row.stability_seconds
    if delay is None:
        return limit is None  # earlier evidence had neither field
    return (type(delay) is int and 1 <= delay <= 86400
            and (limit is None or (type(limit) is int and 0 <= limit <= (2**63 - 1)*unit and not limit % unit)))


def _check_intent(intent):
    if (type(intent) is not Intent or not _token(intent.session, 80)
            or type(intent.approval) is not str or not re.fullmatch(r"[0-9a-f]{64}", intent.approval)
            or not _token(intent.target, 128) or not _token(intent.method, 40)
            or not _positive(intent.generation) or not _positive(intent.ticket)
            or not _interval(intent.span) or not _positive(intent.revision)
            or type(intent.logical) is not int or (intent.logical != 1 and not block_unit(intent.logical))
            or any(end % intent.logical for end in intent.span)
            or type(intent.route) is not str or intent.route not in ("primary", "alternate")
            or type(intent.retry) is not bool or (intent.retry and intent.method not in ("zero", "pattern"))):
        raise ValueError("Invalid intent binding or extent")


@dataclass(frozen=True)
class _History:
    last: Optional[Intent] = None
    outstanding: bool = False
    unresolved: bool = False
    resolution: Optional[Resolution] = None
    write_conflict: Optional[Resolution] = None
    conflict: bool = False
    # A typed scratch conflict can be reported as incomplete. It cannot
    # be resolved and is distinct from contradictory settlement records.
    layout_conflict: bool = False
    # Cumulative observed bytes, never a claim of unique coverage or persistence.
    principal_bytes: int = 0
    initial_write_bytes: int = 0
    interrupted_bytes: int = 0
    interrupted_retry_bytes: int = 0
    metadata_bytes: int = 0
    child_bytes: int = 0
    created_child: Optional[ChildWrite] = None
    last_child: Optional[ChildWrite] = None
    last_metadata_bytes: int = 0
    pending_metadata: Optional[Tuple[int, int]] = None
    write_progress: Optional[Tuple[int, int]] = None
    sample_bytes: int = 0
    retry_bytes: int = 0
    review: Optional[Review] = None
    preview: Optional[Preview] = None
    # A new intent clears the settled row, never an attributable failure.
    # Do not carry a previous PASS or treat outstanding work as complete.
    confirmed_failures: Tuple[str, ...] = ()
    sample_alternative: Optional[str] = None

    @property
    def pending_write(self):
        limits = self.write_progress
        return limits if limits and limits[0] < limits[1] else None

    def permits_conflict(self):
        return self.resolution is not None or bool(self.unresolved and self.preview and self.preview.scratch
                                     and self.last and self.last.method in ("label", "clear"))

    def _write_conflict(self, record):
        prior = self.resolution
        span, claim, intent = record.span, record.claim, record.intent
        if (prior is None or prior.intent != intent or intent.method not in ("zero", "pattern", "write")
                or type(claim) is not str or record.effect != "conflict"
                or (self.review and self.review.method == "exit")):
            raise ValueError("no open write resolution to dispute")
        valid = claim == "absent" and span is None
        if _interval(span) and span[0] == intent.span[0] and not span[1] % intent.logical:
            valid = ((claim == "complete" and span == intent.span)
                     or (claim == "partial" and partial_prefix(intent.method, intent.span, span[1])))
        if not valid or (claim, span) == (prior.effect, prior.span):
            raise ValueError("invalid or matching write claim")
        return replace(self, unresolved=True, conflict=True, review=None, write_conflict=record)

    def _check_scratch_intent(self, intent):
        # Bare effect-store tests have no order, review or approval transcript.
        header = self.preview
        if not header:
            return
        scope = header.scratch
        if scope and (intent.target != identity_digest(header.identity) or intent.logical != header.logical
                      or intent.span[1] > header.blocks * header.logical):
            raise ValueError("scratch order changed target or extent")
        if scope and scope.ext4:
            # This disposable profile allows only the two layout operations,
            # reviewed endpoint samples and explicitly ordered diagnostics.
            if (intent.method not in header.required
                    or intent.method not in ("label", "clear", "write") and intent.method not in FIRMWARE):
                raise ValueError("unapproved filesystem trial effect")
            if intent.method == "write":
                unit = header.logical
                end = header.blocks * unit
                if (intent.span != (0, unit)
                        and not (header.tail_sample and intent.span == (end-unit, end))):
                    raise ValueError("outside approved filesystem sample")
                if self.sample_bytes + unit > header.sample_limit:
                    raise ValueError("sample allowance exceeded")
        # After a proved absence the agenda may still authorise independent
        # samples. Never write through a live partition or skip its dispatch.
        if scope and intent.method == "write" and (
                self.metadata_bytes == scope.limit // 2
                or (self.review and self.review.next_action.method == "label")):
            raise ValueError("sample would bypass scratch work")
        if intent.method in ("label", "clear"):
            # At an intent boundary every previous effect must be settled.
            # Absence spends nothing. Exactly one pair permits cleanup.
            if (not scope or intent.span != (0, header.blocks * header.logical)
                    or self.metadata_bytes != (0 if intent.method == "label" else scope.limit // 2)):
                raise ValueError("layout intent outside the approved sequence")

    def _child_receipt(self, record, pair, metadata, pending):
        """Creation follows the GPT pair. Removal must precede its first change."""
        scope = self.preview.scratch if self.preview else None
        method = record.intent.method
        child = record.child if type(record) is Settlement else self.last_child
        if type(record) is Resolution and record.checked_child:
            if not child or not child.deferred or method != "label" or record.effect != "complete":
                raise ValueError("unexpected filesystem verification")
            child = replace(child, checked=True, deferred=False)
        if not scope or not scope.ext4 or method not in ("label", "clear"):
            if child is not None:
                raise ValueError("unapproved filesystem submission")
            return None
        if child is not None:
            if (type(child) is not ChildWrite or not child.valid(scope)
                    or record.effect not in ("complete", "unknown")):
                raise ValueError("invalid filesystem receipt")
            if method == "label":
                if (metadata if type(record) is Settlement else self.last_metadata_bytes) != pair:
                    raise ValueError("child write without confirmed layout")
            elif replace(child, synced=True, checked=True) != self.created_child:
                raise ValueError("different filesystem at cleanup")
        if record.effect == "complete" or (method == "clear" and (metadata or pending)):
            if not child or not child.checked:
                raise ValueError("missing filesystem verification")
        return child

    def _review(self, row):
        previous = self.review or self.last
        if row.method in ("reapprove", "approve-return"):
            work = row.work
            if (not previous or type(work) is not RevisedWork or row.revision != previous.revision + 1
                    or not _valid_limits(work, self.preview.logical if self.preview else SECTOR_BYTES)
                    or type(work.tail_sample) is not bool
                    or (work.tail_sample and (self.preview is None or self.preview.blocks < 2
                                              or work.sample_limit < 2*self.preview.logical))
                    or not _positive(work.generation) or not _positive(work.attachment)
                    or work.long_step not in LONG_STEPS
                    or type(work.required) is not tuple or not work.required
                    or any(type(step) is not str or step not in METHODS for step in work.required)
                    or len(set(work.required)) != len(work.required)
                    or work.end_content not in ("pattern", "zero", "sampled", "deallocated")
                    or any(type(n) is not int or n < 0 for n in
                           (work.principal_bytes, work.sample_limit, work.retry_limit))
                    or type(work.policy) is not str or not re.fullmatch("[0-9a-f]{64}", work.policy)):
                raise ValueError("missing or invalid revised workload")
        elif row.work is not None or (previous and row.revision != previous.revision):
            raise ValueError("only a new approval can revise the workload")
        if row.method == "approve" and (previous is not None or self.preview is None
                or row.revision != 1 or row.ticket != 0 or row.health != self.preview.health):
            raise ValueError("approval requires one unused matching preview")
        if self.preview and not previous and (row.session != self.preview.session
                                              or row.approval != self.preview.approval):
            raise ValueError("review differs from prepared scope")
        alternative = row.work.sample_alternative if row.work else self.sample_alternative
        if (self.outstanding or self.unresolved or not _token(row.session, 80)
                or type(row.approval) is not str or not re.fullmatch(r"[0-9a-f]{64}", row.approval)
                or not _positive(row.revision) or type(row.ticket) is not int or row.ticket < 0
                or type(row.clock) is not int or row.clock < 0
                or not _token(row.method, 48) or not _token(row.result, 64)
                or (row.span is not None and not _interval(row.span))
                or (row.result == "cancelled-read" and (not _interval(row.read_hole)
                    or not row.span or row.read_hole[1] != row.span[1] or row.content is not None))
                or (row.read_hole is not None and (
                    not ((row.result == "cancelled-read" and row.method in ("read", "readback"))
                         or (row.method == "read" and row.result in ("fault", "medium", "interrupted-read"))
                         or (row.method == "readback" and (row.result == "interrupted-read"
                             or (row.result == "mismatch" and type(row.content) is Content
                                 and row.content.actual != row.content.expected))))
                    or not _interval(row.read_hole) or not row.span or not self.preview
                    or not row.span[0] <= row.read_hole[0] < row.read_hole[1] <= row.span[1] <= self.preview.blocks))
                or (row.health is not None and type(row.health) is not Health)
                or (row.wear_warning is not None and (
                    row.method not in ("wear", "post") or row.result != "ok" or row.health is None
                    or row.health.used_percent() is None or type(row.wear_warning) is not tuple
                    or len(row.wear_warning) != 2 or any(type(v) is not int for v in row.wear_warning)
                    or not 0 <= row.wear_warning[0] <= row.health.used_percent() < row.wear_warning[1] <= 100))
                or (row.counter is not None and (type(row.counter) is not CounterLink
                     or not row.counter.matches(row.health, row.clock)))
                or (row.content is not None and (type(row.content) is not Content
                    or row.method not in ("write", "zero", "pattern", "compare", "readback", "stability")
                    or not row.content.valid(row.method in ("compare", "readback", "stability"))))
                or type(row.decision) is not Decision or type(row.next_action) is not Action
                or not _token(row.next_action.method, 48)
                or (row.next_action.span is not None and not _interval(row.next_action.span))
                or (row.next_action.wake is not None and type(row.next_action.wake) is not int)
                or any(type(v) is not str for v in row.decision.missing + row.decision.failures)
                or (row.decision.sample_for is not None and
                    (row.decision.sample_for != alternative or not self.sample_bytes))
                or row.decision != evaluate(row.decision.missing, row.decision.failures,
                                            alternative=row.decision.sample_for)):
            raise ValueError("invalid settled review")
        if (type(row.skipped) is not tuple or any(type(name) is not str or name not in SKIPPABLE for name in row.skipped)
                or tuple(sorted(set(row.skipped))) != row.skipped
                or row.stop not in (None, "finish", "end")
                or ((row.skipped or row.stop) and row.next_action.method not in ("review", "closed"))):
            raise ValueError("invalid closeout choices")
        if previous and (previous.session != row.session or previous.ticket > row.ticket
                         or previous.revision > row.revision or (previous.revision == row.revision
                         and previous.approval != row.approval)):
            raise ValueError("review does not follow the witnessed session")
        if self.preview:
            scope = self.preview.scratch
            resolving = (row.method == "resolve" and self.last and self.last.method in ("label", "clear"))
            if resolving or row.method in ("label", "clear"):
                if (not scope or self.review or not self.last or self.last.ticket != row.ticket
                        or bool(resolving) != (self.resolution is not None) or (not resolving and self.last.method != row.method)):
                    raise ValueError("layout review lacks its settled ticket")
                if resolving:
                    expected = ("complete",) if self.last_metadata_bytes else ("absent",)
                else:
                    expected = ("ok",) if self.last_metadata_bytes else ("busy", "unavailable-no-effect")
                if row.result not in expected:
                    raise ValueError("layout review contradicts settlement")
            if scope and row.decision.complete and (
                    self.metadata_bytes != scope.limit or self.child_bytes != scope.child_limit):
                raise ValueError("incomplete scratch exercise")
        if self.review and row.clock < self.review.clock:
            raise ValueError("review time moved backwards")
        return replace(self, review=row, confirmed_failures=row.decision.failures,
                       sample_alternative=alternative)

    def accept(self, record):
        native = getattr(record,"native_digest",None)
        if native is not None and (type(native) is not str or not re.fullmatch("[0-9a-f]{64}",native)):
            raise ValueError("invalid native digest")
        if self.conflict:
            raise ValueError("conflicting evidence requires adjudication")
        if type(record) is Preview:
            if (self.last or self.review or not _token(record.session, 80)
                    or record.build not in (OFFLINE_BUILD, LINUX_SAT_BUILD if record.ata_revision else LINUX_BUILD)
                    or (record.interpreter is not None and (type(record.interpreter) is not str
                        or not _INTERPRETER.fullmatch(record.interpreter)))
                    or (record.verify_counter is not None and type(record.verify_counter) is not bool)
                    or (record.verify_counter is not None and native is None)
                    or (record.ata_revision is not None and (not valid_text(record.ata_revision)
                        or len(record.ata_revision)>8 or record.verify_counter is not False or record.media != "hdd"
                        or type(record.maker) is not str or record.maker.upper() != "ATA"))
                    or (self.preview and self.preview.native_digest != native)
                    or (record.build == LINUX_BUILD and record.verify_counter is None)
                    or (self.preview and (self.preview.session != record.session or self.preview.build != record.build
                                          or self.preview.interpreter != record.interpreter
                                          or self.preview.verify_counter != record.verify_counter
                                          or self.preview.ata_revision != record.ata_revision))
                    or (record.order is not None and not valid_text(record.order))
                    or type(record.observed_brand) is not bool
                    or (record.observed_brand and record.maker != record.brand)
                    or (not valid_text(record.brand) and not (record.brand == "" and not record.observed_brand
                                                             and valid_text(record.maker)))
                    or type(record.approval) is not str or not re.fullmatch("[0-9a-f]{64}", record.approval)
                    or type(record.health) is not Health or type(record.required) is not tuple
                    or ((record.model is not None or record.serial is not None) and any(
                        type(v) is not str or not v.strip() or not v.isprintable() or len(v) > 255
                        for v in (record.model, record.serial)))
                    or not valid_extent(record.blocks, record.logical)
                    or type(record.pi) is not int or not 0 <= record.pi <= 3
                    or not _valid_limits(record, record.logical)
                    or type(record.tail_sample) is not bool
                    or (record.tail_sample and (record.blocks < 2 or record.sample_limit < 2*record.logical))
                    or type(record.discard_supported) is not bool
                    or ("discard" in record.required and not record.discard_supported)
                    or ("label" in record.required) != (record.scratch is not None)
                    or ("clear" in record.required) != (record.scratch is not None)
                    or (record.scratch is not None and (type(record.scratch) is not ScratchScope
                        or not valid_text(record.identity)
                        or (record.scratch.ext4 and (record.build != OFFLINE_BUILD
                            or record.layout != "blank" or "read" not in record.required
                            or any(m in record.required for m in ("zero", "pattern", "discard"))))
                        or record.scratch.child_digest == identity_digest(record.identity)
                        or not record.scratch.matches(record.logical, record.blocks * record.logical)))):
                raise ValueError("invalid private preview")
            return replace(self, preview=record, sample_alternative=record.sample_alternative)
        if type(record) is Review:
            return self._review(record)
        if type(record) is Intent:
            _check_intent(record)
            if self.preview and not self.last and not self.review:
                raise ValueError("a preview is not approval")
            if self.review and (record.ticket <= self.review.ticket or record.session != self.review.session
                                or record.revision != self.review.revision or record.approval != self.review.approval):
                raise ValueError("intent does not follow the recorded review")
            if self.outstanding or self.unresolved:
                raise ValueError("An earlier effect is open or unresolved")
            if self.last:
                if (record.session != self.last.session or record.target != self.last.target
                        or record.ticket <= self.last.ticket or record.logical != self.last.logical
                        or record.revision < self.last.revision):
                    raise ValueError("Wrong session or target, or non-advancing ticket")
                if record.generation != self.last.generation and record.approval == self.last.approval:
                    raise ValueError("Changed generation needs a different approval")
            self._check_scratch_intent(record)
            samples, retries = record.charge()
            return replace(self, last=record, outstanding=True, resolution=None, review=None, last_metadata_bytes=0, last_child=None,
                           sample_bytes=self.sample_bytes+samples, retry_bytes=self.retry_bytes+retries)
        if type(record) not in (Settlement, Resolution):
            raise ValueError("Unknown record type")
        _check_intent(record.intent)
        if record.intent != self.last or type(record.effect) is not str:
            raise ValueError("Settlement has no matching durable intent")
        if type(record) is Resolution:
            if (type(record.checked_child) is not bool or (record.checked_child and record.effect != "complete")
                    or not _token(record.witness, 64)):
                raise ValueError("missing resolution evidence")
            if record.claim is not None:
                return self._write_conflict(record)
            if record.effect == "conflict" and self.permits_conflict() and record.span is None:
                return replace(self, unresolved=True, conflict=True, review=None)
            if not self.unresolved or record.effect == "unknown":
                raise ValueError("resolution requires an uncertain settlement")
        elif not self.outstanding:
            raise ValueError("no unsettled intent")
        elif (type(record.attempted_cut) is not bool or (record.attempted_cut and (
                record.effect != "absent" or record.intent.method not in ("zero", "pattern")))):
            raise ValueError("invalid attempt charge")
        conflict = type(record) is Settlement and record.layout_conflict
        if type(conflict) is not bool or (conflict and (not self.preview or not self.preview.scratch
                or record.intent.method not in ("label", "clear") or record.effect != "unknown")):
            raise ValueError("invalid layout conflict")
        metadata = record.metadata_bytes if type(record) is Settlement else 0
        front, backup = metadata_sizes(record.intent.logical) if record.intent.logical != 1 else (0, 0)
        pair = front + backup
        if (self.preview and record.intent.method in ("label", "clear") and record.effect == "complete"
                and (metadata if type(record) is Settlement else self.last_metadata_bytes) != pair):
            raise ValueError("completion lacks both synced metadata windows")
        if type(metadata) is int and metadata and self.preview and (
                not self.preview.scratch or self.metadata_bytes + metadata > self.preview.scratch.limit
                or self.preview.scratch.regions[-1][1] != record.intent.span[1]):
            raise ValueError("unapproved metadata exposure")
        if type(metadata) is not int or (metadata and (record.intent.method not in ("label", "clear")
                or record.effect not in ("complete", "unknown") or record.intent.logical == 1
                or (metadata != pair and not (record.effect == "unknown" and metadata == backup))
                or record.intent.span[0] or pair >= record.intent.span[1])):
            raise ValueError("invalid scratch metadata extent")
        pending = record.pending_metadata if type(record) is Settlement else None
        if pending is not None:
            scope = self.preview.scratch if self.preview else None
            if (not scope or not _interval(pending) or record.intent.method not in ("label", "clear")
                    or record.effect != "unknown" or not pair or metadata not in (0, backup)
                    or record.intent.span != (0, scope.regions[1][1])
                    or pending != scope.regions[0 if metadata else 1]
                    or pending[1]-pending[0] != (front if metadata else backup)
                    or self.metadata_bytes + pair > scope.limit):
                raise ValueError("invalid pending scratch write")
        if type(record) is Settlement and record.front_read_prefix is not None:
            prefix = record.front_read_prefix
            if (type(prefix) is not int or not 0 <= prefix < front or not self.preview
                    or not self.preview.scratch or record.intent.method not in ("label", "clear")
                    or not (metadata == pair or (metadata == backup and pending == (0, front)))):
                raise ValueError("invalid primary pre-write observation")
        if type(record) is Resolution and self.pending_metadata is not None:
            raise ValueError("missing synced metadata receipt")
        if type(record) is Resolution and self.write_progress is not None:
            raise ValueError("missing settled principal request")
        if type(record) is Resolution and self.last_metadata_bytes and (
                record.effect == "absent" or self.last_metadata_bytes != pair):
            raise ValueError("resolution contradicts the witnessed scratch writes")
        child = self._child_receipt(record, pair, metadata, pending)
        child_bytes = self.child_bytes
        if type(record) is Settlement and child and child.synced:
            child_bytes += child.span[1] - child.span[0]
            if child_bytes > self.preview.scratch.child_limit:
                raise ValueError("filesystem allowance exceeded")
        created = self.created_child
        if child and record.intent.method == "label" and record.effect == "complete":
            created = child
        interrupted = 0
        if type(record) is Settlement and record.failed_from is not None and record.effect != "interrupted":
            raise ValueError("unexpected write interruption")
        if record.effect == "interrupted":
            valid = (type(record) is Settlement
                     and (not record.intent.retry or (record.span == record.intent.span
                          and record.failed_from == record.intent.span[0]))
                     and record.intent.method in ("zero", "pattern") and record.intent.logical != 1
                     and _interval(record.span) and type(record.failed_from) is int
                     and record.span[0] == record.intent.span[0] <= record.failed_from
                     < record.span[1] <= record.intent.span[1]
                     and record.failed_from % record.intent.logical == 0)
            if valid:
                interrupted = record.span[1] - record.failed_from
        elif record.effect in ("absent", "unknown"):
            valid = record.span is None
        elif record.effect in ("complete", "partial") and _interval(record.span):
            lo, hi = record.intent.span
            first, end = record.span
            valid = (first == lo and end == hi) if record.effect == "complete" else (
                lo <= first < end <= hi and record.span != record.intent.span)
        else:
            valid = False
        if valid and record.effect == "partial" and (type(record) is Resolution or record.intent.logical != 1):
            valid = first == lo and partial_prefix(record.intent.method, record.intent.span, end)
        if not valid or (record.span and any(n % record.intent.logical for n in record.span)):
            raise ValueError("Invalid effect extent or status")
        samples = retries = 0
        if record.effect == "absent" and (type(record) is Resolution or not record.attempted_cut):
            samples, retries = record.intent.charge()
        progress = record.write_progress if type(record) is Settlement else None
        returned = record.span
        if progress is not None:
            intent = record.intent
            lo, hi = intent.span
            if (record.effect != "unknown" or intent.method not in ("zero", "pattern")
                    or intent.logical == 1 or type(progress) is not tuple or len(progress) != 2
                    or any(type(n) is not int or n % intent.logical for n in progress)
                    or not lo <= progress[0] <= progress[1] <= hi or progress[1] == lo):
                raise ValueError("invalid principal write progress")
            # The unresolved intent still covers the entire checkpoint.
            # Count only complete calls, even if a short call returned bytes.
            returned = lo, progress[0]
        amount = 0
        if returned and record.intent.method in ("zero", "pattern"):
            amount = returned[1] - returned[0]
        initial = principal_change(record.intent.method, returned, record.intent.retry)
        # Retry intent is debited separately. Never subtract its failed
        # bytes from the initial pass or add them to principal authority.
        lost_initial = 0 if record.intent.retry else interrupted
        return replace(self, outstanding=False, unresolved=record.effect == "unknown", conflict=conflict,
                       initial_write_bytes=self.initial_write_bytes + initial - lost_initial,
                       interrupted_bytes=self.interrupted_bytes + lost_initial,
                       interrupted_retry_bytes=self.interrupted_retry_bytes + interrupted - lost_initial,
                       layout_conflict=conflict,
                       metadata_bytes=self.metadata_bytes + metadata,
                       last_metadata_bytes=metadata or self.last_metadata_bytes,
                       child_bytes=child_bytes, last_child=child, created_child=created,
                       pending_metadata=pending, write_progress=progress,
                       resolution=record if type(record) is Resolution else None,
                       principal_bytes=self.principal_bytes + amount - interrupted,
                       sample_bytes=self.sample_bytes-samples, retry_bytes=self.retry_bytes-retries)


def _body(record):
    if type(record) is Intent:
        value = {"kind": "intent", "value": asdict(record)}
    elif type(record) is Preview:
        value = {"kind": "preview", "value": asdict(record)}
        if record.scratch and record.scratch.ext4 is False:
            del value["value"]["scratch"]["ext4"]
        if record.scratch and record.scratch.child_instance is None and record.scratch.child_digest is None:
            child = value["value"]["scratch"]
            del child["child_instance"], child["child_digest"]
        if record.interpreter is None:
            del value["value"]["interpreter"]
        if record.ata_revision is None:
            del value["value"]["ata_revision"]
        if record.verify_counter is None:
            del value["value"]["verify_counter"]
        if record.model is None and record.serial is None:
            del value["value"]["model"], value["value"]["serial"]
    elif type(record) is Review:
        value = {"kind": "review", "value": asdict(record)}
        if not record.skipped:
            del value["value"]["skipped"]
        if record.stop is None:
            del value["value"]["stop"]
        if record.wear_warning is None:
            del value["value"]["wear_warning"]
        if record.read_hole is None:
            del value["value"]["read_hole"]
        if record.work is None:
            del value["value"]["work"]
    elif type(record) is Resolution:
        value = {"kind": "resolution", "value": asdict(record)}
        if record.claim is None:
            del value["value"]["claim"]
        if record.checked_child is False:
            del value["value"]["checked_child"]
    else:
        value = {"kind": "settlement", "value": asdict(record)}
        if record.layout_conflict is False:
            del value["value"]["layout_conflict"]
        if record.failed_from is None:
            del value["value"]["failed_from"]
        if record.child is None:
            del value["value"]["child"]
        elif record.child.deferred is False:
            del value["value"]["child"]["deferred"]
        if record.front_read_prefix is None:
            del value["value"]["front_read_prefix"]
        if record.pending_metadata is None:
            del value["value"]["pending_metadata"]
        if record.write_progress is None:
            del value["value"]["write_progress"]
        if not record.metadata_bytes:
            del value["value"]["metadata_bytes"]
    if value["value"].get("native_digest") is None:
        value["value"].pop("native_digest",None)
    exposure = value["value"] if type(record) is Preview else value["value"].get("work")
    if exposure is not None and not exposure["rule_ids"]:
        del exposure["rule_ids"]
    if exposure is not None and exposure["stability_seconds"] is None and exposure["principal_write_limit"] is None:
        del exposure["stability_seconds"], exposure["principal_write_limit"]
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
    if (type(obj) is not dict or set(obj) != {"kind", "value"}
            or type(obj["kind"]) is not str or type(obj["value"]) is not dict):
        raise ValueError("Invalid record envelope")
    value = obj["value"]
    work = value if obj["kind"] == "preview" else value.get("work")
    if isinstance(work, dict) and "rule_ids" in work:
        if type(work["rule_ids"]) is not list:
            raise ValueError("invalid site rule names")
        work["rule_ids"] = tuple(work["rule_ids"])
    if obj["kind"] == "intent":
        return _read_intent(value)
    if obj["kind"] == "preview":
        if value.get("scratch") is not None:
            item = value["scratch"]
            value["scratch"] = ScratchScope(**dict(item, child=tuple(item["child"]),
                                            regions=tuple(tuple(i) for i in item["regions"])))
        return Preview(**dict(value, required=tuple(value["required"]), health=Health(**value["health"])))
    if obj["kind"] == "review":
        if "skipped" in value:
            if type(value["skipped"]) is not list:
                raise ValueError("invalid skipped methods")
            value["skipped"] = tuple(value["skipped"])
        decision = value["decision"]
        for name in ("missing", "failures"):
            if type(decision[name]) is not list:
                raise ValueError("expected claim sequence")
            decision[name] = tuple(decision[name])
        action = value["next_action"]
        for source in (value, action):
            if source["span"] is not None:
                source["span"] = tuple(source["span"])
        if "wear_warning" in value:
            if type(value["wear_warning"]) is not list:
                raise ValueError("invalid wear warning")
            value["wear_warning"] = tuple(value["wear_warning"])
        if "read_hole" in value:
            if type(value["read_hole"]) is not list:
                raise ValueError("invalid read interruption")
            value["read_hole"] = tuple(value["read_hole"])
        health = value["health"]
        if value.get("work") is not None:
            work = value["work"]
            if type(work["required"]) is not list:
                raise ValueError("invalid revised requirements")
            value["work"] = RevisedWork(**dict(work, required=tuple(work["required"])))
        if value.get("content") is not None:
            value["content"] = Content(**value["content"])
        if value.get("counter") is not None:
            value["counter"] = CounterLink(**value["counter"])
        return Review(**dict(value, next_action=Action(**action), decision=Decision(**decision),
                             health=None if health is None else Health(**health)))
    if obj["kind"] in ("settlement", "resolution"):
        if "child" in value:
            child = value["child"]
            if type(child) is not dict or type(child.get("span")) is not list:
                raise ValueError("invalid filesystem submission")
            value["child"] = ChildWrite(**dict(child, span=tuple(child["span"])))
        for name in ("pending_metadata", "write_progress"):
            if name in value:
                if type(value[name]) is not list:
                    raise ValueError("invalid write boundaries")
                value[name] = tuple(value[name])
        cls = Resolution if obj["kind"] == "resolution" else Settlement
        span = None if value["span"] is None else tuple(value["span"])
        return cls(**dict(value, intent=_read_intent(value["intent"]), span=span))
    raise ValueError("Unrecognised evidence record")


def _payload_limit(record):
    # A revision contains the complete replacement workload. A settled review
    # can also carry health, provenance and several outstanding obligations.
    # Neither can consume the slots reserved for an outstanding effect.
    return _MAX_PREVIEW if type(record) in (Preview, Review) else _MAX_PAYLOAD


def _frame(sequence, record):
    body = _body(record)
    if len(body) > _payload_limit(record):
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


def check_storage(directory, journal_bytes, auxiliary, *, checkpoint=0):
    """Reject a known deficit before opening the target. Never grant a reservation."""
    if (type(journal_bytes) is not int or not 1 <= journal_bytes <= MAX_OFFSET
            or type(auxiliary) is not int or auxiliary < 0
            or type(checkpoint) is not int or checkpoint < 0):
        raise ValueError("invalid private evidence budget")
    folder = _open_directory(directory)
    try:
        space = os.fstatvfs(folder)
    finally:
        os.close(folder)
    unit = space.f_frsize
    if type(unit) is not int or unit <= 0 or type(space.f_bavail) is not int or space.f_bavail < 0:
        raise PermissionError("unknown private evidence capacity")
    # Round each file separately. Privileged or reserved blocks are excluded.
    count = sum((size+unit-1)//unit for size in (journal_bytes, auxiliary, checkpoint))
    if space.f_bavail < count:
        raise PermissionError("insufficient private evidence storage, need %d bytes and have %d bytes" %
                              (count*unit, space.f_bavail*unit))


def _allocate(fd, size):
    """Linux fallocate(FALLOC_FL_KEEP_SIZE). Zero-length files contain no events."""
    # https://man7.org/linux/man-pages/man2/fallocate.2.html
    libc = ctypes.CDLL(None, use_errno=True)
    allocate = getattr(libc, "fallocate64", None)
    if allocate is None and ctypes.sizeof(ctypes.c_long) == 8:
        allocate = getattr(libc, "fallocate", None)
    if allocate is None:
        raise OSError(errno.ENOTSUP, "private storage cannot reserve space")
    allocate.argtypes = (ctypes.c_int, ctypes.c_int, ctypes.c_int64, ctypes.c_int64)
    allocate.restype = ctypes.c_int
    if allocate(fd, 1, 0, size) != 0:
        code = ctypes.get_errno()
        raise OSError(code, os.strerror(code))
    os.fsync(fd)
    if os.fstat(fd).st_blocks * ALLOCATION_BYTES < size:
        raise PermissionError("incomplete private allocation")


class _Journal:
    def __init__(self, directory, directory_fd, file_fd, limit, segments, grow):
        self._grow = grow
        self._segments = segments
        self._index = self._start = 0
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
        self._reserved = False
        self._future = {}
        self._sealed = {}
        self._stamp = None

    @staticmethod
    def _snapshot(info):
        return _identity(info), info.st_size, info.st_ctime_ns, info.st_mtime_ns

    def _reserve(self):
        _allocate(self._file_fd, self._limit)
        self._stamp = self._snapshot(os.fstat(self._file_fd))
        # Keep future extents anonymous. There is no staging pathname to
        # replace or unlink. A crash drops unused files with their last fd.
        # https://man7.org/linux/man-pages/man2/open.2.html (O_TMPFILE)
        for index in range(1, self._segments):
            fd = os.open(".", os.O_RDWR | os.O_TMPFILE | os.O_APPEND, 0o600, dir_fd=self._dir_fd)
            self._future[index] = fd, _identity(os.fstat(fd))
            _allocate(fd, self._limit)
        os.fsync(self._dir_fd)
        self._reserved = True
        self._check_allocations()

    def _extend(self, required, *, incremental=False):
        """Reserve before a new intent. Never adopt a changed prefix via a new ctime."""
        self._check(self._tail.end)
        self._check_allocations()
        # Growth is infrequent. Replay at this boundary, never once per request.
        # A selected plan already includes its closing records. Batch only
        # the extra work discovered while recovering an active order.
        size = max(required, min(MAX_OFFSET, self._limit + _MAX_BYTES)) if incremental else required
        if required > MAX_OFFSET:
            raise JournalFull("journal exceeds the Linux file offset range")
        self._poisoned = True
        try:
            _allocate(self._file_fd, size)
            stamp = self._snapshot(os.fstat(self._file_fd))
            state = replay(self._directory, self._tail, collect=False)
            if not state.verified or state.problem or state.history != self._history:
                raise ValueError("private prefix changed while extending the file")
            self._limit, self._stamp = size, stamp
            self._check(self._tail.end)
            self._check_allocations()
        except (OSError, ValueError) as exc:
            raise JournalUncertain("cannot confirm additional private journal space") from exc
        self._poisoned = False

    def _reserved_file(self, index):
        fd, expected = self._future[index]
        info = os.fstat(fd)
        if (not _private(info, stat.S_ISREG, 0o600) or info.st_nlink or info.st_size
                or _identity(info) != expected or info.st_blocks*ALLOCATION_BYTES < self._limit):
            raise PermissionError("future segment changed or lost its reservation")
        return fd

    def _release(self):
        for fd, _ in self._future.values():
            os.close(fd)

    def _check_allocations(self):
        if (not self._reserved or len(self._future) != self._segments - self._index - 1
                or self._snapshot(os.fstat(self._file_fd)) != self._stamp):
            raise PermissionError("no complete private reservation")
        with os.scandir(self._dir_fd) as entries:
            expected = {_name(index) for index in range(self._index + 1)}
            for entry in entries:
                if (entry.name == EVIDENCE_NAME or entry.name.startswith(EVIDENCE_NAME+".")):
                    if entry.name not in expected:
                        raise PermissionError("unexpected journal segment name")
                    expected.remove(entry.name)
            if expected:
                raise PermissionError("missing journal segment")
        for index in self._future:
            self._reserved_file(index)
        for index, saved in self._sealed.items():
            info = os.stat(_name(index), dir_fd=self._dir_fd, follow_symlinks=False)
            _check_file(info)
            if self._snapshot(info) != saved:
                raise PermissionError("a previous journal segment changed")

    def require_reservation(self, directory):
        with self._lock:
            if self._poisoned or Path(directory).absolute() != self._directory:
                raise PermissionError("need the selected private evidence store")
            self._check(self._tail.end)
            if self._grow:
                directory_stamp = self._snapshot(os.fstat(self._dir_fd))
            self._check_allocations()
            if self._grow:
                return self._tail, self._stamp, directory_stamp

    def confirm_direct_reservation(self, stamp):
        """Close a single-file reservation after the host walk without another directory scan."""
        with self._lock:
            if self._poisoned or not self._grow or not self._reserved:
                raise PermissionError("need a current direct journal reservation")
            opened = self._check(self._tail.end)
            if (self._snapshot(opened) != self._stamp
                    or stamp != (self._tail, self._stamp, self._snapshot(os.fstat(self._dir_fd)))):
                raise PermissionError("direct journal changed during station observation")

    def _check(self, length):
        folder = self._directory.lstat()
        named = os.stat(_name(self._index), dir_fd=self._dir_fd, follow_symlinks=False)
        opened = os.fstat(self._file_fd)
        _check_file(opened)
        if (not _private(folder, stat.S_ISDIR, 0o700) or _identity(folder) != self._folder_id
                or _identity(named) != self._file_id or _identity(opened) != self._file_id
                or (self._reserved and opened.st_blocks*ALLOCATION_BYTES < self._limit)
                or opened.st_size != length - self._start):
            raise PermissionError("Test journal path, binding or length changed")
        return opened

    @property
    def history(self):
        """Immutable reduction of acknowledged frames, also used during replay."""
        return self._history

    def verify_final(self, witness):
        """Recompute the acknowledged history before publishing a positive grade."""
        with self._lock:
            try:
                if self._poisoned or self._tail != witness:
                    raise ValueError("journal advanced during assessment")
                self._check(witness.end)
                checked = replay(self._directory, witness, collect=False)
                if not checked.verified or checked.problem or checked.history != self._history:
                    raise ValueError("incomplete or inconsistent assessment history")
                self._check(witness.end)
            except (OSError, ValueError, TypeError) as exc:
                self._poisoned = True
                raise JournalUncertain("cannot verify all evidence for a passing result") from exc

    def check_ready(self, prepared=None):
        with self._lock:
            if self._poisoned or (self._tail != prepared if prepared is not None else self._tail.sequence):
                raise PermissionError("private journal changed or unavailable")
            self._check(self._tail.end)

    def acknowledged_file(self, witness):
        """Identify the single live direct journal behind a joint receipt."""
        with self._lock:
            if self._poisoned or not self._grow or self._index or witness != self._tail:
                raise JournalUncertain("expected the current direct journal receipt")
            self._check(witness.end)
            return os.fstat(self._file_fd)

    def _check_intent_tail(self, intent):
        # An intent is always the final complete frame of the current
        # segment until settlement. Check exactly that frame in bounded
        # space, including equal-length edits on the original inode.
        if (self._poisoned or type(intent) is not Intent or not self._history.outstanding
                or self._history.last != intent):
            raise JournalUncertain("no current witnessed intent")
        self._check_frame(intent)

    def check_capacity(self, records, *, preview=None):
        """Conservative clean-path admission. Unreserved trials only estimate free space."""
        with self._lock:
            if self._poisoned or type(records) is not int or records <= 0:
                raise PermissionError("invalid or unavailable evidence budget")
            self._check(self._tail.end)
            # Rotation must always leave three record slots after a new
            # intent. Discard that slack separately in every usable segment.
            used = self._tail.end - self._start
            future = self._segments - self._index - 1
            extra = 0
            if preview is not None:
                extra = len(_frame(self._tail.sequence+1, preview))
                used += extra
                if used > self._limit:
                    used = extra
                    future -= 1
            if self._grow:
                required = self._tail.end + extra + (records + 3)*_MAX_RECORD
                if required > self._limit:
                    self._extend(required)
                return self._check_allocations()
            available = _slots(self._limit,used) + future*_slots(self._limit)
            if available < records:
                raise PermissionError("insufficient journal capacity for %d planned records" % records)
            if self._reserved:
                self._check_allocations()
                return
            space = os.fstatvfs(self._file_fd)
            if space.f_bavail*space.f_frsize < (records + 3)*_MAX_RECORD + extra:
                raise PermissionError("insufficient free storage for the planned evidence")

    def check_preview(self, preview):
        with self._lock:
            if (self._poisoned or self._history.review is not None or self._history.last is not None
                    or type(preview) is not Preview or self._history.preview != preview):
                raise PermissionError("need the unused current private preview")
            self._check_frame(preview)

    def _check_frame(self, record):
        try:
            self._check(self._tail.end)
            frame = _frame(self._tail.sequence, record)
            start = self._tail.end - self._start - len(frame)
            if start < 0 or os.pread(self._file_fd, len(frame), start) != frame:
                raise JournalUncertain("private frame differs from its witness")
            self._check(self._tail.end)
        except OSError as exc:
            self._poisoned = True
            raise JournalUncertain("cannot confirm the pending private frame") from exc

    def check_intent(self, intent, witness):
        with self._lock:
            if self._tail != witness:
                raise JournalUncertain("private witness changed before dispatch")
            self._check_intent_tail(intent)
            if self._reserved:
                self._check_allocations()

    def _rotate(self):
        # The whole effect stays in one file. Sequence and digest span files.
        self._check(self._tail.end)
        if self._reserved:
            index = self._index + 1
            self._check_allocations()
            new_fd = self._reserved_file(index)
            os.link("/proc/thread-self/fd/%d" % new_fd, _name(index),
                    dst_dir_fd=self._dir_fd, follow_symlinks=True)
            self._sealed[self._index] = self._stamp
            self._stamp = self._snapshot(os.fstat(new_fd))
            del self._future[index]
        else:
            new_fd = _create(self._dir_fd, self._index + 1)
        old_fd, self._file_fd = self._file_fd, new_fd
        os.close(old_fd)
        self._file_id = _identity(os.fstat(new_fd))
        self._start = self._tail.end
        self._index += 1
        self._check(self._start)
        os.fsync(new_fd)
        os.fsync(self._dir_fd)
        self._check(self._start)

    def _append(self, record, reserve):
        with self._lock:
            if self._poisoned:
                raise JournalUncertain("Test journal is unavailable after a storage failure or close")
            if self._reserved:
                # A damaged active prefix cannot be blessed by a new stamp.
                # A lost future reservation still permits settlement here.
                if self._snapshot(os.fstat(self._file_fd)) != self._stamp:
                    self._poisoned = True
                    raise JournalUncertain("active evidence changed before append")
                if type(record) is Intent:
                    self._check_allocations()
            next_history = self._history.accept(record)
            if type(record) is Settlement:
                self._check_intent_tail(record.intent)
            elif type(record) is Review and record.method == "approve":
                self._check_frame(self._history.preview)
            sequence = self._tail.sequence + 1
            frame = _frame(sequence, record)
            end = self._tail.end + len(frame)
            if self._grow and end + reserve > self._limit:
                self._extend(end + reserve, incremental=True)
            rotate = end - self._start + reserve > self._limit
            if rotate and (type(record) not in (Intent, Preview, Review) or self._index + 1 >= self._segments
                           or len(frame) + reserve > self._limit):
                raise JournalFull("Insufficient room for the effect and all settlement records")
            self._poisoned = True
            try:
                if rotate:
                    self._rotate()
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
            if self._reserved:
                self._stamp = self._snapshot(os.fstat(self._file_fd))
            self._hash.update(frame)
            self._tail = PrefixWitness(sequence, end, self._hash.hexdigest())
            self._history = next_history
            self._poisoned = False
            trace = observer.get()
            if trace is not None:
                trace.committed(sequence, frame[_FRAME.size:])
            return self._tail

    def restore_prefix(self, records, witness):
        """Rebuild a verified prefix in a new store for the still-live owner."""
        empty = PrefixWitness(0, 0, hashlib.sha256().hexdigest())
        expected = empty if witness is None else witness
        if (self._poisoned or self._tail != empty or type(records) is not tuple
                or type(expected) is not PrefixWitness or len(records) != expected.sequence
                or not 0 <= expected.end <= self._limit * self._segments):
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
            self._copy(record)
        return self._confirm(expected)

    def _copy(self, record):
        if type(record) is Intent:
            self.intent(record)
        elif type(record) is Preview:
            self.preview(record)
        elif type(record) is Review:
            self.review(record)
        elif type(record) is Resolution:
            self.resolution(record)
        else:
            self.settlement(record)

    def _confirm(self, expected):
        if self._tail != expected:
            self._poisoned = True
            raise JournalUncertain("restored prefix changed during copying")
        return self._tail

    def restore_from(self, directory, witness):
        """Check twice. Never adopt a visible suffix or collect a whole history."""
        self.check_ready()
        if not replay(directory, witness, collect=False).verified:
            raise ValueError("prefix differs from its independent witness")
        try:
            result = _scan(directory, witness, False, self._copy)
            if not result.verified:
                raise JournalUncertain("source changed during recovery")
            return self._confirm(witness)
        except BaseException:
            self._poisoned = True
            raise

    def intent(self, record):
        if type(record) is not Intent:
            raise ValueError("Expected a typed intent")
        # Never spend the space required to explain a possible outcome.
        return self._append(record, reserve=3 * _MAX_RECORD)

    def preview(self, record):
        if type(record) is not Preview:
            raise ValueError("Expected a typed preview")
        return self._append(record, reserve=0)

    def review(self, record):
        if type(record) is not Review:
            raise ValueError("Expected a typed review")
        return self._append(record, reserve=0)

    def resolution(self, record):
        if type(record) is not Resolution:
            raise ValueError("Expected a typed resolution")
        return self._append(record, reserve=0)

    def settlement(self, record):
        if type(record) is not Settlement:
            raise ValueError("Expected a typed settlement")
        return self._append(record, reserve=0)


def _create(root_fd, index):
    return os.open(_name(index), os.O_RDWR | os.O_APPEND | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                   0o600, dir_fd=root_fd)


@contextmanager
def new_journal(directory, *, limit=_MAX_BYTES, segments=1, reserve=False, grow=False):
    """Use one extensible reservation for direct orders. Fixed stores also model loss."""
    maximum = MAX_OFFSET if grow else _MAX_BYTES
    if (type(grow) is not bool or (grow and (not reserve or segments != 1))
            or type(reserve) is not bool or type(limit) is not int or not 2 * _MAX_RECORD <= limit <= maximum
            or type(segments) is not int or not 1 <= segments <= MAX_SEGMENTS):
        raise ValueError("Invalid test journal capacity")
    directory = Path(directory).absolute()
    with ExitStack() as cleanup:
        root_fd = _open_directory(directory)
        cleanup.callback(os.close, root_fd)
        with os.scandir(root_fd) as items:
            if any(entry.name.startswith(EVIDENCE_NAME + ".") for entry in items):
                raise FileExistsError("Existing test journal segment")
        fd = _create(root_fd, 0)
        journal = _Journal(directory, root_fd, fd, limit, segments, grow)
        try:
            journal._check(0)
            os.fsync(fd)
            os.fsync(root_fd)
            if reserve:
                journal._reserve()
            journal._check(0)
            yield journal
        finally:
            with journal._lock:
                journal._poisoned = True
                journal._release()
                os.close(journal._file_fd)


def _open_segment(root_fd, index):
    name = _name(index)
    named = os.stat(name, dir_fd=root_fd, follow_symlinks=False)
    _check_file(named)
    fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=root_fd)
    try:
        opened = os.fstat(fd)
        _check_file(opened)
        if _identity(opened) != _identity(named):
            raise PermissionError("Test evidence identity changed during open")
        return os.fdopen(fd, "rb")
    except BaseException:
        os.close(fd)
        raise


def _scan(directory, witness, collect, copy=None, *, exact=False):
    digest = hashlib.sha256()
    history = _History()
    confirmed = history if witness == PrefixWitness(0, 0, digest.hexdigest()) else None
    records = []
    sequence = offset = 0

    def finish(problem=None):
        if exact and witness and not problem and (offset != witness.end or sequence != witness.sequence):
            problem = "unexpected data outside the witnessed session"
        synced = tuple(records[:witness.sequence]) if confirmed and collect else ()
        return Replay(tuple(records), synced, confirmed is not None,
                      (problem, offset) if problem else None, confirmed)

    with ExitStack() as cleanup:
        root_fd = _open_directory(directory)
        cleanup.callback(os.close, root_fd)
        # The directory is not an index of proof. Missing or reordered frames
        # cannot be skipped even if a later file is well formed.
        last = 0
        with os.scandir(root_fd) as entries:
            for entry in entries:
                if entry.name.startswith(EVIDENCE_NAME + "."):
                    suffix = entry.name[len(EVIDENCE_NAME)+1:]
                    if not re.fullmatch("[0-9]{4}", suffix) or not 0 < int(suffix) < MAX_SEGMENTS:
                        return finish("invalid-segment")
                    last = max(last, int(suffix))
        for index in range(last + 1):
            try:
                stream = _open_segment(root_fd, index)
            except FileNotFoundError:
                if index == 0:
                    raise
                return finish("missing-segment")
            start = offset
            with stream:
                while True:
                    header = stream.read(_FRAME.size)
                    if not header:
                        if offset == start and (index != last or exact):
                            return finish("empty-segment")
                        break
                    if len(header) != _FRAME.size:
                        return finish("torn-header")
                    magic, number, size, checksum = _FRAME.unpack(header)
                    if magic != _MAGIC or number != sequence + 1 or not 0 < size <= _MAX_PREVIEW:
                        return finish("invalid-header")
                    if offset - start + _FRAME.size + size > (_MAX_BYTES if last else MAX_OFFSET):
                        return finish("capacity")
                    body = stream.read(size)
                    if len(body) != size:
                        return finish("torn-payload")
                    if zlib.crc32(header[:-4] + body) != checksum:
                        return finish("checksum")
                    try:
                        record = _record(body)
                        if size > _payload_limit(record):
                            return finish("invalid-header")
                        if offset == start and type(record) not in (Intent, Preview, Review):
                            return finish("invalid-segment")
                        history = history.accept(record)
                    except (ValueError, KeyError, TypeError, RecursionError):
                        return finish("invalid-record")
                    sequence = number
                    offset += _FRAME.size + size
                    if collect:
                        records.append(record)
                    digest.update(header)
                    digest.update(body)
                    if copy and sequence <= witness.sequence:
                        copy(record)
                    if witness and sequence == witness.sequence:
                        if witness == PrefixWitness(sequence, offset, digest.hexdigest()):
                            confirmed = history
                        if copy:
                            return finish()
    return finish()


def replay(directory, witness=None, *, collect=True):
    """Without a matching witness there is no confirmed history or authority."""
    if witness is not None and (
            type(witness) is not PrefixWitness or type(witness.sequence) is not int
            or type(witness.end) is not int or min(witness.sequence, witness.end) < 0
            or type(witness.digest) is not str or not re.fullmatch(r"[0-9a-f]{64}", witness.digest)):
        raise ValueError("Invalid prefix witness")
    return _scan(directory, witness, collect)
