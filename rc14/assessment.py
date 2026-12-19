"""Recoverability of one addressable remap from already-attributed evidence."""
from dataclasses import dataclass
from typing import Optional, Tuple

from .coverage import Coverage
from .model import Span, Target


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


def assess_remap(incident, observations, *, rule=RecoveryRule()):
    return RecoveryAssessment("unresolved", "missing evidence", (),
                              ("attributable post-repair evidence",))
