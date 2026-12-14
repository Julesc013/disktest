"""Command argument grammar constructed from shared settings and scenario data."""
import argparse
from . import events as events_module
from . import settings as settings_module
from . import scenario_catalog
from . import version as version_module
from . import text_formatting
from . import command_output
from . import models
from . import runtime_errors


def parse_exception_request(text):
    """Explicit, per-invocation authority input; never loaded from preferences."""
    if not isinstance(text, str) or len(text.encode("utf-8")) > 8192:
        raise argparse.ArgumentTypeError("Exception must be a bounded JSON object")
    try:
        value = command_output.parse_json(models.CommandResult(["exception-input"], 0, text))
    except runtime_errors.CheckError as exc:
        raise argparse.ArgumentTypeError(str(exc))
    expected = {"code", "reference", "reason", "acknowledge", "confirmation"}
    if set(value) != expected or value.get("acknowledge") is not True:
        raise argparse.ArgumentTypeError("Exception requires code, reference, reason, acknowledge:true and exact confirmation")
    for name in expected - {"acknowledge"}:
        if not isinstance(value[name], str) or not value[name].strip() or len(value[name]) > 2000 or any(ord(c) < 32 or ord(c) == 127 for c in value[name]):
            raise argparse.ArgumentTypeError("Exception " + name + " must be bounded nonempty text without controls")
    return value


def argument_parser():
    parser = argparse.ArgumentParser(
        usage="%(prog)s [wizard|inspect|plan|run|doctor|catalog|config|job] [options] [device]",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        description="""DiskTest for Linux · Python 3.8+
Run without arguments to start the guided review.

Try these options without selecting a physical drive
  --simulate sata-hdd --interactive --no-log
  --simulate sata-ssd --plan-only --no-log
  --doctor --no-log

A normal test can erase data even on a full-read plan.
Check the label, serial and planned writes before Start.
Use --preserve-data to restrict the plan to reads.""",
        allow_abbrev=False,
        epilog=("Operator file default is " + events_module.default_log_level(version_module.VERSION)
                + ". Private Debug remains on.\n"
                  "Recovered settings require a fresh review and approval."))

    explore = parser.add_argument_group("Simulation and host checks")
    target = parser.add_argument_group("Drive and work order")
    identity = parser.add_argument_group("Required identity")
    review = parser.add_argument_group("Approval and review")
    procedure = parser.add_argument_group("Procedure and coverage")
    recovery = parser.add_argument_group("Recovery and supervision")
    settings = parser.add_argument_group("Preferences, policy and job history")
    output = parser.add_argument_group("Output and evidence")

    parser.add_argument("device_ref", nargs="?", help="Exact /dev reference or kernel name, e.g. sda or nvme0n1; never guessed")
    target.add_argument("--device", default="", help="Same as positional device; do not provide both")
    target.add_argument("--brand", default="", help="Audited physical-label/OEM brand; can strengthen restrictions, never remove measured restrictions")
    target.add_argument("--job-checked", dest="job_check", action="store_const", const="yes", default="unknown",
                        help="Confirm reviewed QO/instructions, part/carrier match, permitted local intended-system testing, and that the displayed coverage meets the order; this does not authorize erasing data")
    target.add_argument("--intended-system", dest="platform", default="generic-linux", help="Optional known required-system restriction (see --list-systems). The default only proposes a local procedure; --job-checked or interactive confirmation must establish that it is appropriate")
    target.add_argument("--order-ref", "--work-order", default="", help="Quality Order reference (e.g. QO123456); used in the disk-identifiable activity filename. This is not a work-order confirmation or erase approval.")
    target.add_argument("--part-number", default="", help="Physical/carrier part number checked against QO and any compatibility matrix")
    target.add_argument("--target-system", default="", help="Optional recorded destination-system name. Required system acceptance is separate from permitted local tests. Never a remote connection target")
    for setting in ("order-reviewed", "part-match", "system-match", "full-write-required"):
        target.add_argument("--" + setting, choices=("unknown", "yes", "no"), default="unknown", help="Operator attestation; not automatically measured or inferred")

    settings.add_argument("--policy-file", default="", help="Explicit trusted JSON restrictions/manual routes and exact site-reviewed part evidence; no executable actions or hard-safety bypass")
    preference_group = settings.add_mutually_exclusive_group()
    preference_group.add_argument("--preferences-file", default="", help="Explicit versioned defaults override the adopted operator profile; never saves target approval or skipped tests")
    preference_group.add_argument("--no-preferences", action="store_true", help="Use built-in settings without loading the adopted operator profile")
    settings.add_argument("--recover", dest="recover_path", default="", metavar="ID|PATH", help="Review matching historical job state or a legacy .recovery.json record; settings only, fresh approval, no old coverage credit")
    explore.add_argument("--list-systems", action="store_true", help="Show known required test systems without touching a device; not a procedure selector")
    explore.add_argument("--check-policy", action="store_true", help="Validate the selected policy file and print its digest; no device access")

    for name in ("serial", "id", "model", "vendor", "firmware", "protocol", "transport", "media"):
        identity.add_argument("--expect-" + name, default="", help="Require exact %s. A mismatch blocks testing." % name)
    identity.add_argument("--expect-rpm", type=int, default=None, help="Exact measured RPM; 0 for an SSD")
    identity.add_argument("--expect-logical", type=int, default=None, help="Exact logical sector bytes")
    identity.add_argument("--expect-physical", type=int, default=None, help="Exact physical sector bytes")
    identity.add_argument("--expect-size", type=text_formatting.parse_size, default=None, help="Exact exposed capacity in bytes")

    review.add_argument("--allow-destructive", action="store_true", help="Authorize the displayed procedure's metadata/payload changes after identity and work-order gates")
    review.add_argument("--yes", action="store_true", help="Accept the printed plan; never bypasses eligibility/identity gates")
    review.add_argument("--accept-optional-smart-gap", action="store_true", help="Compatibility acknowledgement of a reviewed telemetry limitation; never ignores identity/health/checksum errors or supplies missing evidence")
    review.add_argument("--plan-only", action="store_true", help="Print plan and stop; discovery is read-only")
    review.add_argument("--interactive", action="store_true", help="Review the drive, automatically derived procedure and work-order checks before starting")
    review.add_argument("--advanced", action="store_true", help="Open optional settings during the wizard")

    settings_module.add_setting_argument(procedure, "inventory_mode", flag="--inventory")
    settings_module.add_setting_argument(procedure, "inventory_timeout")
    settings_module.add_setting_argument(procedure, "inventory_argv", flag="--inventory-command", metavar="JSON-ARGV")
    settings_module.add_setting_argument(procedure, "self_test")
    settings_module.add_setting_argument(procedure, "sample_bytes", help_text="Maximum front/tail sample size, default 1GiB")
    settings_module.add_setting_argument(procedure, "scratch_bytes", help_text="Maximum temporary partition size, default 1GiB")
    procedure.add_argument("--discard", action="store_true", help="Optional final discard after an eligible SSD test, subject to device capability and site policy")
    procedure.add_argument("--remove", choices=("none", "scsi"), default="none", help="Optional OS detach of mapped local SCSI target only")
    procedure.add_argument("--hotplug-confirmed", action="store_true", help="Operator independently verified this exact slot supports live physical removal")
    procedure.add_argument("--slot", default="", help="Physical slot/bay recorded for optional removal")

    settings_module.add_setting_argument(recovery, "timeout", help_text="Per-workload soft deadline seconds, 0=automatic bound; child exit is still awaited")
    settings_module.add_setting_argument(recovery, "selftest_timeout", metavar="auto|SECONDS",
                        help_text="Default auto: device estimate +50%% +30 min, minimum 4 h / maximum 7 days; no estimate uses 4 h. Explicit seconds are never extended. Expiry is incomplete, not media failure")
    for name in ("poll_seconds", "heartbeat", "watch_seconds", "stall_seconds", "cooldown_seconds"):
        settings_module.add_setting_argument(recovery, name)
    settings_module.add_setting_argument(recovery, "max_temperature", metavar="off|auto|C",
                        help_text="Default off: record temperatures without temperature-triggered pause/stop. auto enables 55C HDD / 70C SSD workshop limits or a lower reported trip threshold; a positive Celsius value sets your limit. Enabled safeguards use mapped hwmon during I/O, otherwise boundary checks")
    recovery.add_argument("--step", action="store_true", help="Pause after each completed stage; Enter continues the approved plan, Ctrl+C opens quit controls; off by default")
    settings_module.add_setting_argument(recovery, "recovery", help_text="Auto (default): try distinct applicable safe alternatives or approved settled-range recovery; ask first or stop")
    settings_module.add_setting_argument(recovery, "retries", help_text="0..5 justified repeats of one command or interrupted extent; 0 still permits distinct alternatives")
    for name in ("fault_rounds", "fault_write_rounds", "fault_incident_seconds", "fault_regions", "fault_total_seconds"):
        settings_module.add_setting_argument(recovery, name)

    procedure.add_argument("--full-read-required", action="store_true", help="Require an additional full read on HDD; full compare satisfies this if selected")
    from . import surface_work
    for name in surface_work.FIELDS:
        settings_module.add_setting_argument(procedure, name)
    procedure.add_argument("--full-compare", action="store_true", help="Add full zero readback/comparison to the ordinary HDD write; off by default")
    procedure.add_argument("--preserve-data", action="store_true", help="Restrict this proposal to diagnostics and qualified full read; no writes, firmware-test starts, discard or detach. Required work not performed remains missing.")
    settings_module.add_setting_argument(procedure, "read_engine", help_text="SSD fio read engine; auto prefers available libaio, otherwise psync; io_uring explicit")
    settings_module.add_setting_argument(procedure, "read_engine_policy")
    settings_module.add_setting_argument(procedure, "read_depth", help_text="Async SSD queue depth 1..64; 0 adapts conservatively; synchronous engines use 1")
    procedure.add_argument("--set-step", action="append", type=settings_module.parse_step_selection, default=[], metavar="STEP=on|off|auto", help="Edit a procedure step; omitted required evidence prevents PASS")
    procedure.add_argument("--step-param", action="append", type=settings_module.parse_step_parameter, default=[], metavar="STEP.PARAMETER=VALUE", help="Set an operation-local typed parameter; use edit for supported names")

    explore.add_argument("--list-steps", action="store_true", help="Print operation IDs, effects and editable parameters without a device")
    doctor_group = explore.add_mutually_exclusive_group()
    doctor_group.add_argument("--doctor", action="store_true", help="Read-only host/tool report; does not access any target or install software")
    doctor_group.add_argument("--doctor-json", action="store_true", help="Machine-readable host/tool report on stdout; no target access or installation")

    settings_module.add_setting_argument(output, "color")
    settings_module.add_setting_argument(output, "audit_output", flag="--output",
                        help_text="none: silent; concise: procedure and progress; normal: disk-relevant commands/results (default); verbose: human native trace; debug: exact JSONL")
    settings_module.add_setting_argument(output, "progress")
    settings_module.add_setting_argument(output, "input_mode")
    log_group = output.add_mutually_exclusive_group()
    log_group.add_argument("--log", dest="log_path", nargs="?", const="", default=None, metavar="PATH", help="Choose a new private operator activity file; disk defaults are ORDER_BRAND_MODEL_SERIAL.log.txt in the verified operator home. Never overwrites existing files.")
    log_group.add_argument("--no-log", action="store_true", help="Disable the optional operator file. Private Debug and qualifying-job state remain independent and mandatory.")
    settings_module.add_setting_argument(output, "log_level", help_text="Operator file: none/concise/normal/verbose/debug; device-session default " + events_module.default_log_level(version_module.VERSION) + ". Internal Debug is independent and always on for managed sessions.")
    settings_module.add_setting_argument(output, "log_history")
    for directory in ("operator_log_dir", "internal_debug_dir", "recovery_state_dir", "qualification_report_dir"):
        settings_module.add_setting_argument(output, directory, metavar="DIR")

    output.add_argument("--control-terminal", action="store_true", help="Explicit human /dev/tty control channel for interactive --output debug; stdin must be that controlling terminal")
    output.add_argument("--report", dest="report_path", default=None, metavar="PATH",
                        help="Opt-in final qualification JSON file after an executed procedure; new private path outside the target, never overwritten. Delivery status is separate from the drive result")

    explore.add_argument("--simulate", choices=tuple(scenario_catalog.SCENARIOS), metavar="SCENARIO", default="", help="Use a fictional drive. See --list-scenarios for names.")
    explore.add_argument("--list-scenarios", action="store_true", help="List available simulations and exit")

    config_group = settings.add_mutually_exclusive_group()
    config_group.add_argument("--config-show", action="store_true", help=argparse.SUPPRESS)
    config_group.add_argument("--config-validate", action="store_true", help=argparse.SUPPRESS)
    config_group.add_argument("--config-template", action="store_true", help=argparse.SUPPRESS)
    config_group.add_argument("--config-save", action="store_true", help=argparse.SUPPRESS)
    config_group.add_argument("--config-reset", action="store_true", help=argparse.SUPPRESS)
    settings.add_argument("--apply", dest="config_apply", action="store_true",
                        help="For config save/reset only: deliberately apply the previewed profile change")
    settings.add_argument("--inspect-job", default="", metavar="ID|PATH",
                        help="Inspect one historical job record (device-free; no replay)")
    settings.add_argument("--job-json", action="store_true", help=argparse.SUPPRESS)
    settings.add_argument("--config-json", action="store_true", help=argparse.SUPPRESS)
    review.add_argument("--exception", dest="exception_requests", action="append", type=parse_exception_request, default=[], metavar="JSON",
                        help="Explicit scoped exception object: code, reference, reason, acknowledge:true, confirmation:'SERIAL REFERENCE'. Never overrides hard safety or format/security restrictions.")
    explore.add_argument("--version", action="version", version="disktest " + version_module.VERSION)
    return parser
