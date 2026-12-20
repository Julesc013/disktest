"""Interact with one fictional order. Effects are limited to a new temporary file."""
import argparse
from io import StringIO
from contextlib import ExitStack, redirect_stdout
from dataclasses import replace
import os
from pathlib import Path
import secrets
import select
import signal
import stat
import sys
from tempfile import TemporaryDirectory
import termios
from time import monotonic, sleep
import tty

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from rc14.binding import guard
from rc14.console import Display, panel, screen_lines, terminal_width
from rc14.controls import Command, ControlRequest
from rc14.disposable import disposable_file
from rc14.file_provider import FileWorker
from rc14.supervision import supervised_read, supervised_write
from rc14.intake import Intake
from rc14.layout import inspect
from rc14.model import LayoutObservation
from rc14.operator_io import LEVELS, Output, activity_file, edit_order, export_prefix
from rc14.picker import Drive, Picker
from rc14.preferences import load
from rc14.evidence import new_journal, replay
from rc14.checks.bench import GOOD, ORDER
from rc14.checks.test_decisions import profile
from rc14.checks.test_guarded_dispatch import scope
from rc14.checks.ssd_trial import HpeSSD
from rc14.checks.test_file_workloads import STEPS, report


class ScriptedOutput:
    """No buffered bytes left for interpreter shutdown after a pipe closes."""
    def __init__(self, stream):
        self.fd = stream.fileno()
        self.encoding = stream.encoding or "utf-8"
        self.lost = self.stalled = self.owned = False
        original = os.fstat(self.fd)
        if stat.S_ISFIFO(original.st_mode):
            # dup shares O_NONBLOCK with the calling shell. Use a separate
            # open description for precisely this pipe and verify its identity.
            try:
                fd = os.open("/proc/self/fd/%d" % self.fd, os.O_WRONLY | os.O_NONBLOCK | os.O_CLOEXEC)
            except OSError as error:
                import errno
                self.lost = True
                self.stalled = error.errno != errno.ENXIO
                return
            current = os.fstat(fd)
            if not stat.S_ISFIFO(current.st_mode) or not os.path.samestat(original, current):
                os.close(fd)
                self.stalled = self.lost = True
                return
            self.owned = True
            self.fd = fd

    def close(self):
        if self.owned:
            self.owned = False
            os.close(self.fd)

    def isatty(self):
        return False

    def write(self, text):
        if self.lost:
            return len(text)
        remaining = memoryview(text.encode(self.encoding, "replace"))
        until = monotonic()+0.1
        while remaining:
            try:
                sent = os.write(self.fd, remaining)
            except BlockingIOError:
                left = until - monotonic()
                waiter = select.poll()
                waiter.register(self.fd, select.POLLOUT)
                if left > 0 and waiter.poll(max(1, int(1000*left))):
                    continue
                self.stalled = self.lost = True
                break
            except BrokenPipeError:
                self.lost = True
                break
            except OSError:
                self.stalled = self.lost = True
                break
            if sent <= 0:
                self.stalled = self.lost = True
                break
            remaining = remaining[sent:]
        return len(text)

    def flush(self):
        pass


def say(*rows, file=None):
    stream = sys.stdout if file is None else file
    for row in rows:
        for line in screen_lines(stream, row):
            print(line, file=stream)


def ask(prompt):
    if terminal_width(sys.stdout) is None:
        return input(prompt)
    return input("\n".join(screen_lines(sys.stdout, prompt.rstrip(), reserve=2))+"  ")


def show_panel(s, now):
    print(panel(s, now, width=terminal_width(sys.stdout) or 80))


def ask_order(prefix):
    if not sys.stdin.isatty():
        return edit_order(input("Quality Order  "), prefix)
    fd = sys.stdin.fileno()
    old = termios.tcgetattr(fd)
    try:
        tty.setcbreak(fd)
        value = prefix
        while True:
            print("\rQuality Order  " + value.ljust(9) + "\rQuality Order  " + value, end="", flush=True)
            data = os.read(fd, 1)
            if not data or data == b"\x04":
                raise EOFError
            if data in (b"\n", b"\r"):
                print()
                return edit_order(value, "")
            if data in (b"\x08", b"\x7f"):
                value = value[:-1]
            elif data.isalnum():
                if data.upper() == b"Q" and value == prefix:
                    value = ""
                value += data.decode("ascii").upper()
                if len(value) > 8:
                    raise ValueError("too many order characters")
            else:
                raise ValueError("unsupported order input")
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old)


def control(s, command, method=None):
    return s.control(ControlRequest(s.control_revision, s.active.sequence if s.active else None, command, method))


def retry(s, command):
    request = command.split()
    method = request[1] if len(request) == 2 else None
    if (len(request) > 2 or (request[0] == "retry" and method is None)
            or (request[0] == "reopen" and method is not None)
            or not control(s, Command.REOPEN, method)):
        say("Choose reopen or retry followed by a skipped method.")
        return False
    try:
        preview = s.preview_reopen()
        show_panel(s, s.clock)
        say("Remaining sample allowance  %d blocks   Retry allowance  %d blocks" %
              (s.surface.write_budget, s.surface.retry_budget))
        if method:
            say("Restore skipped method  " + method)
        if ask("Approve remaining work  [approve / no]  ").strip().lower() == "approve":
            s.approve_reopen(preview)
            return True
    except PermissionError as exc:
        say("Reopen refused  " + str(exc))
    if s.reopening:
        control(s, Command.DECLINE)
    return False


def run(ui, file, interactive, trial=None):
    display = Display(sys.stdout)
    interrupted = False
    def request(signum, frame):
        nonlocal interrupted
        interrupted = True
    old = signal.signal(signal.SIGINT, request)
    start = monotonic() - (ui.session.clock if ui.session is not None else 0)
    try:
        if ui.session is None:
            ui.start(ui.preview)
        s = ui.session
        worker = FileWorker(s, file)
        if trial is not None:
            trial.attach(s, file)
        while True:
            now = max(s.clock, int(monotonic()-start))
            action = s.choose(now)
            if action.method == "review":
                display.finish()
                return
            if interactive:
                # Provide time to practise a foreground interrupt between
                # indivisible units. No artificial delay in scripted runs.
                display.repaint(s, now)
                sleep(0.18)
                display.finish()
            if interrupted:
                interrupted = False
                if not interactive:
                    control(s, Command.END)
                    continue
                control(s, Command.INTERRUPT)
                show_panel(s, now)
                while True:
                    response = ask("Resume, details, finish, end or eligible skip  ").strip().lower()
                    if response == "skip" and control(s, Command.SKIP, s.skippable()):
                        interrupted = False
                        break
                    if response in ("resume", "finish", "end"):
                        control(s, Command(response))
                        interrupted = False
                        break
                    show_panel(s, now)
                continue
            if action.method == "wait":
                if action.wake is None:
                    raise RuntimeError(action.reason)
                sleep(min(1, max(0, action.wake-now)))
                continue
            if action.method in ("approve", "reconcile", "paused", "settle", "closed"):
                raise RuntimeError(action.reason)
            limit = None
            if trial is None and action.method == s.plan.surface:
                limit = min(4, action.span[1]-action.span[0])
            ticket = s.launch(action, s.plan.target, now, limit=limit)
            if action.method in ("read", "write", "zero", "pattern"):
                launch = supervised_read if action.method == "read" else supervised_write
                with launch(s, ticket, file) as job:
                    while not (job.settled or job.uncertain):
                        job.poll(max(s.clock, int(monotonic()-start)), timeout=0.05)
                    if job.uncertain:
                        raise RuntimeError("the disposable helper could not establish complete custody")
                continue
            if trial is not None:
                trial.dispatch(worker, ticket, now)
                continue
            response = report(s, worker, ticket)
            s.settle(ticket, response, now)
    finally:
        display.finish()
        signal.signal(signal.SIGINT, old)


def exercise(scripted, report_to=None, *, fixture="hdd"):
    say("OFFLINE   DiskTest 0.9 RC14   Disposable file only")
    say("Fictional identity, health, topology and firmware. All rehearsal files expire at exit.")
    with ExitStack() as stack:
        folder = stack.enter_context(TemporaryDirectory())
        journal = stack.enter_context(new_journal(folder, segments=4))
        defaults = load(folder)
        session_id = secrets.token_hex(16)
        view = scope()
        graph = replace(view.graph, edges=(), blocks=tuple(b for b in view.graph.blocks if b.physical))
        view = replace(view, graph=graph)
        if fixture == "hpe-ssd":
            view = replace(view, target=replace(view.target, media="ssd", blocks=128))
            say("HPE SSD trial   Simulated path and activity   Real temporary file")
        disk = view.target
        drive = Drive(disk, view.device, "/dev/mock-a", "SAS", "SAS", "Fixture", "EXAMPLE", view.namespace)
        picker = Picker()
        inventory = picker.refresh(view.graph, (drive,))
        say(*inventory.lines())
        index = 1 if scripted else int(ask("Select a fictional drive  "))
        selection = picker.select(inventory, index)
        file = stack.enter_context(disposable_file(disk.blocks*disk.logical))
        view = replace(view, handle=file)
        trial = HpeSSD(view) if fixture == "hpe-ssd" else None
        held = stack.enter_context(guard(folder, lambda: trial.current if trial else view,
                                         reserve=trial.reservation if trial else None))
        ui = Intake(profile("hdd", allow_firmware_long_step=True), allow_writes=True, binding=held,
                    session_id=session_id, journal=journal, scratch=trial is not None,
                    long_step=scripted or defaults.long_step)
        ui.answer(selection.drive.target)
        received = inspect(file, disk.logical)
        initial = replace(GOOD, life_left=None, life_used=50, spare=91) if trial else GOOD
        ui.answer(initial, layout=LayoutObservation(disk, received.state))
        say("Initial health  no simulated media errors   Layout  " + received.kind)
        ui.answer(ORDER.number if scripted else ask_order(defaults.prefix))
        ui.answer(ORDER.brand if scripted else ask("Brand on Quality Order  "))
        if ui.preview.transfer:
            say("STOP  " + ui.preview.transfer, file=report_to or sys.stdout)
            return 4
        level = defaults.recording if scripted else ask("Recording  [none]  ").strip().lower() or defaults.recording
        if level not in LEVELS:
            raise ValueError("choose " + ", ".join(LEVELS))
        stream = None
        if level != "none":
            path, stream = stack.enter_context(activity_file(folder, ui.number, ui.preview.order.brand,
                                                              drive.model, drive.serial, session_id))
            say("Temporary recording  " + path.name)
        ui.output = Output(defaults.display, sys.stdout, level, stream)
        ui.answer(level)
        if not scripted:
            while True:
                if sys.stdin.isatty():
                    termios.tcflush(sys.stdin.fileno(), termios.TCIFLUSH)
                answer = ask("Start or change  [start / auto / read / write / verify / smart / exit]  ").strip().lower()
                if answer == "start":
                    break
                if answer == "exit":
                    return 0
                if answer in STEPS:
                    try:
                        ui.edit(long_step=answer)
                    except PermissionError as exc:
                        say("Change refused  " + str(exc))
        run(ui, file, not scripted, trial)
        s = ui.session
        state = replay(folder, s.journal_witness, collect=False)
        if not state.verified or state.problem or state.history.review.decision != s.decision():
            raise RuntimeError("inconsistent private review")
        if not scripted:
            while True:
                command = ask("Details, report, reopen, retry METHOD or exit  ").strip().lower()
                if command == "exit":
                    break
                if command == "reopen" or command == "retry" or command.startswith("retry "):
                    if retry(s, command):
                        run(ui, file, True, trial)
                elif command == "report":
                    export_prefix(folder, s.journal_witness, sys.stdout)
                else:
                    show_panel(s, s.clock)
        if not control(s, Command.EXIT):
            raise RuntimeError("session not ready to exit")
        if report_to is not None:
            export_prefix(folder, s.journal_witness, report_to)
        say("Rehearsal closed")
        return 0 if s.decision().grade == "PASS" else 3


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixture", choices=("hdd", "hpe-ssd"), default="hdd",
                        help="Use the ordinary HDD or a synthetic SAS SSD with scratch metadata")
    parser.add_argument("--scripted", choices=STEPS, help="Use a complete fictional order with the selected workload")
    parser.add_argument("--report", action="store_true", help="Emit only the witnessed plain-text report on stdout")
    try:
        options = parser.parse_args()
        choice = options.scripted
        if options.report and not choice:
            parser.error("--report requires --scripted")
        if choice:
            with ExitStack() as resources:
                destination = ScriptedOutput(sys.stdout)
                resources.callback(destination.close)
                if options.report:
                    destination.encoding = "utf-8"
                with redirect_stdout(StringIO() if options.report else destination):
                    code = exercise(choice, report_to=destination if options.report else None,
                                    fixture=options.fixture)
                if destination.stalled or (destination.lost and options.report):
                    warning = ScriptedOutput(sys.stderr)
                    resources.callback(warning.close)
                    if options.report:
                        warning.write("Report incomplete. Output was unavailable.\n")
                        code = 3
                    else:
                        warning.write("Display degraded. Optional output was unavailable.\n")
                sys.exit(code)
        sys.exit(exercise(None, fixture=options.fixture))
    except (OSError, ValueError, RuntimeError, EOFError, KeyboardInterrupt) as exc:
        say("Rehearsal stopped  %s" % exc, file=sys.stderr)
        sys.exit(3)
