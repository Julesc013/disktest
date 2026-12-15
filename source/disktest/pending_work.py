"""Deterministic procedure selection. Decisions never authorize command execution."""
from dataclasses import dataclass
from typing import Tuple

from . import operation_catalog


@dataclass(frozen=True)
class Decision:
    action: str
    key: str = ""
    reasons: Tuple[str, ...] = ()


def select(plan, settled, proved, *, host_pass=False, partial_write=False, active=False, fence="",
           observe_only=False, restricted_to=None, post_current=True):
    """Select one reviewed obligation, keeping settlement separate from proof.

    The final observation follows all material operations. Removal needs
    current post evidence. A restricted observation turn can never request
    a replacement workload, a cleanup write or detach.
    """
    if active:
        return Decision("settle")
    if fence:
        return Decision("prohibited", "post", (fence,))
    reviewed = {step.key: step for step in plan}
    if len(reviewed) != len(plan) or reviewed.keys() - operation_catalog.OPERATION_BY_KEY.keys():
        return Decision("conflict", reasons=("invalid operation identity",))
    pending = {key: reviewed[key] for key in operation_catalog.OPERATION_BY_KEY
               if key in reviewed and key not in settled and (not observe_only or key == "post")}
    for key, step in pending.items():
        if any(previous in pending for previous in step.after):
            continue
        if restricted_to is not None and (key not in restricted_to or step.mutation):
            return Decision("blocked", key, ("confirmed media finding restricts work to approved diagnostics",))
        if key == "tail" and step.condition == "settled-partial-write" and not partial_write:
            return Decision("not-needed", key, ("no-settled-partial-write",))
        if key == "long" and step.condition and host_pass:
            return Decision("not-needed", key, ("host-coverage-complete",))
        if any(dep in pending for dep in step.depends_on):
            continue
        missing = tuple(dep for dep in step.depends_on if dep not in proved)
        if key == "remove" and ("post" not in proved or not post_current):
            missing += ("post",)
        if missing:
            return Decision("blocked", key, missing)
        return Decision("attempt", key)
    if pending:
        return Decision("conflict", reasons=tuple(pending))
    if not post_current and "post" in proved:
        return Decision("refresh", "post")
    return Decision("assess")


def _retained_read(finding, epoch, earlier):
    if finding.get("target_epoch") != epoch or finding.get("step") != "read":
        return False
    evidence = finding["evidence"]
    if finding["category"] == "media":
        return (finding.get("state") == "open-required" and evidence.get("scope") == "target"
                and evidence.get("causes") in (["media"], ("media",)))
    sources = finding.get("source_observation_ids", ())
    return (finding["category"] == "path-or-media" and finding.get("state") == "unresolved"
            and evidence.get("causes") in (["path-or-media"], ("path-or-media",))
            and len(sources) == 1 and sources[0] in earlier
            and evidence.get("provenance", {}).get("command_id") == sources[0])


def read_challenge(mode, epoch, other_findings, earlier=()):
    """A clean challenge cannot close a separate finding or authorize a write.

    Earlier IDs name settled disjoint reads in this target and generation.
    Unrelated path failures still block continuation. The caller rechecks
    receipts and live custody before scheduling another initial read.
    """
    material = [f for f in other_findings if f["category"] in
                ("connection", "media", "path-or-media", "kernel-attribution")]
    if not material:
        return Decision("validate", mode)
    if mode == "read" and epoch and all(_retained_read(f, epoch, earlier) for f in material):
        return Decision("retain-gap", mode, tuple(f["id"] for f in material))
    return Decision("blocked", mode, tuple(f["id"] for f in material))


@dataclass(frozen=True)
class DeferredRead:
    """One independent advance, changed probe geometry and a later control."""
    advance: Tuple[int, int]
    subdivisions: Tuple[Tuple[int, int], ...]
    control: Tuple[int, int]


def split_read(lo, size, logical):
    """Two strictly smaller aligned questions, or no possible split."""
    if (any(type(n) is not int for n in (lo, size, logical)) or logical <= 0 or
            lo < 0 or size <= 0 or lo % logical or size % logical):
        raise ValueError("Invalid read subdivision")
    if size == logical:
        return ()
    first = size // logical // 2 * logical
    return ((lo, first), (lo + first, size - first))


def deferred_read(offset, count, start, length, logical):
    """Partition a settled request. The two probes confer no coverage.

    Reserve distinct outside work on both sides of the verification sequence.
    At an edge split the one available sibling instead. A single logical block
    cannot supply two different probes. The caller still owes safe siblings.
    """
    if (any(type(n) is not int for n in (offset, count, start, length, logical))
            or logical <= 0 or any(n % logical for n in (offset, count, start, length))
            or not 0 <= offset <= start < start + length <= offset + count):
        raise ValueError("Unaligned or out-of-scope deferred read")

    if length < 2 * logical or count - length < 2 * logical:
        return None
    left, right = start - offset, offset + count - start - length
    if left and right:
        advance, control = (offset, left), (start + length, right)
    else:
        advance, control = split_read(offset if left else start + length, count - length, logical)
    return DeferredRead(advance, split_read(start, length, logical), control)


@dataclass(frozen=True)
class Amendment:
    """An operator-visible delta, never a dispatch permit."""
    revision: int
    previous: str
    digest: str
    keep: Tuple[str, ...]
    run: Tuple[str, ...]
    gaps: Tuple[Tuple[int, int], ...]
    generation: int


def outstanding_ranges(capacity, logical, current):
    """Subtract sorted current proofs, without rounding away a final sector."""
    if not 0 < logical <= capacity or capacity % logical:
        raise ValueError("Invalid logical capacity")
    cursor = 0
    for lo, hi in current:
        if not cursor <= lo < hi <= capacity or lo % logical or hi % logical:
            raise ValueError("Invalid current interval map")
        if lo > cursor:
            yield cursor, lo - cursor
        cursor = hi
    if cursor < capacity:
        yield cursor, capacity - cursor


def continuation(plan, proved, required, key, gaps, revision, previous, digest, generation):
    """Reopen only the named outstanding work and dependent final health.

    Refuse a new scratch lifecycle, changed minimum, detach, discard or
    independent mandatory firmware work. The ordinary selector handles the
    retained barriers and any conditional non-effects on the next turn.
    """
    selected = {step.key: step for step in plan}
    if (key not in selected or "post" not in proved or "post" not in selected or
            set(selected) & {"remove", "discard"} or key in proved or
            set(required) - proved - ({"read"} if key == "long" else {key}) or
            (bool(gaps) == (key == "long"))):
        return None
    keep = tuple(k for k in selected if k != "post" and k in proved)
    for step in plan:
        if (step.key in keep or step.key in (key, "post") or
                step.key == "long" and step.condition == "host-coverage-incomplete"):
            continue
        return None
    if not set(selected[key].depends_on) <= set(keep):
        return None
    return Amendment(revision + 1, previous, digest, keep, (key, "post"), gaps, generation)
