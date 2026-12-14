"""Host capability inventory and advisory installation trust."""
import dataclasses
import datetime
import io
import json
import os
import shutil
import stat
import sys
from pathlib import Path

from . import command_contracts
from . import command_runner
from . import constants
from . import runtime_errors
from . import terminal_ui
from . import text_formatting
from . import version as version_module


def installation_trust(path=None):
    """Advisory install-chain audit; already executing code cannot certify itself."""
    # zipimport exposes virtual module paths below a regular archive.
    # Check the actual container and its parents, preserving explicit inputs.
    archive = getattr(globals().get("__loader__"), "archive", None)
    source = Path(os.path.abspath(path or archive or __file__))
    issues = []
    for item in (source,) + tuple(source.parents):
        try:
            observed = os.lstat(str(item))
        except OSError as exc:
            issues.append(str(item) + ": " + str(exc))
            continue
        if stat.S_ISLNK(observed.st_mode):
            issues.append(str(item) + ": symbolic link; review its complete target chain")
        elif observed.st_uid != 0 or observed.st_mode & 0o022:
            issues.append(str(item) + ": must be root-owned and not group/world writable for a permanent privileged installation")
    return issues


def collect_host_capabilities(runner=None):
    """Collect host metadata and code-owned version queries; never select a disk.

    This report is inventory, not an operation authorization or a qualification
    result. A version banner alone does not prove all required utility features.
    """
    runner = runner or command_runner.Runner(terminal_ui.UI(color="never", stream=io.StringIO(), output="concise", progress="plain"))
    records = []
    for name, category, arguments in command_contracts.HOST_TOOL_QUERIES:
        record = {"name": name, "category": category, "query": [name] + list(arguments),
                  "resolved_executable": shutil.which(name, path=constants.SAFE_PATH) or "",
                  "status": "missing", "returncode": None, "version_text": ""}
        if runner.available(name):
            try:
                with runner.ui.inspection():
                    result = runner.run(record["query"], timeout=10, display=False)
                complete = not (result.interrupted or result.timed_out or result.truncated or result.skipped)
                lines = [text_formatting.safe_text(line.strip()) for line in (result.stdout + "\n" + result.stderr).splitlines() if line.strip()]
                record.update(returncode=result.returncode, version_text=lines[0][:512] if lines else "",
                              status="reported" if result.returncode == 0 and complete and lines else "unverified")
                if result.provenance is not None:
                    record["provenance"] = dataclasses.asdict(result.provenance)
                    record["resolved_executable"] = result.provenance.resolved_executable
                if not complete:
                    record["reason"] = "Version query did not complete with untruncated evidence"
            except (runtime_errors.CheckError, OSError) as exc:
                record.update(status="unverified", reason=text_formatting.safe_text(str(exc)))
        record["next_action"] = ("Review the distribution package providing " + name + " for dependent operations"
                                 if record["status"] == "missing" else
                                 "Inspect this utility's version output and supported flags on this host"
                                 if record["status"] == "unverified" else
                                 "Actual operation features and device eligibility are checked at use")
        records.append(record)
    route = "portable-archive" if ".pyz/" in __file__ else "package-directory"
    return {"schema_version": 1, "report_type": "host_capability_inventory", "version": version_module.VERSION,
            "observed_at_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
            "host": {"platform": sys.platform, "kernel": os.uname().release,
                     "architecture": os.uname().machine, "python": sys.version.split()[0],
                     "page_size_bytes": os.sysconf("SC_PAGE_SIZE"), "effective_uid": os.geteuid(),
                     "interpreter": os.path.realpath(sys.executable),
                     "pidfd_api_present": callable(getattr(os, "pidfd_open", None)),
                     "procfs_present": os.path.isdir("/proc/self/fd")},
            "delivery": {"engine_route": route, "engine_path": __file__, "isolated": bool(sys.flags.isolated),
                         "site_disabled": bool(sys.flags.no_site)},
            "log_backing": {"status": "unverified", "reason": "A destination and selected target are required for a separation proof"},
            "installation": {"scope": "Advisory ownership/mode check of this script and its parent directories",
                             "issues": installation_trust()},
            "tools": records, "target_accessed": False, "hardware_qualification_performed": False,
            "operation_authorization": False,
            "scope": "Executable presence and bounded version queries only; utility features and target eligibility are checked for the actual plan"}


def doctor_report(ui, machine=False):
    """Render the same read-only inventory for operators or automation."""
    if not machine:
        ui.section("DISKTEST %s - host and command capabilities" % version_module.VERSION)
        ui.text("Checking installed utilities. No target is opened and nothing is installed.")
    report = collect_host_capabilities(command_runner.Runner(ui))
    ui.event('doctor.report', report)
    if machine:
        ui.write_document(report)
        return 0
    if ui.output == 'debug':
        return 0
    host = report["host"]
    ui.field("Host", "%s | kernel %s | %s" % (host["platform"], host["kernel"], host["architecture"]))
    ui.field("Python", host["python"] + " | " + host.get("interpreter", sys.executable))
    ui.field("Page size", str(host["page_size_bytes"]) + " bytes")
    issues = report["installation"]["issues"]
    ui.field("Install chain", "root-owned and not group/world writable" if not issues else "review required for permanent privileged use")
    for issue in issues:
        ui.text(issue)
    previous = None
    for record in report["tools"]:
        if record["category"] != previous:
            ui.subheading(record["category"])
            previous = record["category"]
        value = record["version_text"] or ("not installed" if record["status"] == "missing" else "version unverified")
        if record["status"] == "unverified":
            value += " [query status %s]" % record["returncode"]
        ui.field(record["name"], value)
        if record["status"] != "reported" and record.get("next_action"):
            ui.text(record["next_action"])
    ui.text("Missing utilities affect their dependent steps. Version presence is not hardware qualification.")
    ui.text("Permanent privileged use requires a root-owned script and parent directories. Use --doctor-json for a machine-readable inventory.")
    return 0
