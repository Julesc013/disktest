#!/usr/bin/env python3
"""Generate requested demonstration artifacts, never run a live device job.

This development helper writes demonstration artifacts deliberately. Every child
uses --simulate; optional evidence logs are created only in a private temporary
directory and copied byte-for-byte into the demonstration collection.
"""
import codecs
import errno
import fcntl
import hashlib
import json
import os
from pathlib import Path
import pty
import re
import selectors
import shlex
import subprocess
import struct
import sys
import tempfile
import termios
import time

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "disktest.py"
DEST = ROOT / "mock_buffers"
SOURCE_SHA256 = hashlib.sha256(SCRIPT.read_bytes()).hexdigest()
sys.path.insert(0, str(ROOT / "tools"))
from source_metadata import runtime_declarations
PROGRAM_VERSION = runtime_declarations(SCRIPT)["VERSION"]
COMPANIONS = []
CAPTURE_COUNTS = {"pty": 0, "pipe": 0}

CASES = (
    ("sata-hdd", 0, ()),
    ("sas-hdd", 0, ()),
    ("sata-ssd", 0, ()),
    ("nvme-ssd", 0, ()),
    ("nvme-4kn", 0, ()),
    ("hpe-hdd", 0, ()),
    ("emc-520", 4, ()),
    ("sun-disk", 4, ()),
    ("usb-limited", 4, ()),
    ("medium-error", 2, ()),
    ("crc-error", 2, ()),
    ("unsupported-selftest", 3, ()),
    ("identity-change", 2, ()),
    ("discard-error", 2, ("--discard",)),
    ("cancel", 130, ()),
)


# These are invented job facts, never actual orders, parts or station addresses.
# Every ordinary synthetic run receives the same explicit combined job attestation
# as an argument-driven live run would require. There is no simulation bypass.
JOB_DETAILS = (
    "--order-ref", "MOCK-QO-2026-0001", "--part-number", "MOCK-CARRIER-PART",
    "--order-reviewed", "yes",
    "--part-match", "yes", "--system-match", "yes", "--full-write-required", "no",
)
ROUTE_CASES = (
    ("unknown_system_handoff", "Unresolved intended system blocks qualification despite eligible 512e geometry",
     "sata-hdd", 4, ("--intended-system", "unknown"),
     ("HANDOFF unknown:", "INVENTORY ONLY")),
    ("equallogic_single_disk_handoff", "EqualLogic requires a matching array and one-at-a-time station procedure",
     "sata-hdd", 4, JOB_DETAILS + ("--intended-system", "dell-equallogic", "--target-system", "dell-equallogic"),
     ("HANDOFF dell-equallogic:", "ONE DISK AT A TIME", "INVENTORY ONLY")),
    ("vnx2_512_handoff", "A declared VNX2 system and Dell EMC label require the reviewed array procedure",
     "sas-hdd", 4, JOB_DETAILS + ("--intended-system", "emc-vnx2", "--target-system", "emc-vnx2", "--brand", "Dell EMC"),
     ("512 logical / 512 physical bytes", "HANDOFF emc-vnx2:", "Gen1 bind/cleanup commands are not assumed valid", "INVENTORY ONLY")),
    ("job_not_checked_hold", "The automatic HDD plan is shown, but missing job confirmation prevents execution",
     "sata-hdd", 2, (),
     ("FINAL CONCLUSION", "Work-order checks are not confirmed")),
    ("job_checked_automatic_hdd", "Confirmed job and local eligibility: the automatically derived HDD procedure runs",
     "sata-hdd", 0, JOB_DETAILS + ("--target-system", "generic-linux"),
     ("FINAL CONCLUSION", "PASS", "Final company disposition")),
    ("hpe_full_write_requirement", "HP/HPE HDD: an explicit full-range write requirement selects zeroing and independent comparison",
     "hpe-hdd", 0, ("--full-write-required", "yes"),
     ("Full zero write: COMPLETE", "Full readback: COMPLETE — independent zero comparison", "PASS")),
    ("restrictive_policy_cap", "A matching site restriction caps the automatic HDD procedure to read-only coverage",
     "sata-hdd", 3, ("--policy-file", "policy.example.json"),
     ("Matched restrictive rule", "Permitted read checks - writing is prohibited", "FINAL CONCLUSION", "LIMITED")),
)


def output_mode(options):
    if "--output" in options:
        return options[options.index("--output") + 1]
    return "normal"


def header(title, command, mode="normal", capture="Complete plain-text capture; colors disabled."):
    return (
        "SYNTHETIC MOCK TERMINAL BUFFER — NOT A REAL DRIVE TEST\n"
        + title + "\n"
        + "Produced by executing the delivered program's synthetic backend and common workflow.\n"
        + "All identities, device responses, capacities, native timings and rates below are fixtures.\n"
        + "The displayed program elapsed time is the simulation's wall time, not hardware test duration.\n"
        + "No real storage command or device I/O was executed. Native fixture responses model selected\n"
        + "fields; they are not a complete catalog of every vendor's possible diagnostic output.\n"
        + "This file contains the complete selected display, not an excerpt of its stages.\n"
        + "Program SHA256 at generation: " + SOURCE_SHA256 + "\n"
        + "Output mode: " + mode + ". " + capture + "\n"
        + "Normal mode includes baseline/final human SMART evidence and workload results.\n"
        + "Native adds deeper diagnostics; debug adds machine responses and repeated probes.\n"
        + "$ " + shlex.join(command) + "\n\n"
    )


def normalize(text):
    """Presentation wrapping must not change the meaning of branch assertions."""
    return " ".join(text.split())


def require_evidence(title, text, required):
    normalized = normalize(text)
    for evidence in required:
        if normalize(evidence) not in normalized:
            raise RuntimeError("%s: expected branch evidence missing: %s" % (title, evidence))


ANSI = re.compile(r"\x1b\[([?0-9;]*)([A-Za-z])")
PROMPT_LABEL = re.compile(
    r"Device \(for example sda or nvme0n1\)|Does this model and serial match your drive|"
    r"Brand/OEM on the physical label|Save a log file|Save diagnostic evidence|Log destination|"
    r"Are all these work-order checks complete|Start this procedure|"
    r"Collect the diagnostic information above|Setting|"
    r"After [a-z0-9_-]+: (?:continue, wait or stop|press Enter to continue)|Ready to resume|"
    r"Continue with these changes|Run one read-only recheck|Select the device again(?: or stop)?|"
    r"Quit this run\??|Resume this run|Reuse these settings for a fresh run"
)


def printable_terminal(text):
    """Apply emitted SGR/CR/EL controls to logical lines, retaining raw separately.

    This is not a complete terminal emulator or a claim to reproduce its font,
    automatic physical-line wrapping, or resize reflow. Native application
    controls have already been escaped by UI; only our own known controls act.
    """
    lines, line, column, index = [[]], 0, 0, 0
    while index < len(text):
        char = text[index]
        if char == "\x1b":
            match = ANSI.match(text, index)
            if not match:
                raise RuntimeError("Unrecognized terminal control in captured UI")
            parameters, command = match.groups()
            if command == "m":
                pass
            elif command == "K" and parameters in ("", "0"):
                del lines[line][column:]
            elif command == "K" and parameters == "2":
                lines[line] = []
            elif command == "A" and (not parameters or parameters.isdecimal()):
                line = max(0, line - max(1, int(parameters or 1)))
            elif command in ("h", "l") and parameters == "?2004":
                pass
            else:
                raise RuntimeError("Unexpected cursor/screen control in captured UI: " + repr(match.group()))
            index = match.end()
            continue
        if char == "\r":
            column = 0
        elif char == "\n":
            line += 1
            if line == len(lines):
                lines.append([])
            column = 0
        else:
            if char == "\t":
                chars = " " * (8 - column % 8)
            else:
                chars = char
            for item in chars:
                row = lines[line]
                if column >= len(row):
                    row.extend(" " * (column - len(row)))
                    row.append(item)
                else:
                    row[column] = item
                column += 1
        index += 1
    return "\n".join("".join(row) for row in lines)


def displayed_prompt(buffer):
    """Recognize wrapped/color prompts, including the narrow-window '> ' form."""
    if not ANSI.sub("", buffer[-256:]).endswith((": ", "> ", ":")):
        return None
    plain = printable_terminal(buffer)
    if not plain.endswith((": ", "> ", ":")):
        return None
    flat = normalize(plain)
    candidates = list(PROMPT_LABEL.finditer(flat))
    for match in reversed(candidates):
        suffix = flat[match.end():]
        if (suffix.startswith(" [") and "[" not in suffix[2:] or
                suffix == ":" and "press Enter to continue" in match.group()):
            return flat[match.start():]
    return None


def capture_interactive(title, scenario, extra, expected, responder, verifier,
                        columns=80, term="xterm-256color", live=False,
                        raw_name=None, resizes=(), working_directory=None, color=False,
                        rows=24, event_log=None):
    """Drive the real program through a PTY, capturing all displayed lines/echoes."""
    options = ["--simulate", scenario, "--interactive", "--color", "auto" if color else "never",
               "--progress", "auto" if live else "plain"] + list(extra)
    if "--simulate" not in options:
        raise RuntimeError("Interactive generator may only run synthetic scenarios")
    master, slave = pty.openpty()
    fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", rows, columns, 0, 0))
    environment = dict(os.environ, COLUMNS=str(columns), LINES=str(rows), TERM=term, PYTHONIOENCODING="utf-8")
    if color:
        environment.pop("NO_COLOR", None)
    process = subprocess.Popen([sys.executable, str(SCRIPT)] + options, stdin=slave,
        stdout=slave, stderr=slave, cwd=str(working_directory or ROOT), close_fds=True, env=environment)
    os.close(slave)
    selector = selectors.DefaultSelector()
    selector.register(master, selectors.EVENT_READ)
    buffer = ""
    decoder = codecs.getincrementaldecoder("utf-8")("backslashreplace")
    handled_length = -1
    prompts = []
    changed_widths = []
    raw_chunks = []
    pending_resizes = list(resizes)
    deadline = time.monotonic() + 20
    try:
        while selector.get_map():
            if time.monotonic() >= deadline:
                raise RuntimeError("Interactive synthetic demonstration exceeded 20 seconds: " + title)
            for key, _ in selector.select(0.1):
                try:
                    data = os.read(key.fd, 65536)
                except OSError as exc:
                    if exc.errno == errno.EIO:
                        data = b""
                    else:
                        raise
                if not data:
                    selector.unregister(master)
                    break
                raw_chunks.append(data)
                buffer += decoder.decode(data, final=False)
            prompt = displayed_prompt(buffer) if len(buffer) != handled_length else None
            if prompt is not None:
                prompts.append(prompt)
                if len(prompts) > 80:
                    raise RuntimeError("Synthetic prompt loop exceeded 80 questions: " + title)
                answer = responder(prompt, prompts, buffer)
                if pending_resizes and prompt.startswith(pending_resizes[0][0]):
                    trigger, width = pending_resizes.pop(0)
                    fcntl.ioctl(master, termios.TIOCSWINSZ, struct.pack("HHHH", rows, width, 0, 0))
                    changed_widths.append((trigger, width))
                    if event_log is not None:
                        event_log.append({"kind": "resize", "byte_offset": sum(map(len, raw_chunks)),
                                          "columns": width, "rows": rows, "trigger": trigger})
                handled_length = len(buffer)
                os.write(master, (answer + "\n").encode())
        buffer += decoder.decode(b"", final=True)
        code = process.wait(timeout=5)
    finally:
        selector.close()
        os.close(master)
        if process.poll() is None:
            process.kill()
            process.wait(timeout=5)
    raw = b"".join(raw_chunks)
    buffer = printable_terminal(buffer) if live or color else buffer.replace("\r\n", "\n")
    if code != expected or "FINAL CONCLUSION" not in buffer or "Traceback" in buffer:
        raise RuntimeError("%s: expected exit %s with a complete conclusion, got %s\n%s" %
                           (title, expected, code, buffer[-8000:]))
    verifier(prompts, buffer)
    if pending_resizes:
        raise RuntimeError("Resize scenario did not reach requested stage boundaries: " + repr(pending_resizes))
    if term == "dumb" and b"\x1b[" in raw:
        raise RuntimeError("Dumb-terminal capture unexpectedly contains ANSI controls")
    if live and term != "dumb" and b"\r\x1b[K" not in raw:
        raise RuntimeError("Capable PTY capture never used the live progress row")
    capture = "Actual PTY, initial width %s, TERM=%s; append-only, color-free capture." % (columns, term)
    if raw_name:
        COMPANIONS.append((DEST / raw_name, raw, "raw-pty"))
        capture = ("Actual PTY, initial width %s, TERM=%s; printable logical-line rendering.\n"
                   "SGR colors and overwritten progress frames are retained in the exact raw trace: %s\n"
                   "This view is not a terminal emulator's physical wrap/reflow screenshot." % (columns, term, raw_name))
        if changed_widths:
            capture += "\nObserved ioctl resize sequence: " + ", ".join("%s -> %s columns" % item for item in changed_widths) + "."
    CAPTURE_COUNTS["pty"] += 1
    return header(title, ["python3", "disktest.py"] + options, output_mode(options), capture) + buffer + "\nPROCESS EXIT STATUS: %s\n" % code


def interactive_buffer():
    """Automatic HDD procedure: identity correction, help, commands and safe wait."""
    state = {"identity": 0, "approval": 0, "setting": 0, "job": 0, "waited": False}
    def answer(prompt, prompts, buffer):
        if prompt.startswith("Device ("):
            return ""
        if prompt.startswith("Does this model and serial match your drive"):
            state["identity"] += 1
            return "no" if state["identity"] == 1 else "yes"
        if prompt.startswith("Brand/OEM"):
            return ""
        if prompt.startswith("Save a log file"):
            return ""
        if prompt.startswith("Are all these work-order checks complete"):
            state["job"] += 1
            return "yes"
        if prompt.startswith("Start this procedure"):
            state["approval"] += 1
            return {1: "?", 2: "commands", 3: "settings"}.get(state["approval"], "yes")
        if prompt.startswith("Setting"):
            state["setting"] += 1
            return "?" if state["setting"] == 1 else "0"
        if prompt.startswith("After baseline:") and not state["waited"]:
            state["waited"] = True
            return ""
        if prompt.startswith("After ") or prompt.startswith("Ready to resume"):
            return ""
        raise RuntimeError("Unexpected HDD-review prompt: " + prompt)
    def verify(prompts, buffer):
        if state["identity"] != 2 or state["approval"] != 4 or state["setting"] != 2 or not state["waited"] or not state["job"]:
            raise RuntimeError("HDD-review interactions not completed: " + repr(state))
        require_evidence("hdd-review", buffer, ("Back to device selection", "Command detail", "Optional test settings",
                                                "After baseline: press Enter to continue", "FINAL CONCLUSION", "PASS"))
        if any(prompt.startswith(("Test to run", "Result context", "Intended deployment")) for prompt in prompts):
            raise RuntimeError("Removed procedure selector reappeared")
    return capture_interactive("Automatic HDD procedure: physical identity rejection, job check, command/settings review and stage wait/resume",
        "sata-hdd", ("--self-test", "short", "--step"), 0, answer, verify)


def normal_ssd_buffer():
    """Normal SSD procedure with the minimum factual review and one start approval."""
    def answer(prompt, prompts, buffer):
        if prompt.startswith("Does this model"):
            return "yes"
        if prompt.startswith("Device ("):
            return ""
        if prompt.startswith("Brand/OEM"):
            return "Dell"
        if prompt.startswith("Save a log file"):
            return ""
        if prompt.startswith("Are all these work-order checks complete"):
            return "yes"
        if prompt.startswith("Start this procedure"):
            return "yes"
        raise RuntimeError("Unexpected SSD-demo prompt: " + prompt)
    def verify(prompts, buffer):
        if len(prompts) != 6:
            raise RuntimeError("Normal SSD expected device, identity, OEM, optional log, job check, and start: " + repr(prompts))
        require_evidence("normal-ssd", buffer, ("Dell", "SSD coverage", "File logging off", "FINAL CONCLUSION", "PASS"))
        if any(prompt.startswith(("Test to run", "Result context", "Drive self-tests", "Intended deployment")) for prompt in prompts):
            raise RuntimeError("Normal SSD has an unnecessary choice")
    return capture_interactive("Normal NVMe SSD session: detected procedure, Dell physical label, job confirmation and deliberate start",
        "nvme-ssd", (), 0, answer, verify)


def legacy_dell_buffer():
    """Unsupported internal self-tests do not silently become successful tests."""
    def answer(prompt, prompts, buffer):
        if prompt.startswith("Does this model"):
            return "yes"
        if prompt.startswith("Device ("):
            return ""
        if prompt.startswith("Brand/OEM"):
            return "Dell"
        if prompt.startswith("Save a log file"):
            return ""
        if prompt.startswith("Are all these work-order checks complete"):
            return "yes"
        if prompt.startswith("Start this procedure"):
            return "yes"
        raise RuntimeError("Unexpected legacy-NVMe prompt: " + prompt)
    def verify(prompts, buffer):
        if any(prompt.startswith("Drive self-tests") for prompt in prompts):
            raise RuntimeError("Unsupported self-test prompted as though available")
        require_evidence("legacy-dell", buffer, ("INTEL MOCK NVME SSD", "MOCK-DELL-NVME-0001", "Dell",
                                                 "unsupported", "FINAL CONCLUSION", "LIMITED"))
        if re.search(r"CMD \[SYNTHETIC\] nvme (?:device-self-test|self-test-log)\b", buffer):
            raise RuntimeError("Unsupported NVMe self-test command was sent")
    return capture_interactive("Legacy Intel-model/Dell-label NVMe: supported SSD workload, unsupported internal self-test reported as a limitation",
        "nvme-legacy-dell", (), 3, answer, verify)


def permission_blocked_buffer():
    """Access failure stops workload; optional diagnostic log can be declined."""
    def answer(prompt, prompts, buffer):
        if len(prompts) == 1 and prompt.startswith("Device ("):
            return ""
        if prompt.startswith("Save diagnostic evidence"):
            return "no"
        raise RuntimeError("Blocked drive unexpectedly continued the wizard: " + prompt)
    def verify(prompts, buffer):
        if len(prompts) != 2 or not prompts[1].startswith("Save diagnostic evidence"):
            raise RuntimeError("Permission fixture should only add the optional diagnostic-log question")
        require_evidence("permission-blocked", buffer, ("TESTING BLOCKED", "No workload", "FINAL CONCLUSION", "NOT STARTED", "Permission denied"))
        if re.search(r"CMD \[SYNTHETIC\] (?:dd|fio|parted|mkfs\.ext4|blkdiscard)\b", buffer):
            raise RuntimeError("Blocked fixture reached a workload command")
    return capture_interactive("Blocked NVMe access fixture: health/process checks fail; diagnostic log is offered and declined without workload",
        "nvme-permission-denied", (), 2, answer, verify)


def capture_case(title, scenario, expected, extra, required=(), job_checked=True):
    options = ["--simulate", scenario, "--allow-destructive", "--yes",
               "--self-test", "both", "--recovery", "auto", "--color", "never"]
    if job_checked:
        options.append("--job-checked")
    options += list(extra)
    if "--log" not in options:
        options.append("--no-log")
    command = ["python3", "disktest.py"] + options
    result = subprocess.run([sys.executable, str(SCRIPT)] + options, cwd=str(ROOT), capture_output=True,
                            text=True, timeout=15)
    if result.returncode != expected or "FINAL CONCLUSION" not in result.stdout or "Traceback" in result.stderr:
        raise RuntimeError("%s: expected exit %s and complete conclusion, got %s\n%s\n%s" %
                           (title, expected, result.returncode, result.stdout[-6000:], result.stderr))
    require_evidence(title, result.stdout, required)
    body = header(title, command, output_mode(options)) + result.stdout
    if result.stderr:
        body += "\nPROCESS STDERR:\n" + result.stderr
    CAPTURE_COUNTS["pipe"] += 1
    return body + "\nPROCESS EXIT STATUS: %s\n" % result.returncode


def retain_log(path, name, screen):
    """Preserve the actual logger artifact, not a hand-built imitation."""
    if not path.is_file() or path.stat().st_mode & 0o777 != 0o600:
        raise RuntimeError("Expected a newly created private evidence log: " + str(path))
    raw = path.read_bytes()
    text = raw.decode("utf-8", errors="strict")
    if b"\x1b" in raw or b"\r" in raw:
        raise RuntimeError("Plain evidence log contains live ANSI/CR controls")
    require_evidence("actual-debug-log", text, ("FINAL CONCLUSION", "CMD [SYNTHETIC]", '"model_name"'))
    if text.count("CMD [SYNTHETIC]") <= screen.count("CMD [SYNTHETIC]"):
        raise RuntimeError("Default debug log did not retain more command evidence than normal display")
    COMPANIONS.append((DEST / name, raw, "evidence-log"))


def normal_log_buffer():
    """Exercise actual argument-driven --log with normal display and default debug detail."""
    name = "27_normal_display_with_debug_log.log.txt"
    with tempfile.TemporaryDirectory(prefix="disktest-demo-log-") as temporary:
        logfile = Path(temporary) / "MOCK_NVME_SSD_SIM-NVME-SSD.log.txt"
        title = ("Normal display with an independent default-debug log\n"
                 "The real program creates a new log in a private temporary directory.\n"
                 "That file is copied byte-for-byte to %s; the temporary original is then removed." % name)
        body = capture_case(title, "nvme-ssd", 0,
                            ("--output", "normal", "--log", str(logfile)),
                            ("FINAL CONCLUSION", "PASS", "debug", "START OF INFORMATION SECTION"))
        retain_log(logfile, name, body)
        return body


def terminal_buffer(name, columns, term="xterm-256color", resizes=()):
    """Real child PTY, real TIOCSWINSZ changes, synthetic device backend only."""
    def answer(prompt, prompts, buffer):
        if prompt.startswith("Does this model"):
            return "yes"
        if prompt.startswith(("Device (", "Brand/OEM", "Save a log file")):
            return ""
        if prompt.startswith(("Are all these work-order checks complete", "Start this procedure")):
            return "yes"
        if prompt.startswith("After "):
            return ""
        raise RuntimeError("Unexpected terminal-demonstration prompt: " + prompt)
    def verify(prompts, buffer):
        require_evidence("terminal-demo", buffer, ("File logging off", "FINAL CONCLUSION", "PASS", "100.0"))
        if not resizes and len(prompts) != 6:
            raise RuntimeError("Terminal demo expected six ordinary startup prompts, got " + repr(prompts))
    title = "Actual PTY: %s columns, TERM=%s, automatic progress and color" % (columns, term)
    if resizes:
        title += "; resize at completed-stage boundaries, with defaults accepted on the newly wrapped prompts"
    return capture_interactive(title, "nvme-ssd", ("--step",) if resizes else (), 0, answer, verify,
                               columns=columns, term=term, live=True, raw_name=name + ".ansi.txt",
                               resizes=resizes, color=True)


def interactive_log_buffer():
    """Accept the real identity-derived filename and independent default debug level."""
    name = "34_interactive_log_default_filename.log.txt"
    def answer(prompt, prompts, buffer):
        if prompt.startswith("Does this model"):
            return "yes"
        if prompt.startswith(("Device (", "Log destination")):
            return ""
        if prompt.startswith("Brand/OEM"):
            return "Dell"
        if prompt.startswith(("Save a log file", "Are all these work-order checks complete", "Start this procedure")):
            return "yes"
        raise RuntimeError("Unexpected optional-log prompt: " + prompt)
    def verify(prompts, buffer):
        if len(prompts) != 7:
            raise RuntimeError("Optional log expected the six ordinary prompts plus destination, got " + repr(prompts))
        # Long absolute destination paths can wrap inside their filename. The
        # exact identity-derived name is checked against the created file below.
        require_evidence("interactive-log", buffer, ("Log detail", "debug", "FINAL CONCLUSION", "PASS"))
    with tempfile.TemporaryDirectory(prefix="disktest-demo-default-log-") as temporary:
        title = ("Interactive optional log: answer yes, then Enter accepts BRAND_MODEL_SERIAL.log.txt\n"
                 "This child starts in a private temporary directory. Its real debug log is\n"
                 "copied byte-for-byte to %s before that temporary directory is removed." % name)
        body = capture_interactive(title, "nvme-ssd", (), 0, answer, verify, working_directory=temporary)
        files = list(Path(temporary).iterdir())
        if len(files) != 1 or files[0].name != "Dell_SIMULATED_WORKSHOP_SSD_SIM-NVME-SSD.log.txt":
            raise RuntimeError("Interactive default filename or artifact count differs: " + repr(files))
        retain_log(files[0], name, body)
        return body


def main():
    COMPANIONS.clear()
    CAPTURE_COUNTS.update(pty=0, pipe=0)
    DEST.mkdir(exist_ok=True)
    records = []
    def save(name, body):
        path = DEST / name
        records.append((path, body))
    for index, (name, expected, extra) in enumerate(CASES, 1):
        body = capture_case(name + " / automatically derived procedure", name, expected, extra)
        save("%02d_%s.txt" % (index, name.replace("-", "_")), body)
    save("16_interactive_audit_wait_resume.txt", interactive_buffer())
    # The shared development workspace may have writable ancestors. Preserve the
    # production trust gate: stage an identical policy into a private temp folder.
    with tempfile.TemporaryDirectory(prefix="disktest-demo-policy-") as temporary:
        staged_policy = Path(temporary) / "policy.example.json"
        staged_policy.write_bytes((ROOT / "policy.example.json").read_bytes())
        staged_policy.chmod(0o600)
        for index, (name, title, scenario, expected, extra, required) in enumerate(ROUTE_CASES, 17):
            extra = list(extra)
            if "--policy-file" in extra:
                extra[extra.index("--policy-file") + 1] = str(staged_policy)
                title += ("\nThe delivered policy.example.json was copied byte-for-byte into a private temporary directory"
                          "\nfor this demonstration. The exact executed path and content digest appear below."
                          "\nThat temporary copy is removed afterward; use a trusted installed path for your own run.")
            save("%02d_%s.txt" % (index, name), capture_case(title, scenario, expected, extra, required, job_checked=name != "job_not_checked_hold"))
    save("24_normal_nvme_ssd_interactive.txt", normal_ssd_buffer())
    save("25_legacy_dell_nvme_interactive.txt", legacy_dell_buffer())
    save("26_permission_blocked_interactive.txt", permission_blocked_buffer())
    save("27_normal_display_with_debug_log.txt", normal_log_buffer())
    save("28_native_diagnostics.txt", capture_case("Same NVMe SSD with expanded human diagnostics",
         "nvme-ssd", 0, ("--output", "native"), ("FINAL CONCLUSION", "PASS")))
    save("29_debug_diagnostics.txt", capture_case("Same NVMe SSD with raw machine evidence and repeated probes on screen",
         "nvme-ssd", 0, ("--output", "debug"), ('"model_name"', "FINAL CONCLUSION", "PASS")))
    save("30_terminal_80_columns.txt", terminal_buffer("30_terminal_80_columns", 80))
    save("31_terminal_40_columns.txt", terminal_buffer("31_terminal_40_columns", 40))
    save("32_terminal_dumb.txt", terminal_buffer("32_terminal_dumb", 80, term="dumb"))
    save("33_terminal_resize_80_40_20_100.txt", terminal_buffer("33_terminal_resize_80_40_20_100", 80,
         resizes=(("After baseline:", 40), ("After short:", 20), ("After filesystem:", 100))))
    save("34_interactive_log_default_filename.txt", interactive_log_buffer())
    intro = (
        "DISKTEST — COMPLETE SYNTHETIC TERMINAL BUFFER COLLECTION\n"
        "These are mock demonstrations, NOT real device qualification records.\n"
        "Most examples use default normal output and retain the complete selected display.\n"
        "Examples 01–15 retain the original drive/error fixtures. Example 16 is an actual\n"
        "PTY-driven HDD procedure with consolidated identity review, help, command/settings\n"
        "review and stage wait/resume. Examples 17–23 show routing and restrictive policy.\n"
        "Example 24 is an actual normal NVMe SSD workshop session with a Dell label;\n"
        "25 shows explicit unsupported self-tests; 26 offers a diagnostic log after an access hold.\n"
        "27 pairs normal display with an actual independent debug log; 28/29 display native/debug.\n"
        "30–33 use actual 80/40-column/dumb/resizing PTYs. Their printable logical-line views\n"
        "apply known SGR/CR/EL controls; exact raw byte traces are separate .ansi.txt companions.\n"
        "34 accepts the optional interactive log and its identity-derived filename.\n"
        "The two .log.txt companions are byte-for-byte files created by the program's logger.\n"
        "Normal display hides deep/repeated probes; debug logs preserve that machine evidence.\n"
        "All company-order, carrier and station records are invented fixtures. A procedure\n"
        "PASS never claims that the company has accepted a disk or approved this software.\n"
        "No real storage commands/device I/O occur. Log examples create private temporary\n"
        "evidence files; this development helper copies them into the delivered collection.\n\n"
        + "\n".join("%02d. %s (%s bytes)" % (n, p.name, len(b.encode())) for n, (p, b) in enumerate(records, 1))
        + "\n\nCompanion artifacts:\n" + "\n".join("%s: %s (%s bytes)" % (kind, path.name, len(data)) for path, data, kind in COMPANIONS)
        + "\n\n"
    )
    aggregate = intro + "\n\n".join("=" * 78 + "\nFILE: " + path.name + "\n" + "=" * 78 + "\n" + body
                                        for path, body in records)
    selected = [records[index - 1] for index in (24, 25, 26, 27, 31, 32, 33, 34)]
    workshop_examples = (
        "DISKTEST — WORKSHOP UI EXAMPLES\n"
        "Complete selected normal displays; all devices, responses and results are synthetic.\n"
        "Includes ordinary identity review, unsupported self-tests, an early access hold,\n"
        "independent logging, narrow/dumb/resize fallback and the optional filename prompt.\n"
        "For actual live-row captures, this is a printable logical-line rendering, not a\n"
        "terminal emulator screenshot; corresponding .ansi.txt files retain all raw bytes.\n\n"
        + "\n\n".join("=" * 78 + "\nFILE: " + path.name + "\n" + "=" * 78 + "\n" + body
                          for path, body in selected)
    )
    ssd_session = records[23][1]
    if hashlib.sha256(SCRIPT.read_bytes()).hexdigest() != SOURCE_SHA256:
        raise RuntimeError("Program source changed during generation; no new collection was committed")
    for path, body in records:
        path.write_text(body, encoding="utf-8")
    for path, data, kind in COMPANIONS:
        path.write_bytes(data)
    # These three generated demonstrations were renamed when mode selection was
    # removed. Retain no obsolete 0.3 transcript alongside the current collection.
    for old_name in ("17_unknown_platform_inventory.txt", "20_company_missing_order_inventory.txt",
                     "21_company_attested_generic_read.txt"):
        old_path = DEST / old_name
        if old_path.exists():
            old_path.unlink()
    (ROOT / "MOCK_BUFFERS.txt").write_text(aggregate, encoding="utf-8")
    (ROOT / "WORKSHOP_UI_EXAMPLES.txt").write_text(workshop_examples, encoding="utf-8")
    (ROOT / "DEMO_SSD_SESSION.txt").write_text(ssd_session, encoding="utf-8")
    if sum(CAPTURE_COUNTS.values()) != len(records):
        raise RuntimeError("Invocation count does not match the retained display captures")
    manifest = {"program_sha256": SOURCE_SHA256, "program_invocations": len(records),
                "actual_pty_invocations": CAPTURE_COUNTS["pty"], "ordinary_pipe_invocations": CAPTURE_COUNTS["pipe"],
                "real_storage_commands": 0,
                "interpretation": "Command markers count captured announcements, not physical commands or test assertions. Normal screen captures omit internal probes; debug logs retain them.",
                "artifacts": []}
    for path, body in records:
        data = body.encode("utf-8")
        status = re.search(r"PROCESS EXIT STATUS: (\d+)\s*$", body)
        manifest["artifacts"].append({"file": path.name, "kind": "selected-display",
            "bytes": len(data), "lines": len(body.splitlines()), "sha256": hashlib.sha256(data).hexdigest(),
            "process_exit_status": int(status.group(1)),
            "synthetic_command_markers": body.count("CMD [SYNTHETIC]")})
    for path, data, kind in COMPANIONS:
        manifest["artifacts"].append({"file": path.name, "kind": kind, "bytes": len(data),
            "sha256": hashlib.sha256(data).hexdigest(),
            "synthetic_command_markers": data.count(b"CMD [SYNTHETIC]")})
    (DEST / "MANIFEST.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    guide = """# Disktest {version} — display and log examples

These are complete captures of **synthetic program runs**, not physical disk results. All identities and responses are invented. Start with [the ordinary SSD session](DEMO_SSD_SESSION.txt); it uses the default normal display, both supported self-tests and the default-no logging answer.

[Terminal previews](previews_06/INDEX.md) render actual captured PTY cells at several widths, with complete text and raw traces beside them. [Discovery examples](DISCOVERY_FIX_EXAMPLES.txt) contain eight current setup captures: model reconciliation, complete ATA/SCSI recovery, unresolved I/O/page errors, missing required evidence, fresh SCSI idle checks and a conflicting WWN. All eligible discovery examples decline Start; no qualification is executed by that harness. The earlier findings remain in [DISCOVERY_FIXES.md](DISCOVERY_FIXES.md).

| What to review | Capture |
|---|---|
| Ordinary six-question startup and results | [Normal SSD session](mock_buffers/24_normal_nvme_ssd_interactive.txt) |
| Unsupported internal self-tests, explicit limited coverage | [Legacy NVMe](mock_buffers/25_legacy_dell_nvme_interactive.txt) |
| Access failure stops setup | [Permission hold](mock_buffers/26_permission_blocked_interactive.txt) |
| Normal screen with a separate highest-detail log | [Screen](mock_buffers/27_normal_display_with_debug_log.txt) · [Actual debug log](mock_buffers/27_normal_display_with_debug_log.log.txt) |
| More diagnostic detail on screen | [Native](mock_buffers/28_native_diagnostics.txt) · [Debug](mock_buffers/29_debug_diagnostics.txt) |
| Automatic color/live progress in an 80-column PTY | [Printable view](mock_buffers/30_terminal_80_columns.txt) · [Raw ANSI trace](mock_buffers/30_terminal_80_columns.ansi.txt) |
| A 40-column PTY | [Printable view](mock_buffers/31_terminal_40_columns.txt) · [Raw ANSI trace](mock_buffers/31_terminal_40_columns.ansi.txt) |
| TERM=dumb, append-only fallback | [Printable view](mock_buffers/32_terminal_dumb.txt) · [Raw trace](mock_buffers/32_terminal_dumb.ansi.txt) |
| Actual resize 80 → 40 → 20 → 100 columns | [Printable view](mock_buffers/33_terminal_resize_80_40_20_100.txt) · [Raw ANSI trace](mock_buffers/33_terminal_resize_80_40_20_100.ansi.txt) |
| Select logging and accept the identity-derived filename | [Interactive screen](mock_buffers/34_interactive_log_default_filename.txt) · [Actual debug log](mock_buffers/34_interactive_log_default_filename.log.txt) |

## How these files were captured

The generator runs the delivered `disktest.py --simulate` through its shared procedure. Nine sessions use real pseudo-terminals; the resize example changes the PTY dimensions with `TIOCSWINSZ` at completed-stage boundaries. No physical storage command or device I/O is executed.

The color/live examples have two forms. The `.ansi.txt` companion contains the exact captured PTY bytes, including colors and overwritten progress frames. Its printable `.txt` view removes SGR formatting and applies carriage-return/erase-line updates to logical lines. This small renderer does **not** reproduce a terminal emulator's font, physical autowrap or resize reflow. It does not fabricate a screenshot. Native tables and exact command lines can exceed a narrow window; generated prose wraps.

The two `.log.txt` files were created by the program's actual optional logger in private temporary directories, then copied byte-for-byte. They contain plain UTF-8, with native controls visibly escaped and known native progress carriage returns normalized to separate lines. The highest-detail log retains command progress as well as rendered progress checkpoints, so it can contain more updates than the screen. Temporary original paths printed inside these examples no longer exist; the linked copies are the retained artifacts. Synthetic runs bypass the physical-device backing check; live log destinations must satisfy that guard.

[MOCK_BUFFERS.txt](MOCK_BUFFERS.txt) collects all 34 selected display captures. [WORKSHOP_UI_EXAMPLES.txt](WORKSHOP_UI_EXAMPLES.txt) collects eight useful UI sessions. [The manifest](mock_buffers/MANIFEST.json) records the program digest, per-artifact digests, byte counts, exit statuses and counts of captured synthetic command announcements. Those counts are neither physical commands nor validation-test counts.

Regenerate with `python3 tests/generate_mock_buffers.py` from this package directory. Generation refuses to commit a collection if the program source changes while captures are running. Existing historical oracle fixtures are not edited by the generator.
""".format(version=PROGRAM_VERSION)
    (ROOT / "UI_EXAMPLES.md").write_text(guide, encoding="utf-8")
    for path, body in records:
        print("%s: %s lines, %s bytes, %s displayed synthetic command markers" %
              (path.name, len(body.splitlines()), len(body.encode()), body.count("CMD [SYNTHETIC]")))
    for path, data, kind in COMPANIONS:
        print("%s: %s, %s bytes, %s captured synthetic command markers" %
              (path.name, kind, len(data), data.count(b"CMD [SYNTHETIC]")))
    print("Invocations: %s synthetic program runs (%s actual PTY, %s pipe); no real storage commands" %
          (len(records), manifest["actual_pty_invocations"], manifest["ordinary_pipe_invocations"]))
    print("Aggregate: %s bytes" % len(aggregate.encode()))
    print("WORKSHOP_UI_EXAMPLES.txt: %s bytes" % len(workshop_examples.encode()))
    print("DEMO_SSD_SESSION.txt: %s bytes" % len(ssd_session.encode()))


if __name__ == "__main__":
    main()
