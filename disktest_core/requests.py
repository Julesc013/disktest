"""Closed command vocabulary shared by the wizard and command-line entrypoints.

Normalization selects a workflow scope. It never approves a target, constructs
native commands, changes policy or supplies completed evidence.
"""
from dataclasses import dataclass
from typing import Tuple


VERBS = ("wizard", "inspect", "plan", "run", "doctor", "catalog")
CATALOGS = {"steps": "--list-steps", "systems": "--list-systems", "scenarios": "--list-scenarios"}


class RequestError(ValueError):
    pass


@dataclass(frozen=True)
class CommandRequest:
    verb: str
    arguments: Tuple[str, ...]
    explicit_verb: bool
    helper: bool


def normalize_request(arguments):
    args = list(arguments)
    explicit = bool(args and args[0] in VERBS)
    verb = args.pop(0) if explicit else ""
    flags = {item.split("=", 1)[0] for item in args if item.startswith("--")}
    helpers = flags.intersection(("--doctor", "--doctor-json", "--list-steps", "--list-systems", "--list-scenarios", "--check-policy"))
    if len(helpers) > 1:
        raise RequestError("Choose one helper command per invocation")
    if explicit:
        if verb == "doctor":
            if "--json" in args:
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
            effects = flags.intersection(("--allow-destructive", "--discard", "--remove", "--hotplug-confirmed",
                "--exception", "--set-step", "--step-param", "--plan-only", "--full-compare", "--full-read-required"))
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
    helper = verb in ("doctor", "catalog", "validate") or bool(flags.intersection(("--help", "--version")))
    if helper:
        conflicts = flags.intersection(("--device", "--simulate", "--allow-destructive", "--yes", "--discard", "--remove", "--exception", "--recover"))
        if conflicts:
            raise RequestError("A device-free helper conflicts with " + ", ".join(sorted(conflicts)))
    return CommandRequest(verb, tuple(args), explicit, helper)
