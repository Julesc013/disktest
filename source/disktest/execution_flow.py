"""Operation coordinator, live target authority, stage execution and settlement."""
import contextlib
import copy
import errno
import fcntl
import dataclasses
import datetime
import hashlib
import json
import math
import os
import re
import shlex
import stat
import sys
import time
from pathlib import Path

from . import admission
from . import command_builders
from . import command_contracts
from . import completion_checks
from . import command_output
from . import constants
from . import control_state
from . import disk_health
from . import recording
from . import health_observation
from . import dispatch
from . import incidents
from . import evidence_ledger
from . import linux_discovery
from . import log_backing
from . import models
from . import operation_catalog
from . import operator_review
from . import ownership_locks
from . import capabilities
from . import pending_work, completion_actions
from . import plan_model
from . import policy_rules
from . import read_recovery
from . import recovery_control
from . import reporting
from . import result_model
from . import runtime_errors
from . import settings as settings_module
from . import storage_state
from . import surface_recovery, surface_session, surface_work
from . import value_parsing
from . import usage as usage_module


class Execution:
    def __init__(self, device, config, runner, probe, ui=None):
        self.device, self.config, self.runner, self.probe = device, config, runner, probe
        self.base_config = config
        self.ui = ui or runner.ui
        self.revision = 0
        self.amendment = None
        self._stage_attempts = set()
        self._observation_admitted = False
        self._post_only = False
        self._stopped_command = None
        self._rejection_facts = None
        self._diagnostic_scope = None
        self._removal_flushed = False
        self._investigated_windows = set()
        self._stage_terminals = set()
        self._operator_skipped_surface = False
        self._pending_io = None
        self.policy = plan_model.derive_policy(device, config)
        procedure = plan_model.approved_procedure(config)
        self.plan = procedure.selected() if procedure else plan_model.build_plan(device, config, self.policy)
        self._reviewed_layout = usage_module.layout_binding(device)
        self._plans_mutation = any(step.mutation for step in self.plan)
        self.outcome = result_model.Outcome(limitations=list(dict.fromkeys(list(self.policy.limitations) + list(getattr(self.policy, "acceptance_gaps", [])))),
                               diagnostic_notes=list(getattr(device, "recovered_diagnostics", [])) + capabilities.backend_notes(config) + list(getattr(self.policy, "notes", [])))
        if device.scsi_log_pages and device.health.get("scsi_grown_defect_not_requested"):
            self.outcome.optional_gaps.append("Grown-defect count was not requested by the selective SCSI SSD route; no zero count is inferred")
        self.evidence = evidence_ledger.EvidenceLedger(self.outcome, device.size, runner=runner)
        self.baseline = copy.deepcopy(device.health)
        query = getattr(probe, "last_smart_query", {})
        diagnostic_baseline = device.diagnostic_health or (query.get("attempts", []) if isinstance(query, dict) else [])
        for record in config.exceptions:
            if isinstance(record, dict) and record.get("code") == operation_catalog.DIAGNOSTIC_EXCEPTION:
                diagnostic_baseline = record.get("diagnostic_health", [])
                break
        self.diagnostic_baselines = {admission.diagnostic_health_key(attempt): copy.deepcopy(attempt["health"])
            for attempt in diagnostic_baseline
            if isinstance(attempt, dict) and isinstance(attempt.get("health"), dict)}
        self._thermal_episode = None
        self.baseline_obj = getattr(probe, "last_smart", {})
        # Preserve the actual discovery command, not whatever later health
        # query happens to overwrite Probe.last_smart_result.
        self._discovery_source = getattr(probe, "last_smart_result", None)
        self.fds = []
        self.pinned = {}
        self.partition = None
        self._topology_pending = False
        self.lock = None
        self.started = time.monotonic()
        self.started_utc = evidence_ledger.EvidenceLedger.timestamp()
        self.kernel_since = datetime.datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S")
        self.kernel_context = {}
        self.kernel_epoch = self.device.identity()
        self.reviewed_classification = plan_model.classification_binding(self.device)
        self.kernel_seen = set()
        self._kernel_observation = None
        self._kernel_boundary_observation = None
        self.optional_unavailable = {}
        self.recovery = recovery_control.recovery_controller(runner, config)
        self.fault_budget = incidents.Budget(config)
        self._incident_display = (None, None, "")
        self._incident_origins = set()
        self._retained_reads = {}
        self._previous_status_context = getattr(runner, "status_context", None)
        runner.status_context = self.status_context
        self.outcome.recovery_events = self.recovery.events
        self.active_step = None
        self._stage_sources = []
        self._stage_proof = None
        self._sample_read_rate = 0
        self._finish_first_compare = False
        self.recovery_journal = None
        self._recovery_notice = ""
        self.finalization = runtime_errors.FinalizationReport()
        self.required_steps = set(procedure.requirements if procedure else plan_model.plan_requirements(device, config, self.policy))
        self.runner.interactive = self.ui.interactive_control_available()
        self._previous_tick_due = getattr(self.runner, "tick_due", None)
        self._previous_observer_ports = (self.runner.resume_check, self.runner.tick_check,
                                         getattr(self.runner, "reader_clear_check", None))
        self.runner.resume_check = self.resume_guard
        self.runner.tick_check = self.watch_target
        self.runner.reader_clear_check = self.clear_readers
        self.reader_wait = getattr(probe, "reader_wait", None) or storage_state.ReaderWaitBudget()
        self.runner.tick_due = (self.watch_target, self.watch_due)
        self.runner.stall_seconds = config.stall_seconds
        self.runner.target_label = "%s | %s | %s" % (device.path, device.model, device.serial)
        if hasattr(self.runner, "set_target_context"):
            self.runner.set_target_context(device)
        self.evidence.bind(runner, getattr(runner, "target_context", None))
        self._last_watch = 0.0
        self._owner_pid = os.getpid()
        self._cooling = False
        self._cooldown_used = 0.0
        self._temperature_stopped = False
        self._firmware_thermal_finding = None
        self.record_thermal_health(device.health)
        self._live_temperatures = []
        self.observe_temperatures([device.health.get("temperature")])
        self.read_backend_fallback = False
        self._hwmon_paths = []
        if config.max_temperature != 0 and not runner.simulated and device.sys_path:
            for parent in (Path(device.sys_path), Path(device.sys_path) / "device"):
                self._hwmon_paths += list(parent.glob("hwmon/hwmon*/temp1_input"))
        limit, reason = disk_health.temperature_limit(device, config)
        self._temperature_ceiling = limit
        if limit is None and config.max_temperature != 0:
            self.outcome.optional_gaps.append("Temperature guard: " + reason + "; no continuous thermal protection is claimed")
        elif limit is not None and not runner.simulated and not self._hwmon_paths:
            self.outcome.optional_gaps.append("Temperature checked at operation boundaries; no mapped non-conflicting live sensor is exposed for continuous monitoring")

    def finding(self, category, summary, state="unresolved", resolution="", evidence=None):
        item = self.evidence.finding(category, summary, state, resolution, evidence,
            step=self.active_step.key if self.active_step else "setup",
            requirement=self.active_step.key if self.active_step and self.active_step.required else "")
        return item

    def recovery_observe(self, route, callback):
        if isinstance(self.probe, linux_discovery.Probe):
            with self.probe.recovery_observation(route):
                return callback()
        # Synthetic fixture probes may supply already captured objects without
        # issuing commands. They still obey mode, consent and the route deadline.
        with self.recovery.context(route):
            return callback()

    def resolve_finding(self, finding, resolution, evidence=None, state="resolved"):
        """Close one observed issue with specific evidence; never erase its event."""
        if finding.get("category") in ("temperature", "firmware-temperature", "existing-operation"):
            source = getattr(self.probe, "last_smart_result", None)
            if source is None:
                raise runtime_errors.CheckError("Current-state closure has no captured matching observation")
            evidence = dict(command_contracts.command_evidence(source), **(evidence or {}))
            sense = getattr(self.probe, "last_sense_result", None)
            if sense is not None and sense.provenance is not None:
                evidence["sense_observation_id"] = sense.provenance.command_id
                extra = getattr(self.probe, "last_activity_sources", ())
                if extra:
                    evidence["activity_ids"] = [item.provenance.command_id for item in extra]
        self.evidence.resolve(finding, resolution, evidence, state)

    def open_findings(self):
        return self.evidence.open_findings()

    def range_scope(self, endpoint=None):
        parent = self.target()
        endpoint = endpoint or parent
        if endpoint == parent or self.runner.simulated and endpoint == self.device.path:
            return {"endpoint": endpoint, "parent_endpoint": parent, "base_offset": 0, "extent": self.device.size}
        if self.partition is None or endpoint != self.part_target():
            raise runtime_errors.CheckError("Completion endpoint has no current verified parent or child binding")
        return {"endpoint": endpoint, "parent_endpoint": parent,
                "base_offset": self.partition.start, "extent": self.partition.size}

    def record_range(self, kind, start, length, source, target=None, dependencies=()):
        scope = self.range_scope(target)
        step = self.active_step.key if self.active_step else "direct-operation"
        progress_kind = {"read": "read", "zero": "persist", "compare": "compare"}.get(step)
        prior = self.evidence.verified_prefix(step, kind) if progress_kind == kind else None
        result = self.evidence.record_range(kind, start, length, source=source,
            step=step, scope=scope, dependencies=dependencies)
        pending = self._pending_io
        if isinstance(pending, surface_recovery.SurfaceExtent):
            # Count neither a successful write without persistence nor the
            # read half of a comparison as proof of a settled transfer.
            required = {"zero": "persist", "sample": "persist", "read": "read", "compare": "compare"}
            if (kind == required[pending.mode] and scope["endpoint"] == pending.endpoint
                    and start == scope["base_offset"] + pending.offset and length == pending.length):
                self._pending_io = None
        if prior is not None and self.evidence.verified_prefix(step, kind) > prior:
            self.reader_wait.credit_progress()
        return result

    def operation_proof(self, key, predicate, details=None, sources=()):
        self._stage_proof = {"key": key, "predicate": predicate, "details": copy.deepcopy(details or {}), "sources": list(sources)}

    def complete_stage(self, step, limited, started):
        proof = self._stage_proof
        if proof is None or proof["key"] != step.key:
            raise runtime_errors.CheckError("Operation returned without its validated completion predicate: " + step.key)
        sources = self._stage_sources + proof["sources"]
        unique = []
        for source in sources:
            if not any(item is source for item in unique):
                unique.append(source)
        receipt = self.evidence.record_stage(step.key, proof["predicate"], unique, proof["details"], limited, started,
                                             temperature_policy=disk_health.temperature_policy(self.device, self.config))
        self._pending_io = None
        return receipt

    def smart_source(self, obj):
        try:
            metadata = obj.get("_disktest_observation") if isinstance(obj, dict) else None
            identifier = metadata.get("command_id") if isinstance(metadata, dict) else None
            result = self.runner.terminal_source(identifier)
            discovery = obj is self.baseline_obj and result is self._discovery_source
            if not discovery and result is not getattr(self.probe, "last_smart_result", None):
                raise runtime_errors.CheckError("Health capture is stale for this operation")
            record = self.runner.terminal_observation(result)
            if (not record["complete"] or record["actor_state"] != "terminated" or record["cleanup_causes"] or
                    Path(result.argv[0]).name != "smartctl" or "--json=o" not in result.argv or
                    result.argv[-1] != self.device.path):
                raise runtime_errors.CheckError("Health assessment requires complete matching native SMART evidence")
            observed = disk_health.smart_response(result)
            claimed = {key: value for key, value in obj.items() if not key.startswith("_disktest_")}
            if json.dumps(observed, sort_keys=True, allow_nan=False) != json.dumps(claimed, sort_keys=True, allow_nan=False):
                raise runtime_errors.CheckError("Health values differ from the retained SMART response")
            disk_health.validate_smart_binding(self.device, observed, reviewed=True)
            try:
                self.evidence.source(result, successful=False)
            except runtime_errors.CheckError:
                if not discovery:
                    raise
                # Discovery initially binds the Linux representation; the
                # validated native identity can establish later attribution.
                self.runner.confirm_discovery_observation(result, self.device)
                self.evidence.source(result, successful=False)
            return result
        except (runtime_errors.CheckError, ValueError, TypeError) as exc:
            if self.policy.profile == "inventory":
                self._smart_source_problem = str(exc)
                return None
            raise runtime_errors.CheckError("Health completion has no matching retained command observation: " + str(exc)) from exc

    def record_thermal_health(self, health, final=False, complete=True):
        """Preserve a firmware thermal event and close only on fresh clear proof.

        Numeric guard interruptions remain latched independently. A cool
        aggregate sensor cannot clear a firmware critical flag, and an omitted
        final flag is not interpreted as zero.
        """
        note = health.get("temperature_note")
        if note and note not in self.outcome.optional_gaps:
            self.outcome.optional_gaps.append(note)
        if self.config.max_temperature == 0:
            self.record_bench_warning(health)
            return
        if disk_health.thermal_warning(health):
            self.outcome.thermal_fault = True
            if disk_health.thermal_only_health(health):
                if (self._firmware_thermal_finding is None or
                        self._firmware_thermal_finding.get("state") == "resolved"):
                    self._firmware_thermal_finding = self.finding("firmware-temperature", disk_health.THERMAL_WARNING_NOTICE,
                        evidence={"critical_warning": 2, "notice": disk_health.THERMAL_WARNING_NOTICE,
                                  "safeguard_enabled": self.config.max_temperature != 0})
                    self.evidence.warn(self._firmware_thermal_finding, disk_health.THERMAL_WARNING_NOTICE)
            return
        finding = self._firmware_thermal_finding
        if (final and complete and finding is not None and finding.get("state") != "resolved"
                and type(health.get("critical_warning")) is int and health["critical_warning"] == 0
                and health.get("passed") is True and not health.get("invalid")):
            self.resolve_finding(finding,
                "Fresh identity-bound final health reports critical_warning=0 and overall health passed; the earlier thermal-only event remains recorded",
                {"critical_warning": 0, "passed": True, "notice": disk_health.THERMAL_WARNING_NOTICE})
            self.outcome.thermal_fault = self._temperature_stopped
        elif final and finding is not None and finding.get("state") != "resolved":
            self.outcome.thermal_fault = True

    def record_bench_warning(self, health):
        warning, limit, origin = disk_health.bench_temperature(health, self.device.media)
        value = health.get("temperature")
        if type(value) not in (int, float) or not math.isfinite(value):
            value = None
        episode = self._thermal_episode
        if episode is not None and episode["origin"] == "firmware" and (
                type(health.get("critical_warning")) is not int or health["critical_warning"] != 0):
            if not disk_health.thermal_only_health(health):
                return  # Missing, malformed or mixed status cannot establish clearance.
        if episode is not None and (not warning or (origin, limit) != (episode["origin"], episode["limit"])):
            if episode["origin"] != "firmware" and value is None:
                return
            episode["active"] = False
            episode["cleared_at"] = self.outcome.temperature_samples
            self.ui.event("temperature.cleared", dict(episode), "debug")
            self._thermal_episode = episode = None
        if not warning:
            return
        if episode is None:
            episode = {"origin": origin, "limit": limit, "first": value, "peak": value, "latest": value,
                       "active": True, "guard": "off", "started_at": self.outcome.temperature_samples}
            self.outcome.temperature_events.append(episode)
            self._thermal_episode = episode
            if warning not in self.outcome.warnings:
                self.outcome.warnings.append(warning)
            self.ui.say(str(warning) + ". Safeguards off. Continuing approved work.", "WARN")
            self.ui.event("temperature.warning", dict(episode), "debug")
        if value is not None:
            episode["latest"] = value
            if episode["peak"] is None or value > episode["peak"]:
                episode["peak"] = value

    def observe_temperatures(self, values):
        for value in values:
            if type(value) in (int, float) and math.isfinite(value):
                self.outcome.temperature_samples += 1
                previous = self.outcome.peak_temperature
                self.outcome.peak_temperature = value if previous is None else max(previous, value)

    def _observe_live_target(self):
        owner_pid, owned_pgid = self._owner_pid, self.runner.active_pgid
        def observe():
            options = {"sensor_paths": self._hwmon_paths if self.config.max_temperature != 0 else ()}
            if self.partition is not None and not self._topology_pending:
                options["expected_child"] = self.partition
            return storage_state.collect_target_state(self.device, self.pinned, (owner_pid,), owned_pgid, **options)
        contention = None
        try:
            state = self.runner.local_io("Rechecking target identity and consumers", observe,
                                         timeout=30.0, allow_active=True)
        except runtime_errors.ReaderContention as exc:
            contention = exc
            state = {"temperatures": exc.stop_details.get("temperatures", [])}
            self.ui.record("Foreign reader observation: " + json.dumps(exc.stop_details, sort_keys=True) + "\n", "debug")
        except (runtime_errors.TargetStateStop, runtime_errors.SupervisionError, runtime_errors.Cancelled):
            raise
        except (runtime_errors.CheckError, OSError, UnicodeError) as exc:
            raise runtime_errors.TargetStateStop("observer-unavailable", str(exc),
                                  {"exception_type": type(exc).__name__}) from exc
        self._live_temperatures = state["temperatures"]
        self.observe_temperatures(state["temperatures"])
        limit, _ = disk_health.temperature_limit(self.device, self.config)
        if limit is not None and self._temperature_ceiling is not None:
            limit = min(limit, self._temperature_ceiling)
        if not self._cooling and limit is not None and any(value >= limit for value in state["temperatures"]):
            self.outcome.thermal_fault = True
            self._temperature_stopped = True
            raise runtime_errors.TargetStateStop("thermal-stop", "Live temperature %.1fC reached the %.1fC workshop stop threshold" %
                             (max(state["temperatures"]), limit),
                             {"temperature_celsius": max(state["temperatures"]), "limit_celsius": limit})
        if contention is not None:
            raise contention
        self.ui.record("Target observation: " + json.dumps(state, sort_keys=True) + "\n", "debug")
        return state

    def clear_readers(self, initial):
        """Required ownership rechecks, with no native dispatch or retry.

        Runner calls this only at a settled or observed suspended boundary.
        A foreign descriptor is never exempted. Hard evidence from any new
        snapshot ends recovery, and an operator stop takes priority.
        """
        if self.config.recovery == "stop":
            raise initial
        def notice(status, cause, seconds):
            self.ui.record("Reader ownership wait: " + json.dumps({"status": status, "seconds": seconds,
                "observed": cause.stop_details}, sort_keys=True) + "\n", "debug")
            if status == "waiting":
                self.ui.say("Transient target consumer observation (PID %s). Holding new workload and waiting up to %.0fs for two clear ownership checks." %
                            (cause.stop_details.get("pid"), seconds), "RECOVERY")
            elif status == "cleared":
                self.ui.say("Target consumer cleared; fresh identity, ownership and live safety checks passed. Continuing the existing approved operation.", "RECOVERY")
        def check():
            control_state._raise_if_session_stopped(self.runner)
            if self.ui.audit_failed:
                raise runtime_errors.CheckError("Audit delivery failed during ownership wait")
        state = self.reader_wait.resolve(initial, self._observe_live_target, notice, check,
                                         settled=self.runner.active is None or self.runner.state == "completed")
        self._last_watch = time.monotonic()
        return state

    def watch_due(self, now):
        """Preserve one deadline across short commands, pauses and forced observations."""
        return not self.runner.simulated and self.device.peripheral != "generic" and (
            now - (self._last_watch or self.started) >= self.config.watch_seconds)

    def watch_target(self, force=False):
        """Check exact live target, all foreign descriptors and thermal state."""
        if self.runner.simulated or self.device.peripheral == "generic":
            return
        now = time.monotonic()
        if not force and self._last_watch and not self.watch_due(now):
            return
        try:
            self._observe_live_target()
        except runtime_errors.ReaderContention as exc:
            if self.runner.active is not None:
                raise  # Native supervisor owns suspension/settlement.
            self.clear_readers(exc)
        self._last_watch = time.monotonic()

    def resume_guard(self):
        """Resume only after a fresh complete observation of the target."""
        try:
            self.watch_target(force=True)
        except runtime_errors.ReaderContention as exc:
            if self.runner.state not in ("paused", "completed"):
                raise
            self.clear_readers(exc)

    def pin(self, path, expected_major, write=False):
        if self.runner.simulated:
            return path
        if path in self.pinned:
            return self.pinned[path]
        flags = (os.O_RDWR if write else os.O_RDONLY) | os.O_NONBLOCK | getattr(os, "O_CLOEXEC", 0)
        def open_verified():
            fd = os.open(path, flags)
            try:
                info = os.fstat(fd)
                major = "%s:%s" % (os.major(info.st_rdev), os.minor(info.st_rdev))
                if not stat.S_ISBLK(info.st_mode) or major != expected_major:
                    raise runtime_errors.IdentityConflict("Opened target is not the verified block device")
                return {"major_minor": major}, (fd,)
            except BaseException:
                os.close(fd)
                raise
        metadata, descriptors = self.runner.local_io("Opening the verified target", open_verified,
                                                      timeout=30.0, descriptor_count=1)
        fd = descriptors[0]
        self.fds.append(fd)
        self.runner.pass_fds.append(fd)
        name = "/proc/self/fd/%s" % fd
        self.pinned[path] = name
        role = ("parent" if path == self.device.path else
                "scratch" if self.partition and self.partition.path == path else "existing")
        self.ui.event("target.pin", {"endpoint": name, "path": path, "role": role,
                      "major_minor": metadata["major_minor"]}, "debug")
        self.ui.say("Pinned descriptor %s -> %s (%s). Native tools reopen this descriptor path; immediate identity checks remain required." %
                    (name, path, metadata["major_minor"]))
        return name

    def target(self):
        return self.pin(self.device.path, self.device.major_minor,
                        any(step.mutation for step in self.plan))

    def part_target(self):
        if self.partition is None or self._topology_pending:
            raise runtime_errors.CheckError("No verified test partition outside an incomplete topology transition")
        return self.pin(self.partition.path, self.partition.major_minor, True)

    def initial_health_refusal(self, error, obj):
        """Keep a bound preflight dispute separate from the last workload command."""
        if (self.active_step is not None or self._stage_attempts or not obj or not self.baseline_obj
                or getattr(self.probe, "last_smart_result", None) is self._discovery_source):
            return
        source = self.smart_source(obj)
        intake = self.smart_source(self.baseline_obj)
        if source is not None and intake is not None:
            self.finding("health-admission", str(error), evidence={
                "intake_command_id": intake.provenance.command_id,
                "provenance": dataclasses.asdict(source.provenance)})
            self._stopped_command = source

    def gate(self):
        if self._topology_pending:
            raise runtime_errors.CheckError("Scratch topology transition is incomplete; no next workload is authorized")
        log_backing.checkpoint_log(self.ui, self.device, self.runner)
        if self.base_config.approved_plan_digest:
            plan_model.validate_approved_plan(self.device, self.base_config, self.policy, self.plan)
        self.ui.record("Revalidating target identity/geometry/current use before operation\n", "debug", minimum="debug")
        current = self.revalidate()
        if (self._plans_mutation and not self.outcome.mutation_attempted and
                usage_module.layout_binding(current) != self._reviewed_layout):
            raise runtime_errors.ReviewRequired(
                "Detected partition/signature layout changed since review; no mutation is authorized until a new target review")
        storage_state.validate_scratch_binding(self.partition, current.children)
        if (any(record.get("code") == operation_catalog.DIAGNOSTIC_EXCEPTION for record in self.base_config.exceptions
                if isinstance(record, dict)) and current.diagnostic_gap != self.device.diagnostic_gap):
            raise runtime_errors.ReviewRequired("Diagnostic evidence changed; review a new scoped exception and plan before further work")
        self.outcome.diagnostic_notes += [note for note in getattr(current, "recovered_diagnostics", [])
                                         if note not in self.outcome.diagnostic_notes]
        admission.expect_identity(current, self.config)
        # A refusal to continue must keep any bound rejection that caused it.
        try:
            self.check_health_delta(current.health)
        except runtime_errors.ReviewRequired as error:
            obj = getattr(self.probe, "last_smart", {})
            if obj and current.health == health_observation.decode_health(obj):
                self.initial_health_refusal(error, obj)
            raise
        key = self.active_step.key if self.active_step else ""
        reasons = plan_model.operation_gate_reasons(current, self.base_config, key)
        if reasons:
            error = runtime_errors.ReviewRequired("Operation held: " + "; ".join(str(item) for item in reasons))
            if not key and any(f.code == "H-DIAGNOSTIC-WARNING" for f in admission.admission_findings(current)):
                self.initial_health_refusal(error, getattr(self.probe, "last_smart", {}))
            raise error
        new_gaps = [note for note in current.telemetry_limitations if note not in self.device.telemetry_limitations]
        if new_gaps and ((self.active_step is not None and self.active_step.mutation) or
                         (self.active_step is None and any(step.mutation for step in self.plan))):
            raise runtime_errors.ReviewRequired("New required telemetry limitation needs a revised mutation plan: " + "; ".join(new_gaps))
        for note in current.telemetry_limitations:
            if note not in self.outcome.limitations:
                self.outcome.limitations.append(note)
        return self.temperature_ready(current, already_observed=True)

    def idle_wait(self, seconds, label, autonomous=False):
        """Wait with bounded pause latency; termination never becomes resumable."""
        deadline = time.monotonic() + max(0.0, seconds)

        def handle_pause():
            elapsed = self.runner.pause_point(label, autonomous=autonomous)
            if not autonomous and type(elapsed) in (float, int):
                self.runner.paused_seconds += max(0.0, elapsed)

        while True:
            try:
                if control_state.CONTROL_MAILBOX.consume_pause():
                    handle_pause()
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return
                time.sleep(min(0.25, remaining))
            except KeyboardInterrupt as exc:
                if isinstance(exc, runtime_errors.TerminationRequested):
                    self.runner.stop_reason = str(exc)
                    raise  # SIGTERM/SIGHUP or noninteractive cancellation.
                handle_pause()

    def retain_temperature_limit(self, limit):
        previous = self._temperature_ceiling
        if (getattr(self.runner, "job_history", None) is not None and self.base_config.max_temperature is None and
                limit is not None and previous is not None and limit < previous):
            source = self.smart_source(self.probe.last_smart)
            body = [source.stdout, source.stderr]
            completion_checks.scratch_guard_body({"health_observation": body})
            self.ui.event("temperature.limit", {"limit": limit, "command_id": source.provenance.command_id,
                                                 "health_observation": body}, "debug")
        self._temperature_ceiling = limit

    def temperature_ready(self, current, already_observed=False):
        """Bounded cooling at an idle boundary; never restart an interrupted write.

        The cumulative wait is shared by every stage. Cooling can resolve an
        ordinary measured stop temperature, but cannot clear media findings or
        a firmware critical warning. Fresh identity and health are revalidated.
        """
        value = current.health.get("temperature")
        if not already_observed:
            self.observe_temperatures([value])
        limit, _ = disk_health.temperature_limit(self.device, self.config)
        trip = current.health.get("temperature_trip")
        if self.config.max_temperature is None and type(trip) in (int, float) and math.isfinite(trip) and 0 < trip < (limit or 0):
            limit = trip
        if limit is not None and self._temperature_ceiling is not None:
            limit = min(limit, self._temperature_ceiling)
        self.retain_temperature_limit(limit)
        self.record_thermal_health(current.health)
        if disk_health.thermal_warning(current.health) and self.config.max_temperature != 0:
            self.outcome.thermal_fault = self._temperature_stopped = True
            raise runtime_errors.ReviewRequired("Firmware temperature-critical warning needs investigation; idle cooling alone cannot clear it")
        try:
            disk_health.temperature_guard(self.device, self.config, current.health)
            if limit is not None and value >= limit:
                raise runtime_errors.CheckError("Temperature %.1fC reached the retained %.1fC stop threshold" % (value, limit))
            return current
        except runtime_errors.CheckError:
            if limit is None or type(value) not in (int, float) or not math.isfinite(value) or value < limit:
                raise
            remaining = self.config.cooldown_seconds - self._cooldown_used
            if self.config.recovery == "stop" or remaining <= 0 or getattr(self.runner, "active", None) is not None:
                self.outcome.thermal_fault = self._temperature_stopped = True
                raise
        route = self.recovery.route("cooling", target_epoch=repr(self.device.identity()),
            reason="Wait at this idle boundary for cooling, with bounded fresh health rechecks before any workload.")
        try:
            self.recovery.authorize(route)
        except (dispatch.RecoveryDenied, runtime_errors.OperatorQuit) as exc:
            self.outcome.thermal_fault = self._temperature_stopped = True
            if isinstance(exc, runtime_errors.OperatorQuit):
                raise
            raise runtime_errors.ReviewRequired(str(exc)) from exc
        finding = self.finding("temperature", "Waiting at a safe boundary for the measured temperature to fall", "investigating",
                               evidence={"temperature": value, "threshold": limit, "budget_seconds": remaining})
        self.ui.say("Temperature %.1fC reached %.1fC. No workload is running. Waiting for at least 3C of margin, within the %.0fs remaining cooling budget." %
                    (value, limit, remaining), "RECOVERY")
        started, interval = time.monotonic(), max(1.0, min(15.0, self.config.poll_seconds))
        maximum_polls = max(1, int(math.ceil(remaining / interval)))
        self._cooling = True
        try:
            for _ in range(maximum_polls):
                elapsed = time.monotonic() - started
                if elapsed >= remaining:
                    break
                self.ui.progress("Cooling: %.1fC | target below %.1fC | remaining wait %.0fs; cooling ETA unavailable" %
                                 (value, limit - 3.0, max(0, remaining - elapsed)))
                if not self.runner.simulated:
                    self.idle_wait(min(interval, remaining - elapsed), "Cooling at an idle stage boundary")
                self.watch_target(force=True)
                try:
                    current = self.recovery_observe(route, self.revalidate)
                except dispatch.RecoveryDenied as exc:
                    self.outcome.thermal_fault = self._temperature_stopped = True
                    raise runtime_errors.ReviewRequired(str(exc)) from exc
                storage_state.validate_scratch_binding(self.partition, current.children)
                admission.expect_identity(current, self.config)
                key = self.active_step.key if self.active_step else ""
                reasons = plan_model.operation_gate_reasons(current, self.base_config, key)
                if reasons:
                    raise runtime_errors.ReviewRequired("Operation eligibility changed during cooling: " + "; ".join(reasons))
                self.check_health_delta(current.health)
                value = current.health.get("temperature")
                if type(value) not in (int, float) or not math.isfinite(value):
                    raise runtime_errors.ReviewRequired("Temperature evidence became unavailable during cooling")
                trip = current.health.get("temperature_trip")
                if self.config.max_temperature is None and type(trip) in (int, float) and math.isfinite(trip) and 0 < trip < limit:
                    limit = trip
                    self.retain_temperature_limit(limit)
                if value < limit - 3.0 and all(sample < limit - 3.0 for sample in self._live_temperatures):
                    disk_health.temperature_guard(self.device, self.config, current.health)
                    self.resolve_finding(finding, "Temperature fell to %.1fC; identity, consumers and current health revalidated before the step" % value,
                                         {"temperature": value, "threshold": limit, "identity": list(current.identity())})
                    self.ui.say(finding["resolution"], "RECOVERY")
                    return current
            self.outcome.thermal_fault = self._temperature_stopped = True
            raise runtime_errors.ReviewRequired("Bounded cooling did not establish sufficient thermal margin; further workload is held")
        finally:
            self._cooldown_used += min(remaining, max(0.0, time.monotonic() - started))
            self._cooling = False
            self.ui.finish_progress()

    def _same_reviewed_target(self, current):
        """Discovery-only queries must meet the same attribution test as a launch."""
        return (current.identity() == self.kernel_epoch and current.sg == self.device.sg
                and plan_model.classification_binding(current) == self.reviewed_classification)

    def revalidate(self):
        try:
            current = self.probe.revalidate(self.device)
        except runtime_errors.HealthObservationStop as error:
            if self._same_reviewed_target(error.current):
                try:
                    self.runner.confirm_discovery_observation(self.probe.last_smart_result, error.current)
                    self.initial_health_refusal(error, self.probe.last_smart)
                except runtime_errors.CheckError as unbound:
                    self.outcome.limitations.append("Unconfirmed diagnostic source: " + str(unbound))
            raise
        except runtime_errors.CheckError:
            # Discovery may already hold contradictory snapshots. Retain the
            # actual health findings before the generic admission error, but
            # never attribute an unbound/replaced target's counters to ours.
            self.check_diagnostic_health(retain_prior_error=True)
            raise
        if not self._same_reviewed_target(current):
            raise runtime_errors.IdentityConflict("Drive identity or classification binding changed since review. No further work is authorised.")
        source = vars(self.probe).get("last_smart_result")
        if isinstance(source, models.CommandResult):
            self.runner.confirm_discovery_observation(source, current)
        self.check_diagnostic_health()
        return current

    def check_diagnostic_health(self, retain_prior_error=False):
        """No alternative can conceal new health evidence behind the primary.

        An eligible diagnostic exception retains every observed query route.
        Compare its fresh snapshot with that route's original observation, not
        a narrower primary response that may never have supplied the counter.
        """
        if not self.device.diagnostic_gap:
            return
        attempts = getattr(self.probe, "last_smart_query", {}).get("attempts", [])
        try:
            for attempt in attempts:
                disk_health.validate_smart_binding(self.device, attempt.get("binding"), reviewed=True)
        except (runtime_errors.CheckError, AttributeError):
            if retain_prior_error:
                return
            raise runtime_errors.IdentityConflict("Diagnostic health response has changed or unbound target identity")
        if {admission.diagnostic_health_key(attempt) for attempt in attempts} != set(self.diagnostic_baselines):
            raise runtime_errors.ReviewRequired("Diagnostic health query routes changed or disappeared; review is required")
        for attempt in attempts:
            if not isinstance(attempt, dict) or not isinstance(attempt.get("health"), dict):
                raise runtime_errors.ReviewRequired("Diagnostic query lost its health observation; review is required")
            baseline = self.diagnostic_baselines.get(admission.diagnostic_health_key(attempt))
            if baseline is None:
                raise runtime_errors.ReviewRequired("Diagnostic health query route changed; review is required")
            health = attempt["health"]
            failures, warnings = disk_health.compare_health(baseline, health)
            existing = set(disk_health.compare_health(baseline, baseline)[1])
            if failures or any(message not in existing for message in warnings):
                self.finding("diagnostic-health", "Diagnostic query reports changed health evidence",
                    evidence={"request": attempt["request"], "selected_type": attempt["selected_type"],
                              "before": baseline, "after": health})
            self.check_health_delta(health, baseline=baseline)

    def retain_health_delta(self, health, baseline, *, final=False, complete=True):
        """Accumulate attributable facts. Only the caller decides what can run next."""
        self.observe_temperatures([health.get("temperature")])
        failures, warnings = disk_health.compare_health(baseline, health)
        old_crc = baseline.get("attributes", {}).get("199")
        new_crc = health.get("attributes", {}).get("199")
        if type(old_crc) is int and type(new_crc) is int and new_crc > old_crc and health_observation.ata_counter_known(baseline, "199") and health_observation.ata_counter_known(health, "199"):
            self.outcome.path_fault = True
        # Repeated polls retain the same finding without flooding the terminal
        # or growing an unbounded list of duplicate warnings. Native reports
        # and the independent evidence log still retain their observations.
        for bucket, messages in ((self.outcome.failures, failures), (self.outcome.warnings, warnings)):
            for message in messages:
                if isinstance(message, disk_health.TemperatureAdvisory):  # Owned by record_thermal_health.
                    continue
                if message not in bucket:
                    self.ui.say("Health finding: " + message, "WARN")
                    bucket.append(message)
        self.outcome.media_failed = self.outcome.media_failed or bool(failures)
        self.record_thermal_health(health, final=final, complete=complete)
        return failures, warnings

    def check_health_delta(self, health, baseline=None):
        baseline = self.baseline if baseline is None else baseline
        failures, warnings = self.retain_health_delta(health, baseline)
        unchanged_rejection = False
        if failures:
            # A rejection stays latched. Only the same unchanged condition
            # can be observed again in the remaining approved diagnostic scope.
            facts = {k: v for k, v in health.items() if k != "temperature"}
            step = self.active_step
            unchanged_rejection = (self._diagnostic_scope is not None
                and (step is None or (step.key in self._diagnostic_scope and not step.mutation))
                and not self.outcome.path_fault and not self.outcome.stopped_unsafe
                and facts == self._rejection_facts and not health.get("invalid")
                and health.get("passed") is True)
            if not unchanged_rejection:
                raise runtime_errors.MediaFinding(copy.deepcopy(facts))
        if disk_health.thermal_warning(health) and self.config.max_temperature != 0:
            self.outcome.thermal_fault = self._temperature_stopped = True
            raise runtime_errors.ReviewRequired("Active NVMe temperature-critical warning requires thermal investigation; no further workload is authorized")
        if warnings:
            # An unchanged pre-existing gap is retained evidence, not a new
            # fault. Admission separately controls which operations it permits.
            reference = health if unchanged_rejection else baseline
            existing = set(disk_health.compare_health(reference, reference)[1])
            if self.config.max_temperature == 0 and disk_health.thermal_only_health(health):
                existing.add(disk_health.THERMAL_WARNING_NOTICE)
            changed = [item for item in warnings if item not in existing]
            if changed:
                increase = disk_health.scsi_non_medium_increase(baseline, health)
                if (self.device.protocol == "scsi" and increase
                        and changed == [disk_health.scsi_non_medium_warning(*increase)]):
                    old, new = increase
                    self.finding("scsi-non-medium", "SCSI non-medium counter increase requires command and path review",
                                 evidence={"before": old, "after": new})
                raise runtime_errors.ReviewRequired("New or uncomparable health/counter evidence requires review before progression")

    def transfer_timeout(self, length):
        """Use the same reviewed workload clock for every exact transfer."""
        return self.config.timeout or max(600.0, min(604800.0, length / float(constants.MIB) + 600.0))

    def required(self, argv, timeout=None, display=True, local_authority=None):
        command, effect = Path(argv[0]).name, command_contracts.command_effect(argv)
        mutates = effect in ("metadata", "payload-write", "deallocate")
        if self.policy.allowed_operations and mutates:
            raise runtime_errors.AuthorityConflict("Specialist preservation forbids this command effect: " + effect)
        if mutates and self.active_step is not None and not self.active_step.mutation:
            if local_authority is None or effect != "payload-write":
                raise runtime_errors.AuthorityConflict("Backend effects exceed the approved operation: " + self.active_step.key)
            from . import local_remedy
            local_remedy.validate_effect(self, argv, local_authority)
        elif local_authority is not None:
            raise runtime_errors.AuthorityConflict("Conditional effect token outside its owned read stage")
        workload = command in ("dd", "fio") and not any(x in argv for x in ("--version", "--help", "--enghelp"))
        surface = self.active_step is not None and self.active_step.key in ("read", "zero", "compare", "front", "tail")
        if surface and (workload or command in ("blockdev", "sg_sync", "hdparm", "nvme")):
            self.watch_target(force=True)
            log_backing.checkpoint_log(self.ui, self.device, self.runner)
        self.runner.pause_mode = "worker" if workload else "boundary"
        self.runner.operation_label = self.active_step.title if self.active_step else "Preflight / diagnostic command"
        if timeout is None:
            scope = surface_recovery.checked_extent(argv, self.device.logical) if workload else None
            transfer_size = scope.length if scope is not None else self.device.size
            timeout = self.transfer_timeout(transfer_size) if workload else (self.config.timeout or 120.0)
        session = getattr(self.runner, "surface_session", None)
        if session and workload and local_authority is None and session.progress.stopped():
            raise runtime_errors.SurfaceFinished(session.progress.reason)
        generation = None
        if mutates:
            step = self.active_step.key if self.active_step is not None else "direct-operation"
            if effect == "payload-write":
                native = surface_recovery.extent(argv, self.device.logical)
                scope = self.range_scope(native.endpoint)
                started = time.monotonic()

                def admit_write():
                    nonlocal generation
                    generation = self.evidence.note_effect(step, scope["base_offset"] + native.offset,
                                                           native.length, scope, argv, when=started)

                if session and step == "zero":
                    session.pending_write = (tuple(argv), admit_write)
                else:
                    admit_write()
            else:
                # Metadata locations are not fully declared by these tools;
                # preserve earlier stage history but invalidate current contents
                # conservatively. Ordinary discard is the exact full extent.
                scope = self.range_scope()
                generation = self.evidence.note_effect(step, 0, self.device.size, scope, argv)
        if mutates:
            self.outcome.mutation_attempted = True
            self.outcome.final_state = "mutation attempted; previous contents may have changed; completion/cleanup not yet established"
        if workload or mutates:
            # Track the command whose proof is still owed. Metadata is
            # conservative until its full operation predicate is established.
            self._pending_io = surface_recovery.checked_extent(argv, self.device.logical) or tuple(argv)
        try:
            result = self.runner.run(argv, timeout=timeout, display=display)
        except BaseException as exc:
            # A callback/observer/output stop still has an actual terminal
            # result. Never leave an earlier successful command as the latest
            # evidence for the interrupted operation.
            terminal = getattr(exc, 'command_result', None)
            if terminal is not None:
                self.last_result = terminal
                if (workload and getattr(terminal, "actor_state", "") == "not-launched"
                        and not terminal.cleanup_causes):
                    self._pending_io = None
            raise
        finally:
            if session:
                session.pending_write = None
        self.last_result = result
        if (generation is not None and result.returncode == 0 and not result.skipped
                and not result.interrupted and not result.timed_out and not result.truncated
                and getattr(result, "provenance", None) is not None):
            self.evidence.bind_effect(generation, result)
        if (self.active_step is not None and self.active_step.key in ("read", "zero", "compare", "front", "tail")
                and surface_recovery.retryable(result, self.device.logical, self.runner)):
            finding = self.finding("surface-interruption", "Settled native data worker interrupted before exact completion",
                                   evidence=command_contracts.command_evidence(result))
            error = (runtime_errors.CheckError if result.timed_out else runtime_errors.Cancelled)(
                "Surface command exceeded its deadline" if result.timed_out else
                "Surface command stopped before verified completion")
            error.command_result, error.finding_id = result, finding["id"]
            raise error
        if getattr(result, "skipped", False):
            self.outcome.partial_io_unknown |= workload or mutates
            self.finding("operator", "Operator skipped an incomplete operation", "unresolved", evidence=command_contracts.command_evidence(result))
            causes = set(command_contracts.command_failure_causes(result)) - {"operator", "operator-skip"}
            if causes or result.cleanup_causes or result.actor_state != "terminated":
                self.outcome.path_fault |= "path-or-media" in causes
                error = runtime_errors.CheckError("Operator skip coincided with unresolved command evidence: " +
                                                  ", ".join(sorted(causes or {"worker settlement"})))
                error.command_result = result
                raise error
            raise runtime_errors.SkipStep("Current operation skipped after worker quiescence; incomplete evidence retained")
        if result.interrupted or result.timed_out:
            kind = "stall" if result.stalled else "timeout" if result.timed_out else "operator"
            cause = result.stall_reason or ("Native command exceeded its deadline" if result.timed_out
                                           else "Command stopped before verified completion")
            finding = self.finding(kind, cause, evidence=command_contracts.command_evidence(result))
            error = (runtime_errors.Cancelled if kind == "operator" else runtime_errors.CheckError)(cause)
            error.command_result, error.finding_id = result, finding["id"]
            raise error
        if result.truncated:
            raise runtime_errors.ReviewRequired("Native result exceeded the bounded capture; complete evidence was not established")
        if result.returncode != 0:
            kind = command_contracts.command_failure_kind(result)
            finding = self.finding(kind, "Native command failed", evidence=command_contracts.command_evidence(result))
            if "path-or-media" in command_contracts.command_failure_causes(result) and not (
                    self.active_step is not None and self.active_step.key in ("read", "compare")
                    and surface_recovery.incident_read_eligible(result, self.device.logical, self.runner)):
                self.outcome.path_fault = True
            error = runtime_errors.CheckError("Command failed with status %s: %s" % (result.returncode, shlex.join(argv)))
            error.command_result, error.finding_id = result, finding["id"]
            raise error
        notices = command_output.native_warning_lines(result)
        if notices:
            raise runtime_errors.ReviewRequired("Command reported a warning despite status zero: " + "; ".join(notices))
        if surface and workload:
            self.watch_target(force=True)
        self._stage_sources.append(result)
        return result

    def optional(self, argv):
        key = tuple(argv)
        if key in self.optional_unavailable:
            self.ui.record("Optional report remains unsupported for this verified invocation: " + shlex.join(argv) + "\n", "debug")
            return None
        if not self.runner.available(argv[0]):
            self.ui.say("Additional report unavailable: " + argv[0] + "; required evidence is collected separately.")
            self.outcome.optional_gaps.append("Optional diagnostic executable unavailable: " + argv[0])
            return None
        original = list(argv)
        self.runner.pause_mode = "boundary"
        result = self.runner.run(argv, timeout=45)
        finding = None
        if result.returncode:
            finding = self.finding(command_contracts.command_failure_kind(result), "Additional report failed; checking a compatible alternative",
                                   "investigating", evidence=command_contracts.command_evidence(result))
        self.outcome.path_fault = self.outcome.path_fault or bool(result.returncode and "path-or-media" in command_contracts.command_failure_causes(result))
        route = None
        for _attempt in range(2):
            if command_contracts.compatibility_rejection(result, argv, runner=self.runner):
                break
            alternative = command_contracts.readonly_diagnostic_fallback(argv, result)
            if alternative is None:
                break
            if route is None:
                route = self.recovery.route("optional-syntax", result, repr(self.device.identity()),
                    "Repeat the same optional read-only report using its supported syntax.")
            candidate, reason = alternative
            try:
                replacement = self.recovery.run(route, candidate,
                    before_launch=self.gate if self.active_step is not None else None, timeout=45)
            except dispatch.RecoveryDenied as exc:
                self.outcome.diagnostic_notes.append(str(exc))
                break
            argv, result = candidate, replacement
            self.ui.say("Read-only diagnostic compatibility: " + reason, "RECOVERY")
            self.outcome.diagnostic_notes.append("Retried optional diagnostic syntax: " + shlex.join(original) + "; " + reason)
            self.outcome.path_fault = self.outcome.path_fault or bool(result.returncode and "path-or-media" in command_contracts.command_failure_causes(result))
        if result.timed_out or result.returncode < 0 and not result.interrupted:
            raise runtime_errors.ReviewRequired("Supplementary diagnostic did not settle successfully: " + shlex.join(argv))
        if result.interrupted:
            raise runtime_errors.Cancelled("Diagnostic command interrupted by the operator")
        if getattr(result, "skipped", False):
            self.outcome.optional_gaps.append("Operator skipped supplementary report: " + shlex.join(argv))
            return None
        if result.truncated:
            self.outcome.limitations.append("Optional diagnostic output truncated in memory; evidence incomplete: " + shlex.join(argv))
            self.ui.say("Optional diagnostic capture exceeded the in-memory limit; no complete diagnostic conclusion is established.", "WARN")
        if command_contracts.optional_diagnostic_unsupported(result):
            note = "Optional report unsupported: " + shlex.join(argv) + "; required checks and test coverage remain unchanged"
            self.optional_unavailable[key] = note
            self.outcome.optional_gaps.append(note)
            if finding:
                self.resolve_finding(finding, note, dict(command_contracts.command_evidence(result), remedy="unsupported-optional"), state="unsupported-optional")
            self.ui.say(note)
            return result
        if result.returncode:
            self.ui.say("Supplementary diagnostic failed; not considered healthy. Details in Verbose or Debug.", "WARN")
            kind = command_contracts.command_failure_kind(result)
            if finding:
                self.evidence.transition(finding, "unresolved", "Compatible report did not close the original failure", command_contracts.command_evidence(result))
                if kind != finding["category"]:
                    self.finding(kind, "Alternative diagnostic failed", evidence=command_contracts.command_evidence(result))
            message = "Supplementary diagnostic unresolved: " + shlex.join(argv)
            if finding:
                self.evidence.warn(finding, message)
            else:
                self.outcome.warnings.append(message)
            if kind in ("path-or-media", "timeout", "access"):
                self.outcome.path_fault = self.outcome.path_fault or kind == "path-or-media"
                raise runtime_errors.ReviewRequired("Diagnostic indicates a possible path/access fault; further workload is held: " + shlex.join(argv))
            self.ui.say("Independent permitted tests can continue; this unresolved report prevents an unconditional PASS.", "WARN")
            return result
        notices = command_output.native_warning_lines(result)
        if notices:
            raise runtime_errors.ReviewRequired("Native diagnostic warning requires review before further work: " + "; ".join(notices))
        if Path(argv[0]).name == "sg_readcap" and "--long" in argv:
            from . import scsi_capacity
            try:
                observation = scsi_capacity.parse(result)
            except scsi_capacity.CapacityConflict as exc:
                self.outcome.limitations.append(str(exc))
                if self.policy.profile != "inventory":
                    raise runtime_errors.ReviewRequired(str(exc)) from exc
                self.ui.text(str(exc), role="warning")
            except runtime_errors.CheckError as exc:
                note = "Structured READ CAPACITY(16) unavailable: " + str(exc) + "; raw response retained"
                self.outcome.optional_gaps.append(note)
                self.ui.text(note, role="warning")
            else:
                report = scsi_capacity.compare(self.device, observation)
                self.ui.event("capacity.readcap16", report, "debug",
                    result.provenance.command_id if result.provenance else "")
                self.ui.field("Native capacity (16)", "%s logical blocks × %s B; %s B total" %
                              (observation.blocks, observation.logical_bytes, observation.data_bytes), minimum='verbose')
                if observation.protection_enabled:
                    self.ui.field("Native protection", "type %s; interval exponent %s" %
                                  (observation.protection_type if observation.protection_type is not None else "unresolved",
                                   observation.protection_interval_exponent if observation.protection_interval_exponent is not None else "unreported"))
                for note in report["notes"]:
                    self.ui.text(note, role="warning")
                if report["conflicts"]:
                    self.outcome.limitations.extend(report["conflicts"])
                    if self.policy.profile != "inventory":
                        raise runtime_errors.ReviewRequired("; ".join(report["conflicts"]))
                    for note in report["conflicts"]:
                        self.ui.text(note, role="warning")
        if finding:
            self.resolve_finding(finding, "Equivalent compatible read-only report completed successfully",
                                 dict(command_contracts.command_evidence(result), remedy="compatibility"))
            self.ui.say("Resolved: compatible report succeeded; original command/status remain in the record.", "RECOVERY")
        return result

    def present_smart(self, obj, title):
        """Describe captured health evidence without replaying its native report."""
        if not obj:
            self.ui.say(title + ': incomplete or unbound health evidence', 'WARN')
            return
        health = health_observation.decode_health(obj)
        state = 'passed' if health.get('passed') is True else 'failed' if health.get('passed') is False else 'unknown'
        temperature = health.get('temperature')
        self.ui.text(title + ': ' + state + (' | %g C' % temperature if type(temperature) in (int, float) else ''), minimum='concise')
        with self.ui.detail_level('verbose'):
            # A later interpreted/cached report retains its actual source
            # without pretending to issue the same command a second time.
            argv = obj.get('_disktest_smart_argv')
            if isinstance(argv, list) and argv and all(isinstance(arg, str) for arg in argv):
                self.ui.field('Source', 'captured response from this earlier query — ' + shlex.join(argv), role='secondary')
            else:
                self.ui.text('Source command not recorded; no new query was issued.', role='secondary')
            for line in health_observation.health_lines(health):
                self.ui.text(line, '  ')

    def diagnostics(self):
        for argv in command_builders.diagnostic_commands(self.device):
            self.optional(argv)
        if self.device.protocol == 'nvme' and self.device.selftest_supported is False:
            self.ui.text('NVMe self-test log unsupported by the controller.', minimum='verbose')

    def diagnostic_permission(self, obj, issues):
        """Validate this actual response against the reviewed limitation and authority."""
        gap = admission.diagnostic_gap_evidence(self.device, obj, issues, getattr(self.probe, "last_smart_query", {}))
        same_gap = bool(gap and gap == self.device.diagnostic_gap)
        finding = next((item for item in admission.admission_findings(self.device) if item.code == operation_catalog.DIAGNOSTIC_EXCEPTION), None)
        authorized_gap = same_gap and finding is not None and admission.validate_exception(self.device, self.base_config, finding)
        safe_read_gap = same_gap and not gap["command_gap"] and not any(step.mutation or step.effect == "self-test" for step in self.plan)
        return same_gap, authorized_gap or safe_read_gap

    def checked_smart(self, final=False, announce=False):
        """The fresh query after a gate is evidence too, not an unchecked retry."""
        with self.ui.native_purpose('Final health read' if final else 'Pre-work health recheck' if announce else 'Health recheck'):
            obj, issues = self.probe.smart(self.device, announce=final or announce)
        self.check_diagnostic_health()
        permitted = disk_health.runtime_smart_issues_allowed(health_observation.decode_health(obj), self.config, final=final)
        same_gap, continued_gap = self.diagnostic_permission(obj, issues)
        if not obj or any(issue not in permitted for issue in issues):
            if not continued_gap:
                if obj:
                    # Always bind before grading. A diagnostic refusal can
                    # coexist with a drive rejection or a changed target.
                    disk_health.validate_smart_binding(self.device, obj, reviewed=True)
                    self.smart_source(obj)
                    if final:
                        self.retain_post_report(obj, issues, final=False)
                    else:
                        self.check_health_delta(health_observation.decode_health(obj))
                error = runtime_errors.CheckError("Fresh SMART safety query failed: " + "; ".join(issues))
                if announce:
                    self.initial_health_refusal(error, obj)
                raise error
        if self.device.diagnostic_gap and not same_gap:
            raise runtime_errors.ReviewRequired("Diagnostic evidence changed; the prior limited plan or exception cannot authorize changed observations")
        gaps = getattr(self.probe, "last_smart_limitations", [])
        for limitation in gaps:
            if limitation not in self.outcome.limitations:
                self.outcome.limitations.append(limitation)
        if gaps and self.active_step and self.active_step.mutation:
            reasons = plan_model.operation_gate_reasons(self.device, self.base_config, self.active_step.key)
            if reasons:
                raise runtime_errors.ReviewRequired("Required SMART evidence for this mutation is unavailable: " + "; ".join(reasons))
        if any(note in issues for note in ("historical threshold failure", "historical error records", "self-test failure records")):
            self.outcome.warnings.append("SMART history requires interpretation: " + "; ".join(issues))
        disk_health.validate_smart_binding(self.device, obj, reviewed=True)
        for note in getattr(self.probe, "last_smart_recovered", []):
            if note not in self.outcome.diagnostic_notes:
                self.outcome.diagnostic_notes.append(note)
        if not final:
            self.check_health_delta(health_observation.decode_health(obj))
        return obj

    def run_selftest(self, kind):
        if self.policy.allowed_operations and kind not in self.policy.allowed_operations:
            raise runtime_errors.AuthorityConflict("Firmware self-tests are outside the derived preservation scope")
        self.gate()
        obj = self.checked_smart()
        running, previous, summary = disk_health.selftest_state(obj, self.device.protocol)
        if running:
            raise runtime_errors.TargetStateStop("consumer-conflict", "A self-test is already active; do not overwrite or abort it")
        unavailable = disk_health.selftest_skip_reason(self.device, self.config)
        ata = obj.get("ata_smart_data") if isinstance(obj, dict) else None
        capability = ata.get("capabilities") if isinstance(ata, dict) else None
        if (self.device.protocol == "ata" and isinstance(capability, dict)
                and capability.get("self_tests_supported") is False and running is False):
            unavailable = "the current ATA status explicitly reports no self-test support"
        if unavailable:
            why = kind + " self-test: " + unavailable
            if kind == "long" and self.config.surface_action == "smart-long" and kind not in self.required_steps:
                raise runtime_errors.OptionalTestUnavailable(why)
            self.outcome.limitations.append(why)
            self.ui.say("UNAVAILABLE: " + why, "WARN")
            self.operation_proof(kind, "fresh-firmware-result", {"unavailable": why})
            return
        if not obj or running is None:
            self.outcome.limitations.append(kind + " self-test status cannot be interpreted safely")
            self.ui.say("UNAVAILABLE: self-test status parser has no supported result; no test started", "WARN")
            self.operation_proof(kind, "fresh-firmware-result", {"unavailable": "Uninterpretable current status"})
            return
        before_source = self.smart_source(obj)
        argv = command_builders.selftest_command(self.device, kind)
        wait_limit = disk_health.selftest_wait_seconds(self.device, self.config, kind)
        self.ui.text(disk_health.selftest_wait_description(self.device, self.config, kind), minimum='verbose')
        self.runner.set_firmware_actor(kind + " self-test", "start requested; device state unconfirmed")
        result = self.runner.run(argv, timeout=45)
        self.last_result = result
        if result.timed_out:
            self.finding("timeout", "Self-test start deadline expired", evidence=command_contracts.command_evidence(result))
            raise runtime_errors.CheckError("Self-test start deadline expired. Firmware activity remains uncertain.")
        if result.interrupted:
            raise runtime_errors.Cancelled("Self-test start outcome uncertain; do not start another operation")
        acceptable = command_contracts.accepted_test_start(result.returncode, self.device.protocol)
        if not acceptable:
            raise runtime_errors.CheckError("Self-test start failed; unsupported cannot be inferred from every failure")
        notices = command_output.native_warning_lines(result)
        if notices:
            raise runtime_errors.ReviewRequired("Self-test start reported a warning; autonomous test may already be active: " + "; ".join(notices))
        adverse = disk_health.firmware_start_health(result)
        if adverse:
            # Firmware can accept a test while warning that the drive is
            # failing. Settle the existing test, then allow only final health.
            message = "Self-test initiation reported " + ", ".join(adverse)
            self.finding("firmware-start-health", message, evidence=command_contracts.command_evidence(result))
            self.outcome.failures.append(message)
            self._diagnostic_scope = frozenset(("post",))
            self._post_only = True
            self.ui.say(message + ". Waiting for the existing test. No further writes or removal.", "WARN")
        self.runner.set_firmware_actor(kind + " self-test", "start acknowledged; fresh device status pending")
        start = time.monotonic()
        seen_running = False
        execution_witness = False
        witness_source = None
        wanted = 1 if kind == "short" else 2
        percent = None
        interval = self.config.poll_seconds
        if kind == "long" and "poll_seconds" not in self.base_config._selection_origins and (
                "poll_seconds" not in self.config.step_parameters.get(kind, {})):
            interval = max(60, interval)
        while True:
            if time.monotonic() - start > wait_limit:
                raise runtime_errors.CheckError("Self-test deadline reached without proven completion. The autonomous test may still be active.")
            if not self.runner.simulated:
                try:
                    poll_deadline = min(start + wait_limit, time.monotonic() + interval)
                    while time.monotonic() < poll_deadline:
                        now = time.monotonic()
                        self.ui.firmware_timer(kind, percent, now - start, poll_deadline - now,
                                               self.device.selftest_estimates.get(kind))
                        self.idle_wait(min(1.0, max(0, poll_deadline - time.monotonic())),
                                       "%s self-test polling" % kind, autonomous=True)
                except runtime_errors.SkipStep:
                    # Autonomous firmware cannot be suspended by SIGSTOP.
                    # Do not start host I/O against a possibly active test.
                    raise runtime_errors.Cancelled("Skip requested while autonomous self-test may still be active; procedure stopped safely. Inspect the firmware result before a new run")
            self.watch_target()
            with self.ui.native_purpose("Self-test poll"):
                current, issues = self.probe.smart(self.device, announce=False)
            disk_health.validate_smart_binding(self.device, current, reviewed=True)
            if any(note not in self.device.telemetry_limitations for note in getattr(self.probe, "last_smart_limitations", [])):
                raise runtime_errors.CheckError("Self-test polling found a new unapproved SMART telemetry limitation")
            self.check_health_delta(health_observation.decode_health(current))
            disk_health.temperature_guard(self.device, self.config, health_observation.decode_health(current))
            running, record, summary = disk_health.selftest_state(current, self.device.protocol)
            self.runner.set_firmware_actor(kind + " self-test",
                "observed running; cannot suspend firmware" if running is True else
                "observed idle; fresh result still required" if running is False else "device state unknown",
                summary)
            allowed = disk_health.runtime_smart_issues_allowed(health_observation.decode_health(current), self.config)
            if running is None or any(x not in allowed for x in issues):
                raise runtime_errors.CheckError("Self-test polling failed; completion cannot be inferred")
            if running:
                seen_running = True
                execution_witness = execution_witness or disk_health.matching_selftest_execution(current, self.device.protocol, wanted)
                if execution_witness and witness_source is None:
                    witness_source = self.smart_source(current)
                value = disk_health.selftest_percent(current, self.device.protocol)
                if value != percent or not execution_witness:
                    progress = ("%s%% complete" % value) if value is not None else "progress unavailable"
                    self.ui.progress("%s self-test RUNNING; %s" % (kind, progress), transient=True)
                percent = value
                continue
            fresh = disk_health.selftest_freshness(obj, current, self.device.protocol, execution_witness)
            if not record or not fresh:
                # Mere disappearance of a native SCSI progress line is not a completion witness.
                raise runtime_errors.CheckError("Self-test is idle but no fresh result was established; %s" % summary)
            if record[1] != wanted:
                raise runtime_errors.CheckError("Newest self-test result does not match requested short/extended test")
            self.ui.text('Fresh firmware result: %s (%s)' % (summary, fresh), minimum='verbose')
            source = self.smart_source(current)
            if not record[0]:
                # A matching fresh failure is terminal firmware activity. It
                # must retain the failure and still permit final observation.
                if source is not None:
                    self.runner.set_firmware_actor(kind + " self-test", "unsuccessful result", active=False)
                    self.outcome.unsuccessful_firmware = True
                raise runtime_errors.CheckError("Self-test completed unsuccessfully: " + summary)
            if self.device.protocol == "ata":
                execution = current.get("ata_smart_data", {}).get("self_test", {}).get("status", {}).get("value")
                if value_parsing.exact_int(execution) is None or execution > 255 or execution >> 4 != 0:
                    raise runtime_errors.CheckError("ATA execution status does not report successful completion")
            sense_source = getattr(self.probe, "last_sense_result", None)
            self.operation_proof(kind, "fresh-firmware-result",
                {"requested_kind": kind, "record": list(record), "previous": list(previous) if previous else None,
                 "matching_execution_witness": execution_witness, "seen_running": seen_running, "freshness": fresh},
                [before_source, result] + ([witness_source] if witness_source is not None else []) + [source] +
                (list(getattr(self.probe, "last_activity_sources", ())) or
                 ([sense_source] if sense_source is not None else [])))
            self.runner.set_firmware_actor(kind + " self-test", "result validated", active=False)
            return

    def flush(self, target=None):
        target = target or self.target()
        results = []
        for argv in command_builders.flush_commands(self.device, target, self.target()):
            results.append(self.persistence_barrier(argv))
        return results

    def persistence_barrier(self, argv):
        """Preserve a proven payload extent while resolving a temporary flush rejection."""
        if (self.active_step is None or self.active_step.key not in
                ("zero", "front", "tail", "prepare", "filesystem", "teardown", "discard", "remove")
                or self._topology_pending):
            return self.required(argv, timeout=120)
        return self.exact_check(argv, 120, "persistence-repeat", self.gate,
                                "temporarily rejected host persistence barrier")

    def pending_parent_state(self):
        """Inspect the parent during cleanup without reopening the workload gate."""
        if not self._topology_pending or self.active_step.key != "teardown":
            raise runtime_errors.CheckError("No pending parent cleanup to verify")
        control_state._raise_if_session_stopped(self.runner)
        if (self.runner.active is not None or self.runner.internal_actor or self.runner.firmware_actor
                or self.ui.audit_failed):
            raise runtime_errors.CheckError("Cleanup observation requires settled actors and intact evidence")
        if self.base_config.approved_plan_digest:
            plan_model.validate_approved_plan(self.device, self.base_config, self.policy, self.plan)
        log_backing.checkpoint_log(self.ui, self.device, self.runner)
        self.watch_target(force=True)
        started = time.monotonic()
        current = self.revalidate()
        report = self.probe.last_smart
        if not report or self.probe.last_smart_result is None:
            raise runtime_errors.CheckError("Missing health evidence during cleanup observation")
        source = self.smart_source(report)
        self.evidence.source(source, successful=False, since=started)
        return self.validate_partition_health(current)

    def verify_cleanup_target(self):
        if self.pending_parent_state().children:
            raise runtime_errors.CheckError("Partition children reappeared during requested cleanup")

    def exact_check(self, argv, timeout, kind, gate, description):
        """Repeat just the missing proof under one budget, never its preceding effect."""
        try:
            return self.required(argv, timeout=timeout)
        except runtime_errors.CheckError as error:
            original = getattr(error, "command_result", None)
            if (not command_contracts.exact_repeat_allowed(kind, original) or original.argv != argv
                    or kind == "verification-repeat" and
                    (not self.active_step or command_contracts.verification_step(argv) != self.active_step.key)):
                raise
            failures = [error]
        route = self.recovery.route(kind, original, repr(self.device.identity()),
            "Repeat only the %s after fresh safety checks. No payload or metadata writes." % description)
        while True:
            if (self.runner.stop_reason or self.runner.quit_confirmed or self.runner.firmware_actor
                    or self.runner.internal_actor or self.ui.audit_failed):
                raise failures[-1]
            try:
                self.recovery.require_eligible(route)
            except dispatch.RecoveryDenied:
                if (kind == "verification-repeat" and route.decision is True and route.attempts > 0
                        and route.attempts == route.repeat_limit == len(failures) - 1
                        and self.recovery.eligibility(route).reason_code == "repeat-limit"):
                    failures[-1].exhausted_checks = tuple(item.command_result for item in failures)
                raise failures[-1]
            self.ui.say(route.reason, "RECOVERY")
            if not self.runner.simulated:
                self.idle_wait(0.25, "Waiting to recheck the " + description)
            try:
                result = self.recovery.dispatch(route, argv,
                    lambda: self.required(argv, timeout=self.recovery.timeout(route, timeout)),
                    before_launch=gate, repeat_reason=description)
            except dispatch.RecoveryDenied:
                raise failures[-1]
            except runtime_errors.CheckError as error:
                failed = getattr(error, "command_result", None)
                if not command_contracts.exact_repeat_allowed(kind, failed) or failed.argv != argv:
                    raise
                failures.append(error)
                continue
            for error in failures:
                finding = next((row for row in self.outcome.findings if row["id"] == getattr(error, "finding_id", "")), None)
                if finding is None:
                    raise runtime_errors.SupervisionError("Repeat lost its original finding")
                self.resolve_finding(finding, "The same %s completed after renewed safety checks" % description,
                                     dict(command_contracts.command_evidence(result), remedy=kind))
            return result

    def bound_discovery(self):
        """Take and bind a fresh snapshot before another query can replace it."""
        started = time.monotonic()
        current = self.probe.discover(self.device.path, verbose=False)
        if not self._same_reviewed_target(current):
            raise runtime_errors.IdentityConflict("Discovery cannot be attributed to a changed target")
        self.check_diagnostic_health()
        report = self.probe.last_smart
        if not report:
            return current, None
        if self.probe.last_smart_result is None:
            raise runtime_errors.CheckError("Discovery report has no retained SMART source")
        self.runner.confirm_discovery_observation(self.probe.last_smart_result, current)
        source = self.smart_source(report)
        self.evidence.source(source, successful=False, since=started)
        return current, source

    def refresh_partitions(self):
        self.required(command_builders.partition_refresh_command(self.target(), self.config), timeout=30)
        current, source = self.bound_discovery()
        if source is None:
            raise runtime_errors.CheckError("Missing health evidence during partition refresh")
        return self.validate_partition_health(current)

    def validate_partition_health(self, current):
        """The same health/diagnostic/activity gate applies to every layout observation."""
        report = self.probe.last_smart
        health = health_observation.decode_health(report)
        self.check_health_delta(health)
        allowed = disk_health.runtime_smart_issues_allowed(health, self.config)
        issues = self.probe.last_smart_issues
        same_gap, continued_gap = self.diagnostic_permission(report, issues)
        if self.device.diagnostic_gap and (not same_gap or current.diagnostic_gap != self.device.diagnostic_gap):
            raise runtime_errors.ReviewRequired("Diagnostic evidence changed during partition refresh")
        if any(issue not in allowed for issue in issues) and not continued_gap:
            raise runtime_errors.ReviewRequired("Partition refresh found unresolved SMART diagnostics")
        if current.selftest_active is True:
            raise runtime_errors.TargetStateStop("consumer-conflict", "Firmware activity during partition refresh")
        if current.selftest_active is None and current.selftest_supported is not False:
            raise runtime_errors.TargetStateStop("observer-unavailable", "Unknown firmware activity during partition refresh")
        return current

    def await_partition_view(self, current, expected):
        """Wait only for arrival of the requested child or departure of our known one."""
        def still_changing(view):
            if expected is not None:
                return not view.children
            if not view.children or self.partition is None:
                return False
            storage_state.validate_scratch_binding(self.partition, view.children)
            return True

        if (not still_changing(current) or not self.config.retries or self.config.recovery == "stop"
                or current.mounts or current.holders or current.aliases):
            return current
        route = self.recovery.route("layout-observation", self.last_result, repr(self.device.identity()),
            "Waiting for the expected partition view. Recheck identity and users without another layout command.")
        self.recovery.authorize(route)
        self.ui.say(route.reason, "RECOVERY")
        for attempt in range(self.config.retries):
            control_state._raise_if_session_stopped(self.runner)
            if (self.runner.firmware_actor or self.runner.internal_actor or self.ui.audit_failed
                    or not self.recovery.eligibility(route).allowed):
                break
            if not self.runner.simulated:
                self.idle_wait(min(2.0, .25 * 2**attempt), route.reason)
            self.recovery.require_eligible(route)
            current = self.gate() if expected is not None else self.pending_parent_state()
            changing = still_changing(current)
            self.recovery.event(route, "waiting" if changing else "observed", sample=attempt + 1,
                                children=[(c.path, c.major_minor, c.start, c.size) for c in current.children])
            if not changing:
                break
        # The caller still requires the exact range or an empty layout and
        # performs the ordinary proof checks before allowing another effect.
        return current

    def observe_gpt(self, expected):
        from . import gpt
        target = self.target()
        if self.runner.simulated or not target.startswith("/proc/self/fd/"):
            raise runtime_errors.CheckError("No pinned medium to establish the GPT postcondition")
        fd = int(target.rsplit("/", 1)[-1])
        if fd not in self.fds or fd not in self.runner.pass_fds:
            raise runtime_errors.IdentityConflict("Lost pinned GPT descriptor")
        return self.runner.local_io("Verifying both GPT copies on the held drive",
            lambda: gpt.inspect(fd, self.device.size, self.device.logical, expected), timeout=30)

    def partition_effect(self, argv, expected, previous=None):
        """A timed-out writer never supplies successful command evidence."""
        try:
            self.required(argv, timeout=self.config.timeout or 120)
            return None
        except runtime_errors.CheckError as error:
            result = getattr(error, "command_result", None)
            finding = next((f for f in self.outcome.findings if f["id"] == getattr(error, "finding_id", "")), None)
            if (not result or not finding or finding["category"] != "timeout" or
                    command_output.native_warning_lines(result) or
                    not result.timed_out or result.stop_kind != "timeout" or result.argv != argv or
                    result.actor_state != "terminated" or result.cleanup_causes or result.skipped or
                    result.truncated or result.stalled or result.stderr.strip() or
                    set(command_contracts.command_failure_causes(result)) != {"timeout"} or
                    self.runner.active or self.runner.internal_actor or self.runner.firmware_actor or
                    self.runner.stop_reason or self.runner.quit_confirmed or self.runner.blocked_reason or
                    self.ui.audit_failed or self.config.recovery != "auto"):
                raise
            failed = self.evidence.source(result, successful=False)
        self.ui.say("Partition command timed out. Checking both GPT copies and kernel layout before continuing.", "RECOVERY")
        self.gate()
        barriers = self.flush()
        first = self.observe_gpt(expected)
        current = self.await_partition_view(self.refresh_partitions(), expected)
        actual = [(child.start, child.size) for child in current.children]
        if actual != ([] if expected is None else [expected]):
            raise runtime_errors.CheckError("Kernel partition view differs from the expected GPT")
        fresh = self.gate()
        if fresh.children != current.children or first != self.observe_gpt(expected):
            raise runtime_errors.CheckError("Partition layout changed during reconciliation")
        if previous and previous["disk_id"] != first["disk_id"]:
            raise runtime_errors.IdentityConflict("GPT disk ID changed during preparation")
        proof = dict(first, remedy="gpt-observed", failed=failed["command_id"],
            barriers=[item.provenance.command_id for item in barriers], generation=self.evidence.generation)
        self.evidence.accept_gpt(finding, proof, expected)
        self.ui.say("Both GPT copies and the kernel agree. Continuing without repeating the partition command.", "RECOVERY")
        return proof

    def prepare(self):
        current = self.gate()
        for child in current.children:
            target = self.pin(child.path, child.major_minor, True)
            self.gate()
            self.required(command_builders.wipe_command(target), timeout=120)
            self.flush(target)
        self.close_child_pins()
        self.gate()
        start, size = command_builders.scratch_layout(self.device, self.config.scratch_bytes)
        commands = command_builders.partition_commands(self.target(), start, size)
        label = self.partition_effect(commands[0], None)
        self.gate()
        partition = self.partition_effect(commands[1], (start, size), label)
        current = self.await_partition_view(self.refresh_partitions(), (start, size))
        children = [x for x in current.children if x.start == start and x.size == size]
        if len(children) != 1 or len(current.children) != 1:
            raise runtime_errors.CheckError("New partition topology/start/length differs from planned range")
        child = dataclasses.asdict(children[0])
        view = command_builders.scratch_view_command(self.device.path)
        first_view = self.required(view, timeout=30)
        completion_checks.require_scratch_view(first_view, self.evidence.target, child)
        storage_state.validate_scratch_binding(children[0], self.gate().children)
        guard = self.smart_source(self.probe.last_smart)
        self.evidence.source(guard, successful=False, since=first_view.provenance.finished_monotonic)
        self._stage_sources.append(guard)
        recovered = [proof for proof in (label, partition) if proof]
        if recovered:
            final = self.observe_gpt((start, size))
            if any(proof["disk_id"] != final["disk_id"] for proof in recovered):
                raise runtime_errors.IdentityConflict("Scratch table changed after a settled deadline")
            # mkpart may legitimately change the recovered empty label. A
            # recovered populated table must still describe the same bytes.
            if partition and partition["media_sha256"] != final["media_sha256"]:
                raise runtime_errors.CheckError("Recovered scratch GPT bytes changed before preparation completed")
        final_view = self.required(view, timeout=30)
        completion_checks.require_scratch_view(final_view, self.evidence.target, child)
        self.watch_target(force=True)
        self.partition = children[0]
        self.ui.say("Verified scratch partition %s: offset=%s length=%s" % (self.partition.path, start, size), minimum='verbose')
        self.outcome.final_state = "temporary GPT/partition exists; cleanup not yet verified"
        details = {"child": child, "kernel_views": [[item.stdout, item.stderr] for item in (first_view, final_view)],
                   "health_observation": [guard.stdout, guard.stderr], "temperature_limit": self._temperature_ceiling}
        if recovered:
            details["reconciled_gpt"] = recovered
        self.operation_proof("prepare", "scratch-topology-verified", details)

    def surface_run(self, argv):
        """Repeat a pure local interruption from this invocation's verified prefix.

        No interrupted bytes are credited. Native recovery dispatch independently
        checks the exact original command, target epoch and settled worker.
        """
        session = getattr(self.runner, "surface_session", None)
        if session:
            session.check_dispatch(surface_recovery.extent(argv, self.device.logical))
        try:
            return self.required(argv), []
        except runtime_errors.CheckError as first:
            original = getattr(first, "command_result", None)
            finding = next((row for row in self.outcome.findings if row["id"] == getattr(first, "finding_id", None)), None)
            if finding is None or finding["category"] != "surface-interruption":
                raise
            scope = surface_recovery.extent(argv, self.device.logical)
            kind = "persist" if scope.mode == "zero" else "compare" if scope.mode == "compare" else "read"
            prefix = self.evidence.verified_prefix(self.active_step.key, kind)
            # Sparse and repeated traversals have no single stage-wide
            # frontier. An exact retry is independently validated by dispatch.
            exact = session and (session.remaining is not None or session.progress.area != "full" or session.progress.started > 1)
            replacement = list(argv) if exact else surface_recovery.resume_command(argv, self.device.logical, prefix)
            resumed = surface_recovery.extent(replacement, self.device.logical)
            route = self.recovery.route("surface-resume", original, repr(self.device.identity()),
                "Repeat the settled interrupted %s range from byte %s through %s, within the existing reviewed procedure. Prior unverified bytes do not count." %
                (scope.mode, resumed.offset, resumed.offset + resumed.length - 1))
            if route.kind != "surface-resume":
                raise
            failed = first
            # Keep each owned result alive until coverage and persistence
            # allow independent closure, including a second interrupted try.
            findings = [(finding, original)]
            while True:
                try:
                    self.ui.say("Proposed recovery: %s at byte %s, including %s bytes of accepted overlap; rechecking the target before retry." %
                        (scope.mode, resumed.offset, scope.offset - resumed.offset), "RECOVERY")
                    result = self.recovery.dispatch(route, replacement, lambda: self.required(replacement),
                                                    before_launch=self.gate)
                except dispatch.RecoveryDenied as exc:
                    self.outcome.diagnostic_notes.append(str(exc))
                    raise failed
                except runtime_errors.CheckError as exc:
                    new = next((row for row in self.outcome.findings if row["id"] == getattr(exc, "finding_id", None)), None)
                    if new is None or new["category"] != "surface-interruption":
                        raise
                    findings.append((new, exc.command_result))
                    failed = exc
                    continue
                return result, findings

    def close_surface_recovery(self, result, findings):
        for finding, source in findings:
            self.evidence.source(source, successful=False)
            self.resolve_finding(finding, "The admitted replacement proved its exact range and any required persistence; the original interruption remains recorded",
                                 dict(command_contracts.command_evidence(result), remedy="settled-surface-resume"))

    @contextlib.contextmanager
    def keep_completed_traversal(self):
        """Run the normal proof checks if a later traversal stopped before dispatch."""
        try:
            yield
        except runtime_errors.SurfaceFinished:
            session = self.runner.surface_session
            if (not session or not session.full or session.issues() or self.outcome.partial_io_unknown
                    or not self.evidence.current_host_pass(session.progress.stage)):
                raise
            session.summary(final=True)

    def surface_checkpoints(self, size, label):
        session = getattr(self.runner, "surface_session", None)
        if session is not None:
            yield from session.checkpoints(size, label)
            return
        ranges = command_builders.checkpoint_ranges(size, self.device.logical)
        for number, (offset, length) in enumerate(ranges, 1):
            if len(ranges) > 1:
                self.ui.event("surface.checkpoint", {"label": label, "index": number,
                    "count": len(ranges), "offset": offset, "length": length, "total": size}, "debug")
            yield offset, length

    def expected_zero_current(self, offset, size):
        return all(any(lo <= offset and offset + size <= hi
                       for lo, hi in self.evidence.stage_current_ranges("zero", kind))
                   for kind in ("write", "persist"))

    def checkpoint_credit(self, mode, offset, size):
        return sum(max(0, min(hi, offset + size) - max(lo, offset))
                   for lo, hi in self.evidence.stage_current_ranges(mode, mode))

    def fio(self, target, offset, size, mode):
        # Recovery can leave a gap. Only the current generation earns credit.
        total_read = 0
        for argv, length in command_builders.fio_commands(self.device, target, offset, size, mode, self.config):
            self.gate()
            if mode == "compare" and not self.expected_zero_current(offset, size):
                raise runtime_errors.CheckError("Comparison requires current write and persistence evidence")
            try:
                result, recoveries = self.surface_run(argv)
            except runtime_errors.CheckError as error:
                original = getattr(error, "command_result", None)
                finding = next((f for f in self.outcome.findings if f["id"] == getattr(error, "finding_id", None)), None)
                if mode == "compare" and finding is not None and read_recovery.recover(self, original, finding, target):
                    continue
                raise
            scope = surface_recovery.extent(result.argv, self.device.logical)
            length = scope.length
            try:
                data = command_output.parse_fio_result(result)
                read_bytes, write_bytes = command_builders.fio_coverage(data, length, mode)
            except runtime_errors.CheckError as error:
                finding = self.surface_count_gap(result, error)
                if mode == "compare" and read_recovery.recover(self, result, finding, target):
                    continue
                raise
            if mode == "sample":
                self._sample_read_rate = surface_work.observed_read_rate(data, read_bytes) or self._sample_read_rate
            if mode != "compare" or self.evidence.open_findings() or recoveries:
                for line in command_output.fio_result_lines(data):
                    self.ui.text(line, minimum='verbose')
            total_read += read_bytes
            absolute = scope.offset + (self.partition.start if self.partition is not None and target == self.part_target() else 0)
            self.record_range("compare", absolute, read_bytes, result, target)
            self.record_range("read", absolute, read_bytes, result, target)
            if write_bytes:
                write = self.record_range("write", absolute, write_bytes, result, target)
                barriers = self.flush(target)
                self.record_range("persist", absolute, write_bytes, barriers, target, dependencies=(write["id"],))
            self.close_surface_recovery(result, recoveries)
        if mode == "compare":
            total_read = self.checkpoint_credit(mode, offset, size)
            if total_read != size:
                self.ui.say("Comparison incomplete at byte %s: %s / %s bytes compared, %s unverified" %
                            (offset, total_read, size, size - total_read), "WARN", minimum="concise")
            elif self.evidence.open_findings() or self.outcome.findings:
                self.ui.say("Zero comparison verified for bytes %s through %s" %
                            (offset, offset + size - 1), "PASS", minimum="concise")
            return
        self.ui.say("Sample verified (%s bytes compared)" % format(total_read, ','), "PASS", minimum='concise')

    def surface_count_gap(self, source, error):
        """Preserve status-zero but unproved workload results as owned gaps."""
        finding = self.finding("surface-count", "Native result does not establish the exact workload predicate",
                               evidence=command_contracts.command_evidence(source))
        self._stage_sources = [item for item in self._stage_sources if item is not source]
        error.command_result, error.finding_id = source, finding["id"]
        return finding

    def filesystem(self):
        self.gate()
        part = self.part_target()
        self.required(command_builders.mkfs_command(part, self.config), timeout=300)
        self.flush(part)
        self.exact_check(command_builders.fsck_command(part), 300, "verification-repeat", self.gate,
                         "read-only filesystem check")
        self.operation_proof("filesystem", "filesystem-checked", {"endpoint": part, "parent_endpoint": self.target(), "filesystem": "ext4"})

    def teardown(self):
        self.gate()
        part = self.part_target()
        self.flush(part)
        # Both persistence commands can block. Recheck the child identity and
        # consumer state at the subsequent mutation boundary, on every path.
        self.gate()
        self.required(command_builders.wipe_command(part), timeout=120)
        self.flush(part)
        self.close_child_pins()
        self.gate()
        # Only this reviewed parent-cleanup transition may remove the expected
        # scratch node. Live identity/consumer checks continue throughout; any
        # error retains the pending state and prevents another workload gate.
        self._topology_pending = True
        self.required(command_builders.wipe_command(self.target()), timeout=120)
        self.flush()
        details = {"children": [], "signatures": [], "topology": "paired-parent-view"}
        recovery = None
        current = self.await_partition_view(self.pending_parent_state(), None)
        if current.children:
            # Do not notify an already-converged kernel view. A surviving
            # exact scratch child can still use the approved refresh backend.
            storage_state.validate_scratch_binding(self.partition, current.children)
            refresh = command_builders.partition_refresh_command(self.target(), self.config)
            try:
                self.required(refresh, timeout=30)
            except runtime_errors.CheckError as error:
                failed = getattr(error, "command_result", None)
                if (not completion_checks.clean_refresh_timeout(failed, self.target())
                        or not self.config.retries or self.config.recovery == "stop"):
                    raise
                observed = self.evidence.source(failed, successful=False)
                details["refresh_timeout"] = observed["command_id"]
                recovery = self.recovery.route("layout-observation", failed, repr(self.device.identity()),
                    "The notification deadline elapsed. Verify empty topology and signatures without repeating the notification.")
                self.recovery.authorize(recovery)
                self.ui.say(recovery.reason, "RECOVERY")
            current = self.await_partition_view(self.pending_parent_state(), None)
        if current.children:
            raise runtime_errors.CheckError("Partition children remain after requested cleanup")
        view = command_builders.cleanup_view_command(self.device.path)
        def observation_timeout():
            if recovery is None:
                return 30
            self.recovery.require_eligible(recovery)
            return self.recovery.timeout(recovery, 30)

        first_view = self.required(view, timeout=observation_timeout())
        completion_checks.require_empty_parent_view(first_view, self.evidence.target)
        signature_query = command_builders.wipe_command(self.target(), True)
        inspection = (self.required(signature_query, timeout=observation_timeout()) if recovery else
                      self.exact_check(signature_query, 30, "verification-repeat", self.verify_cleanup_target,
                                       "parent signature inspection"))
        completion_checks.require_empty_signatures(inspection)
        self.verify_cleanup_target()
        final_view = self.required(view, timeout=observation_timeout())
        completion_checks.require_empty_parent_view(final_view, self.evidence.target)
        if recovery:
            self.recovery.require_eligible(recovery)
            details["refresh_observations"] = [[item.stdout, item.stderr] for item in (first_view, inspection, final_view)]
        self.operation_proof("teardown", "cleanup-observed", details)
        if recovery:
            # The source registry is weak. Keep the failed actor receipt for
            # ledger acceptance without including it among successful sources.
            self._stage_proof["failed_refresh"] = failed

    def close_child_pins(self):
        # A child block FD can keep a partition in use during BLKRRPART.
        # Close it AFTER writeback and BEFORE replacing the parent table.
        for path, fdpath in list(self.pinned.items()):
            if path != self.device.path:
                fd = int(fdpath.rsplit("/", 1)[-1])
                self.runner.pass_fds.remove(fd)
                self.fds.remove(fd)
                self._close_target_fd(fd)

    def _close_target_fd(self, fd):
        """Do not let an old path binding follow a reused descriptor number."""
        endpoint = "/proc/self/fd/%s" % fd
        path = next((path for path, name in self.pinned.items() if name == endpoint), None)
        os.close(fd)
        if path is not None:
            del self.pinned[path]
            self.ui.event("target.unpin", {"endpoint": endpoint, "path": path,
                          "binding_epoch": self.evidence.target.epoch}, "debug")

    def incident_notice(self, item, state, reason, **extra):
        item.state, item.reason = state, reason
        if state == "correcting":
            start, length = extra.get("correction_start"), extra.get("correction_bytes")
            # Presentation copies the recorded precise intent only. The
            # independent dispatch/closure validators still own all authority.
            item.correction_range = ((start, length) if type(start) is int and type(length) is int
                                     and item.start <= start < start + length <= item.end else ())
        info = {"id": item.identifier, "state": state, "reason": reason,
                "range_start": item.start, "range_bytes": item.end - item.start,
                "round": item.rounds, "round_limit": self.fault_budget.round_limit(item),
                "remaining_seconds": self.fault_budget.remaining(item)}
        info.update(extra)
        if item.linked:
            info.update(trend=item.trend, linked_incidents=[
                {"id": row.identifier, "trend": row.trend, "range_start": row.start,
                 "range_bytes": row.end - row.start} for row in item.linked])
        self.ui.event("incident.transition", info, "debug")
        # Keep the interrupt screen on the same transition as the event.
        # A previous operation's next action expires at the stage boundary.
        self._incident_display = (self.active_step, item, extra.get("next_action", ""))

    def status_context(self):
        step = self.active_step.key if self.active_step else ""
        kind = {"zero": "persist", "read": "read", "compare": "compare"}.get(step)
        confirmed = 0
        if kind:
            current = getattr(self.evidence, "stage_current_ranges", None)
            ranges = current(step, kind) if current else self.evidence._stage_ranges.get((step, kind), ())
            confirmed = result_model.coverage_bytes(ranges)
        owner, item, next_action = self._incident_display
        row = {"stage": self.active_step.title if self.active_step else "Procedure boundary",
               "confirmed_bytes": confirmed, "total_bytes": self.device.size if kind else 0,
               "holes_bytes": max(0, self.device.size - confirmed) if kind else 0}
        if owner is self.active_step and item and item.state not in ("recovered", "remediated"):
            row.update(incident_id=item.identifier, reason=item.reason)
            action = getattr(self, "_probe_wait", "") or next_action
            if item.state != "unresolved":
                row.update(round=item.rounds, round_limit=self.fault_budget.round_limit(item),
                           remaining_seconds=self.fault_budget.remaining(item))
                action = action or "Complete the current verification"
            if action:
                row["next_action"] = action
            if item.state == "correcting" and item.correction_range:
                row.update(correction_start=item.correction_range[0], correction_bytes=item.correction_range[1])
        return row

    def fault_read_result(self, result, target, *, start=None, length=None):
        """Accept exact proof from one independently owned completed read."""
        from . import completion_checks
        self.evidence.source(result)
        scope = surface_recovery.extent(result.argv, self.device.logical)
        if scope.endpoint != target or start is not None and scope.offset != start or length is not None and scope.length != length:
            raise runtime_errors.CheckError("Read proof changed its exact request")
        kind = "compare" if scope.mode == "compare" else "read"
        completion_checks.validate_range_completion(kind, scope.offset, scope.length, [result],
            {"endpoint": target, "parent_endpoint": target, "base_offset": 0,
             "extent": self.device.size}, self.evidence.target)
        return scope

    @contextlib.contextmanager
    def controller_turn(self, item=None, *, layout=""):
        """Pace one probe or one layout transition. Check authority after admission."""
        if (item is None) != (layout in ("prepare", "teardown")):
            raise runtime_errors.SupervisionError("Missing or conflicting controller queue role")
        queue = ownership_locks.layout_turn if layout else ownership_locks.probe_turn
        identity = "layout-" + layout if layout else item.identifier
        label = "partition update" if layout else "probe"
        started = time.monotonic()
        with queue(self.device, self.runner.simulated) as turn:
            if turn is None:
                if not self.runner.simulated:
                    self.ui.event("incident.controller", {"id": identity, "state": "topology-unavailable"}, "debug")
                yield
                return
            last_notice = None
            backoff = ownership_locks.ProbeBackoff()
            try:
                while True:
                    ahead = turn.ahead()
                    if ahead == 0:
                        break
                    control_state._raise_if_session_stopped(self.runner)
                    if item is not None:
                        allowed = self.fault_budget.eligibility(item)
                        if not allowed.allowed:
                            self.incident_notice(item, "unresolved", allowed.reason, reason_code=allowed.reason_code)
                            raise dispatch.RecoveryDenied(allowed.reason)
                    now = time.monotonic()
                    self._probe_wait = "Waiting for a shared controller " + label + " turn"
                    if last_notice is None or now - last_notice >= 15:
                        self.ui.event("incident.controller", {"id": identity, "state": "queued",
                            "ahead": ahead, "queue_seconds": now - started}, "debug")
                        self.ui.progress(self._probe_wait + " | %.1fs elapsed | ETA unavailable" % (now - started))
                        last_notice = now
                    self.watch_target()
                    delay = backoff.next_delay(ahead, getattr(turn, "ticket", ""))
                    if item is not None:
                        delay = min(delay, self.fault_budget.remaining(item))
                    self.idle_wait(delay, self._probe_wait)
            finally:
                self._probe_wait = ""
            self.ui.event("incident.controller", {"id": identity, "state": "admitted",
                "queue_seconds": time.monotonic() - started, "scope": ownership_locks.controller_scope(self.device)}, "debug")
            control_state._raise_if_session_stopped(self.runner)
            if turn.fd is not None:
                self.runner.pass_fds.append(turn.fd)
            try:
                yield
            finally:
                if turn.fd is not None:
                    self.runner.pass_fds.remove(turn.fd)

    def fault_read_attempt(self, item, route, original, start, length):
        """Dispatch one bounded same-effect read, with no recursive recovery."""
        cmd = surface_recovery.incident_subread(original.argv, self.device.logical, start, length)
        with self.controller_turn(item):
            # Admission follows the wait. A queue slot grants no fresh budget.
            seconds = self.transfer_timeout(length)
            route.deadline_monotonic = time.monotonic() + self.fault_budget.remaining(item, action_seconds=seconds)
            self.recovery.require_eligible(route)
            if self.runner.firmware_actor or self.runner.stop_reason or self.runner.quit_confirmed or self.ui.audit_failed:
                raise dispatch.RecoveryDenied("Probe blocked by firmware, stop request or evidence loss")
            self.fault_budget.charge(item)
            self.incident_notice(item, "checking", "Verifying the affected read range", next_action="Fresh exact read")
            result = self.recovery.dispatch(route, cmd,
                lambda: self.runner.run(cmd, timeout=self.recovery.timeout(
                    route, self.fault_budget.request(item, seconds))),
                before_launch=self.gate, repeat_reason="Independent exact range confirmation")
        self.watch_target(force=True)
        item.sources.append(result.provenance.command_id)
        item.live_reads.append(result)
        # Exact success, a provable short transfer, and malformed evidence
        # are distinct. Never let a later successful retry erase the last.
        if result.returncode == 0 and not command_output.native_warning_lines(result):
            try:
                self.fault_read_result(result, self.target(), start=start, length=length)
            except runtime_errors.CheckError:
                pass
            else:
                return result, True
        if surface_recovery.incident_read_eligible(result, self.device.logical, self.runner):
            return result, False
        reason = "Replacement read has unverified transfer evidence or an unresolved cause"
        self.finding("surface-count" if result.returncode == 0 else command_contracts.command_failure_kind(result),
                     reason, evidence=command_contracts.command_evidence(result))
        if "path-or-media" in command_contracts.command_failure_causes(result):
            self.outcome.path_fault = True
        raise runtime_errors.CheckError(reason)

    def dd_read(self, target, size, count_full=True):
        # Direct helper callers retain one exact range; an approved full-read
        # stage uses checkpoints so a stopped worker need not repeat the disk.
        ranges = (self.surface_checkpoints(size, "Full read")
                  if self.active_step is not None and self.active_step.key == "read" and count_full
                  else ((0, size),))
        for checkpoint, count in ranges:
            for argv, length in command_builders.read_commands(self.device, self.config, target, count, checkpoint):
                self.read_extent(argv, length, target, count_full)
        if self.active_step is not None and self.active_step.key == "read" and count_full:
            accepted = result_model.coverage_bytes(self.evidence.stage_current_ranges("read", "read"))
            if accepted == size:
                self.ui.say("Exact direct-read coverage: %s bytes" % size, "PASS")
            else:
                self.ui.say("Exact direct-read coverage: %s / %s bytes; %s bytes unverified" %
                            (accepted, size, size - accepted), "WARN")
        else:
            self.ui.say("Exact direct-read coverage: %s bytes" % size, "PASS")

    def read_extent(self, argv, length, target, count_full):
        recovered_finding = None
        recoveries = []
        if self.read_backend_fallback and Path(argv[0]).name == "fio":
            argv = ["--ioengine=psync" if x.startswith("--ioengine=") else "--iodepth=1" if x.startswith("--iodepth=") else x for x in argv]
        self.gate()
        try:
            result, recoveries = self.surface_run(argv)
        except runtime_errors.CheckError as exc:
            failed = getattr(exc, "command_result", None)
            if not command_contracts.fio_read_initialization_rejected(argv, failed, self.runner):
                finding = next((f for f in self.outcome.findings if f["id"] == getattr(exc, "finding_id", None)), None)
                if finding is not None and count_full and read_recovery.recover(self, failed, finding, target):
                    return
                raise
            if self.config.read_engine_policy == "strict":
                reason = ("Strict read-engine selection: initialization was rejected before transfer; "
                          "a synchronous fallback is not authorized. The failed range remains uncredited.")
                self.ui.say(reason, "WARN")
                self.outcome.diagnostic_notes.append(reason)
                raise
            if "psync" not in self.config.tool_features.get("fio_engines", ()):
                reason = ("Read-only initialization was rejected; no verified synchronous engine is available. "
                          "The failed range remains uncredited.")
                self.ui.say(reason, "WARN")
                self.outcome.diagnostic_notes.append(reason)
                raise
            recovered_finding = next((finding for finding in self.outcome.findings
                                      if finding["id"] == getattr(exc, "finding_id", None)), None)
            if recovered_finding is None:
                raise
            alternative = ["--ioengine=psync" if x.startswith("--ioengine=") else "--iodepth=1" if x.startswith("--iodepth=") else x for x in argv]
            route = self.recovery.route("read-engine", failed, repr(self.device.identity()),
                "Async initialization was rejected. Retry the same read-only range with psync/depth 1; no writes are added.")
            try:
                result = self.recovery.dispatch(route, alternative, lambda: self.required(alternative), before_launch=self.gate)
            except dispatch.RecoveryDenied as denied:
                self.outcome.diagnostic_notes.append(str(denied))
                raise exc
            self.ui.say("Async read initialization was rejected. Retried the same read-only range with psync/depth 1; no writes are added.", "RECOVERY")
            self.read_backend_fallback = True
        try:
            scope = self.fault_read_result(result, target)
        except runtime_errors.CheckError:
            finding = self.finding("surface-count", "Native status did not establish exact read coverage",
                                   evidence=command_contracts.command_evidence(result))
            if count_full and read_recovery.recover(self, result, finding, target):
                return
            raise
        length, completed_offset = scope.length, scope.offset
        if result.argv[0] == "fio" and (self.outcome.findings or not getattr(self.runner, "surface_session", None)):
            data = command_output.parse_fio_result(result)
            for line in command_output.fio_result_lines(data):
                self.ui.text(line, minimum='verbose')
        if recovered_finding is not None:
            self.resolve_finding(recovered_finding, "Equivalent synchronous read proved the exact approved range after asynchronous initialization was rejected",
                                 dict(command_contracts.command_evidence(result), remedy="compatibility", range_start=completed_offset, range_bytes=length))
        if count_full:
            self.record_range("read", completed_offset, length, result, target)
        self.close_surface_recovery(result, recoveries)
        self.ui.event("backend.read_range", {"backend": Path(result.argv[0]).name,
            "engine": next((arg.split("=", 1)[1] for arg in result.argv if arg.startswith("--ioengine=")), ""),
            "offset": completed_offset, "bytes": length, "status": "exact-range-validated",
            "counted_full_read": bool(count_full), "simulated": self.runner.simulated,
            "runtime_usable_for_this_range": None if self.runner.simulated else True,
            "physical_qualification": False}, "debug",
            result.provenance.command_id if result.provenance else "")

    def zero(self):
        with self.keep_completed_traversal():
            for offset, length in self.surface_checkpoints(self.device.size, "Full zero write"):
                self.gate()
                result, recoveries = self.surface_run(command_builders.zero_range_command(self.device, self.target(), offset, length))
                scope = surface_recovery.extent(result.argv, self.device.logical)
                if command_output.dd_transfer_count(result, scope.length) != scope.length:
                    error = runtime_errors.CheckError("Zero write did not prove exact requested checkpoint coverage")
                    self.surface_count_gap(result, error)
                    raise error
                write = self.record_range("write", scope.offset, scope.length, result)
                barriers = self.flush()
                self.record_range("persist", scope.offset, scope.length, barriers, dependencies=(write["id"],))
                self.close_surface_recovery(result, recoveries)
        self.outcome.full_written_bytes = self.device.size
        self.outcome.final_state = "unpartitioned; full exposed range zero-written and persistence barriers completed; no full readback claimed"
        self.operation_proof("zero", "full-write-persisted")

    def retain_post_report(self, obj, issues, *, final):
        """Both the identity recheck and final read contribute, even if they disagree."""
        health = health_observation.decode_health(obj)
        if any(x in issues for x in ("invalid invocation", "device open/identity failed", "a command failed")):
            bucket = self.outcome.limitations if self.policy.profile == "inventory" else self.outcome.failures
            bucket.append("Final SMART evidence has command/identity errors: " + "; ".join(issues))
        if ("current attribute threshold failure" in issues or
                "current health failure" in issues and not disk_health.thermal_only_health(health)):
            self.outcome.failures.append("Final SMART status reports current failure")
        if any(x in issues for x in ("historical threshold failure", "historical error records", "self-test failure records")):
            self.outcome.warnings.append("SMART history requires interpretation: " + "; ".join(issues))
        unexpected = [issue for issue in issues
                      if issue not in disk_health.runtime_smart_issues_allowed(health, self.config, final=True)]
        if not final and unexpected and not self.device.diagnostic_gap:
            self.outcome.limitations.append("Final assessment query: " + "; ".join(unexpected))
        failures, warnings = self.retain_health_delta(health, self.baseline, final=final,
            complete=bool(obj) and not unexpected and "current health failure" not in issues)
        if not final and disk_health.selftest_state(obj, self.device.protocol)[0] is True:
            raise runtime_errors.TargetStateStop("consumer-conflict", "Final observation found an active firmware test")
        return health, failures, warnings

    def _post_sample(self):
        self.outcome.final_health = {}
        discovery = None
        if self.policy.profile != "inventory":
            current, discovery = self.bound_discovery()
            if discovery is not None:
                self.retain_post_report(self.probe.last_smart, self.probe.last_smart_issues, final=False)
            else:
                self.outcome.limitations.append("Final identity recheck lacked health telemetry")
            if current.selftest_active is True:
                raise runtime_errors.TargetStateStop("consumer-conflict", "Final discovery found an active firmware test")
            obj = self.checked_smart(final=True)
            issues = getattr(self.probe, "last_smart_issues", [])
        else:
            with self.ui.native_purpose('Final health read'):
                obj, issues = self.probe.smart(self.device)
        final_source = self.smart_source(obj)
        if final_source is None:
            # Inventory diagnostics may retain the attempted command but not
            # attribute an unbound response to this target's health.
            obj = {}
        if (issues or not obj) and hasattr(self.runner, "show_diagnostics"):
            self.runner.show_diagnostics()
        if not obj:
            self.outcome.limitations.append("Final health telemetry unavailable")
        final, failures, warnings = self.retain_post_report(obj, issues, final=True)
        self.outcome.final_health = final
        attempts = getattr(self.probe, "last_smart_query", {}).get("attempts", [])
        if issues and attempts:
            samples = [attempt for attempt in attempts if isinstance(attempt, dict)]
            counters = [attempt.get("health", {}).get("scsi_non_medium_errors") for attempt in samples]
            if any(type(value) is int for value in counters):
                observation = "Final diagnostic observations (non-medium counter; query, status): " + "; ".join(
                    "%s (%s, exit %s)" % ("not reported" if value is None else value,
                    shlex.join(attempt.get("request", ())), attempt.get("status")) for attempt, value in zip(samples, counters))
                self.outcome.diagnostic_notes.append(observation)
                self.ui.text(observation, minimum="normal")
            for issue in issues:
                if issue.startswith("SCSI idle state unresolved"):
                    self.outcome.limitations.append(issue)
        self.present_smart(obj, "Final SMART / health evidence")
        comparison = "; ".join(failures + warnings) or "no new issue found in the checked fields"
        if not failures and not warnings and (self.outcome.media_failed or self.outcome.path_fault):
            comparison = "latest read clear. Earlier adverse evidence still applies"
        self.ui.text("Health comparison: " + comparison, minimum='concise')
        if self.policy.profile != "inventory" and obj:
            # Preserve the health evidence above even if we cannot establish
            # idle. Neither observation may hide a competing controller task.
            statuses = (current.selftest_active, disk_health.selftest_state(obj, self.device.protocol)[0])
            if any(state is True for state in statuses):
                raise runtime_errors.TargetStateStop("consumer-conflict", "Final observation found an active firmware test")
            if None in statuses and self.device.selftest_supported is not False:
                if not self.outcome.media_failed:
                    raise runtime_errors.TargetStateStop("observer-unavailable", "Final firmware activity is uncertain")
                # A positive, attributable failure still stands. No later
                # diagnostic workload, automatic removal or approval is due.
                self.outcome.limitations.append("Final firmware activity is uncertain. Confirm idle before removal.")
                self._post_only = True
        return obj, issues, final_source, discovery

    def post(self):
        """One post obligation may require several independent observations."""
        if not self._post_only and any(step.key == "remove" for step in self.plan):
            self.prepare_removal()
        previous = None
        diagnostics_due = not self._post_only
        while True:
            obj, issues, source, discovery = self._post_sample()
            if not self._post_only:
                self.investigate_health(obj)
            if diagnostics_due and not self._post_only:
                # Supplemental queries may lead to a material follow-up. Count
                # that work before accepting the final sample, without replaying
                # the whole diagnostic set on a refresh.
                self.diagnostics()
                diagnostics_due = False
            identifier = source.provenance.command_id if source is not None else ""
            position, material = (completion_checks.final_observation_order(
                self.runner.observations, identifier) if identifier else (0, 0))
            if not identifier or position > material:
                break
            if position == previous:
                raise runtime_errors.CheckError("A repeated stale observation cannot establish final health")
            previous = position
            self.ui.event("health.superseded", {"source": identifier, "sequence": position,
                          "last_material": material}, "debug")
            self.outcome.final_health = {}
            control_state._raise_if_session_stopped(self.runner)
            plan_model.validate_approved_plan(self.device, self.base_config, self.policy, self.plan)
            log_backing.checkpoint_log(self.ui, self.device, self.runner)
            if (self.runner.active is not None or self.runner.blocked_reason or self.outcome.stopped_unsafe
                    or self.runner.firmware_actor or self.runner.internal_actor or self.ui.audit_failed):
                raise runtime_errors.CheckError("Cannot refresh health without settled custody")
        self.kernel_evidence()
        self.operation_proof("post", "health-delta-assessed", {
            "health_available": source is not None, "issues": list(issues),
            "health_source_id": identifier, "source_sequence": position,
            "last_material_sequence": material, "plan_sha256": self.base_config.approved_plan_digest,
            "observation_state": "current" if identifier else "attempted-unavailable"},
            [item for item in (discovery, source) if item is not None])

    def capture_kernel_context(self):
        """Capture host-only journal boundaries; never clear the shared kernel log."""
        if self.runner.simulated or self.kernel_context:
            return
        try:
            def host_context():
                boot = value_parsing.read_text("/proc/sys/kernel/random/boot_id").strip().replace("-", "")
                if not re.fullmatch(r"[0-9a-f]{32}", boot):
                    raise runtime_errors.CheckError("Host boot identifier unavailable")
                clock = getattr(time, "CLOCK_MONOTONIC", None)
                stamp = int(time.clock_gettime(clock) * 1000000) if clock is not None else None
                return {"boot_id": boot, "start_us": stamp, "cursor": ""}
            self.kernel_context = self.runner.local_io("Recording kernel evidence boundary", host_context, timeout=15)
            if self.config.command_backends.get("kernel", "journalctl") == "journalctl" and self.runner.available("journalctl"):
                result = self.runner.run(["journalctl", "--dmesg", "--no-pager", "--show-cursor", "-n", "0", "-o", "json"], timeout=15, display=False)
                if result.interrupted or result.timed_out:
                    raise runtime_errors.Cancelled("Kernel boundary query interrupted; no workload started")
                if result.returncode == 0 and not result.truncated and not result.stderr.strip():
                    cursor = command_output.journal_cursor(result.stdout)
                    if cursor:
                        self.kernel_context["cursor"] = cursor
                        self._kernel_boundary_observation = result
            if not self.kernel_context.get("cursor"):
                self.outcome.optional_gaps.append("Kernel cursor unavailable; the bounded time-window fallback may omit events after wall-clock changes")
        except runtime_errors.Cancelled:
            raise
        except (runtime_errors.CheckError, OSError, ValueError, AttributeError) as exc:
            self.outcome.optional_gaps.append("Kernel interval boundary unavailable: " + str(exc))

    def kernel_evidence(self):
        self._kernel_observation = None
        backend = self.config.command_backends.get("kernel", "journalctl")
        if self.runner.simulated:
            return
        if not self.runner.available(backend):
            self.outcome.optional_gaps.append("Supplementary kernel interval evidence unavailable through " + backend)
            return
        if self.device.identity() != self.kernel_epoch:
            self.outcome.stopped_unsafe = True
            raise runtime_errors.IdentityConflict("Target identity changed; kernel events cannot be attributed to the approved epoch")
        context = self.kernel_context
        structured = backend == "journalctl" and bool(context.get("cursor"))
        argv = (["journalctl", "--dmesg", "--boot=" + context["boot_id"],
                 "--after-cursor=" + context["cursor"], "--no-pager", "-o", "json"] if structured
                else command_builders.kernel_interval_command(self.kernel_since, backend))
        result = self.optional(argv)
        if (structured and result and result.returncode != 0
                and not command_contracts.compatibility_rejection(result, argv, runner=self.runner)):
            owner = self.evidence.warning_for_command(getattr(result.provenance, "command_id", None))
            argv = command_builders.kernel_interval_command(self.kernel_since, backend)
            route = self.recovery.route("kernel-syntax", result, repr(self.device.identity()),
                "Collect the bounded kernel time interval after cursor syntax was rejected; clock-change limits remain explicit.")
            try:
                result = self.recovery.dispatch(route, argv, lambda: self.optional(argv))
            except dispatch.RecoveryDenied as exc:
                self.outcome.diagnostic_notes.append(str(exc))
                return
            self.ui.say("Journal cursor query was rejected. Using the bounded time interval; event coverage may be incomplete after clock changes.", "RECOVERY")
            structured = False
            self.outcome.optional_gaps.append("Kernel cursor query unavailable; time-window fallback used with explicitly limited interval evidence")
            if result and result.returncode == 0 and owner is not None:
                self.resolve_finding(owner, "Equivalent bounded kernel report collected; cursor-specific limitation remains supplementary",
                    dict(command_contracts.command_evidence(result), remedy="compatibility"))
        if not result or result.returncode != 0:
            return
        records, gaps = storage_state.kernel_records(result.stdout, context.get("boot_id", ""), context.get("start_us"), structured)
        self.outcome.optional_gaps += gaps
        if (structured and list(result.argv) == argv and not gaps and not result.stderr.strip() and not result.truncated
                and not result.interrupted and not result.timed_out and not result.skipped
                and context.get("boot_id") and context.get("cursor")
                and getattr(result, "provenance", None) is not None):
            try:
                self.evidence.source(result, successful=True)
            except runtime_errors.CheckError:
                pass  # An unowned or incomplete observation cannot support incident closure.
            else:
                self._kernel_observation = result
        if not records:
            self.outcome.optional_gaps.append("No attributable retained kernel entries in this interval; absence is not proof no transport event occurred")
        count_other = 0
        pairs = storage_state.scsi_diagnostic_pairs(records, self.device,
            getattr(self.runner, "observations", ()), context.get("boot_id", "")) if structured and not gaps else ()
        paired = {pair.first: pair for pair in pairs}
        companion = {pair.last for pair in pairs if pair.last != pair.first}
        media = storage_state.scsi_media_incidents(records, self.device,
            getattr(self.runner, "observations", ()), context.get("boot_id", ""),
            getattr(self.evidence.target, "epoch", None), self.pinned.get(self.device.path)) if structured else ()
        media_first = {group.indices[0]: group for group in media}
        media_companion = {index for group in media for index in group.indices[1:]}
        for index, record in enumerate(records):
            if index in companion or index in media_companion:
                continue
            group = media_first.get(index)
            if group is not None:
                native = [records[position] for position in group.indices]
                keys = [item["cursor"] if item["cursor"] and not item.get("cursor_conflict")
                        else hashlib.sha256(json.dumps(item, sort_keys=True, ensure_ascii=False).encode("utf-8", "replace")).hexdigest()
                        for item in native]
                if all(key in self.kernel_seen for key in keys):
                    continue
                self.kernel_seen.update(keys)
                evidence = dict(dataclasses.asdict(group), records=native, scope="target")
                message = "Kernel reports a medium error for a bounded target request; physical cause remains unresolved"
                self.finding("media", message, "open-required", evidence=evidence)
                if "connection" in group.causes:
                    self.outcome.path_fault = True
                    self.finding("connection", "Medium-error request also reports a host/driver path cause",
                                 "open-required", evidence=evidence)
                self.ui.say(message, "WARN")
                continue
            pair = paired.get(index)
            if pair is not None:
                detail = records[pair.last]
                pair_key = record["cursor"] if record["cursor"] and not record.get("cursor_conflict") else hashlib.sha256(
                    json.dumps(record, sort_keys=True, ensure_ascii=False).encode("utf-8", "replace")).hexdigest()
                if pair_key in self.kernel_seen:
                    continue
                self.kernel_seen.add(pair_key)
                evidence = {"pair": dataclasses.asdict(pair), "records": [record] if pair.last == index else [record, detail]}
                message = ("Recovered SCSI error paired with unavailable defect-list diagnostic; "
                           "command/counter attribution remains unresolved")
                self.finding("diagnostic-capability" if pair.command_id else "kernel-attribution", message,
                             "open-required", evidence=evidence)
                self.ui.say(message, "WARN")
                continue
            # A journal record is one event; multiline sense/CDB text keeps its
            # own endpoint context. Never join interleaved messages from drives.
            faults = [line for line in record["message"].splitlines() if storage_state.kernel_fault_line(line)]
            if not faults:
                continue
            key = record["cursor"] if record["cursor"] and not record.get("cursor_conflict") else hashlib.sha256(
                json.dumps(record, sort_keys=True, ensure_ascii=False).encode("utf-8", "replace")).hexdigest()
            if key in self.kernel_seen:
                continue
            self.kernel_seen.add(key)
            scope = storage_state.kernel_event_scope(record["message"], self.device)
            if scope == "other":
                count_other += 1
                self.finding("kernel-context", "Kernel event identifies another device/path", "not-applicable",
                             "Preserved for audit; not attributed to the selected drive", record)
                continue
            if scope == "boilerplate":
                continue
            if scope == "target" and re.fullmatch(r"sd \d+:\d+:\d+:\d+: \[sd[a-z]+\] tag#\d+ Add\. Sense:\s*Defect list not found", record["message"].strip()):
                message = "Unpaired SCSI defect-list diagnostic detail; command attribution unresolved"
                self.finding("kernel-attribution", message, "open-required", evidence=record)
                self.ui.say(message, "WARN")
                continue
            if scope == "target" and any(re.search(r"Sense Key\s*:\s*Medium Error\s*\[current\]|Add\. Sense:\s*Unrecovered (?:read|write) error|(?:critical )?medium error, dev ", line, re.I)
                                         for line in faults):
                message = "Kernel reports a target medium error; exact request and cause remain unresolved"
                self.finding("media", message, "open-required", evidence=dict(record, scope=scope,
                    tag=None, request_start=None, request_bytes=None, reported_byte=None,
                    command_id="", attribution="command-unresolved", causes=["media"]))
                self.ui.say(message, "WARN")
                # A mixed explicit host/controller indication still requires a
                # separate connection concern, even without grouped evidence.
                if not any(re.search(r"\b(?:DID_(?:ERROR|RESET|TIME_OUT)|reset|timeout|timed out)\b", line, re.I)
                           for line in faults):
                    continue
            if scope in ("target", "shared"):
                self.outcome.path_fault = True
                message = "Target/path kernel fault requires investigation" if scope == "target" else "Shared-controller kernel fault requires investigation"
                self.finding("connection", message, "open-required", evidence=dict(record, scope=scope))
                self.ui.say(message + ": " + " | ".join(faults), "WARN")
            else:
                self.finding("kernel-attribution", "Kernel fault cannot be reliably assigned to a device/path", "open-required", evidence=record)
                self.ui.say("Unattributed kernel event: " + " | ".join(faults), "WARN")
        if count_other:
            self.outcome.diagnostic_notes.append("%s kernel fault/reset event(s) identify another device/path; retained as context, not attributed to this disk" % count_other)

    def prepare_removal(self):
        """Settle barriers before post. The subsequent detach keeps its own live gate."""
        if (self.config.remove != "scsi" or not self.config.hotplug_confirmed or not self.config.slot
                or self.device.protocol == "nvme" or not self.device.sg or self.outcome.stopped_unsafe
                or self.outcome.media_failed or self.outcome.thermal_fault or self.outcome.path_fault
                or self.open_notices() or self.open_findings() or set(self.missing_requirements(True)) - {"post"}):
            return
        remove = next(row for row in self.plan if row.key == "remove")
        previous = self.active_step
        try:
            self.active_step = remove
            self.gate()
            self.flush()
            self._removal_flushed = True
        except (runtime_errors.Cancelled, runtime_errors.IdentityConflict, runtime_errors.TargetStateStop,
                runtime_errors.AuthorityConflict, runtime_errors.SupervisionError):
            raise
        except runtime_errors.CheckError as exc:
            if self.runner.active is not None or self.runner.blocked_reason or self.ui.audit_failed:
                raise
            self.outcome.failures.append("Removal barrier unproved: " + str(exc))
        finally:
            self.active_step = previous

    def detach(self):
        if self.policy.allowed_operations and "remove" not in self.policy.allowed_operations:
            raise runtime_errors.AuthorityConflict("Detach is outside the derived preservation scope")
        if self.config.remove != "scsi":
            raise runtime_errors.CheckError("Automatic USB/PCI/NVMe removal is not implemented without verified shared-unit ownership; use platform removal procedure")
        if not self.config.hotplug_confirmed or not self.config.slot or self.device.protocol == "nvme" or not self.device.sg:
            raise runtime_errors.CheckError("SCSI removal requires explicit hotplug confirmation, recorded slot and mapped generic endpoint")
        if not self._removal_flushed or not self.evidence.current_post():
            raise runtime_errors.CheckError("Removal requires settled barriers followed by current final health")
        self.gate()
        if self.device.media == "hdd":
            self.required(command_builders.stop_command(self.device), timeout=120)
        if not self.runner.simulated and value_parsing.read_text(Path(self.device.sys_path) / "diskseq") != self.device.diskseq:
            raise runtime_errors.IdentityConflict("Device instance changed before detach; no removal performed")
        # Clear inherited data descriptors only after all work and flushes completed.
        while self.fds:
            fd = self.fds.pop()
            self.runner.pass_fds.remove(fd)
            self._close_target_fd(fd)
        if not self.runner.simulated:
            target = Path(command_builders.detach_path(self.device))
            self.ui.say("Internal sysfs operation: write '1' to " + str(target))
            def detach_request():
                with target.open("w") as stream:
                    stream.write("1\n")
                return {"request_written": True}
            self.runner.local_io("Requesting approved local SCSI detach", detach_request, timeout=30.0)
            deadline = time.monotonic() + 15
            while Path(self.device.sys_path).exists() and time.monotonic() < deadline:
                time.sleep(0.25)
            if Path(self.device.sys_path).exists():
                raise runtime_errors.CheckError("Detach did not remove the established device instance")
        self.ui.say("OS detach complete for recorded slot %s; physical removal is allowed only by the confirmed platform hotplug procedure" % self.config.slot, "PASS")
        self.outcome.final_state += "; OS detached"
        self.operation_proof("remove", "local-detach-observed", {"instance_absent": True, "diskseq": self.device.diskseq,
                             "slot": self.config.slot, "simulated": self.runner.simulated})

    def preflight(self):
        log_backing.checkpoint_log(self.ui, self.device, self.runner)
        self.capture_kernel_context()
        profile = self.policy.profile
        if profile == "inventory":
            self._baseline_source = self.smart_source(self.baseline_obj)
            if self._baseline_source is None:
                self.baseline_obj = {}
                self.baseline = {}
            return
        if self.config.job_check != "yes":
            raise runtime_errors.JobNotReady("Work-order and intended-system checks are unconfirmed. Review the displayed procedure; interactive confirmation or --job-checked is required before any test.")
        for gap in self.device.telemetry_limitations:
            if gap not in self.outcome.limitations:
                self.outcome.limitations.append(gap)
        admission.expect_identity(self.device, self.config)
        if not self.runner.simulated and os.geteuid() != 0:
            raise runtime_errors.CheckError("Live qualification requires root; run it deliberately with appropriate privileges")
        if any(step.mutation for step in self.plan):
            if not self.config.allow_destructive:
                raise runtime_errors.CheckError("This procedure erases data: explicit --allow-destructive or interactive start authorization is required")
            if not self.runner.simulated and not self.config.audited and not (self.config.expect_serial or self.config.expect_id):
                raise runtime_errors.CheckError("Argument-mode mutation requires --expect-serial or --expect-id matching this target")
        tools_needed = plan_model.required_tools(self.device, self.config, profile, self.plan)
        if any(step.key == "remove" for step in self.plan) and (self.config.remove != "scsi" or not self.config.hotplug_confirmed or not self.config.slot):
            raise runtime_errors.CheckError("Only explicit confirmed local SCSI hotplug removal is automated")
        missing = sorted(t for t in tools_needed if not self.runner.available(t))
        if missing:
            raise runtime_errors.CheckError("Required programs missing: " + ", ".join(missing) + "; no automatic installation")
        if "fio" in tools_needed:
            result = self.required(["fio", "--version"], timeout=15)
            if not re.match(r"fio-\d", result.stdout.strip()):
                raise runtime_errors.CheckError("Executable named fio is not the expected Flexible I/O Tester")
        if not self.runner.simulated:
            lease = getattr(self.probe, "ownership", None)
            if lease is not None:
                lease.claim(self.device, stable=True)
            else:
                self.lock = ownership_locks.Ownership(self.device.lock_key())
                self.runner.pass_fds.append(self.lock.acquire())
        self._observation_admitted = True
        self.wait_existing_selftest()
        try:
            # A defect already observed at intake cannot disappear when
            # the first live recheck happens to return clean counters.
            if disk_health.absolute_health(self.baseline)[0]:
                self.smart_source(self.baseline_obj)
                self.check_health_delta(health_observation.decode_health(self.baseline_obj))
            self.gate()
        except runtime_errors.MediaFinding as error:
            self.restrict_initial_media(error)
            # The first gate ended before the temperature and custody checks
            # completed. Run the whole gate again before collecting baseline.
            self.gate()
        obj = self.checked_smart(announce=True)
        self.baseline_obj = obj
        self._baseline_source = self.smart_source(obj)
        running, _record, _summary = disk_health.selftest_state(obj, self.device.protocol)
        if running:
            raise runtime_errors.TargetStateStop("consumer-conflict",
                "An autonomous self-test is already running, even though this plan may omit self-tests")
        if running is None and self.device.selftest_supported is not False:
            raise runtime_errors.CheckError("Cannot prove autonomous self-test idle; this plan cannot start a workload")
        if self.config.step and not self.ui.interactive_control_available():
            raise runtime_errors.CheckError("--step requires an interactive control terminal; no unattended pause can be answered")
        self.target()

    def wait_existing_selftest(self):
        """Wait for observed firmware work, never abort somebody else's test."""
        if self.device.selftest_active is not True:
            return
        self.runner.set_firmware_actor("Previously active self-test", "observed running; not started by DiskTest")
        route = self.recovery.route("existing-firmware-wait", target_epoch=repr(self.device.identity()),
            reason="Wait for the previously active firmware test using bounded read-only state queries; do not abort or credit that earlier test.")
        self.recovery.authorize(route)
        deadline = time.monotonic() + disk_health.selftest_wait_seconds(self.device, self.config, "long")
        self.ui.say("A firmware self-test is already running. Waiting for it to become idle before any host test; it will not be aborted or credited as our own test.", "RECOVERY")
        finding = self.finding("existing-operation", "Firmware test already active", "investigating")
        while True:
            self.watch_target()
            obj, issues = self.recovery_observe(route, lambda: self.probe.smart(self.device, announce=False))
            disk_health.validate_smart_binding(self.device, obj, reviewed=True)
            health = health_observation.decode_health(obj)
            self.observe_temperatures([health.get("temperature")])
            allowed = disk_health.runtime_smart_issues_allowed(health, self.config)
            if any(issue not in allowed for issue in issues):
                raise runtime_errors.ReviewRequired("Existing self-test state cannot be safely observed: " + "; ".join(issues))
            self.record_thermal_health(health)
            running, _record, summary = disk_health.selftest_state(obj, self.device.protocol)
            self.runner.set_firmware_actor("Previously active self-test",
                "observed running; cannot suspend firmware" if running is True else
                "observed idle" if running is False else "device state unknown", summary,
                active=running is not False)
            if running is False:
                self.resolve_finding(finding, "Firmware now reports idle; full eligibility is revalidated before any workload",
                                     {"identity": list(self.device.identity()), "selftest_running": False, "state_summary": summary})
                self.device.selftest_active = False
                self.ui.say("Existing test is idle. Rechecking target and required health before continuing.", "RECOVERY")
                return
            if running is None:
                raise runtime_errors.ReviewRequired("Existing self-test state is unknown; no host workload started")
            disk_health.temperature_guard(self.device, self.config, health_observation.decode_health(obj))
            if time.monotonic() >= deadline:
                raise runtime_errors.Cancelled("Existing self-test wait reached its deadline; firmware may still be active")
            self.ui.progress("Waiting for existing firmware test: %s; ETA unavailable; remaining wait budget %.0fs" % (summary, max(0, deadline - time.monotonic())), transient=True)
            if not self.runner.simulated:
                try:
                    self.idle_wait(min(self.config.poll_seconds, max(0, deadline - time.monotonic())),
                                   "Waiting for an existing firmware test", autonomous=True)
                except runtime_errors.SkipStep:
                    raise runtime_errors.Cancelled("Wait skipped; no overlap with the existing firmware test was permitted")

    @contextlib.contextmanager
    def surface_device_lock(self):
        """Cooperate with Linux block-device readers such as udev.

        Lock the verified whole-device open file description during a long
        surface stage only. No partition refresh, topology change or settle
        command is inside this scope; all ordinary identity/use guards remain.
        """
        if self.runner.simulated or self.device.peripheral != "disk":
            yield
            return
        self.gate()
        descriptor = int(self.target().rsplit("/", 1)[-1])
        began = time.monotonic()
        deadline = began + min(self.reader_wait.per_event, max(0, self.reader_wait.total - self.reader_wait.used))
        locked = False
        waiting = False
        budget_at_start = self.reader_wait.used
        try:
            while True:
                control_state._raise_if_session_stopped(self.runner)
                if waiting and time.monotonic() >= deadline:
                    raise runtime_errors.TargetStateStop("consumer-conflict", "Whole-device advisory lock wait expired")
                def acquire():
                    fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    return {"locked": True}
                try:
                    self.runner.local_io("Acquiring advisory whole-device data-stage lock", acquire, timeout=30.0)
                except OSError as exc:
                    if exc.errno in (errno.ENOSYS, errno.EOPNOTSUPP, errno.ENOTSUP):
                        self.outcome.optional_gaps.append("Whole-device advisory locking is unsupported; repeated independent ownership checks remain required")
                        break
                    if exc.errno not in (errno.EAGAIN, errno.EACCES) or self.config.recovery == "stop" or time.monotonic() >= deadline:
                        raise runtime_errors.TargetStateStop("consumer-conflict",
                            "Whole-device advisory lock could not be acquired; no data workload authorized",
                            {"errno": exc.errno}) from exc
                    if not waiting:
                        self.ui.say("Waiting at the idle stage boundary for the device advisory lock.", "RECOVERY")
                        waiting = True
                    self.idle_wait(min(0.25, max(0, deadline - time.monotonic())), "Waiting for target lock")
                    self.watch_target(force=True)
                    continue
                locked = True
                self.ui.record("Advisory whole-device lock held for this data stage. Non-cooperating consumers remain independently checked.\n", "debug")
                break
            if waiting:
                # Consumer rechecks inside the lock wait charge their own
                # elapsed time. Charge only the additional lock-wait time.
                additional = max(0.0, time.monotonic() - began - (self.reader_wait.used - budget_at_start))
                self.reader_wait.used += additional
                self.reader_wait.total_wait += additional
            self.watch_target(force=True)
            yield
        finally:
            if locked and self.runner.active is None and self.runner.internal_actor is None and not self.ui.audit_failed:
                # All inherited actor handles have settled. A failed release
                # still leaves the pinned descriptor under finalization custody.
                self.runner.local_io("Releasing advisory whole-device data-stage lock",
                    lambda: (fcntl.flock(descriptor, fcntl.LOCK_UN), {"released": True})[1], timeout=30.0)

    def run_operation(self, step):
        """The code-owned registry is the only dispatch map; data cannot add code."""
        if self.policy.allowed_operations and step.key not in self.policy.allowed_operations:
            raise runtime_errors.AuthorityConflict("Operation is outside the derived preservation scope: " + step.key)
        spec = operation_catalog.OPERATION_BY_KEY.get(step.key)
        if spec is None or not spec.handler:
            raise runtime_errors.CheckError("No validated executor for operation " + step.key)
        handler = getattr(self, spec.handler, None)
        if not callable(handler):
            raise runtime_errors.CheckError("Registered operation has no callable executor: " + step.key)
        if step.key in ("zero", "read", "compare"):
            with self.surface_device_lock():
                approved = plan_model.approved_procedure(self.base_config)
                session = surface_session.SurfaceSession(step.key, self.config, self.runner, self.ui,
                    self.evidence, self.device, plan_model.fast_allowed(self.device, self.base_config, self.policy)
                    and any(row.key == "tail" for row in self.plan),
                    approved_checkpoints=approved.surface_checkpoints if approved else ())
                session.position = (self.plan.index(step) + 1, len(self.plan))
                if self.amendment and step.key == self.amendment.choice:
                    session.remaining = self.amendment.gaps
                # A verification cycle compares the same approved pattern.
                # Rewriting it on every repetition could erase the fault.
                if step.key == "zero" and any(row.key == "compare" for row in self.plan):
                    session.progress.cycles = 1
                    session.progress.seconds = 0
                elif step.key == "compare" and self._finish_first_compare:
                    session.progress.stop_at = 1
                if step.key == "read" and self.config.surface_area == "distributed":
                    session.sample = surface_work.distributed_window(self.device.size, self.device.logical,
                                                                    self._sample_read_rate, session.sample)
                    self.ui.field("Distributed read", "%d bytes per window • %s" % (session.sample,
                        "sized from the verified sample" if self._sample_read_rate else "no measured rate, using the reviewed sample limit"))
                self.runner.surface_session = session
                try:
                    handler(*spec.arguments)
                finally:
                    self.runner.surface_session = None
                    if step.key == "zero" and (session.progress.stop_at or session.progress.reason.startswith("operator")):
                        self._finish_first_compare = True
                    self.outcome.surface[step.key] = session.progress.snapshot()
                    if not self.ui.audit_failed:
                        self.ui.event("surface.ended", self.outcome.surface[step.key], "debug")
        elif step.key in ("prepare", "teardown"):
            # Gate inside each handler after waiting. Keep refresh and the
            # resulting kernel observation in the same turn as the writer.
            with self.controller_turn(layout=step.key):
                handler(*spec.arguments)
        else:
            handler(*spec.arguments)

    def baseline_evidence(self):
        self.present_smart(self.baseline_obj, "Initial SMART / health evidence")
        self.diagnostics()
        key = "baseline"
        source = getattr(self, "_baseline_source", None)
        if source is None:
            self.outcome.limitations.append("Initial health telemetry unavailable or unbound; no health assessment attributed: " +
                getattr(self, "_smart_source_problem", "no retained discovery source"))
        self.operation_proof(key, "diagnostics-retained", {"health_available": source is not None,
                             "health_source_id": source.provenance.command_id if source is not None else ""},
                             [source] if source is not None else [])

    def front_sample(self):
        if self.partition is None:
            raise runtime_errors.CheckError("Front sample requires the verified scratch partition")
        self.fio(self.part_target(), 0, min(self.config.sample_bytes, self.partition.size) // self.device.logical * self.device.logical, "sample")
        self.operation_proof("front", "sample-integrity")

    def compare_full_zero(self):
        with self.keep_completed_traversal():
            for offset, length in self.surface_checkpoints(self.device.size, "Full zero comparison"):
                self.fio(self.target(), offset, length, "compare")
        if self.evidence.stage_current_ranges("compare", "compare") != ((0, self.device.size),):
            if not any(row[3] == "compare" for row in self._retained_reads.values()):
                raise runtime_errors.CheckError("Zero comparison has unverified bytes after all eligible checkpoints")
            self.outcome.final_state = "Persisted zero write retained. Full comparison has unverified bytes."
            self.operation_proof("compare", "full-expected-data-comparison")
            return
        self.outcome.final_state = "unpartitioned; entire exposed logical range independently compared equal to zero"
        self.operation_proof("compare", "full-expected-data-comparison")

    def tail_sample(self):
        length = min(self.config.sample_bytes, self.device.size) // self.device.logical * self.device.logical
        self.fio(self.target(), self.device.size - length, length, "sample")
        prefix = ""
        if self.evidence.needs_tail_sample():
            prefix = ("Zero write did not start. " if self.evidence.shortened_zero == "not-started"
                      else "Partial zero overwrite. ")
        self.outcome.final_state = prefix + "unpartitioned; verified tail sample payload remains; no sanitization claim"
        self.operation_proof("tail", "sample-integrity")

    def full_read(self):
        with self.keep_completed_traversal():
            self.dd_read(self.target(), self.device.size)
        self.operation_proof("read", "full-host-read")

    def final_discard(self):
        self.gate()
        try:
            result = self.required(command_builders.discard_command(self.target(), self.device), timeout=self.config.timeout or 600)
        except runtime_errors.CheckError:
            result = getattr(self, "last_result", None)
            if (result is None or result.actor_state != "terminated" or result.cleanup_causes
                    or result.returncode <= 0
                    or command_contracts.compatibility_rejection(result, result.argv, runner=self.runner)
                    or not re.search(r"(?:operation |discard.*)not supported|does not support discard", result.stdout + result.stderr, re.I)):
                raise
            self.outcome.limitations.append("Selected final discard is unsupported or incomplete on this path; no alternate mutation was attempted")
            self.outcome.final_state = "deallocation not established; partial effects cannot be excluded; preceding test evidence retained"
            self.ui.say("Discard unavailable. Keeping the completed tests and collecting final health; this does not demonstrate a media failure.", "WARN")
            self.operation_proof("discard", "deallocation-completed", {"unavailable": "Selected deallocation unsupported or incomplete"})
            return
        barriers = self.flush()
        self.record_range("deallocate", 0, self.device.size, [result] + barriers)
        self.outcome.final_state = "unpartitioned; deallocation completed; read values unspecified; not sanitization"
        self.operation_proof("discard", "deallocation-completed")

    def approved_detach(self):
        if (self.outcome.stopped_unsafe or self.outcome.media_failed or self.outcome.thermal_fault or self.outcome.path_fault
                or self.open_notices() or self.open_findings() or self.missing_requirements(ignore_remove=True)):
            raise runtime_errors.CheckError("Unresolved qualification prevents automatic removal; retain the target for diagnosis")
        self.detach()

    def missing_requirements(self, ignore_remove=False):
        return self.evidence.missing_requirements(self.required_steps, ignore_remove)

    def open_notices(self):
        """Retain readable history; only exact, evidenced closures cease to hold."""
        return self.evidence.open_notices()

    def conclude(self):
        assessment = self.evidence.assess(self.required_steps, self.policy.profile,
                                          transfer_required=self.policy.transfer_required,
                                          intended_system_pending=self.policy.intended_system_gaps,
                                          diagnostics_requested=self.base_config.interactive and not self.base_config.yes,
                                          reviewed=plan_model.approved_procedure(self.base_config),
                                          telemetry_limits=self.device.telemetry_limitations)
        self.outcome.required_missing = list(assessment.required_missing)
        self.outcome.disposition = assessment.disposition
        self.outcome.assessment = assessment
        self.outcome.operation_states = reporting.operation_evidence_projection(self.device, self.base_config, self.policy, self.outcome)
        return assessment.verdict

    def restrict_initial_media(self, error):
        """Keep a corroborated rejection without granting a host workload."""
        baseline = {key: value for key, value in self.baseline.items() if key != "temperature"}
        if (self.device.protocol != "ata" or not self._observation_admitted
                or self._stage_attempts or self.active_step is not None
                or not self.outcome.media_failed or self.outcome.path_fault
                or self.outcome.thermal_fault or self.outcome.stopped_unsafe or self.ui.audit_failed
                or self._topology_pending or self.partition is not None or self.runner.active is not None
                or self.runner.firmware_actor or self.runner.quit_confirmed or self.runner.stop_reason
                or self.runner.blocked_reason or not disk_health.isolated_ata_sector_rejection(baseline)
                or baseline != error.facts):
            raise error
        self._rejection_facts = error.facts
        self._diagnostic_scope = frozenset(("baseline", "short", "long", "post"))
        self._post_only = True
        self.ui.event("procedure.media-restricted", {"rejection_retained": True,
            "remaining_scope": [step.key for step in self.plan
                                if step.key in self._diagnostic_scope and not step.mutation]}, "debug")
        self.ui.say("Current media defect retained. Rechecking before the remaining approved diagnostics. "
                    "Host writes, layout changes and removal are blocked.", "WARN")

    def retain_settled_read(self, step, error):
        """A rejected read may still owe an independent diagnostic self-test."""
        if (step.key != "read" or step.mutation or not self.outcome.media_failed
                or not isinstance(error, runtime_errors.MediaFinding) or not self._observation_admitted
                or self._topology_pending or self.partition is not None or self.ui.audit_failed
                or self.outcome.stopped_unsafe or self.outcome.path_fault or self.outcome.thermal_fault
                or self.runner.blocked_reason or self.runner.stop_reason or self.runner.quit_confirmed
                or self.runner.active is not None or self.runner.firmware_actor):
            return False
        source = self.last_result
        if source is None or not surface_recovery.incident_read_eligible(source, self.device.logical, self.runner):
            return False
        receipt = self.runner.terminal_observation(source, self.evidence.target)
        if receipt["actor_state"] != "terminated" or receipt["cleanup_causes"] or receipt["stop_kind"]:
            return False
        self.outcome.partial_io_unknown |= self._pending_io is not None
        self.outcome.failures.append(str(error))
        self.investigate()
        if (self.outcome.stopped_unsafe or self.outcome.internal_errors or self.outcome.path_fault
                or self.ui.audit_failed or self.runner.blocked_reason or self.runner.active is not None
                or self.runner.firmware_actor or self.runner.stop_reason or self.runner.quit_confirmed):
            raise error
        self.ui.event("procedure.read-rejected", {"command_id": receipt["command_id"],
            "remaining_scope": ["long", "post"], "rejection_retained": True}, "debug")
        self._rejection_facts = error.facts
        self._diagnostic_scope = frozenset(("long", "post"))
        self._post_only = True
        return True

    def retain_unverified_check(self, step, error):
        """An exhausted read-only check may return to already approved cleanup."""
        checks = getattr(error, "exhausted_checks", ())
        runner, out = self.runner, self.outcome
        if (step.key != "filesystem" or not checks or self.partition is None or self._topology_pending
                or not any(row.key == "teardown" for row in self.plan) or self._diagnostic_scope is not None
                or self.config.recovery != "auto" or out.partial_io_unknown or out.media_failed or out.path_fault
                or out.stopped_unsafe or out.thermal_fault or out.internal_errors or out.session_failures
                or self.ui.output_failed or self.ui.audit_failed or runner.active is not None
                or runner.firmware_actor or runner.internal_actor or runner.stop_reason or runner.quit_confirmed
                or runner.blocked_reason or not self.evidence.record_check_limit(self._stage_sources, checks,
                    dataclasses.asdict(self.partition), self.part_target(), self.target())):
            return False
        self._pending_io = None
        self._post_only = True
        self.outcome.final_state = "temporary filesystem created and flushed. Verification incomplete. Cleanup pending"
        reason = "Read-only filesystem verification timed out. Only approved cleanup and final health remain."
        out.limitations.append(reason)
        self.ui.say(reason, "WARN")
        return True

    def continue_independent_after(self, step, error):
        """An unavailable read backend blocks its evidence, not unrelated work.

        Only an explicit pre-execution capability rejection qualifies. Timeouts,
        access/identity/path faults, possible mutations and firmware-start
        uncertainty still stop progression. This does not mark the failed step
        complete or remove its original requirement.
        """
        if (isinstance(error, runtime_errors.Cancelled) or getattr(self.runner, "quit_confirmed", False)
                or getattr(self.runner, "stop_reason", "")):
            return False
        result = getattr(error, "command_result", None)
        if (step.mutation or step.effect not in ("observe", "read")
                or result is None or result.returncode <= 0 or result.interrupted or result.timed_out or result.truncated
                or result.skipped or command_contracts.compatibility_rejection(result, result.argv, runner=self.runner)
                or self.outcome.media_failed or self.outcome.path_fault
                or (self.outcome.thermal_fault and self.config.max_temperature != 0) or self.outcome.stopped_unsafe
                or self.ui.output_failed or getattr(self.runner, "active", None) is not None or getattr(self.runner, "blocked_reason", "")):
            return False
        route = self.recovery.route("independent-continuation", result, repr(self.device.identity()),
            reason=step.title + " is unavailable. Leave its requirement incomplete and continue only independent steps already approved.")
        if not self.recovery.eligibility(route).allowed:
            return False
        with self.recovery.safety():
            current = self.revalidate()
        admission.expect_identity(current, self.config)
        if current.identity() != self.device.identity():
            self.outcome.stopped_unsafe = True
            raise runtime_errors.IdentityConflict("Target identity changed during compatibility investigation")
        disk_health.temperature_guard(self.device, self.config, current.health)
        self.check_health_delta(current.health)
        reasons = plan_model.operation_gate_reasons(current, self.base_config, "")
        if reasons:
            return False
        try:
            self.recovery.authorize(route)
        except dispatch.RecoveryDenied:
            return False
        self.recovery.event(route, "initial-selection", step=step.key,
            reason="Remaining independent approved operations are initial selections; no optional replacement command was launched",
            requirement_preserved=step.required)
        native, _ = command_output.diagnostic_excerpt((result.stderr or result.stdout).splitlines(), limit=1, line_limit=160)
        cause = native[0] if native else Path(result.argv[0]).name + " rejected the requested operation"
        self.finding("required-capability" if step.required else "optional-capability", step.title + " could not start: " + cause,
                     "open-required" if step.required else "unsupported-optional",
                     "Known read-only command capability rejection; target revalidated; independent permitted steps may continue",
                     {"argv": result.argv, "status": result.returncode, "error": str(error), "requirement_preserved": step.required})
        # Close the command-cause finding into the scoped missing requirement.
        for finding in self.outcome.findings[:-1]:
            if finding.get("id") == getattr(error, "finding_id", None) and finding.get("state") == "unresolved":
                self.resolve_finding(finding, "Command capability rejection classified; coverage requirement remains open",
                    dict(command_contracts.command_evidence(result), step=step.key, requirement_preserved=True, remedy="classified-capability"))
        self.ui.say("This read-only command is unavailable on this host. The step remains incomplete; continuing independent approved steps after target revalidation.", "RECOVERY")
        return True

    def checkpoint_session(self, status="running", stage="", message=""):
        """Save restart selections after the primary evidence is synchronized."""
        journal = self.recovery_journal
        if journal is not None and journal.enabled:
            snapshot = self.outcome
            if status != "running" and getattr(self.ui, "defer_result", False):
                snapshot = dataclasses.replace(snapshot, verdict="PENDING DECISION")
            journal.checkpoint(status=status, stage=stage, outcome=snapshot, message=message)
        else:
            log_backing.checkpoint_log(self.ui, self.device, self.runner)
        if journal is not None and not journal.enabled and journal.path and journal.failure_reason != self._recovery_notice:
            self._recovery_notice = journal.failure_reason
            self.ui.text(journal.failure_reason + "; keep the primary log and review a new procedure manually.", role="warning")

    def internal_failure(self, error, phase="execution"):
        record = dict(runtime_errors.bounded_exception_context(error), phase=phase)
        self.outcome.internal_errors.append(record)
        first = record["chain"][0]
        message = "Internal %s failure: %s: %s" % (phase, first["type"], first["message"])
        self.outcome.failures.append(message)
        self.runner.blocked_reason = message
        self.outcome.diagnostic_notes.append(
            "An internal application defect stopped progression. No optional device investigation was started; existing evidence and worker custody are retained.")
        try:
            self.ui.record("Internal fault: " + json.dumps(record, sort_keys=True) + "\n", "debug")
        except BaseException as secondary:
            self.outcome.session_failures.append("Internal-fault projection failed: " + type(secondary).__name__)

    def finalize_action(self, name, action):
        """Attempt one eligible action exactly once and retain any secondary error."""
        try:
            action()
            result = runtime_errors.FinalizationAction(name, "completed")
        except BaseException as exc:
            detail = runtime_errors.bounded_exception_context(exc)
            if isinstance(exc, runtime_errors.FinalizationError):
                detail["independent_causes"] = [runtime_errors.bounded_exception_context(item) for item in exc.causes]
            result = runtime_errors.FinalizationAction(name, "failed", detail)
            first = detail["chain"][0]
            self.outcome.session_failures.append("%s: %s: %s" % (name, first["type"], first["message"]))
            self.outcome.session_interrupted |= isinstance(exc, (runtime_errors.Cancelled, KeyboardInterrupt))
        self.finalization.actions.append(result)
        self.outcome.finalization_report = [dataclasses.asdict(item) for item in self.finalization.actions]
        return result.status == "completed"

    def finalize_execution(self, procedure_finished, active_step):
        """Settle independent resources only after native worker custody is known."""
        if getattr(self.runner, "active", None) is not None:
            detail = {"reason": "Native worker custody remains unresolved; descriptors and leases remain held"}
            self.finalization.actions.append(runtime_errors.FinalizationAction("resource release", "held", detail))
            self.outcome.session_failures.append(detail["reason"])
            self.outcome.finalization_report = [dataclasses.asdict(item) for item in self.finalization.actions]
        else:
            descriptors, self.fds = list(dict.fromkeys(self.fds)), []
            for index, fd in enumerate(descriptors):
                if fd in self.runner.pass_fds:
                    self.runner.pass_fds.remove(fd)
                self.finalize_action("close target descriptor %s" % (index + 1), lambda fd=fd: self._close_target_fd(fd))
            lock, self.lock = self.lock, None
            if lock is not None and lock.fd is not None:
                if lock.fd in self.runner.pass_fds:
                    self.runner.pass_fds.remove(lock.fd)
                self.finalize_action("release operation lease", lock.close)
            if getattr(self.probe, "ownership", None) is not None:
                self.finalize_action("release discovery leases", self.probe.release)
        status = "finished" if procedure_finished else "interrupted" if self.outcome.disposition == "interrupted" else "stopped"
        self.finalize_action("final evidence checkpoint", lambda: self.checkpoint_session(
            status=status, stage=active_step.key if active_step is not None else "",
            message=self.outcome.failures[-1] if self.outcome.failures else ""))
        self.finished_monotonic = time.monotonic()
        self.finished_utc = evidence_ledger.EvidenceLedger.timestamp()
        self.finalize_action("final summary", self.summary)
        # Retire only this execution's ports. Never overwrite an independently
        # installed later owner while settling an older execution.
        if self.runner.active is None and getattr(self.runner, "status_context", None) == self.status_context:
            self.runner.status_context = self._previous_status_context
        if self.runner.active is None and self.runner.resume_check == self.resume_guard:
            self.runner.resume_check = self._previous_observer_ports[0]
        if self.runner.active is None and self.runner.tick_due == (self.watch_target, self.watch_due):
            self.runner.tick_due = self._previous_tick_due
        if self.runner.active is None and self.runner.tick_check == self.watch_target:
            self.runner.tick_check = self._previous_observer_ports[1]
        if self.runner.active is None and self.runner.reader_clear_check == self.clear_readers:
            self.runner.reader_clear_check = self._previous_observer_ports[2]

    def unsettled(self):
        return (self.runner.active is not None or bool(self.runner.firmware_actor)
                or self.runner.internal_actor is not None)

    def next_work(self, **state):
        proved = {key for key in self.outcome.completed if ":" not in key}
        decision = pending_work.select(self.plan, self._stage_terminals, proved, active=self.unsettled(),
            host_pass=self.evidence.completed_host_pass() or self.evidence.deliberate_finish(),
            tail_needed=self.evidence.needs_tail_sample(), cleanup_only=bool(self.evidence.verification_gap),
            operator_skipped_surface=self._operator_skipped_surface, **state)
        if not self.ui.audit_failed:
            self.ui.event("procedure.selection", dataclasses.asdict(decision), "debug")
        return decision

    def observe_after_stop(self, interrupted, started):
        """Only an already admitted, settled target can receive an observation turn."""
        if "post" in self._stage_attempts or not self._observation_admitted:
            return
        runner = self.runner
        unsafe = (self.outcome.stopped_unsafe or self.outcome.internal_errors or self.ui.audit_failed
                  or runner.blocked_reason or runner.stop_reason or runner.quit_confirmed
                  or self._topology_pending or self.config.job_check != "yes")
        decision = self.next_work(observe_only=True, fence="unresolved authority or custody" if unsafe else "")
        if decision.action != "attempt" or decision.key != "post":
            return
        if interrupted is not None and interrupted.key not in self._stage_terminals:
            status = "INTERRUPTED" if self.outcome.disposition == "interrupted" else "STOPPED"
            reasons = self.outcome.failures or self.outcome.warnings
            self.record_stage_terminal(interrupted, status, started, reasons[-1] if reasons else "")
        step = next(row for row in self.plan if row.key == "post")
        control_state._raise_if_session_stopped(runner)
        plan_model.validate_approved_plan(self.device, self.base_config, self.policy, self.plan)
        log_backing.checkpoint_log(self.ui, self.device, runner)
        self._post_only = True
        self.outcome.final_health = {}
        begun = time.monotonic()
        try:
            self.attempt(step, begun)
        except (runtime_errors.CheckError, runtime_errors.Cancelled, OSError, KeyboardInterrupt) as exc:
            if getattr(exc, "stop_kind", "") in runtime_errors.TARGET_STOP_KINDS - {"thermal-stop"}:
                self.outcome.stopped_unsafe = True
            self.outcome.limitations.append("Final health unavailable: " + str(exc))
            if step.key in self._stage_terminals:
                raise
            self.record_stage_terminal(step, "UNAVAILABLE", begun, str(exc))

    def investigate_and_observe(self, interrupted, started):
        # A later health attempt owns its own worker and result. Retain the
        # earlier command separately for the explanation of the stop.
        if self._stopped_command is None:
            self._stopped_command = getattr(self, "last_result", None)
        self.investigate()
        try:
            self.observe_after_stop(interrupted, started)
        except (runtime_errors.CheckError, runtime_errors.Cancelled, OSError, KeyboardInterrupt) as exc:
            self.outcome.limitations.append("Final observation restricted: " + str(exc))
        except Exception as exc:
            self.internal_failure(exc, "final observation")

    def apply_amendment(self, requested):
        """Consume a single preview while all original leases are still held."""
        history = self.runner.job_history
        if (not history or history.closed or history.commands or history.local_actors or
                history.approved_plan_digest != requested.previous or
                requested.revision != self.revision + 1 or self.kernel_epoch != self.device.identity()):
            raise runtime_errors.AuthorityConflict("Expired job preview")
        plan_model.validate_approved_plan(self.device, self.base_config, self.policy, self.plan)
        offer = completion_actions.live_preview(self, requested.choice)
        if not offer or offer[0] != requested:
            raise runtime_errors.AuthorityConflict("The outstanding procedure changed after review")
        delta, candidate, policy, steps = offer
        if candidate.policy_file and policy_rules.read_policy_file(candidate.policy_file)[1] != candidate.policy_digest:
            raise runtime_errors.AuthorityConflict("The policy changed after review")
        history.checkpoint()
        current = self.revalidate()
        admission.expect_identity(current, candidate)
        if (current.identity() != self.kernel_epoch or current.children or current.mounts or current.holders
                or current.reasons or current.selftest_active is not False):
            raise runtime_errors.IdentityConflict("The target or its eligibility changed after review")
        if plan_model.approve_plan(self.device, candidate, policy, steps) != requested.digest:
            raise runtime_errors.AuthorityConflict("The approved difference changed")
        procedure = plan_model.approved_procedure(candidate)
        if procedure is None:
            raise runtime_errors.AuthorityConflict("The approved difference has no bound procedure")
        steps = procedure.selected()
        # A synced revision precedes dispatch. Its predecessor is evidence,
        # never a reusable permit for a later process.
        self.ui.event("procedure.amended", dict(dataclasses.asdict(delta),
            surface_request=plan_model.surface_request(self.device, candidate, policy, steps),
            plan=[dataclasses.asdict(step) for step in steps]), "debug")
        history.checkpoint()
        self.evidence.reopen(delta.run)
        history.approved_plan_digest = delta.digest
        history.conditional_envelope = None
        self.revision = delta.revision
        self.amendment = delta
        self.base_config = self.config = candidate
        self.policy, self.plan = policy, steps
        self.required_steps = set(procedure.requirements)
        self._stage_terminals = set(delta.keep)
        self._stage_attempts = set(delta.keep)
        self.fault_budget.limits["fault_write_rounds"] = 0
        self.active_step = None
        self.ui.say("Continuing the same job. Retained checks will not run again.")
        self.checkpoint_session()

    def begin_attempt(self, step):
        """Open one selected operation, including a restricted observation after a stop."""
        self.active_step = step
        self.config = settings_module.step_config(self.base_config, step.key)
        self.runner.operation_label = step.title
        self.last_result = self._pending_io = self._stage_proof = None
        self._stage_sources = []
        self.checkpoint_session(stage=step.key)
        self.record_stage_start(step)
        return len(self.outcome.limitations)

    def accept_attempt(self, step, started, prior_limitations):
        limited = len(self.outcome.limitations) > prior_limitations
        proof = self.complete_stage(step, limited, started)
        if step.key == "teardown" and not limited:
            deadline = proof["details"].get("refresh_timeout")
            if deadline:
                finding = next((row for row in self.outcome.findings if row["source_observation_ids"] == [deadline]
                                and row["step"] == "teardown" and row["category"] == "timeout"), None)
                if finding is None:
                    raise runtime_errors.SupervisionError("Cleanup lost its original notification deadline finding")
                self.resolve_finding(finding, "Independent parent observations established cleanup after the notification deadline",
                                     {"remedy": "cleanup-observed", "stage_receipt": proof["id"]})
            self.partition = None
            self._topology_pending = False
            self.outcome.final_state = "unpartitioned; no recognized signatures (payload may remain)"
        self.record_stage_terminal(step, "LIMITED" if limited else "COMPLETE", started)

    def record_stage_start(self, step):
        """One reached attempt, before the code-owned effect handler."""
        if step.key in self._stage_attempts or step.key in self._stage_terminals:
            raise runtime_errors.SupervisionError("Stage lifecycle is already owned: " + step.key)
        self._stage_attempts.add(step.key)
        if step.key in ("front", "tail", "read", "zero", "compare", "discard"):
            scope = self.range_scope(self.part_target() if step.key == "front" else None)
            extent = scope["extent"]
            sample = min(self.config.sample_bytes, extent) // self.device.logical * self.device.logical
            length = sample if step.key in ("front", "tail") else extent
            start = scope["base_offset"] + (extent - length if step.key == "tail" else 0)
            self.evidence.begin_obligation(step.key, scope, start, length)
        self.ui.event("stage.start", {"revision": self.revision, "key": step.key, "title": step.title,
            "index": self.plan.index(step) + 1, "total": len(self.plan),
            "required": step.required, "effect": step.effect, "mutation": step.mutation,
            "condition": step.condition, "simulated": self.runner.simulated,
            "surface_total": self.device.size if step.key in ("read", "zero", "compare") else 0,
            "surface_logical": self.device.logical}, "debug")

    def record_stage_terminal(self, step, status, started=None, reason=""):
        """Single accountable terminal, including unattempted conditional/dependency rows."""
        if step.key in self._stage_terminals:
            raise runtime_errors.SupervisionError("Duplicate terminal stage outcome: " + step.key)
        elapsed = max(0.0, time.monotonic() - started) if started is not None else 0.0
        row = {"key": step.key, "revision": self.revision, "title": step.title, "status": status, "elapsed": elapsed,
               "attempted": step.key in self._stage_attempts, "reason": str(reason)}
        self._stage_terminals.add(step.key)
        self.outcome.stage_results.append(row)
        if not self.ui.audit_failed:
            self.ui.event("stage.terminal", dict(row, required=step.required, effect=step.effect,
                mutation=step.mutation, simulated=self.runner.simulated), "debug")

    def execute(self):
        former_control = self.ui.control_required
        self.ui.control_required = False
        try:
            with self.ui.detail_level('concise'):
                return self._execute()
        finally:
            self.ui.control_required = former_control

    def start_procedure(self):
        # There is no recovery file or sidecar custody when file logging
        # is off. checkpoint_session still uses the primary log guard;
        # summary already distinguishes the absent sidecar as Off.
        log = getattr(self.ui, "log", None)
        self.recovery_journal = None
        if log is not None and log.active:
            from . import saved_settings
            self.recovery_journal = saved_settings.RecoveryJournal(log, self.runner, self.device, self.base_config)
        self.checkpoint_session()
        self.preflight()
        reviewed = {step.key: step for step in self.plan}
        if self.base_config.surface_action in surface_work.NO_HOST:
            firmware = self.base_config.surface_action == "smart-long"
            for key in sorted(self.required_steps.intersection(("read", "zero", "compare"))):
                self.evidence.shorten(key, plan_model.fast_allowed(self.device, self.base_config, self.policy))
                self.outcome.skipped.append(key)
                self.outcome.surface[key] = {"stage": key, "completed": 0,
                    "reason": "SMART Long selected" if firmware else "operator skip"}
                self.ui.event("surface.ended", self.outcome.surface[key], "debug")
            if firmware and "long" not in reviewed:
                self.outcome.skipped.append("long")
                why = disk_health.selftest_skip_reason(self.device, self.base_config) or "not available in the reviewed procedure"
                self.ui.say("SMART Long unavailable. " + why + ". Other permitted checks continue.", "WARN")
            elif not firmware:
                self.ui.say("Extended surface test skipped. All other authorised checks remain scheduled.")
        if len(reviewed) != len(self.plan):
            raise runtime_errors.SupervisionError("Duplicate approved operation identity")
        return reviewed

    def selected_step(self, decision, reviewed):
        """Check the proposal independently and account for any omission once."""
        if (decision.action not in ("attempt", "blocked", "not-needed") or
                decision.key not in reviewed or decision.key in self._stage_terminals):
            raise runtime_errors.SupervisionError("Unresolved or inconsistent work selection: " + str(decision))
        step = reviewed[decision.key]
        completion_checks.verify_selection(decision, step, reviewed, self._stage_terminals,
            self.outcome.completed, self._diagnostic_scope, step.key != "remove" or self.evidence.current_post(),
            cleanup_only=bool(self.evidence.verification_gap))
        if (decision.action == "not-needed" and step.key == "tail"
                and step.condition == "settled-shortening" and not self.evidence.needs_tail_sample()):
            self.record_stage_terminal(step, "NOT NEEDED", reason="No eligible settled shortening")
            return None
        if decision.action == "not-needed":
            if (step.key == "long" and step.condition == "host-coverage-incomplete"
                    and decision.reasons == ("operator-skipped-surface",) and self._operator_skipped_surface):
                reason = "Automatic extended fallback not started after deliberate surface Skip; missing host evidence is retained"
                self.record_stage_terminal(step, "NOT RUN", reason=reason)
                self.outcome.skipped.append(step.key)
                self.ui.text(reason, role="warning")
                return None
            if not (step.key == "long" and step.condition == "host-coverage-incomplete"
                    and (self.evidence.completed_host_pass() or self.evidence.deliberate_finish())):
                raise runtime_errors.SupervisionError("Unsupported omission of an approved operation")
            reason = ("A complete host pass satisfies the conditional fallback" if self.evidence.completed_host_pass()
                      else "The operator deliberately shortened the surface test")
            self.record_stage_terminal(step, "NOT NEEDED", reason=reason)
            self.ui.text("Extended self-test not needed: " + reason + ".", role="secondary")
            return None
        if decision.action == "blocked":
            reason = "Blocked by " + ", ".join(decision.reasons)
            self.record_stage_terminal(step, "NOT RUN", reason=reason)
            self.outcome.skipped.append(step.key)
            self.ui.say("Not run: " + reason, "WARN")
            return None
        if step.condition == "settled-shortening":
            if step.key != "tail" or not self.evidence.needs_tail_sample():
                raise runtime_errors.AuthorityConflict("Conditional tail sample lacks a settled shortening")
            prefix = ("Zero write did not start." if self.evidence.shortened_zero == "not-started"
                      else "Partial overwrite persisted.")
            self.ui.say(prefix + " Running the reviewed final sample and comparison.")
        elif step.condition:
            if step.key != "long" or step.condition != "host-coverage-incomplete":
                raise runtime_errors.CheckError("Unknown conditional operation; review a fresh procedure")
            self.ui.text("No full host pass completed. Running the reviewed extended self-test fallback; missing host checks remain incomplete.", role="warning")
        return step

    def retain_shortening(self, step, stage_started, prior_layout, exc):
        receipt = self.outcome.surface[step.key]
        clean_stop = (receipt["reason"] in ("operator finish at checkpoint", "active time limit")
                      and self._pending_io is None and not self.runner.active
                      and not self.runner.firmware_actor and not self.runner.internal_actor)
        self.evidence.shorten(step.key, plan_model.fast_allowed(self.device, self.base_config, self.policy),
                              before_first=clean_stop)
        self.outcome.skipped.append(step.key)
        sampled = receipt["area"] != "full" and receipt["completed"] and receipt["reason"] == "cycle goal"
        self.record_stage_terminal(step, "SAMPLED" if sampled else "SHORTENED", stage_started,
                                   "Planned sample cycles complete" if sampled else str(exc))
        if step.key == "zero":
            self.outcome.final_state = {
                "not-started": "Zero write did not start. " + prior_layout,
                "partial": "Partial zero overwrite. Only recorded persisted ranges are credited.",
                "full": "Zero-write ranges persisted across the drive. Stage completion remains unproved.",
                "unverified": "Unverified zero-write effects. Reconcile the recorded ranges before further work.",
            }[self.evidence.shortened_zero]
        if not sampled:
            self.ui.say("Surface test ended at a settled checkpoint. Remaining checks continue.")

    def attempt(self, step, started):
        """One effect handler per attempt. A terminal without proof earns no credit."""
        if self.unsettled():
            raise runtime_errors.SupervisionError("Cannot start an operation while a worker is unsettled")
        prior_layout = self.outcome.final_state
        prior_limitations = self.begin_attempt(step)
        try:
            self.run_operation(step)
        except runtime_errors.OptionalTestUnavailable as exc:
            self.record_stage_terminal(step, "UNAVAILABLE", started, str(exc))
            self.outcome.skipped.append(step.key)
            self.ui.say("SMART Long unavailable. " + str(exc) + ". Remaining checks continue.", "WARN")
        except runtime_errors.SurfaceFinished as exc:
            self.retain_shortening(step, started, prior_layout, exc)
        except (runtime_errors.ReviewRequired, runtime_errors.CheckError) as exc:
            if step.key == "post":
                raise
            if self.retain_settled_read(step, exc):
                status = "STOPPED"
            elif self.retain_unverified_check(step, exc) or self.continue_independent_after(step, exc):
                status = "UNAVAILABLE"
            else:
                raise
            self.record_stage_terminal(step, status, started, str(exc))
        else:
            self.accept_attempt(step, started, prior_limitations)
            return True
        return False

    def close_procedure(self, procedure_finished, active_step, stage_started):
        self.config = self.base_config
        self.base_config._exception_activation = {}
        if active_step is not None and active_step.key not in self._stage_terminals:
            try:
                self.record_stage_terminal(active_step,
                    "INTERRUPTED" if "INTERRUPTED" in self.outcome.verdict else "STOPPED",
                    stage_started, self.outcome.failures[-1] if self.outcome.failures else
                    self.outcome.warnings[-1] if self.outcome.warnings else "Stage did not establish completion")
            except (runtime_errors.CheckError, OSError, ValueError) as exc:
                self.internal_failure(exc, "stage terminal evidence")
        try:
            reasons = self.outcome.failures or self.outcome.limitations or self.outcome.warnings
            for step in self.plan:
                if step.key not in self._stage_terminals:
                    cause = reasons[-1] if reasons else "No validated dispatch or settlement"
                    self.record_stage_terminal(step, "NOT RUN", reason=cause)
            self.outcome.final_observation = self.evidence.post_receipt("post" in self._stage_attempts,
                reasons[-1] if reasons else "Final health lacks a current attributable observation")
            context = getattr(self.runner, "target_context", None)
            if self.evidence.target and context and context.epoch != self.evidence.target.epoch:
                self.outcome.stopped_unsafe = True
                self.outcome.final_observation = {"state": "prohibited",
                    "target_epoch": self.evidence.target.epoch, "reason": "Target instance changed after admission"}
            if self.outcome.final_observation["state"] != "current":
                self.outcome.final_health = {}
            if not self.ui.audit_failed:
                self.ui.event("health.final", self.outcome.final_observation, "debug")
            self.outcome.verdict = self.conclude()
        except Exception as exc:
            self.internal_failure(exc, "assessment")
            # An unsuccessful assessment cannot manufacture a device PASS.
            self.outcome.verdict = "DISKTEST ERROR — INTERNAL ERROR"
            self.outcome.disposition = "error-incomplete"
            self.outcome.assessment = result_model.OutcomeAssessment(self.outcome.verdict,
                tuple(self.outcome.required_missing), (), tuple(self.outcome.failures),
                "error-incomplete", 3)
        self.finalize_execution(procedure_finished, active_step)

    def _execute(self):
        active_step = None
        stage_started = None
        procedure_finished = False
        try:
            reviewed = self.start_procedure()
            while True:
                plan_model.validate_approved_plan(self.device, self.base_config, self.policy, self.plan)
                decision = self.next_work(restricted_to=self._diagnostic_scope,
                    post_current="remove" not in reviewed or "remove" in self._stage_terminals
                        or "post" not in self._stage_terminals or self.evidence.current_post())
                if decision.action == "assess" and self._stage_terminals == set(reviewed):
                    delta = completion_actions.review_live(self)
                    if delta is None:
                        break
                    self.apply_amendment(delta)
                    reviewed = {step.key: step for step in self.plan}
                    continue
                step = self.selected_step(decision, reviewed)
                if step is None:
                    self.checkpoint_session()
                    continue
                active_step, stage_started = step, time.monotonic()
                try:
                    accepted = self.attempt(step, stage_started)
                except runtime_errors.SkipStep as exc:
                    if step.key in ("read", "zero", "compare"):
                        self._operator_skipped_surface = True
                    self.outcome.skipped.append(step.key)
                    self.finding("operator", str(exc))
                    self.ui.say("Step skipped. Its required evidence remains missing; completed work is retained.", "WARN")
                    if step.key in ("prepare", "teardown", "filesystem"):
                        self.record_stage_terminal(step, "SKIPPED", stage_started, str(exc))
                        active_step = None
                        raise runtime_errors.Cancelled("Temporary layout/cleanup was interrupted; later workload is held until its actual state is re-audited")
                    if step.mutation:
                        self.ui.say("The worker has exited. Revalidating and completing device-scoped persistence barriers before any later operation.")
                        current = self.gate()
                        if self.partition is not None and not any(c.path == self.partition.path and c.major_minor == self.partition.major_minor and c.start == self.partition.start and c.size == self.partition.size for c in current.children):
                            raise runtime_errors.IdentityConflict("Scratch partition binding changed after skip; no later mutation is authorized")
                        self.flush(self.part_target() if step.key == "front" else self.target())
                        self.outcome.final_state += "; skipped worker settled with persistence barriers, but incomplete coverage is not credited"
                    self.record_stage_terminal(step, "SKIPPED", stage_started, str(exc))
                    active_step = None
                    accepted = False
                active_step = None
                self.checkpoint_session()
                self.config = self.base_config
                if accepted and self.config.step and len(self._stage_terminals) < len(reviewed):
                    self.boundary(step.key)
            if self.policy.profile == "inventory":
                self.outcome.limitations += self.policy.reasons
            procedure_finished = True
        except runtime_errors.JobNotReady as exc:
            self.outcome.failures.append(str(exc))
        except (runtime_errors.Cancelled, KeyboardInterrupt) as exc:
            # Preflight and completed-stage pauses do not transfer payload.
            # Preserve uncertainty from any actually interrupted earlier step.
            self.outcome.partial_io_unknown |= active_step is not None and self._pending_io is not None
            if self.outcome.mutation_attempted and self.outcome.partial_io_unknown:
                self.outcome.final_state += "; interrupted operation: partial changes possible; no rollback"
            self.outcome.verdict = "INCOMPLETE — INTERRUPTED"
            self.outcome.disposition = "interrupted"
            self.outcome.failures.append(getattr(self.runner, "stop_reason", "") or str(exc) or "Operator interruption")
            if isinstance(exc, runtime_errors.OperatorQuit) or getattr(self.runner, "quit_confirmed", False):
                # An idle-boundary quit has no worker to set this flag.
                # Retain it through mandatory closure and suppress later menus.
                self.runner.quit_confirmed = True
                self.outcome.diagnostic_notes.append("Quit confirmed; no additional optional investigation was started. Completed evidence is retained.")
            elif (isinstance(exc, runtime_errors.SessionStopped) or getattr(self.runner, "stop_reason", "")
                  or isinstance(exc, runtime_errors.TerminationRequested)):
                self.outcome.diagnostic_notes.append("Session stop requested; no additional optional investigation was started. Completed evidence is retained.")
            else:
                self.investigate_and_observe(active_step, stage_started)
        except runtime_errors.ReviewRequired as exc:
            self.outcome.warnings.append(str(exc))
            self.investigate_and_observe(active_step, stage_started)
        except runtime_errors.SupervisionError as exc:
            self.outcome.partial_io_unknown |= active_step is not None and self._pending_io is not None
            self.internal_failure(exc, "supervision")
        except (runtime_errors.CheckError, OSError) as exc:
            self.outcome.partial_io_unknown |= active_step is not None and self._pending_io is not None
            message = str(exc)
            terminal = getattr(exc, 'command_result', None)
            if terminal is not None:
                self.last_result = terminal
                # A deadline explains why we stopped waiting. It cannot erase
                # concurrent transport or media symptoms from that command.
                if (terminal.timed_out and terminal.stop_kind == "timeout"
                        and "path-or-media" in command_contracts.command_failure_causes(terminal)):
                    self.outcome.path_fault = True
                    message = message.rstrip(". ") + ". The same command reported an I/O fault. Check the connection and media before retrying."
            stop_kind = getattr(exc, 'stop_kind', '')
            if stop_kind in runtime_errors.TARGET_STOP_KINDS - {'thermal-stop'} or stop_kind == "authority-conflict":
                self.outcome.stopped_unsafe = True
            if stop_kind == 'thermal-stop':
                self.outcome.thermal_fault = True
            if self.outcome.mutation_attempted and self.outcome.partial_io_unknown:
                self.outcome.final_state += "; incomplete operation: partial changes possible; no rollback"
            self.outcome.failures.append(message)
            self.investigate_and_observe(active_step, stage_started)
        except Exception as exc:
            self.outcome.partial_io_unknown |= active_step is not None and self._pending_io is not None
            if self.outcome.mutation_attempted and self.outcome.partial_io_unknown:
                self.outcome.final_state += "; internal failure during operation: partial changes possible; no rollback"
            self.internal_failure(exc)
        finally:
            self.close_procedure(procedure_finished, active_step, stage_started)
        return self.outcome

    def boundary(self, stage):
        """Pause only after the native child and the complete stage have finished."""
        with self.ui.control_output():
            while True:
                try:
                    self.ui.text("Stage complete: " + stage, role="strong")
                    self.ui.pause(
                        help_text="This step is complete and ownership remains held. Enter resumes the approved plan after fresh safety checks. Use q or Ctrl+C to open quit controls or Back to review the plan.")
                    break
                except runtime_errors.Back:
                    operator_review.print_plan(self.device, self.config, self.policy, self.plan, self.ui)
                    self.ui.say("Already completed work cannot be undone. Back reviews the existing plan only.", "WARN")
        if self.policy.profile != "inventory":
            self.gate()

    def investigate(self):
        if self.outcome.internal_errors:
            return
        try:
            self._investigate()
        except Exception as exc:
            self.internal_failure(exc, "investigation")

    def _investigate(self):
        self.ui.say("Progression stopped. No blind cleanup, reset, format or unapproved write retry.", "WARN")
        if hasattr(self.runner, "show_diagnostics"):
            self.runner.show_diagnostics()
        for problem in self.outcome.failures:
            self.ui.say(problem, "FAIL")
        if self.outcome.stopped_unsafe:
            self.outcome.limitations.append("Further access is blocked. Prior evidence retained without optional investigation.")
            return
        if self.ui.output_failed or getattr(self.runner, "blocked_reason", ""):
            self.outcome.limitations.append("Further diagnostics stopped because the output/log or command supervision failed; no unrecorded commands were issued")
            return
        original = self._stopped_command or getattr(self, "last_result", None)
        # An addressable workload failure has priority over supplementary
        # controller reports, which do not resolve that address-specific question.
        # Its own retests revalidate identity, current use and health.
        if self.investigate_range(original):
            return
        route = self.recovery.route("investigation", original, repr(self.device.identity()),
            "Collect a bounded read-only investigation. The original failure remains; no writes, reset or cleanup retry is authorized.")
        try:
            self.recovery.authorize(route)
        except dispatch.RecoveryDenied as exc:
            self.outcome.limitations.append(str(exc) + "; prior evidence and failure retained")
            return
        # One finite pass, not a retry loop. Preserve the first failure even when
        # a subsequent query succeeds. Recheck binding before each optional read.
        def recheck():
            current = self.recovery_observe(route, lambda: self.probe.discover(self.device.path, verbose=False))
            if not self._same_reviewed_target(current):
                raise runtime_errors.IdentityConflict("Original target binding changed; replacement-device evidence is not attributed to this test")
            try:
                self.check_diagnostic_health()
            except runtime_errors.CheckError as exc:
                self.outcome.limitations.append("Investigation diagnostic-health observation: " + str(exc))
            obj = getattr(self.probe, "last_smart", {})
            disk_health.validate_smart_binding(self.device, obj, reviewed=True)
            self.observe_temperatures([health_observation.decode_health(obj).get("temperature")])
            permitted = {"historical threshold failure", "historical error records", "self-test failure records",
                         "current health failure", "current attribute threshold failure"}
            unresolved = [issue for issue in getattr(self.probe, "last_smart_issues", []) if issue not in permitted]
            for reason in current.reasons:
                note = "Investigation observation: " + reason
                if note not in self.outcome.limitations:
                    self.outcome.limitations.append(note)
            if unresolved:
                self.outcome.limitations.append("Investigation SMART evidence remains incomplete: " + "; ".join(unresolved))
                self.present_smart(obj, "Read-only investigation evidence (incomplete; not final health)")
            else:
                self.outcome.final_health = health_observation.decode_health(obj)
                self.present_smart(obj, "Read-only investigation evidence")
                failures, warnings = disk_health.compare_health(self.baseline, self.outcome.final_health)
                self.outcome.failures += failures
                self.outcome.warnings.extend(w for w in warnings if w not in self.outcome.warnings
                                     and not isinstance(w, disk_health.TemperatureAdvisory))
                self.outcome.media_failed = self.outcome.media_failed or bool(failures)
                self.record_thermal_health(self.outcome.final_health, final=True,
                    complete=not any(issue not in disk_health.runtime_smart_issues_allowed(self.outcome.final_health, self.config)
                                     or issue == "current health failure" for issue in getattr(self.probe, "last_smart_issues", [])))
            if self.active_step is not None and self.active_step.key in ("prepare", "filesystem", "teardown"):
                layout = {"stage": self.active_step.key,
                          "pending_topology": self._topology_pending,
                          "children": [dataclasses.asdict(child) for child in current.children],
                          "recognized_signatures": copy.deepcopy(current.storage_signatures),
                          "expected_scratch": dataclasses.asdict(self.partition) if self.partition is not None else None,
                          "qualification_credit": False}
                self.ui.event("stage.topology-investigation", layout, "debug")
                self.outcome.diagnostic_notes.append("Observed current target layout after incomplete metadata operation; no cleanup or filesystem completion inferred")
            self.investigate_health(obj)
            for argv in command_builders.diagnostic_commands(self.device):
                self.recovery.authorize(route)
                with self.recovery.safety():
                    current = self.probe.discover(self.device.path, verbose=False)
                if not self._same_reviewed_target(current):
                    raise runtime_errors.IdentityConflict("Target changed during investigation; no more queries are attributed to it")
                try:
                    self.check_diagnostic_health()
                except runtime_errors.CheckError as exc:
                    self.outcome.limitations.append("Investigation diagnostic-health observation: " + str(exc))
                try:
                    self.optional(argv)
                except runtime_errors.ReviewRequired as exc:
                    self.outcome.warnings.append(str(exc))
                    self.ui.say(str(exc), "WARN")
            self.kernel_evidence()
            self.outcome.diagnostic_notes.append("One bounded read-only investigation completed; its findings do not erase the original stopped stage")
        try:
            with self.recovery.context(route):
                self.ui.say("Investigating the unresolved question with applicable read-only evidence.")
                recheck()
        except (runtime_errors.CheckError, OSError, KeyboardInterrupt, runtime_errors.Cancelled) as exc:
            if getattr(exc, "stop_kind", "") in runtime_errors.TARGET_STOP_KINDS - {"thermal-stop"}:
                self.outcome.stopped_unsafe = True
            self.outcome.limitations.append("Investigation incomplete: " + str(exc))
        if hasattr(self.runner, "show_diagnostics"):
            self.runner.show_diagnostics()
        self.ui.say("Disposition: preserve this record, inspect the recorded status/sense evidence, and re-audit before a new run. A previously stopped process requires a fresh reviewed procedure.", "WARN")

    def diagnostic_gate(self):
        control_state._raise_if_session_stopped(self.runner)
        if (self._topology_pending or self.outcome.stopped_unsafe or self.policy.profile == "inventory"
                or self.config.job_check != "yes" or self.runner.active is not None
                or self.runner.blocked_reason or self.runner.stop_reason or self.runner.quit_confirmed):
            raise runtime_errors.ReviewRequired("Current scope or worker state does not permit a diagnostic surface test")
        log_backing.checkpoint_log(self.ui, self.device, self.runner)
        plan_model.validate_approved_plan(self.device, self.base_config, self.policy, self.plan)
        current = self.revalidate()
        if not self._same_reviewed_target(current):
            raise runtime_errors.IdentityConflict("Targeted retest binding changed")
        storage_state.validate_scratch_binding(self.partition, current.children)
        admission.expect_identity(current, self.base_config)
        reasons = plan_model.diagnostic_read_reasons(current, self.base_config)
        if reasons:
            raise runtime_errors.ReviewRequired("Diagnostic surface test is held: " + "; ".join(reasons))
        disk_health.temperature_guard(self.device, self.config, current.health)
        try:
            self.check_health_delta(current.health)
        except (runtime_errors.CheckError, runtime_errors.ReviewRequired) as exc:
            # A read observation may help localize a health fault; it is never
            # allowed to clear the original warning or grant mutation authority.
            if self.outcome.thermal_fault and self.config.max_temperature != 0:
                raise
            note = "Diagnostic retest retains current health finding: " + str(exc)
            if note not in self.outcome.diagnostic_notes:
                self.outcome.diagnostic_notes.append(note)
        return current

    def diagnostic_reads(self, route, windows, repeats=2):
        for start, length, origin in windows:
            self.ui.say("Diagnostic reread: %s bytes from byte %s (%s); original fault remains." %
                        (length, start, origin), "RECOVERY")
            for attempt in range(repeats):
                try:
                    self.recovery.authorize(route)
                    with self.recovery.safety():
                        self.diagnostic_gate()
                    argv = command_builders.read_range_command(self.device, self.target(), start, length)
                    self.runner.pause_mode = "worker"
                    self.runner.operation_label = "Bounded diagnostic reread"
                    followup = self.recovery.run(route, argv, timeout=60,
                        repeat_reason="Confirmation at the same affected address after a fresh health/identity check" if attempt else "")
                    verified = (followup.returncode == 0 and followup.actor_state == "terminated"
                                and not followup.interrupted and not followup.timed_out and not followup.truncated
                                and not followup.skipped and not followup.cleanup_causes)
                    if verified:
                        try:
                            self.evidence.source(followup)
                            completion_checks.validate_range_completion("read", start, length, [followup],
                                {"endpoint": self.target(), "parent_endpoint": self.target(), "base_offset": 0,
                                 "extent": self.device.size}, self.evidence.target)
                        except runtime_errors.CheckError:
                            verified = False
                    self.finding("diagnostic", "Targeted reread %s: %s" %
                                 (attempt + 1, "completed" if verified else "did not complete"),
                                 "observed" if verified else "unresolved", "Original fault remains recorded",
                                 dict(command_contracts.command_evidence(followup), offset=start, length=length,
                                      address_source=origin, qualification_credit=False))
                    if followup.interrupted or followup.timed_out or followup.skipped:
                        return
                    with self.recovery.safety():
                        self.diagnostic_gate()
                except dispatch.RecoveryDenied as exc:
                    self.outcome.diagnostic_notes.append(str(exc))
                    return

    def investigate_health(self, obj):
        if not (self.outcome.media_failed or self.outcome.path_fault or self.outcome.failures or self.open_notices()):
            return
        windows = surface_recovery.health_windows(self.baseline_obj, obj, self.device)
        if not windows:
            if self.outcome.media_failed:
                self.outcome.diagnostic_notes.append("The health fault has no fresh attributable logical address; device-wide counters retained without a guessed physical location.")
            return
        if self.policy.profile == "inventory" or not self.runner.available("dd"):
            return
        fresh = [window for window in windows if tuple(window) not in self._investigated_windows]
        if not fresh:
            return
        windows = fresh
        self._investigated_windows.update(tuple(window) for window in windows)
        route = self.recovery.route("diagnostic-range", target_epoch=repr(self.device.identity()),
            reason="Read fresh address-bearing error-log windows without writes or qualification credit.")
        # Inspect each independently attributed address. A second read of a
        # single address is a separate reproducibility question; the caller
        # documents it and the exact-command repeat setting can prohibit it.
        try:
            self.diagnostic_reads(route, windows, repeats=2 if len(windows) == 1 else 1)
        except (runtime_errors.IdentityConflict, runtime_errors.TargetStateStop, runtime_errors.AuthorityConflict,
                runtime_errors.Cancelled):
            raise
        except runtime_errors.CheckError as exc:
            self.outcome.diagnostic_notes.append("Addressed health retest stopped: " + str(exc))

    def investigate_range(self, result=None):
        result = result if result is not None else getattr(self, "last_result", None)
        if (getattr(getattr(result, "provenance", None), "command_id", None) in self._incident_origins):
            return False
        if (not self.active_step or self.active_step.key not in ("read", "compare", "zero", "front", "tail")
                or result is None or result.interrupted or result.timed_out or result.truncated or result.skipped
                or result.actor_state != "terminated" or result.cleanup_causes):
            return False
        if result.returncode == 0:
            identifier = getattr(getattr(result, "provenance", None), "command_id", "")
            if not identifier or not any(f["category"] == "surface-count" and identifier in f.get("source_observation_ids", ())
                                         for f in self.open_findings()):
                return False
        elif "path-or-media" not in command_contracts.command_failure_causes(result):
            return False
        scope = surface_recovery.checked_extent(result.argv, self.device.logical)
        window = surface_recovery.fault_window(result, self.device.logical)
        if (scope is None or window is None or
                result.returncode == 0 and scope.mode in ("read", "compare")
                and not command_output.valid_short_read(result, scope.length)):
            self.outcome.diagnostic_notes.append("No trustworthy error address or request boundary; no speculative range was selected.")
            return False
        # Require owned evidence in live work. Synthetic unit fixtures can
        # directly supply a failure, and their backend cannot open a device.
        if not self.runner.simulated or result.provenance is not None:
            self.evidence.source(result, successful=False)
        start, length, origin = window
        parent = self.target()
        if scope.endpoint != parent:
            if self.partition is None or scope.endpoint != self.part_target() or start + length > self.partition.size:
                return False
            start += self.partition.start
        if start + length > self.device.size:
            return False
        if not self.runner.available("dd"):
            return False
        try:
            route = self.recovery.route("diagnostic-range", result, repr(self.device.identity()),
                "Repeat the bounded read-only error window; retain original evidence. An ambiguous write is not permission for another write.")
            self.recovery.authorize(route)
            if route.kind != "diagnostic-range":
                self.outcome.diagnostic_notes.append("Original route does not authorize a new diagnostic read; incomplete effect retained")
                return True
            self.diagnostic_reads(route, [(start, length, origin)])
            return True
        except (runtime_errors.IdentityConflict, runtime_errors.TargetStateStop, runtime_errors.AuthorityConflict) as exc:
            self.outcome.stopped_unsafe = True
            self.outcome.diagnostic_notes.append("Bounded error-range investigation stopped: " + str(exc))
            return True
        except (runtime_errors.Cancelled, KeyboardInterrupt) as exc:
            self.outcome.session_interrupted = True
            self.outcome.diagnostic_notes.append("Bounded error-range investigation interrupted: " + str(exc))
            return True
        except (runtime_errors.CheckError, OSError) as exc:
            self.outcome.diagnostic_notes.append("Bounded error-range investigation stopped: " + str(exc))
            return True

    def summary(self, details=False):
        if getattr(self, "decision", None):
            record = self.qualification_record
            if record.decision_id != self.decision["decision_id"] or record.digest() != self.qualification_sha256:
                raise runtime_errors.CheckError("Details do not match the committed decision")
            return record.show(self.ui)
        out = self.outcome
        assessment = result_model.outcome_assessment(out)
        role = 'success' if assessment.disposition in ('pass', 'pass-fast') else 'danger' if assessment.disposition in ('fail-drive', 'stopped-unsafe', 'failure') else 'warning'
        out.paused_seconds = getattr(self.runner, 'paused_seconds', 0.0)
        out.command_seconds = getattr(self.runner, 'command_seconds', 0.0)
        result, reason, next_action = reporting.result_guidance(
            self.device, self.base_config, self.policy, out,
            self._stopped_command or getattr(self, 'last_result', None), simulated=self.runner.simulated)
        activity = result_model.result_activity(out, self.runner, getattr(self, 'last_result', None))
        missing = [operation_catalog.OPERATION_BY_KEY[key].title if key in operation_catalog.OPERATION_BY_KEY else key
                   for key in assessment.required_missing]
        changes = out.final_state if out.mutation_attempted else 'No host surface write started; no host mutation attempted.'
        if out.partial_io_unknown:
            if out.mutation_attempted:
                changes += '; unconfirmed changes receive no coverage credit'
                if 'no rollback' not in changes and 'partial changes are not rolled back' not in changes:
                    changes += '; partial changes are not rolled back'
            else:
                changes += '; unconfirmed read bytes receive no coverage credit'
        # The detailed view is additive, not a second verdict. Normal shows
        # the human conclusion as well as the compact, verified timeline.
        with self.ui.detail_level('concise'):
            self._summary_details(assessment, reason, details=details)
        # Front and tail samples can cover the same addresses as a failed
        # traversal. Keep the aggregate and the cycle's proof distinguishable.
        has_gap = any(s["reason"] == "unverified intervals" for s in out.surface.values())
        coverage = 'Coverage across all steps' if has_gap else 'Coverage'
        facts = [('Changes', changes), (coverage, '%s unique bytes read; %s written; %s compared; %s persisted' %
                  tuple(format(value, ',') for value in (out.read_bytes, out.written_bytes, out.compared_bytes, out.persisted_bytes))),
                 ('Full readback', reporting.readback_description(out, self.device, self.required_steps))]
        for stage, status in out.surface.items():
            if status["reason"] in ("operator skip", "SMART Long selected"):
                details_text = status["reason"]
            else:
                count = ("%d of %d" % (status["completed"], status["cycles"]) if status["cycles"]
                         else str(status["completed"]))
                details_text = "%s cycles completed, %.1f s active, %s" % (
                    count, status["active_seconds"], status["reason"] or "interrupted")
            prefix = "FULL • " if assessment.disposition == "pass" and status["completed"] else ""
            facts.append(("Surface " + stage, prefix + details_text))
            if status["reason"] == "unverified intervals":
                planned, credited = status["planned_bytes"], status["cycle_bytes"]
                if 0 <= credited < planned:
                    facts.append(("%s cycle %d" % (stage.capitalize(), status["cycle"]),
                                  f"{credited:,} of {planned:,} bytes credited • {planned - credited:,} bytes unverified"))
        if missing:
            brief = '; '.join(missing[:3])
            if len(missing) > 3:
                brief += '; %d more (see Details)' % (len(missing)-3)
            facts.append(('Still required', brief))
        if self.base_config.surface_action == "smart-long":
            facts.append(("SMART Long", "Passed • firmware evidence only" if "long" in out.completed else
                          "Unavailable or skipped" if "long" in out.skipped else "No verified successful result"))
        if out.session_failures:
            facts.append(('Session finalization', '; '.join(out.session_failures)))
        if any(row.get('key') in ('short', 'long') and row.get('status') not in ('COMPLETE', 'NOT RUN', 'NOT NEEDED') for row in out.stage_results):
            facts.append(('Firmware', activity['firmware']))
        target = '%s | %s' % (self.device.path, self.device.serial or self.device.wwn or 'unverified')
        if self.runner.simulated:
            target = "SIMULATION | " + target
        card = dict(result=result, why=reason, next_action=next_action,
                    verdict=assessment.public_verdict.value, role=role,
                    target=target, facts=facts)
        if getattr(self.ui, "defer_result", False):
            capture = reporting.DetailCapture()
            reporting.evidence_details(capture, self.plan, out, self.baseline, assessment.required_missing)
            self.prepared_details = capture.close(card)
            self.prepared_card = card
            self.ui.text("Finalizing evidence", minimum="concise", role="strong")
        else:
            self.ui.result(**card)

    def _summary_details(self, assessment, primary_reason, details=False, destination=None):
        """Render retained facts without creating observations or changing credit."""
        ui = self.ui if destination is None else destination
        out = self.outcome
        ui.section("Completed work")
        if assessment.disposition == "stop-diagnostics":
            route = policy_rules.routing_decision(self.device, self.base_config)
            catalog = policy_rules.platform_catalog(self.base_config)
            for identifier in route["routes"]:
                entry = catalog.get(identifier, catalog["unknown"])
                ui.field("Continue on", entry["station_hint"])
                for requirement in entry["requirements"]:
                    ui.text(requirement)
        complete = len([key for key in out.completed if ":" not in key])
        complete += sum(row.get("status") == "SAMPLED" for row in out.stage_results)
        not_needed = sum(row.get("status") == "NOT NEEDED" for row in out.stage_results)
        ui.field("Steps", "%s complete / %s planned%s | elapsed %.1fs" % (
            complete, len(self.plan), "; %s not needed" % not_needed if not_needed else "", getattr(self, "finished_monotonic", time.monotonic()) - self.started))
        ui.field("Native time", "%.1fs subprocess time; %.1fs controlled pauses; firmware time separate" % (out.command_seconds, out.paused_seconds), minimum='normal')
        ui.field("Temperature guard", disk_health.temperature_setting(self.base_config) +
                      (" — temperatures recorded; no thermal pauses/stops" if self.base_config.max_temperature == 0 else " — configured safeguards enabled"))
        if out.peak_temperature is not None:
            ui.field("Temperature", "peak observed %.1fC across %s readings; %.1fs cooling wait" %
                          (out.peak_temperature, out.temperature_samples, self._cooldown_used))

        if 'zero' in self.required_steps:
            ui.field("Full zero write", "COMPLETE — %s bytes; persistence barriers completed" % format(out.full_written_bytes, ",")
                          if out.full_written_bytes == self.device.size and self.device.size > 0 else "not completed")
        ui.field("Logical reads", "%s / %s unique bytes" % (format(out.read_bytes, ","), format(self.device.size, ",")))
        tests = [key for key in ("short", "long") if key in out.completed]
        ui.field("Internal tests", ", ".join(tests) + " fresh completion verified" if tests else "no fresh successful completion credited")
        if out.final_health:
            reporting.summary_health(ui, self.baseline, out.final_health, details=details)
        else:
            ui.field('Final health', 'not established')
        reporting.summary_stages(ui, self.plan, out.stage_results, details=details)
        reporting.summary_causes(ui, out, primary_reason, details=details)
        for finding in out.findings:
            ui.text("Finding (%s): %s%s" % (finding["state"].replace('-', ' '), finding["summary"],
                                              " — " + finding["resolution"] if finding["resolution"] else ""), minimum='normal',
                         role='warning' if finding['state'] in ('unresolved', 'investigating') else 'normal')
        for note in dict.fromkeys(out.diagnostic_notes):
            ui.text("Procedure note: " + note, minimum='normal')
        for gap in dict.fromkeys(out.optional_gaps):
            ui.text("Supplementary: " + gap, minimum='normal')
        for line in disk_health.protection_lines(self.device.protection):
            ui.text(line, minimum='normal')
        ui.field("Work order", "checked by operator; technical result and company acceptance remain distinct" if self.config.job_check == "yes" else "unconfirmed; no qualification authorization")
        log = getattr(self.ui, "log", None)
        if self.ui.log_failed or recording.failed(self.ui):
            ui.field("Evidence", "FAILED / incomplete", role="warning")
        elif log is not None and log.active:
            pass  # Paths were already shown at setup; do not repeat them.
        elif recording.debug_log(self.ui) is not None:
            ui.field("Evidence", "Operator activity file off; private Debug retained")
        else:
            ui.field("Evidence", "File logging off; retained structured evidence can be saved explicitly")
        history = getattr(self.runner, "job_history", None)
        journal = getattr(self, "recovery_journal", None)
        if history is not None and self.policy.profile == "inventory":
            ui.field("Diagnostic history", history.path + " | observations only")
        if history is not None and self.policy.profile != "inventory" and (history.enabled or history.closed_cleanly):
            ui.field("Job history", history.path + " | historical evidence; settings only; fresh procedure approval required")
        elif journal is not None and journal.enabled:
            ui.field("Recovery", "%s | settings only; fresh procedure approval required" % journal.path)
        elif (journal is not None and journal.failure_reason
              and journal.failure_reason != "Recovery unavailable: file logging is off"):
            ui.field("Recovery", journal.failure_reason, role="warning")
        else:
            ui.field("Recovery", "Off; no saved recovery", role="secondary")
        ui.text("Coverage refers to exposed logical addresses. It does not certify future reliability, inaccessible media, sanitization or end-to-end protection tags.")


def execute(device, config, runner, probe, ui=None):
    execution = Execution(device, config, runner, probe, ui)
    execution.ui.completed_execution = execution
    return execution.execute()
