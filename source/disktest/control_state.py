"""Invocation-owned control mailbox and stop boundaries."""
from dataclasses import dataclass
from typing import Optional

from . import runtime_errors


@dataclass(frozen=True)
class ControlRequest:
    kind: str
    generation: int
    reason: str = ""
    signum: Optional[int] = None


@dataclass
class ControlMailbox:
    """Single-thread invocation control; stop always takes priority over pause."""
    generation: int = 0
    pause_generation: int = 0
    consumed_generation: int = 0
    stop_request: Optional[ControlRequest] = None
    # None preserves the ordinary stdin-terminal fallback during bootstrap.
    # False explicitly withholds pause controls in a machine-only route.
    pause_allowed: Optional[bool] = None

    @property
    def pause_pending(self):
        return self.stop_request is None and self.pause_generation > self.consumed_generation

    def request_pause(self):
        if self.stop_request is None:
            self.generation += 1
            self.pause_generation = self.generation

    def request_stop(self, reason, signum=None):
        if self.stop_request is None:
            self.generation += 1
            self.stop_request = ControlRequest("stop", self.generation, str(reason), signum)
        return self.stop_request

    def consume_pause(self):
        observed = self.pause_generation
        if self.stop_request is not None or observed <= self.consumed_generation:
            return False
        # A signal arriving after this snapshot receives a newer generation
        # and remains pending, instead of being cleared with the old request.
        self.consumed_generation = observed
        return True

    def clear_pause(self):
        self.consume_pause()


# The binding is the signal adapter's current invocation, restored by main().
# Native/local-I/O supervisors retain their distinct worker-custody owners.
CONTROL_MAILBOX = ControlMailbox()


CONTROL_ACTIVE = False


def pause_response(choice, allowed, confirmation=False, surface=False):
    """Resolve one answer against the same actions that the panel offers."""
    if choice == '\x1b':
        return 'review'
    if confirmation:
        if choice in ('y', 'yes'):
            if confirmation == 'skip':
                return 'skip' if 'skip' in allowed else 'invalid'
            return 'quit'
        return 'review' if choice in ('', 'n', 'no', 'b', 'back') else 'invalid'
    if choice in ('', 'y', 'yes', 'r', 'resume'):
        return 'resume'
    if choice in ('n', 'no', 'c', 'cancel', 'q', 'quit', 'stop', 'exit'):
        return 'confirm'
    action = {'d': 'details', 's': 'skip', 'f': 'finish', 'e': 'cycle'}.get(choice, choice)
    if action not in allowed:
        return 'invalid'
    return 'skip-confirm' if action == 'skip' and surface else action


def _raise_if_session_stopped(runner):
    if getattr(runner, "quit_confirmed", False):
        raise runtime_errors.OperatorQuit("Operator confirmed quit; no further native commands will run")
    if getattr(runner, "stop_reason", ""):
        raise runtime_errors.SessionStopped(runner.stop_reason)
    mailbox = getattr(runner, "control", CONTROL_MAILBOX)
    if mailbox.stop_request is not None:
        raise runtime_errors.SessionStopped(mailbox.stop_request.reason)
