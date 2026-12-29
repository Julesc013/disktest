"""One inspected order, foreground approval, execution, review and export."""
from contextlib import ExitStack
from dataclasses import asdict
import os
import sys
import termios

from .console import Display
from .controls import Command
from .echo import field
from .execution import control, run_session
from .locations import open_output
from .menu import choose, change
from .operator_io import LEVELS, Output, activity_file, export_prefix
from .records import RevisedWork
from .report import DestinationError, exposure_lines, verified_review
from .terminal import ask, ask_order, brand_response, edit_text, say, show_panel, review_input, warn


def record_drives(inventory, trace):
    trace.event("picker", candidates=len(inventory.rows), excluded=inventory.excluded,
                drives=[asdict(row.drive) for row in inventory.rows])


def present_drives(inventory, trace):
    record_drives(inventory, trace)
    say("", "  Drive selection", role="heading")
    if inventory.rows:
        say(*("  "+line for line in inventory.lines()), role="field")
    else:
        say("  No drives available for testing", role="warning")


def require_terminal():
    if (sys.stdin is None or sys.stdout is None or not sys.stdin.isatty() or not sys.stdout.isatty()
            or not os.path.samestat(os.fstat(sys.stdin.fileno()), os.fstat(sys.stdout.fileno()))
            or os.tcgetpgrp(sys.stdin.fileno()) != os.getpgrp()):
        raise PermissionError("native orders require one visible foreground terminal")


def confirmation(prompt, **options):
    if sys.stdin.isatty():
        sys.stdout.flush()
        termios.tcflush(sys.stdin.fileno(), termios.TCIFLUSH)
    return ask(prompt, **options).strip().lower()


def offered_workload(mode, allowed, trace, reason=None):
    """Never replace an unavailable choice without a separate operator answer."""
    if mode in allowed:
        return mode
    reason = reason or (mode+" on this route")
    say(field("Unavailable", reason, "warning"))
    choice = choose("Use instead", allowed + ("exit",), "exit", stay=False) if allowed else "exit"
    trace.event("workload-choice", saved=mode, reason=reason, selected=choice, available=allowed)
    return choice


def review_order(ui, workloads, settings, reserve, reports, logs):
    rows = [("long_step", "Workload", workloads), ("tail_sample", "Tail sample", (False, True))]
    if ui.target.short_self_test_supported:
        rows.append(("short_self_test", "Short SMART", (False, True)))
    if ui.target.extended_self_test_supported:
        rows.append(("extended_self_test", "Extended SMART", (False, True)))
    if ui.target.discard_supported:
        rows.append(("discard", "Discard", (False, True)))
    rows.extend((("display", "Display", LEVELS[1:]), ("recording", "Save log", LEVELS),
                 ("report", "Report", (False, True))))
    title = "Test plan"
    first = True
    while True:
        missing = reserve(settings)
        if first:
            # Even an incomplete output set must be pinned before the first witness.
            ui.answer("none")
            first = False
        summary = "Display  %s   Save log  %s   Report  %s" % (
            settings["display"], settings["recording"], "on" if settings["report"] else "off")
        output = [field("Output", summary)]
        if (ui.preview.retry_sample_mismatch and ui.preview.write_limit_blocks >
                sum(end-start for start,end in ui.preview.procedure.samples)):
            output.append(field("Sample retry", "One changed sample may be rewritten and checked again", "warning"))
        if ui.preview.retry_verify_mismatch and ui.preview.retry_write_blocks:
            output.append(field("Verify retry", "One changed block may be rewritten and checked again", "warning"))
        if settings["recording"] != "none":
            output.append(field("Log folder", logs, "note"))
        if settings["report"]:
            output.append(field("Report folder", reports, "note"))
        if missing:
            label, path = ("Save log", logs) if missing == "log" else ("Report", reports)
            say(field(label, "Cannot open %s. Fix the folder and retry, or change the plan." % path, "warning"))
            answer = choose("Output unavailable", ("change", "retry", "exit"), "exit", stay=False)
        else:
            answer = ui.output.review(output, choose, title=title)
        title = "Current plan"
        if answer in ("yes", "exit"):
            return answer == "yes"
        if answer != "change":
            continue
        def validate(delta):
            candidates = {k: v for k, v in delta.items() if k not in settings}
            if candidates:
                try:
                    ui.propose(**candidates)
                except PermissionError as exc:
                    ui.output.trace.event("change-refused", reason=str(exc))
                    raise

        current = dict(asdict(ui.preview.order), **settings)
        labels = {key: label for key, label, _ in rows}

        def note(status, values, reason=""):
            ui.output.choice(status, {labels[k]: v for k, v in values.items()}, reason)

        try:
            changes = change(rows, current, validate=validate, note=note)
        except KeyboardInterrupt:
            note("Cancelled", {})
            say("Draft cancelled. The plan is unchanged.")
            continue
        procedure = {key: value for key, value in changes.items() if key not in settings}
        if procedure:
            try:
                ui.edit(**procedure)
                title = "Revised plan"
            except PermissionError as exc:
                ui.output.trace.event("change-refused", reason=str(exc))
                note("Refused", {k: (current[k], v) for k, v in changes.items()}, str(exc))
                say(field("Change refused", str(exc), "warning"))
                continue
        settings.update((key, value) for key, value in changes.items() if key in settings)
        ui.output.set_display(settings["display"])
        if changes:
            note("Applied", {k: (current[k], v) for k, v in changes.items()})


def retry(s, command, *, channel=None):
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
            if channel is None:
                answer = confirmation("Approve remaining", hint="approve | no")
            else:
                answer = channel.read(confirmation,"Approve remaining",hint="approve | no")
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
        if sys.stdin.isatty() and sys.stdout.isatty():
            options = tuple(label.lower() for label in choices) + ("exit",)
            aliases = {"p": "report", "x": "exit"}
            retries = [v for v in options if v.startswith("retry ")]
            if len(retries) == 1 and "reopen" not in options:
                aliases["retry skipped"] = retries[0]
            return choose("Review action", options, "details", stay=False, aliases=aliases)
        answer = ask("Review action", hint=" | ".join(choices+["Exit"]), transient=True).strip().lower()
        return {"d": "details", "p": "report", "x": "exit", "": "details"}.get(answer, answer)
    except KeyboardInterrupt:
        return "details"
    except EOFError:
        # Only reached after verified settlement. Preserve requested exports
        # exactly as for Exit, without answering any approval prompt.
        return "exit"


def run(ui, interactive, provider, *, practice=None):
    display = Display(sys.stdout)

    def begin():
        return provider.begin(ui)

    def suspend(session):
        if provider.recorder is not None:
            provider.recorder.check()
        # Keep unresolved effects and broken custody out of the next turn.
        # Only a fixed input can exhaust the supply of new observations.
        if session.lost or session.effect_ticket is not None or "native-warning" in session.concerns:
            return True
        if (not interactive and session.stop is None and session._current_post()
                and (session.concerns or session.failures)
                and session.choose(session.clock).method != "review"):
            control(session, Command.END)
        return False

    def repaint(session, now):
        display.repaint(session, now)
        if practice is not None:
            practice()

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
        return run_session(begin, submit=provider.submit, transfer=provider.transfer, show=show, prompt=navigation,
                    repaint=repaint, pulse=display.pulse, interactive=interactive, suspend=suspend,
                    fixed_input=not interactive, settled=settled, notice=warn)
    finally:
        display.finish()
        if output is not None:
            output.before_screen = None


def conduct(provider, ui, trace, defaults, *, scripted=None, display=None, record=None,
            log_directory=None, report_to=None, save_report=False, retained=True, practice=None, files=None):
    """Enter only at the inspection boundary. The caller retains ownership until return."""
    if ui.prompt != "quality-order" or ui.session is not None:
        raise PermissionError("need a fresh inspection")
    if files is not None and (not provider.native or log_directory is not None):
        raise PermissionError("operator files require the held foreground order")
    if provider.native:
        if scripted is not None or practice is not None or report_to is not None:
            raise PermissionError("native orders require foreground approval")
        if display == "none":
            raise PermissionError("native orders require a visible display")
        require_terminal()
    if not scripted and display is None and defaults.display == "none":
        display = "normal"
    drive, initial, session_id = provider.drive, ui.initial, ui.session_id
    with ExitStack() as stack:
        trace.event("inspection", session=session_id, drive=asdict(drive), health=asdict(initial),
                    non_medium=initial.non_medium, layout=provider.layout.kind)
        if initial.media_errors:
            say("  Initial health  media errors %d   Non-medium %d   Layout %s" %
                (initial.media_errors, initial.non_medium, provider.layout.kind), role="warning")
        elif not scripted:
            say(field("Health", "Media errors %d   Non-medium %d   Layout %s" %
                      (initial.media_errors, initial.non_medium, provider.layout.kind)))
        if scripted:
            ui.answer(scripted.number)
            ui.answer(scripted.brand)
        else:
            empty = defaults.order_empty
            if empty == "blank" and not ui.optional_reference:
                empty = "required"
            ui.answer(ask_order(defaults.prefix, mode=defaults.order_format, empty=empty))
            suggested = ui.suggested_brand
            def accept_brand(value, touched):
                return brand_response(value, touched, suggested, defaults.brand_empty)

            if sys.stdin.isatty() and sys.stdout.isatty():
                initial = suggested if defaults.brand_prefill == "inventory" else None
                ui.answer(edit_text("Brand on order", initial or "", suggest=True, accept=accept_brand))
            else:
                value = ask("Brand on order", hint=suggested or "")
                ui.answer(accept_brand(value, bool(value)))
        if ui.preview.transfer:
            alternatives = () if scripted else ui.available_workloads(provider.workloads)
            if not alternatives:
                trace.event("transfer", reason=ui.preview.transfer)
                say("STOP  " + ui.preview.transfer, file=report_to or sys.stdout, role="error")
                return 4
            choice = offered_workload(ui.preview.order.long_step, alternatives, trace, ui.preview.transfer)
            if choice == "exit":
                trace.event("cancelled", stage="workload")
                return 0
            ui.select_alternative(choice, provider.workloads)
        records = provider.prepare_records(ui)
        level = defaults.recording if record is None else record
        if level not in LEVELS:
            raise ValueError("choose " + ", ".join(LEVELS))
        reports = defaults.directory("report")
        logs = log_directory or defaults.directory("log")
        pins = {}
        directories = [] if trace.directory_fd is None else [trace.directory_fd]
        settings = {"display": display or defaults.display, "recording": level, "report": save_report}

        pinned = None

        def pin(role, directory, *, create=False):
            if files:
                return files.pin(role)
            # A scripted report also has stdout. Retain the same identity
            # checks and account for a failed file copy at delivery.
            return open_output(directory,create=create,require_write=not (scripted and role=="report"))

        def output(role):
            parts = (ui.number,ui.preview.order.brand,drive.target.model or drive.model,drive.serial,session_id)
            if files:
                return files.open(role,*parts)
            report = role == "report"
            return activity_file(reports if report else logs,*parts,report=report,directory_fd=pins[role])

        def reserve(selection):
            nonlocal pinned
            missing = None
            for key, active, folder_path, create in (
                    ("log", selection["recording"] != "none", logs, log_directory is None),
                    ("report", selection["report"], reports, True)):
                if active and key not in pins:
                    try:
                        fd = pin(key,folder_path,create=create)
                    except OSError as exc:
                        # Only an acknowledged denial leaves the child channel usable.
                        from .operator_files import OutputUnavailable
                        if scripted or (files and not isinstance(exc, OutputUnavailable)):
                            raise
                        trace.event("output-unavailable", output=key, reason=str(exc))
                        missing = key
                        break
                    stack.callback(os.close, fd)
                    directories.append(fd)
                    pins[key] = fd
            if pinned != len(directories):
                provider.pin_outputs(directories)
                pinned = len(directories)
            return missing

        if scripted:
            reserve(settings)
        else:
            ui.output = Output(settings["display"], sys.stdout, "none", None, trace=trace)
            choices = ui.available_workloads(provider.workloads)
            ui.output.draft = []
            if not review_order(ui, choices, settings, reserve, reports, logs):
                trace.event("cancelled", stage="preview")
                return 0
            ui.output.draft = None
            display, level, save_report = settings["display"], settings["recording"], settings["report"]
        for key, path in (("log", logs), ("report", reports)):
            if key in pins:
                current_fd = pin(key,path)
                try:
                    if not os.path.samestat(os.fstat(current_fd), os.fstat(pins[key])):
                        raise PermissionError("output path changed since preview")
                finally:
                    os.close(current_fd)
        def unavailable(event, message, exc):
            trace.event(event, reason=str(exc))
            warn(message)

        stream = None
        if level != "none":
            recording = ExitStack()
            path, stream = recording.enter_context(output("log"))

            @stack.callback
            def finish_recording():
                try:
                    recording.close()
                except OSError as exc:
                    unavailable("recording-unavailable","Log incomplete. Check private evidence.",exc)

            say(field("Saved log", path, "note"))
        trace.event("recording", level=level)
        if scripted:
            ui.output = Output(display or defaults.display, sys.stdout, level, stream, trace=trace)
            say("")
            ui.answer(level)
        elif level != "none":
            ui.output.attach_recording(level, stream, ui.journal.history.preview)
            ui.level = level
        channel = None if scripted else stack.enter_context(review_input())
        connected = run(ui, not scripted, provider, practice=practice)
        s = ui.session
        reason, pending = verified_review(records, s)
        while not scripted and connected is not False and not reason:
            command = channel.read(review_command,s)
            if channel.ended:
                connected,command = False,"exit"
                trace.event("terminal-lost",stage="review")
            # The operator may have been away for hours. Never redisplay or
            # export a provisional assessment for an attachment since lost.
            if not s.review_binding(s.clock):
                reason, pending = verified_review(records, s)
                break
            if command == "exit":
                break
            if command == "reopen" or command == "retry" or command.startswith("retry "):
                resumed = retry(s, command, channel=channel)
                if resumed:
                    connected = run(ui, True, provider, practice=practice)
                # A rejected continuation can itself record custody loss.
                # Only the latest verified review determines closeout.
                reason, pending = verified_review(records, s)
                if not resumed and not reason:
                    ui.output.finish(s)
            elif command == "report":
                try:
                    export_prefix(records, s.journal_witness, sys.stdout, native=provider.recorder)
                except DestinationError:
                    connected = False
                    trace.event("terminal-lost",stage="report")
            else:
                show_panel(s, s.clock)
        if not reason:
            if not control(s, Command.EXIT) and not s.lost:
                raise RuntimeError("session not ready to exit")
            # Committing Exit can itself supersede a grade after replay.
            reason, pending = verified_review(records, s)
        if reason:
            trace.event("incomplete", reason=reason)
            ui.output.incomplete(s, reason, pending)
        delivered = True
        if report_to is not None:
            try:
                export_prefix(records, s.journal_witness, report_to, native=provider.recorder)
            except DestinationError as exc:
                # The independently requested file can still be delivered.
                delivered = False
                unavailable("report-unavailable", "Report incomplete. Output was unavailable.", exc)
        if save_report:
            try:
                with output("report") as (path, stream):
                    try:
                        export_prefix(records, s.journal_witness, stream, native=provider.recorder)
                    except DestinationError:
                        raise
                    except OSError as exc:
                        raise RuntimeError("private report projection unavailable") from exc
            except OSError as exc:
                delivered = False
                message = "Report unavailable. Check private evidence."
                if scripted or not retained:
                    message = ("Report unavailable. Private evidence  %s" % records if retained else
                               "Report unavailable. The rehearsal journal expires at exit.")
                unavailable("report-unavailable", message, exc)
            else:
                trace.event("saved-report")
                if connected is not False and not (channel and channel.ended):
                    try:
                        say(field("Saved report", path, "note"))
                        if retained:
                            say(field("Private evidence", records, "note"))
                    except (OSError,termios.error):
                        trace.event("terminal-lost",stage="confirmation")
        if "recording" in ui.output.lost and (report_to or display == "none" or "screen" in ui.output.lost):
            warn("Log incomplete. Check the private evidence.")
        if scripted and not delivered:
            return 3
        return 0 if not reason and s.decision().grade == "PASS" else 3
