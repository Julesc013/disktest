"""Foreground execution of a single approved session through injected ports."""
import select
import signal
import sys
from time import monotonic, sleep

from .controls import Command, ControlRequest
from .scheduling import deferred


def control(session, command, method=None):
    active = session.active
    return session.control(ControlRequest(session.control_revision, active.sequence if active else None,
                                          command, method))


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


def run_session(open_session, *, submit, transfer, show, prompt, repaint, interactive, window=None):
    """Keep selection, active custody and UI requests on the owning thread."""
    interrupted = False

    def request(signum, frame):
        nonlocal interrupted
        interrupted = True

    def current():
        return max(s.clock, int(monotonic() - start))

    def service(*, live=False):
        nonlocal interrupted
        if interrupted:
            interrupted = False
            if not interactive:
                control(s, Command.END)
                return True
            control(s, Command.INTERRUPT)
            show(s, current())
        if not s.panel_open:
            return False
        if live and not _ready():
            return False
        try:
            reply = prompt("" if live else "Resume, details, finish, end or eligible skip  ").strip().lower()
        except EOFError:
            reply = "end"
        reply = {"finish unit": "finish", "end run": "end"}.get(reply, reply)
        if reply == "skip" or reply.startswith("skip "):
            method = s.skippable() if reply == "skip" else reply[5:].strip()
            if method and control(s, Command.SKIP, method):
                return True
        if reply in ("resume", "finish", "end") and control(s, Command(reply)):
            return True
        show(s, current())
        return True

    old = signal.signal(signal.SIGINT, request)
    try:
        # Install before approval becomes visible on the foreground TTY.
        s = open_session()
        start = monotonic() - s.clock
        while True:
            now = current()
            if service():
                continue
            action = s.choose(now)
            if action.method == "review":
                return
            if interactive:
                repaint(s, now)
            if service():
                continue
            if action.method == "wait":
                if action.wake is None:
                    raise RuntimeError(action.reason)
                sleep(min(1, max(0, action.wake-current())))
                continue
            if action.method in ("approve", "reconcile", "paused", "settle", "closed"):
                raise RuntimeError(action.reason)
            limit = None
            if window is not None and action.method == s.plan.surface:
                limit = min(window, action.span[1] - action.span[0])
            ticket = s.launch(action, s.plan.target, now, limit=limit, cancelled=lambda: interrupted)
            if ticket is None:
                continue
            if action.method in ("read", "write", "zero", "pattern"):
                with transfer(ticket, lambda: interrupted) as job:
                    while not (job.settled or job.uncertain):
                        service(live=True)
                        job.poll(current(), timeout=0.05)
                    if job.uncertain:
                        raise RuntimeError("transfer custody remains uncertain")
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
    finally:
        signal.signal(signal.SIGINT, old)
