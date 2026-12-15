"""Typed setting registry, configuration validation and preference migration."""
import argparse
import dataclasses
import hashlib
import json
import os
import re
import stat
from dataclasses import dataclass
from typing import Tuple

from . import command_output
from . import constants
from . import disk_health
from . import events as events_module
from . import models
from . import operation_catalog
from . import policy_rules
from . import runtime_errors
from . import text_formatting
from . import value_parsing
from . import incidents, surface_work


def job_scope(config):
    """Facts and coverage certified by the work-order confirmation."""
    return tuple(getattr(config, name) for name in (
        "profile", "brand", "platform", "order_ref", "part_number", "order_reviewed",
        "part_match", "target_system", "system_match", "full_write_required", "policy_digest",
        "self_test", "self_test_origin", "sample_bytes", "scratch_bytes", "discard", "remove",
        *surface_work.FIELDS, "full_read_required", "full_compare", "preserve_data", "read_engine", "read_engine_policy", "read_depth",
        "fault_rounds", "fault_write_rounds", "fault_incident_seconds", "fault_regions", "fault_total_seconds")) + (
            json.dumps(config.step_overrides, sort_keys=True), json.dumps(config.step_parameters, sort_keys=True),
            json.dumps(config._classification_review, sort_keys=True))


# Shared CLI/editor parameter metadata. Values are parsed by ordinary Python
# functions; configuration cannot provide executable expressions or commands.
PARAMETERS = {
    "sample_bytes": ("Maximum verified sample bytes", "size", None),
    "scratch_bytes": ("Temporary partition bytes", "scratch", None),
    "timeout": ("Workload deadline seconds (0 = automatic)", "seconds", None),
    "selftest_timeout": ("Self-test wait (auto or seconds)", "selftest", None),
    "poll_seconds": ("Self-test polling interval seconds", "positive", None),
    "read_engine": ("Full-read fio engine", "choice", ("auto", "psync", "libaio", "io_uring")),
    "read_depth": ("Read queue depth (0 = automatic, maximum 64)", "depth", None),
}


@dataclass(frozen=True)
class SettingSpec:
    """Code-owned typed input shared by CLI choices, preferences and editors.

    This schema describes selections, never approval or policy. Persistable
    fields are an explicit allowlist; adding a Config attribute cannot make it
    eligible for a preferences file by accident.
    """
    name: str
    label: str
    kind: str
    choices: Tuple[str, ...] = ()
    help_text: str = ""
    persistent: bool = False
    menu_label: str = ""


SETTING_SPECS = (
    SettingSpec("surface_action", "Extended surface action", "choice",
                ("auto", "read", "write", "compare", "write-compare", "smart-long", "skip"),
                "SMART Long requests an extended internal test instead of host coverage. Write and write-compare erase data. Compare needs an approved zero write. Skip keeps the other checks."),
    SettingSpec("surface_area", "Surface areas", "choice", ("full", "key", "distributed"),
                "Full disk, five logical positions or rotating windows across up to 64 bands."),
    SettingSpec("surface_cycles", "Surface cycles (0 for time only)", "budget", help_text=
                "Stop after this many traversals (default 1). Set to 0 for a time-only test."),
    SettingSpec("surface_seconds", "Active surface seconds (0 for cycles only)", "budget", help_text=
                "Active seconds. With no explicit cycle goal, use time alone. With both, stop at the first limit. Finish the in-flight checkpoint."),
    SettingSpec("surface_minimum", "Minimum coverage", "choice", ("fast", "full"),
                "FAST permits a deliberate early finish on eligible orders. FULL requires a complete traversal."),
    SettingSpec("self_test", "Drive self-tests", "choice", ("short", "long", "both", "none"),
                "The default uses an applicable short test and supported long fallback if no full host pass completes. An explicit short, long or both choice requires those results even if unavailable or turned off. none withdraws the global request; independent procedure, site and step requirements remain."),
    SettingSpec("sample_bytes", "Maximum bytes per verified sample", "parameter", help_text=
                "Limits each small write/compare sample, not the full-disk read or HDD zero-write coverage. Use e.g. 1GiB."),
    SettingSpec("scratch_bytes", "Maximum temporary partition size", "parameter", help_text=
                "Contains temporary ext4 metadata and permitted samples. Existing disk layout is destroyed even for a small partition. Use e.g. 1GiB."),
    SettingSpec("read_engine", PARAMETERS["read_engine"][0], "parameter", PARAMETERS["read_engine"][2],
                "auto uses an available supported engine; psync uses depth 1. Per-step overrides are shown in the step editor.", True, "Read engine"),
    SettingSpec("read_engine_policy", "Full-read engine selection", "choice", ("preferred", "strict"),
                "Preferred allows an explicitly disclosed eligible alternative. Strict requires the approved backend and engine; no runtime engine substitution. Auto can choose an initially qualified route in either policy.", True),
    SettingSpec("read_depth", PARAMETERS["read_depth"][0], "parameter", help_text=
                "0 selects a conservative automatic depth; synchronous psync accepts only 0 or 1.", persistent=True, menu_label="Queue depth"),
    SettingSpec("timeout", PARAMETERS["timeout"][0], "parameter", help_text=
                "0 selects the automatic bound. A deadline never proves a worker exited or undoes a partial write.", menu_label="Workload deadline"),
    SettingSpec("selftest_timeout", "Self-test wait limit (auto or seconds)", "parameter", help_text=
                "auto uses the device estimate plus 50% and 30 minutes, at least 4 hours and at most 7 days. Explicit seconds are never silently extended.", menu_label="Self-test wait"),
    SettingSpec("poll_seconds", PARAMETERS["poll_seconds"][0], "parameter", help_text=
                "Interval between read-only self-test status queries; must be positive.", menu_label="Self-test polling"),
    SettingSpec("heartbeat", "Progress/status interval seconds", "positive", help_text=
                "Status reporting interval; must be positive. This does not change coverage.", persistent=True, menu_label="Status updates"),
    SettingSpec("watch_seconds", "Target observation interval seconds (1..60)", "watch", help_text=
                "Recheck target identity and current consumers during work. Accepted range: 1 through 60 seconds.", persistent=True, menu_label="Target/use checks"),
    SettingSpec("stall_seconds", "No byte progress limit seconds (0 disables)", "seconds", help_text=
                "Applies after a transfer reports bytes. Repeated messages are not progress; paused time is excluded.", persistent=True, menu_label="No-progress timeout"),
    SettingSpec("cooldown_seconds", "Total idle cooling budget seconds (0 disables waiting)", "seconds", help_text=
                "Wait only at safe boundaries while rechecking identity and health. Zero disables waiting, not the enabled threshold; never restarts a write.", persistent=True),
    SettingSpec("max_temperature", "Temperature safeguards (off, auto, or Celsius)", "temperature", help_text=
                "off records temperatures without temperature-triggered pauses or stops. auto enables 55C HDD / 70C SSD workshop limits, tightened by a lower reported trip threshold. A positive Celsius number sets your limit. These are workshop settings, not universal manufacturer ratings.", persistent=True),
    SettingSpec("recovery", "Recovery strategy", "choice", ("auto", "ask", "stop"),
                "auto tries applicable safe alternatives and approved settled-range recovery; ask requests consent; stop adds no optional recovery. Ambiguous mutations are never replayed.", True),
    SettingSpec("retries", "Repeat limit for one command or interrupted extent", "retries", help_text=
                "0–5 justified repeat attempts. Distinct useful alternatives and bounded state polling are not retries. Zero forbids repeats, not alternatives; select Stop to disable recovery.", persistent=True, menu_label="Repeat limit"),
    SettingSpec("fault_rounds", "Fault investigation rounds (0..10)", "fault-limit", persistent=True),
    SettingSpec("fault_write_rounds", "Conditional local write rounds (0..10)", "fault-limit", persistent=True),
    SettingSpec("fault_incident_seconds", "Maximum fault incident seconds (0..1800)", "fault-limit", persistent=True),
    SettingSpec("fault_regions", "Maximum investigated regions (0..64)", "fault-limit", persistent=True),
    SettingSpec("fault_total_seconds", "Additional fault recovery seconds (0..14400)", "fault-limit", persistent=True),
    SettingSpec("audit_output", "Display detail", "choice", events_module.DISPLAY_LEVELS,
                "concise: procedure and progress; normal: key native commands and results; verbose: human technical trace; debug: exact JSONL events. File log level is independent.", True),
    SettingSpec("log_level", "Log detail", "choice", events_module.LOG_LEVELS,
                "Optional operator activity file; None disables only this file. An explicit destination enables recording. The private internal Debug journal always records the entire session. Changes require a settled segment.", True),
    SettingSpec("log_history", "Activity-file history", "choice", events_module.LOG_HISTORY_MODES,
                "append records every distinct sampled state; display retains the logical terminal buffer at the selected level. Both append to private files without rewriting. Internal Debug is unaffected.", True),
    SettingSpec("operator_log_dir", "Operator activity directory", "directory", help_text=
                "Absolute path or ~/ relative to the verified operator home. Sets the suggested location only; does not enable activity recording.", persistent=True),
    SettingSpec("internal_debug_dir", "Private Debug directory", "directory", help_text=
                "Absolute path or ~/ relative to the verified operator home. Required private machine evidence remains enabled.", persistent=True),
    SettingSpec("recovery_state_dir", "Durable job-state directory", "directory", help_text=
                "Absolute path or ~/ relative to the verified operator home. Required persistent off-target storage for a qualifying job.", persistent=True),
    SettingSpec("qualification_report_dir", "Qualification report directory", "directory", help_text=
                "Absolute path or ~/ relative to the verified operator home. Directs suggested reports only; an explicit file overrides it.", persistent=True),
    SettingSpec("progress", "Progress display", "choice", ("auto", "plain"),
                "auto updates one row where supported and adapts to window changes; plain appends each distinct sampled state. Activity-file history is independent.", True),
    SettingSpec("color", "Terminal colour", "choice", ("auto", "always", "never"),
                "auto uses colour only on a supported terminal and honours NO_COLOR. Text labels retain meaning without colour.", True),
    SettingSpec("inventory_mode", "Startup advisory inventory", "choice", constants.INVENTORY_MODES,
                "Auto uses native lsblk, then bounded kernel metadata. Explicit external providers remain independent advisory listings. None disables advisory only, not target discovery.", True),
    SettingSpec("inventory_argv", "Custom inventory argument list", "argv", help_text=
                "JSON array of literal arguments, including an executable path or name. Custom providers run without elevated disk authority; shell syntax is not evaluated. Empty list means no configured command.", persistent=True),
    SettingSpec("inventory_timeout", "Inventory deadline seconds (0.1..30)", "inventory-seconds",
                help_text="Five seconds by default per advisory route. A deadline is not proof of worker settlement.", persistent=True),
    SettingSpec("input_mode", "Input mode", "choice", ("auto", "keyboard", "line"),
                "auto uses visible keyboard focus on a supported terminal; line uses labels followed by Enter. keyboard falls back to line input when terminal capabilities are unavailable. Colour does not control navigation.", True),
)


SETTING_BY_NAME = {spec.name: spec for spec in SETTING_SPECS}

# Nonpersistable Boolean procedure selections are also code-owned. They must
# not be accepted as truthy strings at the canonical (non-CLI) boundary.
BOOLEAN_SELECTIONS = {
    "step": "Pause after completed stages", "full_read_required": "Additional full logical read",
    "full_compare": "Full zero readback/comparison", "discard": "Final SSD discard",
    "preserve_data": "Preserve data",
}
SELECTION_FIELDS = frozenset(SETTING_BY_NAME) | frozenset(BOOLEAN_SELECTIONS)
ORIGIN_LABELS = {
    "continuation": "live continuation restriction",
    "invocation": "explicit invocation", "preferences": "preference file",
    "editor": "interactive selection", "restored": "restored selection; earlier origin unavailable",
    "derived-invocation": "derived from explicit invocation",
    "derived-preferences": "derived from preference file",
    "launcher": "launcher configured provider", "launcher-managed": "launcher managed Adaptive",
    "launcher-none": "launcher configured default", "launcher-legacy": "legacy launcher advisory attempted",
}


def known_origin_field(name):
    if name in SELECTION_FIELDS:
        return True
    parts = name.split(".")
    return (len(parts) in (2, 3) and parts[0] == "step" and
            parts[1] in operation_catalog.OPERATION_BY_KEY and
            (len(parts) == 2 or parts[2] in operation_catalog.OPERATION_BY_KEY[parts[1]].parameters))


def record_origin(config, name, origin):
    """Record current attribution, not prior approval; use copy-on-write."""
    if not known_origin_field(name) or origin not in ORIGIN_LABELS:
        raise runtime_errors.CheckError("Selection origin is outside its declared field/source contract")
    config._selection_origins = {**config._selection_origins, name: origin}


def explicit_selection_origins(config, parser, supplied):
    """Record accepted CLI options even when equal to their release defaults."""
    explicit = {action.dest for action in parser._actions if supplied.intersection(action.option_strings)}
    for name in sorted(explicit.intersection(SELECTION_FIELDS)):
        record_origin(config, name, "invocation")
    for key in config.step_overrides:
        record_origin(config, "step." + key, "invocation")
    for key, parameters in config.step_parameters.items():
        for name in parameters:
            record_origin(config, "step." + key + "." + name, "invocation")
    return explicit


def selection_origin(config, name):
    """Descriptive provenance, with no guess for programmatic nondefault values."""
    if name == "self_test":
        if config.self_test_origin == "default" and config.self_test != "short":
            return "selection; input origin unspecified"
        return SELF_TEST_ORIGINS[config.self_test_origin]
    if name == "log_level":
        return config.log_origin
    origin = getattr(config, "_selection_origins", {}).get(name)
    if origin is not None:
        return ORIGIN_LABELS[origin]
    if name == "inventory_mode" and config.inventory_origin != "release default":
        return config.inventory_origin
    if name.startswith("step."):
        parts = name.split(".")
        if len(parts) == 2:
            return ("selection; input origin unspecified" if parts[1] in config.step_overrides
                    else "adaptive procedure default")
        if parts[2] in config.step_parameters.get(parts[1], {}):
            return "selection; input origin unspecified"
        return "global selection (" + selection_origin(config, parts[2]) + ")"
    if getattr(config, name) == getattr(models.Config(), name):
        return "release default"
    return "selection; input origin unspecified"


def selection_metadata(config, name):
    """One selected/default/origin/material record for CLI and editor output."""
    spec = SETTING_BY_NAME.get(name)
    material = name in models.MATERIAL_PARAMETER_FIELDS
    return {"name": name, "label": spec.label if spec else BOOLEAN_SELECTIONS[name],
            "value": getattr(config, name), "default": getattr(models.Config(), name),
            "origin": selection_origin(config, name), "kind": spec.kind if spec else "boolean",
            "unit": setting_unit(spec) if spec else "", "material_plan_parameter": material,
            "scope": "advisory" if name.startswith("inventory_") else
                     "procedure" if material else "evidence destination" if spec and spec.kind == "directory" else "presentation/status",
            "default_strategy": "release version" if name == "log_level" else "declared setting",
            "choices": list(spec.choices) if spec else [False, True],
            "help": spec.help_text if spec else ""}


SELF_TEST_ORIGINS = {
    "default": "procedure default",
    "invocation": "explicit invocation",
    "editor": "interactive selection",
    "restored": "restored selection; earlier origin unavailable",
}


def self_test_selection(config):
    origin = SELF_TEST_ORIGINS[config.self_test_origin]
    if config.self_test_origin == "default" and config.self_test != "short":
        origin = "selection; input origin unspecified"
    return "%s (%s)" % (config.self_test, origin)


PREFERENCE_CHOICES = {spec.name: spec.choices for spec in SETTING_SPECS
                      if spec.persistent and spec.kind == "choice"}


def setting_value(name, value):
    """Parse one selection without mutating Config or granting authority."""
    spec = SETTING_BY_NAME[name]
    if isinstance(value, bool):
        raise runtime_errors.CheckError("A Boolean is not a numeric/choice setting")
    if spec.kind == "choice":
        if value not in spec.choices:
            raise runtime_errors.CheckError("Choose " + ", ".join(spec.choices))
        return value
    if spec.kind == "argv":
        if isinstance(value, str):
            if len(value) > 16384:
                raise runtime_errors.CheckError("Inventory argument list exceeds its bound")
            try:
                value = json.loads(value)
            except (ValueError, RecursionError) as exc:
                raise runtime_errors.CheckError("Enter a JSON array of literal arguments") from exc
        if (not isinstance(value, (list, tuple)) or len(value) > 32 or
                any(type(item) is not str or len(item) > 4096 or
                    any(ord(character) < 32 or ord(character) == 127 or
                        0xD800 <= ord(character) <= 0xDFFF for character in item)
                    for item in value) or sum(len(item) for item in value) > 8192 or
                (value and (not value[0] or value[0].startswith("-")))):
            raise runtime_errors.CheckError("Inventory arguments require a bounded literal string array and nonempty executable")
        return tuple(value)
    if spec.kind == "directory":
        from . import destinations
        return destinations.directory_selection(value)
    if spec.kind == "parameter":
        return parameter_value(name, value)
    if spec.kind == "temperature":
        if type(value) not in (str, int, float):
            raise runtime_errors.CheckError("Temperature preference must be off, auto or a positive Celsius number")
        return value_parsing.parse_temperature_limit(value)
    if spec.kind == "budget":
        bound = 1000000 if name == "surface_cycles" else 31536000
        return bounded_setting_integer(value, bound, name + " must be a whole number from 0 to " + str(bound))
    if spec.kind == "fault-limit":
        return bounded_setting_integer(value, incidents.LIMITS[name], name + " is outside its integer bound")
    if spec.kind == "retries":
        return bounded_setting_integer(value, 5, "Diagnostic retries must be an integer from 0 through 5")
    number = value_parsing.finite_number(value, spec.kind == "seconds")
    if spec.kind == "inventory-seconds" and not 0.1 <= number <= 30:
        raise runtime_errors.CheckError("Inventory deadline must be 0.1 through 30 seconds")
    if spec.kind == "watch" and not 1 <= number <= 60:
        raise runtime_errors.CheckError("Target observation interval must be from 1 through 60 seconds")
    return number


def validate_setting_canonical(name, value):
    """Validate an already parsed setting without normalizing its type or meaning.

    Input parsers may accept text such as ``auto`` or ``1GiB``. Internal config
    values must instead have their canonical types, with exact integer sizes.
    The same registered choices and numeric parsers own both boundaries.
    """
    spec = SETTING_BY_NAME[name]
    if spec.kind == "argv":
        if type(value) is not tuple or setting_value(name, value) != value:
            raise runtime_errors.CheckError("Inventory arguments must be a canonical tuple")
        return
    if spec.kind == "directory":
        setting_value(name, value)
        return
    if spec.kind == "parameter":
        return validate_parameter_canonical(name, value)
    if spec.kind == "temperature":
        if value is None:
            return
        if type(value) not in (int, float):
            raise runtime_errors.CheckError(name + " must be a finite nonnegative number or automatic")
        value_parsing.finite_number(value, True)
        return
    if spec.kind == "choice":
        if type(value) is not str or value not in spec.choices:
            raise runtime_errors.CheckError(name + ": choose " + ", ".join(spec.choices))
        return
    if spec.kind in ("retries", "fault-limit", "budget"):
        if type(value) is not int:
            raise runtime_errors.CheckError(name + " must be an exact integer")
    elif type(value) not in (int, float):
        raise runtime_errors.CheckError(name + " must be numeric seconds, not text or a Boolean")
    setting_value(name, value)


def setting_display(config, name):
    value = getattr(config, name)
    if name == "inventory_argv":
        return json.dumps(list(value), ensure_ascii=True)
    if name == "max_temperature":
        return disk_health.temperature_setting(config)
    if name in ("sample_bytes", "scratch_bytes"):
        return text_formatting.readable_bytes(value)
    if name in ("timeout", "selftest_timeout", "read_depth") and not value:
        return "auto"
    if name in ("timeout", "selftest_timeout", "poll_seconds", "heartbeat", "watch_seconds", "stall_seconds", "cooldown_seconds", "inventory_timeout"):
        return ("off" if name == "stall_seconds" else "no waiting") if not value else "%g s" % value
    return str(value)


def add_setting_argument(parser, name, flag=None, help_text=None, metavar=None):
    """Expose the same typed field without a second CLI choice/default map."""
    spec = SETTING_BY_NAME[name]
    def parse(text):
        try:
            return setting_value(name, text)
        except runtime_errors.CheckError as exc:
            raise argparse.ArgumentTypeError(str(exc))
    options = {"dest": name, "default": getattr(models.Config(), name), "type": parse,
               "help": help_text or spec.help_text}
    if spec.choices:
        options["choices"] = spec.choices
    if metavar:
        options["metavar"] = metavar
    return parser.add_argument(flag or "--" + name.replace("_", "-"), **options)


class PreferenceSelections(dict):
    """Validated values plus a visible semantic-migration obligation."""
    log_choice_required = False
    migration_notice = ''


def read_preferences_file(filename, *, adopted=False):
    """Read opt-in presentation/performance defaults; never authority or identity.

    Preferences are intentionally not site policy. Even a changed preference
    cannot persist a device, approval, skip, brand exception or destructive flag.
    """
    from . import destinations
    identity = destinations.verified_account()
    path, fd = destinations.read_prefs_descriptor(filename, identity, adopted=adopted)
    try:
        before = os.fstat(fd)
        if not stat.S_ISREG(before.st_mode) or before.st_size > 65536:
            raise runtime_errors.CheckError("Preferences must be a regular UTF-8 JSON file of at most 64KiB")
        raw = b""
        while len(raw) <= 65536:
            part = os.read(fd, min(16384, 65537 - len(raw)))
            if not part:
                break
            raw += part
        after = os.fstat(fd)
        if len(raw) > 65536 or (before.st_size, before.st_mtime_ns, before.st_ctime_ns) != (after.st_size, after.st_mtime_ns, after.st_ctime_ns):
            raise runtime_errors.CheckError("Preferences changed during reading or exceeded the size limit")
    finally:
        os.close(fd)
    try:
        document = command_output.parse_json(models.CommandResult(["preferences", path], 0, raw.decode("utf-8", "strict")))
    except UnicodeError as exc:
        raise runtime_errors.CheckError("Preferences are not valid UTF-8: " + str(exc))
    if not isinstance(document, dict) or set(document) != {"schema_version", "preferences"} or type(document["schema_version"]) is not int or document["schema_version"] not in (1, 2, 3, 4):
        raise runtime_errors.CheckError("Preferences require schema_version 1, 2, 3 or 4 and a preferences object")
    if adopted and document["schema_version"] != 4:
        raise runtime_errors.CheckError("An adopted profile must use schema 4; use an explicit --preferences-file or config save/reset")
    values = document["preferences"]
    allowed = {spec.name for spec in SETTING_SPECS if spec.persistent}
    if not isinstance(values, dict) or set(values) - allowed:
        raise runtime_errors.CheckError("Preferences may set only registered display, timing, recovery, read performance and advisory inventory settings; identity, approval and procedure skips are never persisted")
    if document["schema_version"] < 4 and any(SETTING_BY_NAME[name].kind == "directory" for name in values):
        raise runtime_errors.CheckError("Evidence directory selections require preference schema 4")
    parsed = PreferenceSelections()
    if document['schema_version'] == 1 and 'log_level' in values:
        parsed.log_choice_required = True
        parsed.migration_notice = ('Legacy preferences stored log detail separately from enablement. '
            'RC3 logging defaults on; select --log-level explicitly or choose the wizard level. '
            'Existing text debug files are never appended with JSONL.')
    for name, value in values.items():
        if document['schema_version'] == 1 and name in ('audit_output', 'log_level') and isinstance(value, str):
            value = {'readable': 'concise', 'native': 'verbose'}.get(value, value)
        if name in incidents.LIMITS and type(value) is not int:
            raise runtime_errors.CheckError("Fault limits must be exact integers")
        if name == "retries" and type(value) is not int:
            raise runtime_errors.CheckError("Preference retries must be an integer from 0 through 5")
        parsed[name] = setting_value(name, value)
    if document['schema_version'] < 3 and 'retries' in parsed:
        # Earlier files used zero to disable all optional recovery. Preserve
        # that choice; newer files distinguish Stop from zero repeats.
        if parsed['retries'] == 0:
            parsed['recovery'] = 'stop'
        parsed.migration_notice = (parsed.migration_notice + ' ' if parsed.migration_notice else '') + (
            'Legacy diagnostic retries now limit repeats of the same command or extent. '
            'A legacy zero is migrated to recovery Stop; explicit invocation choices still win.')
    return parsed, hashlib.sha256(raw).hexdigest(), path


def apply_preferences(config, parser, supplied, allowed=None):
    """Resolve a verified preference file once; explicit flags always win."""
    preferences = PreferenceSelections()
    if config.no_preferences:
        return preferences
    adopted = not config.preferences_file
    if adopted:
        from . import destinations
        candidate = str(destinations.profile_path(destinations.verified_account()))
        if not os.path.lexists(candidate):
            return preferences
        config.preferences_file = candidate
    preferences, config.preferences_digest, config.preferences_file = read_preferences_file(config.preferences_file, adopted=adopted)
    explicit = {action.dest for action in parser._actions if supplied.intersection(action.option_strings)}
    for name, value in preferences.items():
        if name not in explicit and (allowed is None or name in allowed):
            setattr(config, name, value)
            record_origin(config, name, "preferences")
    return preferences


def resolve_inventory_preference(config, supplied, preferences, environ=None):
    """Resolve advisory defaults, never target authority or proof of settlement."""
    environment = os.environ if environ is None else environ
    if "--inventory" in supplied or "--inventory-command" in supplied:
        config.inventory_origin = "explicit invocation"
        if "--inventory" not in supplied and config.inventory_argv:
            config.inventory_mode = "custom"
            record_origin(config, "inventory_mode", "derived-invocation")
    elif "inventory_mode" in preferences or "inventory_argv" in preferences:
        config.inventory_origin = "preference file"
        if "inventory_mode" not in preferences and config.inventory_argv:
            config.inventory_mode = "custom"
            record_origin(config, "inventory_mode", "derived-preferences")
    else:
        marker = environment.get("DISKTEST_ADVISORY_DEFAULT")
        origins = {"none:configured": "launcher configured default",
                   "none:legacy-listing": "legacy launcher advisory attempted"}
        if marker in origins:
            config.inventory_mode = "none"
            config.inventory_origin = origins[marker]
            record_origin(config, "inventory_mode", "launcher-none" if marker == "none:configured" else "launcher-legacy")
        elif environment.get("DISKTEST_ADVISORY_PROVIDER"):
            try:
                provider = json.loads(environment["DISKTEST_ADVISORY_PROVIDER"])
                if not isinstance(provider, dict) or set(provider) != {"argv", "ownership"} or provider["ownership"] not in ("external", "managed"):
                    raise ValueError("invalid provider descriptor")
                argv = setting_value("inventory_argv", provider["argv"])
                if not argv:
                    raise ValueError("empty provider")
            except (ValueError, RecursionError, runtime_errors.CheckError):
                return  # An inherited hint cannot disable independent inventory.
            config.inventory_mode = "auto"
            config.inventory_argv = argv
            config.inventory_origin = ("launcher managed Adaptive" if provider["ownership"] == "managed" else "launcher configured provider")
            origin = "launcher-managed" if provider["ownership"] == "managed" else "launcher"
            record_origin(config, "inventory_mode", origin)
            record_origin(config, "inventory_argv", origin)


def preference_report(config, action):
    """Data-only resolved values and origins; never a target or authority."""
    rows = [selection_metadata(config, spec.name) for spec in SETTING_SPECS if spec.persistent]
    from . import destinations
    identity = destinations.verified_account()
    for row in rows:
        if row["kind"] == "directory":
            row.update(effective_directory=str(destinations.resolve_directory(row["name"], config, identity)),
                       directory_scope="proposed; no target selected", verified_owner_uid=identity["uid"])
    return {"schema_version": 1, "report_type": "resolved_preferences", "action": action,
            "preferences_file": config.preferences_file or None,
            "preferences_sha256": config.preferences_digest or None,
            "settings": rows, "target_accessed": False,
            "operation_authorization": False, "physical_qualification": False}


def setting_unit(spec):
    kind = PARAMETERS[spec.name][1] if spec.kind == "parameter" else spec.kind
    if kind in ("seconds", "positive", "selftest", "watch", "inventory-seconds"):
        return "seconds"
    return {"size": "bytes", "scratch": "bytes", "depth": "requests", "temperature": "Celsius",
            "retries": "attempts", "argv": "literal argument array"}.get(kind, "")


def preference_template(config, preferences, explicit):
    """A valid editable preference file, never an invocation or authority export.

    Leave the release log choice unset unless the operator deliberately supplied
    a value; --no-log suppresses this helper's journal, not a future operation.
    Launcher environment hints are not copied into a portable preference file.
    """
    defaults = models.Config()
    values = {}
    for spec in SETTING_SPECS:
        if not spec.persistent:
            continue
        name = spec.name
        selected = name in explicit or name in preferences
        if name == "inventory_mode" and ("inventory_argv" in explicit or "inventory_argv" in preferences):
            selected = True
        if not selected:
            continue
        if name == "log_level" and "log_level" not in explicit:
            value = preferences.get(name, getattr(defaults, name))
        else:
            value = getattr(config, name)
        if name == "max_temperature":
            value = "auto" if value is None else "off" if value == 0 else value
        elif spec.kind == "argv":
            value = list(value)
        setting_value(name, value)
        values[name] = value
    return {"schema_version": 4, "preferences": values}


def bounded_setting_integer(value, maximum, message):
    """Reject out-of-range input before CPython-dependent decimal conversion.

    Preserve ordinary and zero-padded ASCII digit input, including on Python
    versions with an integer-string conversion limit. Do not coerce booleans
    or floating-point values into integers.
    """
    if type(value) is int:
        if 0 <= value <= maximum:
            return value
        raise runtime_errors.CheckError(message)
    if type(value) is not str or not re.fullmatch(r"[0-9]+", value):
        raise runtime_errors.CheckError(message)
    digits = value.lstrip("0") or "0"
    if len(digits) > len(str(maximum)) or int(digits) > maximum:
        raise runtime_errors.CheckError(message)
    return int(digits)


def parameter_value(name, value):
    if name not in PARAMETERS:
        raise runtime_errors.CheckError("Unknown parameter " + name)
    if isinstance(value, bool):
        raise runtime_errors.CheckError("A Boolean is not a numeric/choice parameter")
    kind, choices = PARAMETERS[name][1:]
    if kind == "choice":
        if value not in choices:
            raise runtime_errors.CheckError("Choose " + ", ".join(choices))
        return value
    if kind in ("size", "scratch"):
        parsed = text_formatting.parse_size(value)
        if kind == "scratch" and parsed < 32 * constants.MIB:
            raise runtime_errors.CheckError("Temporary ext4 partition must be at least 32MiB")
        return parsed
    if kind == "depth":
        return bounded_setting_integer(value, 64, "Queue depth must be an integer from 0 through 64")
    if kind == "selftest":
        return 0.0 if type(value) in (int, float) and value == 0 else value_parsing.parse_selftest_timeout(value)
    return value_parsing.finite_number(value, kind == "seconds")


def validate_parameter_canonical(name, value):
    """Check the canonical side of a code-owned operation parameter."""
    if name not in PARAMETERS:
        raise runtime_errors.CheckError("Unknown parameter " + name)
    kind, choices = PARAMETERS[name][1:]
    if kind == "choice":
        if type(value) is not str or value not in choices:
            raise runtime_errors.CheckError(name + ": choose " + ", ".join(choices))
    elif kind in ("size", "scratch", "depth"):
        if type(value) is not int:
            raise runtime_errors.CheckError(name + " must be an exact integer")
        parameter_value(name, value)
    else:
        if type(value) not in (int, float):
            raise runtime_errors.CheckError(name + " must be numeric seconds, not text or a Boolean")
        parameter_value(name, value)


def step_config(config, key):
    """Resolve one operation into detached immutable settings and snapshots."""
    values = {}
    if key in ("prepare", "front", "filesystem", "teardown"):
        prepare = config.step_parameters.get("prepare", {})
        if "scratch_bytes" in prepare:
            values["scratch_bytes"] = prepare["scratch_bytes"]
    values.update(config.step_parameters.get(key, {}))
    if isinstance(config, models.EffectiveOperationSettings) and not values:
        return config
    fields = {item.name: getattr(config, item.name) for item in dataclasses.fields(models.ProcedureContext)}
    fields.update(values)
    return models.EffectiveOperationSettings(**fields)


def parse_step_selection(value):
    parts = str(value).split("=", 1)
    if len(parts) != 2 or parts[0] not in operation_catalog.OPERATION_BY_KEY or parts[1] not in ("on", "off", "auto"):
        raise argparse.ArgumentTypeError("Use STEP=on|off|auto; steps: " + ", ".join(operation_catalog.OPERATION_BY_KEY))
    if parts[0] in ("baseline", "post", "teardown") and parts[1] == "off":
        raise argparse.ArgumentTypeError("Identity/final evidence and required cleanup cannot be disabled")
    if parts[0] == "remove" and parts[1] == "on":
        raise argparse.ArgumentTypeError("Removal requires --remove scsi plus confirmed slot/hotplug settings")
    return parts


def parse_step_parameter(value):
    match = re.fullmatch(r"([a-z]+)\.([a-z_]+)=(.+)", str(value))
    if not match or match[1] not in operation_catalog.OPERATION_BY_KEY or match[2] not in operation_catalog.OPERATION_BY_KEY[match[1]].parameters:
        raise argparse.ArgumentTypeError("Use STEP.PARAMETER=VALUE for a parameter shown by edit")
    try:
        return match[1], match[2], parameter_value(match[2], match[3])
    except (runtime_errors.CheckError, argparse.ArgumentTypeError) as exc:
        raise argparse.ArgumentTypeError(str(exc))


def validate_read_settings(engine, depth, context="Read settings"):
    if engine not in PARAMETERS["read_engine"][2] or type(depth) is not int or not 0 <= depth <= 64:
        raise runtime_errors.CheckError(context + ": read engine/depth is invalid; queue depth must be 0 through 64")
    if engine == "psync" and depth not in (0, 1):
        raise runtime_errors.CheckError(context + ": psync is synchronous and cannot use queue depth above 1")


def validate_config(config, device=None):
    if type(config.self_test_origin) is not str or config.self_test_origin not in SELF_TEST_ORIGINS:
        raise runtime_errors.CheckError("Self-test request origin is not recognized")
    invocation = not isinstance(config, models.EffectiveOperationSettings)
    names = {item.name for item in dataclasses.fields(config)}
    booleans = set(BOOLEAN_SELECTIONS) | {"allow_destructive", "yes", "audited", "hotplug_confirmed",
        "accept_optional_smart_gap", "plan_only", "interactive", "log_setup_done", "log_explicit",
        "control_terminal", "advanced"}
    for name in sorted(booleans & names):
        if type(getattr(config, name)) is not bool:
            raise runtime_errors.CheckError(name + " must be a Boolean")
    if "_selection_origins" in names:
        origins = config._selection_origins
        if (type(origins) is not dict or any(type(name) is not str or not known_origin_field(name) or
                type(origin) is not str or origin not in ORIGIN_LABELS for name, origin in origins.items())):
            raise runtime_errors.CheckError("Selection origin map contains unknown field or source")
    for spec in SETTING_SPECS:
        if spec.name not in names:
            continue  # Invocation-only values are validated at their own boundary.
        try:
            validate_setting_canonical(spec.name, getattr(config, spec.name))
        except argparse.ArgumentTypeError as exc:
            raise runtime_errors.CheckError(spec.name + ": " + str(exc)) from exc
    if invocation:
        if config.log_level == 'none' and config.log_path is not None:
            raise runtime_errors.CheckError("An explicit log path conflicts with log level none")
        if config.report_path is not None and (not isinstance(config.report_path, str) or not config.report_path.strip()
                or len(config.report_path) > 8192 or any(not char.isprintable() for char in config.report_path)
                or config.report_path.endswith(os.sep)):
            raise runtime_errors.CheckError("Report destination must be a bounded nonempty filename without control characters")
    if config.job_check not in ("unknown", "yes", "no"):
        raise runtime_errors.CheckError("Work-order confirmation must be unknown, yes or no")
    if config.profile not in ("auto",) + constants.PROFILES:
        raise runtime_errors.CheckError("Unknown internal executor scope")
    if config.platform not in policy_rules.platform_catalog(config):
        raise runtime_errors.CheckError("Unknown intended system; use --list-systems before selecting a device")
    for name in ("order_reviewed", "part_match", "system_match", "full_write_required"):
        if getattr(config, name) not in ("unknown", "yes", "no"):
            raise runtime_errors.CheckError(name + " must be unknown, yes or no")
    for name in ("order_ref", "part_number", "target_system", "brand"):
        value = getattr(config, name)
        if not isinstance(value, str) or len(value) > 2000 or any(ord(c) < 32 or ord(c) == 127 for c in value):
            raise runtime_errors.CheckError(name + " must be bounded text without control characters")
    if device is not None and disk_health.conventional_block_length(device.logical) and config.sample_bytes < device.logical:
        raise runtime_errors.CheckError("Sample must contain at least one whole logical sector")
    validate_read_settings(config.read_engine, config.read_depth)
    if not isinstance(config.step_overrides, dict) or not isinstance(config.step_parameters, dict):
        raise runtime_errors.CheckError("Step selections/parameters must be mappings")
    surface_work.check(config)
    for key, state in config.step_overrides.items():
        parse_step_selection(str(key) + "=" + str(state))
    for key, parameters in config.step_parameters.items():
        if key not in operation_catalog.OPERATION_BY_KEY or not isinstance(parameters, dict):
            raise runtime_errors.CheckError("Unknown operation/parameter mapping")
        for name, value in parameters.items():
            if name not in operation_catalog.OPERATION_BY_KEY[key].parameters:
                raise runtime_errors.CheckError("Invalid typed parameter for " + key + "." + name)
            try:
                validate_parameter_canonical(name, value)
            except argparse.ArgumentTypeError as exc:
                raise runtime_errors.CheckError("Invalid typed parameter for " + key + "." + name + ": " + str(exc)) from exc
            if name == "sample_bytes" and device is not None and disk_health.conventional_block_length(device.logical) and value < device.logical:
                raise runtime_errors.CheckError("Step sample must contain at least one whole logical block")
        validate_read_settings(parameters.get("read_engine", config.read_engine),
                               parameters.get("read_depth", config.read_depth), "Step " + key)
    for fieldname in ("expect_rpm", "expect_logical", "expect_physical", "expect_size"):
        value = getattr(config, fieldname)
        if value is not None and value_parsing.exact_int(value) is None:
            raise runtime_errors.CheckError(fieldname + " must be a nonnegative exact integer")
