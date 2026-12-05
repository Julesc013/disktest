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

from . import admission
from . import command_runner
from . import control_state
from . import disk_health
from . import events as events_module
from . import execution_flow
from . import host as host_module
from . import journal_setup
from . import linux_discovery
from . import log_backing
from . import models
from . import operation_catalog
from . import operator_review
from . import plan_model
from . import policy_rules
from . import process_supervision
from . import recovery_control
from . import reporting
from . import requests
from . import result_model
from . import runtime_errors
from . import saved_settings
from . import settings as settings_module
from . import simulation
from . import terminal_ui
from . import text_formatting
from . import version as version_module


def finish_qualification_delivery(config, runner, ui):
    execution = getattr(ui, "completed_execution", None)
    if execution is None:
        if config.report_path:
            ui.field("Report delivery", "Not created: no executed procedure assessment is retained", role="warning")
        return
    if config.report_path:
        reporting.save_qualification_report(execution, config.report_path)
    try:
        usable = sys.stdin.isatty() and os.isatty(sys.stdin.fileno()) and ui.stream.isatty()
    except (AttributeError, OSError, ValueError):
        usable = False
    if (not config.interactive or not usable or getattr(runner, "active", None) is not None or
            getattr(runner, "stop_reason", "") or getattr(runner, "quit_confirmed", False) or ui.output_failed or ui.log_failed):
        return
    actions = (terminal_ui.UIAction("done", "Done", "e"), terminal_ui.UIAction("details", "Details", "d"), terminal_ui.UIAction("save", "Save report", "s"))
    while True:
        try:
            action = ui.question("Completed run", "done", ("done", "details", "save"),
                actions=actions, aliases={"e": "done", "d": "details", "s": "save"}, escape_value="done", back_value="done",
                help_text="Done exits with the recorded assessment. Details replays retained facts. Save writes a new optional qualification file; it cannot recreate unrecorded native output.")
            if action == "done":
                return
            if action == "details":
                execution.summary(details=True)
                continue
            ui.field("Target", "%s | %s" % (execution.device.path, execution.device.serial or execution.device.wwn), role="strong")
            ui.text("Save retained assessment and observations. Earlier unrecorded native detail cannot be recreated; the report will disclose it.")
            suggested = process_supervision.suggested_log_name(config.brand or disk_health.suggested_brand(execution.device), execution.device.model, execution.device.serial).replace(".log.txt", ".qualification.json")
            destination = ui.question("Report destination", suggested, hint="A new private file outside this drive is required. Back returns to the completed result.")
            previous = getattr(config, "_report_preflight", None)
            config._report_preflight = None  # This explicit late destination receives a fresh guard.
            try:
                reporting.save_qualification_report(execution, destination, late=True)
            finally:
                config._report_preflight = previous
        except runtime_errors.Back:
            continue
        except (runtime_errors.Cancelled, KeyboardInterrupt):
            # Native work has ended; ending this optional view cannot change
            # its existing assessment into a newly interrupted procedure.
            return


def argument_parser():
    parser = argparse.ArgumentParser(usage="%(prog)s [wizard|inspect|plan|run|doctor|catalog] [options] [device]", description="One automatic Linux disk-testing procedure with integrated workshop rules. Python 3.8+; optional independent evidence logging.", allow_abbrev=False,
                                     epilog="No arguments starts the audited wizard. Logging is opt-in; saved recovery restores settings for a fresh run, never prior test completion. --simulate uses no hardware commands.")
    parser.add_argument("device_ref", nargs="?", help="Exact /dev reference or kernel name, e.g. sda or nvme0n1; never guessed")
    parser.add_argument("--device", default="", help="Same as positional device; do not provide both")
    parser.add_argument("--brand", default="", help="Audited physical-label/OEM brand; can strengthen restrictions, never remove measured restrictions")
    parser.add_argument("--job-checked", dest="job_check", action="store_const", const="yes", default="unknown",
                        help="Confirm reviewed QO/instructions, part/carrier match, permitted local intended-system testing, and that the displayed coverage meets the order; this does not authorize erasing data")
    parser.add_argument("--intended-system", dest="platform", default="generic-linux", help="Optional known required-system restriction (see --list-systems). The default only proposes a local procedure; --job-checked or interactive confirmation must establish that it is appropriate")
    parser.add_argument("--order-ref", default="", help="Operator-audited Quality Order reference")
    parser.add_argument("--part-number", default="", help="Physical/carrier part number checked against QO and any compatibility matrix")
    parser.add_argument("--target-system", default="", help="Optional recorded destination-system name. Required system acceptance is separate from permitted local tests. Never a remote connection target")
    for setting in ("order-reviewed", "part-match", "system-match", "full-write-required"):
        parser.add_argument("--" + setting, choices=("unknown", "yes", "no"), default="unknown", help="Operator attestation; not automatically measured or inferred")
    parser.add_argument("--policy-file", default="", help="Explicit trusted UTF-8 JSON restrictions/manual routes; no executable actions or safety bypass")
    parser.add_argument("--preferences-file", default="", help="Opt-in versioned display/performance/recovery/temperature defaults; CLI overrides them; never saves device approval or skipped tests")
    parser.add_argument("--recover", dest="recover_path", default="", metavar="PATH", help="Review a matching saved .recovery.json record and reuse settings in a newly approved run; no old write/coverage credit")
    parser.add_argument("--list-systems", action="store_true", help="Show known required test systems without touching a device; not a procedure selector")
    parser.add_argument("--check-policy", action="store_true", help="Validate the selected policy file and print its digest; no device access")
    for name in ("serial", "id", "model", "vendor", "firmware", "protocol", "transport", "media"):
        parser.add_argument("--expect-" + name, default="", help="Required exact observed %s; mismatch holds" % name)
    parser.add_argument("--expect-rpm", type=int, default=None, help="Exact measured RPM; 0 for an SSD")
    parser.add_argument("--expect-logical", type=int, default=None, help="Exact logical sector bytes")
    parser.add_argument("--expect-physical", type=int, default=None, help="Exact physical sector bytes")
    parser.add_argument("--expect-size", type=text_formatting.parse_size, default=None, help="Exact exposed capacity in bytes")
    parser.add_argument("--allow-destructive", action="store_true", help="Authorize the displayed procedure's metadata/payload changes after identity and work-order gates")
    parser.add_argument("--yes", action="store_true", help="Accept the printed plan; never bypasses eligibility/identity gates")
    parser.add_argument("--accept-optional-smart-gap", action="store_true", help="Compatibility acknowledgement of a reviewed telemetry limitation; never ignores identity/health/checksum errors or supplies missing evidence")
    parser.add_argument("--plan-only", action="store_true", help="Print plan and stop; discovery is read-only")
    parser.add_argument("--interactive", action="store_true", help="Review the drive, automatically derived procedure and work-order checks before starting")
    parser.add_argument("--advanced", action="store_true", help="Open optional settings during the wizard")
    settings_module.add_setting_argument(parser, "self_test", help_text="Default short with a supported long fallback if no full host pass completes. Explicit long/both always includes the extended test")
    settings_module.add_setting_argument(parser, "sample_bytes", help_text="Maximum front/tail sample size, default 1GiB")
    settings_module.add_setting_argument(parser, "scratch_bytes", help_text="Maximum temporary partition size, default 1GiB")
    parser.add_argument("--discard", action="store_true", help="Optional final discard after an eligible SSD test, subject to device capability and site policy")
    parser.add_argument("--remove", choices=("none", "scsi"), default="none", help="Optional OS detach of mapped local SCSI target only")
    parser.add_argument("--hotplug-confirmed", action="store_true", help="Operator independently verified this exact slot supports live physical removal")
    parser.add_argument("--slot", default="", help="Physical slot/bay recorded for optional removal")
    settings_module.add_setting_argument(parser, "timeout", help_text="Per-workload soft deadline seconds, 0=automatic bound; child exit is still awaited")
    settings_module.add_setting_argument(parser, "selftest_timeout", metavar="auto|SECONDS",
                        help_text="Default auto: device estimate +50%% +30 min, minimum 4 h / maximum 7 days; no estimate uses 4 h. Explicit seconds are never extended. Expiry is incomplete, not media failure")
    for name in ("poll_seconds", "heartbeat", "watch_seconds", "stall_seconds", "cooldown_seconds"):
        settings_module.add_setting_argument(parser, name)
    settings_module.add_setting_argument(parser, "max_temperature", metavar="off|auto|C",
                        help_text="Default off: record temperatures without temperature-triggered pause/stop. auto enables 55C HDD / 70C SSD workshop limits or a lower reported trip threshold; a positive Celsius value sets your limit. Enabled safeguards use mapped hwmon during I/O, otherwise boundary checks")
    parser.add_argument("--step", action="store_true", help="Pause after each completed stage; Enter continues the approved plan, Ctrl+C opens quit controls; off by default")
    settings_module.add_setting_argument(parser, "recovery", help_text="Default auto: one bounded read-only investigation after a failure; never repair, reset or write retry")
    settings_module.add_setting_argument(parser, "retries", help_text="Additional transient read-only diagnostic attempts, 0..5; never blind write retries")
    parser.add_argument("--full-read-required", action="store_true", help="Require an additional full read on HDD; full compare satisfies this if selected")
    parser.add_argument("--full-compare", action="store_true", help="Add full zero readback/comparison to the ordinary HDD write; off by default")
    settings_module.add_setting_argument(parser, "read_engine", help_text="SSD fio read engine; auto prefers available libaio, otherwise psync; io_uring explicit")
    settings_module.add_setting_argument(parser, "read_depth", help_text="Async SSD queue depth 1..64; 0 adapts conservatively; synchronous engines use 1")
    parser.add_argument("--set-step", action="append", type=settings_module.parse_step_selection, default=[], metavar="STEP=on|off|auto", help="Edit a procedure step; omitted required evidence prevents PASS")
    parser.add_argument("--step-param", action="append", type=settings_module.parse_step_parameter, default=[], metavar="STEP.PARAMETER=VALUE", help="Set an operation-local typed parameter; use edit for supported names")
    parser.add_argument("--list-steps", action="store_true", help="Print operation IDs, effects and editable parameters without a device")
    doctor_group = parser.add_mutually_exclusive_group()
    doctor_group.add_argument("--doctor", action="store_true", help="Read-only host/tool report; does not access any target or install software")
    doctor_group.add_argument("--doctor-json", action="store_true", help="Machine-readable host/tool report on stdout; no target access or installation")
    settings_module.add_setting_argument(parser, "color")
    settings_module.add_setting_argument(parser, "audit_output", flag="--output",
                        help_text="normal (default): bounded results up to 100 columns; concise: short summary; verbose: complete human activity; debug: strict JSONL events")
    settings_module.add_setting_argument(parser, "progress")
    settings_module.add_setting_argument(parser, "input_mode")
    log_group = parser.add_mutually_exclusive_group()
    log_group.add_argument("--log", dest="log_path", nargs="?", const="", default=None, metavar="PATH", help="Choose a new private activity-log destination; defaults are protected account state storage (direct root: /var/log/disktest). No overwrite or append")
    log_group.add_argument("--no-log", action="store_true", help="Alias for --log-level none: no activity file or automatic recovery companion")
    settings_module.add_setting_argument(parser, "log_level", help_text="none/concise/normal/verbose/debug; operational default debug in 0.9. Concise/normal are summaries; verbose/debug complete. Device-free helpers/simulations default none")
    parser.add_argument("--control-terminal", action="store_true", help="Explicit human /dev/tty control channel for interactive --output debug; stdin must be that controlling terminal")
    parser.add_argument("--report", dest="report_path", default=None, metavar="PATH",
                        help="Opt-in final qualification JSON file after an executed procedure; new private path outside the target, never overwritten. Delivery status is separate from the drive result")
    parser.add_argument("--audit-output", dest="legacy_output", choices=("full", "compact"), default=None,
                        help="Compatibility alias: compact=concise, full=debug")
    parser.add_argument("--simulate", choices=tuple(simulation.SCENARIOS), default="", help="Use a synthetic in-memory backend; no real command or device access")
    parser.add_argument("--list-scenarios", action="store_true")
    parser.add_argument("--exception", dest="exception_requests", action="append", type=operator_review.parse_exception_request, default=[], metavar="JSON",
                        help="Explicit scoped exception object: code, reference, reason, acknowledge:true, confirmation:'SERIAL REFERENCE'. Never overrides hard safety or format/security restrictions.")
    parser.add_argument("--version", action="version", version="disktest " + version_module.VERSION)
    return parser


def offer_session_recovery(config, device, runner, ui, explicit_path=""):
    """Offer only validated settings from a matching session; start a new ledger."""
    log = getattr(ui, "log", None)
    if not explicit_path and (config.yes or not config.interactive or log is None or not log.active):
        return config
    directory = str(Path(log.path).parent) if log is not None and log.active else os.getcwd()
    try:
        found = saved_settings.discover_recovery_records(directory, device, runner, explicit_path=explicit_path)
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
    recovered_semantics = saved_settings.recovery_settings_semantics(record["program_version"])
    if recovered_semantics == "settings-085" and record["program_version"] != version_module.VERSION:
        ui.text("0.8.5 settings migration: existing values are preserved; new input mode defaults to Auto. "
                "Retries remain additional attempts (0–5); every optional recovery route now shares the "
                "current min(16, 8 × retries) allowance and Auto/Ask/Stop rules.")
    elif record["program_version"] != version_module.VERSION:
        ui.text("DiskTest " + record["program_version"] + " settings migration: selections and retry limits are preserved. "
                "Approval, coverage and recovery usage start fresh; no earlier authority is restored.")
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
    runner.heartbeat, runner.audit_output = candidate.heartbeat, candidate.audit_output
    ui.output, ui.color_mode, ui.progress_mode = candidate.audit_output, candidate.color, candidate.progress
    ui.input_mode = candidate.input_mode
    if log is not None:
        log.level = candidate.log_level
    ui.text("Settings restored. Review the newly derived plan and confirm the work order before Start.", role="strong")
    return candidate


def new_target_runtime(config, ui):
    """A distinct target session has fresh worker, probe and observation state."""
    runner = simulation.SimRunner(config.simulate, ui, config.heartbeat) if config.simulate else command_runner.Runner(ui, config.heartbeat)
    runner.interactive = bool(sys.stdin.isatty())
    runner.audit_output = config.audit_output
    probe = simulation.SimProbe(runner, ui) if config.simulate else linux_discovery.Probe(runner, ui)
    probe.exclusive_discovery = not config.simulate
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
    if previous_log is not None and previous_log.active:
        ui.event('target.closed', {'reason': 'operator selected another drive',
                                 'qualification_started': False})
        log_backing.checkpoint_log(ui)
    ui.text('Closing the reviewed target epoch before selecting another drive. The invocation journal remains open.')
    probe.release()
    ui.events.bind_target('', {'state': 'awaiting fresh selection'})
    if config.report_path:
        ui.text("The qualification-report destination is cleared for the new target; choose it again explicitly.")
    config.report_path = None
    config._report_preflight = None
    ui.completed_execution = None
    defaults = models.Config()
    target_fields = ("device", "brand", "job_check", "order_ref", "part_number", "order_reviewed", "part_match",
                     "target_system", "system_match", "full_write_required", "allow_destructive", "yes", "audited",
                     "hotplug_confirmed", "slot", "remove", "exceptions", "accept_optional_smart_gap",
                     "step_overrides", "step_parameters", "approved_plan_digest", "tool_snapshot", "tool_features")
    for name in target_fields + tuple(field.name for field in dataclasses.fields(config) if field.name.startswith("expect_")):
        setattr(config, name, copy.deepcopy(getattr(defaults, name)))
    config._exception_activation = {}
    config.profile, config.interactive = "auto", True
    ui.text("Choose the next physical drive. Identity, current use, work order and Start approval will be checked afresh.")
    return new_target_runtime(config, ui)


def _run_main(argv=None, ui=None):
    arguments = list(sys.argv[1:] if argv is None else argv)
    parser = argument_parser()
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
    if request.helper and args.device_ref:
        parser.error("Device-free helpers do not accept a target reference")
    supplied = {argument.split('=', 1)[0] for argument in arguments if argument.startswith('--')}
    explicit_log_level = args.log_level if '--log-level' in supplied else None
    if args.doctor or args.doctor_json or args.list_steps or args.list_scenarios:
        helper_ui = ui or terminal_ui.UI()
        helper_ui.output = args.audit_output
        helper_config = models.Config(log_path=args.log_path, log_level=args.log_level, no_log=args.no_log,
                               audit_output=args.audit_output, log_explicit=True)
        helper_config.log_level, helper_config.log_origin = events_module.resolve_log_level(version_module.VERSION, 'doctor' if args.doctor or args.doctor_json else 'catalog',
            explicit_level=explicit_log_level, explicit_path=args.log_path, no_log=args.no_log)
        helper_config.no_log = helper_config.log_level == 'none'
        if helper_ui.log is None:
            helper_ui.log = process_supervision.EvidenceLog(level=helper_config.log_level)
        if helper_config.log_level == 'none':
            helper_ui.log.level = 'none'
            helper_ui.log.discard()
            helper_config.log_setup_done = True
        else:
            if args.doctor_json and helper_ui.output != 'debug':
                helper_ui.stream = sys.stderr
            journal_setup.configure_logging(helper_config, None, helper_ui, command_runner.Runner(helper_ui))
        if args.doctor or args.doctor_json:
            return host_module.doctor_report(helper_ui, machine=args.doctor_json)
        if args.list_steps:
            for spec in operation_catalog.OPERATIONS:
                helper_ui.text("%-12s %-11s %s | parameters: %s" % (spec.key, spec.effect, spec.title, ", ".join(spec.parameters) or "none"))
            return 0
        helper_ui.text('Synthetic fixtures only; none execute real commands or access real devices.')
        for name, meaning in simulation.SCENARIOS.items():
            helper_ui.text('%-24s %s' % (name, meaning))
        return 0
    if args.device_ref and args.device:
        parser.error("Use either the positional device or --device, not both")
    values = vars(args).copy()
    values["command"] = request.verb
    values["device"] = values.pop("device_ref") or values["device"]
    values.pop("list_scenarios")
    values.pop("doctor")
    values.pop("doctor_json")
    values.pop("list_steps")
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
    legacy = values.pop("legacy_output")
    if legacy is not None:
        if any(x == "--output" or x.startswith("--output=") for x in arguments):
            parser.error("Use --output or the legacy --audit-output alias, not both")
        values["audit_output"] = "debug" if legacy == "full" else "concise"
    config = models.Config(**values)
    preferences = settings_module.PreferenceSelections()
    if config.preferences_file:
        try:
            preferences, config.preferences_digest, config.preferences_file = settings_module.read_preferences_file(config.preferences_file)
            supplied = {argument.split("=", 1)[0] for argument in arguments if argument.startswith("--")}
            explicit = {action.dest for action in parser._actions if supplied.intersection(action.option_strings)}
            for name, value in preferences.items():
                if name not in explicit and not (name == "audit_output" and legacy is not None):
                    setattr(config, name, value)
        except (runtime_errors.CheckError, OSError, ValueError, argparse.ArgumentTypeError) as exc:
            (ui or terminal_ui.UI()).result("Not started — saved preferences need attention", str(exc),
                "Correct the preferences file or omit --preferences-file, then run DiskTest again. No device command was issued.",
                verdict="PREFERENCES HOLD", role="danger")
            return 2
    config.interactive = config.interactive or request.verb == "wizard" or bool(recover_path) or config.advanced or not arguments or (not config.device and not config.simulate) or (sys.stdin.isatty() and not config.yes and not config.plan_only)
    command_scope = getattr(config, 'command', 'wizard')
    if config.simulate:
        command_scope = 'simulation'
    elif list_systems or check_policy:
        command_scope = 'catalog' if list_systems else 'validate'
    config.log_level, config.log_origin = events_module.resolve_log_level(version_module.VERSION, command_scope,
        explicit_level=explicit_log_level, explicit_path=config.log_path,
        saved_level=preferences.get('log_level'), no_log=config.no_log)
    config.log_explicit = ('--log-level' in supplied or '--no-log' in supplied or
                          '--log' in supplied or 'log_level' in preferences and not preferences.log_choice_required)
    config.no_log = config.log_level == 'none'
    if preferences.log_choice_required and not config.log_explicit and command_scope not in ('catalog', 'validate', 'doctor', 'simulation'):
        if not config.interactive:
            raise runtime_errors.CheckError(preferences.migration_notice)
        config.log_origin = 'legacy preference requires an explicit selection'
    if recover_path:
        config.yes = False  # Explicit recovery always reaches fresh Start review.
    if ui is None:
        raise runtime_errors.CheckError("Internal UI/log context is missing")
    ui.color_mode, ui.output, ui.progress_mode = config.color, config.audit_output, config.progress
    ui.input_mode = config.input_mode
    ui.log.level = config.log_level
    if config.audit_output == 'debug' and config.interactive:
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
    if preferences.migration_notice:
        ui.text(preferences.migration_notice, role='warning')
    original_expected = {f.name: getattr(config, f.name) for f in dataclasses.fields(config) if f.name.startswith("expect_")}
    original_brand = config.brand
    try:
        if config.policy_file:
            config.policy_data, config.policy_digest, config.policy_file = policy_rules.read_policy_file(config.policy_file)
        if list_systems or check_policy:
            config.interactive = False
            journal_setup.configure_logging(config, None, ui, command_runner.Runner(ui))
        if list_systems:
            for pid, entry in policy_rules.platform_catalog(config).items():
                ui.say("%-20s %s | %s" % (pid, "LOCAL IF ELIGIBLE" if pid == "generic-linux" else "MANUAL / INVENTORY", entry["title"]))
            return 0
        if check_policy:
            if not config.policy_file:
                raise runtime_errors.CheckError("--check-policy requires an explicit --policy-file")
            ui.say("POLICY VALID: %s | schema=1 | SHA256=%s" % (config.policy_data["policy_id"], config.policy_digest), "PASS")
            ui.raw(json.dumps(config.policy_data, indent=2, ensure_ascii=True, sort_keys=True) + "\n")
            ui.say("Validation establishes schema/trust only, not company approval or compatibility. No device was accessed.")
            return 0
        settings_module.validate_config(config)
        if recover_path and not sys.stdin.isatty():
            raise runtime_errors.CheckError("--recover needs an interactive terminal to review the saved settings and approve a fresh procedure")
        if config.policy_file:
            operator_review.announce_policy_snapshot(config, ui)
    except (runtime_errors.CheckError, OSError, ValueError, argparse.ArgumentTypeError) as exc:
        ui.result("Not started — configuration needs attention", str(exc),
                  "Correct the reported setting or file, then run DiskTest again. No device command was issued.",
                  verdict="CONFIGURATION HOLD", role="danger")
        return 2
    ui.section("DISKTEST %s | %s" % (version_module.VERSION, "SIMULATION - no real device access" if config.simulate else "Local Linux workshop"))
    ui.text(datetime.datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S %Z"), role="secondary")
    ui.record("Runtime: Python %s | platform %s | effective uid %s\n" % (sys.version.replace("\n", " "), sys.platform, os.geteuid()), "debug")
    if config.preferences_file:
        ui.record("Preferences SHA256=" + config.preferences_digest + "; path=" + config.preferences_file + "\n", "debug")
    ui.record("Display: %s. Progress: %s. File logging is selected separately.\n" % (config.audit_output, config.progress), "debug")
    if not config.simulate and os.geteuid() != 0:
        ui.result("Not started — administrator access required",
                  "Identity, health and in-use checks need privileged access. No disk command was run.",
                  "Use the administrator-owned system installation, then review the selected drive.",
                  verdict="NOT STARTED — administrator access required", role="warning",
                  next_command=["sudo", "/usr/local/bin/disktest"] + arguments)
        return 2
    runner, probe = new_target_runtime(config, ui)
    if config.simulate:
        ui.text("SYNTHETIC: " + simulation.SCENARIOS[config.simulate])
        config.device = config.device or runner.device.path
    execution_started = False
    try:
        journal_setup.configure_logging(config, None, ui, runner)
        while True:
            try:
                selected = None
                if config.interactive or not config.device:
                    config.device, selected = operator_review.select_target(config, runner, ui)
                settings_module.validate_config(config)
                ui.say("Checking identity, sector format, health and whether the drive is in use...")
                recovery_control.recovery_controller(runner, config)
                device = probe.discover(config.device, verbose=True)
                control_state._raise_if_session_stopped(runner)
                operator_review.check_target_selection(device, selected)
                log_backing.verify_selected_log_backing(ui, device, simulated=runner.simulated)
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
                    config = operator_review.audit_settings(config, device, probe, ui)
                settings_module.validate_config(config, device)
                admission.expect_identity(device, config)
                journal_setup.configure_logging(config, device, ui, runner)
                config = offer_session_recovery(config, device, runner, ui, recover_path)
                recover_path = ""
                displayed_review = None
                offered_exceptions = set()
                while True:
                    plan_model.snapshot_tool_availability(config, device, runner)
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
                    review = (plan_model.plan_fingerprint(device, config, policy, plan),
                              tuple(policy.reasons + policy.limitations + policy.notes),
                              tuple(device.telemetry_limitations))
                    if review != displayed_review or config.plan_only:
                        if policy.profile == "inventory":
                            operator_review.show_blocked(device, config, policy, ui, probe)
                        operator_review.print_plan(device, config, policy, plan, ui, commands=config.plan_only)
                        if policy.profile != "inventory":
                            for note in plan_model.backend_notes(config):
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
                        if not operator_review.audit_job(config, device, approval_policy, ui):
                            return 2
                    if config.yes:
                        break
                    if not sys.stdin.isatty() and not config.interactive:
                        raise runtime_errors.CheckError("No interactive terminal for plan approval. Inspect --plan-only, then use --yes with all required authorization/identity options.")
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
                        if not preview:
                            ui.field("Target", "%s | %s | %s" % (device.path, device.model, device.serial or device.wwn or "unverified"), role="strong")
                            if any(step.mutation for step in plan):
                                ui.text("Erases existing partitions and data on this drive.", role="danger")
                            else:
                                ui.text("This plan does not write host payload or change the drive format.", role="strong")
                        actions = ("yes", "no", "options", "details", "change", "help", "quit",
                                   "investigate", "exceptions", "commands", "edit", "settings", "plan", "back")
                        if preview:
                            actions += ("limited",)
                        visible = ("yes", "no", "options", "details", "change", "help", "quit") + (("limited",) if preview else ())
                        action = ui.question(approval, "no", actions, quit_on_no=True, escape_value="stay",
                            actions=ui.panel(approval, visible, "no", "stay").actions,
                            aliases={"o": "options", "d": "details", "c": "change", "h": "help", "q": "quit", "change drive": "change", "settings": "options"},
                            help_text="Yes starts the displayed procedure, including any scoped changes above. No asks whether to quit, with No as the initial default. y/n are accepted. "
                            "Options changes the proposal; Details shows the plan, commands and observations. Change drive finalizes this target session before a new review. "
                            "Escape stays at Review. Quit opens a protected No-default question. Expert plan/commands/settings/edit/investigate/exceptions words remain available. "
                            "Missing required evidence still prevents PASS.")
                        if action == "no":
                            ui.result("Not started — you chose to quit",
                                      "The proposed work was not approved; no qualification stage executed.",
                                      "Run DiskTest again when ready. Review the same drive and approve the intended procedure.",
                                      verdict="NOT STARTED — operator declined; no workload executed")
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
                                    "Escape returns one level in a nested view and stays here at root Review. Missing required evidence never becomes PASS.")
                            continue
                        if action == "change":
                            raise runtime_errors.Back()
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
                        if action in ("options", "settings", "edit"):
                            config = operator_review.settings_menu(config, device, ui, runner) if action != "edit" else operator_review.edit_steps(config, device, ui)
                            runner.heartbeat, runner.audit_output = config.heartbeat, config.audit_output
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
                    if action not in ("options", "settings", "edit", "investigate", "exceptions", "limited"):
                        break
                runner.heartbeat = config.heartbeat
                runner.audit_output = config.audit_output
                ui.output = config.audit_output
                if config.report_path:
                    reporting.prepare_report_destination(config, device, runner)
                plan_model.approve_plan(device, config, policy, plan)
                ui.record("Approved plan SHA256: " + config.approved_plan_digest + "\n", "debug")
                execution_started = True
                outcome = execution_flow.execute(device, config, runner, probe, ui)
                finish_qualification_delivery(config, runner, ui)
                return result_model.outcome_exit(outcome)
            except runtime_errors.Back:
                runner, probe = change_target_session(config, ui, runner, probe, execution_started)
                original_expected = {name: getattr(config, name) for name in original_expected}
                original_brand = config.brand
                continue
            except runtime_errors.Cancelled:
                raise
            except (runtime_errors.CheckError, argparse.ArgumentTypeError) as exc:
                control_state._raise_if_session_stopped(runner)
                if config.interactive and not ui.output_failed and not ui.log.failed and not execution_started and runner.active is None and not runner.blocked_reason:
                    ui.event('target.selection_rejected', {'reference': config.device, 'reason': str(exc)})
                    ui.say(operator_review.human_error(str(exc)), "FAIL")
                    action = ui.question("Select the device again", "no", ("yes", "no"), quit_on_no=True)
                    if action == "yes":
                        probe.release()
                        ui.events.bind_target('', {'state': 'selection rejected'})
                        config.job_check, config.audited, config.allow_destructive = "unknown", False, False
                        config.exceptions = []
                        config.brand = original_brand
                        for name, value in original_expected.items():
                            setattr(config, name, value)
                        runner, probe = new_target_runtime(config, ui)
                        continue
                    raise runtime_errors.OperatorQuit("Operator confirmed quit after device selection failed: " + str(exc))
                raise
    except (runtime_errors.Cancelled, KeyboardInterrupt) as exc:
        ui.result("Interrupted" if execution_started else "Not started — session closed",
                  str(exc) or "The session was interrupted.",
                  "Keep the recorded stage results and recheck the same drive before restarting." if execution_started else
                  "No qualification stage started. Run DiskTest again when ready.",
                  verdict="INCOMPLETE / INTERRUPTED" if execution_started else "NOT STARTED / INTERRUPTED")
        return 130
    except (runtime_errors.CheckError, OSError, ValueError, argparse.ArgumentTypeError) as exc:
        ui.result("Testing stopped" if execution_started else "Not started — resolve this condition",
                  operator_review.human_error(str(exc)),
                  "Resolve the reported condition, recheck the same drive and review a new procedure. No later workload is authorized.",
                  verdict="NOT STARTED / HOLD", role="danger")
        return 2
    finally:
        if config.report_path and not execution_started:
            ui.field("Report delivery", "Not created: no qualification procedure executed; no assessment is available for export", role="warning")
        probe.release()


def _main(argv=None):
    """Finalize the current target's log after explicit session transitions."""
    log = process_supervision.EvidenceLog()
    ui = terminal_ui.UI(log=log)
    code = 2
    try:
        code = _run_main(argv, ui)
    finally:
        failed = False
        current_log = ui.log or log
        try:
            ui.finish_progress()
        except (runtime_errors.CheckError, OSError, ValueError) as exc:
            failed = True
            ui._fallback("PROGRESS FINALIZATION FAILED: " + str(exc) + "\n")
        try:
            current_log.close()  # Always release the file, even if terminal output failed.
            if current_log is not log and not log.closed:
                log.close()
        except (runtime_errors.CheckError, OSError, ValueError) as exc:
            failed = True
            ui._fallback("LOG FINALIZATION FAILED: " + str(exc) + "\n")
        failed = failed or current_log.failed or log.failed or ui.log_failed or ui.output_failed
        ui.log = None  # A closed log cannot accept a claim about its own sync.
        if failed:
            code = 2
            ui._fallback("Result: Evidence incomplete\nWhy: The requested log or display could not be finalized.\nNext: Keep the partial log and recorded stage results; resolve the output/storage failure before restarting.\n")
        elif current_log.closed_cleanly:
            ui.say("Log saved and synchronized: " + current_log.path)
        if ui.control_stream is not None:
            ui.control_stream.close()
    return code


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
        if sys.stdin.isatty():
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
        terminal_ui.UI("never").result("Session interrupted", str(exc) or "The operator stopped the session.",
                           "Keep the latest stage results. Recheck the same drive before starting another procedure.",
                           verdict="INCOMPLETE / INTERRUPTED")
        return 130
    except (runtime_errors.CheckError, OSError, ValueError) as exc:
        try:
            terminal_ui.UI("never").result("Unable to continue", str(exc),
                               "Resolve the reported condition and review a fresh run; completed evidence remains in its log.",
                               verdict="HOLD", role="danger")
        except (runtime_errors.CheckError, OSError, ValueError):
            pass
        return 2
    finally:
        for sig, handler in previous.items():
            signal.signal(sig, handler)
        control_state.CONTROL_MAILBOX = previous_mailbox
        control_state.CONTROL_ACTIVE = previous_active
