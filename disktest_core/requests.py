"""Closed command vocabulary shared by the wizard and command-line entrypoints.

Normalization selects a workflow scope. It never approves a target, constructs
native commands, changes policy or supplies completed evidence.
"""
from dataclasses import dataclass
from typing import Tuple


VERBS = ("wizard", "inspect", "plan", "run", "doctor", "catalog")
CATALOGS = {"steps": "--list-steps", "systems": "--list-systems", "scenarios": "--list-scenarios"}


DISPLAY_ALIASES = {"readable": "concise", "native": "verbose"}
FORMER_AUDIT_OUTPUT = {"compact": "concise", "full": "debug"}
HELPER_FLAGS = {"--doctor", "--doctor-json", "--list-steps", "--list-systems",
                "--list-scenarios", "--check-policy"}
PRESENTATION_FLAGS = {"--help", "--version", "--output", "--color", "--progress",
                      "--input-mode", "--log", "--log-level", "--no-log", "--control-terminal"}
INSPECTION_CONFLICTS = {
    "--allow-destructive", "--discard", "--remove", "--hotplug-confirmed", "--slot",
    "--exception", "--set-step", "--step-param", "--plan-only", "--full-compare",
    "--full-read-required", "--self-test", "--sample-bytes", "--scratch-bytes",
    "--selftest-timeout", "--read-engine", "--read-depth", "--step", "--advanced",
    "--report", "--recover",
}


def normalize_display_arguments(args):
    """Translate retained CLI spellings once, before any command is dispatched."""
    normalized = []
    choices = 0
    index = 0
    while index < len(args):
        token = args[index]
        option, separator, value = token.partition("=")
        if option not in ("--output", "--audit-output"):
            normalized.append(token)
            index += 1
            continue
        choices += 1
        if choices > 1:
            raise RequestError("Choose one --output value")
        if not separator:
            index += 1
            if index == len(args) or args[index].startswith("-"):
                raise RequestError(option + " needs a display level")
            value = args[index]
        if option == "--audit-output":
            if value not in FORMER_AUDIT_OUTPUT:
                raise RequestError("Use --output concise, normal, verbose or debug")
            value = FORMER_AUDIT_OUTPUT[value]
        else:
            value = DISPLAY_ALIASES.get(value, value)
        normalized.extend(("--output", value))
        index += 1
    return normalized


class RequestError(ValueError):
    pass


@dataclass(frozen=True)
class CommandRequest:
    verb: str
    arguments: Tuple[str, ...]
    explicit_verb: bool
    helper: bool


def normalize_request(arguments):
    args = normalize_display_arguments(list(arguments))
    explicit = bool(args and args[0] in VERBS)
    verb = args.pop(0) if explicit else ""
    flags = {item.split("=", 1)[0] for item in args if item.startswith("--")}
    helpers = flags.intersection(HELPER_FLAGS)
    if len(helpers) > 1:
        raise RequestError("Choose one helper command per invocation")
    if explicit:
        if verb == "doctor":
            if "--json" in args:
                if helpers:
                    raise RequestError("Choose one doctor output form")
                args.remove("--json")
                args.append("--doctor-json")
            elif not helpers:
                args.append("--doctor")
            if helpers and not helpers.issubset(("--doctor", "--doctor-json")):
                raise RequestError("doctor cannot be combined with another helper command")
        elif verb == "catalog":
            selection = args.pop(0) if args and not args[0].startswith("-") else "steps"
            if selection not in CATALOGS:
                raise RequestError("catalog accepts steps, systems or scenarios")
            if helpers:
                raise RequestError("Use one catalog selection, not a catalog verb plus helper flags")
            args.append(CATALOGS[selection])
        elif helpers:
            raise RequestError(verb + " cannot be combined with a helper command")
        elif verb == "run" and "--plan-only" in flags:
            raise RequestError("run conflicts with --plan-only; use plan to inspect the proposal")
        elif verb == "wizard" and "--yes" in flags:
            raise RequestError("wizard requires interactive review; use run for explicit unattended requests")
        elif verb == "plan":
            if "--plan-only" not in flags:
                args.append("--plan-only")
        elif verb == "inspect":
            effects = flags.intersection(INSPECTION_CONFLICTS)
            if effects:
                raise RequestError("inspect does not execute a procedure; remove " + ", ".join(sorted(effects)))
    else:
        if helpers.intersection(("--doctor", "--doctor-json")):
            verb = "doctor"
        elif helpers.intersection(("--list-steps", "--list-systems", "--list-scenarios")):
            verb = "catalog"
        elif "--check-policy" in helpers:
            verb = "validate"
        elif "--plan-only" in flags:
            verb = "plan"
        else:
            verb = "wizard" if not args or "--interactive" in flags else "run"
    flags = {item.split("=", 1)[0] for item in args if item.startswith("--")}
    helper = verb in ("doctor", "catalog", "validate") or bool(flags.intersection(("--help", "--version")))
    if verb in ("doctor", "catalog", "validate"):
        allowed = PRESENTATION_FLAGS | HELPER_FLAGS
        if verb in ("catalog", "validate") and any(item in args for item in ("--list-systems", "--check-policy")):
            allowed = allowed | {"--policy-file"}
        conflicts = flags - allowed
        if conflicts:
            raise RequestError("A device-free helper conflicts with " + ", ".join(sorted(conflicts)))
    elif helper:
        conflicts = flags.intersection(("--device", "--simulate", "--allow-destructive",
                                       "--yes", "--discard", "--remove", "--exception", "--recover"))
        if conflicts:
            raise RequestError("A device-free helper conflicts with " + ", ".join(sorted(conflicts)))
    return CommandRequest(verb, tuple(args), explicit, helper)


def machine_stdout_requested(arguments):
    """Best-effort emergency routing before/after the owned invocation.

    Invalid requests are handled by the argument parser. An emergency
    diagnostic for a recognized machine form must never contaminate stdout.
    """
    try:
        args = normalize_request(arguments).arguments
    except RequestError:
        return True
    return ("--doctor-json" in args or
            any(option == "--output" and value == "debug"
                for option, value in zip(args, args[1:])))
