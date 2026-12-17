"""Native command lifecycle, supervision and attributed observations."""
import contextlib
import copy
import dataclasses
import datetime
import functools
import hashlib
import json
import math
import os
import re
import selectors
import shlex
import shutil
import signal
import subprocess
import sys
import time
import weakref
from pathlib import Path

from . import command_contracts
from . import command_output
from . import constants
from . import control_state
from . import disk_health
from . import evidence_ledger
from . import models
from . import observation_store
from . import process_supervision
from . import recording
from . import recovery_control
from . import runtime_errors
from . import status_board
from . import terminal_ui
from . import text_formatting
from . import transcript


def _control_output(render):
    """Expose the entire control surface during a quiet interactive run."""
    @functools.wraps(render)
    def show(self, *args, **kwargs):
        with self.ui.control_output():
            return render(self, *args, **kwargs)
    return show


class Runner:
    """One supervisor for commands, output, deadlines and interactive pauses.

    Workers have a private session and inherit ownership FDs. Cancellation and
    skipping never return while a managed worker can still issue I/O. A kernel
    blocked task may survive every signal; its ownership remains held.
    """
    simulated = False

    def __init__(self, ui=None, heartbeat=15.0):
        self.ui = ui or terminal_ui.UI()
        self.heartbeat = heartbeat
        self.pass_fds = []
        self.history = []
        self.command_seconds = 0.0
        self.paused_seconds = 0.0
        self.surface_session = None
        self.pending_surface_pause = 0.0
        self.surface_suspended_at = None
        self.last_result = None
        self.dispatch_reservation = None
        self.recovery_controller = None
        self.job_history = None
        self.capture_limit = 16 * constants.MIB
        self.active = None
        self._active_observer_control = None
        self._active_observer_can_pause = False
        self.pending_diagnostics = []
        self.diagnostics_evicted = 0
        self.last_visible_argv = None
        self.interactive = False
        self.pause_mode = 'boundary'
        self.resume_check = None
        self.blocked_reason = ""
        self.operation_label = ''
        self.target_label = ''
        self.cancel_grace = 10.0
        self.kill_grace = 30.0
        self.tick_check = None
        self.tick_due = None
        self.reader_clear_check = None
        self.tick_interval = 30.0
        self.stall_seconds = 300.0
        self.state = 'quiescent'
        self.control = control_state.CONTROL_MAILBOX if control_state.CONTROL_ACTIVE else control_state.ControlMailbox()
        self.quit_confirmed = False
        self.stop_reason = ''
        # Only the code-owned target-free stock advisory route may request
        # a fresh continuation after a directly observed SIGINT settlement.
        self._settled_stock_interrupt = False
        self.tool_versions = {}
        self.tool_bindings = {}
        self.invocation_id = os.urandom(8).hex()
        self.command_sequence = 0
        self.local_io_sequence = 0
        self.internal_actor = None
        self.advisory_actor = None
        self.firmware_actor = None
        self.diagnostic_sequence = 0
        self.target_context = None
        self.observation_events = []
        self._terminal_observations = {}
        self.observations = observation_store.ObservationSnapshots(self._terminal_observations)
        self._terminal_sources = weakref.WeakValueDictionary()
        self._observation_target_bindings = {}
        self._presented_diagnostics = set()
        self.bind_recording_status()

    def bind_recording_status(self):
        """Let emergency log-writer notices observe this actor set without I/O."""
        for log in recording.attached(self.ui):
            log.status_observer = lambda: status_board.snapshot(self)

    def set_target_context(self, device=None, reference=""):
        """Attach the observed target scope without any extra probe or command."""
        if device is None:
            payload = {"reference": str(reference)}
            fields = {"path": str(reference)}
        else:
            payload = {"path": device.path, "identity": device.identity(), "sys_path": device.sys_path}
            fields = {"path": device.path, "identity": tuple(device.identity()),
                      "binding": "observed-device", "major_minor": device.major_minor,
                      "diskseq": device.diskseq, "sys_path": device.sys_path,
                      "controller": device.controller, "nsid": device.nsid, "sg": device.sg, "protocol": device.protocol,
                      "size": device.size, "logical": device.logical, "physical": device.physical,
                      "readonly": device.readonly, "mounts": tuple(device.mounts), "holders": tuple(device.holders)}
        epoch = hashlib.sha256((self.invocation_id + json.dumps(payload, sort_keys=True)).encode("utf-8")).hexdigest()[:24]
        self.target_context = models.TargetContext(epoch=epoch, **fields)
        self.ui.events.bind_target(epoch, dataclasses.asdict(self.target_context))
        return self.target_context

    def observation_record(self, result):
        provenance = result.provenance
        source = dataclasses.asdict(provenance) if provenance is not None else {}
        command_id = source.get("command_id", "")
        token = command_id or getattr(result, "_diagnostic_id", "")
        if not token:
            self.diagnostic_sequence += 1
            token = "D%s-%06d" % (self.invocation_id, self.diagnostic_sequence)
            result._diagnostic_id = token
        raw = json.dumps({"stdout": result.stdout, "stderr": result.stderr}, sort_keys=True, ensure_ascii=False).encode("utf-8")
        log = recording.debug_log(self.ui)
        logged = log is not None
        return {"id": token, "command_id": command_id, "kind": "synthetic" if source.get("simulated") else "captured",
                "argv": list(result.argv), "status": result.returncode,
                "captured_start_utc": source.get("started_utc", ""),
                "captured_end_utc": source.get("finished_utc", ""),
                "target_context": source.get("target_context"),
                "complete": bool(source.get("finished_utc")) and not (result.truncated or result.interrupted or result.timed_out or result.skipped or result.stop_kind),
                "capture_truncated": result.truncated, "stop_kind": result.stop_kind,
                "stop_details": copy.deepcopy(result.stop_details), "cleanup_causes": copy.deepcopy(result.cleanup_causes),
                "causes": list(command_contracts.command_failure_causes(result)) if result.returncode or result.stop_kind else [],
                "actor_state": result.actor_state, "provenance": source or None,
                "process_model": result.process_model, "elapsed_seconds": result.elapsed,
                "paused_seconds": result.pause_seconds,
                "raw_reference": {"sha256": hashlib.sha256(raw).hexdigest(),
                    "retention": "debug-log-and-result" if logged else "bounded-result-only",
                    "log_path": str(log.path) if logged else ""}}

    def record_observation(self, result):
        record = self.observation_record(result)
        identifier = record["command_id"]
        if not identifier or identifier in self._terminal_observations:
            raise runtime_errors.CheckError("A terminal observation needs one unique command identity")
        self._terminal_observations[identifier] = copy.deepcopy(record)
        self._terminal_sources[identifier] = result
        self.observations._append_identifier(identifier)
        self.ui.event('observation.terminal', record, 'debug', record['command_id'])
        for entry in self.pending_diagnostics:
            if entry.get("source_result") is result:
                entry["observation"] = copy.deepcopy(record)

    def annotate_observation(self, result):
        """Retain a later output/cleanup failure without inventing a second command."""
        record = self.observation_record(result)
        identifier = record["command_id"]
        if self._terminal_sources.get(identifier) is not result:
            raise runtime_errors.CheckError("Terminal annotation does not belong to this invocation")
        prior = self._terminal_observations.get(identifier)
        self._terminal_observations[identifier] = copy.deepcopy(record)
        if prior is not None and prior != record:
            self.observation_events.append({"observation_id": record["id"], "state": "terminal-annotation",
                                            "stop_kind": result.stop_kind, "time": evidence_ledger.EvidenceLedger.timestamp()})
            for entry in self.pending_diagnostics:
                if entry.get("source_result") is result:
                    entry["observation"] = copy.deepcopy(record)

    def terminal_observation(self, source, target=None, successful=False, since=None):
        """Validate a retained terminal source, not a mutable report dictionary."""
        identifier = source if isinstance(source, str) else getattr(getattr(source, "provenance", None), "command_id", "")
        record = self._terminal_observations.get(identifier)
        if record is None:
            raise runtime_errors.CheckError("Completion needs a terminal observation owned by this invocation")
        if not isinstance(source, str):
            if self._terminal_sources.get(identifier) is not source:
                raise runtime_errors.CheckError("Completion source is a copied or foreign command result")
            current = self.observation_record(source)
            fields = ("argv", "status", "complete", "capture_truncated", "stop_kind", "stop_details",
                      "cleanup_causes", "causes", "actor_state", "provenance", "process_model")
            if any(current[name] != record[name] for name in fields) or current["raw_reference"]["sha256"] != record["raw_reference"]["sha256"]:
                raise runtime_errors.CheckError("Completion source changed after terminal evidence was retained")
        provenance = record.get("provenance") or {}
        if not provenance or tuple(record["argv"]) != tuple(provenance.get("requested_argv", ())):
            raise runtime_errors.CheckError("Terminal command and provenance disagree")
        if target is not None:
            context = record.get("target_context") or {}
            expected = dataclasses.asdict(target)
            fields = ("epoch", "identity", "binding", "path", "major_minor", "diskseq", "sys_path",
                      "controller", "nsid", "sg", "protocol", "size", "logical", "physical")
            original_matches = all(context.get(name) == expected[name] for name in fields)
            verified = self._observation_target_bindings.get(identifier, {})
            verified_matches = all(verified.get(name) == expected[name] for name in fields)
            if expected["binding"] != "observed-device" or not (original_matches or verified_matches):
                raise runtime_errors.CheckError("Completion belongs to another target epoch, scope or geometry")
        start, end = provenance.get("started_monotonic"), provenance.get("finished_monotonic")
        if (type(start) not in (int, float) or type(end) not in (int, float) or
                not math.isfinite(start) or not math.isfinite(end) or start > end):
            raise runtime_errors.CheckError("Completion observation has no valid monotonic capture interval")
        if since is not None and start < since:
            raise runtime_errors.CheckError("Completion observation is stale for this operation")
        if successful and (type(record["status"]) is not int or record["status"] != 0 or
                not record["complete"] or record["actor_state"] != "terminated" or record["cleanup_causes"]):
            raise runtime_errors.CheckError("Completion needs successful, complete evidence after established termination")
        return copy.deepcopy(record)

    def terminal_source(self, identifier):
        """Resolve an actual owned result by its ID, including content checks.

        Result handles are weakly retained by the runner. A stage that needs
        old evidence must keep the original handle alive; a public record is
        never a replacement for an expired command result.
        """
        if not isinstance(identifier, str) or not identifier:
            raise runtime_errors.CheckError("Completion has no captured command identity")
        result = self._terminal_sources.get(identifier)
        if result is None:
            raise runtime_errors.CheckError("Completion source is unavailable or belongs to another invocation")
        self.terminal_observation(result)
        return result

    def confirm_discovery_observation(self, source, device):
        """Retain later verified attribution without rewriting the captured context.

        Native discovery learns protocol and identity from its SMART response.
        After revalidation establishes that device, bind the original response
        through its unchanged kernel instance/scope and native identity fields.
        This adds no command, freshness, completed work or execution authority.
        """
        record = self.terminal_observation(source)
        captured = record.get("target_context") or {}
        fields = ("path", "major_minor", "diskseq", "sys_path", "controller", "nsid", "sg", "size", "logical", "physical")
        if (captured.get("binding") != "observed-device" or
                any(captured.get(name) != getattr(device, name) for name in fields) or
                captured.get("protocol") not in ("", "unknown", device.protocol)):
            raise runtime_errors.CheckError("Discovery attribution has a changed kernel target, scope or geometry")
        if (not record["complete"] or record["actor_state"] != "terminated" or record["cleanup_causes"] or
                Path(source.argv[0]).name != "smartctl" or "--json=o" not in source.argv or source.argv[-1] != device.path):
            raise runtime_errors.CheckError("Discovery attribution needs the complete matching native SMART observation")
        disk_health.validate_smart_binding(device, disk_health.smart_response(source))
        context = dataclasses.asdict(self.set_target_context(device))
        if context == captured:
            return
        identifier = record["command_id"]
        previous = self._observation_target_bindings.get(identifier)
        if previous is not None and previous != context:
            raise runtime_errors.CheckError("A captured observation cannot be attributed to another verified target")
        if previous is None:
            self._observation_target_bindings[identifier] = copy.deepcopy(context)
            event = {"observation_id": identifier, "state": "target-attribution-verified",
                "captured_target_context": copy.deepcopy(captured), "verified_target_context": copy.deepcopy(context),
                "time": evidence_ledger.EvidenceLedger.timestamp()}
            self.observation_events.append(event)
            self.ui.event('observation.attribution', event, 'debug', identifier)

    def mark_diagnostic_recovered(self, original, equivalent, reason):
        before, after = self.observation_record(original), self.observation_record(equivalent)
        event = {"observation_id": before["id"], "state": "recovered-optional",
                 "equivalent_observation_id": after["id"], "reason": str(reason), "time": evidence_ledger.EvidenceLedger.timestamp()}
        self.observation_events.append(event)
        self.ui.event('observation.recovery', event, 'debug', before['command_id'])
        for entry in self.pending_diagnostics:
            if entry.get("source_result") is original:
                entry["recovery"] = copy.deepcopy(event)

    def process_model(self, argv):
        return command_contracts.command_process_model(argv)

    def dispatch_entered(self, argv, command_id=""):
        """Record the charge boundary before announcement and native spawn."""
        reservation = self.dispatch_reservation
        if reservation is None:
            return
        if reservation.argv != tuple(argv):
            raise runtime_errors.AuthorityConflict("Recovery dispatch does not match its reserved command")
        if reservation.entered and reservation.command_id != command_id:
            raise runtime_errors.AuthorityConflict("A recovery reservation cannot launch a second command")
        reservation.entered = True
        reservation.command_id = command_id
        reservation.simulated = self.simulated

    def command_started(self, argv, executable="", display=False, announce=False):
        """Snapshot provenance without running another utility or target probe."""
        identity = ()
        version, version_state = "", "not-observed"
        if self.simulated:
            executable, version_state = "", "synthetic"
        elif executable:
            try:
                observed = os.stat(executable)
                identity = (observed.st_dev, observed.st_ino, observed.st_size,
                            observed.st_mtime_ns, observed.st_ctime_ns)
            except OSError:
                pass  # Launch still fails through the supervised Popen path.
            cached = self.tool_versions.get(executable)
            if identity and cached is not None and cached[0] == identity:
                version, version_state = cached[1], "reported"
        self.command_sequence += 1
        provenance = models.CommandProvenance(tuple(argv), executable, identity, version, version_state,
            datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="microseconds"),
            simulated=self.simulated, command_id="C%s-%06d" % (self.invocation_id, self.command_sequence),
            target_context=self.target_context, started_monotonic=time.monotonic())
        normal_visibility, presentation_effect = command_contracts.command_transcript_policy(argv, display, announce)
        try:
            self.ui.events.start_command(provenance.command_id, argv, executable=executable,
                                         supplied_input=None, simulated=self.simulated,
                                         executable_identity=identity, reported_version=version,
                                         version_state=version_state, normal_visibility=normal_visibility,
                                         presentation_effect=presentation_effect, presentation_capture_limit=self.capture_limit,
                                         presentation_purpose=getattr(self.ui, 'presentation_purpose', '')
                                         if Path(argv[0]).name == 'smartctl' else '')
        except BaseException as exc:
            self.blocked_reason = "Command start evidence delivery failed: " + str(exc)
            raise
        return provenance

    def command_finished(self, result, provenance):
        """Attach immutable provenance and retain version observations by file."""
        version, state = provenance.reported_version, provenance.version_state
        arguments = provenance.requested_argv[1:]
        name = Path(provenance.requested_argv[0]).name
        known_query = next((query for tool, _category, query in command_contracts.HOST_TOOL_QUERIES if tool == name), None)
        version_query = arguments == ("--version",) or arguments == known_query
        if (version_query
                and result.returncode == 0 and not (result.interrupted or result.timed_out or
                    result.truncated or result.skipped)):
            lines = [line.strip() for line in (result.stdout + "\n" + result.stderr).splitlines()
                     if line.strip()]
            if lines:
                version = text_formatting.safe_text(lines[0])[:512]
                if not provenance.simulated and provenance.executable_identity:
                    state = "reported"
                    self.tool_versions[provenance.resolved_executable] = (
                        provenance.executable_identity, version)
                    self.tool_bindings[provenance.requested_argv[0]] = (
                        provenance.resolved_executable, provenance.executable_identity)
        result.provenance = dataclasses.replace(provenance, reported_version=version,
            version_state=state,
            finished_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="microseconds"),
            finished_monotonic=time.monotonic())
        self.last_result = result
        if self.simulated and result.actor_state == "unobserved":
            result.actor_state = "terminated"
        failure = None

        def finalizer(action):
            nonlocal failure
            try:
                return action()
            except BaseException as exc:
                if failure is None:
                    failure = exc
                return None

        # These are independent delivery/recording projections. A failure in
        # one must not suppress the terminal event for another surviving sink.
        finalizer(lambda: self.record_observation(result))
        if self.simulated:
            for stream in ('stdout', 'stderr'):
                if self.ui.events.has_open_stream(provenance.command_id, stream):
                    def retain_stream():
                        self.ui.events.native_bytes(provenance.command_id, stream,
                                                    getattr(result, stream).encode('utf-8', 'surrogatepass'))
                        return True
                    complete = finalizer(retain_stream) is True
                    finalizer(lambda: self.ui.events.close_stream(provenance.command_id, stream, complete=complete))
        terminal = {
            'status': result.returncode, 'interrupted': result.interrupted,
            'timed_out': result.timed_out, 'stop_kind': result.stop_kind,
            'actor_state': result.actor_state, 'elapsed_seconds': result.elapsed,
            'capture_truncated': result.truncated, 'cleanup_causes': result.cleanup_causes,
            'skipped': result.skipped, 'paused_seconds': result.pause_seconds,
            'stop_details': result.stop_details, 'stalled': result.stalled,
            'stall_reason': result.stall_reason, 'process_model': result.process_model,
            'progress_frames_omitted': result.progress_frames_omitted,
            'failure_causes': list(command_contracts.command_failure_causes(result)) if result.returncode or result.stop_kind else [],
            'native_warning_count': len(command_output.native_warning_lines(result)),
            'simulated': provenance.simulated}
        if failure is not None:
            terminal['evidence_finalization_error'] = type(failure).__name__
        finalizer(lambda: self.ui.events.finish_command(provenance.command_id, terminal))
        if failure is not None:
            raise failure
        return result

    def record_unlaunched(self, provenance, error, process_model, spawn_attempted=False):
        """Account for an observed attempt which never returned an owned worker.

        This is a control receipt, not the exit status of an executed native
        command or evidence of a completed range. Preserve the original cause.
        """
        if not self.ui.events.has_open_command(provenance.command_id):
            return
        interrupted = isinstance(error, (runtime_errors.Cancelled, KeyboardInterrupt))
        skipped = isinstance(error, (runtime_errors.SkipStep, runtime_errors.SurfaceFinished))
        result = models.CommandResult(list(provenance.requested_argv), 130 if interrupted or skipped else 125,
            elapsed=max(0.0, time.monotonic() - provenance.started_monotonic),
            interrupted=interrupted, skipped=True,
            actor_state="unobserved" if spawn_attempted else "not-launched",
            process_model=process_model,
            stop_kind="operator-skip" if skipped else getattr(error, "stop_kind", "") or "prelaunch-refusal",
            stop_details={"launch_attempted": spawn_attempted, "exception_type": type(error).__name__,
                          "reason": text_formatting.safe_text(str(error))[:2000]})
        try:
            self.command_finished(result, provenance)
        except BaseException as secondary:
            self.blocked_reason = "Unlaunched command evidence delivery failed: " + str(secondary)
            # Never replace the original refusal with a later sink failure.
        if not isinstance(error, (KeyboardInterrupt, SystemExit)):
            with contextlib.suppress(AttributeError, TypeError):
                error.command_result = result

    def validate_tool_binding(self, provenance):
        """A changed executable cannot inherit an earlier capability decision."""
        if provenance.simulated:
            return
        binding = self.tool_bindings.get(provenance.requested_argv[0])
        if binding is not None and binding != (provenance.resolved_executable,
                                                provenance.executable_identity):
            raise runtime_errors.CheckError("Executable changed after its capability observation: " +
                             provenance.requested_argv[0] +
                             "; start a new invocation and review the tools and plan again")

    @property
    def active_pid(self):
        return self.active.pid if self.active is not None else None

    @property
    def active_pgid(self):
        return self.active_pid

    def available(self, name):
        return shutil.which(name, path=constants.SAFE_PATH) is not None

    def local_io(self, label, callback, timeout=30.0, descriptor_count=0,
                 allow_active=False, pass_fds=()):
        """Supervise an internal blocking observation or descriptor open.

        One application event pair records the attempt and terminal boundary.
        allow_active is reserved for read-only monitoring of the currently owned
        target; a callback result is not an approval or completed coverage.
        """
        if self.active is not None and not allow_active:
            raise runtime_errors.CheckError('Nested local I/O requires an explicit read-only monitoring boundary')
        owner = self.active if allow_active else None
        if owner is not None and not callable(self._active_observer_control):
            raise runtime_errors.SupervisionError('Active observation lacks its native control contract')
        self.local_io_sequence += 1
        activity_id = "I%s-%06d" % (self.invocation_id, self.local_io_sequence)
        began = time.monotonic()
        if getattr(self, "internal_actor", None) is not None:
            raise runtime_errors.SupervisionError("An earlier internal actor has not settled")
        self.internal_actor = {"kind": "Local I/O", "activity_id": activity_id, "label": str(label),
            "state": "synthetic callback" if self.simulated else "launch pending",
            "began_monotonic": began, "observed_monotonic": began, "pid": None}
        try:
            self.ui.event("internal_io.start", {"activity_id": activity_id, "label": str(label),
                "timeout_seconds": timeout, "descriptor_count": descriptor_count,
                "active_observation": bool(owner), "simulated": bool(self.simulated)}, "debug")
        except BaseException:
            # No callback or helper was launched. Surviving evidence sinks
            # should retain an explicit not-launched actor boundary.
            self.internal_actor = None
            try:
                self.ui.event("internal_io.terminal", {"activity_id": activity_id, "label": str(label),
                    "status": "not-launched", "elapsed_seconds": time.monotonic() - began,
                    "simulated": bool(self.simulated)}, "debug")
            except BaseException:
                pass
            raise

        def observed(fields):
            self.internal_actor.update(fields)
        def notice(message):
            quiet = self.ui.quiet_depth
            self.ui.quiet_depth = 0
            try:
                self.ui.say(message, 'WARN' if 'stop pending' in message else 'STEP')
                self.show_additional_actors()
            finally:
                self.ui.quiet_depth = quiet

        def terminal(status, error=None):
            payload = {"activity_id": activity_id, "label": str(label), "status": status,
                "elapsed_seconds": time.monotonic() - began, "simulated": bool(self.simulated)}
            if error is not None:
                payload.update(exception_type=type(error).__name__, reason=text_formatting.safe_text(str(error))[:2000],
                               stop_kind=getattr(error, "stop_kind", ""))
            # The local worker boundary returned or raised after its own
            # custody contract. External provider settlement remains a
            # separate actor/receipt.
            self.internal_actor = None
            self.ui.event("internal_io.terminal", payload, "debug")

        def perform():
            if self.simulated:
                return callback()
            options = dict(timeout=timeout, heartbeat=min(max(self.heartbeat, 0.1), 5.0),
                           pass_fds=tuple(self.pass_fds) + tuple(pass_fds),
                           descriptor_count=descriptor_count, notice=notice, observation=observed,
                           pause_allowed=self._interactive_input() is not None)
            if owner is not None:
                options['control'] = self._active_observer_control
                options['pause_allowed'] = self._active_observer_can_pause
            try:
                return process_supervision.supervised_io(label, callback, **options)
            except runtime_errors.SessionStopped as exc:
                self.stop_reason = str(exc)
                raise
            except (runtime_errors.TargetStateStop, runtime_errors.SupervisionError, runtime_errors.Cancelled):
                raise
            except (runtime_errors.CheckError, OSError, UnicodeError) as exc:
                if allow_active:
                    raise runtime_errors.TargetStateStop('observer-unavailable', str(exc),
                        dict(getattr(exc, 'stop_details', {}), exception_type=type(exc).__name__)) from exc
                raise

        try:
            result = perform()
        except BaseException as original:
            # The worker boundary has settled according to its own supervision
            # contract. A second presentation fault may not hide the first cause.
            try:
                terminal("not-completed", original)
            except (runtime_errors.CheckError, OSError, ValueError):
                pass
            raise
        try:
            terminal("completed")
        except BaseException:
            # Descriptor custody has not reached the caller. Releasing only
            # these returned owned handles avoids retaining untracked storage.
            if descriptor_count and isinstance(result, tuple) and len(result) == 2:
                for fd in result[1]:
                    try:
                        os.close(fd)
                    except OSError:
                        pass
            raise
        return result

    def present_native_result(self, result, requested=True):
        """Native output is already published once by the command stream."""
        return False

    def remember_diagnostic(self, result, reason=''):
        """Keep bounded failure context while a routine probe is quiet."""
        lines = result.stderr.splitlines()
        if result.stdout:
            if result.stdout.lstrip().startswith('{'):
                try:
                    data = json.loads(result.stdout)
                    metadata = data.get('smartctl', {}) if isinstance(data, dict) else {}
                    messages = metadata.get('messages', []) if isinstance(metadata, dict) else []
                    lines += [message['string'] for message in messages if isinstance(message, dict) and isinstance(message.get('string'), str)] if isinstance(messages, list) else []
                    lines += command_output.smart_diagnostic_lines(data, result)
                    native = command_output.extract_smart_native(data)
                    if native:
                        lines += native.splitlines()
                    lines = list(dict.fromkeys(lines))
                except (ValueError, TypeError, RecursionError):
                    pass
                if not lines:
                    lines = ['Machine response did not establish a usable result; --output debug shows the raw body.']
            else:
                lines += result.stdout.splitlines()
        selected, shortened = command_output.diagnostic_excerpt(lines)
        observation = self.observation_record(result)
        if observation["id"] in self._presented_diagnostics:
            return
        entry = next((entry for entry in self.pending_diagnostics if entry.get("source_result") is result), None)
        if entry is None:
            entry = {"source_result": result}
            self.pending_diagnostics.append(entry)
        stderr, _ = command_output.diagnostic_excerpt(
            [line for line in result.stderr.splitlines() if line.strip() and not command_output.diagnostic_context_line(line)], limit=2, line_limit=160)
        entry.update(observation=observation, reason=str(reason), lines=selected, shortened=shortened, stderr=stderr)
        self.ui.event('diagnostic.retained', {'observation': observation, 'reason': str(reason),
                      'excerpt': selected, 'excerpt_shortened': shortened}, 'debug')
        evicted = max(0, len(self.pending_diagnostics) - 16)
        if evicted:
            self.diagnostics_evicted += evicted
            self.ui.event('diagnostic.excerpt_evicted', {'count': evicted,
                          'total': self.diagnostics_evicted, 'retained': 16,
                          'meaning': 'Only the bounded display queue; full selected events remain governed by the sink contract'}, 'display')
            self.pending_diagnostics = self.pending_diagnostics[-16:]

    def show_diagnostics(self):
        pending, self.pending_diagnostics = self.pending_diagnostics, []
        if self.diagnostics_evicted:
            self.ui.text('%s earlier diagnostic excerpts were evicted from the bounded display queue. '
                         'This display is incomplete; only a healthy complete log retains all observed events.' % self.diagnostics_evicted,
                         role='warning')
            self.diagnostics_evicted = 0
        for entry in pending:
            observation = entry['observation']
            argv, status = observation['argv'], observation['status']
            reason, lines = entry['reason'], entry['lines']
            self._presented_diagnostics.add(observation['id'])
            recovery = entry.get('recovery')
            if recovery:
                self.ui.text('Recovered optional query: ' + recovery['reason'] + '; original '
                             + observation['id'] + '; equivalent ' + str(recovery.get('equivalent_observation_id', 'see recovery event')) + '.',
                             role='recovery', minimum='verbose')
                continue
            name = Path(argv[0]).name if argv else 'Native diagnostic'
            chosen, shortened = command_output.presentation_diagnostics(lines)
            chosen = tuple(dict.fromkeys(tuple(entry.get('stderr', ())) + chosen))[:6]
            chosen = chosen or tuple(lines[:1]) or (reason or 'no complete native explanation',)
            chosen = tuple(transcript.native_text(line, observation.get('kind') == 'synthetic') for line in chosen)
            self.ui.say('%s returned %s: %s' % (name, status, chosen[0]), 'WARN')
            for line in chosen[1:]:
                self.ui.text(line, '  ', role='warning', minimum='concise')
            if shortened or entry.get('shortened'):
                self.ui.text('Further diagnostic context: Verbose or Debug.', role='secondary', minimum='concise')
            self.ui.text('Captured source: %s | %s | %s' % (observation['id'],
                         observation['captured_end_utc'] or 'capture time not recorded', shlex.join(argv)),
                         role='secondary', minimum='verbose')
            context = observation.get('target_context')
            if context:
                self.ui.text('Captured target: %s | epoch %s' % (context.get('identity'), context.get('epoch')),
                             role='secondary', minimum='verbose')
        return bool(pending)

    def report_suppressed_error(self, result, displayed=False):
        """Record material native exceptions independently of the chosen sink."""
        if not result.returncode:
            notices = command_output.native_warning_lines(result)
            if notices:
                if self.ui.quiet_depth:
                    self.remember_diagnostic(result, 'Native warning requires review')
                else:
                    for line in notices:
                        self.ui.say(line, 'WARN')
            return
        if Path(result.argv[0]).name == 'fuser' and result.returncode == 1 and not result.stderr.strip():
            return
        self.remember_diagnostic(result)
        # The operation/compatibility owner will classify this original failure.
        # Do not repeat a native error dump on every failed internal probe.
        if not self.ui.quiet_depth and self.target_context is None:
            self.show_diagnostics()

    def _interactive_input(self):
        try:
            fd = sys.stdin.fileno()
            return fd if self.interactive and self.ui.interactive_control_available() and os.isatty(fd) else None
        except (AttributeError, OSError, ValueError):
            return None

    @staticmethod
    def _heartbeat_text(snapshot, command):
        """Keep the latest report visible without turning it into coverage."""
        done, total = snapshot.get('reported_bytes'), snapshot.get('expected_bytes')
        if done is not None and total is not None:
            prefix = '%s/%s B reported; ' % (done, total)
        else:
            prefix = '%s: ' % command
        age = snapshot.get('no_increase_active_seconds')
        freshness = ('no increase %.1fs; ' % age if age is not None else '')
        state = snapshot['state']
        detail = ('stop pending, ownership retained' if snapshot['stop_pending'] else
                  'paused; ownership retained' if state == 'paused' else
                  '%s; ownership retained' % state if snapshot['control_open'] else
                  'waiting for native result')
        if (not snapshot['stop_pending'] and not snapshot['control_open'] and
                done is not None and total is not None and done >= total):
            detail = 'all transfer bytes reported; awaiting native completion / required persistence'
        output = ('output age %.1fs' % snapshot['output_age_seconds']
                  if snapshot.get('output_observed', True) else 'no native output yet')
        # Put the last count and current control state first so narrow live
        # rows cannot hide them behind elapsed/freshness decoration.
        return prefix + detail + '; ' + freshness + '%s; elapsed %.1fs; ETA unknown' % (
            output, snapshot['wall_seconds'])

    @staticmethod
    def _heartbeat_display(snapshot, command, width):
        """Keep complete facts in the event/log; fit whole tokens in a live row."""
        full = Runner._heartbeat_text(snapshot, command)
        if text_formatting.display_cells(full) <= width:
            return full
        done, total = snapshot.get('reported_bytes'), snapshot.get('expected_bytes')
        has_count = type(done) is int and type(total) is int and total > 0
        prefix = '%s/%s B reported' % (done, total) if has_count else command
        state = snapshot['state']
        if snapshot['stop_pending']:
            detail, short = 'stop pending; ownership retained', 'stop pending; held'
        elif snapshot['control_open']:
            detail, short = '%s; ownership retained' % state, '%s; held' % state
        elif has_count and done >= total:
            detail, short = 'completion/persistence pending', 'completion pending'
        else:
            detail, short = 'waiting for native result', 'result pending'
        age = snapshot.get('no_increase_active_seconds')
        freshness = ('no increase %.1fs; ' % age if age is not None else '')
        concise = ('%s%% reported' % min(100, max(0, done * 100 // total)) if has_count else '')
        candidates = [
            '%s; %s; %sETA unknown' % (prefix, detail, freshness),
            '%s; %s; %sETA unknown' % (prefix, short, freshness),
            '%s; %s; ETA unknown' % (prefix, detail),
            '%s; %s; %sETA unknown' % (concise, short, freshness) if concise else '',
            '%s; %s; ETA ?' % (concise, short) if concise else '',
            '%s; ETA unknown' % short, '%s; ETA ?' % state, 'ETA unknown',
        ]
        return next((item for item in candidates if item and text_formatting.display_cells(item) <= width),
                    text_formatting.clip_cells('ETA unknown', width))

    def set_firmware_actor(self, label, state, summary="", *, active=True):
        """Remember only the firmware state already observed by its owner."""
        now = time.monotonic()
        previous = self.firmware_actor
        if not active:
            self.firmware_actor = None
            return
        self.firmware_actor = {"kind": "Firmware", "activity_id": "device-managed",
            "label": label, "state": state, "summary": str(summary),
            "began_monotonic": previous.get("began_monotonic", now) if previous else now,
            "observed_monotonic": now, "pid": None}

    def show_additional_actors(self, native=None, primary_present=False):
        """Same-observation status; no new process/device queries."""
        board = status_board.snapshot(self, native, primary_present)
        self.ui.event("activity.snapshot", board, "display")

    @_control_output
    def _pause_status(self, snapshot=None, *, compact=False, command=''):
        """Publish one cached control snapshot for all display and file levels."""
        if snapshot is not None:
            self.ui.event('command.status', snapshot, 'debug', snapshot['command_id'])
        board = status_board.pause_snapshot(self, snapshot, command=command, show_details=not compact)
        self.ui.event('activity.snapshot', board, 'display')
        if self.surface_session is not None:
            for label, value in self.surface_session.status():
                self.ui.field(label, value)
            self.ui.text("Finish now settles the current checkpoint. Finish after cycle completes the current cycle unless its time limit comes first.")
            if compact and self.surface_session.fast:
                self.ui.text("For a FAST result, choose Finish surface now and let the remaining checks run. Skip step leaves its proof outstanding.")
        if command:
            # The exact copyable shell row remains available in Verbose or
            # when Details is deliberately selected; no parsing of its words.
            self.ui.say('$ ' + command, minimum='verbose' if compact else 'concise')

    @_control_output
    def _pause_display(self, state, command='', progress='', elapsed=0.0, autonomous=False, controls=True, snapshot=None, surface_skip=False):
        if snapshot is not None:
            state = snapshot['state']
        surface = self.surface_session
        if surface is not None:
            self.ui.event("surface.pause", surface.progress.snapshot(), "debug")
        self.ui.finish_progress()
        self.ui.section('Procedure paused' if state == 'paused' or surface is not None else 'Pause requested')
        if self.target_label:
            self.ui.field('Target', self.target_label)
        if surface is not None and surface.position:
            self.ui.field('Step %d of %d' % surface.position, self.operation_label or 'Surface test')
        else:
            self.ui.field('Activity', self.operation_label or 'Current command')
        if surface is None:
            self.ui.field('State', state + '; ownership retained')
        else:
            self.ui.field('State', 'Paused between commands' if state == 'completed' else state)
        self._pause_status(snapshot, compact=True, command=command)
        if surface is None:
            self.ui.field('Elapsed', '%.1fs wall time; ownership retained' % elapsed)
        if progress and snapshot is None:
            self.ui.text("Worker report (not accepted coverage): " + progress)
        if autonomous:
            self.ui.text('Firmware activity continues. Only progression to the next operation is paused.')
        elif state == 'completed':
            self.ui.text('No next command starts while this menu is open. Result checks may still be pending.')
        elif state in ('paused', 'pause requested', 'kernel-blocked'):
            self.ui.text('Suspending userspace does not cancel queued I/O or prove persistence.')
        else:
            self.ui.text('This command finishes at its safe boundary; no next command starts while this menu is open.')
        if not surface_skip and (surface is not None or self.target_context is not None):
            self.ui.text('Skip step unavailable at this required helper or safety boundary.', role='secondary')
        if controls:
            self._pause_controls(surface_skip=surface_skip)

    def _surface_skip_eligible(self, argv):
        # Only the principal reviewed transfer, never a persistence barrier,
        # observation, local remedy write during read, or unrelated worker.
        from . import surface_recovery
        session = self.surface_session
        if self.pause_mode != 'worker' or session is None or session.device is None or session.interval is None:
            return False
        scope = surface_recovery.checked_extent(argv, session.device.logical)
        start, count = session.interval
        return bool(scope and scope.mode == session.progress.stage and
                    start <= scope.offset < scope.offset + scope.length <= start + count)

    def _pause_actions(self, surface_skip=False):
        if getattr(self, 'surface_session', None) is not None:
            return ("yes", "no") + (("skip",) if surface_skip else ()) + ("finish", "cycle", "details")
        if getattr(self, 'target_context', None) is not None:
            return ("yes", "no", "details")
        return ("yes", "no", "skip", "details")

    def _control_action(self, choice, quitting, surface_skip=False):
        return control_state.pause_response(choice, self._pause_actions(surface_skip), quitting,
                                            surface=self.surface_session is not None)

    def _accept_resume(self, control, choice, action):
        control.resolve_decision(choice, action)
        if action in ("finish", "cycle"):
            self.surface_session.request(action)
        if self.surface_session is not None:
            self.ui.event("surface.resume", dict(self.surface_session.progress.snapshot(),
                                                  accepted_control=action), "debug")

    @_control_output
    def _pause_controls(self, quitting=False, control=None, surface_skip=False, *, keep_focus=False):
        if quitting == 'skip':
            self.ui.text('Skip ' + self.operation_label + ': its outstanding required evidence stays missing. '
                         'Only this owned step is stopped or omitted; completed evidence is retained. '
                         'No returns to the pause menu.', role='warning')
        elif quitting:
            self.ui.text('No returns to Resume; no work restarts.', role='secondary')
        else:
            self.ui.text('Ctrl+C keeps these controls open.', role='secondary')
        if quitting:
            choices = ('yes', 'no')
        else:
            choices = self._pause_actions(surface_skip)
            if control is None and getattr(self, 'surface_session', None) is None:
                choices = tuple(choice for choice in choices if choice != 'details')
        label = 'Skip this step?' if quitting == 'skip' else 'Quit this run?' if quitting else 'Resume this run'
        panel = self.ui.panel(label, choices,
                              'no' if quitting else 'yes', 'no' if quitting else 'stay')
        if control is not None:
            control.reset(panel.label, panel.actions, panel.default, panel.escape, keep_focus=keep_focus)
        else:
            self.ui.text(self.ui.choice_text(panel), role='strong')
            self.ui.text(self.ui.prompt_text(panel), role='strong')

    @staticmethod
    def _pause_choice(choice, quitting=False):
        return control_state.pause_response(choice, ('yes', 'no', 'skip', 'details'), quitting)

    def target_check_due(self, now, last_check):
        if self.tick_due is not None and self.tick_check == self.tick_due[0]:
            return self.tick_due[1](now)
        return now - last_check >= self.tick_interval

    def pause_point(self, label='', autonomous=False, *, surface_skip=False):
        """Interactive hold at an existing safe boundary, e.g. a firmware wait.

        Consume a deferred request in ordinary code, never a signal handler. SIGTERM,
        SIGHUP and EOF cancel without an unanswered prompt.
        """
        fd = self._interactive_input()
        if fd is None:
            self.stop_reason = 'Interrupted without an interactive terminal'
            raise runtime_errors.SessionStopped(self.stop_reason)
        old_label = self.operation_label
        old_quiet = self.ui.quiet_depth
        self.ui.quiet_depth = 0
        if label:
            self.operation_label = label
        old_handlers = {s: signal.getsignal(s) for s in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)}
        pending = [False, False]
        def request(signum, _frame):
            pending[0 if signum == signal.SIGINT else 1] = True
            if signum != signal.SIGINT and not self.stop_reason:
                self.stop_reason = signal.Signals(signum).name + ' requested an orderly stop'
        selector = None
        control = None
        started = time.monotonic()
        last_check = started
        old_suspended_at = self.surface_suspended_at
        if not autonomous and old_suspended_at is None:
            self.surface_suspended_at = started
        try:
            for signum in old_handlers:
                signal.signal(signum, request)
            selector = selectors.DefaultSelector()
            selector.register(fd, selectors.EVENT_READ)
            self.state = 'waiting' if autonomous else 'paused'
            self._pause_display(self.state, autonomous=autonomous, controls=False, surface_skip=surface_skip)
            control = self.ui.control_input('Resume this run', self._pause_actions(surface_skip), default='yes', escape='stay', fd=fd, trace_owner='runner-control')
            quitting = False
            while True:
                now = time.monotonic()
                if control_state.CONTROL_MAILBOX.consume_pause():
                    pending[0] = True
                if self.tick_check and self.target_check_due(now, last_check):
                    self.tick_check()
                    last_check = now
                if pending[1]:
                    control.resolve_decision(None, None, 'stopped', self.stop_reason)
                    raise runtime_errors.SessionStopped(self.stop_reason or 'Termination requested while paused')
                if pending[0]:
                    pending[0] = False
                    self.ui.text('Still paused.' if self.state == 'paused' else
                                 'Control remains open; refreshing observed status.')
                    if self.surface_session is None:
                        self._pause_display(self.state, elapsed=now - started, autonomous=autonomous,
                                            controls=False, surface_skip=surface_skip)
                    self._pause_controls(quitting, control, surface_skip, keep_focus=True)
                answers = []
                for _key, _event in selector.select(0.25):
                    data = os.read(fd, 4096)
                    if not data:
                        self.stop_reason = 'Terminal input ended while paused'
                        control.resolve_decision(None, None, 'end-of-input', self.stop_reason)
                        raise runtime_errors.SessionStopped(self.stop_reason)
                    try:
                        answer = control.feed(data)
                    except EOFError:
                        self.stop_reason = 'Terminal input ended while paused'
                        control.resolve_decision(None, None, 'end-of-input', self.stop_reason)
                        raise runtime_errors.SessionStopped(self.stop_reason)
                    except KeyboardInterrupt:
                        pending[0] = True
                        continue
                    if answer is not None:
                        answers.append(answer)
                if not answers:
                    answer = control.poll()
                    if answer is not None:
                        answers.append(answer)
                for answer in answers[:1]:
                    choice = answer.strip().lower() or control.panel.default
                    self.ui.record('Pause action%s: %s\n' % (' (skip confirmation)' if quitting == 'skip' else ' (quit confirmation)' if quitting else '', text_formatting.safe_text(choice) or 'no'))
                    action = self._control_action(choice, quitting, surface_skip)
                    if pending[0] or pending[1] or control_state.CONTROL_MAILBOX.pause_pending:
                        control.resolve_decision(choice, None, 'pause-before-acceptance')
                        continue
                    if action in ('resume', 'finish', 'cycle'):
                        try:
                            if self.resume_check:
                                self.resume_check()
                        except BaseException as exc:
                            try:
                                control.resolve_decision(choice, None, 'guard-refused', str(exc))
                            except Exception:
                                pass  # Preserve the original stop and custody boundary.
                            raise
                        if pending[0] or pending[1] or control_state.CONTROL_MAILBOX.pause_pending:
                            control.resolve_decision(choice, None, 'pause-before-acceptance')
                            continue
                        self._accept_resume(control, choice, action)
                        self.ui.say('Resuming at the existing boundary; completed work is retained.')
                        return time.monotonic() - started
                    control.resolve_decision(choice, None if action == 'invalid' else action,
                                             'invalid-choice' if action == 'invalid' else 'accepted')
                    if action == 'skip':
                        raise runtime_errors.SkipStep('Operator skipped this step at a safe boundary')
                    if action == 'quit':
                        raise runtime_errors.OperatorQuit('Operator confirmed quit at a safe boundary')
                    if action in ('confirm', 'skip-confirm', 'review'):
                        quitting = 'skip' if action == 'skip-confirm' else action == 'confirm'
                    elif action == 'details':
                        self.ui.subheading('Control details')
                        self._pause_status()
                    else:
                        self.ui.text('Choose a displayed action.', role='warning')
                    self._pause_controls(quitting, control, surface_skip)
        finally:
            original_error = sys.exc_info()[1]
            close_error = None
            try:
                if control is not None:
                    control.close()
            except Exception as exc:
                close_error = exc
            finally:
                if selector:
                    selector.close()
                for signum, handler in old_handlers.items():
                    signal.signal(signum, handler)
                if pending[0]:
                    control_state.CONTROL_MAILBOX.request_pause()
                self.surface_suspended_at = old_suspended_at
                self.operation_label = old_label
                self.ui.quiet_depth = old_quiet
                self.state = 'quiescent'
            if close_error is not None:
                if original_error is None:
                    raise close_error
                self.ui._fallback('Terminal cleanup also failed after the original stop: ' + text_formatting.safe_text(close_error) + '\n')
            if original_error is None and self.surface_session is not None and not pending[0]:
                self.ui._restore_surface_row()

    def run(self, argv, timeout=0.0, display=True, announce=True):
        control_state._raise_if_session_stopped(self)
        controller = vars(self).get("recovery_controller")
        if isinstance(controller, recovery_control.RecoveryController) and controller.dispatch_route is not None:
            timeout = controller.timeout(controller.dispatch_route, timeout)
        if isinstance(controller, recovery_control.RecoveryController) and controller.active_route is not None and not controller.dispatch_depth:
            return controller.dispatch(controller.active_route, argv,
                lambda: self._run(argv, timeout=controller.timeout(controller.active_route, timeout), display=display, announce=announce))
        return self._run(argv, timeout=timeout, display=display, announce=announce)

    def _run(self, argv, timeout=0.0, display=True, announce=True):
        control_state._raise_if_session_stopped(self)
        if getattr(self, 'blocked_reason', '') or self.ui.audit_failed:
            raise runtime_errors.CheckError('Native commands disabled after audit/supervision failure; start a newly audited invocation')
        if self.active is not None:
            raise runtime_errors.CheckError('Nested command launch during active supervision is prohibited')
        argv = [str(x) for x in argv]
        command_contracts.validate_command_contract(argv)
        process_model = self.process_model(argv)
        if process_model not in ("same-session", "threaded-session"):
            raise runtime_errors.CheckError("Native backend returned an unqualified process model")
        if not argv or not self.available(argv[0]):
            raise runtime_errors.CheckError('Required executable unavailable: ' + (argv[0] if argv else '<empty>'))
        requested_display = display
        display = bool(requested_display)
        machine = any(x.startswith('--json') or x == '--output-format=json' for x in argv)
        native_progress = Path(argv[0]).name == 'dd' and 'status=progress' in argv
        capture = command_output.CommandOutputCapture(self.capture_limit,
            fio_json=Path(argv[0]).name == 'fio' and '--output-format=json' in argv)
        fio_stream = capture.fio
        progress_interval = 1.0 if native_progress else None
        if fio_stream:
            interval = next((part.split('=', 1)[1] for part in argv
                             if part.startswith('--status-interval=')), '')
            if interval.isdecimal() and int(interval) > 0:
                progress_interval = float(interval)
        # Do not turn a short preference into a timeout before the next native
        # status report is due. No watchdog is inferred for quiet commands.
        watchdog_limit = (max(self.stall_seconds, 2 * progress_interval)
                          if self.stall_seconds > 0 and progress_interval else 0.0)
        fio_frames_seen = 0
        real_argv = [shutil.which(argv[0], path=constants.SAFE_PATH)] + argv[1:]
        started = time.monotonic()
        # Utility execution must not inherit Python injection, shell startup,
        # dynamic loader or application-specific override variables.
        env = dict(PATH=constants.SAFE_PATH, LC_ALL='C', LANG='C', PAGER='cat',
                   SYSTEMD_PAGER='cat', TERM=os.environ.get('TERM', 'dumb'))
        # Native human inventory uses UTF-8 box drawing where available.
        # Machine parsers retain the invariant C locale.
        if Path(argv[0]).name == "lsblk" and "--output" in argv and not machine and "--paths" not in argv:
            env["LC_ALL"] = env["LANG"] = "C.UTF-8"
        proc = sel = None
        last_output = last_heartbeat = last_progress = last_check = started
        output_received = False
        progress_tail = ''
        progress_total = progress_measurement = None
        progress_high_water = 0
        progress_active_at = None
        stall_reason = ''
        if native_progress and any(part.startswith('iflag=') and 'count_bytes' in part for part in argv):
            count_arg = next((part[6:] for part in argv if part.startswith('count=')), '')
            if count_arg.isdecimal():
                progress_total = int(count_arg)
        if fio_stream:
            progress_total = command_output.fio_progress_total(argv)
        progress_label = command_output.transfer_work_label(argv)
        interrupted = timed_out = skipped = ever_paused = False
        failure = original_failure = None
        cleanup_causes = []
        code = None
        stopping = None
        sent_term = sent_kill = False
        pause_pending = cancel_pending = False
        stock_sigint = False
        # Neither a setting nor a generic command may opt into continuation.
        # The exact one-shot listing has no target/effect context or native
        # interactive control menu; all other signals remain ordinary stops.
        allow_stock_sigint = (self._settled_stock_interrupt and self.target_context is None and
                              not self.interactive and Path(argv[0]).name == 'lsblk' and
                              len(argv) in (3, 5) and argv[1] == '--output' and
                              argv[2] in ({columns for _, columns in constants.STOCK_INVENTORY_PROFILES} | {'NAME,SIZE,TYPE'}) and
                              (len(argv) == 3 or argv[3] == '--width' and argv[4].isascii() and argv[4].isdecimal()))
        pause_seconds = 0.0
        paused_at = None
        menu = False
        quitting = False
        menu_quiet = None
        stdin_registered = False
        control = None
        stdin_fd = self._interactive_input()
        pause_capable = self.pause_mode == 'worker'
        surface_skip = self._surface_skip_eligible(argv)
        last_pause_state = ''
        old_handlers = {s: signal.getsignal(s) for s in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)}

        def signal_child(signum):
            if proc is not None:
                try:
                    os.killpg(proc.pid, signum)
                    return True
                except OSError:
                    pass
            return False

        def worker_alive():
            # Do not reap the leader until its whole group and output have
            # settled. Holding the waitable PID prevents numeric PID/group
            # reuse from transferring later signals to an unrelated process.
            if proc.returncode is not None:
                return False
            result = os.waitid(os.P_PID, proc.pid, os.WEXITED | os.WNOHANG | os.WNOWAIT)
            return result is None or result.si_pid == 0

        def status_snapshot(now, group_states=None, group_observed=False):
            # Reuse the supervisor's existing observation. Presentation may not
            # scan /proc, poll a device, or authorize a replacement worker.
            active = max(0.0, now - started - pause_seconds -
                         (now - paused_at if paused_at is not None else 0))
            states = None
            if group_observed:
                states = {}
                for observed in group_states or ():
                    state = observed if observed in ('R', 'S', 'D', 'T', 't', 'I', 'Z', 'X') else '?'
                    states[state] = states.get(state, 0) + 1
            # A heartbeat or first Ctrl+C can see a kernel wait before the
            # control loop has classified the group. Describe this sample
            # without suspending the active clock or changing stop handling.
            label = self.state
            if states and 'D' in states and label in ('running', 'pause requested', 'paused'):
                label = 'kernel-blocked'
            return {'command_id': provenance.command_id, 'pid': proc.pid, 'pgid': proc.pid,
                    'process_model': process_model, 'state': label,
                    'observed_task_states': states, 'control_open': menu,
                    'stop_pending': stopping is not None,
                    'wall_seconds': max(0.0, now - started), 'active_seconds': active,
                    'output_observed': output_received,
                    'output_age_seconds': max(0.0, now - last_output),
                    'reported_bytes': progress_measurement[0] if progress_measurement else None,
                    'expected_bytes': progress_total,
                    'no_increase_active_seconds': max(0.0, active - progress_active_at)
                        if progress_active_at is not None else None,
                    'deadline_remaining_seconds': max(0.0, timeout - active) if timeout else None,
                    'coverage_validated': False, 'hardware_quiescence_established': False}

        def secondary(exc, phase):
            item = {'phase': phase, 'exception_type': type(exc).__name__,
                    'message': text_formatting.safe_text(str(exc))[:4096]}
            try:
                self.ui.event('command.cleanup_failure', item, 'debug', provenance.command_id)
            except Exception:
                pass  # The failed delivery is itself a held session condition.
            if item not in cleanup_causes:
                if len(cleanup_causes) < 32:
                    cleanup_causes.append(item)
                else:
                    cleanup_causes[-1]['later_causes_omitted'] = cleanup_causes[-1].get('later_causes_omitted', 0) + 1

        def classify_stop(exc):
            if self.ui.audit_failed:
                return 'output-failure'
            if getattr(exc, 'stop_kind', ''):
                return exc.stop_kind
            if isinstance(exc, runtime_errors.SkipStep):
                return 'operator-skip'
            if isinstance(exc, (runtime_errors.Cancelled, KeyboardInterrupt, SystemExit)):
                return 'operator-interruption'
            return 'guard-stop' if isinstance(exc, runtime_errors.CheckError) else 'supervisor-error'

        def retain_failure(exc):
            nonlocal failure, original_failure
            kind = classify_stop(exc)
            if failure is not None:
                secondary(exc, 'additional-stop')
                return
            original_failure = exc
            failure = exc if isinstance(exc, (runtime_errors.CheckError, KeyboardInterrupt, SystemExit)) else runtime_errors.SupervisionError(
                'Command supervision failed: ' + str(exc), {'exception_type': type(exc).__name__})
            failure.stop_kind = kind
            failure.stop_details = dict(getattr(exc, 'stop_details', {}))
            failure.stop_details.setdefault('exception_type', type(exc).__name__)
            prefix = ('Target safety stop: ' if kind in runtime_errors.TARGET_STOP_KINDS or kind == 'guard-stop' else
                      'Command output failed: ' if kind == 'output-failure' else 'Command supervision failed: ')
            self.blocked_reason = prefix + str(exc)

        def emergency_notice(message):
            # A renderer/logger may be the failed component. Terminate any
            # open progress line before this independent bounded fallback.
            try:
                sys.stderr.write('\nDISKTEST: ' + text_formatting.safe_text(message)[:4096] + '\n')
                sys.stderr.flush()
            except (OSError, ValueError):
                pass

        def request(signum, _frame):
            # Flags only: no UI, logging, locks, process inspection or signals.
            nonlocal pause_pending, cancel_pending, stock_sigint
            if (signum == signal.SIGINT and allow_stock_sigint and proc is not None and not self.stop_reason):
                # Stop the owned listing, not the whole invocation. No new
                # work is authorized until the terminal receipt settles and an
                # independent No-default decision is made at the caller.
                stock_sigint = True
                cancel_pending = True
            elif signum == signal.SIGINT and stdin_fd is not None and stopping is None:
                pause_pending = True
            else:
                stock_sigint = False
                cancel_pending = True
                if not self.stop_reason:
                    self.stop_reason = signal.Signals(signum).name + ' requested an orderly stop'

        def finish_pause(now):
            nonlocal paused_at, pause_seconds
            if paused_at is not None:
                pause_seconds += max(0.0, now - paused_at)
                self.pending_surface_pause = pause_seconds
                self.surface_suspended_at = None
                paused_at = None

        def observe_control_state(now, group_running, group_states):
            nonlocal paused_at
            if pause_capable and group_running:
                self.state = ('paused' if group_states and all(s in ('T', 't') for s in group_states) else
                              'kernel-blocked' if 'D' in group_states else 'pause requested')
            else:
                self.state = 'waiting' if group_running else 'completed'
            if self.state == 'paused' and paused_at is None:
                paused_at = now
                self.surface_suspended_at = now
            elif self.state != 'paused':
                finish_pause(now)

        def stop(now, skip=False):
            nonlocal interrupted, skipped, stopping, menu, stdin_registered, control
            interrupted = True
            skipped = skipped or skip
            finish_pause(now)
            if stopping is None:
                stopping = now
                # Queue termination before continuing a suspended worker so its
                # signal handler can finish. No further operation is authorized.
                signal_child(signal.SIGINT)
                signal_child(signal.SIGCONT)
            menu = False
            if stdin_registered:
                sel.unregister(stdin_fd)
                stdin_registered = False
            if control is not None:
                control.resolve_decision(None, None, 'stopped', self.stop_reason or
                                         ('Command deadline exceeded' if timed_out else 'Stop requested'))
                control.close()
                control = None
            self.state = 'skip requested' if skipped else 'cancelling'
            self.ui.say(('Skip' if skipped else 'Cancel') + ' requested; waiting for actual worker exit. Ownership retained; partial work is not a pass.', 'WARN')

        def observation_control(event):
            # A local required observer may still be settling. Keep one native
            # stop clock and pause accounting while its parent forwards control
            # requests; no renderer or new command is involved here.
            nonlocal pause_pending, ever_paused, interrupted, stopping, sent_term, sent_kill
            now = time.monotonic()
            if event == 'pause' and stopping is None:
                pause_pending = ever_paused = True
                if pause_capable:
                    signal_child(signal.SIGSTOP)
                    self.state = 'pause requested'
                return
            if event == 'stop':
                interrupted = True
                finish_pause(now)
                if stopping is None:
                    stopping = now
                    signal_child(signal.SIGINT)
                    signal_child(signal.SIGCONT)
                self.state = 'stop pending'
            if stopping is not None:
                if now - stopping >= self.cancel_grace and not sent_term:
                    sent_term = True
                    signal_child(signal.SIGTERM)
                    signal_child(signal.SIGCONT)
                if now - stopping >= self.kill_grace and not sent_kill:
                    sent_kill = True
                    signal_child(signal.SIGKILL)

        def choose_pause_action(choice):
            nonlocal menu, quitting, stdin_registered, menu_quiet, control
            choice = choice.strip().lower() or control.panel.default
            self.ui.record('Pause action%s: %s\n' % (' (skip confirmation)' if quitting == 'skip' else ' (quit confirmation)' if quitting else '', text_formatting.safe_text(choice)))
            action = self._control_action(choice, quitting, surface_skip)
            if pause_pending or cancel_pending or control_state.CONTROL_MAILBOX.pause_pending:
                control.resolve_decision(choice, None, 'pause-before-acceptance')
                return
            if action in ('resume', 'finish', 'cycle'):
                try:
                    if self.resume_check:
                        self.resume_check()  # Preserve the typed guard failure in cleanup.
                except BaseException as exc:
                    try:
                        control.resolve_decision(choice, None, 'guard-refused', str(exc))
                    except Exception:
                        pass  # Preserve the original guard failure while settling the worker.
                    raise
                if pause_pending or cancel_pending or control_state.CONTROL_MAILBOX.pause_pending:
                    control.resolve_decision(choice, None, 'pause-before-acceptance')
                    return
                self._accept_resume(control, choice, action)
                observed_suspension = self.state == 'paused'
                finish_pause(time.monotonic())
                if control is not None:
                    control.close()
                    control = None
                if pause_capable:
                    signal_child(signal.SIGCONT)
                menu = False
                sel.unregister(stdin_fd)
                stdin_registered = False
                self.state = 'running' if worker_alive() else 'completed'
                if self.state == 'completed':
                    resume_message = ('Native worker leader has exited; waiting for owned activity and output '
                                      'to settle. Reported progress is retained.')
                elif observed_suspension:
                    resume_message = ('Resuming the same worker after observed suspension; '
                                      'reported progress is retained.')
                else:
                    resume_message = 'Continuing the same attempt; reported progress is retained.'
                self.ui.say(resume_message)
                if menu_quiet is not None:
                    self.ui.quiet_depth = menu_quiet
                    menu_quiet = None
            elif action == 'skip':
                control.resolve_decision(choice, action)
                stop(time.monotonic(), skip=True)
            elif action == 'quit':
                control.resolve_decision(choice, action)
                self.quit_confirmed = True
                stop(time.monotonic())
            else:
                control.resolve_decision(choice, None if action == 'invalid' else action,
                                         'invalid-choice' if action == 'invalid' else 'accepted')
                if action in ('confirm', 'skip-confirm', 'review'):
                    quitting = 'skip' if action == 'skip-confirm' else action == 'confirm'
                elif action == 'details':
                    self.ui.subheading('Control details')
                    self._pause_status(status_snapshot(time.monotonic(), group_states, group_observed),
                                       command=shlex.join(argv))
                else:
                    self.ui.text('Choose a displayed action.', role='warning')
                self._pause_controls(quitting, control, surface_skip)

        def check_target():
            nonlocal pause_seconds, pause_pending, cancel_pending
            active_before = worker_alive() or bool(process_supervision.owned_group_states(proc.pid))
            try:
                self.tick_check()
                return
            except runtime_errors.ReaderContention as conflict:
                if (self.reader_clear_check is None or stopping is not None or self.ui.audit_failed
                        or active_before and conflict.stop_details.get("settled_boundary_only")):
                    raise
                active = worker_alive() or bool(process_supervision.owned_group_states(proc.pid))
                # A waitable exit is deliberately not reaped yet. A previously
                # completed command cannot become an interrupted command only
                # because a transient reader was seen while draining its output.
                suspended_at = None
                if active:
                    if (not pause_capable or Path(argv[0]).name not in ("dd", "fio")
                            or conflict.stop_details.get("settled_boundary_only")):
                        raise
                    if not signal_child(signal.SIGSTOP):
                        if worker_alive() or process_supervision.owned_group_states(proc.pid):
                            raise
                    deadline = time.monotonic() + 5.0
                    while True:
                        control_state._raise_if_session_stopped(self)
                        if cancel_pending:
                            raise runtime_errors.SessionStopped("Session stop during reader ownership wait")
                        states = process_supervision.owned_group_states(proc.pid)
                        alive = worker_alive()
                        if not alive and not states:
                            active = False
                            break
                        if states and all(state in ('T', 't') for state in states):
                            suspended_at = time.monotonic()
                            break
                        if time.monotonic() >= deadline:
                            raise runtime_errors.TargetStateStop("consumer-conflict",
                                "Cannot establish suspended worker tasks during reader ownership wait", conflict.stop_details)
                        time.sleep(0.05)
                self.state = 'paused' if active else 'completed'
                try:
                    self.reader_clear_check(conflict)
                    control_state._raise_if_session_stopped(self)
                    if cancel_pending or stopping is not None:
                        raise runtime_errors.SessionStopped("Session stop during reader ownership wait")
                    if active:
                        states = process_supervision.owned_group_states(proc.pid)
                        if (worker_alive() or states) and (not states or not all(state in ('T', 't') for state in states)):
                            raise runtime_errors.TargetStateStop("consumer-conflict",
                                "Worker suspension changed during reader ownership wait", conflict.stop_details)
                        # A manual pause request or an existing pause menu owns
                        # the next resume decision. Never send CONT past it.
                        if not (menu or pause_pending or control_state.CONTROL_MAILBOX.pause_pending):
                            if (worker_alive() or states) and not signal_child(signal.SIGCONT):
                                raise runtime_errors.SupervisionError("Could not resume owned suspended worker")
                            self.state = 'running'
                    else:
                        self.state = 'running'  # Complete normal stream/exit settlement.
                finally:
                    if suspended_at is not None and paused_at is None:
                        pause_seconds += max(0.0, time.monotonic() - suspended_at)

        def finish_after_failure():
            """Drain/reap even when selector creation or audit output failed."""
            stop_started = stopping if stopping is not None else time.monotonic()
            signal_child(signal.SIGINT)
            signal_child(signal.SIGCONT)
            pipes = []
            for stream, pipe in (('stdout', proc.stdout), ('stderr', proc.stderr)):
                if pipe is not None and not pipe.closed:
                    try:
                        os.set_blocking(pipe.fileno(), False)
                        pipes.append((stream, pipe))
                    except (OSError, ValueError) as exc:
                        secondary(exc, 'prepare-output-drain')
                        with contextlib.suppress(OSError, ValueError):
                            pipe.close()
            term_sent, kill_sent = sent_term, sent_kill
            disabled_capture = set()
            last_notice = stop_started
            while True:
                try:
                    active = worker_alive() or bool(process_supervision.owned_group_states(proc.pid))
                except Exception as exc:
                    secondary(exc, 'observe-worker-exit')
                    active = True
                if not (active or pipes):
                    return proc.wait()
                self.state = 'stop pending'
                duration = time.monotonic() - stop_started
                if duration >= self.cancel_grace and not term_sent:
                    term_sent = True
                    signal_child(signal.SIGTERM)
                    signal_child(signal.SIGCONT)
                if duration >= self.kill_grace and not kill_sent:
                    kill_sent = True
                    signal_child(signal.SIGKILL)
                had_data = False
                for stream, pipe in list(pipes):
                    try:
                        data = os.read(pipe.fileno(), 65536)
                    except BlockingIOError:
                        continue
                    except (OSError, ValueError) as exc:
                        secondary(exc, 'drain-' + stream)
                        data = b''
                    if data:
                        had_data = True
                        try:
                            self.ui.events.native_bytes(provenance.command_id, stream, data)
                        except Exception as exc:
                            secondary(exc, 'raw-event-' + stream)
                        if stream not in disabled_capture:
                            try:
                                capture.feed(stream, data)
                            except Exception as exc:
                                secondary(exc, 'capture-' + stream)
                                disabled_capture.add(stream)
                                capture.truncated = True
                    else:
                        try:
                            self.ui.events.close_stream(provenance.command_id, stream, complete=True)
                        except Exception as exc:
                            secondary(exc, 'raw-close-' + stream)
                        if stream not in capture.closed and stream not in disabled_capture:
                            try:
                                capture.close(stream)
                            except Exception as exc:
                                secondary(exc, 'capture-close-' + stream)
                                capture.truncated = True
                        with contextlib.suppress(OSError, ValueError):
                            pipe.close()
                        pipes.remove((stream, pipe))
                if time.monotonic() - last_notice >= max(1.0, min(self.heartbeat, 5.0)):
                    emergency_notice('stop pending; ownership retained until all supported worker tasks exit')
                    last_notice = time.monotonic()
                if not had_data:
                    time.sleep(0.05)

        # The attempt starts only after pure preflight/setup. Every refused
        # attempt after this event receives one explicit not-launched terminal.
        provenance = self.command_started(argv, real_argv[0], display=display, announce=announce)
        spawn_attempted = False
        try:
            self.validate_tool_binding(provenance)
            self.dispatch_entered(argv, provenance.command_id)
            self.history.append(list(argv))
            self.ui.event('command.admitted', {'spawn_attempted': False, 'target_bound': self.target_context is not None},
                          'debug', provenance.command_id)
            if announce:
                self.last_visible_argv = tuple(argv)
            # A non-main-thread caller fails here before creating any worker.
            signal.signal(signal.SIGINT, request)
        except BaseException as exc:
            self.record_unlaunched(provenance, exc, process_model)
            raise
        try:
            for signum in (signal.SIGTERM, signal.SIGHUP):
                signal.signal(signum, request)
            if control_state.CONTROL_MAILBOX.consume_pause():
                if stdin_fd is not None:
                    pause_pending = True
                else:
                    cancel_pending = True
                    self.stop_reason = 'Interrupted without an interactive terminal'
            if cancel_pending:
                raise runtime_errors.SessionStopped(self.stop_reason or 'Stopped before command launch')
            while pause_pending or control_state.CONTROL_MAILBOX.pause_pending:
                control_state.CONTROL_MAILBOX.clear_pause()
                pause_pending = False
                ever_paused = True
                pause_seconds += self.pause_point('Before command launch', surface_skip=surface_skip)
                self.pending_surface_pause = pause_seconds
                if cancel_pending:
                    raise runtime_errors.SessionStopped(self.stop_reason or 'Stopped before command launch')
            self.state = 'preparing'
            if self.job_history is not None:
                # Intent was retained before the pause. Recheck destination
                # after waiting and immediately before the possible effect.
                self.job_history.checkpoint()
            if self.surface_session is not None and self.pause_mode == "worker":
                self.surface_session.before_launch(argv)
            if self.dispatch_reservation is not None:
                self.dispatch_reservation.spawn_attempted = True
            spawn_attempted = True
            proc = subprocess.Popen(real_argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                    stderr=subprocess.PIPE, env=env, shell=False,
                                    start_new_session=True, pass_fds=tuple(self.pass_fds))
            self.active = proc
            if self.job_history is not None:
                self.ui.event("command.launch", {"pid": proc.pid, "simulated": False}, "debug",
                              provenance.command_id)
            if self.dispatch_reservation is not None:
                self.dispatch_reservation.launched = True
                self.dispatch_reservation.pid = proc.pid
            self._active_observer_control = observation_control
            self._active_observer_can_pause = stdin_fd is not None
            self.state = 'running'
            sel = selectors.DefaultSelector()
            sel.register(proc.stdout, selectors.EVENT_READ, 'stdout')
            sel.register(proc.stderr, selectors.EVENT_READ, 'stderr')
            while True:
                now = time.monotonic()
                if control_state.CONTROL_MAILBOX.consume_pause():
                    if stdin_fd is not None:
                        pause_pending = True
                    else:
                        cancel_pending = True
                        self.stop_reason = 'Interrupted without an interactive terminal'
                if self.tick_check and stopping is None and self.target_check_due(now, last_check):
                    check_target()
                    now = last_check = time.monotonic()
                leader_running = worker_alive()
                group_observed = menu or pause_pending or not leader_running
                group_states = process_supervision.owned_group_states(proc.pid) if group_observed else ['?']
                group_running = leader_running or bool(group_states)
                if menu:
                    # A Ctrl+C refresh and its snapshot must describe this
                    # observation, never the preceding loop's stopped state.
                    observe_control_state(now, group_running, group_states)
                output_open = any(key.data != 'input' for key in sel.get_map().values())
                if not (group_running or output_open or menu or pause_pending or cancel_pending):
                    break
                if cancel_pending:
                    cancel_pending = False
                    stop(now)
                if pause_pending:
                    pause_pending = False
                    ever_paused = True
                    if stopping is None:
                        if not menu:
                            menu = True
                            quitting = False
                            menu_quiet = self.ui.quiet_depth
                            self.ui.quiet_depth = 0
                            if pause_capable and group_running:
                                signal_child(signal.SIGSTOP)
                            sel.register(stdin_fd, selectors.EVENT_READ, 'input')
                            stdin_registered = True
                            self.state = 'pause requested' if pause_capable and group_running else 'waiting' if group_running else 'completed'
                            last_pause_state = self.state
                            progress = text_formatting.progress_text(progress_measurement[0], progress_total) if progress_measurement else 'No completed byte count reported; ETA unknown.'
                            self._pause_display(self.state, shlex.join(argv), progress, now - started, controls=False,
                                                snapshot=status_snapshot(now, group_states, group_observed), surface_skip=surface_skip)
                            control = self.ui.control_input('Resume this run', self._pause_actions(surface_skip), default='yes', escape='stay', fd=stdin_fd, trace_owner='runner-control')
                        else:
                            self.ui.text('Still paused.' if self.state == 'paused' else
                                         'Control remains open; refreshing observed status.')
                            progress = (text_formatting.progress_text(progress_measurement[0], progress_total)
                                        if progress_measurement else 'No completed byte count reported; ETA unknown.')
                            snapshot = status_snapshot(now, group_states, group_observed)
                            if self.surface_session is None:
                                self._pause_display(self.state, shlex.join(argv), progress, now - started, controls=False,
                                                    snapshot=snapshot, surface_skip=surface_skip)
                            else:
                                self.ui.event('command.status', snapshot, 'debug', snapshot['command_id'])
                            self._pause_controls(quitting, control, surface_skip, keep_focus=True)
                if menu:
                    observe_control_state(now, group_running, group_states)
                    if self.state != last_pause_state:
                        last_pause_state = self.state
                        self.ui.say('Worker state: %s. %s' % (self.state, 'Userspace suspended; queued I/O may still complete.' if self.state == 'paused' else 'Native worker exit observed; output/result settlement may still be pending.' if self.state == 'completed' else 'Ownership retained; hardware quiescence is not established.'))
                        snapshot = status_snapshot(now, group_states, group_observed)
                        if self.surface_session is None:
                            self._pause_status(snapshot, compact=True)
                        else:
                            self.ui.event('command.status', snapshot, 'debug', snapshot['command_id'])
                active_elapsed = now - started - pause_seconds - (now - paused_at if paused_at is not None else 0)
                if timeout and active_elapsed >= timeout and stopping is None and group_running:
                    timed_out = True
                    stop(now)
                    self.ui.say('Command deadline exceeded; requesting stop, not claiming quiescence.', 'WARN')
                if stopping is not None:
                    if now - stopping >= self.cancel_grace and not sent_term:
                        sent_term = True
                        signal_child(signal.SIGTERM)
                        signal_child(signal.SIGCONT)
                        self.ui.say('Termination grace expired; SIGTERM sent to the owned worker group.', 'WARN')
                    if now - stopping >= self.kill_grace and not sent_kill:
                        sent_kill = True
                        signal_child(signal.SIGKILL)
                        self.ui.say('SIGKILL requested for the owned group; kernel-blocked I/O may remain. Waiting with ownership retained.', 'WARN')
                if menu and control is not None:
                    choice = control.poll(now)
                    if choice is not None:
                        choose_pause_action(choice)
                for key, _mask in sel.select(0.1):
                    if key.data == 'input':
                        data = os.read(stdin_fd, 4096)
                        if not data:
                            self.stop_reason = 'Terminal input ended while paused'
                            control.resolve_decision(None, None, 'end-of-input', self.stop_reason)
                            stop(time.monotonic())
                            continue
                        try:
                            choice = control.feed(data)
                        except EOFError:
                            self.stop_reason = 'Terminal input ended while paused'
                            control.resolve_decision(None, None, 'end-of-input', self.stop_reason)
                            stop(time.monotonic())
                            continue
                        except KeyboardInterrupt:
                            pause_pending = True
                            continue
                        if choice is not None:
                            choose_pause_action(choice)
                        continue
                    data = os.read(key.fileobj.fileno(), 65536)
                    if not data:
                        self.ui.events.close_stream(provenance.command_id, key.data, complete=True)
                        tail = capture.close(key.data)
                        sel.unregister(key.fileobj)
                        key.fileobj.close()
                        continue
                    last_output = now
                    output_received = True
                    try:
                        self.ui.events.native_bytes(provenance.command_id, key.data, data)
                    except BaseException:
                        # The bytes were observed before delivery failed. Preserve
                        # the owned result and the original failure independently.
                        try:
                            capture.feed(key.data, data)
                        except Exception as capture_error:
                            secondary(capture_error, 'capture-after-delivery-' + key.data)
                            capture.truncated = True
                        raise
                    decoded = capture.feed(key.data, data)
                    if fio_stream and key.data == 'stdout':
                        if fio_stream.frames > fio_frames_seen and progress_total is not None:
                            fio_frames_seen = fio_stream.frames
                            jobs = fio_stream.last_data.get('jobs', [])
                            counts = [job.get(direction, {}).get('io_bytes') for job in jobs if isinstance(job, dict) for direction in ('read', 'write') if isinstance(job.get(direction), dict)]
                            if len(counts) == 2 * len(jobs) and all(type(n) is int and n >= 0 for n in counts):
                                transferred = sum(counts)
                                seconds = max(.001, now - started - pause_seconds - (now - paused_at if paused_at is not None else 0))
                                progress_measurement = (transferred, seconds)
                                if transferred > progress_high_water:
                                    progress_high_water = transferred
                                    progress_active_at = seconds
                                if not menu:
                                    self.ui.transfer(transferred, progress_total, seconds, label=progress_label)
                                    last_progress = now
                    if native_progress and progress_total is not None and key.data == 'stderr':
                        progress_tail = (progress_tail + decoded)[-8192:]
                        measurements = re.findall(r'(?:^|[\r\n])(\d+) bytes[^\r\n]*copied,\s*([0-9.]+)\s*s', progress_tail)
                        if measurements:
                            transferred, native_seconds = int(measurements[-1][0]), float(measurements[-1][1])
                            if math.isfinite(native_seconds) and native_seconds > 0:
                                progress_measurement = (transferred, native_seconds)
                                if transferred > progress_high_water:
                                    progress_high_water = transferred
                                    progress_active_at = max(0.0, now - started - pause_seconds -
                                                            (now - paused_at if paused_at is not None else 0))
                                if not menu and (now - last_progress >= 1 or transferred >= progress_total):
                                    self.ui.transfer(transferred, progress_total, native_seconds, label=progress_label)
                                    last_progress = now
                                    progress_tail = ''
                # Drain available progress before judging it stale. A bounded
                # target observation may have occupied the controller while a
                # healthy native worker continued to report bytes into its pipe.
                now = time.monotonic()
                active_elapsed = now - started - pause_seconds - (now - paused_at if paused_at is not None else 0)
                if (stopping is None and group_running and progress_active_at is not None and
                        progress_total is not None and progress_high_water < progress_total and
                        watchdog_limit and active_elapsed - progress_active_at >= watchdog_limit):
                    timed_out = True
                    stall_reason = ('No increase in reported transfer bytes for %.1fs at %s of %s bytes; '
                                    'the transfer is incomplete, not proof of a defective drive.' %
                                    (active_elapsed - progress_active_at, progress_high_water, progress_total))
                    stop(now)
                    self.ui.say(stall_reason + ' Stopping the owned worker before further investigation.', 'WARN')
                if self.heartbeat > 0 and (not display or now - last_output >= self.heartbeat) and now - last_progress >= self.heartbeat and now - last_heartbeat >= self.heartbeat:
                    # Sample at a due heartbeat, never on every runner tick.
                    # This is diagnostic evidence, independent of actor settlement.
                    observed = group_states if group_observed else process_supervision.owned_group_states(proc.pid)
                    snapshot = status_snapshot(now, observed, True)
                    self.ui.event('command.status', snapshot, 'debug', provenance.command_id)
                    if not menu:
                        # Interactive controls own the terminal while open.
                        # The canonical command.status still records every
                        # due observation, including paused and blocked tasks.
                        name = Path(argv[0]).name
                        full_status = self._heartbeat_text(snapshot, name)
                        self.ui._refresh_terminal()
                        self.ui.heartbeat(full_status, display_text=self._heartbeat_display(snapshot, name, self.ui.width - 1)
                                          if self.ui.live else None, transfer_quiet=self.heartbeat)
                    last_heartbeat = now
            code = proc.wait()
        except BaseException as exc:
            if isinstance(exc, (runtime_errors.SkipStep, runtime_errors.SurfaceFinished)) and proc is None:
                self.paused_seconds += max(0.0, pause_seconds)
                self.pending_surface_pause = 0.0
                self.surface_suspended_at = None
                self.record_unlaunched(provenance, exc, process_model, spawn_attempted)
                raise  # No worker was launched; independent approved work remains eligible.
            retain_failure(exc)
            interrupted = True
            finish_pause(time.monotonic())
            if proc is not None:
                self.state = 'stop pending'
                emergency_notice(self.blocked_reason + '; requesting stop and retaining ownership until the supported worker tasks exit')
                while code is None:
                    try:
                        code = finish_after_failure()
                    except BaseException as cleanup_error:
                        # A second internal failure cannot unwind ownership
                        # while the first worker's exit is still unestablished.
                        secondary(cleanup_error, 'worker-settlement')
                        self.state = 'stop pending'
                        emergency_notice('worker settlement remains unconfirmed; retaining custody and retrying exit observation')
                        time.sleep(0.1)
        finally:
            if control is not None:
                try:
                    control.close()
                except Exception as exc:
                    secondary(exc, 'restore-terminal-input')
            for signum, handler in old_handlers.items():
                try:
                    signal.signal(signum, handler)
                except (OSError, ValueError) as exc:
                    secondary(exc, 'restore-signal-handler')
            if pause_pending:
                # A late SIGINT after the loop's final exit decision still
                # belongs to the pending outer boundary, not a new command.
                control_state.CONTROL_MAILBOX.request_pause()
                ever_paused = True
            if sel is not None:
                try:
                    sel.close()
                except Exception as exc:
                    secondary(exc, 'close-selector')
            if proc is not None:
                for pipe in (proc.stdout, proc.stderr):
                    if pipe is not None and not pipe.closed:
                        try:
                            pipe.close()
                        except (OSError, ValueError) as exc:
                            secondary(exc, 'close-output-pipe')
            # Both normal completion and failure cleanup reach this boundary
            # only after actual wait/reap and complete supported-group exit.
            self.active = None
            self._active_observer_control = None
            self._active_observer_can_pause = False
            if menu_quiet is not None:
                self.ui.quiet_depth = menu_quiet
            self.state = 'quiescent'
        if proc is None:
            if failure is not None:
                self.record_unlaunched(provenance, failure, process_model, spawn_attempted)
                if failure is original_failure:
                    raise failure
                raise failure from original_failure
            error = runtime_errors.SupervisionError('Command launch ended without a worker or result')
            self.record_unlaunched(provenance, error, process_model, spawn_attempted)
            raise error
        elapsed = time.monotonic() - started
        try:
            stdout, stderr, truncated, frames_omitted = capture.materialize()
        except BaseException as exc:
            if failure is not None:
                secondary(exc, 'finalize-capture')
            else:
                retain_failure(exc if isinstance(exc, (KeyboardInterrupt, SystemExit)) else
                    runtime_errors.SupervisionError('Command capture finalization failed: ' + str(exc),
                                     {'exception_type': type(exc).__name__}))
            # Recover only already-bounded bytes; no final JSON frame or
            # completed coverage is inferred after failed materialization.
            try:
                stdout = bytes(capture.buffers['stdout']).decode('utf-8', 'backslashreplace')
                stderr = bytes(capture.buffers['stderr']).decode('utf-8', 'backslashreplace')
            except Exception as recovery_error:
                secondary(recovery_error, 'recover-capture')
                stdout = stderr = ''
            truncated, frames_omitted = True, 0
        result = models.CommandResult(argv, code, stdout, stderr, elapsed,
                               interrupted, timed_out, truncated, pause_seconds, skipped, ever_paused, frames_omitted)
        result.stalled = bool(stall_reason)
        result.stall_reason = stall_reason
        result.process_model = process_model
        result.actor_state = 'terminated'
        result.stop_kind = (getattr(failure, 'stop_kind', '') if failure is not None else
                            'operator-skip' if skipped else 'timeout' if timed_out else
                            'operator-interruption' if interrupted else '')
        result.stop_details = dict(getattr(failure, 'stop_details', {}))
        if (stock_sigint and failure is None and not cleanup_causes and not result.truncated and
                not result.skipped and not self.stop_reason and not self.ui.audit_failed):
            result.stop_details['stock_advisory_continuation_signal'] = 'SIGINT'
        result.cleanup_causes = cleanup_causes
        self.command_seconds += max(0.0, elapsed - pause_seconds)
        self.paused_seconds += max(0.0, pause_seconds)
        self.pending_surface_pause = 0.0
        self.surface_suspended_at = None
        self.last_result = result

        def update_failure_result(terminal=False):
            result.interrupted = True
            result.stop_kind = failure.stop_kind
            result.stop_details = dict(failure.stop_details)
            failure.command_result = result
            failure.cleanup_causes = result.cleanup_causes
            if terminal:
                if result.provenance is None:
                    result.provenance = dataclasses.replace(provenance,
                        finished_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="microseconds"),
                        finished_monotonic=time.monotonic())
                if result.provenance.command_id not in self._terminal_observations:
                    # A failed terminal callback may have raised before its
                    # in-memory capture. Keep one owned record without calling
                    # that callback again or discarding the original stop.
                    self.record_observation(result)
                else:
                    self.annotate_observation(result)

        if cleanup_causes and failure is None:
            retain_failure(runtime_errors.SupervisionError('Command cleanup did not finish cleanly',
                                           {'cleanup_causes': list(cleanup_causes)}))
        if failure is not None:
            update_failure_result()
        # Exactly one terminal callback follows every launched and settled
        # command, before optional display. Provenance is attached in memory
        # before this callback attempts its potentially failed output sink.
        try:
            self.command_finished(result, provenance)
        except BaseException as exc:
            if failure is not None:
                secondary(exc, 'terminal-evidence-output')
            else:
                retain_failure(exc)
            update_failure_result(terminal=True)
        if failure is not None:
            if failure is original_failure:
                raise failure
            raise failure from original_failure
        try:
            if frames_omitted:
                self.ui.record('fio progress: %s intermediate native JSON snapshots were rendered as progress; the complete final object is retained for validation.\n' % frames_omitted, 'debug')
            if progress_measurement is not None:
                self.ui.transfer(progress_measurement[0], progress_total, progress_measurement[1], label=progress_label, final=True)
            else:
                self.ui.finish_progress(retain_stage=self.surface_session is not None)
            self.report_suppressed_error(result)
        except BaseException as exc:
            retain_failure(exc)
            update_failure_result(terminal=True)
            emergency_notice(self.blocked_reason + '; terminal command evidence retained in memory')
            if failure is original_failure:
                raise failure
            raise failure from original_failure
        if stock_sigint:
            if result.stop_details.get('stock_advisory_continuation_signal') == 'SIGINT':
                # This is only a pending decision. The caller independently
                # checks receipt/custody and may never clear a stop request.
                self.control.request_pause()
            elif not self.stop_reason:
                self.stop_reason = 'Stock inventory interrupted without complete settled continuation evidence'
        return result
