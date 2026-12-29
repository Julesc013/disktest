"""Foreground execution of a single approved session through injected ports."""
import select
import signal
import sys
import termios
from time import monotonic, sleep

from .controls import Command, ControlRequest, DispatchWithdrawn, PANEL_REPLIES
from .inflight import Foreground
from .scheduling import OBSERVATION_PERIOD, deferred


def control(session, command, method=None):
    active = session.active
    request = ControlRequest(session.control_revision, active.sequence if active else None, command, method)
    accepted = session.control(request)
    trace = getattr(getattr(session, "output", None), "trace", None)
    if trace is not None:
        trace.event("control", command=command.value, method=method, accepted=bool(accepted),
                    actor=session.actor.value, ticket=active.sequence if active else None)
    return accepted


def _ready():
    # The terminal is in canonical mode. Never stall a worker's streams to
    # wait for a line, including when stdin is redirected or unavailable.
    try:
        if not sys.stdin.isatty():
            return False
        reader = select.poll()
        reader.register(sys.stdin.fileno(), select.POLLIN)
        return bool(reader.poll(0))
    except (AttributeError, ValueError, OSError):
        return False


def _fresh_input():
    # Preserve complete commands (especially End) and read them against the
    # original offer. Once drained, discard any unfinished canonical line
    # before showing a new offer that may authorise a different Skip.
    if _ready():
        return False
    if sys.stdin is not None and sys.stdin.isatty():
        termios.tcflush(sys.stdin.fileno(), termios.TCIFLUSH)
    return True


def run_session(open_session, *, submit, transfer, show, prompt, repaint, interactive, suspend=None,
                fixed_input=False, pulse=None, settled=None, notice=None):
    """Keep selection, active custody and UI requests on the owning thread."""
    interrupted = waiting_at_menu = disconnected = terminating = False
    announced = skip_offer = None

    def request(signum, frame):
        nonlocal interrupted, terminating, waiting_at_menu
        if signum in (signal.SIGHUP, signal.SIGTERM):
            terminating = True
        if waiting_at_menu:
            # Only interrupt the blocking input, never a provider or a
            # settlement. Further signals queue until this read unwinds.
            waiting_at_menu = False
            raise KeyboardInterrupt
        interrupted = True

    def current():
        return max(s.clock, int(monotonic() - start))

    def terminal(callback, *args):
        nonlocal disconnected, waiting_at_menu
        try:
            return callback(*args)
        except (OSError, termios.error, EOFError, UnicodeError):
            # Loss of the interactive panel requests End. Keep consuming
            # the original worker's receipt, including accepted firmware.
            # EOF and HUP may be delivered together. A second signal must
            # never raise inside END after we have stopped accepting input.
            waiting_at_menu = False
            disconnected = True
            control(s, Command.END)
            return None

    def skip_target():
        return (s.active.sequence if s.active else None, s.skippable())

    def service(*, live=False):
        nonlocal interrupted, waiting_at_menu, announced, disconnected, skip_offer
        if disconnected:
            interrupted = False
            return False
        if interrupted:
            interrupted = False
            if terminating or not interactive:
                disconnected = terminating
                control(s, Command.END)
                return True
            control(s, Command.INTERRUPT)
            announced = None
        if not s.panel_open:
            announced = skip_offer = None
            if live and pulse is not None:
                terminal(pulse, s, current())
            return False
        # An interrupt requests a state change. A worker may acknowledge the
        # pause or settle normally. Refresh once per transition before input.
        # A canonical line may still be in the terminal when a worker
        # settles. A redraw cannot transfer that line to another ticket.
        if skip_offer is None:
            skip_offer = skip_target()
        if s.actor != announced:
            terminal(show, s, current())
            if disconnected:
                return True
            announced = s.actor
        if live and not _ready():
            return False
        try:
            waiting_at_menu = not live
            # Arm the handler before checking for a request queued during
            # painting. A later signal can now interrupt the blocking read.
            if interrupted:
                return True
            answer = terminal(prompt, "" if live else "Command")
            if disconnected:
                return True
            reply = answer.strip().lower()
            if not reply:
                return not live
        except KeyboardInterrupt:
            interrupted = True
            return True
        finally:
            waiting_at_menu = False
        reply = PANEL_REPLIES.get(reply, reply)
        if reply == "skip" or reply.startswith("skip "):
            current_offer = skip_target()
            method = current_offer[1] if reply == "skip" else reply[5:].strip()
            if current_offer != skip_offer:
                if notice is not None:
                    terminal(notice, "Step changed. Nothing skipped. Check the current controls.")
            elif method and control(s, Command.SKIP, method):
                skip_offer = None
                return True
        if reply in ("resume", "finish", "end") and control(s, Command(reply)):
            skip_offer = None
            return True
        if not disconnected:
            if skip_target() != skip_offer and terminal(_fresh_input):
                skip_offer = skip_target()
            if not disconnected:
                terminal(show, s, current())
        return True

    def run():
        revisit = {}
        while True:
            now = current()
            if service():
                continue
            if suspend is not None and not s.active and suspend(s):
                return
            # Deadlines belong to the blocked methods. Unrelated launches,
            # redraws and short sleeps do not reset an overnight observation.
            if not fixed_input and (revisit or s.unavailable):
                revisit = {m: revisit.get(m, now + OBSERVATION_PERIOD) for m in s.blocked_routes()}
                due = {m for m, wake in revisit.items() if now >= wake}
                if due:
                    s.retry_routes(due)
                    for m in due:
                        del revisit[m]
            action = s.choose(now)
            if action.method == "review":
                if s.output is not None:
                    s.output.finish(s)
                return
            if interactive and not disconnected:
                terminal(repaint, s, now)
                if disconnected:
                    continue
            if service():
                continue
            if action.method == "wait":
                if (fixed_input or disconnected) and action.needs_input:
                    # Preserve genuine retry deadlines and active observation.
                    # Only an exhausted fixed source can request automatic end.
                    if (s.stop is not None and ("post" not in s.blocked_routes() or s.end_without_post)
                            or not control(s, Command.END)):
                        raise RuntimeError("unable to close without additional evidence")
                    continue
                if action.wake is None:
                    raise RuntimeError(action.reason)
                wake = min(action.wake, min(revisit.values(), default=action.wake))
                sleep(min(1, max(0, wake-current())))
                continue
            if action.method in ("approve", "reconcile", "paused", "settle", "closed"):
                raise RuntimeError(action.reason)
            ticket = s.launch(action, s.plan.target, now, cancelled=lambda: interrupted)
            if ticket is None:
                continue
            if action.method in ("read", "write", "zero", "pattern", "readback"):
                with transfer(ticket, lambda: interrupted) as job:
                    while not (job.settled or job.uncertain):
                        service(live=True)
                        job.poll(current(), timeout=0.05)
                    if job.uncertain:
                        raise RuntimeError("transfer custody remains uncertain")
                if settled is not None and action.method in (s.plan.surface, "readback"):
                    settled(s, ticket, current())
            else:
                observe = submit(ticket, now)
                retry = None
                while s.active is ticket:
                    if not callable(observe):
                        raise RuntimeError("active worker needs a continuing observer")
                    service(live=True)
                    at = current()
                    if retry and at < retry.due:
                        sleep(min(0.1, retry.due-at))
                        continue
                    observe(at)
                    retry = deferred(retry, current(), s.observation_slot)

    # Install before approval becomes visible on the foreground TTY.
    previous = {}
    try:
        for sig in (signal.SIGINT, signal.SIGHUP, signal.SIGTERM):
            previous[sig] = signal.signal(sig, request)
        s = open_session()
        start = monotonic() - s.clock
        try:
            if interactive:
                with Foreground(service, pending=lambda: interrupted):
                    run()
            else:
                run()
        except DispatchWithdrawn:
            # Only a fully recorded pre-issue refusal can follow the same
            # closeout path as a late withdrawal reported by a provider.
            if (not s.lost or s.active or s.effect_ticket or s.journal_failed
                    or s.journal_intent or suspend is None or not suspend(s)):
                raise
        return not disconnected if interactive else None
    finally:
        for sig, handler in previous.items():
            signal.signal(sig, handler)
