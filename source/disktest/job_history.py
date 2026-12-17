"""Crash-inspectable job history, independent of optional operator recording.

The history is evidence only. It never resumes work, approves effects, or
supplies accepted coverage to a new execution. Each accepted record has a
bounded canonical encoding; chain hashes detect corruption, not malicious
rewrites by an actor with access to the owned file.
"""
import dataclasses
import datetime
import hashlib
import json
import math
import os
from pathlib import Path
import re
import stat
import time

from . import decision_record, destinations, disk_health, journal, journal_setup, log_backing, provenance, recording
from . import history_effects, history_segments, models, pending_work, runtime_errors, status_board, surface_work, value_parsing, version


SCHEMA = 1
RECORD_LIMIT = 512 * 1024
FILE_LIMIT = 128 * 1024 * 1024
RECORD_COUNT_LIMIT = 100000
INITIAL_HASH = "0" * 64


def _recorded_temperature_policy(header):
    settings = header.get("settings")
    values = settings.get("values") if isinstance(settings, dict) else None
    setting = values.get("max_temperature") if isinstance(values, dict) else None
    if not isinstance(setting, str):
        return None
    try:
        configured = value_parsing.parse_temperature_limit(setting)
    except (TypeError, ValueError):
        return None
    recorded = header.get("temperature_policy")
    if "temperature_policy" in header:
        if not isinstance(recorded, list) or len(recorded) != 2 or recorded[0] != setting:
            return None
        limit = recorded[1]
        if limit is not None and (type(limit) not in (int, float) or not math.isfinite(limit) or limit <= 0):
            return None
        if configured is not None and limit != (configured or None):
            return None
        return setting, limit
    if configured is None:
        identity = header.get("identity", {})
        media = identity.get("media", "") if isinstance(identity, dict) else ""
        observed = models.Device("", media=media, health={"temperature": 0})
        return disk_health.temperature_policy(observed, models.Config(max_temperature=None))
    return setting, configured or None


EVENTS = {
    "procedure.review": "procedure.review",
    "procedure.amended": "job.revision",
    "command.start": "command.intent",
    "command.admitted": "command.admitted",
    "command.launch": "command.launch",
    "command.terminal": "command.settled",
    "observation.terminal": "observation.terminal",
    "observation.attribution": "observation.attribution",
    "surface.cycle": "surface.cycle",
    "surface.control": "surface.control",
    "surface.ended": "surface.ended",
    "stage.start": "stage.start",
    "stage.terminal": "stage.terminal",
    "stage.accepted": "stage.accepted",
    "health.final": "health.final",
    "temperature.limit": "temperature.limit",
    "coverage.accepted": "coverage.accepted",
    "coverage.invalidated": "coverage.invalidated",
    "finding.created": "finding.created",
    "finding.transition": "finding.transition",
    "finding.warning": "finding.warning",
    "recovery.transition": "recovery.transition",
    "internal_io.start": "local.intent",
    "internal_io.terminal": "local.settled",
    "target.context": "target.context",
    "target.pin": "target.pin",
    "target.unpin": "target.unpin",
}


AUXILIARY = frozenset(("command.admitted", "command.launch", "observation.terminal",
                       "observation.attribution", "stage.start", "target.context"))


def _record_kind(original):
    if original.startswith(("incident.", "coverage.", "recovery.")):
        return original
    return EVENTS.get(original)


def state_directory(config, identity, simulated):
    if simulated and not config.recovery_state_dir:
        return journal_setup.operator_state_directory(identity).parent / "jobs"
    return destinations.resolve_directory("recovery_state_dir", config, identity, simulated=simulated)


def is_job_id(value):
    return isinstance(value, str) and bool(re.fullmatch(r"[0-9a-f]{32}", value))


def canonical(data):
    return json.dumps(data, ensure_ascii=True, sort_keys=True,
                      separators=(",", ":"), allow_nan=False).encode("ascii")


class HistoryFile(journal.EvidenceLog):
    """Reuse exclusive held-file and supervised writer custody.

    The history's open/close records are created by JobHistory, never by a
    second event sequencer. EvidenceLog owns actual file writes and sync.
    """
    def _write_open_content(self, prelude):
        if prelude:
            raise runtime_errors.CheckError("Unexpected job history prelude")

    def _write_close_content(self):
        pass

    def append(self, records, *, synchronize=True):
        if synchronize:
            self._write_bytes_and_sync(records)
        else:
            self._write_bytes(records)


class JobHistory:
    _part = 0
    _part_start = 0
    _expected_record = None
    reservation = None

    def __init__(self, device, config, policy, plan, runner):
        self.runner, self.device, self.ui = runner, device, runner.ui
        self.identity = journal_setup.log_operator_identity()
        self.job_id = os.urandom(16).hex()
        self.sequence = 0
        self.digest = INITIAL_HASH
        self._pending = bytearray()
        self._synced_sequence = 0
        self.commands = set()
        self.local_actors = set()
        self.enabled = False
        self.closed = False
        from . import plan_model
        self.approved_plan_digest = config.approved_plan_digest
        self.target_epoch = runner.target_context.epoch
        self.conditional_envelope = plan_model.local_remedy_envelope(device, config, policy, plan)
        self.local_authorities = {}
        self.closed_cleanly = False
        self.prepared_sha256 = None
        self.decision_reconciled = False
        self.file = HistoryFile()
        directory = state_directory(config, self.identity, runner.simulated)
        self.path = str(directory / ("job-" + self.job_id + ".job.jsonl"))
        if not config.approved_plan_digest:
            raise runtime_errors.CheckError("Job state requires the currently reviewed plan")
        try:
            self.boot_id = _boot_id(runner.simulated)
            journal_setup.open_protected_log(self.file, self.path, self.identity, runner,
                                             device, prepare=True, persistent=True)
            directory_info = os.fstat(self.file.directory_fd)
            self.parent_identity = (directory_info.st_dev, directory_info.st_ino)
            self.file.status_observer = lambda: status_board.snapshot(runner)
            if self.needs_reservation():
                self.reserve_closure()
            self.enabled = True
            # No authority can be recovered from this document; it identifies
            # the source and exact review that bounded the original work.
            if policy.profile == "inventory":
                # The observed target epoch can bind diagnostic evidence even
                # when a bridge exposes no stable drive or namespace identity.
                identity = {"diagnostic_only": True, "serial": device.serial, "model": device.model}
                settings = None
            else:
                from . import saved_settings
                identity = saved_settings.recovery_identity(device)
                settings = saved_settings.recovery_settings(config)
            self._append("job.open", {
                "job_id": self.job_id,
                "version": version.VERSION,
                "decision_binding": "prepared-v1",
                "segment_binding": "linked-v1",
                "endpoint_binding": "named" if runner.simulated else "pinned-v1",
                "closure_reserve_bytes": history_segments.closure_bytes(RECORD_LIMIT) if self.reservation is not None else 0,
                "source": provenance.source_identity(),
                "target": dataclasses.asdict(runner.target_context),
                "identity": identity,
                "settings": settings,
                "temperature_policy": disk_health.temperature_policy(device, config),
                "temperature_receipts": "lowering-v1",
                "surface_request": plan_model.surface_request(device, config, policy, plan),
                "reviewed_plan_sha256": config.approved_plan_digest,
                "conditional_local_effect": self.conditional_envelope,
                "policy_sha256": config.policy_digest,
                "plan": [dataclasses.asdict(step) for step in plan],
                "profile": policy.profile,
                "backing": self.file.directory_observation,
                "simulated": bool(runner.simulated),
                "created_unix": time.time(),
                "clock_origin_monotonic": self.ui.events.started_monotonic,
                "boot_id": self.boot_id,
                "authority_reusable": False,
                "coverage_reusable": False,
            })
            self.ui.events.add_sink(self._record_event)
        except BaseException as exc:
            self._failed(exc)
            try:
                self.file.close()
            except BaseException:
                pass
            finally:
                self.release_reservation()
            raise runtime_errors.CheckError("Required job state could not be established: " + str(exc)) from exc

    def needs_reservation(self):
        return not self.runner.simulated

    def reserve_closure(self):
        """Reserve one job's closing allowance independently of live admission."""
        if self.reservation is not None:
            return
        from . import process_supervision
        parent = self.file.directory_fd
        count = history_segments.closure_bytes(RECORD_LIMIT)

        def allocate():
            self._verified_directory(parent, os.fstat(parent))
            fd = history_segments.reserve_space(parent, count)
            return count, (fd,)

        received, (fd,) = process_supervision.supervised_io(
            "Reserve job closure space", allocate, pass_fds=(parent,), descriptor_count=1)
        if received != count:
            os.close(fd)
            raise runtime_errors.CheckError("Job closure allocation was not acknowledged")
        self.reservation = fd

    def release_reservation(self):
        fd, self.reservation = self.reservation, None
        if fd is not None:
            os.close(fd)

    def _failed(self, exc):
        self.enabled = False
        self.runner.blocked_reason = "Required job state failed: " + str(exc)
        self.ui.log_failed = True
        self.ui._fallback(self.runner.blocked_reason + "; no later work is permitted.\n")

    def _handover(self):
        """Seal the old prefix before any event may enter the next file."""
        from . import process_supervision
        index = self._part + 1
        self._append("job.segment", {"job_id": self.job_id, "next_segment": index})
        if not self.file.close():
            raise runtime_errors.CheckError("Job history handover did not synchronize")
        root = Path(self.path)
        path = root.with_name(history_segments.part_name(root, index))

        self.file = HistoryFile()
        self.file.open(str(path), self._verified_directory, owner=(self.identity["uid"], self.identity["gid"]))
        # This is storage for an event already being accepted. Calling the
        # event-producing Runner.local_io here would recursively log itself.
        journal_setup.verify_log_operator_access(self.file, self.identity, self.runner,
                                                 supervise=process_supervision.supervised_io)
        self._part, self._part_start = index, self.sequence

    def _encode(self, kind, payload):
        body = {"schema": SCHEMA, "sequence": self.sequence + 1, "kind": kind,
                "previous_sha256": self.digest, "payload": payload}
        encoded = canonical(body)
        digest = hashlib.sha256(encoded).hexdigest()
        # The fixed sorted envelope ends in sequence; sha256 sorts last.
        # Reuse the exact canonical body rather than serializing every nested
        # payload twice. This produces the same canonical JSON and digest.
        raw = encoded[:-1] + b',"sha256":"' + digest.encode("ascii") + b'"}\n'
        return raw, digest

    def _append(self, kind, payload, *, durable=True, flush=False):
        if not self.enabled or not self.file.active:
            raise runtime_errors.CheckError("Required job state is unavailable")
        if self._expected_record is not None and kind != "job.segment":
            if self._expected_record != (kind, canonical(payload)):
                raise runtime_errors.CheckError("Job record differs from its originating event")
        raw, digest = self._encode(kind, payload)
        if len(raw) > RECORD_LIMIT:
            raise runtime_errors.CheckError("Job state exceeds its bounded record budget")
        # A future handover record fits in 1 KiB including its sequence,
        # job ID and hashes. Never start a new file for an oversized event.
        reserve = 0 if kind in ("job.close", "job.segment") else history_segments.MARKER_ALLOWANCE
        if len(raw) + reserve > FILE_LIMIT or RECORD_COUNT_LIMIT < 2:
            raise runtime_errors.CheckError("Job state cannot fit a bounded segment")
        if (self.file.bytes_written + len(self._pending) + len(raw) + reserve > FILE_LIMIT
                or self.sequence - self._part_start + 1 + bool(reserve) > RECORD_COUNT_LIMIT):
            if kind == "job.segment":
                raise runtime_errors.CheckError("No room for a durable segment boundary")
            self._handover()
            raw, digest = self._encode(kind, payload)
            if len(raw) > RECORD_LIMIT or len(raw) + reserve > FILE_LIMIT:
                raise runtime_errors.CheckError("Job state cannot fit after segment handover")
        self._pending.extend(raw)
        self.sequence += 1
        self.digest = digest
        # Auxiliary observations may share a write and sync with the next
        # critical boundary. Intent, settlement, proof and closure are durable
        # before return. A crash can lose the auxiliary tail but cannot erase
        # a previously durable intent or fabricate an accepted settlement.
        if durable or flush or len(self._pending) >= RECORD_LIMIT:
            self._flush(synchronize=durable)
        self._last_ack = kind, payload.get("event_id"), self.sequence

    def _flush(self, *, synchronize):
        if self._pending:
            self.file.append(bytes(self._pending), synchronize=synchronize)
            self._pending.clear()
        elif synchronize and self._synced_sequence != self.sequence:
            self.file.checkpoint()
        if synchronize:
            self._synced_sequence = self.sequence

    def _verified_directory(self, fd, info):
        if _boot_id(self.runner.simulated) != self.boot_id:
            raise runtime_errors.CheckError("Boot identity changed during the active job")
        forbidden = 0o022 if Path(self.path).parent == Path(self.identity["home"]) else 0o077
        if (info.st_uid != self.identity["uid"] or stat.S_IMODE(info.st_mode) & forbidden
                or (info.st_dev, info.st_ino) != self.parent_identity):
            raise runtime_errors.CheckError("Job-state directory identity or private permissions changed")
        observation = log_backing.log_directory_guard(fd, info, self.device, simulated=self.runner.simulated)
        if not isinstance(observation, dict) or observation.get("volatile"):
            raise runtime_errors.CheckError("Job-state backing is no longer proven persistent")
        return observation

    def _check_location(self, *, before_durable_append=False):
        def guard(fd, info):
            observation = self._verified_directory(fd, info)
            if not self.runner.simulated:
                history_segments.check_capacity(os.fstatvfs(fd), RECORD_LIMIT,
                    len(self._pending), len(self.commands) + len(self.local_actors))
            return observation
        if self.runner.simulated:
            # Simulation has no physical backing to interrogate. Avoid a
            # per-command fork solely to repeat inexpensive FD metadata; the
            # isolated writer still verifies its destination on actual writes.
            if not before_durable_append:
                self.file._verify_file()
            guard(self.file.directory_fd, os.fstat(self.file.directory_fd))
        elif before_durable_append:
            self.file._validate_directory_guard(guard)
        else:
            self.file.validate_location(guard)

    def checkpoint(self):
        """Fresh held-path/target backing and persistent sync before effects."""
        if not self.enabled:
            raise runtime_errors.CheckError("Required job state is unavailable")
        try:
            self._check_location()
            self._flush(synchronize=True)
        except BaseException as exc:
            self._failed(exc)
            raise

    def record_local_authority(self, authority):
        """Durably retain one reviewed, conditional effect before dispatch."""
        if (not isinstance(authority, dict) or not authority.get("incident_id") or
                authority["incident_id"] in self.local_authorities or not self.conditional_envelope or
                authority.get("job_id") != self.job_id or
                authority.get("target_epoch") != self.target_epoch or
                authority.get("plan_digest") != self.approved_plan_digest):
            raise runtime_errors.CheckError("Conditional local authority differs from this reviewed job")
        try:
            self.checkpoint()
            self._append("incident.local-authority", authority)
            import copy
            self.local_authorities[authority["incident_id"]] = copy.deepcopy(authority)
        except BaseException as exc:
            if self.enabled:
                self._failed(exc)
            raise

    def _event_payload(self, kind, event):
        """Derive one detached record from the immutable application event."""
        data = event.as_dict()
        payload = dict(data["payload"], event_id=data["event_id"],
                       target_epoch=data["target_epoch"], time_utc=data["time_utc"],
                       monotonic_seconds=data["monotonic_seconds"])
        command_id = data.get("command_id", "")
        if command_id:
            payload["command_id"] = command_id
        if kind == "health.final":
            # Keep the live event context distinct from the reviewed
            # target whose final observation was refused.
            decision_record.check_target(data["payload"], self.target_epoch, data["target_epoch"])
            payload["observed_epoch"] = data["target_epoch"]
            payload["target_epoch"] = self.target_epoch
        return payload

    def _record_event(self, event):
        """Do not let a dropped required event return control to dispatch."""
        kind = _record_kind(event.kind)
        if not kind or not self.enabled:
            return
        before = self.sequence
        event_id = "%s:%d" % (self.ui.events.session_id, event.sequence)
        try:
            # A matching identifier alone does not establish which target,
            # command or observation the history actually retained.
            self._expected_record = kind, canonical(self._event_payload(kind, event))
            self.accept_event(event)
        except BaseException as exc:
            if self.enabled:
                self._failed(exc)
            raise
        finally:
            self._expected_record = None
        # A rollover can add a segment marker before this acknowledgement.
        if (self.sequence <= before or self._last_ack != (kind, event_id, self.sequence)
                or (kind not in AUXILIARY and self._synced_sequence != self.sequence)):
            exc = runtime_errors.CheckError("Missing job event acknowledgement for " + kind)
            self._failed(exc)
            raise exc

    def accept_event(self, event):
        kind = _record_kind(event.kind)
        if not kind:
            return
        if not self.enabled:
            return  # Original failure already blocks effects; preserve valid prefix.
        try:
            payload = self._event_payload(kind, event)
            command_id = payload.get("command_id", "")
            if kind == "local.settled":
                _check_local_terminal(payload)
            if kind in ("command.intent", "local.intent"):
                # The independent directory guard is followed immediately
                # by the durable append. Its writer rechecks the held file
                # before writing and again before fsync; a separate earlier
                # file RPC adds no fresher observation. No effect can be
                # dispatched before that exact successful acknowledgement.
                self._check_location(before_durable_append=True)
            durable = kind not in AUXILIARY
            self._append(kind, payload, durable=durable, flush=(kind == "command.launch"))
            if kind == "command.intent":
                self.commands.add(command_id)
            elif kind == "command.settled" and payload.get("actor_state") in ("terminated", "not-launched"):
                self.commands.discard(command_id)
            elif kind == "local.intent":
                self.local_actors.add(payload["activity_id"])
            elif kind == "local.settled":
                self.local_actors.discard(payload["activity_id"])
        except BaseException as exc:
            if self.enabled:
                self._failed(exc)
            raise

    def close(self, outcome=None):
        if self.closed:
            return self.closed_cleanly
        self.ui.events.remove_sink(self._record_event)
        closure_written = False
        try:
            # Give the blocks back only after the last dispatch. No file or
            # job can inherit the reservation through a saved setting.
            self.release_reservation()
            if self.enabled:
                execution = getattr(self.ui, "completed_execution", None)
                if (outcome is not None and getattr(execution, "outcome", None) is outcome
                        and hasattr(execution, "prepared_card")):
                    roles = [item.role for item in recording.attached(self.ui) if item.path]
                    self.prepared_sha256 = _prepared_digest(_proposal(self, execution), roles)
                self._append("job.close", {
                    "job_id": self.job_id,
                    "prepared_sha256": self.prepared_sha256,
                    "execution_returned": outcome is not None,
                    "outstanding_commands": sorted(self.commands),
                    "outstanding_local_io": sorted(self.local_actors),
                    "worker_observed_active": self.runner.active is not None,
                    "disposition": "prepared" if outcome is not None else "incomplete",
                    "decision_required": True,
                    "partial_io_unknown": bool(getattr(outcome, "partial_io_unknown", True)),
                    "mutation_attempted": bool(getattr(outcome, "mutation_attempted", False)),
                    "closed_unix": time.time(),
                    "authority_reusable": False,
                    "coverage_reusable": False,
                })
                closure_written = True
        except BaseException as exc:
            self._failed(exc)
            raise
        finally:
            self.enabled = False
            self.closed = True
            try:
                self.closed_cleanly = bool(self.file.close() and closure_written)
            except BaseException as exc:
                self._failed(exc)
                raise
        if not self.closed_cleanly and not self.ui.log_failed:
            self._failed(runtime_errors.CheckError("Mandatory job history closure was not synchronized"))
        return self.closed_cleanly


def decision_facts(execution):
    """Bind the same result, target and evidence for every later projection."""
    from . import result_model
    out, config = execution.outcome, execution.base_config
    result = result_model.outcome_assessment(out)
    material = {"order": config.order_ref, "plan": config.approved_plan_digest,
                "policy": config.policy_digest, "identity": execution.device.identity(),
                "proof": out.completion_records, "health": out.final_health,
                "assessment": dataclasses.asdict(result), "current": out.current_coverage,
                "coverage": out.coverage, "stages": out.stage_results, "findings": out.findings,
                "counts": [out.read_bytes, out.written_bytes, out.compared_bytes,
                           out.persisted_bytes, out.full_written_bytes, out.full_compared_bytes]}
    if getattr(out, "surface", None):
        material["surface"] = out.surface
    if hasattr(execution, "qualification_sha256"):
        material["qualification_sha256"] = execution.qualification_sha256
    return hashlib.sha256(canonical(material)).hexdigest()


def _proposal(history, execution):
    from . import result_model
    out = execution.outcome
    result = result_model.outcome_assessment(out)
    return {"schema": 2, "job_id": history.job_id,
            "plan_sha256": history.approved_plan_digest, "epoch": history.target_epoch,
            "facts_sha256": decision_facts(execution),
            "result": {"disposition": result.disposition, "exit_code": result_model.outcome_exit(out),
                       "verdict": result.public_verdict.value, "category": result.pass_category},
            "card": json.loads(canonical(execution.prepared_card)), "post": out.final_observation}


def _prepared_digest(record, roles):
    return hashlib.sha256(canonical(decision_record.prepared_fields(record, roles))).hexdigest()


def _read_decision(parent, name, identity, header, chain, prepared):
    """Inspect a sibling through the same held directory, never a path from a record."""
    try:
        fd = os.open(name, os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC | os.O_NOFOLLOW, dir_fd=parent)
    except FileNotFoundError:
        return None
    try:
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_uid != identity["uid"]
                or stat.S_IMODE(info.st_mode) != 0o600 or not 0 < info.st_size <= RECORD_LIMIT):
            raise runtime_errors.CheckError("Invalid decision file identity or size")
        raw = os.read(fd, RECORD_LIMIT + 1)
        after = os.stat(name, dir_fd=parent, follow_symlinks=False)
        if (len(raw) != info.st_size or not os.path.samestat(after, info) or after.st_ctime_ns != info.st_ctime_ns):
            raise runtime_errors.CheckError("Decision changed during inspection")
        record = json.loads(raw, object_pairs_hook=_pairs)
        if not isinstance(record, dict):
            raise runtime_errors.CheckError("Invalid decision record")
        digest = record.pop("decision_id", None)
        if (digest != hashlib.sha256(canonical(record)).hexdigest() or record.get("schema") not in (1, 2)
                or record.get("job_id") != header["job_id"] or record.get("job_sha256") != chain
                or record.get("plan_sha256") != header["reviewed_plan_sha256"]
                or record.get("epoch") != header["target"]["epoch"]):
            raise runtime_errors.CheckError("Decision digest or job binding differs")
        roles = decision_record.verify(record)
        if header.get("decision_binding") == "prepared-v1" and prepared != _prepared_digest(record, roles):
            raise runtime_errors.CheckError("Decision differs from the independently prepared job")
        return dict(record, decision_id=digest)
    finally:
        os.close(fd)


def _verify_closed_input(item, identity):
    """Verify an already closed writer in the supervised publication worker.

    Pin without opening the entry for I/O. Only the original regular inode
    may be read, even if a directory entry is substituted during verification.
    """
    path = Path(item.path)
    if not item.closed_cleanly or item.failed or not item.bytes_written or path.name != item.filename:
        raise runtime_errors.CheckError("Missing closed evidence input")
    parent = destinations.open_verified_parent(path, identity, strict=False)
    try:
        pin = os.open(path.name, os.O_PATH | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=parent)
        try:
            info = os.fstat(pin)
            if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
                    or (info.st_dev, info.st_ino) != item._file_identity
                    or (info.st_uid, info.st_gid) != item._owner
                    or stat.S_IMODE(info.st_mode) != 0o600 or info.st_size != item.bytes_written):
                raise runtime_errors.CheckError("Closed evidence identity, size or permissions changed")
            digest = hashlib.sha256()
            remaining = info.st_size
            with open("/proc/self/fd/" + str(pin), "rb", buffering=0) as stream:
                while remaining:
                    data = stream.read(min(1024 * 1024, remaining))
                    if not data:
                        raise runtime_errors.CheckError("Unexpected end of closed evidence")
                    digest.update(data)
                    remaining -= len(data)
            current = os.stat(path.name, dir_fd=parent, follow_symlinks=False)
            if (digest.digest() != item.content_digest.digest()
                    or history_segments.fingerprint(current) != history_segments.fingerprint(info)
                    or os.readlink("/proc/self/fd/" + str(parent)) != str(path.parent)):
                raise runtime_errors.CheckError("Closed evidence changed before decision")
            return history_segments.fingerprint(current)
        finally:
            os.close(pin)
    finally:
        os.close(parent)


def commit_decision(history, execution, journals):
    """Only a synchronized, closed and verified prefix may reach the final name."""
    from . import process_supervision, result_model
    out = execution.outcome
    if (not history.closed_cleanly or history.commands or history.local_actors
            or history.runner.active is not None or history.runner.blocked_reason
            or out.session_failures or out.internal_errors
            or history.approved_plan_digest != execution.base_config.approved_plan_digest):
        raise runtime_errors.CheckError("Cannot commit disputed job or worker state")
    if not journals or any(not item.closed_cleanly or item.failed for item in journals):
        raise runtime_errors.CheckError("A required journal has no synchronized closing receipt")
    result = result_model.outcome_assessment(out)
    if result.disposition in ("pass", "pass-fast") and (not execution.evidence.current_post() or not out.final_observation.get("health_source_id")):
        raise runtime_errors.CheckError("Cannot commit acceptance without current final health")
    record = _proposal(history, execution)
    record["job_sha256"] = history.digest
    record["journals"] = [{"role": item.role, "bytes": item.bytes_written,
                           "sequence": item.last_synchronized_sequence,
                           "sha256": item.content_digest.hexdigest()} for item in journals]
    roles = decision_record.verify(record)
    if history.prepared_sha256 != _prepared_digest(record, roles):
        raise runtime_errors.CheckError("Prepared result changed while closing evidence")
    record["decision_id"] = hashlib.sha256(canonical(record)).hexdigest()
    raw = canonical(record) + b"\n"
    if len(raw) > RECORD_LIMIT:
        raise runtime_errors.CheckError("Decision exceeds the bounded record size")
    path = Path(history.path).with_suffix(".decision.json")
    identity = history.identity

    def verify_inputs():
        # Recheck the first file after reading the last. Hashing the other
        # mandatory logs can take appreciable time on a busy workstation.
        checked = [(Path(item.path), _verify_closed_input(item, identity)) for item in (*journals, history.file)]
        for name, expected in checked:
            directory = destinations.open_verified_parent(name, identity, strict=False)
            try:
                current = os.stat(name.name, dir_fd=directory, follow_symlinks=False)
                if history_segments.fingerprint(current) != expected:
                    raise runtime_errors.CheckError("Mandatory evidence changed while verifying the job")
            finally:
                os.close(directory)

    def publish():
        segments = history_segments.SegmentIndex()
        prefix = inspect_job(history.path, identity, device=history.device, simulated=history.runner.simulated,
                             include_sample=False, segment_index=segments, prepared=record)
        if (prefix["last_sha256"] != history.digest or prefix["torn_tail"]
                or prefix["segments_verified"] != history._part + 1 or not prefix["closure"]
                or prefix["outstanding_commands"] or prefix["outstanding_local_io"] or prefix["open_bindings"]):
            raise runtime_errors.CheckError("Job history handover is incomplete")
        if result.disposition in ("pass", "pass-fast") and prefix["unreconciled_effects"]:
            raise runtime_errors.CheckError("Acceptance has an effect without completion proof")
        staged = HistoryFile(isolated=False)
        parent = None
        try:
            staged.open(str(path) + ".pending", history._verified_directory, owner=(identity["uid"], identity["gid"]))
            parent = os.dup(staged.directory_fd)
            staged.append(raw)
            if not staged.close():
                raise runtime_errors.CheckError("Decision contents did not synchronize")
            header = {"job_id": history.job_id, "target": {"epoch": history.target_epoch},
                      "reviewed_plan_sha256": history.approved_plan_digest, "decision_binding": "prepared-v1"}
            if _read_decision(parent, staged.filename, identity, header, history.digest, history.prepared_sha256) != record:
                raise runtime_errors.CheckError("Staged decision verification failed")
            verify_inputs()
            history._verified_directory(parent, os.fstat(parent))
            segments.verify(parent, Path(history.path).name)
            # Never replace an existing decision. A double link is incomplete
            # until the temporary name is gone and the directory is durable.
            os.link(staged.filename, path.name, src_dir_fd=parent, dst_dir_fd=parent, follow_symlinks=False)
            os.unlink(staged.filename, dir_fd=parent)
            os.fsync(parent)
            if _read_decision(parent, path.name, identity, header, history.digest, history.prepared_sha256) != record:
                raise runtime_errors.CheckError("Decision readback failed")
            return record["decision_id"]
        finally:
            if parent is not None:
                os.close(parent)
            staged.close()

    def reconcile():
        # A lost response is not permission to dispatch or publish again.
        # Re-open through the verified directory, synchronize the namespace
        # and independently parse the full job and its one final decision.
        parent = destinations.open_verified_parent(path, identity)
        try:
            history._verified_directory(parent, os.fstat(parent))
            try:
                os.stat(path.name + ".pending", dir_fd=parent, follow_symlinks=False)
            except FileNotFoundError:
                pass
            else:
                raise runtime_errors.CheckError("Publication still has an unresolved pending entry")
            os.fsync(parent)
            verify_inputs()
            report = inspect_job(history.path, identity, device=history.device,
                                 simulated=history.runner.simulated, include_sample=False)
            if (report["status"] != "closed" or report["decision"] != record
                    or report["last_sha256"] != history.digest
                    or os.readlink("/proc/self/fd/" + str(parent)) != str(path.parent)):
                raise runtime_errors.CheckError("Retained decision does not match the prepared result")
            return report["decision"]["decision_id"]
        finally:
            os.close(parent)

    try:
        committed = process_supervision.supervised_io("Commit qualification decision", publish, timeout=30.0)
    except runtime_errors.CheckError as exc:
        # Explicit worker errors, cancellation and custody faults are not
        # missing replies. Never suppress them through a historical read.
        if type(exc) is not runtime_errors.CheckError or hasattr(exc, "local_io_details"):
            raise
        try:
            committed = process_supervision.supervised_io("Reconcile qualification decision", reconcile, timeout=30.0)
        except (OSError, runtime_errors.CheckError) as error:
            raise runtime_errors.CheckError("Decision acknowledgement lost (%s). Verification failed: %s" %
                                            (exc, error)) from error
        history.decision_reconciled = True
    if committed != record["decision_id"]:
        raise runtime_errors.CheckError("Decision acknowledgement differs")
    return record


def _boot_id(simulated):
    if simulated:
        return "simulation"
    with open("/proc/sys/kernel/random/boot_id", "r", encoding="ascii") as stream:
        value = stream.read(128).strip()
    if not re.fullmatch(r"[0-9a-f-]{36}", value):
        raise runtime_errors.CheckError("No valid current boot identity for job state")
    return value


def _pairs(pairs):
    data = {}
    for key, value in pairs:
        if key in data:
            raise ValueError("duplicate record field")
        data[key] = value
    return data


# Known whole-device obligations and sample evidence kinds. The complement of
# each group below is against exposed capacity, not an inferred requirement
# for sample stages (whose exact reviewed interval can be smaller).
HISTORICAL_KINDS = {
    "front": ("read", "write", "compare", "persist"),
    "tail": ("read", "write", "compare", "persist"),
    "zero": ("write", "persist"),
    "read": ("read",),
    "compare": ("read", "compare"),
    "discard": ("deallocate",),
}
HISTORICAL_INTERVAL_OUTPUT_LIMIT = 4096


def _merge_intervals(intervals):
    merged = []
    for lo, hi in sorted(intervals):
        if merged and lo <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], hi)
        else:
            merged.append([lo, hi])
    return merged


def _complement(intervals, start, end):
    missing = []
    cursor = start
    for lo, hi in intervals:
        if cursor < lo:
            missing.append([cursor, lo])
        cursor = max(cursor, hi)
    if cursor < end:
        missing.append([cursor, end])
    return missing


@dataclasses.dataclass
class _HistoricalCommand:
    """Keep dispatch context only until the matching actor settles."""
    epoch: str
    argv: list
    phase: str = "intent"
    observation: tuple = ()

    def advance(self, kind, payload):
        if payload.get("target_epoch") != self.epoch:
            raise runtime_errors.CheckError("Historical command crossed target epochs")
        if kind == "command.admitted" and self.phase == "intent":
            self.phase = "admitted"
            return
        if kind == "command.launch" and self.phase == "admitted":
            self.phase = "launched"
            return
        if kind not in ("observation.terminal", "command.settled"):
            raise runtime_errors.CheckError("Historical command admission or launch is out of order")
        state, status = payload.get("actor_state"), payload.get("status")
        if type(status) is not int or state not in ("terminated", "not-launched", "unobserved"):
            raise runtime_errors.CheckError("Historical command has an invalid terminal state")
        if kind == "observation.terminal":
            if (self.phase == "observed" or payload.get("argv") != self.argv
                    or (state == "terminated") != (self.phase == "launched")):
                raise runtime_errors.CheckError("Historical observation disagrees with command or launch")
            self.observation = state, status
            self.phase = "observed"
        elif self.observation != (state, status):
            raise runtime_errors.CheckError("Historical settlement lacks its matching terminal observation")


def _check_local_terminal(payload):
    if payload.get("status") not in ("completed", "not-completed", "not-launched"):
        raise runtime_errors.CheckError("Local worker settlement has an unknown state")


class HistoricalCoverage:
    """Reconcile historical receipt references without trusting old effects.

    Inputs remain bounded by the job reader's byte/record limits. Collect
    invalidations and process sorted once per proof; no quadratic repeated
    interval reconstruction. The public summary has its own interval budget.
    """
    def __init__(self, header):
        target = header.get("target")
        plan = header.get("plan")
        if not isinstance(target, dict) or not isinstance(plan, list) or len(plan) > 32:
            raise runtime_errors.CheckError("Job historical coverage geometry or plan is malformed")
        self.capacity, self.logical = target.get("size"), target.get("logical")
        if (type(self.capacity) is not int or type(self.logical) is not int
                or not 0 < self.logical <= self.capacity <= 2**63 - 1 or self.capacity % self.logical):
            raise runtime_errors.CheckError("Job historical coverage geometry is malformed")
        keys = []
        for step in plan:
            if not isinstance(step, dict) or not isinstance(step.get("key"), str):
                raise runtime_errors.CheckError("Job historical coverage plan is malformed")
            keys.append(step["key"])
        if len(set(keys)) != len(keys):
            raise runtime_errors.CheckError("Job historical plan repeats a stage")
        epoch = target.get("epoch")
        if not isinstance(epoch, str) or not epoch or len(epoch) > 128:
            raise runtime_errors.CheckError("Job historical target epoch is malformed")
        self.stages = set(keys)
        self.epochs = {epoch}
        self.groups = {(step, kind, epoch) for step in keys for kind in HISTORICAL_KINDS.get(step, ())}
        self.scopes = {}
        self.proofs = {}
        self.observations = {}
        self.successful = set()

    def target(self, payload):
        epoch = payload.get("epoch")
        if (isinstance(epoch, str) and 0 < len(epoch) <= 128
                and payload.get("size") == self.capacity and payload.get("logical") == self.logical):
            self.epochs.add(epoch)

    def observation(self, payload, commands):
        key = payload.get("command_id")
        if (not isinstance(key, str) or key not in commands or key in self.observations
                or payload.get("id") != key):
            raise runtime_errors.CheckError("Historical observation lacks its unique outstanding command intent")
        self.observations[key] = (
            type(payload.get("status")) is int and payload["status"] == 0
            and payload.get("complete") is True and payload.get("actor_state") == "terminated"
            and not payload.get("cleanup_causes"),
            payload.get("target_epoch"),
        )

    def settle(self, payload):
        key = payload.get("command_id")
        if (payload.get("actor_state") == "terminated" and type(payload.get("status")) is int
                and payload["status"] == 0 and not payload.get("cleanup_causes")
                and not any(payload.get(flag) for flag in ("interrupted", "timed_out", "skipped", "capture_truncated", "stalled"))
                and self.observations.get(key, (False,))[0]):
            self.successful.add(key)

    def range(self, payload):
        start, length = payload.get("range_start"), payload.get("range_bytes")
        if (type(start) is not int or type(length) is not int or start < 0 or length <= 0
                or start + length > self.capacity or start % self.logical or length % self.logical):
            raise runtime_errors.CheckError("Job historical coverage interval is invalid")
        group = (payload.get("step"), payload.get("kind"), payload.get("target_epoch"))
        if (any(not isinstance(part, str) for part in group) or group[0] not in self.stages
                or group[1] not in ("read", "write", "compare", "persist", "deallocate") or group[2] not in self.epochs):
            raise runtime_errors.CheckError("Job historical coverage has no reviewed operation, kind or target epoch")
        return group, start, start + length

    def accept(self, payload):
        group, lo, hi = self.range(payload)
        scope = payload.get("scope")
        if not isinstance(scope, dict) or set(scope) != {"endpoint", "parent_endpoint", "base_offset", "extent"}:
            raise runtime_errors.CheckError("Historical coverage lacks an explicit endpoint scope")
        endpoint, parent, base, extent = (scope[name] for name in ("endpoint", "parent_endpoint", "base_offset", "extent"))
        if (any(not isinstance(value, str) or not value or len(value) > 4096 for value in (endpoint, parent))
                or type(base) is not int or type(extent) is not int or base < 0 or extent <= 0
                or base % self.logical or extent % self.logical or not base <= lo < hi <= base + extent <= self.capacity):
            raise runtime_errors.CheckError("Historical coverage exceeds its recorded endpoint scope")
        self.groups.add(group)
        if len(self.groups) > 160:
            raise runtime_errors.CheckError("Historical coverage stage/epoch grouping exceeds inspection bound")
        scope_key = (endpoint, parent, base, extent)
        scopes = self.scopes.setdefault(group, set())
        if not scope_key in scopes and len(scopes) >= 32:
            raise runtime_errors.CheckError("Historical coverage endpoint scopes exceed inspection bound")
        scopes.add(scope_key)
        identifier, sources = payload.get("id"), payload.get("source_observation_ids")
        if (not isinstance(identifier, str) or not identifier or identifier in self.proofs
                or payload.get("capacity") != self.capacity or payload.get("logical") != self.logical):
            raise runtime_errors.CheckError("Job historical coverage proof identity or geometry is invalid")
        if (not isinstance(sources, list) or not sources or len(sources) > RECORD_COUNT_LIMIT
                or any(not isinstance(key, str) for key in sources) or len(sources) != len(set(sources))
                or any(key not in self.successful or self.observations[key][1] != payload.get("target_epoch")
                       for key in sources)):
            raise runtime_errors.CheckError("Historical coverage references missing, unsuccessful or different-epoch settled observations")
        dependencies = payload.get("dependencies")
        if (not isinstance(dependencies, list) or any(not isinstance(key, str) or key not in self.proofs
                                                    for key in dependencies)):
            raise runtime_errors.CheckError("Historical coverage has missing prerequisite proof")
        if any(self.proofs[key][0] != (group[0], "write", group[2])
               or self.proofs[key][1:3] != (lo, hi) or self.proofs[key][3] for key in dependencies):
            raise runtime_errors.CheckError("Historical coverage prerequisite has a different range or stage")
        self.proofs[identifier] = (group, lo, hi, [])

    def invalidate(self, payload):
        group, lo, hi = self.range(payload)
        identifier = payload.get("previous_proof_id")
        if not isinstance(identifier, str) or identifier not in self.proofs:
            raise runtime_errors.CheckError("Historical invalidation references a nonexistent coverage proof")
        previous = self.proofs[identifier]
        if group != previous[0] or not previous[1] <= lo < hi <= previous[2]:
            raise runtime_errors.CheckError("Historical coverage invalidation exceeds its source proof")
        previous[3].append((lo, hi))

    def summarize(self, *, include_intervals=True):
        historic = {group: [] for group in self.groups}
        current = {group: [] for group in self.groups}
        for group, lo, hi, removed in self.proofs.values():
            historic[group].append((lo, hi))
            ordered = sorted(removed)
            if any(left[1] > right[0] for left, right in zip(ordered, ordered[1:])):
                raise runtime_errors.CheckError("Historical coverage invalidations overlap an already removed proof")
            current[group].extend(_complement(ordered, lo, hi))
        output, interval_count = [], 0
        for group in sorted(self.groups):
            old, remaining = _merge_intervals(historic[group]), _merge_intervals(current[group])
            unverified = _complement(old, 0, self.capacity)
            scope_set = self.scopes.get(group, set())
            row = {"step": group[0], "kind": group[1], "target_epoch": group[2], "exposed_capacity_bytes": self.capacity,
                   "endpoint_scope_count": len(scope_set),
                   "endpoint_scope_sample": [{name: value for name, value in zip(
                       ("endpoint", "parent_endpoint", "base_offset", "extent"), scope)}
                       for scope in sorted(scope_set)[:2] if include_intervals and
                       sum(len(name) for name in scope[:2]) <= 256],
                   "historical_accepted_bytes": sum(hi - lo for lo, hi in old),
                   "last_recorded_current_bytes": sum(hi - lo for lo, hi in remaining),
                   "unverified_historical_bytes": sum(hi - lo for lo, hi in unverified)}
            intervals = {"historical_intervals": old, "last_recorded_current_intervals": remaining,
                         "unverified_historical_intervals": unverified}
            needed = sum(len(v) for v in intervals.values())
            detail_available = include_intervals and interval_count + needed <= HISTORICAL_INTERVAL_OUTPUT_LIMIT
            for key, value in intervals.items():
                row[key] = value if detail_available else None
                row[key + "_count"] = len(value)
            if detail_available:
                interval_count += needed
            row["complete_interval_detail"] = detail_available
            output.append(row)
        return output


def inspect_job(path, identity, *, device=None, simulated=False, include_sample=True, scan_budget=None,
                segment_index=None, prepared=None):
    """Check a single private record using held no-follow descriptors.

    A torn final record is reported as incomplete. Other corruption is a
    refusal. Even a structurally valid complete chain is historical only.
    """
    path = Path(path)
    if not path.is_absolute() or ".." in path.parts:
        raise runtime_errors.CheckError("Job inspection needs an absolute verified filename")
    parent = os.open("/", os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    try:
        for name in path.parts[1:-1]:
            fd = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=parent)
            os.close(parent)
            parent = fd
        if device is not None:
            backing = log_backing.log_directory_guard(parent, os.fstat(parent), device, simulated=simulated)
            if not isinstance(backing, dict) or backing.get("volatile"):
                raise runtime_errors.CheckError("Historical job recovery source is not proven persistent and independent of the selected target")
        fd = os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK, dir_fd=parent)
        try:
            sequence, digest, torn = 0, INITIAL_HASH, False
            header, closure, historical = None, None, None
            final_health = post_proof = None
            commands, local = {}, set()
            seen_commands, seen_local = set(), set()
            accepted, verified_bytes = 0, 0
            coverage_events, stage_terminals = [], []
            revisions = []
            surface = {}
            active_stage = ""
            mutation_attempted = False
            updated_unix = 0
            with history_segments.Reader(parent, path.name, fd, identity["uid"], FILE_LIMIT,
                                         RECORD_COUNT_LIMIT, scan_budget, segment_index) as stream:
                while True:
                    raw = stream.readline(RECORD_LIMIT + 1)
                    if not raw:
                        break
                    if len(raw) > RECORD_LIMIT:
                        raise runtime_errors.CheckError("Job record exceeds its inspection bound")
                    if not raw.endswith(b"\n"):
                        torn = True
                        break
                    doc = json.loads(raw.decode("ascii"), object_pairs_hook=_pairs,
                                     parse_constant=lambda value: (_ for _ in ()).throw(ValueError(value)))
                    if (not isinstance(doc, dict) or set(doc) != {"schema", "sequence", "kind", "previous_sha256", "payload", "sha256"}
                            or type(doc["sequence"]) is not int or doc["sequence"] != sequence + 1
                            or type(doc["schema"]) is not int or doc["schema"] != SCHEMA
                            or not isinstance(doc["kind"], str) or not isinstance(doc["payload"], dict)
                            or doc["previous_sha256"] != digest):
                        raise runtime_errors.CheckError("Job history sequence or schema is invalid")
                    check = doc.pop("sha256")
                    if check != hashlib.sha256(canonical(doc)).hexdigest():
                        raise runtime_errors.CheckError("Job history record hash mismatch")
                    digest, sequence = check, sequence + 1
                    verified_bytes += len(raw)
                    kind, payload = doc["kind"], doc["payload"]
                    if isinstance(payload.get("time_utc"), str):
                        observed = datetime.datetime.fromisoformat(payload["time_utc"])
                        if observed.tzinfo is not None:
                            updated_unix = max(updated_unix, observed.timestamp())
                    if closure is not None:
                        raise runtime_errors.CheckError("Job history contains records after closure")
                    if sequence == 1:
                        if (kind != "job.open" or not re.fullmatch(r"[0-9a-f]{32}", str(payload.get("job_id", "")))
                                or payload.get("authority_reusable") is not False
                                or payload.get("coverage_reusable") is not False):
                            raise runtime_errors.CheckError("Job history lacks its non-authorizing original header")
                        updated_unix = payload.get("created_unix", 0)
                        if type(updated_unix) not in (int, float):
                            raise runtime_errors.CheckError("Job creation clock is malformed")
                        header = payload
                        historical = HistoricalCoverage(header)
                        binding = header.get("endpoint_binding")
                        if binding is None and header.get("version") in ("0.9.0-rc.10", "0.9.0-rc.11"):
                            binding = "legacy"
                        elif binding not in (None, "named", "pinned-v1"):
                            raise runtime_errors.CheckError("Unknown job endpoint binding")
                        effects = history_effects.EffectReview(header["target"], binding,
                                                             temperature_policy=_recorded_temperature_policy(header),
                                                             temperature_receipts=header.get("temperature_receipts") == "lowering-v1")
                    elif kind in ("target.pin", "target.unpin"):
                        effects.binding(kind, payload, active_stage)
                    elif kind == "job.open":
                        raise runtime_errors.CheckError("Job history has duplicate opening record")
                    if kind == "command.intent":
                        key = payload.get("command_id")
                        if not isinstance(key, str) or not key or key in seen_commands:
                            raise runtime_errors.CheckError("Job command intent identity is invalid")
                        argv = payload.get("argv")
                        if not isinstance(argv, list) or not argv or any(not isinstance(v, str) for v in argv):
                            raise runtime_errors.CheckError("Job command intent arguments are invalid")
                        commands[key] = _HistoricalCommand(payload.get("target_epoch"), argv)
                        seen_commands.add(key)
                        effects.intent(key, active_stage, argv, payload.get('target_epoch'))
                    elif kind in ("command.admitted", "command.launch", "observation.terminal", "command.settled"):
                        key = payload.get("command_id")
                        if not isinstance(key, str) or key not in commands:
                            raise runtime_errors.CheckError("Job command evidence lacks an outstanding intent")
                        commands[key].advance(kind, payload)
                        phase = commands[key].phase
                        if kind == "command.settled" and payload["actor_state"] in ("terminated", "not-launched"):
                            phase = "settled"
                        effects.advance(key, phase, payload)
                        if kind == "observation.terminal":
                            historical.observation(payload, commands)
                        elif kind == "command.settled":
                            historical.settle(payload)
                            if payload["actor_state"] in ("terminated", "not-launched"):
                                del commands[key]
                    elif kind == "target.context":
                        historical.target(payload)
                    elif kind == "observation.attribution":
                        effects.attribute_scratch_guard(payload, active_stage)
                    elif kind == "local.intent":
                        key = payload.get("activity_id")
                        if not isinstance(key, str) or not key or key in seen_local:
                            raise runtime_errors.CheckError("Local actor intent identity is invalid")
                        local.add(key)
                        seen_local.add(key)
                    elif kind == "local.settled":
                        key = payload.get("activity_id")
                        if key not in local:
                            raise runtime_errors.CheckError("Local settlement lacks an outstanding intent")
                        _check_local_terminal(payload)
                        local.remove(key)
                    elif kind == "job.revision":
                        if (commands or local or active_stage or not post_proof or
                                payload.get("target_epoch") != header["target"]["epoch"] or
                                payload.get("previous") != header["reviewed_plan_sha256"] or
                                payload.get("revision") != len(revisions) + 1 or
                                not re.fullmatch("[0-9a-f]{64}", str(payload.get("digest", ""))) or
                                not pending_work.valid_revision(payload.get("run"))):
                            raise runtime_errors.CheckError("Invalid or stale job amendment")
                        revisions.append(payload)
                        header = dict(header, reviewed_plan_sha256=payload["digest"],
                                      surface_request=payload["surface_request"], plan=payload["plan"],
                                      conditional_local_effect=None)
                        revised = HistoricalCoverage(header)
                        order = payload["run"]
                        if (not set(order) <= revised.stages or
                                revised.stages - historical.stages - {"read", "long", "short"} or
                                set(order) & historical.stages & {"short"}):
                            raise runtime_errors.CheckError("Continuation expanded its approved effects")
                        historical.stages.update(revised.stages)
                        historical.groups.update(revised.groups)
                        for operation in order[:-1]:
                            surface.pop(operation, None)
                        post_proof = final_health = None
                    elif kind in ("finding.created", "finding.transition"):
                        effects.finding(kind, payload, historical.successful)
                    elif kind == "health.final":
                        final_health = payload
                    elif kind == "temperature.limit":
                        effects.temperature_lowered(payload)
                    elif kind == "stage.accepted":
                        effects.stage(payload, historical.successful)
                        if payload.get("step") == "post":
                            post_proof = payload
                    elif kind in ("surface.cycle", "surface.control", "surface.ended"):
                        stage = payload.get("stage")
                        if stage not in surface_work.STAGES or type(payload.get("completed")) is not int:
                            raise runtime_errors.CheckError("Invalid historical surface progress")
                        previous = surface.get(stage, {}).get("completed", 0)
                        if payload["completed"] != previous + int(kind == "surface.cycle"):
                            raise runtime_errors.CheckError("Historical cycle count disagrees with its receipts")
                        surface[stage] = dict(payload, event=kind)
                    elif kind == "stage.start":
                        active_stage = payload.get("key", "")
                        mutation_attempted |= payload.get("mutation") is True
                    elif kind == "stage.terminal":
                        stage_terminals.append({name: payload[name] for name in
                            ("key", "status", "elapsed", "attempted", "reason") if name in payload})
                        if active_stage == payload.get("key"):
                            active_stage = ""
                    elif kind.startswith("coverage."):
                        if kind == "coverage.accepted":
                            historical.accept(payload)
                            effects.coverage(payload)
                            accepted += 1
                        elif kind == "coverage.invalidated":
                            historical.invalidate(payload)
                        else:
                            raise runtime_errors.CheckError("Unsupported historical coverage record")
                        if include_sample and len(coverage_events) < 32 and len(raw) <= 4096:
                            coverage_events.append({"kind": kind, "sequence": sequence, "payload": payload})
                    elif kind == "job.segment":
                        if not header or header.get("segment_binding") != "linked-v1":
                            raise runtime_errors.CheckError("Job header does not permit segmented history")
                        stream.advance(payload, header["job_id"])
                    elif kind == "job.close":
                        if (header is None or payload.get("job_id") != header["job_id"] or
                                payload.get("outstanding_commands") != sorted(commands) or
                                payload.get("outstanding_local_io") != sorted(local)
                                or payload.get("authority_reusable") is not False
                                or payload.get("coverage_reusable") is not False):
                            raise runtime_errors.CheckError("Job closure does not reconcile with recorded actor custody")
                        closure = payload
                        if type(payload.get("closed_unix")) in (int, float):
                            updated_unix = max(updated_unix, payload["closed_unix"])
                        mutation_attempted |= payload.get("mutation_attempted") is True
                    elif kind.startswith("job.") and kind != "job.open":
                        raise runtime_errors.CheckError("Unrecognized structural job history record")
            if os.readlink("/proc/self/fd/" + str(parent)) != str(path.parent):
                raise runtime_errors.CheckError("Job-state directory moved during inspection")
            if header is None:
                raise runtime_errors.CheckError("No complete job history header")
            named_id = re.fullmatch(r"job-([0-9a-f]{32})\.job\.jsonl", path.name)
            if named_id and named_id.group(1) != header["job_id"]:
                raise runtime_errors.CheckError("Selected job filename disagrees with the historical ID")
            clean = bool(closure and not torn and not commands and not local
                         and closure.get("execution_returned") and not closure.get("worker_observed_active"))
            decision = None
            if clean and closure.get("decision_required") is True:
                decision = _read_decision(parent, path.with_suffix(".decision.json").name, identity, header, digest,
                                          closure.get("prepared_sha256"))
                clean = decision is not None
                # A proposed decision can be checked against the replayed
                # prefix. Only an actual sidecar may make the report closed.
                candidate = decision if clean else prepared
                if candidate is not None:
                    decision_record.match_health(candidate["post"], final_health, post_proof,
                                                 historical.observations, header["target"]["epoch"])
            reviewed_coverage = historical.summarize(include_intervals=include_sample)
            return {"schema_version": SCHEMA, "report_type": "historical_job_inspection",
                    "job_id": header["job_id"], "path": str(path),
                    "status": "closed" if clean else "incomplete",
                    "records_verified": sequence, "segments_verified": stream.index.count, "last_sha256": digest,
                    "torn_tail": torn, "header": header, "closure": closure, "decision": decision,
                    "updated_unix": updated_unix, "bytes_verified": verified_bytes,
                    "historical_surface": surface, "revisions": revisions,
                    "historical_stage_terminals": stage_terminals, "active_stage": active_stage,
                    "mutation_may_have_been_attempted": mutation_attempted,
                    "outstanding_commands": sorted(commands), "outstanding_local_io": sorted(local),
                    "legacy_descriptor_history": bool(effects.legacy_endpoints),
                    "open_bindings": list(effects.pins.values()),
                    "unreconciled_effects": list(effects.pending.values()),
                    "effect_detail": "Historical only. Half-open possible parent ranges are conservative. Worker exit alone cannot establish persistence, metadata or firmware completion.",
                    "historical_coverage_records": accepted, "historical_coverage_event_sample": coverage_events,
                    "historical_coverage": reviewed_coverage,
                    "coverage_detail": "Half-open byte intervals. Unverified complement refers to exposed capacity, not necessarily required sample scope. Last recorded current means after recorded invalidations only, not current physical contents. Omitted interval detail remains in the original job file; never runtime credit.",
                    "operation_authorization": False,
                    "accepted_runtime_coverage": False, "target_accessed": False}
        except (OSError, ValueError, TypeError, AttributeError, IndexError, KeyError, RecursionError) as exc:
            raise runtime_errors.CheckError("Job history inspection failed: " + str(exc)) from exc
        finally:
            os.close(fd)
    finally:
        os.close(parent)


def settings_record(report, now=None):
    """Project verified historical data into the existing fresh-selection validator.

    No coverage, actor ownership or old consent is transferred. A missing/torn
    closure is deliberately represented as an earlier possibly partial effect.
    """
    from . import text_formatting
    header = report.get("header")
    if not isinstance(header, dict) or report.get("operation_authorization") is not False:
        raise runtime_errors.CheckError("Settings recovery requires an inspected historical job")
    if header.get("profile") == "inventory" or header.get("settings") is None:
        raise runtime_errors.CheckError("Diagnostic-only history has no recoverable settings")
    closure = report.get("closure") or {}
    result = (report.get("decision") or {}).get("result", closure)
    created, updated = header["created_unix"], report["updated_unix"]
    if (type(created) not in (int, float) or type(updated) not in (int, float) or
            not 0 <= created <= updated <= (time.time() if now is None else now)):
        raise runtime_errors.CheckError("Job history settings timestamps are invalid")
    # Keep the richer attempted/reason fields in the inspection. The
    # legacy selections validator accepts exactly these three fields.
    stages = [{name: row[name] for name in ("key", "status", "elapsed")}
              for row in report["historical_stage_terminals"]]
    plan = [step["key"] for step in header["plan"]]
    clean = report["status"] == "closed"
    status = ("running" if not clean else "finished" if result.get("disposition") in ("pass", "pass-fast")
              else "interrupted" if result.get("disposition") == "interrupted" else "stopped")
    # This is an in-memory adapter to the old settings validator, not a
    # fabricated legacy sidecar. The old log count asserts no synchronization
    # or accepted runtime ranges.
    return {"schema_version": 1, "document_type": "disktest-settings-recovery",
            "program_version": header["version"], "run_id": report["job_id"],
            "started_unix": created, "updated_unix": updated,
            "identity": header["identity"], "settings": header["settings"],
            "policy_digest": header["policy_sha256"], "status": status,
            "stage": report["active_stage"], "stages": stages, "plan_keys": plan,
            "summary": {
                "verdict": text_formatting.safe_text(result.get("verdict", "INCOMPLETE"))[:1024],
                "message": "Historical verified prefix only; old effects, coverage and authority are not resumed.",
                "partial_io_unknown": not clean or closure.get("partial_io_unknown") is not False,
                "mutation_attempted": bool(report["mutation_may_have_been_attempted"])},
            "log": {"name": Path(report["path"]).name, "bytes_synced": 0}}


def recover_history(path, device, runner, identity):
    """Historical settings only; actual target and policy must be reviewed afresh."""
    report = runner.local_io("Check historical job state", lambda: inspect_job(
        Path(path), identity, device=device, simulated=runner.simulated, include_sample=False))
    if report["header"].get("simulated") != bool(runner.simulated):
        raise runtime_errors.CheckError("Synthetic/live job settings cannot be transferred between routes")
    try:
        record = settings_record(report)
    except (KeyError, ValueError, TypeError) as exc:
        raise runtime_errors.CheckError("Historical job settings are malformed") from exc
    return {"record": record, "path": str(path),
            "age_seconds": max(0, time.time() - record["updated_unix"])}


def discover_history(directory, device, runner, identity):
    """Bounded, same-target incomplete-job suggestions from one selected directory.

    Closed histories remain available by explicit path. No recursive filesystem
    search and no automatic old-byte credit or resume is offered.
    """
    from . import saved_settings
    directory = Path(directory)
    wanted = saved_settings.recovery_identity(device)
    def inspect():
        result = {"records": [], "warnings": [], "truncated": False}
        parent = destinations.open_verified_parent(directory / "candidate", identity, strict=os.geteuid() == 0)
        try:
            candidates = []
            with os.scandir(parent) as entries:
                for number, entry in enumerate(entries):
                    if number >= 4096:
                        result["truncated"] = True
                        break
                    if not re.fullmatch(r"job-[0-9a-f]{32}\.job\.jsonl", entry.name):
                        continue
                    try:
                        info = entry.stat(follow_symlinks=False)
                    except OSError:
                        continue
                    if (not stat.S_ISREG(info.st_mode) or info.st_uid != identity["uid"] or
                            info.st_nlink != 1 or info.st_size > FILE_LIMIT or
                            time.time() - info.st_mtime > 86400):
                        continue
                    candidates.append((info.st_mtime_ns, info.st_size, entry.name))
                    if len(candidates) > 16:
                        candidates.sort(reverse=True)
                        candidates.pop()
                        result["truncated"] = True
            consumed = 0
            for _, size, name in sorted(candidates, reverse=True):
                consumed += size
                if consumed > FILE_LIMIT:
                    result["truncated"] = True
                    break
                try:
                    report = inspect_job(directory / name, identity, device=device, simulated=runner.simulated,
                                         include_sample=False, scan_budget=FILE_LIMIT - consumed + size)
                    consumed += max(0, report["bytes_verified"] - size)
                    if (report["status"] != "incomplete" or report["header"].get("simulated") != bool(runner.simulated)
                            or report["header"].get("identity") != wanted):
                        continue
                    record = settings_record(report)
                    result["records"].append({"record": record, "path": str(directory / name),
                                              "age_seconds": max(0, time.time() - record["updated_unix"])})
                    if len(result["records"]) >= 5:
                        result["truncated"] = True
                        break
                except (runtime_errors.CheckError, ValueError, OSError, KeyError, TypeError) as exc:
                    if len(result["warnings"]) < 8:
                        result["warnings"].append(name + ": " + str(exc)[:200])
        finally:
            os.close(parent)
        return result
    return runner.local_io("Checking incomplete historical jobs", inspect)
