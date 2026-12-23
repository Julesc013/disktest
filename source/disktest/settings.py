"""Target-free settings inspection, preview and explicit edits."""
import argparse
from dataclasses import asdict, replace
import json
import sys

from .console import render
from .echo import LEVELS, Line, field
from .locations import DIRECTORIES, check_selection, locations
from .model import LONG_STEPS
from .preferences import ENTRY_CHOICES, Preferences, current, private, save, selected_path


_OPTIONS = {
    "display": ("Display", LEVELS),
    "record": ("Recording", LEVELS),
    "prefix": ("Order prefix", None),
    "long-step": ("Long step", LONG_STEPS),
    **{name.replace("_","-"): (name.replace("_"," ").capitalize(), choices)
       for name, choices in ENTRY_CHOICES.items()},
    **{name+"-directory": (name.title()+" directory", None) for name in DIRECTORIES},
}


_ENTRY_HELP = {
    "order-format": "Keep literal text (default) or require six digits with optional QO.",
    "order-empty": "On empty or unchanged input, omit the order if allowed (blank), require an edit, or use the complete prefill.",
    "brand-prefill": "Start with the observed brand (default) or an empty field.",
    "brand-empty": "On empty input use inventory if known, require entry, or omit the brand (blank).",
}


def _key(option):
    return "recording" if option == "record" else option.replace("-", "_")


def _parser():
    parser = argparse.ArgumentParser(prog="disktest", allow_abbrev=False,
        description="Show settings or save only the named changes. No test or device selection.",
        epilog="Example  disktest --settings --display normal --record verbose --log-directory ~/")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--settings", action="store_true", help="show effective settings or apply edits")
    mode.add_argument("--show-defaults", action="store_true", help=argparse.SUPPRESS)
    mode.add_argument("--save-defaults", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--edit", action="store_true", help="edit one draft with arrows and Enter at the terminal")
    parser.add_argument("--preview", action="store_true", help="show proposed changes without saving")
    parser.add_argument("--json", action="store_true", help="print effective settings as JSON")
    for option, (label, choices) in _OPTIONS.items():
        if option == "prefix":
            details = dict(metavar="TEXT", help="Editable text, initially QO. Use --prefix '' for a blank field.")
        elif choices:
            details = dict(choices=choices, help=_ENTRY_HELP.get(option, label))
        else:
            details = dict(type=selected_path, metavar="PATH", help=label+" (absolute or ~/path)")
        parser.add_argument("--"+option, dest=_key(option), **details)
    parser.add_argument("--reset", action="append", choices=(*_OPTIONS, "all"), default=[], metavar="FIELD",
                        help="restore one field such as debug-directory, or all. Repeat to reset more fields")
    return parser


def _rows(values, layout, title, overrides):
    yield Line("heading", "  " + title)
    yield field("Storage scope", layout.scope, "strong")
    yield field("Preferences", layout.settings, "note")
    for option, (label, choices) in _OPTIONS.items():
        key = _key(option)
        value = values[key] or "(empty)"
        if option.endswith("-directory"):
            value += "  [override]" if key in overrides else "  [default]"
        yield field(label, value, "strong" if choices else "field")


def _proposal(original, edits):
    proposed = replace(original, **edits)
    for role in DIRECTORIES:
        if edits.get(role+"_directory"):
            path = proposed.directory(role)
            try:
                check_selection(role, path)
            except (OSError, ValueError) as exc:
                raise ValueError("%s directory %s. %s" % (role.title(), path, exc)) from exc
    return proposed


def _interactive(original, preview):
    from .menu import change
    from .terminal import ask, say, edit_text
    from .workflow import require_terminal

    require_terminal()
    rows = [(_key(name), label, choices) for name, (label, choices) in _OPTIONS.items()]
    defaults = asdict(Preferences())
    defaults.pop("version")
    say(Line("heading", "  "+("Preview only" if preview else "Edit settings")),
        field("Move", "Up / Down"), field("Change", "Left / Right"),
        field("Order prefix", "Enter edits the text   Ctrl+U clears it"),
        field("Directories", "Enter to edit   Blank keeps the path   - restores default"),
        field("Finish", "Enter on Apply accepts   Esc discards changes"))

    def text(key, label, saved):
        if key == "prefix":
            return edit_text("Edit prefix", saved)
        say(field(label, saved or "(default)"))
        value = ask("New path")
        return saved if not value else None if value == "-" else selected_path(value)

    return change(rows, asdict(original), validate=lambda delta: _proposal(original, delta),
                  defaults=defaults, edit_text=text)


def command(args):
    parser = _parser()
    options = parser.parse_args(args)
    edits = {_key(name): getattr(options, _key(name)) for name in _OPTIONS
             if getattr(options, _key(name)) is not None}
    reset = set(_OPTIONS) if "all" in options.reset else set(options.reset)
    for name in reset:
        key = _key(name)
        if key in edits:
            parser.error("cannot both set and reset --"+name)
        edits[key] = getattr(Preferences(), key)
    if (options.show_defaults and edits) or (options.save_defaults and not edits):
        parser.error("use --settings to show settings or change selected fields")
    try:
        layout = locations()
        original = current()
        if options.edit:
            if not options.settings or options.json or edits:
                parser.error("use --settings --edit on its own or with --preview")
            edits = _interactive(original, options.preview)
        proposed = _proposal(original, edits)
        if edits and not options.preview:
            prefs = save(private(layout.config), original, **edits)
            title = "Settings saved"
        else:
            prefs = proposed
            title = "Settings preview" if options.preview else "Current settings"
        values = asdict(prefs)
        overrides = {key for key, value in values.items() if value is not None}
        for role in DIRECTORIES:
            values[role+"_directory"] = str(prefs.directory(role))
        if options.settings and options.json:
            values.update(scope=layout.scope, preferences=str(layout.settings))
        if not options.settings or options.json:
            print(json.dumps(values, sort_keys=True))
        else:
            for row in _rows(values, layout, title, overrides):
                for line in render(sys.stdout, row.text, row.role, row.key):
                    print(line)
        return 0
    except (KeyboardInterrupt, EOFError):
        print("\n  Settings unchanged", file=sys.stderr)
        return 130
    except (OSError, ValueError) as exc:
        print("Settings error. " + str(exc), file=sys.stderr)
        return 2
