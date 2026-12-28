"""Facts at the boundary of a single session. All spans are half-open LBAs."""
from dataclasses import dataclass, field
from enum import Enum
import re
from typing import TYPE_CHECKING, Optional, Tuple

if TYPE_CHECKING:
    from .assessment import CounterSample
    from .session import Ticket

ORDER_PREFIX = "QO"


def valid_text(value, *, empty=False):
    """One literal operator field. Paths and device policy are checked separately."""
    return type(value) is str and value.isprintable() and (empty or bool(value.strip()))


def observed_label(value):
    """Inventory placeholders do not supply a suggested brand or a rule match."""
    if (valid_text(value) and value.strip() == value
            and value.casefold() not in ("-", "n/a", "unknown", "generic", "none")):
        return value
    return None


def reference(value, mode="text"):
    if not valid_text(value):
        raise ValueError("Reference required")
    if mode == "text":
        return value
    if mode == "qo" and re.fullmatch(r"(?:QO)?[0-9]{6}", value, re.I | re.ASCII):
        return ORDER_PREFIX + value[-6:]
    raise ValueError("Six digits after QO. Ctrl+U clears the field.")



Span = Tuple[int, int]
LONG_STEPS = ("auto", "read", "write", "verify", "smart")


@dataclass(frozen=True)
class Target:
    identity: str
    instance: int
    brand: str
    media: str
    blocks: int
    logical: int
    pi: int
    exclusive: bool
    ordinary: bool
    supported: bool
    extended_self_test_supported: bool = False
    # Media PI type and the independently established transfer path are
    # separate facts. Ordinary I/O asserts no protected-data capability.
    io_pi: int = 0
    discard_supported: bool = False
    short_self_test_supported: bool = False
    model: Optional[str] = None
    serial: Optional[str] = None
    physical: Optional[int] = None

    def matches(self, other, *, returning=False):
        """Ordinary dataclass equality would treat integer 1 as True."""
        if type(other) is not Target or type(other.instance) is not int or other.instance < 1:
            return False
        for field, expected in vars(self).items():
            if returning and field == "instance":
                continue
            actual = getattr(other, field)
            if type(actual) is not type(expected) or actual != expected:
                return False
        return True


class LayoutState(str, Enum):
    UNKNOWN = "unknown"
    BLANK = "blank"
    LABELLED = "labelled"
    TEST_DATA = "test-data"


@dataclass(frozen=True)
class LayoutObservation:
    """An intake observation scoped to the selected attachment."""

    target: Target
    state: LayoutState
    fingerprint: Optional[str] = None


@dataclass(frozen=True)
class Order:
    number: Optional[str]
    brand: str
    allow_writes: bool
    scratch: bool = False
    discard: bool = False
    long_step: str = "auto"
    extended_self_test: bool = False
    tail_sample: bool = False
    short_self_test: bool = False
    observed_brand: bool = False


@dataclass(frozen=True)
class Health:
    non_medium: Optional[int]
    media_errors: Optional[int]
    life_left: Optional[int] = None
    spare: Optional[int] = None
    life_used: Optional[int] = None
    source: Optional[str] = field(default=None, repr=False)
    observation: Optional[str] = field(default=None, repr=False)
    advisory: Optional[str] = field(default=None, repr=False)

    def used_percent(self):
        """Only calibrated percentages in the same scope and reporting period."""
        left, used = self.life_left, self.life_used
        if left is not None:
            if type(left) is not int or not 0 <= left <= 100:
                return None
            if used is None:
                return 100 - left
            if used != 100 - left:
                return None
        return used if type(used) is int and 0 <= used <= 255 else None


@dataclass(frozen=True)
class Action:
    method: str
    reason: str
    span: Optional[Span] = None
    wake: Optional[int] = None
    route: str = "primary"
    needs_input: bool = False


class SelfTestOutcome(Enum):
    """Each outcome carries positive evidence that native activity is quiescent."""

    PASSED = "passed"
    MEDIA_FAILURE = "media-failure"
    ABORTED = "aborted"
    UNSUPPORTED = "unsupported"
    UNATTRIBUTED = "unattributed"


@dataclass(frozen=True)
class SelfTestReceipt:
    """An attributable result or confirmed quiescence, tied to the issued ticket."""

    ticket: "Ticket"
    outcome: SelfTestOutcome

    @property
    def conclusive(self):
        return self.outcome in (SelfTestOutcome.PASSED, SelfTestOutcome.MEDIA_FAILURE)


@dataclass(frozen=True)
class Content:
    """Exact transfer digests. The issuing ticket binds method, span and approval."""
    actual: str
    reader: str
    expected: Optional[str] = None
    verifier: Optional[str] = None
    path_checked: bool = False
    target_fault: bool = False

    def valid(self, comparison):
        def label(value):
            return type(value) is str and bool(re.fullmatch(r"[A-Za-z0-9_.-]{1,32}", value))
        def digest(value):
            return type(value) is str and bool(re.fullmatch("[0-9a-f]{64}", value))
        if (not digest(self.actual) or not label(self.reader) or type(self.path_checked) is not bool
                or type(self.target_fault) is not bool):
            return False
        if comparison:
            return digest(self.expected) and label(self.verifier)
        return self.expected is self.verifier is None and not self.path_checked and not self.target_fault


@dataclass(frozen=True)
class Report:
    """A settled observation. A progress report is never a receipt."""
    target: Optional[Target]
    result: str
    health: Optional[Health] = None
    hole: Optional[Span] = None
    self_test: Optional[SelfTestReceipt] = None
    # Synchronous fixtures sample inside the settling ticket. Buffered
    # providers identify the ticket on which acquisition actually began.
    captured_for: Optional["Ticket"] = None
    # Non-empty only for a provider-confirmed unsubmitted residue.
    unsubmitted: Optional[str] = None
    counters: Optional["CounterSample"] = None
    content: Optional[Content] = None


@dataclass(frozen=True)
class Decision:
    grade: Optional[str]
    missing: Tuple[str, ...]
    failures: Tuple[str, ...]
    sample_for: Optional[str] = None

    @property
    def complete(self):
        """Only a fully satisfied passing order is eligible for automatic finish."""
        return not self.missing and not self.failures and self.grade == "PASS"

    @property
    def work_status(self):
        if self.complete:
            return "complete"
        if self.grade == "FAIL" and not self.missing:
            return "no checks outstanding"
        return "incomplete"

    def explanation(self):
        if self.sample_for:
            return "Verified sample and current health, %s incomplete" % self.sample_for
        return ", ".join(self.failures + self.missing) or "all required claims confirmed"

    def procedure_status(self):
        return "Procedure  " + self.work_status
