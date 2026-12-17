"""Qualification report projection and destination lifecycle."""
import copy
import dataclasses
import hashlib
import json
import os
import shlex
import stat
import sys
import time
from pathlib import Path

from . import journal as journal_store
from . import recording
from . import admission
from . import command_output
from . import constants
from . import disk_health
from . import evidence_ledger
from . import log_backing
from . import operation_catalog
from . import plan_model
from . import policy_rules
from . import process_supervision
from . import provenance as provenance_module
from . import result_model
from . import runtime_errors
from . import settings as settings_module
from . import text_formatting
from . import version as version_module


QUALIFICATION_SCHEMA_VERSION = 2


QUALIFICATION_MAX_BYTES = 16 * constants.MIB


class QualificationFile(journal_store.EvidenceLog):
    """One JSON document using the existing exclusive private-file boundary.

    This is created inside a supervised local worker. It shares no-follow path,
    target-storage, owner, collision, inode and synchronization checks with the
    evidence log; only the document's content and lack of a text footer differ.
    """
    def __init__(self, payload):
        super().__init__(isolated=False)
        if not isinstance(payload, bytes) or not 0 < len(payload) <= QUALIFICATION_MAX_BYTES:
            raise runtime_errors.CheckError("Qualification document exceeds its bounded size or is not encoded bytes")
        self.payload = payload

    def _write_open_content(self, prelude):
        if prelude:
            raise runtime_errors.CheckError("A qualification document cannot contain unstructured prelude records")
        self._write_bytes(self.payload)

    def _write_close_content(self):
        pass  # The complete JSON document is already written; close still fsyncs.


def operation_evidence_projection(device, config, policy, outcome):
    """Expose independent facts from the existing plan/gates and evidence model."""
    defaults = plan_model._default_operation_keys(device, config, policy)
    procedure = plan_model.approved_procedure(config)
    required = procedure.requirements if procedure else plan_model.plan_requirements(device, config, policy)
    stages = {item["step"]: item for item in outcome.completion_records if item.get("kind") == "stage"}
    results = {item["key"]: item["status"] for item in outcome.stage_results}
    rows = []
    for row in plan_model.reviewed_rows(device, config, policy):
        tools = plan_model.operation_tools(device, config, row.key)
        completion = stages.get(row.key)
        rows.append({"operation": row.key, "effect": row.effect,
            "capability": {"tools": {name: config.tool_snapshot.get(name, False) if config.tool_snapshot is not None else None
                                     for name in sorted(tools)},
                           "firmware_supported": device.selftest_supported if row.key in ("short", "long") else None,
                           "unavailable_reason": row.reason if row.state == "UNSUPPORTED" else ""},
            "applicability": {"procedure": policy.profile, "default_in_procedure": row.key in defaults,
                              "condition": row.condition},
            "permission": {"state": "blocked" if row.state in ("PROHIBITED", "BLOCKED") else "subject-to-current-state-gates",
                           "reason": row.reason if row.state in ("PROHIBITED", "BLOCKED") else ""},
            "selection": {"preference": config.step_overrides.get(row.key, "auto"),
                          "evaluated_state": row.state, "selected": row.state == "ON", "reason": row.reason},
            "required": row.key in required,
            "completion": {"state": "limited" if completion and completion["limited"] else "completed" if completion else
                                    "not-needed" if results.get(row.key) == "NOT NEEDED" else "not-established",
                           "record_id": completion["id"] if completion else ""}})
    return rows


def result_guidance(device, config, policy, outcome, command_result=None, *, simulated=False):
    """Explain an existing assessment; this never changes eligibility or coverage."""
    assessment = result_model.outcome_assessment(outcome)
    disposition = assessment.disposition
    open_findings = [item for item in outcome.findings
                     if item.get("state") not in evidence_ledger.EvidenceLedger.CLOSED_STATES]
    findings = admission.admission_findings(device)
    details = list(dict.fromkeys(outcome.failures + [item["summary"] for item in open_findings]
                                + outcome.warnings + outcome.limitations + policy.reasons
                                + [item.message for item in findings]))
    concrete = [item for item in details if item != "Native command failed"
                and not item.startswith("Command failed with status ")]
    primary = [item for item in outcome.failures if item in concrete]
    missing = [operation_catalog.OPERATION_BY_KEY[key].title if key in operation_catalog.OPERATION_BY_KEY else key
               for key in outcome.required_missing]
    missing_tools = sorted({tool for key in outcome.required_missing if key in operation_catalog.OPERATION_BY_KEY
                            for tool in plan_model.operation_tools(device, config, key)
                            if config.tool_snapshot is not None and not config.tool_snapshot.get(tool, False)})
    unavailable = [step.title + ": " + step.reason for step in plan_model.reviewed_rows(device, config, policy)
                   if step.key in outcome.required_missing and step.state != "ON" and step.reason]
    reason = (primary or concrete or details or unavailable or
              ["Still required: " + "; ".join(missing) if missing else
               "The recorded evidence does not establish a completed qualification."])[0]
    if not primary and command_result is not None and command_result.returncode:
        recorded_failure = "Command failed with status %s: %s" % (
            command_result.returncode, shlex.join(command_result.argv))
        # A secondary investigation notice cannot hide the failed operation.
        # Use native text only when it belongs to that recorded command, or
        # when no more specific observation exists.
        if recorded_failure in outcome.failures or not concrete:
            native = command_result.stderr or (command_result.stdout if not command_result.stdout.lstrip().startswith("{") else "")
            excerpt, _ = command_output.diagnostic_excerpt(native.splitlines(), limit=1, line_limit=240)
            name = Path(command_result.argv[0]).name if command_result.argv else "native command"
            reason = excerpt[0] if excerpt else "%s failed with status %s" % (name, command_result.returncode)
    demo = "No real drive was tested. Review the simulated steps and evidence."
    if disposition == "pass-fast":
        return ("PASS · FAST", "Required samples, cleanup and final health passed. Full surface coverage was omitted.",
                demo if simulated else "Use only for an order accepting FAST. No full-surface or erasure claim.")
    if disposition == "hold":
        if assessment.read_dispute:
            return ("HOLD", assessment.open_notices[0],
                    "Isolate the drive from the original controller path and verify the disputed range on a known-good path."
                    + (" " + demo if simulated else " Keep the drive out of stock."))
        return ("HOLD", reason, demo if simulated else "Keep the drive aside and review outstanding work.")
    if disposition == "pass":
        next_action = demo if simulated else "Return to stock once the work-order acceptance checks are complete."
        kind = assessment.pass_category
        if kind == "recovered":
            return ("PASS — Recovered", "All required checks completed; the original incident and verified recovery remain in the evidence.",
                    next_action)
        if kind == "remediated":
            return ("PASS — Remediated", "All required checks and authorized local write, persistence and stability evidence completed.",
                    next_action)
        return ("PASS — Required tests completed", "Every required check in this procedure completed successfully (clean).",
                next_action)
    if disposition == "fail-drive":
        return ("FAIL — Drive failed required checks", reason,
                demo if simulated else "Keep this drive out of service. Give the recorded media/health failures to the workshop owner for the failure disposition.")
    if disposition == "diagnostics-complete":
        return ("DIAGNOSTICS COMPLETE — No drive qualification", reason,
                "Keep the recorded restrictions and available observations. Resolve missing evidence before qualification.")
    if disposition == "error-thermal":
        return ("BLOCKED — Testing incomplete: temperature needs attention", reason,
                "Check cooling and the drive's reported temperature on this bench. Obtain a fresh clear health report before restarting the missing checks.")
    if disposition == "error-connection":
        return ("BLOCKED — Testing incomplete: connection needs attention", reason,
                "Check this drive's cable, power and controller using a known-good isolated connection. Repeat the affected checks; a path error alone does not identify failed media.")
    if disposition in ("stop-diagnostics", "stop-local"):
        routes = policy_rules.routing_decision(device, config)["routes"]
        catalog = policy_rules.platform_catalog(config)
        stations = list(dict.fromkeys(catalog.get(identifier, catalog["unknown"])["station_hint"]
                                      for identifier in routes))
        reason = "; ".join(policy.reasons[:2]) or reason
        destination = "; ".join(stations) if stations else (
            "Use a test system with a validated native %s-byte logical-sector backend" % device.logical)
        if disposition == "stop-local":
            full_read = "read" in outcome.completed and type(outcome.read_bytes) is int and outcome.read_bytes == device.size and device.size > 0
            title = "STOP — Full logical read completed; specialist acceptance remains" if full_read else "STOP — Local checks completed; specialist acceptance remains"
            return (title, "The permitted local checks completed without host writes. This does not qualify the drive for its intended system.",
                    destination + ". Retain the read evidence and preserve the current format, protection and security configuration.")
        if any(item.code == "H-SECURITY-LOCKED" for item in findings):
            return ("STOP — Testing needs a compatible system", reason,
                    "Use the owning system's approved unlock process; DiskTest does not unlock this drive. Then reselect it for a fresh assessment.")
        return ("STOP — Testing needs a compatible system", reason,
                destination + ". Match the physical part and intended system before testing; preserve the current sector format and protection information.")
    codes = {item.code for item in findings}
    if disposition == "stopped-unsafe":
        action = "Check the selected drive's model, serial, device path and current users, then review a fresh plan."
        command_id = getattr(getattr(command_result, "provenance", None), "command_id", None)
        if command_id and any(f["category"] == "health-admission" and f["source_observation_ids"] == [command_id]
                              for f in open_findings):
            lines, _ = command_output.diagnostic_excerpt(command_result.stderr.splitlines(), limit=1, line_limit=180)
            if lines:
                reason = "SMART reported " + lines[0]
            action = "Check SMART access and controller passthrough. Review the original diagnostic before a fresh target check."
    elif "H-SECURITY-LOCKED" in codes:
        action = "Use the owning system's approved unlock process for this drive. Return to DiskTest only after fresh identity and security checks; DiskTest does not unlock it."
    elif "H-ACTIVE-USE" in codes:
        action = "Unmount this drive and its child volumes and stop their current users, then select it again for a fresh ownership check."
    elif "H-MULTIPATH" in codes:
        action = "Ask the storage owner to isolate this physical drive from its other access paths, then repeat discovery and ownership checks."
    elif device.transport == "usb" and policy.profile == "inventory":
        action = "Connect this physical drive through a supported direct SATA/SAS/NVMe bench path that exposes its identity, capacity and SMART, then repeat discovery. Preserve its contents until the new plan is reviewed."
    elif "H-IDLE" in codes:
        action = "Establish current firmware activity with supported read-only sense/status evidence and resolve any separate diagnostic reliability finding. Do not start a host workload or another firmware test while activity is unknown."
    elif device.diagnostic_gap or operation_catalog.DIAGNOSTIC_EXCEPTION in codes or "H-HEALTH-EVIDENCE" in codes or "H-DIAGNOSTIC-COMMAND" in codes:
        action = "Check smartctl access and controller passthrough on this bench, then rerun discovery to obtain the missing health evidence. "
        action += ("Completed host coverage remains recorded." if any((outcome.read_bytes, outcome.written_bytes,
                    outcome.compared_bytes, outcome.persisted_bytes)) else "No host coverage was credited.")
    elif "H-ENCRYPTED-LAYOUT" in codes:
        action = "Ask the data/work-order owner how this encrypted layout must be handled. Preserve it until that decision; the recorded read coverage does not qualify the omitted write tests."
    elif "H-INACTIVE-LAYOUT" in codes:
        action = "Confirm with the work-order owner that retained storage-member metadata may be destroyed, then review DiskTest's scoped continuation for the missing write tests."
    elif missing_tools:
        action = "Install the required missing utilities on this bench (%s), then review the missing checks again." % ", ".join(missing_tools)
    elif unavailable and device.logical > min(65536, os.sysconf("SC_PAGE_SIZE")):
        action = "Use an approved test environment whose filesystem backend supports %s-byte logical sectors, then complete the missing metadata tests. Preserve the drive's current sector format." % device.logical
    elif disposition == "interrupted":
        action = "Review the completed stages and current drive state before starting another run. Incomplete writes are not rolled back or automatically repeated."
    elif any(row.get('key') in ('short', 'long') and row.get('status') in ('STOPPED', 'INTERRUPTED')
             for row in outcome.stage_results):
        action = "Inspect the current firmware activity and latest self-test history before approving another workload."
    elif missing:
        remaining = "the missing required check" if len(missing) == 1 else "the %s missing required checks" % len(missing)
        action = "Resolve the reported blocker on the approved bench, then complete %s." % remaining
    else:
        action = "Give the recorded findings to the workshop owner for acceptance review before releasing this drive."
    title = ("STOP — Testing stopped: target safety needs attention" if disposition == "stopped-unsafe" else
             "INCOMPLETE — Testing interrupted. Coverage is incomplete" if disposition == "interrupted" else
             "BLOCKED — Diagnostics collected. Testing is still required" if disposition == "error-diagnostics" else
             "BLOCKED — Not qualified for release" if disposition == "blocked-requirements" else
             "DISKTEST ERROR — Not qualified for release")
    return title, reason, action


def summary_health(ui, baseline, final, *, details=False):
    """Group only known unchanged integer-zero counters; never group unknown/nonzero."""
    ui.section("Health: before → after")
    rows = disk_health.health_comparison_rows(baseline, final, True)
    important = set(disk_health.health_comparison_rows(baseline, final))
    unchanged_zero = []
    for label, before, after in rows:
        row = (label, before, after)
        core = label in ("Overall health", "Temperature C")
        group = (not details and not core and row in important and
                 type(before) is int and type(after) is int and before == after == 0)
        if group:
            unchanged_zero.append(label)
        # Normal retains all known nonzero important values (including history),
        # all changes and missing values. The exact individual rows remain in
        # Verbose and explicit Details, alongside the original machine evidence.
        minimum = ('verbose' if group else 'concise' if details or core or before != after
                   else 'normal' if row in important else 'verbose')
        ui.field(label, '%s → %s' % (before, after), minimum=minimum)
    if unchanged_zero:
        ui.field("Unchanged at zero", ", ".join(unchanged_zero), minimum='normal')


def summary_stages(ui, plan, stages, *, details=False):
    """Keep material incomplete states visible without replaying the completed timeline."""
    rows = {item['key']: item for item in stages}
    entries = [(step.title, rows.get(step.key, {})) for step in plan]
    states = {row.get('status', 'NOT RUN') for _, row in entries}
    noteworthy = states - {'COMPLETE', 'SAMPLED', 'NOT RUN', 'NOT NEEDED'}
    ui.section('Stage results', minimum='concise' if details or noteworthy else
               'normal' if states - {'COMPLETE'} else 'verbose')
    grouped = {'NOT RUN': [], 'NOT NEEDED': []}
    for title, row in entries:
        state = row.get('status', 'NOT RUN')
        compact = state in ('COMPLETE', 'SAMPLED') or state in grouped
        if not details and state in grouped:
            grouped[state].append(title)
        ui.text('  %s — %s (%.1fs)' % (state, title, row.get('elapsed', 0.0)),
                role='success' if state in ('COMPLETE', 'SAMPLED') else 'warning' if state in ('LIMITED', 'SKIPPED', 'INTERRUPTED', 'STOPPED') else 'secondary',
                minimum='verbose' if compact and not details else 'concise')
    if not details:
        for state, titles in grouped.items():
            if titles:
                ui.field(state.capitalize(), '; '.join(titles),
                         role='secondary' if state == 'NOT NEEDED' else 'warning', minimum='normal')


def summary_causes(ui, outcome, primary, *, details=False):
    """Normal gives the final Why once and leaves all distinct competing causes."""
    seen = {primary}
    # Same literal observation in multiple categories is not another cause.
    # Retain the highest-severity label in Normal and each original category
    # in the full detail/event projection; never infer equivalence by wording.
    for category, items in (("Failure", outcome.failures), ("Review", outcome.warnings), ("Limitation", outcome.limitations)):
        for item in dict.fromkeys(items):
            repeated = item in seen
            seen.add(item)
            ui.say(category + ": " + item, "WARN", minimum='verbose' if repeated and not details else 'concise')


def evidence_details(ui, plan, outcome, baseline, missing):
    """Show retained evidence without replaying the result card."""
    summary_stages(ui, plan, outcome.stage_results, details=True)
    by_key = {step.key: step.title for step in plan}
    for row in outcome.stage_results:
        if row.get("reason"):
            ui.field(by_key.get(row["key"], row["key"]), row["reason"])
    if missing:
        ui.field("Outstanding evidence", ", ".join(by_key.get(key, key) for key in missing))
    ui.section("Exact current coverage")
    if not any(outcome.current_coverage.values()):
        ui.text("No current byte ranges credited.")
    for kind, ranges in sorted(outcome.current_coverage.items()):
        if not ranges:
            continue
        ui.field(kind.capitalize(), "%s bytes across %s ranges" %
                 (format(result_model.coverage_bytes(ranges), ","), format(len(ranges), ",")))
        for start, end in ranges[:3]:
            ui.text(text_formatting.exact_parent_range(start, end - start), indent="    ")
        if len(ranges) > 3:
            ui.text("Additional exact ranges are available in the saved report.")
    if outcome.final_health:
        summary_health(ui, baseline, outcome.final_health, details=True)
    final = outcome.final_observation
    ui.field("Final health evidence", final.get("state", "not established"))
    if final.get("health_source_id"):
        ui.field("Final health observation", final["health_source_id"])
    if outcome.findings:
        ui.section("Finding evidence")
        for finding in outcome.findings:
            ui.field(finding["id"], "%s · %s" % (finding["state"], finding["summary"]))
            if finding.get("source_observation_ids"):
                ui.field("Observations", ", ".join(finding["source_observation_ids"]))
            if finding.get("resolution"):
                ui.field("Resolution", finding["resolution"])


def readback_description(outcome, device, required_steps):
    """Describe the credited read and comparison facts without changing them."""
    if outcome.full_compared_bytes == device.size and device.size > 0:
        return "COMPLETE — independent zero comparison"
    if "read" in outcome.completed and outcome.read_bytes == device.size and device.size > 0:
        return "full logical read complete; original byte values were not compared"
    if any(row["key"] in ("read", "compare") and row.get("attempted")
           for row in outcome.stage_results):
        return "not established (selected readback incomplete)"
    if any(row["key"] in ("read", "compare") for row in outcome.stage_results):
        return "not established (selected readback not run)"
    if not any((outcome.read_bytes, outcome.written_bytes, outcome.compared_bytes, outcome.persisted_bytes)):
        return "not established; no host coverage credited"
    if device.media == "hdd" and "compare" not in required_steps and outcome.written_bytes:
        return "not selected; a zero write does not prove readback"
    return "not established"


def inspect_report_destination(path, device, simulated=False):
    """Read-only preflight; exclusive guarded creation remains the write authority."""
    if not isinstance(path, str) or not path.strip() or len(path) > 8192 or any(not char.isprintable() for char in path):
        raise runtime_errors.CheckError("Report destination must be a bounded filename without control characters")
    if path.endswith(os.sep):
        raise runtime_errors.CheckError("Report destination needs a filename")
    absolute = os.path.abspath(os.path.expanduser(path))
    parts = Path(absolute).parts
    descriptor = os.open(os.sep, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    try:
        for component in parts[1:-1]:
            child = os.open(component, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=descriptor)
            os.close(descriptor)
            descriptor = child
        parent = os.fstat(descriptor)
        from . import journal_setup
        identity = journal_setup.log_operator_identity()
        if parent.st_uid != identity["uid"] or stat.S_IMODE(parent.st_mode) & 0o022:
            raise runtime_errors.CheckError("Report directory must be owned by the verified account and not writable by other users")
        backing = log_backing.log_directory_guard(descriptor, parent, device, simulated=simulated)
        if backing is False:
            raise runtime_errors.CheckError("Report destination is not established separate from the target")
        try:
            os.stat(parts[-1], dir_fd=descriptor, follow_symlinks=False)
        except FileNotFoundError:
            pass
        else:
            raise runtime_errors.CheckError("Report destination already exists; choose a new filename, never overwrite it")
        owner = log_backing.verified_log_owner(parent)
        return {"path": absolute, "parent_identity": [parent.st_dev, parent.st_ino],
                "owner": list(owner) if owner is not None else None,
                "backing": backing if isinstance(backing, dict) else {}}
    finally:
        os.close(descriptor)


def prepare_report_destination(config, device, runner):
    if not config.report_path:
        config._report_preflight = None
        return
    if getattr(runner, "active", None) is not None:
        raise runtime_errors.CheckError("A report destination cannot be prepared while native worker custody is unresolved")
    from . import destinations, journal_setup
    identity = journal_setup.log_operator_identity()
    configured = destinations.resolve_directory("qualification_report_dir", config, identity, simulated=runner.simulated)
    if Path(config.report_path).parent == configured and not configured.is_dir():
        journal_setup.prepare_default_log_directory(config.report_path, identity, runner, device=device)
    def inspect():
        record = inspect_report_destination(config.report_path, device, runner.simulated)
        record["source"] = provenance_module.source_identity()
        record["target_session"] = config._target_session_id
        return record
    config._report_preflight = process_supervision.supervised_io("Check qualification-report destination", inspect,
        timeout=30.0, heartbeat=5.0, notice=process_supervision.audit_notice)
    config.report_path = config._report_preflight["path"]


def report_suggestion(config, device, log=None, runner=None):
    from . import destinations, journal_setup
    identity = journal_setup.log_operator_identity()
    directory = destinations.resolve_directory("qualification_report_dir", config, identity,
                                                simulated=bool(getattr(runner, "simulated", False)))
    path = directory / journal_setup.artifact_name(config, device, ".qualification.json", log)
    return journal_setup.unused_log_name(path)


def choose_report_destination(config, device, ui, runner=None):
    """Choose an optional future export without creating a file or changing scope."""
    previous, preflight = config.report_path, config._report_preflight
    try:
        if ui.question("Save a qualification report after this run", "yes" if previous else "no", ("yes", "no"),
                hint="Optional JSON assessment and retained observations. It is separate from the full native log and does not grant future approval.") != "yes":
            config.report_path, config._report_preflight = None, None
            ui.text("Qualification report off; no report file created.")
            return
        from . import journal_setup
        suggested = previous or report_suggestion(config, device, ui.log, runner)
        while True:
            destination = ui.question("Report destination", suggested,
                hint="Choose a new private file outside this drive; never overwrite. Back cancels this edit. Earlier unrecorded native output cannot be recreated.")
            try:
                config.report_path = journal_setup.operator_export_path(destination)
                settings_module.validate_config(config)
                if runner is not None:
                    prepare_report_destination(config, device, runner)
                else:
                    config._report_preflight = None
                ui.field("Report after run", config.report_path)
                if config._report_preflight:
                    backing = config._report_preflight["backing"]
                    ui.field("Report backing", log_backing.describe_checked_backing(backing))
                    ui.text("Read-only destination check; final backing and exclusive creation will be rechecked at delivery.", role="secondary")
                    if backing.get("volatile"):
                        ui.text("Report storage is volatile; copy the saved file to persistent storage before shutdown.", role="warning")
                return
            except (OSError, ValueError, runtime_errors.CheckError) as exc:
                if isinstance(exc, runtime_errors.Cancelled):
                    raise
                config.report_path, config._report_preflight = previous, preflight
                ui.text("Report destination not accepted: " + str(exc), role="warning")
                suggested = destination
    except runtime_errors.Back:
        config.report_path, config._report_preflight = previous, preflight
        ui.text("Report setting unchanged; no file created.")


def _coverage_counts(out):
    names = ("read_bytes", "written_bytes", "compared_bytes", "persisted_bytes", "full_written_bytes", "full_compared_bytes")
    counts = {name: getattr(out, name) for name in names}
    if any(type(value) is not int or value < 0 for value in counts.values()):
        raise runtime_errors.CheckError("Qualification coverage must contain exact nonnegative integer bytes")
    return counts


def _compact(value):
    return json.dumps(value, ensure_ascii=True, sort_keys=True, allow_nan=False,
                      separators=(",", ":")).encode("ascii")


class DetailCapture:
    """Collect the same semantic rows as the terminal without sending events."""
    def __init__(self):
        self.rows = []

    def section(self, *args, **options):
        self.rows.append(("section", args, options))

    def field(self, *args, **options):
        self.rows.append(("field", args, options))

    def text(self, *args, **options):
        self.rows.append(("text", args, options))

    def say(self, *args, **options):
        self.rows.append(("say", args, options))

    def close(self, card):
        return _compact({"rows": self.rows, "card": card})


@dataclasses.dataclass(frozen=True)
class QualificationRecord:
    """A detached result. A prepared record cannot be projected before commit."""
    contents: bytes
    commands: bytes
    error: str = ""
    decision_id: str = ""
    details: bytes = b""

    def show(self, ui):
        if not self.decision_id or not self.details:
            raise runtime_errors.CheckError("No committed details for this decision")
        view = json.loads(self.details)
        with ui.detail_level("concise"):
            for name, args, options in view["rows"]:
                if name == "section":
                    ui.section(*args, **options)
                elif name == "field":
                    ui.field(*args, **options)
                elif name == "text":
                    ui.text(*args, **options)
                elif name == "say":
                    ui.say(*args, **options)
                else:
                    raise runtime_errors.CheckError("Unknown committed detail row")

    def digest(self):
        return hashlib.sha256(_compact([hashlib.sha256(self.contents).hexdigest(),
                                        hashlib.sha256(self.commands).hexdigest(),
                                        hashlib.sha256(self.details).hexdigest(), self.error])).hexdigest()

    def project(self, exported_source, late=False, preflight_source=None):
        if not self.decision_id:
            raise runtime_errors.CheckError("Qualification cannot be exported before decision")
        if self.error:
            raise runtime_errors.CheckError(self.error)
        import zlib
        document = json.loads(self.contents)
        document["observations"] = json.loads(zlib.decompress(self.commands))
        document["decision_id"] = self.decision_id
        document["exported_utc"] = evidence_ledger.EvidenceLedger.timestamp()
        runtime = document["runtime"]
        initial = runtime["source_before_execution"]
        reference = initial or preflight_source
        runtime["source_at_export"] = copy.deepcopy(exported_source)
        runtime["source_sha256_unchanged_since_preflight"] = (
            reference.get("sha256") == exported_source.get("sha256") if reference else None)
        document["retention"]["late_save"] = bool(late)
        native = document["retention"]["native_log"]
        if native["state"] == "final-synchronization-pending":
            native["state"] = "synchronized-and-closed"
        return document


def qualification_report(execution, exported_source, late=False):
    """Check live integrity for the caller. Only the sealed record supplies facts."""
    from . import job_history
    decision = getattr(execution, "decision", None)
    record = getattr(execution, "qualification_record", None)
    if not decision or not record or record.decision_id != decision["decision_id"]:
        raise runtime_errors.CheckError("Qualification needs its own committed decision")
    _coverage_counts(execution.outcome)
    if (record.digest() != execution.qualification_sha256 or
            decision["facts_sha256"] != job_history.decision_facts(execution)):
        raise runtime_errors.CheckError("Qualification evidence changed after decision")
    preflight = execution.base_config._report_preflight or {}
    return record.project(exported_source, late, preflight.get("source"))


def prepare_qualification(execution):
    """Freeze the optional export before preparing the mandatory job digest."""
    try:
        prepared = _freeze_qualification(execution)
    except (runtime_errors.CheckError, ValueError, TypeError, OverflowError, ImportError) as exc:
        # Delivery is optional. Never rebuild from a changed execution later.
        prepared = QualificationRecord(b"", b"", "Qualification snapshot unavailable: " + str(exc))
    return dataclasses.replace(prepared, details=getattr(execution, "prepared_details", b""))


def _freeze_qualification(execution):
    import zlib
    out, runner, config, device = execution.outcome, execution.runner, execution.base_config, execution.device
    assessment = result_model.outcome_assessment(out)
    counts = _coverage_counts(out)
    ranges = copy.deepcopy(out.coverage)
    current_ranges = copy.deepcopy(out.current_coverage)
    for intervals in list(ranges.values()) + list(current_ranges.values()):
        if any(not isinstance(interval, (tuple, list)) or len(interval) != 2 or
               any(type(value) is not int for value in interval) or not 0 <= interval[0] < interval[1] <= device.size
               for interval in intervals):
            raise runtime_errors.CheckError("Qualification coverage contains an invalid exact byte interval")
    # Encode one detached observation at a time. Never materialize a second
    # list of command dictionaries until the operator actually asks for it.
    tools, seen, missing_raw = [], set(), False
    encoder = zlib.compressobj(level=1)
    commands = bytearray(encoder.compress(b"["))
    used = 2
    for index, observation in enumerate(getattr(runner, "observations", ())):
        item = _compact(observation)
        used += len(item) + bool(index)
        if used > QUALIFICATION_MAX_BYTES:
            raise runtime_errors.CheckError("Qualification observations exceed the document limit")
        commands.extend(encoder.compress((b"," if index else b"") + item))
        if observation.get("raw_reference", {}).get("retention") != "debug-log-and-result":
            missing_raw = True
        provenance = observation.get("provenance")
        if not isinstance(provenance, dict):
            continue
        tool = {name: copy.deepcopy(provenance.get(name)) for name in
                ("resolved_executable", "executable_identity", "reported_version", "version_state", "simulated")}
        key = json.dumps(tool, sort_keys=True, allow_nan=False)
        if key not in seen:
            tools.append(tool)
            seen.add(key)
    log = getattr(execution, "closed_debug", None) or recording.debug_log(execution.ui) or getattr(execution.ui, "log", None)
    recorded = bool(log is not None and getattr(log, "path", ""))
    commands.extend(encoder.compress(b"]"))
    commands.extend(encoder.flush())
    native_unavailable = not recorded or missing_raw
    initial_source = (config._report_preflight or {}).get("source")
    context = getattr(runner, "target_context", None)
    target = {name: copy.deepcopy(getattr(device, name)) for name in
              ("path", "model", "serial", "wwn", "firmware", "protocol", "transport", "media", "size",
               "logical", "physical", "major_minor", "diskseq", "controller", "nsid", "sg", "protection", "security")}
    target["context"] = dataclasses.asdict(context) if dataclasses.is_dataclass(context) else None
    document = {
        "document_type": "disktest-qualification", "schema_version": QUALIFICATION_SCHEMA_VERSION,
        "simulated": bool(runner.simulated),
        "runtime": {"program": "DiskTest", "version": version_module.VERSION, "python": sys.version.split()[0],
                    "platform": sys.platform, "kernel_release": os.uname().release,
                    "source_before_execution": initial_source},
        "session": {"id": config._target_session_id or getattr(runner, "invocation_id", ""),
                    "started_utc": getattr(execution, "started_utc", ""), "finished_utc": getattr(execution, "finished_utc", ""),
                    "internal_errors": out.internal_errors,
                    "failures": list(out.session_failures),
                    "finalization": out.finalization_report,
                    "exit_code": result_model.outcome_exit(out)},
        "target": target, "tools": tools,
        "procedure": {"profile": execution.policy.profile, "policy_sha256": config.policy_digest,
                      "approved_plan_sha256": config.approved_plan_digest,
                      "requirements": sorted(execution.required_steps),
                      "steps": [dataclasses.asdict(step) for step in execution.plan],
                      "work_order_checked": config.job_check == "yes",
                      "work_order_reference": config.order_ref,
                      "operation_states": copy.deepcopy(getattr(out, "operation_states", []))},
        "surface_request": plan_model.surface_request(device, config, execution.policy, execution.plan),
        "surface": out.surface,
        "assessment": dict(dataclasses.asdict(assessment), public_verdict=assessment.public_verdict.value),
        "coverage": {"counts": counts, "intervals": ranges, "current_intervals": current_ranges,
                     "interval_semantics": "accepted historical phase coverage; current_intervals exclude superseded bytes",
                     "address_space": "exposed logical bytes"},
        "stages": out.stage_results,
        "completion_records": copy.deepcopy(getattr(out, "completion_records", [])),
        "causes": {"findings": out.findings, "failures": list(out.failures),
                   "warnings": list(out.warnings), "limitations": list(out.limitations), "optional_gaps": list(out.optional_gaps)},
        "final_health": out.final_health,
        "final_observation": out.final_observation,
        "temperature_events": out.temperature_events,
        "changes": {"mutation_attempted": out.mutation_attempted, "partial_io_unknown": out.partial_io_unknown,
                    "final_layout": out.final_state},
        "activity": result_model.result_activity(out, runner, getattr(execution, "last_result", None)),
        "timing": {"elapsed_seconds": max(0.0, getattr(execution, "finished_monotonic", time.monotonic()) - execution.started),
                   "native_subprocess_seconds": out.command_seconds, "controlled_pause_seconds": out.paused_seconds,
                   "firmware_active_seconds": None},
        "observation_events": getattr(runner, "observation_events", []),
        "recovery_events": out.recovery_events,
        "retention": {"full_native_bodies_embedded": False,
                      "earlier_native_detail_unavailable": native_unavailable,
                      "native_log": {"path": log.path if recorded else None, "level": getattr(log, "level", None) if recorded else None,
                                     "state": "failed-or-incomplete" if recorded and (getattr(log, "failed", False) or execution.ui.log_failed) else
                                              "synchronized-and-closed" if recorded and getattr(log, "closed_cleanly", False) else
                                              "final-synchronization-pending" if recorded else "not-recorded"},
                      "note": "Only retained facts are exported. Raw references describe original captures; hashes do not recreate discarded native bodies."},
        "delivery": {"required_by_tool": False, "assessment_exit_independent_of_optional_delivery": True},
        "limitations": ["This document grants no permission or completion credit to a future run.",
                        "Logical-address coverage does not certify future reliability, inaccessible media, sanitization or end-to-end protection tags.",
                        "Software/synthetic evidence does not substitute for physical-media or human qualification."],
    }
    contents = _compact(document)
    if len(contents) + used > QUALIFICATION_MAX_BYTES:
        raise runtime_errors.CheckError("Qualification evidence exceeds the document limit")
    return QualificationRecord(contents, bytes(commands))


def save_qualification_report(execution, destination, late=False):
    """Export after known worker settlement; delivery failure is separate evidence."""
    runner, ui, config = execution.runner, execution.ui, execution.base_config
    delivery = {"status": "failed", "path": str(destination), "required": False}
    if getattr(runner, "active", None) is not None:
        delivery["reason"] = "Native worker custody remains unresolved; report export has not started"
    else:
        # The snapshot is immutable for this save. Filesystem work is separately
        # supervised after device work has settled; no device query is allowed.
        def write_document():
            checked = inspect_report_destination(destination, execution.device, runner.simulated)
            previous = config._report_preflight or {}
            if previous and (previous.get("path") != checked["path"] or
                             previous.get("parent_identity") != checked["parent_identity"] or
                             previous.get("target_session") != config._target_session_id):
                raise runtime_errors.CheckError("Report destination or target session changed after preflight; select a fresh destination")
            source = provenance_module.source_identity()
            document = qualification_report(execution, source, late=late)
            raw = (json.dumps(document, sort_keys=True, indent=2, ensure_ascii=True, allow_nan=False) + "\n").encode("ascii")
            writer = QualificationFile(raw)
            def guard(fd, parent):
                if [parent.st_dev, parent.st_ino] != checked["parent_identity"]:
                    raise runtime_errors.CheckError("Report directory changed before exclusive creation")
                return log_backing.log_directory_guard(fd, parent, execution.device, simulated=runner.simulated)
            try:
                writer.open(checked["path"], directory_guard=guard,
                            owner=tuple(checked["owner"]) if checked["owner"] is not None else None)
                writer.close()
                return {"status": "saved", "path": writer.path, "required": False, "bytes": len(raw),
                        "sha256": hashlib.sha256(raw).hexdigest(), "storage": writer.directory_observation,
                        "source_unchanged": document["runtime"]["source_sha256_unchanged_since_preflight"]}
            except BaseException:
                writer.failed = True
                writer.close()
                raise
        try:
            from . import destinations, journal_setup
            identity = journal_setup.log_operator_identity()
            configured = destinations.resolve_directory("qualification_report_dir", config, identity,
                                                         simulated=runner.simulated)
            if (config.qualification_report_dir and Path(destination).parent == configured
                    and not configured.is_dir()):
                journal_setup.prepare_default_log_directory(destination, identity, runner, device=execution.device)
            delivery = process_supervision.supervised_io("Save qualification report", write_document, timeout=30.0, heartbeat=5.0, notice=process_supervision.audit_notice)
        except (runtime_errors.CheckError, OSError, ValueError, TypeError, KeyboardInterrupt) as exc:
            delivery["reason"] = text_formatting.safe_text(str(exc) or "report save interrupted")
    ui.report_delivery = copy.deepcopy(delivery)
    if delivery["status"] == "saved":
        ui.field("Report saved", delivery["path"] + " | SHA256 " + delivery["sha256"])
        if delivery.get("storage", {}).get("volatile"):
            ui.text("Report storage is volatile; copy the file to persistent storage before shutdown.", role="warning")
        if delivery.get("source_unchanged") is False:
            ui.text("Runtime file bytes changed after report preflight; source continuity is unverified in this record.", role="warning")
    else:
        ui.field("Report delivery", "FAILED: " + delivery.get("reason", "unconfirmed save"), role="warning")
        ui.text("The assessed drive result is unchanged. Keep any partial file; choose a new destination to retry the optional export.", role="warning")
    return delivery
