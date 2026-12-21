"""Independent device and clock. There is no path or subprocess interface."""
from collections import defaultdict, deque
from dataclasses import replace
from pkgutil import get_data

from ..model import Health, LayoutObservation, LayoutState, Order, Report, Target

# Legacy zipimport can leave __package__ unset until module code returns.
RULES = get_data(__name__.rpartition(".")[0], "trial.json").decode("utf-8")
HDD = Target("fixture-A", 1, "HPE", "hdd", 32, 512, 0, True, True, True)
# The fictional native path supplies PI2 and deallocation separately.
SSD = replace(HDD, media="ssd", pi=2, io_pi=2, discard_supported=True)
ORDER = Order("QO000007", "HPE", True)
GOOD = Health(10, 0, 90, 93)
COUNTER = replace(GOOD, non_medium=11)
TOTAL = 27_343_750_000
BAD = 21_484_375_000
LARGE = replace(SSD, blocks=TOTAL)
WRITES = {"label", "write", "zero", "pattern", "clear", "discard", "flush"}


def pattern(block):
    """A toy byte per block, sufficient to distinguish nearby swapped offsets."""
    return (block * 73 + 19) % 256


class Bench:
    """Script exceptional observations, emulate the ordinary effects independently."""

    def __init__(self, target=HDD):
        self.target = target
        self.original = target
        self.now = 0
        self.events = []
        self.calls = []
        self.program = defaultdict(deque)
        self.health = GOOD
        self.active = False
        self.stable = bytearray(b'x' * min(target.blocks, 64))
        self.pending = []
        self.markers = {}
        self.layout = target.media == "hdd"
        self.discarded = False
        self.allow = False

    def inject(self, method, *responses):
        self.program[method].extend(responses)

    def admit(self, order=ORDER, policy=RULES, *, transfer_blocks=None):
        from ..policy import plan
        from ..session import Session
        self.events.extend(["inspect", order.number, order.brand, "log"])
        observed = LayoutState.LABELLED if self.layout else LayoutState.BLANK
        self.plan = plan(self.target, order, policy, layout=LayoutObservation(self.target, observed))
        if self.plan.transfer:
            self.events.append("STOP")
            return
        self.events.append("preview")
        self.session = Session(self.plan, session_id="bench", transfer_blocks=transfer_blocks)
        self.events.append("approve")
        self.session.approve(self.plan)
        self.allow = order.allow_writes
        self.order = order

    def perform(self, action):
        method, span = action.method, action.span
        if self.active and method not in ("activity", "identify"):
            raise AssertionError("conflict with active firmware")
        if method != "identify" and self.target != self.original:
            raise AssertionError("effect or inherited probe on replacement")
        if method in WRITES and not self.allow:
            raise AssertionError("unapproved write")
        if span is not None:
            lo, hi = span
            if not 0 <= lo < hi <= self.original.blocks:
                raise AssertionError("invalid extent")
        self.calls.append((method, span))
        replies = self.program[method]
        if replies:
            reply = replies.popleft()
            if isinstance(reply, Report):
                if (method in ("zero", "pattern") and reply.result == "fault"
                        and reply.hole and lo < reply.hole[0] < reply.hole[1] <= hi):
                    self.pending.append((lo, reply.hole[0], None if method == "pattern" else 0))
                return reply
            if reply == "lost":
                self.allow = False
                self.target = None
            if reply == "active":
                self.active = True
            if reply != "ok":
                return Report(self.target, reply)
        if method in ("baseline", "health", "wear", "post", "monitor"):
            return Report(self.target, "ok", self.health)
        if method == "activity":
            self.active = False
        elif method == "label":
            if not self.order.scratch:
                raise AssertionError("unrequested label")
            self.layout = True
        elif method == "clear":
            self.layout = False
        elif method in ("zero", "write", "pattern"):
            self.pending.append((lo, hi, {"zero": 0, "write": 0xA5, "pattern": None}[method]))
        elif method == "flush":
            # One byte per toy block. Keep only the sample and a symbolic list
            # of zero operations for analytical drives too large to materialise.
            settled = []
            for item in self.pending:
                start, end, _ = item
                if lo <= start < end <= hi:
                    settled.append(item)
                elif lo < end and start < hi:
                    raise AssertionError("flush clips a submitted write")
            if self.pending and not settled:
                raise AssertionError("flush excludes every submitted write")
            for start, end, value in settled:
                for block in range(start, min(end, len(self.stable))):
                    self.stable[block] = pattern(block) if value is None else value
                if value:
                    self.markers[(start, end)] = value
                if not value and start == 0:
                    self.layout = False
            self.pending = [item for item in self.pending if item not in settled]
        elif method in ("compare", "stability", "readback"):
            if self.pending or self.discarded:
                raise AssertionError("comparison before persistence or after discard")
            if method == "readback" and self.plan.surface == "pattern":
                if any(value != pattern(i) for i, value in enumerate(self.stable[lo:hi], lo)):
                    return Report(self.target, "mismatch")
                return Report(self.target, "ok")
            expected = 0 if method == "readback" else 0xA5
            if (expected and self.markers.get(span) != expected) or any(
                    value != expected for value in self.stable[lo:hi]):
                return Report(self.target, "mismatch")
        elif method == "discard":
            if not self.order.discard or self.discarded:
                raise AssertionError("unapproved or duplicate discard")
            self.discarded = True
        elif method == "verify":
            return Report(self.target, "layout" if self.layout else "blank")
        elif method not in ("read", "identify", "path", "probe", "localise"):
            raise AssertionError("unrecognised launch " + method)
        return Report(self.target, "ok")

    def step(self):
        action = self.session.choose(self.now)
        if not action.reason:
            raise AssertionError("unexplained decision")
        self.events.append(action.method)
        if action.method == "wait":
            if action.wake <= self.now:
                raise AssertionError("busy loop")
            self.now = action.wake
        elif action.method != "review":
            ticket = self.session.launch(action, self.target, self.now)
            result = self.perform(ticket.action)
            self.session.settle(ticket, result, self.now)
        return action.method

    def expect(self, sequence):
        for expected in sequence.split():
            actual = self.step()
            if actual != expected:
                raise AssertionError("event %d at t=%d expected %s, got %s after %s" %
                                     (len(self.events), self.now, expected, actual, self.calls[-6:]))

    def spans(self, method):
        return [span for op, span in self.calls if op == method]
