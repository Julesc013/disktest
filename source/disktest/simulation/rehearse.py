"""Interact with one fictional order. Effects are limited to a new temporary file."""
import argparse
import json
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
    __package__ = "disktest.simulation"

from ..binding import guard, OpenView
from ..console import Display, panel, screen_lines, terminal_width
from ..controls import Command
from ..execution import control, run_session
from ..disposable import disposable_file
from ..diagnostics import recording
from ..file_provider import FileWorker
from ..supervision import supervised_read, supervised_write
from ..intake import Intake
from ..layout import inspect
from ..model import LayoutObservation, LONG_STEPS
from ..operator_io import LEVELS, Output, activity_file, edit_order, export_prefix, exposure_lines
from ..records import RevisedWork
from ..picker import Drive, Picker
from ..preferences import current, private, Preferences
from ..procedure import FIRMWARE
from ..evidence import new_journal, replay
from .defaults import HDD, ORDER, RULES, DRIVES, DIRECT
from .sas_trial import HpeSSD, SasDisk
from ..topology import Block, Topology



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
    if terminal_width(sys.stdout) is None or not sys.stdin.isatty():
        return input(prompt)
    fd = sys.stdin.fileno()
    if not termios.tcgetattr(fd)[3] & termios.ICANON:
        raise PermissionError("guided input requires a line-oriented terminal")
    # Read one canonical line without buffering the next prompt's answer.
    # The foreground signal handler owns interrupts even during prompt setup.
    text = "\n".join(screen_lines(sys.stdout, prompt.rstrip(), reserve=2))+"  "
    if prompt and len(text.rsplit("\n", 1)[-1])+10 > (terminal_width(sys.stdout) or 80):
        text = text.rstrip()+"\n> "
    print(text, end="", flush=True)
    raw = os.read(fd, 4096)
    if not raw:
        raise EOFError
    if len(raw) > 512 or not raw.endswith(b"\n"):
        return ""
    return raw[:-1].decode(sys.stdin.encoding or "utf-8", "strict")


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
        if (terminal_width(sys.stdout) or 80) < 25:
            say("Quality Order")
        while True:
            available = max(1, (terminal_width(sys.stdout) or 80)-1)
            label = "Quality Order  " if available >= 24 else ""
            text = (label+value)[-available:]
            print("\r"+text.ljust(min(available, len(label)+9))+"\r"+text, end="", flush=True)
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


def confirmation(prompt):
    if sys.stdin.isatty():
        sys.stdout.flush()
        termios.tcflush(sys.stdin.fileno(), termios.TCIFLUSH)
    return ask(prompt).strip().lower()


def retry(s, command):
    request = command.split()
    available = s.review_options()
    if request == ["retry", "skipped"] and len(available) == 1 and available[0]:
        request = ["retry", available[0]]
    method = request[1] if len(request) == 2 else None
    if (not available or method not in available or
            (request != ["reopen"] if method is None else request != ["retry", method])):
        say("No eligible continuation for that request.",
            "Remaining sample allowance  %d blocks" % s.surface.write_budget)
        return False
    if not control(s, Command.REOPEN, method):
        return False
    try:
        preview = s.preview_reopen()
        show_panel(s, s.clock)
        say(*exposure_lines(RevisedWork.from_plan(preview.plan, s.content_generation)))
        say("Remaining sample allowance  %d blocks   Retry allowance  %d blocks" %
            (s.surface.write_budget, s.surface.retry_budget))
        if method:
            say("Restore skipped method  " + method)
        try:
            answer = confirmation("Approve remaining work  [approve / no]  ")
        except (KeyboardInterrupt, EOFError):
            say("Approval declined. Returning to review.")
            answer = "no"
        if answer == "approve":
            s.approve_reopen(preview)
            return True
    except PermissionError as exc:
        say("Reopen refused  " + str(exc))
    if s.reopening:
        control(s, Command.DECLINE)
    return False


def review_command(s):
    choices = ["Details", "report"] + ["retry "+name if name else "reopen" for name in s.review_options()]
    try:
        return ask(", ".join(choices)+" or exit  ").strip().lower()
    except KeyboardInterrupt:
        return "details"


def run(ui, file, interactive, provider, *, recorder=None):
    display = Display(sys.stdout)
    s = worker = None

    def begin():
        nonlocal s, worker
        if file is None:
            if ui.session is None:
                provider.start(ui, ui.preview)
            return ui.session
        if ui.session is None:
            ui.start(ui.preview)
        s = ui.session
        worker = FileWorker(s, file)
        provider.attach(s, file)
        return s

    def submit(ticket, now):
        if file is None:
            return provider.submit(ticket, now)
        return provider.dispatch(worker, ticket, now)

    def suspend(session):
        if recorder is not None:
            recorder.check()
        # A fixed fictional source cannot rediscover a lost drive or
        # establish a new counter domain. Preserve the settled prefix.
        if session.lost or session.effect_ticket is not None or "native-warning" in session.concerns:
            return True
        if (not interactive and session.stop is None and session._current_post()
                and (session.concerns or session.failures)):
            control(session, Command.END)
        return False

    def transfer(ticket, cancelled):
        if file is None:
            return provider.transfer(ticket, cancelled)
        launch = supervised_read if ticket.action.method in ("read", "readback") else supervised_write
        return launch(s, ticket, file, cancelled=cancelled)

    def repaint(session, now):
        display.repaint(session, now)
        # Provide time to practise an interrupt between indivisible units.
        sleep(0.18)
        display.finish()

    try:
        run_session(begin, submit=submit, transfer=transfer, show=show_panel, prompt=ask,
                    repaint=repaint, interactive=interactive, suspend=suspend, fixed_input=not interactive)
    finally:
        display.finish()


def exercise(scripted, report_to=None, *, fixture="hdd", short_test=False, tail_sample=False, keep=None,
             display=None, record=None, log_directory=None, keep_native=False, save_report=False, defaults=None):
    defaults = defaults or current()
    with recording(defaults, "scripted" if scripted else "guided", fixture=fixture,
                   workload=scripted or defaults.long_step, short_test=short_test, tail_sample=tail_sample,
                   display=display or defaults.display, record=record or defaults.recording) as trace:
        trace.code = _order(trace, scripted, report_to, fixture=fixture, short_test=short_test,
                            tail_sample=tail_sample, keep=keep, display=display, record=record,
                            log_directory=log_directory, keep_native=keep_native,
                            save_report=save_report, defaults=defaults)
    return trace.code


def _order(trace, scripted, report_to, *, fixture, short_test, tail_sample, keep, display, record,
           log_directory, keep_native, save_report, defaults):
    say("OFFLINE   DiskTest 0.9 RC14   Disposable file only")
    say("Fictional identity, health, topology and firmware.")
    if not trace.failed:
        say("Private diagnostics  " + str(trace.path.parent))
    with ExitStack() as stack:
        folder = stack.enter_context(TemporaryDirectory())
        def select_drive(inventory):
            trace.event("picker", candidates=len(inventory.rows))
            say(*inventory.lines())
            return 1 if scripted else int(ask("Select a fictional drive  "))

        def evidence_directory():
            records = folder
            if keep is not None:
                if not scripted or (report_to is None and not save_report):
                    raise ValueError("retention needs an independent scripted report")
                records = Path(keep).absolute()
                records.mkdir(mode=0o700)
                parent = os.open(records.parent, os.O_RDONLY | os.O_DIRECTORY)
                try:
                    os.fsync(parent)
                finally:
                    os.close(parent)
            return records

        if fixture in DIRECT:
            from .direct_fixture import scripted_order
            if keep is not None and not keep_native:
                raise ValueError("keeping a direct order requires its native evidence")
            from .host_fixture import SSD_WORKLOADS
            drive_case = DRIVES[fixture]
            ssd = drive_case["media"] == "ssd"
            if ssd and not drive_case["diagnostics"] and (short_test or (scripted or defaults.long_step) not in SSD_WORKLOADS):
                say("STOP  This SAS SSD trial supports Auto or Read without a short test.",
                    file=report_to or sys.stdout)
                return 4
            records = evidence_directory()
            say("SAS %s trial   Synthetic observations   Aligned temporary file" % ("SSD" if ssd else "HDD"))
            trial = stack.enter_context(scripted_order(records, select_drive, drive_case))
            ui = trial.intake(long_step=scripted or defaults.long_step, tail_sample=tail_sample,
                              short_self_test=short_test)
            file = None
            initial, received = trial.initial, trial.layout
            drive, session_id = trial.drive, trial.recorder.session
        else:
            session_id = secrets.token_hex(16)
            target = replace(HDD, identity="naa.5000000000000001", instance=4, extended_self_test_supported=True,
                             short_self_test_supported=True, model="Fixture", serial="EXAMPLE")
            nodes = (Block((8, 0), 4, target.identity, True), Block((8, 32), 7, "evidence", True))
            view = OpenView(target, (8, 0), "lun-1", None, Topology(nodes, (), (), True), ((8, 32),))
            if fixture == "hpe-ssd":
                view = replace(view, target=replace(view.target, media="ssd", blocks=128))
                say("HPE SSD trial   Simulated path and activity   Real temporary file")
            disk = view.target
            drive = Drive(disk, view.device, "/dev/mock-a", "SAS", "SAS", "Fixture", "EXAMPLE", view.namespace)
            picker = Picker()
            inventory = picker.refresh(view.graph, (drive,))
            index = select_drive(inventory)
            selection = picker.select(inventory, index)
            file = stack.enter_context(disposable_file(disk.blocks*disk.logical))
            view = replace(view, handle=file)
            scratch = fixture == "hpe-ssd"
            trial = HpeSSD(drive, view) if scratch else SasDisk(drive)
            held = stack.enter_context(guard(folder, lambda: trial.current if scratch else view,
                                             reserve=trial.reservation if scratch else None))
            policy = json.loads(RULES)
            policy["profiles"]["hdd"]["allow_firmware_long_step"] = True
            policy["profiles"][disk.media]["allow_sample_pass"] = True
            ui = Intake(json.dumps(policy), allow_writes=True, binding=held,
                        session_id=session_id, scratch=scratch,
                        short_self_test=short_test, tail_sample=tail_sample,
                        transfer_blocks=None if scratch else 4,
                        long_step=scripted or defaults.long_step)
            ui.answer(selection.drive.target)
            received = inspect(file, disk.logical)
            initial = trial.inspect()
            ui.answer(initial, layout=LayoutObservation(disk, received.state))
        trace.event("inspection", session=session_id, media_errors=initial.media_errors,
                    non_medium=initial.non_medium, layout=received.kind)
        say("Initial health  media errors %d   Non-medium events %d   Layout  %s" %
            (initial.media_errors, initial.non_medium, received.kind))
        ui.answer(ORDER.number if scripted else ask_order(defaults.prefix))
        ui.answer(ORDER.brand if scripted else ask("Brand on Quality Order  "))
        if ui.preview.transfer:
            trace.event("transfer", reason=ui.preview.transfer)
            say("STOP  " + ui.preview.transfer, file=report_to or sys.stdout)
            return 4
        if file is not None:
            records = evidence_directory()
            journal = stack.enter_context(new_journal(records, segments=4))
            if keep_native:
                if not keep:
                    raise ValueError("native bodies require retained evidence")
                from ..sas_record import new_record
                trial.recorder = stack.enter_context(new_record(records, session_id))
                trial.recorder.record(None, trial.initial.observations, trial.initial)
            ui.journal = journal
        level = record
        if level is None:
            level = defaults.recording if scripted else ask("Recording  [%s]  " % defaults.recording).strip().lower() or defaults.recording
        if level not in LEVELS:
            raise ValueError("choose " + ", ".join(LEVELS))
        stream = None
        if level != "none":
            if not log_directory:
                log_directory = private(defaults.directory("debug" if level=="debug" else "log"))
            path, stream = stack.enter_context(activity_file(log_directory, ui.number,
                                                              ui.preview.order.brand, drive.model,
                                                              drive.serial, session_id))
            say("Recording  " + str(path))
        trace.event("recording", level=level)
        ui.output = Output(display or defaults.display, sys.stdout, level, stream, trace=trace)
        ui.answer(level)
        if not scripted:
            choices = trial.owner.station.profile.workloads if file is None else LONG_STEPS
            while True:
                if "screen" in ui.output.lost or ui.output.sinks[0][1] == "none":
                    raise PermissionError("cannot approve an incomplete or hidden preview")
                answer = confirmation("Start or change  [start / " + " / ".join(choices) + " / exit]  ")
                if answer == "start":
                    break
                if answer == "exit":
                    trace.event("cancelled", stage="preview")
                    return 0
                if answer in choices:
                    try:
                        ui.edit(long_step=answer)
                    except PermissionError as exc:
                        trace.event("change-refused", reason=str(exc))
                        say("Change refused  " + str(exc))
        run(ui, file, not scripted, trial, recorder=trial.recorder)
        s = ui.session
        def incomplete():
            state = replay(records, s.journal_witness, collect=False)
            if not state.verified or state.problem:
                raise RuntimeError("unverified private review")
            history, ticket = state.history, s.effect_ticket
            if ticket is not None:
                expected = tuple(n*s.plan.target.logical for n in (ticket.action.span or s.surface.whole))
                if (not history.unresolved or history.conflict or history.outstanding
                        or history.last is None or history.last.ticket != ticket.sequence
                        or history.last.method != ticket.action.method or history.last.span != expected
                        or history.last.session != s.session_id or s.decision().grade == "PASS"
                        or s.decision().failures != history.confirmed_failures):
                    raise RuntimeError("missing unresolved operation evidence")
            elif not history.review or history.review.decision != s.decision():
                raise RuntimeError("inconsistent private review")
            if s.lost:
                reason = "Drive identity or exclusive use unconfirmed"
            elif ticket is not None:
                reason = "Operation outcome unconfirmed"
            elif "native-warning" in s.concerns:
                reason = "Health readings cannot be compared"
            else:
                return False
            trace.event("incomplete", reason=reason)
            say(reason + ". " + (s.decision().grade or "No grade") + ". The session remains incomplete.")
            if ticket is not None:
                if history.last.method in FIRMWARE:
                    say("Firmware activity is unresolved. No further operations are authorised.")
                else:
                    say("Outstanding effect  #%d  %s  bytes [%d, %d)" % (
                        history.last.ticket, history.last.method, *history.last.span))
                    say("Inspect possible changes before further operations.")
            if report_to is not None:
                export_prefix(records, s.journal_witness, report_to, native=trial.recorder)
            return True

        if incomplete():
            return 3
        if not scripted:
            while True:
                command = review_command(s)
                if command == "exit":
                    break
                if command == "reopen" or command == "retry" or command.startswith("retry "):
                    if retry(s, command):
                        run(ui, file, True, trial, recorder=trial.recorder)
                        if incomplete():
                            return 3
                elif command == "report":
                    export_prefix(records, s.journal_witness, sys.stdout, native=trial.recorder)
                else:
                    show_panel(s, s.clock)
        if not control(s, Command.EXIT):
            raise RuntimeError("session not ready to exit")
        if report_to is not None:
            export_prefix(records, s.journal_witness, report_to, native=trial.recorder)
        if save_report:
            directory = private(defaults.directory("report"))
            with activity_file(directory, ui.number, ui.preview.order.brand, drive.model,
                               drive.serial, session_id, report=True) as (path, stream):
                export_prefix(records, s.journal_witness, stream, native=trial.recorder)
            trace.event("saved-report")
            say("Saved report  " + str(path))
            if keep:
                say("Private evidence  " + str(records))
        if "recording" in ui.output.lost and (report_to or display == "none" or "screen" in ui.output.lost):
            say("Recording incomplete. Check the private evidence.", file=sys.stderr)
        say("Rehearsal closed")
        return 0 if s.decision().grade == "PASS" else 3


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--display", choices=LEVELS, help="Operator screen level")
    parser.add_argument("--record", choices=LEVELS, help="Separate operator file level")
    parser.add_argument("--log-directory", help="Existing private directory for new operator logs")
    parser.add_argument("--fixture", choices=("hdd", "hpe-ssd")+DIRECT,
                        help="Fictional HDD, SSD with scratch metadata or aligned SAS file with synthetic firmware")
    parser.add_argument("--scripted", choices=LONG_STEPS, help="Use a complete fictional order with the selected workload")
    parser.add_argument("--short-test", action="store_true", help="Add a separate synthetic short test")
    parser.add_argument("--tail-sample", action="store_true", help="Request a funded opposite-end comparison")
    parser.add_argument("--keep-evidence", metavar="NEW_DIRECTORY",
                        help="Keep this scripted trial's private journal for independent report comparison")
    parser.add_argument("--save-report", action="store_true", help="Save a report in the configured private folder")
    parser.add_argument("--keep-state", action="store_true", help="Retain scripted evidence in the configured state folder")
    parser.add_argument("--keep-native", action="store_true",
                        help="Save private SAS command replies beside retained evidence")
    verification = parser.add_mutually_exclusive_group()
    verification.add_argument("--verify-incomplete", metavar="DIRECTORY",
                              help="Check an incomplete report on stdin without resuming work")
    verification.add_argument("--verify-report", metavar="DIRECTORY",
                        help="Read a saved report on stdin and compare it with a closed journal only")
    parser.add_argument("--report", action="store_true", help="Emit only the witnessed plain-text report on stdout")
    try:
        options = parser.parse_args(argv)
        choice = options.scripted
        if options.keep_native and not (options.keep_evidence or options.keep_state):
            parser.error("--keep-native requires --keep-evidence or --keep-state")
        views = dict(display=options.display, record=options.record, log_directory=options.log_directory)
        if options.log_directory and options.record in (None, "none"):
            parser.error("--log-directory requires --record LEVEL")
        if options.log_directory == "":
            parser.error("empty log directory")
        incomplete = options.verify_incomplete is not None
        if incomplete or options.verify_report is not None:
            if (choice or options.save_report or options.keep_state or options.keep_evidence is not None or options.short_test or options.tail_sample
                    or options.report or options.fixture is not None or any(v is not None for v in views.values())):
                parser.error("verification accepts no execution options")
            from ..operator_io import verify_saved_report
            directory = options.verify_incomplete if incomplete else options.verify_report
            verify_saved_report(directory, sys.stdin.buffer, incomplete=incomplete)
            print("Saved report matches the incomplete offline journal." if incomplete else
                  "Saved report matches the closed offline journal.")
            sys.exit(0)
        try:
            defaults = current()
        except (ValueError, OSError) as exc:
            say("Using built-in defaults. Saved settings left unchanged. " + str(exc), file=sys.stderr)
            defaults = Preferences()
        if options.display is None:
            # A saved quiet mode must never conceal a guided order or its approval.
            options.display = defaults.display if choice or defaults.display != "none" else "normal"
            views["display"] = options.display
        if options.keep_state:
            if options.keep_evidence or not choice or not (options.save_report or options.report):
                parser.error("--keep-state needs a scripted report and no explicit evidence path")
            if options.fixture in DIRECT and not options.keep_native:
                parser.error("retaining a direct order requires --keep-native")
            options.keep_evidence = private(defaults.directory("state"))/secrets.token_hex(16)
        views.update(defaults=defaults, save_report=options.save_report)
        options.fixture = options.fixture or "hdd"
        if options.fixture in DIRECT and options.keep_evidence is not None and not options.keep_native:
            parser.error("retaining a direct order requires --keep-native")
        if options.keep_evidence is not None and not (options.report or options.save_report):
            parser.error("--keep-evidence requires --scripted and --report")
        if options.report and not choice:
            parser.error("--report requires --scripted")
        if choice:
            with ExitStack() as resources:
                destination = ScriptedOutput(sys.stdout)
                resources.callback(destination.close)
                if options.report:
                    destination.encoding = "utf-8"
                silent = options.report or options.display == "none"
                sink = resources.enter_context(open(os.devnull, "w", encoding="utf-8")) if silent else destination
                with redirect_stdout(sink):
                    code = exercise(choice, report_to=destination if options.report else None,
                                    fixture=options.fixture, short_test=options.short_test,
                                    tail_sample=options.tail_sample, keep=options.keep_evidence,
                                    keep_native=options.keep_native, **views)
                if destination.stalled or (destination.lost and options.report):
                    warning = ScriptedOutput(sys.stderr)
                    resources.callback(warning.close)
                    if options.report:
                        warning.write("Report incomplete. Output was unavailable.\n")
                        code = 3
                    else:
                        warning.write("Display degraded. Optional output was unavailable.\n")
                sys.exit(code)
        if not sys.stdin.isatty() or not sys.stdout.isatty() or options.display == "none":
            parser.error("guided approval needs a visible terminal. Use --scripted for disposable automation")
        old = signal.signal(signal.SIGINT, signal.default_int_handler)
        try:
            sys.exit(exercise(None, fixture=options.fixture, short_test=options.short_test,
                              tail_sample=options.tail_sample, **views))
        finally:
            signal.signal(signal.SIGINT, old)
    except (OSError, ValueError, RuntimeError, EOFError, KeyboardInterrupt) as exc:
        say("Rehearsal stopped  %s" % exc, file=sys.stderr)
        sys.exit(3)


if __name__ == "__main__":
    sys.exit(main())
