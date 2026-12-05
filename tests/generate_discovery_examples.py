#!/usr/bin/env python3
"""Capture eight synthetic discovery/review sessions through the actual CLI.

Run from the package root:
    python3 tests/generate_discovery_examples.py

Uses real main(), Probe discovery/JSON parsers, policy, questions and formatting.
LinuxFixture intercepts all /dev, /proc and /sys access. A closed, queued runner
returns fabricated command responses and rejects everything outside read-only
discovery. execute() and subprocess.Popen() are additionally forbidden.

This writes DISCOVERY_FIX_EXAMPLES.txt only. It never tests a real disk.
"""
import contextlib
import copy
import dataclasses
import datetime
import hashlib
import io
import json
import os
import shlex
from unittest import mock

import shutil
import subprocess
from disktest_core import scenario_catalog
from disktest_core import command_builders
from disktest_core import command_runner
from disktest_core import disk_health
from disktest_core import engine
from disktest_core import execution_flow
from disktest_core import linux_discovery
from disktest_core import models
from disktest_core import simulation
from disktest_core import version
from test_foundation import ROOT
from test_probe import LinuxFixture
from test_smart_recovery_051 import evidence as ata_evidence
from test_scsi_sense_051 import fixed_sense, sense_hex


SEAGATE = "ST16000NM002J-2TW133"
MICRON = "Micron_5200_MTFDDAK3T8TDC_SED"
OPTIONAL_CAUSE = "Read SCT Status failed: scsi error unsupported scsi opcode"
SCSI_OPTIONAL_CAUSE = "scsiPrintGStatsPerf: Failed [unsupported field in scsi command]"


class CaptureRunner(command_runner.Runner):
    """Read-only fixture dispatcher; contains no subprocess or device open."""
    simulated = True

    def __init__(self, fixture, responses, ui, heartbeat):
        super().__init__(ui, heartbeat)
        self.fixture = fixture
        self.responses = list(responses)
        self.trace = []
        self.device = models.Device("/dev/sdz")

    def available(self, name):
        # Tool availability is a fixture fact. No actual executable is needed.
        return True

    def run(self, argv, timeout=0.0, display=True, announce=True):
        argv = list(argv)
        self.history.append(argv)
        if argv[0] == "lsblk":
            result = models.CommandResult(argv, 0, json.dumps({"blockdevices": self.fixture.nodes}))
        elif argv[0] == "wipefs" and argv[1:] == ["--no-act", "--json", "/dev/sdz"]:
            result = models.CommandResult(argv, 0, json.dumps({"signatures": []}))
        elif argv[0] == "smartctl":
            if not self.responses:
                raise AssertionError("Unqueued SMART request: " + shlex.join(argv))
            expected, response = self.responses.pop(0)
            if argv != expected:
                raise AssertionError("Unexpected SMART argv: %r != %r" % (argv, expected))
            result = dataclasses.replace(response, argv=argv)
        elif argv == disk_health.scsi_sense_command(self.device):
            result = models.CommandResult(argv, 0, sense_hex(fixed_sense()))
        else:
            raise AssertionError("Non-discovery command refused by fixture: " + shlex.join(argv))
        self.trace.append((argv, result.returncode))
        machine = argv[0] in ("lsblk", "smartctl", "wipefs")
        if announce:
            self.ui.say("$ " + shlex.join(argv))
        for stream, body in (("stdout", result.stdout), ("stderr", result.stderr)):
            if body:
                self.ui.log_native(body, machine=machine, stream=stream)
                if self.ui.detailed:
                    self.ui.raw(body, log=False)
        self.report_suppressed_error(result, self.ui.detailed)
        return result


def set_geometry(fixture, size, logical=512, physical=4096):
    fixture.size = size
    fixture.nodes[0].update(size=size, **{"log-sec": logical, "phy-sec": physical})
    for path, value in (("size", size // 512), ("queue/logical_block_size", logical),
                        ("queue/physical_block_size", physical)):
        fixture.write(fixture.base / path, str(value))


def make_ata(fixture, model, serial, size, physical=4096, hdd=False, status=0, diagnostics=()):
    set_geometry(fixture, size, physical=physical)
    fixture.nodes[0].update(model=model[:16], serial=serial, vendor="ATA", rev="SYN051",
                            tran="sas", rota=hdd)
    obj = ata_evidence(status=status, diagnostics=diagnostics)
    obj.update(model_name=model, serial_number=serial, firmware_version="SYN051",
               user_capacity={"blocks": size // 512, "bytes": size},
               physical_block_size=physical, rotation_rate=7200 if hdd else 0)
    obj["smartctl"]["output"] = [
        "smartctl 7.4 - SYNTHETIC DISCOVERY EXAMPLE", "",
        "Device Model: " + model, "Serial Number: " + serial,
        "User Capacity: %s bytes [SYNTHETIC]" % format(size, ","),
        "Sector Sizes: 512 bytes logical, %s bytes physical" % physical,
        "SMART overall-health self-assessment test result: PASSED",
    ] + list(diagnostics)
    obj["ata_smart_data"]["self_test"]["polling_minutes"] = {
        "short": 2, "extended": 900 if hdd else 30}
    return obj


def make_scsi(fixture, protection=False, status=0, diagnostics=()):
    set_geometry(fixture, 12_000_000_000_000, logical=4096, physical=4096)
    fixture.nodes[0].update(model="HUH721212AL4200", serial="SYNTHETIC-SCSI-060", vendor="HGST",
                            rev="SYN060", tran="sas", rota=True)
    obj = {
        "smartctl": {"exit_status": status, "output": ["smartctl 7.4 - SYNTHETIC DISCOVERY EXAMPLE", "",
            "Vendor: HGST", "Product: HUH721212AL4200", "Serial number: SYNTHETIC-SCSI-060",
            "Logical block size: 4096 bytes", "SMART Health Status: OK",
            "No Self-tests have been logged", ""] + list(diagnostics),
            "messages": [{"string": value, "severity": "error"} for value in diagnostics]},
        "device": {"type": "scsi", "protocol": "SCSI"},
        "vendor": "HGST", "product": "HUH721212AL4200", "serial_number": "SYNTHETIC-SCSI-060",
        "revision": "SYN060", "logical_unit_id": "0x5000000000000001",
        "user_capacity": {"blocks": fixture.size // 4096, "bytes": fixture.size},
        "logical_block_size": 4096, "physical_block_size": 4096, "rotation_rate": 7200,
        "smart_support": {"available": True, "enabled": True},
        "smart_status": {"passed": True}, "temperature": {"current": 31},
        "scsi_grown_defect_list": 0,
        "scsi_error_counter_log": {kind: {"total_uncorrected_errors": 0}
                                   for kind in ("read", "write", "verify")},
    }
    if protection:
        obj.update(scsi_protection_type=2, scsi_protection_interval_bytes_per_lb=8)
        obj["smartctl"]["output"].insert(5, "Protection: type 2; 8 bytes per logical block (SYNTHETIC)")
    return obj


def command_reply(obj, core=False):
    protocol = str(obj.get("device", {}).get("protocol", "")).lower()
    argv = command_builders.smart_command(models.Device("/dev/sdz", protocol=protocol), core=core)
    return argv, models.CommandResult(argv, obj["smartctl"]["exit_status"], json.dumps(obj))


def case_data(index, fixture):
    if index == 1:
        obj = make_ata(fixture, SEAGATE, "SYNTHETIC-SEAGATE-051", 16_000_000_000_000, hdd=True)
        return ("sata-hdd", "Seagate model truncation reconciled",
                "Exact 16-character kernel prefix; matching synthetic serial and WWN. Review is reached; operator declines.",
                [command_reply(obj)], 130)
    if index in (2, 3):
        optional = index == 2
        diagnostic = OPTIONAL_CAUSE if optional else "Read SMART Data failed: Input/output error"
        obj = make_ata(fixture, MICRON, "SYNTHETIC-MICRON-051-%s" % index,
                       4_000_000_000_000, physical=8192, status=4, diagnostics=[diagnostic])
        responses = [command_reply(obj)]
        if optional:
            core = copy.deepcopy(obj)
            core["smartctl"]["exit_status"] = 0
            core["smartctl"]["messages"] = []
            core["smartctl"]["output"].remove(diagnostic)
            responses.append(command_reply(core, core=True))
        return ("sata-ssd", "Micron with a recognized optional SCT incompatibility" if optional else "Micron with an unclassified I/O error",
                ("Synthetic known-optional cause plus an independently clean core response. This does NOT establish the cause of the user's real status 4. Review is reached; operator declines."
                 if optional else "Synthetic mandatory/unclassified I/O error. Status 4 is not automatically waived. Testing remains held and the cause is printed."),
                responses, 130 if optional else 2)
    if index == 4:
        obj = make_scsi(fixture)
        return ("sas-hdd", "Native SCSI with empty self-test history and a fresh clean sense response",
                "The empty history is not a completed test. A separate queued REQUEST SENSE response establishes current idle state. Review is reached; operator declines.",
                [command_reply(obj)], 130)
    if index == 5:
        obj = make_ata(fixture, SEAGATE, "SYNTHETIC-WWN-CONFLICT-051", 16_000_000_000_000, hdd=True)
        obj["wwn"]["id"] = 2
        return ("sata-hdd", "Conflicting nonzero WWNs remain held",
                "The shortened model is recognizable and serial agrees, but two nonzero WWNs differ. No operator override is offered.",
                [command_reply(obj)], 2)
    if index in (6, 7, 8):
        cause = "General statistics and performance log sense, page mismatch" if index == 7 else SCSI_OPTIONAL_CAUSE
        obj = make_scsi(fixture, protection=True, status=4, diagnostics=[cause])
        responses = [command_reply(obj)]
        if index != 7:
            core = make_scsi(fixture, protection=True)
            if index == 8:
                del core["scsi_error_counter_log"]["write"]
            responses.append(command_reply(core, core=True))
        titles = {6: "SCSI optional report recovered; 4096 data bytes and 8 protection bytes remain distinct",
                  7: "Malformed SCSI log-page response is not unsupported capability",
                  8: "Optional SCSI report failure does not excuse missing required core evidence"}
        descriptions = {6: "A recognized optional report is unsupported; the core query establishes all required evidence. The ordinary review is reached without an optional-gap question or forced LIMITED. PI verification is not claimed. Operator declines Start.",
                        7: "A fabricated page mismatch remains a hold. It is not reclassified as benign merely because health fields look healthy.",
                        8: "The fabricated core response lacks the required SCSI write-error counter. Successful query exit status alone cannot establish complete health evidence; testing stays held."}
        return "sas-hdd", titles[index], descriptions[index], responses, 130 if index == 6 else 2
    raise AssertionError("Unknown capture case")


def capture(index):
    output = io.StringIO()
    with LinuxFixture() as fixture:
        scenario, title, description, responses, expected_code = case_data(index, fixture)
        runners, prompts = [], []

        def factory(_scenario, ui, heartbeat):
            runner = CaptureRunner(fixture, responses, ui, heartbeat)
            runners.append(runner)
            return runner

        def answer(prompt):
            prompts.append(prompt)
            if len(prompts) > 12:
                raise AssertionError("Unbounded or unexpected wizard path")
            if prompt.startswith("Device"):
                response = "sdz"
            elif "Does this model and serial match" in prompt:
                response = "y"
            elif "Brand/OEM" in prompt:
                response = "Seagate" if index in (1, 5) else "HGST" if index in (4, 6, 7, 8) else "Micron"
            elif "work-order checks complete" in prompt:
                response = "yes"
            elif prompt.startswith("Start this procedure"):
                response = "no"
            else:
                raise AssertionError("Unexpected prompt: " + prompt)
            print(prompt + response)
            return response

        arguments = ["--simulate", scenario, "--interactive", "--no-log",
                     "--output", "normal", "--color", "never", "--progress", "plain"]
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output), \
                mock.patch.object(simulation, "SimRunner", side_effect=factory), \
                mock.patch.object(simulation, "SimProbe", side_effect=lambda runner, ui: linux_discovery.Probe(runner, ui)), \
                mock.patch.dict(scenario_catalog.SCENARIOS, {scenario: "Injected Linux/command fixture for this case; all evidence is fabricated."}), \
                mock.patch.object(shutil, "get_terminal_size", return_value=os.terminal_size((120, 30))), \
                mock.patch.object(execution_flow, "execute", side_effect=AssertionError("No example may execute a qualification stage")), \
                mock.patch.object(subprocess, "Popen", side_effect=AssertionError("No subprocess may execute in this fixture")), \
                mock.patch("builtins.input", side_effect=answer):
            code = engine.main(arguments)
        if code != expected_code:
            raise AssertionError("Case %s returned %s, expected %s:\n%s" % (index, code, expected_code, output.getvalue()))
        if len(runners) != 1 or runners[0].responses:
            raise AssertionError("Capture did not consume its exact queued discovery evidence")
        text = output.getvalue()
        if "\x1b" in text or "\r" in text:
            raise AssertionError("The printable capture contains terminal controls")
        trace = ["  status=%s  $ %s" % (status, shlex.join(argv)) for argv, status in runners[0].trace]
        if index in (1, 2, 4, 6) and not any(prompt.startswith("Start this procedure") for prompt in prompts):
            raise AssertionError("Expected eligible review was not reached")
        if index in (3, 5, 7, 8) and any(prompt.startswith("Start this procedure") for prompt in prompts):
            raise AssertionError("A held case reached test approval")
        if index in (2, 6):
            if "Recovered SMART diagnostics" not in text or "--accept-optional-smart-gap" in text:
                raise AssertionError("Complete recovered evidence was not shown through the ordinary review")
            original = "$ " + shlex.join(responses[0][0])
            core = "$ " + shlex.join(responses[1][0])
            if text.count(original) != 1 or text.count(core) != 1:
                raise AssertionError("Recovered review must show the actual original and core argv exactly once")
            if "Verified core evidence from this completed read-only query:" not in text:
                raise AssertionError("The verified core command was not presented as captured evidence")
            if "Recovered: Recovered" in text:
                raise AssertionError("Recovered diagnostic prefix was duplicated")
        if index == 6 and "end-to-end PI verification is not established" not in text:
            raise AssertionError("PI observation did not retain its qualification boundary")
    return ("CASE %s — %s\n%s\n\n" % (index, title, description) +
            "Harness invocation: python3 disktest.py " + shlex.join(arguments) + "\n" +
            "(The harness injects this case's fixtures; the same arguments alone use the stock simulation.)\n" +
            "--- Complete captured terminal session ---\n" + text +
            "--- End session; observed process return code: %s ---\n" % code +
            "Synthetic read-only dispatch trace (responses queued; no native command executed):\n" +
            "\n".join(trace) + "\n\n")


def main():
    program = ROOT / "disktest.py"
    before = hashlib.sha256(program.read_bytes()).hexdigest()
    captures = [capture(index) for index in range(1, 9)]
    after = hashlib.sha256(program.read_bytes()).hexdigest()
    if before != after:
        raise SystemExit("Program changed during capture; regenerate against a stable source.")
    generated = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    header = (
        "DISKTEST %s — SYNTHETIC DISCOVERY AND REVIEW EXAMPLES\n" % version.VERSION +
        "Generated: %s\nProgram SHA256: %s\n\n" % (generated, before) +
        "These are captured runs of the actual main(), Probe, parsers, policy, prompts and formatter.\n"
        "They are NOT hardware test results. The command runner and Linux device tree are injected fixtures;\n"
        "all serials, WWNs, capacities, firmware, health values, errors and sense responses are fabricated.\n"
        "Real model strings are used only to reproduce the model-width cases. No real disk, native command,\n"
        "qualification stage or runtime evidence log is opened. Every eligible example declines Start.\n"
        "The optional-SCT example illustrates one recognized cause; the real Micron status-4 cause remains\n"
        "unknown until its native diagnostic evidence is read. No real device is declared healthy here.\n"
        "Display: normal; width 120; plain progress; no colour; exact prompts and entered answers retained.\n"
        "Limitations: fabricated topology/tool availability, queued responses, no HBA/drive integration,\n"
        "no real terminal/PTY or timing/progress exercise, no actual qualification/approval execution.\n"
        "Reproduce from the package root: python3 tests/generate_discovery_examples.py\n\n"
    )
    destination = ROOT / "DISCOVERY_FIX_EXAMPLES.txt"
    destination.write_text(header + "\n".join(captures), encoding="utf-8")
    print("Wrote %s (%s bytes), 8 synthetic cases; source SHA256 %s" %
          (destination, destination.stat().st_size, before))


if __name__ == "__main__":
    main()
