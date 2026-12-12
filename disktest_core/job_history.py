"""Crash-inspectable job history, independent of optional operator recording.

The history is evidence only. It never resumes work, approves effects, or
supplies accepted coverage to a new execution. Each accepted record has a
bounded canonical encoding; chain hashes detect corruption, not malicious
rewrites by an actor with access to the owned file.
"""
import dataclasses
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import time

from . import destinations, journal, journal_setup, log_backing, provenance
from . import runtime_errors, status_board, version


SCHEMA = 1
RECORD_LIMIT = 512 * 1024
FILE_LIMIT = 128 * 1024 * 1024
RECORD_COUNT_LIMIT = 100000
INITIAL_HASH = "0" * 64

EVENTS = {
    "command.start": "command.intent",
    "command.admitted": "command.admitted",
    "command.launch": "command.launch",
    "command.terminal": "command.settled",
    "observation.terminal": "observation.terminal",
    "stage.start": "stage.start",
    "stage.terminal": "stage.terminal",
    "stage.accepted": "stage.accepted",
    "coverage.accepted": "coverage.accepted",
    "coverage.invalidated": "coverage.invalidated",
    "finding.created": "finding.created",
    "finding.transition": "finding.transition",
    "recovery.transition": "recovery.transition",
    "internal_io.start": "local.intent",
    "internal_io.terminal": "local.settled",
    "target.context": "target.context",
}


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

    def append(self, record):
        self._write_bytes(record)
        self.checkpoint()


class JobHistory:
    def __init__(self, device, config, policy, plan, runner):
        self.runner, self.device, self.ui = runner, device, runner.ui
        self.identity = journal_setup.log_operator_identity()
        self.job_id = os.urandom(16).hex()
        self.sequence = 0
        self.digest = INITIAL_HASH
        self.commands = set()
        self.local_actors = set()
        self.enabled = False
        self.closed = False
        from . import plan_model
        self.approved_plan_digest = config.approved_plan_digest
        self.target_epoch = runner.target_context.epoch
        self.conditional_envelope = plan_model.local_remedy_envelope(device, config, policy, plan)
        self.local_authorities = {}
        self.file = HistoryFile()
        self.path = str(destinations.resolve_directory(
            "recovery_state_dir", config, self.identity, simulated=runner.simulated)
            / ("job-" + self.job_id + ".job.jsonl"))
        if not config.approved_plan_digest:
            raise runtime_errors.CheckError("Job state requires the currently reviewed plan")
        try:
            journal_setup.open_protected_log(self.file, self.path, self.identity, runner,
                                             device, prepare=True, persistent=True)
            self.file.status_observer = lambda: status_board.snapshot(runner)
            self.enabled = True
            # No authority can be recovered from this document; it identifies
            # the source and exact review that bounded the original work.
            from . import saved_settings
            self._append("job.open", {
                "job_id": self.job_id,
                "version": version.VERSION,
                "source": provenance.source_identity(),
                "target": dataclasses.asdict(runner.target_context),
                "identity": saved_settings.recovery_identity(device),
                "settings": saved_settings.recovery_settings(config),
                "reviewed_plan_sha256": config.approved_plan_digest,
                "conditional_local_effect": self.conditional_envelope,
                "policy_sha256": config.policy_digest,
                "plan": [dataclasses.asdict(step) for step in plan],
                "profile": policy.profile,
                "backing": self.file.directory_observation,
                "simulated": bool(runner.simulated),
                "created_unix": time.time(),
                "clock_origin_monotonic": self.ui.events.started_monotonic,
                "boot_id": _boot_id(runner.simulated),
                "authority_reusable": False,
                "coverage_reusable": False,
            })
            self.ui.events.add_sink(self.accept_event)
        except BaseException as exc:
            self._failed(exc)
            try:
                self.file.close()
            except BaseException:
                pass
            raise runtime_errors.CheckError("Required job state could not be established: " + str(exc)) from exc

    def _failed(self, exc):
        self.enabled = False
        self.runner.blocked_reason = "Required job state failed: " + str(exc)
        self.ui.log_failed = True
        self.ui._fallback(self.runner.blocked_reason + "; no later work is permitted.\n")

    def _append(self, kind, payload):
        if not self.enabled or not self.file.active:
            raise runtime_errors.CheckError("Required job state is unavailable")
        body = {"schema": SCHEMA, "sequence": self.sequence + 1, "kind": kind,
                "previous_sha256": self.digest, "payload": payload}
        digest = hashlib.sha256(canonical(body)).hexdigest()
        raw = canonical(dict(body, sha256=digest)) + b"\n"
        if (len(raw) > RECORD_LIMIT or self.file.bytes_written + len(raw) > FILE_LIMIT or
                self.sequence >= RECORD_COUNT_LIMIT):
            raise runtime_errors.CheckError("Job state exceeds its bounded record budget")
        self.file.append(raw)
        # Advance only after the writer acknowledged the write and sync.
        self.sequence += 1
        self.digest = digest

    def checkpoint(self):
        """Fresh held-path/target backing and persistent sync before effects."""
        if not self.enabled:
            raise runtime_errors.CheckError("Required job state is unavailable")
        def guard(fd, info):
            observation = log_backing.log_directory_guard(
                fd, info, self.device, simulated=self.runner.simulated)
            if not isinstance(observation, dict) or observation.get("volatile"):
                raise runtime_errors.CheckError("Job-state backing is no longer proven persistent")
            return observation
        try:
            self.file.validate_location(guard)
            self.file.checkpoint()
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

    def accept_event(self, event):
        data = event.as_dict()
        original = data["kind"]
        kind = EVENTS.get(original)
        if not kind and not original.startswith(("incident.", "coverage.", "recovery.")):
            return
        kind = kind or original
        payload = dict(data["payload"], event_id=data["event_id"],
                       target_epoch=data["target_epoch"], time_utc=data["time_utc"],
                       monotonic_seconds=data["monotonic_seconds"])
        command_id = data.get("command_id", "")
        if command_id:
            payload["command_id"] = command_id
        if not self.enabled:
            return  # Original failure already blocks effects; preserve valid prefix.
        try:
            if kind in ("command.intent", "local.intent"):
                self.checkpoint()
            self._append(kind, payload)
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
            return
        self.ui.events.remove_sink(self.accept_event)
        try:
            if self.enabled:
                self._append("job.close", {
                    "job_id": self.job_id,
                    "execution_returned": outcome is not None,
                    "outstanding_commands": sorted(self.commands),
                    "outstanding_local_io": sorted(self.local_actors),
                    "worker_observed_active": self.runner.active is not None,
                    "disposition": getattr(outcome, "disposition", "incomplete"),
                    "verdict": getattr(outcome, "verdict", "INCOMPLETE"),
                    "partial_io_unknown": bool(getattr(outcome, "partial_io_unknown", True)),
                    "authority_reusable": False,
                    "coverage_reusable": False,
                })
        except BaseException as exc:
            self._failed(exc)
            raise
        finally:
            self.enabled = False
            self.closed = True
            try:
                self.file.close()
            except BaseException as exc:
                self._failed(exc)
                raise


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


def inspect_job(path, identity):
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
        fd = os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK, dir_fd=parent)
        try:
            before = os.fstat(fd)
            if (not stat.S_ISREG(before.st_mode) or before.st_uid != identity["uid"]
                    or before.st_nlink != 1 or stat.S_IMODE(before.st_mode) != 0o600
                    or before.st_size > FILE_LIMIT):
                raise runtime_errors.CheckError("Job record is not the intended account's bounded private regular file")
            sequence, digest, torn = 0, INITIAL_HASH, False
            header, closure = None, None
            commands, local = set(), set()
            accepted = 0
            with os.fdopen(os.dup(fd), "rb") as stream:
                while True:
                    raw = stream.readline(RECORD_LIMIT + 1)
                    if not raw:
                        break
                    if len(raw) > RECORD_LIMIT or sequence >= RECORD_COUNT_LIMIT:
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
                    kind, payload = doc["kind"], doc["payload"]
                    if closure is not None:
                        raise runtime_errors.CheckError("Job history contains records after closure")
                    if sequence == 1:
                        if kind != "job.open" or not re.fullmatch(r"[0-9a-f]{32}", str(payload.get("job_id", ""))):
                            raise runtime_errors.CheckError("Job history lacks its original header")
                        header = payload
                    elif kind == "job.open":
                        raise runtime_errors.CheckError("Job history has duplicate opening record")
                    if kind == "command.intent":
                        key = payload.get("command_id")
                        if not isinstance(key, str) or not key or key in commands:
                            raise runtime_errors.CheckError("Job command intent identity is invalid")
                        commands.add(key)
                    elif kind == "command.settled":
                        key = payload.get("command_id")
                        if key not in commands:
                            raise runtime_errors.CheckError("Job settlement lacks an outstanding intent")
                        if payload.get("actor_state") in ("terminated", "not-launched"):
                            commands.remove(key)
                    elif kind == "local.intent":
                        key = payload.get("activity_id")
                        if not isinstance(key, str) or not key or key in local:
                            raise runtime_errors.CheckError("Local actor intent identity is invalid")
                        local.add(key)
                    elif kind == "local.settled":
                        key = payload.get("activity_id")
                        if key not in local:
                            raise runtime_errors.CheckError("Local settlement lacks an outstanding intent")
                        local.remove(key)
                    elif kind == "coverage.accepted":
                        accepted += 1
                    elif kind == "job.close":
                        if (header is None or payload.get("job_id") != header["job_id"] or
                                payload.get("outstanding_commands") != sorted(commands) or
                                payload.get("outstanding_local_io") != sorted(local)):
                            raise runtime_errors.CheckError("Job closure does not reconcile with recorded actor custody")
                        closure = payload
            after = os.fstat(fd)
            named = os.stat(path.name, follow_symlinks=False, dir_fd=parent)
            fingerprint = lambda info: (info.st_dev, info.st_ino, info.st_size,
                info.st_mtime_ns, info.st_ctime_ns, info.st_nlink, info.st_uid, info.st_mode)
            if fingerprint(before) != fingerprint(after) or fingerprint(after) != fingerprint(named):
                raise runtime_errors.CheckError("Job history changed during inspection")
            if os.readlink("/proc/self/fd/" + str(parent)) != str(path.parent):
                raise runtime_errors.CheckError("Job-state directory moved during inspection")
            if header is None:
                raise runtime_errors.CheckError("No complete job history header")
            clean = bool(closure and not torn and not commands and not local
                         and closure.get("execution_returned") and not closure.get("worker_observed_active"))
            return {"schema_version": SCHEMA, "report_type": "historical_job_inspection",
                    "job_id": header["job_id"], "path": str(path),
                    "status": "closed" if clean else "incomplete",
                    "records_verified": sequence, "last_sha256": digest,
                    "torn_tail": torn, "header": header, "closure": closure,
                    "outstanding_commands": sorted(commands), "outstanding_local_io": sorted(local),
                    "historical_coverage_records": accepted, "operation_authorization": False,
                    "accepted_runtime_coverage": False, "target_accessed": False}
        except (OSError, ValueError, TypeError, RecursionError) as exc:
            raise runtime_errors.CheckError("Job history inspection failed: " + str(exc)) from exc
        finally:
            os.close(fd)
    finally:
        os.close(parent)
