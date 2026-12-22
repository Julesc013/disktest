"""Interact with one fictional order. Effects are limited to a new temporary file."""
import argparse
import json
from contextlib import ExitStack, redirect_stdout
from dataclasses import asdict, replace
import os
from pathlib import Path
import secrets
import signal
import sys
from tempfile import TemporaryDirectory
import termios
from time import sleep

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    __package__ = "disktest.simulation"

from ..binding import guard, OpenView
from ..console import Display
from ..echo import field
from ..menu import choose, change
from ..terminal import ScriptedOutput, ask, ask_order, say, show_panel
from ..controls import Command
from ..execution import control, run_session
from ..disposable import disposable_file
from ..diagnostics import recording
from ..file_provider import FileWorker
from ..supervision import supervised_read, supervised_write
from ..intake import Intake
from ..layout import inspect
from ..model import LayoutObservation, LONG_STEPS
from ..operator_io import LEVELS, Output, activity_file, export_prefix
from ..report import exposure_lines
from ..records import RevisedWork
from ..picker import Drive, Picker
from ..preferences import current, private, Preferences
from ..procedure import FIRMWARE
from ..evidence import new_journal, replay
from ..locations import open_output
from .defaults import HDD, ORDER, RULES, DRIVES, DIRECT, FILE_CHECKPOINTS
from .sas_trial import HpeSSD, SasDisk
from ..topology import Block, Topology


def confirmation(prompt, **options):
    if sys.stdin.isatty():
        sys.stdout.flush()
        termios.tcflush(sys.stdin.fileno(), termios.TCIFLUSH)
    return ask(prompt, **options).strip().lower()


def review_order(ui, workloads, settings, reserve, reports, logs):
    rows = [("long_step", "Workload", workloads), ("tail_sample", "Tail sample", (False, True))]
    if ui.target.short_self_test_supported:
        rows.append(("short_self_test", "Short SMART", (False, True)))
    if ui.target.extended_self_test_supported:
        rows.append(("extended_self_test", "Extended SMART", (False, True)))
    if ui.target.discard_supported:
        rows.append(("discard", "Discard", (False, True)))
    rows.extend((("display", "Display", LEVELS[1:]), ("recording", "Recording", LEVELS),
                 ("report", "Report", (False, True))))
    while True:
        reserve(settings)
        summary = "Display  %s   Recording  %s   Report  %s" % (
            settings["display"], settings["recording"], "on" if settings["report"] else "off")
        output = [field("Output", summary)]
        if settings["recording"] != "none":
            output.append(field("Log folder", logs, "note"))
        if settings["report"]:
            output.append(field("Report folder", reports, "note"))
        ui.output.publish(output)
        if "screen" in ui.output.lost:
            raise PermissionError("cannot approve an incomplete or hidden preview")
        answer = choose("Start or change")
        if answer in ("yes", "exit"):
            return answer == "yes"
        if answer != "change":
            continue
        changes = change(rows, dict(asdict(ui.preview.order), **settings))
        procedure = {key: value for key, value in changes.items() if key not in settings}
        if procedure:
            try:
                ui.edit(**procedure)
            except PermissionError as exc:
                ui.output.trace.event("change-refused", reason=str(exc))
                say(field("Change refused", str(exc), "warning"))
                continue
        settings.update((key, value) for key, value in changes.items() if key in settings)
        ui.output.set_display(settings["display"])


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
        say("Reopen refused  " + str(exc), role="warning")
    if s.reopening:
        control(s, Command.DECLINE)
    return False


def review_command(s):
    choices = ["Details", "report"] + ["retry "+name if name else "reopen" for name in s.review_options()]
    try:
        answer = ask(", ".join(choices)+" or exit  ", transient=True).strip().lower()
        return {"d": "details", "p": "report", "x": "exit", "": "details"}.get(answer, answer)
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

    def show(session, now):
        display.finish()
        show_panel(session, now)

    def navigation(prompt):
        return ask(prompt, transient=True)

    def settled(session, ticket, now):
        if output is None:
            return
        row = session.journal.history.review
        if (row and row.ticket == ticket.sequence and row.method == ticket.action.method
                and (row.result != "ok" or row.next_action.method != row.method)):
            output.snapshot(session, now, phase=row.method)

    output = getattr(ui, "output", None)
    if output is not None:
        output.before_screen = display.finish
    try:
        run_session(begin, submit=submit, transfer=transfer, show=show, prompt=navigation,
                    repaint=repaint, pulse=display.pulse, interactive=interactive, suspend=suspend,
                    fixed_input=not interactive, settled=settled)
    finally:
        display.finish()
        if output is not None:
            output.before_screen = None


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
    if trace.path and not trace.failed:
        say(field("Diagnostic file", trace.path, "note"))
    return trace.code


def _order(trace, scripted, report_to, *, fixture, short_test, tail_sample, keep, display, record,
           log_directory, keep_native, save_report, defaults):
    say("  DISKTEST   0.9 RC14     OFFLINE   /   Disposable file only", role="heading")
    say("  Fictional identity, health, topology and firmware.", role="note")
    if not trace.failed and not scripted:
        say(field("Private diagnostics", trace.path.parent, "note"))
    with ExitStack() as stack:
        folder = stack.enter_context(TemporaryDirectory())
        def select_drive(inventory):
            trace.event("picker", candidates=len(inventory.rows), excluded=inventory.excluded,
                        drives=[asdict(row.drive) for row in inventory.rows])
            say("", "  Drive selection", role="heading")
            say(*("  "+line for line in inventory.lines()), role="field")
            if scripted:
                return 1
            default = len(inventory.rows) == 1
            answer = ask("Select a fictional drive" + ("  [1]  " if default else "  ")).strip()
            return 1 if default and answer in ("", "0") else int(answer)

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
                trace.event("transfer", reason="unsupported SSD workload")
                say("STOP  This SAS SSD trial supports Auto or Read without a short test.",
                    file=report_to or sys.stdout, role="error")
                return 4
            records = evidence_directory()
            say("  SAS %s trial   Aligned temporary file" % ("SSD" if ssd else "HDD"), role="field")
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
                        transfer_blocks=FILE_CHECKPOINTS[fixture],
                        long_step=scripted or defaults.long_step)
            ui.answer(selection.drive.target)
            received = inspect(file, disk.logical)
            initial = trial.inspect()
            if not keep_native:
                from ..sas_record import batch
                batch(2, session_id, None, trial.initial.observations, trial.initial)
            ui.answer(initial, layout=LayoutObservation(disk, received.state))
        trace.event("inspection", session=session_id, drive=asdict(drive), health=asdict(initial),
                    non_medium=initial.non_medium, layout=received.kind)
        if initial.media_errors:
            say("  Initial health  media errors %d   Non-medium %d   Layout %s" %
                (initial.media_errors, initial.non_medium, received.kind), role="warning")
        elif not scripted:
            say(field("Health", "Media errors %d   Non-medium %d   Layout %s" %
                      (initial.media_errors, initial.non_medium, received.kind)))
        ui.answer(ORDER.number if scripted else ask_order(defaults.prefix, optional=ui.optional_reference))
        if scripted:
            ui.answer(ORDER.brand)
        else:
            suggested = ui.suggested_brand
            hint = "  [%s observed]" % suggested if suggested else ""
            while ui.prompt == "order-brand":
                brand = ask("Brand on Quality Order"+hint+"  ")
                if brand.strip() or (brand == "" and suggested):
                    ui.answer(brand)
                else:
                    say("Brand required", role="warning")
        if ui.preview.transfer:
            trace.event("transfer", reason=ui.preview.transfer)
            say("STOP  " + ui.preview.transfer, file=report_to or sys.stdout, role="error")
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
        level = defaults.recording if record is None else record
        if level not in LEVELS:
            raise ValueError("choose " + ", ".join(LEVELS))
        reports = defaults.directory("report")
        logs = log_directory or defaults.directory("log")
        pins = {}
        directories = [] if trace.directory_fd is None else [trace.directory_fd]
        settings = {"display": display or defaults.display, "recording": level, "report": save_report}

        def reserve(selection):
            before = len(directories)
            for key, active, folder_path, create in (
                    ("log", selection["recording"] != "none", logs, log_directory is None),
                    ("report", selection["report"], reports, True)):
                if active and key not in pins:
                    fd = open_output(folder_path, create=create)
                    stack.callback(os.close, fd)
                    directories.append(fd)
                    pins[key] = fd
            if file is None and (trial.owner.destinations is None or len(directories) != before):
                trial.pin_outputs(directories)

        reserve(settings)
        if not scripted:
            ui.output = Output(settings["display"], sys.stdout, "none", None, trace=trace)
            ui.answer("none")
            choices = trial.owner.station.profile.workloads if file is None else LONG_STEPS
            if not review_order(ui, choices, settings, reserve, reports, logs):
                trace.event("cancelled", stage="preview")
                say("  Rehearsal closed", role="heading")
                return 0
            display, level, save_report = settings["display"], settings["recording"], settings["report"]
        for key, path in (("log", logs), ("report", reports)):
            if key in pins:
                current_fd = open_output(path)
                try:
                    if not os.path.samestat(os.fstat(current_fd), os.fstat(pins[key])):
                        raise PermissionError("output path changed since preview")
                finally:
                    os.close(current_fd)
        stream = None
        if level != "none":
            path, stream = stack.enter_context(activity_file(logs, ui.number,
                                                              ui.preview.order.brand, drive.model,
                                                              drive.serial, session_id, directory_fd=pins["log"]))
            say(field("Recording", path, "note"))
        trace.event("recording", level=level)
        if scripted:
            ui.output = Output(display or defaults.display, sys.stdout, level, stream, trace=trace)
            say("")
            ui.answer(level)
        elif level != "none":
            ui.output.attach_recording(level, stream, ui.journal.history.preview)
            ui.level = level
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
            with activity_file(reports, ui.number, ui.preview.order.brand, drive.model,
                               drive.serial, session_id, report=True, directory_fd=pins["report"]) as (path, stream):
                export_prefix(records, s.journal_witness, stream, native=trial.recorder)
            trace.event("saved-report")
            say(field("Saved report", path, "note"))
            if keep:
                say(field("Private evidence", records, "note"))
        if "recording" in ui.output.lost and (report_to or display == "none" or "screen" in ui.output.lost):
            say("Recording incomplete. Check the private evidence.", file=sys.stderr)
        say("  Rehearsal closed", role="heading")
        return 0 if s.decision().grade == "PASS" else 3


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--display", choices=LEVELS, help="Operator screen level")
    parser.add_argument("--record", choices=LEVELS, help="Separate operator file level")
    parser.add_argument("--log-directory", help="Existing private directory or your home for new operator logs")
    parser.add_argument("--fixture", choices=tuple(FILE_CHECKPOINTS)+DIRECT,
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
        say("Rehearsal stopped  %s" % (exc or type(exc).__name__), file=sys.stderr, role="error")
        sys.exit(3)


if __name__ == "__main__":
    sys.exit(main())
