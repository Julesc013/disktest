"""Interact with one fictional order. Effects are limited to a new temporary file."""
import argparse
import json
from contextlib import ExitStack, redirect_stdout
from dataclasses import replace
import os
from pathlib import Path
import signal
import sys
from tempfile import TemporaryDirectory
from time import sleep

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    __package__ = "disktest.simulation"

from ..binding import guard, OpenView
from ..echo import field
from ..terminal import ScriptedOutput, ask, say, warn, write_message
from ..disposable import disposable_file
from ..diagnostics import recording
from ..file_provider import FileWorker
from ..supervision import supervised_read, supervised_write
from ..intake import Intake
from ..layout import inspect
from ..model import LayoutObservation, LONG_STEPS
from ..operator_io import LEVELS
from ..workflow import conduct
from ..picker import Drive, Picker
from ..preferences import current, private, Preferences
from ..evidence import new_journal
from .defaults import HDD, ORDER, RULES, DRIVES, DIRECT, FILE_CHECKPOINTS
from .sas_trial import HpeSSD, SasDisk
from ..topology import Block, Topology


class FileOrder:
    """The disposable-file implementation of the same order operations."""
    native = False
    workloads = LONG_STEPS

    def __init__(self, trial, file, layout, prepare_records):
        self.trial, self.file = trial, file
        self.drive, self.layout = trial.drive, layout
        self.prepare_records = prepare_records

    @property
    def recorder(self):
        return self.trial.recorder

    def pin_outputs(self, directories):
        # The target is a dedicated regular file. No block device is selectable.
        pass

    def begin(self, ui):
        if ui.session is None:
            ui.start(ui.preview)
        # Reopening changes the evidence scope. Rebind both the worker
        # and the health stream without carrying over the old receipt.
        self.worker = FileWorker(ui.session, self.file)
        self.trial.attach(ui.session, self.file)
        return ui.session

    def submit(self, ticket, now):
        return self.trial.dispatch(self.worker, ticket, now)

    def transfer(self, ticket, cancelled):
        launch = supervised_read if ticket.action.method in ("read", "readback") else supervised_write
        return launch(self.worker.session, ticket, self.file, cancelled=cancelled)


def exercise(scripted, report_to=None, *, fixture="hdd", short_test=False, tail_sample=False, keep=None,
             display=None, record=None, log_directory=None, keep_native=False, save_report=False, defaults=None,
             keep_state=False):
    defaults = defaults or current()
    with recording(defaults, "scripted" if scripted else "guided", fixture=fixture,
                   workload=scripted or defaults.long_step, short_test=short_test, tail_sample=tail_sample,
                   display=display or defaults.display, record=record or defaults.recording) as trace:
        if keep_state:
            if keep is not None:
                raise ValueError("choose one private evidence destination")
            keep = private(defaults.directory("state"))/trace.identity
        trace.code = _order(trace, scripted, report_to, fixture=fixture, short_test=short_test,
                            tail_sample=tail_sample, keep=keep, display=display, record=record,
                            log_directory=log_directory, keep_native=keep_native,
                            save_report=save_report, defaults=defaults)
    if trace.path and not trace.failed:
        say(field("Diagnostic file", trace.path, "note"))
    return trace.code


def _order(trace, scripted, report_to, *, fixture, short_test, tail_sample, keep, display, record,
           log_directory, keep_native, save_report, defaults):
    say("  DISKTEST   0.9 RC22     OFFLINE   /   Disposable file only", role="heading")
    say("  Fictional identity, health, topology and firmware.", role="note")
    if not trace.failed and not scripted:
        say(field("Private diagnostics", trace.path.parent, "note"))
    with ExitStack() as stack:
        folder = stack.enter_context(TemporaryDirectory())
        def select_drive(inventory):
            from ..workflow import present_drives
            present_drives(inventory, trace)
            if scripted:
                return 1
            default = len(inventory.rows) == 1
            answer = ask("Select drive", hint="1" if default else "").strip()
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
            if keep is not None:
                from ..diagnostic_checkpoint import observe
                stack.enter_context(observe(records))
            say("  SAS %s trial   Aligned temporary file" % ("SSD" if ssd else "HDD"), role="field")
            trial = stack.enter_context(scripted_order(records, select_drive, drive_case))
            ui = trial.intake(long_step=scripted or defaults.long_step, tail_sample=tail_sample,
                              short_self_test=short_test)
            provider = trial
        else:
            session_id = trace.claim_id()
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

            def prepare_records(ui):
                records = evidence_directory()
                ui.journal = stack.enter_context(new_journal(records, segments=4))
                if keep_native:
                    if not keep:
                        raise ValueError("native bodies require retained evidence")
                    from ..sas_record import new_record
                    trial.recorder = stack.enter_context(new_record(records, session_id))
                    trial.recorder.record(None, trial.initial.observations, trial.initial)
                return records

            provider = FileOrder(trial, file, received, prepare_records)
        code = conduct(provider, ui, trace, defaults, scripted=ORDER if scripted else None,
                       display=display, record=record, log_directory=log_directory,
                       report_to=report_to, save_report=save_report, retained=bool(keep),
                       practice=lambda: sleep(0.18))
        if code != 4:
            say("  Rehearsal closed", role="heading")
        return code


def _report_input():
    stream = getattr(sys.stdin, "buffer", None)
    if stream is None:
        raise ValueError("missing report on stdin")
    return stream


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--demo", action="store_true", help="Guide a fictional order on a disposable file")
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
    parser.add_argument("--save-report", action="store_true", help="Save report text. Retain the journal separately with --keep-state or --keep-evidence")
    parser.add_argument("--keep-state", action="store_true", help="Retain scripted evidence in the configured state folder")
    parser.add_argument("--keep-native", action="store_true",
                        help="Save private SAS command replies beside retained evidence")
    verification = parser.add_mutually_exclusive_group()
    verification.add_argument("--recover-diagnostic", metavar="DIRECTORY",
                              help="Print the witnessed report of an interrupted direct SAS write or self-test")
    verification.add_argument("--verify-diagnostic", metavar="DIRECTORY",
                              help="Check that diagnostic report on stdin without restarting any work")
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
        diagnostic = options.recover_diagnostic is not None or options.verify_diagnostic is not None
        if diagnostic or incomplete or options.verify_report is not None:
            if (options.demo or choice or options.save_report or options.keep_state or options.keep_evidence is not None or options.short_test or options.tail_sample
                    or options.report or options.fixture is not None or any(v is not None for v in views.values())):
                parser.error("verification accepts no execution options")
            if diagnostic:
                from ..diagnostic_checkpoint import recover, verify
                try:
                    if options.recover_diagnostic is not None:
                        destination = ScriptedOutput(sys.stdout)
                        try:
                            destination.encoding = "utf-8"
                            recover(options.recover_diagnostic, destination)
                            if destination.lost:
                                raise OSError("report destination unavailable")
                        finally:
                            destination.close()
                    else:
                        verify(options.verify_diagnostic, _report_input())
                        if not write_message(sys.stdout, "Saved report matches the interrupted diagnostic. No authority to resume.\n"):
                            raise OSError("confirmation output unavailable")
                except (OSError, ValueError, RuntimeError, EOFError, KeyboardInterrupt) as exc:
                    warn("Diagnostic recovery failed  %s" % (exc or type(exc).__name__), role="error")
                    sys.exit(3)
                sys.exit(0)
            from ..operator_io import verify_saved_report
            directory = options.verify_incomplete if incomplete else options.verify_report
            try:
                origin = verify_saved_report(directory, _report_input(), incomplete=incomplete)
            except (OSError, ValueError, RuntimeError, EOFError, KeyboardInterrupt) as exc:
                warn("Report verification failed  %s" % (exc or type(exc).__name__), role="error")
                sys.exit(3)
            state = "incomplete" if incomplete else "closed"
            message = "Saved report matches the %s %s journal.\n" % (state, origin)
            sys.exit(0 if write_message(sys.stdout, message) else 3)
        try:
            defaults = current()
        except (ValueError, OSError) as exc:
            warn("Using built-in defaults. Saved settings left unchanged. " + str(exc))
            defaults = Preferences()
        if options.demo and choice:
            parser.error("choose either --demo or --scripted")
        if not (choice or options.demo or options.fixture):
            parser.error("Use sudo disktest for physical selection. A fictional order requires --demo, --fixture or --scripted")
        if options.display is None:
            # A saved quiet mode must never conceal a guided order or its approval.
            options.display = defaults.display if choice or defaults.display != "none" else "normal"
            views["display"] = options.display
        if options.keep_state:
            if options.keep_evidence or not choice or not (options.save_report or options.report):
                parser.error("--keep-state needs a scripted report and no explicit evidence path")
            if options.fixture in DIRECT and not options.keep_native:
                parser.error("retaining a direct order requires --keep-native")
            views["keep_state"] = True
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
                # Report delivery must fail at the write, before the order
                # seals its diagnostic. Optional display can degrade quietly.
                destination = ScriptedOutput(sys.stdout, required=options.report)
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
                if destination.stalled and not options.report:
                    warn("Display degraded. Optional output was unavailable.")
                sys.exit(code)
        if (sys.stdin is None or sys.stdout is None or not sys.stdin.isatty()
                or not sys.stdout.isatty() or options.display == "none"):
            parser.error("guided approval needs a visible terminal. Use --scripted for disposable automation")
        old = signal.signal(signal.SIGINT, signal.default_int_handler)
        try:
            sys.exit(exercise(None, fixture=options.fixture, short_test=options.short_test,
                              tail_sample=options.tail_sample, **views))
        finally:
            signal.signal(signal.SIGINT, old)
    except (OSError, ValueError, RuntimeError, EOFError, KeyboardInterrupt) as exc:
        warn("Rehearsal stopped  %s" % (exc or type(exc).__name__), role="error")
        sys.exit(3)


if __name__ == "__main__":
    sys.exit(main())
