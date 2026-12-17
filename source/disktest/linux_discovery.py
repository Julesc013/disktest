"""Linux inventory and independently verified device discovery."""
import contextlib
import copy
import dataclasses
import json
import os
import re
import shlex
import stat
import time
from pathlib import Path

from . import admission
from . import admission_codes
from . import command_builders
from . import command_contracts
from . import command_output
from . import control_state
from . import disk_health
from . import health_observation
from . import dispatch
from . import log_backing
from . import models
from . import operation_catalog
from . import ownership_locks
from . import recovery_control
from . import runtime_errors
from . import security as security_module
from . import storage_state
from . import value_parsing


def incomplete_diagnostic(result, message):
    if result.timed_out and getattr(result, "stop_kind", "") == "timeout":
        error = runtime_errors.DiagnosticDeadline("Diagnostic deadline exceeded. " + message)
        error.command_result = result
        return error
    return runtime_errors.Cancelled(message)


class Probe:
    def __init__(self, runner, ui=None):
        self.runner = runner
        self.ui = ui or runner.ui
        self.recovery = recovery_control.recovery_controller(runner)
        self.last_smart = {}
        self.last_smart_result = None
        self.last_sense_result = None
        self.last_smart_issues = []
        self.last_smart_findings = []
        self.last_smart_limitations = []
        self.last_smart_recovered = []
        self.last_smart_query = {}
        self._smart_routes = {}
        self._scsi_page_routes = {}
        self._scsi_activity_alternates = {}
        self.last_scsi_log_pages = []
        self.reader_wait = storage_state.ReaderWaitBudget()
        self.exclusive_discovery = False
        self.ownership = None
        self.recovery_observation_route = None

    @contextlib.contextmanager
    def recovery_observation(self, route):
        """Charge the optional health recheck, keeping fresh admission checks explicit."""
        self.recovery.authorize(route)
        previous, self.recovery_observation_route = self.recovery_observation_route, route
        try:
            with self.recovery.safety():
                yield
        finally:
            self.recovery_observation_route = previous

    def claim(self, device, stable=False):
        if self.runner.simulated or not self.exclusive_discovery:
            return
        if self.ownership is None:
            self.ownership = ownership_locks.OwnershipSet(self.runner)
        self.ownership.claim(device, stable=stable)

    def release(self):
        self.reader_wait = storage_state.ReaderWaitBudget()
        if self.ownership is not None:
            ownership = self.ownership
            self.ownership = None
            ownership.close()

    def smart(self, device, announce=True):
        try:
            if not self.ui.debug:
                with self.ui.inspection():
                    return self._smart(device, announce=announce)
            return self._smart(device, announce=announce)
        except (runtime_errors.Cancelled, runtime_errors.DiagnosticDeadline):
            # The captured SMART response remains in Runner observations, but
            # an interrupted required activity query cannot leave a reusable
            # 'current' health/idle snapshot on Probe.
            self.last_smart, self.last_smart_result = {}, None
            self.last_sense_result = None
            raise
        except dispatch.RecoveryDenied as exc:
            message = "Optional SMART recovery not admitted: " + str(exc)
            self.last_smart_issues.append(message)
            # The original extended observation may exit zero even when a
            # required diagnostic operation reports a failure. A declined or
            # exhausted alternate does not resolve that failure.
            self.last_smart_findings.append(admission_codes.finding("H-DIAGNOSTIC-COMMAND", message))
            # Current autonomous activity remains a separate required safety
            # observation; denying an optional report never proves it idle.
            with self.recovery.safety():
                self._observe_scsi_activity(device, self.last_smart, self.last_smart_issues)
            return self.last_smart, self.last_smart_issues

    def _selective_scsi_target(self, device):
        # SAS is a transport, and SATA-through-SAS is common. A Linux ATA
        # inquiry hint keeps the ordinary autodetect route. Otherwise only a
        # separately proven native SCSI protocol (or a fresh identity-only
        # query below) may select the SCSI-specific page profile.
        if (device.media != "ssd" or device.transport != "sas" or device.protocol not in ("scsi", "unknown")
                or device.protocol == "unknown" and device.vendor.strip().upper() == "ATA"):
            return None
        target = dataclasses.replace(device, protocol="scsi", smart_type="scsi")
        if not admission.independent_diagnostic_target(target) or target.block_geometry.get("ioctl_verified") is not True:
            return None
        return target if self.runner.available("sg_logs") else None

    def _supplement_scsi_metrics(self, target, obj, pages, supplementary, announce):
        """Fresh selected log-page evidence, used only for absent roles."""
        metrics = {}
        for page, key in ((0x05, "scsi_uncorrected_verify"), (0x06, "scsi_non_medium_errors"),
                          (0x0d, "temperature")):
            if page not in pages or key in health_observation.decode_health(obj):
                continue
            argv = ["sg_logs", "--readonly", "--page=0x%02x" % page, target.path]
            result = self.runner.run(argv, timeout=30, display=False, announce=announce)
            if result.interrupted or result.timed_out or result.returncode < 0:
                raise incomplete_diagnostic(result, "Selected SCSI log page did not complete")
            supplementary.append(self.runner.observation_record(result))
            try:
                selected = health_observation.scsi_selected_log_metrics(page, result)
            except ValueError as exc:
                return str(exc) + ": " + shlex.join(argv)
            metrics.update(selected)
            obj["_disktest_scsi_metrics"] = dict(metrics)
        return ""

    def _health_report(self, device, args, announce):
        """Repeat only an empty primary report within existing live custody."""
        if self.recovery_observation_route is not None:
            return self.recovery.run(self.recovery_observation_route, args, timeout=45,
                                     display=False, announce=announce), None
        runner = self.runner
        # The terminal index is weak. Own exactly this original until the last
        # dispatch has verified its evidence, even after a second empty read.
        original = runner.run(args, timeout=45, display=False, announce=announce)
        result = original
        route = None
        guard = getattr(runner, "resume_check", None)
        while (command_contracts.empty_health_route(result)
                and guard is not None and admission.independent_diagnostic_target(device)
                and not self.recovery.active_route and not runner.firmware_actor and not runner.internal_actor
                and not runner.stop_reason and not runner.quit_confirmed and not self.ui.audit_failed):
            if route is None:
                route = self.recovery.route(command_contracts.empty_health_route(original), original, repr(device.identity()),
                    "Repeat the empty health read after checking the same drive. No self-test will start.")
            try:
                self.recovery.require_eligible(route)
                self.ui.say(route.reason, "RECOVERY")
                result = self.recovery.run(route, original.argv, before_launch=guard, timeout=45, display=False,
                                           announce=announce, repeat_reason="settled health read returned no report")
            except dispatch.RecoveryDenied:
                break
        return result, route

    def _smart(self, device, announce=True):
        if hasattr(self.runner, "set_target_context"):
            self.runner.set_target_context(device)
        self.last_smart = {}
        self.last_smart_result = None
        self.last_smart_issues = []
        self.last_smart_findings = []
        self.last_smart_limitations = []
        self.last_smart_recovered = []
        self.last_smart_query = {}
        self.last_scsi_log_pages = []
        # Cache a command route, never live health, mount state or identity.
        # Without a Linux instance number and independent identity, do not cache.
        key = ((device.path, device.major_minor, device.diskseq, device.serial,
                disk_health.normalized_wwn(device.wwn), device.model, device.vendor, device.firmware,
                device.size, device.logical, device.physical, device.controller,
                device.nsid, device.smart_type or ("scsi" if device.protocol == "unknown" and device.transport == "sas"
                    and device.vendor.strip().upper() != "ATA" else "")) if device.diskseq and device.major_minor
               and (device.serial or disk_health.normalized_wwn(device.wwn)) else None)
        cached = self._smart_routes.get(key) if key else None
        args = list(cached["argv"]) if cached else command_builders.smart_command(device)
        if not self.runner.available("smartctl"):
            self.last_smart_issues = ["smartctl unavailable; health telemetry not established"]
            return {}, self.last_smart_issues
        selective = self._selective_scsi_target(device) if not cached or cached.get("selective") else None
        # Select the finite non-attribute route before a broad query can
        # perturb the cumulative non-medium baseline. Cache only capabilities.
        pages, supplementary, selective_problem = (), [], ""
        if selective is not None and not cached and device.protocol == "unknown":
            # A non-rotating drive through a SAS HBA can still speak ATA/SAT.
            # The read-only identity request never enables vendor attributes.
            identity_args = ["smartctl", "--json=o", "-i", device.path]
            identity = self.runner.run(identity_args, timeout=45, display=False, announce=announce)
            if identity.interrupted or identity.timed_out or identity.returncode < 0:
                raise incomplete_diagnostic(identity, "Native protocol identity observation did not complete")
            supplementary.append(self.runner.observation_record(identity))
            identity_obj = {}
            try:
                identity_obj = disk_health.smart_response(identity)
                if identity.returncode or identity.stderr.strip() or command_output.smart_diagnostic_lines(identity_obj, identity):
                    raise runtime_errors.CheckError("Native identity-only command reported an unresolved error")
                native_protocol = identity_obj.get("device", {}).get("protocol")
                if native_protocol == "ATA":
                    selective = None  # Ordinary SMART path still independently binds the disk.
                elif native_protocol == "SCSI":
                    disk_health.validate_smart_binding(selective, identity_obj)
                else:
                    raise runtime_errors.CheckError("Native identity did not establish ATA or SCSI protocol")
            except runtime_errors.CheckError as exc:
                self.last_smart, self.last_smart_result = identity_obj, identity
                self.last_smart_issues = disk_health.smart_exit_bits(identity.returncode) + ["Required native protocol evidence unresolved: " + str(exc)]
                self.last_smart_findings = [admission_codes.finding("H-HEALTH-EVIDENCE", self.last_smart_issues[-1])]
                self.last_smart_query = {"complete": not identity.truncated, "status": identity.returncode,
                    "diagnostics": command_output.smart_diagnostic_lines(identity_obj, identity),
                    "attempts": [admission.diagnostic_attempt(device, identity_obj, identity)],
                    "supplementary": supplementary}
                return identity_obj, self.last_smart_issues
        if selective is not None:
            pages = self._scsi_page_routes.get(key, ())
            if not pages:
                listed = self.runner.run(["sg_logs", "--readonly", "--list", selective.path],
                                         timeout=30, display=False, announce=announce)
                if listed.interrupted or listed.timed_out or listed.returncode < 0:
                    raise incomplete_diagnostic(listed, "SCSI supported-page observation did not complete")
                supplementary.append(self.runner.observation_record(listed))
                try:
                    pages = health_observation.scsi_supported_pages(listed)
                except ValueError as exc:
                    selective_problem = str(exc)
                if pages and key:
                    if len(self._scsi_page_routes) >= 4:
                        self._scsi_page_routes.pop(next(iter(self._scsi_page_routes)))
                    self._scsi_page_routes[key] = pages
            args = command_builders.smart_command(selective, core=True, minimal=True,
                                                   background=0x15 in pages, sasphy=0x18 in pages)
            self.last_scsi_log_pages = list(pages)
        result, report_route = self._health_report(device, args, announce)
        self.last_smart_result = result
        if result.returncode and self.ui.quiet_depth and not self.ui.debug and hasattr(self.runner, "remember_diagnostic"):
            self.runner.remember_diagnostic(result)
        if result.interrupted or result.timed_out or result.returncode < 0:
            raise incomplete_diagnostic(result, "SMART query did not complete. Stale or partial output cannot establish health.")
        try:
            obj = disk_health.smart_response(result)
        except runtime_errors.CheckError as exc:
            if hasattr(self.runner, "remember_diagnostic"):
                self.runner.remember_diagnostic(result, str(exc))
            self.last_smart_issues = ["smartctl response unavailable or not machine-readable: " + str(exc)]
            return {}, self.last_smart_issues
        if report_route is not None:
            try:
                disk_health.validate_smart_binding(device, obj)
            except runtime_errors.CheckError as exc:
                self.last_smart_result = None
                raise runtime_errors.IdentityConflict("Replacement health report lacks the original drive binding") from exc
            self.recovery.event(report_route, "observed", command_id=result.provenance.command_id)
        issues = disk_health.smart_exit_bits(result.returncode)
        if selective is not None:
            obj["_disktest_scsi_selective"] = True
            try:
                disk_health.validate_smart_binding(selective, obj)
                if obj.get("rotation_rate") != 0:
                    raise runtime_errors.CheckError("Selective SCSI SSD route has no matching native non-rotating media observation")
                if result.returncode == 0 and not result.stderr.strip() and not command_output.smart_diagnostic_lines(obj, result):
                    selective_problem = selective_problem or self._supplement_scsi_metrics(selective, obj, pages, supplementary, announce)
                    health = health_observation.decode_health(obj)
                    required = {0x02: "scsi_uncorrected_write", 0x03: "scsi_uncorrected_read",
                                0x05: "scsi_uncorrected_verify", 0x06: "scsi_non_medium_errors",
                                0x0d: "temperature", 0x15: "scsi_background_records", 0x18: "scsi_sas_phy_counters"}
                    missing = [metric for page, metric in required.items() if page in pages and metric not in health]
                    if missing:
                        selective_problem = selective_problem or "Advertised SCSI log-page evidence is missing: " + ", ".join(missing)
                    selective_problem = selective_problem or disk_health.scsi_core_evidence_error(obj, obj)
                else:
                    selective_problem = selective_problem or "Selective SCSI core reported command/diagnostic errors"
            except runtime_errors.CheckError as exc:
                if isinstance(exc, runtime_errors.Cancelled):
                    raise
                selective_problem = str(exc)
            if selective_problem:
                issues.append("Required selective SCSI evidence unresolved: " + selective_problem)
                self.last_smart_findings.append(admission_codes.finding("H-HEALTH-EVIDENCE", selective_problem))
            else:
                self.last_smart_recovered = ["Selective SCSI SSD diagnostics: current identity, health and declared log roles checked independently; optional READ DEFECT DATA was omitted."]
        self.last_smart_query = {"complete": not result.truncated,
            "status": result.returncode, "diagnostics": command_output.smart_diagnostic_lines(obj, result),
            "attempts": [admission.diagnostic_attempt(device, obj, result)],
            "supplementary": supplementary}
        native = command_output.extract_smart_native(obj) or ""
        if (command_output.native_warning_lines(models.CommandResult(args, result.returncode, native, result.stderr))
                or command_output.current_smart_conflict(obj, result, self.last_smart_query["diagnostics"])):
            issues.append("native warning requires review")
        protocol = str(obj.get("device", {}).get("protocol", "")).lower()
        comparison_target = dataclasses.replace(device, protocol=protocol) if device.protocol in ("", "unknown") and protocol in ("ata", "scsi", "nvme") else device
        validate_core = disk_health.scsi_core_evidence_error if protocol == "scsi" else disk_health.core_smart_evidence_error
        if cached:
            prior = cached["evidence"]
            if protocol == "scsi":
                problem = validate_core(prior, obj, continuing=True, observe_non_medium_increase=True)
                increase = disk_health.scsi_non_medium_increase(health_observation.decode_health(prior),
                                                                health_observation.decode_health(obj))
            else:
                problem, increase = validate_core(prior, obj), None
            metadata = obj.get("smartctl", {})
            utility = (metadata.get("version"), metadata.get("svn_revision"),
                       getattr(getattr(result, "provenance", None), "executable_identity", None))
            if cached.get("utility") != utility:
                problem = "SMART utility version or executable identity changed"
            if cached.get("selective") and (selective is None or selective_problem):
                problem = selective_problem or "Previously established selective SCSI route is unavailable"
            if result.returncode or result.stderr.strip() or command_output.smart_diagnostic_lines(obj, result) or problem:
                self._smart_routes.pop(key, None)
                message = "Required SMART evidence unresolved: cached diagnostic route failed validation: " + (problem or "command status/native diagnostic")
                issues.append(message)
                self.last_smart_findings.append(admission_codes.finding("H-HEALTH-EVIDENCE", message))
            else:
                if increase:
                    # Keep this observation available to final health. It
                    # still blocks workload and never clears the prior finding.
                    issues.append(disk_health.SCSI_NON_MEDIUM_REVIEW)
                else:
                    self.last_smart_recovered = [cached["note"]]
                self.last_smart_limitations = list(cached.get("limitations", []))
                for marker in ("_disktest_grown_defect_unknown", "_disktest_grown_defect_unavailable"):
                    if marker in cached["evidence"]:
                        obj[marker] = cached["evidence"][marker]
                cached["evidence"] = copy.deepcopy(obj)
        if selective is not None and not cached and not selective_problem and key:
            if len(self._smart_routes) >= 4:
                self._smart_routes.pop(next(iter(self._smart_routes)))
            metadata = obj.get("smartctl", {})
            self._smart_routes[key] = {"argv": list(args), "evidence": copy.deepcopy(obj),
                "note": self.last_smart_recovered[0], "limitations": [], "selective": True,
                "utility": (metadata.get("version"), metadata.get("svn_revision"),
                            getattr(getattr(result, "provenance", None), "executable_identity", None))}
        cause = disk_health.optional_smart_cause(obj, result) or disk_health.scsi_optional_smart_cause(obj, result) or disk_health.supplementary_smart_cause(obj, result)
        obj["_disktest_smart_argv"] = list(args)
        if hasattr(self.runner, "observation_record"):
            obj["_disktest_observation"] = self.runner.observation_record(result)
        self.last_smart, self.last_smart_issues = obj, issues
        investigate_scsi = (not cached and protocol == "scsi" and result.returncode == 4
                            and not result.truncated and not command_output.smart_diagnostic_lines(obj, result)
                            and not result.stderr.strip())
        investigate_ata = (not cached and protocol == "ata" and result.returncode == 4 and
                           not result.truncated and not command_output.smart_diagnostic_lines(obj, result) and
                           not result.stderr.strip() and admission.independent_diagnostic_target(comparison_target))
        if (selective is None and not cached and (cause or investigate_scsi or investigate_ata)
                and not command_contracts.compatibility_rejection(result, args, ("capability", "command"), self.runner)):
            # Choose the smallest read-only route that can still answer the
            # outstanding question. Keep material background history when the
            # original query actually returned it.
            target = dataclasses.replace(device, protocol=protocol)
            scsi_roles = disk_health.scsi_optional_diagnostics(obj, result) if protocol == "scsi" else {}
            background = protocol == "scsi" and "scsi_background_records" in health_observation.decode_health(obj)
            minimal = "grown-defect" in scsi_roles.values()
            core_args = command_builders.smart_command(target, core=True, minimal=minimal, background=background)
            route = self.recovery_observation_route or self.recovery.route("smart-query", result, repr(device.identity()),
                "Collect the supported narrower read-only SMART query; original command and required evidence remain recorded.")
            alternative = self.recovery.run(route, core_args, timeout=45, display=False, announce=announce)
            if alternative.interrupted or alternative.timed_out or alternative.returncode < 0:
                raise incomplete_diagnostic(alternative, "Core SMART query did not complete; no testing can be approved")
            attempt = admission.diagnostic_attempt(comparison_target, None, alternative)
            self.last_smart_query["attempts"].append(attempt)
            core = None
            try:
                core = disk_health.smart_response(alternative)
                attempt.update(admission.diagnostic_attempt(comparison_target, core, alternative))
                if alternative.returncode != 0 or alternative.stderr.strip() or command_output.smart_diagnostic_lines(core, alternative):
                    raise runtime_errors.CheckError("Core SMART query reported an error or unresolved diagnostic")
                problem = validate_core(obj, core)
                if problem:
                    raise runtime_errors.CheckError(problem)
                if protocol == "ata":
                    disk_health.validate_smart_binding(comparison_target, obj)
                    disk_health.validate_smart_binding(comparison_target, core)
                if not cause and protocol == "ata":
                    raise runtime_errors.CheckError("the original extended SMART failure is unclassified; a successful narrower diagnostic cannot erase it")
                if not cause:
                    # A successful second snapshot cannot explain a prior
                    # unknown error. Request one expanded read-only trace; only
                    # an identified optional unsupported operation may recover.
                    trace_args = args[:-1] + ["-r", "scsiioctl,2", args[-1]]
                    trace = self.recovery.run(route, trace_args, timeout=45, display=False, announce=announce)
                    if trace.interrupted or trace.timed_out or trace.returncode < 0:
                        raise incomplete_diagnostic(trace, "Expanded SCSI diagnostic did not complete; no testing can be approved")
                    trace_attempt = admission.diagnostic_attempt(comparison_target, None, trace)
                    self.last_smart_query["attempts"].append(trace_attempt)
                    traced = disk_health.smart_response(trace)
                    trace_attempt.update(admission.diagnostic_attempt(comparison_target, traced, trace))
                    cause = disk_health.scsi_optional_smart_cause(traced, trace)
                    if hasattr(self.runner, "remember_diagnostic"):
                        self.runner.remember_diagnostic(trace, "Expanded read-only SCSI diagnostic; original status-4 cause requires classification")
                    if not cause or validate_core(traced, core):
                        raise runtime_errors.CheckError("the original extended failure remains unclassified; clean core evidence alone cannot explain it")
            except runtime_errors.Cancelled:
                raise
            except runtime_errors.CheckError as exc:
                if hasattr(self.runner, "remember_diagnostic"):
                    self.runner.remember_diagnostic(alternative, "Core SMART evidence could not resolve the hold: " + str(exc))
                message = "core SMART fallback did not establish complete required evidence: " + str(exc)
                issues.append(message)
                # Retain a scoped producer finding even for an extended
                # query with status zero and an actual failed optional SCT
                # operation. Without an independently valid core observation,
                # a successful health flag alone cannot authorize workload.
                self.last_smart_findings.append(admission_codes.finding("H-DIAGNOSTIC-COMMAND", message))
                if (protocol == "scsi" and not minimal and isinstance(core, dict)
                        and admission.independent_diagnostic_target(comparison_target)
                        and alternative.returncode == 0 and not alternative.stderr.strip()
                        and not command_output.smart_diagnostic_lines(core, alternative)
                        and health_observation.decode_health(obj).get("scsi_grown_defect_unknown")
                        and type(health_observation.decode_health(obj).get("scsi_non_medium_errors")) is int
                        and type(health_observation.decode_health(core).get("scsi_non_medium_errors")) is int
                        and health_observation.decode_health(core)["scsi_non_medium_errors"] > health_observation.decode_health(obj)["scsi_non_medium_errors"]
                        and not attempt.get("binding_error")):
                    # The original -x and -a paths both request attributes.
                    # A genuinely narrower status/error/self-test observation
                    # is informative, but no counter subtraction or attribution
                    # is allowed without command-correlated external evidence.
                    selective_args = command_builders.smart_command(target, core=True, minimal=True,
                        background=background, sasphy=any(str(k).startswith("scsi_sas_port_") for k in obj))
                    try:
                        selected = self.recovery.run(route, selective_args, timeout=30, display=False, announce=announce)
                    except dispatch.RecoveryDenied as denied:
                        issues.append("Selective SCSI diagnostic not admitted: " + str(denied))
                    else:
                        if selected.interrupted or selected.timed_out or selected.returncode < 0:
                            raise incomplete_diagnostic(selected, "Selective SCSI diagnostic did not complete")
                        selected_attempt = admission.diagnostic_attempt(comparison_target, None, selected)
                        self.last_smart_query["attempts"].append(selected_attempt)
                        try:
                            response = disk_health.smart_response(selected)
                            selected_attempt.update(admission.diagnostic_attempt(comparison_target, response, selected))
                            error = validate_core(core, response)
                            if selected.returncode or selected.stderr.strip() or command_output.smart_diagnostic_lines(response, selected) or error:
                                raise runtime_errors.CheckError(error or "selective command reported unresolved diagnostics")
                        except runtime_errors.CheckError as selective_error:
                            issues.append("Selective SCSI diagnostic incomplete: " + str(selective_error))
                        else:
                            issues.append("Selective SCSI diagnostic collected comparable evidence; earlier non-medium increase remains unresolved")
                        if hasattr(self.runner, "remember_diagnostic"):
                            self.runner.remember_diagnostic(selected, "Selective read-only SCSI observation; original non-medium increase remains unresolved")
            else:
                note = "Recovered SMART diagnostics: %s. Required identity, geometry, health and error/self-test evidence verified with %s; no required test coverage lost." % (cause, shlex.join(core_args))
                if hasattr(self.runner, "mark_diagnostic_recovered"):
                    self.runner.mark_diagnostic_recovered(result, alternative, cause)
                self.last_smart_recovered = [note]
                original_health = health_observation.decode_health(obj)
                if ("ata_sata_phy_counters" in original_health and
                        "ata_sata_phy_counters" not in health_observation.decode_health(core)):
                    note += " Optional SATA PHY counters were not requested by the core route; original measurements remain recorded."
                    self.last_smart_recovered = [note]
                if original_health.get("scsi_grown_defect_unknown"):
                    self.last_smart_limitations.append("Grown-defect element count remains unknown; the native byte length is not a count")
                    if "scsi_grown_defect_bytes" in original_health:
                        core["_disktest_grown_defect_unknown"] = original_health["scsi_grown_defect_bytes"]
                    else:
                        core["_disktest_grown_defect_unavailable"] = True
                elif minimal and "scsi_grown_defect_list" not in health_observation.decode_health(core):
                    self.last_smart_limitations.append("Grown-defect element count unavailable through observed diagnostic; no zero count inferred")
                    core["_disktest_grown_defect_unavailable"] = True
                obj = core
                args = core_args
                result = alternative
                issues = []
                if key:
                    if len(self._smart_routes) >= 4:
                        self._smart_routes.pop(next(iter(self._smart_routes)))
                    metadata = core.get("smartctl", {})
                    utility = (metadata.get("version"), metadata.get("svn_revision"),
                               getattr(getattr(result, "provenance", None), "executable_identity", None))
                    self._smart_routes[key] = {"argv": list(args), "evidence": copy.deepcopy(core), "note": note,
                                               "limitations": list(self.last_smart_limitations), "utility": utility}
        self._observe_scsi_activity(device, obj, issues)
        if protocol == "nvme":
            activity, _record, explanation = disk_health.selftest_state(obj, "nvme")
            self.last_smart_query["activity"] = [{"operation": "self-test" if activity is True else
                "none-observed" if activity is False else "unknown", "running": activity,
                "exclusive": activity, "ready": None, "source": "native NVMe self-test log",
                "summary": explanation}]
            self.last_smart_query["nvme_health_scope"] = {"controller": device.controller,
                "selected_nsid": device.nsid, "smart_counters": "controller-wide"}
        if "activity" in self.last_smart_query:
            self.ui.event("diagnostic.activity", {key: copy.deepcopy(self.last_smart_query[key])
                for key in ("activity", "background_scan_status", "activity_alternate_deferred", "nvme_health_scope")
                if key in self.last_smart_query}, "debug")
        obj["_disktest_smart_argv"] = list(args)
        if hasattr(self.runner, "observation_record"):
            obj["_disktest_observation"] = self.runner.observation_record(result)
        self.last_smart = obj
        self.last_smart_result = result
        self.last_smart_issues = issues
        if issues and announce:
            self.ui.say("SMART status decoded: " + "; ".join(issues), "WARN")
        return obj, issues

    def _observe_scsi_activity(self, device, obj, issues):
        """Retain fresh activity observations and bound alternate questions.

        REQUEST SENSE NO SENSE alone is not readiness. Ambiguous SKSV zero
        progress and unknown vendor descriptors never establish idle, even
        when repeated. A background scan is a separate log role.
        """
        self.last_sense_result = None
        self.last_activity_sources = ()
        history_issues = {"historical threshold failure", "historical error records", "self-test failure records"}
        activity_target = device
        native_device = obj.get("device")
        protocol = str(native_device.get("protocol", "")).strip().lower() if isinstance(native_device, dict) else ""
        if "scsi" not in (device.protocol, protocol):
            return
        if device.protocol in ("", "unknown") and protocol == "scsi":
            activity_target = dataclasses.replace(device, protocol=protocol)
        try:
            disk_health.validate_smart_binding(activity_target, obj)
        except runtime_errors.CheckError as error:
            message = "SCSI activity query withheld after SMART binding failed: " + str(error)
            issues.append(message)
            self.last_smart_findings.append(admission_codes.finding("H-IDLE", message))
            return
        independently_bound = admission.independent_diagnostic_target(activity_target)
        usual = not (set(issues) - history_issues) and disk_health.scsi_idle_probe_needed(obj)
        health = health_observation.decode_health(obj)
        background = health.get("scsi_background_status")
        self.last_smart_query["background_scan_status"] = background
        native_running = disk_health.selftest_state(obj, "scsi")[0] is True
        # Use both physical identity and Linux instance; no cached answer is
        # ever carried to a re-enumerated or replaced target.
        cache_key = (activity_target.path, activity_target.sys_path, activity_target.sg,
                     repr(activity_target.identity()), activity_target.diskseq) if independently_bound else None
        if native_running:
            if cache_key is not None:
                self._scsi_activity_alternates.pop(cache_key, None)
            self.last_smart_query["activity"] = [{"operation": "self-test", "running": True,
                "exclusive": True, "ready": None, "source": "native SMART self-test status"}]
        separate = protocol == "scsi" and independently_bound and not native_running
        if usual or separate:
            if self.runner.available("sg_requests"):
                sense = self.runner.run(disk_health.scsi_sense_command(activity_target), timeout=30,
                                        display=False, announce=True)
                self.last_sense_result = sense
                if sense.interrupted or sense.timed_out or sense.returncode < 0:
                    raise incomplete_diagnostic(sense, "SCSI idle-state query did not complete; no test can start")
                observed = disk_health.scsi_activity_observation(sense)
                observations = [dataclasses.asdict(observed)]
                explanation = observed.summary
                alternate_eligible = (independently_bound and observed.running is None and observed.current is True
                    and observed.complete and observed.format == "fixed"
                    and (observed.key, observed.asc, observed.ascq) == (0, 0, 0)
                    and observed.sksv and observed.progress_value == 0)
                if not alternate_eligible and cache_key is not None:
                    self._scsi_activity_alternates.pop(cache_key, None)
                if alternate_eligible:
                    # The fresh fixed observation is still mandatory on every
                    # query. Defer only a repeated unsuccessful *alternate*
                    # for the same question; no cached answer grants permission.
                    question = (sense.stdout, background, disk_health.selftest_state(obj, "scsi")[1])
                    previous = self._scsi_activity_alternates.get(cache_key)
                    now = time.monotonic()
                    if previous is not None and previous["question"] == question and now < previous["retry_after"]:
                        explanation += "; descriptor query deferred after the same unresolved question"
                        self.last_smart_query["activity_alternate_deferred"] = {
                            "prior_observation_id": previous["observation_id"], "retry_after_monotonic": previous["retry_after"],
                            "reason": "same target, fixed sense, background and firmware history; fresh idle remains unknown"}
                    else:
                        route = self.recovery.route("scsi-activity", sense, repr(activity_target.identity()),
                            "Request a distinct current descriptor sense observation; a valid zero progress field is ambiguous.")
                        try:
                            alternate = self.recovery.run(route, disk_health.scsi_sense_command(activity_target, descriptor=True),
                                                          timeout=30, display=False, announce=True)
                        except dispatch.RecoveryDenied as exc:
                            explanation += "; descriptor observation not admitted: " + str(exc)
                        else:
                            if alternate.interrupted or alternate.timed_out or alternate.returncode < 0:
                                raise incomplete_diagnostic(alternate, "SCSI descriptor activity observation did not complete")
                            candidate = disk_health.scsi_activity_observation(alternate)
                            observations.append(dataclasses.asdict(candidate))
                            explanation += "; descriptor request: " + candidate.summary
                            if (separate and 0x10 in self.last_scsi_log_pages and
                                    disk_health.scsi_zero_pair(observed, candidate)):
                                # The health dispute remains unresolved. A bound activity
                                # question is distinct; the decoder independently guards
                                # an idle conclusion. Page support is cached, evidence is not.
                                page = self.runner.run(disk_health.scsi_results_command(activity_target.path),
                                                       timeout=30, display=False, announce=False)
                                if page.interrupted or page.timed_out or page.returncode < 0:
                                    raise incomplete_diagnostic(page, "Self-test results page 10h did not finish")
                                combined = disk_health.scsi_correlated_activity(
                                    obj, sense, alternate, page, activity_target.path)
                                observations.append(dataclasses.asdict(combined))
                                explanation += "; " + combined.summary
                                if combined.running is not None:
                                    self.last_activity_sources = (sense, alternate, page)
                                    self._scsi_activity_alternates.pop(cache_key, None)
                                    observed = combined
                            if self.last_activity_sources:
                                self.last_sense_result = sense
                            elif candidate.running is True or candidate.exclusive is True or (
                                    candidate.running is False and candidate.format == "descriptor"
                                    and candidate.current is True and candidate.complete
                                    and not native_running):
                                observed = candidate
                                self.last_sense_result = alternate
                                self._scsi_activity_alternates.pop(cache_key, None)
                            else:
                                if len(self._scsi_activity_alternates) >= 4 and cache_key not in self._scsi_activity_alternates:
                                    self._scsi_activity_alternates.pop(next(iter(self._scsi_activity_alternates)))
                                self._scsi_activity_alternates[cache_key] = {"question": question,
                                    "retry_after": time.monotonic() + 60.0,
                                    "observation_id": candidate.source_observation_id}
                                if hasattr(self.runner, "remember_diagnostic"):
                                    self.runner.remember_diagnostic(alternate, candidate.summary)
                self.last_smart_query["activity"] = observations
                self.last_smart_query["activity_result"] = dataclasses.asdict(observed)
                if observed.running is None:
                    message = "SCSI idle state unresolved: " + explanation
                    issues.append(message)
                    self.last_smart_findings.append(admission_codes.finding("H-IDLE", message))
                    if hasattr(self.runner, "remember_diagnostic"):
                        self.runner.remember_diagnostic(sense, explanation)
                else:
                    obj["_disktest_scsi_sense"] = {"running": observed.running, "summary": explanation}
            else:
                message = "SCSI idle state unresolved: sg_requests from sg3-utils is needed for a fresh current-state check; an empty log or an old completed record cannot prove idle"
                issues.append(message)
                self.last_smart_findings.append(admission_codes.finding("H-IDLE", message))

    def discover(self, reference, verbose=True):
        control_state._raise_if_session_stopped(self.runner)
        if hasattr(self.runner, "set_target_context"):
            self.runner.set_target_context(reference=reference)
        try:
            with self.ui.inspection():
                current = self._discover(reference, verbose=verbose)
        except runtime_errors.CheckError:
            control_state._raise_if_session_stopped(self.runner)
            raise
        control_state._raise_if_session_stopped(self.runner)
        if hasattr(self.runner, "set_target_context"):
            self.runner.set_target_context(current)
        return current

    def _discover(self, reference, verbose=True):
        if not isinstance(reference, str) or not reference:
            raise runtime_errors.CheckError("A nonempty exact device reference is required")
        path = reference if reference.startswith("/") else "/dev/" + reference
        if not path.startswith("/dev/") or "\x00" in path:
            raise runtime_errors.CheckError("Target must be an exact /dev device reference")
        path = os.path.realpath(path)
        if not path.startswith("/dev/"):
            raise runtime_errors.CheckError("Device reference resolves outside /dev")
        try:
            st = os.stat(path)
        except OSError as exc:
            raise runtime_errors.CheckError("Cannot inspect exact target %s: %s; names are never guessed" % (path, exc))
        generic_class = Path("/sys/class/scsi_generic", Path(path).name)
        bsg_class = Path("/sys/class/bsg", Path(path).name)
        if stat.S_ISCHR(st.st_mode) and (generic_class.exists() or bsg_class.exists()):
            dev = models.Device(path, Path(path).name, "%s:%s" % (os.major(st.st_rdev), os.minor(st.st_rdev)),
                         peripheral="generic", sg=path, protocol="scsi")
            classpath = generic_class if generic_class.exists() else bsg_class
            if value_parsing.read_text(classpath / "dev") != dev.major_minor:
                raise runtime_errors.CheckError("Generic endpoint does not match its sysfs device number")
            syspath = classpath / "device"
            dev.sys_path = os.path.realpath(str(syspath))
            log_backing.verify_selected_log_backing(self.ui, dev)
            dev.vendor = value_parsing.read_text(syspath / "vendor")
            dev.model = value_parsing.read_text(syspath / "model")
            dev.firmware = value_parsing.read_text(syspath / "rev")
            dev.reasons.append("Generic endpoint has no proven ordinary block-data target")
            self.claim(dev)
            self._enrich(dev, verbose)
            admission.normalize_admission_findings(dev)
            self.claim(dev, stable=True)
            return dev
        if not stat.S_ISBLK(st.st_mode):
            raise runtime_errors.CheckError("Target is not a block device or mapped SCSI generic endpoint")
        number = "%s:%s" % (os.major(st.st_rdev), os.minor(st.st_rdev))
        log_backing.verify_selected_log_backing(self.ui, models.Device(path, Path(path).name, number))
        columns = "NAME,KNAME,MAJ:MIN,TYPE,SIZE,MODEL,SERIAL,VENDOR,REV,TRAN,ROTA,RO,LOG-SEC,PHY-SEC,MOUNTPOINTS,WWN,PKNAME,FSTYPE"
        result = self.runner.run(["lsblk", "--bytes", "--json", "--paths", "--output", columns],
                                 timeout=30, display=verbose, announce=True)
        legacy_columns = False
        if (result.returncode > 0 and not command_contracts.compatibility_rejection(result, result.argv, ("capability", "command"), self.runner)
                and re.search(r"unknown column[^\n]*(?:MOUNTPOINTS|WWN|ROTA|VENDOR|REV|FSTYPE|PKNAME)",
                              result.stderr + result.stdout, re.I)):
            # One documented representation fallback. Every omitted identity
            # field still needs native corroboration; namespace use is checked
            # below even when this old lsblk exposes only one mountpoint.
            self.ui.say("lsblk lacks an optional inventory column; retrying core JSON fields with native/sysfs corroboration", "RECOVERY")
            core_columns = "NAME,KNAME,MAJ:MIN,TYPE,SIZE,MODEL,SERIAL,TRAN,RO,LOG-SEC,PHY-SEC,MOUNTPOINT"
            route = self.recovery.route("inventory-syntax", result, path,
                "Repeat the same read-only inventory with supported core columns and native/sysfs corroboration.")
            result = self.recovery.run(route, ["lsblk", "--bytes", "--json", "--paths", "--output", core_columns],
                                       timeout=30, display=verbose, announce=True)
            legacy_columns = True
        if result.returncode or result.interrupted or result.timed_out:
            raise runtime_errors.CheckError("lsblk inventory failed; update tool compatibility before testing")
        obj = command_output.parse_json(result)
        nodes = []
        def walk(items):
            if not isinstance(items, list):
                raise runtime_errors.CheckError("Block inventory has a malformed device list")
            for item in items:
                if not isinstance(item, dict):
                    raise runtime_errors.CheckError("Block inventory contains a non-object device")
                if legacy_columns and "mountpoint" in item:
                    if item["mountpoint"] is not None and not isinstance(item["mountpoint"], str):
                        raise runtime_errors.CheckError("Legacy mountpoint inventory is malformed")
                    item["mountpoints"] = [item["mountpoint"]]
                nodes.append(item)
                walk(item.get("children") or [])
        walk(obj.get("blockdevices", []))
        major_minor = "%s:%s" % (os.major(st.st_rdev), os.minor(st.st_rdev))
        matches = [x for x in nodes if x.get("maj:min") == major_minor]
        if not matches:
            raise runtime_errors.CheckError("Target absent from block inventory")
        item = matches[0]
        def exact_nonnegative(value):
            if isinstance(value, bool):
                return None
            if isinstance(value, int) and value >= 0:
                return value
            if isinstance(value, str) and value.isdecimal():
                return int(value)
            return None
        kname = Path(item.get("kname") or path).name
        sys_path = os.path.realpath("/sys/dev/block/" + major_minor)
        syspath = Path(sys_path)
        rota = item.get("rota")
        dev = models.Device(path, kname, major_minor, sys_path,
                     str(item.get("vendor") or "").strip(), str(item.get("model") or "").strip(),
                     str(item.get("serial") or "").strip(), str(item.get("wwn") or "").strip(),
                     str(item.get("rev") or "").strip(), transport=str(item.get("tran") or "unknown"),
                     media="hdd" if rota is True or rota == 1 else "ssd" if rota is False or rota == 0 else "unknown",
                     logical=value_parsing.int_value(item.get("log-sec")), physical=value_parsing.int_value(item.get("phy-sec")),
                     size=value_parsing.int_value(item.get("size")), readonly=bool(item.get("ro")),
                     zoned=value_parsing.read_text(syspath / "queue/zoned", "unknown"), diskseq=value_parsing.read_text(syspath / "diskseq"))
        if legacy_columns:
            dev.identity_notes.append("Older lsblk JSON columns: omitted identity/classification fields require native corroboration; all visible mount namespaces remain checked")
        if value_parsing.read_text(syspath / "dev") != major_minor or syspath.name != kname:
            dev.reasons.append("Kernel inventory and sysfs target mapping disagree")
        if not dev.diskseq or not dev.diskseq.isdecimal():
            dev.reasons.append("Kernel disk sequence number unavailable; replacement cannot be audited")
        for part in syspath.parts:
            if re.fullmatch(r"nvme\d+", part):
                dev.controller = "/dev/" + part
        self.claim(dev)
        if not isinstance(rota, (bool, int)) or rota not in (True, False, 0, 1):
            admission_codes.add(dev, "N-MEDIA", "Rotational-media indication is unavailable or malformed")
        if not isinstance(item.get("ro"), (bool, int)) or item.get("ro") not in (True, False, 0, 1):
            dev.reasons.append("Read-only state is unavailable or malformed")
        for column, sysfile, factor in (("size", "size", 512), ("log-sec", "queue/logical_block_size", 1),
                                         ("phy-sec", "queue/physical_block_size", 1)):
            observed = exact_nonnegative(item.get(column))
            kernel = exact_nonnegative(value_parsing.read_text(syspath / sysfile))
            if observed is None or observed <= 0 or kernel is None or kernel * factor != observed:
                dev.reasons.append("Exact %s geometry is missing, invalid or contradicts sysfs" % column)
        dev.block_geometry = {"logical": dev.logical, "physical": dev.physical, "size": dev.size,
                              "source": "lsblk + sysfs", "ioctl_verified": False}
        if self.runner.available("blockdev"):
            geometry = self.runner.run(["blockdev", "--getss", "--getpbsz", "--getsize64", path], timeout=30, display=False)
            fields = geometry.stdout.split()
            if (geometry.returncode == 0 and not geometry.interrupted and not geometry.timed_out and not geometry.truncated
                    and len(fields) == 3 and all(x.isdecimal() for x in fields)
                    and tuple(map(int, fields)) == (dev.logical, dev.physical, dev.size) and dev.size > 0):
                dev.block_geometry.update(ioctl_verified=True, source="lsblk + sysfs + blockdev ioctls")
            else:
                dev.reasons.append("Independent block ioctl geometry is unavailable or contradicts Linux inventory")
        else:
            try:
                geometry = self.runner.local_io("Reading independent block geometry with Linux ioctls",
                    lambda: disk_health.independent_block_geometry(path, major_minor), timeout=30.0)
                if geometry != {"logical": dev.logical, "physical": dev.physical, "size": dev.size}:
                    raise runtime_errors.CheckError("Kernel ioctl geometry contradicts inventory")
                dev.block_geometry.update(ioctl_verified=True, source="lsblk + sysfs + supervised Linux ioctls")
                dev.identity_notes.append("blockdev unavailable: independent geometry verified with read-only Linux ioctls")
            except (AttributeError, runtime_errors.CheckError, OSError) as exc:
                dev.reasons.append("Independent exposed-geometry verification is incomplete: %s" % exc)
        for name, relative in (("discard_granularity", "queue/discard_granularity"),
                               ("discard_max_bytes", "queue/discard_max_bytes"),
                               ("discard_max_hw_bytes", "queue/discard_max_hw_bytes"),
                               ("discard_alignment", "discard_alignment"),
                               ("alignment_offset", "alignment_offset"),
                               ("max_sectors_kb", "queue/max_sectors_kb")):
            raw = value_parsing.read_text(syspath / relative)
            if raw.isdecimal():
                dev.block_geometry[name] = int(raw)
        if item.get("type") != "disk":
            dev.reasons.append("Target type %s is not a direct whole disk" % item.get("type"))
        if not isinstance(item.get("mountpoints"), list):
            dev.reasons.append("Target mountpoint inventory is unavailable or malformed")
        dev.mounts = [str(x) for x in (item.get("mountpoints") or []) if x]
        try:
            dev.holders = [x.name for x in (syspath / "holders").iterdir()]
        except OSError:
            dev.reasons.append("Cannot establish holder state")
        signature_paths = [path]
        for c in item.get("children") or []:
            cpath = str(c.get("name") or "")
            cmajor = str(c.get("maj:min") or "")
            csyspath = Path(os.path.realpath("/sys/dev/block/" + cmajor))
            cmounts = [str(x) for x in (c.get("mountpoints") or []) if x]
            if not isinstance(c.get("mountpoints"), list):
                dev.reasons.append("Child mountpoint inventory is unavailable or malformed")
            try:
                cstat = os.stat(cpath)
                child_mm = "%s:%s" % (os.major(cstat.st_rdev), os.minor(cstat.st_rdev))
                if not stat.S_ISBLK(cstat.st_mode) or child_mm != cmajor:
                    dev.reasons.append("Child device node does not match inventory: " + cpath)
                elif c.get("type") == "part" and csyspath.parent == syspath and cpath.startswith("/dev/"):
                    signature_paths.append(cpath)
            except OSError:
                dev.reasons.append("Cannot inspect child device node: " + cpath)
            if c.get("type") == "part" and csyspath.parent != syspath:
                dev.reasons.append("Child partition does not belong to verified target: " + cpath)
            child_start = exact_nonnegative(value_parsing.read_text(csyspath / "start"))
            child_size = exact_nonnegative(c.get("size"))
            if child_start is None or child_size is None or child_size <= 0:
                dev.reasons.append("Child geometry is missing or malformed: " + cpath)
            elif child_start * 512 + child_size > dev.size:
                dev.reasons.append("Child geometry extends beyond target: " + cpath)
            try:
                holders = [x.name for x in (csyspath / "holders").iterdir()]
            except OSError:
                holders = ["unreadable-holder-state"]
            dev.children.append(models.Child(cpath, cmajor, value_parsing.int_value(value_parsing.read_text(csyspath / "start")) * 512,
                                      value_parsing.int_value(c.get("size")), cmounts, holders))
            if c.get("type") != "part" or c.get("children"):
                dev.reasons.append("Stacked/active child storage requires separate deactivation")
        # lsblk may be stale. Require its partition set to match immediate sysfs children.
        kernel_partitions = set()
        try:
            for entry in syspath.iterdir():
                try:
                    (entry / "partition").stat()
                except (FileNotFoundError, NotADirectoryError):
                    continue
                except OSError:
                    dev.reasons.append("Cannot audit a possible sysfs partition")
                    continue
                identifier = value_parsing.read_text(entry / "dev")
                if not re.fullmatch(r"\d+:\d+", identifier):
                    dev.reasons.append("Sysfs partition device number is missing/malformed")
                else:
                    kernel_partitions.add(identifier)
            listed_partitions = {str(child.get("maj:min")) for child in item.get("children") or [] if child.get("type") == "part"}
            if kernel_partitions != listed_partitions:
                dev.reasons.append("Sysfs and lsblk partition sets disagree; hidden/stale child topology")
        except OSError:
            dev.reasons.append("Cannot enumerate exact sysfs partition topology")
        if dev.controller:
            dev.protocol, dev.smart_type = "nvme", "nvme"
            dev.nsid = value_parsing.int_value(value_parsing.read_text(syspath / "nsid", value_parsing.read_text(syspath / "device/nsid")))
            if not dev.nsid:
                dev.reasons.append("NVMe namespace ID could not be established")
        else:
            generic = syspath / "device/scsi_generic"
            try:
                names = list(generic.iterdir())
                if len(names) == 1:
                    dev.sg = "/dev/" + names[0].name
            except OSError:
                pass
            pdt = value_parsing.read_text(syspath / "device/type", "0")
            if pdt != "0":
                dev.peripheral = "scsi-type-" + pdt
        # Cheap topology and ownership inputs are re-read on every gate.
        swaps = value_parsing.read_text("/proc/swaps", "UNREADABLE")
        if swaps == "UNREADABLE":
            admission.record_usage_evidence(dev, "swap-unavailable", "unknown", "Cannot inspect swap state")
        targets = {path} | {os.path.realpath(c.path) for c in dev.children}
        target_ids = {major_minor} | {c.major_minor for c in dev.children}
        for line in swaps.splitlines()[1:]:
            fields = line.split()
            if not fields:
                continue
            swap_path = re.sub(r"\\([0-7]{3})", lambda match: chr(int(match.group(1), 8)), fields[0])
            if os.path.realpath(swap_path) in targets:
                admission.record_usage_evidence(dev, "active-swap", "active", "Target or child is active swap", endpoint=swap_path, role="swap")
                continue
            try:
                swap_stat = os.stat(swap_path)
                number = swap_stat.st_rdev if stat.S_ISBLK(swap_stat.st_mode) else swap_stat.st_dev
                if "%s:%s" % (os.major(number), os.minor(number)) in target_ids:
                    admission.record_usage_evidence(dev, "swap-backing", "active", "An active swap file/device is backed by this target", endpoint=swap_path, role="swap backing")
            except OSError:
                admission.record_usage_evidence(dev, "swap-backing-unknown", "unknown", "Cannot resolve an active swap backing device; ownership is uncertain")
        zfs_loaded = Path("/sys/module/zfs").exists()
        # Mountpoints alone miss other mount namespaces and multi-device filesystems.
        # Inspect every visible namespace, deduplicating the usual single namespace.
        namespace_seen = set()
        try:
            processes = list(Path("/proc").iterdir())
        except OSError:
            processes = []
            admission.record_usage_evidence(dev, "namespace-inventory", "unknown", "Cannot enumerate process mount namespaces")
        for process in processes:
            if not process.name.isdecimal():
                continue
            try:
                ns = (process / "ns/mnt").stat()
                nsid = (ns.st_dev, ns.st_ino)
                if nsid in namespace_seen:
                    continue
                mountinfo = (process / "mountinfo").read_text()
                namespace_seen.add(nsid)
            except FileNotFoundError:
                continue  # Process exited during this read-only survey.
            except (OSError, UnicodeError):
                admission.record_usage_evidence(dev, "namespace-unavailable", "unknown", "Cannot inspect a visible process mount namespace")
                continue
            for line in mountinfo.splitlines():
                fields = line.split()
                if len(fields) < 6 or "-" not in fields:
                    admission.record_usage_evidence(dev, "namespace-malformed", "unknown", "A mount namespace returned malformed mount information")
                elif fields[2] in target_ids:
                    admission.record_usage_evidence(dev, "namespace-mounted", "active", "Target or child is mounted in process namespace " + process.name, endpoint=fields[4], role="root mount in visible namespace" if fields[4] == "/" else "boot mount in visible namespace" if fields[4] in ("/boot", "/boot/efi") else "")
        btrfs = Path("/sys/fs/btrfs")
        if btrfs.exists():
            try:
                for filesystem in btrfs.iterdir():
                    members = filesystem / "devices"
                    if not members.exists():
                        continue
                    for member in members.iterdir():
                        member_id = value_parsing.read_text(member / "dev")
                        if not member_id:
                            admission.record_usage_evidence(dev, "btrfs-backing-unknown", "unknown", "Cannot resolve an active Btrfs member")
                        elif member_id in target_ids:
                            admission.record_usage_evidence(dev, "btrfs-member", "active", "Target or child is a mounted Btrfs filesystem member")
            except OSError:
                admission.record_usage_evidence(dev, "btrfs-unavailable", "unknown", "Cannot audit mounted Btrfs member state")
        # Observe current signatures without blkid's cache. Existing members and
        # encryption containers restrict writes; they do not prohibit useful reads.
        member_types = {"btrfs", "zfs_member", "lvm1_member", "lvm2_member", "bcache",
                        "bcachefs", "ceph_bluestore", "drbd", "vdo", "vmfs", "vmfs_volume_member",
                        "mpath_member", "crypto_luks"}
        dev.signature_probe_complete = bool(self.runner.available("wipefs"))
        if not dev.signature_probe_complete:
            dev.admission_findings.append(models.AdmissionFinding("H-SIGNATURE-PROBE", "existing-layout",
                "wipefs unavailable; current storage membership cannot be audited", operation_catalog.MUTATING_OPERATIONS, False))
        else:
            for candidate in signature_paths:
                signature = self.runner.run(["wipefs", "--no-act", "--json", candidate], timeout=30,
                                            display=verbose, announce=True)
                if signature.returncode or signature.interrupted or signature.timed_out:
                    dev.admission_findings.append(models.AdmissionFinding("H-SIGNATURE-PROBE", "existing-layout",
                        "Current signature probe failed: " + candidate, operation_catalog.MUTATING_OPERATIONS, False))
                    continue
                try:
                    records = command_output.parse_json(signature).get("signatures")
                    if not isinstance(records, list):
                        raise runtime_errors.CheckError("Signature result lacks a list")
                    for record in records:
                        if not isinstance(record, dict) or not isinstance(record.get("type"), str):
                            raise runtime_errors.CheckError("Malformed signature record")
                        kind = record["type"].lower()
                        dev.storage_signatures.append({"type": kind, "path": candidate, "source": "wipefs --no-act"})
                except runtime_errors.CheckError:
                    dev.admission_findings.append(models.AdmissionFinding("H-SIGNATURE-PROBE", "existing-layout",
                        "Current signatures are not machine-auditable: " + candidate, operation_catalog.MUTATING_OPERATIONS, False))
        for candidate in [item] + (item.get("children") or []):
            cached = str(candidate.get("fstype") or "").lower()
            if cached in member_types or cached in ("bitlocker", "bitlocker_volume") or cached.endswith("_raid_member"):
                dev.storage_signatures.append({"type": cached, "path": str(candidate.get("name") or path), "source": "lsblk"})
        if zfs_loaded and any(record["type"] == "zfs_member" for record in dev.storage_signatures):
            if not self.runner.available("zpool"):
                admission.record_usage_evidence(dev, "zfs-unavailable", "unknown", "This target has a ZFS member signature and ZFS is loaded; zpool is unavailable to establish whether it is active")
            else:
                active = self.runner.run(["zpool", "status", "-P", "-L"], timeout=30, display=False, announce=True)
                try:
                    if active.interrupted or active.timed_out or active.truncated or active.returncode != 0:
                        raise runtime_errors.CheckError("Current ZFS pool membership could not be established")
                    if active.stderr.strip() and active.stderr.strip().lower() != "no pools available":
                        raise runtime_errors.CheckError("ZFS pool inventory reported an unresolved diagnostic")
                    if not active.stdout.strip() and "no pools available" not in active.stderr.lower():
                        raise runtime_errors.CheckError("ZFS pool inventory is empty without a verified no-pools result")
                    for member_path in re.findall(r"(?m)^\s*(/\S+)\s+", active.stdout):
                        value = os.stat(member_path)
                        if not stat.S_ISBLK(value.st_mode):
                            continue
                        identifier = "%s:%s" % (os.major(value.st_rdev), os.minor(value.st_rdev))
                        if identifier in target_ids:
                            admission.record_usage_evidence(dev, "zfs-active", "active", "Target or child is an active ZFS pool member")
                except (runtime_errors.CheckError, OSError) as exc:
                    admission.record_usage_evidence(dev, "zfs-inactive-unknown", "unknown", "Cannot prove this ZFS member inactive: " + str(exc))
        if dev.transport in ("fc", "iscsi", "fcoe") or "virtual" in sys_path or "multipath" in sys_path:
            admission.record_usage_evidence(dev, "shared-topology", "unknown", "Shared/virtual/fabric topology requires a dedicated external ownership procedure")
        dev.usage_checked = not any(item.state == "unknown" for item in dev.usage_evidence)
        dev.signature_probe_complete = dev.signature_probe_complete and not any(
            item.code == "H-SIGNATURE-PROBE" for item in dev.admission_findings)
        self._enrich(dev, verbose)
        admission.normalize_admission_findings(dev)
        self.claim(dev, stable=True)
        for other in nodes:
            if other.get("type") != "disk" or other.get("maj:min") == major_minor:
                continue
            other_wwn = str(other.get("wwn") or "").strip()
            same = bool(dev.wwn and (disk_health.normalized_wwn(other_wwn) or other_wwn) == (disk_health.normalized_wwn(dev.wwn) or dev.wwn))
            other_model = str(other.get("model") or "").strip()
            same_model = (other_model == dev.model or
                          disk_health.ata_inquiry_model(other_model, dev.model, dev.protocol))
            same = same or bool(dev.serial and dev.model and str(other.get("serial") or "").strip() == dev.serial
                                and same_model)
            if dev.controller:
                other_mm = str(other.get("maj:min") or "")
                other_sys = Path(os.path.realpath("/sys/dev/block/" + other_mm))
                same_controller = Path(dev.controller).name in other_sys.parts
                if same or same_controller:
                    dev.reasons.append("Multiple namespaces/paths share the NVMe drive/controller; whole-controller ownership is unresolved")
            elif same:
                dev.aliases.append(str(other.get("name")))
        dev.reasons = list(dict.fromkeys(dev.reasons))
        if verbose:
            self.ui.say("Inventory: " + json.dumps(dataclasses.asdict(dev), ensure_ascii=True, sort_keys=True))
        return dev

    def nvme_selftest_support(self, device, announce=True):
        """Read native OACS when SMART JSON omitted the structured capability."""
        device.selftest_supported = None
        if not device.controller or not self.runner.available("nvme"):
            device.selftest_source = "Unknown: native NVMe controller mapping or nvme utility unavailable"
            admission_codes.add(device, "H-SELFTEST-CAPABILITY", "NVMe self-test capability is unknown; unsupported cannot be assumed")
            return
        result = self.runner.run(command_builders.nvme_identify_command(device, machine=True), timeout=45,
                                 display=False, announce=True)
        if result.interrupted or result.timed_out or result.returncode < 0:
            raise incomplete_diagnostic(result, "NVMe capability query did not finish; partial output is not valid evidence")
        try:
            if result.returncode != 0:
                raise runtime_errors.CheckError("Native NVMe Identify Controller failed with status %s" % result.returncode)
            if command_output.native_warning_lines(result):
                raise runtime_errors.CheckError("Native NVMe Identify Controller reported a warning: " + "; ".join(command_output.native_warning_lines(result)))
            identify = command_output.parse_json(result)
            device.selftest_supported = disk_health.nvme_selftest_capability(identify, device)
            device.selftest_source = "Native Identify Controller OACS=0x%04x, bit 4=%s" % (
                identify["oacs"], 1 if device.selftest_supported else 0)
            if announce:
                self.ui.say("NVMe device self-test: %s (%s)" %
                            ("supported" if device.selftest_supported else "not supported", device.selftest_source))
        except runtime_errors.CheckError as exc:
            device.selftest_source = "Unknown: " + str(exc)
            if isinstance(exc, runtime_errors.IdentityConflict):
                device.admission_findings.append(models.AdmissionFinding("H-CONTROLLER-IDENTITY", "identity",
                    str(exc), operation_catalog.ACTIVE_OPERATIONS))
            else:
                admission_codes.add(device, "H-SELFTEST-CAPABILITY", "NVMe self-test capability could not be established: " + str(exc))
            if announce:
                self.ui.say(device.selftest_source, "WARN")

    def _enrich(self, dev, verbose):
        dev.kernel_identity = {key: getattr(dev, key) for key in ("serial", "model", "vendor", "wwn")}
        with self.ui.native_purpose('Identity and health' if verbose else 'Identity recheck'):
            obj, issues = self.smart(dev, announce=verbose)
        dev.telemetry_limitations = list(self.last_smart_limitations)
        dev.scsi_log_pages = list(self.last_scsi_log_pages)
        dev.recovered_diagnostics = list(self.last_smart_recovered)
        dev.selftest_estimates = disk_health.reported_selftest_seconds(obj)
        integrity = {}
        if dev.sys_path:
            for name in ("format", "device_is_integrity_capable", "protection_interval_bytes",
                         "tag_size", "read_verify", "write_generate"):
                try:
                    integrity[name] = (Path(dev.sys_path) / "integrity" / name).read_text().strip()
                except FileNotFoundError:
                    pass  # Optional kernel attributes vary between versions.
                except OSError as exc:
                    dev.reasons.append("Cannot read exposed block-integrity metadata %s: %s" % (name, exc))
        dev.security = security_module.security_observation(obj)
        for issue in dev.security["issues"]:
            admission_codes.add(dev, "H-SECURITY-EVIDENCE", "Security configuration unresolved: " + issue)
        if dev.security.get("locked") is True:
            admission_codes.add(dev, "H-SECURITY-LOCKED", "Security configuration locked: payload access is unavailable; no automatic unlock or reset is permitted")
        dev.protection = disk_health.protection_observation(obj, integrity)
        dev.reasons.extend(dev.protection["issues"])
        dev.admission_findings.extend(self.last_smart_findings)
        if "native warning requires review" in issues:
            admission_codes.add(dev, "H-DIAGNOSTIC-WARNING", "Identity/health command reported a native warning; inspect the diagnostic before testing")
        for key in ("device", "smart_status", "user_capacity", "ata_smart_data", "ata_smart_attributes",
                    "nvme_smart_health_information_log", "scsi_error_counter_log"):
            if key in obj and not isinstance(obj[key], dict):
                dev.reasons.append("Malformed telemetry object: " + key)
                return
        disk_health.reconcile_native_identity(dev, obj)
        disk_health.reconcile_native_geometry(dev, obj)
        # SMART success is a required observation, not the absence of a failure bit.
        passed = obj.get("smart_status", {}).get("passed")
        if passed is not True and passed is not False:
            admission_codes.add(dev, "H-HEALTH-EVIDENCE", "Current health assessment is unavailable or malformed")
        attribute_table = obj.get("ata_smart_attributes", {}).get("table", [])
        if not isinstance(attribute_table, list):
            admission_codes.add(dev, "H-HEALTH-EVIDENCE", "Malformed ATA health-attribute table")
            return
        for entry in attribute_table:
            if not isinstance(entry, dict) or not isinstance(entry.get("raw"), dict):
                admission_codes.add(dev, "H-HEALTH-EVIDENCE", "Malformed ATA health attribute")
                return
            if value_parsing.exact_int(entry.get("id")) is None or value_parsing.exact_int(entry["raw"].get("value")) is None:
                admission_codes.add(dev, "H-HEALTH-EVIDENCE", "ATA health attribute lacks an exact numeric value")
                return
        for kind, counters in obj.get("scsi_error_counter_log", {}).items():
            if not isinstance(counters, dict):
                admission_codes.add(dev, "H-HEALTH-EVIDENCE", "Malformed SCSI error counters: " + str(kind))
                return
            if "total_uncorrected_errors" in counters and value_parsing.exact_int(counters["total_uncorrected_errors"]) is None:
                admission_codes.add(dev, "H-HEALTH-EVIDENCE", "Malformed SCSI uncorrected-error count")
                return
        for name in ("critical_warning", "media_errors", "num_err_log_entries", "percentage_used", "available_spare"):
            nv = obj.get("nvme_smart_health_information_log", {})
            if name in nv and value_parsing.exact_int(nv[name]) is None:
                admission_codes.add(dev, "H-HEALTH-EVIDENCE", "Malformed NVMe health counter: " + name)
                return
        if "scsi_grown_defect_list" in obj and value_parsing.exact_int(obj["scsi_grown_defect_list"]) is None:
            admission_codes.add(dev, "H-HEALTH-EVIDENCE", "Malformed grown-defect count")
            return
        dev.health = health_observation.decode_health(obj)
        if dev.health.get("invalid"):
            admission_codes.add(dev, "H-HEALTH-EVIDENCE", "Health telemetry contains malformed or unavailable numeric fields")
        if not obj:
            dev.reasons.append("Identity/health passthrough unavailable")
        if disk_health.thermal_only_health(dev.health):
            dev.admission_findings.append(models.AdmissionFinding("H-TEMPERATURE-CRITICAL", "temperature",
                disk_health.THERMAL_WARNING_NOTICE, operation_catalog.ACTIVE_OPERATIONS, False, False, "current NVMe health report"))
        elif obj.get("smart_status", {}).get("passed") is False or dev.health.get("critical_warning", 0):
            admission_codes.add(dev, "H-DEVICE-HEALTH", "Current health failure requires diagnosis before qualification")
        if "current attribute threshold failure" in issues:
            admission_codes.add(dev, "H-DEVICE-HEALTH", "Current SMART attribute threshold failure requires diagnosis before qualification")
        if dev.protocol == "ata":
            capabilities = obj.get("ata_smart_data", {}).get("capabilities", {})
            if isinstance(capabilities, dict):
                supported = capabilities.get("self_tests_supported")
                dev.selftest_supported = supported if isinstance(supported, bool) else None
        elif dev.protocol == "nvme":
            capabilities = obj.get("nvme_optional_admin_commands", {})
            supported = capabilities.get("self_test") if isinstance(capabilities, dict) else None
            if type(supported) is bool:
                dev.selftest_supported = supported
                dev.selftest_source = "SMART structured NVMe optional-admin self_test capability"
            else:
                self.nvme_selftest_support(dev, announce=verbose)
        elif dev.protocol == "scsi":
            witness = self.last_smart_query.get("activity_result") or obj.get("_disktest_scsi_sense")
            if isinstance(witness, dict) and isinstance(witness.get("summary"), str):
                dev.selftest_source = ("Empty SCSI self-test history; " if "scsi_self_test_0" not in obj else "Current SCSI state; ") + witness["summary"]
        dev.selftest_active = disk_health.selftest_state(obj, dev.protocol)[0]
        if dev.protocol not in ("ata", "scsi", "nvme"):
            dev.reasons.append("Command set is not established as native ATA/SCSI/NVMe")
        if (issues and any(x in issues for x in ("invalid invocation", "device open/identity failed", "a command failed"))
                and not any(finding.code == "H-DIAGNOSTIC-COMMAND" for finding in dev.admission_findings)):
            admission_codes.add(dev, "H-DIAGNOSTIC-COMMAND", "One or more health/identity commands failed; inspect before active qualification")
        admission.record_diagnostic_admission(dev, obj, issues, self.last_smart_query)

    def _check_idle_consumers(self, current, initial=None):
        owner_pid = os.getpid()
        def observe():
            try:
                return self.runner.local_io("Checking target process users through /proc",
                    lambda: storage_state.collect_target_state(current, owned_pids=(owner_pid,)), timeout=30.0)
            except runtime_errors.ReaderContention as exc:
                self.ui.record("Foreign reader observation: " + json.dumps(exc.stop_details, sort_keys=True) + "\n", "debug")
                raise
        def check():
            control_state._raise_if_session_stopped(self.runner)
            if self.ui.audit_failed:
                raise runtime_errors.CheckError("Audit delivery failed during ownership wait")
        def notice(status, cause, seconds):
            self.ui.record("Prelaunch ownership wait: " + json.dumps({"status": status, "seconds": seconds,
                "observed": cause.stop_details}, sort_keys=True) + "\n", "debug")
            if status == "waiting":
                self.ui.say("Target briefly in use. Waiting up to %.0fs at the idle boundary for fresh clear consumer observations." % seconds, "RECOVERY")
            elif status == "cleared":
                self.ui.say("Target is clear on two fresh complete ownership observations.", "RECOVERY")
        if initial is None:
            try:
                return observe()
            except runtime_errors.ReaderContention as exc:
                initial = exc
        if self.recovery.config.recovery == "stop":
            raise initial
        return self.reader_wait.resolve(initial, observe, notice, check)

    def require_idle_firmware(self, current):
        """Reject overlapping work using the same observation in every adapter."""
        running, _record, _status = disk_health.selftest_state(self.last_smart, current.protocol)
        if running is True:
            raise runtime_errors.TargetStateStop("consumer-conflict", "An autonomous self-test is active; no overlapping workload or removal is authorized")
        if running is None and current.selftest_supported is not False:
            raise runtime_errors.TargetStateStop("observer-unavailable", "Autonomous self-test activity cannot be established; no overlapping workload is authorized")

    def revalidate(self, expected):
        with self.ui.inspection():
            return self._revalidate(expected)

    def _revalidate(self, expected):
        current = self.discover(expected.path, verbose=False)
        if current.identity() != expected.identity() or current.ata_model_binding != expected.ata_model_binding:
            raise runtime_errors.IdentityConflict("Target identity, geometry, instance or controller changed; binding invalidated")
        for attribute in ("firmware", "protocol", "transport", "peripheral", "sg"):
            if getattr(current, attribute) != getattr(expected, attribute):
                raise runtime_errors.IdentityConflict("Target %s changed; the approved procedure is no longer valid" % attribute)
        if (type(current.selftest_supported) is bool and type(expected.selftest_supported) is bool
                and current.selftest_supported != expected.selftest_supported):
            raise runtime_errors.CheckError("Target selftest_supported changed between known capability observations; review the contradictory evidence before continuing")
        self.require_idle_firmware(current)
        restrictions = [f for f in admission.admission_findings(current)
                        if f.hard and set(operation_catalog.ACTIVE_OPERATIONS) <= set(f.operations)]
        busy = current.mounts + current.holders
        busy += ["multipath alias " + x for x in current.aliases]
        for child in current.children:
            busy += child.mounts + child.holders
        if not busy and restrictions and all(f.code == "H-DIAGNOSTIC-WARNING" for f in restrictions):
            # Refuse before opening any further observer. The refusal is not
            # evidence that a different process owns the disk.
            raise runtime_errors.HealthObservationStop(current, restrictions[0].message)
        if busy or restrictions:
            raise runtime_errors.TargetStateStop("consumer-conflict",
                "Target is not exclusively eligible: " + "; ".join(busy + [f.message for f in restrictions]))
        paths = list(dict.fromkeys([current.path] + [c.path for c in current.children] +
                                  [path for path in (current.sg, current.controller) if path]))
        if not self.runner.available("fuser"):
            self._check_idle_consumers(current)
        else:
            # A native fuser hit does not identify descriptor access or
            # ownership. At an idle boundary use the complete proc observer
            # and the shared bounded wait. Synthetic legacy providers retain
            # their finite mocked fuser result path.
            for attempt in range(3):
                result = self.runner.run(["fuser"] + paths, timeout=15, display=False, announce=True)
                if result.returncode not in (0, 1) or result.interrupted or result.timed_out or result.truncated:
                    raise runtime_errors.TargetStateStop("observer-unavailable", "Process-user check failed")
                if result.returncode == 1 and result.stderr.strip():
                    raise runtime_errors.TargetStateStop("observer-unavailable", "Process-user check reported diagnostic errors")
                users = {int(x) for x in re.findall(r"\b\d+\b", result.stdout)}
                if result.returncode == 0 and not users:
                    raise runtime_errors.TargetStateStop("observer-unavailable", "Process-user check found use without an auditable PID")
                foreign = users - {os.getpid()}
                if not foreign:
                    break
                if not self.runner.simulated:
                    # No workload is running yet. An initially unclassified
                    # fuser hit is only a prompt to re-observe. A presently
                    # visible writer/management consumer is still a hard stop.
                    conflict = runtime_errors.ReaderContention("Process-user check observed a foreign opener before workload",
                        {"pids": sorted(foreign), "settled_boundary_only": True})
                    self._check_idle_consumers(current, conflict)
                    break
                if attempt == 2:
                    raise runtime_errors.TargetStateStop("consumer-conflict", "Other processes hold target: " + ", ".join(str(x) for x in sorted(foreign)))
                self.ui.say("Target is briefly open by PID %s; waiting 0.25s before rechecking (%s/2)" %
                            (", ".join(str(x) for x in sorted(foreign)), attempt + 1), "RECOVERY")
                if not self.runner.simulated:
                    time.sleep(0.25)
        if not self.runner.simulated:
            # A momentary kernel exclusive claim catches uses such as detached mounts.
            # Do not retain it: native tools may need their own O_EXCL open.
            def exclusive_probe():
                exclusive = os.open(current.path, os.O_RDONLY | os.O_EXCL | os.O_NONBLOCK | getattr(os, "O_CLOEXEC", 0))
                try:
                    opened = os.fstat(exclusive)
                    actual = "%s:%s" % (os.major(opened.st_rdev), os.minor(opened.st_rdev))
                    if not stat.S_ISBLK(opened.st_mode) or actual != current.major_minor:
                        raise runtime_errors.IdentityConflict("Exclusive-open target binding changed")
                    return {"major_minor": actual}
                finally:
                    os.close(exclusive)
            try:
                self.runner.local_io("Checking kernel exclusive use", exclusive_probe, timeout=30.0)
            except OSError as exc:
                raise runtime_errors.TargetStateStop("observer-unavailable", "Kernel exclusive-use probe failed: %s" % exc)
        return current
