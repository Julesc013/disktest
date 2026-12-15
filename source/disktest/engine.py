"""Application composition, request handling and invocation lifetime."""
import argparse
import copy
import dataclasses
import datetime
import json
import os
import signal
import sys
from pathlib import Path

from . import journal as journal_store
from . import admission
from . import cli_schema
from . import scenario_catalog
from . import command_runner, completion_actions, surface_work
from . import control_state
from . import disk_health
from . import events as events_module
from . import journal_setup
from . import linux_discovery
from . import log_backing
from . import models
from . import operation_catalog
from . import operator_review
from . import capabilities
from . import plan_model
from . import policy_rules
from . import recovery_control
from . import recording
from . import reporting
from . import requests
from . import result_model
from . import runtime_errors
from . import inventory_entry
from . import settings as settings_module
from . import simulation
from . import terminal_ui
from . import text_formatting
from . import transcript
from . import version as version_module


def finish_qualification_delivery(config, runner, ui):
    execution = getattr(ui, "completed_execution", None)
    if execution is None:
        if config.report_path:
            ui.field("Report delivery", "Not created: no executed procedure assessment is retained", role="warning")
        return
    if config.report_path:
        reporting.save_qualification_report(execution, config.report_path)
    last_saved = ui.report_delivery if (ui.report_delivery or {}).get("status") == "saved" else None
    try:
        usable = sys.stdin.isatty() and os.isatty(sys.stdin.fileno()) and ui.stream.isatty()
    except (AttributeError, OSError, ValueError):
        usable = False
    if (not config.interactive or not usable or getattr(runner, "active", None) is not None or
            getattr(runner, "stop_reason", "") or getattr(runner, "quit_confirmed", False) or ui.output_failed or ui.log_failed):
        return
    requested = getattr(ui, "live_review_done", "")
    if requested == "done":
        return
    if requested == "new":
        return completion_actions.new_test(config)
    actions = [terminal_ui.UIAction("done", "Done", "e"), terminal_ui.UIAction("details", "Details", "d"),
               terminal_ui.UIAction("save", "Save report", "s")]
    actions.append(terminal_ui.UIAction("new", "Start a new test", "n"))
    while True:
        try:
            action, requested = requested or ui.question("Completed run", "done", tuple(item.key for item in actions),
                actions=tuple(actions), aliases={item.mnemonic: item.key for item in actions}, escape_value="done", back_value="done",
                help_text="Done keeps the result. New test returns to drive selection. Details and Save use retained evidence only."), ""
            if action == "new":
                return completion_actions.new_test(config)
            if action == "done":
                return
            if action == "details":
                execution.summary(details=True)
                continue
            ui.field("Target", "%s | %s" % (execution.device.path, execution.device.serial or execution.device.wwn), role="strong")
            ui.text("Save retained assessment and observations. Earlier unrecorded native detail cannot be recreated; the report will disclose it.")
            if last_saved is not None:
                ui.field("Existing report", last_saved["path"] + " | SHA256 " + last_saved["sha256"])
                if ui.question("Save another report copy", "no", ("yes", "no"),
                    help_text="No retains the existing export without writing another file.") != "yes":
                    continue
            suggested = reporting.report_suggestion(config, execution.device, ui.log, runner)
            destination = ui.question("Report destination", suggested, hint="A new private file outside this drive is required. Back returns to the completed result.")
            previous = config._report_preflight
            config._report_preflight = None  # This explicit late destination receives a fresh guard.
            try:
                delivery = reporting.save_qualification_report(execution, journal_setup.operator_export_path(destination), late=True)
                if delivery and delivery.get("status") == "saved":
                    last_saved = delivery
            finally:
                config._report_preflight = previous
        except runtime_errors.Back:
            continue
        except (runtime_errors.Cancelled, KeyboardInterrupt):
            # Native work has ended; ending this optional view cannot change
            # its existing assessment into a newly interrupted procedure.
            return




def offer_session_recovery(config, device, runner, ui, explicit_path=""):
    """Offer only validated settings from a matching session; start a new ledger."""
    log = getattr(ui, "log", None)
    if not explicit_path and (config.yes or not config.interactive):
        return config
    from . import destinations, job_history, saved_settings
    identity = journal_setup.log_operator_identity()
    state_directory = job_history.state_directory(config, identity, runner.simulated)
    directory = (Path(log.path).parent if log is not None and log.active else
                 destinations.resolve_directory("operator_log_dir", config, identity, simulated=runner.simulated))
    try:
        if explicit_path and (explicit_path.endswith(".job.jsonl") or job_history.is_job_id(explicit_path)):
            if job_history.is_job_id(explicit_path):
                selected = state_directory / ("job-" + explicit_path + ".job.jsonl")
            else:
                if ".." in Path(explicit_path).parts:
                    raise runtime_errors.CheckError("Historical job path must not traverse parent directories")
                selected = Path(journal_setup.normalize_log_destination(explicit_path, identity))
            found = {"records": [job_history.recover_history(selected, device, runner, identity)]}
        elif explicit_path:
            found = saved_settings.discover_recovery_records(str(directory), device, runner, explicit_path=explicit_path)
        else:
            found = {"records": [], "warnings": [], "truncated": False}
            for available, discover in (
                (state_directory.is_dir(), lambda: job_history.discover_history(state_directory, device, runner, identity)),
                (config.log_level != "none" and directory.is_dir(), lambda: saved_settings.discover_recovery_records(str(directory), device, runner)),
            ):
                if available:
                    try:
                        suggestions = discover()
                    except (runtime_errors.CheckError, OSError, ValueError) as exc:
                        if getattr(runner, "blocked_reason", "") or ui.output_failed or ui.log_failed:
                            raise
                        found["warnings"].append(str(exc))
                        continue
                    found["records"].extend(suggestions.get("records", []))
                    found["warnings"].extend(suggestions.get("warnings", []))
                    found["truncated"] |= bool(suggestions.get("truncated"))
            found["records"].sort(key=lambda item: item["record"]["updated_unix"], reverse=True)
    except runtime_errors.Cancelled:
        raise
    except (runtime_errors.CheckError, OSError, ValueError) as exc:
        if explicit_path or getattr(runner, "blocked_reason", "") or ui.output_failed or ui.log_failed:
            raise
        ui.text("Saved runs could not be checked: " + str(exc) + ". Continue with the current settings.", role="warning")
        return config
    for warning in found.get("warnings", ()):
        ui.record("Recovery discovery: " + warning + "\n", "debug")
    if found.get("truncated"):
        ui.text("Saved-run search reached its directory limit; --recover PATH can review a specific record.", role="secondary")
    records = found.get("records", [])
    if not records:
        if explicit_path:
            raise runtime_errors.CheckError("No matching recovery record could be read")
        return config
    selected, candidate = None, None
    for item in records:
        try:
            restored = saved_settings.restore_recovery_settings(config, device, item["record"])
        except (runtime_errors.CheckError, ValueError, argparse.ArgumentTypeError) as exc:
            if explicit_path:
                raise
            ui.record("Recovery suggestion not eligible: " + str(exc) + "\n", "debug")
            continue
        selected, candidate = item, restored
        break
    if selected is None:
        ui.text("A previous run has different policy or invalid settings; review the current procedure instead.", role="secondary")
        return config
    record, age = selected["record"], max(0, int(selected["age_seconds"]))
    age_text = "%ss" % age if age < 60 else "%sm" % (age // 60) if age < 3600 else "%.1fh" % (age / 3600.0)
    stage = record["stage"] or (record["stages"][-1]["key"] if record["stages"] else "")
    stage_text = operation_catalog.OPERATION_BY_KEY[stage].title if stage else "before the first stage"
    ui.section("Previous run found")
    ui.field("Same drive", "%s | %s" % (device.model, device.serial or device.wwn), role="strong")
    state_text = "no recorded finish" if record["status"] == "running" else record["status"]
    ui.field("Last saved", "%s ago | %s | %s" % (age_text, state_text, stage_text))
    if record["summary"]["message"]:
        ui.field("Earlier stop", record["summary"]["message"][:240])
    ui.text("Reuse its settings, then review and approve a fresh procedure. Completed stages are not carried over.")
    ui.field("Self-tests", settings_module.self_test_selection(candidate))
    ui.field("Current display / recording", "%s / %s (retained for this invocation)" %
             (config.audit_output, config.log_level) if config.log_setup_done else
             "%s / %s (display retained; recording setup is not yet established)" %
             (config.audit_output, candidate.log_level))
    ui.text("Reusing these settings adopts the recorded self-test choice as a new current request. Requested tests remain required if unavailable or turned off; no earlier choice origin or approval is restored.")
    recovered_semantics = saved_settings.recovery_settings_semantics(record["program_version"])
    if recovered_semantics == "settings-085" and record["program_version"] != version_module.VERSION:
        ui.text("0.8.5 settings migration: new input mode defaults to Auto. "
                "Retries now limit repeated commands, not distinct alternatives. A legacy zero selects Stop.")
    elif record["program_version"] != version_module.VERSION:
        ui.text("DiskTest " + record["program_version"] + " settings migration: retry limits now apply to repeats, not distinct alternatives. A legacy zero selects Stop. "
                "Approval and coverage start fresh.")
    unclosed_mutation = record["status"] == "running" and record["stage"] in operation_catalog.MUTATING_OPERATIONS
    if record["summary"]["mutation_attempted"] or record["summary"]["partial_io_unknown"] or unclosed_mutation:
        ui.text("Earlier changes may be partial. Starting again can overwrite the drive; no rollback or write-offset resume is available.", role="warning")
    ui.record("Recovery suggestion: " + json.dumps({"path": selected["path"], "run_id": record["run_id"],
              "updated_unix": record["updated_unix"], "settings": record["settings"]}, sort_keys=True) + "\n", "debug")
    if ui.question("Reuse these settings for a fresh run", "no", ("yes", "no"),
                   help_text="Yes restores selections only. Current identity, ownership, health, work order and Start approval still apply. No keeps this invocation's settings; neither choice executes a test.") != "yes":
        ui.text("Keeping the current settings for a new procedure.", role="secondary")
        return config
    # This physical-label check was performed in this invocation, against the
    # freshly discovered target. No attestation is imported from the record.
    admission.expect_identity(device, config)
    candidate.audited = config.audited
    candidate.interactive = True
    runner.heartbeat = candidate.heartbeat
    ui.output, ui.color_mode, ui.progress_mode = candidate.audit_output, candidate.color, candidate.progress
    ui.input_mode = candidate.input_mode
    if log is not None:
        log.level = candidate.log_level
    ui.text("Settings restored. Review the newly derived plan and confirm the work order before Start.", role="strong")
    return candidate


def new_target_runtime(config, ui):
    """A distinct target session has fresh worker, probe and observation state."""
    ui.events.simulated_context = bool(config.simulate)
    runner = simulation.SimRunner(config.simulate, ui, config.heartbeat) if config.simulate else command_runner.Runner(ui, config.heartbeat)
    runner.interactive = ui.interactive_control_available()
    probe = simulation.SimProbe(runner, ui) if config.simulate else linux_discovery.Probe(runner, ui)
    probe.exclusive_discovery = not config.simulate and (os.geteuid() == 0 or not config.plan_only and config.command != "inspect")
    ui.target_session_id = os.urandom(16).hex()
    ui.completed_execution = None
    ui.report_delivery = {"status": "not-requested", "path": None, "required": False}
    config._target_session_id = ui.target_session_id
    ui.record("Target session: " + ui.target_session_id + " | no qualification work approved\n", "debug")
    return runner, probe


def change_target_session(config, ui, runner, probe, execution_started=False):
    """Finalize one reviewed target before permitting another target's setup."""
    control_state._raise_if_session_stopped(runner)
    if execution_started or getattr(runner, "active", None) is not None or getattr(runner, "blocked_reason", ""):
        raise runtime_errors.CheckError("Change drive is unavailable while work or worker custody is unresolved")
    previous_log = ui.log
    ui.event('target.closed', {'reason': 'operator selected another drive', 'qualification_started': False})
    log_backing.checkpoint_log(ui)
    if previous_log is not None and previous_log.active:
        # Release the old target while its own epoch and journal still own
        # any resulting evidence. Only a clean close can admit the next log.
        probe.release()
        previous_log.close()
        if not previous_log.closed_cleanly:
            raise runtime_errors.CheckError('Previous target log did not synchronize; no next target is authorized')
        ui.log = journal_store.EvidenceLog(level=config.log_level, history=config.log_history)
        config.log_path, config.log_setup_done = None, False
    else:
        probe.release()
        if previous_log is not None:
            ui.log = journal_store.EvidenceLog(level=config.log_level, history=config.log_history)
            config.log_path, config.log_setup_done = None, False
    ui.events.bind_target('', {'state': 'awaiting fresh selection'})
    ui.text('Previous target closed. The next drive has its own log and review.')
    if config.report_path:
        ui.text("The qualification-report destination is cleared for the new target; choose it again explicitly.")
    config.report_path = None
    config._report_preflight = None
    ui.completed_execution = None
    defaults = models.Config()
    target_fields = ("device", "brand", "job_check", "order_ref", "part_number", "order_reviewed", "part_match",
                     "target_system", "system_match", "full_write_required", "allow_destructive", "yes", "audited",
                     "hotplug_confirmed", "slot", "remove", "exceptions", "accept_optional_smart_gap",
                     "step_overrides", "step_parameters", "approved_plan_digest", "tool_snapshot", "tool_features",
                     "_classification_review")
    for name in target_fields + surface_work.FIELDS + tuple(field.name for field in dataclasses.fields(config) if field.name.startswith("expect_")):
        setattr(config, name, copy.deepcopy(getattr(defaults, name)))
    config._selection_origins = {name: origin for name, origin in config._selection_origins.items()
                                 if not name.startswith("step.") and name not in surface_work.FIELDS}
    config._exception_activation = {}
    config._order_ref_prompted = False
    config._default_log_deferred = False
    config._draft_log_description = None
    config._draft_recording = False
    config.profile, config.interactive = "auto", True
    ui.text("Choose the next physical drive. Identity, current use, work order and Start approval will be checked afresh.")
    next_runner, next_probe = new_target_runtime(config, ui)
    inventory_entry.show_advisory(config, next_runner, ui,
        human_terminal=bool(sys.stdin.isatty() and ui.stream.isatty()))
    return next_runner, next_probe


def review_recording(config, device, probe, ui, runner, *, revisit=False):
    if revisit:
        config._default_log_deferred = False
    while True:
        try:
            journal_setup.configure_logging(config, device, ui, runner, defer_open=config._defer_recording)
            return config
        except runtime_errors.Back:
            config = operator_review.audit_settings(config, device, probe, ui, collect_order=True,
                start_at="order" if config.log_level != "none" else "brand")


def _run_helper(request, args, parser, supplied, ui, record_request, explicit_log_level):
    """Resolve settings and logging for helpers that never open a target or load policy."""
    config = models.Config(command=request.verb, log_path=args.log_path,
        log_level=args.log_level, audit_output=args.audit_output, color=args.color,
        progress=args.progress, input_mode=args.input_mode, log_explicit=True, log_history=args.log_history,
        inventory_mode=args.inventory_mode, inventory_timeout=args.inventory_timeout, inventory_argv=args.inventory_argv,
        preferences_file=args.preferences_file, operator_log_dir=args.operator_log_dir,
        internal_debug_dir=args.internal_debug_dir, recovery_state_dir=args.recovery_state_dir,
        qualification_report_dir=args.qualification_report_dir,
        no_preferences=args.no_preferences or args.config_reset)
    if request.verb == "config":
        for spec in settings_module.SETTING_SPECS:
            if spec.persistent:
                setattr(config, spec.name, getattr(args, spec.name))
    explicit = settings_module.explicit_selection_origins(config, parser, supplied)
    preferences = settings_module.apply_preferences(config, parser, supplied,
        None if request.verb == 'config' else {"audit_output", "log_level", "log_history", "color", "progress", "input_mode", "operator_log_dir", "internal_debug_dir", "recovery_state_dir", "qualification_report_dir"})
    if request.verb == 'config':
        settings_module.resolve_inventory_preference(config, supplied, preferences)
    ui.output, ui.color_mode, ui.progress_mode = (
        config.audit_output, config.color, config.progress)
    ui.freeze_output()
    if control_state.CONTROL_ACTIVE and ui.debug:
        control_state.CONTROL_MAILBOX.pause_allowed = False
    record_request()
    if (preferences.log_choice_required and not args.no_log and
            explicit_log_level is None and args.log_path is None):
        raise runtime_errors.CheckError(preferences.migration_notice)
    config.log_level, config.log_origin = events_module.resolve_log_level(
        version_module.VERSION, request.verb, explicit_level=explicit_log_level,
        explicit_path=args.log_path, saved_level=preferences.get('log_level'), no_log=args.no_log)
    if request.verb == 'config':
        if args.config_validate and not config.preferences_file:
            raise runtime_errors.CheckError("config validate requires --preferences-file PATH")
        settings_module.validate_config(config)
    if ui.log is None:
        ui.log = journal_store.EvidenceLog(level=config.log_level, history=config.log_history)
    runner = command_runner.Runner(ui)
    path_proposals = {}
    if args.config_validate:
        from . import destinations
        identity = journal_setup.log_operator_identity()
        for role in destinations.DIRECTORIES:
            if getattr(config, role):
                directory = destinations.resolve_directory(role, config, identity)
                path_proposals[role] = runner.local_io("Check proposed " + role,
                    lambda directory=directory, role=role: destinations.inspect_directory(
                        directory, identity, durable=(role == "recovery_state_dir")))
    journal_setup.configure_logging(config, None, ui, runner, target_free=True)
    if request.verb == 'job':
        from . import destinations, job_history
        identity = journal_setup.log_operator_identity()
        if len(args.inspect_job) == 32 and all(c in "0123456789abcdef" for c in args.inspect_job):
            selected = destinations.resolve_directory("recovery_state_dir", config, identity) / (
                "job-" + args.inspect_job + ".job.jsonl")
        else:
            if ".." in Path(args.inspect_job).parts:
                raise runtime_errors.CheckError("Job history traversal is not accepted")
            selected = Path(journal_setup.normalize_log_destination(args.inspect_job, identity))
        report = runner.local_io("Inspect historical job state", lambda: job_history.inspect_job(selected, identity))
        ui.event("job.inspection", report, "debug")
        if args.job_json:
            ui.write_document(report)
        elif not ui.debug:
            ui.section("Historical job — no target accessed")
            if report["header"].get("simulated"):
                ui.text("SIMULATION | No real device was tested.", role="strong")
            ui.field("Job", report["job_id"])
            ui.field("State", report["status"])
            ui.field("Verified records", report["records_verified"])
            if report["legacy_descriptor_history"]:
                ui.text("This earlier version recorded command arguments without descriptor lifetimes. "
                        "The saved result is historical only. Recheck the physical target before any work.", role="warning")
            ui.field("Outstanding native intents", len(report["outstanding_commands"]))
            ui.field("Outstanding local intents", len(report["outstanding_local_io"]))
            pending = report["unreconciled_effects"]
            ui.field("Effects without completion proof", len(pending))
            for effect in pending[:8]:
                span = effect["potential_range"]
                detail = "Possible parent bytes [%d, %d)" % tuple(span) if span else "Check actual device state"
                ui.field(effect["step"] or "Before operation", "%s, %s. %s" %
                         (effect["effect"], effect["phase"], detail))
            if pending:
                ui.text("Verify custody and device state before further work. Do not replay an uncertain effect. "
                        "Use --json for all recorded command IDs.")
            decision = report.get("decision")
            if decision:
                ui.field("Saved decision", decision["decision_id"])
                card = decision["card"]
                if card.get("target"):
                    ui.field("Recorded target", card["target"])
                ui.field("Historical result", card.get("result", card["verdict"]))
                if card.get("why"):
                    ui.field("Recorded reason", card["why"])
                if card.get("next_action"):
                    ui.field("Recorded next action", card["next_action"])
            ui.field("Historical coverage records", report["historical_coverage_records"])
            for row in report["historical_coverage"]:
                ui.field("%s / %s" % (row["step"], row["kind"]),
                    "%d earlier accepted; %d last-recorded not invalidated; %d without historical proof (bytes)" %
                    (row["historical_accepted_bytes"], row["last_recorded_current_bytes"], row["unverified_historical_bytes"]))
            ui.text("Complements refer to the exposed capacity, not necessarily the selected sample size. "
                "Last-recorded intervals do not establish current media contents; inspect --json lists bounded exact intervals. "
                "Inspecting grants no permission or runtime credit.")

        return 0
    if request.verb == 'doctor':
        from . import host as host_module
        return host_module.doctor_report(ui, machine=args.doctor_json)
    if request.verb == 'config':
        if args.config_save or args.config_reset:
            from . import profiles
            report = profiles.change_profile(config, preferences, explicit, runner,
                reset=args.config_reset, apply=args.config_apply)
            ui.event("config.profile", report, "debug")
            if args.config_json:
                ui.write_document(report)
            elif not ui.debug:
                ui.field("Profile", report["path"])
                ui.field("Status", report["status"])
                ui.text("Apply only with --apply. Profile settings never grant procedure approval.")
            return 0
        if args.config_template:
            document = settings_module.preference_template(config, preferences, explicit)
            ui.event("config.template", {"document": document, "target_accessed": False,
                "operation_authorization": False})
            ui.write_document(document)
            return 0
        report = settings_module.preference_report(config,
            "validate" if args.config_validate else "show")
        report.update(version=version_module.VERSION, entry=__file__, interpreter=sys.executable,
                      directory_validation=path_proposals)
        ui.event("config.report", report)
        if args.config_json:
            ui.write_document(report)
        elif not ui.debug:
            ui.section("Resolved configuration — no device selected")
            ui.field("Version", version_module.VERSION)
            ui.field("Preferences", config.preferences_file or "Built-in defaults")
            for row in report["settings"]:
                ui.field(row["label"], "%s (%s)" % (row["value"], row["origin"]))
            ui.text("Only settings are validated; no procedure or prior approval is loaded.")
        return 0
    if args.list_steps:
        for spec in operation_catalog.OPERATIONS:
            ui.text("%-12s %-11s %s | parameters: %s" % (spec.key, spec.effect, spec.title, ", ".join(spec.parameters) or "none"))
        return 0
    if not args.list_scenarios:
        parser.error("Choose a supported catalog")
    ui.text('Synthetic fixtures only; none execute real commands or access real devices.')
    for name, meaning in scenario_catalog.SCENARIOS.items():
        ui.text('%-24s %s' % (name, meaning))
    return 0


def _run_main(argv=None, ui=None):
    arguments = list(sys.argv[1:] if argv is None else argv)
    parser = cli_schema.argument_parser()
    removed = {
        "--profile": "There is one procedure. Its steps are derived from the drive; omit --profile.",
        "--context": "Company rules apply on every run. Omit --context; there is no technical/company choice.",
        "--platform": "Use --intended-system only to record a known required test system; ordinary use needs no system selector.",
        "--list-platforms": "Use --list-systems to inspect known required test environments.",
    }
    for argument in arguments:
        option = argument.split("=", 1)[0]
        if option in removed:
            parser.exit(2, "disktest: " + removed[option] + "\nNo device was accessed.\n")
    try:
        request = requests.normalize_request(arguments)
    except requests.RequestError as exc:
        parser.error(str(exc))
    arguments = list(request.arguments)
    args = parser.parse_args(arguments)
    # Establish an explicitly valid transport before preference, policy,
    # permission or control-channel validation. No second UI owns rejections.
    if ui is None:
        ui = terminal_ui.UI(log=journal_store.EvidenceLog())
    ui.output, ui.color_mode, ui.progress_mode = args.audit_output, args.color, args.progress
    ui.input_mode = args.input_mode
    if control_state.CONTROL_ACTIVE and ui.debug:
        control_state.CONTROL_MAILBOX.pause_allowed = False
    machine_document = args.doctor_json or args.config_json or args.config_template or args.job_json
    if request.verb == 'job' and not args.inspect_job.strip():
        parser.error("Use job inspect ID|PATH with a non-empty job identifier or path")
    if args.config_json and request.verb != 'config':
        parser.error("--config-json requires a config helper")
    if machine_document:
        if ui.debug:
            parser.error("--json emits one document; --output debug selects JSONL events. Choose one.")
        ui.use_document_stdout()
    if request.helper and args.device_ref:
        parser.error("Device-free helpers do not accept a target reference")
    supplied = {argument.split('=', 1)[0] for argument in arguments if argument.startswith('--')}

    def record_request():
        ui.event("invocation.request", {"version": version_module.VERSION, "verb": request.verb,
            "arguments": list(request.arguments), "original_arguments": list(sys.argv[1:] if argv is None else argv),
            "display": ui.output, "representation": "document" if machine_document else "jsonl" if ui.debug else "human",
            "platform": sys.platform, "python": sys.version.split()[0]}, "debug")

    explicit_log_level = args.log_level if '--log-level' in supplied else None
    # The systems catalog and policy validator share policy resolution below.
    if request.helper and not (args.list_systems or args.check_policy):
        return _run_helper(request, args, parser, supplied, ui, record_request, explicit_log_level)
    if args.device_ref and args.device:
        parser.error("Use either the positional device or --device, not both")
    values = vars(args).copy()
    values["command"] = request.verb
    values["self_test_origin"] = "invocation" if "--self-test" in supplied else "default"
    values["device"] = values.pop("device_ref") or values["device"]
    for option in ("list_scenarios", "doctor", "doctor_json", "list_steps", "config_show",
                   "config_validate", "config_template", "config_json", "config_save", "config_reset",
                   "config_apply", "job_json", "inspect_job"):
        values.pop(option)
    exception_requests = values.pop("exception_requests")
    recover_path = values.pop("recover_path")
    selections, parameters = values.pop("set_step"), values.pop("step_param")
    values["step_overrides"] = dict(selections)
    values["step_parameters"] = {}
    for key, name, value in parameters:
        values["step_parameters"].setdefault(key, {})[name] = value
    if values["step_overrides"].get("discard") == "on":
        values["discard"] = True
    list_systems = values.pop("list_systems")
    check_policy = values.pop("check_policy")
    no_log = values.pop("no_log")
    config = models.Config(**values)
    settings_module.explicit_selection_origins(config, parser, supplied)
    if config.surface_seconds and "--surface-cycles" not in supplied:
        config.surface_cycles = 0
        settings_module.record_origin(config, "surface_cycles", "derived-invocation")
    if config.step_overrides.get("discard") == "on" and "--discard" not in supplied:
        settings_module.record_origin(config, "discard", "derived-invocation")
    preferences = settings_module.PreferenceSelections()
    try:
        preferences = settings_module.apply_preferences(config, parser, supplied)
    except (runtime_errors.CheckError, OSError, ValueError, argparse.ArgumentTypeError) as exc:
        record_request()
        ui.result("DISKTEST ERROR — Not started — saved preferences need attention", str(exc),
            "Correct the preferences file or use --no-preferences, then review a fresh run. No device command was issued.",
            verdict="DISKTEST ERROR", role="danger")
        return 2
    settings_module.resolve_inventory_preference(config, supplied, preferences)
    ui._destination_config = config
    ui.output = config.audit_output
    record_request()
    config.interactive = config.interactive or request.verb == "wizard" or bool(recover_path) or config.advanced or not arguments or (not config.device and not config.simulate) or (sys.stdin.isatty() and not config.yes and not config.plan_only)
    ui.control_required = config.interactive
    ui.silent_control_stream = sys.stderr if config.interactive or config.step else None
    command_scope = config.command
    if config.simulate:
        command_scope = 'simulation'
    elif list_systems or check_policy:
        command_scope = 'catalog' if list_systems else 'validate'
    config.log_level, config.log_origin = events_module.resolve_log_level(version_module.VERSION, command_scope,
        explicit_level=explicit_log_level, explicit_path=config.log_path,
        saved_level=preferences.get('log_level'), no_log=no_log)
    config.log_explicit = ('--log-level' in supplied or '--no-log' in supplied or
                          '--log' in supplied or 'log_level' in preferences and not preferences.log_choice_required)
    if preferences.log_choice_required and not config.log_explicit:
        if not config.interactive:
            raise runtime_errors.CheckError(preferences.migration_notice)
        config.log_origin = 'legacy preference requires an explicit selection'
    if recover_path:
        config.yes = False  # Explicit recovery always reaches fresh Start review.
    if ui is None:
        raise runtime_errors.CheckError("Internal UI/log context is missing")
    ui.color_mode, ui.output, ui.progress_mode = config.color, config.audit_output, config.progress
    ui.input_mode = config.input_mode
    ui.freeze_output()
    ui.log.level = config.log_level
    if control_state.CONTROL_ACTIVE:
        control_state.CONTROL_MAILBOX.pause_allowed = None if not ui.debug else False
    if ui.debug and (config.interactive or config.control_terminal or config.step):
        if not config.control_terminal or not sys.stdin.isatty():
            raise runtime_errors.CheckError('Interactive debug JSONL requires --control-terminal and terminal stdin; otherwise use a complete noninteractive request')
        if ui.machine_stream.isatty():
            raise runtime_errors.CheckError("Redirect debug stdout to a file or pipe before using the interactive control terminal")
        fd = os.open('/dev/tty', os.O_WRONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
        try:
            # tcgetpgrp on input requires that it is our controlling terminal.
            # /dev/tty is an alias and has a different st_rdev than its PTY slave.
            if os.tcgetpgrp(sys.stdin.fileno()) != os.getpgrp() or os.tcgetpgrp(fd) != os.getpgrp():
                raise runtime_errors.CheckError('The explicit control channel requires foreground controlling-terminal input')
            ui.control_stream = os.fdopen(fd, 'w', encoding='utf-8', buffering=1)
        except BaseException:
            os.close(fd)
            raise
        ui.stream = ui.control_stream
        if control_state.CONTROL_ACTIVE:
            control_state.CONTROL_MAILBOX.pause_allowed = True
    if preferences.migration_notice:
        ui.text(preferences.migration_notice, role='warning')
    original_expected = {f.name: getattr(config, f.name) for f in dataclasses.fields(config) if f.name.startswith("expect_")}
    original_brand = config.brand
    try:
        if config.policy_file:
            config.policy_data, config.policy_digest, config.policy_file = policy_rules.read_policy_file(config.policy_file)
        if list_systems or check_policy:
            config.interactive = False
            journal_setup.configure_logging(config, None, ui, command_runner.Runner(ui), target_free=True)
        if list_systems:
            for pid, entry in policy_rules.platform_catalog(config).items():
                ui.say("%-20s %s | %s" % (pid, "LOCAL IF ELIGIBLE" if pid == "generic-linux" else "MANUAL / INVENTORY", entry["title"]))
            return 0
        if check_policy:
            if not config.policy_file:
                raise runtime_errors.CheckError("--check-policy requires an explicit --policy-file")
            ui.say("POLICY VALID: %s | schema=1 | SHA256=%s" % (config.policy_data["policy_id"], config.policy_digest), "PASS")
            ui.record("Policy snapshot: " + json.dumps(config.policy_data, ensure_ascii=True, sort_keys=True) + "\n", "debug")
            for row in transcript.labelled_rows(config.policy_data, "Policy"):
                ui.text(row)
            ui.say("Validation establishes schema/trust only, not company approval or compatibility. No device was accessed.")
            return 0
        settings_module.validate_config(config)
        if recover_path and not sys.stdin.isatty():
            raise runtime_errors.CheckError("--recover needs an interactive terminal to review the saved settings and approve a fresh procedure")
        if config.policy_file:
            operator_review.announce_policy_snapshot(config, ui)
    except (runtime_errors.CheckError, OSError, ValueError, argparse.ArgumentTypeError) as exc:
        ui.result("DISKTEST ERROR — Not started — configuration needs attention", str(exc),
                  "Correct the reported setting or file, then run DiskTest again. No device command was issued.",
                  verdict="DISKTEST ERROR", role="danger")
        return 2
    ui.section("DISKTEST %s | %s" % (version_module.VERSION, "SIMULATION - no real device access" if config.simulate else "Local Linux workshop"))
    ui.text(datetime.datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S %Z"), role="secondary")
    ui.record("Runtime: Python %s | platform %s | effective uid %s\n" % (sys.version.replace("\n", " "), sys.platform, os.geteuid()), "debug")
    if config.preferences_file:
        ui.record("Preferences SHA256=" + config.preferences_digest + "; path=" + config.preferences_file + "\n", "debug")
    ui.record("Display: %s. Progress: %s. File logging is selected separately.\n" % (config.audit_output, config.progress), "debug")
    runner, probe = new_target_runtime(config, ui)
    if config.simulate:
        ui.text("SYNTHETIC: " + scenario_catalog.SCENARIOS[config.simulate])
        if not config.interactive:
            config.device = config.device or runner.device.path
    execution_started = False
    draft_device = None
    pending_target = None
    config._defer_recording = bool(config.interactive and config.command != "inspect" and not config.plan_only)
    try:
        if not config.simulate and os.geteuid() != 0 and config.command not in ("inspect", "plan") and not config.plan_only:
            # Preserve private evidence and any explicitly requested output;
            # do not start the live wizard or issue advisory/device commands.
            config.interactive = False
            if config.log_explicit:
                journal_setup.configure_logging(config, None, ui, runner, target_free=True)
            else:
                ui._destination_config = config
                journal_setup.configure_internal_logging(ui, runner, target_free=True)
            ui.result("Administrator access required to start", "The live qualification needs a trusted administrator-owned invocation. No disk command was run.",
                      "Use inspect or plan for available read-only diagnostics, or deliberately start the trusted installed command with appropriate privileges.",
                      verdict="NOT STARTED", role="warning", next_command=["sudo", "/usr/local/bin/disktest"] + arguments)
            return 2
        while True:
            try:
                journal_setup.configure_logging(config, None, ui, runner, defer_open=config._defer_recording)
                break
            except runtime_errors.Back:
                # At the first setup question there is no prior target state.
                # A protected No-default quit returns to this same choice.
                if ui.question("Quit this run?", "no", ("yes", "no"), _quit_confirmation=True) == "yes":
                    raise runtime_errors.OperatorQuit("Operator confirmed quit during setup")
        inventory_entry.show_advisory(config, runner, ui, human_terminal=bool(sys.stdin.isatty() and ui.stream.isatty()))
        while True:
            try:
                selected = None
                if pending_target is not None or config.interactive or not config.device:
                    try:
                        if pending_target is not None:
                            reference, selected = pending_target
                            pending_target = None
                        else:
                            reference, selected = operator_review.select_target(config, runner, ui)
                    except runtime_errors.Back:
                        try:
                            if ui.log is not None and ui.log.active:
                                journal_setup.enable_recording(config, draft_device, ui, runner)
                            else:
                                config.log_level = ui.question("Log level", config.log_level, events_module.LOG_LEVELS,
                                    help_text="Back returns to the drive list. Internal Debug remains on.")
                                config.log_explicit, config.log_setup_done = True, False
                                config.log_origin = "interactive choice"
                                if ui.log is None or ui.log.discarded or ui.log.closed:
                                    ui.log = journal_store.EvidenceLog(level=config.log_level, history=config.log_history)
                                else:
                                    ui.log.level = config.log_level
                        except runtime_errors.Back:
                            pass
                        continue
                    reference_path = reference if reference.startswith("/") else "/dev/" + reference
                    if draft_device is not None and (reference_path if runner.simulated else os.path.realpath(reference_path)) != draft_device.path:
                        runner, probe = change_target_session(config, ui, runner, probe, execution_started)
                        draft_device = None
                    config.device = reference
                settings_module.validate_config(config)
                ui.say("Checking identity, sector format, health and whether the drive is in use...")
                recovery_control.recovery_controller(runner, config)
                device = probe.discover(config.device, verbose=True)
                control_state._raise_if_session_stopped(runner)
                operator_review.check_target_selection(device, selected)
                log_backing.verify_selected_log_backing(ui, device, simulated=runner.simulated)
                if draft_device is not None and draft_device.identity() != device.identity():
                    # Same pathname can now refer to different media. Settle
                    # the old review and discard its authority before retry.
                    reference = device.path
                    runner, probe = change_target_session(config, ui, runner, probe, execution_started)
                    draft_device = None
                    config.device = reference
                    continue
                draft_device = device
                config.device = device.path
                operator_review.print_device_card(device, ui)
                if (device.telemetry_limitations or device.recovered_diagnostics) and hasattr(runner, "show_diagnostics"):
                    runner.show_diagnostics()
                    source = getattr(probe, "last_smart", {}).get("_disktest_smart_argv")
                    if isinstance(source, list) and source and all(isinstance(arg, str) for arg in source):
                        ui.text("Verified core evidence from this completed read-only query:")
                        ui.command(source, label="Completed query (captured evidence)")
                admission.expect_identity(device, config)
                if config.command == "inspect":
                    journal_setup.configure_logging(config, device, ui, runner, diagnostic=True)
                    usage, layout = admission.target_facts(device)
                    ui.result("Inspection complete",
                              "Bounded identity, health, current-use and layout observations were collected. No qualification workload was started.",
                              "Review the observations with plan; an active procedure needs a fresh evaluated plan and deliberate approval.",
                              verdict="INSPECTED / NOT QUALIFIED")
                    return 0
                # Every discovered target reaches a reviewable scoped plan.
                # Actual hazards still prohibit dependent operations at their gates.
                if config.interactive:
                    config = operator_review.audit_settings(config, device, probe, ui, collect_order=True)
                settings_module.validate_config(config, device)
                admission.expect_identity(device, config)
                config = review_recording(config, device, probe, ui, runner)
                config = offer_session_recovery(config, device, runner, ui, recover_path)
                recover_path = ""
                displayed_review = None
                offered_exceptions = set()
                while True:
                    capabilities.snapshot_tool_availability(config, device, runner)
                    current_candidates = {item.code: item for item in admission.exception_candidates(device, config)}
                    if config.exceptions:
                        retained = [record for record in config.exceptions if isinstance(record, dict)
                            and record.get("code") in current_candidates and
                            admission.validate_exception(device, config, current_candidates[record["code"]])]
                        if len(retained) != len(config.exceptions):
                            config.exceptions = retained
                            config._exception_activation = {}
                            config.approved_plan_digest = ""
                            config.allow_destructive = False
                            config.job_check = "unknown"
                            ui.text("Previous exception no longer matches this target, evidence or plan. Review and confirm a new scope if needed.", role="warning")
                    if exception_requests:
                        if not config.interactive and not (config.expect_serial or config.expect_id):
                            raise runtime_errors.CheckError("A noninteractive exception requires an explicit --expect-serial or --expect-id")
                        for request in exception_requests:
                            record = admission.grant_exception(device, config, request["code"], request["reference"], request["reason"],
                                                     confirmed_risk=request["acknowledge"], confirmation=request["confirmation"])
                            ui.record("Scoped exception: " + json.dumps(record, sort_keys=True) + "\n", "debug")
                        exception_requests = []
                    policy = plan_model.derive_policy(device, config)
                    plan = plan_model.build_plan(device, config, policy)
                    try:
                        plan_model.validate_surface_selection(config, plan)
                    except runtime_errors.CheckError as exc:
                        ui.field("Surface selection unavailable", str(exc), role="warning")
                        if config.interactive and not config.plan_only:
                            if ui.question("Change surface selection", "no", ("yes", "no")) == "yes":
                                operator_review.surface_options(config, device, ui, "Options")
                                continue
                        ui.result("STOP — Surface selection unavailable", str(exc),
                                  "Choose a permitted action and review the procedure again. No test started.",
                                  verdict="STOP", role="warning")
                        return 2
                    review = (plan_model.plan_fingerprint(device, config, policy, plan),
                              tuple(policy.reasons + policy.limitations + policy.notes),
                              tuple(device.telemetry_limitations))
                    if review != displayed_review or config.plan_only:
                        if policy.profile == "inventory":
                            operator_review.show_blocked(device, config, policy, ui, probe)
                        operator_review.print_plan(device, config, policy, plan, ui, commands=config.plan_only)
                        if policy.profile != "inventory":
                            for note in capabilities.backend_notes(config, device):
                                ui.text("Available alternative: " + note, role="secondary")
                        displayed_review = review
                    else:
                        ui.text("Plan unchanged. Type plan to display it again.", role="secondary")
                    if config.plan_only:
                        ui.say("PLAN ONLY: no test, self-test, metadata change, write, discard or removal was executed.")
                        return 0
                    preview = (operator_review.exception_preview(device, config, policy, plan)
                               if not config.yes and review[0] not in offered_exceptions else None)
                    approval_policy = preview["policy"] if preview else policy
                    if approval_policy.profile != "inventory" and config.job_check != "yes":
                        if config.yes or (not sys.stdin.isatty() and not config.interactive):
                            raise runtime_errors.JobNotReady("Work-order checks are not confirmed. Review --plan-only; use --job-checked only after checking the order, physical part, intended system and required coverage. No test started.")
                        try:
                            if not operator_review.audit_job(config, device, approval_policy, ui):
                                return 2
                        except runtime_errors.Back:
                            if config.log_level != "none" and getattr(config, "_default_log_deferred", False) and not ui.log.active:
                                config = review_recording(config, device, probe, ui, runner, revisit=True)
                            else:
                                config = operator_review.audit_settings(config, device, probe, ui, collect_order=True,
                                    start_at="order" if config.log_level != "none" else "brand")
                            displayed_review = None
                            continue
                    if config.yes:
                        break
                    if not sys.stdin.isatty() and not config.interactive:
                        raise runtime_errors.CheckError("No interactive terminal for plan approval. Inspect --plan-only, then use --yes with all required authorization/identity options.")
                    shown_effect = False
                    while True:
                        shown_config = preview["config"] if preview else config
                        shown_policy = preview["policy"] if preview else policy
                        shown_plan = preview["plan"] if preview else plan
                        approval = "Collect these diagnostics" if policy.profile == "inventory" else "Start this procedure"
                        if preview:
                            approval = "Continue with these changes"
                            operator_review.print_exception_review(device, preview, ui)
                        elif policy.profile != "inventory" and device.telemetry_limitations:
                            approval = "Start with this SMART limitation"
                        if not preview and not shown_effect:
                            ui.field("Target", "%s | %s | %s" % (device.path, device.model, device.serial or device.wwn or "unverified"), role="strong")
                            if any(step.mutation for step in plan):
                                operator_review.print_layout_warning(device, ui, True)
                                ui.text("Erases existing partitions and data on this drive.", role="danger")
                            else:
                                ui.text("This plan does not write host payload or change the drive format.", role="strong")
                        shown_effect = True
                        actions = ("yes", "no", "options", "details", "change", "help", "quit",
                                   "investigate", "exceptions", "commands", "edit", "settings", "plan", "back", "preserve")
                        if preview:
                            actions += ("limited",)
                        can_classify = operator_review.classification_review_available(device, config)
                        if can_classify:
                            actions += ("classify",)
                        visible = ("yes", "no", "options", "details", "change", "help", "quit", "preserve") + (("limited",) if preview else ()) + (("classify",) if can_classify else ())
                        action = ui.question(approval, "no", actions, quit_on_no=True, back_value="back", escape_value="back",
                            actions=ui.panel(approval, visible, "no", "back").actions,
                            aliases={"o": "options", "d": "details", "c": "change", "h": "help", "q": "quit", "change drive": "change", "settings": "options"},
                            help_text="Yes starts the displayed procedure, including any scoped changes above. No asks whether to quit, with No as the initial default. y/n are accepted. "
                            "Options changes the proposal; Preserve data reviews a wholly nonmutating scope; Details shows the plan, commands and observations. Change drive finalizes this target session before a new review. "
                            "Escape returns to the work-order review. Quit opens a protected No-default question. Expert plan/commands/settings/edit/investigate/exceptions words remain available. "
                            "Missing required evidence still prevents PASS.")
                        if action == "no":
                            ui.result("CANCELLED — Not started — you chose to quit",
                                      "No qualification stage executed.",
                                      "Start a new test when ready.", verdict="CANCELLED")
                            return 130
                        if action == "quit":
                            if ui.question("Quit this run?", "no", ("yes", "no"), _quit_confirmation=True,
                                hint="No returns to the pending decision; no work starts.") == "yes":
                                raise runtime_errors.OperatorQuit("Operator confirmed quit before qualification")
                            continue
                        if action == "help":
                            ui.section("Review help")
                            ui.text("Match the Target to the physical label and check the stated changes. Yes approves this exact displayed procedure once. No opens Quit, where No returns here. Options edits the proposal; Details explains its coverage and commands. Change drive closes this target's record before a new review.")
                            ui._refresh_terminal()
                            ui.text(("Arrows/Tab focus; Enter selects. " if ui.keyboard_available else "Type a displayed short label or full word, then Enter. ") +
                                    "Escape returns one visited review level. Missing required evidence never becomes PASS.")
                            continue
                        if action == "change":
                            # The picker is a child of this review. Cancelling
                            # it changes neither the draft nor the authority.
                            try:
                                pending_target = operator_review.select_target(config, runner, ui)
                            except runtime_errors.Back:
                                continue
                            raise runtime_errors.Back()
                        if action == "back":
                            config.job_check = "unknown"
                            config.allow_destructive = False
                            config.approved_plan_digest = ""
                            if approval_policy.profile == "inventory":
                                config = operator_review.audit_settings(config, device, probe, ui, collect_order=True,
                                    start_at="order" if config.log_level != "none" else "brand")
                            displayed_review = None
                            break
                        if action == "details":
                            action = operator_review.details_menu(device, shown_config, shown_policy, shown_plan, ui)
                            if action == "back":
                                continue
                        if action == "commands":
                            operator_review.print_command_detail(device, shown_config, shown_policy, shown_plan, ui)
                            continue
                        if action == "plan":
                            operator_review.print_plan(device, shown_config, shown_policy, shown_plan, ui, proposal=bool(preview))
                            continue
                        if action == "investigate":
                            device = operator_review.investigate_setup(device, config, probe, ui)
                            displayed_review = None
                            break
                        if action == "exceptions":
                            if preview:
                                operator_review.print_exception_review(device, preview, ui)
                                continue
                            if operator_review.exception_preview(device, config, policy, plan):
                                offered_exceptions.discard(review[0])
                                break
                            operator_review.exceptions_menu(device, config, ui)
                            continue
                        if action == "limited":
                            offered_exceptions.add(review[0])
                            ui.text("Keeping the original scope. Review its Start decision below.", role="secondary")
                            break
                        if action == "classify":
                            operator_review.edit_classification(device, config, ui)
                            displayed_review = None
                            break
                        if action == "preserve":
                            operator_review.edit_preservation(device, config, ui)
                            displayed_review = None
                            break
                        if action in ("options", "settings", "edit"):
                            config = operator_review.settings_menu(config, device, ui, runner) if action != "edit" else operator_review.edit_steps(config, device, ui)
                            runner.heartbeat = config.heartbeat
                            break
                        # One deliberate Yes is both the scoped exception and
                        # approval to start this exact proposed procedure.
                        if preview:
                            config = operator_review.accept_exception_preview(device, config, preview, ui, answer=action)
                            policy, plan = preview["policy"], preview["plan"]
                        else:
                            config.allow_destructive = bool(config.audited and any(step.mutation for step in plan))
                            if device.telemetry_limitations and policy.profile != "inventory":
                                config.accept_optional_smart_gap = True
                        break
                    if action not in ("options", "settings", "edit", "investigate", "exceptions", "limited", "preserve", "classify", "back"):
                        break
                config._defer_recording = False
                journal_setup.configure_logging(config, device, ui, runner, force_open=True)
                runner.heartbeat = config.heartbeat
                ui.output = config.audit_output
                if config.report_path:
                    reporting.prepare_report_destination(config, device, runner)
                if not config.simulate and os.geteuid() != 0:
                    ui.result("STOP — Administrator access required to start",
                              "Read-only discovery and plan review are available; the complete protected execution boundary needs administrator access.",
                              "Restart using the administrator-owned installation, verify the same identity and approve the plan again.",
                              role="warning", target="%s | %s" % (device.path, device.serial or device.wwn or "unverified"),
                              next_command=["sudo", "/usr/local/bin/disktest"] + arguments)
                    return 2
                plan_model.approve_plan(device, config, policy, plan)
                ui.text("Approved: the reviewed procedure for this target.", role="strong", minimum="concise")
                ui.record("Approved plan SHA256: " + config.approved_plan_digest + "\n", "debug")
                # Plan/inspect/helper paths never need the workload executor.
                # Load authored execution code at the approved entry boundary,
                # before claiming that any qualification work has started.
                try:
                    from . import execution_flow
                except (ImportError, SyntaxError) as exc:
                    raise runtime_errors.CheckError("Execution source is incomplete or invalid; reinstall the complete trusted package. No workload started.") from exc
                # Every approved procedure, including a restricted diagnostic
                # run, owns a durable result. A history never grants authority.
                history = None
                outcome = None
                try:
                    from . import job_history
                    history = job_history.JobHistory(device, config, policy, plan, runner)
                    runner.job_history = history
                    ui.event("procedure.approved", {"job_id": history.job_id,
                        "plan_sha256": history.approved_plan_digest, "epoch": history.target_epoch}, "debug")
                    ui.field("Job state", history.path + " | independent, historical evidence only", minimum="verbose")
                    ui.field("Result after close", str(Path(history.path).with_suffix(".decision.json")), minimum="concise")
                    execution_started = True
                    ui.defer_result = True
                    outcome = execution_flow.execute(device, config, runner, probe, ui)
                    completed = getattr(ui, "completed_execution", None)
                    if completed is not None and completed.outcome is outcome:
                        completed.qualification_record = reporting.prepare_qualification(completed)
                        completed.qualification_sha256 = completed.qualification_record.digest()
                    # Neither a prepared card nor a synchronized job prefix
                    # is a verdict. Invocation sinks are still outstanding.
                    if history is not None and not history.close(outcome):
                        raise runtime_errors.CheckError("Mandatory job history did not synchronize; qualification report not exported")
                    ui.pending_delivery = (config, runner, history)
                    return result_model.outcome_exit(outcome)
                finally:
                    if history is not None:
                        history.close(outcome)
            except runtime_errors.Back:
                control_state._raise_if_session_stopped(runner)
                if execution_started or runner.active is not None or runner.blocked_reason:
                    raise runtime_errors.CheckError("Cannot return to setup while work or custody is unresolved")
                probe.release()
                config.audited = config.allow_destructive = config.yes = False
                config.job_check = "unknown"
                config.approved_plan_digest = ""
                config.exceptions = []
                config._exception_activation = {}
                continue
            except runtime_errors.Cancelled:
                raise
            except (runtime_errors.CheckError, argparse.ArgumentTypeError) as exc:
                control_state._raise_if_session_stopped(runner)
                if config.interactive and not ui.audit_failed and not execution_started and runner.active is None and not runner.blocked_reason:
                    ui.event('target.selection_rejected', {'reference': config.device, 'reason': str(exc)})
                    ui.say(operator_review.human_error(str(exc)), "FAIL")
                    action = ui.question("Select the device again", "no", ("yes", "no"), quit_on_no=True)
                    if action == "yes":
                        probe.release()
                        ui.events.bind_target('', {'state': 'selection rejected'})
                        # The failed reference was not a reviewed selection and
                        # must not become the default on the next blank prompt.
                        config.device = ""
                        config.job_check, config.audited, config.allow_destructive = "unknown", False, False
                        config.exceptions = []
                        config._classification_review = {}
                        config.brand = original_brand
                        for name, value in original_expected.items():
                            setattr(config, name, value)
                        runner, probe = new_target_runtime(config, ui)
                        draft_device = None
                        continue
                    raise runtime_errors.OperatorQuit("Operator confirmed quit after device selection failed: " + str(exc))
                raise
    except (runtime_errors.Cancelled, KeyboardInterrupt) as exc:
        ui.result("INCOMPLETE — Session interrupted" if execution_started else "CANCELLED — Session closed before testing",
                  str(exc) or "The session was interrupted.",
                  "Keep the recorded stage results and recheck the same drive before restarting." if execution_started else
                  "No qualification stage started. Run DiskTest again when ready.",
                  verdict="INCOMPLETE" if execution_started else "CANCELLED")
        return 130
    except (runtime_errors.CheckError, OSError, ValueError, argparse.ArgumentTypeError) as exc:
        ui.result("DISKTEST ERROR — Testing incomplete" if execution_started else "DISKTEST ERROR — Not started — resolve this condition",
                  operator_review.human_error(str(exc)),
                  "Resolve the reported condition, recheck the same drive and review a new procedure. No later workload is authorized.",
                  verdict="DISKTEST ERROR", role="danger")
        return 2
    finally:
        if config.report_path and not execution_started:
            ui.field("Report delivery", "Not created: no qualification procedure executed; no assessment is available for export", role="warning")
        # Early cancellations/rejections retain the bounded prelude if no
        # identity-named file could be established. The target-free backing
        # proof remains mandatory; an unavailable destination cannot be called
        # a complete record.
        if (not config.log_setup_done and not config.log_path and config.log_explicit
                and config.log_level != 'none' and ui.log is not None and not ui.audit_failed
                and not config._defer_recording and not getattr(config, '_default_log_deferred', False)):
            try:
                config.interactive = False
                journal_setup.configure_logging(config, None, ui, runner, target_free=not runner.simulated, force_open=True)
            except (runtime_errors.CheckError, OSError, ValueError) as exc:
                ui.log_failed = True
                ui._fallback('Early activity log unavailable: ' + str(exc) + '\n')
        probe.release()


def _main(argv=None):
    """Close all writers and actors before beginning each separate invocation."""
    while True:
        result = _attempt(argv)
        if not isinstance(result, completion_actions.NewTest):
            return result
        argv = list(result.arguments)
        if control_state.CONTROL_ACTIVE:
            control_state.CONTROL_MAILBOX = control_state.ControlMailbox()


def _attempt(argv=None):
    """Finalize the current target's log after explicit session transitions."""
    log = journal_store.EvidenceLog()
    internal = journal_store.EvidenceLog(level='debug', role='internal-debug')
    ui = terminal_ui.UI(log=log, internal_log=internal)
    next_review = None
    code = 2
    pending = None
    try:
        code = _run_main(argv, ui)
        pending = getattr(ui, "pending_delivery", None)
    except (runtime_errors.Cancelled, KeyboardInterrupt) as exc:
        code = 130
        try:
            ui.result("INCOMPLETE — Session interrupted", str(exc) or "The session ended.",
                      "Keep the latest stage results. Recheck the same drive before starting another procedure.",
                      verdict="INCOMPLETE")
        except (runtime_errors.CheckError, OSError, ValueError):
            ui._fallback("Session interrupted; output delivery incomplete. No later work is permitted.\n")
    except (runtime_errors.CheckError, OSError, ValueError) as exc:
        code = 2
        try:
            ui.result("DISKTEST ERROR — Unable to continue", str(exc),
                      "Resolve the reported condition and review a fresh run; completed evidence remains in its log.",
                      verdict="DISKTEST ERROR", role="danger")
        except (runtime_errors.CheckError, OSError, ValueError):
            ui._fallback("Unable to continue; output delivery incomplete. No later work is permitted.\n")
    finally:
        failed = False
        current_log = ui.log or log
        # Parser/help/version paths have no events and remain side-effect
        # free. A managed configuration rejection before any target setup can
        # still preserve its prelude as a strictly target-free Debug record.
        if ui.events.sequence and not internal.active and not internal.failed and not internal.closed:
            try:
                if ui.events.target_epoch:
                    raise runtime_errors.CheckError('Required internal Debug was not established before target context')
                journal_setup.configure_internal_logging(ui, command_runner.Runner(ui), target_free=True)
            except (runtime_errors.CheckError, OSError, ValueError, KeyboardInterrupt) as exc:
                failed = True
                ui.log_failed = True
                ui._fallback('INTERNAL DEBUG UNAVAILABLE: ' + str(exc) + '\n')
        try:
            ui.finish_progress()
        except (runtime_errors.CheckError, OSError, ValueError, KeyboardInterrupt) as exc:
            failed = True
            ui._fallback("PROGRESS FINALIZATION FAILED: " + str(exc) + "\n")
        if ui.events.sequence and not ui.audit_failed:
            try:
                ui.event("invocation.finish", {"exit_before_delivery": code,
                    "scope": "procedure result; final journal/display delivery is independently assessed"}, "debug")
            except (runtime_errors.CheckError, OSError, ValueError, KeyboardInterrupt) as exc:
                failed = True
                ui._fallback("INVOCATION RESULT DELIVERY FAILED: " + str(exc) + "\n")
        # The internal journal is last: it observes the operator file's
        # closing boundary. A failure in either must not abandon the other
        # writer's descriptors, ownership or retained prefix.
        for item in (current_log, log, internal):
            try:
                if not item.closed:
                    item.close()
            except (runtime_errors.CheckError, OSError, ValueError, KeyboardInterrupt) as exc:
                failed = True
                role = "private Debug journal" if item is internal else "operator log"
                ui._fallback("LOG FINALIZATION FAILED: " + role + ": " + str(exc) + "\n")
            finally:
                ui.events.remove_sink(item.accept_event)
        failed = failed or current_log.failed or log.failed or internal.failed or ui.log_failed or ui.output_failed
        ui.log = None
        ui.internal_log = None
        if pending is not None and not failed:
            config, runner, history = pending
            execution = ui.completed_execution
            if execution is None and code in (3, 130):
                # A stopped control session may return before a procedure
                # is retained. Keep its failure code and never publish a drive result.
                if code != 130:
                    ui.result("DISKTEST ERROR — Procedure did not complete",
                              "The session ended before a complete assessment was retained.",
                              "Review the partial evidence and worker state before restarting.",
                              verdict="DISKTEST ERROR", role="danger")
                pending = None
        if pending is not None and not failed:
            try:
                if not internal.closed_cleanly or (current_log.path and not current_log.closed_cleanly):
                    raise runtime_errors.CheckError("Missing synchronized journal receipt")
                if not hasattr(execution, "prepared_card") or execution.outcome.session_failures:
                    raise runtime_errors.CheckError("Procedure finalization incomplete")
                execution.closed_debug = internal
                if history is None:
                    raise runtime_errors.CheckError("No job prefix for decision")
                from . import job_history
                journals = [internal] + ([current_log] if current_log.path else [])
                prepared = getattr(execution, "qualification_record", None)
                if not prepared or prepared.decision_id or prepared.digest() != execution.qualification_sha256:
                    raise runtime_errors.CheckError("Missing or changed prepared qualification record")
                execution.decision = job_history.commit_decision(history, execution, journals)
                execution.qualification_record = dataclasses.replace(
                    prepared, decision_id=execution.decision["decision_id"])
                ui.defer_result = False
                ui.result(**execution.decision["card"], decision_id=execution.decision["decision_id"])
                next_review = finish_qualification_delivery(config, runner, ui)
            except (runtime_errors.CheckError, OSError, ValueError, KeyboardInterrupt) as exc:
                failed = True
                ui._fallback("RESULT FINALIZATION FAILED: " + str(exc) + "\n")
        if failed:
            code = 2
            ui._fallback("Result: DISKTEST ERROR — Evidence incomplete\nWhy: The requested log or display could not be finalized.\nNext: Keep the partial log and recorded stage results; resolve the output/storage failure before restarting.\n")
        elif current_log.closed_cleanly or internal.closed_cleanly:
            # Post-close delivery is intentionally outside the closed file's
            # event range. It is never manufactured by the isolated writer.
            receipts = []
            if pending is not None and getattr(pending[2], "decision_reconciled", False):
                receipts.append("Decision acknowledgement recovered from the verified job and decision files.")
            if current_log.closed_cleanly:
                receipts.append("Log saved and synchronized: " + current_log.path
                                + "\nFinal synchronized sequence: " + str(current_log.last_synchronized_sequence))
            if internal.closed_cleanly:
                receipts.append("Internal Debug saved and synchronized: " + internal.path
                                + "\nInternal synchronized sequence: " + str(internal.last_synchronized_sequence))
            message = '\n'.join(receipts) + "\nPost-close receipt; not written to the closed journals."
            try:
                # A rejected interactive Debug route can share stdout and
                # stderr on the very same terminal. Its JSONL close events
                # already carry the paths; never contaminate that stream
                # with a post-close human receipt.
                shared_machine_terminal = ui.debug and ui.control_stream is None and ui.machine_stream.isatty()
                if not shared_machine_terminal and (ui.output != 'none' or ui.silent_control_stream is not None):
                    ui._fallback(message + '\n')
            except (runtime_errors.CheckError, OSError, ValueError):
                failed = True
                code = 2
                ui._fallback("Log finalized; terminal delivery receipt failed. Check the retained activity file.\n")
        if ui.control_stream is not None:
            try:
                ui.control_stream.close()
            except (OSError, ValueError):
                failed = True
                code = 2
                ui._fallback("Control terminal could not be closed cleanly.\n")
    return next_review if next_review is not None and not failed else code


def main(argv=None):
    """Queue interactive pauses outside supervised work; terminate deliberately."""
    # Invocation control binding belongs to control_state.
    previous_mailbox, control_state.CONTROL_MAILBOX = control_state.CONTROL_MAILBOX, control_state.ControlMailbox()
    previous_active, control_state.CONTROL_ACTIVE = control_state.CONTROL_ACTIVE, True
    previous = {sig: signal.getsignal(sig) for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)}
    def pause(signum, frame):
        # Do not unwind Python bookkeeping between completed native commands.
        # Input and native supervision temporarily install their own handlers;
        # the next safe boundary consumes this request without granting work.
        if sys.stdin.isatty() and control_state.CONTROL_MAILBOX.pause_allowed is not False:
            control_state.CONTROL_MAILBOX.request_pause()
        else:
            reason = "Interrupted without an interactive terminal"
            control_state.CONTROL_MAILBOX.request_stop(reason, signum)
            raise runtime_errors.TerminationRequested(reason, signum)
    def terminate(signum, frame):
        # Cancellation must not be swallowed by diagnostic CheckError recovery.
        reason = signal.Signals(signum).name + " requested an orderly stop; autonomous hardware work may still be active"
        control_state.CONTROL_MAILBOX.request_stop(reason, signum)
        raise runtime_errors.TerminationRequested(reason, signum)
    signal.signal(signal.SIGTERM, terminate)
    signal.signal(signal.SIGHUP, terminate)
    signal.signal(signal.SIGINT, pause)
    try:
        return _main(argv)
    except (runtime_errors.Cancelled, KeyboardInterrupt) as exc:
        emergency = sys.stderr if requests.machine_stdout_requested(list(sys.argv[1:] if argv is None else argv)) else None
        terminal_ui.UI("never", stream=emergency).result("Session interrupted", str(exc) or "The operator stopped the session.",
                           "Keep the latest stage results. Recheck the same drive before starting another procedure.",
                           verdict="INCOMPLETE")
        return 130
    except (runtime_errors.CheckError, OSError, ValueError) as exc:
        try:
            emergency = sys.stderr if requests.machine_stdout_requested(list(sys.argv[1:] if argv is None else argv)) else None
            terminal_ui.UI("never", stream=emergency).result("Unable to continue", str(exc),
                               "Resolve the reported condition and review a fresh run; completed evidence remains in its log.",
                               verdict="DISKTEST ERROR", role="danger")
        except (runtime_errors.CheckError, OSError, ValueError):
            pass
        return 2
    finally:
        for sig, handler in previous.items():
            signal.signal(sig, handler)
        control_state.CONTROL_MAILBOX = previous_mailbox
        control_state.CONTROL_ACTIVE = previous_active
