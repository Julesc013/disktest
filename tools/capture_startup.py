#!/usr/bin/env python3
"""Capture actual startup, review and conclusion output on synthetic hardware.

Run: python3 tools/capture_startup.py [--output docs/images] [--case NAME]
All program invocations use --simulate. Screens are replayed from real PTY
bytes; no terminal body text is invented. Pillow/fonts are development-only.
"""
import argparse
import datetime
import hashlib
import html
import io
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from source_metadata import runtime_binding
from screen_prompts_rc5 import prompt_frames
sys.path.insert(0, str(ROOT / "tests"))
import generate_previews_07 as capture

ORIGINAL_ANSWERS = capture.WizardAnswers
ORIGINAL_PROMPT_READER = capture.old_gallery.displayed_prompt
BASELINE_COMMIT = "11a9c73f6b4ba06ad4a1f0494e4e0e94b656e723"
BASELINE_SHA256 = "aeba785c263c1794852ba15364172eb72f49b3cb8e78498e96fdc7a18e0a20b1"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class JourneyAnswers(ORIGINAL_ANSWERS):
    """Answer actual questions in a declared order, without bypassing the UI."""
    def __init__(self, script=(), start="no", log_path=None, device_answer="1"):
        super().__init__(edit=False)
        self.script, self.start, self.log_path = list(script), start, log_path
        self.device_answer = device_answer

    def __call__(self, prompt):
        if prompt.startswith(("Start this procedure", "Collect the diagnostic", "Collect these diagnostics", "Start with this SMART limitation")):
            self.approvals += 1
        elif prompt.startswith("Setting"):
            self.settings += 1
        elif prompt.startswith("Step"):
            self.steps += 1
        if self.script and prompt.startswith(self.script[0][0]):
            return self.script.pop(0)[1]
        if prompt.startswith("Quit this run"):
            return "yes"
        if prompt.startswith("Does this model"):
            return "yes"
        if prompt.startswith(("Device (", "Device [", "Device:")):
            return self.device_answer
        if prompt.startswith("Brand/OEM"):
            return ""
        if prompt.startswith("Work order reference"):
            return "QO123456"
        if prompt.startswith("Log level"):
            return "debug" if self.log_path else "none"
        if prompt.startswith(("Save a log", "Save diagnostic")):
            return "yes" if self.log_path else "no"
        if prompt.startswith("Log destination") and self.log_path:
            return str(self.log_path)
        if prompt.startswith("Are all these work-order"):
            return "yes"
        if prompt.startswith("Continue with these changes"):
            if self.script:
                raise RuntimeError("Journey missed question: " + repr(self.script[0]))
            return ""
        if prompt.startswith(("Start this procedure", "Collect the diagnostic", "Collect these diagnostics", "Start with this SMART limitation")):
            if self.script:
                raise RuntimeError("Journey missed question: " + repr(self.script[0]))
            return self.start
        if prompt.startswith(("After ", "Next action")):
            return ""
        if prompt.startswith("Completed run"):
            return "done"
        raise RuntimeError("Unexpected actual question: %s; remaining journey: %r" % (prompt, self.script))


def prompt_reader(buffer):
    # RC2 puts one short question/default after the choices and keyboard help.
    # That final input line is the readiness boundary in both input modes. The
    # older footer-terminated keyboard reader remains for retained comparisons.
    tail = capture.old_gallery.ANSI.sub("", buffer[-4096:])
    # This free-form exact attribution deliberately has no nonempty default.
    # Bind its own final input line, not the preceding Yes/No review prompt.
    if re.search(r"Work order reference: *\Z", tail):
        return "Work order reference:"
    if re.search(r"Type the serial and site review reference: *\Z", tail):
        return "Type the serial and site review reference:"
    if tail.endswith((": ", "> ", ":")):
        plain = capture.old_gallery.printable_terminal(buffer)
        flat = capture.old_gallery.normalize(plain)
        labels = re.compile(r"(?:" + capture.old_gallery.PROMPT_LABEL.pattern + r"|Next action)(?![A-Za-z0-9_-])")
        for match in reversed(list(labels.finditer(flat))):
            suffix = flat[match.end():]
            if re.fullmatch(r"\?? \[[^\[\]]+\]:", suffix) or (match.group() == "Device" and suffix == ":"):
                return flat[match.start():]
    # Keyboard prompts are complete only after their visible control footer.
    # Use the actual last rendered prompt, never the first write of a title;
    # new input generations deliberately flush obsolete typeahead.
    tail = capture.old_gallery.ANSI.sub("", buffer[-4096:])
    footer = r"(?:Arrows/Tab: focus\s*\|\s*Enter: select\s*\|\s*Esc: (?:stay here|Back|No)|Enter: accept\s*\|\s*Esc: Back)"
    if re.search(footer + r"\Z", tail):
        # New keyboard help precedes the input line. A fragmented read of that
        # help must not reuse a prior question from a closed input generation.
        active = buffer.rsplit("\x1b[?2004h", 1)[-1]
        plain = capture.old_gallery.printable_terminal(active)
        labels = re.compile(r"(?m)^(?:" + capture.old_gallery.PROMPT_LABEL.pattern + r")(?![A-Za-z0-9_-])")
        for match in reversed(list(labels.finditer(plain))):
            suffix = capture.old_gallery.normalize(plain[match.end():])
            if re.search(footer + r"\Z", suffix):
                return capture.old_gallery.normalize(plain[match.start():])
    # PTY reads may stop inside a color escape. Match the inherited reader's
    # prompt framing before asking the strict renderer to parse the stream.
    # Completed captures still pass through that renderer without this guard.
    if not capture.old_gallery.ANSI.sub("", buffer[-256:]).endswith((": ", "> ", ":")):
        return None
    plain = capture.old_gallery.printable_terminal(buffer)
    flat = capture.old_gallery.normalize(plain)
    for match in reversed(list(re.finditer(
            r"Continue with these changes|After [a-z0-9_-]+: press Enter to continue", flat))):
        suffix = flat[match.end():]
        if suffix == ":" or suffix.startswith(" [") and "[" not in suffix[2:]:
            return flat[match.start():]
    return ORIGINAL_PROMPT_READER(buffer)


def cases():
    """Representative terminal/route matrix; never a hardware-certification matrix."""
    result = []
    def add(name, scenario="sata-hdd", columns=80, rows=50, start="no", script=(),
            term="xterm-256color", extra=(), interactive=True, expected=130,
            images=("identity", "plan", "work-order", "start", "conclusion"), **kwargs):
        result.append(dict(name=name, scenario=scenario, columns=columns, rows=rows,
            start=start, script=list(script), term=term, extra=list(extra),
            interactive=interactive, expected=expected, images=images, **kwargs))
    settings = (("Start this procedure", "options"), ("Option group", "1"),
                ("Setting", "0"), ("Option group", "0"))
    add("hdd-80x50", start="yes", expected=0)
    add("ssd-80x50", "sata-ssd", start="yes", expected=0)
    add("startup-80x24", rows=24, script=settings, images=("settings", "plan", "work-order"))
    add("startup-40x24", columns=40, rows=24, script=settings, images=("settings",))
    add("hdd-40x25", columns=40, rows=25, script=settings, images=("identity", "settings", "start"))
    add("hdd-40x50", columns=40, script=settings, images=("plan", "settings", "work-order"))
    add("ssd-80x25", "sata-ssd", rows=25, script=settings, images=("plan", "settings", "start"))
    add("ssd-120x50", "sata-ssd", columns=120, script=settings, images=("plan", "settings"))
    add("ssd-160x50", "sata-ssd", columns=160, script=settings, images=("plan", "settings"))
    add("hdd-60x30", columns=60, rows=30, start="yes", expected=0,
        images=("plan", "start", "conclusion"))
    add("hdd-100x50", columns=100, start="yes", expected=0,
        images=("plan", "start", "conclusion"))
    keyboard = (("Start this procedure", "\x1b"),
        ("Are all these work-order", "yes\r"), ("Start this procedure", "o\r"), ("Option group", "1\r"),
        ("Setting", "\x1b"), ("Option group", "\x1b"),
        ("Start this procedure", "d\r"), ("Detail", "\x1b"),
        ("Start this procedure", "q\r"), ("Quit this run", "yes\r"))
    for columns in (60, 80, 100):
        add("keyboard-%sx24" % columns, columns=columns, rows=24,
            input_mode="keyboard", script=keyboard,
            images=("start", "options", "settings", "details", "quit", "conclusion"))
    add("keyboard-no-color-80x24", columns=80, rows=24,
        input_mode="keyboard", script=keyboard,
        extra=("--color", "never", "--progress", "plain"),
        images=("start", "settings", "quit", "conclusion"))
    add("keyboard-light-80x24", columns=80, rows=24, theme="light",
        input_mode="keyboard", script=keyboard,
        images=("start", "settings", "quit", "conclusion"))
    retry = (("Start this procedure", "banana"), ("Start this procedure", "options"),
        ("Option group", "99"), ("Option group", "1"), ("Setting", "99"),
        ("Setting", "0"), ("Option group", "0"), ("Start this procedure", "quit"),
        ("Quit this run", "yes"))
    for mode in ("line", "keyboard"):
        add("prompt-retries-" + mode, rows=24, input_mode=mode, script=retry,
            images=("start-retry", "options-retry", "settings-retry", "conclusion"))
    add("quit-enter-default", script=(("Start this procedure", ""), ("Quit this run", ""),
        ("Start this procedure", ""), ("Quit this run", ""),
        ("Start this procedure", "no"), ("Quit this run", "yes")),
        images=("quit", "returned-start", "conclusion"))
    add("quit-interrupt-return", script=(("Start this procedure", "\x03"), ("Quit this run", ""),
        ("Start this procedure", "q"), ("Quit this run", "yes")),
        images=("quit", "returned-start", "conclusion"))
    for choice, answer in (("accepted", "yes"), ("declined", "no")):
        add("recovery-settings-" + choice, start="yes", expected=0, recovery=True,
            script=(("Reuse these settings for a fresh run", answer),),
            images=("recovery", "work-order", "start", "conclusion"))
    add("settings-coverage", script=(
        ("Start this procedure", "options"), ("Option group", "1"),
        ("Setting", "1"), ("Drive self-tests", ""),
        ("Setting", "2"), ("Maximum bytes per verified sample", ""),
        ("Setting", "3"), ("Maximum temporary partition size", ""),
        ("Setting", "4"), ("Require an additional full logical read", ""), ("Add full zero", ""),
        ("Setting", "5"), ("Step", "2"),
        ("short selection", "auto"), ("Parameter to adjust", "0"),
        ("Step", "0"), ("Setting", "0"), ("Option group", "0")),
        images=("options", "settings", "edit", "step-options"))
    timing = [("Start this procedure", "options"), ("Option group", "2"), ("Setting", "1"),
              ("Pause after every completed stage", ""), ("Setting", "2")]
    for n, label in enumerate(("Workload deadline", "Self-test wait limit", "Self-test polling",
            "Progress/status interval", "Target observation interval", "No byte progress limit",
            "Repeat limit for one command or interrupted extent"), 1):
        timing.extend((("Advanced setting", str(n)), (label, "")))
    timing.extend((("Advanced setting", "0"), ("Setting", "3"),
        ("Recovery strategy", ""), ("Setting", "4"), ("Temperature safeguards", ""),
        ("Setting", "0"), ("Option group", "0")))
    add("settings-controls", script=timing, images=("timing", "temperature"))
    add("settings-output", log=True, script=(("Start this procedure", "options"), ("Option group", "3"),
        ("Setting", "1"), ("Display detail", "?"), ("Display detail", "normal"),
        ("Setting", "2"), ("Log level", "debug"), ("Setting", "3"),
        ("Progress display", "plain"), ("Setting", "0"), ("Option group", "0")),
        images=("options", "display-help", "startup-log-level", "logging-detail"))
    add("settings-ssd-performance", "sata-ssd", script=(("Start this procedure", "options"), ("Option group", "1"),
        ("Setting", "4"), ("Advanced setting", "1"),
        ("Full-read fio engine", ""), ("Advanced setting", "2"), ("Read queue depth", ""),
        ("Advanced setting", "back"), ("Setting", "back"), ("Option group", "back")), images=("performance",))
    add("preservation-review", start="no", expected=130,
        script=(("Start this procedure", "preserve"), ("Adopt the data preservation plan", "yes")),
        images=("preservation", "returned-start", "conclusion"),
        required=("Data preservation selection", "Preserve data selected", "No approval or earlier completed evidence"))
    add("strict-engine-editor", "sata-ssd", script=(("Start this procedure", "options"),
        ("Option group", "1"), ("Setting", "4"), ("Advanced setting", "3"),
        ("Full-read engine selection", "strict"), ("Advanced setting", "0"),
        ("Setting", "0"), ("Option group", "0")), images=("engine-policy", "returned-start"),
        required=("Full-read engine selection", "strict"))
    add("inventory-settings", script=(("Start this procedure", "options"), ("Option group", "3"),
        ("Setting", "7"), ("Advanced setting", "1"), ("Startup advisory inventory", "custom"),
        ("Advanced setting", "2"), ("Inventory deadline seconds", "3"),
        ("Advanced setting", "3"), ("Custom inventory argument list", '["fixture-provider","literal argument",""]'),
        ("Advanced setting", "0"), ("Setting", "0"), ("Option group", "0")),
        images=("inventory-mode", "inventory-timeout", "inventory-command", "returned-start"),
        required=("Startup inventory", "custom", "literal argument"))
    add("reviewed-classification", "sas-4kn-pi2", start="no", expected=130, classification=True,
        extra=("--brand", "EMC", "--part-number", "FIXTURE-PART", "--order-ref", "FIXTURE-ORDER"),
        script=(("Start this procedure", "classify"), ("Review this exact part as generic", "yes"),
                ("Type the serial and site review reference", "SIM-SAS-4KN-PI2 FIXTURE-REVIEW")),
        images=("classification", "classification-confirm", "returned-start", "conclusion"),
        required=("Reviewed device classification", "FIXTURE-REVIEW", "Classification review changed", "Reviewed generic part equivalence"))
    add("review-routes", script=(("Start this procedure", "?"), ("Start this procedure", "plan"),
        ("Start this procedure", "commands"), ("Start this procedure", "investigate"),
        ("Start this procedure", "edit"), ("Step", "0"),
        ("Start this procedure", "options"), ("Option group", "back")), images=("help", "commands", "edit"))
    consent = (("Continue with these changes", "y"),)
    add("scoped-exception", "inactive-member", expected=0, script=consent,
        images=("work-order", "exception", "conclusion"))
    add("diagnostic-gap-default", "diagnostic-gap", expected=130,
        images=("work-order", "exception", "conclusion"))
    add("diagnostic-exception", "diagnostic-gap", expected=3, script=consent,
        images=("work-order", "exception", "conclusion"))
    add("diagnostic-safe-limited", "diagnostic-gap", start="yes", expected=3,
        script=(("Continue with these changes", "limited"),),
        images=("exception", "start", "conclusion"))
    add("diagnostic-exception-narrow", "diagnostic-gap", columns=40, rows=25,
        expected=3, script=consent, images=("exception", "conclusion"))
    add("diagnostic-exception-60x30", "diagnostic-gap", columns=60, rows=30,
        expected=3, script=consent, images=("exception", "conclusion"))
    add("diagnostic-command-exception", "diagnostic-command-gap", expected=3,
        script=consent, images=("exception", "conclusion"))
    add("diagnostic-exception-declined", "diagnostic-gap", expected=130,
        script=(("Continue with these changes", "n"),), images=("exception", "conclusion"))
    add("diagnostic-exception-cancelled", "diagnostic-gap", columns=40, rows=25,
        expected=130, script=(("Continue with these changes", "q"),),
        images=("exception", "conclusion"))
    add("diagnostic-exception-eof", "diagnostic-gap", expected=130,
        script=(("Continue with these changes", "\x04"),), images=("exception", "conclusion"))
    add("locked-exception-unavailable", "sed-locked", start="no", expected=130,
        script=(("Collect these diagnostics", "exceptions"),),
        images=("exceptions-unavailable", "conclusion"))
    add("step-pauses", start="yes", expected=0, extra=("--step",),
        images=("step-pause", "conclusion"))
    add("logging-opt-in", log=True, images=("startup-log-level", "log-destination", "start", "conclusion"))
    add("dumb-40x25", "sata-ssd", columns=40, rows=25, term="dumb", script=settings, images=("settings", "start"))
    add("no-color-80x50", extra=("--color", "never", "--progress", "plain"), script=settings, images=("plan", "settings"))
    add("resize", script=settings, images=("identity", "settings", "start"))
    add("redirected", "sata-ssd", interactive=False, expected=0, redirected=True, images=("conclusion",))
    add("output-none-interactive", rows=30, script=settings, extra=("--output", "none"),
        images=("start", "settings", "conclusion"), required=("Yes [y] | No [n]", "Work-order check"))
    add("output-none-step", start="yes", expected=0, extra=("--output", "none", "--step"),
        images=("step-pause", "conclusion"), required=("Continue [Enter]", "Required tests completed"))
    for verbosity in ("concise", "normal", "verbose", "debug"):
        if verbosity == "debug":
            add("output-debug", rows=24, interactive=False, expected=0, redirected=True,
                extra=("--output", "debug"), images=("conclusion",))
        else:
            add("output-" + verbosity, rows=24, script=settings,
                extra=("--output", verbosity), images=("settings", "start", "conclusion"))
        add("output-" + verbosity + "-persistence", scenario="flush-error",
            interactive=False, expected=3, redirected=verbosity == "debug", extra=("--output", verbosity), images=("conclusion",))
    full_read_evidence = ("Front sample write and comparison", "Tail sample write and comparison",
        "Full readback: full logical read complete", "Internal tests: short fresh completion verified",
        "Extended self-test not needed: a full host pass completed.")
    add("hpe", "hpe-hdd", start="yes", expected=0, images=("plan", "conclusion"),
        required=full_read_evidence + ("no full write selected",))
    add("hpe-required-full-write", "hpe-hdd", start="yes", expected=0,
        extra=("--full-write-required", "yes"), images=("plan", "conclusion"),
        required=("Full zero write: COMPLETE", "Full readback: COMPLETE — independent zero comparison",
                  "Required tests completed", "persistence barriers completed",
                  "Extended self-test not needed: a full host pass completed."))
    add("hpe-ssd", "hpe-ssd", start="yes", expected=0, images=("plan", "conclusion"),
        required=full_read_evidence + ("SSD procedure",))
    add("3par", "hpe-hdd", interactive=False, expected=3,
        extra=("--brand", "HPE 3PAR", "--full-write-required", "yes"), images=("conclusion",),
        required=("Specialist preservation", "HP/HPE 3PAR acceptance",
                  "Full readback: full logical read complete", "Not qualified for release",
                  "Full zero readback and comparison"))
    add("3par-read", "hpe-hdd", interactive=False, expected=4,
        extra=("--brand", "HPE 3PAR"), images=("conclusion",),
        required=("Specialist preservation", "Full readback: full logical read complete",
                  "Full logical read completed; specialist acceptance remains"))
    add("emc-read", "sas-hdd", interactive=False, expected=4,
        extra=("--brand", "EMC"), images=("conclusion",),
        required=("Specialist preservation", "Full readback: full logical read complete",
                  "Full logical read completed; specialist acceptance remains"))
    fallback_evidence = ("Extended self-test if no full host pass completes",
        "No full host pass completed. Running the reviewed extended self-test fallback",
        "Internal tests: short, long fresh completion verified", "Not qualified for release")
    add("missing-host-tools", "missing-host-tools", start="yes", expected=3,
        images=("plan", "conclusion"), required=fallback_evidence + ("missing tools:",))
    add("read-backend-unavailable", "read-backend-unavailable", start="yes", expected=3,
        images=("plan", "conclusion"), required=fallback_evidence +
            ("This read-only command is unavailable on this host. The step remains incomplete",))
    for name, scenario, expected in (
        ("emc", "emc-520", 4), ("sun", "sun-disk", 4),
        ("sas-pi2", "sas-4kn-pi2", 0), ("physical-8k", "sata-8k-physical", 0),
        ("logical-8k", "nvme-8k", 3),
        ("native-format", "scsi-8k-native", 4), ("unsupported-selftest", "unsupported-selftest", 0),
        ("encrypted", "encrypted-layout", 3), ("locked", "sed-locked", 4),
        ("missing-tools", "missing-metadata-tools", 3), ("media-error", "medium-error", 2),
        ("path-error", "crc-error", 3), ("identity-change", "identity-change", 2),
        ("persistence-error", "flush-error", 3), ("cancelled", "cancel", 130), ("hot-default", "hot-hdd", 0)):
        add(name, scenario, interactive=False, expected=expected, images=("conclusion",))
    add("hot-guard", "hot-hdd", interactive=False, expected=3,
        extra=("--max-temperature", "55", "--cooldown-seconds", "0"), images=("conclusion",))
    # Reuse actual journeys without misidentifying repeated generic prompts.
    def bind(case, **selectors):
        record = next(row for row in result if row["name"] == case)
        record.setdefault("prompt_selectors", {}).update(selectors)
        record["images"] = tuple(record["images"]) + tuple(selectors)

    def select(prefix, occurrence=None, after=None, answer=None):
        selector = {"prefix": prefix}
        if occurrence is not None:
            selector["occurrence"] = occurrence
        if after is not None:
            selector["after"] = list(after)
        if answer is not None:
            selector["answer"] = answer
        return selector

    bind("hdd-80x50", device=select("Device"), completed=select("Completed run"))
    bind("recovery-settings-accepted", **{"selftest-recovery": select("Reuse these settings")})
    bind("settings-coverage", **{
        "coverage-group": select("Setting", after=("Option group", "1")),
        "selftest": select("Drive self-tests", after=("Setting", "1")),
        "sample-size": select("Maximum bytes per verified sample"),
        "scratch-size": select("Maximum temporary partition size"),
        "read-choice": select("Require an additional full logical read"),
        "compare-choice": select("Add full zero readback/comparison"),
        "step-parameters": select("Parameter to adjust"),
    })
    bind("settings-controls", **{
        "behaviour-group": select("Setting", after=("Option group", "2")),
        "pause-after": select("Pause after every completed stage"),
        **{name: select(prefix) for name, prefix in (
            ("workload-deadline", "Workload deadline"), ("selftest-deadline", "Self-test wait limit"),
            ("poll-deadline", "Self-test polling"), ("status-deadline", "Progress/status interval"),
            ("watch-deadline", "Target observation interval"), ("stall-deadline", "No byte progress limit"),
            ("diagnostic-retries", "Repeat limit for one command or interrupted extent"),
            ("recovery-choice", "Recovery strategy"))},
    })
    bind("settings-output", **{
        "display-group": select("Setting", after=("Option group", "3")),
        "progress-choice": select("Progress display"),
    })
    add("settings-destinations", script=(
        ("Start this procedure", "options"), ("Option group", "3"), ("Setting", "9"),
        ("Advanced setting", "1"), ("Operator activity directory", "relative-path"),
        ("Operator activity directory", "/SYNTHETIC/activity"), ("Advanced setting", "2"),
        # The private journal is already established. Selecting it returns to
        # the submenu with an explanation, not a misleading relocation prompt.
        ("Advanced setting", "3"), ("Durable job-state directory", "/SYNTHETIC/jobs"),
        ("Advanced setting", "4"), ("Qualification report directory", "/SYNTHETIC/reports"),
        ("Advanced setting", "0"), ("Setting", "0"), ("Option group", "0"),
        ("Start this procedure", "plan")),
        images=(), required=("Evidence destinations", "four independent paths",
            "literal absolute path", "Private Debug is established for this invocation",
            "Recording destinations", "off; suggested directory: /SYNTHETIC/activity",
            "directory: /SYNTHETIC/jobs", "off; suggested directory: /SYNTHETIC/reports"))
    bind("settings-destinations", **{
        "display-group": select("Setting", after=("Option group", "3")),
        "directory-group": select("Advanced setting", after=("Setting", "9")),
        "operator-invalid": select("Operator activity directory", occurrence=2),
        "debug-locked": select("Advanced setting", after=("Advanced setting", "2")),
        "job-directory": select("Durable job-state directory"),
        "report-directory": select("Qualification report directory"),
        "review-destinations": select("Start this procedure", after=("Start this procedure", "plan")),
    })
    bind("settings-ssd-performance", **{
        "engine-choice": select("Full-read fio engine"), "depth-choice": select("Read queue depth"),
    })
    bind("review-routes", **{
        "plan-detail": select("Start this procedure", after=("Start this procedure", "plan")),
        "recheck": select("Start this procedure", after=("Start this procedure", "investigate")),
    })
    add("selector-journey", script=(
        ("Device", "filter NO-MATCH-FIXTURE"), ("Device", "99"), ("Device", "list"),
        ("Device", "refresh"), ("Device", "1"), ("Does this model", "no"),
        ("Device", "/dev/sdz"), ("Does this model", "yes")),
        images=("identity", "start", "conclusion"))
    bind("selector-journey", **{
        "initial-device": select("Device", occurrence=1),
        "no-matches": select("Device", after=("Device", "filter NO-MATCH-FIXTURE")),
        "invalid-row": select("Device", after=("Device", "99")),
        "restored-list": select("Device", after=("Device", "list")),
        "refreshed-list": select("Device", after=("Device", "refresh")),
        "identity-declined": select("Device", after=("Does this model", "no")),
    })
    add("work-order-declined", expected=2, script=(
        ("Are all these work-order", "no"), ("Quit this run", "no"),
        ("Are all these work-order", "no"), ("Quit this run", "yes")),
        images=("work-order", "quit", "conclusion"), required=("required work-order checks were not confirmed", "Not started"))
    bind("work-order-declined", **{
        "returned-order": select("Are all these work-order", occurrence=2),
    })
    add("change-drive-review", script=(
        ("Start this procedure", "options"), ("Option group", "3"), ("Setting", "6"),
        ("Save a qualification report", "yes"), ("Report destination", "__CASE_DIR__/unexecuted.json"),
        ("Setting", "0"), ("Option group", "0"), ("Start this procedure", "change"),
        ("Device", "1"), ("Does this model", "yes")),
        images=("work-order", "start", "conclusion"), required=("Save a qualification report", "no qualification procedure executed"))
    bind("change-drive-review", **{
        "fresh-selection": select("Device", occurrence=2),
        "fresh-work-order": select("Are all these work-order", occurrence=2),
        "fresh-start": select("Start this procedure", occurrence=3),
    })
    add("settings-typed-edits", script=(
        ("Start this procedure", "options"), ("Option group", "1"),
        ("Setting", "1"), ("Drive self-tests", "both"),
        ("Setting", "1"), ("Drive self-tests", "back"),
        ("Setting", "2"), ("Maximum bytes per verified sample", "bad"),
        ("Maximum bytes per verified sample", "64MiB"),
        ("Setting", "3"), ("Maximum temporary partition size", "32MiB"),
        ("Setting", "5"), ("Step", "2"), ("short selection", "auto"),
        ("Parameter to adjust", "selftest_timeout"), ("Self-test wait", "60"),
        ("Step", "0"), ("Setting", "0"), ("Option group", "0")),
        images=("edit", "returned-start", "conclusion"))
    bind("settings-typed-edits", **{
        "explicit-selftest": select("Drive self-tests", occurrence=2),
        "invalid-sample": select("Maximum bytes per verified sample", after=("Maximum bytes per verified sample", "bad")),
        "step-timeout": select("Self-test wait", after=("Parameter to adjust", "selftest_timeout")),
    })
    add("settings-ssd-discard", "sata-ssd", script=(
        ("Start this procedure", "options"), ("Option group", "1"),
        ("Setting", "5"), ("Discard after testing", "yes"),
        ("Setting", "5"), ("Discard after testing", "no"),
        ("Setting", "0"), ("Option group", "0")), images=("returned-start", "conclusion"))
    bind("settings-ssd-discard", **{
        "discard-off": select("Discard after testing", occurrence=1),
        "discard-on": select("Discard after testing", occurrence=2),
    })
    add("settings-thermal", script=(
        ("Start this procedure", "options"), ("Option group", "2"),
        ("Setting", "4"), ("Temperature safeguards", "auto"),
        ("Total idle cooling budget", "0"), ("Setting", "3"),
        ("Recovery strategy", "ask"), ("Setting", "0"), ("Option group", "0")),
        images=("temperature", "returned-start", "conclusion"))
    bind("settings-thermal", **{
        "cooldown": select("Total idle cooling budget"),
        "recovery-ask": select("Recovery strategy"),
    })
    # Actual finishing-review variants. Each named frame resolves the exact
    # visited prompt and the full transcript is separately retained.
    add("review-detail-operations", "sata-ssd", rows=65, script=(
        ("Start this procedure", "details"), ("Detail", "1"), ("Detail", "3"), ("Detail", "4")),
        images=("plan", "conclusion", "fresh-observation"), required=("Operation scope and dependencies", "Previously collected observations",
        "Investigating current setup", "No format, erase, unlock, reset or workload will be issued."))
    bind("review-detail-operations", **{
        "operation-detail": select("Detail", after=("Detail", "1")),
        "retained-observation": select("Detail", after=("Detail", "3")),
        "fresh-observation-return": select("Start this procedure", occurrence=2),
    })
    add("review-recheck-stop", script=(("Start this procedure", "investigate"),
        ("Select the device again", "no"), ("Quit this run", "yes")),
        extra=("--recovery", "stop"), expected=130, images=("conclusion",),
        required=("Optional recovery is disabled by --recovery stop",))
    bind("review-recheck-stop", **{"refused-recheck": select("Select the device again")})
    add("review-locked-options", "sed-locked", script=(
        ("Collect these diagnostics", "exceptions"), ("Collect these diagnostics", "options"),
        ("Option group", "1"), ("Setting", "1"), ("Setting", "0"), ("Option group", "0")),
        images=("exceptions-unavailable", "conclusion"), required=("No eligible exception", "diagnostics only",
        "No setting changed", "Current target restrictions allow supported independent observations only"))
    bind("review-locked-options", **{
        "disabled-coverage": select("Setting", after=("Setting", "1")),
    })
    add("settings-locked-hpe-read", "hpe-hdd", script=(
        ("Start this procedure", "options"), ("Option group", "1"), ("Setting", "4"),
        ("Setting", "0"), ("Option group", "0")), images=("plan", "conclusion"),
        required=("Required by this procedure", "No setting changed", "not an optional No toggle"))
    bind("settings-locked-hpe-read", **{"locked-read": select("Setting", after=("Setting", "4"))})
    for name, scenario, extra, expected_token in (
        ("settings-preferred-read-alternative", "sata-ssd", ("--read-engine", "io_uring"), "Preferred io_uring unavailable"),
        ("settings-strict-read-unavailable", "sata-ssd", ("--read-engine", "io_uring", "--read-engine-policy", "strict"), "Strict fio engine unavailable: io_uring"),
        ("settings-missing-read-tools", "missing-host-tools", ("--full-read-required", "yes"), "No qualified direct-read backend available"),
        ("settings-preserved-ssd-coverage", "sata-ssd", ("--preserve-data",), "not permitted"),
        ("settings-no-discard-coverage", "ssd-no-discard", (), "Linux reports no discard support"),
    ):
        add(name, scenario, extra=extra, script=(("Start this procedure", "options"),
            ("Option group", "1"), ("Setting", "0"), ("Option group", "0")),
            images=("plan", "conclusion"), required=(expected_token,))
        bind(name, **{"effective-coverage": select("Setting", after=("Option group", "1"))})
    add("settings-discard-disabled-edit", "ssd-no-discard", script=(
        ("Start this procedure", "options"), ("Option group", "1"), ("Setting", "5"),
        ("Setting", "0"), ("Option group", "0")), images=("conclusion",),
        required=("Linux reports no discard support on this path; no native bypass", "No setting changed", "when selected, discard evidence is required"))
    bind("settings-discard-disabled-edit", **{"disabled-edit": select("Setting", after=("Setting", "5"))})
    add("settings-explicit-selftest-unavailable", "unsupported-selftest", extra=("--self-test", "both"),
        start="yes", expected=3, script=(("Start this procedure", "options"), ("Option group", "1"),
        ("Setting", "1"), ("Drive self-tests", "back"), ("Setting", "0"), ("Option group", "0")),
        images=("plan", "conclusion"), required=("short required; unsupported", "long required; unsupported", "Not qualified for release"))
    bind("settings-explicit-selftest-unavailable", **{
        "required-unsupported": select("Setting", after=("Option group", "1")),
        "explicit-request": select("Drive self-tests"),
    })
    add("settings-step-variant", "sata-ssd", rows=65, script=(
        ("Start this procedure", "edit"), ("Step", "10"), ("read selection", "auto"),
        ("Parameter to adjust", "read_depth"), ("Read queue depth", "65"), ("Read queue depth", "back"),
        ("Step", "10"), ("read selection", "off"), ("Parameter to adjust", "0"),
        ("Step", "7"), ("Step", "0"), ("Start this procedure", "options"), ("Option group", "1"),
        ("Setting", "0"), ("Option group", "0")), images=("edit", "conclusion"),
        required=("Step parameter unchanged", "required evidence is retained", "A selection cannot bypass that boundary",
                  "Required read: OFF", "requires read", "Completion cannot PASS without it"))
    bind("settings-step-variant", **{
        "step-invalid": select("Read queue depth", after=("Read queue depth", "65")),
        "step-off": select("Step", after=("Parameter to adjust", "0")),
        "step-prohibited": select("Step", after=("Step", "7")),
        "dependency-hold": select("Setting", after=("Option group", "1")),
        "fresh-check": select("Are all these work-order", occurrence=2),
    })
    add("settings-recovery-all", script=(("Start this procedure", "options"), ("Option group", "2"),
        ("Setting", "3"), ("Recovery strategy", "?"), ("Recovery strategy", "auto"), ("Setting", "3"),
        ("Recovery strategy", "ask"), ("Setting", "3"), ("Recovery strategy", "stop"),
        ("Setting", "3"), ("Recovery strategy", "back"), ("Setting", "0"), ("Option group", "0")),
        images=("conclusion",), required=("Ambiguous mutations are never replayed", "Setting unchanged"))
    bind("settings-recovery-all", **{
        "auto": select("Recovery strategy", answer="auto"),
        "ask": select("Recovery strategy", answer="ask"),
        "stop": select("Recovery strategy", occurrence=5),
        "safe-help": select("Recovery strategy", after=("Recovery strategy", "?")),
    })
    add("settings-celsius", script=(("Start this procedure", "options"), ("Option group", "2"),
        ("Setting", "4"), ("Temperature safeguards", "55"), ("Total idle cooling budget", "2"),
        ("Setting", "4"), ("Temperature safeguards", "back"), ("Setting", "0"), ("Option group", "0")),
        images=("conclusion",), required=("stop at 55.0 C", "Setting unchanged"))
    bind("settings-celsius", **{"celsius": select("Temperature safeguards", occurrence=2),
        "cooling-budget": select("Total idle cooling budget")})
    add("thermal-idle-wait", "hot-hdd", interactive=False, expected=3, columns=100,
        extra=("--max-temperature", "55", "--cooldown-seconds", "2", "--recovery", "auto"), images=("thermal-wait", "conclusion"),
        required=("No workload is running. Waiting for at least 3C of margin", "Bounded cooling did not establish sufficient thermal margin"))
    add("thermal-cooling-decline", "hot-hdd", start="yes", expected=3, rows=65,
        extra=("--max-temperature", "55", "--cooldown-seconds", "2", "--recovery", "ask"),
        script=(("Start this procedure", "yes"), ("Wait for cooling before this step", "no"), ("Quit this run", "yes")),
        images=("conclusion",), required=("Wait at this idle boundary", "Temperature"))
    bind("thermal-cooling-decline", **{"cooling-choice": select("Wait for cooling before this step"),
        "cooling-quit": select("Quit this run")})
    for media in ("hdd", "ssd"):
        add(media + "-success-recorded", "sata-" + media, log=True, start="yes", expected=0, rows=65,
            images=("conclusion",), required=("Required tests completed", "Log saved and synchronized", "Coverage refers to exposed logical addresses"))
    add("rc10-read-recovered", "read-resume", interactive=False, expected=0, rows=65,
        images=("conclusion",), required=("PASS — Recovered", "the original incident and verified recovery remain in the evidence", "Full readback: full logical read complete"))
    add("rc10-history-id-review", "sata-ssd", history_recovery="id", start="no", rows=65,
        script=(("Reuse these settings for a fresh run", "yes"),),
        images=("recovery", "work-order", "start", "conclusion"),
        required=("Previous run found", "Historical verified prefix only", "Completed stages are not carried over",
                  "fresh procedure", "no earlier choice origin or approval is restored", "Not started"))
    add("rc10-history-file-decline", "sata-ssd", history_recovery="file", start="no", rows=65,
        script=(("Reuse these settings for a fresh run", "no"),),
        images=("recovery", "work-order", "start", "conclusion"),
        required=("Previous run found", "Historical verified prefix only", "Keeping the current settings", "Not started"))
    add("review-recovery-recorded", recovery=True, log=True, start="no", extra=("--output", "verbose"),
        script=(("Reuse these settings for a fresh run", "yes"),), images=("recovery", "start", "conclusion"),
        recovery_log_level="normal", required=("Current display / recording", "verbose / debug (retained for this invocation)",
                  "Completed stages are not carried over", "restored selection; earlier origin unavailable", "Log saved and synchronized"))
    add("settings-display-editors", script=(
        ("Start this procedure", "options"), ("Option group", "3"),
        ("Setting", "3"), ("Progress display", "plain"), ("Setting", "4"),
        ("Terminal colour", "never"), ("Setting", "5"), ("Input mode", "line"),
        ("Setting", "0"), ("Option group", "0")), images=("returned-start", "conclusion"))
    bind("settings-display-editors", **{
        "colour": select("Terminal colour"), "input": select("Input mode"),
    })
    # Every initial choice is an actual independent invocation. Explicit
    # synthetic paths ensure these captures cannot write account state.
    for level in ("none", "concise", "normal", "verbose", "debug", "default"):
        chosen = "none" if level == "default" else level
        name = "journal-choice-" + level
        script = [("Log level", "?"), ("Log level", "" if level == "default" else level)]
        retained = ()
        images = ("startup-log-level", "conclusion")
        if chosen != "none":
            filename = "activity.jsonl" if chosen == "debug" else "activity.log.txt"
            retained = (filename,)
            script.append(("Log destination", "__CASE_DIR__/" + filename))
            images += ("log-destination",)
        required = ("internal Debug remains on",)
        required += (("no automatic recovery companion",) if chosen == "none" else
            ("new private regular file (0600)", "Log level:",
             "Post-close receipt; not written to the closed journal"))
        add(name, script=tuple(script), images=images,
            retained_logs=retained, required=required)
        bind(name, **{"log-help": select("Log level", occurrence=2),
                      "after-choice": select("Device")})
    add("journal-protection-verbose", columns=120, rows=90, extra=("--output", "verbose"),
        script=(("Log level", "debug"), ("Log destination", "__CASE_DIR__/protected.jsonl")),
        images=("log-destination", "protected-open", "conclusion"), retained_logs=("protected.jsonl",),
        required=("Log owner", "Log protection", "intended-account read access verified", "Synthetic target only; no physical backing comparison"))
    for choice in ("none", "cancel"):
        name = "journal-collision-" + choice
        add(name, script=(("Log level", "debug"), ("Log destination", "__CASE_DIR__/occupied"),
                         ("Logging setup", choice)), images=("conclusion",), occupied=True,
            required=("Existing files are never overwritten", "No log file was created",
                      "no automatic recovery companion" if choice == "none" else
                      "Operator cancelled protected journal setup"))
        bind(name, **{"collision": select("Logging setup")})
    add("journal-ineligible-destination", script=(
        ("Log level", "debug"), ("Log destination", "__CASE_DIR__/not-a-filename/"),
        ("Logging setup", "change"), ("Log destination", "__CASE_DIR__/directory"),
        ("Logging setup", "change"), ("Log destination", "__CASE_DIR__/fifo"),
        ("Logging setup", "change"), ("Log destination", "__CASE_DIR__/alias"),
        ("Logging setup", "change"), ("Log destination", "__CASE_DIR__/valid.jsonl")),
        images=("log-destination", "conclusion"), journal_ineligible=True,
        retained_logs=("valid.jsonl",), required=("trailing separator names a directory",
            "new private regular file (0600)", "Log level:"))
    bind("journal-ineligible-destination", **{
        "directory-only": select("Logging setup", occurrence=1),
        "existing-directory": select("Logging setup", occurrence=2),
        "existing-fifo": select("Logging setup", occurrence=3),
        "existing-symlink": select("Logging setup", occurrence=4),
        "after-choice": select("Device"),
    })
    add("journal-editor-same-back", script=(
        ("Log level", "debug"), ("Log destination", "__CASE_DIR__/active.jsonl"),
        ("Start this procedure", "options"), ("Option group", "3"), ("Setting", "2"),
        ("Log level", "debug"), ("Setting", "2"), ("Log level", "verbose"),
        ("New log destination", "back"), ("Setting", "0"), ("Option group", "0")),
        images=("logging-detail", "conclusion"), retained_logs=("active.jsonl",),
        required=("Log choice unchanged", "Back preserves the existing log",
                  "Post-close receipt; not written to the closed journal"))
    bind("journal-editor-same-back", **{
        "same": select("Log level", occurrence=2),
        "after-same": select("Setting", after=("Log level", "debug")),
        "new-path": select("New log destination"),
        "after-back": select("Setting", after=("New log destination", "back")),
    })
    # Explicit fault-injected PTY entry; separate from ordinary CLI cases.
    for fault, path, action, message in (
        ("parent-race", "race-parent/never.jsonl", "none", "Log parent directory changed during selection"),
        ("target-backing", "target-backed/never.jsonl", "none", "shares physical backing"),
        ("owner-mismatch", "never.jsonl", "none", "Log parent is not owned by the verified intended account"),
    ):
        name = "journal-fault-" + fault
        add(name, scenario="sata-ssd", script=(("Log level", "debug"),
            ("Log destination", "__CASE_DIR__/" + path), ("Logging setup", action)),
            images=("conclusion",), journal_fault=fault,
            required=("DEVELOPMENT FIXTURE: " + fault, message,
                      "no automatic recovery companion"))
        bind(name, **{"refusal": select("Logging setup"), "opt-out": select("Device")})
    # The independent destination review now follows the volatile warning.
    # Use a real taller terminal so the original warning remains on-screen at
    # the first work-order decision, rather than substituting historical bytes.
    add("journal-fault-volatile-backing", scenario="sata-ssd", rows=90, script=(
        ("Log level", "debug"), ("Log destination", "__CASE_DIR__/activity.jsonl")),
        images=("conclusion",), journal_fault="volatile-backing", retained_logs=("activity.jsonl",),
        required=("DEVELOPMENT FIXTURE: volatile-backing", "volatile memory storage",
                  "synchronization does not provide reboot persistence"))
    bind("journal-fault-volatile-backing", **{"after-choice": select("Are all these work-order")})
    add("journal-fault-segment-close-sync", scenario="sata-ssd", expected=2, script=(
        ("Log level", "debug"), ("Log destination", "__CASE_DIR__/active.jsonl"),
        ("Start this procedure", "options"), ("Option group", "3"), ("Setting", "2"),
        ("Log level", "verbose"), ("New log destination", "__CASE_DIR__/never.log.txt")),
        images=("logging-detail", "conclusion"), journal_fault="segment-close-sync",
        partial_logs=("active.jsonl",),
        required=("DEVELOPMENT FIXTURE: segment-close-sync", "injected closing checkpoint failure",
                  "Evidence incomplete"))
    bind("journal-fault-segment-close-sync", **{"new-path": select("New log destination")})
    add("journal-fault-final-close-sync", scenario="sata-ssd", expected=2, script=(
        ("Log level", "debug"), ("Log destination", "__CASE_DIR__/active.jsonl"),),
        images=("start", "conclusion"), journal_fault="final-close-sync", partial_logs=("active.jsonl",),
        required=("DEVELOPMENT FIXTURE: final-close-sync", "injected closing checkpoint failure",
                  "Evidence incomplete"))
    add("journal-fault-report-race", scenario="sata-ssd", start="yes", expected=0, journal_fault="report-race",
        script=(("Start this procedure", "options"), ("Option group", "3"), ("Setting", "6"),
          ("Save a qualification report", "yes"), ("Report destination", "__CASE_DIR__/target-backed/never.json"),
          ("Report destination", "__CASE_DIR__/report-parent/never.json"), ("Setting", "0"), ("Option group", "0"),
          ("Start this procedure", "yes"), ("Completed run", "done")),
        images=("conclusion",), required=("DEVELOPMENT FIXTURE: report-race",
          "shares physical backing", "Report destination or target session changed after preflight",
          "assessed drive result is unchanged"))
    bind("journal-fault-report-race", **{"refusal": select("Report destination", occurrence=2),
          "preflight": select("Setting", occurrence=2),
          "delivery-failure": select("Completed run")})
    add("recording-transitions", start="yes", expected=0, script=(
        ("Start this procedure", "options"), ("Option group", "3"),
        ("Setting", "2"), ("Log level", "concise"), ("New log destination", "__CASE_DIR__/summary.log.txt"),
        ("Setting", "2"), ("Log level", "debug"), ("New log destination", "__CASE_DIR__/complete.jsonl"),
        ("Setting", "2"), ("Log level", "none"), ("Setting", "2"), ("Log level", "verbose"),
        ("New log destination", "__CASE_DIR__/later.log.txt"),
        ("Setting", "0"), ("Option group", "0")), images=("returned-start", "conclusion"),
        retained_logs=("later.log.txt",), absent_logs=("summary.log.txt", "complete.jsonl"))
    bind("recording-transitions", **{
        "start-summary": select("Log level", answer="concise"),
        "new-summary": select("New log destination", occurrence=1),
        "change-full": select("Log level", answer="debug"),
        "new-full": select("New log destination", occurrence=2),
        "stop": select("Log level", after=("Setting", "2"), answer="none"),
        "restart": select("Log level", answer="verbose"),
        "new-verbose": select("New log destination", occurrence=3),
    })
    add("logging-destination-conflict", script=(
        ("Log level", "debug"), ("Log destination", "__CASE_DIR__/occupied"),
        ("Logging setup", "change"), ("Log destination", "__CASE_DIR__/corrected.jsonl"),
        ("Start this procedure", "no")), images=("start", "conclusion"),
        occupied=True, retained_logs=("corrected.jsonl",))
    bind("logging-destination-conflict", **{
        "existing-destination": select("Log destination", occurrence=1),
        "conflict-action": select("Logging setup"),
        "replacement-destination": select("Log destination", occurrence=2),
    })
    add("report-journey", start="yes", expected=0, script=(
        ("Start this procedure", "options"), ("Option group", "3"), ("Setting", "6"),
        ("Save a qualification report", "yes"), ("Report destination", "__CASE_DIR__/occupied"),
        ("Report destination", "__CASE_DIR__/approved.json"),
        ("Setting", "0"), ("Option group", "0"), ("Start this procedure", "yes"),
        ("Completed run", "details"), ("Completed run", "save"), ("Save another report copy", "yes"),
        ("Report destination", "__CASE_DIR__/approved.json"), ("Completed run", "save"), ("Save another report copy", "yes"),
        ("Report destination", "__CASE_DIR__/late.json"), ("Completed run", "done")),
        images=("conclusion",), occupied=True, retained_reports=("approved.json", "late.json"))
    bind("report-journey", **{
        "report-setting": select("Save a qualification report"),
        "report-conflict": select("Report destination", occurrence=2),
        "completed-initial": select("Completed run", occurrence=1),
        "completed-details": select("Completed run", after=("Completed run", "details")),
        "completed-save": select("Report destination", occurrence=3),
        "completed-conflict": select("Completed run", occurrence=3),
        "completed-saved": select("Completed run", occurrence=4),
    })
    return result


def frame_offsets(raw, prompts):
    frames, previous_starts, display_seen, previous = {}, [], 0, None
    for item in prompts:
        prompt, offset = item["prompt"], item["byte_offset"]
        mapping = (("Does this model", "identity"), ("Are all these work-order", "work-order"),
            ("Option group", "options"), ("Setting", "settings"), ("Detail", "details"),
            ("Step", "edit"), ("short selection", "step-options"),
            ("Temperature safeguards", "temperature"), ("Log destination", "log-destination"),
            ("Quit this run", "quit"),
            ("Reuse these settings for a fresh run", "recovery"),
            ("Continue with these changes", "exception"), ("After ", "step-pause"),
            ("Next action", "step-pause"),
            ("Adopt the data preservation plan", "preservation"),
            ("Full-read engine selection", "engine-policy"),
            ("Startup advisory inventory", "inventory-mode"),
            ("Inventory deadline seconds", "inventory-timeout"),
            ("Custom inventory argument list", "inventory-command"),
            ("Review this exact part as generic", "classification"),
            ("Type the serial and site review reference", "classification-confirm"))
        for prefix, name in mapping:
            if prompt.startswith(prefix):
                frames.setdefault(name, offset)
                if (previous and previous["prompt"].startswith(prefix)
                        and previous["answer"].strip() == "99"):
                    frames.setdefault(name + "-retry", offset)
        if prompt.startswith(("Log level", "Log detail")):
            # The identical label occurs in startup and the nested editor.
            # A first-match frame is not evidence of the latter's screen.
            if not previous_starts:
                frames.setdefault("startup-log-level", offset)
            elif previous and previous["prompt"].startswith("Setting") and previous["answer"].strip() == "2":
                frames.setdefault("logging-detail", offset)
        if prompt.startswith("Advanced setting"):
            text = capture.old_gallery.printable_terminal(raw[:offset].decode("utf-8"))
            name = "performance" if text.rfind("Full-read performance") > text.rfind(" > Timing") else "timing"
            frames.setdefault(name, offset)
        if prompt.startswith("Display detail"):
            display_seen += 1
            if display_seen == 2:
                frames.setdefault("display-help", offset)
        if prompt.startswith(("Start this procedure", "Collect the diagnostic", "Collect these diagnostics", "Start with this SMART limitation")):
            frames.setdefault("start", offset)
            if previous_starts and previous_starts[-1]["answer"].strip() == "banana":
                frames.setdefault("start-retry", offset)
            if previous_starts:
                frames.setdefault("returned-start", offset)
            if previous_starts and previous_starts[-1]["answer"] in ("?", "commands"):
                frames.setdefault("help" if previous_starts[-1]["answer"] == "?" else "commands", offset)
            if previous_starts and previous_starts[-1]["answer"] == "exceptions":
                frames.setdefault("exceptions-unavailable", offset)
            previous_starts.append(item)
        previous = item
    order = raw.find(b"Work-order check")
    if order >= 0:
        frames["plan"] = raw.rfind(b"\n", 0, order) + 1
    # This is a noninteractive status screen: bind the first complete emitted
    # cooling-progress line, not a fabricated prompt or the later hold result.
    cooling = raw.find(b"Cooling: ")
    if cooling >= 0:
        end = raw.find(b"\n", cooling)
        if end >= 0:
            frames["thermal-wait"] = end + 1
    # RC8 Normal displays the intervening actual native reports. Capture
    # the read-only notice at its emitted boundary and the returned review
    # independently, rather than requiring both to fit one viewport.
    investigation = raw.find(b"Investigating current setup")
    if investigation >= 0:
        notice = raw.find(b"workload will be issued.", investigation)
        if notice >= 0:
            end = raw.find(b"\n", notice)
            if end >= 0:
                frames["fresh-observation"] = end + 1
    protected = raw.find(b"Log backing:")
    if protected >= 0:
        end = raw.find(b"\n", protected)
        if end >= 0:
            frames["protected-open"] = end + 1
    frames["conclusion"] = len(raw)
    return frames


def require_decision_viewport(text):
    """Keep the complete consequence summary visible at narrow-screen consent."""
    for label in ("Issue", "Adds", "Data", "Result", "Target"):
        if not re.search(r"(?m)^\s*" + label + r":", text):
            raise RuntimeError("Scoped decision scrolled out of view: " + label)
    compact = capture.old_gallery.normalize(text)
    short = re.search(r"Continue with these changes\?? \[No\]:", compact)
    visible_binary_choices = "Yes [y]" in compact and "No [n]" in compact
    historical = re.search(r"Continue with these changes \[Yes / No \(Enter\)(?: / [^\]]+)?\]:", compact)
    if not (short and visible_binary_choices or historical):
        raise RuntimeError("Scoped decision must show Yes/No and the Enter default")


def require_review_viewport(text):
    """The keyboard review must show target, destructive scope and safe actions."""
    compact = capture.old_gallery.normalize(text)
    required = ("Target:", "Erases existing partitions and data on this drive.",
        "Start this procedure", "> No [n] <", "Options [o]", "Details [d]",
        "Change drive [c]", "Help [h]", "Quit [q]")
    for label in required:
        if label not in compact:
            raise RuntimeError("Keyboard review scrolled out of view: " + label)
    if "Start this procedure [" in compact and "Start this procedure [No]:" not in compact:
        raise RuntimeError("Keyboard review must retain the initial No default")


def recovery_fixture(runtime, directory, level="debug"):
    """Create a declared synthetic prior session with no reusable completion credit."""
    directory.mkdir(mode=0o700)
    log = runtime.EvidenceLog(level=level, isolated=False)
    ui = runtime.UI("never", io.StringIO(), log=log)
    runner = runtime.SimRunner("sata-hdd", ui)
    device = runtime.SimProbe(runner, ui).discover(runner.device.path, verbose=False)
    config = runtime.Config(simulate="sata-hdd", device=device.path, audited=True,
        job_check="yes", allow_destructive=True, self_test="both", full_read_required=True,
        audit_output="normal", log_level=level)
    source_log = directory / "previous.log.txt"
    log.open(source_log, lambda fd, info: stat.S_ISDIR(info.st_mode))
    try:
        journal = runtime.RecoveryJournal(log, runner, device, config)
        outcome = runtime.Outcome(verdict="HOLD INCOMPLETE — INTERRUPTED", disposition="interrupted", completed=["baseline"],
            mutation_attempted=True, partial_io_unknown=True,
            stage_results=[{"key": "baseline", "title": "Synthetic prior baseline", "status": "COMPLETE", "elapsed": 1.0}])
        if not journal.checkpoint("interrupted", "zero", outcome, "Synthetic previous-process interruption"):
            raise RuntimeError("Could not prepare the synthetic recovery input: " + journal.failure_reason)
        path = Path(journal.path)
    finally:
        log.close()
    return path, source_log


def capture_one(case, runtime, temporary, destination):
    capture.ROWS = case["rows"]
    capture.DEST = temporary / case["name"]
    capture.DEST.mkdir()
    log_path = capture.DEST / "synthetic-session.log.txt" if case.get("log") else None
    if case.get("occupied"):
        (capture.DEST / "occupied").write_bytes(b"untouched synthetic fixture\n")
    if case.get("journal_ineligible"):
        (capture.DEST / "directory").mkdir()
        os.mkfifo(str(capture.DEST / "fifo"))
        (capture.DEST / "alias").symlink_to(capture.DEST / "directory", target_is_directory=True)
    fault = case.get("journal_fault")
    if fault == "parent-race":
        (capture.DEST / "race-parent").mkdir()
    if fault in ("target-backing", "report-race"):
        (capture.DEST / "target-backed").mkdir()
    if fault == "report-race":
        (capture.DEST / "report-parent").mkdir()
    script = [(label, answer.replace("__CASE_DIR__", str(capture.DEST))) for label, answer in case["script"]]
    answers = JourneyAnswers(script, case["start"], log_path,
                             device_answer="" if case.get("baseline") else "1")
    capture.WizardAnswers = lambda edit=True: answers
    # Exercise the five-level interactive selector and retain only synthetic journals.
    extra = ([] if case["interactive"] else ["--no-log"]) + case["extra"]
    if not case.get("baseline"):
        extra += ["--input-mode", case.get("input_mode", "line")]
    recovery_inputs = recovery_fixture(runtime, capture.DEST / "prior-session", case.get("recovery_log_level", "debug")) if case.get("recovery") else ()
    recovery_digest = digest(recovery_inputs[0]) if recovery_inputs else ""
    if recovery_inputs:
        extra += ["--recover", str(recovery_inputs[0])] + ([] if log_path else ["--no-log"])
    history_path = None
    history_digest = ""
    if case.get("history_recovery"):
        folder = capture.DEST / "previous-jobs"
        # Generate actual independent job history on the exact synthetic
        # runtime, rather than inventing a completed legacy sidecar.
        generated = subprocess.run([sys.executable, "-B", str(ROOT / "disktest.py"), "--simulate", case["scenario"],
            "--yes", "--job-checked", "--allow-destructive", "--no-log", "--color", "never",
            "--retries", "3", "--recovery-state-dir", str(folder)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            timeout=45, env=dict(os.environ, XDG_STATE_HOME=str(capture.DEST / "previous-state")))
        if generated.returncode or b"SIMULATION" not in generated.stdout:
            raise RuntimeError("Actual synthetic prior-history generation failed")
        history_path, = folder.glob("*.job.jsonl")
        history_digest = digest(history_path)
        job_id = history_path.name[len("job-"):-len(".job.jsonl")]
        selected = job_id if case["history_recovery"] == "id" else str(history_path)
        extra += ["--recover", selected, "--recovery-state-dir", str(folder), "--no-log"]
    classification_path = None
    if case.get("classification"):
        from disktest_core import simulation, policy_rules
        device = simulation.simulated_device(case["scenario"])
        match = {name: getattr(device, name) for name in ("vendor", "model", "firmware", "protocol",
                                                         "media", "size", "logical", "physical")}
        match.update(part_number="FIXTURE-PART", protection_type=device.protection["type"])
        document = {"schema_version": 1, "policy_id": "capture-fixture", "rules": [], "platforms": [],
            "sources": [{"id": "capture-source", "title": "Fabricated capture evidence",
                         "revision": "fixture", "reference": "SYNTHETIC ONLY"}],
            "reviewed_generic_parts": [{"id": "site-capture-fixture", "reference": "FIXTURE-REVIEW",
                "reason": "Fabricated reviewed generic equivalence for a synthetic display only",
                "sources": ["capture-source"], "match": match}]}
        policy_rules.validate_policy_document(document)
        classification_path = capture.DEST / "synthetic-classification.json"
        classification_path.write_text(json.dumps(document, indent=2) + "\n")
        extra += ["--policy-file", str(classification_path)]
    if case.get("redirected"):
        command = [sys.executable, str(ROOT / "disktest.py"), "--simulate", case["scenario"],
                   "--yes", "--allow-destructive", "--job-checked", "--no-log"] + extra
        completed = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE if case["name"].startswith("output-debug") else subprocess.STDOUT, timeout=45,
            env=dict(os.environ, XDG_STATE_HOME=str(capture.DEST / "state"), TERM="xterm-256color", COLUMNS=str(case["columns"]), LINES=str(case["rows"])))
        raw = completed.stdout
        if completed.stderr:
            (capture.DEST / "debug-control.txt").write_bytes(completed.stderr)
        result = {"command": command, "exit_status": completed.returncode, "prompts": [], "resize_events": []}
        if b"\x1b" in raw:
            raise RuntimeError("Redirected output contains terminal controls")
    else:
        name = "resize" if case["name"] == "resize" else "wizard" if case["interactive"] else "case"
        original_entry = capture.SCRIPT
        if fault:
            if not case["interactive"] or case.get("baseline") or case["scenario"] != "sata-ssd":
                raise RuntimeError("Journal fixture must be a current interactive synthetic SSD route")
            capture.SCRIPT = ROOT / "tests/journal_fault_entry_rc5.py"
            extra += ["--journal-fixture", fault, "--journal-fixture-dir", str(capture.DEST)]
        try:
            result = capture.capture_case(name, (case["scenario"], case["interactive"], tuple(extra),
                                         case["columns"], case["term"]), runtime)
        finally:
            capture.SCRIPT = original_entry
        raw = (capture.DEST / (name + ".ansi.txt")).read_bytes()
    if result["exit_status"] != case["expected"]:
        raise RuntimeError("%s: expected exit %s, got %s\n%s" %
            (case["name"], case["expected"], result["exit_status"], raw[-8000:].decode("utf-8", "replace")))
    if answers.script:
        raise RuntimeError("Unvisited questions in " + case["name"] + ": " + repr(answers.script))
    if case["name"].startswith("no-color") and b"\x1b" in raw:
        raise RuntimeError("Explicit plain/no-colour output contains terminal controls")
    if case["name"].startswith("keyboard-no-color") and re.search(rb"\x1b\[[0-9;]*m", raw):
        raise RuntimeError("Keyboard input remains usable without colour, but SGR must be absent")
    plain = capture.old_gallery.printable_terminal(raw.decode("utf-8", "strict"))
    complete_result = ("FINAL CONCLUSION" in plain if case.get("baseline") else
                       bool(re.search(r"\nResult\n-+\n", plain)) and "Why:" in plain and "Next:" in plain)
    if case["name"].startswith("output-debug"):
        events = [json.loads(line) for line in raw.splitlines()]
        if not events or [event["sequence"] for event in events] != list(range(1, len(events) + 1)):
            raise RuntimeError("Debug stdout lost event framing or order")
        messages = "".join(row["payload"].get("text", "") for row in events if row["kind"] == "message")
        complete_result = "Why:" in messages and "Next:" in messages
    if "Traceback" in plain or not complete_result:
        raise RuntimeError("Incomplete captured result: " + case["name"])
    for evidence in case.get("required", ()):
        if capture.old_gallery.normalize(evidence) not in capture.old_gallery.normalize(plain):
            raise RuntimeError("Missing branch evidence in " + case["name"] + ": " + evidence)
    if case["name"] == "hpe" and ("Full zero write: COMPLETE" in plain or "One full zero write with persistence" in plain):
        raise RuntimeError("Default HPE route unexpectedly selected or completed a full zero pass")
    if case["name"].startswith("prompt-retries-"):
        retries = 0
        for previous, current in zip(result["prompts"], result["prompts"][1:]):
            if previous["answer"].strip() not in ("banana", "99"):
                continue
            before = previous["prompt"].split(" [", 1)[0]
            after = current["prompt"].split(" [", 1)[0]
            if before != after:
                raise RuntimeError("Invalid input left its pending decision: " + case["name"])
            segment = capture.old_gallery.printable_terminal(
                raw[previous["byte_offset"]:current["byte_offset"]].decode("utf-8"))
            if before in ("Option group", "Setting") and "Back to " in segment:
                raise RuntimeError("Invalid input unnecessarily reprinted the numbered menu: " + case["name"])
            retries += 1
        if retries != 3:
            raise RuntimeError("Expected root, Options and setting validation retries: " + case["name"])
    record = {"name": case["name"], "scenario": case["scenario"], "columns": case["columns"],
        "rows": case["rows"], "term": case["term"], "input_mode": case.get("input_mode", "line"), "capture": "redirected stdout" if case.get("redirected") else "PTY",
        "command": result["command"], "exit_status": result["exit_status"], "prompts": result["prompts"],
        "resize_events": result["resize_events"], "files": [], "images": [], "line_count": len(plain.splitlines())}
    record["program_version"] = runtime.VERSION
    record["source_sha256"] = digest(capture.SCRIPT)
    if fault:
        record["fault_fixture"] = {"kind": fault, "entry": "tests/journal_fault_entry_rc5.py",
            "entry_sha256": digest(ROOT / "tests/journal_fault_entry_rc5.py"),
            "synthetic": True, "physical_work": False}
    if case.get("baseline"):
        record["historical_commit"] = BASELINE_COMMIT
    first_start = next((p for p in result["prompts"] if p["prompt"].startswith("Start this procedure")), None)
    if first_start:
        before_start = capture.old_gallery.printable_terminal(raw[:first_start["byte_offset"]].decode("utf-8"))
        record["startup_lines_through_first_start"] = len(before_start.splitlines())
        record["startup_prompts_through_first_start"] = result["prompts"].index(first_start) + 1
    def retain(source, name):
        target = destination / name
        shutil.copyfile(source, target)
        record["files"].append({"file": name, "sha256": digest(target), "bytes": target.stat().st_size})
    raw_path, plain_path = capture.DEST / "session.ansi.txt", capture.DEST / "session.txt"
    raw_path.write_bytes(raw)
    plain_path.write_text(plain, encoding="utf-8")
    retain(raw_path, case["name"] + ".ansi.txt")
    retain(plain_path, case["name"] + ".txt")
    if classification_path is not None:
        retain(classification_path, case["name"] + "-input.policy.json")
        record["classification_fixture"] = {"synthetic": True, "sha256": digest(classification_path),
            "actual_site_evidence": False, "physical_work": False}
    if recovery_inputs:
        if digest(recovery_inputs[0]) != recovery_digest:
            raise RuntimeError("Reviewing saved settings changed the previous recovery record")
        retain(recovery_inputs[0], case["name"] + "-input.recovery.json")
        retain(recovery_inputs[1], case["name"] + "-input.log.txt")
        prompts = result["prompts"]
        reuse = next(i for i, p in enumerate(prompts) if p["prompt"].startswith("Reuse these settings"))
        order = next(i for i, p in enumerate(prompts) if p["prompt"].startswith("Are all these work-order"))
        start = next(i for i, p in enumerate(prompts) if p["prompt"].startswith("Start this procedure"))
        if not reuse < order < start or "Completed stages are not carried over" not in capture.old_gallery.normalize(plain):
            raise RuntimeError("Recovery must precede fresh work-order and Start decisions without carrying completion credit")
        record["recovery_fixture"] = {"synthetic": True, "previous_status": "interrupted", "previous_stage": "zero",
            "previous_record_unchanged": True, "fresh_approval_order_verified": True}
    if history_path is not None:
        if digest(history_path) != history_digest:
            raise RuntimeError("Review changed the exact original historical job")
        retain(history_path, case["name"] + "-input.job.jsonl")
        prompts = result["prompts"]
        reuse = next(i for i, p in enumerate(prompts) if p["prompt"].startswith("Reuse these settings"))
        order = next(i for i, p in enumerate(prompts) if p["prompt"].startswith("Are all these work-order"))
        start = next(i for i, p in enumerate(prompts) if p["prompt"].startswith("Start this procedure"))
        if not reuse < order < start or "Completed stages are not carried over" not in capture.old_gallery.normalize(plain):
            raise RuntimeError("History selection failed its fresh approval sequence")
        record["history_fixture"] = {"synthetic": True, "sha256": history_digest, "selection": case["history_recovery"],
            "original_unchanged": True, "fresh_order_verified": True}
    frames = frame_offsets(raw, result["prompts"])
    selectors = {name: {**selector,
        **({"answer": selector["answer"].replace("__CASE_DIR__", str(capture.DEST))} if "answer" in selector else {})}
        for name, selector in case.get("prompt_selectors", {}).items()}
    bindings = prompt_frames(result["prompts"], selectors)
    if bindings:
        record["prompt_frames"] = bindings
        frames.update({name: binding["byte_offset"] for name, binding in bindings.items()})
    for frame in case["images"]:
        if frame not in frames:
            raise RuntimeError("Missing actual screen: " + case["name"] + "/" + frame)
        name = case["name"] + "-" + frame
        details = capture.save_frame(name, raw, frames[frame], case["columns"],
                                     result["resize_events"], case["name"] + " / " + frame,
                                     theme=case.get("theme", "dark"))
        if case["name"] in ("diagnostic-exception-narrow", "diagnostic-exception-60x30") and frame == "exception":
            require_decision_viewport((capture.DEST / (name + ".viewport.txt")).read_text(encoding="utf-8"))
        if case.get("input_mode") == "keyboard" and frame == "start":
            require_review_viewport((capture.DEST / (name + ".viewport.txt")).read_text(encoding="utf-8"))
        published = {("startup-80x24", "settings"): "settings-80x24", ("startup-40x24", "settings"): "settings-40x24",
            ("startup-80x24", "plan"): "plan-80x24", ("startup-80x24", "work-order"): "work-order-80x24"}.get((case["name"], frame), name)
        retain(capture.DEST / (name + ".viewport.txt"), published + ".viewport.txt")
        if capture.TEXT_ONLY:
            details["file"] = published + ".viewport.txt"
        else:
            retain(capture.DEST / (name + ".png"), published + ".png")
            details["file"] = published + ".png"
        record["images"].append(details)
    if log_path:
        evidence = log_path.read_text(encoding="utf-8")
        if not any(json.loads(line)["kind"] == "journal.close" for line in evidence.splitlines()) or "Log saved and synchronized" not in plain:
            raise RuntimeError("Opt-in log did not close and synchronize")
        retain(log_path, case["name"] + "-activity.jsonl")
        record["log_check"] = {"closed_cleanly": True, "bytes": log_path.stat().st_size,
            "sha256": digest(log_path), "log_retained": True}
    if (capture.DEST / "debug-control.txt").is_file():
        retain(capture.DEST / "debug-control.txt", case["name"] + "-control.txt")
    retained = case.get("retained_logs", ())
    for name in retained:
        path = capture.DEST / name
        if not path.is_file() or not path.stat().st_size:
            raise RuntimeError("Requested actual log segment was not retained: " + name)
        if stat.S_IMODE(path.stat().st_mode) != 0o600:
            raise RuntimeError("Synthetic activity file did not have private permissions: " + name)
        if path.suffix == ".jsonl":
            events = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
            if events[-1]["kind"] != "journal.close" or not any(e["kind"] == "journal.open" for e in events):
                raise RuntimeError("Debug segment missing close/open evidence: " + name)
        retain(path, case["name"] + "-" + name)
    absent_logs = case.get("absent_logs", ())
    for name in absent_logs:
        if (capture.DEST / name).exists():
            raise RuntimeError("Editing an unopened draft created an orphan activity file: " + name)
    if absent_logs:
        record["uncreated_logs"] = list(absent_logs)
    for name in case.get("partial_logs", ()):
        path = capture.DEST / name
        events = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
        if (events[-1]["kind"] != "journal.close" or
                "synchronization follows" not in events[-1]["payload"]["status"] or
                any(e["kind"] == "journal.delivery" for e in events) or
                "Log saved and synchronized" in plain):
            raise RuntimeError("Incomplete journal must retain the close request, not a successful receipt")
        retain(path, case["name"] + "-partial-" + name)
        record["partial_log_retained"] = True
    if fault and (list(capture.DEST.rglob("never.jsonl")) or
                  list(capture.DEST.rglob("never.log.txt")) or list(capture.DEST.rglob("never.json"))):
        raise RuntimeError("Fault fixture created a destination that should have been refused")
    for name in case.get("retained_reports", ()):
        path = capture.DEST / name
        payload = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(payload, dict) or "assessment" not in payload:
            raise RuntimeError("Invalid actual assessment report: " + name)
        retain(path, case["name"] + "-" + name)
    if case["name"] == "change-drive-review" and (capture.DEST / "unexecuted.json").exists():
        raise RuntimeError("Unexecuted target review created a report")
    if case.get("journal_ineligible"):
        if ((capture.DEST / "not-a-filename").exists()
                or not (capture.DEST / "directory").is_dir()
                or not stat.S_ISFIFO((capture.DEST / "fifo").lstat().st_mode)
                or not (capture.DEST / "alias").is_symlink()):
            raise RuntimeError("Ineligible destination was created or replaced")
    if case["name"].startswith("journal-choice-"):
        actual = {path.name for path in capture.DEST.glob("activity.*")}
        if actual != set(retained):
            raise RuntimeError("Unexpected choice-specific activity file: " + repr(actual))
    if case.get("occupied") and (capture.DEST / "occupied").read_bytes() != b"untouched synthetic fixture\n":
        raise RuntimeError("Capture overwrote the existing fixture")
    return record


def write_gallery(destination, manifest):
    heading = "DiskTest %s — actual terminal evidence" % manifest["program_version"]
    description = ("Every screen comes from actual executable output. Hardware replies are synthetic; these sessions "
        "test decisions, navigation, display and failure handling, not controller or drive qualification. "
        "Resize views replay emitted cells without inventing historical terminal reflow.")
    lines = ["<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'>",
        "<title>" + html.escape(heading) + "</title><style>body{font:16px/1.5 system-ui,sans-serif;color:#172332;background:#f5f7fa;margin:2rem}"
        "main{max-width:110rem;margin:auto}h1,h2{line-height:1.2}p{max-width:90ch}nav{display:flex;flex-wrap:wrap;gap:.5rem 1rem}"
        "a{color:#145a9e}section{margin:3rem 0}figure{display:inline-block;vertical-align:top;margin:0 1rem 2rem 0;max-width:100%}"
        "img{max-width:100%;height:auto;border-radius:5px}figcaption{font-size:.9rem}code{overflow-wrap:anywhere}</style><main>",
        "<h1>" + html.escape(heading) + "</h1><p>" + html.escape(description) + "</p>",
        "<p>Runtime SHA-256: <code>" + manifest["source_sha256"] + "</code></p><nav>"]
    for case in manifest["cases"]:
        lines.append('<a href="#%s">%s</a>' % (case["name"], case["name"]))
    lines.append("</nav>")
    for case in manifest["cases"]:
        name = case["name"]
        lines.append('<section id="%s"><h2>%s</h2><p>%s × %s cells · exit %s · %s · '
            '<a href="%s.txt">Printable transcript</a> · <a href="%s.ansi.txt">Exact bytes</a></p>' %
            (name, name, case["columns"], case["rows"], case["exit_status"], case["capture"], name, name))
        for image in case["images"]:
            if image['file'].endswith('.viewport.txt'):
                lines.append('<p><a href="%s">%s (monospaced viewport)</a></p>' % (image['file'], html.escape(image['title'])))
            else:
                lines.append('<figure><img loading="lazy" src="%s" alt="%s"><figcaption>%s</figcaption></figure>' %
                    (image["file"], html.escape(image["title"], quote=True), html.escape(image["title"])))
        lines.append("</section>")
    lines.append("</main></html>")
    (destination / "index.html").write_text("\n".join(lines), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "docs" / "images")
    parser.add_argument("--case", action="append", default=[], help="Named subset for development; omit for complete release matrix")
    parser.add_argument("--baseline", action="store_true", help="Also capture authentic 0.8.1 from the pinned Git commit; requires repository history")
    parser.add_argument("--text-only", action="store_true", help="Capture the original PTY bytes and replayed cells without any images")
    parser.add_argument("--retain-failures", action="store_true", help="Keep failed synthetic transcripts and continue; any failure still gives a nonzero exit")
    args = parser.parse_args()
    capture.TEXT_ONLY = args.text_only
    destination = args.output.resolve()
    destination.mkdir(parents=True, exist_ok=True)
    source, runtime = ROOT / "disktest.py", capture.load_runtime()
    before = digest(source)
    runtime_before = runtime_binding(ROOT)
    labels = [capture.BASE_PROMPT_PATTERN]
    metadata_labels = [spec.label for spec in runtime.SETTING_SPECS]
    metadata_labels += [value[0] for value in runtime.PARAMETERS.values()]
    for label in metadata_labels:
        labels.append(re.escape(label))
        question = re.fullmatch(r"(.+?)\s+\(([^()]*)\)", str(label))
        if question:
            # Current freeform inputs move range/format help before the short
            # question. Keep full labels for the authentic historical reader.
            labels.append(re.escape(question[1]))
    labels += [r"Work order reference", r"Log level", r"New log destination", r"Option group", r"Detail", r"Completed run", r"Device \(path, number, or filter TEXT\)",
        r"Device", r"Step", r"Parameter to adjust", r"Collect these diagnostics", r"Start with this SMART limitation",
        r"Advanced setting", r"Require an additional full logical read", r"Add full zero readback/comparison",
        r"Drive self-tests", r"Pause after every completed stage", r"Discard after testing",
        r"Continue with these changes", r"After [a-z0-9_-]+: press Enter to continue", r"Next action",
        r"Run one read-only recheck", r"Select the device again",
        r"Adopt the data preservation plan", r"Remove the voluntary preservation restriction",
        r"Review this exact part as generic", r"Type the serial and site review reference",
        r"Logging setup", r"Save a qualification report after this run", r"Report destination", r"Save another report copy",
        r"Wait for cooling before this step"]
    capture.BASE_PROMPT_PATTERN = "|".join(labels)
    capture.old_gallery.displayed_prompt = prompt_reader
    available = cases()
    baseline_source = None
    if args.baseline:
        baseline_source = subprocess.run(["git", "show", BASELINE_COMMIT + ":disktest.py"], cwd=str(ROOT),
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True, timeout=15).stdout
        if hashlib.sha256(baseline_source).hexdigest() != BASELINE_SHA256:
            raise RuntimeError("Historical source does not match the independently recovered 0.8.1 digest")
        historical = dict(available[0], name="baseline-081-hdd-80x50", start="no", expected=130,
            script=[("Start this procedure", "settings"), ("Setting", "")],
            images=("identity", "plan", "work-order", "start", "settings"), prompt_selectors={}, baseline=True)
        available.append(historical)
    selected = [case for case in available if not args.case or case["name"] in args.case]
    if set(args.case) - {case["name"] for case in selected}:
        parser.error("Unknown capture case")
    manifest = {"schema_version": 3 if args.text_only else 2, **runtime_before, "program_version": runtime.VERSION,
        "captured_at": datetime.datetime.now(datetime.timezone.utc).isoformat(), "source_sha256": before,
        "hardware": "synthetic fixtures; no real disk commands or workload",
        "method": "Actual PTY/redirected bytes replayed by retained terminal-cell renderer",
        "reproduce": "python3 tools/capture_startup.py" + (" --text-only" if args.text_only else "") + (" --baseline" if args.baseline else ""), "complete_matrix": not bool(args.case),
        "generator_inputs": {name: digest(ROOT / name) for name in ("tools/capture_startup.py", "tools/screen_prompts_rc5.py",
            "tests/generate_previews_07.py", "tests/generate_previews_06.py", "tests/generate_mock_buffers.py",
            "tests/journal_fault_entry_rc5.py")}, "cases": [], "failures": []}
    with tempfile.TemporaryDirectory(prefix="disktest-captures-") as temporary:
        for case in selected:
            print("Capturing " + case["name"], flush=True)
            if case.get("baseline"):
                historical_path = Path(temporary) / "disktest-0.8.1.py"
                historical_path.write_bytes(baseline_source)
                capture.SCRIPT = historical_path
                historical_runtime = capture.load_runtime()
                try:
                    manifest["cases"].append(capture_one(case, historical_runtime, Path(temporary), destination))
                finally:
                    capture.SCRIPT = source
            else:
                try:
                    manifest["cases"].append(capture_one(case, runtime, Path(temporary), destination))
                except Exception as exc:
                    if not args.retain_failures:
                        raise
                    failure = {"name": case["name"], "reason": str(exc), "files": []}
                    # The temporary folder contains only synthetic fixtures and
                    # actual transcript bytes. Preserve the failed buffer, not a
                    # reconstructed or invented substitute.
                    if capture.DEST.is_dir():
                        for path in sorted(capture.DEST.glob("*.ansi.txt")):
                            if path.is_file() and not path.is_symlink():
                                name = case["name"] + "-failed-" + path.name
                                target = destination / name
                                shutil.copyfile(path, target)
                                failure["files"].append({"file": name, "bytes": target.stat().st_size,
                                                         "sha256": digest(target)})
                                try:
                                    plain = capture.old_gallery.printable_terminal(target.read_text(encoding="utf-8"))
                                    text = target.with_suffix(".printable.txt")
                                    text.write_text(plain, encoding="utf-8")
                                    failure["files"].append({"file": text.name, "bytes": text.stat().st_size,
                                                             "sha256": digest(text)})
                                except Exception:
                                    pass
                    manifest["failures"].append(failure)
                    print("FAILED %s: %s" % (case["name"], str(exc).splitlines()[0]), flush=True)
    manifest["complete_matrix"] = manifest["complete_matrix"] and not manifest["failures"]
    if digest(source) != before or runtime_before != runtime_binding(ROOT):
        raise RuntimeError("Runtime changed during capture; regenerate before publication")
    if any(digest(ROOT / name) != value for name, value in manifest["generator_inputs"].items()):
        raise RuntimeError("Capture generator changed during capture; regenerate before publication")
    manifest["summary"] = {"sessions": len(manifest["cases"]),
        "images": 0 if args.text_only else sum(len(case["images"]) for case in manifest["cases"]),
        "text_viewports": sum(len(case["images"]) for case in manifest["cases"]) if args.text_only else 0,
        "failures": len(manifest["failures"]),
        "prompts": sum(len(case["prompts"]) for case in manifest["cases"]), "physical_hardware_qualified": False}
    write_gallery(destination, manifest)
    gallery = destination / "index.html"
    manifest["gallery"] = {"file": gallery.name, "sha256": digest(gallery), "bytes": gallery.stat().st_size}
    (destination / "startup-manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest["summary"], sort_keys=True))
    return 1 if manifest["failures"] else 0


if __name__ == "__main__":
    sys.exit(main())
